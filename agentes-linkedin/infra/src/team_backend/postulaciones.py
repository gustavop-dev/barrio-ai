"""Private applications, verified answers and fixed Easy Apply execution; every switch defaults off."""
import io
import os
import zipfile
from datetime import timedelta
from pathlib import Path

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from knowledge import memory
from . import miembros, ofertas
from .exceptions import Conflict
from .jobs import audit
from .models import ConnectorAccount, JobApplication, JobOffer, Resume

MAX_RESUME_BYTES=2*1024*1024
RESUME_TYPES={'.pdf':'application/pdf','.doc':'application/msword',
              '.docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document'}
EMPLOYMENT_KEYS={'empleo.telefono','empleo.salario_esperado','empleo.disponibilidad','empleo.permiso_de_trabajo',
                 'empleo.modalidad_contratacion','empleo.ubicacion','empleo.ingles'}


def enabled(account=None):
    """Default off, following OFERTAS_ENABLED; an optional account allowlist narrows the global switch."""
    if os.environ.get('POSTULACIONES_ENABLED','false').strip().lower() not in ofertas.ON:return False
    allowed={x.strip() for x in os.environ.get('POSTULACIONES_CUENTAS','').split(',') if x.strip()}
    return not allowed or account is None or str(account.pk) in allowed


def active_accounts(rows):
    if not enabled():return rows.none()
    allowed=[x.strip() for x in os.environ.get('POSTULACIONES_CUENTAS','').split(',') if x.strip()]
    return rows.filter(pk__in=allowed) if allowed else rows


def validity_days():
    try:return max(1,int(os.environ.get('OFERTAS_DIAS_VIGENTES','3')))
    except ValueError:return 3


def visible_offers(rows,now=None):
    return rows.filter(Q(first_seen_at__gte=(now or timezone.now())-timedelta(days=validity_days())) |
                       Q(status__in=['guardada','postulada']) | Q(applications__sent_at__isnull=False)).distinct()


def check_resume(upload):
    """Sniff the declared document, without trusting its filename or extracting an unbounded ZIP."""
    if not upload.size or upload.size>=MAX_RESUME_BYTES:raise ValueError('El currículum debe pesar menos de 2 MB y no estar vacío.')
    ext=Path(upload.name).suffix.lower();declared=(upload.content_type or '').split(';')[0].lower()
    if ext not in RESUME_TYPES or declared not in (RESUME_TYPES.get(ext),'application/octet-stream'):
        raise ValueError('Sube un PDF, DOC o DOCX con su tipo correcto.')
    try:
        upload.seek(0);data=upload.read(MAX_RESUME_BYTES+1)
    finally:upload.seek(0)
    if len(data)>=MAX_RESUME_BYTES:raise ValueError('El currículum debe pesar menos de 2 MB.')
    valid=False
    if ext=='.pdf':valid=data.startswith(b'%PDF-') and b'%%EOF' in data[-1024:]
    if ext=='.doc':
        # CFB signature alone also admits XLS/PPT; a Word stream must be present in its UTF-16 directory.
        valid=data.startswith(bytes.fromhex('d0cf11e0a1b11ae1')) and 'WordDocument'.encode('utf-16le') in data
    if ext=='.docx':
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                entries=archive.infolist();names={x.filename for x in entries}
                valid=(len(entries)<=200 and sum(x.file_size for x in entries)<=20*1024*1024 and
                       {'[Content_Types].xml','word/document.xml'}<=names and not any(x.flag_bits&1 for x in entries) and
                       not any('vbaproject' in x.filename.lower() for x in entries))
                if valid:
                    types=archive.read('[Content_Types].xml');document=archive.read('word/document.xml')
                    valid=b'wordprocessingml.document.main+xml' in types and b'wordprocessingml/2006/main' in document
        except (zipfile.BadZipFile,RuntimeError,KeyError,OSError):valid=False
    if not valid:raise ValueError('El contenido del archivo no corresponde a un currículum PDF, DOC o DOCX.')
    return RESUME_TYPES[ext],ext


def add_resume(account,upload,name,language,target_roles,uploaded_to_linkedin=False):
    if not enabled(account):raise Conflict('Postulaciones está apagado para esta cuenta.')
    _,ext=check_resume(upload);upload.name='curriculum'+ext
    row=None
    try:
        with transaction.atomic():
            ConnectorAccount.objects.select_for_update().get(pk=account.pk)
            if uploaded_to_linkedin:Resume.objects.filter(account=account,uploaded_to_linkedin=True).update(uploaded_to_linkedin=False)
            row=Resume(account=account,member=miembros.member_for_account(account),file=upload,name=name,
                       language=language,target_roles=target_roles,uploaded_to_linkedin=uploaded_to_linkedin)
            row.save()
    except Exception:
        if row and row.file and row.file._committed:row.file.delete(save=False)
        raise
    return row


@transaction.atomic
def offer_decision(user,offer,decision,resume=None,channel=None):
    _owned(user,offer.account)
    ConnectorAccount.objects.select_for_update().get(pk=offer.account_id)
    offer=JobOffer.objects.select_for_update().get(pk=offer.pk)
    if not enabled(offer.account):raise Conflict('Postulaciones está apagado para esta cuenta.')
    if resume and resume.account_id!=offer.account_id:raise ValueError('El currículum debe ser de la cuenta de la oferta.')
    if decision not in ('guardar','descartar','postulada'):raise ValueError('Decisión inválida.')
    app=JobApplication.objects.select_for_update().filter(account=offer.account,offer=offer).first()
    if decision!='postulada' and (offer.status=='postulada' or app and app.sent_at):
        raise Conflict('La oferta ya tiene una postulación enviada.')
    if decision=='postulada':
        if app is None:app=JobApplication(account=offer.account,offer=offer,channel=channel or offer.apply_kind or 'linkedin')
        app.resume=resume or app.resume;app.channel=channel or app.channel
        if not app.sent_at:app.state=JobApplication.State.SENT
        app.sent_at=app.sent_at or timezone.now()
        app.pending_questions=[];app.stop_reason='';app.save()
    elif decision=='descartar' and app:
        app.state=JobApplication.State.DISCARDED;app.pending_questions=[];app.stop_reason='Descartada por el miembro.';app.save()
    offer.status={'guardar':'guardada','descartar':'descartada','postulada':'postulada'}[decision]
    offer.save(update_fields=['status']);audit(user,'employment.offer_decided',offer.pk,decision=decision)
    return offer,app


@transaction.atomic
def application_decision(user,application,decision):
    _owned(user,application.account)
    ConnectorAccount.objects.select_for_update().get(pk=application.account_id)
    app=JobApplication.objects.select_for_update(of=('self',)).select_related('account').get(pk=application.pk)
    if not enabled(app.account):raise Conflict('Postulaciones está apagado para esta cuenta.')
    if app.sent_at or app.submit_attempted_at:raise Conflict('La postulación ya se envió o tuvo un intento; conserva su historial y revisa el sitio de la postulación a mano.')
    if decision=='aprobar':
        if app.state!=JobApplication.State.READY or app.pending_questions:raise Conflict('La postulación aún no está lista.')
        if app.form.get('memory_versions')!=_snapshot(miembros.member_for_account(app.account))[1]:
            raise Conflict('La memoria cambió; prepara y verifica de nuevo las respuestas antes de aprobar.')
        app.approved_at=app.approved_at or timezone.now()
    elif decision=='descartar':
        app.state=JobApplication.State.DISCARDED;app.stop_reason='Descartada por el miembro.';app.pending_questions=[]
        JobOffer.objects.filter(pk=app.offer_id).update(status='descartada')
    else:raise ValueError('Decisión inválida.')
    app.save()
    if decision=='aprobar' and sending_enabled(app.account,app.channel):_enqueue_send(user,app)
    audit(user,'employment.application_decided',app.pk,decision=decision)
    return app


def _owned(user,account):
    from . import alcance
    if not alcance.accounts(miembros.member_for(user)).filter(pk=account.pk).exists():
        from .permissions import PermissionDenied
        raise PermissionDenied('La cuenta no pertenece al miembro.')


def _snapshot(member):
    from . import hechos
    rows=[r for r in hechos.latest(member) if not memory.retired(r['value'])]
    return {r['key']:r['value'] for r in rows},{r['key']:r['version'] for r in rows}


def _enqueue(user,app):
    if app.form.get('browser'):
        if not sending_enabled(app.account,app.channel):raise Conflict('El envío de postulaciones está apagado; se conservan las respuestas.')
        return _enqueue_send(user,app)
    import hashlib
    import json
    import uuid
    from .jobs import enqueue_operation
    _,versions=_snapshot(miembros.member_for_account(app.account))
    from .formularios_empleo import FormPage
    page=FormPage.from_payload(app.form).payload()
    signature=hashlib.sha256(json.dumps([page,versions,str(app.resume_id)],sort_keys=True).encode()).hexdigest()
    jid=uuid.uuid5(uuid.NAMESPACE_URL,f'job-application:{app.pk}:{signature}')
    job=enqueue_operation(user,'prepare_job_application',{'account':str(app.account_id),'application':str(app.pk)},request_id=jid)[0]
    # These terminal results stopped before any paid call; resuming them cannot duplicate provider spend.
    if job.state=='complete' and job.result_status in ('apagado','pausada','miembro_inactivo'):
        job.state='queued';job.finished_at=None;job.result_status='';job.save(update_fields=['state','finished_at','result_status'])
    return job


@transaction.atomic
def queue(user,offer,page,resume=None):
    """Save one pure form page and enqueue its preparation; no real browser access is part of this interface."""
    from .formularios_empleo import FormPage
    from .permissions import require
    for permission in ('operate_linkedin','run_agents','use_paid_providers'):require(user,permission)
    _owned(user,offer.account)
    if not enabled(offer.account):raise Conflict('Postulaciones está apagado para esta cuenta.')
    if resume and resume.account_id!=offer.account_id:raise ValueError('El currículum debe ser de la cuenta de la oferta.')
    page=FormPage.from_payload(page.payload() if isinstance(page,FormPage) else page)
    ConnectorAccount.objects.select_for_update().get(pk=offer.account_id)
    app,_=JobApplication.objects.get_or_create(account=offer.account,offer=offer,defaults={'channel':offer.apply_kind or 'linkedin'})
    app=JobApplication.objects.select_for_update().get(pk=app.pk)
    if app.state not in ('preparando','esperando_miembro','lista'):raise Conflict('Esta postulación ya está cerrada o enviada.')
    app.form=page.payload();app.resume=resume or app.resume;app.approved_at=None
    app.state='preparando';app.stop_reason='';app.pending_questions=[];app.save()
    job=_enqueue(user,app)
    if job.state not in ('queued','running'):
        raise Conflict('Esta versión del formulario ya fue procesada; cambia los datos antes de volver a prepararla.')
    audit(user,'employment.application_queued',app.pk,job=str(job.pk))
    return app,job


@transaction.atomic
def prepare(user,application_id):
    """Serialize a page's preparation with decisions. Provider failures can only ask the member, never invent."""
    from . import preguntas, respuestas_empleo as answers
    from .formularios_empleo import FormPage
    from .permissions import require
    for permission in ('operate_linkedin','run_agents','use_paid_providers'):require(user,permission)
    initial=JobApplication.objects.select_related('account').get(pk=application_id)
    _owned(user,initial.account)
    ConnectorAccount.objects.select_for_update().get(pk=initial.account_id)
    app=JobApplication.objects.select_for_update(of=('self',)).select_related('account','offer','resume').get(pk=application_id)
    if not enabled(app.account):return 'apagado'
    if app.offer.account_id!=app.account_id or app.resume_id and app.resume.account_id!=app.account_id:
        raise ValueError('La oferta y el currículum deben pertenecer a la cuenta de la postulación.')
    if app.state not in ('preparando','esperando_miembro'):return app.state
    from . import operador
    if app.account.paused or operador.globally_paused():
        app.stop_reason='La cuenta o la máquina está en pausa.';app.save(update_fields=['stop_reason','updated_at'])
        return 'pausada'
    member=miembros.member_for_account(app.account)
    if member and not member.active:return 'miembro_inactivo'
    page=FormPage.from_payload(app.form);facts,versions=_snapshot(member)
    offer={'titulo':app.offer.title,'empresa':app.offer.company,'descripcion':app.offer.description[:12000],
           'ubicacion':app.offer.location,'salario':app.offer.salary}
    rows=answers.propose(page,answers.verify(page,answers.answer_form(page,facts,offer),facts,offer),facts,offer)
    pending=[];refs=list(app.form.get('question_refs',[]));declined=False
    saved_resume=next((q for q in page.questions if q.kind=='radio' and re_resume(q.text) and
                       app.resume_id and q.options.count(app.resume.name)==1),None)
    # Shared questions lock in key order across accounts; a concurrent answer cannot miss a newly attached form.
    for q,row in sorted(zip(page.questions,rows),key=lambda pair:answers.question_key(pair[0])):
        if q.kind=='radio' and re_resume(q.text):row.update(answers.ask_answer(q))
        if q.kind=='file' and app.resume_id or saved_resume is not None and q.id==saved_resume.id:
            row.update(answer=app.resume.name if q.kind=='radio' else str(app.resume.pk),
                       source=f'curriculum:{app.resume.pk}',certainty=1)
        if q.kind=='radio' and re_resume(q.text) and saved_resume is None and app.resume_id and any(x.kind=='file' for x in page.questions):
            row.update(answer='',source='regla:curriculum_nuevo',certainty=1)
        if q.kind=='file' and saved_resume is not None:
            row.update(answer='',source='regla:curriculum_guardado',certainty=1)
        if row['answer']!='preguntar':continue
        key=answers.question_key(q)
        # A file still needs an uploaded file; saying its name in Tu turno never manufactures an upload.
        kind='number' if q.kind=='number' else 'choice' if q.kind in ('select','radio','checkbox') else 'text'
        options=q.options if q.kind!='checkbox' else ['true','false']
        question=preguntas.ask('postulaciones',q.text,
            f'Para la postulación a {app.offer.title} · {app.offer.company}. {app.offer.url}',key,
            answer_type=kind,options=options,deadline=app.offer.first_seen_at+timedelta(days=3),
            origin=f'postulacion:{app.pk}',member=member,proposal=row.pop('proposal',''))
        if question is None:
            from .models import TeamQuestion
            question=miembros.own(TeamQuestion.objects.filter(memory_key=key),member).order_by('-created_at').first()
        if question:
            from .models import TeamQuestion
            question=TeamQuestion.objects.select_for_update().get(pk=question.pk)
            ref=str(question.pk)
            if ref not in refs:refs.append(ref)
            if question.state=='declined':declined=True
            elif question.state=='open':
                deadline=app.offer.first_seen_at+timedelta(days=3)
                if question.deadline is None or deadline<question.deadline:
                    question.deadline=deadline;question.save(update_fields=['deadline'])
                pending.append(ref)
        if question is None or question.state not in ('declined','open'):
            app.stop_reason='Falta verificar una respuesta o adjuntar el currículum; revisa la preparación.'
    changed=_snapshot(member)[1]!=versions
    if changed:
        app.state='preparando';app.stop_reason='La memoria cambió durante la preparación; vuelve a prepararla.'
    elif declined:
        app.state='descartada';app.stop_reason='No quisiste compartir una respuesta necesaria.';pending=[]
        JobOffer.objects.filter(pk=app.offer_id).update(status='descartada')
    elif pending:app.state='esperando_miembro';app.stop_reason='Faltan tus respuestas.'
    elif any(r['answer']=='preguntar' for r in rows):app.state='preparando'
    else:app.state='lista';app.stop_reason=''
    app.answers=rows;app.pending_questions=list(dict.fromkeys(pending));app.approved_at=None
    app.form=dict(app.form,question_refs=refs,memory_versions=versions);app.save()
    if changed:_enqueue(user,app)
    elif app.state=='lista' and sending_enabled(app.account,app.channel):
        from .permissions import PermissionDenied
        try:_enqueue_send(user,app)
        except (Conflict,PermissionDenied):
            app.stop_reason='Las respuestas están listas; no se pudo encolar el navegador. Revisa permisos y cola.';app.save()
    audit(user,'employment.application_prepared',app.pk,state=app.state,pending=len(pending))
    return app.state


def re_resume(text):
    import re
    return bool(re.search(r'resume|curr[ií]culum|\bcv\b',text,re.I))


def question_changed(question):
    """Called after commit for both text and capture answers, decline and undo. No model runs in an HTTP request."""
    if not enabled():return
    from .models import TeamQuestion
    from .permissions import PermissionDenied
    rows=JobApplication.objects.filter(form__question_refs__contains=[str(question.pk)],sent_at__isnull=True)
    for old in rows:
        with transaction.atomic():
            ConnectorAccount.objects.select_for_update().get(pk=old.account_id)
            app=JobApplication.objects.select_for_update(of=('self',)).select_related('account').get(pk=old.pk)
            if not enabled(app.account) or app.state=='descartada':continue
            member=miembros.member_for_account(app.account)
            if (member.pk if member else None)!=question.member_id:continue
            linked=miembros.own(TeamQuestion.objects.filter(pk__in=app.form['question_refs']),member)
            app.approved_at=None
            if linked.filter(state='declined').exists():
                app.state='descartada';app.stop_reason='No quisiste compartir una respuesta necesaria.';app.pending_questions=[]
                JobOffer.objects.filter(pk=app.offer_id).update(status='descartada')
            else:
                app.pending_questions=[str(pk) for pk in linked.filter(state='open').values_list('pk',flat=True)]
                app.state='esperando_miembro' if app.pending_questions else 'preparando'
                app.stop_reason='Faltan tus respuestas.' if app.pending_questions else ''
            app.save()
            if app.state=='preparando':
                try:_enqueue(member.user if member else question.answered_by,app)
                except (Conflict,PermissionDenied):
                    app.stop_reason='No se pudo encolar la preparación; revisa los permisos y la cola.';app.save()


def sending_enabled(account=None,channel='linkedin'):
    switch='POSTULACIONES_EXTERNAS_ENABLED' if channel=='externa' else 'POSTULACIONES_ENVIO_ENABLED'
    return enabled(account) and os.environ.get(switch,'false').strip().lower()=='true'


def daily_cap():
    try:return max(0,int(os.environ.get('POSTULACIONES_TOPE_DIARIO','5')))
    except ValueError:return 5


def auto_prepare(account=None):
    """POSTULACIONES_PREPARAR_SOLAS=true: after a round, the fit offers applied to inside LinkedIn are prepared on their
    own, up to the day's cap. Preparing is never sending: each one stops at the member's approval in their inbox."""
    return sending_enabled(account) and os.environ.get('POSTULACIONES_PREPARAR_SOLAS','false').strip().lower()=='true'


WAITING='En cola: se abre sola cuando haya cupo.'
UNCLOSED='No se pudo confirmar el descarte del formulario'
MAX_TRIES=4


def resume_waiting(account,now=None):
    """Queue the oldest waiting application of the account, one a call (the autopilot calls when none is running): the
    ones a round left, and the ones the navegador service's budget stopped before anything left. A few tries each."""
    if not auto_prepare(account) or account.paused:return 0
    member=miembros.member_for_account(account)
    if member is None or not member.active:return 0
    # A form that could not be closed is a page we do not read well yet: no other one is opened until somebody looks.
    if JobApplication.objects.filter(account=account,stop_reason__contains=UNCLOSED,
                                     created_at__gte=(now or timezone.now())-timedelta(days=1)).exists():return 0
    rows=JobApplication.objects.filter(account=account,state='preparando',stop_reason__startswith=WAITING,sent_at__isnull=True,
        submit_attempted_at__isnull=True,offer__first_seen_at__gte=(now or timezone.now())-timedelta(days=3)).order_by('created_at')
    for app in rows[:20]:
        tries=int(app.form.get('tries') or 0)
        if tries>=MAX_TRIES:
            app.stop_reason='Se intentó varias veces sin cupo; vuelve a prepararla.';app.save(update_fields=['stop_reason']);continue
        app.form=dict(app.form,tries=tries+1);app.save(update_fields=['form'])
        _enqueue_send(member.user,app)
        return 1
    return 0


BARRIERS={'pide_ciudadania_o_permiso','pide_residir_en_el_pais','no_patrocina_y_lo_exige','pide_autorizacion_de_seguridad','pide_presencia'}


def doubtful_too():
    """POSTULACIONES_DUDOSAS=true: volume first. A doubtful offer is prepared too, after the fit ones, unless one of its
    reasons is a barrier the member cannot pass (citizenship, residence, a work permit, a clearance, going to an office)."""
    return os.environ.get('POSTULACIONES_DUDOSAS','false').strip().lower()=='true'


def _wanted(offer):
    if (offer.apply_kind,offer.status)!=('linkedin','nueva'):return False
    if offer.eligibility=='apta':return True
    return offer.eligibility=='dudosa' and doubtful_too() and not (set(offer.reasons)&(BARRIERS|set(ofertas.AGAINST)))


def prepare_fit(account,offers,now=None):
    """Leave waiting the applications to the offers a round just read that the member can apply to inside LinkedIn, with
    the résumé LinkedIn has; `resume_waiting` opens them one at a time (a round spends the hour's reads, and seven forms
    opened at once right after it all stopped on that). Returns how many. An offer with an application is left alone."""
    from .permissions import PermissionDenied
    if not auto_prepare(account) or account.paused:return 0
    member=miembros.member_for_account(account)
    resume=Resume.objects.filter(account=account,uploaded_to_linkedin=True).order_by('-created_at').first()
    if member is None or not member.active or resume is None:return 0
    day=timezone.localtime(now or timezone.now()).replace(hour=0,minute=0,second=0,microsecond=0)
    room=daily_cap()-JobApplication.objects.filter(account=account,created_at__gte=day).count();queued=0
    for offer in sorted((o for o in offers if _wanted(o)),key=lambda o:o.eligibility!='apta'):
        if queued>=room:break
        try:
            with transaction.atomic():
                ConnectorAccount.objects.select_for_update().get(pk=account.pk)
                app,created=JobApplication.objects.get_or_create(account=account,offer=offer,
                    defaults={'channel':'linkedin','resume':resume,'form':{'browser':True},'stop_reason':WAITING})
                if not created:continue
            queued+=1
        except (Conflict,PermissionDenied):continue
    if queued:audit(None,'employment.applications_auto_prepared',account.pk,count=queued)
    return queued


def _enqueue_send(user,app):
    import hashlib
    import json
    import uuid
    from .jobs import enqueue_operation
    signature=hashlib.sha256(json.dumps([app.form,app.answers,str(app.resume_id),str(app.approved_at),
                                         _snapshot(miembros.member_for_account(app.account))[1]],sort_keys=True).encode()).hexdigest()
    job=enqueue_operation(user,'send_job_application',{'account':str(app.account_id),'application':str(app.pk)},
        request_id=uuid.uuid5(uuid.NAMESPACE_URL,f'send-job-application:{app.pk}:{signature}'))[0]
    # Only a new explicit enqueue resumes a stopped run; the worker never retries a write.
    if job.state=='complete' and not app.sent_at and not app.submit_attempted_at and app.state in ('lista','preparando'):
        job.state='queued';job.finished_at=None;job.result_status='';job.save(update_fields=['state','finished_at','result_status'])
    return job


def agent_mode():
    """The member's decision of 2026-12-19: a general agent (navegador/agente.py) fills and sends the Easy Apply form on
    its own judgement, instead of the fixed steps that broke on every variant of the page. POSTULACIONES_AGENTE=true."""
    return os.environ.get('POSTULACIONES_AGENTE','false').strip().lower()=='true'


AGENT_ASKS=(15,52)  # seconds between asks, and how many: the service gives its agent ten minutes


def _send_with_agent(app,user,member,facts,versions,offer,connector,sleep=None):
    """Only what the page shows counts as sent (the service checks it); a send the agent reports and LinkedIn does not
    show is kept as uncertain and never repeated. What it answered is stored as it reports it."""
    import time
    from . import respuestas_empleo as answers
    sleep=sleep or time.sleep;job=app.offer.external_id
    data={'candidato':{k:answers.fact_text(v) for k,v in facts.items()},'oferta':offer,'curriculum':app.resume.name}
    session=connector.application_agent(job,data)['session'];result={'state':'corriendo'}
    for _ in range(AGENT_ASKS[1]):
        sleep(AGENT_ASKS[0])
        result=connector.application_agent_status(job,session)
        if result.get('state')!='corriendo':break
    state=result.get('state');reason=str(result.get('reason') or '')[:800]
    given=[{'text':str(a.get('question',''))[:500],'answer':str(a.get('answer',''))[:2000],'kind':'text','source':'agente'}
           for a in result.get('answers') or [] if isinstance(a,dict)]
    app.form=dict(app.form,browser=True,engine='agente',steps=result.get('steps'))
    if given:app.answers=given
    if state=='enviada':
        now=timezone.now();app.submit_attempted_at=now;app.sent_at=now;app.state='enviada';app.stop_reason='';app.pending_questions=[]
        app.sent_snapshot={'curriculum':{'id':str(app.resume_id),'nombre':app.resume.name,'archivo':app.resume.file.name},
                           'respuestas':given,'memory_versions':versions,'confirmacion':'Solicitud enviada','motor':'agente'}
        app.save();JobOffer.objects.filter(pk=app.offer_id).update(status='postulada')
        audit(user,'employment.application_sent',app.pk)
        from .notificaciones import avisar
        transaction.on_commit(lambda:avisar('job_application_sent','Postulación enviada',
            f'{app.offer.title} · {app.offer.company}',ref=f'postulacion:{app.pk}',member=member))
        return app.state
    if state in ('incierta','corriendo'):
        app.submit_attempted_at=timezone.now()
        return _send_stop(app,'El envío pudo haber salido; revisa LinkedIn a mano. No se repetirá automáticamente.')
    if state=='descartar':
        JobOffer.objects.filter(pk=app.offer_id).update(status='descartada')
        return _send_stop(app,'No se envió: '+(reason or 'el formulario exige algo que no tienes.'),'descartada')
    if state=='miembro':
        return _send_stop(app,'Este formulario pide textos tuyos, sin IA; lo demás quedó respondido: '+reason)
    return _send_stop(app,'El agente no completó el formulario: '+(reason or 'sin motivo.'))


def _send_stop(app,reason,state=None):
    app.stop_reason=reason
    if state:app.state=state
    app.save()
    if state=='lista' and not app.approved_at:  # her turn: tell 02 (push only; the application itself is the record)
        from .notificaciones import empujar
        member=miembros.member_for_account(app.account);title=f'{app.offer.title} · {app.offer.company}'[:200];pk=app.pk
        transaction.on_commit(lambda:empujar('job_application_ready','Postulación lista: falta tu visto bueno',title,
                                             f'/postulaciones/{pk}',f'0ff1ce-job_application_ready',member=member,app='empleo'))
    return app.state


def _send_guard(app):
    from . import operador
    if not sending_enabled(app.account,app.channel):return 'El envío de postulaciones está apagado para esta cuenta.'
    if app.account.paused or operador.globally_paused():return 'La cuenta o la máquina está en pausa.'
    member=miembros.member_for_account(app.account)
    if not member or not member.active:return 'El miembro de esta cuenta está inactivo.'
    if app.sent_at or app.offer.status=='postulada':return 'Esta oferta ya tiene una postulación enviada; no se repite.'
    if app.submit_attempted_at:return 'Ya se intentó enviar esta oferta; revisa el resultado a mano, no se repite.'
    if app.state not in ('preparando','esperando_miembro','lista'):return 'Esta postulación está cerrada.'
    if app.offer.first_seen_at<timezone.now()-timedelta(days=3):return 'La oferta se vio por primera vez hace más de 3 días.'
    if app.offer.eligibility=='no_apta':return 'La oferta no es apta; no se puede postular.'
    if app.channel not in ('linkedin','externa') or app.channel=='linkedin' and app.offer.apply_kind=='externa':
        return 'El canal de la postulación no corresponde al enlace de la oferta.'
    if app.channel=='externa':
        from .externo_client import host
        try:host(app.offer.apply_url)
        except ValueError:return 'La oferta no tiene un enlace externo HTTPS permitido.'
    if app.offer.account_id!=app.account_id or app.resume_id and app.resume.account_id!=app.account_id:
        return 'La oferta y el currículum deben pertenecer a esta cuenta.'
    if not app.resume_id:return 'Selecciona el currículum de esta postulación antes de abrir la solicitud.'
    if app.channel=='linkedin' and not ofertas.JOB_ID.fullmatch(app.offer.external_id):return 'La oferta no tiene un identificador válido de LinkedIn.'
    used=JobApplication.objects.filter(account=app.account).filter(
        Q(submit_attempted_at__gte=timezone.now()-timedelta(days=1)) | Q(sent_at__gte=timezone.now()-timedelta(days=1))).count()
    if used>=daily_cap():return f'Se alcanzó el tope diario de {daily_cap()} postulaciones de esta cuenta.'
    return ''


def _phone(q):
    import re
    return q.native_type=='tel' or q.kind=='text' and bool(re.search(r'phone|tel[eé]fono|celular|m[oó]vil',q.text,re.I))


def _country_code(q):
    import re
    return q.kind=='select' and bool(re.search(r'c[oó]digo del pa[ií]s|country code',q.text,re.I))


def _split_phone(phone,options):
    """OBSERVED 2026-12-15: LinkedIn asks the telephone in two controls, a list «País (+NN)» and the national number.
    The confirmed telephone «+57 315 237 1666» answers both: (national digits, the one option of its code). Without an
    international prefix, or without exactly one option for it, the telephone stays whole and the list is asked."""
    import re
    m=re.fullmatch(r'\+(\d{1,3})[ .-]+(.+)',phone.strip())
    if not m:return phone,None
    matches=[o for o in options if re.search(rf'\(\+{m.group(1)}\)\s*$',o)]
    national=re.sub(r'\D','',m.group(2))
    return (national,matches[0]) if len(matches)==1 and len(national)>=6 else (phone,None)


def _ask_send(app,page,rows,member):
    from . import preguntas, respuestas_empleo as answers
    from .models import TeamQuestion
    pending=[];refs=list(app.form.get('question_refs',[]));declined=False;answered=False
    for q,row in sorted(zip(page.questions,rows),key=lambda pair:answers.question_key(pair[0])):
        if row['answer']!='preguntar':continue
        key='empleo.telefono' if _phone(q) else answers.question_key(q)
        question=preguntas.ask('postulaciones',q.text,
            f'Para postular a {app.offer.title} · {app.offer.company}. {app.offer.url}',key,
            answer_type='number' if q.kind=='number' else 'choice' if q.kind in ('select','radio','checkbox') else 'text',
            options=['true','false'] if q.kind=='checkbox' else q.options,
            deadline=app.offer.first_seen_at+timedelta(days=3),origin=f'postulacion:{app.pk}',member=member,confirm_known=True,
            proposal=row.pop('proposal',''))
        if question is None:question=miembros.own(TeamQuestion.objects.filter(memory_key=key),member).order_by('-created_at').first()
        if question:
            question=TeamQuestion.objects.select_for_update().get(pk=question.pk)
            ref=str(question.pk)
            if ref not in refs:refs.append(ref)
            if question.state=='open':pending.append(ref)
            elif question.state in ('declined','withdrawn'):declined=True
            elif question.state=='answered':
                if key in _snapshot(member)[0]:answered=True
                else:declined=True
        else:declined=True  # a retired fact cannot be asked again or silently reused
    app.form=dict(app.form,question_refs=refs);app.pending_questions=list(dict.fromkeys(pending));app.approved_at=None
    if answered and not pending and not declined:
        _send_stop(app,'La respuesta llegó durante la preparación; se verificará de nuevo.','preparando')
        _enqueue_send(member.user,app)
        return app.state
    if declined:JobOffer.objects.filter(pk=app.offer_id).update(status='descartada')
    return _send_stop(app,'No se puede usar una respuesta rechazada o retirada por el miembro.' if declined else 'Faltan tus respuestas para esta solicitud.',
                      'descartada' if declined else 'esperando_miembro')


def _review_matches(html,bank):
    """Fail closed until the review exposes every label/value pair, not mere substring matches.
    ASSUMED accessible definition-list representation, covered by local fixtures only. Its real shape
    has not been observed; other layouts cannot authorize a send. Native read-only controls also count.
    """
    from .formularios_empleo import Tree,read_form
    from . import respuestas_empleo as answers
    tree=Tree();tree.feed(html);pairs=[]
    for node in tree.root.walk():
        if node.tag!='dt':continue
        siblings=[n for n in node.parent.children if hasattr(n,'tag')]
        index=siblings.index(node)
        if index+1<len(siblings) and siblings[index+1].tag=='dd':pairs.append((node.text(),siblings[index+1].text()))
    page=read_form(html)
    for q in page.questions:
        if not answers.follow_company(q) and q.kind!='file':pairs.append((q.text,_observed(q.prefilled)))
    expected=[(r['text'],r['answer']) for r in bank.values() if r['kind']!='file' and r['source']!='regla:no_seguir_empresa']
    # A duplicate label cannot prove which question's answer is being reviewed.
    if not expected or len({k for k,v in expected})!=len(expected):return False
    if sorted(pairs)==sorted(expected):return True
    return _review_shown(tree,bank)


def _review_shown(tree,bank):
    """OBSERVED 2026-12-19, the real review page: under each section, one block per answer holding exactly two <p>, the
    question (without its asterisk) and the value; the résumé is shown by its file name alone; the telephone's country
    code and an answer left blank are not shown. Every pair shown must be an answer of ours with that very value, every
    answer of ours must be shown unless it is one of those two, and the résumé's name must be on the page."""
    def plain(text):return ' '.join(str(text).replace('*',' ').split()).casefold()
    shown={};texts=set()
    for node in tree.root.walk():
        if not hasattr(node,'tag'):continue
        kids=[n for n in node.children if hasattr(n,'tag')]
        if [n.tag for n in kids]==['p','p']:
            label=plain(kids[0].text())
            if label in shown:return False
            shown[label]=' '.join(kids[1].text().split())
        if node.tag in ('p','span'):texts.add(' '.join(node.text().split()))
    if not shown:return False
    rows={plain(r['text']):r for r in bank.values() if r['kind']!='file' and r['source']!='regla:no_seguir_empresa'}
    if any(label not in rows or ' '.join(rows[label]['answer'].split())!=value for label,value in shown.items()):return False
    for label,row in rows.items():
        if label in shown:continue
        if row['kind']=='radio' and str(row['source']).startswith('curriculum:'):
            if row['answer'] not in texts:return False
        elif row['answer']!='' and not (row['kind']=='select' and row['source']=='empleo.telefono'):return False
    return True


def _observed(value):
    return 'true' if value is True else 'false' if value is False else str(value if value is not None else '')


@transaction.atomic
def send(application,user=None,connector=None,externo_client=None):
    """One account lock covers preparation, approval check and submit. The service also holds a session
    and a permanent per-offer tombstone: even a DB rollback/crash after the click cannot send it twice.
    """
    import re
    from copy import deepcopy
    from . import respuestas_empleo as answers, operador
    from .connectors import get_connector,ConnectorError,ConnectorUncertain
    from .formularios_empleo import read_form
    from .permissions import require
    initial=JobApplication.objects.select_related('account').get(pk=getattr(application,'pk',application))
    member=miembros.member_for_account(initial.account);user=user or (member.user if member else None)
    # An inactive member owns no account any more: that is a stop with its reason, not a permission error.
    if not member or not member.active:return _send_stop(initial,'El miembro de esta cuenta está inactivo.')
    for permission in ('operate_linkedin','run_agents','use_paid_providers','execute_actions'):require(user,permission)
    _owned(user,initial.account)
    account=ConnectorAccount.objects.select_for_update().get(pk=initial.account_id)
    app=JobApplication.objects.select_for_update(of=('self',)).select_related('account','offer','resume').get(pk=initial.pk)
    app.account=account
    reason=_send_guard(app)
    if reason:return _send_stop(app,reason)
    if app.pending_questions:return _send_stop(app,'Faltan tus respuestas para esta solicitud.','esperando_miembro')
    facts,versions=_snapshot(member);approved=app.state=='lista' and bool(app.approved_at)
    if approved and app.form.get('memory_versions')!=versions:
        app.approved_at=None
        return _send_stop(app,'La memoria cambió; prepara y aprueba de nuevo la solicitud.','preparando')
    stored=deepcopy(app.form.get('answer_bank',{}));bank={};seen=set();session=None;submitted=False
    offer={'titulo':app.offer.title,'empresa':app.offer.company,'descripcion':app.offer.description[:12000]}
    # Capture the opt-out once for this run. It cannot remove freshness, cap, provenance or review checks.
    autonomous=os.environ.get('POSTULACIONES_SIN_APROBACION','false').strip().lower()=='true'
    if app.channel=='externa':
        from . import postulaciones_externas
        return postulaciones_externas.send(app,user,member,facts,versions,approved,autonomous,externo_client)
    try:
        connector=connector or get_connector(account)
        if agent_mode() and autonomous and not approved:
            return _send_with_agent(app,user,member,facts,versions,offer,connector)
        result=connector.application_open(app.offer.external_id);session=result['session']
        total=None;phone_seen=False;resume_seen=False
        for number in range(1,21):
            if result.get('errors'):return _send_stop(app,'LinkedIn muestra errores de validación: '+'; '.join(result['errors'])[:800])
            page=read_form(result['html'])
            if page.page!=number or not page.total or not number<=page.total<=20 or total is not None and total!=page.total:
                return _send_stop(app,'El formulario no sigue el progreso esperado.')
            total=page.total;review=number==total
            if review and 'Enviar solicitud' not in page.buttons:return _send_stop(app,'No se reconoce la revisión final.')
            proposed=[answers.ask_answer(q) for q in page.questions] if approved else answers.answer_form(page,facts,offer)
            candidates=[dict(stored[answers.question_key(q)],question=q.id) if answers.question_key(q) in stored else row
                        for q,row in zip(page.questions,proposed)]
            rows=answers.verify(page,candidates,facts,offer)
            if not approved:rows=answers.propose(page,rows,facts,offer)
            if not approved:  # the member's standing order: what is still open is answered with judgment, not asked
                rows=answers.decide(page,rows,facts,offer,skip={q.id for q in page.questions if _phone(q) or _country_code(q) or re_resume(q.text)})
            for q,row in zip(page.questions,rows):  # an optional free text nobody can answer goes blank: it is not a
                # reason to close the form and ask (a «Cover letter» closed the first real one, 2026-12-18)
                if row['answer']=='preguntar' and not q.required and q.kind=='text' and not row.get('proposal') and not _phone(q):
                    row.update(answer='',source='regla:opcional_en_blanco',certainty=1)
            code=next((x for x in page.questions if _country_code(x)),None)
            for q,row in zip(page.questions,rows):
                key=answers.question_key(q)
                if key in seen:return _send_stop(app,'Una pregunta se repite en varias páginas; requiere revisión.')
                seen.add(key)
                if _phone(q):
                    phone_seen=True;phone=answers.raw_answer(facts.get('empleo.telefono',''))
                    if code is not None:phone=_split_phone(phone,code.options)[0]
                    row.update(answer=phone,source='empleo.telefono',certainty=1) if re.fullmatch(r'[+\d(). -]{6,30}',phone) and len(re.sub(r'\D','',phone))>=6 else row.update(answers.ask_answer(q))
                elif q is code:
                    option=_split_phone(answers.raw_answer(facts.get('empleo.telefono','')),q.options)[1]
                    if option:row.update(answer=option,source='empleo.telefono',certainty=1)
                elif q.kind=='radio' and re_resume(q.text):
                    if q.options.count(app.resume.name)!=1:return _send_stop(app,'El currículum «'+app.resume.name+'» no está entre los guardados en LinkedIn; cargarlo está fuera de esta fase.')
                    resume_seen=True;row.update(answer=app.resume.name,source=f'curriculum:{app.resume.pk}',certainty=1)
                elif q.kind=='file':
                    if not resume_seen:return _send_stop(app,'No hay un currículum guardado con ese nombre; cargar archivos está fuera de esta fase.')
                    row.update(answer='',source='regla:curriculum_guardado',certainty=1)
                elif approved and key not in stored and not answers.follow_company(q):row.update(answers.ask_answer(q))
                bank[key]={**row,'key':key,'text':q.text,'kind':q.kind}
            kept={**stored,**bank}  # an interrupted walk must not erase prepared answers on later pages
            app.form=dict(app.form,browser=True,answer_bank=kept,memory_versions=versions)
            app.answers=list(kept.values());app.save()
            if any(r['answer']=='preguntar' for r in rows):
                discarded=connector.application_discard(app.offer.external_id,session)
                if discarded.get('discarded') is not True:raise ValueError('No se confirmó el descarte.')
                session=None
                return _ask_send(app,page,rows,member)
            # An approved replay may only submit the exact answers and résumé the member reviewed.
            if approved and any(key not in stored or any(bank[key][f]!=stored[key][f] for f in ('answer','source'))
                                for key in bank if bank[key]['kind']!='file'):
                app.approved_at=None
                return _send_stop(app,'Las respuestas cambiaron; prepara y aprueba de nuevo la solicitud.','preparando')
            values={q.id:(row['answer']=='true' if q.kind=='checkbox' else row['answer']) for q,row in zip(page.questions,rows) if q.kind!='file'}
            result=connector.application_fill(app.offer.external_id,session,values)
            if result.get('errors'):return _send_stop(app,'LinkedIn muestra errores de validación: '+'; '.join(result['errors'])[:800])
            reread=read_form(result['html']);actual={q.id:_observed(q.prefilled) for q in reread.questions}
            if reread.page!=number or reread.total!=total or any(actual.get(k)!=_observed(v) for k,v in values.items()):
                return _send_stop(app,'Los valores del formulario no coinciden con las respuestas verificadas.')
            if not review:
                result=connector.application_advance(app.offer.external_id,session);continue
            follow=[q for q in reread.questions if answers.follow_company(q)]
            if len(follow)!=1 or follow[0].prefilled is not False:return _send_stop(app,'No se pudo desmarcar seguir a la empresa.')
            if not phone_seen or not resume_seen:return _send_stop(app,'No se verificaron el teléfono confirmado y el currículum de esta solicitud.')
            if not _review_matches(result['html'],bank):return _send_stop(app,'No se pudo comprobar que el resumen final coincide exactamente con las respuestas guardadas.')
            app.form=dict(app.form,answer_bank=bank);app.answers=list(bank.values())
            if approved and set(bank)!=set(stored):
                app.approved_at=None
                return _send_stop(app,'El formulario cambió desde la aprobación; revisa de nuevo la solicitud.','lista')
            if _snapshot(member)[1]!=versions:
                app.approved_at=None
                return _send_stop(app,'La memoria cambió durante la solicitud; vuelve a prepararla.','preparando')
            app.offer.refresh_from_db()  # eligibility can change while the member's pages are being filled
            reason=_send_guard(app)
            if reason:return _send_stop(app,reason)
            app.state='lista';app.stop_reason='';app.save()
            if not (approved and app.approved_at) and not autonomous:
                return _send_stop(app,'La solicitud está lista y espera tu aprobación.','lista')
            app.submit_attempted_at=timezone.now()
            app.sent_snapshot={'curriculum':{'id':str(app.resume_id),'nombre':app.resume.name,'archivo':app.resume.file.name},
                               'respuestas':deepcopy(app.answers),'memory_versions':versions}
            app.save()  # service tombstone is the crash-safe backstop if this transaction never commits
            confirmation=connector.application_submit(app.offer.external_id,session)
            if not isinstance(confirmation.get('confirmation'),str) or not confirmation['confirmation'].strip():
                raise ConnectorUncertain('No se observó una confirmación de envío; revisa LinkedIn a mano.')
            submitted=True;app.state='enviada';app.sent_at=timezone.now();app.stop_reason='';app.pending_questions=[]
            app.sent_snapshot['confirmacion']=confirmation['confirmation'];app.save()
            JobOffer.objects.filter(pk=app.offer_id).update(status='postulada')
            audit(user,'employment.application_sent',app.pk)
            from .notificaciones import avisar
            transaction.on_commit(lambda:avisar('job_application_sent','Postulación enviada',
                f'{app.offer.title} · {app.offer.company}',ref=f'postulacion:{app.pk}',member=member))
            return app.state
        return _send_stop(app,'La solicitud superó el máximo de páginas permitido.')
    except ConnectorUncertain:
        return _send_stop(app,'El envío pudo haber salido; revisa LinkedIn a mano. No se repetirá automáticamente.')
    except ConnectorError as exc:
        # ConnectorError proves no write was applied; only ConnectorUncertain retains the attempt reservation.
        if app.submit_attempted_at:app.submit_attempted_at=None;app.sent_snapshot={}
        if exc.pause:operador.set_account_pause(account,'Postulaciones detenidas por el proveedor: '+str(exc))
        if exc.kind=='budget' and not session:return _send_stop(app,WAITING+' '+str(exc))  # nothing was opened: it waits
        return _send_stop(app,'Se detuvo la solicitud: '+str(exc))
    except Exception:
        return _send_stop(app,'No se reconoció el estado de la solicitud; se detuvo sin reintentar el envío.')
    finally:
        if session and not submitted:
            try:connector.application_discard(app.offer.external_id,session)
            except Exception:
                app.stop_reason=(app.stop_reason+' '+UNCLOSED+'; revisa LinkedIn a mano.').strip();app.save()


def job_stopped(job,reason):
    """Keep a private Spanish reason even when worker permissions/member gates stop before send()."""
    import uuid
    try:identifier=uuid.UUID(str((job.params or {}).get('application')))
    except (TypeError,ValueError,AttributeError):return
    JobApplication.objects.filter(pk=identifier,account__member__user=job.owner,sent_at__isnull=True).update(stop_reason=reason)

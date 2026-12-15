"""Private application records; no browser execution or external submission in phases 1–2."""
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
    if app.sent_at:raise Conflict('La postulación ya se envió; conserva su historial.')
    if decision=='aprobar':
        if app.state!=JobApplication.State.READY or app.pending_questions:raise Conflict('La postulación aún no está lista.')
        if app.form.get('memory_versions')!=_snapshot(miembros.member_for_account(app.account))[1]:
            raise Conflict('La memoria cambió; prepara y verifica de nuevo las respuestas antes de aprobar.')
        app.approved_at=app.approved_at or timezone.now()
    elif decision=='descartar':
        app.state=JobApplication.State.DISCARDED;app.stop_reason='Descartada por el miembro.';app.pending_questions=[]
        JobOffer.objects.filter(pk=app.offer_id).update(status='descartada')
    else:raise ValueError('Decisión inválida.')
    app.save();audit(user,'employment.application_decided',app.pk,decision=decision)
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
    rows=answers.verify(page,answers.answer_form(page,facts,offer),facts,offer)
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
            origin=f'postulacion:{app.pk}',member=member)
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

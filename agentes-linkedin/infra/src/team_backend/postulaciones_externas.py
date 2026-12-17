"""External orchestration under postulaciones.send's account lock. Reuses the verified answer/member-question flow."""
import base64
import re
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
from django.db import transaction
from django.utils import timezone
from . import externo_client, miembros, respuestas_empleo as answers
from .formularios_empleo import FormPage, Question
from .jobs import audit
from .models import JobOffer


VIEW_OPEN='El formulario está lleno: falta que pases la verificación del sitio y lo envíes tú.'


def view(app):
    """The open remote view of an application (its deadline), or None."""
    from datetime import datetime
    try:until=datetime.fromisoformat(app.form.get('external_view',{}).get('until',''))
    except (ValueError,TypeError,AttributeError):return None
    return until


def refresh(application,user=None,client=None):
    """Ask the service how an assisted run ended and record it: sent on the site's confirmation, an attempt that may
    have left (never repeated), or nothing sent (the approval stands and the view can be opened again)."""
    from . import postulaciones as flow
    from .models import JobApplication
    if not application.form.get('external_view'):return application
    try:result=(client or externo_client.Client()).status(str(application.pk))
    except Exception:return application  # the service does not answer: nothing is known, nothing changes
    if result is not None and result['state']=='verificacion':return application
    with transaction.atomic():
        app=JobApplication.objects.select_for_update(of=('self',)).select_related('offer','account','resume').get(pk=application.pk)
        if not app.form.get('external_view'):return app
        app.form.pop('external_view',None);member=miembros.member_for_account(app.account)
        runs=list(app.form.get('external_runs',[]))
        runs.append({'purpose':'job-application-assisted',**{k:(result or {}).get(k) for k in ('state','engine','steps','attempted','reason')}})
        app.form['external_runs']=runs
        if result is None or not result['attempted']:
            flow._send_stop(app,(result or {}).get('reason') or 'La verificación se cerró sin enviar; puedes abrirla de nuevo.');return app
        app.submit_attempted_at=app.submit_attempted_at or timezone.now()
        app.sent_snapshot={'curriculum':{'id':str(app.resume_id),'nombre':app.resume.name} if app.resume_id else {},
                           'respuestas':deepcopy(app.answers),'memory_versions':app.form.get('memory_versions',{})}
        confirmed=result['state']=='enviada' and result.get('confirmation')
        try:confirmed=confirmed and externo_client.host(result.get('confirmation_url',''))in app.form.get('allowed_domains',[])
        except ValueError:confirmed=False
        if not confirmed:
            flow._send_stop(app,'El envío pudo haber salido; revisa el sitio del empleador. No se repetirá.');return app
        app.state='enviada';app.sent_at=timezone.now();app.stop_reason='';app.pending_questions=[]
        app.sent_snapshot.update(confirmacion=result['confirmation'],url=result['confirmation_url'],campos=result['fields'])
        app.save();JobOffer.objects.filter(pk=app.offer_id).update(status='postulada')
        audit(user,'employment.application_sent',app.pk,channel='externa',asistida=True)
        from .notificaciones import avisar
        title=f'{app.offer.title} · {app.offer.company}';pk=app.pk
        transaction.on_commit(lambda:avisar('job_application_sent','Postulación enviada',title,ref=f'postulacion:{pk}',member=member))
        return app


def view_action(user,application,action,client=None):
    """«abrir»: fill the form again and leave it open (an approved application of a site with a human check, without
    an attempt). «cancelar»: close the open view; nothing is sent."""
    from . import postulaciones as flow
    from .exceptions import Conflict
    app=refresh(application,user,client)
    if action=='cancelar':
        if app.form.get('external_view'):
            (client or externo_client.Client()).cancel(str(app.pk))
        return app
    if app.sent_at or app.submit_attempted_at:raise Conflict('La postulación ya se envió o tuvo un intento.')
    if app.state!='lista' or not app.approved_at or not app.form.get('external_captcha'):raise Conflict('Esta postulación no espera una verificación.')
    if not app.form.get('external_view'):flow._enqueue_send(user,app)
    return app


def send(app,user,member,facts,versions,approved,autonomous,client=None):
    from . import postulaciones as flow
    app.form=dict(app.form,browser=True,external=True,memory_versions=versions)
    phone=answers.raw_answer(facts.get('empleo.telefono',''))
    if not re.fullmatch(r'[+\d(). -]{6,30}',phone) or len(re.sub(r'\D','',phone))<6:
        q=Question('phone','Teléfono de contacto','text',native_type='tel')
        return flow._ask_send(app,FormPage([q]),[answers.ask_answer(q)],member)
    # Reverify the whole stored bank against current confirmed memory, never just its claimed source name.
    bank=app.form.get('answer_bank',{})
    if bank:
        page=FormPage.from_payload({'questions':[dict(r,id=k) for k,r in bank.items()]})
        candidates=[dict(bank[q.id],question=q.id,certainty=1) for q in page.questions]
        offer={'titulo':app.offer.title,'empresa':app.offer.company,'descripcion':app.offer.description[:12000]}
        verified=answers.verify(page,candidates,facts,offer)
        for q,row in zip(page.questions,verified):
            if flow._phone(q):row.update(answer=phone,source='empleo.telefono',certainty=1)
            if row['answer']=='preguntar':return flow._ask_send(app,page,verified,member)
            bank[q.id]=dict(bank[q.id],**row)
    app.form['answer_bank']=bank;app.answers=list(bank.values());app.save()
    attempted=False
    try:
        client=client or externo_client.Client()
        domains=client.domains(app.offer.apply_url)
        if app.form.get('apply_url') not in (None,app.offer.apply_url) or app.form.get('allowed_domains') not in (None,domains):
            app.approved_at=None;app.form.pop('external_review',None)
            app.form.update(apply_url=app.offer.apply_url,allowed_domains=domains)
            return flow._send_stop(app,'Cambió el enlace o sus dominios; prepara y aprueba de nuevo.','preparando')
        app.form.update(apply_url=app.offer.apply_url,allowed_domains=domains)
        with app.resume.file.open('rb') as f:data=f.read(flow.MAX_RESUME_BYTES+1)
        if not 0<len(data)<flow.MAX_RESUME_BYTES:return flow._send_stop(app,'El currículum está vacío o supera el tamaño permitido.')
        filename=Path(app.resume.name).name
        if Path(filename).suffix.lower() not in flow.RESUME_TYPES:filename='curriculum'+Path(app.resume.file.name).suffix.lower()
        # Approval is bound to the service's exact review (question shapes, values, sources, file and URL).
        permitted=autonomous or approved and bool(app.form.get('external_review'))
        app.offer.refresh_from_db()
        reason=flow._send_guard(app)
        if reason:return flow._send_stop(app,reason)
        if flow._snapshot(member)[1]!=versions:
            app.approved_at=None;return flow._send_stop(app,'La memoria cambió; prepara de nuevo la solicitud.','preparando')
        # A site with a human check: the service fills the form and leaves it open; the member passes the check and sends
        # in the remote view. Nothing is sent here, so there is no attempt until the service says there was one.
        assisted=bool(permitted and app.form.get('external_captcha'))
        if app.form.get('external_view'):return flow._send_stop(app,VIEW_OPEN)
        if permitted and not assisted:
            app.submit_attempted_at=timezone.now();attempted=True
            app.sent_snapshot={'curriculum':{'id':str(app.resume_id),'nombre':app.resume.name},
                               'respuestas':deepcopy(app.answers),'memory_versions':versions}
        app.save()
        result=client.run({'application_id':str(app.pk),'apply_url':app.offer.apply_url,'allowed_domains':domains,
            'answers':bank,'member':{'phone':{'answer':phone,'source':'empleo.telefono'}},
            'resume':{'name':filename,'base64':base64.b64encode(data).decode()},'approved':bool(permitted),'assisted':assisted,
            'expires_at':min(app.offer.first_seen_at+timedelta(days=3),timezone.now()+timedelta(seconds=180)).isoformat(),
            'review':app.form.get('external_review','') if approved else ''})
        # Save direct model reporting separately: it never pretends to be a knowledge.providers budget debit.
        runs=list(app.form.get('external_runs',[]))
        runs.append({'purpose':'job-application-external',**{k:result.get(k) for k in ('state','engine','steps','usage','cost','attempted','reason')}})
        app.form['external_runs']=runs
        if result.get('attempted') is False:
            app.submit_attempted_at=None;app.sent_snapshot={};attempted=False
        elif result.get('attempted') is True:
            app.submit_attempted_at=app.submit_attempted_at or timezone.now();attempted=True
        else:raise ValueError('No se confirmó el intento.')
        if result.get('busy'):return flow._send_stop(app,'Hay otra verificación abierta; inténtalo de nuevo en unos minutos.')
        if result['state']=='verificacion':
            if not assisted or attempted:raise ValueError('Verificación inesperada.')
            app.form['external_view']={'until':(timezone.now()+timedelta(seconds=int(result.get('seconds_left') or 0))).isoformat()}
            flow._send_stop(app,VIEW_OPEN)
            from .notificaciones import empujar
            title=f'{app.offer.title} · {app.offer.company}'[:200];pk=app.pk
            transaction.on_commit(lambda:empujar('job_application_ready','Postulación: falta tu verificación',title,
                                                 f'/postulaciones/{pk}','0ff1ce-job_application_ready',member=member,app='empleo'))
            return app.state
        if result['state']=='enviada':
            if not permitted or not attempted or not result.get('confirmation') or externo_client.host(result.get('confirmation_url','')) not in domains:
                raise ValueError('Confirmación inválida.')
            app.state='enviada';app.sent_at=timezone.now();app.stop_reason='';app.pending_questions=[]
            app.sent_snapshot.update(confirmacion=result['confirmation'],url=result['confirmation_url'],campos=result['fields'])
            app.save();JobOffer.objects.filter(pk=app.offer_id).update(status='postulada')
            audit(user,'employment.application_sent',app.pk,channel='externa')
            from .notificaciones import avisar
            transaction.on_commit(lambda:avisar('job_application_sent','Postulación enviada',
                f'{app.offer.title} · {app.offer.company}',ref=f'postulacion:{app.pk}',member=member))
            return app.state
        if attempted:return flow._send_stop(app,'El envío pudo haber salido; revisa el sitio del empleador. No se repetirá.')
        if result['state']=='preguntas':
            page=FormPage.from_payload({'questions':[dict(q,id=str(i)) for i,q in enumerate(result['questions'])]})
            if not page.questions:raise ValueError('No llegaron preguntas.')
            proposed=answers.answer_form(page,facts,{'titulo':app.offer.title,'empresa':app.offer.company})
            rows=answers.verify(page,proposed,facts,{'titulo':app.offer.title,'empresa':app.offer.company})
            if not approved:rows=answers.propose(page,rows,facts,{'titulo':app.offer.title,'empresa':app.offer.company,'descripcion':app.offer.description[:12000]})
            app.approved_at=None;app.form.pop('external_review',None)
            previous=deepcopy(bank)
            for q,row in zip(page.questions,rows):
                if flow._phone(q):row.update(answer=phone,source='empleo.telefono',certainty=1)
                if row['answer']!='preguntar':bank[answers.question_key(q)]={**row,'text':q.text,'kind':q.kind,'options':q.options,'native_type':q.native_type}
            app.form['answer_bank']=bank;app.answers=list(bank.values());app.save()
            if any(r['answer']=='preguntar' for r in rows):return flow._ask_send(app,page,rows,member)
            stable=lambda rows:{k:{f:r.get(f) for f in ('text','kind','options','answer','source')} for k,r in rows.items()}
            if stable(bank)==stable(previous):
                return flow._send_stop(app,'El servicio repitió preguntas ya verificadas; no avanzó y requiere revisión.','preparando')
            flow._send_stop(app,'Se verificaron las respuestas; se retomará el formulario.','preparando')
            flow._enqueue_send(user,app);return app.state
        if result['state']=='lista_para_enviar':
            if not re.fullmatch(r'[0-9a-f]{64}',result.get('review','')):raise ValueError('Falta el resumen verificado.')
            app.form.update(external_review=result['review'],external_fields=result['fields'],external_captcha=bool(result.get('captcha')))
            app.approved_at=None
            return flow._send_stop(app,result.get('reason') or 'La solicitud está lista y espera tu aprobación.','lista')
        return flow._send_stop(app,result.get('reason') or 'La página externa requiere revisión manual.')
    except Exception:
        return flow._send_stop(app,'El envío pudo haber salido; revisa el sitio del empleador. No se repetirá.' if attempted else
                               'No se pudo completar la página externa; revisa el enlace, servicio y currículum.')

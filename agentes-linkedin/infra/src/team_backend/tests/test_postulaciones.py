"""Private employment API and automatic answer resumption, with a frozen clock and synthetic member facts."""
import io
import json
import os
import tempfile
import uuid
import zipfile
from datetime import datetime, timedelta, timezone as utc
from pathlib import Path
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIClient
from knowledge import db, memory
from team_backend import capturas, hechos, jobs, postulaciones, preguntas, respuestas_empleo
from team_backend.formularios_empleo import FormPage, Question
from team_backend.models import Capture, ConnectorAccount, Interview, Job, JobApplication, JobOffer, Member, Organization, Resume, TeamQuestion
from team_backend.tests.test_operador import OperatorBase

NOW=datetime(2026,12,15,15,0,tzinfo=utc.utc)
PDF=b'%PDF-1.7\nSynthetic resume\n%%EOF\n'


def pdf():return SimpleUploadedFile('ejemplo.pdf',PDF,content_type='application/pdf')

def docx():
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        z.writestr('[Content_Types].xml','<Types><Override ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>')
    return SimpleUploadedFile('ejemplo.docx',out.getvalue(),content_type=postulaciones.RESUME_TYPES['.docx'])

class ResumeValidationTests(SimpleTestCase):
    def test_accepts_sniffed_pdf_doc_and_docx(self):
        word=bytes.fromhex('d0cf11e0a1b11ae1')+b'\x00'*504+'WordDocument'.encode('utf-16le')
        for upload,ext in ((pdf(),'.pdf'),(docx(),'.docx'),(SimpleUploadedFile('e.doc',word,content_type='application/msword'),'.doc')):
            self.assertEqual(postulaciones.check_resume(upload)[1],ext);self.assertEqual(upload.tell(),0)

    def test_rejects_mime_spoofs_non_word_archives_empty_and_limit(self):
        uploads=[SimpleUploadedFile('e.pdf',b'<html>secret</html>',content_type='application/pdf'),
                 SimpleUploadedFile('e.pdf',PDF,content_type='text/html'),
                 SimpleUploadedFile('e.pdf',b'',content_type='application/pdf'),
                 SimpleUploadedFile('e.pdf',b'x'*postulaciones.MAX_RESUME_BYTES,content_type='application/pdf'),
                 SimpleUploadedFile('e.doc',bytes.fromhex('d0cf11e0a1b11ae1'),content_type='application/msword'),
                 SimpleUploadedFile('e.docx',b'PKinvalid',content_type=postulaciones.RESUME_TYPES['.docx'])]
        for upload in uploads:
            with self.subTest(name=upload.name,size=upload.size),self.assertRaises(ValueError):postulaciones.check_resume(upload)

    def test_switch_is_off_by_default_and_allowlist_is_per_account(self):
        with patch.dict(os.environ,{},clear=True):self.assertFalse(postulaciones.enabled())
        allowed=ConnectorAccount(pk=uuid.uuid4());other=ConnectorAccount(pk=uuid.uuid4())
        with patch.dict(os.environ,{'POSTULACIONES_ENABLED':'true','POSTULACIONES_CUENTAS':str(allowed.pk)}):
            self.assertTrue(postulaciones.enabled(allowed));self.assertFalse(postulaciones.enabled(other))


class EmploymentBase(OperatorBase):
    def setUp(self):
        super().setUp()
        self.grant(self.gustavo,'confirm_memory')
        env=patch.dict(os.environ,{'POSTULACIONES_ENABLED':'true','POSTULACIONES_ENVIO_ENABLED':'false','POSTULACIONES_CUENTAS':'','OFERTAS_DIAS_VIGENTES':'3'})
        env.start();self.addCleanup(env.stop)
        clock=patch('django.utils.timezone.now',return_value=NOW);clock.start();self.addCleanup(clock.stop)
        self.media=tempfile.TemporaryDirectory();self.addCleanup(self.media.cleanup)
        settings=override_settings(MEDIA_ROOT=self.media.name);settings.enable();self.addCleanup(settings.disable)
        fake=patch('knowledge.providers.claude',return_value={'text':json.dumps({'answers':[]})})
        self.provider=fake.start();self.addCleanup(fake.stop)
        org=Organization.objects.create(name='Organización sintética',slug='ejemplo')
        self.member=Member.objects.create(user=self.gustavo,organization=org,display_name='Ada Ejemplo')
        self.account.member=self.member;self.account.save(update_fields=['member'])
        other=get_user_model().objects.create_user('otra-persona');self.grant(other,'access_knowledge','operate_linkedin','approve_actions')
        self.other=Member.objects.create(user=other,organization=org,display_name='Bea Ejemplo',is_admin=True)
        self.foreign=ConnectorAccount.objects.create(member=self.other,provider='fake',external_account_id='foreign',label='Otra cuenta')
        self.offer=self.new_offer('100')

    def new_offer(self,identifier,**kwargs):
        return JobOffer.objects.create(account=kwargs.pop('account',self.account),external_id=identifier,title='Engineer',
                                       company='Empresa inventada',first_seen_at=kwargs.pop('first_seen_at',NOW),**kwargs)
    def post(self,path,data):return self.human.post('/api/v1/empleo/'+path,data,format='json')
    def upload(self,**kwargs):
        data={'cuenta':str(self.account.pk),'nombre':'CV de ejemplo.pdf','idioma':'en','archivo':pdf(),
              'cargos':json.dumps(['Engineer']),**kwargs}
        return self.human.post('/api/v1/empleo/curriculums',data,format='multipart')
    def page(self):return FormPage([Question('years','How many years of Python experience?','number',required=True)])
    def prepare(self):
        app,job=postulaciones.queue(self.gustavo,self.offer,self.page())
        jobs.process_one(self.worker);app.refresh_from_db();job.refresh_from_db()
        self.assertEqual(job.state,'complete',job.error)
        return app


class EmploymentApiTests(EmploymentBase):
    def test_the_member_keeps_their_own_tracking_of_an_application_and_moves_its_stage_once_it_is_out(self):
        app=JobApplication.objects.create(account=self.account,offer=self.offer,state='lista')
        track=lambda data,pk=None:self.post(f'postulaciones/{pk or app.pk}/seguimiento',data)
        response=track({'salario_conversado':' 4.000 USD al mes ','notas':'Piden portafolio.'})
        self.assertEqual(response.status_code,200,response.content)
        self.assertEqual(response.json()['seguimiento'],{'salario_conversado':'4.000 USD al mes','proximo_paso':'','notas':'Piden portafolio.','etapa':''})
        # The stage is the member's to move only after the application left; the notes are kept either way.
        self.assertEqual(track({'estado':'oferta'}).status_code,400);app.refresh_from_db();self.assertEqual(app.state,'lista')
        self.assertEqual(track({'estado':'preparando'}).status_code,400)
        JobApplication.objects.filter(pk=app.pk).update(state='enviada')
        response=track({'estado':'oferta','proximo_paso':'Responder antes del viernes'}).json()
        self.assertEqual((response['estado'],response['seguimiento']['proximo_paso'],response['seguimiento']['notas']),
                         ('oferta','Responder antes del viernes','Piden portafolio.'))
        self.assertEqual(self.human.get(f'/api/v1/empleo/postulaciones/{app.pk}').json()['seguimiento']['salario_conversado'],'4.000 USD al mes')
        foreign=JobApplication.objects.create(account=self.foreign,offer=self.new_offer('200',account=self.foreign),state='enviada')
        self.assertEqual(track({'notas':'ajena'},foreign.pk).status_code,404)

    def test_switch_and_human_authentication(self):
        self.assertEqual(self.api.get('/api/v1/empleo/ofertas').status_code,403)
        self.assertIn(APIClient().get('/api/v1/empleo/ofertas').status_code,(401,403))
        with patch.dict(os.environ,{'POSTULACIONES_ENABLED':'false'}):
            self.assertEqual(self.human.get('/api/v1/empleo/ofertas').status_code,404)
            self.assertEqual(self.post('ofertas/'+str(self.offer.pk)+'/decision',{'decision':'guardar'}).status_code,404)
        self.offer.refresh_from_db();self.assertEqual(self.offer.status,'nueva')

    def test_freshness_rank_filters_and_saved_applied_exceptions(self):
        old=self.new_offer('101',first_seen_at=NOW-timedelta(days=3,seconds=1),eligibility='apta')
        saved=self.new_offer('102',first_seen_at=NOW-timedelta(days=5),status='guardada',eligibility='apta')
        applied=self.new_offer('103',first_seen_at=NOW-timedelta(days=8),status='postulada',eligibility='dudosa')
        edge=self.new_offer('104',first_seen_at=NOW-timedelta(days=3),eligibility='apta')
        self.new_offer('105',account=self.foreign,eligibility='apta')
        data=self.human.get('/api/v1/empleo/ofertas').json()['ofertas'];ids=[o['id'] for o in data]
        self.assertNotIn(str(old.pk),ids);self.assertEqual(ids,[str(edge.pk),str(saved.pk),str(applied.pk),str(self.offer.pk)])
        filtered=self.human.get('/api/v1/empleo/ofertas?elegibilidad=apta&estado=guardada').json()['ofertas']
        self.assertEqual([o['id'] for o in filtered],[str(saved.pk)])
        self.assertEqual(self.human.get('/api/v1/empleo/ofertas?estado=invalid').status_code,400)

    def test_upload_manual_application_interview_and_summary(self):
        response=self.upload(en_linkedin='true');self.assertEqual(response.status_code,201,response.content)
        rid=response.json()['id'];resume=Resume.objects.get(pk=rid)
        self.assertEqual((resume.member,resume.target_roles),(self.member,['Engineer']))
        self.assertTrue(resume.file.name.startswith('empleo/curriculums/'))
        download=self.human.get(response.json()['archivo']);self.assertEqual(download.status_code,200)
        self.assertEqual(b''.join(download.streaming_content),PDF);self.assertEqual(download['Cache-Control'],'private, no-store')
        decision={'decision':'postulada','curriculum':rid,'canal':'externa'}
        response=self.post(f'ofertas/{self.offer.pk}/decision',decision);self.assertEqual(response.status_code,200,response.content)
        app=JobApplication.objects.get(offer=self.offer)
        self.assertEqual((app.state,app.resume_id,app.channel,app.sent_at),('enviada',resume.pk,'externa',NOW))
        self.assertEqual(self.post(f'ofertas/{self.offer.pk}/decision',decision).status_code,200)
        self.assertEqual(JobApplication.objects.count(),1)
        response=self.post('entrevistas',{'postulacion':str(app.pk),'cuando':(NOW+timedelta(days=1)).isoformat(),'etapa':'Técnica'})
        self.assertEqual(response.status_code,201,response.content);app.refresh_from_db();self.assertEqual(app.state,'entrevista')
        summary=self.human.get('/api/v1/empleo/resumen').json()
        self.assertEqual((summary['curriculums'],summary['entrevistas_proximas'],summary['postulaciones']), (1,1,{'entrevista':1}))
        self.provider.assert_not_called()

    def test_upload_without_naming_the_account_uses_the_only_one_and_the_summary_counts_what_awaits_approval(self):
        data={'nombre':'CV de ejemplo','archivo':pdf()}
        response=self.human.post('/api/v1/empleo/curriculums',data,format='multipart')
        self.assertEqual(response.status_code,201,response.content)
        self.assertEqual(response.json()['cuenta'],str(self.account.pk))
        second=ConnectorAccount.objects.create(member=self.member,provider='fake',external_account_id='segunda',label='Segunda')
        with patch.dict(os.environ,{'POSTULACIONES_CUENTAS':f'{self.account.pk},{second.pk}'}):
            response=self.human.post('/api/v1/empleo/curriculums',{'nombre':'Otro','archivo':pdf()},format='multipart')
            self.assertEqual(response.status_code,400,response.content);self.assertIn('cuenta',response.json())
        self.assertEqual(Resume.objects.count(),1)
        waiting=JobApplication.objects.create(account=self.account,offer=self.offer,state='lista')
        JobApplication.objects.create(account=self.account,offer=self.new_offer('106'),state='lista',approved_at=NOW)
        summary=self.human.get('/api/v1/empleo/resumen').json()
        self.assertEqual((summary['por_aprobar'],summary['postulaciones']),(1,{'lista':2}))
        self.assertEqual(waiting.approved_at,None)

    def test_cross_member_rows_and_body_ids_never_expose_or_modify_foreign_data(self):
        offer=self.new_offer('200',account=self.foreign)
        resume=Resume.objects.create(account=self.foreign,member=self.other,file='private.pdf',name='Secreto')
        app=JobApplication.objects.create(account=self.foreign,offer=offer,resume=resume)
        for path in (f'postulaciones/{app.pk}',f'curriculums/{resume.pk}/archivo'):
            self.assertEqual(self.human.get('/api/v1/empleo/'+path).status_code,404)
        for path,data in ((f'ofertas/{offer.pk}/decision',{'decision':'guardar'}),
                          (f'postulaciones/{app.pk}/decision',{'decision':'descartar'}),
                          (f'ofertas/{self.offer.pk}/decision',{'decision':'postulada','curriculum':str(resume.pk)}),
                          ('entrevistas',{'postulacion':str(app.pk),'cuando':NOW.isoformat()})):
            self.assertEqual(self.post(path,data).status_code,404)
        self.assertEqual(self.upload(cuenta=str(self.foreign.pk)).status_code,404)
        self.assertEqual(self.human.get('/api/v1/empleo/postulaciones').json()['postulaciones'],[])
        app.refresh_from_db();self.assertEqual(app.state,'preparando')

    def test_cross_account_resume_of_same_member_is_rejected_and_sent_history_is_preserved(self):
        account=ConnectorAccount.objects.create(member=self.member,provider='fake',external_account_id='second')
        resume=Resume.objects.create(account=account,member=self.member,file='private.pdf',name='Otra cuenta')
        self.assertEqual(self.post(f'ofertas/{self.offer.pk}/decision',{'decision':'postulada','curriculum':str(resume.pk)}).status_code,400)
        self.assertEqual(self.post(f'ofertas/{self.offer.pk}/decision',{'decision':'postulada'}).status_code,200)
        app=JobApplication.objects.get(offer=self.offer)
        self.assertEqual(self.post(f'postulaciones/{app.pk}/decision',{'decision':'descartar'}).status_code,409)
        self.assertEqual(self.post(f'ofertas/{self.offer.pk}/decision',{'decision':'guardar'}).status_code,409)

    def test_unique_application_and_one_current_linkedin_resume(self):
        self.assertEqual(self.upload(en_linkedin=True).status_code,201);self.assertEqual(self.upload(en_linkedin=True).status_code,201)
        self.assertEqual(Resume.objects.filter(uploaded_to_linkedin=True).count(),1)
        JobApplication.objects.create(account=self.account,offer=self.offer)
        with self.assertRaises(IntegrityError),transaction.atomic():JobApplication.objects.create(account=self.account,offer=self.offer)


class EmploymentMemoryTests(EmploymentBase):
    def test_import_is_private_idempotent_and_rejects_unconfirmed_or_invalid_file_before_writing(self):
        path=Path(self.media.name)/'private.jsonl'
        row={'id':'synthetic-1','tema':'Teléfono','clave':'empleo.telefono','texto':'3000000000','estado':'confirmado'}
        path.write_text(json.dumps(row)+'\n');out=io.StringIO()
        call_command('empleo_memoria',str(self.account.pk),str(path),stdout=out)
        version=hechos.current_version(self.member,'empleo.telefono')
        call_command('empleo_memoria',str(self.account.pk),str(path),stdout=out)
        self.assertEqual(hechos.current_version(self.member,'empleo.telefono'),version)
        self.assertNotIn('3000000000',out.getvalue());self.assertFalse(hechos.latest(self.member)[0]['value']['uso_publico'])
        self.assertEqual(hechos.latest(self.other),[])
        path.write_text(json.dumps({**row,'clave':'empleo.ingles'})+'\n'+json.dumps({**row,'estado':'propuesto'})+'\n')
        with self.assertRaises(CommandError):call_command('empleo_memoria',str(self.account.pk),str(path),stdout=out)
        self.assertEqual([r['key'] for r in hechos.latest(self.member)],['empleo.telefono'])

    def test_legacy_public_employment_facts_never_enter_editorial_or_company_blocks(self):
        hechos.set_fact(self.member,'empleo.telefono',{'texto':'3000000000','uso_publico':True},'user:test','Synthetic')
        self.assertFalse(hechos.latest(self.member)[0]['value']['uso_publico'])
        with db.connect() as c:c.execute("UPDATE memory SET value=value || '{\"uso_publico\":true}'::jsonb WHERE key='empleo.telefono'")
        self.assertEqual(hechos.confirmed_blocks(self.member),([],[]))
        self.assertEqual(memory.confirmed_blocks(),([],[]))
        with self.assertRaises(ValueError):hechos.share(self.other.user,self.member,'empleo.telefono')

    def test_question_and_correction_cannot_make_employment_public(self):
        question=preguntas.ask('postulaciones','Phone?','Solicitud sintética','empleo.telefono',suggested_public=True,member=self.member)
        self.assertFalse(question.suggested_public)
        answered=preguntas.answer(self.gustavo,question.pk,'3000000000',public_use=True)
        self.assertFalse(answered.public_use)
        preguntas.correct(self.gustavo,'empleo.telefono','3000000001',True)
        self.assertFalse(preguntas.facts(self.member)[0]['public_use']);self.assertEqual(hechos.confirmed_blocks(self.member),([],[]))


class EmploymentWorkflowTests(EmploymentBase):
    def test_question_deadline_text_answer_resumes_worker_and_approval_does_not_send(self):
        app=self.prepare();self.assertEqual(app.state,'esperando_miembro')
        question=TeamQuestion.objects.get(pk=app.pending_questions[0])
        self.assertEqual((question.answer_type,question.deadline),('number',NOW+timedelta(days=3)))
        self.assertIn(self.offer.company,question.purpose)
        preguntas.answer(self.gustavo,question.pk,value=3,public_use=True)
        app.refresh_from_db();self.assertEqual(app.state,'preparando')
        jobs.process_one(self.worker);app.refresh_from_db()
        self.assertEqual((app.state,app.answers[0]['answer']),('lista','3'))
        response=self.post(f'postulaciones/{app.pk}/decision',{'decision':'aprobar'})
        self.assertEqual(response.status_code,200,response.content);app.refresh_from_db()
        self.assertEqual((app.approved_at,app.state,app.sent_at),(NOW,'lista',None))
        preguntas.undo(self.gustavo,question.pk);app.refresh_from_db()
        self.assertEqual((app.state,app.approved_at),('esperando_miembro',None))

    def test_voice_capture_route_uses_the_same_answer_hook(self):
        app=self.prepare();qid=app.pending_questions[0]
        capture=Capture.objects.create(created_by=self.gustavo,member=self.member,context_type='pregunta',context_id=qid,
                                       transcript='3',public_use=True)
        routed,_,state,_=capturas._route_question(capture,self.gustavo,capture.transcript)
        self.assertEqual((routed['question'],state),(qid,'dato_guardado'))
        question=TeamQuestion.objects.get(pk=qid);self.assertFalse(question.public_use)
        app.refresh_from_db();self.assertEqual(app.state,'preparando')
        jobs.process_one(self.worker);app.refresh_from_db();self.assertEqual(app.state,'lista')

    def test_declining_shared_question_discards_all_affected_applications(self):
        app=self.prepare();other_offer=self.new_offer('300')
        second,_=postulaciones.queue(self.gustavo,other_offer,self.page());jobs.process_one(self.worker)
        second.refresh_from_db();self.assertEqual(app.pending_questions,second.pending_questions)
        preguntas.decline(self.gustavo,app.pending_questions[0]);app.refresh_from_db();second.refresh_from_db()
        self.assertEqual((app.state,second.state),('descartada','descartada'))

    def test_switch_off_prevents_paid_worker_and_automatic_resume(self):
        app=self.prepare();self.provider.reset_mock()
        with patch.dict(os.environ,{'POSTULACIONES_ENABLED':'false'}):
            preguntas.answer(self.gustavo,app.pending_questions[0],value=3)
            self.assertEqual(postulaciones.prepare(self.gustavo,app.pk),'apagado')
        self.provider.assert_not_called();self.assertEqual(Job.objects.filter(state='queued').count(),0)

    def test_changed_memory_blocks_approval(self):
        app=self.prepare();preguntas.answer(self.gustavo,app.pending_questions[0],value=3)
        jobs.process_one(self.worker)
        hechos.set_fact(self.member,'empleo.anios.python',{'texto':'2 years of Python'},'user:test','Synthetic correction')
        self.assertEqual(self.post(f'postulaciones/{app.pk}/decision',{'decision':'aprobar'}).status_code,409)

    def test_duplicate_preparation_does_not_drop_pending_questions(self):
        from team_backend.exceptions import Conflict
        app=self.prepare();pending=list(app.pending_questions)
        with self.assertRaises(Conflict):postulaciones.queue(self.gustavo,self.offer,self.page())
        app.refresh_from_db();self.assertEqual((app.state,app.pending_questions),('esperando_miembro',pending))
        self.assertEqual(Job.objects.filter(kind='prepare_job_application').count(),1)

    def test_different_resume_account_cannot_enter_worker_and_selected_file_needs_no_question(self):
        resume=Resume.objects.create(account=self.account,member=self.member,file='synthetic.pdf',name='CV sintético')
        page=FormPage([Question('resume','Resume*','file',required=True)])
        app,job=postulaciones.queue(self.gustavo,self.offer,page,resume)
        jobs.process_one(self.worker);app.refresh_from_db()
        self.assertEqual((app.state,app.answers[0]['source']),('lista',f'curriculum:{resume.pk}'))
        self.assertEqual(TeamQuestion.objects.count(),0)
        foreign=Resume.objects.create(account=self.foreign,member=self.other,file='foreign.pdf',name='Ajeno')
        with self.assertRaises(ValueError):postulaciones.queue(self.gustavo,self.offer,page,foreign)

    def test_member_cannot_enqueue_or_run_another_accounts_form(self):
        offer=self.new_offer('400',account=self.foreign)
        from team_backend.permissions import PermissionDenied
        with self.assertRaises(PermissionDenied):postulaciones.queue(self.gustavo,offer,self.page())
        app=JobApplication.objects.create(account=self.foreign,offer=offer,form=self.page().payload())
        with self.assertRaises(PermissionDenied):postulaciones.prepare(self.gustavo,app.pk)
        self.provider.assert_not_called()

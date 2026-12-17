"""Synthetic external service responses. No internet, browser or live LLM calls."""
import os
from copy import deepcopy
from datetime import timedelta
from unittest.mock import patch
from django.core.files.base import ContentFile
from django.test import SimpleTestCase, override_settings
from team_backend import externo_client, hechos, postulaciones, preguntas, respuestas_empleo
from team_backend.formularios_empleo import Question
from team_backend.models import Job, JobApplication, Resume, TeamQuestion
from team_backend.tests.test_postulaciones import EmploymentBase, NOW, PDF

class FakeClient:
    def __init__(self):
        self.calls=[];self.questions=[];self.redirects=['jobs.lever.co'];self.error=None;self.changed=False
        self.captcha=False;self.outcome=None;self.cancelled=[]
    def status(self,application_id):return self.outcome
    def cancel(self,application_id):self.cancelled.append(application_id)
    def view_key(self,application_id):return 'clave-'+application_id
    def result(self,**changes):
        return {'state':'detenida','questions':[],'fields':{'Resume':'cv.pdf'},'confirmation':'','confirmation_url':'','reason':'',
                'steps':1,'attempted':False,'engine':'greenhouse','review':'a'*64,'captcha':True,**changes}
    def domains(self,url):return list(self.redirects)
    def run(self,data):
        self.calls.append(deepcopy(data))
        if self.error:raise self.error
        result={'state':'lista_para_enviar','questions':[],'fields':{'Resume':'cv.pdf'},'confirmation':'','confirmation_url':'',
                'reason':'Espera tu aprobación.','steps':3,'cost':0.02,'usage':{'input':100,'output':50},
                'attempted':False,'engine':'browser-use','review':'a'*64}
        if self.captcha:
            if data['approved'] and data.get('assisted'):return self.result(state='verificacion',seconds_left=900)
            return self.result(state='lista_para_enviar',reason='Espera tu aprobación.')
        missing=[q for q in self.questions if respuestas_empleo.question_key(q) not in data['answers']]
        if missing:result.update(state='preguntas',questions=[q.__dict__ for q in missing])
        elif data['approved'] and not self.changed:
            result.update(state='enviada',attempted=True,confirmation='Application submitted',confirmation_url=data['apply_url'])
        return result

class ClientTests(SimpleTestCase):
    def test_off_by_default_and_independent_channel_switch(self):
        with patch.dict(os.environ,{'POSTULACIONES_ENABLED':'true','POSTULACIONES_EXTERNAS_ENABLED':'false','POSTULACIONES_ENVIO_ENABLED':'true'}):
            self.assertFalse(postulaciones.sending_enabled(channel='externa'))
        with patch.dict(os.environ,{'POSTULACIONES_ENABLED':'true','POSTULACIONES_EXTERNAS_ENABLED':'true','POSTULACIONES_ENVIO_ENABLED':'false'}):
            self.assertTrue(postulaciones.sending_enabled(channel='externa'));self.assertFalse(postulaciones.sending_enabled())
    def test_domain_resolution_grants_only_an_observed_known_ats_host(self):
        responses=[type('R',(),{'status_code':302,'headers':{'location':'https://jobs.lever.co/example/apply'}})(),
                   type('R',(),{'status_code':200,'headers':{}})()]
        with patch.dict(os.environ,{'EXTERNO_URL':'http://externo:8791','EXTERNO_TOKEN':'synthetic'}),patch('team_backend.externo_client.public_host'),patch('httpx.Client') as http:
            http.return_value.__enter__.return_value.head.side_effect=responses
            self.assertEqual(externo_client.Client().domains('https://careers.example.test/job'),['careers.example.test','jobs.lever.co'])
            responses[0].headers={'location':'https://elsewhere.example.test'}
            http.return_value.__enter__.return_value.head.side_effect=responses
            with self.assertRaises(ValueError):externo_client.Client().domains('https://careers.example.test/job')
            self.assertEqual(http.return_value.__enter__.return_value.head.call_count,3)
    def test_rejects_non_employer_urls(self):
        for url in ('https://linkedin.com/jobs','http://example.test','https://127.0.0.1','https://x@employer.test','https://jobs.lever.co.evil.test:99'):
            with self.assertRaises(ValueError):externo_client.host(url)

@override_settings(ALLOWED_HOSTS=['testserver','empleo.example.test'])
class ExternalSendTests(EmploymentBase):
    def setUp(self):
        super().setUp()
        env=patch.dict(os.environ,{'POSTULACIONES_EXTERNAS_ENABLED':'true','POSTULACIONES_SIN_APROBACION':'false','POSTULACIONES_TOPE_DIARIO':'5'})
        env.start();self.addCleanup(env.stop)
        self.offer.apply_kind='externa';self.offer.apply_url='https://jobs.lever.co/example/role/apply';self.offer.save()
        self.resume=Resume(account=self.account,member=self.member,name='cv.pdf');self.resume.file.save('cv.pdf',ContentFile(PDF));self.resume.save()
        self.app=JobApplication.objects.create(account=self.account,offer=self.offer,resume=self.resume,channel='externa')
        hechos.set_fact(self.member,'empleo.telefono',{'texto':'5550199'},'user:test','Synthetic phone')
        self.client=FakeClient()
    def send(self):
        result=postulaciones.send(self.app,user=self.gustavo,connector=self.fake,externo_client=self.client)
        self.app.refresh_from_db();return result
    def approve(self):postulaciones.application_decision(self.gustavo,self.app,'aprobar');self.app.refresh_from_db()
    def test_routes_external_without_linkedin_and_records_approval_snapshot_usage(self):
        self.assertEqual(self.send(),'lista');self.assertFalse(self.client.calls[-1]['approved'])
        self.assertEqual(self.app.form['allowed_domains'],['jobs.lever.co']);self.assertEqual(self.app.form['external_runs'][-1]['usage']['input'],100)
        self.approve();self.assertTrue(Job.objects.filter(kind='send_job_application').exists())
        self.assertEqual(self.send(),'enviada');self.assertTrue(self.client.calls[-1]['approved'])
        self.assertEqual(self.app.sent_snapshot['confirmacion'],'Application submitted')
        count=len(self.client.calls);self.send();self.assertEqual(len(self.client.calls),count)
        self.assertEqual(self.fake.state.get('application_calls',[]),[])
    def inbox(self):
        with patch.dict(os.environ,{'EMPLEO_DOMAIN':'empleo.example.test'}),patch('team_backend.externo_client.Client',return_value=self.client):
            return self.human.get('/api/v1/tu-turno',HTTP_HOST='empleo.example.test').json()
    def test_the_inbox_of_02_asks_for_the_approval_with_the_answers_and_approving_there_sends_it(self):
        self.client.questions=[Question('0','Seniority','select',['Mid','Senior'])]
        hechos.set_fact(self.member,respuestas_empleo.question_key(self.client.questions[0]),{'texto':'Seniority Mid','respuesta':'Mid'},'user:test','Sintético')
        self.send();self.assertEqual(self.send(),'lista')
        data=self.inbox();card=data['items'][0]
        self.assertEqual((data['count'],data['counts']['avisos'],card['id'],card['type']),(1,1,f'application:{self.app.pk}','aviso'))
        self.assertIn('• Seniority: Mid',card['body']);self.assertIn('Currículum: cv.pdf',card['body']);self.assertIn(self.offer.company,card['title'])
        approve=card['actions'][0];self.assertEqual((approve['label'],approve['body']),('Aprobar',{'decision':'aprobar'}))
        with patch.dict(os.environ,{'EMPLEO_DOMAIN':'empleo.example.test'}):
            self.assertEqual(self.human.post(approve['endpoint'],approve['body'],format='json',HTTP_HOST='empleo.example.test').status_code,200)
        self.app.refresh_from_db();self.assertTrue(self.app.approved_at)
        self.assertEqual(self.inbox()['items'],[])  # approved and on its way: nothing more is asked of the member
    def test_the_inbox_of_02_leads_to_the_remote_view_of_a_site_with_a_human_check(self):
        self.client.captcha=True;self.send()
        card=self.inbox()['items'][0];self.assertIn('verificación humana',card['body'])
        self.approve();self.send()
        self.client.outcome=self.client.result(state='verificacion')
        card=self.inbox()['items'][0]
        self.assertEqual((card['id'],card['priority'],card['actions'][0]['label']),(f'application-view:{self.app.pk}','urgente','Abrir el formulario'))
        self.assertTrue(card['actions'][0]['href'].startswith('https://empleo.example.test/verificar/vnc.html'))
        self.client.outcome=self.client.result(state='detenida',reason='Nadie envió.')
        card=self.inbox()['items'][0]
        self.assertEqual((card['id'],card['actions'][0]['label'],card['actions'][0]['body']),(f'application-open:{self.app.pk}','Preparar el formulario',{'accion':'abrir'}))
    def test_the_office_inbox_never_lists_an_application(self):
        self.send()
        with patch.dict(os.environ,{'EMPLEO_DOMAIN':'empleo.example.test'}):
            self.assertNotIn(f'application:{self.app.pk}',[c['id'] for c in self.human.get('/api/v1/tu-turno').json()['items']])

    def test_a_site_with_a_human_check_is_filled_and_left_open_and_the_member_sends_it(self):
        self.client.captcha=True
        self.assertEqual(self.send(),'lista');self.assertTrue(self.app.form['external_captcha'])
        self.approve();self.assertEqual(self.send(),'lista')
        self.assertTrue(self.client.calls[-1]['assisted']);self.assertIsNone(self.app.submit_attempted_at)
        self.assertIn('verificación',self.app.stop_reason);self.assertTrue(self.app.approved_at)
        self.client.outcome=self.client.result(state='verificacion')
        with patch('team_backend.externo_client.Client',return_value=self.client):
            body=self.human.get(f'/api/v1/empleo/postulaciones/{self.app.pk}').json()
            self.assertTrue(body['verificacion']['enlace'].startswith('/verificar/'));self.assertTrue(body['pide_verificacion'])
            allowed=self.human.get('/api/v1/empleo/pantalla/permitir')
            self.assertEqual(allowed.status_code,200,allowed.content);self.assertEqual(allowed['X-Pantalla-Clave'],f'clave-{self.app.pk}')
            count=len(self.client.calls);self.send();self.assertEqual(len(self.client.calls),count)  # one open view, never two
            self.assertEqual(self.human.get(f'/api/v1/empleo/postulaciones/{self.app.pk}').json()['estado'],'lista')
            self.client.outcome=self.client.result(state='enviada',attempted=True,confirmation='Application submitted',
                                                   confirmation_url='https://jobs.lever.co/example/role/thanks')
            body=self.human.get(f'/api/v1/empleo/postulaciones/{self.app.pk}').json()
            self.assertEqual((body['estado'],body['verificacion']),('enviada',None))
            self.assertEqual(self.human.get('/api/v1/empleo/pantalla/permitir').status_code,404)
        self.app.refresh_from_db();self.assertEqual(self.app.sent_snapshot['confirmacion'],'Application submitted')
        self.offer.refresh_from_db();self.assertEqual(self.offer.status,'postulada')

    def test_a_verification_nobody_finishes_can_be_opened_again_and_an_uncertain_one_never(self):
        self.client.captcha=True;self.send();self.approve();self.send();self.grant(self.gustavo,'approve_actions')
        self.client.outcome=self.client.result(state='verificacion')
        with patch('team_backend.externo_client.Client',return_value=self.client):
            post=lambda action:self.human.post(f'/api/v1/empleo/postulaciones/{self.app.pk}/verificacion',{'accion':action},format='json')
            r=post('cancelar');self.assertEqual(r.status_code,200,r.content);self.assertEqual(self.client.cancelled,[str(self.app.pk)])
            self.client.outcome=self.client.result(reason='Se acabó el tiempo de la verificación; no se envió.')
            body=post('abrir').json();self.assertIsNone(body['verificacion']);self.assertIn('tiempo',body['motivo_parada'])
            self.app.refresh_from_db();self.assertTrue(self.app.approved_at);self.assertIsNone(self.app.submit_attempted_at)
            self.assertEqual(self.send(),'lista');self.assertTrue(self.app.form.get('external_view'))
            self.client.outcome=self.client.result(attempted=True,reason='El envío pudo haber salido.')
            body=self.human.get(f'/api/v1/empleo/postulaciones/{self.app.pk}').json()
            self.assertIn('pudo haber salido',body['motivo_parada']);self.assertTrue(body['intento_envio_en'])
            self.assertEqual(post('abrir').status_code,409)
        other=self.human.get('/api/v1/empleo/pantalla/permitir');self.assertEqual(other.status_code,404)

    def test_hard_rules_stop_before_service_and_cap_is_shared(self):
        for change in ({'first_seen_at':NOW-timedelta(days=3,seconds=1)},{'eligibility':'no_apta'},{'status':'postulada'}):
            old={k:getattr(self.offer,k) for k in change}
            for k,v in change.items():setattr(self.offer,k,v)
            self.offer.save();self.send();self.assertTrue(self.app.stop_reason)
            for k,v in old.items():setattr(self.offer,k,v)
            self.offer.save()
        self.assertEqual(self.client.calls,[])
        for i in range(5):JobApplication.objects.create(account=self.account,offer=self.new_offer(str(200+i)),channel='linkedin',sent_at=NOW)
        self.send();self.assertIn('tope diario',self.app.stop_reason);self.assertEqual(self.client.calls,[])
    def test_questions_reuse_tu_turno_revoke_approval_and_resume_automatically(self):
        self.send();self.approve();self.client.questions=[Question('availability','Start date','text')]
        self.assertEqual(self.send(),'esperando_miembro');self.assertIsNone(self.app.approved_at);self.assertIsNone(self.app.submit_attempted_at)
        question=TeamQuestion.objects.get(pk=self.app.pending_questions[0]);self.assertEqual(question.deadline,NOW+timedelta(days=3))
        preguntas.answer(self.gustavo,question.pk,text='January 4')
        self.app.refresh_from_db();self.assertEqual(self.app.state,'preparando')
        self.assertTrue(Job.objects.filter(kind='send_job_application',state='queued').exists())
        self.assertEqual(self.send(),'preparando')  # same confirmed-key verifier prepares the bank
        self.assertEqual(self.send(),'lista');self.assertFalse(self.client.calls[-1]['approved'])
        self.assertEqual(next(iter(self.client.calls[-1]['answers'].values()))['answer'],'January 4')
    def test_missing_phone_asks_canonical_memory_before_service(self):
        from knowledge import db
        with db.connect() as c:c.execute('DELETE FROM memory WHERE key LIKE %s',('%empleo.telefono',))
        self.assertEqual(self.send(),'esperando_miembro');self.assertEqual(self.client.calls,[])
        self.assertEqual(TeamQuestion.objects.get(pk=self.app.pending_questions[0]).memory_key,'empleo.telefono')
    def test_autonomous_still_obeys_switch_rules_and_phone(self):
        with patch.dict(os.environ,{'POSTULACIONES_SIN_APROBACION':'true'}):self.assertEqual(self.send(),'enviada')
        self.assertTrue(self.client.calls[-1]['approved'])
    def test_uncertain_call_preserves_attempt_and_never_retries(self):
        self.send();self.approve();self.client.error=TimeoutError()
        self.send();self.assertIsNotNone(self.app.submit_attempted_at);self.assertIn('No se repetirá',self.app.stop_reason)
        count=len(self.client.calls);self.send();self.assertEqual(len(self.client.calls),count)
    def test_new_domains_or_memory_after_approval_require_new_review(self):
        self.send();self.approve();self.client.redirects.append('jobs.ashbyhq.com')
        count=len(self.client.calls);self.assertEqual(self.send(),'preparando');self.assertIsNone(self.app.approved_at)
        self.assertEqual(len(self.client.calls),count)
        self.send();self.approve()
        hechos.set_fact(self.member,'empleo.telefono',{'texto':'5550188'},'user:test','Synthetic phone')
        count=len(self.client.calls);self.assertEqual(self.send(),'preparando');self.assertEqual(len(self.client.calls),count)
    def test_changed_form_releases_reservation_and_revokes_approval(self):
        self.send();self.approve();self.client.changed=True
        self.assertEqual(self.send(),'lista');self.assertIsNone(self.app.submit_attempted_at);self.assertIsNone(self.app.approved_at)
    def test_external_switch_off_preserves_question_answers(self):
        with patch.dict(os.environ,{'POSTULACIONES_EXTERNAS_ENABLED':'false'}):self.send()
        self.assertEqual(self.client.calls,[]);self.assertIn('apagado',self.app.stop_reason)

    def test_repeated_verified_question_stops_without_reenqueue(self):
        q=Question('known','Start date','text');key=respuestas_empleo.question_key(q)
        hechos.set_fact(self.member,key,{'texto':'January 4','respuesta':'January 4'},'user:test','Synthetic')
        self.app.form={'answer_bank':{key:{'text':q.text,'kind':q.kind,'options':[],
                        'answer':'January 4','source':key,'certainty':1}}};self.app.save()
        result=FakeClient().run({'approved':False,'answers':{}})
        result.update(state='preguntas',questions=[q.__dict__])
        with patch.object(self.client,'run',return_value=result),patch('team_backend.postulaciones._enqueue_send') as enqueue:
            self.send();enqueue.assert_not_called()
        self.assertIn('no avanzó',self.app.stop_reason)

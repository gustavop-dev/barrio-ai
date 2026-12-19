"""Phase 3 rules against seedable FakeConnector. Synthetic facts; no browser or paid providers."""
import inspect
import json
import os
from datetime import timedelta
from unittest.mock import patch
from django.test import SimpleTestCase
from team_backend import hechos, jobs, postulaciones, preguntas, respuestas_empleo
from team_backend.connectors import FakeConnector, ConnectorError, ConnectorUncertain
from team_backend.connectors_directo import DirectoConnector
from team_backend.formularios_empleo import FormPage, Question, read_form
from team_backend.models import Job, JobApplication, Notification, Resume, TeamQuestion
from team_backend.solicitudes_fake import pages
from team_backend.tests.test_postulaciones import EmploymentBase, NOW
from linkedin_directo import Cliente, Request, Answer, LinkedInError, permitidas


class ApplicationProtocolTests(SimpleTestCase):
    def test_connector_signatures_and_client_allowlist(self):
        class Transport:
            def __init__(self):self.requests=[]
            def send(self,request):
                permitidas.check(request);self.requests.append(request)
                return Answer(200,json.dumps({'session':'a'*32,'html':'form','confirmation':'Solicitud enviada'}),'application/json')
        transport=Transport();client=Cliente(transport)
        for action,args in [('open',('100',)),('fill',('100','a'*32,{'phone':'5550199','follow':False})),
                            ('advance',('100','a'*32)),('submit',('100','a'*32)),('discard',('100','a'*32))]:
            name='application_'+action
            self.assertEqual(inspect.signature(getattr(FakeConnector,name)),inspect.signature(getattr(DirectoConnector,name)))
            self.assertEqual(inspect.signature(getattr(Cliente,name)),inspect.signature(getattr(DirectoConnector,name)))
            getattr(client,name)(*args)
        self.assertEqual([r.write for r in transport.requests],[False,False,False,True,False])
        for change in ({'write':False},{'path':'/jobs/view/100/?redirect=bad'},{'body':{'action':'submit','session':'a'*32,'script':'bad'}}):
            with self.assertRaises(LinkedInError):permitidas.check(Request(**{**transport.requests[3].__dict__,**change}))

    def test_review_requires_exact_label_value_pairs_and_no_extra_questions(self):
        bank={'phone':{'text':'Mobile phone number','answer':'5550199','kind':'text','source':'empleo.telefono'}}
        self.assertTrue(postulaciones._review_matches('<dl><dt>Mobile phone number</dt><dd>5550199</dd></dl>',bank))
        for html in ('<p>Mobile phone number 5550199</p>',
                     '<dl><dt>Mobile phone number</dt><dd>5550100</dd></dl>',
                     '<dl><dt>Other phone</dt><dd>5550199</dd></dl>',
                     '<dl><dt>Mobile phone number</dt><dd>5550199</dd><dt>Question</dt><dd>Yes</dd></dl>'):
            self.assertFalse(postulaciones._review_matches(html,bank))

    def test_the_confirmed_telephone_answers_the_country_list_and_the_national_number(self):
        options=['Chile (+56)','Colombia (+57)','Ecuador (+593)','País 5 (+5)']
        self.assertEqual(postulaciones._split_phone('+57 315 555 0199',options),('3155550199','Colombia (+57)'))
        self.assertEqual(postulaciones._split_phone('+5 315 555 0199',options),('3155550199','País 5 (+5)'))
        # No prefix, an unknown code, or two options for the same code: the telephone stays whole and the list is asked.
        for phone,choices in (('3155550199',options),('+58 315 555 0199',options),('+57 315 555 0199',options+['Otra (+57)'])):
            self.assertEqual(postulaciones._split_phone(phone,choices),(phone,None))
        from team_backend.formularios_empleo import Question
        self.assertTrue(postulaciones._country_code(Question('c','Código del país*','select',options=options)))
        self.assertFalse(postulaciones._country_code(Question('c','Country','text')))

    def test_default_off_even_with_preparation_enabled(self):
        with patch.dict(os.environ,{'POSTULACIONES_ENABLED':'true','POSTULACIONES_ENVIO_ENABLED':'false'}):
            self.assertFalse(postulaciones.sending_enabled())
        with patch.dict(os.environ,{'POSTULACIONES_ENABLED':'false','POSTULACIONES_ENVIO_ENABLED':'true'}):
            self.assertFalse(postulaciones.sending_enabled())

    def test_fake_rotates_ids_replaces_old_phone_and_remembers_attempt(self):
        with patch.dict(os.environ,{'OPERATOR_ALLOW_FAKE':'true'}):
            FakeConnector.reset();fake=FakeConnector('application-protocol');fake.seed_application('100')
            first=fake.application_open('100');q=read_form(first['html']).questions[0]
            new=fake.application_fill('100',first['session'],{q.id:'5550199'})
            self.assertEqual(read_form(new['html']).questions[0].prefilled,'5550199')
            fake.application_discard('100',first['session'])
            second=fake.application_open('100');self.assertNotEqual(q.id,read_form(second['html']).questions[0].id)
            fake.application_discard('100',second['session']);FakeConnector.reset()


class ApplicationSendTests(EmploymentBase):
    def setUp(self):
        super().setUp()
        env=patch.dict(os.environ,{'POSTULACIONES_ENVIO_ENABLED':'true','POSTULACIONES_SIN_APROBACION':'false',
                                   'POSTULACIONES_TOPE_DIARIO':'5'})
        env.start();self.addCleanup(env.stop)
        self.resume=Resume.objects.create(account=self.account,member=self.member,file='synthetic.pdf',name='cv-ejemplo.pdf')
        self.app=JobApplication.objects.create(account=self.account,offer=self.offer,resume=self.resume)
        self.phone()
        self.fake.seed_application(self.offer.external_id)
    def phone(self,value='5550199'):
        hechos.set_fact(self.member,'empleo.telefono',{'texto':value},'user:test','Synthetic confirmed phone')
    def send(self):
        result=postulaciones.send(self.app,user=self.gustavo,connector=self.fake)
        self.app.refresh_from_db();return result
    def approve(self):
        result=self.post(f'postulaciones/{self.app.pk}/decision',{'decision':'aprobar'})
        self.assertEqual(result.status_code,200,result.content);self.app.refresh_from_db()
    def assert_not_sent(self):
        self.assertIsNone(self.app.sent_at);self.assertNotIn('submit',self.fake.state.get('application_calls',[]))
        self.assertTrue(self.app.stop_reason)
    def test_prepare_discard_approve_enqueues_and_sends_once_with_snapshot_notification(self):
        self.assertEqual(self.send(),'lista');self.assert_not_sent()
        self.assertEqual(self.fake.state['application_calls'][-1],'discard')
        before=list(self.app.answers);self.approve()
        job=Job.objects.get(kind='send_job_application');jobs.process_one(self.worker)
        self.app.refresh_from_db();job.refresh_from_db()
        self.assertEqual((job.state,self.app.state),('complete','enviada'),job.error)
        self.assertEqual((self.app.sent_at,self.app.submit_attempted_at),(NOW,NOW))
        self.assertEqual(self.app.sent_snapshot['curriculum']['nombre'],self.resume.name)
        self.assertEqual([(r['text'],r['answer']) for r in before],[(r['text'],r['answer']) for r in self.app.sent_snapshot['respuestas']])
        self.assertTrue(Notification.objects.filter(member=self.member,kind='job_application_sent').exists())
        self.send();self.assertEqual(self.fake.state['application_calls'].count('submit'),1)
    def test_opt_out_for_this_run_still_requires_verified_review(self):
        with patch.dict(os.environ,{'POSTULACIONES_SIN_APROBACION':'true'}):self.assertEqual(self.send(),'enviada')
        self.assertIsNone(self.app.approved_at)
    def test_hard_rules_stop_before_open(self):
        cases=[('old',{'first_seen_at':NOW-timedelta(days=3,seconds=1)},{}),
               ('unfit',{'eligibility':'no_apta'},{}),('applied',{'status':'postulada'},{}),
               ('sent',{}, {'sent_at':NOW,'state':'enviada'}),('uncertain',{}, {'submit_attempted_at':NOW}),
               ('external',{}, {'channel':'externa'}),('resume',{}, {'resume':None})]
        for label,offer_fields,app_fields in cases:
            with self.subTest(rule=label):
                offer=self.new_offer(str(200+cases.index((label,offer_fields,app_fields))),**offer_fields)
                app=JobApplication.objects.create(account=self.account,offer=offer,resume=app_fields.pop('resume',self.resume),**app_fields)
                postulaciones.send(app,user=self.gustavo,connector=self.fake);app.refresh_from_db()
                self.assertTrue(app.stop_reason)
        self.assertEqual(self.fake.state.get('application_calls',[]),[])
    def test_exact_three_day_boundary_is_allowed_even_if_visible_offer_setting_is_longer(self):
        self.offer.first_seen_at=NOW-timedelta(days=3);self.offer.save()
        with patch.dict(os.environ,{'OFERTAS_DIAS_VIGENTES':'90'}):self.assertEqual(self.send(),'lista')
        self.offer.first_seen_at-=timedelta(seconds=1);self.offer.save();self.fake.state['application_calls']=[]
        self.send();self.assertEqual(self.fake.state['application_calls'],[]);self.assertIn('3 días',self.app.stop_reason)
    def test_caps_are_per_account_count_manual_and_uncertain_attempts_and_allow_zero(self):
        for index in range(5):
            offer=self.new_offer(str(300+index))
            JobApplication.objects.create(account=self.account,offer=offer,submit_attempted_at=NOW)
        self.send();self.assertIn('tope diario',self.app.stop_reason);self.assert_not_sent()
        JobApplication.objects.exclude(pk=self.app.pk).delete()
        with patch.dict(os.environ,{'POSTULACIONES_TOPE_DIARIO':'0'}):self.send();self.assertIn('tope diario',self.app.stop_reason)
        foreign_offer=self.new_offer('500',account=self.foreign)
        JobApplication.objects.create(account=self.foreign,offer=foreign_offer,submit_attempted_at=NOW)
        self.assertEqual(self.send(),'lista')
    def test_phone_is_canonical_memory_even_if_agent_and_prefill_disagree(self):
        def response(*args,**kwargs):
            data=json.loads(args[1])
            return {'text':json.dumps({'answers':[{'question':q['id'],'answer':'5550100','source':'empleo.telefono','certainty':1}
                                                  for q in data.get('formulario',{}).get('questions',[])]})}
        self.provider.side_effect=response
        self.send()
        typed=[list(call[1].values())[0] for call in self.fake.state['application_calls'] if isinstance(call,tuple)]
        self.assertIn('5550199',typed);self.assertNotIn('5550100',typed)
    def test_missing_phone_asks_canonical_fact_and_resumes_via_existing_question_hook(self):
        from knowledge import db
        with db.connect() as c:c.execute("DELETE FROM memory WHERE key LIKE %s",('%empleo.telefono',))
        self.assertEqual(self.send(),'esperando_miembro');self.assert_not_sent()
        question=TeamQuestion.objects.get(pk=self.app.pending_questions[0]);self.assertEqual(question.memory_key,'empleo.telefono')
        preguntas.answer(self.gustavo,question.pk,text='5550188')
        self.assertTrue(Job.objects.filter(kind='send_job_application',state='queued').exists())
        jobs.process_one(self.worker);self.app.refresh_from_db();self.assertEqual(self.app.state,'lista')
        self.assertIn('5550188',[r['answer'] for r in self.app.answers])
    def test_resume_must_be_saved_by_exact_filename_and_never_uploads(self):
        self.resume.name='absent.pdf';self.resume.save()
        self.send();self.assertIn('no está entre los guardados',self.app.stop_reason);self.assert_not_sent()
        self.assertEqual(self.fake.state['application_calls'][-1],'discard')
    def test_unknown_employer_question_discards_and_resumes_after_answer(self):
        form=pages();form.insert(2,FormPage([Question('motivation','Describe your motivation*','text',required=True)],title='Questions'))
        self.fake.seed_application('100',form)
        self.assertEqual(self.send(),'esperando_miembro');self.assert_not_sent()
        question=TeamQuestion.objects.get(pk=self.app.pending_questions[0])
        self.assertEqual(question.deadline,self.offer.first_seen_at+timedelta(days=3))
        preguntas.answer(self.gustavo,question.pk,text='Respuesta confirmada de ejemplo')
        jobs.process_one(self.worker);self.app.refresh_from_db();self.assertEqual(self.app.state,'lista')
    def test_an_optional_free_text_nobody_can_answer_goes_blank_instead_of_closing_the_form(self):
        form=pages();form.insert(2,FormPage([Question('letter','Cover letter','text')],title='Questions'))
        self.fake.seed_application('100',form)
        self.assertEqual(self.send(),'lista');self.assertEqual(self.app.pending_questions,[])
        row=next(r for r in self.app.answers if r['text']=='Cover letter')
        self.assertEqual((row['answer'],row['source']),('','regla:opcional_en_blanco'))
    def test_new_question_after_approval_returns_to_member_and_revokes_approval(self):
        self.send();self.approve();form=pages()
        form.insert(2,FormPage([Question('permit','Do you have authorization in Country Example?','radio',['Yes','No'])],title='Questions'))
        self.fake.seed_application('100',form)
        self.assertEqual(self.send(),'esperando_miembro');self.assertIsNone(self.app.approved_at);self.assert_not_sent()
    def test_new_question_with_known_fact_still_asks_after_approval(self):
        q=Question('english','English level','select',['B1','B2'])
        hechos.set_fact(self.member,respuestas_empleo.question_key(q),{'texto':'B2','respuesta':'B2'},'user:test','Synthetic')
        self.send();self.approve();form=pages();form.insert(2,FormPage([q],title='Questions'))
        self.fake.seed_application('100',form)
        self.assertEqual(self.send(),'esperando_miembro')
        self.assertEqual(len(self.app.pending_questions),1);self.assertIsNone(self.app.approved_at)
        self.assertEqual(TeamQuestion.objects.get(pk=self.app.pending_questions[0]).memory_key,respuestas_empleo.question_key(q))

    def test_manual_applications_also_consume_daily_cap(self):
        for n in range(5):
            JobApplication.objects.create(account=self.account,offer=self.new_offer(str(700+n)),sent_at=NOW,state='enviada')
        self.send();self.assertIn('tope diario',self.app.stop_reason);self.assert_not_sent()

    def test_foreign_resume_and_inactive_member_are_stopped(self):
        self.app.resume=Resume.objects.create(account=self.foreign,member=self.other,file='synthetic.pdf',name='cv-ejemplo.pdf');self.app.save()
        self.send();self.assertIn('pertenecer',self.app.stop_reason)
        self.app.resume=self.resume;self.app.save();self.member.active=False;self.member.save()
        self.send();self.assertIn('inactivo',self.app.stop_reason)
        self.assertEqual(self.fake.state.get('application_calls',[]),[])

    def test_memory_change_after_approval_requires_preparation_again(self):
        self.send();self.approve();self.phone('5550188');self.fake.state['application_calls']=[]
        self.assertEqual(self.send(),'preparando');self.assertIsNone(self.app.approved_at)
        self.assertEqual(self.fake.state['application_calls'],[])
    def test_summary_mismatch_and_validation_error_cannot_send(self):
        fill=self.fake.application_fill
        def tamper(*args):
            result=fill(*args)
            if 'Revisa tu solicitud' in result['html']:result['html']=result['html'].replace('<dd>5550199</dd>','<dd>5550100</dd>')
            return result
        with patch.object(self.fake,'application_fill',side_effect=tamper),patch.dict(os.environ,{'POSTULACIONES_SIN_APROBACION':'true'}):
            self.send();self.assertIn('resumen final',self.app.stop_reason);self.assert_not_sent()
        self.fake.state['application_errors']=['Revisa este campo']
        self.send();self.assertIn('validación',self.app.stop_reason);self.assert_not_sent()
    def test_uncertain_submit_is_retained_and_never_retried(self):
        self.send();self.approve()
        with patch.object(self.fake,'application_submit',side_effect=ConnectorUncertain('lost')):self.send()
        self.assertEqual(self.app.submit_attempted_at,NOW);self.assertIn('pudo haber salido',self.app.stop_reason)
        self.fake.state['application_calls']=[];self.send();self.assertEqual(self.fake.state['application_calls'],[])
    def test_definite_submit_refusal_is_not_counted_as_an_uncertain_attempt(self):
        self.send();self.approve()
        with patch.object(self.fake,'application_submit',side_effect=ConnectorError('Tope diario del servicio',kind='budget')):
            self.send()
        self.assertIsNone(self.app.submit_attempted_at);self.assertIsNone(self.app.sent_at)
        self.assertIn('Tope diario',self.app.stop_reason)

    def test_eligibility_is_checked_again_after_filling(self):
        fill=self.fake.application_fill
        def change_offer(*args):
            result=fill(*args)
            if 'Revisa tu solicitud' in result['html']:
                self.offer.eligibility='no_apta';self.offer.save()
            return result
        with patch.object(self.fake,'application_fill',side_effect=change_offer),patch.dict(os.environ,{'POSTULACIONES_SIN_APROBACION':'true'}):
            self.send()
        self.assertIn('no es apta',self.app.stop_reason);self.assert_not_sent()

    def test_interrupted_replay_preserves_prepared_answers_on_later_pages(self):
        self.send();self.approve();before={r['key']:r['answer'] for r in self.app.answers}
        with patch.object(self.fake,'application_advance',side_effect=ConnectorError('Lectura detenida')):self.send()
        self.assertEqual({r['key']:r['answer'] for r in self.app.answers},before)
        self.assertIsNotNone(self.app.approved_at);self.assert_not_sent()

    def test_answer_with_sending_switch_off_is_saved_without_reopening(self):
        form=pages();form.insert(2,FormPage([Question('motivation','Describe your motivation*','text',required=True)],title='Questions'))
        self.fake.seed_application('100',form);self.send();question=self.app.pending_questions[0]
        with patch.dict(os.environ,{'POSTULACIONES_ENVIO_ENABLED':'false'}):
            preguntas.answer(self.gustavo,question,text='Respuesta confirmada de ejemplo')
        self.app.refresh_from_db()
        self.assertEqual(self.app.state,'preparando');self.assertTrue(self.app.stop_reason)
        self.assertFalse(Job.objects.filter(kind='send_job_application',state='queued').exists())

    def test_pause_and_switches_store_spanish_reason_without_opening(self):
        for config in ({'POSTULACIONES_ENABLED':'false'},{'POSTULACIONES_ENVIO_ENABLED':'false'}):
            with patch.dict(os.environ,config):self.send();self.assertIn('apagado',self.app.stop_reason)
        self.account.paused=True;self.account.save();self.send();self.assertIn('pausa',self.app.stop_reason)
        self.assertEqual(self.fake.state.get('application_calls',[]),[])
    def test_service_pushback_pauses_account_and_keeps_stop_reason(self):
        with patch.object(self.fake,'application_open',side_effect=ConnectorError('Cuenta detenida',pause=True)):
            self.send()
        self.account.refresh_from_db();self.assertTrue(self.account.paused);self.assertIn('detenida',self.app.stop_reason)


class AutoPrepareTests(EmploymentBase):
    """After a round, the fit Easy Apply offers are prepared on their own; nothing is ever sent without approval."""
    def setUp(self):
        super().setUp()
        env=patch.dict(os.environ,{'POSTULACIONES_ENVIO_ENABLED':'true','POSTULACIONES_PREPARAR_SOLAS':'true','POSTULACIONES_TOPE_DIARIO':'2',
                                   'POSTULACIONES_SIN_APROBACION':'false'})
        env.start();self.addCleanup(env.stop)
        self.resume=Resume.objects.create(account=self.account,member=self.member,file='synthetic.pdf',name='cv-ejemplo.pdf',uploaded_to_linkedin=True)
        self.offers=[self.new_offer(str(200+i),eligibility='apta',apply_kind='linkedin') for i in range(3)]
    def jobs(self):return Job.objects.filter(kind='send_job_application').count()
    def test_fit_easy_apply_offers_are_queued_up_to_the_days_cap_with_the_resume_linkedin_has(self):
        self.assertEqual(postulaciones.prepare_fit(self.account,self.offers),2)
        apps=JobApplication.objects.filter(offer__in=self.offers)
        self.assertEqual([(a.channel,a.resume_id,a.approved_at,a.form) for a in apps],[('linkedin',self.resume.pk,None,{'browser':True})]*2)
        self.assertEqual(self.jobs(),0)  # they wait: the autopilot opens them one at a time
        self.assertEqual(postulaciones.prepare_fit(self.account,self.offers),0)  # the day's cap is spent
        self.assertEqual([postulaciones.resume_waiting(self.account) for _ in range(2)],[1,1]);self.assertEqual(self.jobs(),2)
        first=apps.order_by('created_at').first();self.assertEqual(first.form['tries'],2)
        first.form=dict(first.form,tries=postulaciones.MAX_TRIES);first.save()
        self.assertEqual(postulaciones.resume_waiting(self.account),1)  # the first gave up; the second one goes
        first.refresh_from_db();self.assertFalse(first.stop_reason.startswith(postulaciones.WAITING))
        self.assertEqual(self.jobs(),3)
    def test_a_form_that_could_not_be_closed_holds_the_queue(self):
        postulaciones.prepare_fit(self.account,self.offers)
        JobApplication.objects.filter(offer=self.offers[0]).update(stop_reason='Se detuvo. '+postulaciones.UNCLOSED+'; revisa LinkedIn a mano.')
        self.assertEqual(postulaciones.resume_waiting(self.account),0);self.assertEqual(self.jobs(),0)
    def test_a_form_the_services_budget_never_let_open_waits_instead_of_stopping_for_good(self):
        app=JobApplication.objects.create(account=self.account,offer=self.offers[0],resume=self.resume,form={'browser':True})
        hechos.set_fact(self.member,'empleo.telefono',{'texto':'5550199'},'user:test','Synthetic confirmed phone')
        error=ConnectorError('Servicio navegador: presupuesto de la cuenta agotado en application_open; vuelve a haber cupo en 42 min.',kind='budget',retry_after=2520)
        with patch.object(self.fake,'application_open',side_effect=error):postulaciones.send(app,user=self.gustavo,connector=self.fake)
        app.refresh_from_db();self.assertEqual(app.state,'preparando');self.assertTrue(app.stop_reason.startswith(postulaciones.WAITING))
        self.assertEqual(postulaciones.resume_waiting(self.account),1)
    def test_other_offers_and_an_offer_that_already_has_an_application_are_left_alone(self):
        rows=[self.new_offer('300',eligibility='dudosa',apply_kind='linkedin'),self.new_offer('301',eligibility='apta',apply_kind='externa'),
              self.new_offer('302',eligibility='apta',apply_kind='linkedin',status='descartada'),self.offers[0]]
        JobApplication.objects.create(account=self.account,offer=self.offers[0],state='descartada')
        self.assertEqual(postulaciones.prepare_fit(self.account,rows),0);self.assertEqual(self.jobs(),0)
    def test_doubtful_offers_go_after_the_fit_ones_when_volume_comes_first_but_never_one_with_a_barrier(self):
        rows=[self.new_offer('400',eligibility='dudosa',apply_kind='linkedin',reasons=['no_lo_dice']),
              self.new_offer('401',eligibility='dudosa',apply_kind='linkedin',reasons=['solo_residentes','latinoamerica']),
              self.new_offer('402',eligibility='dudosa',apply_kind='linkedin',reasons=['pide_ciudadania_o_permiso']),
              self.new_offer('403',eligibility='no_apta',apply_kind='linkedin',reasons=['pide_mas_anios']),self.offers[0]]
        self.assertEqual(postulaciones.prepare_fit(self.account,rows[:4]),0)
        with patch.dict(os.environ,{'POSTULACIONES_DUDOSAS':'true','POSTULACIONES_TOPE_DIARIO':'10'}):
            self.assertEqual(postulaciones.prepare_fit(self.account,rows),2)
        made=list(JobApplication.objects.order_by('created_at').values_list('offer__external_id',flat=True))
        self.assertEqual(made,[self.offers[0].external_id,'400'])

    def test_off_paused_or_without_a_resume_on_linkedin_nothing_is_prepared(self):
        with patch.dict(os.environ,{'POSTULACIONES_PREPARAR_SOLAS':'false'}):self.assertEqual(postulaciones.prepare_fit(self.account,self.offers),0)
        with patch.dict(os.environ,{'POSTULACIONES_ENVIO_ENABLED':'false'}):self.assertEqual(postulaciones.prepare_fit(self.account,self.offers),0)
        self.account.paused=True;self.assertEqual(postulaciones.prepare_fit(self.account,self.offers),0);self.account.paused=False
        Resume.objects.update(uploaded_to_linkedin=False)
        self.assertEqual(postulaciones.prepare_fit(self.account,self.offers),0)
        self.assertFalse(JobApplication.objects.exists())


class ReviewShapeTests(SimpleTestCase):
    """The real review page (observed 2026-12-19), in synthetic form: one block of two <p> per answer."""
    def tree(self,*blocks,resume='cv-ejemplo.pdf'):
        from team_backend.formularios_empleo import Tree
        html=('<section><h3>Revisa tu solicitud</h3><div><h4>Contact info</h4><div><div><p><span>Ada Ejemplo</span></p></div></div>'
              +''.join(f'<div><p>{label}</p><p>{value}</p></div>' for label,value in blocks)
              +f'</div><div><h4>Resume</h4><p>Selecciona o carga un currículum</p><div><p>PDF</p><div><p><span>{resume}</span></p></div></div></div>'
              '<div role="checkbox" aria-checked="false"><div><input type="checkbox" id="f"><label for="f"></label></div><p>Sigue a Empresa Ejemplo</p></div></section>')
        tree=Tree();tree.feed(html);return tree
    def bank(self,**changes):
        rows={'first':{'text':'First name*','answer':'Ada','kind':'text','source':'empleo.formulario.a'},
              'phone':{'text':'Mobile phone number*','answer':'5550199','kind':'text','source':'empleo.telefono'},
              'code':{'text':'Código del país*','answer':'País 2 (+2)','kind':'select','source':'empleo.telefono'},
              'letter':{'text':'Cover letter','answer':'','kind':'text','source':'regla:opcional_en_blanco'},
              'cv':{'text':'Resume*','answer':'cv-ejemplo.pdf','kind':'radio','source':'curriculum:1'},
              'file':{'text':'Resume*','answer':'','kind':'file','source':'regla:curriculum_guardado'},
              'follow':{'text':'Sigue a Empresa Ejemplo','answer':'false','kind':'checkbox','source':'regla:no_seguir_empresa'}}
        for key,value in changes.items():rows[key]=dict(rows[key],answer=value)
        return rows
    PAIRS=(('First name','Ada'),('Mobile phone number','5550199'))
    def test_the_review_shows_our_answers_and_nothing_else(self):
        self.assertTrue(postulaciones._review_shown(self.tree(*self.PAIRS),self.bank()))
        self.assertTrue(postulaciones._review_shown(self.tree(*self.PAIRS,('Cover letter','')),self.bank()))
    def test_a_value_that_is_not_ours_an_extra_answer_or_a_missing_one_does_not_pass(self):
        self.assertFalse(postulaciones._review_shown(self.tree(('First name','Otra'),self.PAIRS[1]),self.bank()))
        self.assertFalse(postulaciones._review_shown(self.tree(*self.PAIRS,('Expected salary','1')),self.bank()))
        self.assertFalse(postulaciones._review_shown(self.tree(self.PAIRS[0]),self.bank()))
        self.assertFalse(postulaciones._review_shown(self.tree(*self.PAIRS,('Cover letter','Texto viejo')),self.bank()))
        self.assertFalse(postulaciones._review_shown(self.tree(*self.PAIRS,resume='cv-otro.pdf'),self.bank()))
        self.assertFalse(postulaciones._review_shown(self.tree(),self.bank()))


class AgentSendTests(EmploymentBase):
    """POSTULACIONES_AGENTE: the general agent of the service fills and sends; the backend records what it reports."""
    def setUp(self):
        super().setUp()
        env=patch.dict(os.environ,{'POSTULACIONES_ENVIO_ENABLED':'true','POSTULACIONES_SIN_APROBACION':'true',
                                   'POSTULACIONES_AGENTE':'true','POSTULACIONES_TOPE_DIARIO':'5'})
        env.start();self.addCleanup(env.stop)
        asks=patch.object(postulaciones,'AGENT_ASKS',(0,3));asks.start();self.addCleanup(asks.stop)
        self.resume=Resume.objects.create(account=self.account,member=self.member,file='synthetic.pdf',name='cv-ejemplo.pdf')
        self.app=JobApplication.objects.create(account=self.account,offer=self.offer,resume=self.resume)
        hechos.set_fact(self.member,'empleo.telefono',{'texto':'5550199'},'user:test','Synthetic confirmed phone')
    def send(self,**result):
        self.fake.state['agent_result']={'reason':'','answers':[],'steps':4,**result}
        out=postulaciones.send(self.app,user=self.gustavo,connector=self.fake)
        self.app.refresh_from_db();self.offer.refresh_from_db();return out
    def test_what_the_page_confirmed_is_recorded_as_sent_with_the_agents_answers(self):
        self.assertEqual(self.send(state='enviada',answers=[{'question':'First name','answer':'Ada'}]),'enviada')
        self.assertEqual(self.fake.state['application_calls'],['agent','agent_status'])
        self.assertEqual(self.fake.state['agent_data']['curriculum'],'cv-ejemplo.pdf')
        self.assertEqual(self.fake.state['agent_data']['candidato']['empleo.telefono'],'5550199')
        self.assertEqual((self.app.sent_snapshot['motor'],self.app.sent_snapshot['respuestas'][0]['answer']),('agente','Ada'))
        self.assertTrue(self.app.sent_at);self.assertEqual(self.offer.status,'postulada')
        self.assertTrue(Notification.objects.filter(member=self.member,kind='job_application_sent').exists())
    def test_a_send_linkedin_does_not_show_or_a_run_that_never_ends_is_uncertain_and_not_repeated(self):
        self.assertEqual(self.send(state='incierta'),'preparando')
        self.assertIsNone(self.app.sent_at);self.assertTrue(self.app.submit_attempted_at);self.assertIn('pudo haber salido',self.app.stop_reason)
        self.app.submit_attempted_at=None;self.app.save()
        self.send(state='corriendo')
        self.assertEqual(self.fake.state['application_calls'].count('agent_status'),4)
        self.assertIsNone(self.app.sent_at);self.assertTrue(self.app.submit_attempted_at)
    def test_a_form_that_demands_what_he_lacks_is_discarded_and_a_stopped_one_can_be_tried_again(self):
        self.assertEqual(self.send(state='detenida',reason='No cargó el formulario.'),'preparando')
        self.assertIsNone(self.app.submit_attempted_at);self.assertIn('No cargó el formulario.',self.app.stop_reason)
        self.assertEqual(self.send(state='descartar',reason='Exige autorización de trabajo.'),'descartada')
        self.assertEqual(self.offer.status,'descartada');self.assertIsNone(self.app.sent_at)

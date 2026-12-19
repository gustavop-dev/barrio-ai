"""The team drafts a free-text answer from the member's confirmed profile, and she confirms it. Synthetic profile and
forms; the provider is a scripted stand-in, so no model runs."""
import json
from team_backend import hechos, postulaciones, preguntas, respuestas_empleo as answers
from team_backend.formularios_empleo import FormPage, Question
from team_backend.models import TeamQuestion
from team_backend.tests.test_postulaciones import EmploymentBase

PROFILE='empleo.perfil.experiencia'
DRAFT='I have built backend services in Python and Django for four years at Empresa inventada.'


class DraftBase(EmploymentBase):
    def setUp(self):
        super().setUp()
        hechos.set_fact(self.member,PROFILE,{'texto':'Cuatro años de backend en Python y Django en Empresa inventada.','uso_publico':False},'user:test','Sintético')
        self.drafts=[{'question':'saas','answer':DRAFT,'sources':[PROFILE]}];self.supported=True;self.purposes=[]
        self.provider.side_effect=self.model

    def model(self,system,message,**kwargs):
        self.purposes.append(kwargs['purpose'])
        if kwargs['purpose']=='job-application-draft':return {'text':json.dumps({'drafts':self.drafts})}
        if kwargs['purpose']=='job-application-draft-verify':
            return {'text':json.dumps({'checks':[{'question':b['question'],'supported':self.supported} for b in json.loads(message)['borradores']]})}
        return {'text':json.dumps({'answers':[]})}

    def page(self,*extra):
        return FormPage([Question('saas','Describe your backend experience.','text',required=True),*extra])

    def question(self,app):return TeamQuestion.objects.get(pk=app.pending_questions[0])


class DraftTests(DraftBase):
    def test_a_free_text_question_arrives_as_a_draft_to_confirm_and_is_nobodys_fact_until_then(self):
        app=self.prepare();question=self.question(app)
        self.assertEqual((app.state,question.kind,question.proposed_value),('esperando_miembro','confirm',{'texto':DRAFT}))
        self.assertNotIn(question.memory_key,postulaciones._snapshot(self.member)[0])
        self.assertEqual(app.answers[0]['answer'],'preguntar');self.assertNotIn('proposal',app.answers[0])

    def test_accepting_the_draft_makes_it_her_answer_and_the_application_ready(self):
        app=self.prepare()
        preguntas.answer(self.gustavo,self.question(app).pk,accept=True)
        self.worker_runs(app)
        self.assertEqual((app.state,app.answers[0]['answer']),('lista',DRAFT))

    def test_her_correction_replaces_the_draft(self):
        app=self.prepare()
        preguntas.answer(self.gustavo,self.question(app).pk,text='Four years of Python backends.')
        self.worker_runs(app)
        self.assertEqual((app.state,app.answers[0]['answer']),('lista','Four years of Python backends.'))

    def worker_runs(self,app):
        from team_backend import jobs
        jobs.process_one(self.worker);app.refresh_from_db()

    def test_a_draft_the_check_does_not_support_is_dropped_and_the_plain_question_is_asked(self):
        self.supported=False
        question=self.question(self.prepare())
        self.assertEqual((question.kind,question.proposed_value),('ask',{}))

    def test_a_draft_that_cites_nothing_or_something_outside_the_profile_is_dropped(self):
        for sources in ([],['empleo.telefono'],['empleo.perfil.inventada']):
            with self.subTest(sources=sources):
                rows=answers.propose(self.page(),[answers.ask_answer(q) for q in self.page().questions],
                                     {PROFILE:{'texto':'x'},'empleo.telefono':{'texto':'1'}},{})
                self.drafts=[{'question':'saas','answer':DRAFT,'sources':sources}]
                rows=answers.propose(self.page(),[answers.ask_answer(q) for q in self.page().questions],
                                     {PROFILE:{'texto':'x'},'empleo.telefono':{'texto':'1'}},{})
                self.assertNotIn('proposal',rows[0])

    def test_the_model_saying_it_cannot_answer_leaves_the_plain_question(self):
        self.drafts=[{'question':'saas','answer':'preguntar','sources':[]}]
        self.assertEqual(self.question(self.prepare()).kind,'ask')
        self.assertNotIn('job-application-draft-verify',self.purposes)

    def test_without_a_profile_nothing_is_drafted_and_no_call_is_paid(self):
        hechos.set_fact(self.member,PROFILE,{'retirado':True},'user:test','Sintético')
        rows=answers.propose(self.page(),[answers.ask_answer(q) for q in self.page().questions],{'empleo.telefono':{'texto':'1'}},{})
        self.assertNotIn('proposal',rows[0]);self.assertEqual(self.purposes,[])

    def test_a_form_that_forbids_generated_text_is_never_drafted(self):
        clause=Question('own','I agree to use only my own words. The use of AI or other generated content will disqualify my application.','select',['Yes','No'],True)
        self.page=lambda:FormPage([Question('saas','Describe your backend experience.','text',required=True),clause])
        app=self.prepare()
        kinds=set(TeamQuestion.objects.filter(pk__in=app.pending_questions).values_list('kind',flat=True))
        self.assertEqual(kinds,{'ask'});self.assertNotIn('job-application-draft',self.purposes)

    def test_a_form_about_ai_work_is_not_mistaken_for_one_that_forbids_it(self):
        for text in ('Describe your experience with LLM agents and generative AI.','How do you use AI tools in your daily work?'):
            self.assertFalse(answers.forbids_ai(FormPage([Question('a',text,'text')])),text)
        for text in ('Please answer in your own words.','AI-generated answers are rejected.','Do not use ChatGPT for this answer.','Responde con tus propias palabras.'):
            self.assertTrue(answers.forbids_ai(FormPage([Question('a',text,'text')])),text)

    def test_salary_years_contact_and_non_text_questions_are_never_drafted(self):
        page=FormPage([Question('pay','What is your salary expectation?','text'),Question('years','Years of experience with Python?','text'),
                       Question('mail','Email','text',native_type='email'),Question('level','Seniority','select',['Mid','Senior'])])
        rows=answers.propose(page,[answers.ask_answer(q) for q in page.questions],{PROFILE:{'texto':'x'}},{})
        self.assertTrue(all('proposal' not in r for r in rows));self.assertEqual(self.purposes,[])

    def test_the_first_model_cannot_fill_free_text_from_the_profile_on_its_own(self):
        page=self.page();row={'question':'saas','answer':DRAFT,'source':PROFILE,'certainty':1}
        self.assertEqual(answers.verify(page,[row],{PROFILE:{'texto':'x'}},{})[0]['answer'],'preguntar')

    def test_a_provider_failure_leaves_the_plain_question(self):
        self.provider.side_effect=RuntimeError('sin proveedor')
        rows=answers.propose(self.page(),[answers.ask_answer(q) for q in self.page().questions],{PROFILE:{'texto':'x'}},{})
        self.assertNotIn('proposal',rows[0])


class PrivacyNoticeTests(DraftBase):
    def test_a_privacy_notice_is_accepted_by_her_standing_decision_without_asking(self):
        notice=Question('p',"Please confirm that you have read and agree to the company's Recruitment Privacy Notice and Privacy Policy.",'select',['Acknowledge/Confirm'],True)
        box=Question('b','I accept the privacy policy','checkbox',required=True)
        rows=answers.verify(FormPage([notice,box]),[],{},{})
        self.assertEqual([(r['answer'],r['source']) for r in rows],[('Acknowledge/Confirm','regla:aviso_privacidad'),('true','regla:aviso_privacidad')])

    def test_other_consents_and_unclear_options_are_still_asked(self):
        cases=[Question('m','I agree to receive marketing emails','checkbox'),
               Question('t','Do you agree to the terms of the assessment?','select',['Yes','No']),
               Question('p','Privacy policy','select',['Option A','Option B']),
               Question('q','Privacy notice','select',['Yes','I agree'])]
        rows=answers.verify(FormPage(cases),[],{},{})
        self.assertEqual([r['answer'] for r in rows],['preguntar']*4)


class JudgmentTests(DraftBase):
    """The member's standing order: what the strict rules leave open is answered with judgment instead of asked."""
    def setUp(self):
        import os
        from unittest.mock import patch
        super().setUp()
        env=patch.dict(os.environ,{'POSTULACIONES_CRITERIO':'true'});env.start();self.addCleanup(env.stop)
        self.decided=[]

    def model(self,system,message,**kwargs):
        if kwargs['purpose']=='job-application-decide':
            self.purposes.append(kwargs['purpose']);self.asked=json.loads(message)
            return {'text':json.dumps({'answers':self.decided})}
        return super().model(system,message,**kwargs)

    def decide(self,page,rows=None,**kwargs):
        rows=rows or [answers.ask_answer(q) for q in page.questions]
        return answers.decide(page,rows,postulaciones._snapshot(self.member)[0],{},**kwargs)

    def test_open_questions_are_answered_and_an_answer_that_does_not_fit_its_control_stays_open(self):
        page=FormPage([Question('go','Years of experience with Go','number',required=True),
                       Question('permit','Are you authorized to work in Example Country?','radio',options=['Yes','No'],required=True),
                       Question('city','Tax identification number','text',required=True),Question('own','Mobile phone number','text',required=True)])
        self.decided=[{'question':'go','answer':'0'},{'question':'permit','answer':'Maybe'},{'question':'city','answer':'preguntar'},
                      {'question':'own','answer':'5550100'}]
        rows=self.decide(page,skip={'own'})
        self.assertEqual([(r['answer'],r['source']) for r in rows],[('0','criterio'),('preguntar',''),('preguntar',''),('preguntar','')])
        self.assertEqual([q['id'] for q in self.asked['preguntas']],['go','permit','city'])
        self.assertIn(PROFILE,self.asked['memoria_confirmada'])

    def test_a_verified_draft_is_used_as_the_answer(self):
        page=self.page();rows=self.decide(page,[dict(answers.ask_answer(page.questions[0]),proposal=DRAFT)])
        self.assertEqual(rows,[{'question':'saas','answer':DRAFT,'source':'criterio:perfil','certainty':1}])
        self.assertNotIn('job-application-decide',self.purposes)

    def test_off_or_on_a_form_that_forbids_generated_text_nothing_is_decided(self):
        import os
        from unittest.mock import patch
        self.decided=[{'question':'saas','answer':'x'}];page=self.page()
        with patch.dict(os.environ,{'POSTULACIONES_CRITERIO':'false'}):self.assertEqual(self.decide(page)[0]['answer'],'preguntar')
        own=self.page(Question('own','I agree to use only my own words in this application.','checkbox',required=True))
        self.assertEqual([r['answer'] for r in self.decide(own)],['preguntar','preguntar'])
        self.assertEqual(self.purposes,[])

"""What Gustavo tells about himself in his own capture «para un post» is a fact he authorized for the piece that uses
it (17/12/2026: what he chose to share is his to share). Docs: motor-editorial.md EDI-17 (7 to 12), EDI-07 (6) and
captura.md CAP-08 (1b). No network and no spend: Claude is the fake of EditorialBase."""
import hashlib
import json
from django.test import SimpleTestCase
from django.utils import timezone
from team_backend import autopiloto, capturas, editorial, guardas, operador, temas
from team_backend.models import ActionProposal, Capture, EditorialPiece
from team_backend.tests.test_publicacion import GOOD_POST, EditorialBase, answers

NOTE=('Este plato de pasta en Nueva York fue mi pequeña celebración del año. Hace poco más de un año pasé por una situación '
      'personal difícil. Escucho podcasts de emprendedores casi todas las mañanas.')
PERSONAL_POST='''This plate of pasta in New York was my small celebration for the year.

A little over a year ago I went through a hard personal situation. I did not plan a big milestone to mark the way out of it. I kept working, kept learning, and most mornings I listened to podcasts from entrepreneurs who had rebuilt something after a bad stretch.

What stayed with me is simple: recovery rarely looks like a launch. It looks like ordinary days that slowly stop feeling heavy. For a founder that matters, because the product decisions made while worn down are usually the ones paid for later. Slowing the roadmap for a quarter costs less than shipping the wrong thing with no energy left to fix it.

So the celebration was small on purpose. One dinner, one city I wanted to see, and a quiet note to myself that the year counted.

What is the smallest way you have marked a year that was harder than it looked from outside?'''
WORK_NOTE='Hace tres años lancé ProjectApp con 12 clientes y casi nadie lo sabe.'
FIGURES_POST=GOOD_POST.replace('\n\nFounders often','\n\nThree years ago I launched ProjectApp with 12 clients.\n\nFounders often',1)
MEMORY_KEYS={'public_facts','private_guidance','orientation'}


def own(text=NOTE,ident='c-1'):
    return [{'id':ident,'text':text}]


class OwnWordsGuardTests(SimpleTestCase):
    """guardas: his own words back a first-person sentence like a fact does; nothing else does."""

    def test_a_first_person_fact_of_his_capture_is_not_an_invented_experience(self):
        text='Three years ago I launched my company with almost nobody watching.'
        self.assertEqual(len(guardas.invented_experience(text,[])),1)  # as before: nothing confirmed, nothing backs it
        self.assertEqual(guardas.invented_experience(text,[],own=own(WORK_NOTE)),[])
        self.assertEqual(guardas.invented_experience(text,[],own=WORK_NOTE),[])  # the words as plain text too

    def test_a_fact_in_neither_his_facts_nor_his_capture_is_still_flagged(self):
        facts=[{'key':'trayectoria.projectapp','fact':'Founder of ProjectApp, a custom software studio.'}]
        invented='We shipped a rocket to Mars.'
        for public in ([],facts):
            flagged=guardas.invented_experience(invented,public,own=own(WORK_NOTE))
            self.assertEqual(len(flagged),1,public);self.assertIn('Atribuye a Gustavo una experiencia',flagged[0])
        self.assertEqual(guardas.invented_experience(invented,[],own=[]),guardas.invented_experience(invented,[]))  # no words: as before

    def test_a_figure_he_said_is_his_and_another_one_is_invented(self):
        said='I launched ProjectApp with 12 clients.'
        self.assertTrue(guardas.invented_figures(said,[]))
        self.assertEqual(guardas.invented_figures(said,[],own=own(WORK_NOTE)),[])
        self.assertEqual(guardas.invented_figures('I launched ProjectApp 3 years ago.',[],own=own(WORK_NOTE)),[])  # «tres años», spoken
        added=guardas.invented_figures('I launched ProjectApp and we cut costs 40% for my clients.',[],own=own(WORK_NOTE))
        self.assertEqual(len(added),1);self.assertIn('«40»',added[0])  # embellished: he never said it

    def test_the_post_rules_take_his_words_and_nothing_else_changes_without_them(self):
        self.assertTrue(any(i.startswith('Cifra sobre') for i in editorial.text_rules(FIGURES_POST,[],[])))
        self.assertEqual(editorial.text_rules(FIGURES_POST,[],[],own=own(WORK_NOTE)),[])
        self.assertEqual(editorial.text_rules(GOOD_POST,[],[],own=own(WORK_NOTE)),editorial.text_rules(GOOD_POST,[],[]))

    def test_the_verifier_reads_his_words_and_a_backed_sentence_is_not_pointed_out(self):
        piece=type('Piece',(),{'signals':[],'brief':{}})()
        text='Three years ago I launched my company with almost nobody watching.'
        before=editorial.verifier_payload(piece,{'public_facts':[]},{},text,[])
        self.assertIn('experience_flags',before);self.assertNotIn('owner_captures',before)  # the payload of before
        after=editorial.verifier_payload(piece,{'public_facts':[]},{},text,[],own=own(WORK_NOTE))
        self.assertEqual(after['owner_captures'],own(WORK_NOTE));self.assertNotIn('experience_flags',after)
        invented=editorial.verifier_payload(piece,{'public_facts':[]},{},'We shipped a rocket to Mars.',[],own=own(WORK_NOTE))
        self.assertEqual(len(invented['experience_flags']),1)  # in neither source: still pointed out to the verifier


class OwnWordsTests(SimpleTestCase):
    """capturas.own_words / owner_captures: only his note and transcript of an idea he sent for a post."""

    def idea(self,**extra):
        return dict({'id':'c-1','text':NOTE,'purpose':'post','publish_asap':False,'extra':False},**extra)

    def test_only_an_idea_he_sent_for_a_post_carries_his_words(self):
        self.assertEqual(capturas.own_words(self.idea()),NOTE)
        self.assertEqual(capturas.own_words(self.idea(purpose='propuesta')),NOTE)
        self.assertEqual(capturas.own_words(self.idea(purpose='')),'')  # the team classified it: he never said «para un post»
        self.assertEqual(capturas.own_words(self.idea(purpose='',publish_asap=True)),NOTE)  # he asked to publish it
        self.assertEqual(capturas.own_words(self.idea(purpose='',extra=True)),NOTE)  # he asked for a day and hour
        self.assertEqual(capturas.own_words(self.idea(purpose='dato')),'')
        self.assertEqual(capturas.own_words(None),'')

    def test_the_topic_the_team_proposed_is_not_his_words(self):
        topic='por qué los pilotos de agentes se quedan antes de producción'
        opinion='Yo pasé por eso con mi primer agente: lo apagué a las dos semanas.'
        idea=self.idea(text=temas.opinion_prefix(topic)+opinion,team_topic={'topic':topic,'source':'noticia'})
        self.assertEqual(capturas.own_words(idea),opinion)
        self.assertNotIn('pilotos',capturas.own_words(idea))
        # A text that does not start with the team's exact prefix gives nothing: the topic is never taken for his words.
        self.assertEqual(capturas.own_words(self.idea(text='Otro prefijo. Su opinión: '+opinion,team_topic={'topic':topic})),'')
        self.assertEqual(capturas.own_words(self.idea(text=temas.opinion_prefix('otro tema')+opinion,team_topic={'topic':topic})),'')

    def test_third_party_text_and_research_give_no_backing(self):
        research={'question':'agents','findings':[{'text':'Acme cut costs 40% with 12 agents.','source_ids':['web:1']}],
                  'sources':[{'id':'web:1','quoted_text':'We at Acme built 12 agents and cut our costs 40%.'}]}
        ideas=[self.idea(investigation=research,photos=[{'id':'p-1','note':'Una nota de la foto','ai_edit':'auto'}]),
               self.idea(id='c-2',text='Idea que el equipo clasificó: construí 30 agentes.',purpose=''),
               self.idea(id='c-3',text='No se usó en esta pieza: lancé 7 productos.')]
        words=capturas.owner_captures(ideas,['c-1','c-2','no-ofrecida','c-1'])
        self.assertEqual(words,[{'id':'c-1','text':NOTE}])  # used, his, for a post; once
        dumped=json.dumps(words,ensure_ascii=False)
        for foreign in ('Acme','40%','30 agentes','7 productos','nota de la foto'):self.assertNotIn(foreign,dumped)
        # So a figure of the research, of an unused idea or of an idea the team classified stays invented in his mouth.
        self.assertTrue(guardas.invented_figures('We built 12 agents and cut our costs 40%.',[],own=words))
        self.assertEqual(capturas.owner_captures(ideas,[]),[]);self.assertEqual(capturas.owner_captures([],['c-1']),[])

    def test_existing_verdicts_keep_their_context_hashes(self):
        memory={'public_facts':[{'key':'trayectoria.projectapp','fact':'Founder of ProjectApp.'}],'private_guidance':[],'orientation':'Más casos.'}
        stored=editorial.context_hashes(memory)
        digest=lambda value:hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()
        self.assertEqual(stored,{key:digest(memory[key]) for key in MEMORY_KEYS})  # the three hashes of always, byte for byte
        self.assertEqual(editorial.context_hashes(memory,[]),stored);self.assertEqual(editorial.context_hashes(memory,None),stored)
        current=editorial.context_hashes(memory,own())
        self.assertEqual(set(current),MEMORY_KEYS|{'owner_captures'});self.assertEqual({k:current[k] for k in stored},stored)
        self.assertTrue(editorial.same_context(stored,stored))
        self.assertTrue(editorial.same_context(stored,current))  # a verdict of before is not «changed» by the new key
        self.assertTrue(editorial.same_context(current,current))
        self.assertFalse(editorial.same_context(current,editorial.context_hashes(memory,own('Otra cosa.'))))
        self.assertFalse(editorial.same_context(current,stored))  # his capture is gone: that context did change
        self.assertFalse(editorial.same_context(stored,editorial.context_hashes(dict(memory,orientation='Otra.'))))

    def test_the_schemas_take_the_new_values(self):
        self.assertIn('owner_capture',editorial.CLAIM['properties']['kind']['enum'])
        self.assertIn('owner_capture',editorial.BRIEF_SCHEMA['properties']['evidence']['items']['properties']['kind']['enum'])
        self.assertIn('supported_owner_capture',
                      editorial.VERIFIER_SCHEMA['properties']['checked_claims']['items']['properties']['status']['enum'])
        for schema in (editorial.WRITER_SCHEMA['properties']['variant_a'],editorial.SELECTION_SCHEMA,editorial.REPAIR_SCHEMA,
                       editorial.REWORK_SCHEMA):
            self.assertIn('owner_capture',schema['properties']['claims']['items']['properties']['kind']['enum'])
        self.assertEqual(editorial.with_own({'text':'x'},[]),{'text':'x'})  # no words: no key at all
        self.assertEqual(editorial.with_own({'text':'x'},own()),{'text':'x','owner_captures':own()})


class OwnerCaptureCircuitTests(EditorialBase):
    def stages(self):
        return {purpose.split('-',1)[1]:(data,system) for purpose,data,system in self.calls}

    def personal_plan(self,idea):
        claim={'text':'A little over a year ago I went through a hard personal situation.','kind':'owner_capture','ref':str(idea.id)}
        plan=answers(final=PERSONAL_POST,claims=[claim])
        plan['director']=dict(plan['director'],ideas_used=[str(idea.id)],thesis='A small celebration after a hard year.',
                              evidence=[{'kind':'owner_capture','ref':str(idea.id),'note':'Lo que él contó en su idea'}])
        plan['verificador']=dict(plan['verificador'],checked_claims=[{'text':claim['text'],'ref':claim['ref'],'status':'supported_owner_capture'}])
        return plan

    def test_what_he_told_about_himself_for_a_post_reaches_every_stage_and_goes_out(self):
        idea=Capture.objects.create(created_by=self.gustavo,note=NOTE,purpose='post',state='idea')
        piece=self.plan(self.personal_plan(idea))
        self.assertEqual((piece.state,piece.final_text),('ready',PERSONAL_POST),piece.note)
        stages=self.stages();words=[{'id':str(idea.id),'text':NOTE}]
        offered=stages['director'][0]['ideas_from_gustavo'][0]
        self.assertEqual((offered['id'],offered['own_facts']),(str(idea.id),True))
        self.assertNotIn('owner_captures',stages['director'][0])  # the director reads them as the idea's own text
        for name in ('redactor','seleccion','verificador'):
            self.assertEqual(stages[name][0]['owner_captures'],words,name);self.assertIn('owner_captures',stages[name][1],name)
        self.assertNotIn('owner_captures',stages['lectores'][0])  # the panel stays blind to her memory and authorship
        self.assertNotIn('experience_flags',stages['verificador'][0])
        self.assertEqual(piece.brief['evidence'][0]['kind'],'owner_capture')
        self.assertEqual(piece.selection['claims'][0]['kind'],'owner_capture')
        self.assertEqual(piece.verification['checked_claims'][0]['status'],'supported_owner_capture')
        self.assertEqual(piece.verification['blocking_reasons'],[])
        self.assertEqual(set(piece.verification['context']),MEMORY_KEYS|{'owner_captures'})
        self.assertEqual(capturas.piece_captures(piece),words)  # what a rework, the final gate or a replay read later
        self.assertEqual(piece.verification['context']['owner_captures'],editorial.context_hashes({},words)['owner_captures'])
        public,_=guardas.blocks()
        self.assertNotIn('pasta',json.dumps(public,ensure_ascii=False))  # per piece: never written to his memory

    def test_a_piece_without_his_words_sends_what_it_sent_before(self):
        piece=self.plan(answers())
        self.assertEqual(piece.state,'ready',piece.note)
        for name,(data,_) in self.stages().items():self.assertNotIn('owner_captures',data,name)
        self.assertEqual(set(piece.verification['context']),MEMORY_KEYS)
        with self.assertNumQueries(0):self.assertEqual(capturas.piece_captures(piece),[])

    def test_an_idea_the_team_classified_authorizes_nothing(self):
        idea=Capture.objects.create(created_by=self.gustavo,note=NOTE,state='idea')  # no «para un post»
        piece=self.plan(self.personal_plan(idea))
        stages=self.stages()
        self.assertIs(stages['director'][0]['ideas_from_gustavo'][0]['own_facts'],False)
        for name in ('redactor','seleccion','verificador'):self.assertNotIn('owner_captures',stages[name][0],name)
        self.assertEqual(capturas.piece_captures(piece),[])

    def test_of_an_idea_born_from_a_team_topic_only_his_opinion_is_his(self):
        topic='por qué los pilotos de agentes se quedan antes de producción'
        opinion='Hace poco más de un año pasé por una situación personal difícil y aprendí a frenar.'
        idea=Capture.objects.create(created_by=self.gustavo,note=temas.opinion_prefix(topic)+opinion,purpose='post',state='idea',
                                    routed_to={'photos':[],'team_topic':{'question':'q-1','topic':topic,'source':'noticia','url':''}})
        self.plan(self.personal_plan(idea))
        stages=self.stages()
        self.assertIs(stages['director'][0]['ideas_from_gustavo'][0]['own_facts'],True)
        for name in ('redactor','seleccion','verificador'):
            self.assertEqual(stages[name][0]['owner_captures'],[{'id':str(idea.id),'text':opinion}],name)

    def gate_piece(self,brief):
        now=timezone.now()
        piece=EditorialPiece.objects.create(account=self.official,slot_date=now.astimezone(operador.local_tz()).date(),
            scheduled_for=now-timezone.timedelta(hours=1),state='ready',final_text=FIGURES_POST,brief=brief,
            verification={'verdict':'ready_for_execution','text_sha256':hashlib.sha256(FIGURES_POST.encode()).hexdigest()})
        from team_backend.imagenes import fallback
        fallback(piece,'Fixture sin proveedores')
        proposal=operador.create_proposal(self.gustavo,None,'CONT-09',{'text':FIGURES_POST},citations=['LI-04-M005-K01'],source='agent',piece=piece)
        return proposal

    def test_the_final_gate_takes_a_figure_he_said_and_still_stops_one_nobody_said(self):
        idea=Capture.objects.create(created_by=self.gustavo,note=WORK_NOTE,purpose='post',state='usado')
        figures=lambda proposal:[i for i in autopiloto.post_issues(ActionProposal.objects.get(pk=proposal.pk)) if i.startswith('Cifra sobre')]
        proposal=self.gate_piece({'ideas_used':[str(idea.id)]})
        self.assertEqual(figures(proposal),[])
        EditorialPiece.objects.filter(pk=proposal.piece_id).update(brief={'ideas_used':[]})
        self.assertEqual(len(figures(proposal)),1)  # no capture behind it: the rule of always

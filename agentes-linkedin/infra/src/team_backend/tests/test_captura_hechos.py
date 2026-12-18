"""What Gustavo tells about himself in his own capture «para un post» is a fact he authorized for the piece that uses
it (17/12/2026: what he chose to share is his to share). Docs: motor-editorial.md EDI-17 (7 to 15), EDI-07 (6),
captura.md CAP-08 (1b) and imagenes-en-publicaciones.md IMG-06 (3, 3b). No network and no spend: Claude is the fake of
EditorialBase."""
import hashlib
import json
from types import SimpleNamespace as NS
from unittest.mock import patch
from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from team_backend import autopiloto, capturas, editor_visual, editorial, guardas, imagenes, operador, temas
from team_backend.models import ActionProposal, Capture, ConnectorAccount, EditorialPiece, Member, Organization
from team_backend.tests.test_publicacion import GOOD_POST, EditorialBase, answers

NOTE=('Este plato de pasta en Nueva York fue mi pequeña celebración del año. Hace poco más de un año pasé por una situación '
      'personal difícil. Escucho podcasts de emprendedores casi todas las mañanas.')
# Its first sentence is worded as lived experience (guardas.EXPERIENCE: «This year I…») and only his capture backs it.
LIVED='This year I marked the end of a hard stretch with a plate of pasta in New York.'
PERSONAL_POST=LIVED+'''

A little over a year ago I went through a hard personal situation. I did not plan a big milestone to mark the way out of it. I kept working, kept learning, and most mornings I listened to podcasts from entrepreneurs who had rebuilt something after a bad stretch.

What stayed with me is simple: recovery rarely looks like a launch. It looks like ordinary days that slowly stop feeling heavy. For a founder that matters, because the product decisions made while worn down are usually the ones paid for later. Slowing the roadmap for a quarter costs less than shipping the wrong thing with no energy left to fix it.

So the celebration was small on purpose. One dinner, one city I wanted to see, and a quiet note to myself that the year counted.

What is the smallest way you have marked a year that was harder than it looked from outside?'''
WORK_NOTE='Hace tres años lancé Barrio desde Medellín con 12 clientes y casi nadie lo sabe.'
BACKED='Three years ago I launched Barrio from Medellín.'  # shares «barrio» and «medellin» with his note, nothing with FACTS
FACTS=[{'key':'trayectoria.projectapp','fact':'Founder of ProjectApp, a custom software studio.'}]
FIGURES_POST=GOOD_POST.replace('\n\nFounders often','\n\nThree years ago I launched Barrio with 12 clients.\n\nFounders often',1)
MEMORY_KEYS={'public_facts','private_guidance','orientation'}
STAGES_WITH_WORDS=('redactor','seleccion','verificador')


def own(text=NOTE,ident='c-1'):
    return [{'id':ident,'text':text}]


class OwnWordsGuardTests(SimpleTestCase):
    """guardas: his own words are one more backing for a first-person sentence; nothing else is."""

    def test_only_his_capture_backs_a_sentence_his_facts_do_not(self):
        for public in ([],FACTS):  # nothing confirmed, or facts that share no word with the sentence
            self.assertEqual(len(guardas.invented_experience(BACKED,public)),1,public)
            self.assertEqual(guardas.invented_experience(BACKED,public,own=own(WORK_NOTE)),[],public)
            self.assertEqual(guardas.invented_experience(BACKED,public,own=WORK_NOTE),[],public)  # the words as plain text too
            self.assertEqual(guardas.invented_experience(BACKED,public,own=[]),guardas.invented_experience(BACKED,public))

    def test_a_fact_in_neither_his_facts_nor_his_capture_is_still_flagged(self):
        invented='We shipped a rocket to Mars.'
        for public in ([],FACTS):
            flagged=guardas.invented_experience(invented,public,own=own(WORK_NOTE))
            self.assertEqual(len(flagged),1,public);self.assertIn('Atribuye a Gustavo una experiencia',flagged[0])

    def test_a_figure_he_said_is_his_and_another_one_is_invented(self):
        said='I launched Barrio with 12 clients.'
        self.assertEqual(len(guardas.invented_figures(said,FACTS)),1)
        self.assertEqual(guardas.invented_figures(said,FACTS,own=own(WORK_NOTE)),[])
        self.assertEqual(guardas.invented_figures('I launched Barrio 3 years ago.',FACTS,own=own(WORK_NOTE)),[])  # «tres años», spoken
        added=guardas.invented_figures('I launched Barrio and we cut costs 40% for my clients.',FACTS,own=own(WORK_NOTE))
        self.assertEqual(len(added),1);self.assertIn('«40»',added[0])  # embellished: he never said it

    def test_a_common_word_that_only_looks_like_a_number_backs_no_figure(self):
        figure=lambda text,words:guardas.invented_figures(text,[],own=words)
        self.assertEqual(len(figure('I closed 10 clients.','Ten cuidado con lo que prometes a mis clientes.')),1)  # «ten» is not 10
        self.assertEqual(len(figure('We hired 11 people.','I once thought hiring was the easy part.')),1)  # «once» is not 11
        self.assertEqual(len(figure('I closed 1000 clients.','Mil gracias a mis clientes.')),1)
        self.assertEqual(len(figure('We scaled to 100 customers.','Lo di cien por ciento con mis clientes.')),1)
        self.assertEqual(figure('I closed 10 clients.','Cerré diez clientes.'),[])
        self.assertEqual(figure('We hired 11 people.','We hired eleven people.'),[])
        self.assertEqual(figure('I closed 1000 clients.','Cerré 1.000 clientes.'),[])  # in digits it is his figure
        for word in ('ten','once','cien','mil','hundred','thousand'):self.assertNotIn(word,guardas.SPOKEN)

    def test_the_post_rules_take_his_words_and_nothing_else_changes_without_them(self):
        self.assertTrue(any(i.startswith('Cifra sobre') for i in editorial.text_rules(FIGURES_POST,[],[])))
        self.assertEqual(editorial.text_rules(FIGURES_POST,[],[],own=own(WORK_NOTE)),[])
        self.assertEqual(editorial.text_rules(GOOD_POST,[],[],own=own(WORK_NOTE)),editorial.text_rules(GOOD_POST,[],[]))

    def test_the_verifier_reads_his_words_and_a_backed_sentence_is_not_pointed_out(self):
        piece=NS(signals=[],brief={})
        before=editorial.verifier_payload(piece,{'public_facts':FACTS},{},BACKED,[])
        self.assertEqual(len(before['experience_flags']),1);self.assertNotIn('owner_captures',before)  # the payload of before
        after=editorial.verifier_payload(piece,{'public_facts':FACTS},{},BACKED,[],own=own(WORK_NOTE))
        self.assertEqual(after['owner_captures'],own(WORK_NOTE));self.assertNotIn('experience_flags',after)
        invented=editorial.verifier_payload(piece,{'public_facts':FACTS},{},'We shipped a rocket to Mars.',[],own=own(WORK_NOTE))
        self.assertEqual(len(invented['experience_flags']),1)  # in neither source: still pointed out to the verifier

    def test_what_he_wrote_for_the_post_is_not_a_leak_of_his_own_private_note(self):
        told='Hace poco más de un año pasé por una situación personal difícil.'
        private=[{'key':'nota.captura-9','guidance':told},
                 {'key':'objetivo.prioridad','guidance':'Priorizo a los founders que ya tienen clientes que pagan cada mes.'}]
        text='Lo cuento tal cual: hace poco más de un año pasé por una situación personal difícil y seguí.'
        self.assertEqual(guardas.private_leaks(text,private),['Reproduce orientación privada (nota.captura-9)'])
        self.assertEqual(guardas.private_leaks(text,private,own=own()),[])  # the same sentence is in his capture for this piece
        self.assertEqual(guardas.private_leaks(text,private,own=own('Otra idea, sin esa frase.')),
                         ['Reproduce orientación privada (nota.captura-9)'])
        # Everything else of his private memory stays private, whatever his capture says.
        other='Y además priorizo a los founders que ya tienen clientes que pagan cada mes.'
        self.assertEqual(guardas.private_leaks(text+' '+other,private,own=own()),['Reproduce orientación privada (objetivo.prioridad)'])
        # The fixed patterns (priorities, segment, conditions) stop the text even when his capture carries them.
        fixed='Mi regla es 60/40 entre lo mío y los contratos.'
        self.assertEqual(len(guardas.private_leaks(fixed,private,own=own(fixed))),1)
        self.assertEqual(editorial.text_rules(GOOD_POST+'\n\n'+fixed,[],private,own=own(fixed)),guardas.private_leaks(fixed,private))

    def test_a_sentence_copied_from_the_verified_post_is_not_judged_again_in_its_image(self):
        post=FIGURES_POST;line='Three years ago I launched Barrio with 12 clients.'
        card=json.dumps({'slides':[{'template':'cita','title':line.rstrip('.'),'alt':f'Card with a key idea of the post: “{line}”'}]},ensure_ascii=False)
        self.assertTrue(guardas.invented_experience(card,FACTS))
        self.assertEqual(guardas.invented_experience(card,FACTS,post=post),[])
        self.assertEqual(guardas.invented_experience(card,[],post=post),[])
        # Only word for word: another experience, or more experience around the copied sentence, is still flagged.
        self.assertEqual(len(guardas.invented_experience('We shipped a rocket to Mars.',FACTS,post=post)),1)
        self.assertTrue(guardas.invented_experience(json.dumps({'title':line+' And we built 40 agents for my clients'}),FACTS,post=post))
        self.assertTrue(guardas.invented_experience(card,FACTS,post=GOOD_POST))  # a post that does not say it
        piece=NS(final_text=post,brief={})
        imagenes._leaks(json.loads(card),FACTS,[],piece)  # the image's data: no ValueError
        with self.assertRaisesRegex(ValueError,'Cifra sobre'):imagenes._leaks(json.loads(card),FACTS,[],NS(final_text=GOOD_POST,brief={}))
        with self.assertRaisesRegex(ValueError,'Atribuye'):imagenes._leaks({'title':'We shipped a rocket to Mars.'},FACTS,[],piece)


class OwnWordsTests(SimpleTestCase):
    """capturas.own_words / owner_captures: only his note and transcript of an idea he sent for a post."""

    def idea(self,**extra):
        return dict({'id':'c-1','text':NOTE,'purpose':'post','publish_asap':False,'extra':False,'own_facts':True},**extra)

    def test_only_an_idea_offered_as_his_own_account_carries_his_words(self):
        self.assertEqual(capturas.own_words(self.idea()),NOTE)
        self.assertEqual(capturas.own_words(self.idea(own_facts=False)),'')  # he labelled it as something else
        self.assertEqual(capturas.own_words(self.idea(own_facts='true')),'')  # only the code's true
        self.assertEqual(capturas.own_words(None),'')

    def test_an_idea_frozen_before_own_facts_gives_nothing(self):
        """A cycle in flight across the deploy resumes with the ideas it froze: no key, no words, the payloads of before
        (the orchestrator compares every call with its checkpoint)."""
        frozen={k:v for k,v in self.idea(publish_asap=True,extra=True).items() if k!='own_facts'}
        self.assertEqual(capturas.own_words(frozen),'')
        self.assertEqual(capturas.owner_captures([frozen],['c-1']),[])
        payload={'brief':{},'sources':[]}
        self.assertIs(editorial.with_own(payload,capturas.owner_captures([frozen],['c-1'])),payload)  # the same object, untouched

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
               self.idea(id='c-2',text='Idea que el equipo clasificó: construí 30 agentes.',purpose='',own_facts=False),
               self.idea(id='c-3',text='No se usó en esta pieza: lancé 7 productos.')]
        words=capturas.owner_captures(ideas,['c-1','c-2','no-ofrecida','c-1'])
        self.assertEqual(words,[{'id':'c-1','text':NOTE}])  # used, his, for a post; once
        dumped=json.dumps(words,ensure_ascii=False)
        for foreign in ('Acme','40%','30 agentes','7 productos','nota de la foto'):self.assertNotIn(foreign,dumped)
        # So a figure of the research, of an unused idea or of an idea the team classified stays invented in his mouth.
        self.assertEqual(len(guardas.invented_figures('We built 12 agents and cut our costs 40%.',[],own=words)),1)
        self.assertEqual(len(guardas.invented_figures('I built 30 agents.',[],own=words)),1)
        self.assertEqual(capturas.owner_captures(ideas,[]),[]);self.assertEqual(capturas.owner_captures([],['c-1']),[])

    def test_existing_verdicts_keep_their_context_hashes(self):
        memory={'public_facts':FACTS,'private_guidance':[],'orientation':'Más casos.'}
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
        self.assertIn('owner_captures',editor_visual.REQUEST_SCHEMA['properties'])
        self.assertNotIn('owner_captures',editor_visual.REQUEST_SCHEMA['required'])  # requests of before still validate


class PieceCapturesTests(TestCase):
    """capturas.piece_captures: what a rework, the final gate, the image stage or a replay read of a stored piece."""

    def setUp(self):
        self.user=User.objects.create_user('gustavo-capturas')
        org=Organization.objects.create(name='ProjectApp',slug='projectapp')
        old=timezone.now()-timezone.timedelta(days=90)
        self.member=Member.objects.create(organization=org,user=self.user,display_name='Gustavo',role='Fundador',is_admin=True,created_at=old)
        self.other=Member.objects.create(organization=org,user=User.objects.create_user('ana-capturas'),display_name='Ana',role='Socia',
                                         created_at=old+timezone.timedelta(days=30))
        self.account=ConnectorAccount.objects.create(provider='fake',external_account_id='acc_capturas',label='Gustavo',member=self.member)

    def capture(self,note=WORK_NOTE,member=None,**extra):
        return Capture.objects.create(created_by=self.user,note=note,member=member or self.member,**dict({'purpose':'post','state':'usado'},**extra))

    def piece(self,brief,member=True,text=GOOD_POST):
        now=timezone.now();self.days=getattr(self,'days',0)+1  # one open piece per member and day: each on its own day
        return EditorialPiece.objects.create(account=self.account,slot_date=now.date()+timezone.timedelta(days=self.days),
                                             scheduled_for=now+timezone.timedelta(days=self.days),
                                             state='ready',final_text=text,brief=brief,member=self.member if member else None)

    def test_the_ids_its_preparation_kept_are_the_ones_read(self):
        mine=self.capture();unoffered=self.capture('Lancé 7 productos que nadie le ofreció a este director.')
        piece=self.piece({'ideas_used':[str(mine.id),str(unoffered.id),'no-es-un-id'],'own_captures':[str(mine.id)]})
        words=[{'id':str(mine.id),'text':WORK_NOTE}]
        self.assertEqual(capturas.piece_captures(piece),words)  # never the raw ideas_used: an id nobody offered gives nothing
        self.assertEqual(capturas.piece_captures(piece,legacy=False),words);self.assertEqual(editorial.owner_captures(piece),words)
        EditorialPiece.objects.filter(pk=piece.pk).update(member=None)  # a piece without a member: the member of its account
        self.assertEqual(capturas.piece_captures(EditorialPiece.objects.get(pk=piece.pk)),words)
        none=self.piece({'ideas_used':[str(mine.id)],'own_captures':[]},member=False)
        with self.assertNumQueries(0):self.assertEqual(capturas.piece_captures(none),[])  # it kept none: nothing is read

    def test_another_members_capture_never_backs_her_piece(self):
        hers=self.capture(member=self.other)
        for brief in ({'own_captures':[str(hers.id)]},{'ideas_used':[str(hers.id)]}):
            piece=self.piece(brief);self.assertEqual(capturas.piece_captures(piece),[],brief);piece.delete()
        piece=self.piece({'own_captures':[str(hers.id)]},member=False)
        self.assertEqual(capturas.piece_captures(piece),[])  # scoped by the member of the piece's account

    def test_an_undone_or_unsent_capture_gives_nothing(self):
        undone=self.capture('',state='deshecha');fact=self.capture(purpose='dato');asked=self.capture(purpose='dato',publish_asap=True)
        plain=self.capture(purpose='')  # no purpose: his idea all the same
        piece=self.piece({'own_captures':[str(undone.id),str(fact.id),str(asked.id),str(plain.id)]})
        self.assertEqual(capturas.piece_captures(piece),[{'id':str(asked.id),'text':WORK_NOTE},{'id':str(plain.id),'text':WORK_NOTE}])

    def test_a_piece_prepared_before_the_key_backs_its_guards_and_sends_nothing_to_a_model(self):
        mine=self.capture()
        piece=self.piece({'ideas_used':[str(mine.id)]},text=FIGURES_POST)  # no own_captures: prepared before this change
        words=[{'id':str(mine.id),'text':WORK_NOTE}]
        self.assertEqual(capturas.piece_captures(piece),words)  # the deterministic guards: they can only stop less
        self.assertEqual(capturas.piece_captures(piece,legacy=False),[])
        payload={'post':piece.final_text,'public_facts':[]}
        self.assertIs(imagenes.with_own(payload,piece),payload)  # the designer's and the visual check's request of before
        with patch.object(editor_visual,'gallery',return_value=[]),patch.object(editor_visual,'context_hash',return_value='h'),\
             patch.object(editor_visual,'recent_layouts',return_value=[]),patch.object(editor_visual,'referent_visual',return_value=''),\
             patch.object(imagenes,'week_images',return_value={}):
            self.assertNotIn('owner_captures',editor_visual.request(piece,[],[]))
            new=self.piece({'ideas_used':[str(mine.id)],'own_captures':[str(mine.id)]},member=False,text=FIGURES_POST)
            self.assertEqual(editor_visual.request(new,[],[])['owner_captures'],words)
        self.assertEqual(imagenes.with_own(payload,new),dict(payload,owner_captures=words))

    def test_the_image_guards_take_his_words(self):
        mine=self.capture()
        piece=self.piece({'own_captures':[str(mine.id)]});bare=self.piece({},member=False)
        imagenes._leaks({'title':BACKED},FACTS,[],piece)  # his capture backs it: no ValueError
        with self.assertRaisesRegex(ValueError,'Atribuye'):imagenes._leaks({'title':BACKED},FACTS,[],bare)
        with self.assertRaisesRegex(ValueError,'Atribuye'):imagenes._leaks({'title':'We shipped a rocket to Mars.'},FACTS,[],piece)
        private=[{'key':'nota.captura-9','guidance':WORK_NOTE}]
        imagenes._leaks({'title':WORK_NOTE},FACTS,private,piece)  # his own sentence, also a private note of his
        with self.assertRaisesRegex(ValueError,'orientación privada'):imagenes._leaks({'title':WORK_NOTE},FACTS,private,bare)
        piece.image_spec={'slides':[{'title':BACKED}]};bare.image_spec={'slides':[{'title':BACKED}]}
        self.assertEqual(editor_visual.live_issues(piece,FACTS,[]),[])
        self.assertTrue(any('Atribuye' in p for p in editor_visual.live_issues(bare,FACTS,[])))


class OwnerCaptureCircuitTests(EditorialBase):
    def stages(self):
        return {purpose.split('-',1)[1]:(data,system) for purpose,data,system in self.calls}

    def personal_plan(self,idea,*more):
        claim={'text':'A little over a year ago I went through a hard personal situation.','kind':'owner_capture','ref':str(idea.id)}
        plan=answers(final=PERSONAL_POST,claims=[claim])
        plan['director']=dict(plan['director'],ideas_used=[str(idea.id),*more],thesis='A small celebration after a hard year.',
                              evidence=[{'kind':'owner_capture','ref':str(idea.id),'note':'Lo que él contó en su idea'}])
        plan['verificador']=dict(plan['verificador'],checked_claims=[{'text':claim['text'],'ref':claim['ref'],'status':'supported_owner_capture'}])
        return plan

    def test_what_he_told_about_himself_for_a_post_reaches_every_stage_and_goes_out(self):
        idea=Capture.objects.create(created_by=self.gustavo,note=NOTE,purpose='post',state='idea')
        stale=Capture.objects.create(created_by=self.gustavo,note=WORK_NOTE,purpose='post',state='idea')  # never offered: too old
        Capture.objects.filter(pk=stale.pk).update(created_at=timezone.now()-timezone.timedelta(days=20))
        piece=self.plan(self.personal_plan(idea,str(stale.id)))
        self.assertEqual((piece.state,piece.final_text),('ready',PERSONAL_POST),piece.note)
        stages=self.stages();words=[{'id':str(idea.id),'text':NOTE}]
        offered=stages['director'][0]['ideas_from_gustavo']
        self.assertEqual([(i['id'],i['own_facts']) for i in offered],[(str(idea.id),True)])
        self.assertNotIn('owner_captures',stages['director'][0])  # the director reads them as the idea's own text
        for name in STAGES_WITH_WORDS:
            self.assertEqual(stages[name][0]['owner_captures'],words,name);self.assertIn('owner_captures',stages[name][1],name)
        self.assertNotIn('owner_captures',stages['lectores'][0])  # the panel stays blind to her memory and authorship
        # «This year I marked…» is worded as lived experience: his capture backs it, so it is not pointed out to the
        # verifier (without his words it is: test_a_capture_he_labelled_as_something_else_authorizes_nothing).
        self.assertEqual(len(guardas.experience_claims(PERSONAL_POST)),1)
        self.assertNotIn('experience_flags',stages['verificador'][0])
        self.assertEqual(piece.brief['evidence'][0]['kind'],'owner_capture')
        self.assertEqual(piece.brief['own_captures'],[str(idea.id)])  # ids only, and never the one nobody offered
        self.assertIn(str(stale.id),piece.brief['ideas_used'])
        self.assertEqual(piece.selection['claims'][0]['kind'],'owner_capture')
        self.assertEqual(piece.verification['checked_claims'][0]['status'],'supported_owner_capture')
        self.assertEqual(piece.verification['blocking_reasons'],[])
        self.assertEqual(set(piece.verification['context']),MEMORY_KEYS|{'owner_captures'})
        self.assertEqual(piece.verification['context']['owner_captures'],editorial.context_hashes({},words)['owner_captures'])
        self.assertEqual(capturas.piece_captures(piece),words)  # what a rework, the final gate or a replay read later
        self.assertEqual(capturas.piece_captures(piece,legacy=False),words)
        public,_=guardas.blocks()
        self.assertNotIn('pasta',json.dumps(public,ensure_ascii=False))  # per piece: never written to his memory

    def test_a_piece_without_his_words_sends_what_it_sent_before(self):
        piece=self.plan(answers())
        self.assertEqual(piece.state,'ready',piece.note)
        for name,(data,_) in self.stages().items():self.assertNotIn('owner_captures',data,name)
        self.assertEqual(set(piece.verification['context']),MEMORY_KEYS)
        self.assertEqual(piece.brief['own_captures'],[])
        with self.assertNumQueries(0):self.assertEqual(capturas.piece_captures(piece),[])

    def test_an_idea_he_sent_without_a_purpose_is_his_idea_for_a_post(self):
        # Production, 18/12/2026: his personal captures carry no purpose (the team routes them to the table).
        idea=Capture.objects.create(created_by=self.gustavo,note=NOTE,state='idea')
        piece=self.plan(self.personal_plan(idea))
        stages=self.stages()
        self.assertIs(stages['director'][0]['ideas_from_gustavo'][0]['own_facts'],True)
        for name in STAGES_WITH_WORDS:self.assertEqual(stages[name][0]['owner_captures'],[{'id':str(idea.id),'text':NOTE}],name)
        self.assertEqual(piece.brief['own_captures'],[str(idea.id)])

    def test_a_capture_he_labelled_as_something_else_authorizes_nothing(self):
        idea=Capture.objects.create(created_by=self.gustavo,note=NOTE,state='idea',purpose='dato')  # «Dato sobre mí»
        piece=self.plan(self.personal_plan(idea))
        stages=self.stages()
        self.assertIs(stages['director'][0]['ideas_from_gustavo'][0]['own_facts'],False)
        for name in STAGES_WITH_WORDS:self.assertNotIn('owner_captures',stages[name][0],name)
        self.assertEqual(len(stages['verificador'][0]['experience_flags']),1)  # the same sentence, now pointed out
        self.assertEqual(piece.brief['own_captures'],[]);self.assertEqual(capturas.piece_captures(piece),[])

    def test_a_cycle_frozen_before_the_deploy_resumes_with_the_payloads_of_before(self):
        """Its context has neither own_facts on the ideas nor the own_captures stamp: no stage gains owner_captures and its
        brief gains no key, so no checkpointed call changes (orquestacion: checkpoint_changed)."""
        idea=Capture.objects.create(created_by=self.gustavo,note=NOTE,purpose='post',state='idea')
        current=editorial._context
        def before(piece,now):
            context=current(piece,now);context.pop('own_captures')
            for item in context['director_input']['ideas_from_gustavo']:item.pop('own_facts')
            return context
        with patch.object(editorial,'_context',before):piece=self.plan(self.personal_plan(idea))
        stages=self.stages()
        self.assertNotIn('own_facts',stages['director'][0]['ideas_from_gustavo'][0])
        for name,(data,_) in stages.items():self.assertNotIn('owner_captures',data,name)
        self.assertNotIn('own_captures',piece.brief)
        self.assertEqual(capturas.piece_captures(piece,legacy=False),[])  # nor to a rework or its image later
        if piece.verification:self.assertEqual(set(piece.verification['context']),MEMORY_KEYS)

    def test_of_an_idea_born_from_a_team_topic_only_his_opinion_is_his(self):
        topic='por qué los pilotos de agentes se quedan antes de producción'
        opinion='Hace poco más de un año pasé por una situación personal difícil y aprendí a frenar.'
        idea=Capture.objects.create(created_by=self.gustavo,note=temas.opinion_prefix(topic)+opinion,purpose='post',state='idea',
                                    routed_to={'photos':[],'team_topic':{'question':'q-1','topic':topic,'source':'noticia','url':''}})
        self.plan(self.personal_plan(idea))
        stages=self.stages()
        self.assertIs(stages['director'][0]['ideas_from_gustavo'][0]['own_facts'],True)
        for name in STAGES_WITH_WORDS:
            self.assertEqual(stages[name][0]['owner_captures'],[{'id':str(idea.id),'text':opinion}],name)

    def gate_piece(self,brief):
        now=timezone.now()
        piece=EditorialPiece.objects.create(account=self.official,slot_date=now.astimezone(operador.local_tz()).date(),
            scheduled_for=now-timezone.timedelta(hours=1),state='ready',final_text=FIGURES_POST,brief=brief,
            verification={'verdict':'ready_for_execution','text_sha256':hashlib.sha256(FIGURES_POST.encode()).hexdigest()})
        imagenes.fallback(piece,'Fixture sin proveedores')
        return operador.create_proposal(self.gustavo,None,'CONT-09',{'text':FIGURES_POST},citations=['LI-04-M005-K01'],source='agent',piece=piece)

    def test_the_final_gate_takes_a_figure_he_said_and_still_stops_one_nobody_said(self):
        idea=Capture.objects.create(created_by=self.gustavo,note=WORK_NOTE,purpose='post',state='usado')
        figures=lambda proposal:[i for i in autopiloto.post_issues(ActionProposal.objects.get(pk=proposal.pk)) if i.startswith('Cifra sobre')]
        proposal=self.gate_piece({'ideas_used':[str(idea.id)],'own_captures':[str(idea.id)]})
        self.assertEqual(figures(proposal),[])
        EditorialPiece.objects.filter(pk=proposal.piece_id).update(brief={'ideas_used':[str(idea.id)]})  # prepared before the key
        self.assertEqual(figures(proposal),[])
        EditorialPiece.objects.filter(pk=proposal.piece_id).update(brief={'ideas_used':[str(idea.id)],'own_captures':[]})
        self.assertEqual(len(figures(proposal)),1)  # no capture behind it: the rule of always

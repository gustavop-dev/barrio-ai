"""«Temas del equipo» (temas.py): the weekly topic proposals from the referents' outliers and one web research, the
opinion question in Tu turno and the idea his answer becomes. No network and no spend: Claude and the web research are
patched, and the capture's understanding runs with LIVE_PROVIDERS=false."""
import json
import os
from datetime import datetime, timedelta
from unittest.mock import patch
from django.utils import timezone
from knowledge import memory
from team_backend import autopiloto, capturas, editorial, estrategia, modelos_crecimiento, operador, preguntas, research, temas
from team_backend.exceptions import Conflict
from team_backend.models import Capture, Job, ObservedPost, Referent, TeamQuestion, WebResearchRun
from team_backend.tests.test_publicacion import EditorialBase

POST=('Most teams ship an agent before they can say what a good answer looks like.\n\nWe spent three weeks writing evals '
      'before a single feature.\n\nThat is why the launch was boring, and boring is what you want in production.')
NEWS_URL='https://news.example.com/agents-report'
OPINION='Yo creo que sin evals propios un agente no debería tocar a un cliente; lo aprendí con el ERP.'


# Topics with no meaningful word in common: estrategia.same_topic never takes two of them for the same one.
DISTINCT=('evaluaciones antes del lanzamiento','precios por asiento frente a uso','contratar al primer ingeniero senior',
          'monolito modular contra microservicios','soporte humano detrás de un agente','deuda técnica durante una ronda',
          'privacidad de datos en prototipos','cuándo reescribir un producto heredado','métricas de retención tempranas')


def found(request):
    at=timezone.now().isoformat()
    return research.ResearchResult(request.public_question,'complete',at,
        (research.Finding('A lab published a study: most agent pilots stall before production.',('web:estudio',)),
         research.Finding('A vendor launched a hosted evaluation service.',('web:lanzamiento',))),
        (research.Source('web:estudio',NEWS_URL,'Why agent pilots stall','Most pilots never reach production.',at,site='news.example.com',
                         published='2026-12-14'),
         research.Source('web:lanzamiento','https://blog.example.org/evals','Hosted evals are here','A hosted service.',at,
                         site='blog.example.org',published='December 15, 2026')),
        usage={'model':'claude-sonnet-5-5','estimated_usd':0.05})


class TopicsBase(EditorialBase):
    def setUp(self):
        super().setUp()
        env=patch.dict(os.environ,{'TEAM_TOPICS_ENABLED':'true'});env.start();self.addCleanup(env.stop)
        self.grant(self.gustavo,'confirm_memory','propose_memory')
        self.now=timezone.now();self.day=self.now.astimezone(operador.local_tz()).date()
        self.requests=[];self.model_calls=[]

    def referent(self,slug,scores,text=POST):
        """A referent whose first post beat the others (stored outlier with seven posts or more, looser with fewer)."""
        ref=Referent.objects.create(account=self.official,public_identifier=slug,display_name=slug.title(),reason='Synthetic',
                                    kind='industria',provider_user_id='ACo'+slug)
        posts=[ObservedPost.objects.create(account=self.official,referent=ref,provider_post_id=f'activity:{slug}:{i}',
                   share_url=f'https://www.linkedin.com/feed/update/urn:li:activity:{slug}{i}',author_name=ref.display_name,
                   author_provider_id=ref.provider_user_id,text=text if i==0 else f'Filler post {slug} {i} about nothing special.',
                   posted_at=self.now-timedelta(days=3+i),reactions_count=score,comments_count=0) for i,score in enumerate(scores)]
        modelos_crecimiento.refresh(self.official,now=self.now)
        return posts

    def writer(self,topics=None,apt=True):
        """The cheap model: one topic per candidate, in its own words."""
        def fake(system,message,max_tokens=None,output_schema=None,effort=None,purpose='agent-run',model=None,**_):
            data=json.loads(message);self.model_calls.append((purpose,model,data,system))
            rows=[{'ref':c['ref'],'tema':(topics or {}).get(c['ref'],DISTINCT[(len(self.model_calls)*3+i)%len(DISTINCT)]),
                   'por_que':'A los founders les ayuda a decidir cuándo lanzar.','apto':apt} for i,c in enumerate(data['candidatos'])]
            return {'text':json.dumps({'temas':rows}),'model':model,'estimated_usd':0.001}
        return patch('knowledge.providers.claude',side_effect=fake)

    def web(self,side_effect=None):
        def run(request):
            self.requests.append(request);result=(side_effect or found)(request)
            # research.research keeps every result under its key: the idea reads it from there.
            WebResearchRun.objects.update_or_create(key=request.key,defaults={'request_hash':'x','state':result.status,'result':result.to_dict()})
            return result
        return _both(patch.object(estrategia,'story_research_available',return_value=True),
                     patch('team_backend.research.research',side_effect=run))

    def round(self,topics=None,web=True,apt=True):
        with self.writer(topics,apt):
            if not web:return temas.run(self.autobot,self.day)
            with self.web():return temas.run(self.autobot,self.day)

    def opinions(self):
        return list(TeamQuestion.objects.filter(kind='opinion').order_by('created_at'))

    def drain(self):
        from team_backend import jobs
        while jobs.process_one(self.worker):pass


class _both:
    def __init__(self,*patches):self.patches=patches
    def __enter__(self):
        for p in self.patches:p.start()
    def __exit__(self,*exc):
        for p in reversed(self.patches):p.stop()


class SwitchOffTests(TopicsBase):
    def test_off_nothing_is_queued_asked_or_added_to_the_prompts(self):
        self.referent('ana',[200,10,10,10,10,10,10,10])
        monday=datetime.combine(self.day-timedelta(days=self.day.weekday()),datetime.min.time(),tzinfo=operador.local_tz())+timedelta(hours=10)
        on_plan,on_director=estrategia.plan_system(),editorial.stage_system('director')
        self.assertIn('Temas del equipo',on_plan);self.assertIn('Temas del equipo',on_director)
        with patch.dict(os.environ,{'TEAM_TOPICS_ENABLED':'false'}):
            self.assertEqual(temas.queue(self.autobot,monday),0)
            self.assertNotIn('team_topics',autopiloto.tick(self.autobot,monday))
            with self.assertRaises(Conflict):temas.run(self.autobot,self.day)
            self.assertNotIn('Temas del equipo',estrategia.plan_system())
            self.assertNotIn('Temas del equipo',editorial.stage_system('director'))
            self.assertEqual(estrategia.plan_system()+temas.PLAN_RULES.replace('{nombre}','Gustavo').replace('{alias}','gustavo'),on_plan)
        self.assertFalse(Job.objects.filter(kind='propose_topics').exists())
        self.assertEqual(self.opinions(),[])

    def test_the_default_is_off(self):
        with patch.dict(os.environ):
            os.environ.pop('TEAM_TOPICS_ENABLED',None)
            self.assertFalse(temas.enabled())
        self.assertEqual((temas.per_round(),temas.per_week(),temas.max_open(),temas.research_reserve()),(2,4,3,2))
        self.assertEqual((temas.round_days(),temas.round_time().isoformat()),({0,3},'09:00:00'))
        with patch.dict(os.environ,{'TEAM_TOPICS_DAYS':'Martes, sábado, nada'}):self.assertEqual(temas.round_days(),{1,5})


class RoundTests(TopicsBase):
    def test_a_round_proposes_one_topic_from_an_outlier_and_one_from_the_web(self):
        post=self.referent('ana',[200,10,10,10,10,10,10,10])[0]
        self.assertTrue(ObservedPost.objects.get(pk=post.pk).outlier['flag'])
        report=self.round({f'outlier:{post.id}':'cuánto trabajo de evaluación hace falta antes de lanzar un agente',
                           'web:0':'por qué los pilotos de agentes se quedan antes de producción'})
        self.assertEqual({k:report[k] for k in ('asked','outliers','web')},{'asked':2,'outliers':1,'web':1})
        outlier,news=self.opinions()
        self.assertEqual((outlier.agent,outlier.origin,outlier.answer_type,outlier.state),
                         ('investigador_referentes',f'tema:outlier:{post.id}','text','open'))
        self.assertEqual(outlier.question,'Hablemos de esto: cuánto trabajo de evaluación hace falta antes de lanzar un agente. ¿Qué piensas tú?')
        self.assertEqual(outlier.purpose,'Ana publicó sobre esto y tuvo 20 veces su alcance habitual. A los founders les ayuda a decidir cuándo lanzar.')
        self.assertEqual(outlier.proposed_value['fuente'],{'tipo':'referente','post_id':str(post.id),'autor':'Ana','url':post.share_url,'veces':20.0})
        key=f'tool:temas:{self.day.isoformat()}'
        self.assertEqual((news.agent,news.origin),('director_editorial',f'tema:web:{key}:0'))
        self.assertEqual(news.question,'Hablemos de esto: por qué los pilotos de agentes se quedan antes de producción. ¿Qué piensas tú?')
        self.assertEqual(news.purpose,'Noticia del 14 dic: Why agent pilots stall — news.example.com. A los founders les ayuda a decidir cuándo lanzar.')
        self.assertEqual(news.proposed_value['fuente']['url'],NEWS_URL)
        for q in (outlier,news):
            self.assertAlmostEqual((q.deadline-q.created_at).total_seconds(),5*86400,delta=60)
            self.assertNotIn('evals before a single feature',q.question+q.purpose)  # the post is never quoted
        # One web research with a public question about the pillars, and one cheap call that reads the candidates.
        [request]=self.requests
        self.assertEqual((request.key,request.purpose,request.search),(key,'web-research-tool',True))
        self.assertEqual(research.safe_question(request.public_question),request.public_question)
        self.assertNotIn('Gustavo',request.public_question);self.assertIn(self.day.isoformat(),request.delivery)
        [(purpose,model,data,system)]=self.model_calls
        self.assertEqual((purpose,model),('team-topics','claude-haiku-5-5'))
        self.assertEqual([c['origen'] for c in data['candidatos']],['referente','noticia','noticia'])
        self.assertIn('Nunca cites un post',system)

    def test_the_card_in_tu_turno_carries_the_opinion_kind_and_its_source(self):
        post=self.referent('ana',[200,10,10,10,10,10,10,10])[0]
        self.round(web=False)
        [card]=self.human.get('/api/v1/tu-turno').json()['questions']
        question=card['question']
        self.assertEqual((card['type'],card['agent'],card['agent_label'],card['priority']),
                         ('pregunta','investigador_referentes','Investigador de referentes','cuando_puedas'))
        self.assertEqual((question['kind'],question['answer_type'],question['pending']),('opinion','text',True))
        self.assertEqual(question['proposed_value']['fuente']['url'],post.share_url)
        self.assertTrue(card['title'].startswith('Hablemos de esto: '));self.assertIn('Ana publicó sobre esto',card['body'])
        self.assertEqual([a['label'] for a in card['actions']],['Responder','Más tarde','No quiero compartir esto'])

    def test_without_stored_outliers_the_looser_ones_are_proposed_and_a_job_ad_never_is(self):
        loose=self.referent('nicho',[100,10,10])[0]  # too few posts for the stored rule
        ad=self.referent('empleo',[300,10,10],text="We're hiring! Join our team as a senior engineer. Apply now, open roles below.")[0]
        self.assertFalse(ObservedPost.objects.get(pk=loose.pk).outlier.get('flag'))
        self.round(web=False)
        refs=[c['ref'] for c in self.model_calls[0][2]['candidatos']]
        self.assertIn(f'outlier:{loose.id}',refs)
        if modelos_crecimiento.structure(ad.text).get('hiring'):self.assertNotIn(f'outlier:{ad.id}',refs)
        self.assertEqual(self.opinions()[0].purpose.split('.')[0],'Nicho publicó sobre esto y tuvo 10 veces su alcance habitual')

    def test_a_topic_that_quotes_the_post_or_is_not_apt_is_dropped(self):
        post=self.referent('ana',[200,10,10,10,10,10,10,10])[0]
        report=self.round({f'outlier:{post.id}':'we spent three weeks writing evals before a single feature'},web=False)
        self.assertEqual((report['asked'],self.opinions()),(0,[]))
        self.assertEqual(self.round(web=False,apt=False)['asked'],0)

    def test_the_web_research_leaves_the_day_its_runs_for_the_piece(self):
        self.referent('ana',[200,10,10,10,10,10,10,10])
        for i in range(4):WebResearchRun.objects.create(key=f'piece:otra-{i}',request_hash='x',state='complete',result={'status':'complete'})
        report=self.round()  # 6 a day, 4 used: one more would leave a single run, under the reserve of 2
        self.assertEqual((self.requests,report['web'],report['outliers']),([],0,1))


class CapsTests(TopicsBase):
    def test_per_round_per_week_and_open_caps(self):
        for slug in ('ana','beto','caro','dani'):self.referent(slug,[200,10,10,10,10,10,10,10],text=POST+f' {slug}')
        topics=lambda:{f'outlier:{p.id}':f'tema distinto {n} {word}' for n,(p,word) in enumerate(zip(
            ObservedPost.objects.filter(provider_post_id__endswith=':0').order_by('provider_post_id'),
            ('arquitectura monolito','precios producto','contratar equipo','soporte clientes')))}
        self.assertEqual(self.round(topics(),web=False)['asked'],2)  # four apt candidates, two a round
        with patch.dict(os.environ,{'TEAM_TOPICS_PER_WEEK':'3'}):
            self.assertEqual(self.round(topics(),web=False)['asked'],1)  # the week's third and last
            calls=len(self.model_calls)
            self.assertEqual(self.round(topics(),web=False),{'asked':0,'outliers':0,'web':0,'withdrawn':0,'skipped':'sin_cupo'})
            self.assertEqual(len(self.model_calls),calls)  # no room: nothing is read or paid
        self.assertEqual(len(self.opinions()),3)
        # Three wait for him (TEAM_TOPICS_MAX_OPEN): no round, even in a new week.
        TeamQuestion.objects.update(created_at=self.now-timedelta(days=8),deadline=self.now+timedelta(days=2))
        self.assertEqual(temas.room(None,self.now),0)
        self.assertEqual(self.round(topics(),web=False)['skipped'],'sin_cupo')
        # He answers one: there is room for one more.
        first=self.opinions()[0]
        self.assertEqual(self.human.post(f'/api/v1/preguntas/{first.id}/no-compartir',{},format='json').json()['state'],'declined')
        self.assertEqual(temas.room(None,self.now),1)

    def test_a_topic_past_its_deadline_is_withdrawn_by_the_next_round(self):
        self.referent('ana',[200,10,10,10,10,10,10,10])
        self.round(web=False)
        TeamQuestion.objects.update(deadline=self.now-timedelta(hours=1))
        report=self.round(web=False)
        self.assertEqual((report['withdrawn'],report['skipped']),(1,'sin_candidatos'))  # and its post is not proposed again
        self.assertEqual([q.state for q in self.opinions()],['withdrawn'])

    def test_a_post_or_a_source_is_never_proposed_twice(self):
        self.referent('ana',[200,10,10,10,10,10,10,10])
        self.assertEqual(self.round()['asked'],2)
        for q in self.opinions():self.human.post(f'/api/v1/preguntas/{q.id}/no-compartir',{},format='json')
        report=self.round()  # same outlier, same research (read again under its key): only the second finding is new
        self.assertEqual((report['asked'],report['outliers'],report['web']),(1,0,1))
        self.assertEqual([c['ref'] for c in self.model_calls[-1][2]['candidatos']],['web:1'])
        self.assertEqual(len({q.origin for q in self.opinions()}),3)
        self.human.post(f'/api/v1/preguntas/{self.opinions()[-1].id}/no-compartir',{},format='json')
        self.assertEqual(self.round()['skipped'],'sin_candidatos')


class QueueTests(TopicsBase):
    def at(self,weekday,hour):
        monday=self.day-timedelta(days=self.day.weekday())
        return datetime.combine(monday+timedelta(days=weekday),datetime.min.time(),tzinfo=operador.local_tz())+timedelta(hours=hour)

    def test_one_job_per_round_day_after_the_hour(self):
        self.assertEqual(temas.queue(self.autobot,self.at(0,8)),0)   # Monday before 09:00
        self.assertEqual(temas.queue(self.autobot,self.at(1,10)),0)  # Tuesday
        self.assertEqual(temas.queue(self.autobot,self.at(0,10)),1)
        self.assertEqual(temas.queue(self.autobot,self.at(0,11)),0)  # one round a day
        self.assertEqual(temas.queue(self.autobot,self.at(3,9)),1)   # Thursday
        jobs=list(Job.objects.filter(kind='propose_topics').order_by('created_at'))
        self.assertEqual([j.params for j in jobs],[{'day':self.at(0,0).date().isoformat()},{'day':self.at(3,0).date().isoformat()}])
        self.assertTrue(all(j.execute for j in jobs))

    def test_the_worker_runs_the_round(self):
        self.referent('ana',[200,10,10,10,10,10,10,10])
        from team_backend import jobs
        job,_=jobs.enqueue_operation(self.autobot,'propose_topics',{'day':self.day.isoformat()})
        with self.writer():self.drain()
        job.refresh_from_db()
        self.assertEqual((job.state,job.result_status),('complete','temas:1'))
        self.assertEqual(len(self.opinions()),1)


class OpinionTests(TopicsBase):
    def asked(self):
        self.referent('ana',[200,10,10,10,10,10,10,10])
        self.round({'web:0':'por qué los pilotos de agentes se quedan antes de producción'})
        return self.opinions()

    def answer(self,question,text=OPINION):
        response=self.human.post(f'/api/v1/preguntas/{question.id}/responder',{'text':text},format='json')
        self.assertEqual(response.status_code,200,response.content)
        return response.json()

    def test_his_opinion_on_a_news_topic_becomes_an_idea_with_its_sources_and_never_a_fact(self):
        _,news=self.asked()
        body=self.answer(news);self.assertEqual((body['state'],body['answer'],body['public_use']),('answered',OPINION,None))
        self.drain()
        idea=Capture.objects.get()
        self.assertEqual((idea.state,idea.purpose,idea.created_by),('idea','post',self.gustavo))
        self.assertEqual(idea.note,'Tema propuesto por el equipo: por qué los pilotos de agentes se quedan antes de producción. Su opinión: '+OPINION)
        # Only the finding the topic came from, with its source: what the writers and the verifier may cite.
        self.assertEqual([f['source_ids'] for f in idea.investigation['findings']],[['web:estudio']])
        self.assertEqual([(s['id'],s['url']) for s in idea.investigation['sources']],[('web:estudio',NEWS_URL)])
        self.assertEqual(research.ResearchResult.from_dict(idea.investigation).status,'complete')
        self.assertEqual(idea.routed_to['team_topic']['source'],'noticia');self.assertEqual(idea.routed_to['kind'],'idea')
        # Nothing reached his memory: no public fact, no private one, nothing in «Lo que el equipo sabe de ti».
        self.assertEqual(memory.confirmed_blocks(),([],[]))
        self.assertEqual(self.human.get('/api/v1/memoria/hechos').json(),[])
        news.refresh_from_db();self.assertEqual((news.memory_version,news.proposed_value['idea']),(None,str(idea.id)))
        [offered]=capturas.ideas_for_director()
        self.assertEqual(offered['team_topic'],{'topic':'por qué los pilotos de agentes se quedan antes de producción','source':'noticia',
                                                'title':'Why agent pilots stall','site':'news.example.com','published':'2026-12-14','url':NEWS_URL})
        self.assertEqual(offered['investigation']['sources'][0]['url'],NEWS_URL)
        self.assertEqual(estrategia.owner_captures(timezone.now()),[])  # his opinion is not a buyer's question

    def test_an_outlier_topic_keeps_the_referent_post_the_plan_can_cite(self):
        outlier,_=self.asked()
        self.answer(outlier);self.drain()
        [offered]=capturas.ideas_for_director()
        post_id=outlier.proposed_value['fuente']['post_id']
        self.assertEqual((offered['team_topic']['source'],offered['team_topic']['author'],offered['team_topic']['post_id']),('referente','Ana',post_id))
        self.assertEqual(offered['investigation'],{})
        signals=estrategia.audience_signals(timezone.now())
        self.assertTrue(estrategia.valid_evidence({'kind':'referent_outlier','ref':post_id},signals))

    def test_declining_closes_only_that_topic_and_undo_takes_the_idea_back(self):
        outlier,news=self.asked()
        self.assertEqual(self.human.post(f'/api/v1/preguntas/{outlier.id}/no-compartir',{},format='json').json()['state'],'declined')
        self.assertFalse(Capture.objects.exists())
        self.assertEqual(self.human.post(f'/api/v1/preguntas/{news.id}/responder',{'text':''},format='json').status_code,400)
        self.answer(news);self.drain()
        undone=self.human.post(f'/api/v1/preguntas/{news.id}/deshacer',{},format='json')
        self.assertEqual((undone.status_code,undone.json()['state']),(200,'open'))
        idea=Capture.objects.get();self.assertEqual((idea.state,idea.note,idea.investigation),('deshecha','',{}))
        self.assertEqual(capturas.ideas_for_director(),[])
        # Once a brief used it, the answer stays.
        self.answer(news);self.drain()
        Capture.objects.filter(state='idea').update(state='usado')
        self.assertEqual(self.human.post(f'/api/v1/preguntas/{news.id}/deshacer',{},format='json').status_code,409)

    def test_a_spoken_or_written_capture_answers_the_topic_too(self):
        outlier,_=self.asked()
        sent=self.human.post('/api/v1/capturas',{'nota':OPINION,'contexto_tipo':'pregunta','contexto_id':str(outlier.id)},format='multipart')
        self.assertEqual(sent.status_code,201,sent.content);self.drain()
        outlier.refresh_from_db();self.assertEqual(outlier.state,'answered')
        answer=Capture.objects.get(id=sent.json()['id'])
        self.assertEqual((answer.state,answer.outcome['text']),('anotado',capturas.OPINION_TEXT))
        idea=Capture.objects.get(id=outlier.proposed_value['idea'])
        self.assertEqual(idea.state,'idea');self.assertIn('Su opinión: '+OPINION,idea.note)
        self.assertEqual(memory.confirmed_blocks(),([],[]))

    def test_a_second_answer_by_capture_to_a_closed_topic_is_never_a_fact(self):
        # Review of #176: with the topic closed the capture used to fall back to a private fact in memory.
        outlier,_=self.asked()
        for _ in range(2):
            sent=self.human.post('/api/v1/capturas',{'nota':OPINION,'contexto_tipo':'pregunta','contexto_id':str(outlier.id)},format='multipart')
            self.assertEqual(sent.status_code,201,sent.content);self.drain()
        late=Capture.objects.get(id=sent.json()['id'])
        self.assertEqual((late.state,late.outcome['text']),('anotado',capturas.CLOSED_OPINION_TEXT))
        self.assertEqual(memory.confirmed_blocks(),([],[]))
        self.assertEqual(Capture.objects.filter(routed_to__has_key='team_topic').count(),1)  # one idea, not two

    def test_a_link_keeps_what_names_the_page_and_drops_tracking(self):
        self.assertEqual(temas._link('https://news.example/item?id=2&utm_source=x#top'),'https://news.example/item?id=2')
        self.assertNotEqual(temas._link('https://news.example/item?id=1'),temas._link('https://news.example/item?id=2'))
        self.assertEqual(temas._link('https://blog.example/post/?utm_campaign=a'),'https://blog.example/post')

    def test_his_own_ideas_keep_their_places_on_the_table(self):
        outlier,_=self.asked()
        self.answer(outlier);self.drain()
        team=Capture.objects.get()
        own=[Capture.objects.create(created_by=self.gustavo,purpose='post',state='idea',note=f'Idea propia {i}',
                                    created_at=self.now-timedelta(hours=1+i)) for i in range(capturas.IDEA_LIMIT-1)]
        offered=[i['id'] for i in capturas.ideas_for_director()]
        self.assertEqual(offered,[str(c.id) for c in own]+[str(team.id)])  # newest, and still after his own
        extra=Capture.objects.create(created_by=self.gustavo,purpose='post',state='idea',note='Una más',created_at=self.now-timedelta(hours=9))
        self.assertEqual([i['id'] for i in capturas.ideas_for_director()],[str(c.id) for c in own]+[str(extra.id)])
        self.assertTrue(all('team_topic' not in i for i in capturas.ideas_for_director()))


class QuestionTests(TopicsBase):
    def test_the_public_question_is_built_from_the_pillars_and_is_safe(self):
        question=temas.world_question()
        self.assertEqual(research.safe_question(question),question)
        self.assertIn('decisiones de producto',question);self.assertLessEqual(len(question),300)
        self.assertEqual(research.safe_question(temas.FALLBACK_QUESTION),temas.FALLBACK_QUESTION)
        self.assertEqual((temas._news_date('2026-12-14T10:00:00Z'),temas._news_date('December 15, 2026'),temas._news_date('ayer')),('14 dic','15 dic',''))
        self.assertEqual((temas._times(4.0),temas._times(4.25)),('4','4,2'))

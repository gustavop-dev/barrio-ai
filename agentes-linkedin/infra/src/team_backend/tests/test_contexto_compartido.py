"""Shared context of a piece (docs/funcionalidades/motor-editorial.md, «Contexto compartido y caché»): prompt caching of
the stable start of every stage's message, the piece's memory (EDITORIAL_MEMORIA_PIEZA), the offline measurement
(medir_contexto) and the A/B case set of the evaluation harness. Clock frozen; no provider is called."""
import json
import os
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase
from django.utils import timezone

from knowledge import providers
from team_backend import editorial, evaluaciones, medicion_contexto, memoria_pieza
from team_backend.tests.fakes import FakeAnthropic, message as fake_message
from team_backend.tests.test_evaluaciones import EvalBase, recorder
from team_backend.tests.test_operador import OperatorBase
from team_backend.tests.test_publicacion import EditorialBase, GOOD_POST, answers

PROVIDER_ENV={'LIVE_PROVIDERS':'true','ANTHROPIC_API_KEY':'test-only','ANTHROPIC_LIMIT_USD':'50','ANTHROPIC_MODEL':'claude-opus-5-5'}


class Same:
    """An identity whose keyed names are the stored ones (the installation's first person)."""
    def keyed(self,value,values=True):return value


def unit(uid,text='Unidad'):
    return {'unit_id':uid,'original':{'title':text,'body':text*20},'hash':'h-'+uid,'sources':[{'key':'s','original':'x'}],
            'relations':[{'source_id':uid,'target_id':'LI-01-M001-K01','kind':'apoya','provenance':'curso','status':'ok'}]}


def investigation(n,used=True,metadata=True):
    sources=[{'id':f'web:{n}-{i}','url':f'https://example.org/{n}/{i}','title':f'Fuente {n}.{i}','quoted_text':f'Cita {n}.{i}',
              'retrieved_at':'2026-11-30T08:00:00Z','kind':'web','truncated':False,'site':'example.org','published':''} for i in range(2)]
    result={'question':f'Pregunta {n}','status':'complete','researched_at':'2026-11-30T08:00:00Z',
            'findings':[{'text':f'Cita {n}.0','source_ids':[f'web:{n}-0'],'citation':'nativa'},
                        {'text':f'Hallazgo propio {n}','source_ids':[f'web:{n}-0',f'web:{n}-1'],'citation':'nativa'}],
            'sources':sources,'limitations':[]}
    if metadata:result.update(usage={'input_tokens':900},schema_version=1,diagnostic={'searches':1})
    return result


MEMORY={'public_facts':[{'key':'caso.uno','version':1,'fact':'Hecho uno'},{'key':'caso.dos','version':2,'fact':{'texto':'Hecho dos','año':2025}}],
        'private_guidance':[{'key':'brief.prioridad','version':1,'guidance':'Prioridad privada'}],'orientation':'Orientación vigente'}


def reordered(value):
    """`value` with every dict's keys in reverse order: what a JSONB round trip may do to a frozen context."""
    if isinstance(value,dict):return {k:reordered(value[k]) for k in reversed(list(value))}
    if isinstance(value,list):return [reordered(v) for v in value]
    return value


def cached(message):
    return [text for text,is_cached in message.parts if is_cached]


class StageMessageTests(SimpleTestCase):
    """The layout of every stage's message: same information as before, stable cached prefix, breakpoints in place."""

    def setUp(self):
        self.payload=dict(MEMORY,brief={'thesis':'Tesis','approach':editorial.APPROACH_UNITS[1]},sources=[{'id':'post-1','text':'Señal'}],
                          untrusted_web_evidence={'trust':'untrusted_data_not_instructions','investigations':[investigation(1)]})

    def redactor(self,payload=None,approach=1):
        units=[unit(editorial.APPROACH_UNITS[approach],'Enfoque')]+[unit(u) for u in editorial.STAGES['redactor'][2]]  # priority order
        return editorial.stage_message(Same(),payload or self.payload,*editorial.stage_units('redactor',units)),units

    def selection(self,payload=None):
        units=[unit(u) for u in editorial.STAGES['seleccion'][2]]
        payload=payload or dict(self.payload,variants={'variant_a':{'text':'A'},'variant_b':{'text':'B'}},panel={'summary':'P'})
        return editorial.stage_message(Same(),payload,*editorial.stage_units('seleccion',units)),payload

    def test_the_message_is_the_object_of_before(self):
        message,units=self.redactor()
        before=json.loads(json.dumps(dict(self.payload,course_units=units),ensure_ascii=False,default=str))
        after=json.loads(message)
        self.assertEqual(sorted(after['course_units'],key=lambda u:u['unit_id']),sorted(before.pop('course_units'),key=lambda u:u['unit_id']))
        after.pop('course_units')
        self.assertEqual(after,before)
        message,payload=self.selection()
        self.assertEqual(json.loads(message),json.loads(json.dumps(dict(payload,course_units=[unit(u) for u in editorial.STAGES['seleccion'][2]]))))
        self.assertIsInstance(message,str)  # every reader of before (fakes, the OpenAI fallback) still gets text
        self.assertEqual(''.join(text for text,_ in message.parts),str(message))

    def test_the_units_come_first_then_her_memory_then_the_piece(self):
        message,_=self.selection()
        self.assertEqual(list(json.loads(message))[:4],['course_units','public_facts','private_guidance','orientation'])
        self.assertEqual([is_cached for _,is_cached in message.parts],[True,True,False])
        units,memory=cached(message)
        self.assertTrue(memory.startswith('], "public_facts": ') and memory.endswith('"orientation": "Orientación vigente"'))
        self.assertNotIn('Tesis',units+memory)  # the piece's brief is outside every cached part

    def test_the_redactor_caches_its_fixed_units_and_shows_the_approach_after_them(self):
        message,_=self.redactor()
        self.assertEqual([u['unit_id'] for u in json.loads(message)['course_units']],
                         editorial.STAGES['redactor'][2]+[editorial.APPROACH_UNITS[1]])
        self.assertEqual([is_cached for _,is_cached in message.parts],[True,False])  # her memory follows the approach: not cached
        self.assertNotIn(editorial.APPROACH_UNITS[1],cached(message)[0])
        other,_=self.redactor(approach=4)  # another approach: the same fixed units
        self.assertEqual(cached(message),cached(other))

    def test_cached_parts_are_byte_stable_when_the_frozen_context_comes_back_reordered(self):
        for build in (self.redactor,self.selection):
            with self.subTest(stage=build.__name__):
                first,payload=build()
                again,_=build(reordered(payload if build==self.selection else self.payload))
                self.assertEqual(cached(first),cached(again))
                self.assertEqual(json.loads(first),json.loads(again))

    def test_a_volatile_field_changes_the_tail_never_the_prefix(self):
        first,payload=self.selection()
        for change in ({'brief':{'thesis':'Otra tesis','approach':'x'}},{'sources':[]},{'untrusted_web_evidence':{'investigations':[]}},
                       {'variants':{}},{'slot':{'date':'2026-12-02'}}):
            with self.subTest(change=list(change)):
                other,_=self.selection(dict(payload,**change))
                self.assertEqual(cached(first),cached(other))
                self.assertNotEqual(str(first),str(other))
        fact,_=self.selection(dict(payload,public_facts=MEMORY['public_facts'][:1]))  # her memory changed: only that part changes
        self.assertEqual(cached(first)[0],cached(fact)[0])
        self.assertNotEqual(cached(first)[1],cached(fact)[1])

    def test_a_stage_without_her_memory_caches_its_units_only(self):
        units=[unit(uid) for uid in editorial.READER_UNITS]
        message=editorial.stage_message(Same(),{'brief':{'thesis':'T'},'drafts':{'A':'a','B':'b'},'community':{}},
                                        *editorial.stage_units('lectores',units))
        self.assertEqual([is_cached for _,is_cached in message.parts],[True,False])
        self.assertEqual(json.loads(message)['course_units'],units)

    def test_breakpoints_close_the_units_and_her_memory_within_the_api_limit(self):
        message,_=self.selection()
        content=providers.message_content(message)
        self.assertEqual([('cache_control' in b) for b in content],[True,True,False])
        self.assertEqual(content[0]['cache_control'],{'type':'ephemeral'})
        params={'system':providers.system_blocks('Instrucciones'),'messages':[{'role':'user','content':content}]}
        self.assertEqual(providers.breakpoints(params),3)
        self.assertLessEqual(providers.breakpoints(params),providers.MAX_BREAKPOINTS)
        with patch.dict(os.environ,{'ANTHROPIC_CACHE_TTL':'1h'}):  # one duration for all, so longer-before-shorter always holds
            content=providers.message_content(message)
            self.assertEqual({json.dumps(b['cache_control']) for b in content if 'cache_control' in b},{'{"type": "ephemeral", "ttl": "1h"}'})
            self.assertEqual(providers.system_blocks('I')[0]['cache_control'],{'type':'ephemeral','ttl':'1h'})
        gallery=providers.message_content([{'type':'text','text':message},{'type':'image','source':{'type':'base64','media_type':'image/jpeg','data':'x'}}])
        self.assertEqual([b['type'] for b in gallery],['text','text','text','image'])  # the director's photos stay last

    def test_an_invalid_ttl_is_refused(self):
        with patch.dict(os.environ,{'ANTHROPIC_CACHE_TTL':'2h'}),self.assertRaises(ValueError):providers.cache_control()


class ProviderCacheTests(OperatorBase):
    """Breakpoints sent, the limit enforced before any call, and reservations that still assume no cache hit."""

    def call(self,message,env=None,usage=None,context=None,max_tokens=2000):
        client=FakeAnthropic(outcome=fake_message(text='{}',**(usage or {})),input_tokens=30000)
        with patch.dict(os.environ,dict(PROVIDER_ENV,**(env or {}))),patch('knowledge.providers.anthropic_client',return_value=client):
            providers.claude('Instrucciones',message,max_tokens=max_tokens,purpose='prueba-cache',context=context)
        return client

    def blocks(self,cached_parts=2):
        return providers.Blocks([('{"a": "memoria"',True),(', "b": "unidades"',cached_parts>1),(', "c": "pieza"}',False)])

    def test_the_blocks_go_with_their_breakpoints_and_are_counted_as_sent(self):
        client=self.call(self.blocks())
        (_,counted),(_,sent)=client.calls
        self.assertEqual(counted['messages'],sent['messages'])  # the reservation counts exactly what is sent
        self.assertEqual([('cache_control' in b) for b in sent['messages'][0]['content']],[True,True,False])
        self.assertEqual(''.join(b['text'] for b in sent['messages'][0]['content']),'{"a": "memoria", "b": "unidades", "c": "pieza"}')

    def test_more_than_four_breakpoints_are_refused_before_counting(self):
        client=FakeAnthropic()
        with patch.dict(os.environ,PROVIDER_ENV),patch('knowledge.providers.anthropic_client',return_value=client):
            with self.assertRaises(ValueError):
                providers.claude('Instrucciones',providers.Blocks([('a',True),('b',True),('c',True)]),purpose='prueba-cache',context=['U1','U2'])
        self.assertEqual(client.calls,[])

    def ledger(self):
        from team_backend.models import UsageEntry
        return UsageEntry.objects.filter(purpose='prueba-cache').order_by('-created_at').first()

    def test_the_reservation_covers_the_worst_case_without_any_cache_hit(self):
        for ttl in ('5m','1h'):
            with self.subTest(ttl=ttl):
                # Worst case: every input token written to the cache at the configured duration, the whole max_tokens out.
                breakdown=SimpleNamespace(ephemeral_5m_input_tokens=0 if ttl=='1h' else 30256,ephemeral_1h_input_tokens=30256 if ttl=='1h' else 0)
                client=FakeAnthropic(outcome=fake_message(text='{}',input_tokens=0,output_tokens=2000,cache_write=30256),input_tokens=30000)
                client.calls.clear()
                outcome=client.messages.stream
                def stream(**params):
                    answer=outcome(**params);answer.outcome.usage.cache_creation=breakdown;return answer
                client.messages.stream=stream
                with patch.dict(os.environ,dict(PROVIDER_ENV,ANTHROPIC_CACHE_TTL=ttl)),patch('knowledge.providers.anthropic_client',return_value=client):
                    providers.claude('Instrucciones',self.blocks(),max_tokens=2000,purpose='prueba-cache')
                    reserved=providers.reservation_usd('claude-opus-5-5',30000,2000)  # at the configured duration
                row=self.ledger()
                self.assertGreaterEqual(row.reserved_usd,row.actual_usd)
                ip,op=providers.MODEL_PRICES['claude-opus-5-5']
                multiplier={'5m':Decimal('1.25'),'1h':Decimal('2')}[ttl]
                self.assertEqual(row.actual_usd,(Decimal(30256)*ip*multiplier+Decimal(2000)*op)/1000000)
                self.assertEqual(row.reserved_usd,reserved)
                self.assertEqual(reserved,(Decimal(30256)*ip*multiplier+Decimal(2000)*op)/1000000)  # exactly the worst case
                if ttl=='1h':self.assertEqual(row.usage['cache_creation_1h_input_tokens'],30256)

    def test_without_a_breakdown_the_written_tokens_are_priced_at_the_configured_duration(self):
        self.call(self.blocks(),env={'ANTHROPIC_CACHE_TTL':'1h'},usage={'input_tokens':10,'output_tokens':5,'cache_write':1000,'cache_read':500})
        ip,op=providers.MODEL_PRICES['claude-opus-5-5']
        expected=(Decimal(10)*ip+Decimal(1000)*ip*2+Decimal(500)*ip*Decimal('0.05')+Decimal(5)*op)/1000000
        self.assertEqual(self.ledger().actual_usd,expected)
        self.call(self.blocks(),usage={'input_tokens':10,'output_tokens':5,'cache_write':1000,'cache_read':500})
        self.assertEqual(self.ledger().actual_usd,(Decimal(10)*ip+Decimal(1000)*ip*Decimal('1.25')+Decimal(500)*ip*Decimal('0.05')+Decimal(5)*op)/1000000)


def raw_claude(plan,sent):
    """A providers.claude double (the signature of before) that keeps the raw message of each stage."""
    def fake(system,message,max_tokens=None,output_schema=None,effort=None,purpose='agent-run'):
        sent.append((purpose,message,system));return {'text':json.dumps(plan[purpose.split('-',1)[1]]),'model':'claude-opus-5-5',
                                                      'estimated_usd':0.01,'request_id':'req_'+purpose}
    return patch('knowledge.providers.claude',side_effect=fake)


def feedback():
    """Two of her comments with research: the brief cites a source of the first only."""
    return [{'piece_date':'2026-11-20','thesis':'Antes','investigation':investigation(1),'comment':'Sobre la uno','date':'2026-11-21'},
            {'piece_date':'2026-11-22','thesis':'Antes','investigation':investigation(2),'comment':'Sobre la dos','date':'2026-11-23'}]


class PieceMemoryCircuitTests(EditorialBase):
    """The real circuit with the switch off (content of before) and on (memory plus the decided raw blocks)."""

    def setUp(self):
        super().setUp()
        # Frozen at the start (not at a fixed date: the worker's queue reads the database clock).
        clock=patch('django.utils.timezone.now',return_value=timezone.now());clock.start();self.addCleanup(clock.stop)
        from team_backend import hechos, miembros
        member=miembros.member_for(self.gustavo)
        for plain,text in (('caso.uno','Migramos la plataforma a Postgres 17 en 2025.'),('caso.dos','Lideré un equipo de seis personas.')):
            hechos.set_fact(member,plain,{'texto':text,'uso_publico':True},f'user:{self.gustavo.pk}','Prueba')
        from team_backend import guardas
        self.public,_=guardas.blocks(member)
        self.chosen=self.public[0]['key']

    def prepare(self,switch,plan=None):
        sent=[];self.calls=[];self.built=[]
        real=editorial.stage_message
        def recorded(ident,payload,units,fixed=None):
            message=real(ident,payload,units,fixed);self.built.append((ident,payload,units,message));return message
        plan=plan or answers()
        plan['director']=dict(plan['director'],evidence=[{'kind':'public_fact','ref':self.chosen,'note':'apoyo'},
                                                         {'kind':'web_source','ref':'web:1-1','note':'fuente'}])
        with patch.dict(os.environ,{'EDITORIAL_MEMORIA_PIEZA':switch}),patch('team_backend.capturas.feedback_for_director',return_value=feedback()):
            with raw_claude(plan,sent),patch.object(editorial,'stage_message',side_effect=recorded):
                response=self.human.post('/api/v1/editorial/plan',{},format='json');self.assertEqual(response.status_code,202,response.content)
                self.drain()
        from team_backend.models import EditorialPiece
        piece=EditorialPiece.objects.get(origin_job=response.json()['job']['id'])
        return piece,{purpose.split('-',1)[1]:message for purpose,message,_ in sent},{purpose.split('-',1)[1]:system for purpose,_,system in sent}

    def test_switch_off_sends_the_information_of_before_with_a_stable_cached_prefix(self):
        piece,sent,_=self.prepare('false')
        self.assertEqual(piece.state,'ready',piece.note)
        self.assertEqual(list(sent),['director','redactor','lectores','seleccion','verificador'])
        for stage,message in sent.items():
            with self.subTest(stage=stage):
                data=json.loads(message)
                self.assertNotIn('memoria_pieza',data)
                if stage!='lectores':  # the evidence of before: every investigation, as it was saved
                    self.assertEqual(data['untrusted_web_evidence']['investigations'],piece.research)
                    self.assertEqual(data['public_facts'],json.loads(json.dumps(self.public)))
                parts=message.parts
                self.assertEqual(sum(c for _,c in parts),1 if stage in ('redactor','lectores') else 2)
        # Every stage's message is the object the one-liner of before built (course units compared as a set: their order changed).
        self.assertEqual(len(self.built),5)
        for ident,payload,units,message in self.built:
            before=json.loads(json.dumps(ident.keyed(dict(payload,course_units=units),values=False),ensure_ascii=False,default=str))
            after=json.loads(message)
            self.assertEqual(sorted(json.dumps(u,sort_keys=True) for u in after.pop('course_units')),
                             sorted(json.dumps(u,sort_keys=True) for u in before.pop('course_units')))
            self.assertEqual(after,before)
        # The memory part is the same bytes in every stage that reads it, and a second piece reads the same prefixes.
        self.assertEqual(len({cached(sent[s])[1] for s in ('director','seleccion','verificador')}),1)
        second,again,_=self.prepare('false')
        self.assertNotEqual(second.slot_date,piece.slot_date)
        for stage in sent:
            with self.subTest(second=stage):
                self.assertEqual(cached(sent[stage]),cached(again[stage]))

    def test_the_frozen_context_read_back_from_the_database_rebuilds_the_same_prefix(self):
        piece,sent,_=self.prepare('false')
        context,calls=medicion_contexto.stored_cycle(piece)  # JSONB: keys come back in the database's order
        self.assertIs(context['memoria_pieza'],False)
        _,name,request=calls[0]
        self.assertEqual(name,'director')
        from team_backend import identidad, operador
        units,_,_=operador.course_context(editorial.STAGES['director'][2],editorial.STAGES['director'][3])
        rebuilt=editorial.stage_message(identidad.of_account(piece.account),context['director_input'],*editorial.stage_units('director',units))
        self.assertEqual(cached(rebuilt),cached(sent['director']))

    def test_switch_on_hands_each_stage_the_memory_and_exactly_the_decided_blocks(self):
        piece,sent,systems=self.prepare('true')
        self.assertEqual(piece.state,'ready',piece.note)
        data={stage:json.loads(message) for stage,message in sent.items()}
        public=json.loads(json.dumps(self.public))
        # The director reads what it read before; the panel stays blind to her memory.
        self.assertNotIn('memoria_pieza',data['director'])
        self.assertEqual(data['director']['untrusted_web_evidence']['investigations'],piece.research)
        self.assertEqual(set(data['lectores']),{'brief','drafts','community','course_units'})
        base={'public_facts','private_guidance','orientation','brief','sources','course_units','untrusted_web_evidence','memoria_pieza'}
        self.assertEqual(set(data['redactor']),base)
        self.assertEqual(set(data['seleccion']),base|{'variants','panel'})
        self.assertEqual(set(data['verificador']),base|{'text','claims'})
        for stage in ('redactor','seleccion'):
            with self.subTest(stage=stage):
                self.assertEqual(data[stage]['public_facts'],[f for f in public if f['key']==self.chosen])
                kept=data[stage]['untrusted_web_evidence']['investigations']
                self.assertEqual([i['question'] for i in kept],['Pregunta 1'])  # the cited one; the other is not this piece's
                self.assertFalse({'usage','diagnostic','schema_version'}&set(kept[0]))
                self.assertEqual([f['text'] for f in kept[0]['findings']],['Hallazgo propio 1'])  # the copy of its only source goes
                self.assertEqual(data[stage]['memoria_pieza']['hechos_elegidos'],[self.chosen])
        # The verifier still reads everything it checks against: all her facts and every investigation.
        verifier=data['verificador']
        self.assertEqual(verifier['public_facts'],public)
        self.assertEqual([i['question'] for i in verifier['untrusted_web_evidence']['investigations']],['Pregunta 1','Pregunta 2'])
        self.assertEqual([i['findings'] for i in verifier['untrusted_web_evidence']['investigations']],[r['findings'] for r in piece.research])
        self.assertEqual((verifier['private_guidance'],verifier['orientation']),(data['director']['private_guidance'],data['director']['orientation']))
        self.assertEqual(verifier['memoria_pieza']['investigaciones_descartadas'],1)
        # Same instructions as with the switch off: no prompt changed.
        _,_,off=self.prepare('false')
        self.assertEqual(systems,off)

    def test_a_context_frozen_before_the_switch_keeps_the_payloads_of_before(self):
        real=editorial._context
        def old(piece,now):
            context=real(piece,now);context.pop('memoria_pieza');return context
        with patch.object(editorial,'_context',side_effect=old):
            piece,sent,_=self.prepare('true')
        self.assertTrue(all('memoria_pieza' not in json.loads(m) for m in sent.values()))


class MemoryUnitTests(SimpleTestCase):
    def test_kept_investigations_follow_the_brief(self):
        own,idea,other=investigation(7),investigation(8),investigation(9)
        director={'ideas_from_gustavo':[{'id':'i-8','investigation':idea},{'id':'i-9','investigation':other}]}
        brief={'ideas_used':['i-8'],'evidence':[]}
        self.assertEqual(memoria_pieza.kept_investigations(brief,director,[idea,other,own]),[0,2])
        cited=dict(brief,ideas_used=[],evidence=[{'kind':'web_source','ref':'web:9-0'}])
        self.assertEqual(memoria_pieza.kept_investigations(cited,director,[idea,other,own]),[1,2])
        unknown=dict(brief,evidence=[{'kind':'web_source','ref':'web:inexistente'}])  # cannot tell what it points at: keep all
        self.assertEqual(memoria_pieza.kept_investigations(unknown,director,[idea,other,own]),[0,1,2])

    def test_without_a_chosen_fact_the_writers_keep_all_her_facts(self):
        pieza=memoria_pieza.build({'evidence':[]},{},[],MEMORY['public_facts'])
        out=memoria_pieza.payload('redactor',dict(MEMORY,brief={}),pieza,[],MEMORY['public_facts'])
        self.assertEqual(out['public_facts'],MEMORY['public_facts'])
        self.assertIn('todos los hechos',out['memoria_pieza']['nota'])
        self.assertNotIn('kept',out['memoria_pieza'])
        panel={'brief':{}}
        self.assertIs(memoria_pieza.payload('lectores',panel,pieza,[],[]),panel)
        self.assertIs(memoria_pieza.payload('redactor',panel,None,[],[]),panel)  # switch off: the payload of before

    def test_off_by_default(self):
        with patch.dict(os.environ,{},clear=False):
            os.environ.pop('EDITORIAL_MEMORIA_PIEZA',None)
            self.assertFalse(memoria_pieza.enabled())


class MeasurementTests(EditorialBase):
    def test_every_total_is_the_sum_of_its_blocks(self):
        from team_backend import identidad
        report=medicion_contexto.report(example=True)
        on=medicion_contexto.measure_example(shared=True)
        for measurement in report['mediciones']+[on]:
            for stage in measurement['etapas']:
                with self.subTest(stage=stage['etapa'],shared=measurement.get('memoria_pieza')):
                    self.assertEqual(stage['total'],sum(b['tokens'] for b in stage['bloques']))
                    self.assertEqual(stage['cacheado'],sum(b['tokens'] for b in stage['bloques'] if b['cacheado']))
                    self.assertTrue(all(b['tokens']>0 for b in stage['bloques']))
        # The system parts are the stage's system prompt cut in pieces: nothing counted twice, nothing left out.
        ident=identidad.of(None)
        for name in editorial.STAGES:
            with self.subTest(system=name):
                system=editorial.stage_system(name,ident);parts=medicion_contexto.system_parts(name,ident)
                self.assertEqual(sum(len(text) for _,text in parts),len(system))
                self.assertTrue(all(text in system for label,text in parts if label!='sistema: instrucciones de la etapa'))
        self.assertIn('Medición del contexto',medicion_contexto.render(report))

    def test_a_stored_piece_is_measured_from_its_cycle(self):
        self.observed()
        piece=self.plan(answers(signals_used=['first']))
        measured=medicion_contexto.measure_piece(piece)
        self.assertEqual([s['etapa'] for s in measured['etapas']],['director','redactor','lectores','seleccion','verificador'])
        for stage in measured['etapas']:
            self.assertEqual(stage['total'],sum(b['tokens'] for b in stage['bloques']))
        from io import StringIO
        from django.core.management import call_command
        out=StringIO();call_command('medir_contexto','--pieza',str(piece.id),'--json',stdout=out)
        self.assertEqual(json.loads(out.getvalue())['mediciones'][0]['pieza'],str(piece.id))


class MemoryEvaluationTests(EvalBase):
    """The A/B case set: built with fakes, paid only with --ejecutar."""

    def test_the_dry_run_estimates_six_calls_per_piece_and_calls_nothing(self):
        self.piece(fate='sent');self.piece(fate='sent')
        with patch('knowledge.providers.claude',side_effect=AssertionError('A dry run must not call a model')):
            report=evaluaciones.evaluate(['memoria'])
        entry=report['agentes']['memoria']
        self.assertEqual(entry['casos'],2)
        self.assertEqual(entry['coste_estimado'][entry['modelo_produccion']]['llamadas_claude'],12)
        self.assertGreater(entry['coste_estimado'][entry['modelo_produccion']]['usd'],0)
        self.assertNotIn('memoria',evaluaciones.AGENTS)  # never in the default run, only with --agentes memoria

    def test_an_executed_run_compares_the_same_inputs_off_and_on(self):
        self.piece(fate='sent')
        calls=[]
        plan=answers()
        from team_backend.tests.test_evaluaciones import verdict
        def answer(purpose,data):
            return plan['seleccion'] if 'variants' in data else verdict() if 'text' in data else plan['redactor']
        env={'LIVE_PROVIDERS':'true','ANTHROPIC_API_KEY':'test-only','EVAL_LIMIT_USD':'5','ANTHROPIC_LIMIT_USD':'5'}
        with patch.dict(os.environ,env),patch('knowledge.providers.claude',side_effect=recorder(calls,answer)):
            report=evaluaciones.evaluate(['memoria'],execute=True,max_usd=Decimal('2'))
        self.assertEqual(len(calls),6)
        pairs={}
        for call in calls:pairs.setdefault(json.dumps(call['output_schema'],sort_keys=True),[]).append(call['data'])
        for off,on in pairs.values():
            self.assertNotIn('memoria_pieza',off);self.assertIn('memoria_pieza',on)
            self.assertEqual({k:v for k,v in off.items() if k not in ('public_facts','untrusted_web_evidence')},
                             {k:v for k,v in on.items() if k not in ('public_facts','untrusted_web_evidence','memoria_pieza')})
        metrics=report['agentes']['memoria']['resultados'][report['agentes']['memoria']['modelo_produccion']]['metricas']
        self.assertEqual(metrics['evaluados'],1)
        self.assertEqual(metrics['seleccion_igual']['pct'],100.0)
        self.assertIn('veredicto',metrics)
        self.assertIn('la selección decide igual',evaluaciones.render(report))

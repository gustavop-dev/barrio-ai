"""Mensajes privados por el conector directo (decisión de Gustavo del 18/12/2026): solo los dos métodos del conector y
su lista permitida. Nada de aquí llama a LinkedIn ni al servicio navegador. Desde el 28/12/2026 los usa un solo trabajo,
el envío automático del par suave del primer contacto (envio_comprador, apagado por defecto con
BUYER_SOFT_AUTO_SEND_ENABLED; test_envio_primer_contacto.py); ningún otro trabajo, agente ni vista los llama, y el
servicio mantiene el envío apagado mientras no se encienda su propio interruptor (NAVEGADOR_MENSAJES_ENVIO)."""
import inspect
import json
import os
from datetime import datetime, timezone
from unittest.mock import patch

import httpx
from django.test import SimpleTestCase

from linkedin_directo import Answer, Cliente, LinkedInError, Request, permitidas, rutas
from linkedin_directo.servicio import MESSAGE_KINDS, MESSAGE_TIMEOUT, READ_TIMEOUT, ServiceTransport
from team_backend import connectors
from team_backend.connectors import ConnectorError, ConnectorUncertain, FakeConnector
from team_backend.connectors_directo import DirectoConnector

TEXT='Hola Ana, vi tu publicación sobre procesos de soporte.'
SEEN={'degree':1,'button':1,'clicked':True,'owner':'link','opened':True,'wall':'',
      'thread':{'exists':False,'messages':0,'from_me':0,'from_member':0,'unknown':0,'last':None,'events':[]},
      'composer':{'count':1,'empty':True},'send':{'count':1,'enabled':False},'counts':{},'where':'/in','refusal':'','reason':'',
      'sending':False,'closed':True,'digest':{'top':[],'boxes':[],'headers':[],'editables':[],'dialogs':[]}}


class Recording:
    """A Transport that checks the allowlist as the service does and answers what a message operation answers."""
    def __init__(self,answer):self.answer=answer;self.requests=[]
    def send(self,request):
        permitidas.check(request);self.requests.append(request)
        return Answer(200,json.dumps(self.answer),'application/json')
    def live_query(self,prefixes,variables):return None


def send_request(**body):
    return Request('POST','/in/ana-ficticia/','message',{'action':'send','text':TEXT,'expect':'empty','count':0,**body},True,'message_send')


class MessageClientTests(SimpleTestCase):
    def test_the_three_layers_share_the_two_methods_and_their_arguments(self):
        for name in ('message_box','message_send'):
            self.assertEqual(inspect.signature(getattr(Cliente,name)),inspect.signature(getattr(DirectoConnector,name)))
            self.assertEqual(inspect.signature(getattr(FakeConnector,name)),inspect.signature(getattr(DirectoConnector,name)))
        self.assertEqual(str(inspect.signature(DirectoConnector.message_send)),"(self, user_id, text, expect='empty', count=0)")
        self.assertEqual(str(inspect.signature(DirectoConnector.message_box)),"(self, user_id, force=False)")

    def test_the_probe_only_forces_the_click_with_the_one_flag(self):
        t=Recording(SEEN);client=Cliente(t)
        client.message_box('ana-ficticia');client.message_box('ana-ficticia',force=True);client.message_box('ana-ficticia',force=0)
        self.assertEqual([r.body for r in t.requests],[{'action':'box'},{'action':'box','force':True},{'action':'box'}])
        self.assertTrue(all(not r.write and r.operation=='message_box' for r in t.requests))
        for odd in (False,1,'true',None):
            with self.subTest(force=odd),self.assertRaises(LinkedInError) as e:
                permitidas.check(Request('POST','/in/ana-ficticia/','message',{'action':'box','force':odd},False,'message_box'))
            self.assertEqual(e.exception.kind,'refused')
        with self.assertRaises(LinkedInError):
            permitidas.check(Request('POST','/in/ana-ficticia/','message',{'action':'box','force':True,'selector':'x'},False,'message_box'))

    def test_a_mention_sign_at_the_start_of_a_word_is_refused_and_an_address_is_not(self):
        # «@» at a word's start opens the editor's mention list: the keys after it would pick a person.
        for text in ('@ana hola','Hola @ana','Hola\n@ana','Hola (@ana)','Hola ＠ana','¿@ana?'):
            with self.subTest(text=text):
                self.assertIn('@',rutas.message_text(text))
                with self.assertRaises(LinkedInError) as e:Cliente(Recording(SEEN)).message_send('ana-ficticia',text)
                self.assertEqual(e.exception.kind,'invalid')
                with self.assertRaises(LinkedInError):permitidas.check(send_request(text=text))
        for text in ('Escríbeme a ana@ejemplo.test','Nos vemos a las 3@oficina'):
            with self.subTest(text=text):self.assertNotIn('@',rutas.message_text(text))

    def test_at_most_four_messages_of_the_account_stand_unanswered(self):
        self.assertEqual(rutas.MESSAGE_AHEAD,3)
        self.assertTrue(rutas.message_expectation('last_from_me',3))
        self.assertFalse(rutas.message_expectation('last_from_me',4))
        with self.assertRaises(LinkedInError):permitidas.check(send_request(expect='last_from_me',count=4))

    def test_the_probe_is_a_read_and_the_send_a_write_on_her_profile_path(self):
        t=Recording(SEEN);client=Cliente(t)
        self.assertEqual(client.message_box('ana-ficticia'),SEEN)
        t.answer={'sent':True,'ordinal':1,'thread':{},'closed':True}
        self.assertEqual(client.message_send('ana-ficticia',TEXT)['sent'],True)
        client.message_send('ACoAAB1234567890abcdef','Y una pregunta',expect='last_from_me',count=1)
        self.assertEqual(t.requests,[
            Request('POST','/in/ana-ficticia/','message',{'action':'box'},False,'message_box'),
            Request('POST','/in/ana-ficticia/','message',{'action':'send','text':TEXT,'expect':'empty','count':0},True,'message_send'),
            Request('POST','/in/ACoAAB1234567890abcdef/','message',{'action':'send','text':'Y una pregunta','expect':'last_from_me','count':1},True,'message_send')])

    def test_a_text_that_may_not_leave_is_refused_before_anything_is_sent(self):
        t=Recording(SEEN);client=Cliente(t)
        bad=('', '   ',' Hola','Hola ','x'*(rutas.MESSAGE_LIMIT+1),'Mira https://ejemplo.test/x','Entra a www.ejemplo.test','Visita ejemplo.com',
             'Escríbeme en ejemplo.co/demo','Hola\tAna','Hola\rAna','a\nb\nc\nd\ne\nf',None,42)
        for text in bad:
            with self.subTest(text=str(text)[:30]),self.assertRaises(LinkedInError) as e:client.message_send('ana-ficticia',text)
            self.assertEqual(e.exception.kind,'invalid');self.assertIn('no se envió nada',str(e.exception))
        for expect,count in (('empty',1),('last_from_me',0),('last_from_me',rutas.MESSAGE_AHEAD+1),('any',0),('empty',False),('last_from_me',True),('last_from_me','1')):
            with self.subTest(expect=expect,count=count),self.assertRaises(LinkedInError) as e:client.message_send('ana-ficticia',TEXT,expect,count)
            self.assertEqual(e.exception.kind,'invalid')
        for member in ('me','','a','ana/../feed','ana ficticia','ana?x=1'):
            with self.subTest(member=member),self.assertRaises(LinkedInError) as e:client.message_box(member)
            self.assertEqual(e.exception.kind,'invalid')
        self.assertEqual(t.requests,[])
        # What is fine: the limit itself, line breaks within it, a dot that is not a link, a profile id.
        for text in ('x'*rutas.MESSAGE_LIMIT,'Hola Ana.\nVi tu publicación.\n\n¿Cómo lo resuelven hoy?','Trabajo con Node.js y v2.0 del proceso.','Hola.Qué tal'):
            with self.subTest(text=text[:30]):self.assertEqual(rutas.message_text(text),'')
        self.assertEqual(rutas.message_expectation('last_from_me',rutas.MESSAGE_AHEAD),True)

    def test_the_allowlist_takes_only_the_two_exact_shapes(self):
        ok=send_request()
        permitidas.check(ok);permitidas.check(Request('POST','/in/ana-ficticia/','message',{'action':'box'},False,'message_box'))
        refused={
            'envío como lectura':Request(**{**ok.__dict__,'write':False}),
            'sondeo como escritura':Request('POST','/in/ana-ficticia/','message',{'action':'box'},True,'message_box'),
            'sondeo con extra':Request('POST','/in/ana-ficticia/','message',{'action':'box','selector':'x'},False,'message_box'),
            'envío con extra':send_request(script='x'),
            'envío sin estado':Request('POST','/in/ana-ficticia/','message',{'action':'send','text':TEXT},True,'message_send'),
            'operación cambiada':Request(**{**ok.__dict__,'operation':'message_box'}),
            'otra acción':Request('POST','/in/ana-ficticia/','message',{'action':'reply','text':TEXT},True,'message_reply'),
            'marcar leído':Request('POST','/in/ana-ficticia/','message',{'action':'mark_read'},True,'message_mark_read'),
            'GET':Request('GET','/in/ana-ficticia/','message',None,False,'message_box'),
            'un hilo de mensajería':Request(**{**ok.__dict__,'path':'/messaging/thread/2-abc==/'}),
            'perfil con consulta':Request(**{**ok.__dict__,'path':'/in/ana-ficticia/?x=1'}),
            'perfil con otra ruta':Request(**{**ok.__dict__,'path':'/in/ana-ficticia/overlay/contact-info/'}),
            'perfil sin barra final':Request(**{**ok.__dict__,'path':'/in/ana-ficticia'}),
            'con enlace':send_request(text='Mira https://ejemplo.test/x'),
            'demasiado largo':send_request(text='x'*(rutas.MESSAGE_LIMIT+1)),
            'vacío':send_request(text=' '),
            'estado inválido':send_request(expect='last_from_me',count=0),
            'cuenta booleana':send_request(count=False),
            # A profile page is still not something a fetch may read, and no message leaves by Voyager.
            'perfil como página':Request('GET','/in/ana-ficticia/','page'),
            'mensaje por Voyager':Request('POST','/voyager/api/voyagerMessagingDashMessengerMessages?action=createMessage','voyager',{'message':{}},True),
        }
        for why,request in refused.items():
            with self.subTest(why),self.assertRaises(LinkedInError) as e:permitidas.check(request)
            self.assertEqual(e.exception.kind,'refused');self.assertIn('no se envió nada',str(e.exception))


class MessageServiceTests(SimpleTestCase):
    def connector(self,handler):
        return DirectoConnector('cuenta-prueba',transport=ServiceTransport('http://navegador.interno:8080/','token-ficticio','cuenta-prueba',
                                                                           http_transport=httpx.MockTransport(handler)))

    def test_each_refusal_of_the_service_reaches_the_caller_as_its_own_kind_and_nothing_pauses(self):
        self.assertEqual(set(MESSAGE_KINDS),{'message_off','message_screen','message_degree','message_wall','message_thread','message_draft','message_repeated','message_latched'})
        for code in MESSAGE_KINDS:
            c=self.connector(lambda r,code=code:httpx.Response(422,json={'reason':'motivo corto; no salió nada','code':code}))
            for call in (lambda:c.message_send('ana-ficticia',TEXT),lambda:c.message_box('ana-ficticia')):
                with self.subTest(code=code),self.assertRaises(ConnectorError) as e:call()
                exc=e.exception
                self.assertEqual((exc.kind,exc.status,exc.pause),(code,422,False));self.assertIn('motivo corto',str(exc))
                self.assertFalse(connectors.deferred(exc))  # not a «wait and retry»: someone decides what to do with it

    def test_the_cap_and_the_spacing_wait_and_an_unknown_outcome_is_uncertain(self):
        spent=self.connector(lambda r:httpx.Response(422,json={'reason':'aún no pasa el espacio mínimo entre mensajes privados (600 s); no salió nada',
                                                               'code':'budget','retry_after':540},headers={'Retry-After':'540'}))
        with self.assertRaises(ConnectorError) as e:spent.message_send('ana-ficticia',TEXT)
        self.assertEqual((e.exception.kind,e.exception.retry_after,e.exception.pause),('budget',540,False))
        self.assertTrue(connectors.deferred(e.exception))
        lost=self.connector(lambda r:httpx.Response(504,json={'reason':'el mensaje pudo haber salido; no se repetirá'}))
        with self.assertRaises(ConnectorUncertain):lost.message_send('ana-ficticia',TEXT)
        with self.assertRaises(ConnectorError) as e:lost.message_box('ana-ficticia')  # a read is never uncertain
        self.assertEqual(e.exception.kind,'network')
        stopped=self.connector(lambda r:httpx.Response(409,json={'reason':'cuenta detenida'}))
        with self.assertRaises(ConnectorError) as e:stopped.message_send('ana-ficticia',TEXT)
        self.assertEqual((e.exception.kind,e.exception.pause),('stopped',True))

    def test_the_answer_comes_back_as_the_service_gave_it(self):
        seen=[]
        def handler(request):
            seen.append(json.loads(request.content))
            return httpx.Response(200,json={'status':200,'text':json.dumps(SEEN),'content_type':'application/json','url':'','redirected':False})
        self.assertEqual(self.connector(handler).message_box('ana-ficticia'),SEEN)
        self.assertEqual({k:seen[0][k] for k in ('method','path','kind','body','write','operation')},
                         {'method':'POST','path':'/in/ana-ficticia/','kind':'message','body':{'action':'box'},'write':False,'operation':'message_box'})
        # A message operation types key by key: the backend outwaits the service's own time for it, and only for it.
        waits=[]
        def slow(request):
            waits.append(request.extensions['timeout']['read'])
            return httpx.Response(200,json={'status':200,'text':json.dumps(SEEN),'content_type':'application/json','url':'','redirected':False})
        transport=ServiceTransport('http://navegador.interno:8080/','token-ficticio','cuenta-prueba',http_transport=httpx.MockTransport(slow))
        transport.send(Request('POST','/in/ana-ficticia/','message',{'action':'box'},False,'message_box'))
        transport.send(Request('GET','/voyager/api/me','voyager'))
        self.assertEqual(waits,[MESSAGE_TIMEOUT,READ_TIMEOUT]);self.assertGreater(MESSAGE_TIMEOUT,90+7)
        # An answer that is not the JSON object the service gives: the read fails, the write is uncertain.
        odd=self.connector(lambda r:httpx.Response(200,json={'status':200,'text':'<html></html>','content_type':'text/html','url':'','redirected':False}))
        with self.assertRaises(ConnectorError):odd.message_box('ana-ficticia')
        empty=self.connector(lambda r:httpx.Response(200,json={'status':200,'text':'[]','content_type':'application/json','url':'','redirected':False}))
        with self.assertRaises(ConnectorUncertain):empty.message_send('ana-ficticia',TEXT)


class SimulatedMessageTests(SimpleTestCase):
    def setUp(self):
        env=patch.dict(os.environ,{'OPERATOR_ALLOW_FAKE':'true'});env.start();self.addCleanup(env.stop)
        FakeConnector.reset();self.addCleanup(FakeConnector.reset)
        self.fake=FakeConnector('mensajes')
        self.ana=self.fake.seed_person('ana-ficticia','Ana Ficticia',distance='FIRST_DEGREE')
        self.bea=self.fake.seed_person('bea-ficticia','Bea Ficticia',distance='SECOND_DEGREE')

    def test_the_probe_says_what_the_real_one_says_and_writes_nothing(self):
        seen=self.fake.message_box(self.ana['id'])
        self.assertEqual(set(seen),set(SEEN))
        self.assertEqual((seen['degree'],seen['opened'],seen['refusal'],seen['thread']['messages']),(1,True,'',0))
        other=self.fake.message_box(self.bea['id'])
        self.assertEqual((other['degree'],other['opened'],other['wall'],other['refusal']),(2,False,'connect','message_degree'))
        self.assertEqual(self.fake.state['writes'],0)

    def test_a_pair_is_sent_in_order_and_read_back_from_the_inbox(self):
        first=self.fake.message_send(self.ana['id'],'Hola Ana')
        self.assertEqual((first['sent'],first['ordinal'],first['thread']['from_me'],first['thread']['last']),(True,1,1,'me'))
        second=self.fake.message_send(self.ana['id'],'Y una pregunta',expect='last_from_me',count=1)
        self.assertEqual((second['ordinal'],second['thread']['from_me']),(2,2))
        [chat]=self.fake.list_chats()
        self.assertEqual([(m['text'],m['is_sender']) for m in reversed(self.fake.list_chat_messages(chat['id']))],
                         [('Hola Ana',True),('Y una pregunta',True)])
        self.assertEqual(self.fake.state['writes'],2)

    def test_the_same_refusals_by_kind(self):
        cases=((lambda:self.fake.message_send(self.bea['id'],TEXT),'message_degree'),
               (lambda:self.fake.message_send(self.ana['id'],TEXT,expect='last_from_me',count=1),'message_thread'),
               (lambda:self.fake.message_send(self.ana['id'],'Mira https://ejemplo.test/x'),'invalid'),
               (lambda:self.fake.message_send(self.ana['id'],TEXT,expect='any'),'invalid'))
        for call,kind in cases:
            with self.subTest(kind=kind),self.assertRaises(ConnectorError) as e:call()
            self.assertEqual(e.exception.kind,kind)
        self.fake.seed_chat(self.ana['id'],[('Hola, ¿qué tal?',False,datetime(2026,12,17,9,0,tzinfo=timezone.utc))])
        with self.assertRaises(ConnectorError) as e:self.fake.message_send(self.ana['id'],TEXT)
        self.assertEqual(e.exception.kind,'message_thread')  # she wrote: it is hers to be answered, not this code's
        self.assertEqual(self.fake.state['writes'],0)

    def test_the_same_text_is_never_sent_twice_to_one_person(self):
        self.fake.message_send(self.ana['id'],'Hola Ana')
        with self.assertRaises(ConnectorError) as e:self.fake.message_send(self.ana['id'],'hola  ana',expect='last_from_me',count=1)
        self.assertEqual(e.exception.kind,'message_repeated')
        self.assertEqual(self.fake.state['writes'],1)
        self.assertEqual(self.fake.message_box(self.bea['id'],force=True)['clicked'],True)
        self.assertEqual(self.fake.message_box(self.bea['id'])['clicked'],False)

    def test_an_uncertain_send_is_never_repeated(self):
        self.fake.state['fail_next']='uncertain_not_applied'
        with self.assertRaises(ConnectorUncertain):self.fake.message_send(self.ana['id'],TEXT)
        with self.assertRaises(ConnectorError) as e:self.fake.message_send(self.ana['id'],TEXT)
        self.assertEqual(e.exception.kind,'message_repeated')
        self.assertEqual(self.fake.state['writes'],0)

"""The job search's MCP server: the protocol, the token and each family of tools, with a fake mailbox."""
import json
import os
from unittest.mock import patch
from django.test import Client, SimpleTestCase
from team_backend import correo_empleo
from team_backend.models import Interview, JobApplication
from team_backend.tests.test_postulaciones import EmploymentBase

TOKEN='t'*40


class McpTests(EmploymentBase):
    def setUp(self):
        super().setUp()
        env=patch.dict(os.environ,{'EMPLEO_MCP_TOKEN':TOKEN,'EMPLEO_MCP_CUENTA':str(self.account.pk)})
        env.start();self.addCleanup(env.stop)
        self.offer.description='Synthetic description of the role.';self.offer.eligibility='apta';self.offer.url='https://example.com/jobs/100'
        self.offer.save()
        self.web=Client()
    def rpc(self,method,params=None,token=TOKEN,rid=1):
        body={'jsonrpc':'2.0','method':method,'params':params or {}}
        if rid is not None:body['id']=rid
        return self.web.post('/api/v1/empleo/mcp',json.dumps(body),content_type='application/json',
                             **({'HTTP_AUTHORIZATION':'Bearer '+token} if token else {}))
    def tool(self,name,**args):
        result=self.rpc('tools/call',{'name':name,'arguments':args}).json()['result']
        return result['isError'],(result['content'][0]['text'] if result['isError'] else json.loads(result['content'][0]['text']))
    def test_off_without_settings_and_closed_without_the_token(self):
        self.assertEqual(self.rpc('ping',token=None).status_code,401)
        self.assertEqual(self.rpc('ping',token='x'*40).status_code,401)
        self.assertEqual(self.web.get('/api/v1/empleo/mcp',HTTP_AUTHORIZATION='Bearer '+TOKEN).status_code,405)
        with patch.dict(os.environ,{'EMPLEO_MCP_TOKEN':''}):self.assertEqual(self.rpc('ping').status_code,404)
    def test_the_handshake_lists_the_tools_and_a_notification_gets_no_body(self):
        start=self.rpc('initialize',{'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'prueba','version':'1'}}).json()['result']
        self.assertEqual((start['protocolVersion'],start['capabilities']),('2025-03-26',{'tools':{}}))
        self.assertEqual(self.rpc('notifications/initialized',rid=None).status_code,202)
        names=[t['name'] for t in self.rpc('tools/list').json()['result']['tools']]
        self.assertIn('ofertas_por_aplicar',names);self.assertIn('mover_etapa',names);self.assertIn('correo_buscar',names)
        self.assertEqual(self.rpc('nada/así').json()['error']['code'],-32601)
    def test_an_offer_goes_from_the_list_to_tracking_and_through_stages_of_his_own(self):
        failed,listed=self.tool('ofertas_por_aplicar')
        self.assertEqual([(o['id'],o['enlace']) for o in listed['ofertas']],[(str(self.offer.pk),'https://example.com/jobs/100')])
        self.assertEqual(self.tool('detalle_oferta',oferta=str(self.offer.pk))[1]['descripcion'],'Synthetic description of the role.')
        failed,marked=self.tool('marcar_oferta',oferta=str(self.offer.pk),decision='aplicada')
        self.assertFalse(failed);app=JobApplication.objects.get(pk=marked['postulacion'])
        self.assertEqual((app.state,self.tool('ofertas_por_aplicar')[1]['ofertas']),('enviada',[]))
        self.assertEqual(self.tool('mover_etapa',postulacion=str(app.pk),etapa='Prueba técnica')[1]['etapa'],'Prueba técnica')
        app.refresh_from_db();self.assertEqual((app.state,app.tracking['etapa']),('enviada','Prueba técnica'))
        self.assertEqual(self.tool('mover_etapa',postulacion=str(app.pk),etapa='respondieron')[1]['etapa'],'Respondieron')
        app.refresh_from_db();self.assertEqual((app.state,app.tracking['etapa']),('respondieron',''))
        self.assertEqual(self.tool('anotar_postulacion',postulacion=str(app.pk),notas='Piden portafolio.')[1]['notas'],'Piden portafolio.')
        failed,made=self.tool('crear_entrevista',postulacion=str(app.pk),cuando='2026-12-22T15:00:00-05:00',etapa='Primera llamada')
        self.assertFalse(failed);self.assertEqual(Interview.objects.get(pk=made['id']).stage,'Primera llamada')
        sheet=self.tool('seguimiento')[1]
        self.assertEqual((sheet['postulaciones'][0]['etapa'],len(sheet['postulaciones'][0]['entrevistas'])),('En entrevistas',1))
        self.assertEqual(len(self.tool('entrevistas')[1]['entrevistas']),1)
    def test_a_bad_id_a_missing_argument_or_another_members_offer_is_an_error_the_model_can_read(self):
        foreign=self.new_offer('200',account=self.foreign)
        for args in ({'oferta':str(foreign.pk)},{'oferta':'no-es-un-id'},{}):
            failed,text=self.tool('detalle_oferta',**args)
            self.assertTrue(failed);self.assertIsInstance(text,str)
        self.assertTrue(self.tool('crear_entrevista',postulacion=str(self.offer.pk),cuando='mañana')[0])
    def test_mail_tools_reach_the_mailbox_and_say_so_when_it_is_not_connected(self):
        failed,text=self.tool('correo_buscar',consulta='newer_than:7d')
        self.assertTrue(failed);self.assertIn('no está conectado',text)
        with patch.object(correo_empleo,'search',return_value=[{'id':'7','asunto':'Synthetic subject'}]) as search, \
             patch.object(correo_empleo,'label',return_value={'cambiados':2}) as label:
            self.assertEqual(self.tool('correo_buscar',consulta='from:example.com',maximo=5)[1]['correos'][0]['id'],'7')
            search.assert_called_once_with('from:example.com',5)
            self.assertEqual(self.tool('correo_etiquetar',correos=['7','8'],etiqueta='Empleo')[1],{'cambiados':2})
            label.assert_called_once_with(['7','8'],'Empleo',False)


class FakeBox:
    """What imaplib would answer, recorded: one message in «all mail»."""
    def __init__(self,host):self.calls=[];self.literal=None
    def login(self,user,password):self.calls.append(('login',user,password));return 'OK',[b'']
    def list(self):return 'OK',[b'(\\HasNoChildren) "/" "INBOX"',b'(\\All \\HasNoChildren) "/" "[Gmail]/Todos"']
    def select(self,name):self.calls.append(('select',name));return 'OK',[b'1']
    def logout(self):return 'BYE',[b'']
    def uid(self,command,*args):
        self.calls.append((command,*args,self.literal));self.literal=None
        if command=='SEARCH':return 'OK',[b'5 7']
        if command=='FETCH' and 'HEADER' in args[1]:
            return 'OK',[(b'1 (UID 7 X-GM-LABELS ("\\\\Inbox" "Empleo") FLAGS (\\Seen) BODY[HEADER.FIELDS (FROM TO SUBJECT DATE)] {90}',
                          b'From: Ada <ada@example.com>\r\nSubject: =?utf-8?q?Invitaci=C3=B3n?=\r\nDate: Tue, 15 Dec 2026 10:00:00 -0500\r\n\r\n'),b')']
        if command=='FETCH':
            return 'OK',[(b'1 (UID 7 X-GM-LABELS ("Empleo") BODY[] {80}',
                          b'From: ada@example.com\r\nSubject: Hola\r\nContent-Type: text/html; charset=utf-8\r\n\r\n<p>Texto <b>de ejemplo</b></p><script>x()</script>'),b')']
        return 'OK',[b'']


class MailboxTests(SimpleTestCase):
    def setUp(self):
        env=patch.dict(os.environ,{'EMPLEO_CORREO_USUARIO':'ada@example.com','EMPLEO_CORREO_CLAVE':'abcd efgh ijkl mnop'})
        env.start();self.addCleanup(env.stop);self.boxes=[]
    def connect(self,host):
        self.boxes.append(FakeBox(host));return self.boxes[-1]
    def test_search_and_read_never_mark_as_seen_and_open_the_all_mail_folder_whatever_its_name(self):
        rows=correo_empleo.search('from:example.com',connect=self.connect);box=self.boxes[-1]
        self.assertEqual((rows[0]['id'],rows[0]['asunto'],rows[0]['leido'],rows[0]['etiquetas']),('7','Invitación',True,['\\\\Inbox','Empleo']))
        self.assertEqual(box.calls[0],('login','ada@example.com','abcdefghijklmnop'));self.assertEqual(box.calls[1],('select','"[Gmail]/Todos"'))
        self.assertEqual(box.calls[2],('SEARCH','CHARSET','UTF-8','X-GM-RAW',b'from:example.com'))
        self.assertIn('BODY.PEEK',box.calls[3][2])
        message=correo_empleo.read('7',connect=self.connect)
        self.assertEqual(message['texto'],'Texto de ejemplo');self.assertIn('BODY.PEEK[]',self.boxes[-1].calls[2][2])
    def test_organising_only_stores_labels_and_flags(self):
        correo_empleo.label(['5','7'],'Búsqueda/Entrevistas',connect=self.connect)
        self.assertEqual(self.boxes[-1].calls[2][:4],('STORE','5,7','+X-GM-LABELS','("B&APo-squeda/Entrevistas")'))
        correo_empleo.archive(['7'],connect=self.connect);self.assertEqual(self.boxes[-1].calls[2][:4],('STORE','7','-X-GM-LABELS','(\\Inbox)'))
        correo_empleo.mark_read('7',connect=self.connect);self.assertEqual(self.boxes[-1].calls[2][:4],('STORE','7','+FLAGS','(\\Seen)'))
        for bad in (['7; DELETE'],[],['1']*101):
            with self.assertRaises(correo_empleo.MailError):correo_empleo.archive(bad,connect=self.connect)
        with self.assertRaises(correo_empleo.MailError):correo_empleo.label(['7'],'\\Trash',connect=self.connect)
    def test_without_the_app_password_nothing_connects(self):
        with patch.dict(os.environ,{'EMPLEO_CORREO_CLAVE':''}),self.assertRaises(correo_empleo.MailError):correo_empleo.search('x',connect=self.connect)
        self.assertEqual(self.boxes,[])

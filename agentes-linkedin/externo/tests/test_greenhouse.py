"""The agent on a board shaped like the real Greenhouse one: real Chromium, a local synthetic page, no provider.

The page (fixtures/greenhouse_real.html) behaves as the observed board does: lists that only show their options while
open, helper inputs beside them, a telephone widget that rewrites the number, a résumé that is uploaded the moment it is
chosen, a human check loaded as a script and a send by fetch. Each test is one thing the agent meets there."""
import base64
import tempfile
import unittest
from contextlib import asynccontextmanager
from aiohttp import web
from aiohttp.test_utils import TestServer
from externo import greenhouse
from externo.contrato import Question, key
from externo.navegacion import browser, same
from externo.servicio import Service
from .support import FIXTURES, PDF

NATIONALITIES=[f'Nationality {n}' for n in range(1,151)]
ANSWERS=[(Question('first_name','First Name*','text'),'Ada','perfil.nombre'),
         (Question('phone','Phone','text',native_type='tel'),'5550199','empleo.telefono'),
         (Question('question_1','English level*','select',['B1','B2','C1']),'C1','empleo.ingles'),
         (Question('question_2[]','Please indicate your nationality:*','text'),'Nationality 42','empleo.nacionalidad'),
         (Question('question_3','Why this role?*','text'),'Because the synthetic role fits.','empleo.formulario.motivo'),
         (Question('question_4','I agree to the synthetic notice*','checkbox'),'true','empleo.formulario.aviso')]


class GreenhouseBoardTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.posts=[];self.uploads=[];self.opened=[]
        async def page(request):return web.Response(text=(FIXTURES/'greenhouse_real.html').read_text(),content_type='text/html')
        async def script(request):return web.Response(text='',content_type='application/javascript')
        async def upload(request):
            data=await request.post();self.uploads.append((data['file'].filename,data['file'].file.read()));return web.Response(text='ok')
        async def submitted(request):self.posts.append(dict(await request.post()));return web.Response(text='ok')
        app=web.Application();app.router.add_get('/acme/jobs/1',page);app.router.add_get('/recaptcha/enterprise.js',script)
        app.router.add_post('/s3',upload);app.router.add_post('/submitted',submitted)
        self.server=TestServer(app);await self.server.start_server();self.addAsyncCleanup(self.server.close)
        def opener(request,ledger,work):
            @asynccontextmanager
            async def keep():
                async with browser(request,ledger,work) as session:
                    self.opened.append(session);yield session
            return keep()
        self.service=Service(self.temp.name,local=True,view=None,opener=opener,hold_seconds=20)
        self.addAsyncCleanup(self.service.close)

    def data(self,approved=False,answers=ANSWERS,**changes):
        url=str(self.server.make_url('/acme/jobs/1'))
        return {'application_id':'synthetic-board','apply_url':url,'allowed_domains':[url.split('/')[2].split(':')[0]],
                'answers':{key(q):{'text':q.text,'kind':q.kind,'options':q.options,'answer':value,'source':source} for q,value,source in answers},
                'member':{'phone':{'answer':'5550199','source':'empleo.telefono'}},'approved':approved,
                'resume':{'name':'synthetic.pdf','base64':base64.b64encode(PDF).decode()},**changes}

    async def run_board(self,*args,**changes):
        from unittest.mock import patch
        from externo import adaptadores
        with patch('externo.adaptadores.choose',return_value=adaptadores.ADAPTERS['greenhouse']):
            return await self.service.run(self.data(*args,**changes))

    async def test_it_asks_what_it_does_not_know_with_the_real_options_and_touches_nothing(self):
        result=await self.run_board(answers=ANSWERS[:2])
        self.assertEqual(result.state,'preguntas',result.reason)
        asked={q['text']:(q['kind'],q['options']) for q in result.questions}
        self.assertEqual(asked,{'English level*':('select',['B1','B2','C1']),'Please indicate your nationality:*':('text',[]),
                                'Why this role?*':('text',[]),'I agree to the synthetic notice*':('checkbox',[])})
        # Not asked: the helper inputs, the telephone widget's search box and the long optional lists (school, country).
        self.assertEqual((self.uploads,self.posts),([],[]))

    async def test_it_prepares_the_whole_form_without_uploading_the_resume_or_sending(self):
        result=await self.run_board()
        self.assertEqual((result.state,result.captcha),('lista_para_enviar',True),result.reason)
        self.assertEqual(result.fields,{'First Name*':'Ada','Phone':'5550199','Resume/CV*':'synthetic.pdf','English level*':'C1',
                                        'Please indicate your nationality:*':'Nationality 42','Why this role?*':'Because the synthetic role fits.',
                                        'I agree to the synthetic notice*':'true'})
        self.assertEqual((self.uploads,self.posts),([],[]))

    async def test_an_answer_that_is_not_among_the_options_stops_it(self):
        wrong=[row if row[0].id!='question_2[]' else (row[0],'Nationality 999',row[2]) for row in ANSWERS]
        result=await self.run_board(answers=wrong)
        self.assertEqual(result.state,'detenida');self.assertIn('opciones',result.reason);self.assertEqual((self.uploads,self.posts),([],[]))

    async def test_approved_but_without_the_member_it_neither_uploads_nor_sends(self):
        result=await self.run_board(True)
        self.assertEqual(result.state,'lista_para_enviar');self.assertIn('verificación humana',result.reason)
        self.assertEqual((self.uploads,self.posts),([],[]))

    async def test_a_form_that_changed_since_the_approval_does_not_get_the_resume(self):
        result=await self.run_board(True,assisted=True,review='0'*64)
        self.assertEqual(result.state,'lista_para_enviar',result.reason);self.assertIn('nueva aprobación',result.reason)
        self.assertEqual((self.uploads,self.posts),([],[]))

    async def test_assisted_it_fills_uploads_once_and_the_member_sends(self):
        prepared=await self.run_board()
        result=await self.run_board(True,assisted=True,review=prepared.review)
        self.assertEqual(result.state,'verificacion',result.reason)
        self.assertEqual(self.uploads,[('synthetic.pdf',PDF)]);self.assertEqual(self.posts,[])
        session=self.opened[-1]
        self.assertEqual(await session.page.locator('#phone').input_value(),'555 0199')  # rewritten by the widget, same number
        self.assertFalse(self.service.status('synthetic-board').attempted)
        await session.page.locator('button[type="submit"]').click()  # the member, in the remote view
        await self.service.task
        final=self.service.status('synthetic-board')
        self.assertEqual((final.state,final.attempted,final.confirmation),('enviada',True,'Thank you for applying.'),final.reason)
        self.assertEqual(self.posts,[{'first_name':'Ada','phone':'555 0199','resume':'synthetic.pdf','question_3':'Because the synthetic role fits.',
                                      'country':'','school--0':'','question_1':'C1','question_2[]':'Nationality 42'}])
        self.assertEqual(len(self.uploads),1)

    async def test_assisted_and_nobody_sends_leaves_no_attempt(self):
        self.service.hold_seconds=1
        result=await self.run_board(True,assisted=True);self.assertEqual(result.state,'verificacion',result.reason)
        await self.service.task
        final=self.service.status('synthetic-board')
        self.assertEqual((final.state,final.attempted,self.posts),('detenida',False,[]));self.assertIn('tiempo',final.reason)


class GreenhouseRulesTests(unittest.TestCase):
    def test_only_the_boards_own_bucket_receives_the_resume(self):
        for url in ('https://grnhse-prod-jben-us-east-1.s3.amazonaws.com/','https://grnhse-prod-jben-eu.s3.eu-west-1.amazonaws.com/x'):
            self.assertTrue(greenhouse.upload_host(url),url)
        for url in ('http://grnhse-prod-jben-us-east-1.s3.amazonaws.com/','https://other-bucket.s3.amazonaws.com/','https://s3.amazonaws.com/grnhse-prod/',
                    'https://grnhse-prod.s3.amazonaws.com.example.test/','https://www.linkedin.com/li/track'):
            self.assertFalse(greenhouse.upload_host(url),url)
        self.assertTrue(greenhouse.CONFIRMATION.search('Thank you for applying.'));self.assertFalse(greenhouse.CONFIRMATION.search('Apply for this job'))

    def test_the_boards_own_hosts_count_only_for_an_application_on_a_board(self):
        board=['job-boards.greenhouse.io']
        for url in ('https://job-boards.cdn.greenhouse.io/locales/en/common.x.json','https://boards.greenhouse.io/v1/boards/acme/education/degrees?page=1'):
            self.assertTrue(greenhouse.companion(url,board),url);self.assertFalse(greenhouse.companion(url,['careers.example.test']),url)
        for url in ('https://my.greenhouse.io/users/self','http://boards.greenhouse.io/x','https://boards.greenhouse.io.example.test/x','https://www.dropbox.com/x'):
            self.assertFalse(greenhouse.companion(url,board),url)

    def test_a_telephone_is_the_same_number_however_it_is_spaced(self):
        tel=Question('phone','Phone','text',native_type='tel')
        self.assertTrue(same(tel,'+57 315 5550199','+57 315 555 0199'));self.assertFalse(same(tel,'+57 315 555 0198','+57 315 555 0199'))
        self.assertFalse(same(Question('n','Name','text'),'Ada ','Ada'))

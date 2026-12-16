"""Real Chromium against only a local fixture server; generic actions use a scripted seam, never a provider."""
import tempfile
import unittest
from unittest.mock import patch
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from externo import adaptadores, generico
from externo.contrato import Request
from externo.navegacion import browser
from externo.servidor import build
from externo.servicio import Service
from .support import FIXTURES, FakeAgent, payload

class LocalBrowserTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.posts=[]
        async def fixture(request):return web.Response(text=(FIXTURES/(request.match_info['name']+'.html')).read_text(),content_type='text/html')
        async def submitted(request):
            self.posts.append(await request.post());return web.Response(text='<h1>Application submitted</h1>',content_type='text/html')
        app=web.Application();app.router.add_get('/{name}',fixture);app.router.add_post('/submitted',submitted)
        self.server=TestServer(app);await self.server.start_server();self.addAsyncCleanup(self.server.close)
        self.service=Service(self.temp.name,local=True)
    def data(self,name,approved=False):return payload(str(self.server.make_url('/'+name)),approved)
    async def run_adapter(self,name,approved=False,**changes):
        data=self.data(name,approved);data.update(changes)
        adapter=adaptadores.ADAPTERS.get(name,adaptadores.ADAPTERS['greenhouse'])
        with patch('externo.adaptadores.choose',return_value=adapter):return await self.service.run(data)
    async def test_three_assumed_adapters_prepare_and_submit_once(self):
        for name in ('greenhouse','lever','ashby'):
            result=await self.run_adapter(name,application_id=name)
            self.assertEqual(result.state,'lista_para_enviar',result.reason);self.assertEqual(self.posts,[])
        result=await self.run_adapter('greenhouse',True,application_id='greenhouse')
        self.assertEqual(result.state,'enviada',result.reason);self.assertEqual(len(self.posts),1)
        result=await self.run_adapter('greenhouse',True,application_id='greenhouse')
        self.assertEqual(result.state,'detenida');self.assertEqual(len(self.posts),1)
    async def test_multi_step_and_file_upload_with_scripted_agent(self):
        async def generic(session):
            return await generico.run(session,lambda s,c:FakeAgent(c,[('llenar_formulario',()),('avanzar_formulario',()),('listo_para_enviar',('done',))]))
        self.service.generic=generic
        result=await self.service.run(self.data('custom'))
        self.assertEqual(result.state,'lista_para_enviar',result.reason);self.assertEqual(result.fields['Resume'],'synthetic.pdf')
        self.assertEqual(self.posts,[])
    async def test_account_creation_and_injection_stop_without_submission(self):
        result=await self.service.run(self.data('account',True));self.assertEqual(result.state,'detenida')
        result=await self.run_adapter('injection',True);self.assertEqual(result.state,'preguntas',result.reason)
        self.assertEqual(result.questions[0]['text'],'Years of Python');self.assertEqual(self.posts,[])
    async def test_changed_approved_review_cannot_send(self):
        result=await self.run_adapter('greenhouse',True,review='0'*64)
        self.assertEqual(result.state,'lista_para_enviar',result.reason);self.assertEqual(self.posts,[])
    async def test_unapproved_post_and_off_domain_redirect_are_blocked(self):
        request=Request(self.data('greenhouse'),local=True)
        async with browser(request,self.service.ledger,self.temp.name) as session:
            with self.assertRaises(Exception):await session.page.goto('http://elsewhere.invalid/apply',timeout=1000)
            self.assertIn('dominios',session.blocked)
        self.assertEqual(self.posts,[])
    async def test_unknown_adapter_falls_back_and_profiles_are_fresh(self):
        profiles=[]
        async def generic(session):
            profiles.append(session.workspace/'profile')
            self.assertEqual(await session.page.context.cookies(),[])
            await session.page.context.add_cookies([{'name':'synthetic','value':'one','url':session.page.url}])
            session.result.state='detenida'
        self.service.generic=generic
        with patch('externo.adaptadores.choose',return_value=adaptadores.Adapter('unknown','form#missing','button','Success')):
            await self.service.run(self.data('greenhouse'));await self.service.run(self.data('greenhouse'))
        self.assertEqual(len(profiles),2);self.assertNotEqual(profiles[0],profiles[1]);self.assertFalse(profiles[0].exists())
    async def assisted(self,**changes):
        """An assisted run on the page with a human check, without a screen; returns (answer, the open session)."""
        opened=[]
        def opener(request,ledger,work):
            from contextlib import asynccontextmanager
            @asynccontextmanager
            async def keep():
                async with browser(request,ledger,work) as session:
                    opened.append(session);yield session
            return keep()
        self.service=Service(self.temp.name,local=True,view=None,opener=opener,hold_seconds=changes.pop('hold',20))
        data=self.data('captcha',True);data.update(assisted=True,**changes)
        with patch('externo.adaptadores.choose',return_value=adaptadores.ADAPTERS['greenhouse']):
            result=await self.service.run(data)
        return result,(opened[0] if opened else None)
    async def test_a_human_check_is_never_sent_alone_and_the_member_sends_it_in_the_assisted_run(self):
        result=await self.run_adapter('captcha',application_id='c1')
        self.assertEqual((result.state,result.captcha),('lista_para_enviar',True),result.reason)
        result=await self.run_adapter('captcha',True,application_id='c1')  # approved, but nobody to pass the check
        self.assertEqual(result.state,'lista_para_enviar');self.assertIn('verificación humana',result.reason);self.assertEqual(self.posts,[])
        result,session=await self.assisted(application_id='c1')
        self.assertEqual(result.state,'verificacion',result.reason);self.assertEqual(self.posts,[])
        self.assertEqual(self.service.status('c1').state,'verificacion')
        busy=await self.service.run(self.data('greenhouse'));self.assertTrue(busy.busy);self.assertEqual(self.posts,[])
        await session.page.locator('button[type="submit"]').click()  # the member, in the remote view
        await self.service.task
        final=self.service.status('c1')
        self.assertEqual((final.state,final.attempted,len(self.posts)),('enviada',True,1),final.reason)
        again,_=await self.assisted(application_id='c1');self.assertEqual(again.state,'detenida');self.assertEqual(len(self.posts),1)
    async def test_an_assisted_run_nobody_finishes_sends_nothing_and_can_be_tried_again(self):
        result,_=await self.assisted(application_id='c2',hold=1);self.assertEqual(result.state,'verificacion')
        await self.service.task
        final=self.service.status('c2');self.assertEqual((final.state,final.attempted),('detenida',False));self.assertIn('tiempo',final.reason)
        result,_=await self.assisted(application_id='c2');self.assertEqual(result.state,'verificacion')
        self.assertTrue(self.service.cancel('c2'));await self.service.task
        self.assertIn('Cancelaste',self.service.status('c2').reason);self.assertEqual(self.posts,[])
    async def test_assisted_needs_approval(self):
        data=self.data('captcha');data['assisted']=True
        with self.assertRaises(Exception):await self.service.run(data)

    async def test_http_auth_and_single_operation(self):
        client=TestClient(TestServer(build('t'*32,self.temp.name,service=self.service)))
        await client.start_server();self.addAsyncCleanup(client.close)
        response=await client.post('/v1/postulaciones',json=self.data('greenhouse'));self.assertEqual(response.status,401)
        response=await client.post('/v1/postulaciones',headers={'Authorization':'Bearer wrong'},json={});self.assertEqual(response.status,403)
        response=await client.post('/v1/postulaciones',headers={'Authorization':'Bearer '+'t'*32},json={});self.assertEqual(response.status,400)

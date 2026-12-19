"""Fixed applications through the real HTTP service; Chromium sees only a local HTML server."""
import asyncio
import json
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from linkedin_directo.transporte import Request, bad_path
from navegador import pagina, solicitudes
from navegador.ajustes import Settings, BUDGETS, load
from navegador.cuenta import Account, Refused
from navegador.servidor import build, SERVICE
from tests.falsos import World, TOKEN


def request(action,session=None,values=None,job='100'):
    body={'action':action}
    if session is not None:body['session']=session
    if action=='fill':body['values']=values
    return Request('POST',f'/jobs/view/{job}/','application',body,action=='submit','application_'+action)


class StubApplication:
    instances=[]
    def __init__(self,page,path,session):
        self.path,self.session=path,session;self.discards=0;self.clicks=0;self.problem=None
        self.__class__.instances.append(self)
    async def guard(self):
        if self.problem:raise self.problem
    async def open(self):return {'session':self.session,'html':'form','errors':[]}
    async def fill(self,values):return await self.open()
    async def advance(self):return await self.open()
    async def ready(self):return 'submit button'
    async def submit(self,button):self.clicks+=1;return {'confirmation':'Solicitud enviada'}
    async def discard(self):self.discards+=1;return {'discarded':True}


class ApplicationGuards(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.world=World();self.addCleanup(self.world.tmp.cleanup)
        self.account=Account('prueba',self.world.settings,**self.world.deps())
        self.addAsyncCleanup(self.account.close)
        stub=patch('navegador.cuenta.solicitudes.Application',StubApplication);stub.start();self.addCleanup(stub.stop)
        StubApplication.instances=[]
    async def call(self,action,session=None,values=None,job='100',rid=None):
        answer=await self.account.call(request(action,session,values,job),rid or uuid.uuid4().hex,self.world.clock())
        return json.loads(answer.text)
    async def test_submit_counts_once_and_permanent_offer_marker_survives_restart(self):
        session=(await self.call('open'))['session'];rid=uuid.uuid4().hex
        await self.call('submit',session,rid=rid)
        self.assertEqual(len(self.account.store.usage('applications',self.world.clock())),1)
        await self.call('submit',session,rid=rid)
        self.assertEqual(StubApplication.instances[-1].clicks,1)
        await self.account.close()
        with self.assertRaises(Refused):await self.call('open')
        self.account.store.prune_writes(self.world.clock()+31*86400)
        with self.assertRaises(Refused):await self.call('open')
    async def test_allowlist_is_enforced_in_service_before_browser_opens(self):
        for req in (Request('POST','/jobs/view/100/','application',{'action':'script','code':'bad'}),
                    Request('POST','/jobs/view/100/','application',{'action':'submit','session':'a'*32},False,'application_submit'),
                    Request('POST','/in/else/','application',{'action':'open'},False,'application_open')):
            with self.assertRaises(Refused):await self.account.call(req,uuid.uuid4().hex,self.world.clock())
        self.assertEqual(StubApplication.instances,[])
        self.assertEqual(self.world.browser.launches,0)
    async def test_caps_stop_submit_and_discard_without_counting(self):
        session=(await self.call('open'))['session']
        self.account.store.count(['applications']*5,self.world.clock())
        with self.assertRaises(Refused) as caught:await self.call('submit',session)
        self.assertEqual(caught.exception.code,'budget');self.assertEqual(StubApplication.instances[-1].clicks,0)
        self.assertEqual(StubApplication.instances[-1].discards,1)
    async def test_one_session_blocks_regular_reads_second_open_and_wrong_token(self):
        await self.call('open')
        with self.assertRaises(Refused):await self.account.call(Request('GET','/voyager/api/me','voyager'),uuid.uuid4().hex,self.world.clock())
        with self.assertRaises(Refused):await self.call('open',job='101')
        self.assertIsNone(self.account.application)
        session=(await self.call('open'))['session']
        with self.assertRaises(Refused):await self.call('fill','0'*32,{})
        self.assertIsNone(self.account.application)
    async def test_checkpoint_stops_account_and_attempts_discard(self):
        session=(await self.call('open'))['session'];app=StubApplication.instances[-1]
        app.problem=pagina.Stop('la página está en /checkpoint',session=True)
        with self.assertRaises(Refused):await self.call('advance',session)
        self.assertTrue(self.account.store.stopped());self.assertEqual(app.discards,1)
    async def test_uncertain_submit_is_counted_and_never_repeated(self):
        session=(await self.call('open'))['session']
        async def lost(button):raise RuntimeError('lost')
        app=StubApplication.instances[-1];app.submit=lost
        with self.assertRaises(Refused) as caught:await self.call('submit',session)
        self.assertEqual(caught.exception.status,504)
        self.assertEqual(len(self.account.store.usage('applications',self.world.clock())),1)
        with self.assertRaises(Refused):await self.call('open')
    async def test_existing_stop_and_corrupt_tombstone_are_fail_closed(self):
        session=(await self.call('open'))['session'];app=StubApplication.instances[-1]
        self.account.store.stop('Parada del operador',self.world.clock())
        with self.assertRaises(Refused):await self.call('submit',session)
        self.assertEqual(app.discards,1);self.assertEqual(app.clicks,0)
        self.account.store.resume()
        self.account.store.attempt_application('/jobs/view/100/','test',self.world.clock())
        self.account.store.root.joinpath('postulaciones','100.json').write_text('broken')
        with self.assertRaises(Refused):await self.call('open')

    async def test_fixed_steps_are_paced_and_only_submit_spends_application_budget(self):
        session=(await self.call('open'))['session']
        await self.call('fill',session,{'phone':'5550199'})
        await self.call('advance',session)
        await self.call('discard',session)
        self.assertEqual(self.world.pauses,[7.0]*4)
        self.assertEqual(self.account.store.usage('applications',self.world.clock()),[])
        self.assertEqual(len(self.account.store.usage('read',self.world.clock())),4)

    async def test_cap_default_and_environment(self):
        self.assertEqual(BUDGETS[('applications','day')],5)
        self.assertEqual(load({'NAVEGADOR_POSTULACIONES_DIA':'2'},need_token=False).budgets[('applications','day')],2)


class LocalPage(pagina.Page):
    async def trouble(self):
        # Test-only boundary: every request is blocked unless it targets the test's local server.
        bad=bad_path(self.tab.url)
        return f'la página está en {bad}' if bad else ''


class LocalApplicationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.pw=None;self.browser=None
        from patchright.async_api import async_playwright
        self.pw=await async_playwright().start();self.addAsyncCleanup(self.pw.stop)
        try:self.browser=await self.pw.chromium.launch(headless=True)
        except Exception as exc:self.skipTest('Chromium no disponible en sandbox: '+str(exc).splitlines()[0])
        self.addAsyncCleanup(self.browser.close)
        self.context=await self.browser.new_context();self.addAsyncCleanup(self.context.close)
        self.html=Path(__file__).with_name('fixtures').joinpath('solicitud.html').read_text()
        site=web.Application()
        async def serve(req):return web.Response(text=self.html,content_type='text/html')
        site.router.add_get('/{tail:.*}',serve)
        self.site=TestServer(site);await self.site.start_server();self.addAsyncCleanup(self.site.close)
        self.origin=str(self.site.make_url('/')).rstrip('/')
        async def only_local(route):
            if route.request.url.startswith(self.origin+'/'):await route.continue_()
            else:await route.abort()
        await self.context.route('**/*',only_local)
        self.tab=await self.context.new_page();self.page=LocalPage(self.context,self.tab);self.page.loaded_at=time.time()
        async def opener(profile,settings):return self.page
        settings=Settings(TOKEN,Path(self.temp.name),pause=(0,0),headless=True)
        settings.account_dir('prueba').joinpath('perfil').mkdir(parents=True)
        app=build(settings,opener=opener)
        self.client=TestClient(TestServer(app));await self.client.start_server();self.addAsyncCleanup(self.client.close)
        self.account=app[SERVICE].account('prueba')
        origin=patch('navegador.pagina.ORIGIN',self.origin);origin.start();self.addCleanup(origin.stop)
        self.session=None
    async def call(self,action,values=None):
        req=request(action,self.session,values)
        response=await self.client.post('/v1/cuentas/prueba/llamadas',json={**req.__dict__,'request_id':uuid.uuid4().hex},
                                       headers={'Authorization':'Bearer '+TOKEN})
        body=await response.json()
        if response.status==200:
            body=json.loads(body['text']);self.session=body.get('session',self.session)
        return response.status,body
    async def review(self):
        self.assertEqual((await self.call('open'))[0],200)
        status,body=await self.call('fill',{'phone':'5550199','country':'País 2 (+2)','city':'Ciudad Ejemplo'})
        self.assertEqual(status,200,body);self.assertIn('5550199',body['html']);self.assertNotIn('5550100',body['html'])
        self.assertEqual((await self.call('advance'))[0],200)
        self.assertEqual((await self.call('fill',{'resumes':'cv-ejemplo.pdf'}))[0],200)
        self.assertEqual((await self.call('advance'))[0],200)
    async def test_full_form_decoy_replacement_resume_follow_and_confirmation(self):
        await self.review()
        status,body=await self.call('fill',{'follow':False});self.assertEqual(status,200,body)
        status,body=await self.call('submit');self.assertEqual(status,200,body)
        self.assertEqual(body['confirmation'],'Solicitud enviada')
        self.assertEqual(await self.tab.evaluate('[sent,decoy,saved,data.phone,data.resume,data.follow]',isolated_context=False),
                         [1,False,0,'5550199','cv-ejemplo.pdf',False])
        self.assertEqual(len(self.account.store.usage('applications',time.time())),1)
    async def test_validation_is_returned_without_advancing_then_discard_keeps_no_draft(self):
        await self.call('open');await self.tab.evaluate('window.validation=true',isolated_context=False)
        status,body=await self.call('advance');self.assertEqual(status,200,body)
        self.assertEqual(body['errors'],['Revisa el teléfono']);self.assertIn('1/3 páginas',body['html'])
        self.assertEqual((await self.call('discard'))[0],200)
        self.assertEqual(await self.tab.evaluate('[sent,discarded,saved]',isolated_context=False),[0,1,0])
    async def test_discard_finds_the_forms_own_close_among_others_with_the_same_label(self):
        await self.call('open')
        await self.tab.evaluate('document.body.insertAdjacentHTML("beforeend",\'<dialog open><button aria-label="Descartar">×</button>'
                                '<button aria-label="Guardar empleo">Guardar</button></dialog>\')',isolated_context=False)
        status,body=await self.call('discard');self.assertEqual(status,200,body)
        self.assertEqual(await self.tab.evaluate('[sent,discarded,saved]',isolated_context=False),[0,1,0])
        self.assertFalse(self.account.store.stopped())
    async def test_a_discard_that_fails_stops_the_application_but_never_the_whole_account(self):
        await self.call('open');await self.tab.evaluate('window.closeForm=()=>{}',isolated_context=False)
        with patch('navegador.solicitudes.TIMEOUT',600):status,body=await self.call('discard')
        self.assertEqual(status,422,body)
        self.assertFalse(self.account.store.stopped());self.assertIsNone(self.account.application)
        self.assertEqual(await self.tab.evaluate('[sent,saved]',isolated_context=False),[0,0])
        self.assertEqual((await self.call('discard'))[0],422)  # that one is still open: it is not told as closed
    async def test_a_form_that_never_opens_is_a_slow_page_and_does_not_stop_the_account(self):
        self.html=self.html.replace('<div id="start"><button onclick="openForm()">','<div id="start"><button onclick="void 0">')
        with patch('navegador.solicitudes.SLOW',600):status,body=await self.call('open')
        self.assertEqual(status,422,body);self.assertIn('tardó demasiado',json.dumps(body,ensure_ascii=False))
        self.assertFalse(self.account.store.stopped())
        self.assertEqual(await self.tab.evaluate('[sent,discarded,saved]',isolated_context=False),[0,0,0])
    async def test_duplicate_footer_destroys_session_and_discards(self):
        await self.call('open');await self.tab.evaluate('window.duplicate=true;draw()',isolated_context=False)
        self.assertEqual((await self.call('advance'))[0],422)
        self.assertIsNone(self.account.application);self.assertEqual(await self.tab.evaluate('discarded',isolated_context=False),1)
    async def test_follow_cannot_be_submitted_checked(self):
        await self.review();self.assertEqual((await self.call('submit'))[0],422)
        self.assertEqual(await self.tab.evaluate('[sent,discarded,saved]',isolated_context=False),[0,1,0])
    async def test_unknown_control_id_and_upload_are_refused(self):
        await self.call('open');self.assertEqual((await self.call('fill',{'not-on-page':'x'}))[0],422)
        self.assertEqual(await self.tab.evaluate('discarded',isolated_context=False),1)
        status,body=await self.call('discard');self.assertEqual((status,body.get('discarded')),(200,True),body)  # already closed
    async def test_checkpoint_kills_session_and_stops_account(self):
        await self.call('open');await self.tab.goto(self.origin+'/checkpoint/')
        self.assertEqual((await self.call('advance'))[0],409)
        self.assertTrue(self.account.store.stopped());self.assertIsNone(self.account.application)
    async def test_missing_confirmation_is_uncertain_and_not_retried(self):
        await self.review();await self.call('fill',{'follow':False})
        await self.tab.evaluate('window.noConfirmation=true',isolated_context=False)
        self.assertEqual((await self.call('submit'))[0],504)
        self.assertTrue(self.account.store.application_attempt('/jobs/view/100/'))

    async def test_two_primary_apply_buttons_are_rejected(self):
        self.html=self.html.replace('<div id="start">','<div id="start"><button>Solicitud sencilla</button>')
        self.assertEqual((await self.call('open'))[0],422)
        self.assertIsNone(self.account.application)

    async def test_no_primary_apply_button_is_rejected_even_with_decoy(self):
        self.html=self.html.replace('<button onclick="openForm()">Solicitud sencilla</button>','')
        self.assertEqual((await self.call('open'))[0],422)
        self.assertIsNone(self.account.application)

    async def test_custom_native_controls_are_filled_by_id_and_visible_label(self):
        await self.call('open')
        await self.tab.evaluate("""document.querySelector('[data-testid="lazy-column"]').insertAdjacentHTML('beforeend',
            '<label for="years">Years</label><input id="years" type="number">'+
            '<label for="extra">Extra</label><textarea id="extra"></textarea>'+
            '<fieldset role="radiogroup" id="authorization"><legend>Authorization</legend>'+
            '<label><input id="yes" type="radio" name="auth">Yes</label><label><input id="no" type="radio" name="auth">No</label></fieldset>'+
            '<label><input id="consent" type="checkbox">Consent</label>')""")
        status,body=await self.call('fill',{'years':'3','extra':'Texto confirmado','auth':'No','consent':True})
        self.assertEqual(status,200,body)
        self.assertEqual(await self.tab.evaluate('[years.value,extra.value,document.querySelector("#no").checked,consent.checked]',isolated_context=False),
                         ['3','Texto confirmado',True,True])

    async def test_review_changed_after_read_cannot_be_submitted(self):
        await self.review();await self.call('fill',{'follow':False})
        await self.tab.evaluate('document.querySelector("dd").textContent="Changed"',isolated_context=False)
        self.assertEqual((await self.call('submit'))[0],422)
        self.assertEqual(await self.tab.evaluate('sent',isolated_context=False),0)

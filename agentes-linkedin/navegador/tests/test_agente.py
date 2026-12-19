"""The general form agent, with neither a model nor a browser: what it reports against what the page shows."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from linkedin_directo import permitidas
from linkedin_directo.transporte import Request
from navegador import agente

URL='https://www.linkedin.com/jobs/view/100/'


class Tab:
    def __init__(self,ctx):self.ctx=ctx;self.url='about:blank';self.closed=False
    async def goto(self,url,**_):self.url=url
    async def bring_to_front(self):pass
    async def wait_for_timeout(self,_):pass
    async def evaluate(self,_):return self.ctx.text
    async def close(self):self.closed=True
    def is_closed(self):return self.closed


class Ctx:
    def __init__(self,text=''):self.text=text;self.feed=Tab(self);self.pages=[self.feed]
    async def new_page(self):
        tab=Tab(self);self.pages.append(tab);return tab


def factory(estado,motivo='',respuestas=(),seen=None):
    def make(cdp_url,task,model):
        if seen is not None:seen.update(cdp_url=cdp_url,task=task,model=model)
        out=SimpleNamespace(estado=estado,motivo=motivo,respuestas=[SimpleNamespace(pregunta=q,respuesta=a) for q,a in respuestas])
        async def run(max_steps,timeout):return SimpleNamespace(structured_output=out,number_of_steps=lambda:3)
        async def stop():pass
        return SimpleNamespace(run=run,browser=SimpleNamespace(stop=stop))
    return make


class AgentRunTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.profile=Path(folder.name);(self.profile/'DevToolsActivePort').write_text('4567\n/devtools/browser/x\n')
    async def run_agent(self,ctx,estado,**extra):
        return await agente.run(ctx,self.profile,URL,{'candidato':{'nombre':'Ada Ejemplo'}},'modelo',agent_factory=factory(estado,**extra))
    async def test_sent_only_when_the_page_shows_it_and_its_tab_is_closed_afterwards(self):
        ctx=Ctx('Solicitud enviada');seen={}
        result=await self.run_agent(ctx,'enviada',respuestas=[('First name','Ada')],seen=seen)
        self.assertEqual((result['state'],result['answers'],result['steps']),('enviada',[{'question':'First name','answer':'Ada'}],3))
        self.assertEqual(seen['cdp_url'],'http://127.0.0.1:4567');self.assertIn('Ada Ejemplo',seen['task']);self.assertIn(URL,seen['task'])
        self.assertFalse(ctx.feed.closed);self.assertTrue(all(t.closed for t in ctx.pages if t is not ctx.feed))
    async def test_a_send_the_agent_reports_and_the_page_does_not_show_is_uncertain(self):
        self.assertEqual((await self.run_agent(Ctx('Solicitud sencilla'),'enviada'))['state'],'incierta')
    async def test_what_the_agent_declined_to_send_is_reported_with_its_reason(self):
        result=await self.run_agent(Ctx('Solicitud sencilla'),'descartar',motivo='Exige autorización de trabajo.')
        self.assertEqual((result['state'],result['reason']),('descartar','Exige autorización de trabajo.'))
    async def test_without_the_debugging_port_nothing_is_opened(self):
        (self.profile/'DevToolsActivePort').unlink();ctx=Ctx()
        self.assertEqual((await self.run_agent(ctx,'enviada'))['state'],'detenida');self.assertEqual(ctx.pages,[ctx.feed])


class AgentAllowlistTests(unittest.TestCase):
    def test_only_the_members_data_starts_the_agent(self):
        permitidas.application(Request('POST','/jobs/view/100/','application',{'action':'agent','data':{'candidato':{}}},False,'application_agent'))
        permitidas.application(Request('POST','/jobs/view/100/','application',{'action':'agent_status','session':'a'*32},False,'application_agent_status'))
        for body in ({'action':'agent','data':'codigo'},{'action':'agent','data':{},'url':'https://example.com'},{'action':'agent_status'}):
            with self.assertRaises(Exception):
                permitidas.application(Request('POST','/jobs/view/100/','application',body,False,'application_'+body['action']))

import base64
from pathlib import Path
from types import SimpleNamespace
from externo.contrato import Question, key

FIXTURES=Path(__file__).parent/'fixtures'
PDF=b'%PDF-1.7\nSynthetic resume\n%%EOF\n'

def payload(url='https://jobs.example.test/apply',approved=False):
    rows=[(Question('name','Full name','text'),'Ada Ejemplo','perfil.nombre'),
          (Question('phone','Phone','text',native_type='tel'),'5550199','empleo.telefono'),
          (Question('level','English level','select',['B1','B2']),'B2','empleo.ingles')]
    return {'application_id':'synthetic-application','apply_url':url,'allowed_domains':[url.split('/')[2].split(':')[0]],
        'answers':{key(q):{'text':q.text,'kind':q.kind,'options':q.options,'answer':value,'source':source} for q,value,source in rows},
        'member':{'phone':{'answer':'5550199','source':'empleo.telefono'}},'approved':approved,
        'resume':{'name':'synthetic.pdf','base64':base64.b64encode(PDF).decode()}}

class FakeAgent:
    def __init__(self,controls,actions):self.controls,self.actions=controls,actions;self.browser=SimpleNamespace(stop=self.close)
    async def close(self):pass
    async def run(self,**kwargs):
        for name,args in self.actions:
            await getattr(self.controls,name)(*args)
            if self.controls.done.is_set():break
        return SimpleNamespace(number_of_steps=lambda:len(self.actions),cost_usd=0,usage={'input':40,'output':20},
                               structured_output=SimpleNamespace(state='enviada'))

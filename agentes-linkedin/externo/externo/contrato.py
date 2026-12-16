"""Small wire contract and source-bound answers; unknown fields are never inferred."""
import base64
import hashlib
import ipaddress
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from urllib.parse import urlsplit

# The image copies just this pure module, never the backend or any connector/profile code.
from team_backend.formularios_empleo import FormPage, Question, read_form

ATS={'boards.greenhouse.io':'greenhouse','job-boards.greenhouse.io':'greenhouse',
     'jobs.lever.co':'lever','jobs.ashbyhq.com':'ashby'}
STATES={'enviada','lista_para_enviar','preguntas','detenida','verificacion'}

class Stop(ValueError):pass


def host(url,local=False):
    try:
        u=urlsplit(url);name=(u.hostname or '').lower()
        if u.username or u.password or u.scheme not in (('http','https') if local else ('https',)):
            raise ValueError()
        if not name or name.endswith('.') or not re.fullmatch(r'[a-z0-9.-]+',name):raise ValueError()
        if not local:
            if u.port not in (None,443) or '.' not in name:raise ValueError()
            if any(name==s or name.endswith('.'+s) for s in ('linkedin.com','localhost','local','internal')):raise ValueError()
            try:ipaddress.ip_address(name)
            except ValueError:pass
            else:raise ValueError()
        return name
    except (ValueError,TypeError):raise Stop('El enlace o dominio de postulación no está permitido.') from None


def key(q):
    # Same normalization and key algorithm as respuestas_empleo.question_key, without importing providers/Django.
    import unicodedata
    text=' '.join(''.join(c for c in unicodedata.normalize('NFKD',q.text.lower()) if not unicodedata.combining(c)).split())
    return 'empleo.formulario.'+hashlib.sha256(json.dumps([text,q.kind,q.options],ensure_ascii=False).encode()).hexdigest()[:32]


@dataclass
class Result:
    state:str='detenida'
    questions:list=field(default_factory=list)
    fields:dict=field(default_factory=dict)
    confirmation:str=''
    confirmation_url:str=''
    reason:str=''
    steps:int=0
    cost:float|None=0
    usage:dict=field(default_factory=dict)
    attempted:bool=False
    review:str=''
    engine:str=''
    captcha:bool=False  # the page carries a human check: only the member sends it, in the remote view
    busy:bool=False     # another member's verification holds the one browser: nothing ran, ask again later
    seconds_left:int=0  # of a verification in course
    def payload(self):return asdict(self)


class Request:
    def __init__(self,data,local=False):
        if not isinstance(data,dict):raise Stop('Se esperaba una solicitud JSON.')
        self.apply_url=data.get('apply_url','');self.local=local
        first=host(self.apply_url,local);self.domains=data.get('allowed_domains',[])
        if not isinstance(self.domains,list) or not 1<=len(self.domains)<=5 or first not in self.domains:
            raise Stop('La lista de dominios no corresponde al enlace.')
        for domain in self.domains:
            if not isinstance(domain,str) or host('https://'+domain,local)!=domain:raise Stop('Dominio inválido.')
        if type(data.get('approved')) is not bool:raise Stop('Falta la decisión de aprobación.')
        self.approved=data['approved'];self.review=data.get('review','')
        # Assisted: the form is filled and left open on a screen of its own for the member to pass the site's human
        # check and send. Only for an approved application.
        self.assisted=data.get('assisted',False);self.screen='';self.hold=None
        if type(self.assisted) is not bool or self.assisted and not self.approved:raise Stop('Verificación asistida sin aprobación.')
        self.expires_at=None
        if data.get('expires_at'):
            try:self.expires_at=datetime.fromisoformat(data['expires_at'])
            except (ValueError,TypeError):raise Stop('Vencimiento inválido.') from None
            if self.expires_at.tzinfo is None:raise Stop('Vencimiento sin zona horaria.')
        self.application_id=data.get('application_id','')
        if not re.fullmatch(r'[a-zA-Z0-9-]{1,80}',self.application_id):raise Stop('Falta el identificador estable de postulación.')
        self.bank=data.get('answers',{})
        if not isinstance(self.bank,dict) or len(self.bank)>300:raise Stop('Banco de respuestas inválido.')
        self.basics=data.get('member',{})
        if not isinstance(self.basics,dict):raise Stop('Datos básicos inválidos.')
        resume=data.get('resume',{})
        self.filename=resume.get('name','')
        if not re.fullmatch(r'[^/\\\x00]{1,200}\.(pdf|doc|docx)',self.filename,re.I):raise Stop('Currículum inválido.')
        try:self.resume=base64.b64decode(resume['base64'],validate=True)
        except (ValueError,KeyError,TypeError):raise Stop('Currículum inválido.') from None
        if not 0<len(self.resume)<2*1024*1024:raise Stop('El currículum debe pesar menos de 2 MB.')
        self.resume_hash=hashlib.sha256(self.resume).hexdigest()

    def allows(self,url):return host(url,self.local) in self.domains

    def answer(self,q):
        row=self.bank.get(key(q),{})
        if q.kind=='file':
            # ASSUMED résumé wording; other attachments require manual review.
            if not re.search(r'resume|curr[ií]culum|\bcv\b',q.text,re.I):raise Stop('Se pide un archivo distinto del currículum.')
            return {'answer':self.filename,'source':'curriculum:'+self.resume_hash}
        if not isinstance(row,dict) or not isinstance(row.get('source'),str) or not row['source'] or row.get('answer') in (None,'preguntar'):return None
        if row.get('text')!=q.text or row.get('kind')!=q.kind or row.get('options',[])!=q.options:return None
        value=row['answer']
        if not isinstance(value,str) or len(value)>2000:return None
        if q.kind in ('select','radio') and value not in q.options:return None
        if q.kind=='checkbox' and value not in ('true','false'):return None
        if q.kind=='number' and not re.fullmatch(r'-?\d+(?:[.,]\d+)?',value):return None
        if q.native_type=='tel' or re.search(r'phone|tel[eé]fono|celular',q.text,re.I):
            if row['source']!='empleo.telefono' or value!=self.basics.get('phone',{}).get('answer'):return None
        return row


def review(request,rows):
    return hashlib.sha256(json.dumps([request.apply_url,request.domains,request.resume_hash,rows],sort_keys=True).encode()).hexdigest()

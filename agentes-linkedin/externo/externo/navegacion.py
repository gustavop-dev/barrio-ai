"""Fresh local Chromium, exact hosts, bounded forms, native fills and durable submission evidence."""
import asyncio
import os
import re
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from . import greenhouse, politica, vista
from .contrato import Result, Stop, key, read_form, review

# ASSUMED native HTML/accessibility conventions; unsupported controls stop instead of approximating an answer.
SNAPSHOT="""e => {const c=e.cloneNode(true), a=[...e.querySelectorAll('input,select,textarea')];
 [...c.querySelectorAll('input,select,textarea')].forEach((n,i)=>{const o=a[i];
 if(o.type==='radio'||o.type==='checkbox') n.toggleAttribute('checked',o.checked);
 else if(o.tagName==='SELECT') [...n.options].forEach((v,j)=>v.toggleAttribute('selected',o.options[j].selected));
 else if(o.tagName==='TEXTAREA') n.textContent=o.value; else n.setAttribute('value',o.value);});
 c.querySelectorAll('script,style').forEach(n=>n.remove());return c.outerHTML;}"""


# Hosts of the human checks (reCAPTCHA, hCaptcha, Turnstile). Reached only in an assisted run, by the member's own check.
CAPTCHA_HOSTS=('recaptcha.net','gstatic.com','hcaptcha.com','challenges.cloudflare.com')


def captcha_host(url):
    u=urlsplit(url);name=(u.hostname or '').lower()
    if u.scheme!='https':return False
    if name in ('www.google.com','google.com'):return u.path.startswith('/recaptcha/')
    return any(name==h or name.endswith('.'+h) for h in CAPTCHA_HOSTS)


def same(q,actual,expected):
    """A telephone is the same number however the page spaces it."""
    if q.native_type=='tel':return re.sub(r'[^\d+]','',actual or '')==re.sub(r'[^\d+]','',expected or '')
    return actual==expected


class Session:
    def __init__(self,request,page,ledger,workspace):
        self.request,self.page,self.ledger,self.workspace=request,page,ledger,Path(workspace)
        self.result=Result();self.rows={};self.selector='form';self.write=False;self.blocked='';self.current=None
        self.dropped=0;self.captcha=False;self.dialect=None;self.member=False;self.cdp_url='';self.generic=False;self.sealed=False;self.terminal=False;self.filled_questions={}

    async def route(self,route):
        r=route.request
        try:
            if self.request.assisted and captcha_host(r.url):await route.continue_();return  # the member's human check
            if self.dialect and self.request.assisted and self.write and not self.member and r.method=='POST' and self.dialect_upload(r.url):
                await route.continue_();return  # the approved résumé, to the employer's own upload bucket
            try:allowed=self.request.allows(r.url)
            except Stop:allowed=False  # not even an https address (OBSERVED 2026-12-16): dropped like any other host
            if not allowed and greenhouse.companion(r.url,self.request.domains):
                # The board's own other hosts: reading from them is always fine; writing, only once the member sends.
                if r.method in ('GET','HEAD','OPTIONS'):await route.continue_();return
                allowed=self.member
            if self.request.assisted and self.member and r.method not in ('GET','HEAD','OPTIONS') and allowed:
                # The member is sending (or the page saves on the way): from here it counts as an attempt, for good.
                if not self.result.attempted and not self.ledger.claim(self.request.application_id):
                    raise Stop('Ya hubo un intento para esta postulación; no se repite.')
                self.result.attempted=True
            if not allowed:
                # OBSERVED 2026-12-15 (Greenhouse, Ashby, Lever): the public form loads its scripts, styles and fonts
                # from other hosts. Those static GETs pass; anything else off-domain (analytics, frames, posts) is dropped
                # without ending the run. A top-level navigation off-domain still stops it.
                if r.is_navigation_request() and r.frame==self.page.main_frame:
                    raise Stop('La página intentó salir de los dominios autorizados.')
                # Only while the page first loads: once sealed, an off-domain GET could carry the member's answers out.
                if not self.sealed and r.method=='GET' and r.resource_type in ('script','stylesheet','font','image'):await route.continue_();return
                await route.abort();return
            # Freeze ALL requests after the initial read, including GET/image-based submits. Only a verified,
            # approved native submit opens the gate. Network-dependent wizard steps fail closed.
            if not self.write and (self.sealed or self.generic or r.method not in ('GET','HEAD','OPTIONS')):
                # OBSERVED 2026-12-15 (production, a public form with no wall): the page itself posts telemetry while it
                # loads, and that ended the run before the form was read. A request the page makes on its own is
                # dropped, so nothing leaves; only a navigation of the page (what a form's submit is) stops the run.
                if r.is_navigation_request():raise Stop('Se bloqueó un envío fuera del paso autorizado.')
                self.dropped+=1;await route.abort();return
        except Stop as exc:
            self.blocked=str(exc);await route.abort();return
        await route.continue_()

    def dialect_upload(self,url):return greenhouse.upload_host(url)

    async def guard(self):
        if self.terminal:raise Stop('La ejecución ya terminó.')
        if self.blocked:raise Stop(self.blocked)
        if not self.request.allows(self.page.url):raise Stop('La página salió del dominio permitido.')
        if len(self.page.context.pages)!=1:raise Stop('La página abrió otra ventana; requiere revisión.')
        self.captcha=politica.check(await self.page.content()) or self.captcha;self.result.captcha=self.captcha

    async def read(self):
        await self.guard()
        root=self.page.locator(self.selector)
        if await root.count()!=1:raise Stop('No se reconoce un único formulario público.')
        try:page=read_form(await self.dialect.snapshot(self) if self.dialect else await root.evaluate(SNAPSHOT))
        except Stop:raise
        except ValueError as exc:raise Stop(str(exc)) from None  # the reader's own reason, never a blind stop
        if not page.questions:raise Stop('El formulario no expone preguntas reconocibles.')
        if len({q.text for q in page.questions})!=len(page.questions):raise Stop('Hay etiquetas repetidas en el formulario.')
        # Disallow generated reader IDs: the executor must identify each native control exactly.
        for q in page.questions:
            if q.id.startswith('campo-'):raise Stop('El formulario no tiene identificadores estables.')
        return page

    async def controls(self,q):
        controls=self.page.locator(self.selector).locator('input,select,textarea')
        found=[]
        for c in await controls.all():
            if await c.get_attribute('id')==q.id or await c.get_attribute('name')==q.id:found.append(c)
        if not found or q.kind!='radio' and len(found)!=1:raise Stop('El control cambió o es ambiguo.')
        return found

    async def fill(self):
        page=await self.read();self.current=page
        missing=[q for q in page.questions if self.request.answer(q) is None]
        if missing:
            self.result.questions=[q.__dict__ for q in missing];self.result.state='preguntas';return
        for q in page.questions:
            prior=self.filled_questions.get(key(q))
            if prior and prior.id!=q.id:raise Stop('Una pregunta se repite en varios controles; requiere revisión.')
            row=self.request.answer(q);value=row['answer']
            custom=bool(self.dialect and self.dialect.custom(q));controls=[] if custom else await self.controls(q)
            if custom:await self.dialect.set(self,q,value)
            elif q.kind=='radio':
                matches=[]
                for c in controls:
                    label=await c.evaluate("e=>e.getAttribute('aria-label')||[...(e.labels||[])].map(l=>l.textContent.trim()).join(' ')")
                    if label==value:matches.append(c)
                if len(matches)!=1:raise Stop('La opción no coincide con una única etiqueta.')
                await matches[0].check()
            elif q.kind=='checkbox':await controls[0].set_checked(value=='true')
            elif q.kind=='select':await controls[0].select_option(label=value)
            elif q.kind=='file':await controls[0].set_input_files(str(self.workspace/self.request.filename))
            else:await controls[0].fill(value)
            if q.text in self.result.fields and key(q) not in self.rows:raise Stop('La etiqueta cambió de significado entre pasos.')
            self.filled_questions[key(q)]=q
            self.rows[key(q)]={'text':q.text,'kind':q.kind,'options':q.options,'answer':value,'source':row['source']}
            self.result.fields[q.text]=value
        await self.verify();self.result.steps+=1

    async def verify(self):
        page=await self.read()
        if self.current is None or [(q.id,key(q)) for q in page.questions]!=[(q.id,key(q)) for q in self.current.questions]:
            raise Stop('El formulario cambió durante el llenado.')
        for q in page.questions:
            row=self.request.answer(q)
            if not row:raise Stop('Hay respuestas sin fuente confirmada.')
            if q.kind=='file':
                if self.dialect:await self.dialect.verify_file(self)
                else:await self.verify_file((await self.controls(q))[0])
            else:
                value='true' if q.prefilled is True else 'false' if q.prefilled is False else q.prefilled
                if not same(q,value,row['answer']):raise Stop('El campo no coincide con la respuesta confirmada.')

    async def verify_file(self,control):
        # Check actual uploaded bytes, not just a model-controlled filename/size.
        files=await control.evaluate("""async e=>Promise.all([...e.files].map(async f=>({name:f.name,size:f.size,
            sha:[...new Uint8Array(await crypto.subtle.digest('SHA-256',await f.arrayBuffer()))]
                .map(n=>n.toString(16).padStart(2,'0')).join('')})))""")
        if files!=[{'name':self.request.filename,'size':len(self.request.resume),'sha':self.request.resume_hash}]:
            raise Stop('El currículum cargado no coincide con el archivo seleccionado.')

    async def verify_all(self):
        # Earlier wizard fields must remain in the form (possibly hidden); a removed field cannot be submitted.
        if self.dialect:return  # one page: verify() just read every field again
        for k,q in self.filled_questions.items():
            controls=await self.controls(q);expected=self.rows[k]['answer']
            if q.kind=='file':
                await self.verify_file(controls[0])
                continue
            if q.kind=='radio':
                chosen=[c for c in controls if await c.is_checked()]
                if len(chosen)!=1:raise Stop('Cambió una respuesta anterior.')
                actual=await chosen[0].evaluate("e=>e.getAttribute('aria-label')||[...(e.labels||[])].map(l=>l.textContent.trim()).join(' ')")
            elif q.kind=='checkbox':actual='true' if await controls[0].is_checked() else 'false'
            elif q.kind=='select':actual=await controls[0].evaluate('e=>e.selectedOptions[0]?.textContent.trim()')
            else:actual=await controls[0].input_value()
            if actual!=expected:raise Stop('Cambió una respuesta de un paso anterior.')

    async def ready(self,selector='button[type="submit"]',confirmation='Application submitted'):
        await self.verify();await self.verify_all()
        if not any(r['kind']=='file' for r in self.rows.values()):raise Stop('No se verificó la carga del currículum.')
        signature=review(self.request,self.rows);self.result.review=signature
        if self.request.review and self.request.review!=signature:
            self.result.state='lista_para_enviar';self.result.reason='El formulario cambió; necesita una nueva aprobación.';return
        button=self.page.locator(self.selector).locator(selector)
        if await button.count()!=1:raise Stop('No hay un único botón final de envío.')
        # ASSUMED explicit submit wording; a Next/Continue button never counts as final submission.
        label=(await button.inner_text() or await button.get_attribute('value') or '').strip()
        if not re.fullmatch(r'(submit|send|enviar)( application| solicitud)?',label,re.I):raise Stop('El botón no identifica un envío final.')
        if not self.request.approved:
            self.result.state='lista_para_enviar';self.result.reason='La solicitud espera tu aprobación.';return
        if self.request.expires_at and datetime.now(timezone.utc)>=self.request.expires_at:
            raise Stop('La oferta o autorización de esta ejecución venció; no se envió.')
        if self.captcha or self.dialect:
            self.result.captcha=True
            if not (self.request.assisted and self.request.hold):
                self.result.state='lista_para_enviar'
                self.result.reason='El sitio pide una verificación humana; falta que la completes y envíes tú.';return
            return await self.hold(confirmation)
        if not self.ledger.claim(self.request.application_id):raise Stop('Ya hubo un intento para esta postulación; no se repite.')
        self.result.attempted=True;self.write=True
        try:
            await button.click()
            # ASSUMED positive confirmation and disappearance of the form. A model's own claim is never evidence.
            mark=self.page.get_by_text(confirmation,exact=True)
            await mark.wait_for(state='visible',timeout=5000)
            await self.guard()
            if await mark.count()!=1 or await self.page.locator(self.selector).count():raise Stop('No se pudo confirmar el envío.')
            self.result.confirmation=await mark.inner_text();self.result.confirmation_url=self.page.url
            self.result.state='enviada'
        finally:self.write=False

    async def hold(self,confirmation):
        """The filled form stays open for the member, who passes the human check and presses the site's own button in
        the remote view. Nothing is clicked here. Sent only on the site's confirmation; a send that left without one
        is an attempt that nobody repeats."""
        hold=self.request.hold;self.write=True
        try:
            if self.dialect:await self.dialect.attach(self)
            self.member=True;self.result.state='verificacion';hold.ready.set()
            exact=isinstance(confirmation,str)
            mark=self.page.get_by_text(confirmation,exact=True) if exact else self.page.get_by_text(confirmation).first
            while hold.left()>0 and not hold.cancel.is_set():
                if self.blocked:raise Stop(self.blocked)
                if not self.page.context.pages or self.page.is_closed():raise Stop('La ventana de la verificación se cerró.')
                if await mark.count()==1 and await mark.is_visible() and (exact or not await self.page.locator(self.selector).count()):
                    self.result.confirmation=await mark.inner_text();self.result.confirmation_url=self.page.url
                    self.result.attempted=True;self.result.state='enviada';return
                await asyncio.sleep(0.5)
            raise Stop('El envío pudo haber salido; revisa el sitio del empleador. No se repetirá.' if self.result.attempted else
                       'Cancelaste la verificación; no se envió.' if hold.cancel.is_set() else
                       'Se acabó el tiempo de la verificación; no se envió.')
        finally:self.write=False;self.member=False

    async def advance(self):
        await self.verify()
        # ASSUMED safe wizard transition: only type=button (never a form submission) with exact wording.
        buttons=self.page.locator(self.selector).get_by_role('button',name=re.compile(r'^(Next|Continue|Siguiente|Continuar)$'))
        if await buttons.count()!=1 or await buttons.get_attribute('type')!='button':raise Stop('No se reconoce un avance sin envío.')
        before=await self.page.locator(self.selector).evaluate(SNAPSHOT)
        await buttons.click()
        await self.page.wait_for_function('(old)=>document.querySelector("form")?.outerHTML!==old',arg=before,timeout=3000)
        await self.fill()


@asynccontextmanager
async def browser(request,ledger,workspace):
    from playwright.async_api import async_playwright
    profile=Path(workspace)/'profile';profile.mkdir()
    async with async_playwright() as driver:
        # Assisted with a screen: a real window there, for the remote view. Otherwise headless, as always.
        shown=bool(request.assisted and request.screen)
        context=await driver.chromium.launch_persistent_context(str(profile),headless=not shown,service_workers='block',
            accept_downloads=False,no_viewport=shown,env={**os.environ,'DISPLAY':request.screen} if shown else None,
            args=['--remote-debugging-port=0','--remote-debugging-address=127.0.0.1']
                 +(['--window-position=0,0','--window-size='+vista.SIZE.replace('x',',')] if shown else []))
        try:
            page=context.pages[0] if context.pages else await context.new_page()
            session=Session(request,page,ledger,workspace)
            # A private CDP endpoint belongs only to this fresh process; it is never supplied by the caller.
            # Chromium writes the file a moment after the window opens; without it there is no endpoint and nothing runs.
            marker=profile/'DevToolsActivePort'
            for _ in range(50):
                if marker.exists() and marker.read_text().strip():break
                await asyncio.sleep(0.1)
            else:raise RuntimeError('El navegador no publicó su puerto de depuración.')
            port=marker.read_text().splitlines()[0]
            session.cdp_url='http://127.0.0.1:'+port
            await context.route('**/*',session.route)
            await context.route_web_socket('**/*',lambda ws:ws.close())
            await page.goto(request.apply_url,wait_until='domcontentloaded',timeout=30000)
            # OBSERVED 2026-12-16 (Greenhouse): the form's own scripts finish after the first paint; sealed before
            # that, its lists never open. Off-domain requests stay limited to static files meanwhile.
            with suppress(Exception):await page.wait_for_load_state('load',timeout=15000)
            await session.guard();session.sealed=True
            yield session
        finally:await context.close()

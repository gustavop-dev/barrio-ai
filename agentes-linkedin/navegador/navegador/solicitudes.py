"""Fixed Easy Apply DOM steps. No caller-supplied selectors, URLs, scripts or upload paths.

OBSERVED 2026-12-15: progress, lazy-column, footer, native fields, saved résumé radio labels,
follow checkbox and two-stage discard; this is not a dialog. OBSERVED 2026-12-18: it is a dialog now
(dialog[data-testid=dialog]), and so is the discard confirmation, whose own close has the same label. Review values and success markup
have NOT been observed: unsupported summaries/confirmations fail closed, never imply success.
"""
import re
from . import pagina

TIMEOUT=5000
# OBSERVED 2026-12-15 on the production server (1 vCPU): the job page hydrates and the form opens slower than the
# 5 s that are enough on a laptop. Opening and the confirmation after the click wait longer; a step still fits its budget.
SLOW=15000
PROGRESS='[componentkey="sduiA11y_screenStart"]'
COLUMN='[data-testid="lazy-column"]'
# Locate the smallest common container; never return the job page or similar-job cards.
ROOT="""() => {
 const shown=e=>!!(e.getClientRects().length) && getComputedStyle(e).visibility!=='hidden';
 const starts=[...document.querySelectorAll('[componentkey="sduiA11y_screenStart"]')].filter(shown);
 if(starts.length!==1) return null;
 let n=starts[0];
 while(n && !['BODY','HTML','MAIN'].includes(n.tagName)) {
   if(n.querySelector('[data-testid="lazy-column"]') && n.querySelector('footer') &&
      n.querySelector('button[aria-label="Descartar"]')) {
     if(n.querySelector('[componentkey^="job-card-component-ref"]')) return null;
     return n;
   }
   n=n.parentElement;
 }
 return null;
}"""
SNAPSHOT="""root => {
 const clone=root.cloneNode(true), src=[...root.querySelectorAll('input,select,textarea')];
 [...clone.querySelectorAll('input,select,textarea')].forEach((n,i)=>{
   const o=src[i];
   if(o.tagName==='SELECT') [...n.options].forEach((v,j)=>v.toggleAttribute('selected',o.options[j].selected));
   else if(o.type==='checkbox'||o.type==='radio') n.toggleAttribute('checked',o.checked);
   else if(o.tagName==='TEXTAREA') n.textContent=o.value;
   else n.setAttribute('value',o.value);
 });
 clone.querySelectorAll('script,style').forEach(n=>n.remove());
 return clone.outerHTML;
}"""


class Changed(Exception):pass


async def one(locator,what):
    if await locator.count()!=1:raise Changed(f'No hay exactamente un control «{what}»; se descartó la solicitud.')
    return locator


class Application:
    def __init__(self,page,path,session):
        self.page,self.tab,self.path,self.session=page,page.tab,path,session
        self.number=None;self.total=None;self.root=None;self.reviewed_html=None

    async def guard(self):
        why=await self.page.trouble()
        if why:raise pagina.Stop(why,session=pagina.lost_session(why))
        # Never accept a redirected job, external page, login or checkpoint as an application.
        from urllib.parse import urlsplit
        if urlsplit(self.tab.url).path!=self.path:raise Changed('La página dejó de ser la oferta de la solicitud.')

    async def read(self,expected=None):
        await self.guard()
        handle=await self.tab.evaluate_handle(ROOT)
        self.root=handle.as_element()
        if self.root is None:raise Changed('No se reconoce el formulario de solicitud sencilla.')
        starts=await self.root.query_selector_all(PROGRESS);columns=await self.root.query_selector_all(COLUMN)
        if len(starts)!=1 or len(columns)!=1:raise Changed('El formulario tiene secciones ambiguas.')
        progress=re.fullmatch(r'\s*(\d+)\s*/\s*(\d+)\s*páginas\s*',await starts[0].inner_text())
        if not progress or not 1<=int(progress[1])<=int(progress[2])<=20:
            raise Changed('El progreso del formulario no se reconoce.')
        number,total=map(int,progress.groups())
        if self.total is not None and total!=self.total:raise Changed('Cambió el número de páginas de la solicitud.')
        if self.number is not None and number not in (expected or (self.number,)):
            raise Changed('La página de la solicitud cambió fuera de los pasos permitidos.')
        self.total=total
        title=await columns[0].query_selector('p')
        if title is None or not (await title.inner_text()).strip():raise Changed('La página no tiene título de sección.')
        footer=await self.root.query_selector_all('footer')
        if len(footer)!=1:raise Changed('El formulario no tiene un único pie de página.')
        buttons=await footer[0].query_selector_all('button')
        names=[' '.join((await b.inner_text()).split()) for b in buttons]
        expected=['Enviar solicitud'] if number==total else ['Revisar'] if number==total-1 else ['Siguiente']
        # OBSERVED 2026-12-15: the review page's footer holds only «Enviar solicitud» (going back is «Editar …» above).
        if 1<number<total:expected=['Volver',*expected]
        if names!=expected:raise Changed('Los botones del formulario no corresponden al paso esperado.')
        if number==total:
            # OBSERVED 2026-12-15: on the review page «Revisa tu solicitud» is a heading, not the column's first paragraph.
            marks=[e for e in await self.root.query_selector_all('h1,h2,h3,h4,p') if (await e.inner_text()).strip()=='Revisa tu solicitud']
            if len(marks)!=1:raise Changed('No se reconoce la revisión de la solicitud.')
        self.number=number
        errors=[]
        # ASSUMED accessibility convention, not yet observed on a real employer's validation page.
        for item in await self.root.query_selector_all('[role="alert"], [aria-invalid="true"]'):
            if await item.is_visible():
                text=(await item.inner_text()).strip()
                if text:errors.append(text)
                elif await item.get_attribute('aria-invalid')=='true':errors.append('Revisa el campo marcado como inválido.')
        return {'session':self.session,'html':await self.root.evaluate(SNAPSHOT),'errors':errors}

    async def button(self,text,footer=True):
        # The form root was checked first; require one button in it, including all duplicates.
        matches=await self.root.query_selector_all('footer button' if footer else 'button')
        matches=[b for b in matches if ' '.join((await b.inner_text()).split())==text]
        if len(matches)!=1:raise Changed(f'No hay exactamente un botón «{text}».')
        return matches[0]

    async def open(self):
        await self.tab.goto(pagina.ORIGIN+self.path,wait_until='domcontentloaded',timeout=30000)
        await self.guard()
        # OBSERVED: similar-job cards carry the same text; exclude only those cards.
        candidates=self.tab.locator('button').filter(has_text=re.compile(r'^\s*Solicitud sencilla\s*$'))
        try:await candidates.first.wait_for(state='visible',timeout=SLOW)  # the button arrives after the page hydrates
        except Exception:pass  # counted below: none, or only those of similar-job cards, is a changed page
        found=[]
        for candidate in await candidates.all():
            if await candidate.is_visible() and not await candidate.evaluate('(e)=>!!e.closest(\'[componentkey^="job-card-component-ref"]\')'):
                found.append(candidate)
        if len(found)!=1:raise Changed('No hay exactamente un botón «Solicitud sencilla» de esta oferta.')
        # OBSERVED 2026-12-15 (production): right after the load the button is still being redrawn and a 5 s click gave
        # up before pressing; a moment later the same click passes.
        await found[0].click(timeout=SLOW)
        await self.tab.locator(PROGRESS).wait_for(state='visible',timeout=SLOW)
        result=await self.read()
        if self.number!=1:raise Changed('La solicitud no empezó en la primera página; puede haber un borrador.')
        return result

    async def fill(self,values):
        await self.read()
        controls=await self.root.query_selector_all('input,select,textarea')
        # Validate every target before any field changes. Radio group names are reader-returned control identifiers.
        targets=[]
        for key,value in values.items():
            matches=[c for c in controls if await c.get_attribute('id')==key or
                     await c.get_attribute('type')=='radio' and (await c.get_attribute('name')==key or
                     await c.evaluate("e=>e.closest('fieldset,[role=radiogroup]')?.id")==key)]
            if not matches:raise Changed('El identificador no pertenece a la página actual de la solicitud.')
            types=[await c.get_attribute('type') for c in matches]
            if all(t=='radio' for t in types):
                # OBSERVED résumé label; generic radios use their associated visible label.
                selected=[]
                for c in matches:
                    label=await c.evaluate("e=>e.getAttribute('aria-label') || [...(e.labels||[])].map(l=>l.textContent.trim()).join(' ').trim() || ((e.type==='radio'||e.type==='checkbox') && (w=>w && (w.innerText.trim().replace(/[ \\n\\t]+/g,' ') || w.getAttribute('aria-label')))(e.closest('[role=radio],[role=checkbox],[aria-label]'))) || ''")
                    if label==value:selected.append(c)
                if len(selected)!=1:raise Changed('La opción de radio no coincide con una única etiqueta.')
                targets.append((selected[0],'radio',True));continue
            if len(matches)!=1:raise Changed('Hay controles repetidos en la solicitud.')
            c=matches[0];kind=types[0];tag=await c.evaluate('e=>e.tagName.toLowerCase()')
            if kind=='checkbox':
                if type(value) is not bool:raise Changed('La casilla requiere un booleano.')
                label=await c.evaluate("e=>e.getAttribute('aria-label') || [...(e.labels||[])].map(l=>l.textContent.trim()).join(' ').trim() || ((e.type==='radio'||e.type==='checkbox') && (w=>w && (w.innerText.trim().replace(/[ \\n\\t]+/g,' ') || w.getAttribute('aria-label')))(e.closest('[role=radio],[role=checkbox],[aria-label]'))) || ''")
                if value and re.search(r'\b(sigue|seguir|siguiendo|follow)\b',label,re.I):
                    raise Changed('No se permite seguir a la empresa al postular.')
            elif tag=='select':
                opts=[o for o in await c.query_selector_all('option') if (await o.inner_text()).strip()==value and not await o.is_disabled()]
                if len(opts)!=1:raise Changed('La opción no coincide con un único texto de la lista.')
                kind='select'
            elif tag=='textarea' or tag=='input' and kind in (None,'text','tel','email','number','url'):
                if not isinstance(value,str):raise Changed('El campo requiere texto.')
                kind='text'
            else:raise Changed('Tipo de control no permitido; cargar archivos queda fuera de esta fase.')
            targets.append((c,kind,value))
        for c,kind,value in targets:
            await self.guard()
            if kind in ('radio','checkbox'):
                # OBSERVED 2026-12-15: the native input is hidden; the visible control is its role=radio/checkbox wrapper.
                if await c.is_checked()!=value:
                    if await c.is_visible():await c.set_checked(value,timeout=TIMEOUT)
                    else:
                        wrapper=(await c.evaluate_handle("e=>e.closest('[role=radio],[role=checkbox]')")).as_element()
                        if wrapper is None:
                            # OBSERVED 2026-12-19 (production, review page): the «follow the company» input read a moment
                            # before had no wrapper, while the page shows it inside a role=checkbox (the column redraws
                            # and the node read is no longer the one on the page). Look for the live one: by its id, or,
                            # for a checkbox, the only one of the form.
                            cid=await c.get_attribute('id')
                            for _ in range(10):
                                live=(await self.tab.evaluate_handle(ROOT)).as_element()
                                wrapper=(await self.tab.evaluate_handle("""([root,id,kind])=>{
                                    const box=e=>e&&e.isConnected&&e.type===kind?e.closest('[role='+kind+']'):null;
                                    const all=root?[...root.querySelectorAll('input[type='+kind+']')]:[];
                                    return box(document.getElementById(id)) || (kind==='checkbox'&&all.length===1?box(all[0]):null)}""",
                                    [live,cid,kind])).as_element()
                                if wrapper is not None:break
                                await self.tab.wait_for_timeout(300)
                            if wrapper is None:
                                # OBSERVED 2026-12-19 (production): the node is on the page and still has no role=checkbox
                                # above it, while another browser gets one for the same form: LinkedIn serves more than one
                                # markup. Take what stands for the control (a switch, anything that says aria-checked, its
                                # label) or the input itself, click it, and read the state where the page keeps it.
                                STATE="""e=>{const w=e.closest('[role=checkbox],[role=switch],[role=radio],[aria-checked]');
                                    return w&&w.getAttribute('aria-checked')!==null?w.getAttribute('aria-checked')==='true':e.checked}"""
                                if await c.evaluate(STATE)!=value:
                                    await c.evaluate("e=>(e.closest('[role=checkbox],[role=switch],[role=radio],[aria-checked],label')||e).click()")
                                    for _ in range(10):
                                        await self.tab.wait_for_timeout(300)
                                        if await c.evaluate('e=>e.isConnected') and await c.evaluate(STATE)==value:break
                                    else:
                                        shape=await c.evaluate("""e=>{let p=e.parentElement,out=[];for(let i=0;i<6&&p;i++){
                                            out.push(p.tagName+(p.getAttribute('role')?'[role='+p.getAttribute('role')+']':'')+
                                            (p.getAttribute('aria-checked')!==null?'[aria-checked]':''));p=p.parentElement}return out.join('<')}""")
                                        raise Changed(f'El control no quedó en el estado pedido ({shape}).')
                                continue
                        # OBSERVED 2026-12-15: an employer's radio group re-renders on click and the old node is gone, so
                        # the state is read again by id from the live page.
                        # Ids may change with it, so a radio is found again by its group name and visible text, a
                        # checkbox by its accessible name.
                        name=await c.get_attribute('name');text=await wrapper.evaluate("w=>w.innerText.trim()||w.getAttribute('aria-label')||''")
                        await wrapper.click(timeout=TIMEOUT)
                        await self.tab.wait_for_function("""([name,kind,text,v])=>[...document.querySelectorAll('[role='+kind+']')].some(w=>{
                            const i=w.querySelector('input[type='+kind+']');
                            return i && (!name||i.name===name) && (w.innerText.trim()||w.getAttribute('aria-label')||'')===text && i.checked===v})""",
                            arg=[name,kind,text,value],timeout=TIMEOUT)
                        continue
                if await c.is_checked()!=value:raise Changed('El control no quedó en el estado pedido.')
            elif kind=='select':await c.select_option(label=value,timeout=TIMEOUT)
            else:
                await c.fill(value,timeout=TIMEOUT)  # replaces the old telephone, never appends
                if await c.get_attribute('aria-autocomplete')=='list':
                    # ASSUMED accessible typeahead; ambiguity or an unrecognized list stops instead of free typing.
                    await self.tab.wait_for_function("""root=>[...root.querySelectorAll('[role="option"]')].some(
                        e=>e.getClientRects().length)""",arg=self.root,timeout=TIMEOUT)
                    options=[]
                    for option in await self.root.query_selector_all('[role="option"]'):
                        label=await option.get_attribute('aria-label') or ' '.join((await option.inner_text()).split())
                        if await option.is_visible() and label==value:options.append(option)
                    # OBSERVED 2026-12-18: the list repeats the very same place (three rows with one text); rows are
                    # taken by their whole text, so any of them is the place asked for. None is still a stop.
                    if not options:raise Changed('La lista de ubicaciones no trae la ubicación pedida.')
                    await options[0].click(timeout=TIMEOUT)
            await self.tab.wait_for_timeout(150)
        result=await self.read()
        if self.number==self.total:self.reviewed_html=result['html']
        return result

    async def advance(self):
        await self.read();before=self.number
        if before==self.total:raise Changed('La revisión solo admite envío o descarte.')
        button=await self.button('Revisar' if before==self.total-1 else 'Siguiente')
        await button.click(timeout=TIMEOUT)
        await self.tab.wait_for_function("""n=>{
            const p=document.querySelector('[componentkey="sduiA11y_screenStart"]');
            const errors=[...document.querySelectorAll('[role="alert"],[aria-invalid="true"]')].some(
                e=>e.getClientRects().length && (e.getAttribute('aria-invalid')==='true'||e.textContent.trim()));
            return p && parseInt(p.textContent)!==n || errors;
        }""",arg=before,timeout=TIMEOUT)
        result=await self.read(expected=(before,before+1))
        if self.number!=before+1 and not (self.number==before and result['errors']):
            raise Changed('La solicitud no avanzó exactamente una página.')
        return result

    async def ready(self):
        result=await self.read()
        if self.number!=self.total or result['errors']:raise Changed('La solicitud no está lista para enviar.')
        if not self.reviewed_html or result['html']!=self.reviewed_html:
            raise Changed('La revisión cambió desde la última lectura; no se envió la solicitud.')
        follow=[]
        for c in await self.root.query_selector_all('input[type="checkbox"]'):
            label=await c.evaluate("e=>e.getAttribute('aria-label') || [...(e.labels||[])].map(l=>l.textContent.trim()).join(' ').trim() || ((e.type==='radio'||e.type==='checkbox') && (w=>w && (w.innerText.trim().replace(/[ \\n\\t]+/g,' ') || w.getAttribute('aria-label')))(e.closest('[role=radio],[role=checkbox],[aria-label]'))) || ''")
            # OBSERVED 2026-12-19: one of the markups LinkedIn serves has no role=checkbox above the input and an empty
            # <label>; the sentence is the text next to it.
            near=await c.evaluate("""e=>{let p=e.parentElement;for(let i=0;i<5&&p;i++){const t=(p.innerText||'').trim().replace(/\\s+/g,' ');
                if(t)return t.length<=200?t:'';p=p.parentElement}return ''}""")
            if re.search(r'\b(sigue|seguir|siguiendo|follow)\b',f'{label} {near}',re.I):follow.append(c)
        if len(follow)!=1:raise Changed(f'Debe haber una única casilla de seguir a la empresa (hay {len(follow)}).')
        if await follow[0].is_checked() or await follow[0].evaluate("e=>!!e.closest('[aria-checked=true]')"):
            raise Changed('Debe estar desmarcada la única casilla de seguir a la empresa.')
        if await self.tab.get_by_text('Solicitud enviada',exact=True).count():
            raise Changed('La página ya mostraba una confirmación; requiere revisión manual.')
        return await self.button('Enviar solicitud')

    async def submit(self,button):
        await button.click(timeout=TIMEOUT)
        # ASSUMED positive wording, NOT a claim about real markup. Absence is uncertain, never success.
        confirmation=self.tab.get_by_text('Solicitud enviada',exact=True)
        await confirmation.first.wait_for(state='visible',timeout=SLOW)
        await self.guard()
        await one(confirmation,'confirmación de envío')
        if await confirmation.evaluate('(e)=>!!e.closest(\'[componentkey^="job-card-component-ref"]\')'):
            raise Changed('La confirmación pertenece a otra tarjeta de oferta.')
        if await self.tab.locator(PROGRESS).count():raise Changed('El formulario sigue abierto tras el envío.')
        return {'session':self.session,'confirmation':await confirmation.inner_text()}

    async def discard(self):
        # Also attempted on unexpected pages. Never click Guardar, even when discard fails.
        close=self.tab.locator('button[aria-label="Descartar"]')
        # The form never opened (the click on «Solicitud sencilla» did not go through): there is no draft to discard,
        # and that is not a reason to stop the account.
        if not await self.tab.locator(PROGRESS).count() and not await close.count():
            return {'session':self.session,'discarded':True}
        # OBSERVED 2026-12-18: the form is now a dialog, and the confirmation is a second dialog with a close button of
        # the same label; other things on the page can carry it too. The form's own close is the one inside the form's
        # container, and only what is shown counts. The counts go in the reason, for whoever reads the log.
        confirm=self.tab.locator('button:visible:not([aria-label])').filter(has_text=re.compile(r'^\s*Descartar\s*$'))
        if not await confirm.count():  # the confirmation is not already open (a first try that stopped half way)
            root=(await self.tab.evaluate_handle(ROOT)).as_element()
            found=await (root.query_selector_all('button[aria-label="Descartar"]') if root else close.element_handles())
            shown=[b for b in found if await b.is_visible()]
            if len(shown)!=1:
                raise Changed(f'No hay exactamente un control «Descartar» del formulario ({len(shown)} de {await close.count()}); se descartó la solicitud.')
            await shown[0].click(timeout=TIMEOUT)
        # OBSERVED 2026-12-18 (production): the job page's own «Guardar» (aria-label «Guardar empleo») shows the same
        # text behind the confirmation; the confirmation's two buttons carry no aria-label.
        save=self.tab.locator('button:visible:not([aria-label])').filter(has_text=re.compile(r'^\s*Guardar\s*$'))
        await save.first.wait_for(state='visible',timeout=TIMEOUT)
        if await save.count()!=1 or await confirm.count()!=1:
            raise Changed(f'La confirmación del descarte no se reconoce ({await confirm.count()} «Descartar», {await save.count()} «Guardar»); se descartó la solicitud.')
        await confirm.click(timeout=TIMEOUT)
        await save.first.wait_for(state='hidden',timeout=TIMEOUT)
        if await self.tab.locator(PROGRESS).count():raise Changed('No se pudo comprobar el descarte de la solicitud.')
        await self.guard()
        return {'session':self.session,'discarded':True}

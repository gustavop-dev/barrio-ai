"""The real Greenhouse job board (job-boards.greenhouse.io), OBSERVED 2026-12-15/16 on one public form (read-only).

What is not native HTML there, and what this module does about it:
- Lists are react-select: an <input role="combobox" class="select__input" id="question_…"> inside `.select-shell`, its
  options in `#react-select-<id>-listbox [role=option]` only while the menu is open, the chosen one in
  `.select__single-value` (or `.select__multi-value__label`). Each list is opened once to read its options and closed.
- Beside each required list there is a helper <input required aria-hidden="true"> without id or label: ignored.
- The telephone is intl-tel-input: its country search box (inside `.iti__dropdown-content`) is ignored; a number
  written with its international prefix picks the country by itself.
- The résumé is `.file-upload[role=group]` named by aria-labelledby («Resume/CV*»); its <input type=file> is labelled
  «Attach». Choosing a file UPLOADS it at once (POST to Greenhouse's own bucket, grnhse-…​.s3.amazonaws.com) and
  replaces the input with the file's name. So the file is attached only in the assisted run of an approved
  application, never while preparing one.
- Lists with LIMIT options or more (nationalities, countries; schools and disciplines come in pages of 100) are
  asked as text and chosen by typing the exact option; optional ones are left empty.
- The board is several hosts of Greenhouse's own (COMPANIONS): its texts, its lists and the upload's signature.
- Every form carries reCAPTCHA Enterprise: the member always sends it (assisted run).
The confirmation after a send is still ASSUMED (nothing was ever sent while observing)."""
import json
import re
from urllib.parse import urlsplit

from .contrato import Stop

LIMIT=100
# ASSUMED wording of the page after a send; without it a send that left is an attempt nobody repeats.
CONFIRMATION=re.compile(r'thank you for applying|application (?:has been |was )?(?:submitted|received)',re.I)
UPLOADS=re.compile(r'grnhse-[a-z0-9-]+\.s3(?:[.-][a-z0-9-]+)*\.amazonaws\.com')
ID=re.compile(r'[A-Za-z0-9_\[\]-]{1,80}')

MARK='.select__input[role="combobox"], .file-upload'
LISTS="""f=>[...f.querySelectorAll('input.select__input[role="combobox"]')].filter(e=>!e.closest('.iti__dropdown-content')).map(e=>e.id)"""
OPTIONS="""id=>{const l=document.getElementById('react-select-'+id+'-listbox');
 return l?[...l.querySelectorAll('[role=option]')].map(o=>o.innerText.replace(/\\s+/g,' ').trim()):null}"""
# The live form as the native HTML the shared reader understands. `lists` are the options read from each open menu.
SNAPSHOT="""(form,[lists,limit])=>{
 const esc=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
 const text=e=>e?e.innerText.replace(/\\s+/g,' ').trim():'';
 const named=e=>text(form.querySelector('label[for="'+CSS.escape(e.id)+'"]'))||(e.getAttribute('aria-label')||'').trim();
 const out=[],seen=new Set();
 for(const e of form.querySelectorAll('input,select,textarea,.file-upload')){
  if(e.classList.contains('file-upload')){
   const by=e.getAttribute('aria-labelledby')||'',id=by.replace(/^upload-label-/,'');
   if(!id||seen.has(id))continue;seen.add(id);
   out.push('<label for="'+esc(id)+'">'+esc(text(document.getElementById(by)))+'</label><input type="file" id="'+esc(id)+'">');continue}
  if(e.closest('.file-upload')||e.closest('.iti__dropdown-content')||e.type==='hidden')continue;
  if(e.tagName==='INPUT'&&!e.id&&e.getAttribute('aria-hidden')==='true')continue;
  if(!e.id||seen.has(e.id)){out.push('<input type="text">');continue}  // unnamed: the reader refuses it
  seen.add(e.id);const id=esc(e.id),label='<label for="'+id+'">'+esc(named(e))+'</label>';
  if(e.matches('input.select__input[role="combobox"]')){
   const shell=e.closest('.select-shell')||e.parentElement;
   const chosen=text(shell.querySelector('.select__single-value'))||text(shell.querySelector('.select__multi-value__label'));
   const list=lists[e.id]||[];
   if(list.length&&list.length<limit)
    out.push(label+'<select id="'+id+'">'+list.map((o,i)=>'<option value="'+(i+1)+'"'+(o===chosen?' selected':'')+'>'+esc(o)+'</option>').join('')+'</select>');
   else if(e.getAttribute('aria-required')==='true')out.push(label+'<input type="text" id="'+id+'" value="'+esc(chosen)+'">');
   continue}
  if(e.tagName==='TEXTAREA'){out.push(label+'<textarea id="'+id+'">'+esc(e.value)+'</textarea>');continue}
  if(e.tagName==='SELECT'||e.type==='radio'){out.push('<input type="image">');continue}  // not seen there: refused
  if(e.type==='checkbox'){
   const set=e.closest('fieldset'),group=set?text(set.querySelector('legend')):'';
   out.push('<label for="'+id+'">'+esc((group?group+' — ':'')+named(e))+'</label><input type="checkbox" id="'+id+'"'+(e.checked?' checked':'')+'>');continue}
  out.push(label+'<input type="'+esc(e.type||'text')+'" id="'+id+'" value="'+esc(e.value)+'">')}
 return '<form>'+out.join('')+'</form>'}"""
ATTACHED="""f=>{const g=f.querySelector('.file-upload');const n=g&&g.querySelector('.file-upload__filename');
 return n?n.innerText.replace(/\\s+/g,' ').trim():''}"""


# OBSERVED 2026-12-16 with the gate on: the board is not one host. Its texts come from the CDN (without them a
# question reads «eeoc.questions.hispanic_ethnicity.label»), and the lists of schools and the fields that sign the
# résumé's upload from boards.greenhouse.io. All of them are Greenhouse's, the party that receives the application.
BOARDS=('job-boards.greenhouse.io','boards.greenhouse.io')
COMPANIONS=('job-boards.cdn.greenhouse.io','boards.greenhouse.io','job-boards.greenhouse.io')


def companion(url,domains):
    """Whether `url` is one of the board's own hosts, for an application whose link is a Greenhouse board."""
    u=urlsplit(url)
    return u.scheme=='https' and u.port in (None,443) and (u.hostname or '').lower() in COMPANIONS and any(d in BOARDS for d in domains)


def upload_host(url):
    """Greenhouse's own bucket for the résumé, and nothing else at Amazon."""
    u=urlsplit(url)
    return u.scheme=='https' and bool(UPLOADS.fullmatch((u.hostname or '').lower()))


class Greenhouse:
    confirmation=CONFIRMATION

    def __init__(self):self.lists={};self.uploaded=None

    @staticmethod
    async def matches(session):
        return await session.page.locator(session.selector).locator(MARK).count()>0

    def box(self,session,identifier):
        if not ID.fullmatch(identifier):raise Stop('El formulario tiene un identificador inesperado.')
        return session.page.locator(session.selector).locator(f'input.select__input[id="{identifier}"]')

    async def options(self,session,identifier,typed=None):
        """Open one list (typing first, for a long one), read what it offers and leave it open."""
        box=self.box(session,identifier)
        if await box.count()!=1:raise Stop('El control cambió o es ambiguo.')
        await box.click()
        if typed is not None:await box.fill(typed)
        try:await session.page.wait_for_function(OPTIONS,arg=identifier,timeout=4000)
        except Exception:return []
        return await session.page.evaluate(OPTIONS,identifier) or []

    async def prepare(self,session):
        form=session.page.locator(session.selector);identifiers=await form.evaluate(LISTS)
        # OBSERVED 2026-12-16: for a few seconds after the page loads its lists do not open yet (the first six read
        # empty). Wait for the first one to answer, and read again any that came back empty.
        for _ in range(10):
            if not identifiers or await self.options(session,identifiers[0]):break
            await session.page.keyboard.press('Escape');await session.page.wait_for_timeout(1000)
        await session.page.keyboard.press('Escape')
        for attempt in range(2):
            for identifier in identifiers:
                if self.lists.get(identifier):continue
                self.lists[identifier]=await self.options(session,identifier)
                await session.page.keyboard.press('Escape')

    async def snapshot(self,session):
        return await session.page.locator(session.selector).evaluate(SNAPSHOT,[self.lists,LIMIT])

    def custom(self,q):return q.kind=='file' or q.id in self.lists

    async def set(self,session,q,value):
        """A list: the exact confirmed option, by a click as a person would. The file waits for the member's turn."""
        if q.kind=='file' or q.prefilled==value:return
        found=await self.options(session,q.id,value if q.kind=='text' else None)
        if found.count(value)!=1:
            await session.page.keyboard.press('Escape')
            raise Stop('La respuesta confirmada no está entre las opciones del formulario.')
        listbox=session.page.locator(f'[id="react-select-{q.id}-listbox"]')
        await listbox.get_by_role('option',name=value,exact=True).click()

    async def attach(self,session):
        """Only once the member is about to verify and send: the file goes to the employer here."""
        form=session.page.locator(session.selector);control=form.locator('.file-upload input[type="file"]')
        if await control.count()!=1:raise Stop('No hay un único campo para el currículum.')
        await control.set_input_files(str(session.workspace/session.request.filename))
        try:await session.page.wait_for_function(ATTACHED,arg=await form.element_handle(),timeout=20000)
        except Exception:raise Stop('El sitio no recibió el currículum; no se envió.') from None
        await self.verify_file(session);self.uploaded=session.request.filename

    async def verify_file(self,session):
        if self.uploaded is None and not await session.page.locator(session.selector).evaluate(ATTACHED):return
        shown=await session.page.locator(session.selector).evaluate(ATTACHED)
        if session.request.filename not in shown:raise Stop('El currículum cargado no coincide con el archivo seleccionado.')

    def describe(self):return json.dumps({k:len(v) for k,v in self.lists.items()})

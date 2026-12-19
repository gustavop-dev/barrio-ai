"""Pure structural reader for saved Easy Apply HTML. No browser, CSS selectors or inferred answers."""
import re
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser

KINDS=('text','number','select','radio','checkbox','file')
GROUP=' ▸ '  # «question ▸ option»: the text of one checkbox of a multiple-choice group
VOID={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}

@dataclass
class Question:
    id:str
    text:str
    kind:str
    options:list[str]=field(default_factory=list)
    required:bool=False
    prefilled:object=None
    native_type:str=''

@dataclass
class FormPage:
    questions:list[Question]
    title:str=''
    page:int|None=None
    total:int|None=None
    buttons:list[str]=field(default_factory=list)
    screenshot:str=''

    def payload(self):return asdict(self)

    @classmethod
    def from_payload(cls,data):
        if not isinstance(data,dict):raise ValueError('Página de formulario inválida.')
        rows=data.get('questions')
        if not isinstance(rows,list) or len(rows)>60:raise ValueError('Formulario demasiado grande o inválido.')
        questions=[];seen=set()
        for q in rows:
            if not isinstance(q,dict) or q.get('kind') not in KINDS:raise ValueError('Tipo de pregunta no reconocido.')
            if not isinstance(q.get('id'),str) or not q['id'] or q['id'] in seen or len(q['id'])>200:raise ValueError('Identificador de pregunta inválido.')
            if not isinstance(q.get('text'),str) or not q['text'].strip() or len(q['text'])>1000:raise ValueError('Pregunta sin etiqueta o demasiado larga.')
            if type(q.get('required',False)) is not bool:raise ValueError('Obligatoriedad inválida.')
            options=q.get('options',[])
            if not isinstance(options,list) or len(options)>300 or any(not isinstance(x,str) or len(x)>500 for x in options):
                raise ValueError('Opciones inválidas.')
            if q['kind'] in ('select','radio') and not options:raise ValueError('Pregunta sin opciones.')
            seen.add(q['id']);questions.append(Question(q['id'],q['text'],q['kind'],options,bool(q.get('required')),q.get('prefilled'),str(q.get('native_type',''))[:20]))
        return cls(questions,str(data.get('title',''))[:300],data.get('page'),data.get('total'),
                   [str(x)[:100] for x in data.get('buttons',[])][:30],str(data.get('screenshot',''))[:500])


class Node:
    def __init__(self,tag='',attrs=(),parent=None):
        self.tag=tag;self.attrs=dict(attrs);self.parent=parent;self.children=[]
    def walk(self):
        yield self
        for child in self.children:
            if isinstance(child,Node):yield from child.walk()
    def text(self):
        return ' '.join(' '.join(c.text() if isinstance(c,Node) else c for c in self.children).split())
    def ancestor(self,predicate):
        p=self.parent
        while p:
            if predicate(p):return p
            p=p.parent

class Tree(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.root=Node();self.current=self.root
    def handle_starttag(self,tag,attrs):
        node=Node(tag,attrs,self.current);self.current.children.append(node)
        if tag not in VOID:self.current=node
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in VOID:self.handle_endtag(tag)
    def handle_endtag(self,tag):
        p=self.current
        while p.parent:
            if p.tag==tag:self.current=p.parent;return
            p=p.parent
    def handle_data(self,data):self.current.children.append(data)


def read_form(html,screenshot=''):
    """Read labels/ARIA, radio groups and native controls; unknown or unlabeled controls stop preparation.

    screenshot is an optional reference supplied by the caller, never a network fetch. A prefilled value is only
    observed data. It is not a member fact and cannot establish provenance for an answer.
    """
    if not isinstance(html,str) or len(html)>1_000_000:raise ValueError('HTML de formulario inválido o demasiado grande.')
    tree=Tree();tree.feed(html)
    dialogs=[n for n in tree.root.walk() if n.attrs.get('role')=='dialog' or n.tag=='dialog']
    if len(dialogs)>1:raise ValueError('Hay más de un diálogo; guarda solo el de la solicitud.')
    root=dialogs[0] if dialogs else tree.root;nodes=list(root.walk())
    by_id={n.attrs['id']:n for n in nodes if n.attrs.get('id')}
    def alone(n):
        """The text of the nearest block that holds this control and no other: an option's visible name."""
        node=n.parent
        while node is not None and node is not root:
            if (node.tag=='fieldset' or node.attrs.get('role') in ('radiogroup','group') or node.attrs.get('data-testid')=='lazy-column'
                    or node.attrs.get('componentkey','').startswith('easyApplyFieldFocus')):return ''
            if sum(1 for c in node.walk() if c.tag in ('input','select','textarea'))>1:return ''
            if node.text():return node.text() if len(node.text())<=200 else ''
            node=node.parent
        return ''
    def label(n):
        ids=n.attrs.get('aria-labelledby','').split()
        if ids:return ' '.join(by_id[i].text() for i in ids if i in by_id)
        choice=n.attrs.get('type') in ('radio','checkbox');own=n.attrs.get('aria-label','').strip()
        # OBSERVED 2026-12-19, the markup the server's browser receives: no role=radio/checkbox wrapper; each radio's
        # aria-label repeats the QUESTION, its <label> is empty and the option («Yes», «No») is the text beside it.
        if choice and own and alone(n) and any(c is not n and c.tag=='input' and c.attrs.get('type')==n.attrs['type'] and
                c.attrs.get('name')==n.attrs.get('name') and c.attrs.get('aria-label','').strip()==own for c in nodes):return alone(n)
        if own:return own
        attached=[x.text() for x in nodes if x.tag=='label' and x.attrs.get('for') and x.attrs['for']==n.attrs.get('id')]
        if ' '.join(attached).strip():return ' '.join(attached)
        parent=n.ancestor(lambda p:p.tag=='label')
        if parent:return parent.text()
        # Observed 2026-12-15: saved-résumé radios and the follow-company checkbox are unnamed inputs; the name is the
        # aria-label of their wrapper.
        # In an employer's yes/no question that aria-label repeats the QUESTION and the option is the wrapper's own text
        # («Yes», «No»): the visible text wins, the aria-label names only wrappers without text (a résumé's file name).
        named=n.ancestor(lambda p:p.attrs.get('role') in ('radio','checkbox') or p.attrs.get('aria-label')) if n.attrs.get('type') in ('radio','checkbox') else None
        if named:return named.text() or named.attrs.get('aria-label','').strip()
        # Same markup: a checkbox of a «select all that apply» group is named by the paragraph beside it.
        if choice and alone(n):return alone(n)
        # Observed 2026-12-15: the city typeahead has no <label>; its question is the first paragraph of its field box.
        box=n.ancestor(lambda p:p.attrs.get('componentkey','').startswith('easyApplyFieldFocus'))
        named=next((c.text() for c in box.walk() if c.tag in ('p','legend','label') and c.text()),'') if box else ''
        return named or n.attrs.get('placeholder','').strip()
    def required(n,text):return 'required' in n.attrs or n.attrs.get('aria-required')=='true' or '*' in text
    # Observed 2026-12-15: pages 1 and 2 carry no heading; the section title is the first paragraph of the lazy column.
    column=next((n for n in nodes if n.attrs.get('data-testid')=='lazy-column'),None)
    section=next((c.text() for c in column.walk() if c.tag=='p' and c.text()),'') if column else ''
    controls=[n for n in nodes if n.tag in ('input','select','textarea') and 'disabled' not in n.attrs and
              'hidden' not in n.attrs and not n.ancestor(lambda p:'hidden' in p.attrs or p.attrs.get('aria-hidden')=='true')]
    questions=[];groups=set()
    for index,n in enumerate(controls):
        kind=n.attrs.get('type','text').lower() if n.tag=='input' else n.tag
        if kind in ('hidden','submit','button','reset'):continue
        kind={'tel':'text','email':'text','url':'text','textarea':'text'}.get(kind,kind)
        if kind not in KINDS:raise ValueError(f'Control no reconocido: {kind}.')
        text=label(n);qid=n.attrs.get('id') or n.attrs.get('name') or f'campo-{index+1}';options=[]
        prefilled=n.text() if n.tag=='textarea' else n.attrs.get('value','')
        if kind=='radio':
            group=n.ancestor(lambda p:p.tag=='fieldset' or p.attrs.get('role')=='radiogroup')
            group_id=n.attrs.get('name') or (group.attrs.get('id') if group else '') or qid
            if group_id in groups:continue
            groups.add(group_id)
            siblings=[c for c in controls if c.attrs.get('type')=='radio' and
                      ((n.attrs.get('name') and c.attrs.get('name')==n.attrs['name']) or
                       (not n.attrs.get('name') and group is not None and c.ancestor(lambda p:p is group) is group))] or [n]
            legend=next((c.text() for c in group.walk() if c.tag=='legend'),'') if group else ''
            text=(label(group) or legend) if group else text
            # Observed 2026-12-15: the saved résumés are an unnamed radiogroup under the page's section title («Resume*»).
            # An employer's option wrapper repeats the question in its aria-label: a better name than the section's.
            asked=n.ancestor(lambda p:p.attrs.get('role')=='radio' and p.attrs.get('aria-label') and p.text())
            text=text or (asked.attrs['aria-label'].strip() if asked else '') or section
            if not text:raise ValueError('Grupo de opciones sin etiqueta.')
            options=[label(c) for c in siblings]
            prefilled=next((label(c) for c in siblings if 'checked' in c.attrs),None)
            qid=group_id
        elif kind=='select':
            opts=[c for c in n.walk() if c.tag=='option' and 'disabled' not in c.attrs and c.attrs.get('value',c.text())!='']
            options=[c.text() for c in opts]
            prefilled=next((c.text() for c in opts if 'selected' in c.attrs),None)
        elif kind=='checkbox':
            prefilled='checked' in n.attrs
            # A «select all that apply» group: every box carries the question it belongs to, so two groups offering the
            # same option stay distinct and whoever answers knows what is being asked.
            group=n.ancestor(lambda p:p.tag=='fieldset' or p.attrs.get('role')=='group')
            box=group.ancestor(lambda p:p.attrs.get('componentkey','').startswith('easyApplyFieldFocus')) if group else None
            inside=set(map(id,group.walk())) if group else set()
            asked=(next((c.text() for c in group.walk() if c.tag=='legend' and c.text()),'') or
                   next((c.text() for c in box.walk() if c.tag=='p' and c.text() and id(c) not in inside),'') if box else '') if group else ''
            if asked and text and asked!=text and len([c for c in group.walk() if c.attrs.get('type')=='checkbox'])>1:text=f'{asked}{GROUP}{text}'
        elif kind=='file':prefilled=None
        if not text:raise ValueError('Control sin etiqueta; requiere revisión del formulario.')
        questions.append(Question(qid,text,kind,options,required(n,text),prefilled,n.attrs.get('type','')))
    headings=[n.text() for n in nodes if n.tag in ('h1','h2','h3')]
    buttons=[label(n) or n.text() for n in nodes if n.tag=='button']
    if any(re.search(r'cargar curr[ií]culum|upload resume',b,re.I) for b in buttons) and not any(q.kind=='file' for q in questions):
        questions.append(Question('resume-upload','Resume*','file',required=not any(q.kind=='radio' for q in questions)))
    progress=re.search(r'(\d+)\s*/\s*(\d+)\s*(?:p[aá]ginas|pages)',root.text(),re.I)
    page=FormPage(questions,(' · '.join(headings) or section)[:300],int(progress[1]) if progress else None,
                  int(progress[2]) if progress else None,buttons,screenshot)
    return FormPage.from_payload(page.payload())

"""What each editorial stage reads, block by block (manage.py medir_contexto; docs/funcionalidades/motor-editorial.md).

Offline: no provider call. Tokens are an ESTIMATE, cl100k (tiktoken) x 1.2 (evaluaciones.TOKEN_FACTOR: Claude's
tokenizer counts ~15-20% more on typical text, and more on Spanish). The exact figures are the free count_tokens
endpoint or, after the fact, the usage ledger. Each request is split into blocks (the system prompt in its parts, the
output schema, each key of the message), each block is counted on its own and a stage's total is the sum of its blocks
(the concatenation tokenizes within a few tokens of that). The sha256 of each block tells what is byte-identical
between the stages of a piece and between pieces; `cached` marks the blocks inside a cache breakpoint
(editorial.stage_message). Images of the gallery the director sees are not counted (their number is).

Sources: a stored piece (its cycle's request payloads and frozen context: what it sent, measured against the prompts and
course units of today) or a synthetic example (the same stages over fixed sample inputs, for the layout and the tests)."""
import hashlib
import json
import math
from . import editorial, grafo, identidad, operador, orquestacion, voz

TOKEN_FACTOR=1.2
CYCLE='pieza_diaria'


def tokens(text):
    from knowledge.ingest import ENC
    return math.ceil(len(ENC.encode(text,disallowed_special=()))*TOKEN_FACTOR)


def _block(label,text,cached):
    return {'bloque':label,'tokens':tokens(text),'sha256':hashlib.sha256(text.encode()).hexdigest()[:16],'cacheado':cached}


def system_parts(name,ident):
    """[(label, text)] of the stage's system prompt: the stage's instructions, her direction (positioning and editorial
    rules) and, for the stages that write, her voice. Together they are editorial.stage_system, cut where those parts are."""
    system=editorial.stage_system(name,ident);parts=[]
    voice=('\n\n'+voz.block(ident)) if name in editorial.VOICED_STAGES else ''
    base=system[:len(system)-len(voice)] if voice and system.endswith(voice) else system
    direction=editorial.direction(ident) if '{direccion}' in editorial.STAGES[name][0] else ''
    at=base.find(direction) if direction else -1
    if at>=0:parts+=[('sistema: instrucciones de la etapa',base[:at]+base[at+len(direction):]),('sistema: dirección y posicionamiento',direction)]
    else:parts.append(('sistema: instrucciones de la etapa',base))
    if voice and system.endswith(voice):parts.append(('sistema: voz',voice))
    return [(label,text) for label,text in parts if text]


def system_blocks(name,ident):
    return [_block(label,text,True) for label,text in system_parts(name,ident)]


def message_blocks(name,ident,payload,units):
    """The message of editorial.stage_message split by key, in the order it is sent, with what it caches."""
    units,fixed=editorial.stage_units(name,units)
    value=ident.keyed(dict(payload,course_units=units),values=False)
    units=value.pop('course_units');chosen=units[fixed:]
    out=[_block(f'course_units: {fixed} unidades fijas de la etapa',', '.join(editorial._canonical(u) for u in units[:fixed]),fixed>0)]
    if chosen:out.append(_block(f'course_units: {len(chosen)} elegida(s) para la pieza',', '.join(editorial._canonical(u) for u in chosen),False))
    for key in editorial.MEMORY_KEYS:
        if key in value:out.append(_block(key,json.dumps(key)+': '+editorial._canonical(value.pop(key)),not chosen))
    for key,item in value.items():
        out.append(_block(key,json.dumps(key,ensure_ascii=False)+': '+json.dumps(item,ensure_ascii=False,default=str),False))
    return out


def stage_request(name,ident,payload,unit_ids=None,results=()):
    """One stage's request as blocks, the way editorial._stage builds it."""
    units,missing,_=operador.course_context(unit_ids or editorial.STAGES[name][2],editorial.STAGES[name][3])
    if missing:raise ValueError(f'Biblioteca no disponible para la etapa {name}: '+', '.join(missing))
    payload=editorial.stage_payload(name,payload,list(results))
    blocks=(system_blocks(name,ident)+[_block('esquema de salida',json.dumps(editorial.stage_schema(name,ident),ensure_ascii=False),True)]
            +message_blocks(name,ident,payload,units))
    images=len(payload.get('gallery') or []) if name=='director' else 0
    return {'etapa':name,'bloques':blocks,'total':sum(b['tokens'] for b in blocks),
            'cacheado':sum(b['tokens'] for b in blocks if b['cacheado']),**({'imagenes_sin_contar':images} if images else {})}


def stored_cycle(piece):
    """(frozen context, [(call key, stage, request)]) of a piece's preparation cycle, in call order; (None, []) without one."""
    from .models import CycleLedger
    row=CycleLedger.objects.filter(cycle=CYCLE,key=str(piece.id)).first()
    if row is None:return None,[]
    ledger=row.progress_ledger or {}
    context=ledger.get('snapshots',{}).get('editorial_context')
    stages={edge:stage for stage,edge in grafo.load_graph()['code_bindings']['editorial_edges'].items()}
    calls=sorted(((key,call) for key,call in (ledger.get('calls') or {}).items() if call.get('edge') in stages),
                 key=lambda item:item[1].get('started_at') or '')
    return (orquestacion.unpack(context) if context else None),[(key,stages[call['edge']],orquestacion.unpack(call['request'])) for key,call in calls]


def measure_piece(piece):
    """Every stage call a stored piece made, as blocks. The web evidence is the piece's research (the director's first
    call: the research its frozen context offered); prompts and course units are today's."""
    ident=identidad.of_account(piece.account)
    context,calls=stored_cycle(piece)
    if not calls:raise ValueError(f'La pieza {piece.id} no tiene ciclo de preparación con llamadas guardadas.')
    first=list((context or {}).get('research') or piece.research)
    stages=[]
    for key,name,request in calls:
        payload=request.get('payload') or {}
        results=first if name=='director' and 'provisional_brief' not in payload else piece.research
        stages.append(dict(stage_request(name,ident,payload,request.get('units') or None,results),llamada=key))
    return {'pieza':str(piece.id),'dia':piece.slot_date.isoformat(),'etapas':stages}


# --------------------------------------------------------------------------- synthetic example (layout and tests)

def _investigation(n,question):
    sources=[{'id':f'web:{n}-{i}','url':f'https://example.org/{n}/{i}','title':f'Fuente {n}.{i}','quoted_text':'Texto citado de ejemplo. '*20,
              'retrieved_at':'2026-11-30T08:00:00Z','kind':'web','truncated':False,'site':'example.org','published':''} for i in range(3)]
    return {'question':question,'status':'complete','researched_at':'2026-11-30T08:00:00Z',
            'findings':[{'text':s['quoted_text'],'source_ids':[s['id']],'citation':'nativa'} for s in sources[:2]],
            'sources':sources,'limitations':[],'usage':{'input_tokens':1000,'output_tokens':200},'schema_version':1,'diagnostic':{'searches':2}}


def example_inputs(ident):
    """Fixed sample inputs of one piece: her memory from the database where it runs, invented signals, ideas and research."""
    from . import guardas
    public,private=guardas.blocks(ident.member)
    memory={'public_facts':public,'private_guidance':private,'orientation':identidad.orientation(ident)}
    research=[_investigation(1,'¿Qué dicen las fuentes sobre la idea 1?'),_investigation(2,'¿Y sobre la idea 2?'),_investigation(3,'Tesis de la pieza')]
    ideas=[{'id':'idea-1','text':'Idea de ejemplo. '*40,'date':'2026-11-29','investigation':research[0],'expected_slot':None,'photos':[]},
           {'id':'idea-2','text':'Otra idea. '*40,'date':'2026-11-28','investigation':research[1],'expected_slot':None,'photos':[]}]
    signals=[{'id':f'post-{i}','author':'Referente','why_followed':'Ejemplo','posted_at':'2026-11-29T10:00:00Z','reactions':10,'comments':2,
              'text':'Texto observado. '*40} for i in range(12)]
    director=dict(memory,slot={'date':'2026-12-01','weekday':'Tuesday'},signals={'observed_posts':signals},
                  history=[{'date':'2026-11-30','status':'published','thesis':'Tesis anterior','opening':'Apertura. '*20}]*20,
                  modality_mix_30d={},performance_30d={},team_questions={'open':[],'closed_keys':[]},ideas_from_gustavo=ideas,
                  feedback_from_gustavo=[],research_from_answers=[],weekly_recommendations=[],gallery=[],priority_capture=None,profile_guidance=[])
    brief={'primary_reader':editorial.READERS[0],'modality':editorial.MODALITIES[0],'pillar':editorial.PILLARS[0],'thesis':'Tesis de ejemplo',
           'approach':editorial.APPROACH_UNITS[1],'format':'foto','reader_value':'Valor','success_criterion':'Criterio','avoid':['Nada inventado'],
           'evidence':[{'kind':'public_fact','ref':public[0]['key'],'note':'apoyo'}] if public else [],
           'signals_used':['post-0'],'ideas_used':['idea-1'],'citations':[editorial.PILLAR_UNITS[0]],'decision':'write'}
    return memory,director,brief,research+[_investigation(4,'Investigación propia de la pieza')],signals[:1]


def example_requests(ident,shared=False):
    """Every stage of one synthetic piece: (stage, payload, unit ids, research), as editorial._run would send them with
    the piece's memory off (`shared` False) or on."""
    from . import memoria_pieza
    memory,director,brief,research,sources=example_inputs(ident)
    frozen={k:brief.get(k) for k in ('primary_reader','modality','pillar','thesis','approach','format','reader_value','evidence','success_criterion','avoid')}
    public=memory['public_facts']
    pieza=memoria_pieza.build(brief,director,research,public) if shared else None
    later=lambda stage,base:memoria_pieza.payload(stage,base,pieza,research,public)
    variant={'angle':'criterio','text':'Texto de la variante. '*40,'claims':[],'uncertainties':[]}
    variants={'variant_a':variant,'variant_b':dict(variant,angle='pregunta'),'citations':[]}
    panel={'readers':[],'summary':'Resumen del panel. '*10,'citations':[]}
    text='Texto final. '*40
    return [('director',director,None,research[:3]),
            ('redactor',later('redactor',dict(memory,brief=frozen,sources=sources)),[brief['approach']]+editorial.STAGES['redactor'][2],research),
            ('lectores',{'brief':{k:frozen[k] for k in ('primary_reader','modality','thesis')},'drafts':{'A':variant['text'],'B':variant['text']},'community':{}},None,research),
            ('seleccion',later('seleccion',dict(memory,brief=frozen,variants=variants,panel=panel,sources=sources)),None,research),
            ('verificador',later('verificador',dict(memory,text=text,brief=frozen,claims=[],sources=sources)),None,research)]


def measure_example(ident=None,shared=False):
    ident=identidad.of(ident)
    return {'pieza':'ejemplo','dia':'','memoria_pieza':shared,
            'etapas':[stage_request(name,ident,payload,units,results) for name,payload,units,results in example_requests(ident,shared)]}


# --------------------------------------------------------------------------- comparisons and report

def shared_blocks(measurements):
    """Blocks byte-identical in more than one place: between the stages of each piece and between pieces (same stage)."""
    between_stages=[];between_pieces=[]
    for m in measurements:
        seen={}
        for stage in m['etapas']:
            for b in stage['bloques']:seen.setdefault(b['sha256'],(b['bloque'],b['tokens'],set()))[2].add(stage['etapa'])
        between_stages+=[{'pieza':m['pieza'],'bloque':label,'tokens':n,'etapas':sorted(stages)} for label,n,stages in seen.values() if len(stages)>1]
    if len(measurements)>1:
        by_stage={}
        for m in measurements:
            for stage in m['etapas']:
                for b in stage['bloques']:by_stage.setdefault((stage['etapa'],b['bloque'],b['sha256']),set()).add(m['pieza'])
        between_pieces=[{'etapa':stage,'bloque':label,'piezas':len(pieces)} for (stage,label,_),pieces in by_stage.items() if len(pieces)>1]
    return {'entre_etapas':between_stages,'entre_piezas':between_pieces}


def render(report):
    out=['Medición del contexto de las etapas editoriales · ESTIMACIÓN sin llamar a la API: tokens cl100k ×1,2 por bloque; '
         'el total de cada etapa es la suma de sus bloques. Cacheado = dentro de un punto de caché (instrucciones y esquema, '
         'unidades fijas de la etapa y, salvo en el redactor, su memoria).','']
    for m in report['mediciones']:
        out.append(f'Pieza {m["pieza"]} {m.get("dia","")}'.rstrip()+(' · memoria de la pieza activa' if m.get('memoria_pieza') else ''))
        for stage in m['etapas']:
            extra=f' · {stage["imagenes_sin_contar"]} imagen(es) sin contar' if stage.get('imagenes_sin_contar') else ''
            out.append(f'  {stage["etapa"]}{" ("+stage["llamada"]+")" if stage.get("llamada") else ""}: {stage["total"]} tokens, '
                       f'{stage["cacheado"]} en el prefijo cacheable{extra}')
            for b in sorted(stage['bloques'],key=lambda b:-b['tokens']):
                out.append(f'    {b["tokens"]:>7}  {"[caché] " if b["cacheado"] else ""}{b["bloque"]}  {b["sha256"]}')
        out.append('')
    shared=report['compartido']
    if shared['entre_etapas']:
        out.append('Bloques idénticos entre etapas de una pieza (bytes iguales; la caché no se comparte entre etapas: cada una tiene sus '
                   'instrucciones primero y su propio esquema de salida):')
        for row in shared['entre_etapas']:out.append(f'  {row["tokens"]:>7}  {row["bloque"]}: {", ".join(row["etapas"])}')
    if shared['entre_piezas']:
        out.append('Bloques idénticos entre piezas (misma etapa):')
        for row in shared['entre_piezas']:out.append(f'  {row["etapa"]} · {row["bloque"]}: {row["piezas"]} piezas')
    return '\n'.join(out)


def report(pieces=(),example=False,shared=False,member=None):
    measurements=[measure_piece(p) for p in pieces]
    if example or not measurements:measurements.append(measure_example(member,shared))
    return {'mediciones':measurements,'compartido':shared_blocks(measurements)}

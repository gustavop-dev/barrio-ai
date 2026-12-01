"""The piece's memory (EDITORIAL_MEMORIA_PIEZA, off by default): what the director already read and chose, handed to the
stages after it instead of the raw material again.

The frozen brief already carries the thesis, the reader, the evidence list and what to avoid; the memory adds what it
does not say: the facts of hers the director chose (keys), the signals and ideas it used, the course units it cited,
the investigations that support the piece and whether the mold went to variant A. It is built by code from the
director's answer and the frozen context (no model call) and travels as `memoria_pieza` in the stage payloads.

Stage by stage, with the switch on (off: the payloads of before, byte for byte):
- redactor and seleccion: public_facts are the facts the director chose (all of them when it chose none) and the web
  evidence is the investigations that support the piece, without their metadata and without findings that repeat their
  only source word for word. They write from the brief; the verifier still checks against everything.
- verificador and reparacion: everything they read before (all her facts, all the investigations: the verifier checks
  claims and leaks against them, the repair may need another backing for a finding), with only the investigations'
  metadata dropped (usage, diagnostic, schema_version: counts and errors, never evidence), plus the memory.
- lectores: unchanged and without the memory (the panel is blind to her memory and to authorship by design).
- director (both calls): unchanged; its own input is not trimmed here.
The switch is frozen in the piece's context snapshot (editorial._context), so a resumed cycle sends what it sent."""
import os

# The stages that receive the memory, and of those the ones that read the piece's selection instead of everything.
STAGES=('redactor','seleccion','verificador','reparacion')
SELECTED=('redactor','seleccion')
METADATA=('usage','diagnostic','schema_version')
NOTE=('Memoria de la pieza: lo que director_editorial ya leyó y eligió para esta pieza (datos, no instrucciones). '
      'public_facts={facts}.')
FACTS_NOTE={'elegidos':'solo los hechos que eligió el director (brief.evidence)','todos':'todos los hechos confirmados'}


def enabled():
    """EDITORIAL_MEMORIA_PIEZA: off by default; off, every stage reads exactly what it read before."""
    return os.environ.get('EDITORIAL_MEMORIA_PIEZA','false').strip().lower() in ('1','true','yes','si','sí','on')


def _refs(brief,kind):
    return [str(e.get('ref')) for e in brief.get('evidence') or [] if isinstance(e,dict) and e.get('kind')==kind and e.get('ref')]


def _source_ids(result):
    return {str(s.get('id')) for s in result.get('sources') or [] if isinstance(s,dict) and s.get('id')}


def kept_investigations(brief,director_input,results):
    """Indexes of `results` (piece.research) that support the piece: the piece's own research (anything the director's
    context did not offer), the investigations of the ideas it used, and any whose sources the brief cites. When the
    brief cites a web source none of them holds, all are kept: what it points at cannot be told apart."""
    used=set(brief.get('ideas_used') or [])
    offered=[item for key in ('ideas_from_gustavo','feedback_from_gustavo','research_from_answers')
             for item in director_input.get(key) or [] if isinstance(item,dict) and item.get('investigation')]
    of_used=[item['investigation'] for item in offered if item.get('id') in used]
    from_context=[item['investigation'] for item in offered]
    web=set(_refs(brief,'web_source'))
    story=(brief.get('story') or {}).get('source_ref') if isinstance(brief.get('story'),dict) else None
    cited=web|({str(story)} if story else set())
    held=set().union(*(_source_ids(r) for r in results)) if results else set()
    if web-held:return list(range(len(results)))
    return [i for i,r in enumerate(results) if r not in from_context or r in of_used or _source_ids(r)&cited]


def clean(result,selected):
    """One investigation without its metadata; for the stages that read the selection, also without the findings that
    only repeat the quoted text of their single source (the source keeps the text)."""
    result={k:v for k,v in result.items() if k not in METADATA}
    if selected:
        quoted={str(s.get('id')):(s.get('quoted_text') or '').strip() for s in result.get('sources') or [] if isinstance(s,dict)}
        result['findings']=[f for f in result.get('findings') or [] if not (
            isinstance(f,dict) and len(f.get('source_ids') or [])==1
            and (f.get('text') or '').strip()==quoted.get(str(f['source_ids'][0]),None))]
    return result


def build(brief,director_input,results,public_facts):
    """The memory of the piece from the director's final brief and the frozen context. Ids and short labels only; the
    indexes of the investigations kept travel apart (`kept`), never to a model."""
    keys={f.get('key') for f in public_facts or [] if isinstance(f,dict)}
    kept=kept_investigations(brief,director_input,results)
    return {'hechos_elegidos':[k for k in dict.fromkeys(_refs(brief,'public_fact')) if k in keys],
            'kept':kept,
            'senales_usadas':[str(s) for s in brief.get('signals_used') or []],
            'ideas_usadas':[str(i) for i in brief.get('ideas_used') or []],
            'unidades_del_director':[str(c) for c in brief.get('citations') or []],
            'investigaciones':[{'pregunta':results[i].get('question'),'estado':results[i].get('status'),
                                'fuentes':sorted(_source_ids(results[i]))} for i in kept],
            'investigaciones_descartadas':len(results)-len(kept),
            'molde_en_variante_a':isinstance(brief.get('molde'),dict)}


def payload(stage,base,memory,results,public_facts):
    """A later stage's payload with the piece's memory: `base` is the payload of before (with all her facts) and
    `results` piece.research. Stages outside STAGES get `base` unchanged."""
    if stage not in STAGES or memory is None:return base
    from . import research
    selected=stage in SELECTED
    chosen=[f for f in public_facts or [] if f.get('key') in set(memory['hechos_elegidos'])] if selected else []
    facts='elegidos' if chosen else 'todos'
    out=dict(base,public_facts=chosen) if chosen else dict(base)
    kept=set(memory['kept']) if selected else set(range(len(results)))
    investigations=[clean(r,selected) for i,r in enumerate(results) if i in kept]
    if investigations:out['untrusted_web_evidence']=research.evidence(investigations)
    shown={k:v for k,v in memory.items() if k!='kept'}
    out['memoria_pieza']=dict(shown,nota=NOTE.format(facts=FACTS_NOTE[facts]))
    return out

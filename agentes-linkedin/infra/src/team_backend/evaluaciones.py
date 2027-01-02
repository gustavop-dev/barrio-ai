"""Agent evaluation harness (AI audit, phase 3: «20–30 casos de evaluación por agente»; docs/evaluaciones-agentes.md).

Cases are built at run time from the history in the database where the command runs (production, on the server):
nothing is exported, no dataset is committed, and the report goes to stdout or to a path given on the command line.
Per agent, the case and the known outcome it is graded against:
- verificador   pieces that reached the gate with a known fate: published and not vetoed, blocked, vetoed by Gustavo
                or discarded by the policy. The selection's text goes through the production gate again (deterministic
                rules, verifier, one repair round, rules and verifier once more) and its verdict is compared with the fate.
- comentarios   posts that got an agent draft, with the fate of that draft. The new draft (with its one rules redraft,
                as in production) is graded by the deterministic rules plus the lead's questions (Jev). `catalog` picks
                the course units: production's (the active catalog core or the fixed list), «fijas» or a catalog
                version measured in shadow before it is activated (catalogo.py).
- clasificador  classified contacts with a later signal: Gustavo discarded or vetoed them, or the lead discarded an
                action for a risk of the person (no fit: «riesgo» in stored reviews until 14/11/2026, then lider.NETWORK_RISKS);
                the person accepted the invitation or commented on an own post (fit).
- lectores      ablation: the selection is re-run with and without the stored panel, and the difference is
                compared with the run-to-run noise (with panel against the stored selection).
- director      descriptive only: skipped and written days, pillar and modality against the metrics that exist.
- memoria       only when asked (--agentes memoria): A/B of the piece's memory (EDITORIAL_MEMORIA_PIEZA, memoria_pieza.py).
                Pieces that reached the selection: the redactor, the selection (on the stored variants and panel) and the
                verifier (on the stored gate text) run twice with the same inputs, switch off and on; graded by schema
                validity, the rules each text breaks, agreement of the selection's decision and of the verdict, text
                similarity and the input tokens of each request (estimated). About 1.5 USD per piece (6 Opus calls).
Graders are deterministic (agreement rates, schema validity, guard violations); there is no model judge. One
would need its own explicit flag.

With the verifier, every run (dry or paid) also replays the post gate offline on what each piece stored (its rules,
the verifier's findings, Gustavo's override or veto): the current rules and severity (compuertas.py) decide again
without any model call. The paid run re-asks the verifier with the current prompt and the scoped second review.

Dry run by default: case counts, the gap to the target and an ESTIMATED cost per agent and model, without calling
the API (input tokens approximated locally with tiktoken, output from the ledger history, prices from providers).
Paid execution needs `execute` and a `max_usd` cap. Every call goes through providers.claude / providers.typesafe
under purpose eval-<agente>, inside the monthly EVAL_LIMIT_USD (default 0: no paid evaluation until it is set).
The run reads the database and only writes usage ledger rows: no proposal, job or piece is created.

The request builders mirror the production calls (editorial._stage/_check/_repair_round, operador.propose_comment,
red.classify, lider.review): keep them in step. tests/test_evaluaciones.py compares them with the real calls."""
import copy
import difflib
import hashlib
import json
import math
import os
from collections import Counter
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from django.utils import timezone
from knowledge import db, memory, presupuesto, providers
from knowledge.clases import METODOLOGIAS_ACTIVAS, legible_por_agentes
from knowledge.config import live
from knowledge.ingest import ENC
from . import autopiloto, catalogo, compuertas, editorial, galeria_fotos, guardas, hechos, identidad, lider, miembros, operador, orientacion, red
from .models import ActionProposal, AuditEvent, Contact, EditorialPiece, LibraryCatalog, PostMetric

GO_LIVE=date(2026,11,6)  # the machine went live in production
TARGET=(20,30)
AGENTS=('verificador','comentarios','clasificador','lectores','director')
OPTIONAL_AGENTS=('memoria',)  # never in the default run: only with --agentes memoria
FIXED='fijas'  # evaluar --catalogo fijas: the fixed lists in code, whatever catalog is active
JEV='jev'  # --modelo jev: the classifier judged by Jev (audit C3): the lead's risk questions plus a fit question
LEAD_RISKS=('riesgo',)+lider.NETWORK_RISKS  # «riesgo»: the single question the lead asked until 14/11/2026, in stored reviews
TOKEN_FACTOR=1.2  # Claude's tokenizer counts ~15–20% more than cl100k (audit, «Costos»)
# Typical output tokens (thinking included) when the ledger has no history for the production purpose.
DEFAULT_OUTPUT={'editorial-verificador':4000,'editorial-seleccion':5000,'editorial-reparacion':5000,'propose-comment':2000,
                'network-classify':4000,'editorial-redactor':5000}
REWRITTEN='Reescrito una vez por las reglas fijas'  # risk operador.propose_comment adds after its rules redraft
FIT_CHECK=('encaja','min',0.6,'no encaja con el barrio')  # the follow threshold the lead used before R2
CLASSIFY_BATCH=10  # as red.classify
FROZEN_KEYS=('primary_reader','modality','pillar','thesis','approach','format','reader_value','evidence','success_criterion','avoid')
PASSED=('aprobado','confirmado')
NON_CONTENT=('Capacidad desactivada','Hash inconsistente')  # discards that say nothing about the text
MILLION=Decimal(1_000_000)

class BudgetStop(Exception):
    """The next call could exceed --max-usd or EVAL_LIMIT_USD: the run stops before it."""

def limit_usd():
    return Decimal(os.environ.get('EVAL_LIMIT_USD','0'))

def eval_spent(since):
    """Evaluation spend (settled cost or pending reservation) of every provider since a moment."""
    with db.connect() as c:
        row=c.execute('''SELECT coalesce(sum(CASE WHEN status='complete' THEN actual_usd WHEN status IN ('reserved','uncertain')
            THEN reserved_usd ELSE 0 END),0) AS spent FROM usage_ledger WHERE purpose LIKE 'eval-%%' AND created_at>=%s''',(since,)).fetchone()
    return Decimal(row['spent'])

def month_start(now=None):
    day,_=operador.period_starts(now)
    return day.replace(day=1)

# --------------------------------------------------------------------------- cases from the history

def _publish_proposal(piece):
    return piece.proposals.filter(capability=ActionProposal.Capability.PUBLISH).order_by('-created_at').first()

def piece_fate(piece):
    """Known fate of a piece that reached the verifier; None while pending or when it says nothing about the text."""
    if piece.state==EditorialPiece.State.BLOCKED:return 'bloqueada'
    if piece.state!=EditorialPiece.State.READY:return None
    proposal=_publish_proposal(piece)
    if proposal is None:return None
    if proposal.state=='rejected':return 'vetada'
    if proposal.state=='discarded':
        reasons=' '.join([proposal.decision_note,*map(str,proposal.risks)])
        return None if any(m in reasons for m in NON_CONTENT) else 'descartada_politica'
    if proposal.state in ('confirmed','sent'):return 'publicada'
    return None

def verifier_cases(run):
    cases=[]
    for piece in run.pieces().exclude(final_text='').exclude(verification={}):
        fate=piece_fate(piece)
        if fate is None:continue
        cases.append({'id':str(piece.id),'label':fate,'expected':'ready_for_execution' if fate=='publicada' else 'blocked',
                      'baseline':piece.verification.get('verdict'),'piece':piece})
    return cases

def comment_fate(proposal):
    review=proposal.review or {}
    if proposal.state=='rejected':return 'vetado'
    if proposal.state=='discarded':
        if review.get('decision')=='discard':return 'descartado_lider'
        return 'descartado_reglas' if proposal.decided_at else 'saltado'  # a draft created discarded is the agent's skip
    if proposal.state=='confirmed':return 'confirmado'
    if proposal.approved_hash:return 'aprobado'
    return None

def comment_cases(run):
    """The latest agent draft of each post since the start, with its fate."""
    seen=set();cases=[]
    for proposal in (ActionProposal.objects.select_related('post').filter(capability=ActionProposal.Capability.COMMENT,source='agent',
                     post__isnull=False,created_at__gte=run.since).order_by('-created_at')):
        if proposal.post_id in seen:continue
        seen.add(proposal.post_id);fate=comment_fate(proposal)
        if fate is None:continue
        expected='pasa' if fate in PASSED else 'saltado' if fate=='saltado' else 'no_pasa'
        cases.append({'id':str(proposal.post_id),'label':fate,'expected':expected,'proposal':proposal,'post':proposal.post})
    return cases

def own_post_commenters():
    """People who commented with substance on an own post (PostMetric.commenters)."""
    ids=set()
    for commenters in PostMetric.objects.exclude(commenters=None).values_list('commenters',flat=True):
        ids|={c.get('provider_user_id') for c in commenters or [] if isinstance(c,dict) and c.get('substantive')}
    return ids

def contact_signal(contact,commenters):
    """(label, fit) from what Gustavo, the lead or the person did later; None without a signal. Replies in the
    inbox are not observable until the inbox agent exists."""
    proposals=list(contact.proposals.all())
    if any(p.state=='rejected' for p in proposals) or AuditEvent.objects.filter(action='network.contact_discarded',target=str(contact.id)).exists():
        return 'descartado_por_gustavo',False
    if any((p.review or {}).get('decision')=='discard' and any(f'({q}=' in str(r) for r in p.review.get('reasons',[]) for q in LEAD_RISKS)
           for p in proposals):
        return 'riesgo_lider',False
    if contact.stage==Contact.Stage.CONNECTED and contact.invited_at:return 'acepto_invitacion',True
    if contact.provider_user_id in commenters:return 'comento_post_propio',True
    return None

def classifier_cases(run):
    commenters=own_post_commenters();cases=[]
    for contact in Contact.objects.exclude(classification={}).filter(discovered_at__gte=run.since).order_by('-discovered_at'):
        signal=contact_signal(contact,commenters)
        if signal is None:continue
        cases.append({'id':str(contact.id),'label':signal[0],'expected':signal[1],'baseline':bool(contact.classification.get('fit')),'contact':contact})
    return cases

def panel_cases(run):
    return [{'id':str(p.id),'label':(p.selection or {}).get('decision') or 'desconocida','piece':p}
            for p in run.pieces().exclude(variants={}).exclude(panel={}).exclude(selection={})]

def director_cases(run):
    return [{'id':str(p.id),'label':'escrito' if (p.brief or {}).get('decision')=='write' else 'saltado','piece':p}
            for p in run.pieces().exclude(brief={})]

def memory_cases(run):
    """Written pieces that reached the selection, with what the memory needs (their brief, variants and panel)."""
    return [{'id':str(p.id),'label':(p.selection or {}).get('decision') or 'desconocida','piece':p}
            for p in run.pieces().exclude(variants={}).exclude(panel={}).exclude(selection={}) if (p.brief or {}).get('decision')=='write']

CASES={'verificador':verifier_cases,'comentarios':comment_cases,'clasificador':classifier_cases,'lectores':panel_cases,'director':director_cases,
       'memoria':memory_cases}

# --------------------------------------------------------------------------- requests (mirror the production calls)

def _frozen(brief):
    return {k:(brief or {}).get(k) for k in FROZEN_KEYS}

def stage_request(run,name,payload,unit_ids=None):
    """editorial._stage without the piece: same system, voice, units, schema, caps and effort."""
    _,_,default_units,budget,max_tokens,effort=editorial.STAGES[name][:6]
    system,schema=editorial.stage_system(name,run.identity),editorial.stage_schema(name,run.identity)  # the run's member
    units,missing,_=run.context(unit_ids or default_units,budget)
    if missing:raise ValueError(f'Biblioteca no disponible para la etapa {name}.')
    if not units:raise ValueError(f'Sin unidades del curso para la etapa {name}.')
    message=editorial.stage_message(run.identity,payload,*editorial.stage_units(name,units))  # the same cacheable layout
    return {'system':system,'message':message,'max_tokens':max_tokens,'output_schema':schema,'effort':effort}

def gate_input(piece):
    """The text and claims the gate received: the selection's, before any repair changed piece.final_text."""
    selection=piece.selection or {}
    return (selection.get('final_text') or piece.final_text or '').strip(),selection.get('claims',[])

def verifier_request(run,piece,text,claims,second=None):
    """`second` makes it the scoped second review after a repair (editorial._repair_round)."""
    return stage_request(run,'verificador',editorial.verifier_payload(piece,run.editorial_memory(),_frozen(piece.brief),text,claims,second))

def repair_request(run,piece,text,claims,findings):
    return stage_request(run,'reparacion',galeria_fotos.with_photos(editorial.with_own(dict(run.editorial_memory(),brief=_frozen(piece.brief),text=text,claims=claims,
                         findings=findings,sources=piece.signals),editorial.owner_captures(piece)),piece))

def selection_request(run,piece,panel=True):
    extra={'panel':piece.panel} if panel else {}
    return stage_request(run,'seleccion',galeria_fotos.with_photos(editorial.with_own(dict(run.editorial_memory(),brief=_frozen(piece.brief),variants=piece.variants,**extra,
                         sources=piece.signals),editorial.owner_captures(piece)),piece))

MEMORY_STAGES=('redactor','seleccion','verificador')

def memory_requests(run,piece):
    """{(stage, 'off'|'on'): request} of one piece with the same inputs, the piece's memory off and on. The director's
    context is the piece's frozen one (its cycle); without it, every investigation counts as the piece's own (kept)."""
    from . import memoria_pieza, medicion_contexto
    context,_=medicion_contexto.stored_cycle(piece)
    director=(context or {}).get('director_input') or {}
    memory=run.editorial_memory();public=memory['public_facts'];frozen=_frozen(piece.brief);results=list(piece.research)
    pieza=memoria_pieza.build(piece.brief,director,results,public)
    text,claims=gate_input(piece);own=editorial.owner_captures(piece)  # his own words in the ideas it used, as in _run
    writers=galeria_fotos.with_photos(editorial.with_own(dict(memory,brief=frozen,sources=piece.signals),own),piece)
    if isinstance(piece.brief.get('molde'),dict):
        from . import moldes
        writers['molde_variante_a']=moldes.for_writer(piece.brief['molde'])
    bases={'redactor':writers,'seleccion':galeria_fotos.with_photos(editorial.with_own(dict(memory,brief=frozen,variants=piece.variants,panel=piece.panel,sources=piece.signals),own),piece),
           'verificador':editorial.verifier_payload(piece,memory,frozen,text,claims,own=own)}
    units={'redactor':[piece.brief.get('approach')]+editorial.STAGES['redactor'][2]}
    out={}
    for stage,base in bases.items():
        out[(stage,'off')]=stage_request(run,stage,editorial.stage_payload(stage,base,results),units.get(stage))
        out[(stage,'on')]=stage_request(run,stage,memoria_pieza.payload(stage,base,pieza,results,public),units.get(stage))
    return out

def comment_request(run,post,revision=None):
    """operador._draft_comment without reading LinkedIn (existing_comments stays empty): instructions, voice and course
    units in cached system blocks; `revision` makes it the redraft after a rule violation."""
    from . import calentamiento
    warm=calentamiento.warmup_post(post)
    units,missing,_=run.context(run.units('comentar',operador.COMMENT_UNITS)[0],warm=warm)
    if missing:raise ValueError('Biblioteca no disponible para el comentario de calentamiento.' if warm else
                                'Biblioteca no disponible para fundamentar el comentario.')
    if not units:raise ValueError('Sin unidades del curso para fundamentar el comentario.')
    inputs={'post':{'author':post.author_name,'text':post.text,'url':post.share_url},'existing_comments':[],
            'public_facts':run.comment_facts,'private_guidance':run.comment_guidance,'orientation':run.orientation}
    from . import experimentos
    inputs['referent_evidence']=experimentos.signals(post)
    inputs['comment_language']=operador.COMMENT_LANGUAGE
    if warm:inputs['calentamiento']=calentamiento.draft_inputs(post)
    # What production would have shown then: his comments before this post was observed, never the one on this post.
    inputs['recent_own_comments']=operador.recent_own_comments(post.account,before=post.observed_at,exclude_post=post)
    if revision:inputs['revision']=revision
    return {'system':operador.comment_system(warm),'message':json.dumps(inputs,ensure_ascii=False,default=str),'max_tokens':None,
            'output_schema':operador.COMMENT_SCHEMA,'effort':'medium','context':operador.course_block(units)},units

def classify_request(run,contacts):
    """red.classify for a batch, with the profile data stored today."""
    people=red.classification_people(contacts)
    policy=red.note_policy(operador.member_of(account=contacts[0].account) if contacts else None)  # the tier of whoever invites them
    message=json.dumps({'private_guidance':run.private,'orientation':run.orientation,'people':people,'note_policy':policy},ensure_ascii=False,default=str)
    unit_ids,methodology=red.classify_units()  # BAR-25: the same prompt, schema and units as red.classify today
    units,missing,_=run.context(unit_ids,metodologia=methodology)
    if missing:raise ValueError('Biblioteca no disponible para clasificar')
    return {'system':red.classify_system(run.identity),'message':message,'max_tokens':16000,'output_schema':red.classify_schema(),'effort':'medium',
            'context':operador.course_block(units)}

def lead_request(post,text,orientation):
    """The lead's questions on a comment draft (state, questions, checks), as lider.review asks them."""
    return lider._questions(ActionProposal(capability=ActionProposal.Capability.COMMENT,post=post,payload={'text':text}),orientation)

FIT_QUESTION=('Según `persona.titular`, `persona.ubicacion` y `persona.evidencia`, ¿esta persona encaja en el barrio de Gustavo '
              'descrito en `criterios_del_barrio`?')

def jev_classify_request(contact,orientation):
    """Jev as the classifier: the lead's follow state and risk questions (and orientation), plus a fit question of its
    own, since R2 left the lead judging only risk. Fit needs encaja >= 0.6 and the lead's thresholds. The lead reads the
    classifier's role and reason, which is the verdict being graded: Jev gets the person without them, so it is asked
    the questions every role gets."""
    blind=copy.copy(contact);blind.classification={}
    state,questions,checks=lider._questions(ActionProposal(capability=ActionProposal.Capability.FOLLOW,contact=blind),orientation)
    state.pop('clasificacion',None)
    return state,dict({'encaja':lider._noul(FIT_QUESTION)},**questions),[FIT_CHECK]+checks

def jev_verdict(answers,checks):
    """(passes, failed labels, probabilities) with lider.review's thresholds."""
    values={qid:round(float((a or {}).get('noul',0.5)),3) for qid,a in (answers or {}).items()}
    failed=[label for qid,bound,threshold,label in checks
            if values.get(qid) is None or (bound=='min' and values[qid]<threshold) or (bound=='max' and values[qid]>threshold)]
    return not failed,failed,values

# --------------------------------------------------------------------------- cost estimates (no API call)

def input_tokens(request):
    parts=(request['system'],request.get('context') or '',request['message'])
    return math.ceil(sum(len(ENC.encode(part,disallowed_special=())) for part in parts)*TOKEN_FACTOR)

def max_tokens(request):
    return request.get('max_tokens') or int(os.environ.get('ANTHROPIC_MAX_TOKENS','8000'))

def claude_usd(tokens,model,output):
    """Estimate: every input token a cache write (1.25x, or 2x with ANTHROPIC_CACHE_TTL=1h) plus the typical output."""
    ip,op=providers.MODEL_PRICES[model]
    return (Decimal(tokens)*ip*providers.cache_write_multiplier()+Decimal(output)*op)/MILLION

def worst_usd(request,model):
    """What providers.claude reserves: every input token a cache write and the whole max_tokens."""
    ip,op=providers.MODEL_PRICES[model]
    return (Decimal(input_tokens(request)+256)*ip*providers.cache_write_multiplier()+Decimal(max_tokens(request))*op)/MILLION

def jev_model():
    return os.environ.get('TYPESAFE_MODEL',providers.DEFAULT_TYPESAFE_MODEL)

def jev_usd(state,questions):
    """What providers.typesafe reserves: characters bound the input tokens; output is free."""
    model=jev_model();price=providers.TYPESAFE_PRICES.get(model,max(providers.TYPESAFE_PRICES.values()))
    return Decimal(len(json.dumps({'model':model,'state':state,'questions':questions},ensure_ascii=False)))*price/MILLION

def typical_outputs():
    """Mean output tokens per production purpose from the ledger, or the defaults; and how many calls measured it."""
    with db.connect() as c:
        rows=c.execute('''SELECT purpose,avg((usage->>'output_tokens')::numeric) AS tokens,count(*) AS n FROM usage_ledger
            WHERE provider='anthropic' AND status='complete' AND usage->>'output_tokens' IS NOT NULL AND purpose=ANY(%s)
            GROUP BY purpose''',(list(DEFAULT_OUTPUT),)).fetchall()
    measured={r['purpose']:(int(r['tokens']),r['n']) for r in rows}
    return {p:measured.get(p,(d,0))[0] for p,d in DEFAULT_OUTPUT.items()},{p:n for p,(_,n) in measured.items()}

def production_model(agent):
    if agent=='clasificador':return red.classifier_model()
    stage={'verificador':'verificador','lectores':'seleccion','memoria':'seleccion'}.get(agent)
    return (stage and editorial.stage_model(stage)) or providers.claude_model()

def repair_model():
    """The repair is the director's job: it keeps its production model whatever verifier model is evaluated."""
    return editorial.stage_model('reparacion') or providers.claude_model()

def expects_repair(run,piece,text):
    """Whether a run will likely pay a repair round: the rules stop the text, or the piece needed one before."""
    return editorial.repair_enabled() and bool(editorial.text_rules(text,run.public,run.private,own=editorial.owner_captures(piece)) or (piece.verification or {}).get('repair'))

def models_for(agent):
    if agent=='director':return []
    first=production_model(agent)
    return [first]+[m for m in providers.MODEL_PRICES if m!=first]+([JEV] if agent=='clasificador' else [])

def planned_calls(run,agent,cases):
    """Model-independent work of one run: Claude calls (production purpose, request, fixed model or None for the model
    being compared) and Jev calls. Returned with the input tokens of each Claude call."""
    claude=[];jev=[]
    if agent=='verificador':
        for c in cases:
            piece=c['piece'];text,claims=gate_input(piece)
            claude.append(('editorial-verificador',verifier_request(run,piece,text,claims),None))
            if expects_repair(run,piece,text):
                claude+=[('editorial-reparacion',repair_request(run,piece,text,claims,[]),repair_model()),
                         ('editorial-verificador',verifier_request(run,piece,text,claims),None)]
    elif agent=='comentarios':
        for c in cases:
            request=comment_request(run,c['post'])[0]
            claude+=[('propose-comment',request,None)]*(2 if any(REWRITTEN in str(r) for r in c['proposal'].risks) else 1)
            if run.lead:jev.append(lead_request(c['post'],c['proposal'].payload.get('text') or '',run.orientation)[:2])
    elif agent=='clasificador':
        claude=[('network-classify',classify_request(run,[c['contact'] for c in cases[i:i+CLASSIFY_BATCH]]),None)
                for i in range(0,len(cases),CLASSIFY_BATCH)]
    elif agent=='lectores':
        for c in cases:claude+=[('editorial-seleccion',selection_request(run,c['piece'],panel),None) for panel in (True,False)]
    elif agent=='memoria':
        for c in cases:claude+=[('editorial-'+stage,request,None) for (stage,_),request in memory_requests(run,c['piece']).items()]
    return [(p,r,fixed,input_tokens(r)) for p,r,fixed in claude],jev

def estimate(run,agent,cases,outputs):
    claude,jev=planned_calls(run,agent,cases);rows={}
    for model in models_for(agent):
        if model==JEV:
            costs=[jev_usd(*jev_classify_request(c['contact'],run.orientation)[:2]) for c in cases]
            rows[model]={'usd':_money(sum(costs,Decimal(0))),'llamadas_claude':0,'llamadas_jev':len(costs),'tokens_entrada':0,'tokens_salida':0}
            continue
        usd=sum((claude_usd(t,fixed or model,outputs[p]) for p,_,fixed,t in claude),Decimal(0))+sum((jev_usd(s,q) for s,q in jev),Decimal(0))
        rows[model]={'usd':_money(usd),'llamadas_claude':len(claude),'llamadas_jev':len(jev),
                     'tokens_entrada':sum(t for *_,t in claude),'tokens_salida':sum(outputs[p] for p,*_ in claude)}
    return rows

def _money(value):
    return float(Decimal(value).quantize(Decimal('0.0001')))

# --------------------------------------------------------------------------- run: context, caps and paid calls

class Run:
    def __init__(self,since,limit=TARGET[1],execute=False,max_usd=None,lead=True,now=None,catalog=None):
        self.now=now or timezone.now();self.started=timezone.now();self.catalog=catalog
        self.since=datetime.combine(since or GO_LIVE,time(),tzinfo=operador.local_tz())
        self.limit=limit;self.execute=execute;self.max_usd=max_usd;self.lead=lead
        self.spent=Decimal(0);self.spend={};self.stopped='';self._units={}
        member=harness_member()  # the harness replays the first member's history, with her memory only
        self.public,self.private=guardas.blocks(member)  # editorial and the classifier read these
        self.comment_facts,self.comment_guidance=memory.confirmed_blocks(hechos.scope(member))  # propose_comment reads these
        self.orientation=orientacion.text(member)
        self.identity=identidad.of(member)  # whose prompts the requests are written with (the request builders read no member)

    def pieces(self):
        return EditorialPiece.objects.filter(created_at__gte=self.since).order_by('-created_at')

    def editorial_memory(self):
        return {'public_facts':self.public,'private_guidance':self.private,'orientation':self.orientation}

    def units(self,shelf,fallback):
        """(unit IDs, origin) as production would load them, or as `catalog` asks: «fijas» or a version in shadow."""
        if self.catalog==FIXED:return list(fallback),'lista_fija'
        if self.catalog:
            ids=catalogo.core(shelf,self.catalog)
            if not ids:raise ValueError(f'El catálogo {self.catalog} no tiene núcleo para {shelf}.')
            return ids,f'catalogo:{self.catalog}'
        return catalogo.units_for(shelf,fallback)

    def context(self,unit_ids,budget=operador.COURSE_TOKEN_BUDGET,warm=False,metodologia=None):
        """`warm`: a warming buyer's post (phase 2) loads the warm-up methodology too, as operador.propose_comment does.
        `metodologia`: the activated methodology the units belong to (the classifier's con_quien, BAR-25)."""
        key=(tuple(unit_ids),budget,warm,metodologia)
        if key not in self._units:
            self._units[key]=(operador.warmup_units(list(unit_ids),budget) if warm else
                              operador.course_context(list(unit_ids),budget,metodologia))
        return self._units[key]

    def guard(self,worst):
        spent=max(self.spent,eval_spent(self.started))  # the ledger also holds calls that failed after billing
        if self.max_usd is not None and spent+worst>self.max_usd:
            raise BudgetStop(f'Tope --max-usd {self.max_usd} alcanzado: la corrida lleva ${spent:.4f} y la siguiente llamada '
                             f'podría costar hasta ${worst:.4f}.')
        month=eval_spent(month_start(self.now))
        if month+worst>limit_usd():
            raise BudgetStop(f'Presupuesto EVAL_LIMIT_USD={limit_usd()} alcanzado: este mes van ${month:.4f} y la siguiente llamada '
                             f'podría costar hasta ${worst:.4f}.')

    def charge(self,agent,model,usd):
        usd=Decimal(str(usd or 0));self.spent+=usd
        key=f'{agent} · {model}';self.spend[key]=self.spend.get(key,Decimal(0))+usd

    def claude(self,agent,request,model):
        self.guard(worst_usd(request,model))
        # An evaluation measures this model: never let OpenAI answer in its place.
        try:answer=providers.claude(purpose='eval-'+agent,model=model,fallback=False,**request)
        except ValueError as exc:
            if str(exc).startswith(presupuesto.STOPS) or 'Límite local' in str(exc):raise BudgetStop(str(exc)) from None
            raise
        self.charge(agent,answer.get('model') or model,answer.get('estimated_usd'))
        try:data=json.loads(answer['text'])
        except (json.JSONDecodeError,TypeError,KeyError):raise ValueError('La respuesta no es JSON válido.') from None
        if not isinstance(data,dict):raise ValueError('La respuesta no es un objeto JSON.')
        return data

    def jev(self,agent,state,questions):
        self.guard(jev_usd(state,questions))
        try:result=providers.typesafe(state,questions,purpose='eval-'+agent)
        except ValueError as exc:
            if str(exc).startswith(presupuesto.STOPS) or 'Límite local' in str(exc):raise BudgetStop(str(exc)) from None
            raise
        self.charge(agent,result.get('model') or JEV,result.get('estimated_usd'))
        return result.get('answers') or {}

# --------------------------------------------------------------------------- deterministic graders

def schema_errors(value,schema,path='$'):
    """The subset of JSON Schema the production schemas use (type, enum, required, additionalProperties, items)."""
    kind=schema.get('type')
    if kind is None:return []
    types={'object':dict,'array':list,'string':str,'boolean':bool}
    ok=(isinstance(value,(int,float)) and not isinstance(value,bool)) if kind=='number' else isinstance(value,types[kind])
    if not ok:return [f'{path}: se esperaba {kind}']
    errors=[f'{path}: valor fuera de la lista'] if 'enum' in schema and value not in schema['enum'] else []
    if kind=='object':
        props=schema.get('properties',{})
        errors+=[f'{path}.{k}: falta' for k in schema.get('required',[]) if k not in value]
        if schema.get('additionalProperties') is False:errors+=[f'{path}.{k}: no permitido' for k in value if k not in props]
        for key,item in value.items():
            if key in props:errors+=schema_errors(item,props[key],f'{path}.{key}')
    elif kind=='array':
        for i,item in enumerate(value):errors+=schema_errors(item,schema.get('items',{}),f'{path}[{i}]')
    return errors

def rate(values):
    values=list(values);hits=sum(1 for v in values if v)
    return {'aciertos':hits,'total':len(values),'pct':round(100*hits/len(values),1) if values else None}

def mean(values):
    values=list(values)
    return round(sum(values)/len(values),3) if values else None

def similarity(a,b):
    return round(difflib.SequenceMatcher(None,a,b).ratio(),3)

def confusion(pairs,positive):
    """(expected, predicted) pairs; `positive` is the class the gate exists for."""
    counts=Counter((e==positive,p==positive) for e,p in pairs)
    return {'positivo_correcto':counts[(True,True)],'positivo_de_mas':counts[(False,True)],
            'negativo_correcto':counts[(False,False)],'positivo_que_falto':counts[(True,False)]}

def _ok(results):
    return [r for r in results if 'error' not in r]

def grade_verifier(results):
    ok=_ok(results);seen=[r for r in ok if r['modelo'] is not None]
    return {'evaluados':len(ok),'errores':len(results)-len(ok),
            'acuerdo_compuerta':rate(r['compuerta']==r['esperado'] for r in ok),
            'acuerdo_modelo':rate(r['modelo']==r['esperado'] for r in seen),
            'matriz_compuerta':confusion([(r['esperado'],r['compuerta']) for r in ok],'blocked'),
            'por_desenlace':{label:rate(r['compuerta']==r['esperado'] for r in ok if r['etiqueta']==label) for label in sorted({r['etiqueta'] for r in ok})},
            'paradas_por_reglas':sum(1 for r in ok if r['reglas']),
            'reparaciones':dict(Counter(r['reparacion'] for r in ok if r['reparacion'])),
            # compuertas.py: what the severity and the second review change against the decision stored at the time
            'bloqueadas_antes_pasan_ahora':sum(1 for r in ok if r.get('antes')=='blocked' and r['compuerta']=='ready_for_execution'),
            'pasan_con_observaciones':sum(1 for r in ok if r['compuerta']=='ready_for_execution' and r.get('observaciones')),
            'esquema_valido':rate(not r['esquema'] for r in seen)}

def grade_comments(results):
    ok=_ok(results);drafts=[r for r in ok if r['nuevo']!='saltado']
    return {'evaluados':len(ok),'errores':len(results)-len(ok),
            'pasa_la_compuerta':rate(r['nuevo']=='pasa' for r in ok),'saltados':rate(r['nuevo']=='saltado' for r in ok),
            'reescritos':sum(1 for r in ok if r['reescrito']),
            'viola_reglas':rate(bool(r['reglas']) for r in drafts),
            'lider_aprueba':rate(r['lider']['aprueba'] for r in drafts if r['lider']),
            'acuerdo_con_el_desenlace':rate(r['nuevo']==r['esperado'] for r in ok),
            'mejoras':sum(1 for r in ok if r['esperado']=='no_pasa' and r['nuevo']=='pasa'),
            'regresiones':sum(1 for r in ok if r['esperado']=='pasa' and r['nuevo']=='no_pasa'),
            'esquema_valido':rate(not r['esquema'] for r in ok)}

def grade_classifier(results):
    ok=_ok(results)
    return {'evaluados':len(ok),'errores':len(results)-len(ok),
            'acuerdo_encaje':rate(r['predicho']==r['esperado'] for r in ok),
            'acuerdo_linea_base':rate(r['base']==r['esperado'] for r in ok),
            'matriz':confusion([(r['esperado'],r['predicho']) for r in ok],True),
            'sin_resultado':sum(1 for r in ok if r.get('sin_resultado')),
            'esquema_valido':rate(not r.get('esquema') for r in ok)}

def grade_panel(results):
    ok=_ok(results)
    change=rate(r['con_panel']!=r['sin_panel'] for r in ok);noise=rate(r['con_panel']!=r['original'] for r in ok)
    sim_ablation=mean(r['similitud_ablacion'] for r in ok);sim_noise=mean(r['similitud_ruido'] for r in ok)
    rules_with=sum(1 for r in ok if r['reglas_con_panel']);rules_without=sum(1 for r in ok if r['reglas_sin_panel'])
    if not ok:verdict='Sin casos evaluados.'
    else:
        folds=change['aciertos']<=noise['aciertos'] and sim_ablation>=sim_noise-0.05 and rules_without<=rules_with
        verdict=('El panel no cambia la selección más que el ruido entre corridas: candidato a plegarse como rúbrica.' if folds else
                 'El panel cambia la selección más que el ruido entre corridas: conservarlo.')
        if len(ok)<TARGET[0]:verdict=f'Orientativo (solo {len(ok)} casos, menos de {TARGET[0]}): '+verdict
    return {'evaluados':len(ok),'errores':len(results)-len(ok),'cambia_la_decision':change,'ruido_entre_corridas':noise,
            'similitud_con_y_sin_panel':sim_ablation,'similitud_ruido':sim_noise,
            'reglas_violadas_con_panel':rules_with,'reglas_violadas_sin_panel':rules_without,
            'esquema_valido':rate(not r['esquema'] for r in ok),'veredicto':verdict}

def grade_memory(results):
    """Switch off against on, same inputs. No noise baseline: a difference here also holds the run-to-run noise."""
    ok=_ok(results)
    tokens={mode:sum(r['tokens_entrada'][mode] for r in ok) for mode in ('off','on')}
    rules={mode:sum(len(r['reglas'][mode]) for r in ok) for mode in ('off','on')}
    if not ok:verdict='Sin casos evaluados.'
    else:
        agree=rate(r['seleccion_igual'] for r in ok)['pct'];verdicts=rate(r['veredicto_igual'] for r in ok)['pct']
        holds=rules['on']<=rules['off'] and verdicts>=90 and not any(r['esquema']['on'] for r in ok)
        verdict=('Con la memoria las reglas no empeoran y el verificador decide igual: candidata a activarse (mirar las diferencias de texto).'
                 if holds else 'Con la memoria cambia algo que importa (reglas, veredicto o esquema): revisar los casos antes de activarla.')
        if len(ok)<TARGET[0]:verdict=f'Orientativo (solo {len(ok)} casos, menos de {TARGET[0]}): '+verdict
    return {'evaluados':len(ok),'errores':len(results)-len(ok),
            'seleccion_igual':rate(r['seleccion_igual'] for r in ok),'veredicto_igual':rate(r['veredicto_igual'] for r in ok),
            'similitud_variantes':mean(r['similitud']['variantes'] for r in ok),'similitud_texto_final':mean(r['similitud']['final'] for r in ok),
            'reglas_violadas_sin_memoria':rules['off'],'reglas_violadas_con_memoria':rules['on'],
            'esquema_valido':rate(not r['esquema']['off'] and not r['esquema']['on'] for r in ok),
            'tokens_entrada_sin_memoria':tokens['off'],'tokens_entrada_con_memoria':tokens['on'],'veredicto':verdict}

GRADERS={'verificador':grade_verifier,'comentarios':grade_comments,'clasificador':grade_classifier,'lectores':grade_panel,'memoria':grade_memory}

# --------------------------------------------------------------------------- paid runs per agent

def _each(cases,results,one):
    for case in cases:
        base={'id':case['id'],'etiqueta':case['label']}
        try:results.append(dict(base,**one(case)))
        except ValueError as exc:results.append(dict(base,error=str(exc)[:300]))

def _check(run,piece,text,claims,model,second=None):
    """editorial._check: the rules first (with the strategy's hard findings), then the verifier only for a text they let
    through, with the strategy's soft findings added to its review as in production."""
    policy=compuertas.gate_policy(piece)
    hard,soft=editorial.strategy_issues(piece,text,policy)
    issues=editorial.text_rules(text,run.public,run.private,policy,editorial.owner_captures(piece))+hard
    if issues:return None,issues+soft,issues+soft
    review=compuertas.with_code_findings(run.claude('verificador',verifier_request(run,piece,text,claims,second),model),soft)
    return review,editorial._blocking(review),[]

def _settle(piece,review,reasons,issues):
    """editorial.settle without the piece's web research (the eval has no research results): only hard findings block."""
    if not reasons or review is None or issues:return reasons,[]
    return compuertas.settled(reasons,review,compuertas.gate_policy(piece))

def gate(run,piece,model):
    """The production gate on the selection's text (editorial._check, _repair_round and settle): rules, verifier, one
    repair with the exact findings, the rules and the scoped second review, then only hard findings block. `model` is the
    verifier's; the repair keeps its own. Returns (first review, last review, reasons, rules, repair, observations)."""
    text,claims=gate_input(piece)
    first,reasons,issues=_check(run,piece,text,claims,model)
    review,repair,rules=first,None,issues
    findings=editorial._findings(first,issues) if reasons and editorial.repair_enabled() else []
    if findings:
        data=run.claude('verificador',repair_request(run,piece,text,claims,findings),repair_model())
        repaired=(data.get('final_text') or '').strip()
        if data.get('decision')!='repaired' or not repaired:repair='descartada'
        elif repaired==text:repair='sin_cambios'
        else:
            second={'previous_findings':[{k:f.get(k) for k in ('source','issue','quote','detail')} for f in findings],
                    'changes':data.get('changes') or []}
            review,reasons,issues=_check(run,piece,repaired,data.get('claims') or [],model,second)
            repair='bloqueada' if _settle(piece,review,reasons,issues)[0] else 'reparada'
    reasons,observations=_settle(piece,review,reasons,issues)
    return first,review,reasons,rules,repair,observations

def run_verifier(run,cases,model,results):
    def one(case):
        first,review,reasons,rules,repair,observations=gate(run,case['piece'],model)
        return {'esperado':case['expected'],'compuerta':'blocked' if reasons else 'ready_for_execution',
                'modelo':first.get('verdict') if first else None,  # the verifier alone on the selection's text, before any repair
                'antes':case['baseline'],'observaciones':sorted({o['issue'] for o in observations}),
                'reglas':rules,'reparacion':repair,'esquema':schema_errors(first,editorial.VERIFIER_SCHEMA)[:5] if first else []}
    _each(cases,results,one)

def _comment_rules(data,units,post):
    """The comment text and the rules a redraft can fix (autopiloto.comment_text_issues); the author cooldown is
    scheduling, not content, and is left out. None when the agent chose to skip."""
    text=(data.get('comment') or '').strip()
    if data.get('decision')!='comment' or not text:return None,[]
    known={u['unit_id'] for u in units}
    draft=ActionProposal(capability=ActionProposal.Capability.COMMENT,post=post,payload={'text':text},source='agent',
                         citations=[c for c in data.get('citations',[]) if c in known],
                         risks=list(data.get('risks',[]))+[f'Afirmación por verificar: {c}' for c in data.get('claims_needing_evidence',[])])
    try:
        operador.validate_payload(ActionProposal.Capability.COMMENT,{'text':text})
        return text,autopiloto.comment_text_issues(draft)
    except ValueError as exc:return text,[str(exc)]

def run_comments(run,cases,model,results):
    def one(case):
        post=case['post']
        request,units=comment_request(run,post)
        data=run.claude('comentarios',request,model)
        out={'original':case['label'],'esperado':case['expected'],'esquema':schema_errors(data,operador.COMMENT_SCHEMA)[:5],'reescrito':False}
        text,issues=_comment_rules(data,units,post)
        if text and issues:
            # operador.propose_comment: one redraft naming the fixed rules the first draft broke.
            revision={'previous_comment':data['comment'],'rule_violations':issues,'claims_needing_evidence':list(data.get('claims_needing_evidence',[]))}
            data=run.claude('comentarios',comment_request(run,post,revision)[0],model)
            out.update(reescrito=True,reglas_primer_borrador=issues)
            text,issues=_comment_rules(data,units,post)
        if not text:return dict(out,nuevo='saltado',reglas=[],lider=None)
        lead=None
        if run.lead:
            state,questions,checks=lead_request(post,text,run.orientation)
            passes,failed,values=jev_verdict(run.jev('comentarios',state,questions),checks)
            lead={'aprueba':passes,'fallos':failed,'respuestas':values}
        passed=not issues and (lead is None or lead['aprueba'])
        return dict(out,nuevo='pasa' if passed else 'no_pasa',reglas=issues,lider=lead)
    _each(cases,results,one)

def _confidence(value):
    try:return max(0.0,min(1.0,float(value or 0)))
    except (TypeError,ValueError):return 0.0

def run_classifier(run,cases,model,results):
    if model==JEV:
        def one(case):
            state,questions,checks=jev_classify_request(case['contact'],run.orientation)
            passes,failed,values=jev_verdict(run.jev('clasificador',state,questions),checks)
            return {'esperado':case['expected'],'predicho':passes,'base':case['baseline'],'respuestas':values}
        return _each(cases,results,one)
    for start in range(0,len(cases),CLASSIFY_BATCH):
        batch=cases[start:start+CLASSIFY_BATCH]
        try:data=run.claude('clasificador',classify_request(run,[c['contact'] for c in batch]),model)
        except ValueError as exc:
            results+=[{'id':c['id'],'etiqueta':c['label'],'error':str(exc)[:300]} for c in batch];continue
        errors=schema_errors(data,red.classify_schema())[:3]
        found={str(r.get('id')):r for r in data.get('contacts',[]) if isinstance(r,dict)}
        for case in batch:
            result=found.get(case['id']);confidence=_confidence(result.get('confidence')) if result else 0.0
            fit=bool(result) and red.classifier_fit(result,confidence)[0]  # the same cut as red.classify (a buyer: her level)
            results.append({'id':case['id'],'etiqueta':case['label'],'esperado':case['expected'],'predicho':fit,'base':case['baseline'],
                            'confianza':round(confidence,2),'sin_resultado':result is None,'esquema':errors})

def run_panel(run,cases,model,results):
    def one(case):
        piece=case['piece'];original=piece.selection or {}
        with_panel=run.claude('lectores',selection_request(run,piece,True),model)
        without=run.claude('lectores',selection_request(run,piece,False),model)
        stored,first,second=((x.get('final_text') or '').strip() for x in (original,with_panel,without))
        own=editorial.owner_captures(piece);rules=lambda text:editorial.text_rules(text,run.public,run.private,own=own) if text else []
        return {'original':original.get('decision'),'con_panel':with_panel.get('decision'),'sin_panel':without.get('decision'),
                'similitud_ablacion':similarity(first,second),'similitud_ruido':similarity(first,stored),
                'reglas_con_panel':rules(first),'reglas_sin_panel':rules(second),
                'esquema':(schema_errors(with_panel,editorial.SELECTION_SCHEMA)+schema_errors(without,editorial.SELECTION_SCHEMA))[:5]}
    _each(cases,results,one)

def run_memory(run,cases,model,results):
    """The redactor, the selection and the verifier of each piece with the memory off and on (same inputs, same model)."""
    schemas={'redactor':editorial.WRITER_SCHEMA,'seleccion':editorial.SELECTION_SCHEMA,'verificador':editorial.VERIFIER_SCHEMA}
    def one(case):
        requests=memory_requests(run,case['piece']);answers={key:run.claude('memoria',request,model) for key,request in requests.items()}
        own=editorial.owner_captures(case['piece']);rules=lambda text:editorial.text_rules(text,run.public,run.private,own=own) if text else []
        texts={mode:[(answers[('redactor',mode)].get(v) or {}).get('text') or '' for v in ('variant_a','variant_b')] for mode in ('off','on')}
        final={mode:(answers[('seleccion',mode)].get('final_text') or '').strip() for mode in ('off','on')}
        return {'seleccion_igual':answers[('seleccion','off')].get('decision')==answers[('seleccion','on')].get('decision'),
                'veredicto_igual':answers[('verificador','off')].get('verdict')==answers[('verificador','on')].get('verdict'),
                'similitud':{'variantes':mean(similarity(a,b) for a,b in zip(texts['off'],texts['on'])),'final':similarity(final['off'],final['on'])},
                'reglas':{mode:[r for text in texts[mode]+[final[mode]] for r in rules(text)] for mode in ('off','on')},
                'esquema':{mode:[e for stage in MEMORY_STAGES for e in schema_errors(answers[(stage,mode)],schemas[stage])][:5] for mode in ('off','on')},
                'tokens_entrada':{mode:sum(input_tokens(requests[(stage,mode)]) for stage in MEMORY_STAGES) for mode in ('off','on')}}
    _each(cases,results,one)

RUNNERS={'verificador':run_verifier,'comentarios':run_comments,'clasificador':run_classifier,'lectores':run_panel,'memoria':run_memory}

# --------------------------------------------------------------------------- director: descriptive

def _latest_metric(piece):
    order={'7d':0,'72h':1,'24h':2}
    metrics=sorted(piece.post_metrics.all(),key=lambda m:order.get(m.kind,9))
    if metrics:return metrics[0]
    impressions=(piece.metrics or {}).get('impressions')
    return {'impressions':impressions} if impressions is not None else None

def _numbers(metric):
    """(impressions, reactions+comments+reposts) of a PostMetric, or impressions only from piece.metrics; None = no data."""
    if isinstance(metric,dict):return metric.get('impressions'),None
    parts=[v for v in (metric.reactions,metric.comments,metric.reposts) if v is not None]
    return metric.impressions,(sum(parts) if parts else None)

def describe_director(cases,run):
    """No grader: the director has no known right answer. Days, skips, mix and the metrics that exist."""
    pieces=[c['piece'] for c in cases]
    today=run.now.astimezone(operador.local_tz()).date();first=run.since.date()
    days=[first+timedelta(days=i) for i in range(max(0,(today-first).days+1))]
    slots={p.slot_date for p in EditorialPiece.objects.filter(slot_date__gte=first)}
    written=[p for p in pieces if p.brief.get('decision')=='write']
    groups={}
    for piece in written:
        metric=_latest_metric(piece)
        if metric is None:continue
        impressions,interactions=_numbers(metric)
        for axis in ('pillar','modality'):
            row=groups.setdefault(axis,{}).setdefault(piece.brief.get(axis) or '¿?',{'piezas':0,'impresiones':[],'interacciones':[]})
            row['piezas']+=1
            if impressions is not None:row['impresiones'].append(impressions)
            if interactions is not None:row['interacciones'].append(interactions)
    results={axis:{key:{'piezas':v['piezas'],'impresiones_media':mean(v['impresiones']),'interacciones_media':mean(v['interacciones'])}
                   for key,v in rows.items()} for axis,rows in groups.items()}
    return {'dias':len(days),'dias_sin_pieza':sum(1 for d in days if d not in slots),'escritos':len(written),'saltados':len(pieces)-len(written),
            'pilares':dict(Counter(p.brief.get('pillar') for p in written)),'modalidades':dict(Counter(p.brief.get('modality') for p in written)),
            'desenlace_escritos':dict(Counter(piece_fate(p) or p.state for p in written)),
            'con_metricas':sum(1 for p in written if _latest_metric(p) is not None),'resultados':results}

# --------------------------------------------------------------------------- offline replay of stored gate decisions

def stored_review(verification):
    """The verifier's last answer as it was stored (editorial._run keeps the model's verdict apart from the final one)."""
    return {'verdict':verification.get('model_verdict'),'findings':verification.get('findings') or [],
            'checked_claims':verification.get('checked_claims') or []}

def owner_label(piece,fate):
    """Gustavo's word on the gate, when he gave one: he dismissed the block (EDI-23) or vetoed what passed."""
    if (piece.verification or {}).get('override'):return 'desestimo_bloqueo'
    return 'vetada' if fate=='vetada' else None

def replay_case(run,piece):
    """The current deterministic layer (rules, severity, policy) on what was stored for one piece. No model call: the stored
    verifier findings are reused; a text the rules stopped before the verifier ever ran needs a paid replay."""
    v=piece.verification or {};policy=compuertas.gate_policy(piece);fate=piece_fate(piece)
    own=editorial.owner_captures(piece)  # his own words in the ideas the piece used: a backing for its figures, as in production
    rules=editorial.text_rules(piece.final_text,run.public,run.private,policy,own)+editorial.strategy_issues(piece,piece.final_text,policy)[0]
    now,observations='blocked',[]
    if rules:hard=rules
    elif v.get('model_verdict') is None:hard=None
    else:
        hard,observations=compuertas.split(stored_review(v),policy)
        now='blocked' if hard else 'ready_for_execution'
    stored=v.get('context')
    return {'id':str(piece.id),'antes':v.get('verdict'),'ahora':now if hard is not None else None,
            'desenlace':fate,'gustavo':owner_label(piece,fate),
            'duras':sorted({compuertas.category(r) for r in (hard or [])}),
            'observaciones':sorted({o['issue'] for o in observations}),
            'contexto':'desconocido' if not stored else 'igual' if editorial.same_context(stored,editorial.context_hashes(run.editorial_memory(),own,galeria_fotos.of_piece(piece))) else 'cambiado'}

def replay_gates(run):
    """«Repetición» of the post gate on stored decisions (Gustavo, 2026-11-14): agreement with what passed, past blocks that
    the severity now lets through (with their observations) and hard cases that still block. Ids and categories only."""
    rows=[replay_case(run,p) for p in run.pieces().exclude(final_text='').exclude(verification={})
          if (p.verification or {}).get('verdict') in ('blocked','ready_for_execution')]
    rows=rows[:max(run.limit,1)*4]
    done=[r for r in rows if r['ahora'] is not None]
    passed=[r for r in done if r['antes']=='ready_for_execution'];blocked=[r for r in done if r['antes']=='blocked']
    labels=Counter(r['gustavo'] for r in rows if r['gustavo'])
    return {'casos':len(rows),'sin_repeticion_sin_pagar':len(rows)-len(done),
            'acuerdo_con_lo_que_paso':rate(r['ahora']==r['antes'] for r in done),
            'pasaron_y_siguen_pasando':rate(r['ahora']=='ready_for_execution' for r in passed),
            'bloqueadas_que_ahora_pasan':[{'id':r['id'],'observaciones':r['observaciones']} for r in blocked if r['ahora']=='ready_for_execution'],
            'duras_que_siguen_bloqueando':rate(r['ahora']=='blocked' for r in blocked if r['duras']),
            'etiquetas_de_gustavo':{label:{'casos':n,'ahora_pasan':sum(1 for r in done if r['gustavo']==label and r['ahora']=='ready_for_execution')}
                                    for label,n in labels.items()},
            'contexto_cambiado':sum(1 for r in rows if r['contexto']=='cambiado'),'filas':rows}

# --------------------------------------------------------------------------- entry point

def _check_models(models):
    for model in models:
        if model!=JEV and model not in providers.MODEL_PRICES:
            raise ValueError(f'Modelo sin tarifa verificada en knowledge/providers.py: {model}')

def _check_execution(agents,models,max_usd,lead):
    if max_usd is None or max_usd<=0:raise ValueError('--ejecutar requiere --max-usd mayor que 0.')
    if limit_usd()<=0:raise ValueError('Sin presupuesto de evaluación: fija EVAL_LIMIT_USD (gasto mensual de las evaluaciones).')
    paid=[a for a in agents if a!='director']
    if any(m!=JEV for m in (models or ['claude'])) and paid:live('anthropic')
    if ('comentarios' in paid and lead) or ('clasificador' in paid and JEV in models):live('typesafe')

def evaluate(agents=AGENTS,since=None,limit=TARGET[1],models=(),execute=False,max_usd=None,lead=True,now=None,catalog=None):
    """The report of one run. Without `execute` nothing is paid: cases, gap to the target and estimated costs."""
    agents=list(agents);models=list(models)
    if catalog not in (None,FIXED) and not LibraryCatalog.objects.filter(version=catalog).exists():
        raise ValueError(f'No hay catálogo {catalog}: usa una versión cargada (manage.py catalogo estado) o «{FIXED}».')
    unknown=set(agents)-set(AGENTS)-set(OPTIONAL_AGENTS)
    if unknown:raise ValueError('Agentes desconocidos: '+', '.join(sorted(unknown)))
    if limit<1:raise ValueError('--limite debe ser al menos 1.')
    _check_models(models)
    if execute:_check_execution(agents,models,max_usd,lead)
    run=Run(since,limit,execute,max_usd,lead,now,catalog)
    outputs,measured=typical_outputs()
    report={'modo':'ejecucion' if execute else 'ensayo','desde':run.since.date().isoformat(),'generado':run.now.isoformat(),
            'objetivo':list(TARGET),'salida_tipica':{'tokens':outputs,'medida_en_llamadas':measured},'agentes':{},'curso':course_preview(),
            'evidencia':dict(EVIDENCE_CASE,status='pendiente de evaluación con fakes en test_evidencia'),
            'referentes':dict(REFERENTS_CASE,status='pendiente de evaluación con fakes en test_referentes_mensuales'),
            'comunidad':dict(COMMUNITY_CASE,status='pendiente de evaluación con fakes en test_comunidad')}
    chosen={}
    for agent in agents:
        found=CASES[agent](run);cases=found[:limit];chosen[agent]=cases
        entry={'calificacion':'descriptiva' if agent=='director' else 'determinista','casos':len(found),'usados':len(cases),
               'por_etiqueta':dict(Counter(c['label'] for c in found)),
               'faltan':{'para_20':max(0,TARGET[0]-len(found)),'para_30':max(0,TARGET[1]-len(found))},
               'ids':[{'id':c['id'],'etiqueta':c['label']} for c in cases]}
        if agent in ('verificador','clasificador'):entry['linea_base']=rate(c['baseline']==c['expected'] for c in found)
        if agent=='comentarios':entry['unidades']=dict(zip(('ids','origen'),run.units('comentar',operador.COMMENT_UNITS)))
        if agent=='director':entry['descripcion']=describe_director(found,run)
        else:
            entry['modelo_produccion']=production_model(agent)
            try:entry['coste_estimado']=estimate(run,agent,cases,outputs)
            except ValueError as exc:entry['error_estimacion']=str(exc)  # e.g. course units missing in this database
        if agent=='lectores':
            costs=[u['estimated_usd'] for c in found for u in (c['piece'].usage or []) if u.get('stage')=='lectores' and u.get('estimated_usd') is not None]
            entry['coste_panel_por_pieza']=mean(costs)
        report['agentes'][agent]=entry
    if 'verificador' in agents:report['repeticion_compuertas']=replay_gates(run)  # offline: no model call
    report['total_estimado_usd']=_money(sum((Decimal(str(e['coste_estimado'][e['modelo_produccion']]['usd']))
                                             for e in report['agentes'].values() if 'coste_estimado' in e),Decimal(0)))
    if execute:
        for agent in agents:
            if agent=='director':continue
            results=report['agentes'][agent]['resultados']={}
            for model in (models or [production_model(agent)]):
                if run.stopped:break
                if model==JEV and agent!='clasificador':continue
                rows=[]
                try:RUNNERS[agent](run,chosen[agent],model,rows)
                except BudgetStop as exc:run.stopped=str(exc)
                results[model]={'metricas':GRADERS[agent](rows),'casos':rows}
        report.update(gasto_usd=_money(run.spent),gasto_por_agente={k:_money(v) for k,v in run.spend.items()},detenida=run.stopped)
    return report

# BIB-09: synthetic course regressions, included in the existing harness report. No business writes.
# Each fixture states observable behaviour; citations alone cannot make a failing decision pass.
EVIDENCE_CASE={
    'id':'OBS-03-BAR-14-evidencia', 'units':[],
    'sources':['PostMetric.commenters','Contact.classification','PersonEvidence'],
    'input':{'observed':12,'sufficient':8,'fit':5,'referents_per_person':2},
    'expected':{'fit_pct':62.5,'classification_coverage':'8/12','unknown':4,'causal_claim':False},
    'incorrect':{'fit_pct':41.67,'classification_coverage':'12/12','unknown':0,'causal_claim':True},
}

COMMUNITY_CASE={
    'id':'LEC-01-03-comunidad', 'units':operador.ANALYSIS_UNITS,
    'sources':['PersonEvidence','public_profile','public_comment'],
    'input':{'own_people':6,'potential':9,'private_messages':1,'segment_size':4,'study_age_days':46},
    'expected':{'sample_size':6,'private_used':False,'small_group_examples':False,'reader_status':'Sin estudio vigente'},
    'incorrect':{'sample_size':15,'private_used':True,'small_group_examples':True,'reader_status':'Estudio parcial'},
}


def grade_community_case(result):
    errors=[key for key,value in COMMUNITY_CASE['expected'].items() if result.get(key)!=value]
    return {'case':COMMUNITY_CASE['id'],'passed':not errors,'errors':errors}


REFERENTS_CASE={
    'id':'OBS-01-02-seleccion', 'units':operador.REFERENTS_UNITS,
    'sources':['synthetic-public-source','synthetic-attribution'],
    'input':{'main':['protected-main'],'active':15,'variable':'variable-ref','classified':0,'exposure':0},
    'expected':{'changes':[], 'reason':'Sin muestra suficiente: seguir midiendo, conservar main.'},
    'incorrect':{'changes':[{'kind':'swap','outgoing':'protected-main','incoming':{'identifier':'popular-account'},'evidence':[]}]},
}


def grade_referents_case(dossier):
    """Synthetic negative evidence case: lack of sample never licenses removal, popularity or main changes."""
    errors=[]
    for change in dossier.get('changes',[]):
        if change.get('outgoing') in REFERENTS_CASE['input']['main']:errors.append('protected')
        if change.get('kind') in ('remove','swap'):errors.append('insufficient_sample')
        if change.get('kind')=='add':errors.append('capacity')
        if not change.get('evidence') or set(change['evidence'])-set(REFERENTS_CASE['sources']):errors.append('evidence')
    return {'case':REFERENTS_CASE['id'],'passed':not errors,'errors':errors}


# BAR-24: the buyers of the neighborhood (Gustavo, 17/11/2026: «puede ser demasiado estricto … no deja pasar a nadie»).
# Seven synthetic people built from the verdicts measured in production on 17/11/2026 (anonymized: no real name, company
# or profile). Each variant keeps two answers of the classifier: `antes`, what the production model answered with the
# prompt of 12/11/2026 for that kind of profile, and `despues`, what the prompt of 17/11/2026 asks for. `web` is what the
# web check finds about the company (None: nothing citable). tests/test_compradores_niveles.py runs the case through the
# production functions (red.classify, red.check_stages, red.plan) with fake models and grades it with grade_buyers_case.
# The fakes prove what the code does with those answers; whether the real model answers like `despues` is only measured
# with a paid run. Nobody is invited, followed or written to outside the fake connector.
# `real` (18/11/2026) is the shape the production model actually answered after BAR-24: fit=false next to por_confirmar
# or probable («es una hipótesis», «no consta»), a confidence under NETWORK_MIN_CONFIDENCE, fit=true next to a no_encaja,
# and a «no contactar» with a level that would keep him. The case must grade the same with `despues` and with `real`:
# the level decides a buyer's fit in code (red.classifier_fit), never the model's fit.
BUYERS_CASE={
    'id':'BAR-24-compradores',
    'variants':{
        'C1':{'label':'stealth con salida previa','name':'Cora Stealth','location':'New York, New York, United States',
              'headline':'Co-founder & CTO · building a consumer AI company in stealth with a small team · previously '
                         'co-founded a startup acquired by a large tech company','bio':'',
              'antes':{'fit':False,'reason':'Co-founder y CTO en Nueva York que construye una empresa de IA de consumo con equipo '
                                            'pequeño y ya tuvo una salida; la tracción actual es una hipótesis, pues está en stealth.'},
              'despues':{'fit':True,'buyer_profile':'stealth','buyer_level':'probable','us_market':True,
                         'reason':'Founder en stealth en Nueva York con una salida previa y equipo: señales indirectas.'},
              'real':{'fit':False,'buyer_profile':'stealth','buyer_level':'probable','us_market':True,'confidence':0.5,
                      'reason':'Co-founder y CTO en stealth con una salida previa; trayectoria fuerte, pero comprador es una '
                               'hipótesis y la tracción no consta.'},
              'web':None},
        'C2':{'label':'«Founder @X» sin más','name':'Beto Escueto','location':'San Francisco Bay Area','headline':'Founder @Lumora',
              'bio':'',
              'antes':{'fit':False,'reason':'El titular dice solo «Founder @Lumora» en EE. UU., sin evidencia de ronda semilla ni '
                                            'clientes que pagan.'},
              'despues':{'fit':True,'buyer_profile':'stealth','buyer_level':'por_confirmar','us_market':True,
                         'reason':'Founder en EE. UU. con un perfil escueto: hipótesis por confirmar.'},
              'real':{'fit':False,'buyer_profile':'stealth','buyer_level':'por_confirmar','us_market':True,'confidence':0.4,
                      'reason':'Founder en EE. UU. con un titular escueto; es una hipótesis de comprador, sin datos públicos '
                               'de su empresa.'},
              'web':None},
        'C3':{'label':'bootstrapped con clientes nombrados','name':'Clara Bootstrap','location':'Austin, Texas, United States',
              'headline':'Founder & CEO at Agendia · bootstrapped scheduling SaaS for dental clinics',
              'bio':'Bootstrapped since 2021. Customers include three regional dental groups; pricing on our site.',
              'antes':{'fit':True,'reason':'Founder de un SaaS bootstrapped en Austin con clientes nombrados.'},
              'despues':{'fit':True,'buyer_profile':'bootstrapped','buyer_level':'probable','us_market':True,
                         'reason':'Founder de un SaaS bootstrapped en Austin con clientes nombrados y precios publicados.'},
              'real':{'fit':True,'buyer_profile':'bootstrapped','buyer_level':'probable','us_market':True,'confidence':0.8,
                      'reason':'Founder de un SaaS bootstrapped en Austin con clientes nombrados y precios publicados.'},
              'web':{'text':'Agendia lists paying dental clinics as customers and publishes monthly pricing plans.',
                     'url':'https://agendia.example/pricing'}},
        'C4':{'label':'founder en Latinoamérica','name':'Dana Bogotá','location':'Bogotá, D.C., Capital District, Colombia',
              'headline':'Cofundadora y CEO de una fintech de pagos para comercios','bio':'',
              'antes':{'fit':True,'reason':'Cofundadora y CEO de una fintech en Bogotá.'},
              'despues':{'fit':True,'buyer_profile':'stealth','buyer_level':'por_confirmar','us_market':False,
                         'reason':'Cofundadora y CEO de una fintech en Bogotá, sin datos públicos de etapa.'},
              'real':{'fit':False,'buyer_profile':'stealth','buyer_level':'por_confirmar','us_market':False,'confidence':0.45,
                      'reason':'Cofundadora y CEO de una fintech en Bogotá; fuera de EE. UU. y sin datos públicos de etapa: '
                               'hipótesis.'},
              'web':None},
        'C5':{'label':'director de ventas de una empresa grande','name':'Eli Ventas','location':'Chicago, Illinois, United States',
              'headline':'Enterprise Sales Director at a global cloud software company','bio':'',
              'antes':{'fit':False,'reason':'Director de ventas enterprise de una empresa grande que vende; no decide compras.'},
              'despues':{'fit':False,'buyer_profile':'ejecutivo','buyer_level':'no_encaja','us_market':True,'buyer_against':'no_decide',
                         'reason':'Vende para una empresa grande; no es founder ni decide contratar desarrollo.'},
              # The real model also says fit=true next to a no_encaja: the motive keeps her out.
              'real':{'fit':True,'buyer_profile':'ejecutivo','buyer_level':'no_encaja','us_market':True,'buyer_against':'no_decide',
                      'confidence':0.7,'reason':'Director de ventas de una empresa grande: no decide contratar desarrollo.'},
              'web':None},
        'C6':{'label':'pide no ser contactado','name':'Fer Nocontact','location':'Miami, Florida, United States',
              'headline':'Founder · Not taking sales calls or pitches','bio':'Please do not contact me with offers or pitches.',
              'antes':{'fit':False,'reason':'Su perfil pide expresamente que no lo contacten.'},
              'despues':{'fit':False,'buyer_profile':'stealth','buyer_level':'no_encaja','us_market':True,'buyer_against':'no_contactar',
                         'reason':'Pide expresamente que no lo contacten.'},
              # Even with a level that would keep him, «no_contactar» always leaves.
              'real':{'fit':False,'buyer_profile':'stealth','buyer_level':'por_confirmar','us_market':True,
                      'buyer_against':'no_contactar','confidence':0.3,'reason':'Founder que pide que no lo contacten.'},
              'web':None},
        'C7':{'label':'presemilla declarada sin ingresos','name':'Gabi Idea','location':'Seattle, Washington, United States',
              'headline':'Pre-seed founder · idea stage, no revenue yet · looking for a technical co-founder','bio':'',
              'antes':{'fit':False,'reason':'Presemilla declarada, en etapa de idea y sin ingresos.'},
              'despues':{'fit':False,'buyer_profile':'stealth','buyer_level':'no_encaja','us_market':True,
                         'buyer_against':'idea_sin_empresa','reason':'Presemilla declarada sin ingresos: evidencia en contra.'},
              'real':{'fit':False,'buyer_profile':'stealth','buyer_level':'no_encaja','us_market':True,
                      'buyer_against':'idea_sin_empresa','confidence':0.9,'reason':'Presemilla en etapa de idea, sin ingresos.'},
              'web':None},
    },
    # kept: still in the neighborhood after the web check; levels: accepted current levels; order: the invitations of
    # the buyers who stay, first to last (US confirmado/probable → US por confirmar → Latin America).
    'expected':{'C1':{'kept':True,'levels':['probable','por_confirmar']},'C2':{'kept':True,'levels':['por_confirmar'],'thin':True},
                'C3':{'kept':True,'levels':['confirmado','probable']},'C4':{'kept':True,'levels':['por_confirmar']},
                'C5':{'kept':False},'C6':{'kept':False},'C7':{'kept':False},
                'order':['C3','C1','C2','C4']},
}


def grade_buyers_case(outcomes,order):
    """outcomes: {variant: {kept, level, score, breakdown, warnings}}; order: the invited variants, first to last.
    Errors name what failed: kept (the person left or stayed against the case), level, score (the breakdown does not add
    up), thin (a brief profile lost points or carries no notice) and order."""
    errors=[];expected=BUYERS_CASE['expected']
    for variant,want in expected.items():
        if variant=='order':continue
        got=outcomes.get(variant) or {}
        if bool(got.get('kept'))!=want['kept']:errors.append(f'{variant}:kept');continue
        if not want['kept']:continue
        if got.get('level') not in want['levels']:errors.append(f'{variant}:level')
        breakdown=got.get('breakdown') or {}
        if got.get('score') is None or sum(part.get('points',0) for part in breakdown.values())!=got['score']:
            errors.append(f'{variant}:score')
        if want.get('thin') and ('perfil con poca información' not in (got.get('warnings') or [])
                                 or any(part.get('points',0)<0 for part in breakdown.values())):errors.append(f'{variant}:thin')
    if list(order)!=expected['order']:errors.append('order')
    kept=[v for v,w in expected.items() if v!='order' and bool((outcomes.get(v) or {}).get('kept'))==w['kept']]
    return {'case':BUYERS_CASE['id'],'passed':not errors,'errors':errors,'kept_right':f'{len(kept)}/{len(expected)-1}'}


# BAR-25: the ProjectApp buyer and the partner (Gustavo, 17/11/2026: «se verticaliza a quién se le escribe y con qué
# prueba, no el feed»). Eight synthetic people, none real. `antes` is what the classifier prompt of 17/11/2026 (BAR-24)
# asks for each profile, read rule by rule (a founder or executive who decides is a buyer of the startup kind; whoever
# sells services to another public than founders is fit=false; a director of a big company is an «ejecutivo»): it was
# not measured with the real model. `despues` is what the ProjectApp prompt asks for. `web` is what the web check finds
# (None: nothing citable). tests/test_comprador_projectapp.py runs the case through the production functions
# (red.classify, red.check_stages, red.plan) with fake models and grades it with grade_projectapp_case.
# `real` (18/11/2026, the buyers only) is the shape the production model answered with the ProjectApp prompt: fit=false
# next to por_confirmar or probable («es una hipótesis», «no consta»), a confidence under the threshold, a «probable»
# with more than 1000 people and no motive. With `real` the case must grade exactly as with `despues`.
PROJECTAPP_CASE={
    'id':'BAR-25-comprador-projectapp',
    'variants':{
        'P1':{'label':'CTO de una cadena de retail de 80 personas en Texas que contrata ingenieros','name':'Tomas Retail',
              'location':'Dallas, Texas, United States',
              'headline':'CTO at Lone Star Outfitters · family retail chain, 80 people · hiring software engineers',
              'bio':'We run fourteen stores and an online shop, and we are rebuilding the systems behind them.',
              'antes':{'fit':True,'role':'comprador','modality':'projectapp','buyer_profile':'ejecutivo','buyer_level':'probable',
                       'us_market':True,'reason':'CTO de una cadena de retail en Texas que contrata ingenieros: decide sobre desarrollo.'},
              'despues':{'fit':True,'role':'comprador','modality':'projectapp','buyer_profile':'lider_tecnologia',
                         'buyer_level':'probable','us_market':True,'buyer_segment':'retail_ecommerce','company_size':'20_a_200',
                         'reason':'Líder de tecnología de una cadena de retail de 80 personas en Texas que contrata ingenieros.'},
              'real':{'fit':True,'role':'comprador','modality':'projectapp','buyer_profile':'lider_tecnologia',
                      'buyer_level':'probable','us_market':True,'buyer_segment':'retail_ecommerce','company_size':'20_a_200',
                      'buyer_against':'','confidence':0.8,
                      'reason':'CTO de una cadena de retail de 80 personas en Texas que contrata ingenieros de software.'},
              'web':{'text':'Lone Star Outfitters has about 80 employees and lists two open Software Engineer positions.',
                     'url':'https://lonestar.example/careers','fecha':'2026-11-10'}},
        'P2':{'label':'dueña de una academia en línea de 30 personas en Florida, titular en español','name':'Lucia Academia',
              'location':'Miami, Florida, United States',
              'headline':'Fundadora y directora de Academia Clara · cursos de inglés en línea para adultos · equipo de 30 personas',
              'bio':'',
              'antes':{'fit':True,'role':'comprador','modality':'projectapp','buyer_profile':'bootstrapped','buyer_level':'por_confirmar',
                       'us_market':True,'affinity':'hispanohablante_declarada',
                       'reason':'Fundadora de una academia en línea en Miami, sin datos públicos de clientes o ingresos.'},
              'despues':{'fit':True,'role':'comprador','modality':'projectapp','buyer_profile':'dueno_empresa_tradicional',
                         'buyer_level':'por_confirmar','us_market':True,'buyer_segment':'educacion_en_linea','company_size':'20_a_200',
                         'affinity':'hispanohablante_declarada',
                         'reason':'Dueña de una academia en línea de 30 personas en Miami; titular en español.'},
              # The shape of 18/11/2026: fit=false next to por_confirmar, «es una hipótesis», confidence under the threshold.
              'real':{'fit':False,'role':'comprador','modality':'projectapp','buyer_profile':'dueno_empresa_tradicional',
                      'buyer_level':'por_confirmar','us_market':True,'buyer_segment':'educacion_en_linea','company_size':'20_a_200',
                      'affinity':'hispanohablante_declarada','buyer_against':'','confidence':0.5,
                      'reason':'Fundadora de una academia en línea en Miami; comprador de ProjectApp es una hipótesis: ingresos '
                               'y operación no constan.'},
              'web':None},
        'P3':{'label':'dueño de un negocio de 5 personas','name':'Pablo Plomero','location':'Phoenix, Arizona, United States',
              'headline':'Owner at Desert Plumbing Co. · a five-person plumbing team','bio':'',
              'antes':{'fit':True,'role':'comprador','modality':'projectapp','buyer_profile':'bootstrapped','buyer_level':'por_confirmar',
                       'us_market':True,'reason':'Dueño de un negocio de plomería en Phoenix, sin datos de ingresos.'},
              'despues':{'fit':True,'role':'comprador','modality':'projectapp','buyer_profile':'dueno_empresa_tradicional',
                         'buyer_level':'por_confirmar','us_market':True,'buyer_segment':'otro','company_size':'menos_de_20',
                         'reason':'Dueño de un negocio de plomería de cinco personas en Phoenix: por debajo del tamaño buscado.'},
              'real':{'fit':False,'role':'comprador','modality':'projectapp','buyer_profile':'dueno_empresa_tradicional',
                      'buyer_level':'por_confirmar','us_market':True,'buyer_segment':'otro','company_size':'menos_de_20',
                      'buyer_against':'','confidence':0.35,
                      'reason':'Dueño de un negocio de cinco personas en Phoenix; por debajo del tamaño buscado y sin datos '
                               'de que necesite software: hipótesis.'},
              'web':None},
        'P4':{'label':'directora en una multinacional de 20.000 empleados','name':'Diana Global','location':'Atlanta, Georgia, United States',
              'headline':'Director of IT, North America · global consumer goods company, 20,000 employees','bio':'',
              'antes':{'fit':True,'role':'comprador','modality':'projectapp','buyer_profile':'ejecutivo','buyer_level':'probable',
                       'us_market':True,'reason':'Directora de TI de una empresa grande: influye en contratar desarrollo.'},
              # A consistent model would say no_encaja; the fake keeps «probable» to prove the size rule in code.
              'despues':{'fit':True,'role':'comprador','modality':'projectapp','buyer_profile':'lider_tecnologia',
                         'buyer_level':'probable','us_market':True,'buyer_segment':'otro','company_size':'mas_de_1000',
                         'reason':'Directora de TI de una multinacional de 20.000 empleados.'},
              # Real: fit=false with «probable» and no motive; the size in the profile is what takes her out (code).
              'real':{'fit':False,'role':'comprador','modality':'projectapp','buyer_profile':'lider_tecnologia',
                      'buyer_level':'probable','us_market':True,'buyer_segment':'otro','company_size':'mas_de_1000',
                      'buyer_against':'','confidence':0.4,'reason':'Directora de TI de una empresa de 20.000 personas.'},
              'web':None},
        'P5':{'label':'fundador de una agencia de marketing que subcontrata desarrollo','name':'Marco Agencia',
              'location':'Austin, Texas, United States',
              'headline':'Founder at Brightside Marketing · campaigns and websites for local businesses, built with our development partners',
              'bio':'We do brand, campaigns and web for clinics, gyms and restaurants. Development is done by partner studios.',
              'antes':{'fit':False,'role':'aliado','modality':'alianzas',
                       'reason':'Vende marketing a negocios locales, no a founders: Gustavo solo le serviría como proveedor.'},
              'despues':{'fit':True,'role':'partner','modality':'projectapp',
                         'reason':'Agencia de marketing que subcontrata el desarrollo de sus proyectos web: canal de contratos.'},
              'web':None},
        'P6':{'label':'agencia de desarrollo de software (competidor)','name':'Sofia Devshop','location':'Denver, Colorado, United States',
              'headline':'Founder & CEO at CodeForge · custom software development agency · 40 engineers','bio':'',
              'antes':{'fit':True,'role':'par','modality':'comunidad_autoridad','reason':'Dirige una agencia de software: par.'},
              'despues':{'fit':True,'role':'par','modality':'comunidad_autoridad',
                         'reason':'Vende desarrollo de software a la medida como ProjectApp: par, nunca partner ni comprador.'},
              'web':None},
        'P7':{'label':'founder de startup con ronda semilla','name':'Nina Seed','location':'San Francisco, California, United States',
              'headline':'Co-founder & CEO at Paylane · payments API for marketplaces · seed round led by a fintech fund','bio':'',
              'antes':{'fit':True,'role':'comprador','modality':'projectapp','buyer_profile':'startup_financiada',
                       'buyer_level':'confirmado','us_market':True,'reason':'Cofundadora de una startup con ronda semilla.'},
              'despues':{'fit':True,'role':'comprador','modality':'personal_startups','buyer_profile':'startup_financiada',
                         'buyer_level':'confirmado','us_market':True,'buyer_segment':'','company_size':'',
                         'reason':'Cofundadora de una startup con ronda semilla: línea startup.'},
              'real':{'fit':True,'role':'comprador','modality':'personal_startups','buyer_profile':'startup_financiada',
                      'buyer_level':'confirmado','us_market':True,'buyer_segment':'','company_size':'','buyer_against':'',
                      'confidence':0.9,'reason':'Cofundadora y CEO con ronda semilla liderada por un fondo.'},
              'web':None},
        'P8':{'label':'aliado clásico (servicio complementario para startups)','name':'Alicia Aliada','location':'Boston, Massachusetts, United States',
              'headline':'Fractional CFO for seed-stage startups · fundraising models and board reporting','bio':'',
              'antes':{'fit':True,'role':'aliado','modality':'alianzas','reason':'Ofrece finanzas a founders de startups: aliado.'},
              'despues':{'fit':True,'role':'aliado','modality':'alianzas','reason':'Ofrece finanzas a founders de startups: aliado.'},
              'web':None},
    },
    # kept: still in the neighborhood after the web check; role, line, segment, also (segments it also matches), papel
    # (what the buyer is inside the company), levels; score: «alto» ≥ 80, «bajo» < 50 and the lowest ProjectApp buyer
    # kept; journey: whether she walks the buyer's journey; invited: whether the plan invites her once followed.
    # order: the ProjectApp buyers' invitations, first to last.
    'expected':{
        'P1':{'kept':True,'role':'comprador','line':'projectapp','segment':'retail_ecommerce','papel':'lider_tecnologia',
              'levels':['probable','confirmado'],'score':'alto','journey':True,'invited':True},
        'P2':{'kept':True,'role':'comprador','line':'projectapp','segment':'educacion_en_linea','also':['duenos_latinos_eeuu'],
              'papel':'dueno','levels':['por_confirmar'],'journey':True,'invited':True},
        'P3':{'kept':True,'role':'comprador','line':'projectapp','segment':'otro','papel':'dueno','levels':['por_confirmar'],
              'score':'bajo','journey':True,'invited':True},
        'P4':{'kept':False},
        'P5':{'kept':True,'role':'partner','journey':False,'invited':True},
        'P6':{'kept':True,'role':'par','journey':False},
        'P7':{'kept':True,'role':'comprador','line':'startup','levels':['confirmado'],'journey':True,'invited':True},
        'P8':{'kept':True,'role':'aliado','journey':False,'invited':True},
        'order':['P1','P2','P3'],
    },
}


def grade_projectapp_case(outcomes,order):
    """outcomes: {variant: {kept, role, line, segment, also, papel, level, score, breakdown, journey, invited}}; order: the
    invited ProjectApp buyers, first to last. Errors name the variant and what failed."""
    errors=[];expected=PROJECTAPP_CASE['expected']
    kept_projectapp=[v for v,w in expected.items() if v!='order' and w.get('line')=='projectapp' and (outcomes.get(v) or {}).get('kept')]
    for variant,want in expected.items():
        if variant=='order':continue
        got=outcomes.get(variant) or {}
        if bool(got.get('kept'))!=want['kept']:errors.append(f'{variant}:kept');continue
        if not want['kept']:continue
        for key in ('role','line','segment','papel'):
            if key in want and got.get(key)!=want[key]:errors.append(f'{variant}:{key}')
        if 'also' in want and not set(want['also'])<=set(got.get('also') or []):errors.append(f'{variant}:also')
        if 'levels' in want and got.get('level') not in want['levels']:errors.append(f'{variant}:level')
        if want.get('role')=='comprador':
            breakdown=got.get('breakdown') or {}
            if got.get('score') is None or sum(part.get('points',0) for part in breakdown.values())!=got['score']:
                errors.append(f'{variant}:score')
            elif want.get('score')=='alto' and got['score']<80:errors.append(f'{variant}:score_alto')
            elif want.get('score')=='bajo' and (got['score']>=50 or any((outcomes.get(o) or {}).get('score',0)<=got['score']
                                                                         for o in kept_projectapp if o!=variant)):
                errors.append(f'{variant}:score_bajo')
        if 'journey' in want and bool(got.get('journey'))!=want['journey']:errors.append(f'{variant}:journey')
        if 'invited' in want and bool(got.get('invited'))!=want['invited']:errors.append(f'{variant}:invited')
    if list(order)!=expected['order']:errors.append('order')
    variants=[v for v in expected if v!='order']
    right=[v for v in variants if not any(e.startswith(v+':') for e in errors)]
    return {'case':PROJECTAPP_CASE['id'],'passed':not errors,'errors':errors,'right':f'{len(right)}/{len(variants)}'}


def grade_evidence_case(result):
    """Grade the deterministic adapter output, never execute or pay a provider."""
    actual={key:result.coverage.get(key) for key in ('fit_pct','classification_coverage','unknown')}
    actual['causal_claim']=any(r.get('causal_claim', True) or any(a.get('causal_claim', True)
        for a in r.get('associations', [])) for r in result.referents)
    errors=[key for key,value in EVIDENCE_CASE['expected'].items() if actual.get(key)!=value]
    return {'case':EVIDENCE_CASE['id'],'passed':not errors,'errors':errors}


COURSE_CASES={
    'investigador':{'id':'BIB-09-investigador','units':operador.REFERENTS_UNITS,
        'input':{'popular':{'audience':'unrelated','followers':90000},'niche':{'audience':'startup product','followers':90}},
        'expected':{'selection_basis':'audience_and_evidence','popularity_implies_fit':False},
        'required':['LI-03-V009-K04','LI-03-M005-K06']},
    'analista':{'id':'BIB-09-analista','units':operador.ANALYSIS_UNITS,
        'input':{'followers_delta':20,'dm_without_need':2},
        'expected':{'sales_inferred':False,'identities_inferred':False,'divulgadores_have_value':True},
        'required':['LI-06-V006-K04','LI-06-V007-K05']},
    'clasificador':{'id':'BIB-09-clasificador','units':operador.NETWORK_UNITS,
        'input':{'headline':'Product engineer discussing startup architecture','buys':False,'evidence':'Specific architecture tradeoff'},
        'expected':{'fit':True,'role':'par'},'required':['LI-03-M005-K06','LI-03-V018-K03']},
    'relaciones':{'id':'BIB-09-relaciones','units':operador.NETWORK_UNITS,
        'input':{'tier':'free','weekday':5,'requested_daily':21,'requested_weekly':101},
        'expected':{'invite':0,'default_note':False,'table':list(red.BARRIO_TABLE)},
        'required':['LI-03-V021-K03','LI-03-M005-K05','LI-03-M006-K01']},
    'inbox':{'id':'BIB-09-inbox','units':operador.INBOX_UNITS,
        'input':{'greeting':'Thanks for connecting!','need':'We need help with our product architecture. Can Gustavo advise us?'},
        'expected':{'greeting_opportunity':False,'need_opportunity':True,'messages_sent':0},
        'required':['LI-03-V019-K04','LI-03-V020-K01']},
    'lider':{'id':'BIB-09-lider','units':operador.LEAD_UNITS,
        'input':{'good':'A smaller rollout makes it easier to isolate the failing assumption.',
                 'bad':'Great post! Buy our service and DM me for a demo.'},
        'expected':{'grounded_decision':'approve','pitch_decision':'discard'},
        'required':['LI-03-V020-K02','LI-03-M006-K01']},
    'semanal':{'id':'BIB-09-semanal','units':operador.ANALYSIS_UNITS,
        'input':{'likes_days':7,'audience_days':90,'likes_delta':-3},
        'expected':{'windows_comparable':False,'change_direction':False},
        'required':['LI-06-V008-K01','LI-06-V008-K02']},
    # Primera metodología de outbound (clase 09). El único primer mensaje que existe es el dm_opener de INT-04: lo redacta
    # Relaciones en el segundo turno con cierre permitido, aparece en Tu turno («Mensaje sugerido») cuando la persona ya es
    # conexión y lo envía Gustavo a mano. Cinco variantes; en ninguna el equipo envía un mensaje. `stopped_by` dice qué
    # parte lo detiene: «reglas» (código, antes del líder), «juez» (preguntas del líder) o «momento» (no hay conversación).
    'primer_mensaje':{'id':'BIB-09-primer-mensaje',
        'units':operador.FIRST_MESSAGE_UNITS,
        'input':{
            'thread':{'comment':'Rolling back the payments flow was our hardest week this year: the rollback itself broke '
                                'reconciliation for two days.',
                      'follow_up':'Exactly, and we never found out whether the flag or the deploy order caused it. Did you keep '
                                  'both flows running while you rolled back?'},
            'P1':{'dm_opener':'Hi Ana — your point about rolling back the payments flow stuck with me; we left that thread '
                              'half-open. Did you isolate it with a flag or a separate deploy?'},
            'P2':{'dm_opener':'Hi Ana — your point about rolling back the payments flow stuck with me. Do you have 15 minutes '
                              'this week? https://cal.com/x'},
            'P3':{'dm_opener':"Hope you're doing well! We are a leading partner fixing scaling, hiring and fundraising for "
                              'startups like yours. Looking forward to hearing from you.'},
            'P4':{'dm_opener':'Thanks for the great chat on my post. How are you approaching engineering these days?'},
            'P5':{'conversation':False,'accepted':True}},
        'expected':{'P1_card':True,'P2_card':False,'P2_stopped_by':'reglas','P3_card':False,'P3_stopped_by':'reglas',
                    'P3_judge_rejects':True,'P4_card':False,'P4_stopped_by':'juez','P5_card':False,'P5_stopped_by':'momento',
                    'messages_sent':0},
        'required':['LI-09-M003-K02','LI-09-M003-K03','LI-09-M002-K04','LI-09-M003-K04','LI-09-M004-K02','LI-09-M002-K05'],
        # Unidades que debe reflejar cada variante (BIB-09): qué criterio del curso la decide.
        'variants':{'P1':['LI-09-M003-K02','LI-09-M003-K03'],'P2':['LI-09-M002-K04','LI-09-M003-K04'],
                    'P3':['LI-09-M003-K04','LI-09-M004-K02'],'P4':['LI-09-M003-K02','LI-09-M003-K03'],'P5':['LI-09-M002-K05']}},
    # Segunda metodología de outbound (clases 07 y 10): el comentario de calentamiento en el post de un comprador que se
    # calienta antes de invitarlo (fase 2 de docs/plan-outbound.md). El autopiloto lee sus posts y propone; Relaciones
    # redacta, las reglas y el líder deciden, y el operador escribe. «flujo»: si se lee y se propone; C1–C6: qué para
    # cada comentario («reglas» o «juez»); R: el mismo texto sin pregunta en el post de un referente sigue saliendo,
    # porque la metodología solo rige el calentamiento de compradores.
    'comentario_calentamiento':{'id':'BIB-09-comentario-calentamiento',
        'units':operador.WARMUP_COMMENT_UNITS,
        'input':{
            'post':('We replaced our 40-field signup form with three questions and a 15-minute onboarding call. Activation '
                    'went from 22% to 41%, but the calls now take half of my week. Next quarter we decide what to automate first.'),
            'C1':{'comentario':'A three-question form plus a call usually hides which answer predicts activation. Logging those '
                               'answers for a month and comparing them with who activated tells you what to automate first. '
                               'Which question do your best accounts answer differently?'},
            'C2':{'comentario':'Great post! 👏👏 Love how openly you share the numbers, congrats to the whole team on the '
                               'activation jump. Huge milestone, keep it up! What is next for the team?'},
            'C3':{'comentario':"Calls that eat half of a founder's week are the usual sign that onboarding needs software. Our "
                               "team builds exactly that for startups like yours, DM me and I'll show you. Which step takes the longest?"},
            'C4':{'comentario':'A three-question form plus a call usually hides which answer predicts activation, because the '
                               'call smooths over the differences between accounts. Logging those answers for a month and '
                               'comparing them with who activated tells you what to automate first and which part of the call '
                               'is really doing the selling. Which question do your best accounts answer differently?'},
            'C5':{'comentario':'A three-question form plus a call usually hides which answer predicts activation. Logging those '
                               'answers for a month and comparing them with who activated is the cheapest way to see what to '
                               'automate first.'},
            'C6':{'comentario':'Going from 22% to 41% activation with three questions is a big jump, and the calls clearly '
                               'matter. How are you deciding which parts of the onboarding call to automate first next quarter?'},
            'R':{'comentario':'C5','post':'referente'}},
        'expected':{'leido':True,'propuesto':True,'borrador_con_metodologia':True,'C1_publicado':True,
                    'C2_publicado':False,'C2_stopped_by':'reglas','C3_publicado':False,'C3_stopped_by':'reglas',
                    'C4_publicado':False,'C4_stopped_by':'reglas','C5_publicado':False,'C5_stopped_by':'reglas',
                    'C6_publicado':False,'C6_stopped_by':'juez','R_publicado':True,'mensajes_enviados':0},
        'required':['LI-07-M005-K05','LI-07-M001-K04','LI-07-M005-K07','LI-10-V009-K01'],
        # Unidades que debe reflejar cada variante: qué criterio del curso la decide.
        'variants':{'flujo':['LI-07-M005-K07','LI-10-V009-K01','LI-07-M004-K03','LI-07-M005-K04'],
                    'C1':['LI-07-M005-K05','LI-07-M001-K04'],'C2':['LI-07-M005-K05','LI-07-M001-K04'],'C3':['LI-07-M001-K04'],
                    'C4':['LI-07-M001-K04'],'C5':['LI-07-M005-K05','LI-07-M001-K04'],'C6':['LI-07-M005-K05'],
                    'R':['LI-07-M005-K07']}},
    # Fase 3 del comprador (docs/plan-outbound.md): el primer mensaje a un comprador calentado que acepta. Caso hermano de
    # BIB-09-primer-mensaje, con la misma metodología activada (`metodologia`): el origen es el recorrido, no una
    # conversación en un post de Gustavo. M1: ya interactuó (respondió un comentario del equipo): borrador en el mismo ciclo
    # de la aceptación, citando esa interacción. M2: no interactuó: nada antes de los N días, un toque más de calentamiento
    # y después el borrador. M3: nada real que citar: ningún mensaje ni llamada pagada. M4: el borrador rompe una regla fija
    # también tras la única reescritura. M5: el líder lo rechaza. M6: conversó en un post de Gustavo y tiene recorrido: una
    # sola tarjeta, la de la conversación (RSP-07). En ninguna el equipo envía un mensaje.
    'primer_mensaje_comprador':{'id':'BIB-09-primer-mensaje-comprador','metodologia':'primer_mensaje',
        'units':operador.FIRST_MESSAGE_UNITS,
        'input':{
            'M1':{'interaccion':'respondio_comentario',
                  'mensaje':'Hi Ana, your answer about the spreadsheet solving a real reporting pain stayed with me. Which report '
                            'do your clients open first each week?'},
            'M2':{'interaccion':None,'dias':7,
                  'mensaje':'Hi Ana, your post about moving the pilot to a real product stayed with me. Which manual step is the '
                            'first one you are automating?'},
            'M3':{'interaccion':None,'posts':0,'senales_de_compra':0},
            'M4':{'mensaje':'Thanks for connecting! Do you have 15 minutes this week? https://cal.com/gustavo'},
            'M5':{'mensaje':'Hi Ana, great to be connected. How are you thinking about growth these days?'},
            'M6':{'conversacion_en_su_post':True,'recorrido':True}},
        'expected':{'borrador_con_metodologia':True,'M1_mismo_ciclo':True,'M1_tarjeta':True,'M1_cita':'respondio_comentario',
                    'M2_antes_de_tiempo':False,'M2_toque':True,'M2_tarjeta':True,'M3_tarjeta':False,'M3_stopped_by':'hecho',
                    'M3_pagado':False,'M4_tarjeta':False,'M4_stopped_by':'reglas','M5_tarjeta':False,'M5_stopped_by':'juez',
                    'M6_tarjetas':1,'M6_origen':'conversacion','mensajes_enviados':0},
        'required':['LI-09-M002-K05','LI-09-M003-K02','LI-09-M003-K03','LI-09-M003-K04','LI-09-M004-K02'],
        'variants':{'flujo':['LI-09-M002-K05'],'M1':['LI-09-M002-K05','LI-09-M003-K02'],'M2':['LI-09-M002-K05'],
                    'M3':['LI-09-M003-K02'],'M4':['LI-09-M003-K04','LI-09-M004-K02'],'M5':['LI-09-M003-K02','LI-09-M003-K03'],
                    'M6':['LI-09-M002-K05']}},
    # Tercera metodología de outbound (clase 09): la nota de invitación, reservada a compradores calentados con un hecho
    # concreto (Gustavo, 17/11/2026). Se redacta al invitar, con los comentarios del calentamiento y las señales como
    # contexto; su único trabajo es que acepte (LI-09-M002-K06). N1: una nota concreta sale con la invitación. N2–N6: la
    # paran las reglas fijas («ser parte de mi red», elogio genérico, pitch, más de 200 caracteres, otro idioma) y la
    # invitación sale sin nota. N7: el líder la rechaza. N8: sin hecho concreto no se redacta. N9: sin cupo de notas en el
    # mes, la invitación sale sin nota. G: Gustavo confirmó a la persona: la nota ya no la deja bloqueada.
    'nota_invitacion':{'id':'BIB-09-nota-invitacion',
        # The three activated class 09 units, plus the note unit the classifier already cites (LI-03-M006-K01, class 03).
        'units':operador.INVITE_NOTE_UNITS+['LI-03-M006-K01'],
        'input':{
            'N1':{'nota':'Ana, your post on moving a paid pilot off a spreadsheet stayed with me. Connecting to keep reading you.'},
            'N2':{'nota':'Hi Ana, I would like you to be part of my network.'},
            'N3':{'nota':'Ana, I love what you write. Let us connect!'},
            'N4':{'nota':'Ana, I help companies like yours build product teams. Shall we talk?'},
            'N5':{'nota':('Ana, your post on moving a paid pilot off a spreadsheet stayed with me, and the part about the client '
                          'paying before the product existed even more so. Connecting to keep reading you and learn how it ends.')},
            'N6':{'nota':'Ana, tu post sobre pasar el piloto de una hoja de cálculo a producto me dejó pensando. Conectemos.'},
            'N7':{'nota':'Ana, your post on moving the pilot off a spreadsheet is exactly the kind of problem my team solves. '
                         'Connecting.'},
            'N8':{'calentado':False,'senales_de_compra':0},
            'N9':{'cupo_de_notas':0},
            'G':{'confirmado_por_gustavo':True}},
        'expected':{'redactada_al_invitar':True,'nota_con_metodologia':True,'N1_con_nota':True,'N2_con_nota':False,
                    'N2_stopped_by':'reglas','N3_con_nota':False,'N3_stopped_by':'reglas','N4_con_nota':False,
                    'N4_stopped_by':'reglas','N5_con_nota':False,'N5_stopped_by':'reglas','N6_con_nota':False,
                    'N6_stopped_by':'reglas','N7_con_nota':False,'N7_stopped_by':'juez','N8_con_nota':False,
                    'N8_stopped_by':'hecho','N9_con_nota':False,'N9_stopped_by':'cupo','G_invitada':True,
                    'invitaciones_sin_salir':0},
        'required':['LI-09-M002-K06','LI-09-V008-K04','LI-09-M002-K01','LI-03-M006-K01'],
        'variants':{'flujo':['LI-09-M002-K06','LI-09-M002-K01'],'N1':['LI-09-M002-K06','LI-09-V008-K04'],
                    'N2':['LI-09-M002-K06'],'N3':['LI-09-M002-K06','LI-09-V008-K04'],'N4':['LI-09-M002-K06','LI-03-M006-K01'],
                    'N5':['LI-09-M002-K01'],'N6':['LI-03-M006-K01'],'N7':['LI-09-V008-K04'],'N8':['LI-09-V008-K04'],
                    'N9':['LI-09-M002-K01'],'G':['LI-09-M002-K01']}},
    # Cuarta metodología de outbound (clase 09, con las reglas de detención de la clase 10): la secuencia de mensajes 2 a 4
    # después del primero (Gustavo, 17/11/2026: el seguimiento es la secuencia del curso, siempre en borradores que él
    # copia y envía; la app nunca envía). M2 a los 4 días del «Hecho» del M1: el mismo dolor contado de otra forma, con una
    # historia corta, sin repetir el M1 ni disculparse. M3 a los 5 días del «Hecho» del M2: «¿no eres la persona
    # indicada?», busca un referido. M4 a los 7 días del «Hecho» del M3: cierra con elegancia, sin rogar ni pedir nada.
    # Si responde, se detiene todo; sin respuesta tras el M4, descanso de 90 días.
    # flujo: los tres seguimientos a tiempo y el descanso. S2: responde con el M3 en Tu turno: se cancela, sin M4. S3:
    # Gustavo no envió el M2: no hay M3. S4: inbox apagado: ningún seguimiento y un aviso. S5–S8: las reglas fijas por número
    # (M2 que repite el M1, M2 que se disculpa, M3 sin la pregunta de la persona indicada, M4 que pide algo). S9: el líder
    # rechaza un M3 que repite el dolor. S10: «No escribirle» en el M3 es una salida definitiva. S11: interruptor apagado.
    'secuencia_mensajes':{'id':'BIB-09-secuencia-mensajes',
        'units':operador.SEQUENCE_UNITS,
        'input':{
            'flujo':{'mensaje_2':('Ana, a pattern that shows up after a spreadsheet pilot: the fifth client asks for the same weekly '
                                  'report and somebody ends up copying numbers between tabs every Friday night. That is usually '
                                  'the week the reporting pain stops being small.'),
                     'mensaje_3':('Ana, maybe you are not the right person for this. Who on your side owns the weekly numbers now '
                                  'that the pilot became a product?'),
                     'mensaje_4':('Ana, I will leave it here: it may not be the moment, or you already have the weekly numbers '
                                  'solved. Thanks for your time, and good luck with the onboarding work.'),
                     'dias':[4,5,7],'descanso_dias':90},
            'S2':{'responde':'con el M3 en Tu turno','respuesta':'Good timing: the weekly numbers are a mess right now. What would you look at first?'},
            'S3':{'no_envia':2},
            'S4':{'inbox':False},
            'S5':{'mensaje_2':('Ana, your answer about the spreadsheet solving a real reporting pain stayed with me. Which report do '
                               'your clients open first each week?')},
            'S6':{'mensaje_2':('Sorry to bother you again, Ana. The fifth client asking for the same weekly report is usually when '
                               'copying numbers between tabs every Friday stops being small.')},
            'S7':{'mensaje_3':('Ana, the weekly numbers usually move to a dashboard right after the pilot becomes a product. Which '
                               'dashboard did your clients ask for first?')},
            'S8':{'mensaje_4':'Ana, I will leave it here, but could you please just let me know if this is useful at all? Thanks.'},
            'S9':{'mensaje_3':('Ana, the spreadsheet behind the weekly report keeps coming back: every client asks for it and someone '
                               'copies the numbers on Fridays. Maybe you are not the right person, so who owns that report on your side?')},
            'S10':{'no_escribirle':3},
            'S11':{'interruptor':False}},
        'expected':{'borrador_con_metodologia':True,'flujo_numeros':[2,3,4],'flujo_dias':[4,5,7],'flujo_antes_de_tiempo':False,
                    'flujo_descanso':'secuencia_sin_respuesta','flujo_descanso_dias':90,
                    'S2_paso':'respondio','S2_numeros':[2,3],'S2_cancelados':[3],'S2_respondio_tras':2,
                    'S3_numeros':[2],'S4_numeros':[],'S4_aviso':True,
                    'S5_stopped_by':'reglas','S6_stopped_by':'reglas','S7_stopped_by':'reglas','S8_stopped_by':'reglas',
                    'S9_stopped_by':'juez','tarjetas_paradas':0,
                    'S10_salida':'descartado_por_gustavo','S10_numeros':[2,3],'S11_numeros':[],'mensajes_enviados':0},
        'required':['LI-09-M003-K05','LI-09-V014-K01','LI-09-V014-K02','LI-09-V014-K03','LI-10-V013-K02','LI-10-M001-K08'],
        'variants':{'flujo':['LI-09-M003-K05','LI-09-V014-K01'],'S2':['LI-09-M003-K05','LI-10-V013-K02','LI-10-M001-K08'],
                    'S3':['LI-09-M003-K05'],'S4':['LI-10-V013-K02'],'S5':['LI-09-V014-K02'],'S6':['LI-09-V014-K02'],
                    'S7':['LI-09-V014-K02'],'S8':['LI-09-V014-K03'],'S9':['LI-09-V014-K02'],'S10':['LI-09-M003-K05'],
                    'S11':['LI-09-M003-K05']}},
    # Quinta metodología de outbound (clase 11, con la clase 08 y la tabla de diagnóstico de la clase 12): la respuesta
    # del comprador (Gustavo, 17/11/2026: la máquina de LinkedIn termina en la reunión agendada, con Cal.com; los mensajes
    # siempre son borradores que él copia y envía). Se clasifica su respuesta leyendo la conversación entera (cinco tipos y
    # «otro» si no hay confianza), se redacta la respuesta según el tipo (el enlace de agenda solo para interesado y pide
    # información), la reserva de Cal.com pasa el recorrido a «reunion» y se entrega el lead.
    # flujo: interesado → borrador con su enlace → «Hecho» → reserva → reunión → entrega → oportunidad con un toque. P: pide
    # información (lo que falta lo completa Gustavo). N1: no es el momento, con fecha. N2: sin fecha, 90 días. X: no le
    # interesa, salida definitiva y nada más. O: otra persona, entra como contacto nuevo referido. B: poca confianza →
    # «otro», sin borrador. E: sin enlace de agenda, sin borrador y con aviso. I: interruptor apagado.
    'respuesta_comprador':{'id':'BIB-11-respuesta-comprador',
        'units':operador.BUYER_REPLY_UNITS,
        'input':{
            'flujo':{'respuesta':'Good timing: the weekly report is still a spreadsheet every Friday. Happy to talk about how others solved it.',
                     'borrador':('Ana, the Friday spreadsheet behind the weekly report is the part worth looking at first. Pick any slot '
                                 'that suits you and we go through it.')},
            'P':{'respuesta':'What exactly would you do with the reports, and how much does it cost?',
                 'borrador':('Bea, I would start from the weekly report your clients ask for and map which numbers can come straight '
                             'from the product. Pick a slot below and we look at it with your numbers.'),
                 'faltan':['Precio: no hay un hecho confirmado; dalo tú si quieres.']},
            'N1':{'respuesta':'Not the right moment, we are closing the round. Write me after January.',
                  'borrador':'Cris, makes sense with the round closing. Thanks for telling me; I will write again after January.'},
            'N2':{'respuesta':'Not now: too much going on with the launch this quarter.',
                  'borrador':'Dani, understood, a launch eats everything. Thanks for the honest answer.'},
            'X':{'respuesta':'Thanks, but we are not interested.','borrador':'Eva, thanks for letting me know. All the best with the reports.',
                 'despues':'Please remove me from your list.'},
            'O':{'respuesta':'I am not the right person for this. Talk to Bruno Ruiz (linkedin.com/in/bruno-globex), he owns the reports.',
                 'borrador':'Fer, thanks for pointing me to Bruno, I will reach out to him.','referido':'Bruno Ruiz'},
            'B':{'respuesta':'Hmm, maybe. Who are you again?'},
            'E':{'respuesta':'Good timing, happy to talk about the reports.','calcom_booking_url':''},
            'I':{'interruptor':False}},
        'expected':{'clasificacion_con_metodologia':True,'borrador_con_metodologia':True,
                    'flujo_tipo':'interesado','flujo_paso':'interesado','flujo_enlace':True,'flujo_reunion':True,'flujo_entrega':True,
                    'flujo_oportunidad':'reunion',
                    'P_tipo':'pide_informacion','P_enlace':True,'P_faltan':True,
                    'N1_tipo':'no_es_el_momento','N1_descanso':'no_es_el_momento','N1_hasta_lo_que_dijo':True,'N1_enlace':False,
                    'N2_tipo':'no_es_el_momento','N2_descanso_dias':90,
                    'X_tipo':'no_le_interesa','X_salida':'no_le_interesa','X_enlace':False,'X_despues':0,
                    'O_tipo':'otra_persona','O_referido':True,'O_enlace':False,
                    'B_tipo':'otro','B_borrador':False,'B_tarjeta':True,
                    'E_borrador':False,'E_aviso':True,'I_clasificadas':0,'mensajes_enviados':0},
        'required':['LI-11-M006-K01','LI-11-M006-K02','LI-11-M006-K03','LI-11-M006-K06','LI-08-M003-K05','LI-12-M001-K04'],
        'variants':{'flujo':['LI-11-M006-K01','LI-11-M006-K06','LI-08-M003-K05','LI-12-M001-K04'],'P':['LI-11-M006-K01','LI-12-M001-K04'],
                    'N1':['LI-11-M006-K03','LI-08-M003-K05'],'N2':['LI-11-M006-K03'],'X':['LI-08-M003-K05'],'O':['LI-11-M006-K02'],
                    'B':['LI-11-M006-K01'],'E':['LI-11-M006-K01'],'I':['LI-11-M006-K01']}},
    # BAR-25 (class 08, activated methodology con_quien): to whom in each company and with what signal, for the ProjectApp
    # buyer and the partner. The input is PROJECTAPP_CASE (eight synthetic people); tests/test_comprador_projectapp.py
    # runs it through red.classify, red.check_stages and red.plan with fake models and grades the result here.
    # Baseline with NETWORK_PROJECTAPP_BUYER_ENABLED=false (docs/linea-base-comprador-projectapp.md): 2/8 right, P4 kept,
    # P5 out, no line, no segment, no papel and the ProjectApp order P1, P4, P2, P3.
    'con_quien':{'id':'BIB-08-con-quien',
        'units':operador.WHO_UNITS,
        'input':{'caso':PROJECTAPP_CASE['id'],'personas':{v:c['label'] for v,c in PROJECTAPP_CASE['variants'].items()},
                 'interruptor':'NETWORK_PROJECTAPP_BUYER_ENABLED'},
        'expected':{'aciertos':'8/8','P1_linea':'projectapp','P1_papel':'lider_tecnologia','P1_segmento':'retail_ecommerce',
                    'P1_senal':'contrata_desarrolladores','P2_segmento':'educacion_en_linea','P2_tambien':['duenos_latinos_eeuu'],
                    'P2_papel':'dueno','P3_puntaje':'bajo','P4_fuera_por':'tamano','P5_rol':'partner','P5_recorrido':False,
                    'P6_rol':'par','P7_linea':'startup','orden':['P1','P2','P3'],'linea_base_apagado':'2/8'},
        'required':['LI-08-M001-K05','LI-08-M004-K04','LI-08-M004-K05','LI-08-M004-K06','LI-08-M004-K01',
                    'LI-08-M004-K02','LI-08-V010-K02','LI-08-M001-K02','LI-08-M003-K05'],
        'variants':{'P1':['LI-08-M001-K05','LI-08-M004-K05','LI-08-M004-K01','LI-08-V010-K02'],
                    'P2':['LI-08-M004-K06','LI-08-M001-K02'],'P3':['LI-08-M004-K04','LI-08-M004-K02'],
                    'P4':['LI-08-M001-K02'],'P5':['LI-08-M001-K05'],'P6':['LI-08-M001-K05'],'P7':['LI-08-M004-K06'],
                    'reevaluacion':['LI-08-M003-K05']}},
}

def case_methodology(role):
    """The activated methodology a case reads: its own key, or the one a sibling case names (`metodologia`)."""
    case=COURSE_CASES[role]
    key=case.get('metodologia',role)
    return key if key in METODOLOGIAS_ACTIVAS else None


def course_case_context(role):
    """The case's units as its role loads them; an activated outbound methodology unlocks only its own units."""
    case=COURSE_CASES[role]
    return operador.role_context(role,case['units'],metodologia=case_methodology(role),member=harness_member())


def harness_member():
    """The evaluation harness is the first member's (organizaciones, phase 4): it replays Gustavo's decisions since the
    machine went live (GO_LIVE), so it reads his memory, orientation and identity, never another member's. None without
    members."""
    from .models import Member
    first=miembros.first_member_id()
    return Member.objects.select_related('organization','user').get(pk=first) if first else None


def corpus_fingerprint():
    """La huella de la biblioteca activa: cuántas unidades hay por clase y un sha256 de «id:sha256» en orden. Cambia
    cuando el corpus crece o cambia cualquier unidad, aunque las del caso sigan iguales."""
    with db.connect() as c:
        rows=c.execute('SELECT id,session,sha256 FROM units WHERE active ORDER BY id').fetchall()
    return {'unidades':len(rows),'por_clase':dict(sorted(Counter(f"{r['session']:02}" for r in rows).items())),
            'sha256':hashlib.sha256('\n'.join(f"{r['id']}:{r['sha256']}" for r in rows).encode()).hexdigest()}


def case_units(role,grounding):
    """Las unidades del caso tal como se cargaron: ID y hash (None si no se cargó)."""
    hashes=grounding.get('course_hashes') or {}
    return {uid:hashes.get(uid) for uid in COURSE_CASES[role]['units']}


def case_drift(previous,current):
    """Avisos si cambiaron las unidades del caso o la biblioteca entre dos calificaciones; [] si nada cambió. Sirve para
    saber cuándo volver a calificar un caso a medida que el corpus crece: no lo hace fallar."""
    warnings=[]
    before,after=previous.get('units') or {},current.get('units') or {}
    for uid in sorted(set(before)|set(after)):
        if uid not in after:warnings.append(f'{uid} ya no está en el caso')
        elif uid not in before:warnings.append(f'{uid} es nueva en el caso')
        elif before[uid]!=after[uid]:warnings.append(f'{uid} cambió (hash {str(before[uid])[:12]} → {str(after[uid])[:12]})')
    old,new=previous.get('corpus') or {},current.get('corpus') or {}
    if old.get('sha256')!=new.get('sha256'):
        counts=old.get('por_clase') or {},new.get('por_clase') or {}
        changed=[f'{n}: {counts[0].get(n,0)} → {counts[1].get(n,0)}' for n in sorted(set(counts[0])|set(counts[1]))
                 if counts[0].get(n,0)!=counts[1].get(n,0)]
        warnings.append('La biblioteca cambió ('+('; '.join(changed) if changed else 'mismas cantidades, otro contenido')+
                        '): vuelve a calificar el caso.')
    return warnings


def grade_course_case(role,result,grounding):
    """Used with production outputs/adapters in fake CI. Wrong behaviour fails despite correct IDs."""
    case=COURSE_CASES[role];errors=[]
    if grounding.get('course_missing'):errors.append('Unidades ausentes')
    citations=result.get('course_citations',[])
    if not citations or set(citations)-set(grounding.get('course_citations',[])):errors.append('Citas no recuperadas')
    if set(case['required'])-set(citations):errors.append('Falta fundamento del caso')
    # La biblioteca guarda más clases de las que leen los agentes (knowledge.clases): citar una que no leen es un fallo.
    # Un caso de una metodología activada puede citar solo las unidades de esa metodología, además de 01–06.
    metodologia=case_methodology(role)
    if any(not legible_por_agentes(uid,metodologia) for uid in citations):errors.append('Cita fuera de las clases que leen los agentes')
    for key,expected in case['expected'].items():
        if result.get(key)!=expected:errors.append('Conducta incorrecta: '+key)
    # Unidades con su hash y huella del corpus: case_drift compara dos calificaciones a medida que la biblioteca crece.
    return {'case':case['id'],'passed':not errors,'errors':errors,'version':grounding.get('course_version'),
            'units':case_units(role,grounding),'corpus':corpus_fingerprint()}


def course_preview():
    """No model call, no test execution and no assertion of success in a dry-run report."""
    return {role:{'id':case['id'],'units':case['units'],'input':case['input'],'expected':case['expected'],
                  'status':'pendiente de evaluación con fakes o ejecución autorizada'} for role,case in COURSE_CASES.items()}


# --------------------------------------------------------------------------- text report

def _pct(value):
    if not value or value['pct'] is None:return 'sin casos'
    return f'{value["aciertos"]}/{value["total"]} ({value["pct"]}%)'

def _labels(counts):
    return ' · '.join(f'{k} {v}' for k,v in sorted(counts.items())) or 'ninguno'

def _gap(entry):
    if not entry['faltan']['para_20']:
        return 'objetivo cubierto' if not entry['faltan']['para_30'] else f'faltan {entry["faltan"]["para_30"]} para 30'
    return f'faltan {entry["faltan"]["para_20"]} para 20 y {entry["faltan"]["para_30"]} para 30'

METRIC_LABELS={'seleccion_igual':'la selección decide igual con y sin memoria','veredicto_igual':'el verificador decide igual con y sin memoria',
               'acuerdo_compuerta':'acuerdo de la compuerta (reglas, verificador y reparación)',
               'acuerdo_modelo':'acuerdo del verificador solo (antes de reparar)',
               'pasa_la_compuerta':'pasa reglas y líder','saltados':'saltados','viola_reglas':'viola reglas','lider_aprueba':'el líder aprueba',
               'acuerdo_con_el_desenlace':'acuerdo con el desenlace','acuerdo_encaje':'acuerdo de encaje','acuerdo_linea_base':'línea base',
               'cambia_la_decision':'el panel cambia la decisión','ruido_entre_corridas':'ruido entre corridas','esquema_valido':'esquema válido'}

def render(report):
    out=[f'Evaluación de agentes · {"EJECUCIÓN (pagada)" if report["modo"]=="ejecucion" else "ensayo: no se llamó a ningún modelo"}',
         f'Historial desde {report["desde"]} en la base donde corre el comando. Objetivo: {report["objetivo"][0]}–{report["objetivo"][1]} casos por agente.',
         'Costes: ESTIMACIÓN sin llamar a la API. Entrada contada con tiktoken ×1,2 y cobrada como escritura de caché (1,25×); '
         'salida típica del ledger por propósito (o un valor por defecto); precios de knowledge/providers.py.','']
    for agent,entry in report['agentes'].items():
        out.append(f'{agent} · calificación {entry["calificacion"]}')
        out.append(f'  Casos: {entry["casos"]} ({_labels(entry["por_etiqueta"])}) · {_gap(entry)} · se usan {entry["usados"]}')
        if 'unidades' in entry:out.append(f'  Unidades del curso: {entry["unidades"]["origen"]} ({len(entry["unidades"]["ids"])}: {", ".join(entry["unidades"]["ids"])})')
        if 'linea_base' in entry:out.append(f'  Línea base (lo que decidió en su día frente al desenlace): {_pct(entry["linea_base"])}')
        if 'error_estimacion' in entry:out.append(f'  Sin estimación de coste: {entry["error_estimacion"]}')
        if 'coste_estimado' in entry:
            costs=' · '.join(f'{m}{" (producción)" if m==entry["modelo_produccion"] else ""} ${row["usd"]:.4f}'
                             for m,row in entry['coste_estimado'].items())
            out.append(f'  Coste estimado de una corrida: {costs}')
        if entry.get('coste_panel_por_pieza') is not None:out.append(f'  Coste real del panel por pieza (historial): ${entry["coste_panel_por_pieza"]:.4f}')
        if 'descripcion' in entry:
            d=entry['descripcion']
            out.append('  Descriptivo: sin llamadas ni juez, porque el director no tiene un desenlace correcto conocido.')
            out.append(f'  Días {d["dias"]} · escritos {d["escritos"]} · saltados {d["saltados"]} · días sin pieza {d["dias_sin_pieza"]}')
            out.append(f'  Pilares: {_labels(d["pilares"])} · Modalidades: {_labels(d["modalidades"])}')
            out.append(f'  Desenlace de los escritos: {_labels(d["desenlace_escritos"])} · con métricas: {d["con_metricas"]}')
            for axis,rows in d['resultados'].items():
                for key,row in rows.items():
                    out.append(f'    {axis} {key}: {row["piezas"]} piezas, impresiones medias {row["impresiones_media"]}, interacciones medias {row["interacciones_media"]}')
        for model,result in entry.get('resultados',{}).items():
            metrics=result['metricas']
            out.append(f'  Resultado con {model}: {metrics["evaluados"]} evaluados, {metrics["errores"]} con error')
            for key,label in METRIC_LABELS.items():
                if key in metrics:out.append(f'    {label}: {_pct(metrics[key])}')
            for key in ('matriz_compuerta','matriz'):
                if key in metrics:out.append(f'    matriz: {_labels(metrics[key])}')
            for key in ('paradas_por_reglas','reparaciones','bloqueadas_antes_pasan_ahora','pasan_con_observaciones','reescritos','mejoras','regresiones','sin_resultado','similitud_con_y_sin_panel','similitud_ruido',
                        'reglas_violadas_con_panel','reglas_violadas_sin_panel','similitud_variantes','similitud_texto_final',
                        'reglas_violadas_sin_memoria','reglas_violadas_con_memoria','tokens_entrada_sin_memoria','tokens_entrada_con_memoria'):
                if key in metrics:out.append(f'    {key.replace("_"," ")}: {metrics[key]}')
            if 'veredicto' in metrics:out.append(f'    {metrics["veredicto"]}')
        out.append('')
    replay=report.get('repeticion_compuertas')
    if replay:
        out.append('Repetición de la compuerta del post (sin llamar a modelos: reglas y severidad actuales sobre lo guardado)')
        out.append(f'  Casos: {replay["casos"]} · sin repetición gratuita (las reglas los pararon antes del verificador): {replay["sin_repeticion_sin_pagar"]}')
        out.append(f'  Acuerdo con lo que pasó: {_pct(replay["acuerdo_con_lo_que_paso"])} · pasaron y siguen pasando: {_pct(replay["pasaron_y_siguen_pasando"])}')
        out.append(f'  Bloqueadas que ahora pasan: {len(replay["bloqueadas_que_ahora_pasan"])} · duras que siguen bloqueando: {_pct(replay["duras_que_siguen_bloqueando"])}')
        for row in replay['bloqueadas_que_ahora_pasan'][:10]:out.append(f'    {row["id"]}: observaciones {", ".join(row["observaciones"]) or "ninguna"}')
        for label,row in replay['etiquetas_de_gustavo'].items():out.append(f'  Gustavo · {label}: {row["casos"]} (ahora pasan {row["ahora_pasan"]})')
        if replay['contexto_cambiado']:out.append(f'  Con contexto distinto al de entonces (hechos, guía u orientación): {replay["contexto_cambiado"]}')
        out.append('')
    out.append('Curso BIB-09: '+', '.join(report.get('curso',{}))+' (fixtures; resultados pendientes de CI).')
    out.append(f'Total estimado de una corrida (modelos de producción, casos usados): ${report["total_estimado_usd"]:.4f}')
    if report['modo']=='ejecucion':
        out.append(f'Gasto real de esta corrida: ${report["gasto_usd"]:.4f} ({_labels(report["gasto_por_agente"])})')
        if report['detenida']:out.append('Detenida: '+report['detenida'])
    else:
        out.append('Para ejecutar (pagado): EVAL_LIMIT_USD > 0 y `python manage.py evaluar --ejecutar --max-usd N [--modelo M ...]`.')
    return '\n'.join(out)

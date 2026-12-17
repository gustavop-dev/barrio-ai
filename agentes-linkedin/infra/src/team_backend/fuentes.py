"""Yield of each discovery source (BAR-26): how many of the people a referent's comments, a search query or a search
audience brought were classified, fit, and are buyers that fit.

A classification costs a profile read (commenters and search results arrive without a headline: nothing can be filtered
before it) and part of a model call, so the only saving is deciding who enters the queue with what is known before the
read: Contact.source and Contact.evidence. Everything here is read only; red.discover applies the gate behind
NETWORK_YIELD_GATE_ENABLED (default false: off, discovery is exactly the one of before)."""
import os
from datetime import datetime, timedelta, timezone as dt_timezone
from django.db.models import Max
from django.utils import timezone
from .models import AuditEvent, Contact

KINDS=('referents','queries','audiences','sources')

def gate_enabled():
    return os.environ.get('NETWORK_YIELD_GATE_ENABLED','false').strip().lower()=='true'

def _number(name,default,cast):
    """A bad value is ignored, never fatal: discovery goes on with the default."""
    try:return cast(os.environ.get(name,'').strip() or default)
    except ValueError:return cast(default)

def min_sample():
    return max(1,_number('NETWORK_YIELD_MIN_SAMPLE','30',int))

def min_buyer_rate():
    return _number('NETWORK_YIELD_MIN_BUYER_RATE','0.10',float)

def retest_after():
    return timedelta(days=max(1,_number('NETWORK_YIELD_RETEST_DAYS','30',int)))

def retest_sample():
    """People a closed source may add when its retest is due: enough to move its rate, few enough to cost little."""
    return max(0,_number('NETWORK_YIELD_RETEST_SAMPLE','5',int))

def _when(value):
    try:at=datetime.fromisoformat(value) if value else None
    except (TypeError,ValueError):return None
    return timezone.make_aware(at,dt_timezone.utc) if at and timezone.is_naive(at) else at

def current_criterion(rows):
    """The criterion_version of the newest classification that carries one, or '' (none does: every one counts). A
    verdict of an earlier criterion says how the source did under other rules, not under today's."""
    newest=None;version=''
    for row in rows:
        c=row['classification'] or {};at=_when(c.get('classified_at'))
        if c.get('criterion_version') and at and (newest is None or at>newest):newest,version=at,c['criterion_version']
    return version

def _keys(row):
    """The (kind, key) pairs a contact counts under: its source, and what its evidence names of it."""
    evidence=row['evidence'] or {};out=[('sources',row['source'])]
    if row['source']==Contact.Source.COMMENTER and evidence.get('referent'):out.append(('referents',evidence['referent']))
    if row['source']==Contact.Source.SEARCH:
        if evidence.get('query'):out.append(('queries',evidence['query']))
        out.append(('audiences',evidence.get('audience') or ''))
    return out

def source_yield(account):
    """{criterion_version, referents, queries, audiences, sources}: each a {key: row} with `classified`, `fit`, `buyers`
    (fit and role comprador), `rate` (buyers/classified, None unclassified), `waiting` (still unclassified) and `last_at`
    (its newest person, discovered or classified: the retest counts from it). With a current criterion only its
    classifications count (current_criterion)."""
    rows=list(Contact.objects.filter(account=account).values('source','evidence','classification','discovered_at'))
    version=current_criterion(rows)
    out={kind:{} for kind in KINDS}
    for row in rows:
        c=row['classification'] or {};counted=bool(c) and (not version or c.get('criterion_version')==version)
        at=max(filter(None,[row['discovered_at'],_when(c.get('classified_at'))]))
        for kind,key in _keys(row):
            item=out[kind].setdefault(key,{'classified':0,'fit':0,'buyers':0,'waiting':0,'last_at':None})
            if item['last_at'] is None or at>item['last_at']:item['last_at']=at
            if not c:item['waiting']+=1
            if not counted:continue
            item['classified']+=1;item['fit']+=int(bool(c.get('fit')))
            item['buyers']+=int(bool(c.get('fit')) and c.get('role')=='comprador')
    for kind in KINDS:
        for item in out[kind].values():item['rate']=item['buyers']/item['classified'] if item['classified'] else None
    return {'criterion_version':version,**out}

OPEN,CLOSED,RETEST='open','closed','retest'

class Gate:
    """Whether a referent's commenters or a search query still enter the queue: closed with at least min_sample
    classified and a buyer rate under min_buyer_rate. A closed source is never dropped for good (its low rate would
    never be measured again): once nothing of it is newer than retest_after it adds up to retest_sample people."""
    def __init__(self,account,now=None):
        self.now=now or timezone.now();self.table=source_yield(account)
        # A retest search that brought nobody new still counts as the query's last try.
        searched=(AuditEvent.objects.filter(action='network.searched',target=str(account.id),metadata__has_key='query')
                  .values('metadata__query').annotate(at=Max('created_at')))
        self.searched={row['metadata__query']:row['at'] for row in searched}
        self.sample=min_sample();self.rate=min_buyer_rate();self.after=retest_after()

    def state(self,kind,key):
        row=self.table[kind].get(key)
        if not row or row['classified']<self.sample or row['rate']>=self.rate:return OPEN
        last=max(filter(None,[row['last_at'],self.searched.get(key) if kind=='queries' else None]))
        return RETEST if last<=self.now-self.after else CLOSED

    def closed_queries(self,queries):
        return {q for q in queries if self.state('queries',q)==CLOSED}

LABELS={'referents':'Comentaristas por referente','queries':'Búsquedas por consulta','audiences':'Búsquedas por audiencia',
        'sources':'Por origen'}

def report_lines(account,now=None):
    """The yield table in plain text (operador rendimiento-fuentes), worst sources last; with the gate's verdict for the
    referents and the queries, whether the gate is on or not (off, it is what it would do)."""
    gate=Gate(account,now);table=gate.table
    lines=[f'Rendimiento por fuente · criterio {table["criterion_version"] or "sin versión (cuentan todas las clasificaciones)"}',
           f'Compuerta {"encendida" if gate_enabled() else "apagada"} (NETWORK_YIELD_GATE_ENABLED): se cierra con al menos '
           f'{gate.sample} clasificados y menos de {gate.rate:.0%} de compradores que encajan; reintento cada {gate.after.days} días.']
    verdicts={OPEN:'',CLOSED:' · cerrada',RETEST:' · cerrada, le toca reintento'}
    for kind in KINDS:
        rows=sorted(table[kind].items(),key=lambda kv:(-(kv[1]['rate'] or 0),-kv[1]['classified'],kv[0]))
        lines.append('');lines.append(f'{LABELS[kind]}:' if rows else f'{LABELS[kind]}: sin datos.')
        for key,row in rows:
            rate='sin clasificar' if row['rate'] is None else f'{row["rate"]:.0%}'
            verdict=verdicts[gate.state(kind,key)] if kind in ('referents','queries') else ''
            lines.append(f'  · {key or "(sin audiencia)"}: {row["classified"]} clasificados, {row["fit"]} encajan, '
                         f'{row["buyers"]} compradores ({rate}); {row["waiting"]} en cola{verdict}')
    return lines

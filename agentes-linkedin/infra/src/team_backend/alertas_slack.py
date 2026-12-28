"""Avisos a Slack para Gustavo (16/11/2026: «prefiero Slack a la app»).

Channel: Slack incoming webhooks. SLACK_WEBHOOK_URL takes the alerts; SLACK_WEBHOOK_RESUMEN the summaries (empty: they
go to the alerts one). Both empty: everything is off, without errors. Each alert has a key and goes out once per local
day, or once ever for what happens once (a comment, a pause), recorded as AuditEvent `slack.alert` (the key as target,
the text in metadata, never the URL). A Slack failure never stops the work that raised the alert: it is logged and
audited (`slack.alert_failed`) and the work goes on; the alert is not sent again that day.

Most alerts are watchers (@vigilante): functions that READ the state (caps, pauses, comments, reads…) and return what to
send. vigilar() runs them all from the autopilot tick, at most every WATCH_EVERY; adding one is writing one function.
A watcher of a member's own rhythm (organizaciones, phase 2: her caps, reads, ramp, posts) is also @por_miembro: it runs
for each active member; with one member (or none) its alerts are exactly those of before, with several each one names
her and a later member's key carries her id. The machine's (the queue, the navegador, the AI budget, the buyers' events)
stay one for the installation.
The state of every flow and its stages (flujos.py, 19/11/2026) is one watcher too, estado_de_flujos: a short report in the
morning and the full one in the evening, on the summaries channel; it replaces the old daily summary while it is on.
Only what no table records is sent where it happens: a paid provider refusing its credentials
(knowledge.providers.CREDENTIAL_LISTENERS, registered in apps.ready). The push alerts of alerts.py and notificaciones.py
are another channel and stay as they are.

Limit: the watchers run inside the autopilot. If the autopilot itself stops, nothing here notices: its container
healthcheck sees the heartbeat file (/tmp/barrio-autopilot-heartbeat) and Docker marks it unhealthy, but nobody is told.
That needs a watcher outside it, on the host (a cron that reads `docker inspect` health and posts to the same webhook,
or an external uptime check); it is not built here. The daily backup runs outside Django too: deploy/backup.sh posts its
own failure to SLACK_WEBHOOK_URL."""
import functools
import logging
import math
import os
import re
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Callable, NamedTuple, Union
import httpx
from django.db import transaction
from django.utils import timezone
from .models import AuditEvent

logger=logging.getLogger('team_backend.alertas_slack')
ACTION='slack.alert'
FAILED='slack.alert_failed'
TIMEOUT=httpx.Timeout(5.0,connect=3.0)
TRANSPORT=None  # tests inject an httpx.MockTransport; nothing in the tests reaches Slack
WATCH_EVERY=timedelta(minutes=5)

class Aviso(NamedTuple):
    key:str  # deduplication key (at most 120 characters: AuditEvent.target)
    text:Union[str,Callable[[],str]]  # a callable is only built when the alert will go out
    once:str='day'  # 'day': once per local day; 'ever': once
    channel:str='alertas'  # 'alertas' | 'resumen'

WATCHERS=[]

def vigilante(function):
    """Register a watcher: function(now) -> iterable of Aviso. A watcher only reads; vigilar sends."""
    WATCHERS.append(function)
    return function

def por_miembro(function):
    """A watcher of a member's own rhythm: function(now, member) runs for every active member (None without members).
    With one member, or none, its alerts are those of before organizations, untouched. With several, each one names her
    after «Barrio ·» and a later member's key carries her id (the first member keeps the keys she always had, so nothing
    already sent goes again). One member's failure never silences another's."""
    @functools.wraps(function)
    def watcher(now):
        from . import miembros
        members=miembros.active_members();several=len(members)>1;alerts=[]
        for member in members:
            try:found=list(function(now,member) or ())
            except Exception as exc:  # noqa: BLE001 - logged like vigilar's; the other members still get theirs
                logger.warning('slack_watcher_failed watcher=%s member=%s error=%s',function.__name__,getattr(member,'pk',None),
                               type(exc).__name__)
                continue
            alerts+=[hers(alert,member) for alert in found] if several else found
        return alerts
    return watcher

def privado(label):
    """A watcher whose alerts carry a member's private content: who writes to her and what, her conversations, her
    comments' and buyers' names, her post's words (organizaciones, phase 5). The Slack channel is one for the whole
    organization, so with several active members each alert keeps its key (one per row, as before) but only says
    «label» and where to look, never whose person nor what. With one member, or none, the channel is only hers and the
    alert is the one of before, untouched."""
    def wrap(function):
        @functools.wraps(function)
        def watcher(now):
            from . import miembros
            alerts=list(function(now) or ())
            if len(miembros.active_members())<=1:return alerts
            return [alert._replace(text=f'Barrio · {label}. El detalle está en Tu turno de quien corresponde; Slack no lo nombra.')
                    for alert in alerts]
        return watcher
    return wrap

def named(text,member):
    """«Barrio · Ana · …»: the alert says whose it is."""
    return text.replace('Barrio · ',f'Barrio · {member.display_name} · ',1)

def hers(alert,member):
    """The alert of one member among several: her name in the text, her id in the key unless she is the first member."""
    from . import miembros
    key=alert.key if miembros.is_first(member) else f'{alert.key}:{member.pk}'
    text=alert.text
    return alert._replace(key=key,text=(lambda:named(text(),member)) if callable(text) else named(text,member))

# --------------------------------------------------------------------------- settings

def setting(name,default):
    return os.environ.get(name,default)

def webhook(channel='alertas'):
    alerts=setting('SLACK_WEBHOOK_URL','').strip()
    if channel=='resumen':return setting('SLACK_WEBHOOK_RESUMEN','').strip() or alerts
    return alerts

def enabled():
    return bool(webhook('alertas') or webhook('resumen'))

def _number(name,default,low,high):
    try:value=float(setting(name,str(default)))
    except ValueError:return default
    return min(max(value,low),high) if math.isfinite(value) else default

def cap_threshold():
    """ALERT_CAP_THRESHOLD (0.8): the share of a daily read cap that warns before it runs out."""
    return _number('ALERT_CAP_THRESHOLD',0.8,0.1,0.99)

def reply_pending_hours():
    """ALERT_REPLY_PENDING_HOURS (4): window hours a comment that deserves an answer may wait."""
    return timedelta(hours=_number('ALERT_REPLY_PENDING_HOURS',4,0.5,72))

def reads_gap_hours():
    """ALERT_READS_GAP_HOURS (3): window hours without reading the comments of his posts while one was due."""
    return timedelta(hours=_number('ALERT_READS_GAP_HOURS',3,1,24))

def summary_enabled():
    return setting('SLACK_DAILY_SUMMARY','true').strip().lower()=='true'

# --------------------------------------------------------------------------- sending

def _local(moment):
    from .operador import local_tz
    return moment.astimezone(local_tz())

def hhmm(moment):
    return f'{_local(moment):%H:%M}'

def since_text(moment,now):
    """«las 14:05», or «el 15/11 a las 20:40» when it was another day."""
    local,today=_local(moment),_local(now).date()
    return f'las {local:%H:%M}' if local.date()==today else f'el {local:%d/%m} a las {local:%H:%M}'

def at_text(moment,now):
    """«a las 14:05», or «el 17/11 a las 08:30» when it is another day."""
    local,today=_local(moment),_local(now).date()
    return f'a las {local:%H:%M}' if local.date()==today else f'el {local:%d/%m} a las {local:%H:%M}'

def duration(delta):
    minutes=max(0,int(delta.total_seconds()//60));hours,minutes=divmod(minutes,60)
    return f'{hours} h {minutes:02d} min' if hours else f'{minutes} min'

def send(key,text,now=None,once='day',channel='alertas',immediate=False):
    """Send `text` for `key` once per local day (once='ever': once). True when it went (or will go, after the current
    transaction commits; immediate=True posts now, for an alert raised inside work that may roll back); False when Slack
    is off or the key already went. Never raises."""
    url=webhook(channel)
    if not url:return False
    key=str(key)[:120];now=now or timezone.now()
    try:
        with transaction.atomic():  # a savepoint: a failure here never spoils the caller's transaction
            sent=AuditEvent.objects.filter(action=ACTION,target=key)
            if once=='day':
                from .operador import period_starts
                day,_=period_starts(now);sent=sent.filter(created_at__gte=day,created_at__lt=day+timedelta(days=1))
            if sent.exists():return False
            text=text() if callable(text) else text
            event=AuditEvent.objects.create(action=ACTION,target=key,created_at=now,metadata={'text':text[:3000],'channel':channel})
    except Exception as exc:
        logger.warning('slack_alert_not_recorded key=%s error=%s',key,type(exc).__name__)
        return False
    if immediate:_post(event.pk,key,url,text)
    else:transaction.on_commit(lambda:_post(event.pk,key,url,text))
    return True

PART_CHARS=3500  # Slack shows a message whole up to about 4,000 characters: a longer text goes in several parts

def parts(text,limit=PART_CHARS):
    """The text in messages of at most `limit` characters, cut between blocks (a blank line), else between lines. Each
    part after the first starts with the first line (who and what) and «(sigue N/M)», so it reads alone on a phone."""
    if len(text)<=limit:return [text]
    head=text.split('\n',1)[0][:200];room=limit-len(head)-20;pieces=[]
    for block in text.split('\n\n'):
        lines=[]
        for line in block.split('\n'):lines+=[line[i:i+room] for i in range(0,len(line),room)] or ['']
        while lines:
            chunk=lines.pop(0)
            while lines and len(chunk)+1+len(lines[0])<=room:chunk+='\n'+lines.pop(0)
            pieces.append(chunk)
    out=[]
    for piece in pieces:
        if out and len(out[-1])+2+len(piece)<=room:out[-1]+='\n\n'+piece
        else:out.append(piece)
    return [out[0]]+[f'{head} (sigue {n}/{len(out)})\n\n{part}' for n,part in enumerate(out[1:],2)]

def _post(event_id,key,url,text):
    """One POST {"text": ...} per part (parts). Failures are logged and audited without the URL; nothing is raised. A
    failed part stops the rest: the alert is not sent again that day, like any other."""
    for part in parts(text):
        if not _post_one(event_id,key,url,part):return False
    return True

def _post_one(event_id,key,url,text):
    try:
        with httpx.Client(transport=TRANSPORT,timeout=TIMEOUT) as client:
            response=client.post(url,json={'text':text})
        if response.status_code<400:return True
        failure={'http_status':response.status_code}
    except Exception as exc:
        failure={'error_type':type(exc).__name__}
    logger.warning('slack_alert_failed key=%s %s',key,failure)
    try:AuditEvent.objects.create(action=FAILED,target=key,metadata=dict(failure,alert=event_id))
    except Exception:pass
    return False

_watched_at=None  # in-process throttle; every alert is deduplicated durably by its key

def vigilar(now=None,force=False):
    """Run every watcher and send what they return. Called by the autopilot tick; at most every WATCH_EVERY."""
    global _watched_at
    now=now or timezone.now()
    if not enabled():return 0
    if not force and _watched_at is not None and abs(now-_watched_at)<WATCH_EVERY:return 0
    _watched_at=now;sent=0
    for watcher in WATCHERS:
        try:
            for alert in watcher(now) or ():
                sent+=int(send(alert.key,alert.text,now,alert.once,alert.channel))
        except Exception as exc:  # one broken watcher never silences the others nor stops the tick
            logger.warning('slack_watcher_failed watcher=%s error=%s',watcher.__name__,type(exc).__name__)
    return sent

# --------------------------------------------------------------------------- windows

def _hours_window():
    """(start, end) in minutes of the hours that count: READ_WINDOW, or OPERATOR_WINDOW without it."""
    from . import operador
    window=operador.read_window()
    if window:return window
    start,_,end=setting('OPERATOR_WINDOW','07:00-21:00').partition('-')
    return operador._minutes(start),operador._minutes(end)

def window_time(since,now,window=None):
    """How much of [since, now] falls inside the daily window (READ_WINDOW, or OPERATOR_WINDOW without it)."""
    if since>=now:return timedelta(0)
    start,end=window or _hours_window();total=timedelta(0)
    day=_local(since).replace(hour=0,minute=0,second=0,microsecond=0)
    while day<now:
        low,high=max(since,day+timedelta(minutes=start)),min(now,day+timedelta(minutes=end))
        if high>low:total+=high-low
        day=(day+timedelta(days=1)).replace(hour=0,minute=0)
    return total

def close_of_day(now):
    """The day's summary hour: the close of READ_WINDOW (or of OPERATOR_WINDOW), at the latest 23:59."""
    from .operador import period_starts
    day,_=period_starts(now)
    return day+timedelta(minutes=min(_hours_window()[1],23*60+59))

def unreported(events,key,now):
    """The events (AuditEvent rows) a once-a-day watcher reports under `key`: those of the local day up to `now`, as
    always; and while that alert went out neither today nor yesterday, those of the last 24 hours. An event a few
    minutes before midnight that no tick saw that day is then reported the next day instead of lost, and once it was
    reported (or yesterday's alert already covered its day) nothing repeats. (The CI of 17/11/2026: a buyer's reply
    classified at 23:xx and the watcher at 00:xx found nothing.)"""
    from .operador import period_starts
    day,_=period_starts(now)
    went=AuditEvent.objects.filter(action=ACTION,target=str(key)[:120],created_at__gte=day-timedelta(days=1),created_at__lte=now).exists()
    return events.filter(created_at__gte=day if went else min(day,now-timedelta(days=1)),created_at__lte=now)

# --------------------------------------------------------------------------- daily caps

# scope: (variable that raises it, {kind: (what it reads, what stops while it is spent)})
READS={
    'respuestas':('REPLIES_READ_CAPS',{
        'comments':('los comentarios de tus posts','no se leen comentarios nuevos en tus posts y nadie los responde'),
        'threads':('los hilos de tus posts','no se leen las respuestas nuevas dentro de los hilos de tus posts'),
        'posts':('la lista de tus posts','no se encuentra un post tuyo nuevo para leer sus comentarios'),
        'people_posts':('los posts de quien te comenta','las respuestas se redactan sin los posts recientes de la persona')}),
    'red':('NETWORK_READ_CAPS',{
        'comments':('los comentarios en posts de referentes','no se descubren personas nuevas en esos comentarios'),
        'search':('las búsquedas de personas','no se descubren personas por búsqueda'),
        'profile':('los perfiles de la red','las personas nuevas esperan para clasificarse'),
        'sync':('la sincronización de invitaciones','no se concilian las invitaciones enviadas y recibidas')}),
    'perfiles':('OPERATOR_PROFILE_READ_DAILY_LIMIT',{
        'profile':('los perfiles (tope compartido)','seguir, invitar y aceptar esperan: cada una lee el perfil antes de escribir')}),
    'metricas':('METRICS_READ_CAPS',{kind:(f'las métricas ({kind})','las métricas de tus posts y de la audiencia quedan pendientes')
                                     for kind in ('posts','post','comments','profile','views')}),
    'desenlaces':('OUTCOMES_READ_CAPS',{kind:(f'los desenlaces ({kind})','los desenlaces de tus comentarios y conexiones quedan pendientes')
                                        for kind in ('comments','threads')}),
    'bandeja':('INBOX_READ_CAPS',{
        'chats':('la lista de chats de la bandeja','no se leen los mensajes nuevos de la bandeja'),
        'messages':('los mensajes de la bandeja','no se leen los hilos con mensajes nuevos')}),
}

def _reader(member=None):
    """The account that reads LinkedIn for the member (her first directo or simulated one). Without a member,
    miembros.default_member(), which raises with several members: the per-member watchers always say whose."""
    from . import miembros
    return miembros.accounts(miembros.resolve(member),miembros.READERS).order_by('created_at').first()

def profile_cap(member=None):
    """The member's daily profile reads (OPERATOR_PROFILE_READ_DAILY_LIMIT, hers or the .env's)."""
    from . import operador
    return operador.profile_read_cap(operador.member_of(member=member))

def profile_reads_today(now,member=None):
    """The member's profile reads of the day as operador.reserve_profile_read counts them (read only)."""
    from . import operador
    return operador.profile_reads_used(operador.member_of(member=member),now)

def read_caps(account,now,member=None):
    """[(scope, kind, used, cap)] of every daily read cap, for the account that reads LinkedIn (the profile reads: of
    its member, every connector of hers)."""
    from . import conversaciones, desenlaces_captura, metricas, operador, red, respuestas
    member=operador.member_of(account,member);rows=[]
    for scope,module in (('respuestas',respuestas),('red',red),('metricas',metricas),('desenlaces',desenlaces_captura),
                         ('bandeja',conversaciones)):
        for kind,cap in module.read_caps().items():rows.append((scope,kind,module.reads_today(account,kind,now),cap))
    rows.append(('perfiles','profile',profile_reads_today(now,member),profile_cap(member)))
    return rows

def _knob(scope,kind):
    variable=READS.get(scope,('',{}))[0]
    if scope=='perfiles':return f'{variable} (hasta 100)'
    return f'{variable}={kind}=N' if variable else 'su variable de topes'

def _what(scope,kind):
    return READS.get(scope,('',{}))[1].get(kind,(f'{scope}.{kind}','esas lecturas esperan'))

@vigilante
@por_miembro
def cupos_de_lectura(now,member):
    """A daily read cap of the member at ALERT_CAP_THRESHOLD and spent: once a day each."""
    account=_reader(member)
    if account is None:return []
    threshold=cap_threshold();pct=round(threshold*100);alerts=[]
    for scope,kind,used,cap in read_caps(account,now,member):
        if cap<=0:continue
        label,stops=_what(scope,kind)
        if used>=cap:
            alerts.append(Aviso(f'cupo:{scope}.{kind}:agotado',
                f'Barrio · Cupo de lecturas agotado: {label} ({scope}.{kind}) llegó a {used}/{cap} a las {hhmm(now)}. '
                f'Hasta mañana {stops}. Si hace falta más, súbelo con {_knob(scope,kind)}.'))
        elif used>=math.ceil(cap*threshold):
            alerts.append(Aviso(f'cupo:{scope}.{kind}:{pct}',
                f'Barrio · Cupo de lecturas al {pct} %: {label} ({scope}.{kind}) va en {used}/{cap} a las {hhmm(now)}. '
                f'Si se agota, hasta mañana {stops}. Se sube con {_knob(scope,kind)}.'))
    return alerts

@vigilante
@por_miembro
def acciones_sin_lecturas(now,member):
    """18/11/2026: seguir, invitar and their confirmations ran out of profile reads before the cutoff
    (OPERATOR_PROFILE_READ_POOL_CUTOFF, 17:00): their part of the day's reads (or the total) was spent. Once a day."""
    from . import operador
    member=operador.member_of(member=member)
    at=operador.actions_ran_out_at(member,now)
    if at is None:return []
    pools=operador.profile_read_pools(member,now);actions,research=pools['acciones'],pools['investigacion']
    return [Aviso('cupo:perfiles.acciones:agotado',
                  f'Barrio · Las acciones se quedaron sin lecturas de perfil a las {hhmm(at)}, antes de las {hhmm(pools["corte"])}: '
                  f'acciones {actions["usadas"]}/{actions["tope"]}, investigación {research["usadas"]}/{research["tope"]}, total '
                  f'{pools["usadas"]}/{pools["tope"]}. Seguir, invitar y confirmar esperan a las {hhmm(pools["corte"])} (lo que la '
                  'investigación dejó pasa a las acciones) o a mañana. Se ajusta con OPERATOR_PROFILE_READ_RESEARCH_SHARE '
                  '(su parte para investigar) u OPERATOR_PROFILE_READ_DAILY_LIMIT (hasta 100).')]

@vigilante
@por_miembro
def compradores_descartados_con_nivel(now,member):
    """18/11/2026: buyers that left the neighborhood today with a level that keeps them (nivel_comprador.left_by_model_fit:
    probable, por_confirmar…). Only no_encaja with a motive takes a buyer out, so after the fix this should never fire;
    it counts them (no names) and says how to bring them back. Once a day."""
    from . import miembros, nivel_comprador, operador
    from .models import Contact
    day,_=operador.period_starts(now)
    people=Contact.objects.filter(stage='discarded',classification__role='comprador',updated_at__gte=day,updated_at__lte=now)
    if member is not None:people=people.filter(account__in=miembros.accounts(member))
    left=[c for c in people.only('id','stage','classification','account_id') if nivel_comprador.left_by_model_fit(c)]
    if not left:return []
    levels={}
    for contact in left:
        level=contact.classification['buyer']['level'];levels[level]=levels.get(level,0)+1
    accounts=sorted({str(c.account_id) for c in left})
    fixed=nivel_comprador.corrections_count(day,now,accounts=accounts)
    detail=', '.join(f'{level}: {n}' for level,n in sorted(levels.items()))
    return [Aviso('compradores:descartados_con_nivel',
                  f'Barrio · {len(left)} {"compradores salieron" if len(left)>1 else "comprador salió"} hoy del barrio con un nivel '
                  f'que no es no_encaja ({detail}). Solo no_encaja con un motivo de la lista saca a un comprador. Hoy el código '
                  f'corrigió {fixed["total"]} respuestas del modelo. Se ven y se recuperan, sin pagar otra clasificación, con '
                  f'`manage.py operador --usuario <tu usuario> reevaluar-compradores --cuenta {accounts[0]}` (grupo '
                  'descartado_con_nivel; sin --confirmar no cambia nada).')]

def write_caps(now,member=None):
    """[(capability, used, daily)] of the member's daily write caps that are not zero today (operador.limits, her ramp),
    with what every connector of hers wrote."""
    from . import operador
    from .red import ramp_limits
    day,_=operador.period_starts(now);rows=[];member=operador.member_of(member=member)
    for capability,(daily,_) in operador.limits(now,member).items():
        if capability=='RED-02':daily=min(daily,ramp_limits(None,now,member)[0])
        if daily<=0:continue
        done=operador.writes(None,capability,member).filter(started_at__gte=day)
        if capability=='CONT-09':done=done.exclude(proposal__piece__second_of_day=True)
        rows.append((capability,done.count(),daily))
    return rows

def capability_label(capability):
    from .models import ActionProposal
    return ActionProposal.Capability(capability).label if capability in ActionProposal.Capability.values else capability

@vigilante
@por_miembro
def cupos_de_escritura(now,member):
    """A daily write cap of the member spent: once a day each. Not CONT-09: one post a day is the plan, and filling it is
    the good news."""
    return [Aviso(f'cupo:escritura.{capability}:agotado',
                  f'Barrio · Cupo diario de escrituras agotado: {capability_label(capability)} ({capability}) llegó a '
                  f'{used}/{daily} a las {hhmm(now)}. Lo aprobado espera a mañana. Se sube con OPERATOR_DAILY_LIMITS={capability}=N.')
            for capability,used,daily in write_caps(now,member) if used>=daily and capability!='CONT-09']

# --------------------------------------------------------------------------- pauses

SESSION=re.compile(r'sesi[oó]n|login',re.I)

@vigilante
def cuenta_en_pausa(now):
    """A paused account: once per pause (the first pause after its last resume). With several active members, the text
    names its member (the key already names the account)."""
    from . import miembros
    from .models import ConnectorAccount
    alerts=[];several=len(miembros.active_members())>1
    for account in ConnectorAccount.objects.select_related('member').filter(paused=True):
        events=AuditEvent.objects.filter(target=str(account.id))
        resumed=events.filter(action='operator.account_resumed').order_by('-created_at').values_list('created_at',flat=True).first()
        paused=events.filter(action='operator.account_paused')
        if resumed:paused=paused.filter(created_at__gt=resumed)
        first=paused.order_by('created_at','id').first()
        reason=(account.paused_reason or 'sin motivo registrado').strip()
        title='Sesión de LinkedIn cerrada' if SESSION.search(reason) else 'Cuenta de LinkedIn en pausa'
        since=f' desde {since_text(first.created_at,now)}' if first else ''
        text=(f'Barrio · {title}: «{account.label}» está en pausa{since}. Motivo: {reason[:500]} Mientras siga en pausa no se '
              'lee ni se escribe con ella; reanúdala desde la app cuando esté resuelto.')
        if several and account.member_id:text=named(text,account.member)
        alerts.append(Aviso(f'pausa:cuenta:{account.id}:{first.pk if first else "sin-registro"}',text,once='ever'))
    return alerts

@vigilante
@por_miembro
def rampa_en_pausa(now,member):
    """The member's invitation ramp paused (low acceptance or a provider limit): once per pause."""
    from .red import ramp_state
    state=ramp_state(now,member);until=state.get('pause_until')
    if not until or datetime.fromisoformat(until)<=now:return []
    return [Aviso(f'pausa:rampa:{until}',
                  f'Barrio · Invitaciones en pausa hasta {since_text(datetime.fromisoformat(until),now)}. Hasta entonces no se '
                  'envía ninguna invitación; seguir y aceptar siguen. Revisa en Personas por qué (aceptación baja o un límite de LinkedIn).',
                  once='ever')]

# --------------------------------------------------------------------------- paid providers (sent where it happens)

PROVIDERS={'openai':('OpenAI','OPENAI_API_KEY','fallan los embeddings de la búsqueda y el respaldo de Claude'),
           'anthropic':('Anthropic (Claude)','ANTHROPIC_API_KEY','los agentes no redactan con Claude (con LLM_FALLBACK=openai responde OpenAI)'),
           'typesafe':('TypeSafe (Jev, el líder)','TYPESAFE_API_KEY','el líder no revisa y lo que necesita su revisión queda pendiente')}

def provider_refused(provider,status):
    """knowledge.providers listener: a paid provider refused its credentials (HTTP 401/403). Once a day per provider."""
    name,variable,stops=PROVIDERS.get(provider,(provider,'su clave','fallan sus llamadas'))
    now=timezone.now()
    send(f'proveedor:{provider}:credenciales',
         f'Barrio · {name} rechazó la credencial (HTTP {status}) a las {hhmm(now)}. Mientras no se renueve {variable} en el '
         f'.env del servidor, {stops}.',now,immediate=True)

# --------------------------------------------------------------------------- the comments on his own posts

def _stuck(row):
    """Where a comment that deserves an answer is held, or None when it was answered or decided."""
    from .models import ActionProposal, PostComment
    from . import respuestas
    decision=row.decision or {}
    if row.state==PostComment.State.ASKED:return 'espera a que respondas la pregunta del equipo en Tu turno'
    proposal=row.proposals.filter(capability=ActionProposal.Capability.REPLY).order_by('-created_at').first()
    if proposal is None:
        if 'turn' not in decision:return 'leído, sin decidir todavía qué hacer'
        attempts=int(decision.get('attempts',0))
        if attempts>=respuestas.MAX_DRAFTS:return f'el borrador falló {attempts} veces; no se reintenta'
        return 'sin borrador todavía (espera su turno de redacción)'
    state=proposal.state
    if state in ('confirmed','rejected'):return None  # answered, or Gustavo vetoed it
    review=proposal.review or {}
    return {'proposed':'el borrador espera la revisión del líder',
            'discarded':'descartado por el líder' if review.get('decision')=='discard' else 'descartado por las reglas fijas',
            'approved':'aprobado, sin publicar todavía (espera turno de escritura)',
            'executing':'publicándose ahora','sent':'enviado, sin confirmar en LinkedIn',
            'uncertain':'no se sabe si salió: respóndelo en Tu turno («¿Salió o no?»)','expired':'caducó sin publicar',
            'failed':'no salió al publicar','superseded':'reemplazado por otra versión'}.get(state,state)

def _words(text,count=8):
    words=' '.join((text or '').split()).split(' ')
    return ' '.join(words[:count])+('…' if len(words)>count else '')

@vigilante
@privado('Hay un comentario sin responder')
def comentario_sin_responder(now):
    """A comment on his post that deserves an answer (not a short congratulation, spam or a thread already answered),
    waiting more than ALERT_REPLY_PENDING_HOURS of window hours without a published reply or a decision not to answer:
    once per comment."""
    from .models import PostComment
    from . import respuestas
    limit=reply_pending_hours();alerts=[]
    rows=(PostComment.objects.select_related('piece').filter(own=False,state__in=[PostComment.State.NEW,PostComment.State.ASKED,
          PostComment.State.REPLY],commented_at__gte=now-respuestas.window()).order_by('commented_at'))
    for row in rows:
        if window_time(row.commented_at,now)<limit:continue
        # Still unjudged: a short congratulation only gets a reaction, an answered thread is closed (respuestas.triage).
        if row.state==PostComment.State.NEW and 'turn' not in (row.decision or {}) and (
                not respuestas.plain(row.text) or respuestas.congratulation(row.text) or respuestas.closed_reason(row,now)):continue
        stage=_stuck(row)
        if stage is None:continue
        late=row.observed_at-row.commented_at if row.observed_at and row.commented_at else timedelta(0)
        read=f' Se leyó {duration(late)} después de escrito.' if late>timedelta(hours=1) else ''
        post=_words(row.piece.final_text)
        alerts.append(Aviso(f'respuesta:pendiente:{row.id}',
            f'Barrio · Comentario sin responder: {row.author_name or "alguien"} comentó hace {duration(now-row.commented_at)} '
            f'en tu post «{post}»: «{_words(row.text,14)}». Atascado en: {stage}.{read}',once='ever'))
    return alerts

def _why_not_reading(reader,now,member=None):
    from . import operador, respuestas
    from .models import Job
    if operador.globally_paused():return 'la máquina está detenida (OPERATOR_PAUSED o el interruptor de la oficina)'
    if not respuestas.enabled(operador.member_of(member=member)):return 'las respuestas están apagadas (REPLIES_ENABLED=false u OPERATOR_AUTONOMY con INT-04=off)'
    if reader is None:return 'no hay una cuenta de LinkedIn directo que lea tus posts'
    if reader.paused:return f'la cuenta está en pausa ({(reader.paused_reason or "sin motivo")[:200]})'
    used,cap=respuestas.reads_today(reader,'comments',now),respuestas.read_caps()['comments']
    if used>=cap:return f'se agotó el cupo diario de lecturas ({used}/{cap}; REPLIES_READ_CAPS)'
    jobs=Job.objects.filter(kind='read_own_comments')
    from . import miembros
    if reader is not None and len(miembros.active_members())>1:jobs=jobs.filter(params__account=str(reader.id))  # hers only
    job=jobs.order_by('-created_at').first()
    if job and job.state in (Job.State.QUEUED,Job.State.RUNNING):
        return f'la lectura está en cola desde {since_text(job.created_at,now)} sin terminar: revisa que el worker esté corriendo'
    if job and job.state==Job.State.FAILED:return f'la última lectura falló ({(job.error or "sin detalle")[:200]})'
    if job and job.error:return f'la última lectura se detuvo: {job.error[:200]}'
    return 'no se encontró la causa; revisa el registro del autopiloto'

@vigilante
@por_miembro
def lecturas_detenidas(now,member):
    """Inside READ_WINDOW, more than ALERT_READS_GAP_HOURS of window hours without reading the comments of the member's
    posts while a post's read was due more than an hour ago: once a day, with the likely reason. (With the adaptive
    cadence a quiet day may go 4 h without reads and nothing is wrong: hence the due post.)"""
    from . import operador, respuestas
    if not operador.within_read_window(now):return []
    rows=respuestas.plan(now,member)
    if not rows:return []
    reader=respuestas.reader_account(member)
    reads=AuditEvent.objects.filter(action='replies.read',metadata__kind='comments')
    if reader:reads=reads.filter(target=str(reader.id))
    last=reads.order_by('-created_at').values_list('created_at',flat=True).first()
    since=max(last or now-timedelta(days=7),now-timedelta(days=7))
    if window_time(since,now)<=reads_gap_hours():return []
    when=f'desde {since_text(since,now)}' if last and since==last else 'desde hace más de 7 días'

    overdue=[r for r in rows if r.due and window_time(r.last+r.every if r.last else r.execution.started_at,now)>=timedelta(hours=1)]
    if not overdue:return []
    return [Aviso('lecturas:detenidas',
        f'Barrio · No se están leyendo los comentarios de tus posts {when}: {_why_not_reading(reader,now,member)}. '
        f'{len(overdue)} {"post espera" if len(overdue)==1 else "posts esperan"} su lectura; mientras tanto nadie responde '
        'los comentarios nuevos.')]

# --------------------------------------------------------------------------- urgent: the machine itself

def queue_stuck_minutes():
    """ALERT_QUEUE_STUCK_MINUTES (20): how long a queued job may wait while no worker takes any."""
    return timedelta(minutes=_number('ALERT_QUEUE_STUCK_MINUTES',20,5,24*60))

LANE_TEXT={'acciones':'las escrituras en LinkedIn y su conciliación','general':'lecturas, borradores, piezas y lo demás'}

@vigilante
def cola_detenida(now):
    """Per worker lane (jobs.LANES): jobs queued for more than ALERT_QUEUE_STUCK_MINUTES while no job of that lane started
    in that time: its worker is down, or stuck in one long job. Once a day per lane. (A stopped autopilot cannot watch
    itself: see the module docstring.)"""
    from .jobs import ACTION_KINDS, lane_jobs
    from .models import Job, Worker
    limit=queue_stuck_minutes();alerts=[]
    for lane in ('acciones','general'):
        mine=(lambda q:q.filter(kind__in=ACTION_KINDS)) if lane=='acciones' else (lambda q:q.exclude(kind__in=ACTION_KINDS))
        late=lane_jobs(lane).filter(created_at__lt=now-limit);oldest=late.order_by('created_at').first()
        if oldest is None or mine(Job.objects.filter(started_at__gte=now-limit)).exists():continue
        running=mine(Job.objects.filter(state=Job.State.RUNNING)).order_by('started_at').first()
        alive=Worker.objects.filter(lane__in=[lane,'todas'],stopped_at__isnull=True,last_seen__gte=now-limit).exists()
        if running:state=f'sigue con «{running.kind}» desde {since_text(running.started_at,now)}'
        elif alive:state='da señales de vida pero no toma trabajos'
        else:state='no da señales de vida'
        alerts.append(Aviso(f'cola:detenida:{lane}',
            f'Barrio · El worker de «{lane}» ({LANE_TEXT[lane]}) no está procesando: {state}. {late.count()} trabajo(s) en cola '
            f'sin empezar, el más viejo («{oldest.kind}») desde {since_text(oldest.created_at,now)}. Revisa ese contenedor en el '
            'servidor (docker compose ps y logs).'))
    return alerts

@vigilante
def escritura_incierta(now):
    """A write LinkedIn did not confirm and nobody can observe (proposal `uncertain`): only Gustavo closes it. Once each."""
    from .models import ActionProposal
    alerts=[]
    for proposal in ActionProposal.objects.select_related('execution').filter(state='uncertain').order_by('created_at'):
        execution=getattr(proposal,'execution',None)
        when=since_text(execution.started_at if execution else proposal.created_at,now)
        alerts.append(Aviso(f'incierta:{proposal.id}',
            f'Barrio · ¿Salió o no? {capability_label(proposal.capability)} ({proposal.capability}) de {when}: LinkedIn no '
            'confirmó si se aplicó y no se repite sola. Compruébalo en LinkedIn y respóndelo en Tu turno («¿Salió o no?»).',
            once='ever'))
    return alerts

def navegador_deferrals():
    """ALERT_NAVEGADOR_DEFERRALS (3): writes the navegador left unsent (503) within an hour before the alert."""
    return int(_number('ALERT_NAVEGADOR_DEFERRALS',3,1,100))

@vigilante
def navegador_no_disponible(now):
    """The navegador service: writes it could not send (busy, not started or unreachable: kind not_sent) piling up within
    the hour, once a day; another internet exit refused (navegador.egress_refused), once per episode. Its reads failing
    show in lecturas_detenidas and in the jobs; a closed LinkedIn session pauses the account (cuenta_en_pausa)."""
    from .operador import WRITE_DEFERRED
    from .connectors_directo import EGRESS_NOTICE
    from .models import ConnectorAccount
    alerts=[]
    unsent=AuditEvent.objects.filter(action=WRITE_DEFERRED,metadata__kind='not_sent',created_at__gte=now-timedelta(hours=1))
    if unsent.count()>=navegador_deferrals():
        first=unsent.order_by('created_at').first()
        alerts.append(Aviso('navegador:no_disponible',
            f'Barrio · El navegador de LinkedIn no responde: {unsent.count()} escrituras aplazadas sin salir desde '
            f'{since_text(first.created_at,now)} (el servicio está ocupado, sin arrancar o no se alcanza). Nada llegó a '
            'LinkedIn y se reintentan solas; si sigue, revisa el servicio navegador en el servidor.'))
    for event in AuditEvent.objects.filter(action=EGRESS_NOTICE,created_at__gte=now-timedelta(days=2)).order_by('created_at'):
        account=ConnectorAccount.objects.filter(pk=event.target).first()
        alerts.append(Aviso(f'navegador:salida:{event.pk}',
            f'Barrio · El navegador no abre «{account.label if account else event.target}» por otra salida a internet '
            f'(desde {since_text(event.created_at,now)}). No sale nada a LinkedIn con esa cuenta y lo pendiente espera. En '
            'el servidor: python -m navegador salida <cuenta> (con --aceptar solo si el cambio de salida es a propósito).',
            once='ever'))
    return alerts

# --------------------------------------------------------------------------- LinkedIn changed a page

def _went(key,now):
    """The alert `key` went out today (any channel)."""
    from .operador import period_starts
    day,_=period_starts(now)
    return AuditEvent.objects.filter(action=ACTION,target=str(key)[:120],created_at__gte=day,created_at__lte=now).exists()

def _change_text(account,episode,now,several):
    from . import cambios_linkedin as cambios
    op=episode.operacion;what,stops=cambios.plain(op);last=episode.ultimo
    where=f' («{account.label}»)' if several else ''
    clue=cambios.hint(last.metadata.get('diagnostico'))
    clue=f' Pista para quien ajuste el conector: {clue}.' if clue else ''
    if cambios.USE not in episode.fuentes:
        return (f'Barrio · LinkedIn cambió la página{where}: la prueba de LinkedIn de las {hhmm(episode.desde)} encontró que no '
                f'se puede {what} ({op}); si sigue así, {stops}. La prueba no envió nada. Si una acción falla por esto, '
                f'ella y las de su tipo esperan aprobadas.{clue} Para repetir la prueba: {cambios.COMMAND}.')
    if cambios.capabilities(op):
        rows=cambios.waiting(account,op)
        wait=(f'{cambios.waiting_text(rows)} {"espera" if sum(n for _,n in rows)==1 else "esperan"} sin perderse'
              if rows else 'Lo que apruebes espera sin perderse')
        wait+=': sale solo cuando la prueba de LinkedIn vuelva a pasar, o mañana con un primer intento.'
    else:
        wait='La próxima vez que toque se intenta de nuevo.'
    return (f'Barrio · LinkedIn cambió la página{where}: desde las {hhmm(episode.desde)} no se puede {what} ({op}): '
            f'{stops}. No se envió nada. {wait}{clue} Para probar ahora: {cambios.COMMAND}.')

def _recovered_text(account,episode,now,several):
    from . import cambios_linkedin as cambios
    op=episode.operacion;what,_=cambios.plain(op)
    where=f' («{account.label}»)' if several else ''
    who='la prueba de LinkedIn' if episode.recuperado.metadata.get('fuente')==cambios.CANARY else 'una operación que salió bien'
    after=' Lo aprobado que esperaba sale solo, a su ritmo.' if cambios.capabilities(op) else ''
    return (f'Barrio · LinkedIn recuperado{where}: ya se puede {what} ({op}) otra vez; lo confirmó {who} a las '
            f'{hhmm(episode.recuperado.created_at)}.{after}')

def cambio_avisos(account,now,several=None):
    """The alerts of one account's episodes today (cambios_linkedin). Per operation and local day at most three: the
    change; «recuperado» once it closes (only if the change was told); and, if it breaks again after that, once more.
    So a page that comes and goes never floods the channel and the last word is never a stale «recuperado»."""
    from . import cambios_linkedin as cambios
    from .models import ConnectorAccount
    if several is None:several=ConnectorAccount.objects.filter(provider='directo').count()>1
    alerts=[]
    for op,found in cambios.episodes(account,now).items():
        if not found:continue
        last=found[-1];key=f'linkedin:forma:{account.id}:{op}'
        if last.abierto:
            again=_went(f'{key}:ok',now)
            alerts.append(Aviso(f'{key}:otra_vez' if again else key,
                                lambda last=last:_change_text(account,last,now,several)))
        elif (_went(key,now) or _went(f'{key}:otra_vez',now)) and not _went(f'{key}:ok',now):
            alerts.append(Aviso(f'{key}:ok',lambda last=last:_recovered_text(account,last,now,several)))
    return alerts

@vigilante
def linkedin_cambio(now):
    """LinkedIn changed a page or an answer the connector uses (cambios_linkedin, 19/11/2026): the daily canary found an
    operation broken, or an action failed for it in use; at once (the record tells Slack itself, this watcher catches
    what a closed transaction or a failed post left), with what stops and how many actions wait. One message per
    operation a day, plus «recuperado»: states, counts and field names, never a person, a text or an id."""
    from .models import ConnectorAccount
    accounts=list(ConnectorAccount.objects.filter(provider='directo').order_by('created_at'))
    return [alert for account in accounts for alert in cambio_avisos(account,now,len(accounts)>1)]

# --------------------------------------------------------------------------- money and the invitation health

@vigilante
def envio_mensajes_detenido(now):
    """The automatic send of the soft first contact (envio_comprador, BUYER_SOFT_AUTO_SEND_ENABLED) stopped for the day on
    an account: the service refused twice before anything left (LinkedIn changed its message box, most likely), or its
    send switch is off or latched. Once a day per account, with the reason; never a person nor a text."""
    from . import envio_comprador
    if not envio_comprador.enabled():return []
    return [Aviso(f'envio_mensajes:detenido:{account.id}',
                  f'Barrio · El envío automático de primeros mensajes se detuvo por hoy en «{account.label}»: '
                  f'{meta.get("motivo") or "el servicio rechazó los envíos"}. No salió nada a medias; las tarjetas siguen en Tu turno para '
                  'enviarlas a mano y mañana se intenta de nuevo. Si LinkedIn cambió el cuadro de mensajes, hay que sondearlo '
                  '(python -m navegador mensaje <cuenta> <persona>).')
            for account,meta in envio_comprador.stopped_today(now)]

def usd(value):
    return f'{float(value):,.2f}'.replace(',','X').replace('.',',').replace('X','.')

@vigilante
def gasto_ia(now):
    """The month's AI spend (knowledge.presupuesto, AI_MONTHLY_LIMIT_USD) at ALERT_CAP_THRESHOLD and spent: once a month each."""
    from knowledge import presupuesto
    status=presupuesto.status(now);spent,limit=status['month_usd'],status['monthly_limit_usd']
    if limit<=0:return []
    month=f'{_local(now):%Y-%m}';pct=round(cap_threshold()*100)
    if spent>=limit:
        return [Aviso(f'ia:mes:{month}:agotado',
            f'Barrio · Tope mensual de IA agotado: {usd(spent)} de {usd(limit)} USD (AI_MONTHLY_LIMIT_USD). Hasta el 1 del mes '
            'que viene, o hasta subirlo, se para toda llamada de IA pagada: borradores, piezas, el líder y la clasificación.',
            once='ever')]
    if spent>=limit*Decimal(str(cap_threshold())):
        return [Aviso(f'ia:mes:{month}:{pct}',
            f'Barrio · Gasto de IA del mes al {pct} %: {usd(spent)} de {usd(limit)} USD (AI_MONTHLY_LIMIT_USD). Al llegar al '
            'tope se para toda llamada de IA pagada (borradores, piezas, el líder, la clasificación) hasta el mes que viene.',
            once='ever')]
    return []

@vigilante
@por_miembro
def aceptacion_baja(now,member):
    """The member's ramp's last saved health cut (red.review_health) with enough mature invitations and an acceptance
    under OPERATOR_INVITE_ACCEPTANCE_MIN: once per sample."""
    from . import red
    health=red.ramp_state(now,member).get('health') or {}
    minimum=max(0.4,float(setting('OPERATOR_INVITE_ACCEPTANCE_MIN','0.40')))
    enough=max(20,int(setting('OPERATOR_INVITE_SAMPLE_MIN','20')))
    rate=health.get('rate')
    if rate is None or health.get('mature',0)<enough or rate>=minimum:return []
    return [Aviso(f'red:aceptacion:{str(health.get("sample_key",""))[:16]}',
        f'Barrio · Aceptación de invitaciones baja: {health.get("accepted",0)} de {health["mature"]} ({rate:.0%}), bajo el '
        f'{minimum:.0%} (OPERATOR_INVITE_ACCEPTANCE_MIN). La rampa baja una etapa y no sube en una semana; bajo el 25 % las '
        'invitaciones se pausan. Revisa en Personas a quién se está invitando.',once='ever')]

# --------------------------------------------------------------------------- what waits for Gustavo

@vigilante
@privado('Hay un mensaje sugerido listo')
def mensaje_sugerido(now):
    """A «Mensaje sugerido» card in Tu turno (respuestas._dm_rows): once each."""
    from . import alcance, respuestas
    return [Aviso(f'tuturno:{respuestas.card_id(row)}',
                  f'Barrio · Mensaje sugerido listo: {row.author_name or "alguien"} conversó contigo en tu post «{_words(row.piece.final_text)}» '
                  'y ya es contacto. El primer mensaje está redactado en Tu turno para que lo envíes tú desde LinkedIn.',once='ever')
            for row in respuestas._dm_rows(alcance.TODOS)]  # the machine's channel: every member's

@vigilante
@privado('Una conversación de LinkedIn espera respuesta')
def conversacion_espera(now):
    """A LinkedIn conversation Jev judged as business or waiting for his reply (conversaciones.needs_gustavo): once per
    inbound message. Never the message text: who, and the team's read."""
    from . import conversaciones
    from .models import Conversation
    alerts=[]
    for conversation in Conversation.objects.filter(last_from_me=False,last_message_at__gte=now-conversaciones.max_age()):
        if not conversaciones.needs_gustavo(conversation,now):continue
        alerts.append(Aviso(f'tuturno:{conversaciones.card_id(conversation)}',
            f'Barrio · {conversation.attendee_name or "Alguien"} te escribió por LinkedIn: {conversaciones.why(conversation) or "espera tu respuesta"}. '
            'Está en Tu turno; el equipo no responde mensajes.',once='ever'))
    return alerts

@vigilante
@privado('Hay seguimientos de compradores para hoy')
def seguimiento_vence_hoy(now):
    """Phase 4 (BUYER_SEQUENCE_ENABLED): the buyer follow-ups that wait for Gustavo today (ready in Tu turno, or due
    before the local day ends): one grouped message a day, the first time the watcher runs inside READ_WINDOW (the
    morning). Who and which follow-up; never the text."""
    from . import operador, secuencia_comprador
    if not secuencia_comprador.enabled() or not operador.within_read_window(now):return []
    items=secuencia_comprador.due_today(now)
    if not items:return []
    shown=', '.join(f'{name} ({secuencia_comprador.label(number).lower()})' for name,number,_ in items[:8])
    more=f' y {len(items)-8} más' if len(items)>8 else ''
    return [Aviso('comprador:seguimientos_hoy',
        f'Barrio · {len(items)} {"seguimiento" if len(items)==1 else "seguimientos"} de compradores para hoy: {shown}{more}. '
        'Están en Tu turno (o llegan al vencer, si no respondieron): los envías tú desde LinkedIn y marcas «Hecho, le escribí».')]

@vigilante
@privado('Un comprador respondió durante la secuencia')
def comprador_respondio(now):
    """Phase 4: a buyer replied while in the sequence (secuencia_comprador audits buyer.sequence_replied when it stops
    it): once per reply, in the same tick that saw it. Who and after which message; never her text."""
    from . import secuencia_comprador
    from .models import Contact
    if not secuencia_comprador.enabled():return []
    alerts=[]
    for event in AuditEvent.objects.filter(action=secuencia_comprador.REPLIED,created_at__gte=now-timedelta(days=2)).order_by('created_at'):
        meta=event.metadata or {}
        name=Contact.objects.filter(pk=event.target).values_list('display_name',flat=True).first() or 'Un comprador'
        cancelled=' y se cancelaron los seguimientos pendientes' if meta.get('cancelados') else ''
        alerts.append(Aviso(f'comprador:respondio:{event.pk}',
            f'Barrio · {name} respondió después de tu mensaje {meta.get("numero")} de 4. La secuencia se detuvo{cancelled}. '
            'Respóndele tú desde LinkedIn; el equipo no responde mensajes.',once='ever'))
    return alerts

@vigilante
def secuencia_sin_inbox(now):
    """Phase 4: follow-ups were due but the sequence waited because the inbox is off or was not read lately (it never
    assumes «she did not answer»): once a day, with the reason (unreported: the notice of just before midnight too)."""
    from . import secuencia_comprador
    if not secuencia_comprador.enabled():return []
    event=(unreported(AuditEvent.objects.filter(action=secuencia_comprador.WAITING),'comprador:secuencia_sin_inbox',now)
           .order_by('-created_at').first())
    if event is None:return []
    meta=event.metadata or {}
    return [Aviso('comprador:secuencia_sin_inbox',
        f'Barrio · La secuencia de compradores está detenida: {meta.get("motivo") or "no se leyó el inbox"}. '
        f'{meta.get("personas") or 0} seguimiento(s) vencido(s) esperan: sin leer el inbox no se sabe si respondieron y no se '
        'prepara ninguno. Enciende INBOX_ENABLED o revisa la cuenta y sus cupos de lectura.')]

# --------------------------------------------------------------------------- phase 6: her reply, the meeting, the reading

def _name(contact_id):
    from .models import Contact
    return Contact.objects.filter(pk=contact_id).values_list('display_name',flat=True).first() or 'Un comprador'

@vigilante
@privado('Un comprador está interesado')
def comprador_interesado(now):
    """Phase 6 (BUYER_REPLY_ENABLED): a buyer replied with interest (respuesta_comprador classified it «interesado»):
    once per reply, in the tick that classified it. Who; never her text."""
    from . import respuesta_comprador
    if not respuesta_comprador.enabled():return []
    return [Aviso(f'comprador:interesado:{event.pk}',
                  f'Barrio · Un comprador está interesado: {_name(event.target)} respondió con interés. Su respuesta, con tu enlace de '
                  'agenda, está en Tu turno: la envías tú desde LinkedIn.',once='ever')
            for event in AuditEvent.objects.filter(action=respuesta_comprador.CLASSIFIED,metadata__tipo='interesado',
                                                   created_at__gte=now-timedelta(days=2)).order_by('created_at')]

@vigilante
@privado('Hay una reunión agendada o reprogramada')
def reunion_agendada(now):
    """Phase 6: a meeting booked (the Cal.com webhook matched it, Gustavo associated it or marked «Agendó») or
    rescheduled: once per booking event. Who and when; the lead is in Tu turno."""
    from . import respuesta_comprador
    from .models import MeetingBooking
    if not respuesta_comprador.enabled():return []
    alerts=[]
    for event in AuditEvent.objects.filter(action='buyer.meeting_booked',created_at__gte=now-timedelta(days=2)).order_by('created_at'):
        meta=event.metadata or {}
        booking=MeetingBooking.objects.filter(pk=meta.get('reserva')).first()
        when=f' para el {_local(booking.start_at):%d/%m a las %H:%M}' if booking and booking.start_at else ''
        what='Reunión reprogramada' if meta.get('reprograma') else 'Reunión agendada'
        alerts.append(Aviso(f'comprador:reunion:{event.pk}',
            f'Barrio · {what} con {_name(event.target)}{when}. La máquina de LinkedIn terminó aquí: la entrega del lead está en Tu '
            'turno; crea la oportunidad con un toque.',once='ever'))
    return alerts

@vigilante
def reserva_sin_emparejar(now):
    """Phase 6: a Cal.com booking the team could not match with a buyer: once per booking."""
    from . import agenda_calcom, alcance, respuesta_comprador
    if not respuesta_comprador.enabled():return []
    # Slack names nobody (organizaciones, phase 5): only the date of the booking, the rest is in her Tu turno.
    return [Aviso(f'comprador:reserva:{booking.pk}',
                  'Barrio · Reserva de Cal.com sin emparejar'+(f' para el {_local(booking.start_at):%d/%m a las %H:%M}' if booking.start_at else '')+
                  ': no trae el identificador de tu enlace y ni el correo ni el nombre coinciden con un comprador. Dile al equipo de '
                  'quién es en Tu turno.',once='ever')
            for booking in agenda_calcom.unmatched(alcance.TODOS)]

@vigilante
def falta_enlace_agenda(now):
    """Phase 6: an interested buyer got no draft because CALCOM_BOOKING_URL is empty: once a day (unreported: the reply
    classified just before midnight too)."""
    from . import respuesta_comprador
    if not respuesta_comprador.enabled():return []
    count=unreported(AuditEvent.objects.filter(action=respuesta_comprador.NO_LINK),'comprador:falta_enlace_agenda',now).count()
    if not count:return []
    return [Aviso('comprador:falta_enlace_agenda',
        f'Barrio · Falta tu enlace de agenda (CALCOM_BOOKING_URL): {count} respuesta(s) de compradores que quieren hablar o piden '
        'información quedaron sin borrador. Están en Tu turno para que respondas tú; configura el enlace para que el equipo las redacte.')]

@vigilante
def lectura_semanal_embudo(now):
    """Phase 6: on Mondays, inside READ_WINDOW, the weekly reading of the buyer's funnel (lectura_embudo: where it
    breaks first, its cause and ONE change; the small sample is not judged), five lines at most, on the summaries
    channel. Once a week."""
    from . import operador, respuesta_comprador
    if not respuesta_comprador.enabled() or _local(now).weekday()!=0 or not operador.within_read_window(now):return []
    _,week=operador.period_starts(now)
    from . import lectura_embudo
    return [Aviso(f'comprador:lectura:{week.date().isoformat()}',lambda:lectura_embudo.text(now),once='ever',channel='resumen')]

def expiry_hours():
    """ALERT_PROPOSAL_EXPIRY_HOURS (12): proposals waiting for his approval that expire within this are grouped."""
    return timedelta(hours=_number('ALERT_PROPOSAL_EXPIRY_HOURS',12,1,48))

@vigilante
@por_miembro
def propuestas_por_caducar(now,member):
    """The member's proposals that only she approves (her OPERATOR_AUTONOMY=approval) expiring within
    ALERT_PROPOSAL_EXPIRY_HOURS (OPERATOR_PROPOSAL_TTL_HOURS, as autopiloto.tick expires them): one grouped message a day."""
    from . import miembros
    from .autopiloto import autonomy
    from .models import ActionProposal
    ttl=timedelta(hours=int(setting('OPERATOR_PROPOSAL_TTL_HOURS','48')));soon=[]
    for proposal in miembros.mine(ActionProposal.objects.select_related('piece').filter(state='proposed',execution__isnull=True),member):
        if autonomy(proposal.capability,member)!='approval':continue
        expires=(proposal.piece.scheduled_for if proposal.piece_id else proposal.created_at)+ttl
        if now<expires<=now+expiry_hours():soon.append((expires,proposal))
    if not soon:return []
    soon.sort(key=lambda item:item[0]);counts={}
    for _,proposal in soon:counts[capability_label(proposal.capability)]=counts.get(capability_label(proposal.capability),0)+1
    what=', '.join(f'{n} × {label}' for label,n in counts.items())
    return [Aviso('tuturno:caducan',
        f'Barrio · {len(soon)} propuesta(s) esperan tu aprobación y caducan en menos de {int(expiry_hours().total_seconds()//3600)} h '
        f'({what}); la primera caduca {at_text(soon[0][0],now)}. Apruébalas o recházalas en Tu turno; si no, caducan sin salir.')]

# --------------------------------------------------------------------------- what should have happened and did not

def post_late_minutes():
    """ALERT_POST_LATE_MINUTES (60): how late the daily post may be."""
    return timedelta(minutes=_number('ALERT_POST_LATE_MINUTES',60,10,12*60))

PIECE_STAGE={'preparing':'sigue preparándose','ready':'está lista pero sin publicación propuesta','blocked':'la verificación la bloqueó','failed':'su preparación falló',
             'awaiting_approval':'espera tu aprobación en Tu turno','scheduled':'está aprobada pero no salió',
             'publishing':'se está publicando','uncertain':'no se sabe si salió («¿Salió o no?» en Tu turno)',
             'failed_action':'la publicación falló','vetoed':'la vetaste','discarded':'el líder la descartó',
             'expired':'caducó sin publicarse','superseded':'se reemplazó por otra versión'}

@vigilante
@por_miembro
def post_del_dia(now,member):
    """The member's post of the day (her EDITORIAL_POST_TIME) not out ALERT_POST_LATE_MINUTES after its hour, when her
    editorial runs (CONT-09 not off and an account of hers that can publish). A day skipped on purpose says nothing. Once
    a day."""
    from . import editorial, miembros
    from .autopiloto import autonomy
    from .models import EditorialPiece
    if autonomy('CONT-09',member)=='off' or not editorial.can_publish(editorial.publishing_account(member)):return []
    today=_local(now).date()
    try:hour=editorial.scheduled_for(today,member)
    except ValueError:return []
    if now<hour+post_late_minutes():return []
    piece=miembros.mine(EditorialPiece.objects.filter(slot_date=today,second_of_day=False),member).order_by('-created_at').first()
    if piece is None:stage='no hay pieza preparada para hoy'
    elif piece.state==EditorialPiece.State.SKIPPED:return []
    else:
        action=editorial.latest_action(piece);status=editorial.status(piece,action)
        if status=='published':return []
        if status=='failed' and action is not None:status='failed_action'
        stage=f'la pieza {PIECE_STAGE.get(status,status)}'
    return [Aviso('nada:post_del_dia',
        f'Barrio · El post de hoy no salió a su hora ({hhmm(hour)}): {stage}. Míralo en el calendario.')]

def no_comments_hours():
    """ALERT_NO_COMMENTS_HOURS (24): window hours without one comment of his published on someone else's post."""
    return timedelta(hours=_number('ALERT_NO_COMMENTS_HOURS',24,4,24*7))

def _operator_window():
    from . import operador
    start,_,end=setting('OPERATOR_WINDOW','07:00-21:00').partition('-')
    return operador._minutes(start),operador._minutes(end)

@vigilante
@por_miembro
def sin_comentarios(now,member):
    """No INT-03 comment of the member written in the last ALERT_NO_COMMENTS_HOURS hours of OPERATOR_WINDOW, when they
    are expected (her INT-03 not off and active referents to comment on): once a day, with what happened to her drafts of
    that time."""
    from . import miembros
    from .autopiloto import autonomy
    from .models import ActionExecution, ActionProposal, Referent
    if autonomy('INT-03',member)=='off' or not Referent.objects.filter(active=True).exists():return []
    last=(miembros.mine(ActionExecution.objects.filter(proposal__capability='INT-03',wrote=True,state__in=['confirmed','sent','uncertain']),
                        member,'proposal__account').order_by('-started_at').values_list('started_at',flat=True).first())
    since=max(last or now-timedelta(days=7),now-timedelta(days=7))
    if window_time(since,now,_operator_window())<no_comments_hours():return []
    drafts=miembros.mine(ActionProposal.objects.filter(capability='INT-03',created_at__gte=since),member)
    counts={label:drafts.filter(state=state).count() for state,label in (('discarded','descartados'),('proposed','esperando'),
            ('approved','aprobados sin salir'),('expired','caducados'),('rejected','vetados'),('failed','fallidos'))}
    seen=', '.join(f'{n} {label}' for label,n in counts.items() if n) or 'ninguno'
    when=f'el último, {since_text(last,now)}' if last else 'ninguno en 7 días'
    return [Aviso('nada:comentarios',
        f'Barrio · Ningún comentario tuyo publicado en posts de otros en {int(no_comments_hours().total_seconds()//3600)} horas '
        f'de ventana ({when}). Borradores desde entonces: {seen}. Revisa el calendario («Mostrar lo que no salió»).')]

@vigilante
@por_miembro
def sin_invitaciones(now,member):
    """A weekday with the member's invitation ramp running (red on, her RED-02 not off, ramp enabled, neither paused nor
    at 0, and invitations of hers sent in the last 7 days) that closes without one: once, at the close of the window."""
    from . import miembros, operador, red
    from .autopiloto import autonomy
    if now<close_of_day(now) or operador.is_weekend(now) or not red.enabled() or autonomy('RED-02',member)=='off':return []
    if setting('OPERATOR_INVITE_RAMP_ENABLED','true').strip().lower()!='true':return []
    daily=min(operador.limits(now,member)['RED-02'][0],red.ramp_limits(None,now,member)[0])
    if daily<=0:return []
    day,_=operador.period_starts(now);sent=operador.writes(None,'RED-02',member)
    if sent.filter(started_at__gte=day).exists() or not sent.filter(started_at__gte=now-timedelta(days=7)).exists():return []
    from .models import ActionProposal
    waiting=miembros.mine(ActionProposal.objects.filter(capability='RED-02',state__in=['proposed','approved'],execution__isnull=True),
                          member).count()
    return [Aviso('nada:invitaciones',
        f'Barrio · Hoy no salió ninguna invitación con la rampa abierta (cupo {daily}). Propuestas de invitación sin salir: '
        f'{waiting}. Si no hay ninguna, no hay candidatos que encajen: revisa Personas y el descubrimiento.')]

def lead_discard_ratio():
    """ALERT_LEAD_DISCARD_RATIO (0.8) of ALERT_LEAD_DISCARD_MIN (5) or more reviews of the day."""
    return _number('ALERT_LEAD_DISCARD_RATIO',0.8,0.3,1.0),int(_number('ALERT_LEAD_DISCARD_MIN',5,1,100))

@vigilante
def lider_descarta(now):
    """The leader (Jev) discarded more than ALERT_LEAD_DISCARD_RATIO of what it reviewed today (operator.lead_reviewed),
    with at least ALERT_LEAD_DISCARD_MIN reviews: once a day."""
    from .operador import period_starts
    ratio,minimum=lead_discard_ratio();day,_=period_starts(now)
    decisions=list(AuditEvent.objects.filter(action='operator.lead_reviewed',created_at__gte=day,created_at__lt=day+timedelta(days=1),
                                            metadata__decision__in=['approve','discard']).values_list('metadata__decision',flat=True))
    discarded=decisions.count('discard')
    if len(decisions)<minimum or discarded<=ratio*len(decisions):return []
    return [Aviso('nada:lider_descarta',
        f'Barrio · El líder descartó {discarded} de {len(decisions)} borradores que revisó hoy ({discarded/len(decisions):.0%}). '
        'Casi nada sale: mira los motivos en el calendario («Mostrar lo que no salió»).')]

# --------------------------------------------------------------------------- the daily summary

def activity_lines(now):
    """The day in a few lines: comments on his posts, what went out, AI spend, errors and alerts."""
    from knowledge import presupuesto
    from . import operador, respuestas
    from .models import ActionExecution, Contact, Job, PostComment
    day,_=operador.period_starts(now);today={'created_at__gte':day,'created_at__lt':day+timedelta(days=1)}
    received=PostComment.objects.filter(own=False,commented_at__gte=day,commented_at__lt=day+timedelta(days=1)).count()
    # What the whole organization wrote today (every member's; what the caps count, operador.writes).
    written=lambda capability:ActionExecution.objects.filter(proposal__capability=capability,wrote=True,
                                                             started_at__gte=day,started_at__lt=day+timedelta(days=1)).count()
    pending=0
    for row in PostComment.objects.select_related('piece').filter(own=False,state__in=['new','asked','reply'],
                                                                  commented_at__gte=now-respuestas.window()):
        if row.state=='new' and 'turn' not in (row.decision or {}):continue
        pending+=int(_stuck(row) is not None)
    accepted=Contact.objects.filter(connected_at__gte=day,connected_at__lt=day+timedelta(days=1)).count()
    try:
        money=presupuesto.status(now)
        spend=f'{usd(money["today_usd"])} USD hoy; {usd(money["month_usd"])} de {usd(money["monthly_limit_usd"])} USD en el mes'
    except Exception:spend='sin dato (no se pudo leer el registro de gasto)'
    failed=Job.objects.filter(state__in=[Job.State.FAILED,Job.State.INTERRUPTED],finished_at__gte=day,finished_at__lt=day+timedelta(days=1)).count()
    alerts=AuditEvent.objects.filter(action=ACTION,**today).exclude(target__startswith='resumen:').count()
    return [f'• Comentarios en tus posts: {received} recibidos hoy, {written("INT-04")} respuestas publicadas, {pending} esperando respuesta',
            f'• Comentarios tuyos en posts de otros: {written("INT-03")}',
            f'• Red: {written("RED-01")} seguimientos, {written("RED-02")} invitaciones, {written("RED-04")} aceptaciones; '
            f'{accepted} personas nuevas en tu red',
            f'• IA: {spend}',
            f'• Trabajos fallidos o interrumpidos: {failed}; avisos enviados: {alerts}',*buyer_lines(now)]

def buyer_lines(now):
    """The buyer journey's messages (phases 3 and 4, only with one of them on): waiting in Tu turno and sent today, first
    messages and follow-ups apart, and the follow-ups cancelled today because she replied."""
    from . import mensajes_comprador, operador, secuencia_comprador
    from .models import BuyerDraft
    if not (mensajes_comprador.enabled() or mensajes_comprador.soft_enabled() or secuencia_comprador.enabled()):return []
    day,_=operador.period_starts(now);today={'closed_at__gte':day,'closed_at__lt':day+timedelta(days=1)}
    rows=BuyerDraft.objects.filter(kind=BuyerDraft.Kind.MESSAGE)
    split=lambda q:(q.filter(number=1).count(),q.filter(number__gt=1).count())
    p1,p2=split(rows.filter(state=BuyerDraft.State.READY));s1,s2=split(rows.filter(state=BuyerDraft.State.SENT,**today))
    cancelled=rows.filter(state=BuyerDraft.State.CANCELLED,**today).count()
    lines=[f'• Compradores: {p1+p2} mensajes esperan en Tu turno ({p1} primeros, {p2} seguimientos); hoy enviaste {s1+s2} '
           f'({s1} primeros, {s2} seguimientos)'+(f'; {cancelled} seguimientos cancelados porque respondieron' if cancelled else '')]
    from . import respuesta_comprador
    if respuesta_comprador.enabled():  # phase 6: the replies to what they wrote
        drafted,bare=respuesta_comprador.pending_counts(now)
        replied=BuyerDraft.objects.filter(kind=BuyerDraft.Kind.REPLY,state=BuyerDraft.State.SENT,**today).count()
        lines.append(f'• Respuestas a compradores: {drafted+bare} esperan en Tu turno ({drafted} con borrador, {bare} necesitan tu '
                     f'respuesta); hoy respondiste {replied}')
    return lines


def summary_lines(now):
    """One line per cap with used/cap, then the hours the comments of his posts were read: of each active member, under
    her name when there are several (one member, or none: exactly the lines of before)."""
    from . import miembros
    members=miembros.active_members();lines=[]
    for member in members:
        if len(members)>1:lines.append(f'{member.display_name}:')
        lines+=_member_summary_lines(now,member)
    return lines

def _member_summary_lines(now,member):
    account=_reader(member);lines=[]
    if account is not None:
        for scope,kind,used,cap in read_caps(account,now,member):lines.append(f'• Lecturas {scope}.{kind}: {used}/{cap}')
        from . import operador
        pools=operador.profile_read_pools(operador.member_of(member=member),now)
        lines.append(f'• Lecturas de perfil por parte: acciones {pools["acciones"]["usadas"]}/{pools["acciones"]["tope"]}, '
                     f'investigación {pools["investigacion"]["usadas"]}/{pools["investigacion"]["tope"]} '
                     f'(se juntan a las {hhmm(pools["corte"])})')
    for capability,used,daily in write_caps(now,member):lines.append(f'• Escrituras {capability} ({capability_label(capability)}): {used}/{daily}')
    if account is not None:
        from .operador import period_starts
        day,_=period_starts(now);hours={}
        for at in AuditEvent.objects.filter(action='replies.read',target=str(account.id),metadata__kind='comments',
                                            created_at__gte=day,created_at__lt=day+timedelta(days=1)).values_list('created_at',flat=True):
            hours[_local(at).hour]=hours.get(_local(at).hour,0)+1
        lines.append('• Lecturas de comentarios de tus posts por hora: '+
                     (' · '.join(f'{h:02d} h {n}' for h,n in sorted(hours.items())) or 'ninguna'))
    return lines

def summary_text(now):
    return '\n'.join([f'Barrio · Resumen del {_local(now):%d/%m} al cierre de la ventana ({hhmm(close_of_day(now))})',
                      *activity_lines(now),'Cupos del día (usado/tope):',*summary_lines(now)])

@vigilante
def resumen_diario(now):
    """At the close of the read window (SLACK_DAILY_SUMMARY, on with a webhook): the day's activity and every cap, once a
    day, on the summaries channel. Only while the flows' report is off (SLACK_ESTADO_FLUJOS=false): that report carries
    the same day by flow, and two summaries a day in one channel were what nobody read (19/11/2026)."""
    from . import flujos
    if not summary_enabled() or flujos.enabled() or now<close_of_day(now):return []
    return [Aviso('resumen:diario',lambda:summary_text(now),channel='resumen')]

# --------------------------------------------------------------------------- the state of every flow (flujos.py)

@vigilante
@por_miembro
def estado_de_flujos(now,member):
    """Every flow and its stages, on the summaries channel (Gustavo, 19/11/2026: «repórtame a Slack el estado de cada
    flujo y sus etapas»): the full report from SLACK_ESTADO_FLUJOS_HORA (18:00) and a short one from
    SLACK_ESTADO_FLUJOS_MANANA (08:45), once a day each (the key carries the slot). Built only when it goes out (lazy text):
    the report reads many tables and the tick runs every five minutes. Each active member gets hers (por_miembro); the
    machine's own lines go only in the first one's. Off with SLACK_ESTADO_FLUJOS=false."""
    from . import flujos
    slot=flujos.slot(now) if flujos.enabled() else None
    if slot is None:return []
    return [Aviso(f'estado:{slot}',lambda:flujos.text_for(now,member,morning=slot=='manana'),channel='resumen')]

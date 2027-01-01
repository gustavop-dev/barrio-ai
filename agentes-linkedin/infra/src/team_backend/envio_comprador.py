"""The automatic send of the soft first contact (Gustavo, 18 and 28/12/2026: «lo importante es que salgan los primeros
mensajes… no mandar nada es peor que mandar mensajes regulares»). Behind BUYER_SOFT_AUTO_SEND_ENABLED (default false):
off, nothing here runs and the pair is a card he copies and sends by hand, as before.

What goes out by itself, and nothing else: the soft pair (mensajes_comprador: a greeting and, apart, a casual question)
of a `listo` first message (BuyerDraft kind mensaje, number 1) that the lead approved, to a buyer who accepted the
invitation and with whom nothing was ever written. Replies, follow-ups 2–4, notes and every other first message stay
manual: only `send` below calls the connector's message_send.

- The veto: the card stays in Tu turno BUYER_SOFT_AUTO_SEND_VETO_MINUTES (60) from the tick that first sees it shown to
  him, and says the hour (delivery.auto_at). The minutes count only while a pair may start (`deadline`: inside
  OPERATOR_WINDOW and, with BUYER_SOFT_AUTO_SEND_WEEKDAYS_ONLY, the default, from Monday to Friday). Turning the switch
  off and on starts every waiting veto again (`switch`). Until then he may send it himself («Hecho, le escribí») or
  discard it («No escribirle»), as always.
- Preconditions, with what Barrio already keeps (no read of LinkedIn is made for them): she is in the step «aceptó» of
  the draft's attempt; nothing in her stored conversation or in her journey says she wrote (then the draft is retired:
  the conversation is his to answer) or that he wrote (then it stays manual); the inbox was read lately
  (secuencia_comprador.inbox_ready); no other member attends her; the text is not in a provisional voice. This is best
  effort (the inbox snapshot may be hours old): the real guard is the navegador service, which checks the same on the
  screen before typing (her degree, the empty thread, his one message last) and refuses otherwise. Never loosen it.
- One identifier per person: her stable profile id (ACoA…) when Barrio has it, else her public identifier, kept in
  delivery.to at the first send so the second message asks for her the same way (the service's record is keyed by it).
- The state machine, in BuyerDraft.delivery: pending → sending_first → first_sent → sending_second → sent. A send is
  claimed (sending_*) and committed BEFORE the service is called: a job that dies in the call leaves the claim, and a
  claim is never sent again (it settles as `uncertain`, or `first_only` for the second). `first_only`: the greeting
  left and the question did not (refused, uncertain or late): he sends it by hand. `uncertain`: nobody could verify
  the greeting. `manual`: refused before anything left; the card stays with the reason. Both left: `sent` is committed
  first and the close («Hecho») apart, tried again by `settle` if it fails. A job that ends without a trace gets
  another id (REQUEUES times, then manual): a dead job never blocks the account.
- Caps of the backend, apart from the service's: BUYER_SOFT_AUTO_SEND_DAILY (3, 0–10) pairs per rolling 24 h, one pair in
  flight per account, BUYER_SOFT_AUTO_SEND_SPACING_MINUTES (20) between pairs, only inside OPERATOR_WINDOW. A pair is
  the same draft the week's soft cap already counted when it became ready: sending it adds nothing to that count.
- No hammering: a `budget` refusal waits what the service says; two refusals in a local day, or the service's switch
  off or latched, stop the step for the account until the next day (buyer.dm_auto_stopped, one Slack line).
Every outcome is audited (buyer.dm_auto_*), never with the text of a message."""
import logging
import os
from datetime import timedelta
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from . import comprador, operador
from .connectors import ConnectorError, ConnectorUncertain, deferred, get_connector
from .models import AuditEvent, BuyerDraft, BuyerJourney, BuyerTouch, ConnectorAccount, Conversation, Job
from .permissions import require

logger=logging.getLogger(__name__)

JOB='send_buyer_message'
PROVIDERS=('fake','directo')  # the account that reads and writes LinkedIn through the navegador service (or its simulation)
PENDING,SENDING_FIRST,FIRST_SENT,SENDING_SECOND='pending','sending_first','first_sent','sending_second'
SENT,FIRST_ONLY,UNCERTAIN,MANUAL='sent','first_only','uncertain','manual'
IN_FLIGHT=(SENDING_FIRST,FIRST_SENT,SENDING_SECOND)
HELD=IN_FLIGHT+(FIRST_ONLY,UNCERTAIN,SENT)  # something left, or may have: the card stays even once the inbox shows his message
                                         # (a READY draft whose delivery is `sent` only waits for its close: _close)
STALE=timedelta(minutes=5)         # a claim older than this belongs to a job that died (a message operation lasts < 2 min)
PAIR_MAX_GAP=timedelta(minutes=30)  # a question this long after its greeting is no longer a pair: he sends it by hand
REFUSALS_PER_DAY=2                 # refusals of the service before anything left that stop the account's step for the day
DEFER_WAIT,DEFER_BOUNDS=timedelta(minutes=10),(timedelta(minutes=1),timedelta(hours=6))
REQUEUES=3   # jobs of one send that ended without a trace (killed, cancelled, failed before the claim) before it is left to him
DEFERRALS=4  # tries of a greeting the service did not take (not its budget: unreachable, busy, not ready) before it is left to him
SCHEDULED,FIRST_SENT_ACTION,SENT_ACTION='buyer.dm_auto_scheduled','buyer.dm_auto_first_sent','buyer.dm_auto_sent'
FIRST_ONLY_ACTION,UNCERTAIN_ACTION,REFUSED='buyer.dm_auto_first_only','buyer.dm_auto_uncertain','buyer.dm_auto_refused'
DEFERRED,STOPPED='buyer.dm_auto_deferred','buyer.dm_auto_stopped'
SWITCH_ON,SWITCH_OFF='buyer.dm_auto_switch_on','buyer.dm_auto_switch_off'  # per account: off→on starts every veto again
DAYS=('lunes','martes','miércoles','jueves','viernes','sábado','domingo')
SYSTEM_KINDS=('message_off','message_latched')  # not about her: every send of the account would be refused the same way
# Why the service did not send, in plain words after «porque» (linkedin_directo.servicio.MESSAGE_KINDS and the allowlist).
REASONS={
    'message_off':'el envío de mensajes está apagado en el servicio del navegador',
    'message_latched':'el servicio dejó de enviar mensajes después de dos envíos que no pudo comprobar, y alguien tiene que revisarlo',
    'message_screen':'LinkedIn mostró una pantalla que el equipo no reconoce',
    'message_wall':'LinkedIn no deja escribirle (pide InMail, Premium o conectar primero)',
    'message_degree':'LinkedIn no muestra a la persona como conexión de primer grado',
    'message_thread':'la conversación no está como se esperaba: la persona escribió o ya hay otros mensajes',
    'message_draft':'el cuadro de mensajes ya tenía un texto escrito',
    'message_repeated':'ese mensaje ya tuvo un intento antes',
    'invalid':'el servicio no aceptó el texto (un enlace, una mención o un formato que no admite)',
    'refused':'el servicio no aceptó el texto (un enlace, una mención o un formato que no admite)',
}
OTHER_REASON='LinkedIn o el servicio del navegador lo rechazaron'

def _int(name,default,low,high):
    try:value=int(os.environ.get(name,str(default)).strip())
    except ValueError:value=default
    return min(max(value,low),high)

def enabled():
    """BUYER_SOFT_AUTO_SEND_ENABLED=true: the team sends the soft pair itself. Off (the default), nothing here runs."""
    return os.environ.get('BUYER_SOFT_AUTO_SEND_ENABLED','false').strip().lower()=='true'

def active():
    """The automatic send needs its switch and the soft first message's: a card that is not shown is never sent."""
    from . import mensajes_comprador
    return enabled() and mensajes_comprador.soft_enabled()

def veto():
    """BUYER_SOFT_AUTO_SEND_VETO_MINUTES (60, 10–1440): how long the card waits in Tu turno before the team sends it."""
    return timedelta(minutes=_int('BUYER_SOFT_AUTO_SEND_VETO_MINUTES',60,10,1440))

def daily():
    """BUYER_SOFT_AUTO_SEND_DAILY (3, 0–10): pairs the team starts per rolling 24 h and account. 0 sends nothing."""
    return _int('BUYER_SOFT_AUTO_SEND_DAILY',3,0,10)

def spacing():
    """BUYER_SOFT_AUTO_SEND_SPACING_MINUTES (20, 10–240): between the start of one pair and the next, to another person."""
    return timedelta(minutes=_int('BUYER_SOFT_AUTO_SEND_SPACING_MINUTES',20,10,240))

def pair_gap():
    """BUYER_SOFT_AUTO_SEND_PAIR_SECONDS (60, 20–600): the question never leaves sooner than this after the greeting. The
    service enforces its own (NAVEGADOR_MENSAJES_ESPACIO_PAR_S): a `budget` refusal of it waits what it says."""
    return timedelta(seconds=_int('BUYER_SOFT_AUTO_SEND_PAIR_SECONDS',60,20,600))

def weekdays_only():
    """BUYER_SOFT_AUTO_SEND_WEEKDAYS_ONLY (true): no pair starts on a Saturday or a Sunday; its hour moves to Monday's window."""
    return os.environ.get('BUYER_SOFT_AUTO_SEND_WEEKDAYS_ONLY','true').strip().lower()!='false'

def _when(value):
    at=parse_datetime(str(value)) if value else None
    return at if at and at.tzinfo else None

def _audit(at,action,target,**metadata):
    """An audit line dated at the moment the step decided with (`at`): the caps and the day's stop are counted from these."""
    AuditEvent.objects.create(actor=None,action=action,target=str(target),metadata=metadata,created_at=at)

def _meta(row,account,**more):
    return dict(contact=str(row.contact_id),account=str(account.id),**more)

# --------------------------------------------------------------------------- what may go out

def eligible(row):
    """Only this is ever sent: a ready first message (number 1) that is the soft pair, not written in a provisional
    voice (organizaciones, phase 7: nothing in a provisional voice goes out without a person)."""
    from . import mensajes_comprador, voz
    return (row.kind==BuyerDraft.Kind.MESSAGE and row.number==1 and row.state==BuyerDraft.State.READY
            and mensajes_comprador.soft_draft(row) and len(mensajes_comprador.parts(row.text))==2
            and (row.voice or {}).get('tipo')!=voz.PROVISIONAL_KIND)

def held(row):
    """Something of this draft left, or may have: mensajes_comprador keeps its card while he has something to do."""
    return (row.delivery or {}).get('state') in HELD

def identifier(contact):
    """The ONE form she is asked for by: her public identifier when Barrio has it, else her profile id. Kept in
    delivery.to at the first send: the second asks the same way. Real account, 29/12/2026: asked for by profile id
    (ACoA…), LinkedIn keeps that address in the page while every link of her own top card carries the public
    identifier, so the service read them as another person's and refused both first sends («enlaces a perfiles de otras
    personas»). The public identifier is the form the probes proved; if she renamed it the profile does not load as
    hers and the service refuses."""
    pid=(contact.provider_user_id or '').strip()
    return (contact.public_identifier or '').strip() or pid

def text_issue(row):
    """'' or why the service would not take one of the two texts (rutas.message_text, the one rule of the allowlist, the
    service and the simulation: a link, «@» at the start of a word, control characters, too long). Known before trying:
    such a pair is his to send, and is not a refusal of the service."""
    from linkedin_directo import rutas
    from . import mensajes_comprador
    for number,part in enumerate(mensajes_comprador.parts(row.text),1):
        why=rutas.message_text(part)
        if why:return f'el mensaje {number} es un texto {why}, y el servicio no lo admite'
    return ''

def _window():
    start,_,end=os.environ.get('OPERATOR_WINDOW','07:00-21:00').partition('-')
    return operador._minutes(start),operador._minutes(end)

def sendable(at):
    """A pair may start at `at`: inside OPERATOR_WINDOW and, with WEEKDAYS_ONLY, not on a weekend."""
    return operador.within_window(at) and not (weekdays_only() and operador.is_weekend(at))

def in_hours(at):
    """`at`, or the next moment a pair may start (the next opening of OPERATOR_WINDOW, on a weekday with WEEKDAYS_ONLY)
    when `at` is not one: the hour the card says is one a send can really happen at."""
    if sendable(at):return at
    start,_=_window()
    local=at.astimezone(operador.local_tz());day=local.replace(hour=0,minute=0,second=0,microsecond=0)
    for offset in range(9):
        opening=day+timedelta(days=offset,minutes=start)
        if opening>local and sendable(opening):return opening
    return at

def deadline(start,wait):
    """`start` plus `wait` counted only while a pair may start: a card that shows at 20:30, at night or on a weekend still
    gets its whole veto with him able to see it inside the working hours (the rest of it runs from the next opening)."""
    _,end=_window();at=in_hours(start);left=wait
    for _ in range(64):
        local=at.astimezone(operador.local_tz())
        close=local.replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(minutes=end)
        if at+left<close:return at+left
        following=in_hours(close)
        if following<=at:break
        left-=max(close-at,timedelta(0));at=following
    return at+left

def effective(delivery,now):
    """The state as it is at `now`, whether or not a tick settled it yet: a claim nobody finished is an uncertain send,
    and a greeting whose question did not leave in PAIR_MAX_GAP is a greeting alone. Pure."""
    state=(delivery or {}).get('state','')
    if state in (SENDING_FIRST,SENDING_SECOND):
        claimed=_when(((delivery.get('first') if state==SENDING_FIRST else delivery.get('second')) or {}).get('claimed_at'))
        if claimed is None or now-claimed>STALE:return UNCERTAIN if state==SENDING_FIRST else FIRST_ONLY
    if state==FIRST_SENT:
        first=_when((delivery.get('first') or {}).get('at'))
        if first is None or now-first>PAIR_MAX_GAP:return FIRST_ONLY
    return state

def stalled(row):
    """The question of a pair whose greeting left cannot go now: the switch is off, or the account or the machine is paused."""
    account=row.contact.account
    return not active() or account.paused or operador.globally_paused() or account.provider not in PROVIDERS

def in_flight(row,now=None):
    """The team is sending this pair right now: he must not close the card until it ends (mensajes_comprador.close). Not
    while the question cannot go (`stalled`): then the card is his to finish."""
    state=effective(row.delivery,now or timezone.now())
    if state==FIRST_SENT and stalled(row):return False
    return state in IN_FLIGHT

def threads(contact):
    """Her stored conversations (the inbox snapshot): by the contact, or by her profile id when the chat is not linked."""
    who=Q(contact=contact)
    if contact.provider_user_id:who|=Q(attendee_provider_id=contact.provider_user_id)
    return Conversation.objects.filter(account_id=contact.account_id).filter(who)

def written(contact):
    """(she wrote, he wrote), from what the inbox read kept: the visible messages of her threads, or the chat list's last
    message for a thread not read yet. Nothing is read from LinkedIn here."""
    hers=his=False
    for chat in threads(contact):
        if chat.messages:
            shown=[m for m in chat.messages if not m.get('hidden')]
            hers=hers or any(not m.get('from_me') for m in shown);his=his or any(m.get('from_me') for m in shown)
        elif chat.last_message_at:
            if chat.last_from_me:his=True
            else:hers=True
    return hers,his

def precheck(row,now):
    """(verdict, reason) for the pair's first message, with what Barrio keeps: 'ok'; 'skip' (not this code's to send, the
    card or its retirement follow their own rules); 'wait' (nothing changes, tried later); 'retire' (she wrote: the draft
    no longer applies); 'manual' (the team will not send it, he may)."""
    from . import mensajes_comprador, registro, secuencia_comprador
    from .respuestas import _dm_rows
    from . import alcance
    Kind=BuyerTouch.Kind;Step=BuyerJourney.Step
    if not eligible(row):return 'skip','El borrador ya no es un par suave listo.'
    contact=row.contact
    journey=BuyerJourney.objects.filter(contact=contact).first()
    if journey is None or journey.attempt!=row.attempt or journey.step!=Step.ACCEPTED:return 'skip','Ya no está en el paso «aceptó».'
    if not mensajes_comprador.visible(row) or (row.show_at and row.show_at>now):return 'skip','La tarjeta no está en Tu turno.'
    if any(r.contact_id==contact.pk for r in _dm_rows(alcance.TODOS)):return 'skip','Una conversación en su post tiene su propia tarjeta.'
    if registro.draft_issue(contact):return 'skip','Otra persona del equipo la atiende.'
    touches=comprador._touches(journey)
    began=max((t.at for t in touches if t.kind==Kind.RETRY),default=None)
    mine=[t for t in touches if began is None or t.at>=began]
    hers,his=written(contact)
    if hers or any(t.kind in (Kind.OPENED_CONVERSATION,Kind.REPLIED_MESSAGE) for t in mine):
        return 'retire','La persona escribió: la conversación la responde quien lleva la cuenta, desde LinkedIn.'
    if his or any(t.kind in (Kind.MESSAGE,Kind.MESSAGE_SEEN,Kind.NO_MESSAGE) for t in mine):
        return 'manual','ya hay un mensaje tuyo en la conversación con la persona'
    fresh,why=secuencia_comprador.inbox_ready(contact.account,now)
    if not fresh:return 'wait','falta leer la bandeja de LinkedIn para saber que no te escribió: '+why
    return 'ok',''

# --------------------------------------------------------------------------- the account's caps

def _events(account,actions,since):
    return AuditEvent.objects.filter(action__in=actions,metadata__account=str(account.id),created_at__gte=since)

def started(account,now):
    """Pairs whose greeting left, or may have, in the last 24 h (the daily cap), newest first."""
    return _events(account,[FIRST_SENT_ACTION,UNCERTAIN_ACTION],now-timedelta(hours=24)).order_by('-created_at')

def blocked(account,now):
    """The step stopped for this local day (two refusals, or the service's switch off or latched)."""
    return AuditEvent.objects.filter(action=STOPPED,target=str(account.id),created_at__gte=_since(account,now)).exists()

def _since(account,now):
    """From when refusals and the day stop count: the local day, or the last time the switch went on if that is later.
    Turning the switch off and on is the operator's reset after fixing what made the service refuse."""
    day,_=operador.period_starts(now)
    on=(AuditEvent.objects.filter(action=SWITCH_ON,target=str(account.id)).order_by('-created_at')
        .values_list('created_at',flat=True).first())
    return max(day,on) if on else day

def _stop_day(account,now,kind,why):
    if blocked(account,now):return
    _audit(now,STOPPED,account.id,account=str(account.id),kind=kind,motivo=why[:300])

def caps(account,now,row=None):
    """'' or why no (other) pair of the account may start now: one in flight, the day's stop, the daily cap, the spacing.
    The step checks it, and the job again under the account's lock (`row`: the pair the job is about to start)."""
    others=_rows(account,IN_FLIGHT)
    if row is not None:others=others.exclude(pk=row.pk)
    if others.exists():return 'Ya hay otro par saliendo en la cuenta.'
    if blocked(account,now):return 'El envío automático está detenido por hoy.'
    recent=list(started(account,now)[:daily() or 1])
    if len(recent)>=daily():return 'Se alcanzó el tope diario de pares.'
    if recent and now-recent[0].created_at<spacing():return 'Todavía no pasa el espacio entre un par y el siguiente.'
    return ''

def _refusals(account,now):
    return _events(account,[REFUSED,FIRST_ONLY_ACTION],_since(account,now)).filter(metadata__counted=True).count()

# --------------------------------------------------------------------------- the autopilot's step

def _rows(account,states):
    return (BuyerDraft.objects.select_related('contact__account').filter(contact__account=account,kind=BuyerDraft.Kind.MESSAGE,number=1,
                                                                        state=BuyerDraft.State.READY,delivery__state__in=list(states)))

def _locked(pk):
    return BuyerDraft.objects.select_for_update(of=('self',)).select_related('contact__account').get(pk=pk)

def switch(account,now):
    """Whether the automatic send is on, noticing when it changes for the account (one read of its own audit a tick;
    nothing else is read while off). Off→on starts the veto of every pair that still waits: what he read on a card
    while the switch was off («lo envías tú») never becomes a send he had no time to stop."""
    on=active()
    last=(AuditEvent.objects.filter(action__in=[SWITCH_ON,SWITCH_OFF],target=str(account.id)).order_by('-created_at')
          .values_list('action',flat=True).first())
    if on and last!=SWITCH_ON:
        _audit(now,SWITCH_ON,account.id,account=str(account.id));restamp(account,now)
    elif not on and last==SWITCH_ON:
        _audit(now,SWITCH_OFF,account.id,account=str(account.id))
    return on

def restamp(account,now):
    count=0
    # A pair the service refused for an unrecognised screen left nothing: with the switch on again it waits once more.
    for row in list(_rows(account,[PENDING]))+[r for r in _rows(account,[MANUAL]) if (r.delivery or {}).get('kind')=='message_screen']:
        with transaction.atomic():
            row=_locked(row.pk)
            state=(row.delivery or {}).get('state')
            if row.state!=BuyerDraft.State.READY or not (state==PENDING or (state==MANUAL and (row.delivery or {}).get('kind')=='message_screen')):continue
            if state==MANUAL:_save(row,state=PENDING,reason=None,refused_at=None,first=None,to=None)
            at=deadline(now,veto())
            _save(row,auto_at=at.isoformat(),stamped_at=now.isoformat(),waiting=None,kind=None,retry_at=None)
            _audit(now,SCHEDULED,row.pk,**_meta(row,account,auto_at=at.isoformat(),restamp=True));count+=1
    return count

def stamp(account,now):
    """The first tick that sees a ready pair SHOWN to him in Tu turno starts its veto: delivery.auto_at is the hour the
    card says, `veto()` later counted inside the hours a pair may start (`deadline`). Shown: what mensajes_comprador.cards
    shows (precheck is not 'skip': her step, the card's hour, no RSP-07 card of hers, nobody else attending her). A card
    that was already waiting when the switch was turned on gets the whole veto from now too. A pair with a text the
    service would not take (`text_issue`) is his from the start."""
    count=0
    rows=(BuyerDraft.objects.select_related('contact__account').filter(contact__account=account,kind=BuyerDraft.Kind.MESSAGE,number=1,
                                                                      state=BuyerDraft.State.READY,delivery={})
          .filter(Q(show_at__isnull=True)|Q(show_at__lte=now)))
    for row in rows:
        if not eligible(row) or precheck(row,now)[0]=='skip':continue
        issue=text_issue(row)
        if issue:
            done=BuyerDraft.objects.filter(pk=row.pk,state=BuyerDraft.State.READY,delivery={}).update(
                delivery={'state':MANUAL,'kind':'text','reason':issue,'stamped_at':now.isoformat(),'refused_at':now.isoformat(),'tries':0})
            if done:_audit(now,REFUSED,row.pk,**_meta(row,account,kind='text',part=1,counted=False))
            continue
        at=deadline(now,veto())
        done=BuyerDraft.objects.filter(pk=row.pk,state=BuyerDraft.State.READY,delivery={}).update(
            delivery={'state':PENDING,'auto_at':at.isoformat(),'stamped_at':now.isoformat(),'tries':0})
        if done:
            _audit(now,SCHEDULED,row.pk,**_meta(row,account,auto_at=at.isoformat()));count+=1
    return count

def settle(account,now):
    """Write down what `effective` already says: a claim whose job died becomes `uncertain` (or `first_only` for the
    second message), and a greeting whose question did not leave in time, `first_only`. Never while a job of the account
    is queued or running."""
    count=0
    for row in _rows(account,IN_FLIGHT):
        state=effective(row.delivery,now)
        if state==row.delivery.get('state'):continue
        with transaction.atomic():
            row=_locked(row.pk)
            if row.state!=BuyerDraft.State.READY or effective(row.delivery,now)!=state or state not in (UNCERTAIN,FIRST_ONLY):continue
            before=row.delivery.get('state')
            if state==UNCERTAIN:_uncertain(row,account,now,'el trabajo se interrumpió mientras enviaba el saludo')
            elif before==SENDING_SECOND:_first_only(row,account,now,'uncertain','no se pudo comprobar si el segundo mensaje salió',counted=False)
            else:_first_only(row,account,now,'late','el segundo mensaje no alcanzó a salir a tiempo',counted=False)
            count+=1
    for row in _rows(account,[SENT]):  # both left and the close failed: only the close is tried again
        count+=int(_close(row.pk,now))
    return count

def _dead(row,part):
    """The job of this try already ended and the pair still waits for it: it ended without a trace (killed before its
    claim, cancelled, failed on a permission or before reading the draft). Every exit of `send` that leaves a pair
    waiting gives it another try number; a job that claimed left the claim, which is never this state."""
    tries=int((row.delivery or {}).get('tries',0))
    return (Job.objects.filter(kind=JOB,params__draft=str(row.pk),params__part=part,params__try=tries)
            .exclude(state__in=[Job.State.QUEUED,Job.State.RUNNING]).exists())

def _revive(row,account,now,part):
    """A dead job's send gets another job id (tries), REQUEUES times; then it is left to him with the reason. Nothing of
    this message left: no claim was made. Returns the row to queue, or None."""
    with transaction.atomic():
        row=_locked(row.pk)
        if row.state!=BuyerDraft.State.READY or (row.delivery or {}).get('state')!=(PENDING if part==1 else FIRST_SENT):return None
        count=int(row.delivery.get('requeues',0))+1
        if count>REQUEUES:
            if part==1:_manual(row,account,now,'dead_job','el trabajo que los enviaba terminó varias veces sin enviar nada',counted=False)
            else:_first_only(row,account,now,'dead_job','el trabajo que lo enviaba terminó varias veces sin enviarlo',counted=False)
            return None
        _save(row,tries=int(row.delivery.get('tries',0))+1,requeues=count)
        _audit(now,DEFERRED,row.pk,**_meta(row,account,kind='dead_job',part=part))
        return row

def step(account,now=None):
    """The autopilot's send step (autopiloto._buyer_sends): the (draft, 1 | 2) whose message is to be sent now, or None.
    It starts the veto of the cards it sees, settles what a dead job left, and picks: the second message of the pair in
    flight when its gap passed; else, with no pair in flight, inside OPERATOR_WINDOW and within the caps, the first
    message of the pending pair whose veto ended first and whose preconditions hold."""
    now=now or timezone.now()
    if not active() or account.provider not in PROVIDERS:return None
    if Job.objects.filter(kind=JOB,state__in=[Job.State.QUEUED,Job.State.RUNNING],params__account=str(account.id)).exists():return None
    stamp(account,now);settle(account,now)  # a paused account still writes down what a dead job left
    if account.paused:return None
    flight=_rows(account,IN_FLIGHT).first()
    if flight is not None:
        if flight.delivery.get('state')!=FIRST_SENT:return None  # a claim younger than STALE: its job may still be ending
        after=_when(flight.delivery.get('second_after'))
        if after is not None and after>now:return None
        if _dead(flight,2):flight=_revive(flight,account,now,2)
        return (flight,2) if flight is not None else None
    if not sendable(now) or caps(account,now):return None
    rows=[row for row in _rows(account,[PENDING]) if (_when(row.delivery.get('auto_at')) or now)<=now
          and (_when(row.delivery.get('retry_at')) or now)<=now]
    for row in sorted(rows,key=lambda r:(_when(r.delivery.get('auto_at')) or now,str(r.pk))):
        verdict,why=precheck(row,now)
        if verdict=='ok':
            if _dead(row,1):  # never the same dead job id again, and never a dead row in front of the account's other cards
                row=_revive(row,account,now,1)
                if row is None:continue
            return row,1
        with transaction.atomic():
            row=_locked(row.pk)
            if row.state!=BuyerDraft.State.READY or (row.delivery or {}).get('state')!=PENDING:continue
            if verdict=='retire':_retire(row,account,now,why)
            elif verdict=='manual':_manual(row,account,now,'precheck',why,counted=False)
            elif verdict=='wait' and row.delivery.get('waiting')!=why:
                row.delivery=dict(row.delivery,waiting=why);row.save(update_fields=['delivery'])
    return None

# --------------------------------------------------------------------------- outcomes (the row is locked by the caller)

def _save(row,**changes):
    row.delivery={k:v for k,v in dict(row.delivery or {},**changes).items() if v is not None}
    row.save(update_fields=['delivery'])

def _notify(account,title,detail):
    from .notificaciones import avisar, de_cuenta
    avisar('dm_ready',title,detail,member=de_cuenta(account))

def _name(row):
    return row.contact.display_name or 'Alguien'

def _retire(row,account,now,why):
    """She wrote before the greeting left: nothing is sent and the draft no longer applies (as mensajes_comprador._retire
    closes a first message whose person moved on)."""
    State=BuyerDraft.State
    row.state=State.REPLACED;row.closed_at=now;row.closed_note=why[:1000]
    row.delivery=dict(row.delivery or {},state=MANUAL,kind='she_wrote',reason=why)
    row.save(update_fields=['state','closed_at','closed_note','delivery'])
    _audit(now,'buyer.draft_retired',row.contact_id,tipo=row.kind,borrador=str(row.pk),estado=State.REPLACED,motivo=why)

def _manual(row,account,now,kind,why,counted=True):
    """Refused before anything left: the card stays for him to send by hand, with the reason. `counted`: a refusal of the
    service (two in a local day stop the account's step until tomorrow)."""
    _save(row,state=MANUAL,kind=kind,reason=why,refused_at=now.isoformat(),waiting=None,retry_at=None)
    _audit(now,REFUSED,row.pk,**_meta(row,account,kind=kind,part=1,counted=counted))
    if counted and _refusals(account,now)>=REFUSALS_PER_DAY:
        _stop_day(account,now,kind,f'{REFUSALS_PER_DAY} envíos rechazados hoy antes de salir; el último porque {why}')

def _uncertain(row,account,now,why):
    """Nobody could verify the greeting: never sent again. The card says so and he checks LinkedIn."""
    _save(row,state=UNCERTAIN,kind='uncertain',reason=why,uncertain_at=now.isoformat(),waiting=None,retry_at=None)
    _audit(now,UNCERTAIN_ACTION,row.pk,**_meta(row,account,part=1))
    _notify(account,f'Revisa en LinkedIn el mensaje a {_name(row)}',
            'El equipo intentó enviar el saludo y no se pudo comprobar si salió. No se reintenta solo; está en Tu turno.')

def _first_only(row,account,now,kind,why,counted=True):
    """The greeting left and the question did not (refused, uncertain or late): never retried; he sends it by hand."""
    _save(row,state=FIRST_ONLY,kind=kind,reason=why,first_only_at=now.isoformat(),waiting=None,retry_at=None)
    _audit(now,FIRST_ONLY_ACTION,row.pk,**_meta(row,account,kind=kind,part=2,counted=counted))
    if kind=='uncertain':
        _notify(account,f'Revisa en LinkedIn el segundo mensaje a {_name(row)}',
                'El equipo envió el saludo y no pudo comprobar si la pregunta salió: puede que haya salido. Míralo en LinkedIn antes de enviarla; está en Tu turno.')
    elif kind=='message_thread':
        _notify(account,f'Mira la conversación con {_name(row)}',
                'El equipo envió el saludo y no envió la pregunta porque la conversación cambió: puede que te haya respondido. Mírala en LinkedIn; está en Tu turno.')
    else:
        _notify(account,f'Falta el segundo mensaje a {_name(row)}',
                'El equipo envió el saludo, pero la pregunta no salió. Está en Tu turno lista para copiar: envíala tú.')
    if counted and _refusals(account,now)>=REFUSALS_PER_DAY:
        _stop_day(account,now,kind,f'{REFUSALS_PER_DAY} envíos rechazados hoy; el último porque {why}')

def _wait(row,account,now,wait,kind,why,part,until=None):
    """Nothing left and it may be tried again: the pair waits (retry_at, or second_after for the question), with a new
    job id for the next try (tries). `until`: the exact moment, instead of `wait` within DEFER_BOUNDS."""
    at=until or now+min(max(wait,DEFER_BOUNDS[0]),DEFER_BOUNDS[1])
    changes={'tries':int((row.delivery or {}).get('tries',0))+1,'waiting':why,'kind':kind}
    if part==1:changes.update(state=PENDING,retry_at=at.isoformat())
    else:changes.update(state=FIRST_SENT,second_after=at.isoformat())
    _save(row,**changes)
    _audit(now,DEFERRED,row.pk,**_meta(row,account,kind=kind,part=part,retry_at=at.isoformat()))

def _tomorrow(now):
    day,_=operador.period_starts(now)
    return in_hours(day+timedelta(days=1))

def _refused(row,account,now,part,exc):
    """A definite refusal of the service: nothing of THIS message left. By kind: a pause stops the account; its budget
    (or a busy browser) waits; its switch off or latched stops the account's day and the pair waits for tomorrow; she
    wrote or the thread is not as expected, and everything else: manual (first_only for the question)."""
    kind=getattr(exc,'kind','') or 'error';why=REASONS.get(kind,OTHER_REASON)
    if getattr(exc,'pause',False):
        operador.set_account_pause(account,f'Envío de mensajes detenido por el proveedor: {exc}')
        if part==1:return _wait(row,account,now,DEFER_BOUNDS[1],kind,'la cuenta quedó en pausa',1)
        return _first_only(row,account,now,kind,'la cuenta quedó en pausa antes de enviar el segundo mensaje',counted=False)
    if deferred(exc):
        wait=timedelta(seconds=exc.retry_after) if getattr(exc,'retry_after',None) else DEFER_WAIT
        first=_when((row.delivery.get('first') or {}).get('at'))
        if part==2 and first and now+max(wait,DEFER_BOUNDS[0])>first+PAIR_MAX_GAP:
            return _first_only(row,account,now,kind,'el servicio no tenía cupo para el segundo mensaje a tiempo',counted=False)
        if part==1 and kind!='budget':  # the service did not take the call: a few tries, then it is his (never a day's refusal)
            count=int(row.delivery.get('deferrals',0))+1
            if count>=DEFERRALS:
                return _manual(row,account,now,kind,f'el servicio del navegador no recibió el envío en {DEFERRALS} intentos',counted=False)
            _save(row,deferrals=count)
        return _wait(row,account,now,wait,kind,'el servicio del navegador pidió esperar',part)
    if kind in SYSTEM_KINDS:
        _stop_day(account,now,kind,why)
        if part==1:return _wait(row,account,now,DEFER_WAIT,kind,why,1,until=_tomorrow(now))
        return _first_only(row,account,now,kind,why,counted=False)
    if part==2:return _first_only(row,account,now,kind,why,counted=kind!='message_thread')
    if kind=='message_repeated':return _uncertain(row,account,now,'el servicio dice que ese mensaje ya tuvo un intento antes')
    return _manual(row,account,now,kind,why,counted=kind!='message_thread')

def _close(pk,now):
    """Both messages left and delivery says `sent` (committed): close the card exactly as «Hecho, le escribí» closes it
    (state enviado, the contact's history, the journey's step mensaje_1 through its «mensaje» touch), by the team.
    Whatever fails here never makes the pair look unsent: the draft stays `sent` and `settle` tries the close again."""
    from . import mensajes_comprador
    try:
        with transaction.atomic():
            row=_locked(pk)
            if row.state!=BuyerDraft.State.READY or (row.delivery or {}).get('state')!=SENT:return False
            account=row.contact.account
            first=_when((row.delivery.get('first') or {}).get('at')) or now
            second=_when((row.delivery.get('second') or {}).get('at')) or now
            tz=operador.local_tz()
            note=f'Enviado por el equipo: el saludo a las {first.astimezone(tz):%H:%M} y la pregunta a las {second.astimezone(tz):%H:%M}.'
            mensajes_comprador.apply_close(row,'enviado',note,second,line='El equipo le envió el primer contacto por privado (dos mensajes).')
    except Exception:  # noqa: BLE001 - the messages left; only the close is owed
        logger.warning('buyer_send_close_failed draft=%s',pk);return False
    try:_notify(account,f'El equipo le escribió a {_name(row)}','Salieron los dos mensajes del primer contacto. Si responde, lo verás en Tu turno.')
    except Exception:  # noqa: BLE001
        logger.warning('buyer_send_notice_failed draft=%s',pk)
    return True

# --------------------------------------------------------------------------- the job

def _gate(row,account,part,now):
    """'' or why this job sends nothing (checked again under the row's lock: the job may have waited)."""
    if not active():return 'El envío automático está apagado.'
    if operador.globally_paused() or account.paused:return 'La máquina o la cuenta están en pausa.'
    if account.provider not in PROVIDERS:return 'La cuenta no es la directa.'
    if not eligible(row):return 'El borrador ya no es un par suave listo.'
    state=(row.delivery or {}).get('state')
    if part==1:
        if state!=PENDING:return 'El par ya no espera su primer envío.'
        if not sendable(now):return 'Fuera del horario de escritura.'
        if (_when(row.delivery.get('auto_at')) or now)>now:return 'El plazo de veto no ha terminado.'
        if text_issue(row):return 'El servicio no admite uno de los dos textos.'
        why=caps(account,now,row)  # again, under the account's lock: two jobs never start two pairs past the caps
        if why:return why
    else:
        if effective(row.delivery,now)!=FIRST_SENT:return 'El par ya no espera su segundo envío.'
        if (_when(row.delivery.get('second_after')) or now)>now:return 'Todavía no pasa el espacio entre los dos mensajes.'
    return ''

def send(user,params,job_id=''):
    """send_buyer_message job: ONE message of a soft pair (`part` 1: the greeting, expecting an empty thread; 2: the
    question, expecting his one message last). The claim is committed before the service is called; whatever happens in
    the call is then written as its outcome, and an outcome nobody could verify is never sent again."""
    require(user,'operate_linkedin');require(user,'execute_actions')
    from . import mensajes_comprador
    part=int(params.get('part') or 0)
    if part not in (1,2):raise ValueError('part debe ser 1 o 2')
    now=timezone.now();key='first' if part==1 else 'second'
    with transaction.atomic():
        if part==1:  # the account's lock: its caps and «one pair in flight» are read and the claim is written by one job at a time
            owner=BuyerDraft.objects.filter(pk=params['draft']).values_list('contact__account_id',flat=True).first()
            if owner is not None:list(ConnectorAccount.objects.select_for_update().filter(pk=owner).values_list('pk',flat=True))
        row=_locked(params['draft']);account=row.contact.account
        why=_gate(row,account,part,now)
        if not why and part==1:
            verdict,reason=precheck(row,now)
            if verdict=='retire':_retire(row,account,now,reason);return {'decision':'retired','reason':reason}
            if verdict=='manual':_manual(row,account,now,'precheck',reason,counted=False);return {'decision':'manual','reason':reason}
            if verdict!='ok':why=reason
        if why:
            # Nothing was claimed: a pair that still waits gets another job id for its next try, a few minutes later.
            if row.state==BuyerDraft.State.READY and (row.delivery or {}).get('state')==(PENDING if part==1 else FIRST_SENT):
                _wait(row,account,now,DEFER_WAIT,'gate',why,part)
            return {'decision':'skip','reason':why}
        try:connector=get_connector(account)
        except ConnectorError as exc:
            _wait(row,account,now,DEFER_WAIT,exc.kind,'el conector de LinkedIn no está disponible',part)
            return {'decision':'skip','reason':str(exc)}
        to=row.delivery.get('to') or identifier(row.contact)
        text=mensajes_comprador.parts(row.text)[part-1]
        _save(row,state=SENDING_FIRST if part==1 else SENDING_SECOND,to=to,waiting=None,retry_at=None,
              **{key:{'job':job_id,'claimed_at':now.isoformat()}})
    # The claim is committed: from here on this message is never sent a second time, whatever happens below.
    outcome='sent';error=None;answer=None
    try:
        answer=(connector.message_send(to,text,expect='empty',count=0) if part==1
                else connector.message_send(to,text,expect='last_from_me',count=1))
    except ConnectorError as exc:outcome='refused';error=exc
    except ConnectorUncertain as exc:outcome='uncertain';error=exc
    except Exception as exc:  # noqa: BLE001 - whatever broke after the claim, the message may have left
        outcome='uncertain';error=exc
    now=timezone.now()
    with transaction.atomic():
        row=_locked(row.pk)
        claimed=(row.delivery or {}).get('state')==(SENDING_FIRST if part==1 else SENDING_SECOND) and (row.delivery.get(key) or {}).get('job')==job_id
        if not claimed:return {'decision':'skip','reason':'El envío ya se resolvió por otro camino.'}
        if outcome=='refused':
            _refused(row,account,now,part,error)
            return {'decision':(row.delivery or {}).get('state',''),'reason':str(error)[:300]}
        if outcome=='uncertain':
            if part==1:_uncertain(row,account,now,'el servicio no pudo comprobar si el saludo salió')
            else:_first_only(row,account,now,'uncertain','no se pudo comprobar si el segundo mensaje salió',counted=False)
            return {'decision':row.delivery['state'],'reason':type(error).__name__}
        if part==1:
            _save(row,state=FIRST_SENT,first={'job':job_id,'claimed_at':row.delivery[key]['claimed_at'],'at':now.isoformat(),
                                               'ordinal':(answer or {}).get('ordinal')},
                  second_after=(now+pair_gap()).isoformat(),kind=None,reason=None)
            _audit(now,FIRST_SENT_ACTION,row.pk,**_meta(row,account,part=1,job=job_id))
            return {'decision':FIRST_SENT}
        # Both left. That is written and committed first, apart from the close: a close that fails is tried again
        # (settle) and never turns a pair that left into «the second did not leave».
        closed=row.state!=BuyerDraft.State.READY  # he closed the card in between: his decision stays
        _save(row,state=SENT,second={**(row.delivery.get(key) or {}),'job':job_id,'at':now.isoformat(),'ordinal':(answer or {}).get('ordinal')},
              waiting=None,retry_at=None,kind=None,reason=None)
        _audit(now,SENT_ACTION,row.pk,how='cerrada_antes' if closed else 'enviado',**_meta(row,account))
    if not closed:_close(row.pk,now)
    return {'decision':SENT}

# --------------------------------------------------------------------------- Tu turno

def _hour(at,now):
    tz=operador.local_tz();local=at.astimezone(tz);today=now.astimezone(tz).date()
    day=('' if local.date()==today else ' de mañana' if local.date()==today+timedelta(days=1)
         else f' del {DAYS[local.weekday()]} {local:%d/%m}')
    return f'{local:%H:%M}{day}'

def _weekend_note(at,now):
    """The hour moved over a weekend (WEEKDAYS_ONLY): the card says why it is so far."""
    if not weekdays_only():return ''
    tz=operador.local_tz();days=(at.astimezone(tz).date()-now.astimezone(tz).date()).days
    return ' (en fin de semana el equipo no envía)' if any(operador.is_weekend(now+timedelta(days=n)) for n in range(days)) else ''

def card(row,now=None):
    """What the card of a ready soft pair says about its automatic send: {'state', 'at', 'text'}, or None when it has
    nothing to say (the switch off and nothing sent: the card is the one of before). `state` is the effective one."""
    now=now or timezone.now();delivery=row.delivery or {};state=effective(delivery,now)
    first=_when((delivery.get('first') or {}).get('at'));reason=delivery.get('reason') or ''
    if state in (FIRST_ONLY,UNCERTAIN) and state!=delivery.get('state'):  # not settled yet: the reason settle will write
        reason=('el segundo mensaje no alcanzó a salir a tiempo' if delivery.get('state')==FIRST_SENT else
                'no se pudo comprobar si el segundo mensaje salió' if state==FIRST_ONLY else 'el trabajo se interrumpió mientras enviaba el saludo')
    if state==SENT:  # both left; only its close is owed (settle tries it again)
        return {'state':state,'at':None,'text':'El equipo ya envió los dos mensajes. La tarjeta se cierra sola en unos minutos; no los envíes de nuevo.'}
    when=f' a las {_hour(first,now)}' if first else ''
    if state==FIRST_SENT and stalled(row):
        return {'state':'stalled','at':first,'text':f'El equipo envió el saludo (mensaje 1){when}, pero el mensaje 2 no puede salir ahora: la cuenta está '
                'en pausa o el envío automático está apagado. Envíalo tú desde LinkedIn: está abajo, listo para copiar. Después marca «Hecho, le escribí».'}
    if state==FIRST_ONLY:
        kind=delivery.get('kind') if state==delivery.get('state') else 'uncertain' if delivery.get('state')==SENDING_SECOND else 'late'
        if kind=='uncertain':  # it may have left: he looks before sending it again
            return {'state':state,'at':first,'text':f'El equipo envió el saludo (mensaje 1){when} y no pudo comprobar si el mensaje 2 salió: puede que haya '
                    'salido. Míralo primero en LinkedIn; si no está, envíalo tú: está abajo, listo para copiar. Después marca «Hecho, le escribí».'}
        if kind=='message_thread':  # the thread changed after the greeting: most likely she answered
            return {'state':state,'at':first,'text':f'El equipo envió el saludo (mensaje 1){when} y no envió el mensaje 2 porque la conversación cambió: '
                    'puede que te haya respondido. Mira primero la conversación en LinkedIn; si no respondió, envía tú el mensaje 2: está abajo, '
                    'listo para copiar. Después marca «Hecho, le escribí».'}
        return {'state':state,'at':first,'text':f'El equipo envió el saludo (mensaje 1){when}, pero el mensaje 2 no salió: {reason}. '
                'Envíalo tú desde LinkedIn: está abajo, listo para copiar. Después marca «Hecho, le escribí».'}
    if state==UNCERTAIN:
        return {'state':state,'at':None,'text':'El equipo intentó enviar el saludo y no se pudo comprobar si salió; revísalo en LinkedIn. '
                'No se reintenta solo. Si no salió, envía tú los dos mensajes; si salió, envía solo el segundo. Después marca «Hecho, le escribí».'}
    if state in IN_FLIGHT:
        done=f'El saludo salió a las {_hour(first,now)} y la pregunta sale enseguida.' if first else 'El saludo está saliendo.'
        return {'state':state,'at':first,'text':f'El equipo está enviando estos dos mensajes ahora. {done} No los envíes tú.'}
    if state==MANUAL and delivery.get('kind')=='message_thread':  # the thread is not empty on LinkedIn: most likely she wrote
        return {'state':state,'at':None,'text':'El equipo no los envió porque la conversación con la persona no está vacía en LinkedIn: puede que te '
                'haya escrito. Mírala primero en LinkedIn; si no hay nada, envíalos tú.'}
    if state==MANUAL:
        return {'state':state,'at':None,'text':f'El equipo no los envía solo porque {reason or OTHER_REASON}. Quedan aquí para que los envíes tú desde LinkedIn, si quieres.'}
    if not active() or not eligible(row) or row.contact.account.provider not in PROVIDERS:return None
    tail='Hasta entonces puedes enviarlos tú («Hecho, le escribí») o descartarlos («No escribirle»).'
    at=_when(delivery.get('auto_at'))
    if state!=PENDING or at is None:
        return {'state':PENDING,'at':None,'text':'El equipo enviará estos dos mensajes solo; la hora aparece aquí en unos minutos. '+tail}
    if delivery.get('kind') in SYSTEM_KINDS and (_when(delivery.get('retry_at')) or now)>now:
        return {'state':PENDING,'at':_when(delivery.get('retry_at')),'text':f'El equipo no pudo enviarlos hoy porque {delivery.get("waiting") or OTHER_REASON}. '
                f'Lo intenta de nuevo a partir de las {_hour(_when(delivery["retry_at"]),now)}; también puedes enviarlos tú.'}
    if at>now:
        return {'state':PENDING,'at':at,'text':f'El equipo enviará estos dos mensajes solo a partir de las {_hour(at,now)}{_weekend_note(at,now)}. '+tail}
    waiting=delivery.get('waiting')
    return {'state':PENDING,'at':at,'text':'El equipo enviará estos dos mensajes solo en cuanto pueda'+(f': {waiting}' if waiting else '')+
            '. También puedes enviarlos tú («Hecho, le escribí») o descartarlos («No escribirle»).'}

def stopped_today(now):
    """alertas_slack: the accounts whose automatic send stopped today, with the reason: [(account, metadata)]."""
    from .models import ConnectorAccount
    day,_=operador.period_starts(now);out=[]
    for event in AuditEvent.objects.filter(action=STOPPED,created_at__gte=day).order_by('created_at'):
        account=ConnectorAccount.objects.filter(pk=event.target).first()
        if account is not None:out.append((account,event.metadata or {}))
    return out

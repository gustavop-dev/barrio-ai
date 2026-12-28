"""LinkedIn directo (docs/plan-linkedin-directo.md): the provider `directo`, the connector operador, autopiloto,
respuestas, red, metricas and conversaciones use for the real account (FakeConnector mirrors its methods, arguments
and answers for tests and QA). Two more, only here: `analytics`, the account's creator analytics (team_backend/analitica.py), and `canary`, the daily
check of the reads (team_backend/canario.py).

LinkedIn itself (routes, parsing, the write allowlist) lives in the linkedin_directo package; every call is made from
inside the account's logged-in page by the navegador service (contract: docs/navegador-contrato.md). This module only
reads the configuration and maps the package's errors to the connector's: pushback pauses the account, a write whose
fate is unknown is ConnectorUncertain, a note refusal is InvitationNoteQuota only with proof.

Off by default and fail-closed: LIVE_LINKEDIN_DIRECTO=true, NAVEGADOR_URL and NAVEGADOR_TOKEN are all needed. Tests
inject a fake Transport (TRANSPORT) and never reach a service. external_account_id is the account's name in the
navegador service (a slug), never a LinkedIn credential."""
import os
import re
from linkedin_directo import Cliente, LinkedInError, NoteQuota, Uncertain
from .connectors import ConnectorError, ConnectorUncertain, InvitationNoteQuota

# The navegador service's refusals before the call left (linkedin_directo/servicio.py): its budget, not sent (503:
# browser busy or not ready; the service unreachable) and another internet exit (503 `egress`). connectors.deferred
# waits for these only.
DEFERRED_KINDS=('budget','not_sent','egress')
TRANSPORT=None  # tests inject a linkedin_directo Transport; production builds a ServiceTransport from the environment
ACCOUNT=re.compile(r'[a-z0-9][a-z0-9_\-]{0,62}')
EGRESS_NOTICE='navegador.egress_refused'

def egress_notice(account_id,since,detail):
    """The service will not open this account by another internet exit until someone on the server accepts it or puts
    the old one back: told once per episode (`since`, which the service starts again once the account opens), however
    many calls it refuses, and never a pause. Nothing reached LinkedIn and the session is intact: a pause would also
    stop every other account's writes (operador.execute) and need a second step in Barrio after the fix, while the
    refused calls wait and come back by themselves once the exit is settled (docs/plan-linkedin-directo.md)."""
    from django.db import transaction
    from . import operador
    from .models import AuditEvent,ConnectorAccount
    from .notificaciones import avisar, de_cuenta
    episode=str(since or '')[:40]
    try:
        with transaction.atomic():  # a savepoint: a failure here never spoils the caller's transaction
            account=ConnectorAccount.objects.filter(provider='directo',external_account_id=account_id).first()
            if account is None or AuditEvent.objects.filter(action=EGRESS_NOTICE,target=str(account.id),
                                                            metadata__since=episode).exists():return
            operador._audit(None,EGRESS_NOTICE,account.id,since=episode)
    except Exception:return  # a notice never breaks the work that saw it (avisar never raises either)
    avisar('navegador_salida','LinkedIn directo: el servicio no abre la cuenta por otra salida a internet',
           f'{account.label}: {detail} Mientras tanto no sale nada a LinkedIn con esta cuenta; lo pendiente espera y '
           'vuelve a intentarse solo.',ref=f'navegador_salida:{account.id}:{episode}',member=de_cuenta(account))

def live():
    return os.environ.get('LIVE_LINKEDIN_DIRECTO','false').lower()=='true'

def service_transport(account_id):
    if not live():raise ConnectorError('Conector directo desactivado: configurar LIVE_LINKEDIN_DIRECTO=true.',kind='disabled')
    url=os.environ.get('NAVEGADOR_URL','').strip();token=os.environ.get('NAVEGADOR_TOKEN','').strip()
    if not url or not token:raise ConnectorError('Falta NAVEGADOR_URL o NAVEGADOR_TOKEN en el entorno privado.',kind='config')
    if not re.match(r'https?://[^/\s]+',url):raise ConnectorError('NAVEGADOR_URL debe empezar por http:// o https://.',kind='config')
    from linkedin_directo.servicio import ServiceTransport
    return ServiceTransport(url,token,account_id)

class DirectoConnector:
    provider='directo'
    profile_views_days=Cliente.profile_views_days  # the only window profile_views answers; metricas asks for it

    def __init__(self,account_id,transport=None):
        if not ACCOUNT.fullmatch(account_id or ''):raise ConnectorError('Identificador de cuenta del navegador inválido.',kind='config')
        self.account_id=account_id
        self.client=Cliente(transport or TRANSPORT or service_transport(account_id))
        from .cambios_linkedin import Seguimiento
        self.changes=Seguimiento(account_id)  # LinkedIn changed a page: recorded once, cleared by a later success

    def _do(self,name,*args,**kwargs):
        try:result=getattr(self.client,name)(*args,**kwargs)
        except NoteQuota as exc:raise InvitationNoteQuota(str(exc),exc.status) from None
        except LinkedInError as exc:
            if exc.kind=='egress':egress_notice(self.account_id,exc.since,str(exc))
            # The account's own /me is read inside most calls: a change there is account_status's, whoever asked.
            operation='account_status' if (exc.detail or {}).get('lectura')=='own' else name
            self.changes.failed(operation,exc.kind,str(exc),exc.detail)
            raise ConnectorError(str(exc),status=exc.status,kind=exc.kind,pause=exc.pause,retry_after=exc.retry_after,
                                 deferrable=exc.kind in DEFERRED_KINDS and not exc.pause,operation=operation,
                                 detail=exc.detail) from None
        except Uncertain as exc:raise ConnectorUncertain(str(exc)) from None
        self.changes.succeeded(name,own=bool(self.client.me.get('fsd')))
        return result

    def account_status(self):return self._do('account_status')
    def get_user(self,identifier):return self._do('get_user',identifier)
    def list_user_posts(self,user_id,limit=10):return self._do('list_user_posts',user_id,limit)
    def get_post(self,post_id):return self._do('get_post',post_id)
    def list_comments(self,post_id,limit=50):return self._do('list_comments',post_id,limit)
    def create_comment(self,post_id,text):return self._do('create_comment',post_id,text)
    # INT-04: the thread of a top-level comment. No method name says «reply»: the inbox guarantee (INB-08) forbids it.
    def list_comment_thread(self,post_id,comment_id,limit=50):return self._do('list_comment_thread',post_id,comment_id,limit)
    def comment_in_thread(self,post_id,comment_id,text):return self._do('comment_in_thread',post_id,comment_id,text)
    def react_to_comment(self,post_id,comment_id,reaction):return self._do('react_to_comment',post_id,comment_id,reaction)
    def add_reaction(self,post_id,reaction):return self._do('add_reaction',post_id,reaction)
    def get_profile(self,user_id):return self._do('get_profile',user_id)
    def search_people(self,keywords,location=None,profile_language=None):return self._do('search_people',keywords,location,profile_language)
    def search_parameters(self,kind,keywords,limit=5):return self._do('search_parameters',kind,keywords,limit)
    def search_jobs(self,keywords,location=None,remote=True,days=1,page=1,easy_apply=False):return self._do('search_jobs',keywords,location,remote,days,page,easy_apply)
    def get_job(self,job_id):return self._do('get_job',job_id)
    def application_open(self,job_id):return self._do('application_open',job_id)
    def application_fill(self,job_id,session,values):return self._do('application_fill',job_id,session,values)
    def application_advance(self,job_id,session):return self._do('application_advance',job_id,session)
    def application_submit(self,job_id,session):return self._do('application_submit',job_id,session)
    def application_discard(self,job_id,session):return self._do('application_discard',job_id,session)
    def application_agent(self,job_id,data):return self._do('application_agent',job_id,data)
    def application_agent_status(self,job_id,session):return self._do('application_agent_status',job_id,session)
    def follow_user(self,user_id):return self._do('follow_user',user_id)
    def send_invitation(self,user_id,note=None):return self._do('send_invitation',user_id,note)
    def list_invitations(self,kind,limit=100):return self._do('list_invitations',kind,limit)
    def accept_invitation(self,request_id):return self._do('accept_invitation',request_id)
    def own_audience(self):return self._do('own_audience')
    def profile_views(self,days=14):return self._do('profile_views',days)
    # Inbox reads: nothing in these two sends, marks as read or edits a message.
    def list_chats(self,limit=20,inbox='CLASSIC_PRIMARY'):return self._do('list_chats',limit,inbox)
    def list_chat_messages(self,chat_id,limit=10):return self._do('list_chat_messages',chat_id,limit)
    # A first message to a 1st-degree connection (owner's decision of 2026-12-18; until then INB-08 forbade any send).
    # ONE caller: envio_comprador.send (the soft pair of a first contact, behind BUYER_SOFT_AUTO_SEND_ENABLED); no other
    # job, agent or view calls them, and the navegador service refuses the send until its own switch is on
    # (NAVEGADOR_MENSAJES_ENVIO) and its screen checks pass. `message_box` sends nothing: it
    # opens her message box and says what is there. `message_send` writes ONE text; an outcome it could not verify is
    # ConnectorUncertain and is never repeated. Its refusals carry a kind of linkedin_directo.servicio.MESSAGE_KINDS.
    def message_box(self,user_id,force=False):return self._do('message_box',user_id,force)
    def message_send(self,user_id,text,expect='empty',count=0):return self._do('message_send',user_id,text,expect,count)
    # Only here: the account's creator analytics (linkedin_directo.analitica.Workbook). The simulated account has no such
    # read, so callers check `hasattr(connector,'analytics')` (analitica.py) instead of a stub there.
    def analytics(self,start,end,order=None):return self._do('analytics',start,end,order)
    # Only here too: the daily canary (team_backend/canario.py). The reads and what each must carry stay with LinkedIn's
    # knowledge in linkedin_directo/canario.py; it never raises, a stop ends up in the report's `error`.
    def canary(self):
        from linkedin_directo import canario
        return canario.run(self.client.t)

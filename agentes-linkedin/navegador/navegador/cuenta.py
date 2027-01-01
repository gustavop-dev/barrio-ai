"""One account: its page and the guards every call passes, in this order (docs/navegador-contrato.md):

1. the allowlist, the backend's own (linkedin_directo.permitidas.check): outside it, 422 and nothing leaves;
2. a write's request_id: already answered, the same answer again; in flight, or lost mid-send by a crash, 409;
3. the stop flag: LinkedIn pushed back before, 409 until an operator clears it;
4. one call at a time per account; a call that cannot reach the page within the deadline does not leave (503);
5. the budgets, per hour and per day, reads and writes apart, and per day each kind of write: 422 with code `budget`
   and the seconds until the window has room again (retry_after);
6. the page, opened on the first call and kept open, only by the internet exit the session last used (a different
   one, 503 until an operator accepts it); no session, 423; profile in use, no browser or no screen for it, 503. Only
   when `idle_minutes` is set (off by default: the backend calls at least hourly, so it would mostly churn) it is
   closed after that long without calls, and the next call opens it again: one more feed load, as LinkedIn sees it.
   One browser opens at a time in the whole service (`opening`, shared by every account), and only with
   `min_memory_mb` free (memoria.available_mb, read once the previous one finished opening): else 503 `memoria`
   and nothing leaves (README «Memoria»);
7. a random pause, then the page checked (on LinkedIn, the session cookie there, no 429/999 on its own calls);
8. ONE fetch from inside the page, or one fixed application step (solicitudes.py), never a retry.
   An application reserves the page between calls, discards on failure and marks submit permanently per offer.
   A message operation (mensajes.py) is one call: the probe reads a member's message box; the send, off unless
   settings.messages, has its own daily cap and spacing and marks each message permanently per member. A screen it
   does not recognize refuses that call (422 `message_screen`) and NEVER stops the account: only LinkedIn pushing back
   does (the incident of 2026-12-18: an unrecognized dialog of the applications stopped the account every 30 minutes).

The answer is judged with the backend's own check_answer: pushback (401/403/429/999, a redirect, a login, checkpoint or
CAPTCHA page, HTML where data was expected) stops the account, and so do the page leaving for a login or checkpoint
path and the session cookie disappearing. The answer that showed it still goes back (the call left; the backend judges
it as well) and every later call gets 409.

Logs carry the account, the operation, the route without ids or query, statuses and timings: never a body, a cookie,
a token or anything LinkedIn answered."""
import asyncio
import json
import logging
import math
import random
import re
import time
import uuid
from urllib.parse import parse_qs, urlsplit

from linkedin_directo import permitidas, rutas
from linkedin_directo.errores import LinkedInError, Uncertain
from linkedin_directo.transporte import HEADERS, Answer, check_answer

from . import memoria, mensajes, pagina, solicitudes
from .almacen import IMPORTED, Store

log = logging.getLogger('navegador')
HOUR, DAY = 3600, 86400
WORDS = {'read': 'lecturas', 'write': 'escrituras', 'hour': 'hora', 'day': 'día', 'comment': 'comentarios y respuestas',
         'reaction': 'reacciones', 'follow': 'seguimientos', 'invitation': 'invitaciones', 'accept': 'aceptaciones', 'applications': 'postulaciones',
         'message': 'mensajes privados', 'probe': 'sondeos del cuadro de mensajes'}
WRITES = {rutas.COMMENT: 'comment', rutas.REACT: 'reaction', rutas.FOLLOW: 'follow'}  # by sduiid
IDS = re.compile(r'urn(?::|%3A)li(?::|%3A)[^/]*|ACo[A-Za-z0-9_\-]{6,}|\d{5,}')
TAG = re.compile(r'[A-Za-z][A-Za-z0-9_.]{0,100}')


class Refused(Exception):
    """The service does not make the call: the HTTP status it answers and a short reason, never LinkedIn's data. A spent
    budget also says so (`code` budget) and when it has room again (`retry_after`, seconds); another internet exit says
    so too (`code` egress) and since when it is refused (`since`): only an operator clears that one."""

    def __init__(self, status, reason, code='', retry_after=None, since=None):
        super().__init__(reason)
        self.status, self.reason, self.code, self.retry_after, self.since = status, reason, code, retry_after, since


def write_kind(request):
    """Which of the writes an allowed request is, read from the request itself (not from its operation name): a
    comment and a reply share one."""
    if request.kind == 'application':return 'applications'
    if request.kind == 'message':return 'message'
    if request.kind == 'voyager':
        return 'invitation' if request.path == rutas.voyager(rutas.INVITE) else 'accept'
    return WRITES.get((parse_qs(urlsplit(request.path).query).get('sduiid') or [''])[0], '')


def route(path):
    """A path fit for a log line: no query, ids masked; the sduiid or GraphQL operation name kept as a label."""
    parts = urlsplit(path)
    query = parse_qs(parts.query)
    tag = ((query.get('sduiid') or [''])[0] or (query.get('queryId') or [''])[0].split('.')[0]
           or (query.get('q') or [''])[0])
    return (IDS.sub('{id}', parts.path) + (f' {tag}' if TAG.fullmatch(tag) else ''))[:140]


def pushback(request, answer):
    """(why this answer stops the account, by the backend's own judgment (pause=True), or ''; whether that was the
    session: an answer from a login or checkpoint page)."""
    try:
        check_answer(request, answer)
    except LinkedInError as exc:
        return (str(exc), exc.kind == 'login') if exc.pause else ('', False)
    except Uncertain:
        return '', False
    return '', False


class AgentRun:
    """One run of the general agent (agente.py), held where an open application is: nothing else uses the account."""
    def __init__(self,path,session):self.path=path;self.session=session;self.task=None
    async def discard(self):
        if self.task and not self.task.done():
            self.task.cancel()
            try:await self.task
            except BaseException:pass
        return {'discarded':True}


class Account:
    def __init__(self, name, settings, opener=None, clock=time.time, sleep=asyncio.sleep, rand=random.uniform,
                 display=pagina.display_ready, memory=memoria.available_mb, opening=None):
        self.name, self.settings = name, settings
        self.opener = opener or pagina.Page.open
        self.clock, self.sleep, self.rand, self.display, self.memory = clock, sleep, rand, display, memory
        self.opening = opening or asyncio.Lock()  # the service's: one browser opening at a time, whatever the account
        self.store = Store(settings.account_dir(name))
        self.lock = asyncio.Lock()
        self.page = None
        self.application = None
        self.agent_done = {}  # the last run of the general agent: {'session', 'result'}
        self.unclosed = False  # a form the last failed step could not close
        self.connecting = None  # the login from the app in progress on this account (conexion.Login), if any
        self.in_flight = set()
        self.used = clock()  # the last call or query: the page closes after settings.idle_minutes without one
        self.store.prune_writes(time.time())

    # --- the two things the service is asked -------------------------------------------------------------------------
    async def call(self, request, request_id, arrived):
        """LinkedIn's Answer to one request, or Refused."""
        try:
            permitidas.check(request)
        except LinkedInError:
            raise Refused(422, 'fuera de la lista permitida; no salió nada') from None
        if request.write:
            done = self.store.write_record(request_id)
            if done and done.get('state') == 'answered' and isinstance(done.get('answer'), dict):
                log.info('cuenta=%s op=%s request_id repetido: la respuesta guardada, sin volver a enviar',
                         self.name, request.operation or '-')
                return Answer(**done['answer'])
            if done or request_id in self.in_flight:
                raise Refused(409, 'request_id repetido: esa escritura ya salió o está saliendo; no se repite')
            self.in_flight.add(request_id)
        try:
            if request.kind!='application':self._not_stopped()
            await self._acquire(arrived)
            try:
                return await self._send(request, request_id, arrived)
            finally:
                self.used = self.clock()
                self.lock.release()
        finally:
            if request.write:
                self.in_flight.discard(request_id)

    async def live_query(self, prefixes, variables, arrived):
        """The newest GraphQL call the page made itself while loading, shaped like the asker's: {path, query_id,
        variables, source}. Opens the page if it is not open yet (the next call needs it anyway)."""
        self._not_stopped()
        await self._acquire(arrived)
        try:
            if self.application:raise Refused(503, 'hay una solicitud abierta; espera a que termine')
            page = await self._open(arrived)
            found = pagina.pick_live(page.live, prefixes, variables)
        finally:
            self.used = self.clock()
            self.lock.release()
        if not found:
            raise Refused(404, 'la página no hizo ninguna consulta así')
        return {'path': found['path'], 'query_id': found['query_id'], 'variables': found['variables'],
                'source': 'page'}

    async def close(self):
        if not await self._discard_application():
            log.warning('cuenta=%s el formulario de solicitud no se pudo descartar antes de cerrar',self.name)
        page, self.page = self.page, None
        if page is not None:
            await page.close()

    async def close_if_idle(self):
        """Close the page after settings.idle_minutes without a call (0 = never): an open account's browser holds about
        1 GiB. Never while a call holds or waits for the account. True when it closed."""
        idle = self.settings.idle_minutes * 60
        if not idle or self.page is None or self.lock.locked() or self.clock() - self.used < idle:
            return False
        async with self.lock:  # behind a call that was about to take it, if any: then that call counts as use
            if self.page is None or self.clock() - self.used < idle:
                return False
            await self.close()
        log.info('cuenta=%s navegador cerrado tras %.0f min sin llamadas; la próxima llamada lo vuelve a abrir',
                 self.name, idle / 60)
        return True

    # --- the guards --------------------------------------------------------------------------------------------------
    def _not_stopped(self):
        if self.connecting is not None:
            # Not a stop: nothing is wrong with the account, and the backend retries the call later (503, never paused).
            raise Refused(503, 'se está entrando a mano en LinkedIn en esta cuenta desde la app; no salió nada',
                          code='conexion', retry_after=self.connecting.left())
        if self.store.stopped():
            raise Refused(409, 'cuenta detenida: LinkedIn frenó antes; alguien tiene que revisarla y reanudarla')

    async def _acquire(self, arrived):
        left = self.settings.deadline - (self.clock() - arrived)
        try:
            await asyncio.wait_for(self.lock.acquire(), max(left, 0.001))
        except asyncio.TimeoutError:
            raise Refused(503, 'cuenta ocupada con otras llamadas; no salió nada') from None

    def _budget(self, kinds):
        """Refused(422, code 'budget') when a window of any of `kinds` is spent, with the seconds until the last of them
        has room again. A refused call counts nowhere."""
        now, spent, wait = self.clock(), [], 0.0
        for kind in kinds:
            sent = self.store.usage(kind, now)
            for window, span in (('hour', HOUR), ('day', DAY)):
                cap = self.settings.budgets.get((kind, window))
                inside = sorted(t for t in sent if now - t < span)
                if cap is None or len(inside) < cap:
                    continue
                spent.append(f'{WORDS[kind]} por {WORDS[window]}')
                wait = max(wait, inside[len(inside) - cap] + span - now if cap else span)
        if spent:
            raise Refused(422, f'tope de {" y ".join(spent)} agotado; no salió nada', code='budget',
                          retry_after=max(1, math.ceil(wait)))

    def _egress(self):
        """A session going out by another IP is what LinkedIn ends sessions for: the first open records this account's
        exit; a different one (or a profile imported from another machine) does not open until an operator accepts
        it. The label only: never the proxy's address or credentials."""
        label, last = self.settings.egress(self.name).label, self.store.egress()
        if last is None:
            self.store.set_egress(label, self.clock())
        elif last != label:
            log.warning('cuenta=%s salida distinta de la última (%s, ahora %s): no se abre', self.name, last, label)
            why = 'la sesión se importó de otro equipo' if last == IMPORTED else 'la salida a internet cambió'
            raise Refused(503, f'{why}; no salió nada. Para abrirla por esta salida: python -m navegador salida '
                               f'{self.name} --aceptar', code='egress', since=self.store.egress_refused(self.clock()))
        else:
            self.store.egress_matches()
        return label

    async def _stop(self, reason, session=False):
        self.store.stop(reason, self.clock(), session=session)
        log.warning('cuenta=%s DETENIDA: %s', self.name, reason)
        await self.close()

    def room(self):
        """Refused(503, code 'memoria') when fewer than settings.min_memory_mb MiB are free to open a browser: ~1 GiB
        each, and a server that runs out kills a process at random (README «Memoria»). 0 = never checked; free memory
        that cannot be read never blocks (a guess is not a reason)."""
        floor = self.settings.min_memory_mb
        if not floor:
            return
        free = self.memory()
        if free is None or free >= floor:
            return
        log.warning('cuenta=%s sin memoria para abrir el navegador: %s MiB libres, hacen falta %s', self.name, free, floor)
        raise Refused(503, f'el servidor no tiene memoria para abrir otro navegador ({free} MiB libres, hacen falta '
                           f'{floor}); no salió nada', code='memoria')

    async def _take_opening(self, arrived):
        """The service's opening turn: one browser opens at a time, so the next one reads the memory the previous one
        took. Within the call's deadline, else 503 (nothing left)."""
        left = self.settings.deadline - (self.clock() - arrived)
        try:
            await asyncio.wait_for(self.opening.acquire(), max(left, 0.001))
        except asyncio.TimeoutError:
            raise Refused(503, 'otra cuenta está abriendo su navegador; no salió nada') from None

    async def _open(self, arrived):
        page = self.page
        if page is not None and not page.alive():
            await self.close()
            page = None
        if page is not None and self.clock() - page.loaded_at > self.settings.reload_hours * HOUR:
            try:
                await page.reload()  # fresh query ids; a tab left on one load for days looks abandoned
            except pagina.Stop as exc:
                await self._stop(str(exc), exc.session)
                raise Refused(409, 'LinkedIn frenó al recargar el inicio; la cuenta se detiene') from None
            except Exception as exc:
                log.warning('cuenta=%s la recarga falló (%s); se vuelve a abrir', self.name, type(exc).__name__)
                await self.close()
                page = None
        if page is None:
            label = self._egress()
            if not self.settings.headless and self.display() is False:
                log.warning('cuenta=%s sin pantalla para el navegador (%s no responde)', self.name, pagina.display())
                raise Refused(503, 'sin pantalla para el navegador (la pantalla virtual no responde); no salió nada. '
                                   'Reinicia el contenedor del servicio')
            await self._take_opening(arrived)
            try:
                self.room()
                self.page = await self.opener(self.store.profile, self.settings)
            except Refused:
                raise
            except pagina.NoSession:
                raise Refused(423, 'sin sesión de LinkedIn en este navegador: alguien tiene que entrar a mano') from None
            except pagina.Busy:
                raise Refused(503, 'el perfil está abierto en otro navegador; no salió nada') from None
            except pagina.Stop as exc:
                await self._stop(str(exc), exc.session)
                raise Refused(409, 'LinkedIn frenó al abrir el inicio; la cuenta se detiene') from None
            except Exception as exc:
                log.warning('cuenta=%s el navegador no abrió (%s)', self.name, type(exc).__name__)
                raise Refused(503, f'el navegador no abrió ({type(exc).__name__}); no salió nada') from None
            finally:
                self.opening.release()
            log.info('cuenta=%s navegador abierto (salida %s)', self.name, label)
        return self.page

    def _headers(self, request, page):
        if request.kind == 'voyager':
            headers = {**HEADERS['voyager'], **page.voyager_headers}
            if request.method == 'POST':
                headers.update(HEADERS['voyager_post'])
            return headers
        if request.kind == 'sdui':
            return {**page.sdui_headers, **HEADERS['sdui']}
        return dict(HEADERS['page'])

    async def _send(self, request, request_id, arrived):
        if request.kind == 'application':return await self._send_application(request,request_id,arrived)
        if request.kind == 'message':return await self._send_message(request,request_id,arrived)
        if self.application:raise Refused(503, 'hay una solicitud abierta; espera a que termine')
        self._not_stopped()  # again: a call queued behind the one that stopped the account
        kinds = ('write', write_kind(request)) if request.write else ('read',)
        kinds = tuple(k for k in kinds if k)
        self._budget(kinds)
        page = await self._open(arrived)
        waited, pause = self.clock() - arrived, self.rand(*self.settings.pause)
        await self.sleep(pause)
        if self.clock() - arrived > self.settings.deadline:
            raise Refused(503, 'se agotó el plazo antes de salir; no salió nada')
        try:
            reason = await page.trouble()
        except Exception as exc:
            await self.close()
            raise Refused(503, f'la página no está lista ({type(exc).__name__}); no salió nada') from None
        if reason:
            await self._stop(reason, pagina.lost_session(reason))
            raise Refused(409, 'LinkedIn frenó antes de esta llamada; la cuenta se detiene; no salió nada')
        if request.write:
            self.store.sending(request_id, self.clock())
        self.store.count(kinds, self.clock())
        started = self.clock()
        body = json.dumps(request.body, ensure_ascii=False) if request.body is not None else None
        try:
            raw = await page.fetch(request.path, request.method, self._headers(request, page), body)
        except Exception as exc:  # the page navigated, closed or crashed mid-call: it may have left
            try:
                reason = await page.trouble()
            except Exception:
                reason = ''
            await (self._stop(reason, pagina.lost_session(reason)) if reason else self.close())
            log.warning('cuenta=%s op=%s %s %s -> la página falló durante la llamada (%s)', self.name,
                        request.operation or '-', request.method, route(request.path), type(exc).__name__)
            raise Refused(504, 'la página falló durante la llamada; pudo haber salido') from None
        answer = Answer(status=int(raw.get('status') or 0), text=raw.get('text') or '',
                        content_type=raw.get('ctype') or '', url=raw.get('url') or '',
                        redirected=raw.get('type') == 'opaqueredirect')
        took = self.clock() - started
        reason, session = pushback(request, answer)
        if not reason:
            try:
                reason = await page.trouble()
                session = pagina.lost_session(reason)
            except Exception:  # the answer is in hand; the page will be opened again for the next call
                await self.close()
        if request.write:
            self.store.answered(request_id, {'status': answer.status, 'text': answer.text,
                                             'content_type': answer.content_type, 'url': answer.url,
                                             'redirected': answer.redirected}, self.clock())
        log.info('cuenta=%s op=%s %s %s %s -> %s (espera %.1f s, pausa %.1f s, linkedin %.1f s)', self.name,
                 request.operation or '-', request.method, request.kind, route(request.path),
                 'redirección' if answer.redirected else answer.status, waited, pause, took)
        if reason:
            await self._stop(reason, session)
        return answer

    async def _agent(self,request,request_id,arrived,action):  # noqa: C901
        """The general agent (agente.py) on one offer: `agent` starts it and answers at once, `agent_status` says how
        it went. While it runs the account takes no other call, as with any open application. Same stop, same daily
        budget and the same permanent mark per offer as a fixed submit."""
        if action=='agent_status':
            session=request.body['session'];run=self.application if isinstance(self.application,AgentRun) else None
            if run and run.session==session and run.path==request.path:result={'state':'corriendo'}
            elif self.agent_done.get('session')==session:result=self.agent_done['result']
            else:raise Refused(422,'La sesión de solicitud no existe o no corresponde a esta oferta.')
            return Answer(200,json.dumps({'session':session,**result},ensure_ascii=False),'application/json')
        self._not_stopped()
        if not self.settings.agent:raise Refused(422,'El agente de formularios está apagado en este servicio.')
        if self.application:raise Refused(422,'Ya hay una solicitud abierta en esta cuenta.')
        if self.store.application_attempt(request.path):raise Refused(422,'Esta oferta ya tuvo un intento de envío; no se repite.')
        self._budget(('read','applications'));self._budget(('write','applications'))
        page=await self._open(arrived)
        self.unclosed=False
        run=AgentRun(request.path,uuid.uuid4().hex);self.application=run
        self.store.count('read',self.clock())
        run.task=asyncio.create_task(self._run_agent(run,page,request.body['data'],request_id))
        log.info('cuenta=%s op=%s -> 200 (agente en marcha)',self.name,request.operation)
        return Answer(200,json.dumps({'session':run.session,'state':'corriendo'}),'application/json')

    async def _run_agent(self,run,page,data,request_id):
        result={'state':'detenida','reason':'El agente no pudo completar el formulario.','answers':[],'steps':0}
        try:
            from . import agente
            result=await agente.run(page.ctx,self.store.profile,pagina.ORIGIN+run.path,data,self.settings.agent_model)
        except asyncio.CancelledError:
            result['reason']='La solicitud se canceló.'
        except Exception as exc:
            log.warning('cuenta=%s el agente de formularios falló: %s %s',self.name,type(exc).__name__,str(exc)[:300])
        try:
            if result['state'] in ('enviada','incierta'):
                self.store.attempt_application(run.path,request_id,self.clock())
                self.store.count(('write','applications'),self.clock())
            # A login, a checkpoint or a challenge where the agent ended: the account stops, as on any other call.
            where=next((w for w in map(pagina.bad_path,result.get('urls') or []) if w),'')
            why=f'la página está en {where}' if where else await page.trouble()
            if why:
                await self._stop(why,pagina.lost_session(why))
                if result['state']!='enviada':result.update(state='detenida',reason='LinkedIn frenó la solicitud; la cuenta se detiene.')
        except Exception as exc:
            log.warning('cuenta=%s no se pudo cerrar la corrida del agente: %s',self.name,type(exc).__name__)
        finally:
            result.pop('urls',None)
            self.agent_done={'session':run.session,'result':result}
            if self.application is run:self.application=None
            self.used=self.clock()
            log.info('cuenta=%s agente de formularios: %s en %s pasos (%s)',self.name,result['state'],result.get('steps'),result.get('reason','')[:200])

    async def _discard_application(self):
        app,self.application=self.application,None
        if app:
            try:await asyncio.wait_for(app.discard(),10)
            except Exception:return False
        return True

    async def _send_application(self,request,request_id,arrived):
        """The same account lock, stop, pacing, budgets and durable write records as fetch writes.
        Only submit is an external write. A separate permanent job marker survives write-record pruning.
        """
        action=request.body['action'];pressed=False
        if action in ('agent','agent_status'):return await self._agent(request,request_id,arrived,action)
        try:
            self._not_stopped()
            if action=='open':
                if self.application:raise Refused(422,'Ya hay una solicitud abierta en esta cuenta.')
                if self.store.application_attempt(request.path):raise Refused(422,'Esta oferta ya tuvo un intento de envío; no se repite.')
                self._budget(('read','applications'))
                page=await self._open(arrived)
                self.unclosed=False  # opening loads the offer's page again: whatever was left open is gone
                self.application=solicitudes.Application(page,request.path,uuid.uuid4().hex)
            else:
                app=self.application
                if action=='discard' and not app and not self.unclosed:
                    # The step that failed already closed the form: the backend's own discard after it finds nothing
                    # open, and that is the answer (it used to read as a form left open, and held the queue).
                    return Answer(200,json.dumps({'session':request.body['session'],'discarded':True}),'application/json')
                if not app or app.path!=request.path or app.session!=request.body['session']:
                    raise Refused(422,'La sesión de solicitud no existe o no corresponde a esta oferta.')
                self._budget(('write','applications') if action=='submit' else ('read',))
            await self.sleep(self.rand(*self.settings.pause))
            self._not_stopped()
            if self.clock()-arrived>self.settings.deadline:raise Refused(503,'Se agotó el plazo antes de operar la solicitud.')
            # queue/pause + one fixed step + discard fit the backend's 75 s; opening loads the job page first, so it gets more
            async with asyncio.timeout(45 if action in ('open','submit') else 25):
                app=self.application
                if action!='open':await app.guard()
                if action=='submit':
                    if self.store.application_attempt(request.path):raise Refused(422,'Esta oferta ya tuvo un intento de envío; no se repite.')
                    button=await app.ready()
                    self._not_stopped()
                    self._budget(('write','applications'))
                    self.store.sending(request_id,self.clock())
                    self.store.attempt_application(request.path,request_id,self.clock())
                    self.store.count(('write','applications'),self.clock())
                    pressed=True  # uncertainty starts at the click boundary, never retried
                    result=await app.submit(button)
                    self.application=None
                else:
                    self.store.count('read',self.clock())
                    if action=='fill':result=await app.fill(request.body['values'])
                    else:result=await getattr(app,action)()
                    if action=='discard':self.application=None
            answer=Answer(200,json.dumps(result,ensure_ascii=False),'application/json')
            if action=='submit':self.store.answered(request_id,answer.__dict__,self.clock())
            log.info('cuenta=%s op=%s -> 200',self.name,request.operation)
            return answer
        except Exception as exc:
            if self.page and not isinstance(exc,pagina.Stop):
                try:why=await self.page.trouble()
                except Exception:why=''
                if why:exc=pagina.Stop(why,session=pagina.lost_session(why))
            # The cause, for whoever reads the log: the answer to the backend stays a fixed sentence unless the form changed.
            log.warning('cuenta=%s op=%s se detuvo: %s %s',self.name,request.operation,type(exc).__name__,str(exc)[:300])
            discarded=await self._discard_application()
            slow=isinstance(exc,TimeoutError) or type(exc).__name__=='TimeoutError'
            reason='LinkedIn tardó demasiado en mostrar el formulario; se detuvo la solicitud.' if slow else 'El formulario cambió; se detuvo la solicitud.'
            if isinstance(exc,pagina.Stop):
                await self._stop(str(exc),exc.session)
            elif not discarded:
                # A form left open is ours to mend, not LinkedIn pushing back: it used to stop the whole account (and
                # with it the office's reads, 2026-12-18). The backend holds further applications; the rest goes on.
                self.unclosed=True
                log.warning('cuenta=%s el formulario de solicitud no se pudo descartar; la cuenta sigue',self.name)
            if pressed:raise Refused(504,'El envío pudo haber salido; no se repetirá.') from None
            if isinstance(exc,Refused):raise
            if isinstance(exc,pagina.Stop):raise Refused(409,'LinkedIn frenó la solicitud; la cuenta se detiene.') from None
            if isinstance(exc,solicitudes.Changed):reason=str(exc)
            raise Refused(422,reason,code='application_shape') from None

    def _message_gap(self, members):
        """Refused(422, code 'budget', retry_after) while the last private message is too recent: settings.message_gap
        after one to another person, settings.message_pair_gap after one to this same member (the second of a pair).
        An attempt whose fate is unknown counts: it may have left."""
        last = self.store.last_message()
        if not last:
            return
        same = set(last.get('members') or ()) & set(members)
        gap = self.settings.message_pair_gap if same else self.settings.message_gap
        left = last['at'] + gap - self.clock()
        if left > 0:
            raise Refused(422, f'aún no pasa el espacio mínimo entre mensajes privados ({gap:.0f} s); no salió nada',
                          code='budget', retry_after=max(1, math.ceil(left)))

    def _message_new(self, members, ordinal, text):
        """Refused(422, 'message_repeated') when that place in her thread, or that text, already had an attempt (sent or
        of unknown fate) under any of the keys she is known by."""
        if self.store.message_attempt(members, ordinal):
            raise Refused(422, 'ese mensaje a esa persona ya tuvo un intento de envío; no se repite',
                          code='message_repeated')
        if self.store.message_said(members, text):
            raise Refused(422, 'ese mismo texto ya tuvo un intento de envío a esa persona; no se repite',
                          code='message_repeated')

    async def _witness(self, talk, request, exc, pressed, ordinal):
        """A send that did not end well leaves what the screen looked like in <datos>/sondeos/envio-<cuenta>-<fecha>.json
        (structure and counts, no text: mensajes.Conversation.witness), taken before the box is tidied or closed: without
        it a refused or uncertain send says one sentence and the screen is gone. Never raises."""
        try:
            seen = await asyncio.wait_for(talk.witness(), 10)
            ours = isinstance(exc, (mensajes.Changed, mensajes.Refusal, mensajes.Late, Refused))
            report = {'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'operation': request.operation,
                      'ordinal': ordinal, 'pressed': pressed, 'error': type(exc).__name__,
                      'reason': str(exc)[:300] if ours else '', **seen}
            folder = self.settings.data / 'sondeos'
            folder.mkdir(parents=True, exist_ok=True, mode=0o700)
            path = folder / f"envio-{self.name}-{time.strftime('%Y%m%d-%H%M%S', time.gmtime())}.json"
            path.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str))
            path.chmod(0o600)
            log.warning('cuenta=%s op=%s pantalla guardada en %s', self.name, request.operation, path.name)
        except Exception:
            pass

    async def _send_message(self, request, request_id, arrived):
        """One message operation (mensajes.py) under the same lock, stop flag, pacing, budgets and durable write records
        as every other call. The probe is a read with its own daily cap. The send is a write: off unless
        settings.messages, capped per day and spaced, and marked per member (by the identifier asked and by the address
        her profile landed on), ordinal and text at the click, forever, so a message that may have left is never sent
        again. Two sends in a row that end after the click without proof latch the account's message sending off (not
        the account) until an operator releases it. Only LinkedIn pushing back stops the account."""
        body = request.body
        send, pressed, talk = body['action'] == 'send', False, None
        members = [mensajes.member_key(request.path)]
        ordinal = body['count'] + 1 if send else 0
        said = mensajes.text_key(body['text']) if send else ''

        def known(keys):
            # Her profile landed: the same checks again under every key she is known by, before anything is typed.
            nonlocal members
            members = keys
            self._message_new(members, ordinal, said)
            self._message_gap(members)

        try:
            self._not_stopped()
            if self.application:raise Refused(503, 'hay una solicitud abierta; espera a que termine')
            if send:
                if not self.settings.messages:
                    raise Refused(422, 'el envío de mensajes privados está apagado en el servicio '
                                       '(NAVEGADOR_MENSAJES_ENVIO); no salió nada', code='message_off')
                if self.store.message_latched():
                    raise Refused(422, 'el envío de mensajes de esta cuenta está trabado: dos envíos seguidos terminaron '
                                       'sin comprobarse; no salió nada (python -m navegador mensajes '
                                       f'{self.name} --reanudar)', code='message_latched')
                self._message_new(members, ordinal, said)
                self._budget(('write', 'message'))
                self._message_gap(members)
            try:
                # The operator's corrections of the selectors (<datos>/mensajes-selectores.json), read at each operation:
                # a file that cannot be used whole refuses the probe and the send alike, before her profile loads.
                chosen, corrected = mensajes.selectors(self.settings.data)
            except mensajes.BadOverrides as exc:
                raise Refused(422, f'{exc}; no se abrió nada. Corrige o borra el archivo', code='message_screen') from None
            self._budget(('read', 'probe'))  # either one loads her profile
            page = await self._open(arrived)
            await self.sleep(self.rand(*self.settings.pause))
            self._not_stopped()
            if self.clock() - arrived > self.settings.deadline:
                raise Refused(503, 'se agotó el plazo antes de abrir la conversación; no salió nada')
            # The profile load, the box, the typing at its slowest and the proof fit mensajes.BUDGET, which the backend
            # outwaits (servicio.MESSAGE_TIMEOUT); ready() refuses before typing when what is left would not do. The
            # probe gets as long: on a screen it does not know, every wait runs out before it can describe it.
            async with asyncio.timeout(mensajes.BUDGET):
                talk = mensajes.Conversation(page, request.path, self.rand, selectors=chosen, overrides=corrected)
                self.store.count(('read', 'probe'), self.clock())
                if not send:
                    result = await talk.probe(self.settings.messages, body.get('force') is True)
                else:
                    button = await talk.ready(body['text'], body['expect'], body['count'], known)
                    self._not_stopped()
                    self._budget(('write', 'message'))
                    self.store.sending(request_id, self.clock())
                    self.store.attempt_message(members, ordinal, said, request_id, self.clock())
                    self.store.count(('write', 'message'), self.clock())
                    pressed = True  # uncertainty starts at the click boundary, never retried
                    result = await talk.send(button, body['text'], body['count'])
            answer = Answer(200, json.dumps(result, ensure_ascii=False), 'application/json')
            if send:
                self.store.message_sent(members, ordinal, said, request_id, self.clock())
                self.store.message_proved()
                self.store.answered(request_id, answer.__dict__, self.clock())
            log.info('cuenta=%s op=%s -> 200', self.name, request.operation)
            return answer
        except Exception as exc:
            if self.page and not isinstance(exc, pagina.Stop):
                try:why = await self.page.trouble()
                except Exception:why = ''
                if why:exc = pagina.Stop(why, session=pagina.lost_session(why))
            # The cause, for whoever reads the log: our own sentences and counts, never anything the page showed.
            log.warning('cuenta=%s op=%s no se hizo: %s %s', self.name, request.operation, type(exc).__name__, str(exc)[:300])
            if talk and send and not isinstance(exc, pagina.Stop):
                await self._witness(talk, request, exc, pressed, ordinal)
            if talk and not isinstance(exc, pagina.Stop):
                # Before the click, what was typed is taken back. After it, the composer is never touched again (the
                # message may be on its way): her bubble is only closed, so nothing later is typed into it.
                try:await asyncio.wait_for(talk.close() if pressed else talk.tidy(), 12)
                except Exception:pass
            if isinstance(exc, pagina.Stop):
                await self._stop(str(exc), exc.session)
            if pressed:
                if self.store.message_failed(self.clock()):
                    log.warning('cuenta=%s envío de mensajes TRABADO: dos envíos seguidos sin comprobarse', self.name)
                raise Refused(504, 'el mensaje pudo haber salido; no se repetirá') from None
            if isinstance(exc, Refused):raise
            if isinstance(exc, pagina.Stop):raise Refused(409, 'LinkedIn frenó al abrir la conversación; la cuenta se detiene') from None
            if isinstance(exc, mensajes.Refusal):raise Refused(422, str(exc), code=exc.code) from None
            if isinstance(exc, mensajes.Late):raise Refused(503, f'{exc} No salió nada.') from None
            # A screen this code does not know is ours to mend, not LinkedIn pushing back: this call is refused with what
            # was counted, and the account goes on (it is NOT stopped).
            slow = isinstance(exc, TimeoutError) or type(exc).__name__ == 'TimeoutError'
            reason = str(exc) if isinstance(exc, mensajes.Changed) else \
                'LinkedIn tardó demasiado en mostrar la conversación; no se envió nada.' if slow else \
                'La pantalla de mensajes no se reconoce; no se envió nada.'
            raise Refused(422, reason, code='message_screen') from None

"""Private messages (navegador/mensajes.py): the probe and the send, three ways. Every screen here is invented, and the
markup the steps look for is ASSUMED: nothing in this file shows that they match LinkedIn's real pages.

- MessageGuards: the account's guards around the fixed steps (a stub in their place): the switch, the caps and the
  spacing, the request_id and the permanent mark per member and message, what is uncertain, and what stops the account.
- ConversationSteps: the steps' own decisions on a fake page that answers their in-page scripts (tests/ has no Chromium
  in CI): what the probe returns, the happy path, every refusal, and the proof after the click.
- LocalMessageTests: the same steps and their in-page scripts in a real Chromium on fixtures/mensaje.html. Skipped where
  Chromium is not installed (CI): they run only on a machine that has it."""
import json
import tempfile
import time
import unittest
import uuid
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from linkedin_directo import LinkedInError
from linkedin_directo.transporte import Answer, Request, Transport, bad_path
from navegador import ajustes, mensajes, pagina, sondeo
from navegador.ajustes import Settings, load
from navegador.cuenta import Account, Refused, write_kind
from navegador.servidor import SERVICE, build
from tests.falsos import TOKEN, World

ANA, BEA = 'ana-ficticia', 'bea-ficticia'
TEXT = 'Hola Ana, vi tu publicación sobre procesos de soporte.'
AUTH = {'Authorization': f'Bearer {TOKEN}'}


def box(member=ANA):
    return Request('POST', f'/in/{member}/', 'message', {'action': 'box'}, False, 'message_box')


def send(text=TEXT, expect='empty', count=0, member=ANA):
    return Request('POST', f'/in/{member}/', 'message', {'action': 'send', 'text': text, 'expect': expect, 'count': count},
                   True, 'message_send')


# --- the account's guards, with the steps stubbed ------------------------------------------------------------------------
class StubConversation:
    instances = []
    problem = None  # raised by probe and ready: the screen's own failure
    lost = False  # the click went out and the proof never came

    def __init__(self, page, path, rand):
        self.path, self.clicks, self.tidied, self.typed = path, 0, 0, []
        self.__class__.instances.append(self)

    async def probe(self, sending):
        if self.problem:
            raise self.problem
        return {'degree': 1, 'sending': sending}

    async def ready(self, text, expect, count):
        if self.problem:
            raise self.problem
        self.typed.append(text)
        return 'send control'

    async def send(self, button, text, count):
        self.clicks += 1
        if self.lost:
            raise RuntimeError('lost')
        return {'sent': True, 'ordinal': count + 1}

    async def tidy(self):
        self.tidied += 1
        return True


class MessageGuards(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.world = World(messages=True)
        self.addCleanup(self.world.tmp.cleanup)
        self.account = Account('prueba', self.world.settings, **self.world.deps())
        self.addAsyncCleanup(self.account.close)
        stub = patch('navegador.cuenta.mensajes.Conversation', StubConversation)
        stub.start()
        self.addCleanup(stub.stop)
        StubConversation.instances, StubConversation.problem, StubConversation.lost = [], None, False

    async def call(self, request, rid=None):
        answer = await self.account.call(request, rid or uuid.uuid4().hex, self.world.clock())
        return json.loads(answer.text)

    async def refused(self, request, rid=None):
        with self.assertRaises(Refused) as caught:
            await self.call(request, rid)
        return caught.exception

    def used(self, kind):
        return len(self.account.store.usage(kind, self.world.clock()))

    def clicks(self):
        return sum(c.clicks for c in StubConversation.instances)

    async def test_the_send_is_off_until_the_switch_and_nothing_opens(self):
        self.account.settings = replace(self.world.settings, messages=False)
        exc = await self.refused(send())
        self.assertEqual((exc.status, exc.code), (422, 'message_off'))
        self.assertIn('NAVEGADOR_MENSAJES_ENVIO', exc.reason)
        self.assertEqual((self.world.browser.launches, StubConversation.instances, self.used('message')), (0, [], 0))
        # The probe reads and never sends: it does not wait for the switch, and says how the switch is.
        self.assertEqual(await self.call(box()), {'degree': 1, 'sending': False})

    def test_the_switch_and_the_caps_come_from_the_environment_and_default_low_and_off(self):
        default = load({}, need_token=False)
        self.assertEqual((default.messages, default.budgets[('message', 'day')], default.budgets[('probe', 'day')]),
                         (False, 10, 20))
        self.assertEqual((default.message_gap, default.message_pair_gap), (600.0, 45.0))
        on = load({'NAVEGADOR_MENSAJES_ENVIO': 'true', 'NAVEGADOR_MENSAJES_DIA': '3', 'NAVEGADOR_MENSAJES_ESPACIO_S': '1',
                   'NAVEGADOR_MENSAJES_ESPACIO_PAR_S': '0', 'NAVEGADOR_SONDEOS_MENSAJE_DIA': '4'}, need_token=False)
        self.assertEqual((on.messages, on.budgets[('message', 'day')], on.budgets[('probe', 'day')]), (True, 3, 4))
        # The spacing has a floor whatever the environment says.
        self.assertEqual((on.message_gap, on.message_pair_gap), (ajustes.MESSAGE_GAP_FLOOR, ajustes.MESSAGE_PAIR_GAP_FLOOR))
        self.assertFalse(load({'NAVEGADOR_MENSAJES_ENVIO': 'sí'}, need_token=False).messages)
        self.assertEqual(write_kind(send()), 'message')

    async def test_the_probe_is_a_paced_read_with_its_own_cap(self):
        self.account.settings = replace(self.world.settings, budgets={**ajustes.BUDGETS, ('probe', 'day'): 1})
        self.assertEqual((await self.call(box()))['degree'], 1)
        self.assertEqual((self.world.pauses, self.used('read'), self.used('probe'), self.used('write')), ([7.0], 1, 1, 0))
        exc = await self.refused(box(BEA))
        self.assertEqual((exc.status, exc.code), (422, 'budget'))
        self.assertIn('sondeos', exc.reason)
        self.assertEqual(len(StubConversation.instances), 1)

    async def test_a_send_counts_once_and_the_same_request_id_gets_the_same_answer(self):
        rid = uuid.uuid4().hex
        self.assertEqual(await self.call(send(), rid), {'sent': True, 'ordinal': 1})
        self.assertEqual((self.used('message'), self.used('write'), self.clicks()), (1, 1, 1))
        self.assertEqual(await self.call(send(), rid), {'sent': True, 'ordinal': 1})
        self.assertEqual((self.used('message'), self.clicks(), len(StubConversation.instances)), (1, 1, 1))
        key = mensajes.member_key('/in/ana-ficticia/')
        self.assertEqual(self.account.store.message_attempt(key, 1)['state'], 'sent')
        # Who it went to is kept as a hash, never her identifier.
        names = [p.name for p in (self.account.store.root / 'mensajes').iterdir()]
        self.assertFalse(any('ana' in name for name in names), names)

    async def test_the_same_message_to_the_same_member_never_leaves_twice_even_after_a_restart(self):
        await self.call(send())
        self.world.clock.now += 3600
        exc = await self.refused(send('Otro texto para ella'))
        self.assertEqual((exc.status, exc.code), (422, 'message_repeated'))
        await self.account.close()
        self.account.store.prune_writes(self.world.clock() + 31 * 86400)
        again = Account('prueba', self.world.settings, **self.world.deps())
        self.addAsyncCleanup(again.close)
        with self.assertRaises(Refused) as caught:
            await again.call(send(member='Ana-Ficticia'), uuid.uuid4().hex, self.world.clock())  # the same person
        self.assertEqual(caught.exception.code, 'message_repeated')
        self.assertEqual(self.clicks(), 1)
        # Her second message is another one: allowed once the first is in the thread (the steps check that).
        self.assertEqual(await self.call(send('Y una pregunta', 'last_from_me', 1)), {'sent': True, 'ordinal': 2})

    async def test_a_send_whose_proof_never_came_is_uncertain_counted_and_never_repeated(self):
        StubConversation.lost = True
        rid = uuid.uuid4().hex
        exc = await self.refused(send(), rid)
        self.assertEqual(exc.status, 504)
        self.assertIn('pudo haber salido', exc.reason)
        self.assertEqual((self.used('message'), self.clicks()), (1, 1))
        self.assertEqual(StubConversation.instances[-1].tidied, 0)  # nothing is touched after the click
        self.assertEqual(self.account.store.message_attempt(mensajes.member_key('/in/ana-ficticia/'), 1)['state'], 'sending')
        self.assertFalse(self.account.store.stopped())
        StubConversation.lost = False
        self.world.clock.now += 3600
        self.assertEqual((await self.refused(send(), rid)).status, 409)  # the same call again
        self.assertEqual((await self.refused(send())).code, 'message_repeated')  # the same message as a new call
        self.assertEqual(self.clicks(), 1)

    async def test_a_screen_it_does_not_recognize_refuses_the_call_and_never_stops_the_account(self):
        for problem, reason in ((mensajes.Changed('No hay exactamente un cuadro de texto (2 en la conversación, 2 en la página).'),
                                 '2 en la conversación'),
                                (TimeoutError('Timeout 15000ms exceeded.'), 'tardó demasiado'),
                                (RuntimeError('algo inesperado'), 'no se reconoce')):
            with self.subTest(problem=type(problem).__name__):
                StubConversation.problem = problem
                for request in (send(), box()):
                    exc = await self.refused(request)
                    self.assertEqual((exc.status, exc.code), (422, 'message_screen'))
                    self.assertIn(reason, exc.reason)
                self.assertFalse(self.account.store.stopped())
                self.assertEqual(self.clicks(), 0)
                self.assertEqual(StubConversation.instances[-1].tidied, 1)
        self.assertEqual(self.used('message'), 0)
        self.assertIsNone(self.account.store.message_attempt(mensajes.member_key('/in/ana-ficticia/'), 1))
        # The account goes on: the office's reads are not held by a message that could not be sent.
        answer = await self.account.call(Request('GET', '/voyager/api/me', 'voyager'), uuid.uuid4().hex, self.world.clock())
        self.assertEqual(answer.status, 200)
        StubConversation.problem = None
        self.assertEqual(await self.call(send()), {'sent': True, 'ordinal': 1})

    async def test_what_the_screen_said_reaches_the_caller_by_its_code(self):
        for code in ('message_degree', 'message_wall', 'message_thread', 'message_draft'):
            StubConversation.problem = mensajes.Refusal(code, 'Motivo; no se envió nada.')
            exc = await self.refused(send())
            self.assertEqual((exc.status, exc.code, exc.reason), (422, code, 'Motivo; no se envió nada.'))
        self.assertFalse(self.account.store.stopped())
        self.assertEqual((self.clicks(), self.used('message')), (0, 0))

    async def test_linkedin_pushing_back_does_stop_the_account(self):
        StubConversation.problem = pagina.Stop('la página está en /checkpoint', session=True)
        exc = await self.refused(send())
        self.assertEqual(exc.status, 409)
        self.assertTrue(self.account.store.stopped()['sesion'])
        self.assertEqual((await self.refused(box())).status, 409)
        self.assertEqual(self.clicks(), 0)

    async def test_an_account_already_stopped_sends_nothing(self):
        self.account.store.stop('Parada del operador', self.world.clock())
        for request in (send(), box()):
            self.assertEqual((await self.refused(request)).status, 409)
        self.assertEqual((StubConversation.instances, self.world.browser.launches), ([], 0))

    async def test_the_daily_cap_of_messages_is_the_services_own(self):
        self.account.settings = replace(self.world.settings, budgets={**ajustes.BUDGETS, ('message', 'day'): 2})
        for member in (ANA, BEA):
            await self.call(send(member=member))
            self.world.clock.now += 3600
        exc = await self.refused(send(member='carla-ficticia'))
        self.assertEqual((exc.status, exc.code), (422, 'budget'))
        self.assertIn('mensajes privados por día', exc.reason)
        self.assertGreater(exc.retry_after, 0)
        self.assertEqual((self.clicks(), len(StubConversation.instances)), (2, 2))  # refused before her profile loads
        self.world.clock.now += 86400
        self.assertEqual((await self.call(send(member='carla-ficticia')))['sent'], True)

    async def test_two_messages_are_spaced_and_a_pair_to_one_person_has_its_own_shorter_space(self):
        await self.call(send())
        sent_at = self.world.clock()
        exc = await self.refused(send(member=BEA))  # another person: the long space
        self.assertEqual((exc.status, exc.code), (422, 'budget'))
        self.assertIn('espacio mínimo', exc.reason)
        self.assertTrue(0 < exc.retry_after <= 600, exc.retry_after)
        exc = await self.refused(send('Y una pregunta', 'last_from_me', 1))  # the same person: the pair's space
        self.assertTrue(0 < exc.retry_after <= 45, exc.retry_after)
        self.assertEqual((self.clicks(), len(StubConversation.instances)), (1, 1))
        self.world.clock.now = sent_at + 46
        self.assertEqual(await self.call(send('Y una pregunta', 'last_from_me', 1)), {'sent': True, 'ordinal': 2})
        self.world.clock.now += 300
        self.assertEqual((await self.refused(send(member=BEA))).code, 'budget')  # counted from the pair's second
        self.world.clock.now += 301
        self.assertEqual((await self.call(send(member=BEA)))['sent'], True)

    async def test_the_allowlist_is_checked_in_the_service_before_anything_opens(self):
        bad = (send('Mira https://ejemplo.test/oferta'), send('Visita ejemplo.com'), send('x' * 601), send('  Hola'),
               send('Hola\x07'), send('a\nb\nc\nd\ne\nf'), send(expect='last_from_me', count=0), send(expect='any'),
               send(expect='empty', count=1), send(count=True), send(member='a/../feed'),
               Request('POST', '/in/ana-ficticia/', 'message', {'action': 'send', 'text': TEXT, 'expect': 'empty', 'count': 0},
                       False, 'message_send'),
               Request('POST', '/in/ana-ficticia/', 'message', {'action': 'box', 'script': 'x'}, False, 'message_box'),
               Request('POST', '/in/ana-ficticia/', 'message', {'action': 'reply'}, False, 'message_reply'),
               Request('POST', '/messaging/thread/2-abc==/', 'message', {'action': 'box'}, False, 'message_box'),
               Request('GET', '/in/ana-ficticia/', 'message', None, False, 'message_box'))
        for request in bad:
            with self.subTest(body=str(request.body)[:60]):
                exc = await self.refused(request)
                self.assertEqual((exc.status, exc.code), (422, ''))
        self.assertEqual((StubConversation.instances, self.world.browser.launches), ([], 0))

    async def test_over_http_a_refusal_carries_its_code(self):
        client = TestClient(TestServer(build(replace(self.world.settings, messages=False), **self.world.deps())))
        await client.start_server()
        self.addAsyncCleanup(client.close)
        response = await client.post('/v1/cuentas/prueba/llamadas', headers=AUTH,
                                     json={**send().__dict__, 'request_id': uuid.uuid4().hex})
        self.assertEqual((response.status, (await response.json())['code']), (422, 'message_off'))
        response = await client.post('/v1/cuentas/prueba/llamadas', headers=AUTH,
                                     json={**box().__dict__, 'request_id': uuid.uuid4().hex})
        body = await response.json()
        self.assertEqual((response.status, json.loads(body['text'])), (200, {'degree': 1, 'sending': False}))


# --- the steps, on a fake page that answers their in-page scripts --------------------------------------------------------
def norm(text):
    return ' '.join((text or '').split())


class Element:
    def __init__(self, screen, which):
        self.screen, self.which = screen, which

    async def click(self, timeout=None):
        self.screen.click(self.which)


class Handle:
    def __init__(self, element):
        self.element = element

    def as_element(self):
        return self.element


class Keyboard:
    def __init__(self, screen):
        self.screen = screen

    async def type(self, text, delay=0):
        self.screen.delays.append(delay)
        self.screen.key(text)

    async def press(self, key):
        self.screen.key(key, pressed=True)


class Screen:
    """A member's profile and her message box as mensajes.LOOK, PICK, OPENED and DIGEST would find them. It is also the
    fake tab. Defaults: a 1st-degree connection, one «Enviar mensaje» control, an empty thread, a box that sends."""

    def __init__(self, **changes):
        self.degree, self.top, self.buttons, self.connect = '· 1er', 1, 1, 0
        self.stale, self.closable = 0, True  # bubbles left open by an earlier page, and whether they close
        self.opens = 'box'  # what the click on «Enviar mensaje» brings: box, inmail, premium, page, nothing
        self.thread = []  # ('me' | 'member', text), oldest first
        self.draft, self.composers, self.lists, self.sends, self.hints = '', 1, 1, 1, 0
        self.sending = 'ok'  # ok; lost (nothing shows after the click); other (another text shows)
        self.replies_while_typing = False
        self.lands = None  # the path the profile's address ends on, when not the one asked
        self.box, self.wall, self.focus, self.selected = False, '', False, False
        self.url, self.clicks, self.typed, self.delays, self.gotos, self.waits = 'about:blank', [], [], [], [], []
        self.keyboard = Keyboard(self)
        self.first = self
        self.__dict__.update(changes)

    # -- what the steps call
    async def goto(self, url, **options):
        self.gotos.append(url)
        self.url = url if self.lands is None else pagina.ORIGIN + self.lands
        self.box = False

    def locator(self, selector):
        return self

    async def wait_for(self, **options):
        pass

    async def wait_for_timeout(self, ms):
        self.waits.append(ms)

    async def evaluate(self, script, arg=None):
        if script is mensajes.DIGEST:
            return {'top': [{'d': 0, 'tag': 'section'}], 'boxes': [], 'editables': [], 'dialogs': []}
        assert script is mensajes.LOOK, script[:40]
        return self.look(arg)

    async def evaluate_handle(self, script, arg):
        assert script is mensajes.PICK
        _, which, _ = arg
        boxes = self.stale + (1 if self.box else 0)
        alone = self.box and boxes == 1
        there = {'message': self.top and self.buttons == 1, 'close': boxes and self.closable,
                 'composer': alone and self.composers == 1, 'send': alone and self.sends == 1}[which]
        return Handle(Element(self, which) if there else None)

    async def wait_for_function(self, script, arg=None, timeout=None):
        if script is mensajes.OPENED:
            done = self.box or self.wall or not self.url.split('linkedin.com')[-1].startswith('/in/')
        else:
            state = self.look(arg)
            done = state['last_mine'] is True and state['from_me'] == arg['count'] + 1 and state['empty'] is True
        if not done:
            raise TimeoutError('Timeout exceeded.')

    # -- the fake world
    def look(self, arg):
        boxes = self.stale + (1 if self.box else 0)
        alone = self.box and boxes == 1
        composer = alone and self.composers == 1
        text = None if arg.get('text') is None else norm(arg['text'])
        rows = self.thread if alone else []
        mine = [said for who, said in rows if who == 'me']
        return {'where': '/' + self.url.split('linkedin.com')[-1].split('/')[1], 'top': self.top,
                'badges': 1 if self.degree else 0, 'degree': self.degree, 'buttons': self.buttons, 'connect': self.connect,
                'boxes': boxes, 'composers': (self.composers if self.box else 0) + self.stale,
                'in_box': self.composers if alone else 0, 'dialogs': 1 if self.wall else 0, 'wall': self.wall,
                'lists': self.lists if alone else 0, 'sends': self.sends if alone else 0,
                'enabled': bool(norm(self.draft)) if alone and self.sends == 1 else None,
                'empty': norm(self.draft) == '' if composer else None,
                'typed': norm(self.draft) == text if composer and text is not None else None,
                'messages': len(rows), 'from_me': len(mine), 'from_member': len(rows) - len(mine),
                'last': rows[-1][0] if rows else None,
                'last_mine': norm(mine[-1]) == text if mine and text is not None else None,
                'events': [{'from': who, 'at': '2026-12-18T10:00:00Z'} for who, _ in rows][-20:],
                'hints': self.hints if alone else 0}

    def click(self, which):
        self.clicks.append(which)
        if which == 'message':
            if self.opens == 'box':
                self.box = True
            elif self.opens in ('inmail', 'premium'):
                self.wall = self.opens
            elif self.opens == 'page':
                self.url = pagina.ORIGIN + '/messaging/thread/new/'
        elif which == 'close':
            if self.stale:
                self.stale -= 1
            else:
                self.box = False
        elif which == 'composer':
            self.focus = True
        elif which == 'send':
            if self.sending == 'ok':
                self.thread.append(('me', self.draft))
            elif self.sending == 'other':
                self.thread.append(('me', 'otra cosa'))
            if self.sending != 'lost':
                self.draft = ''

    def key(self, text, pressed=False):
        self.typed.append(text)
        if not self.focus:
            return
        if not pressed:
            self.draft += text
            if self.replies_while_typing:
                self.thread.append(('member', 'Texto secreto de ella'))
                self.replies_while_typing = False
        elif text == 'Shift+Enter':
            self.draft += '\n'
        elif text == 'Control+A':
            self.selected = True
        elif text == 'Backspace' and self.selected:
            self.draft, self.selected = '', False
        elif text == 'Enter':
            self.click('send')


class FakePage:
    def __init__(self, screen, why=''):
        self.tab, self.why = screen, why

    async def trouble(self):
        return self.why


def talk(path=f'/in/{ANA}/', why='', **changes):
    screen = Screen(**changes)
    return mensajes.Conversation(FakePage(screen, why), path, rand=lambda low, high: low), screen


class ConversationSteps(unittest.IsolatedAsyncioTestCase):
    async def test_the_probe_describes_the_box_and_types_and_sends_nothing(self):
        history = [('me', 'Texto secreto mío'), ('member', 'Texto secreto de ella')]
        steps, screen = talk(thread=list(history))
        seen = await steps.probe(sending=False)
        self.assertEqual(screen.gotos, ['https://www.linkedin.com/in/ana-ficticia/'])
        self.assertEqual((screen.clicks, screen.typed, screen.thread), (['message', 'close'], [], history))
        self.assertEqual({k: seen[k] for k in ('degree', 'button', 'opened', 'wall', 'refusal', 'reason', 'sending', 'closed',
                                               'where')},
                         {'degree': 1, 'button': 1, 'opened': True, 'wall': '', 'refusal': '', 'reason': '',
                          'sending': False, 'closed': True, 'where': '/in'})
        self.assertEqual(seen['thread'], {'exists': True, 'messages': 2, 'from_me': 1, 'from_member': 1, 'last': 'member',
                                          'events': [{'from': 'me', 'at': '2026-12-18T10:00:00Z'},
                                                     {'from': 'member', 'at': '2026-12-18T10:00:00Z'}]})
        self.assertEqual((seen['composer'], seen['send']), ({'count': 1, 'empty': True}, {'count': 1, 'enabled': False}))
        self.assertEqual(seen['counts'], {'top': 1, 'badges': 1, 'connect': 0, 'boxes': 1, 'composers': 1, 'dialogs': 0,
                                          'lists': 1, 'hints': 0})
        self.assertEqual(set(seen['digest']), {'top', 'boxes', 'editables', 'dialogs'})
        self.assertNotIn('secreto', json.dumps(seen, ensure_ascii=False))  # directions and times, never what was said

    async def test_the_probe_goes_on_past_what_it_does_not_recognize_and_says_so(self):
        steps, screen = talk(degree='')  # the badge's selector is wrong: the box is still opened and described
        seen = await steps.probe(sending=True)
        self.assertEqual((seen['degree'], seen['refusal'], seen['opened'], seen['composer']['count'], seen['sending']),
                         (None, 'message_screen', True, 1, True))
        self.assertIn('grado', seen['reason'])
        self.assertEqual(screen.clicks, ['message', 'close'])
        for changes, refusal, wall, clicks in (({'degree': '· 2º'}, 'message_degree', '', ['message', 'close']),
                                               ({'buttons': 0, 'connect': 1}, 'message_wall', 'connect', []),
                                               ({'buttons': 2}, 'message_screen', '', []),
                                               ({'opens': 'inmail'}, 'message_wall', 'inmail', ['message']),
                                               ({'opens': 'nothing'}, 'message_screen', '', ['message']),
                                               ({'composers': 2}, 'message_screen', '', ['message', 'close'])):
            with self.subTest(changes=changes):
                steps, screen = talk(**changes)
                seen = await steps.probe(sending=False)
                self.assertEqual((seen['refusal'], seen['wall'], screen.clicks, screen.typed), (refusal, wall, clicks, []))

    async def test_a_message_is_typed_sent_once_and_seen_in_the_thread(self):
        steps, screen = talk()
        button = await steps.ready(TEXT, 'empty', 0)
        self.assertEqual((screen.draft, screen.thread, screen.clicks), (TEXT, [], ['message', 'composer']))
        self.assertTrue(all(25 * 0.8 <= d <= 110 * 1.2 for d in screen.delays), screen.delays)
        sent = await steps.send(button, TEXT, 0)
        self.assertEqual(screen.thread, [('me', TEXT)])
        self.assertEqual(screen.clicks, ['message', 'composer', 'send', 'close'])
        self.assertEqual(sent, {'sent': True, 'ordinal': 1, 'closed': True,
                                'thread': {'exists': True, 'messages': 1, 'from_me': 1, 'from_member': 0, 'last': 'me',
                                           'events': [{'from': 'me', 'at': '2026-12-18T10:00:00Z'}]}})
        self.assertNotIn('Hola', json.dumps(sent, ensure_ascii=False))

    async def test_the_second_of_a_pair_goes_only_after_the_first_is_in_the_thread(self):
        steps, screen = talk(thread=[('me', 'Hola Ana')])
        button = await steps.ready('Y una pregunta', 'last_from_me', 1)
        self.assertEqual((await steps.send(button, 'Y una pregunta', 1))['ordinal'], 2)
        self.assertEqual(screen.thread, [('me', 'Hola Ana'), ('me', 'Y una pregunta')])
        for thread, expect, count in (([], 'last_from_me', 1), ([('me', 'a'), ('me', 'b')], 'last_from_me', 1),
                                      ([('me', 'a')], 'empty', 0), ([('member', 'a')], 'empty', 0),
                                      ([('me', 'a'), ('member', 'b')], 'last_from_me', 1)):
            with self.subTest(thread=thread, expect=expect):
                steps, screen = talk(thread=list(thread))
                with self.assertRaises(mensajes.Refusal) as caught:
                    await steps.ready('Y una pregunta', expect, count)
                self.assertEqual(caught.exception.code, 'message_thread')
                self.assertEqual((screen.typed, screen.thread), ([], thread))

    async def test_a_line_break_is_typed_as_shift_enter_because_a_bare_enter_may_send(self):
        steps, screen = talk()
        text = 'Hola Ana.\nVi tu publicación.'
        button = await steps.ready(text, 'empty', 0)
        self.assertEqual(screen.typed, ['Hola Ana.', 'Shift+Enter', 'Vi tu publicación.'])
        self.assertEqual(screen.thread, [])
        await steps.send(button, text, 0)
        self.assertEqual(screen.thread, [('me', text)])

    async def test_every_screen_that_is_not_the_expected_one_refuses_before_typing(self):
        refusals = (({'degree': '· 2º'}, 'message_degree'), ({'degree': '3er+'}, 'message_degree'),
                    ({'buttons': 0, 'connect': 1}, 'message_wall'), ({'opens': 'inmail'}, 'message_wall'),
                    ({'opens': 'premium'}, 'message_wall'), ({'draft': 'algo que quedó'}, 'message_draft'))
        for changes, code in refusals:
            with self.subTest(changes=changes):
                steps, screen = talk(**changes)
                with self.assertRaises(mensajes.Refusal) as caught:
                    await steps.ready(TEXT, 'empty', 0)
                self.assertEqual(caught.exception.code, code)
                self.assertIn('no se envió nada', str(caught.exception))
                self.assertEqual((screen.typed, 'send' in screen.clicks), ([], False))
        changed = (({'degree': ''}, 'grado'), ({'top': 0, 'degree': '', 'buttons': 0}, 'cabecera'),
                   ({'buttons': 2}, '«Enviar mensaje»'), ({'buttons': 0}, '«Enviar mensaje»'),
                   ({'composers': 2}, 'cuadro de texto (2'), ({'composers': 0}, 'cuadro de texto (0'),
                   ({'lists': 0}, 'lista de mensajes'), ({'sends': 0}, 'control de enviar (0'),
                   ({'sends': 2}, 'control de enviar (2'), ({'hints': 3}, '3 señales'),
                   ({'stale': 1, 'closable': False}, 'ya había 1'), ({'opens': 'page'}, '/messaging'),
                   ({'lands': '/in/otra-persona/'}, 'no es el perfil'), ({'lands': '/feed/'}, 'no es el perfil'))
        for changes, words in changed:
            with self.subTest(changes=changes):
                steps, screen = talk(**changes)
                with self.assertRaises(mensajes.Changed) as caught:
                    await steps.ready(TEXT, 'empty', 0)
                self.assertIn(words.casefold(), str(caught.exception).casefold())
                self.assertEqual((screen.typed, 'send' in screen.clicks), ([], False))
        steps, screen = talk(opens='nothing')
        with self.assertRaises(TimeoutError):
            await steps.ready(TEXT, 'empty', 0)
        self.assertEqual(screen.typed, [])

    async def test_bubbles_left_open_are_closed_first_and_a_profile_id_may_land_on_her_public_address(self):
        steps, screen = talk(path='/in/ACoAAB1234567890abcdef/', stale=2, lands='/in/ana-ficticia/')
        button = await steps.ready(TEXT, 'empty', 0)
        self.assertEqual(screen.clicks, ['close', 'close', 'message', 'composer'])
        await steps.send(button, TEXT, 0)
        self.assertEqual((screen.thread, screen.stale, screen.box), ([('me', TEXT)], 0, False))

    async def test_if_she_writes_while_the_text_is_typed_nothing_is_sent_and_the_draft_is_taken_back(self):
        steps, screen = talk(replies_while_typing=True)
        with self.assertRaises(mensajes.Refusal) as caught:
            await steps.ready(TEXT, 'empty', 0)
        self.assertEqual(caught.exception.code, 'message_thread')
        self.assertEqual(screen.draft, TEXT)
        self.assertTrue(await steps.tidy())
        self.assertEqual((screen.draft, screen.box, 'send' in screen.clicks), ('', False, False))
        self.assertEqual(screen.thread, [('member', 'Texto secreto de ella')])

    async def test_a_text_the_box_did_not_take_as_typed_is_not_sent(self):
        steps, screen = talk()
        screen.key = lambda text, pressed=False: setattr(screen, 'draft', screen.draft + text.upper())
        with self.assertRaises(mensajes.Changed) as caught:
            await steps.ready(TEXT, 'empty', 0)
        self.assertIn('no coincide', str(caught.exception))
        self.assertNotIn('send', screen.clicks)

    async def test_without_the_proof_after_the_click_the_send_raises_and_clicks_once(self):
        for sending in ('lost', 'other'):
            with self.subTest(sending=sending):
                steps, screen = talk(sending=sending)
                button = await steps.ready(TEXT, 'empty', 0)
                with self.assertRaises(TimeoutError):
                    await steps.send(button, TEXT, 0)
                self.assertEqual(screen.clicks.count('send'), 1)

    async def test_linkedin_pushing_back_is_a_stop_and_not_a_changed_screen(self):
        for why, session in (('la página está en /checkpoint', True), ('HTTP 429 en una llamada de la propia página', False)):
            steps, screen = talk(why=why)
            with self.assertRaises(pagina.Stop) as caught:
                await steps.ready(TEXT, 'empty', 0)
            self.assertEqual((str(caught.exception), caught.exception.session), (why, session))
            self.assertEqual(screen.clicks, [])
            steps, screen = talk(why=why)
            with self.assertRaises(pagina.Stop):
                await steps.probe(sending=False)

    def test_what_is_kept_of_a_member_and_how_her_degree_is_read(self):
        self.assertEqual(mensajes.member_key('/in/Ana-Ficticia/'), mensajes.member_key('/in/ana-ficticia/'))
        self.assertEqual(mensajes.member_key('/in/jos%C3%A9-p/'), mensajes.member_key('/in/josé-p/'))
        self.assertNotEqual(mensajes.member_key('/in/ana-ficticia/'), mensajes.member_key('/in/bea-ficticia/'))
        self.assertRegex(mensajes.member_key('/in/ana-ficticia/'), r'^[0-9a-f]{32}$')
        self.assertEqual([mensajes.degree(t) for t in ('· 1er', '1st', ' 2º', '3er+', '', 'Premium', None)],
                         [1, 1, 2, 3, None, None, None])


# --- the probe by hand (python -m navegador mensaje) -----------------------------------------------------------------------
class Answering(Transport):
    def __init__(self, result):
        self.result, self.requests = result, []

    def send(self, request):
        self.requests.append(request)
        if isinstance(self.result, Exception):
            raise self.result
        return Answer(200, json.dumps(self.result), 'application/json')


class ProbeCommandTests(unittest.TestCase):
    def run_probe(self, result, tmp):
        lines, transport = [], Answering(result)
        code = sondeo.run('', TOKEN, 'prueba', ANA, Path(tmp), out=lines.append, transport=transport)
        return code, lines, transport

    def test_it_asks_the_service_for_the_probe_only_and_keeps_the_answer(self):
        seen = {'degree': 1, 'button': 1, 'opened': True, 'wall': '', 'refusal': '', 'reason': '', 'sending': False,
                'closed': True, 'thread': {'messages': 0, 'from_me': 0, 'from_member': 0, 'last': None},
                'composer': {'count': 1, 'empty': True}, 'send': {'count': 1, 'enabled': False}, 'digest': {'top': []}}
        with tempfile.TemporaryDirectory() as tmp:
            code, lines, transport = self.run_probe(seen, tmp)
            self.assertEqual(code, sondeo.OK)
            self.assertEqual(transport.requests, [box()])
            files = list((Path(tmp) / 'sondeos').glob('sondeo-prueba-*.json'))
            self.assertEqual([json.loads(f.read_text()) for f in files], [seen])
            self.assertIn('APAGADO', '\n'.join(lines))
            code, lines, _ = self.run_probe({**seen, 'refusal': 'message_screen', 'reason': 'No se reconoce el grado.'}, tmp)
            self.assertEqual(code, sondeo.BROKEN)
            self.assertIn('No se reconoce el grado.', lines[-1])

    def test_a_stop_and_a_call_that_did_not_run_have_their_own_exit_codes(self):
        cases = ((LinkedInError('detenida', kind='stopped', status=409, pause=True), sondeo.HALTED),
                 (LinkedInError('sin sesión', kind='login', status=423, pause=True), sondeo.HALTED),
                 (LinkedInError('sin cupo', kind='budget', status=422, retry_after=60), sondeo.NOT_RUN),
                 (LinkedInError('ocupado', kind='not_sent', status=503), sondeo.NOT_RUN))
        with tempfile.TemporaryDirectory() as tmp:
            for error, expected in cases:
                with self.subTest(kind=error.kind):
                    code, lines, _ = self.run_probe(error, tmp)
                    self.assertEqual(code, expected)
            self.assertFalse((Path(tmp) / 'sondeos').exists())


# --- the same steps in a real Chromium, on the hand-written fixture ------------------------------------------------------
class LocalPage(pagina.Page):
    async def trouble(self):
        # Test-only boundary: every request is blocked unless it targets the test's local server.
        bad = bad_path(self.tab.url)
        return f'la página está en {bad}' if bad else ''


class LocalMessageTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        from patchright.async_api import async_playwright
        self.pw = await async_playwright().start()
        self.addAsyncCleanup(self.pw.stop)
        try:
            self.browser = await self.pw.chromium.launch(headless=True)
        except Exception as exc:
            self.skipTest('Chromium no disponible en sandbox: ' + str(exc).splitlines()[0])
        self.addAsyncCleanup(self.browser.close)
        self.context = await self.browser.new_context()
        self.addAsyncCleanup(self.context.close)
        self.html = Path(__file__).with_name('fixtures').joinpath('mensaje.html').read_text()
        site = web.Application()

        async def serve(req):
            return web.Response(text=self.html, content_type='text/html')
        site.router.add_get('/{tail:.*}', serve)
        self.site = TestServer(site)
        await self.site.start_server()
        self.addAsyncCleanup(self.site.close)
        self.origin = str(self.site.make_url('/')).rstrip('/')

        async def only_local(route):
            if route.request.url.startswith(self.origin + '/'):
                await route.continue_()
            else:
                await route.abort()
        await self.context.route('**/*', only_local)
        self.tab = await self.context.new_page()
        self.page = LocalPage(self.context, self.tab)
        self.page.loaded_at = time.time()

        async def opener(profile, settings):
            return self.page
        settings = Settings(TOKEN, Path(self.temp.name), pause=(0, 0), headless=True, messages=True, message_pair_gap=0)
        settings.account_dir('prueba').joinpath('perfil').mkdir(parents=True)
        app = build(settings, opener=opener)
        self.client = TestClient(TestServer(app))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)
        self.account = app[SERVICE].account('prueba')
        origin = patch('navegador.pagina.ORIGIN', self.origin)
        origin.start()
        self.addCleanup(origin.stop)

    async def call(self, request):
        response = await self.client.post('/v1/cuentas/prueba/llamadas', headers=AUTH,
                                          json={**request.__dict__, 'request_id': uuid.uuid4().hex})
        body = await response.json()
        return response.status, json.loads(body['text']) if response.status == 200 else body

    def seed(self, *messages):
        rows = [{'from': who, 'text': text, 'at': '2026-12-17T09:00:00Z'} for who, text in messages]
        self.html = self.html.replace('window.thread=[];', f'window.thread={json.dumps(rows)};')

    async def page_state(self):
        return await self.tab.evaluate('[sent, thread.map(m => m.from + ":" + m.text)]', isolated_context=False)

    async def test_the_probe_reads_the_fixture_and_returns_no_message_text(self):
        self.seed(('me', 'Texto secreto mío'), ('member', 'Texto secreto de ella'))
        status, seen = await self.call(box())
        self.assertEqual(status, 200, seen)
        self.assertEqual((seen['degree'], seen['button'], seen['opened'], seen['refusal'], seen['closed']),
                         (1, 1, True, '', True))
        self.assertEqual((seen['thread']['from_me'], seen['thread']['from_member'], seen['thread']['last']), (1, 1, 'member'))
        self.assertEqual((seen['composer'], seen['send']), ({'count': 1, 'empty': True}, {'count': 1, 'enabled': False}))
        self.assertNotIn('secreto', json.dumps(seen, ensure_ascii=False))
        labels = [node.get('label', '') for node in seen['digest']['boxes'][0]]
        self.assertIn('Escribe un mensaje…', labels)
        self.assertEqual((await self.page_state())[0], 0)

    async def test_a_pair_is_typed_and_sent_with_line_breaks_and_only_one_click_each(self):
        first, second = 'Hola Ana.\nVi tu publicación.', 'Y una pregunta sobre tu equipo'
        status, sent = await self.call(send(first))
        self.assertEqual((status, sent.get('sent'), sent.get('ordinal')), (200, True, 1), sent)
        status, sent = await self.call(send(second, 'last_from_me', 1))
        self.assertEqual((status, sent.get('ordinal'), sent['thread']['from_me']), (200, 2, 2), sent)
        count, thread = await self.page_state()
        self.assertEqual((count, len(thread)), (2, 2))
        self.assertEqual([' '.join(t.split()) for t in thread], ['me:Hola Ana. Vi tu publicación.', 'me:' + second])
        self.assertEqual(len(self.account.store.usage('message', time.time())), 2)

    async def test_when_she_already_wrote_nothing_is_typed_or_sent(self):
        self.seed(('member', 'Hola'))
        status, body = await self.call(send())
        self.assertEqual((status, body.get('code')), (422, 'message_thread'), body)
        self.assertEqual(await self.page_state(), [0, ['member:Hola']])
        self.assertFalse(self.account.store.stopped())

    async def test_a_wall_refuses_and_a_missing_proof_is_uncertain(self):
        self.html = self.html.replace('window.wall=false', 'window.wall=true')
        status, body = await self.call(send())
        self.assertEqual((status, body.get('code')), (422, 'message_wall'), body)
        self.html = self.html.replace('window.wall=true', 'window.wall=false').replace('window.lost=false', 'window.lost=true')
        with patch('navegador.mensajes.SLOW', 800):
            status, body = await self.call(send())
        self.assertEqual(status, 504, body)
        self.assertEqual((await self.page_state())[0], 1)
        self.assertEqual((await self.call(send()))[1].get('code'), 'message_repeated')
        self.assertFalse(self.account.store.stopped())

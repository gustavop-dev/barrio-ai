"""Private messages (navegador/mensajes.py): the probe and the send, three ways. Every screen here is invented, and the
markup the steps look for is ASSUMED: nothing in this file shows that they match LinkedIn's real pages.

- MessageGuards: the account's guards around the fixed steps (a stub in their place): the switch, the caps and the
  spacing, the request_id and the permanent marks per member, message and text, the latch after two sends without
  proof, what is uncertain, and what stops the account.
- ConversationSteps: the steps' own decisions on a fake page that answers their in-page scripts (tests/ has no Chromium
  in CI): what the probe returns, the happy path, every refusal, and the proof after the click.
- LocalMessageTests: the same steps and their in-page scripts in a real Chromium on fixtures/mensaje.html. Skipped where
  Chromium is not installed (CI): they run only on a machine that has it.

WHAT CI DOES NOT EXERCISE: the in-page scripts themselves (mensajes.LOOK, PICK, OPENED, DIGEST, and since 2026-12-28
VALID, OUTLINE, BROAD_LOOK, BROAD_PICK, BROAD_OPENED). The fake page below answers as they are meant to, so CI proves what
the steps decide on those answers, never that the scripts compute them. In particular the second look's decision (is
there exactly one control that writes to this person, and is she 1st degree) is taken INSIDE the page by BROAD_LOOK:
here it is only an answer the fake gives, and what is proved is that nothing is clicked unless that answer is «click»."""
import inspect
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
from linkedin_directo import permitidas
from linkedin_directo.transporte import Answer, Request, Transport, bad_path
import io
from contextlib import redirect_stdout

from navegador import __main__ as cli
from navegador import ajustes, mensajes, pagina, sondeo
from navegador.ajustes import ConfigError, Settings, load
from navegador.cuenta import Account, Refused, write_kind
from navegador.servidor import SERVICE, build
from tests.falsos import TOKEN, World

ANA, BEA = 'ana-ficticia', 'bea-ficticia'
TEXT = 'Hola Ana, vi tu publicación sobre procesos de soporte.'
AUTH = {'Authorization': f'Bearer {TOKEN}'}


def box(member=ANA, **fields):
    return Request('POST', f'/in/{member}/', 'message', {'action': 'box', **fields}, False, 'message_box')


def send(text=TEXT, expect='empty', count=0, member=ANA):
    return Request('POST', f'/in/{member}/', 'message', {'action': 'send', 'text': text, 'expect': expect, 'count': count},
                   True, 'message_send')


# --- the account's guards, with the steps stubbed ------------------------------------------------------------------------
class StubConversation:
    instances = []
    problem = None  # raised by probe and ready: the screen's own failure
    lost = False  # the click went out and the proof never came
    lands = None  # the address her profile lands on, when not the one asked

    def __init__(self, page, path, rand, selectors=None, overrides=()):
        self.path, self.clicks, self.tidied, self.closed, self.typed, self.forced = path, 0, 0, 0, [], None
        self.selectors, self.overrides = selectors, overrides
        self.__class__.instances.append(self)

    def keys(self):
        return sorted({mensajes.member_key(self.path), mensajes.member_key(self.lands or self.path)})

    async def probe(self, sending, force=False):
        if self.problem:
            raise self.problem
        self.forced = force
        return {'degree': 1, 'sending': sending}

    async def ready(self, text, expect, count, known=None):
        if self.problem:
            raise self.problem
        if known:
            known(self.keys())
        self.typed.append(text)
        return 'send control'

    async def send(self, button, text, count):
        self.clicks += 1
        if self.lost:
            raise RuntimeError('lost')
        return {'sent': True, 'ordinal': count + 1}

    async def close(self):
        self.closed += 1
        return True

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
        StubConversation.instances, StubConversation.problem, StubConversation.lost, StubConversation.lands = [], None, False, None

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

    def test_a_number_that_is_not_finite_is_refused_and_the_daily_cap_has_a_ceiling(self):
        # «nan» compares false with every floor: it would have switched the spacing off.
        for name in ('NAVEGADOR_MENSAJES_ESPACIO_S', 'NAVEGADOR_MENSAJES_ESPACIO_PAR_S', 'NAVEGADOR_PAUSA_MIN',
                     'NAVEGADOR_MENSAJES_DIA', 'NAVEGADOR_SONDEOS_MENSAJE_DIA'):
            for raw in ('nan', 'NaN', 'inf', '-inf', 'infinity', '1e999'):
                with self.subTest(name=name, raw=raw), self.assertRaises(ConfigError):
                    load({name: raw}, need_token=False)
        high = load({'NAVEGADOR_MENSAJES_DIA': '999', 'NAVEGADOR_MENSAJES_ESPACIO_S': '1e9'}, need_token=False)
        self.assertEqual(high.budgets[('message', 'day')], ajustes.MESSAGE_DAY_CEILING)
        self.assertEqual((ajustes.MESSAGE_DAY_CEILING, high.message_gap), (25, 1e9))
        self.assertEqual(load({'NAVEGADOR_MENSAJES_DIA': '25'}, need_token=False).budgets[('message', 'day')], 25)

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
        self.assertEqual(self.account.store.message_attempt([key], 1)['state'], 'sent')
        self.assertEqual(self.account.store.message_said([key], mensajes.text_key(TEXT))['state'], 'sent')
        # Who it went to and what was said are kept as hashes, never her identifier or the text.
        folder = self.account.store.root / 'mensajes'
        kept = ' '.join(p.name + p.read_text() for p in folder.iterdir())
        self.assertFalse(any(word in kept for word in ('ana', 'Hola', 'soporte')), kept)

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

    async def test_the_same_text_never_goes_twice_to_one_person_whatever_place_the_caller_says(self):
        await self.call(send())
        self.world.clock.now += 3600
        # The ordinal is the caller's word: a caller that lost count must not make her read the same text again.
        for again in (TEXT, TEXT.upper(), TEXT.replace(' ', '  ')):
            exc = await self.refused(send(again, 'last_from_me', 1))
            self.assertEqual((exc.status, exc.code), (422, 'message_repeated'))
            self.assertIn('mismo texto', exc.reason)
        self.assertEqual((self.clicks(), len(StubConversation.instances)), (1, 1))  # refused before her profile loads
        self.assertEqual((await self.call(send(member=BEA)))['sent'], True)  # the same text to another person is hers

    async def test_the_mark_also_holds_under_the_address_her_profile_landed_on(self):
        # Asked for by her profile id, her profile lands on her public address: both name her from now on.
        StubConversation.lands = '/in/ana-ficticia/'
        await self.call(send(member='ACoAAB1234567890abcdef'))
        self.world.clock.now += 3600
        exc = await self.refused(send('Otro texto'))  # asked by her public address: known before anything opens
        self.assertEqual(exc.code, 'message_repeated')
        self.assertEqual(len(StubConversation.instances), 1)
        # The other way round is only known once her profile landed: refused there, before anything is typed.
        StubConversation.lands = '/in/bea-ficticia/'
        await self.call(send(member=BEA))
        self.world.clock.now += 3600
        for request in (send('Otro texto', member='ACoAAB0987654321fedcba'),
                        send(TEXT, 'last_from_me', 1, member='ACoAAB0987654321fedcba')):
            exc = await self.refused(request)
            self.assertEqual((exc.status, exc.code), (422, 'message_repeated'))
            last = StubConversation.instances[-1]
            self.assertEqual((last.typed, last.clicks, last.tidied), ([], 0, 1))
        self.assertEqual((self.clicks(), self.used('message')), (2, 2))
        # A message that does go is marked under both of her names.
        self.assertEqual((await self.call(send('Y una pregunta', 'last_from_me', 1, member='ACoAAB0987654321fedcba')))['ordinal'], 2)
        both = {mensajes.member_key('/in/bea-ficticia/'), mensajes.member_key('/in/ACoAAB0987654321fedcba/')}
        self.assertEqual(set(self.account.store.last_message()['members']), both)
        for key in both:
            self.assertEqual(self.account.store.message_attempt([key], 2)['state'], 'sent')

    async def test_a_send_whose_proof_never_came_is_uncertain_counted_and_never_repeated(self):
        StubConversation.lost = True
        rid = uuid.uuid4().hex
        exc = await self.refused(send(), rid)
        self.assertEqual(exc.status, 504)
        self.assertIn('pudo haber salido', exc.reason)
        self.assertEqual((self.used('message'), self.clicks()), (1, 1))
        # After the click the composer is never touched again; her bubble is closed so nothing later lands in it.
        self.assertEqual((StubConversation.instances[-1].tidied, StubConversation.instances[-1].closed), (0, 1))
        self.assertEqual(self.account.store.message_attempt([mensajes.member_key('/in/ana-ficticia/')], 1)['state'], 'sending')
        self.assertFalse(self.account.store.stopped())
        StubConversation.lost = False
        self.world.clock.now += 3600
        self.assertEqual((await self.refused(send(), rid)).status, 409)  # the same call again
        self.assertEqual((await self.refused(send())).code, 'message_repeated')  # the same message as a new call
        self.assertEqual(self.clicks(), 1)

    async def test_two_sends_in_a_row_without_proof_latch_message_sending_off_and_not_the_account(self):
        StubConversation.lost = True
        for member in (ANA, BEA):
            self.assertEqual((await self.refused(send(member=member))).status, 504)
            self.world.clock.now += 3600
        StubConversation.lost = False
        opened = len(StubConversation.instances)
        exc = await self.refused(send(member='carla-ficticia'))
        self.assertEqual((exc.status, exc.code), (422, 'message_latched'))
        self.assertIn('mensajes prueba --reanudar', exc.reason)
        self.assertEqual((len(StubConversation.instances), self.clicks()), (opened, 2))  # nothing opened
        # Only message sending is off: the account is not stopped, it reads, and the probe still looks.
        self.assertFalse(self.account.store.stopped())
        self.assertEqual((await self.call(box()))['degree'], 1)
        answer = await self.account.call(Request('GET', '/voyager/api/me', 'voyager'), uuid.uuid4().hex, self.world.clock())
        self.assertEqual(answer.status, 200)
        # It outlives a restart, and only an operator releases it.
        await self.account.close()
        again = Account('prueba', self.world.settings, **self.world.deps())
        self.addAsyncCleanup(again.close)
        with self.assertRaises(Refused) as caught:
            await again.call(send(member='carla-ficticia'), uuid.uuid4().hex, self.world.clock())
        self.assertEqual(caught.exception.code, 'message_latched')
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.message_latch(self.world.settings, 'prueba'), 0)
        self.assertIn('TRABADO', out.getvalue())
        self.assertTrue(again.store.message_latched())  # looking does not release
        with redirect_stdout(io.StringIO()) as out:
            cli.message_latch(self.world.settings, 'prueba', release=True)
        self.assertIn('Destrabado', out.getvalue())
        self.world.clock.now += 3600
        answer = await again.call(send(member='carla-ficticia'), uuid.uuid4().hex, self.world.clock())
        self.assertEqual(json.loads(answer.text)['sent'], True)

    async def test_a_proved_send_between_two_failures_does_not_latch(self):
        for member, lost in ((ANA, True), (BEA, False), ('carla-ficticia', True)):
            StubConversation.lost = lost
            if lost:
                self.assertEqual((await self.refused(send(member=member))).status, 504)
            else:
                await self.call(send(member=member))
            self.world.clock.now += 3600
        self.assertEqual((self.account.store.message_failures(), self.account.store.message_latched()), (1, False))
        StubConversation.lost = False
        self.assertEqual((await self.call(send(member='dora-ficticia')))['sent'], True)
        self.assertEqual(self.account.store.message_failures(), 0)
        # A count that cannot be read is the latch's own: fail closed.
        (self.account.store.root / 'mensajes' / 'fallos.json').write_text('{')
        self.assertTrue(self.account.store.message_latched())

    async def test_a_failure_before_the_click_never_counts_toward_the_latch(self):
        StubConversation.problem = mensajes.Changed('No hay exactamente un control de enviar (0).')
        for member in (ANA, BEA, 'carla-ficticia'):
            self.assertEqual((await self.refused(send(member=member))).code, 'message_screen')
        self.assertEqual(self.account.store.message_failures(), 0)

    async def test_when_the_time_left_would_not_do_nothing_is_typed_and_the_call_may_be_tried_again(self):
        StubConversation.problem = mensajes.Late('No queda tiempo para escribir el texto y comprobar el envío (hacen falta 46 s).')
        exc = await self.refused(send())
        self.assertEqual((exc.status, exc.code), (503, ''))
        self.assertIn('No salió nada', exc.reason)
        self.assertEqual((self.clicks(), self.used('message'), StubConversation.instances[-1].tidied), (0, 0, 1))
        self.assertIsNone(self.account.store.message_attempt([mensajes.member_key('/in/ana-ficticia/')], 1))

    async def test_the_probe_only_forces_the_click_when_asked_with_the_one_flag(self):
        await self.call(box())
        self.assertIs(StubConversation.instances[-1].forced, False)
        await self.call(box(force=True))
        self.assertIs(StubConversation.instances[-1].forced, True)
        for odd in (False, 1, 'true', None):
            with self.subTest(force=odd):
                self.assertEqual((await self.refused(box(force=odd))).status, 422)
        self.assertEqual(len(StubConversation.instances), 2)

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
        self.assertIsNone(self.account.store.message_attempt([mensajes.member_key('/in/ana-ficticia/')], 1))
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
               send('Hola @ana, vi tu publicación'), send('@ana hola'), send(expect='last_from_me', count=4),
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

    async def test_a_corrections_file_that_cannot_be_used_refuses_probe_and_send_before_anything_opens(self):
        path = self.world.data / mensajes.OVERRIDES
        for broken in ('{"cabecera": "main"}', '{"top": 7}', '{', '[]'):
            path.write_text(broken)
            for request in (box(), send()):
                with self.subTest(file=broken, operation=request.operation):
                    exc = await self.refused(request)
                    self.assertEqual((exc.status, exc.code), (422, 'message_screen'))
                    self.assertIn(mensajes.OVERRIDES, exc.reason)
        self.assertEqual((StubConversation.instances, self.world.browser.launches), ([], 0))
        self.assertEqual((self.used('probe'), self.used('message'), self.clicks()), (0, 0, 0))
        self.assertFalse(self.account.store.stopped())
        # A file that can be used reaches the steps, probe and send alike, and is read again at each operation.
        path.write_text(json.dumps({'top': 'main article', 'broad_message': '^(mensaje directo)$'}))
        await self.call(box())
        steps = StubConversation.instances[-1]
        self.assertEqual((steps.selectors['top'], steps.overrides), ('main article', ['broad_message', 'top']))
        self.assertEqual(steps.selectors['box'], mensajes.ASSUMED['box'])  # the keys it does not name stay as written
        await self.call(send())
        self.assertEqual(StubConversation.instances[-1].selectors['top'], 'main article')
        path.unlink()
        await self.call(box())
        steps = StubConversation.instances[-1]
        self.assertEqual((steps.selectors, steps.overrides), ({**mensajes.ASSUMED, **mensajes.BROAD}, []))

    async def test_the_send_stays_off_whatever_the_corrections_file_says(self):
        self.account.settings = replace(self.world.settings, messages=False)
        path = self.world.data / mensajes.OVERRIDES
        for content in (json.dumps({'send': 'button.enviar', 'composer': 'div[contenteditable]'}), '{'):
            path.write_text(content)
            exc = await self.refused(send())
            self.assertEqual((exc.status, exc.code), (422, 'message_off'))
        self.assertEqual((self.world.browser.launches, StubConversation.instances, self.used('message')), (0, [], 0))

    async def test_the_operator_sees_which_selectors_the_file_corrects(self):
        path = self.world.data / mensajes.OVERRIDES
        with redirect_stdout(io.StringIO()) as out:
            cli.message_latch(self.world.settings, 'prueba')
        self.assertIn('ninguno (no hay archivo)', out.getvalue())
        path.write_text(json.dumps({'top': 'main article', 'degree': 'span.grado'}))
        with redirect_stdout(io.StringIO()) as out:
            cli.message_latch(self.world.settings, 'prueba')
        self.assertIn('degree, top', out.getvalue())
        path.write_text('{"otra": "x"}')
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.message_latch(self.world.settings, 'prueba'), 0)
        self.assertIn('ARCHIVO INVÁLIDO', out.getvalue())
        self.assertIn('otra', out.getvalue())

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
def lines(text):
    """What mensajes.LOOK compares: line by line, spaces inside a line collapsed, blank lines dropped."""
    return '\n'.join(' '.join(line.split()) for line in (text or '').split('\n') if line.strip())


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
    """A member's profile and her message box as mensajes.LOOK, PICK, OPENED, LOADED, SENT and DIGEST are MEANT to find
    them (the scripts themselves never run here). It is also the fake tab. Defaults: a 1st-degree connection, one
    «Enviar mensaje» control, a bubble whose header links to her, an empty thread that says so, a box that sends."""

    def __init__(self, **changes):
        self.degree, self.top, self.buttons, self.connect = '· 1er', 1, 1, 0
        self.stale, self.closable = 0, True  # bubbles left open by an earlier page, and whether they close
        self.opens = 'box'  # what the click on «Enviar mensaje» brings: box, inmail, premium, page, nothing
        self.thread = []  # ('me' | 'member' | 'unknown', text), oldest first
        self.draft, self.composers, self.lists, self.sends, self.hints = '', 1, 1, 1, 0
        self.headers, self.owner = 1, 'link'  # the bubble's header, and whom it names: link, name, other, unknown
        self.loading, self.fresh = 0, None  # spinners in the bubble; the empty thread's own sign (None: as the thread is)
        self.late = []  # messages that only show once the thread finished loading (they are in it all along)
        self.focuses = True  # a click on the composer puts the cursor in it
        self.sending = 'ok'  # ok; lost (nothing shows after the click); other (another text shows)
        self.while_typing = ''  # what happens meanwhile: reply (she writes), swap (another bubble takes its place),
        #                         blur (the cursor leaves the composer)
        self.lands = None  # the path the profile's address ends on, when not the one asked
        self.box, self.wall, self.focus, self.selected = False, '', False, False
        self.url, self.clicks, self.typed, self.delays, self.gotos, self.waits = 'about:blank', [], [], [], [], []
        # The second look (mensajes.BROAD_LOOK's answer is given, never computed here): what it decides, what its click
        # brings (overlay: a conversation ASSUMED does not know; page: /messaging/…; nothing), whether the control is
        # still there at the click, and whether «back» lands on her profile.
        self.second, self.second_opens, self.second_gone, self.back_works = 'none', 'overlay', False, True
        self.overlay, self.backs = False, 0
        self.invalid = []  # the corrected keys the browser refuses (mensajes.VALID's answer)
        self.fails = ()  # names of in-page scripts that raise
        self.scripts, self.asked = [], None  # every script run, by name; the selectors the last LOOK was given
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

    def ran(self, script):
        name = next(n for n in ('LOOK', 'PICK', 'OPENED', 'LOADED', 'SENT', 'DIGEST', 'VALID', 'OUTLINE', 'BROAD_LOOK',
                                'BROAD_PICK', 'BROAD_OPENED') if script is getattr(mensajes, n))
        self.scripts.append(name)
        if name in self.fails:
            raise RuntimeError('Evaluation failed: <button aria-label="Texto secreto de la página">')
        return name

    def path(self):
        return '/' + self.url.split('linkedin.com/', 1)[-1] if 'linkedin.com/' in self.url else ''

    def opened(self):
        return {'fields': 1 if self.overlay or self.box else 0, 'dialogs': 1 if self.wall else 0,
                'closers': 1 if self.overlay else 0}

    async def evaluate(self, script, arg=None):
        name = self.ran(script)
        if name == 'DIGEST':
            return {'top': [{'d': 0, 'tag': 'section'}] if self.top else [], 'boxes': [], 'headers': [],
                    'editables': [[{'d': 0, 'tag': 'div'}]] if self.overlay else [], 'dialogs': []}
        if name == 'VALID':
            assert set(arg) == {'all', 'css', 'regex'} and not set(arg['css']) & set(mensajes.REGEXES), arg
            return [k for k in self.invalid if k in arg['css'] + arg['regex']]
        if name == 'OUTLINE':
            return {'page': {'path': self.path(), 'h1': 0, 'h2': 3, 'main': 1, 'dialogs': 0, 'iframes': 1,
                             'shadow_hosts': 1, 'open': self.opened()},
                    'headings': [{'tag': 'h2', 'text': 'Ana Ficticia', 'is_name': True}],
                    'controls': [{'tag': 'a', 'label': 'Message Ana Ficticia', 'href': '/messaging/compose/',
                                  'params': ['profileUrn'], 'message_like': True, 'hit': True}],
                    'controls_total': 1, 'degrees': [{'tag': 'span', 'text': '· 1st', 'digit': '1'}], 'degrees_total': 1,
                    'fields': [{'tag': 'div', 'role': 'textbox', 'has_text': False}] if self.overlay else [],
                    'fields_total': 1 if self.overlay else 0, 'messaging': [], 'messaging_total': 0, 'errors': []}
        if name == 'BROAD_LOOK':
            found = [{'tag': 'a', 'label': 'Message Ana Ficticia', 'href': '/messaging/compose/', 'hit': True}]
            return {'decision': self.second if self.path().startswith('/in/') else 'not_profile', 'profile': True,
                    'name_from': 'title', 'names': 1, 'candidates': 2 if self.second == 'ambiguous' else 1,
                    'other_person': 0, 'in_scope': 1, 'levels': 4, 'others': 0, 'marks': 1,
                    'near': [{'tag': 'span', 'text': '· 1st', 'digit': '1'}], 'found': found, 'open': self.opened(),
                    'errors': []}
        assert name == 'LOOK', name
        self.asked = arg
        return self.look(arg)

    async def evaluate_handle(self, script, arg):
        if self.ran(script) == 'BROAD_PICK':
            _, which = arg
            there = self.overlay if which == 'close' else self.second == 'click' and not self.second_gone
            return Handle(Element(self, 'broad_close' if which == 'close' else 'broad') if there else None)
        assert script is mensajes.PICK
        _, which, _ = arg
        boxes = self.stale + (1 if self.box else 0)
        alone = self.box and boxes == 1
        there = {'message': self.top and self.buttons == 1, 'close': boxes and self.closable,
                 'composer': alone and self.composers == 1, 'send': alone and self.sends == 1}[which]
        return Handle(Element(self, which) if there else None)

    async def wait_for_load_state(self, state, timeout=None):
        pass

    async def go_back(self, **options):
        self.backs += 1
        if self.back_works:
            self.url = self.gotos[-1] if self.lands is None else pagina.ORIGIN + self.lands

    async def wait_for_function(self, script, arg=None, timeout=None, polling=None):
        self.ran(script)
        if script is mensajes.BROAD_OPENED:
            done = self.overlay or not self.path().startswith('/in/')
        elif script is mensajes.OPENED:
            done = self.box or self.wall or not self.url.split('linkedin.com')[-1].startswith('/in/')
        elif script is mensajes.LOADED:
            if self.late and not self.loading:  # the thread finishes loading: what it held shows
                self.thread, self.late = self.thread + self.late, []
            state = self.look(arg)
            done = state['boxes'] == 1 and not state['loading'] and (state['messages'] > 0 or state['fresh'] > 0)
        else:
            assert script is mensajes.SENT, script[:40]
            state = self.look(arg)
            done = state['owner'] in ('link', 'name') and state['unknown'] == 0 and state['last_mine'] is True \
                and state['from_me'] == arg['count'] + 1 and state['empty'] is True
        if not done:
            raise TimeoutError('Timeout exceeded.')

    # -- the fake world
    def look(self, arg):
        boxes = self.stale + (1 if self.box else 0)
        alone = self.box and boxes == 1
        composer = alone and self.composers == 1
        text = None if arg.get('text') is None else lines(arg['text'])
        rows = self.thread if alone else []
        mine = [said for who, said in rows if who == 'me']
        fresh = (0 if rows or self.late else 1) if self.fresh is None else self.fresh
        return {'where': '/' + self.url.split('linkedin.com')[-1].split('/')[1], 'top': self.top,
                'badges': 1 if self.degree else 0, 'degree': self.degree, 'buttons': self.buttons, 'connect': self.connect,
                'boxes': boxes, 'headers': self.headers if alone else 0,
                'owner': self.owner if alone and self.headers == 1 else 'unknown',
                'composers': (self.composers if self.box else 0) + self.stale,
                'in_box': self.composers if alone else 0, 'dialogs': 1 if self.wall else 0, 'wall': self.wall,
                'lists': self.lists if alone else 0, 'loading': self.loading if alone else 0,
                'fresh': fresh if alone else 0, 'sends': self.sends if alone else 0,
                'enabled': bool(lines(self.draft)) if alone and self.sends == 1 else None,
                'focused': self.focus if composer else None,
                'empty': lines(self.draft) == '' if composer else None,
                'typed': lines(self.draft) == text if composer and text is not None else None,
                'messages': len(rows), 'from_me': len(mine),
                'from_member': sum(1 for who, _ in rows if who == 'member'),
                'unknown': sum(1 for who, _ in rows if who == 'unknown'),
                'last': rows[-1][0] if rows else None,
                'last_mine': lines(mine[-1]) == text if mine and text is not None else None,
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
        elif which == 'broad':
            if self.second_opens == 'overlay':
                self.overlay = True
            elif self.second_opens == 'page':
                self.url = pagina.ORIGIN + '/messaging/thread/2-abc==/'
        elif which == 'broad_close':
            self.overlay = False
        elif which == 'close':
            if self.stale:
                self.stale -= 1
            else:
                self.box = self.focus = False
        elif which == 'composer':
            self.focus = self.focuses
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
            if self.while_typing == 'reply':
                self.thread.append(('member', 'Texto secreto de ella'))
            elif self.while_typing == 'swap':
                self.owner = 'other'
            elif self.while_typing == 'blur':
                self.focus = False
            self.while_typing = ''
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


def talk(path=f'/in/{ANA}/', why='', clock=None, selectors=None, overrides=(), **changes):
    screen = Screen(**changes)
    more = {'clock': clock} if clock else {}
    if selectors:
        more.update(selectors=selectors, overrides=overrides)
    return mensajes.Conversation(FakePage(screen, why), path, rand=lambda low, high: low, **more), screen


EMPTY = {'exists': False, 'messages': 0, 'from_me': 0, 'from_member': 0, 'unknown': 0, 'last': None, 'events': []}


class ConversationSteps(unittest.IsolatedAsyncioTestCase):
    async def test_the_probe_describes_the_box_and_types_and_sends_nothing(self):
        history = [('me', 'Texto secreto mío'), ('member', 'Texto secreto de ella')]
        steps, screen = talk(thread=list(history))
        seen = await steps.probe(sending=False)
        self.assertEqual(screen.gotos, ['https://www.linkedin.com/in/ana-ficticia/'])
        self.assertEqual((screen.clicks, screen.typed, screen.thread), (['message', 'close'], [], history))
        self.assertEqual({k: seen[k] for k in ('degree', 'button', 'clicked', 'opened', 'owner', 'wall', 'refusal', 'reason',
                                               'sending', 'closed', 'where')},
                         {'degree': 1, 'button': 1, 'clicked': True, 'opened': True, 'owner': 'link', 'wall': '',
                          'refusal': '', 'reason': '', 'sending': False, 'closed': True, 'where': '/in'})
        self.assertEqual(seen['thread'], {'exists': True, 'messages': 2, 'from_me': 1, 'from_member': 1, 'unknown': 0,
                                          'last': 'member',
                                          'events': [{'from': 'me', 'at': '2026-12-18T10:00:00Z'},
                                                     {'from': 'member', 'at': '2026-12-18T10:00:00Z'}]})
        self.assertEqual((seen['composer'], seen['send']), ({'count': 1, 'empty': True}, {'count': 1, 'enabled': False}))
        self.assertEqual(seen['counts'], {'top': 1, 'badges': 1, 'connect': 0, 'boxes': 1, 'headers': 1, 'composers': 1,
                                          'dialogs': 0, 'lists': 1, 'loading': 0, 'fresh': 0, 'hints': 0})
        self.assertEqual(set(seen['digest']), {'top', 'boxes', 'headers', 'editables', 'dialogs'})
        self.assertNotIn('secreto', json.dumps(seen, ensure_ascii=False))  # directions and times, never what was said

    async def test_the_probe_only_clicks_on_a_first_degree_connection_unless_it_is_forced(self):
        # Anywhere else «Enviar mensaje» may open an InMail composer (a Premium account): the probe says what it read
        # and leaves the control alone.
        for changes, refusal in (({'degree': '· 2º'}, 'message_degree'), ({'degree': '3er+'}, 'message_degree'),
                                 ({'degree': ''}, 'message_screen'), ({'top': 0, 'degree': ''}, 'message_screen')):
            with self.subTest(changes=changes):
                steps, screen = talk(**changes)
                seen = await steps.probe(sending=True)
                self.assertEqual((seen['refusal'], seen['clicked'], seen['opened'], screen.clicks, screen.typed),
                                 (refusal, False, False, [], []))
                self.assertEqual((seen['button'], seen['sending']), (1, True))
        # Forced (the badge's selector may be the wrong one): the box is opened and described, and the first failure
        # is still the answer.
        steps, screen = talk(degree='')
        seen = await steps.probe(sending=True, force=True)
        self.assertEqual((seen['degree'], seen['refusal'], seen['clicked'], seen['opened'], seen['composer']['count']),
                         (None, 'message_screen', True, True, 1))
        self.assertIn('grado', seen['reason'])
        self.assertEqual(screen.clicks, ['message', 'close'])
        steps, screen = talk(degree='· 2º', opens='inmail')
        seen = await steps.probe(sending=False, force=True)
        self.assertEqual((seen['refusal'], seen['wall'], screen.clicks, screen.typed), ('message_degree', 'inmail', ['message'], []))

    async def test_the_probe_goes_on_past_what_it_does_not_recognize_and_says_so(self):
        for changes, refusal, wall, clicks in (({'buttons': 0, 'connect': 1}, 'message_wall', 'connect', []),
                                               ({'buttons': 2}, 'message_screen', '', []),
                                               ({'opens': 'inmail'}, 'message_wall', 'inmail', ['message']),
                                               ({'opens': 'nothing'}, 'message_screen', '', ['message']),
                                               ({'composers': 2}, 'message_screen', '', ['message', 'close']),
                                               ({'owner': 'other'}, 'message_screen', '', ['message', 'close']),
                                               ({'headers': 0}, 'message_screen', '', ['message', 'close']),
                                               ({'loading': 1}, 'message_screen', '', ['message', 'close']),
                                               ({'thread': [('unknown', 'x')]}, 'message_screen', '', ['message', 'close'])):
            with self.subTest(changes=changes):
                steps, screen = talk(**changes)
                seen = await steps.probe(sending=False)
                self.assertEqual((seen['refusal'], seen['wall'], screen.clicks, screen.typed), (refusal, wall, clicks, []))

    async def test_a_message_is_typed_sent_once_and_seen_in_the_thread(self):
        steps, screen = talk()
        button = await steps.ready(TEXT, 'empty', 0)
        self.assertEqual((screen.draft, screen.thread, screen.clicks), (TEXT, [], ['message', 'composer']))
        self.assertTrue(all(20 * 0.8 <= d <= 110 * 1.2 for d in screen.delays), screen.delays)
        sent = await steps.send(button, TEXT, 0)
        self.assertEqual(screen.thread, [('me', TEXT)])
        self.assertEqual(screen.clicks, ['message', 'composer', 'send', 'close'])
        self.assertEqual(sent, {'sent': True, 'ordinal': 1, 'closed': True,
                                'thread': {'exists': True, 'messages': 1, 'from_me': 1, 'from_member': 0, 'unknown': 0,
                                           'last': 'me', 'events': [{'from': 'me', 'at': '2026-12-18T10:00:00Z'}]}})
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
        self.assertEqual(screen.typed, ['Hola ', 'Ana.', 'Shift+Enter', 'Vi ', 'tu ', 'publicación.'])
        self.assertEqual(screen.thread, [])
        await steps.send(button, text, 0)
        self.assertEqual(screen.thread, [('me', text)])

    async def test_a_text_whose_line_breaks_did_not_stay_is_not_the_text_asked(self):
        # Before the click: the box took the break as a space.
        steps, screen = talk()
        real = screen.key
        screen.key = lambda text, pressed=False: real(' ', False) if text == 'Shift+Enter' else real(text, pressed)
        with self.assertRaises(mensajes.Changed) as caught:
            await steps.ready('Hola Ana.\nVi tu publicación.', 'empty', 0)
        self.assertIn('no coincide', str(caught.exception))
        self.assertNotIn('send', screen.clicks)
        # After it: the thread shows the same words on one line. That is not the proof.
        steps, screen = talk()
        button = await steps.ready('Hola Ana.\nVi tu publicación.', 'empty', 0)
        screen.sending, screen.draft = 'lost', ''
        screen.thread.append(('me', 'Hola Ana. Vi tu publicación.'))
        with self.assertRaises(TimeoutError):
            await steps.send(button, 'Hola Ana.\nVi tu publicación.', 0)
        # What the editor is known to change still matches: spaces doubled inside a line, a blank line added.
        self.assertEqual(lines('Hola  Ana.\n\nVi tu  publicación. '), lines('Hola Ana.\nVi tu publicación.'))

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

    # --- H1: the bubble is hers --------------------------------------------------------------------------------------------
    async def test_a_bubble_that_does_not_name_her_is_never_typed_into(self):
        # Another person's bubble where hers should be, a header that cannot be read, or none: fail closed.
        for changes in ({'owner': 'other'}, {'owner': 'unknown'}, {'headers': 0}, {'headers': 2}):
            with self.subTest(changes=changes):
                steps, screen = talk(**changes)
                with self.assertRaises(mensajes.Changed) as caught:
                    await steps.ready(TEXT, 'empty', 0)
                self.assertIn('no se reconoce como la de esta persona', str(caught.exception))
                self.assertEqual((screen.typed, screen.draft, 'composer' in screen.clicks), ([], '', False))
        # Her name as the profile's heading writes it also names her.
        steps, screen = talk(owner='name')
        await steps.send(await steps.ready(TEXT, 'empty', 0), TEXT, 0)
        self.assertEqual(screen.thread, [('me', TEXT)])

    async def test_a_bubble_of_someone_else_that_takes_its_place_while_typing_gets_no_click_on_send(self):
        steps, screen = talk(while_typing='swap')
        with self.assertRaises(mensajes.Changed) as caught:
            await steps.ready(TEXT, 'empty', 0)
        self.assertIn('no se reconoce como la de esta persona', str(caught.exception))
        self.assertNotIn('send', screen.clicks)
        # What was typed is not taken back from a box that is not hers: nothing more is typed anywhere.
        typed = list(screen.typed)
        await steps.tidy()
        self.assertEqual((screen.typed, screen.thread), (typed, []))
        # And when it takes her place right after the click, the proof is not believed.
        steps, screen = talk()
        button = await steps.ready(TEXT, 'empty', 0)
        screen.owner = 'other'
        with self.assertRaises(TimeoutError):
            await steps.send(button, TEXT, 0)

    # --- H2: the thread is loaded, and it is as the caller said, both times ------------------------------------------------
    async def test_a_thread_that_did_not_say_it_finished_loading_is_not_believed_empty(self):
        # A thread still loading looks exactly like an empty one.
        for changes in ({'loading': 1, 'late': [('member', 'Hola')]}, {'loading': 1}, {'fresh': 0}):
            with self.subTest(changes=changes):
                steps, screen = talk(**changes)
                with self.assertRaises(mensajes.Changed) as caught:
                    await steps.ready(TEXT, 'empty', 0)
                self.assertIn('terminado de cargar', str(caught.exception))
                self.assertEqual((screen.typed, screen.draft), ([], ''))
        # Once it loads, what it held decides.
        steps, screen = talk(late=[('member', 'Hola')])
        with self.assertRaises(mensajes.Refusal) as caught:
            await steps.ready(TEXT, 'empty', 0)
        self.assertEqual((caught.exception.code, screen.typed), ('message_thread', []))
        steps, screen = talk(late=[('me', 'Hola Ana')])
        await steps.ready('Y una pregunta', 'last_from_me', 1)
        # Two looks that differ: it was still changing.
        steps, screen = talk()
        real, looks = screen.look, []

        def moving(arg):
            looks.append(1)
            return {**real(arg), 'hints': len(looks) % 2}
        screen.look = moving
        with self.assertRaises(mensajes.Changed) as caught:
            await steps.ready(TEXT, 'empty', 0)
        self.assertIn('seguía cambiando', str(caught.exception))
        self.assertEqual(screen.typed, [])

    async def test_after_typing_the_thread_is_checked_again_as_the_caller_expected_it(self):
        # Content that is not a recognised message shows up meanwhile: an 'empty' thread is no longer empty.
        for late in ({'hints': 2}, {'fresh': 0}):
            with self.subTest(late=late):
                steps, screen = talk()
                real, state = screen.key, {'done': False}

                def key(text, pressed=False, real=real, screen=screen, late=late, state=state):
                    real(text, pressed)
                    if not state['done']:
                        screen.__dict__.update(late)
                        state['done'] = True
                screen.key = key
                with self.assertRaises(mensajes.Changed):
                    await steps.ready(TEXT, 'empty', 0)
                self.assertNotIn('send', screen.clicks)

    # --- H3: both directions are said positively ---------------------------------------------------------------------------
    async def test_a_message_that_is_neither_the_accounts_nor_hers_refuses(self):
        # Before: anything not marked as hers counted as the account's, so her message with a missing mark passed for ours.
        for thread, expect, count in (([('unknown', 'x')], 'last_from_me', 1), ([('me', 'a'), ('unknown', 'x')], 'last_from_me', 1),
                                      ([('unknown', 'x')], 'empty', 0), ([('me', 'a'), ('unknown', 'x')], 'last_from_me', 2)):
            with self.subTest(thread=thread, expect=expect):
                steps, screen = talk(thread=list(thread))
                with self.assertRaises(mensajes.Changed) as caught:
                    await steps.ready(TEXT, expect, count)
                self.assertIn('dirección no se reconoce', str(caught.exception))
                self.assertEqual((screen.typed, 'composer' in screen.clicks), ([], False))
        # After the click, one such message in the thread and the proof is not believed either.
        steps, screen = talk()
        button = await steps.ready(TEXT, 'empty', 0)
        screen.thread.append(('unknown', 'x'))
        with self.assertRaises(TimeoutError):
            await steps.send(button, TEXT, 0)

    # --- M4: the cursor, and the time ----------------------------------------------------------------------------------------
    async def test_the_cursor_must_be_in_her_composer_before_and_after_typing(self):
        steps, screen = talk(focuses=False)
        with self.assertRaises(mensajes.Changed) as caught:
            await steps.ready(TEXT, 'empty', 0)
        self.assertIn('cursor', str(caught.exception))
        self.assertEqual(screen.typed, [])
        steps, screen = talk(while_typing='blur')
        with self.assertRaises(mensajes.Changed) as caught:
            await steps.ready(TEXT, 'empty', 0)
        self.assertIn('cursor', str(caught.exception))
        self.assertNotIn('send', screen.clicks)

    async def test_a_text_that_could_not_be_typed_in_the_time_left_is_not_started(self):
        now = [1000.0]
        steps, screen = talk(clock=lambda: now[0])
        real = screen.goto

        async def slow(url, **options):
            now[0] += mensajes.BUDGET - 30  # the profile took most of the time
            await real(url, **options)
        screen.goto = slow
        with self.assertRaises(mensajes.Late):
            await steps.ready('x' * 600, 'empty', 0)
        self.assertEqual((screen.typed, screen.draft, 'composer' in screen.clicks), ([], '', False))
        self.assertTrue(await steps.tidy())
        self.assertFalse(screen.box)
        # The worst case is what counts: every key at its slowest plus the driver's own time, the proof's wait, a margin.
        for length in (1, 50, 300, 600):
            slowest = length * (mensajes.key_ms(length) * mensajes.JITTER[1] + mensajes.KEY_OVERHEAD_MS) / 1000
            self.assertAlmostEqual(mensajes.typing_seconds(length), slowest)
            self.assertLess(slowest + mensajes.SLOW / 1000 + 5, mensajes.BUDGET - 20, length)
            self.assertTrue(mensajes.KEY_MS[0] <= mensajes.key_ms(length) <= mensajes.KEY_MS[1])

    async def test_tidy_only_takes_back_a_draft_in_her_own_box_with_the_cursor_in_it(self):
        steps, screen = talk(while_typing='reply')
        with self.assertRaises(mensajes.Refusal):
            await steps.ready(TEXT, 'empty', 0)
        screen.focus = False  # the cursor went elsewhere: tidy clicks the composer first, and checks
        self.assertTrue(await steps.tidy())
        self.assertEqual((screen.draft, screen.box), ('', False))
        for changes in ({'owner': 'other'}, {'composers': 2}, {'stale': 1}, {'focuses': False}):
            with self.subTest(changes=changes):
                steps, screen = talk(while_typing='reply')
                with self.assertRaises(mensajes.Refusal):
                    await steps.ready(TEXT, 'empty', 0)
                screen.focus = False
                screen.__dict__.update(changes)
                keys = len(screen.typed)
                await steps.tidy()
                self.assertEqual(screen.typed[keys:], [])  # no Control+A, no Backspace: they would act on something else
                self.assertEqual(screen.draft, TEXT)

    async def test_bubbles_left_open_are_closed_first_and_a_profile_id_may_land_on_her_public_address(self):
        steps, screen = talk(path='/in/ACoAAB1234567890abcdef/', stale=2, lands='/in/ana-ficticia/')
        button = await steps.ready(TEXT, 'empty', 0)
        self.assertEqual(screen.clicks, ['close', 'close', 'message', 'composer'])
        await steps.send(button, TEXT, 0)
        self.assertEqual((screen.thread, screen.stale, screen.box), ([('me', TEXT)], 0, False))

    # --- H4: who she is to the store ---------------------------------------------------------------------------------------
    async def test_she_is_known_by_the_identifier_asked_and_by_the_address_her_profile_landed_on(self):
        steps, screen = talk(path='/in/ACoAAB1234567890abcdef/', lands='/in/Ana-Ficticia/')
        seen = []
        await steps.ready(TEXT, 'empty', 0, seen.append)
        self.assertEqual(seen, [sorted({mensajes.member_key('/in/ACoAAB1234567890abcdef/'),
                                        mensajes.member_key('/in/ana-ficticia/')})])
        steps, screen = talk()
        await steps.ready(TEXT, 'empty', 0, seen.append)
        self.assertEqual(seen[-1], [mensajes.member_key('/in/ana-ficticia/')])

        # The caller's own refusal there ends the visit before the composer is touched.
        def refuse(keys):
            raise Refused(422, 'ya', code='message_repeated')
        steps, screen = talk()
        with self.assertRaises(Refused):
            await steps.ready(TEXT, 'empty', 0, refuse)
        self.assertEqual((screen.typed, 'composer' in screen.clicks), ([], False))

    async def test_if_she_writes_while_the_text_is_typed_nothing_is_sent_and_the_draft_is_taken_back(self):
        steps, screen = talk(while_typing='reply')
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
                # What is left to do then: close her bubble, and never touch the composer (M1).
                keys = len(screen.typed)
                self.assertTrue(await steps.close())
                self.assertEqual((screen.box, screen.typed[keys:], screen.clicks.count('composer')), (False, [], 1))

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

    # --- 2026-12-28: the first probe on the real account found no top card, and so said nothing about the page -------------
    async def test_a_profile_whose_top_card_is_not_recognized_still_gets_its_outline(self):
        steps, screen = talk(top=0, degree='', buttons=0)
        seen = await steps.probe(sending=False)
        self.assertEqual((seen['refusal'], seen['counts']['top'], seen['digest']['top']), ('message_screen', 0, []))
        self.assertIn('cabecera del perfil', seen['reason'])
        # The outline hangs from no ASSUMED selector: it is there, whole, as the page gave it.
        self.assertEqual(seen['outline']['page']['path'], '/in/ana-ficticia/')
        self.assertEqual([c['message_like'] for c in seen['outline']['controls']], [True])
        self.assertEqual((seen['read'], seen['overrides']), (True, []))
        # The second look ran, decided «none» and clicked nothing.
        self.assertEqual((seen['broad']['decision'], seen['broad']['clicked'], seen['clicked']), ('none', None, False))
        self.assertNotIn('outline', seen['broad'])
        self.assertEqual((screen.clicks, screen.typed, screen.gotos), ([], [], ['https://www.linkedin.com/in/ana-ficticia/']))

    async def test_a_description_that_fails_never_takes_the_rest_of_the_answer_with_it(self):
        for fails, missing in ((('DIGEST',), 'digest'), (('OUTLINE',), 'outline'), (('BROAD_LOOK',), 'broad'),
                               (('LOOK',), 'read')):
            with self.subTest(fails=fails):
                steps, screen = talk(top=0, degree='', fails=fails)
                seen = await steps.probe(sending=False)
                self.assertEqual(seen['refusal'], 'message_screen')
                self.assertEqual(seen['outline'] is None, missing == 'outline')
                self.assertEqual(seen['digest']['top'], [])
                self.assertEqual(seen['read'], missing != 'read')
                if missing == 'broad':
                    self.assertEqual((seen['broad']['decision'], seen['broad']['failed']), ('', 'look: RuntimeError'))
                # A driver's error may quote the page: only its kind is kept.
                self.assertNotIn('secreto', json.dumps(seen, ensure_ascii=False))
                self.assertEqual((screen.clicks, screen.typed), ([], []))

    async def test_the_second_look_clicks_only_the_one_control_of_a_first_degree_connection_and_types_nothing(self):
        steps, screen = talk(top=0, degree='', second='click')
        seen = await steps.probe(sending=False)
        second = seen['broad']
        self.assertEqual((screen.clicks, screen.typed), (['broad', 'broad_close'], []))
        self.assertEqual((second['decision'], second['moved'], second['opened'], second['closed'], second['failed']),
                         ('click', '', True, True, ''))
        self.assertEqual(second['clicked'], {'tag': 'a', 'label': 'Message Ana Ficticia', 'href': '/messaging/compose/',
                                             'hit': True})  # exactly what was clicked
        # Described again with the conversation open, by the outline and by what surrounds a text box.
        self.assertEqual((second['outline']['fields_total'], len(second['digest']['editables'])), (1, 1))
        self.assertEqual(seen['outline']['fields_total'], 0)  # the first outline is the profile before the click
        # The summary stays ASSUMED's: its control was not found and not clicked, and the refusal is still the answer.
        self.assertEqual((seen['refusal'], seen['clicked'], seen['opened'], seen['closed']), ('message_screen', False, False, True))
        # Anything but an unambiguous «click» clicks nothing: none, two, another person's, not 1st degree, no mark.
        for decision in ('none', 'ambiguous', 'ambiguous_name', 'none_near_name', 'no_name', 'other_profiles_in_scope',
                         'no_degree', 'degree_unclear', 'not_first', 'not_profile', ''):
            with self.subTest(decision=decision):
                steps, screen = talk(top=0, degree='', second=decision)
                seen = await steps.probe(sending=False)
                self.assertEqual((seen['broad']['decision'], seen['broad']['clicked']), (decision, None))
                self.assertEqual((screen.clicks, screen.typed, 'BROAD_PICK' in screen.scripts), ([], [], False))
                self.assertNotIn('outline', seen['broad'])

    async def test_the_second_look_is_not_run_when_assumed_read_the_screen_or_the_page_is_not_her_profile(self):
        for changes in ({}, {'degree': '· 2º'}, {'degree': '· 2º', 'top': 1, 'second': 'click'},
                        {'buttons': 0, 'connect': 1, 'second': 'click'}, {'opens': 'nothing', 'second': 'click'},
                        {'opens': 'inmail', 'second': 'click'}, {'lands': '/feed/', 'second': 'click'},
                        {'lands': '/in/otra-persona/', 'second': 'click'}):
            with self.subTest(changes=changes):
                steps, screen = talk(**changes)
                seen = await steps.probe(sending=False)
                self.assertIsNone(seen['broad'])
                self.assertNotIn('BROAD_LOOK', screen.scripts)
                self.assertNotIn('broad', screen.clicks)
                self.assertIsNotNone(seen['outline'])
        # ...and when it is: the top card ASSUMED does not know, an unread degree, or not exactly one control of ASSUMED's.
        for changes in ({'top': 0, 'degree': ''}, {'degree': ''}, {'buttons': 2}, {'buttons': 0}):
            with self.subTest(changes=changes):
                steps, screen = talk(second='click', **changes)
                seen = await steps.probe(sending=False)
                self.assertEqual((seen['broad']['decision'], screen.clicks), ('click', ['broad', 'broad_close']))

    async def test_a_click_that_leads_to_a_whole_page_is_described_and_then_her_profile_is_left_as_it_was(self):
        steps, screen = talk(top=0, degree='', second='click', second_opens='page')
        seen = await steps.probe(sending=False)
        second = seen['broad']
        self.assertEqual((second['moved'], second['opened'], second['returned'], second['closed']),
                         ('/messaging/thread/2-abc==/', True, True, None))
        self.assertEqual(second['outline']['page']['path'], '/messaging/thread/2-abc==/')  # described, not refused
        self.assertEqual((screen.clicks, screen.typed, screen.backs), (['broad'], [], 1))
        self.assertEqual((screen.url, len(screen.gotos)), ('https://www.linkedin.com/in/ana-ficticia/', 1))
        self.assertTrue(seen['closed'])
        # «Back» that does not land on her profile: her address is loaded again; and when that fails too, it says so.
        steps, screen = talk(top=0, degree='', second='click', second_opens='page', back_works=False)
        seen = await steps.probe(sending=False)
        self.assertEqual((seen['broad']['returned'], len(screen.gotos), screen.typed), (True, 2, []))
        ticks = iter([0, 10, 80, 80])  # started, before the click, and then too late to load her profile again
        steps, screen = talk(top=0, degree='', second='click', second_opens='page', back_works=False,
                             clock=lambda: next(ticks, 80))
        seen = await steps.probe(sending=False)
        self.assertEqual((seen['broad']['returned'], seen['closed'], len(screen.gotos)), (False, False, 1))
        # LinkedIn pushing back on the page it led to stops the account: it is not something to describe.
        steps, screen = talk(top=0, degree='', second='click', second_opens='page')
        screen.click = lambda which, real=screen.click: (real(which), setattr(steps.page, 'why', 'la página está en /checkpoint'))
        with self.assertRaises(pagina.Stop):
            await steps.probe(sending=False)

    async def test_the_second_look_gives_up_without_clicking_when_time_is_short_or_the_page_changed(self):
        ticks = iter([0, 50])
        steps, screen = talk(top=0, degree='', second='click', clock=lambda: next(ticks, 50))
        seen = await steps.probe(sending=False)
        self.assertEqual((seen['broad']['decision'], seen['broad']['clicked'], screen.clicks), ('late', None, []))
        steps, screen = talk(top=0, degree='', second='click', second_gone=True)
        seen = await steps.probe(sending=False)
        self.assertEqual((seen['broad']['decision'], seen['broad']['clicked'], screen.clicks), ('changed', None, []))
        # Nothing answered the click: said, and nothing else is touched.
        steps, screen = talk(top=0, degree='', second='click', second_opens='nothing')
        seen = await steps.probe(sending=False)
        self.assertEqual((seen['broad']['opened'], seen['broad']['closed'], screen.clicks, screen.typed), (False, True, ['broad'], []))

    async def test_a_send_never_takes_the_second_look_or_the_outline(self):
        for changes in ({'top': 0, 'degree': ''}, {'degree': ''}, {'buttons': 2}, {'buttons': 0}):
            with self.subTest(changes=changes):
                steps, screen = talk(second='click', **changes)
                with self.assertRaises(mensajes.Changed):
                    await steps.ready(TEXT, 'empty', 0)
                self.assertEqual((screen.clicks, screen.typed), ([], []))
                self.assertFalse({'OUTLINE', 'BROAD_LOOK', 'BROAD_PICK', 'BROAD_OPENED'} & set(screen.scripts))
        for step in (mensajes.Conversation.open, mensajes.Conversation.ready, mensajes.Conversation.send,
                     mensajes.Conversation.settle, mensajes.Conversation.tidy, mensajes.Conversation.close):
            source = inspect.getsource(step)
            for word in ('broad(', 'BROAD_', 'OUTLINE', 'shut('):
                self.assertNotIn(word, source, step.__name__)
        # The send itself is as it was: the happy path leaves once, with no script of the probe's.
        steps, screen = talk()
        button = await steps.ready(TEXT, 'empty', 0)
        self.assertTrue((await steps.send(button, TEXT, 0))['sent'])
        self.assertEqual(screen.clicks, ['message', 'composer', 'send', 'close'])
        self.assertEqual(set(screen.scripts), {'LOOK', 'PICK', 'OPENED', 'LOADED', 'SENT'})

    async def test_corrected_selectors_are_what_the_steps_look_for_and_the_browser_has_the_last_word(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, mensajes.OVERRIDES).write_text(json.dumps({'top': 'main [data-view-name="tarjeta"]',
                                                               'message': '^mensaje directo$'}))
            chosen, keys = mensajes.selectors(tmp)
        steps, screen = talk(selectors=chosen, overrides=keys)
        seen = await steps.probe(sending=False)
        self.assertEqual((seen['overrides'], seen['refusal']), (['message', 'top'], ''))
        self.assertEqual((screen.asked['top'], screen.asked['message'], screen.asked['box']),
                         ('main [data-view-name="tarjeta"]', '^mensaje directo$', mensajes.ASSUMED['box']))
        self.assertEqual(screen.scripts[0], 'VALID')
        # Without a file nothing is checked and nothing changes.
        steps, screen = talk()
        self.assertEqual(((await steps.probe(sending=False))['overrides'], 'VALID' in screen.scripts), ([], False))
        self.assertEqual({k: screen.asked[k] for k in mensajes.ASSUMED}, mensajes.ASSUMED)
        # A corrected key the browser refuses: nothing is looked for or clicked with it, by the probe or by a send.
        steps, screen = talk(selectors=chosen, overrides=keys, invalid=['top'], second='click')
        seen = await steps.probe(sending=False)
        self.assertEqual((seen['refusal'], screen.clicks, screen.typed, seen['broad']), ('message_screen', [], [], None))
        self.assertIn('top', seen['reason'])
        self.assertIn(mensajes.OVERRIDES, seen['reason'])
        self.assertIsNotNone(seen['outline'])
        steps, screen = talk(selectors=chosen, overrides=keys, invalid=['message'])
        with self.assertRaises(mensajes.Changed):
            await steps.ready(TEXT, 'empty', 0)
        self.assertEqual((screen.clicks, screen.typed, screen.scripts), ([], [], ['VALID']))

    def test_the_corrections_file_is_taken_whole_or_not_at_all(self):
        base = {**mensajes.ASSUMED, **mensajes.BROAD}
        self.assertEqual(mensajes.selectors(None), (base, []))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, mensajes.OVERRIDES)
            self.assertEqual(mensajes.selectors(tmp), (base, []))  # no file: as written in the code
            path.write_text('{}')
            self.assertEqual(mensajes.selectors(Path(tmp)), (base, []))
            path.write_text(json.dumps({'top': 'main > div', 'broad_degree': '^· ([123])$', 'close': '^cerrar$'}))
            chosen, keys = mensajes.selectors(tmp)
            self.assertEqual(keys, ['broad_degree', 'close', 'top'])
            self.assertEqual(chosen, {**base, 'top': 'main > div', 'broad_degree': '^· ([123])$', 'close': '^cerrar$'})
            self.assertEqual(base, {**mensajes.ASSUMED, **mensajes.BROAD})  # the code's own are never changed
            bad = ('{', '', 'null', '[]', '"top"', '{"cabecera": "main"}', '{"top": 7}', '{"top": null}',
                   '{"top": ["main"]}', '{"top": ""}', '{"top": " main"}', '{"top": "   "}',
                   json.dumps({'top': 'a' * (mensajes.OVERRIDE_CHARS + 1)}), json.dumps({'top': 'main\nsection'}),
                   json.dumps({'message': '^(mensaje'}), json.dumps({'top': 'main', 'script': 'alert(1)'}),
                   json.dumps({'top': 'main', 'text': 'hola'}), json.dumps({'top': 'x' * 200, 'box': ' ' * 20000}))
            for content in bad:
                with self.subTest(content=content[:40]):
                    path.write_text(content)
                    with self.assertRaises(mensajes.BadOverrides) as caught:
                        mensajes.selectors(tmp)
                    self.assertIn(mensajes.OVERRIDES, str(caught.exception))
            path.write_bytes(b'\xff\xfe{}')
            with self.assertRaises(mensajes.BadOverrides):
                mensajes.selectors(tmp)
            path.unlink()
            path.mkdir()  # not a file at all
            with self.assertRaises(mensajes.BadOverrides):
                mensajes.selectors(tmp)
        # Every key is one or the other: a CSS selector the browser checks, or a wording Python can compile.
        self.assertTrue(set(mensajes.REGEXES) <= set(base))
        for key in mensajes.REGEXES:
            mensajes.re.compile(base[key])
        self.assertEqual([bool(mensajes.re.match(base['broad_degree'], t, mensajes.re.I)) for t in
                          ('· 1st', '1er', '2º', '· 3', '1st degree connection', '3', '12', 'Premium', '1 comment')],
                         [True, True, True, True, True, False, False, False, False])
        self.assertEqual([bool(mensajes.re.match(base['broad_message'], t, mensajes.re.I)) for t in
                          ('Message', 'Enviar mensaje', 'Mensaje', 'Messaging', 'Message Bea', 'Send a message')],
                         [True, True, True, False, False, False])

    def test_the_outline_script_keeps_what_a_conversation_says_out_of_the_answer(self):
        # CI cannot run the script: these are the lines of it that hold the rule, so a change to them is a choice.
        lib = mensajes.LIB
        self.assertIn("const talk = e => PAGE_TALK || above(e) || !!fixed(e) || !!inside(e);", lib)
        self.assertIn("if (field || !t) put('label', cut(e.getAttribute('aria-label'), 80));", lib)
        self.assertIn("else if (e.tagName === 'BUTTON' && !item && text && text.length <= 40) o.text = text;", lib)
        self.assertIn("else o.has_text = norm(e.tagName === 'TEXTAREA' ? e.value : e.textContent).length > 0;", mensajes.OUTLINE)
        for script in (mensajes.OUTLINE, mensajes.BROAD_LOOK, mensajes.BROAD_PICK, mensajes.BROAD_OPENED):
            self.assertIn(lib, script)  # one code finds what is described, decided on and clicked
            for word in ('.type(', '.fill(', 'dispatchEvent', '.value =', 'innerHTML', 'outerHTML', '.click(', 'fetch('):
                self.assertNotIn(word, script)
        # The second look only says «click» at the end of every check, and names the person by the page's own title.
        self.assertEqual(lib.count("report.decision = 'click';"), 1)
        for check in ("if (mine.length !== 1) return done('ambiguous');", "if (report.others) return done('other_profiles_in_scope');",
                      "if (!near.length) return done('no_degree');", "if (near.some(m => m.digit !== '1')) return done('not_first');"):
            self.assertLess(lib.index(check), lib.index("report.decision = 'click';"))

    def test_what_is_kept_of_a_member_and_of_a_text_and_how_her_degree_is_read(self):
        self.assertEqual(mensajes.member_key('/in/Ana-Ficticia/'), mensajes.member_key('/in/ana-ficticia/'))
        self.assertEqual(mensajes.member_key('/in/jos%C3%A9-p/'), mensajes.member_key('/in/josé-p/'))
        self.assertNotEqual(mensajes.member_key('/in/ana-ficticia/'), mensajes.member_key('/in/bea-ficticia/'))
        self.assertRegex(mensajes.member_key('/in/ana-ficticia/'), r'^[0-9a-f]{32}$')
        self.assertEqual(mensajes.text_key('Hola  Ana.\nVi tu post'), mensajes.text_key('hola ana. vi tu post'))
        self.assertNotEqual(mensajes.text_key('Hola Ana'), mensajes.text_key('Hola Bea'))
        self.assertRegex(mensajes.text_key(TEXT), r'^[0-9a-f]{32}$')
        self.assertEqual([mensajes.degree(t) for t in ('· 1er', '1st', ' 2º', '3er+', '', 'Premium', None)],
                         [1, 1, 2, 3, None, None, None])

    def test_the_assumed_selectors_name_both_directions_the_header_and_the_signs_of_a_loaded_thread(self):
        for key in ('header', 'mine', 'theirs', 'fresh', 'loading'):
            self.assertTrue(mensajes.ASSUMED[key], key)
        self.assertNotEqual(mensajes.ASSUMED['mine'], mensajes.ASSUMED['theirs'])
        # The digest never reads an accessible name inside the conversation except of a button, an input or a text box.
        self.assertIn("if (field || (!talk && !item)) put('label'", mensajes.DIGEST)
        self.assertEqual(EMPTY, mensajes.thread({**EMPTY, 'hints': 0}))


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
    def run_probe(self, result, tmp, **options):
        lines, transport = [], Answering(result)
        code = sondeo.run('', TOKEN, 'prueba', ANA, Path(tmp), out=lines.append, transport=transport, **options)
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
            # The whole answer goes to the file only: the terminal (and whatever logs it) gets the summary and the path.
            self.assertNotIn('"digest"', '\n'.join(lines))
            self.assertIn(str(files[0]), lines[-1])
            code, lines, transport = self.run_probe(seen, tmp, full=True, force=True)
            self.assertIn('"digest"', '\n'.join(lines))
            self.assertEqual(transport.requests, [box(force=True)])
            permitidas.check(box(force=True))
            code, lines, _ = self.run_probe({**seen, 'refusal': 'message_screen', 'reason': 'No se reconoce el grado.'}, tmp)
            self.assertEqual(code, sondeo.BROKEN)
            self.assertIn('No se reconoce el grado.', lines[-1])

    def test_the_summary_says_what_the_outline_and_the_second_look_found_and_the_file_keeps_them(self):
        control = {'tag': 'a', 'label': 'Message Ana Ficticia', 'href': '/messaging/compose/', 'message_like': True}
        seen = {'degree': None, 'button': 0, 'clicked': False, 'opened': False, 'wall': '', 'refusal': 'message_screen',
                'reason': 'No se reconoce la cabecera del perfil.', 'sending': False, 'closed': True, 'thread': {},
                'composer': {}, 'send': {}, 'digest': {'top': []}, 'overrides': ['degree', 'top'],
                'outline': {'page': {'path': '/in/ana-ficticia/', 'h1': 0, 'h2': 3, 'main': 1, 'dialogs': 0, 'iframes': 1,
                                     'shadow_hosts': 1}, 'controls': [control], 'controls_total': 40,
                            'degrees': [{'digit': '1'}], 'fields_total': 0, 'errors': []},
                'broad': {'decision': 'click', 'candidates': 1, 'in_scope': 1, 'clicked': control,
                          'moved': '/messaging/thread/2-abc==/', 'opened': True, 'returned': True, 'closed': None,
                          'tabs': [], 'failed': '', 'outline': {'page': {'path': '/messaging/thread/2-abc==/'}}}}
        with tempfile.TemporaryDirectory() as tmp:
            code, lines, _ = self.run_probe(seen, tmp)
            text = '\n'.join(lines)
            self.assertEqual(code, sondeo.BROKEN)
            self.assertIn('selectores corregidos por el archivo del volumen: degree, top', text)
            self.assertIn('0 h1, 3 h2', text)
            self.assertIn('1 controles descritos de 40 (1 con nombre de «mensaje»)', text)
            self.assertIn('marcas de grado: 1;', text)
            self.assertIn('[click]', text)
            self.assertIn('llevó a otra página (/messaging/thread), de vuelta en el perfil: sí; no se escribió nada', text)
            # The terminal gets counts and our own words: her name and the thread's id stay in the file.
            for private in ('Ana Ficticia', '2-abc', '"outline"'):
                self.assertNotIn(private, text)
            saved = json.loads(next((Path(tmp) / 'sondeos').glob('*.json')).read_text())
            self.assertEqual((saved['outline'], saved['broad']), (seen['outline'], seen['broad']))
            # Not run, or an answer of the service before this change: said in one line, nothing breaks.
            code, lines, _ = self.run_probe({**seen, 'broad': None, 'outline': None, 'overrides': []}, tmp)
            self.assertIn('esquema de la página: NO se pudo obtener', '\n'.join(lines))
            self.assertNotIn('segunda mirada', '\n'.join(lines))
            code, lines, _ = self.run_probe({**seen, 'broad': {'decision': 'not_first', 'candidates': 1, 'in_scope': 1,
                                                               'clicked': None}}, tmp)
            self.assertIn('no se lee como de primer grado [not_first]', '\n'.join(lines))
            self.assertIn('pulsado: no', '\n'.join(lines))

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

"""El envío automático del primer contacto suave (envio_comprador.py, BUYER_SOFT_AUTO_SEND_ENABLED; Gustavo, 18 y
28/12/2026: «lo importante es que salgan los primeros mensajes»): el par saludo + pregunta de una tarjeta lista sale solo
cuando pasa su plazo de veto, y nada más sale nunca.

Camino real con las funciones de producción (test_primer_mensaje_suave.SoftBase): la compradora acepta, el equipo
redacta el par, el líder lo aprueba, la tarjeta llega a Tu turno y el paso del autopiloto (autopiloto._buyer_sends) con
su trabajo (send_buyer_message) lo envía por el conector simulado. Claude y Jev simulados; sin red ni proveedores
pagados. El reloj de cada paso se fija a mano: el plazo de veto, el espacio del par y los topes son tiempo."""
import os
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.test import APIClient
from team_backend import alertas_slack, autopiloto, comprador, envio_comprador, mensajes_comprador, operador
from team_backend.connectors import ConnectorError, FakeConnector
from team_backend.models import AuditEvent, BuyerDraft, ConnectorAccount, Contact, Conversation, Job
from team_backend.tests.test_primer_mensaje_suave import BOTH_OFF, SOFT_ON, SoftBase

AUTO_ON = dict(SOFT_ON, BUYER_SOFT_AUTO_SEND_ENABLED='true', INBOX_ENABLED='true')
PEOPLE = (('ana-acme', 'Ana Acme'), ('bea-acme', 'Bea Borda'), ('cora-acme', 'Cora Cano'))
VETO = timedelta(minutes=60)
AFTER_VETO = timedelta(minutes=61)
PAIR = timedelta(seconds=61)
OLD_BODY_END = 'El equipo te dejó un primer mensaje; lo envías tú desde LinkedIn. «No escribirle» la saca del recorrido.'


def screen():
    return ConnectorError('Simulado: la pantalla no es la conocida; no se envió nada.', status=422, kind='message_screen')


class AutoBase(SoftBase):
    def on(self, **more):
        return patch.dict(os.environ, dict(AUTO_ON, **more))

    def ready(self, people=PEOPLE[:1]):
        """Buyers who accepted, each with her soft pair approved and ready. Returns them and a moment at which every card
        is in Tu turno: the next local noon, so a test's ticks of the same afternoon never cross the local midnight."""
        with patch.dict(os.environ, BOTH_OFF):
            contacts = [self.buyer(slug, name) for slug, name in people]
        with patch.dict(os.environ, dict(SOFT_ON, BUYER_SOFT_FIRST_MESSAGE_AFTER_DAYS='0')):
            self.prepare(timezone.now())
        drafts = [self.last(contact) for contact in contacts]
        self.assertEqual([d.state if d else None for d in drafts], ['listo'] * len(people))
        shown = max(d.show_at or timezone.now() for d in drafts).astimezone(operador.local_tz())
        noon = shown.replace(hour=12, minute=0, second=0, microsecond=0)
        return contacts, noon if noon > shown else noon + timedelta(days=1)

    def inbox_read(self, at):
        """The inbox was read a minute before `at` (the audit of conversaciones.read_inbox)."""
        AuditEvent.objects.create(action='inbox.read_run', target=str(self.account.id), created_at=at - timedelta(minutes=1), metadata={})

    def queue(self, at, inbox=True):
        """The autopilot's send step at `at`: what it queued."""
        if inbox:
            self.inbox_read(at)
        with patch('django.utils.timezone.now', return_value=at):
            return autopiloto._buyer_sends(self.bot, self.account, at)

    def run_jobs(self, at):
        with patch('django.utils.timezone.now', return_value=at):
            self.drain()

    def tick(self, at, inbox=True):
        queued = self.queue(at, inbox)
        self.run_jobs(at)
        return queued

    def sends(self):
        """What the account typed and sent, in order: [(person, text)]."""
        return [(call[1], call[2]) for call in self.fake.state.get('message_calls', []) if call[0] == 'send']

    def scripted(self, *outcomes):
        """message_send answers `outcomes` in order (None: the simulated send; an exception: raised before anything is
        typed) and then sends as the simulation does. Returns the patch and the calls it saw."""
        real = FakeConnector.message_send
        queue = list(outcomes)
        calls = []

        def send(connector, user_id, text, expect='empty', count=0):
            calls.append((user_id, text, expect, count))
            outcome = queue.pop(0) if queue else None
            if outcome is not None:
                raise outcome
            return real(connector, user_id, text, expect, count)
        return patch.object(FakeConnector, 'message_send', send), calls

    def turn_at(self, at):
        client = APIClient()
        client.force_authenticate(self.gustavo)  # the session would not outlive a clock days ahead
        with patch('django.utils.timezone.now', return_value=at):
            response = client.get('/api/v1/tu-turno')
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def cards_at(self, contact, at):
        """The cards of her first message in Tu turno a second after `at`."""
        mine = f'dm:{self.last(contact).pk}'
        return [c for c in self.turn_at(at + timedelta(seconds=1))['tasks']['mensajes'] if c['id'] == mine]

    def card_at(self, contact, at):
        cards = self.cards_at(contact, at)
        self.assertEqual(len(cards), 1, cards)
        return cards[0]

    def recent_at(self, at):
        return self.turn_at(at)['recent']

    def close_at(self, card, how, at):
        """He presses the card's button at `at`: the response."""
        action = next(a for a in card['actions'] if (a.get('body') or {}).get('how') == how)
        client = APIClient()
        client.force_authenticate(self.gustavo)
        with patch('django.utils.timezone.now', return_value=at):
            return client.post(action['endpoint'], {'how': how}, format='json')

    def delivery(self, contact):
        return self.last(contact).delivery

    def jobs(self):
        return Job.objects.filter(kind='send_buyer_message')

    def conversation(self, contact, at, from_me, read=True):
        """Her chat as the inbox read left it: one message (`read`), or only the chat list's row."""
        message = {'id': f'm-{contact.pk}', 'at': at.isoformat(), 'from_me': from_me, 'text': 'Hola'}
        return Conversation.objects.create(account=self.account, provider_chat_id=f'chat-{contact.public_identifier}', contact=contact,
                                           attendee_provider_id=contact.provider_user_id, attendee_name=contact.display_name,
                                           last_message_at=at, last_from_me=from_me, last_message_preview='Hola',
                                           messages=[message] if read else [])

    def hhmm(self, at):
        return f'{at.astimezone(operador.local_tz()):%H:%M}'


class AutoSendPairTests(AutoBase):
    def test_the_pair_goes_out_by_itself_after_the_veto_in_order_and_closes_as_hecho(self):
        with self.on():
            (ana,), t0 = self.ready()
            draft = self.last(ana)
            greeting, question = mensajes_comprador.parts(draft.text)
            week = mensajes_comprador.soft_shown(self.account, draft.decided_at)
            self.assertEqual(week, 1)
            # The first tick that sees the card starts its veto: nothing is queued, and the card says the hour.
            self.assertEqual(self.tick(t0), 0)
            delivery = self.delivery(ana)
            self.assertEqual(delivery['state'], 'pending')
            self.assertEqual(parse_datetime(delivery['auto_at']), t0 + VETO)
            card = self.card_at(ana, t0)
            auto = card['message']['auto']
            self.assertEqual(auto['state'], 'pending')
            self.assertIn(f'El equipo enviará estos dos mensajes solo a partir de las {self.hhmm(t0 + VETO)}', auto['text'])
            self.assertIn('puedes enviarlos tú («Hecho, le escribí») o descartarlos («No escribirle»)', auto['text'])
            self.assertIn(auto['text'], card['body'])
            self.assertNotIn('lo envías tú desde LinkedIn', card['body'])
            self.assertEqual(card['message']['texts'], [greeting, question])
            # Inside the veto nothing leaves.
            self.assertEqual(self.tick(t0 + timedelta(minutes=59)), 0)
            self.assertEqual((self.sends(), self.jobs().count()), ([], 0))
            # After it: the greeting, alone, to her public identifier, expecting an empty thread.
            t1 = t0 + AFTER_VETO
            self.assertEqual(self.tick(t1), 1)
            self.assertEqual(self.sends(), [(ana.provider_user_id, greeting)])
            delivery = self.delivery(ana)
            self.assertEqual((delivery['state'], delivery['to']), ('first_sent', envio_comprador.identifier(ana)))  # one form for both messages
            self.assertEqual(parse_datetime(delivery['first']['at']), t1)
            self.assertEqual(self.last(ana).state, 'listo')
            # The question waits for the pair's gap; meanwhile the card says the team is sending and cannot be closed.
            self.assertEqual(self.tick(t1 + timedelta(seconds=30)), 0)
            sending = self.card_at(ana, t1 + timedelta(seconds=30))
            self.assertEqual(sending['message']['auto']['state'], 'first_sent')
            self.assertIn('El equipo está enviando estos dos mensajes ahora', sending['message']['auto']['text'])
            self.assertIn('No los envíes tú', sending['message']['auto']['text'])
            refused = self.close_at(sending, 'enviado', t1 + timedelta(seconds=30))
            self.assertEqual(refused.status_code, 409, refused.content)
            self.assertEqual(self.last(ana).state, 'listo')
            t2 = t1 + PAIR
            self.assertEqual(self.tick(t2), 1)
            self.assertEqual(self.sends(), [(ana.provider_user_id, greeting), (ana.provider_user_id, question)])
            self.assertEqual(self.messages_sent(), 2)
            # Closed exactly as «Hecho, le escribí»: one first contact in the journey, one in the week's count.
            draft = self.last(ana)
            self.assertEqual((draft.state, draft.delivery['state'], draft.closed_at), ('enviado', 'sent', t2))
            self.assertIn('Enviado por el equipo', draft.closed_note)
            self.assertEqual(self.journey(ana).step, 'mensaje_1')
            self.assertEqual(self.journey(ana).touches.filter(kind='mensaje').count(), 1)
            self.assertEqual(mensajes_comprador.soft_shown(self.account, draft.decided_at), week)  # the same draft: not counted twice
            event = AuditEvent.objects.get(action='buyer.dm_auto_sent')
            self.assertEqual((event.target, event.actor_id, event.metadata['contact']), (str(draft.pk), None, str(ana.pk)))
            self.assertNotIn(greeting, str(event.metadata))
            self.assertFalse(AuditEvent.objects.filter(action='buyer.dm_closed').exists())
            # It left Tu turno with its trace where the sent messages are listed.
            self.assertEqual(self.cards_at(ana, t2 + timedelta(minutes=1)), [])
            trace = [r for r in self.recent_at(t2 + timedelta(minutes=1)) if r['id'] == f'dm:{draft.pk}']
            self.assertEqual([(r['title'], r['how']) for r in trace], [('Mensaje sugerido para Ana Acme', 'Lo envió el equipo')])
            # Nothing else ever leaves for her.
            self.assertEqual(self.tick(t2 + timedelta(minutes=30)), 0)
            self.assertEqual(self.tick(t2 + timedelta(days=2)), 0)
            self.assertEqual((len(self.sends()), self.jobs().count()), (2, 2))

    def test_a_budget_refusal_of_the_question_waits_what_the_service_says_and_never_busy_waits(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            budget = ConnectorError('Simulado: aún no pasa el espacio mínimo.', status=422, kind='budget', retry_after=120, deferrable=True)
            script, calls = self.scripted(None, budget)
            with script:
                self.assertEqual(self.tick(t1), 1)
                t2 = t1 + PAIR
                self.assertEqual(self.tick(t2), 1)  # the question: refused by the service's own spacing, nothing left
                delivery = self.delivery(ana)
                self.assertEqual((delivery['state'], delivery['tries']), ('first_sent', 1))
                self.assertEqual(parse_datetime(delivery['second_after']), t2 + timedelta(seconds=120))
                self.assertEqual(self.tick(t2 + timedelta(seconds=60)), 0)  # not due: no job, no call
                self.assertEqual(len(calls), 2)
                self.assertEqual(self.tick(t2 + timedelta(seconds=121)), 1)
            self.assertEqual([(c[2], c[3]) for c in calls], [('empty', 0), ('last_from_me', 1), ('last_from_me', 1)])
            self.assertEqual((self.last(ana).state, self.messages_sent()), ('enviado', 2))
            self.assertEqual(self.jobs().count(), 3)  # each try its own job id
            self.assertEqual(AuditEvent.objects.filter(action='buyer.dm_auto_deferred').count(), 1)

    def test_the_same_send_is_never_queued_or_run_twice(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            self.assertEqual(self.queue(t1), 1)
            self.assertEqual(self.queue(t1), 0)  # its job waits: one pair in flight per account
            job = self.jobs().get()
            self.run_jobs(t1)
            self.assertEqual(self.delivery(ana)['state'], 'first_sent')
            # A worker that ran the same job again would send nothing: the pair no longer waits for its greeting.
            with patch('django.utils.timezone.now', return_value=t1):
                again = envio_comprador.send(self.bot, job.params, job_id=str(job.id))
            self.assertEqual(again['decision'], 'skip')
            self.assertEqual(len(self.sends()), 1)
            self.assertEqual(self.tick(t1 + PAIR), 1)
            with patch('django.utils.timezone.now', return_value=t1 + PAIR):
                for part in (1, 2):
                    self.assertEqual(envio_comprador.send(self.bot, dict(job.params, part=part), job_id='otro')['decision'], 'skip')
            self.assertEqual((len(self.sends()), self.messages_sent()), (2, 2))


class VetoTests(AutoBase):
    def test_during_the_veto_he_can_discard_it_or_send_it_himself_and_nothing_leaves(self):
        with self.on():
            (ana, bea), t0 = self.ready(PEOPLE[:2])
            self.tick(t0)
            self.close(self.card_at(ana, t0), 'no')
            self.close(self.card_at(bea, t0), 'enviado')
            self.assertEqual((self.last(ana).state, self.last(bea).state), ('no_enviado', 'enviado'))
            for later in (AFTER_VETO, timedelta(hours=5), timedelta(days=1, hours=1)):
                self.assertEqual(self.tick(t0 + later), 0)
            self.assertEqual((self.sends(), self.jobs().count()), ([], 0))
            self.assertEqual(self.journey(bea).step, 'mensaje_1')

    def test_a_card_closed_after_its_job_was_queued_is_not_sent(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            self.assertEqual(self.queue(t1), 1)
            self.close(self.card_at(ana, t1), 'no')
            self.run_jobs(t1)
            self.assertEqual((self.sends(), self.last(ana).state), ([], 'no_enviado'))

    def test_outside_the_working_hours_nothing_leaves_and_the_card_says_the_next_opening(self):
        with self.on():
            (ana,), t0 = self.ready()  # local noon: outside 08:00-11:00
        with self.on(OPERATOR_WINDOW='08:00-11:00'):
            self.assertEqual(self.tick(t0), 0)
            opening = (t0.astimezone(operador.local_tz()) + timedelta(days=1)).replace(hour=8)
            # The whole veto runs inside the hours he works in: an hour after the next opening, never at the opening.
            self.assertEqual(parse_datetime(self.delivery(ana)['auto_at']), opening + VETO)
            self.assertIn('solo a partir de las 09:00 de mañana', self.card_at(ana, t0)['message']['auto']['text'])
            self.assertEqual(self.tick(t0 + timedelta(hours=3)), 0)
            self.assertEqual(self.tick(opening + timedelta(minutes=1)), 0)
            self.assertEqual(self.sends(), [])
            self.assertEqual(self.tick(opening + AFTER_VETO), 1)
            self.assertEqual(len(self.sends()), 1)

    def test_a_weekend_moves_the_hour_to_the_next_weekday_and_the_card_says_so(self):
        with self.on():
            (ana,), t0 = self.ready()
            tz = operador.local_tz()
            weekend = t0.astimezone(tz).date()  # the day of the test is a Sunday; the next one, a Monday
            with patch('team_backend.operador.is_weekend', side_effect=lambda at=None: (at or timezone.now()).astimezone(tz).date() == weekend):
                self.assertEqual(self.tick(t0), 0)
                monday = (t0.astimezone(tz) + timedelta(days=1)).replace(hour=0)
                self.assertEqual(parse_datetime(self.delivery(ana)['auto_at']), monday + VETO)
                text = self.card_at(ana, t0)['message']['auto']['text']
                self.assertIn('solo a partir de las 01:00 de mañana (en fin de semana el equipo no envía)', text)
                # A pair whose veto already ended does not start on a weekend either.
                row = self.last(ana)
                BuyerDraft.objects.filter(pk=row.pk).update(delivery=dict(row.delivery, auto_at=(t0 - timedelta(minutes=5)).isoformat()))
                self.assertEqual(self.tick(t0 + timedelta(hours=3)), 0)
                self.assertEqual(self.sends(), [])
                self.assertEqual(self.tick(monday + timedelta(minutes=1)), 1)
            with patch('team_backend.operador.is_weekend', return_value=True):
                self.assertEqual(self.tick(monday + timedelta(minutes=1) + PAIR), 1)  # a pair is never split by the day
            self.assertEqual(self.last(ana).state, 'enviado')

    def test_turning_the_switch_off_and_on_starts_the_veto_again(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
        with patch.dict(os.environ, dict(AUTO_ON, BUYER_SOFT_AUTO_SEND_ENABLED='false')):
            self.assertEqual(self.tick(t0 + timedelta(minutes=30)), 0)
            card = self.card_at(ana, t0 + timedelta(minutes=30))
            self.assertNotIn('auto', card['message'])
            self.assertTrue(card['body'].endswith(OLD_BODY_END), card['body'])  # «lo envías tú»: what he read meanwhile
        with self.on():
            back = t0 + timedelta(hours=3)
            self.assertEqual(self.tick(back), 0)  # its old hour passed long ago: it does not leave at once
            self.assertEqual(parse_datetime(self.delivery(ana)['auto_at']), back + VETO)
            self.assertEqual(self.tick(back + timedelta(minutes=59)), 0)
            self.assertEqual(self.sends(), [])
            self.assertEqual(self.tick(back + AFTER_VETO), 1)
        self.assertEqual([e.action.rsplit('_', 1)[1] for e in AuditEvent.objects.filter(action__startswith='buyer.dm_auto_switch').order_by('created_at')],
                         ['on', 'off', 'on'])

    def test_the_veto_starts_only_when_the_card_is_shown_to_him(self):
        with self.on():
            (ana,), t0 = self.ready()
            with patch('team_backend.registro.draft_issue', return_value='Otra persona del equipo la atiende.'):
                self.assertEqual(self.tick(t0), 0)
                self.assertEqual(self.delivery(ana), {})
            later = t0 + timedelta(hours=2)
            self.assertEqual(self.tick(later), 0)
            self.assertEqual(parse_datetime(self.delivery(ana)['auto_at']), later + VETO)

    def test_a_text_the_service_would_not_take_is_his_from_the_start(self):
        with self.on():
            (ana,), t0 = self.ready()
            row = self.last(ana)
            greeting, _ = mensajes_comprador.parts(row.text)
            BuyerDraft.objects.filter(pk=row.pk).update(text=greeting + '\n\nI read https://acme.example/blog. How does Acme onboard a new client today?')
            self.assertEqual(self.tick(t0), 0)
            delivery = self.delivery(ana)
            self.assertEqual((delivery['state'], delivery['kind']), ('manual', 'text'))
            text = self.card_at(ana, t0)['message']['auto']['text']
            self.assertIn('El equipo no los envía solo porque el mensaje 2 es un texto con un enlace, y el servicio no lo admite', text)
            self.assertEqual(self.tick(t0 + AFTER_VETO), 0)
            self.assertEqual((self.sends(), self.jobs().count()), ([], 0))
            self.assertFalse(AuditEvent.objects.filter(action='buyer.dm_auto_refused', metadata__counted=True).exists())

    def test_a_text_in_a_provisional_voice_is_never_sent_by_itself(self):
        with self.on():
            (ana,), t0 = self.ready()
            BuyerDraft.objects.filter(pk=self.last(ana).pk).update(voice={'tipo': 'provisional', 'version': 0})
            self.assertEqual(self.tick(t0), 0)
            self.assertEqual(self.tick(t0 + AFTER_VETO), 0)
            self.assertEqual((self.delivery(ana), self.sends()), ({}, []))
            self.assertNotIn('auto', self.card_at(ana, t0 + AFTER_VETO)['message'])


class SwitchOffTests(AutoBase):
    def test_with_the_switch_off_everything_is_as_before(self):
        with patch.dict(os.environ, dict(SOFT_ON, BUYER_SOFT_AUTO_SEND_ENABLED='false', INBOX_ENABLED='true')):
            (ana,), t0 = self.ready()
            with self.assertNumQueries(1):  # whether the switch was on before, from its own audit: nothing else is read
                self.assertEqual(autopiloto._buyer_sends(self.bot, self.account, t0 + AFTER_VETO), 0)
            for later in (timedelta(0), AFTER_VETO, timedelta(days=1)):
                self.assertEqual(self.tick(t0 + later), 0)
            self.assertEqual((self.delivery(ana), self.sends(), self.jobs().count()), ({}, [], 0))
            card = self.card_at(ana, t0 + AFTER_VETO)
            self.assertNotIn('auto', card['message'])
            self.assertTrue(card['body'].endswith(OLD_BODY_END), card['body'])
            self.close(card, 'enviado')
            self.assertEqual((self.last(ana).state, self.messages_sent()), ('enviado', 0))
            self.assertTrue(AuditEvent.objects.filter(action='buyer.dm_closed', target=str(self.last(ana).pk)).exists())
            self.assertFalse(AuditEvent.objects.filter(action__startswith='buyer.dm_auto').exists())

    def test_it_needs_the_soft_switch_and_the_account_that_reads_linkedin(self):
        with self.on():
            (ana,), t0 = self.ready()
        with patch.dict(os.environ, dict(AUTO_ON, BUYER_SOFT_FIRST_MESSAGE_ENABLED='false')):
            self.assertEqual(self.tick(t0 + AFTER_VETO), 0)
        with self.on():
            self.account.provider = 'linkedin'  # the official API's account never sends a private message
            with self.assertNumQueries(0):
                self.assertEqual(autopiloto._buyer_sends(self.bot, self.account, t0 + AFTER_VETO), 0)
            self.account.provider = 'fake'
        self.assertEqual((self.delivery(ana), self.sends()), ({}, []))


class OutcomeTests(AutoBase):
    def test_an_uncertain_greeting_is_never_retried_and_the_card_says_to_check_linkedin(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            self.fake.state['fail_next'] = 'uncertain_applied'
            self.assertEqual(self.tick(t1), 1)
            draft = self.last(ana)
            self.assertEqual((draft.state, draft.delivery['state']), ('listo', 'uncertain'))
            for later in (PAIR, timedelta(minutes=30), timedelta(days=1, hours=1)):
                self.assertEqual(self.tick(t1 + later), 0)
            self.assertEqual((len(self.sends()), self.jobs().count()), (1, 1))
            auto = self.card_at(ana, t1 + timedelta(minutes=5))['message']['auto']
            self.assertEqual(auto['state'], 'uncertain')
            self.assertIn('no se pudo comprobar si salió; revísalo en LinkedIn', auto['text'])
            self.assertIn('No se reintenta solo', auto['text'])
            self.assertTrue(AuditEvent.objects.filter(action='buyer.dm_auto_uncertain', target=str(draft.pk)).exists())
            self.close(self.card_at(ana, t1 + timedelta(minutes=5)), 'enviado')
            self.assertEqual(self.last(ana).state, 'enviado')

    def test_a_refused_question_is_never_retried_and_stays_for_him_to_send_by_hand(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            script, calls = self.scripted(None, screen())
            with script:
                self.assertEqual(self.tick(t1), 1)
                t2 = t1 + PAIR
                self.assertEqual(self.tick(t2), 1)
                for later in (PAIR, timedelta(minutes=40), timedelta(days=1, hours=1)):
                    self.assertEqual(self.tick(t2 + later), 0)
            draft = self.last(ana)
            greeting, question = mensajes_comprador.parts(draft.text)
            self.assertEqual((draft.state, draft.delivery['state'], draft.delivery['kind']), ('listo', 'first_only', 'message_screen'))
            self.assertEqual((len(calls), self.messages_sent()), (2, 1))
            card = self.card_at(ana, t2 + timedelta(minutes=1))
            auto = card['message']['auto']
            self.assertEqual(auto['state'], 'first_only')
            self.assertIn(f'El equipo envió el saludo (mensaje 1) a las {self.hhmm(t1)}, pero el mensaje 2 no salió: '
                          'LinkedIn mostró una pantalla que el equipo no reconoce', auto['text'])
            self.assertIn('listo para copiar', auto['text'])
            self.assertEqual(card['message']['texts'], [greeting, question])
            self.assertTrue(AuditEvent.objects.filter(action='buyer.dm_auto_first_only', target=str(draft.pk)).exists())
            # The inbox then shows his greeting: the journey moves to «mensaje 1» and the card must stay for the question.
            self.conversation(ana, t1, from_me=True)
            comprador.on_contact(ana, 'conversacion')
            self.assertEqual(self.journey(ana).step, 'mensaje_1')
            self.prepare(t2 + timedelta(minutes=5))  # the drafts' step retires what no longer applies: not this one
            self.assertEqual(self.last(ana).state, 'listo')
            self.close(self.card_at(ana, t2 + timedelta(minutes=10)), 'enviado')
            self.assertEqual(self.last(ana).state, 'enviado')
            self.assertEqual(self.journey(ana).touches.filter(kind='mensaje').count(), 1)

    def test_an_uncertain_question_is_never_retried_either(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            self.assertEqual(self.tick(t1), 1)
            self.fake.state['fail_next'] = 'uncertain_not_applied'
            self.assertEqual(self.tick(t1 + PAIR), 1)
            self.assertEqual((self.delivery(ana)['state'], self.delivery(ana)['kind']), ('first_only', 'uncertain'))
            self.assertEqual(self.tick(t1 + PAIR + PAIR), 0)
            self.assertEqual((len(self.sends()), self.messages_sent(), self.last(ana).state), (2, 1, 'listo'))
            text = self.card_at(ana, t1 + timedelta(minutes=5))['message']['auto']['text']
            # It may have left: he looks first; the card never says flatly that it did not leave.
            self.assertIn('no pudo comprobar si el mensaje 2 salió: puede que haya salido. Míralo primero en LinkedIn', text)
            self.assertNotIn('no salió', text)

    def test_her_reply_between_the_two_messages_stops_the_question_and_the_card_says_to_look(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            self.assertEqual(self.tick(t1), 1)
            chat = next(k for k, c in self.fake.state['chats'].items() if c['user']['id'] == ana.provider_user_id)
            self.fake.add_message(chat, 'Hi! Thanks for reaching out.', False)
            self.assertEqual(self.tick(t1 + PAIR), 1)
            delivery = self.delivery(ana)
            self.assertEqual((delivery['state'], delivery['kind'], self.messages_sent()), ('first_only', 'message_thread', 1))
            text = self.card_at(ana, t1 + timedelta(minutes=5))['message']['auto']['text']
            self.assertIn('no envió el mensaje 2 porque la conversación cambió: puede que te haya respondido. Mira primero la conversación', text)
            self.assertNotIn('no salió', text)
            self.assertFalse(AuditEvent.objects.filter(action='buyer.dm_auto_first_only', metadata__counted=True).exists())

    def test_a_close_that_fails_after_both_left_is_tried_again_and_never_looks_unsent(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            self.assertEqual(self.tick(t1), 1)
            t2 = t1 + PAIR
            with patch('team_backend.mensajes_comprador.apply_close', side_effect=RuntimeError('boom')):
                self.assertEqual(self.tick(t2), 1)
            draft = self.last(ana)
            self.assertEqual((draft.state, draft.delivery['state'], self.messages_sent()), ('listo', 'sent', 2))
            self.assertEqual(self.jobs().order_by('created_at').last().state, 'complete')
            auto = self.card_at(ana, t2 + timedelta(seconds=30))['message']['auto']
            self.assertEqual(auto['state'], 'sent')
            self.assertIn('El equipo ya envió los dos mensajes', auto['text'])
            self.assertEqual(self.tick(t2 + timedelta(minutes=1)), 0)  # only the close is owed
            draft = self.last(ana)
            self.assertEqual((draft.state, draft.closed_at, self.journey(ana).step), ('enviado', t2, 'mensaje_1'))
            self.assertEqual((len(self.sends()), AuditEvent.objects.filter(action='buyer.dm_auto_sent').count()), (2, 1))
            self.assertFalse(AuditEvent.objects.filter(action='buyer.dm_auto_first_only').exists())

    def test_a_service_that_does_not_take_the_greeting_is_tried_four_times_and_then_it_is_his(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            down = lambda: ConnectorError('El servicio no recibió la llamada; no se envió nada.', status=503, kind='not_sent', deferrable=True)  # noqa: E731
            script, calls = self.scripted(down(), down(), down(), down())
            with script:
                for n in range(4):
                    self.assertEqual(self.tick(t1 + timedelta(minutes=11 * n)), 1)
                    self.assertEqual(self.tick(t1 + timedelta(minutes=11 * n + 5)), 0)  # it waits before its next try
                for later in (timedelta(hours=1), timedelta(hours=3)):
                    self.assertEqual(self.tick(t1 + later), 0)
            delivery = self.delivery(ana)
            self.assertEqual((delivery['state'], delivery['kind'], len(calls), self.messages_sent()), ('manual', 'not_sent', 4, 0))
            self.assertIn('no recibió el envío en 4 intentos', self.card_at(ana, t1 + timedelta(hours=1))['message']['auto']['text'])
            self.assertFalse(AuditEvent.objects.filter(action='buyer.dm_auto_stopped').exists())

    def test_two_refusals_before_anything_left_stop_the_account_for_the_day_with_one_alert(self):
        with self.on():
            people, t0 = self.ready(PEOPLE)
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            script, calls = self.scripted(screen(), screen())
            with script:
                self.assertEqual(self.tick(t1), 1)
                self.assertEqual(self.tick(t1 + timedelta(minutes=1)), 1)
                # Two refusals: the step stops trying until tomorrow, with the third card untouched.
                for later in (timedelta(minutes=2), timedelta(hours=3)):
                    self.assertEqual(self.tick(t1 + later), 0)
                self.assertEqual(sorted(self.delivery(c)['state'] for c in people), ['manual', 'manual', 'pending'])
                self.assertEqual((len(calls), self.messages_sent()), (2, 0))
                self.assertEqual([self.last(c).state for c in people], ['listo'] * 3)
                refused = next(c for c in people if self.delivery(c)['state'] == 'manual')
                auto = self.card_at(refused, t1 + timedelta(minutes=5))['message']['auto']
                self.assertEqual(auto['state'], 'manual')
                self.assertIn('El equipo no los envía solo porque LinkedIn mostró una pantalla que el equipo no reconoce', auto['text'])
                stop = AuditEvent.objects.get(action='buyer.dm_auto_stopped')
                self.assertEqual(stop.target, str(self.account.id))
                alerts = alertas_slack.envio_mensajes_detenido(t1 + timedelta(minutes=5))
                self.assertEqual(len(alerts), 1)
                self.assertIn('se detuvo por hoy', alerts[0].text)
                self.assertNotIn('Ana', alerts[0].text)
                # The next day it tries again, with the one that still waits; the refused ones stay manual.
                self.assertEqual(self.tick(t1 + timedelta(days=1)), 1)
            self.assertEqual(sorted(self.delivery(c)['state'] for c in people), ['first_sent', 'manual', 'manual'])
            self.assertEqual(len(calls), 3)

    def test_the_service_switch_off_stops_the_day_at_once_and_the_pair_waits_for_tomorrow(self):
        with self.on():
            (ana, bea), t0 = self.ready(PEOPLE[:2])
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            off = ConnectorError('El envío de mensajes está apagado; no se envió nada.', status=422, kind='message_off')
            script, calls = self.scripted(off)
            with script:
                self.assertEqual(self.tick(t1), 1)
                self.assertEqual(self.tick(t1 + timedelta(minutes=30)), 0)
                self.assertEqual(sorted(self.delivery(c)['state'] for c in (ana, bea)), ['pending', 'pending'])
                self.assertEqual(len(calls), 1)
                self.assertTrue(AuditEvent.objects.filter(action='buyer.dm_auto_stopped', metadata__kind='message_off').exists())
                tried = next(c for c in (ana, bea) if self.delivery(c).get('kind') == 'message_off')
                text = self.card_at(tried, t1 + timedelta(minutes=5))['message']['auto']['text']
                self.assertIn('El equipo no pudo enviarlos hoy porque el envío de mensajes está apagado en el servicio del navegador', text)
                self.assertEqual(self.tick(t1 + timedelta(days=1)), 1)  # the next day, switched on by then
            self.assertEqual(len(self.sends()), 1)

    def test_a_thread_that_is_not_empty_on_linkedin_sends_nothing_and_stays_manual(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            # She wrote and the inbox has not read it yet: the service sees her message on the screen and refuses.
            self.fake.seed_chat(ana.provider_user_id, [('Hola, ¿qué tal?', False, t1 - timedelta(minutes=2))])
            self.assertEqual(self.tick(t1), 1)
            draft = self.last(ana)
            self.assertEqual((draft.state, draft.delivery['state'], draft.delivery['kind']), ('listo', 'manual', 'message_thread'))
            self.assertEqual(self.messages_sent(), 0)
            text = self.card_at(ana, t1 + timedelta(minutes=1))['message']['auto']['text']
            self.assertIn('la conversación con la persona no está vacía en LinkedIn: puede que te haya escrito. Mírala primero', text)
            self.assertEqual(self.tick(t1 + timedelta(hours=1)), 0)
            self.assertFalse(AuditEvent.objects.filter(action='buyer.dm_auto_stopped').exists())  # about her, not the screen

    def test_a_job_that_died_in_the_call_is_an_uncertain_send_and_a_late_question_stays_with_him(self):
        with self.on():
            (ana, bea), t0 = self.ready(PEOPLE[:2])
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            old = (t1 - timedelta(minutes=10)).isoformat()
            a, b = self.last(ana), self.last(bea)
            BuyerDraft.objects.filter(pk=a.pk).update(delivery=dict(a.delivery, state='sending_first', first={'job': 'x', 'claimed_at': old}))
            self.assertEqual(self.tick(t1), 0)
            self.assertEqual(self.delivery(ana)['state'], 'uncertain')
            late = (t1 - timedelta(minutes=31)).isoformat()
            BuyerDraft.objects.filter(pk=b.pk).update(delivery=dict(b.delivery, state='first_sent', first={'job': 'y', 'at': late}))
            self.assertEqual(self.tick(t1 + timedelta(minutes=1)), 0)
            delivery = self.delivery(bea)
            self.assertEqual(delivery['state'], 'first_only')
            self.assertIn('a tiempo', delivery['reason'])
            self.assertEqual(self.sends(), [])


class DeadJobTests(AutoBase):
    """A job that ends without a trace (killed before its claim, cancelled, a failed permission) never blocks the account:
    the same job id is not asked for again, and after three more jobs the pair is his."""

    def kill(self):
        job = self.jobs().get(state='queued')
        Job.objects.filter(pk=job.pk).update(state='cancelled')
        return job

    def test_a_greeting_whose_job_died_gets_another_job(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            self.assertEqual(self.queue(t1), 1)
            dead = self.kill()
            self.assertEqual(self.delivery(ana)['state'], 'pending')
            self.assertEqual(self.tick(t1 + timedelta(minutes=1)), 1)
            self.assertEqual((self.jobs().count(), len(self.sends()), self.delivery(ana)['state']), (2, 1, 'first_sent'))
            self.assertNotEqual(self.jobs().exclude(pk=dead.pk).get().params['try'], dead.params['try'])

    def test_a_job_that_failed_on_its_own_counts_as_dead_too(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            with patch('team_backend.envio_comprador.send', side_effect=RuntimeError('boom')):
                self.assertEqual(self.tick(t1), 1)
            self.assertNotIn(self.jobs().get().state, ('queued', 'running', 'complete'))
            self.assertEqual((self.delivery(ana)['state'], self.sends()), ('pending', []))
            self.assertEqual(self.tick(t1 + timedelta(minutes=1)), 1)
            self.assertEqual(len(self.sends()), 1)

    def test_after_three_more_dead_jobs_it_is_his_and_the_next_card_goes(self):
        with self.on():
            people, t0 = self.ready(PEOPLE[:2])
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            drafts = set()
            for n in range(4):
                self.assertEqual(self.queue(t1 + timedelta(minutes=n)), 1)
                drafts.add(self.kill().params['draft'])
            self.assertEqual(len(drafts), 1)  # the same pair, four jobs: the first and three more
            self.assertEqual(self.tick(t1 + timedelta(minutes=5)), 1)  # the dead one is left to him; the other card goes at once
            dead = next(c for c in people if str(self.last(c).pk) in drafts)
            other = next(c for c in people if c.pk != dead.pk)
            self.assertEqual((self.delivery(dead)['state'], self.delivery(dead)['kind']), ('manual', 'dead_job'))
            self.assertIn('terminó varias veces sin enviar nada', self.card_at(dead, t1 + timedelta(minutes=6))['message']['auto']['text'])
            self.assertEqual((self.delivery(other)['state'], self.sends()[0][0]), ('first_sent', other.provider_user_id))
            self.assertFalse(AuditEvent.objects.filter(action='buyer.dm_auto_stopped').exists())

    def test_a_question_whose_job_died_gets_another_job(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            self.assertEqual(self.tick(t1), 1)
            self.assertEqual(self.queue(t1 + PAIR), 1)
            self.kill()
            self.assertEqual(self.tick(t1 + PAIR + timedelta(minutes=1)), 1)
            self.assertEqual((self.last(ana).state, self.messages_sent()), ('enviado', 2))

    def test_a_paused_account_still_writes_down_what_a_dead_job_left(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            row = self.last(ana)
            old = (t1 - timedelta(minutes=10)).isoformat()
            BuyerDraft.objects.filter(pk=row.pk).update(delivery=dict(row.delivery, state='sending_first', first={'job': 'x', 'claimed_at': old}))
            self.account.paused = True
            self.assertEqual(self.tick(t1), 0)
            self.account.paused = False
            self.assertEqual(self.delivery(ana)['state'], 'uncertain')


class PreconditionTests(AutoBase):
    def test_she_wrote_first_so_nothing_is_sent_and_the_draft_is_retired(self):
        with self.on():
            (ana, bea), t0 = self.ready(PEOPLE[:2])
            self.tick(t0)
            self.conversation(ana, t0 + timedelta(minutes=5), from_me=False)              # her thread, read
            self.conversation(bea, t0 + timedelta(minutes=5), from_me=False, read=False)  # only the chat list: unread
            self.assertEqual(self.tick(t0 + AFTER_VETO), 0)
            for contact in (ana, bea):
                draft = self.last(contact)
                self.assertEqual(draft.state, 'reemplazado')
                self.assertIn('escribió', draft.closed_note)
                self.assertEqual(self.cards_at(contact, t0 + AFTER_VETO), [])
                self.assertTrue(AuditEvent.objects.filter(action='buyer.draft_retired', metadata__borrador=str(draft.pk)).exists())
            self.assertEqual((self.sends(), self.jobs().count()), ([], 0))
            self.assertEqual(self.tick(t0 + timedelta(hours=3)), 0)

    def test_she_wrote_while_the_job_waited_so_nothing_is_sent(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            self.assertEqual(self.queue(t1), 1)
            self.conversation(ana, t1, from_me=False)
            self.run_jobs(t1)
            self.assertEqual((self.sends(), self.last(ana).state), ([], 'reemplazado'))

    def test_a_message_of_his_on_record_keeps_it_manual(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
            self.conversation(ana, t0 + timedelta(minutes=5), from_me=True)
            self.assertEqual(self.tick(t0 + AFTER_VETO), 0)
            draft = self.last(ana)
            self.assertEqual((draft.state, draft.delivery['state']), ('listo', 'manual'))
            self.assertIn('ya hay un mensaje tuyo', self.card_at(ana, t0 + AFTER_VETO)['message']['auto']['text'])
            self.assertEqual((self.sends(), self.jobs().count()), ([], 0))

    def test_without_a_recent_inbox_read_it_waits(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            AuditEvent.objects.filter(action='inbox.read_run').delete()
            self.assertEqual(self.tick(t1, inbox=False), 0)
            self.assertEqual(self.delivery(ana)['state'], 'pending')
            self.assertIn('falta leer la bandeja de LinkedIn', self.card_at(ana, t1)['message']['auto']['text'])
            self.assertEqual(self.tick(t1 + timedelta(minutes=2)), 1)  # read a minute before: it goes

    def test_with_the_inbox_off_nothing_is_sent(self):
        with self.on(INBOX_ENABLED='false'):
            (ana,), t0 = self.ready()
            self.tick(t0)
            self.assertEqual(self.tick(t0 + AFTER_VETO), 0)
            self.assertEqual((self.sends(), self.delivery(ana)['state']), ([], 'pending'))
            self.assertIn('el inbox está apagado', self.card_at(ana, t0 + AFTER_VETO)['message']['auto']['text'])

    def test_a_paused_account_sends_nothing_even_with_its_job_already_queued(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            self.account.paused = True
            self.assertEqual(self.tick(t1), 0)
            self.account.paused = False
            self.assertEqual(self.queue(t1), 1)
            ConnectorAccount.objects.filter(pk=self.account.pk).update(paused=True, paused_reason='Prueba')
            self.run_jobs(t1)
            delivery = self.delivery(ana)
            self.assertEqual((self.sends(), delivery['state'], delivery['tries']), ([], 'pending', 1))
            ConnectorAccount.objects.filter(pk=self.account.pk).update(paused=False, paused_reason='')
            self.assertEqual(self.tick(t1 + timedelta(minutes=5)), 0)  # it waits before its next try
            self.assertEqual(self.tick(t1 + timedelta(minutes=11)), 1)
            self.assertEqual(len(self.sends()), 1)

    def test_he_can_finish_a_pair_whose_question_cannot_go(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            self.assertEqual(self.tick(t1), 1)
            ConnectorAccount.objects.filter(pk=self.account.pk).update(paused=True, paused_reason='Prueba')
            self.account.paused = True
            self.assertEqual(self.tick(t1 + PAIR), 0)
            card = self.card_at(ana, t1 + PAIR)
            self.assertEqual(card['message']['auto']['state'], 'stalled')
            self.assertIn('el mensaje 2 no puede salir ahora: la cuenta está en pausa o el envío automático está apagado', card['message']['auto']['text'])
            self.assertEqual(self.close_at(card, 'enviado', t1 + PAIR).status_code, 200)
            self.assertEqual(self.last(ana).state, 'enviado')
            ConnectorAccount.objects.filter(pk=self.account.pk).update(paused=False, paused_reason='')
            self.account.paused = False
            self.assertEqual(self.tick(t1 + timedelta(minutes=5)), 0)
            self.assertEqual(len(self.sends()), 1)

    def test_the_machine_stopped_sends_nothing(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            self.assertEqual(self.queue(t1), 1)
            with patch.dict(os.environ, {'OPERATOR_PAUSED': 'true'}):
                self.run_jobs(t1)
            self.assertEqual((self.sends(), self.delivery(ana)['state']), ([], 'pending'))


class CapTests(AutoBase):
    def test_the_daily_cap_counts_pairs_in_a_rolling_day(self):
        with self.on(BUYER_SOFT_AUTO_SEND_DAILY='1'):
            (ana, bea), t0 = self.ready(PEOPLE[:2])
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            self.assertEqual(self.tick(t1), 1)
            self.assertEqual(self.tick(t1 + PAIR), 1)
            self.assertEqual(sorted(self.last(c).state for c in (ana, bea)), ['enviado', 'listo'])
            for later in (timedelta(minutes=30), timedelta(hours=23)):
                self.assertEqual(self.tick(t1 + later), 0)
            self.assertEqual(len(self.sends()), 2)
            self.assertEqual(self.tick(t1 + timedelta(hours=24, minutes=1)), 1)
            self.assertEqual(len(self.sends()), 3)
        with self.on(BUYER_SOFT_AUTO_SEND_DAILY='0'):
            self.assertEqual(self.tick(t1 + timedelta(days=3)), 0)

    def test_the_job_checks_the_caps_again_under_the_account_lock(self):
        with self.on(BUYER_SOFT_AUTO_SEND_DAILY='2'):
            (ana, bea, cora), t0 = self.ready(PEOPLE)
            self.tick(t0)
            t1 = t0 + AFTER_VETO

            def job(contact, part, at, name):
                params = {'account': str(self.account.id), 'draft': str(self.last(contact).pk), 'part': part, 'try': 0}
                with patch('django.utils.timezone.now', return_value=at):
                    return envio_comprador.send(self.bot, params, job_id=name)
            self.inbox_read(t1)
            # Two jobs for two people at once (a step that raced, a replayed job): only one pair starts.
            self.assertEqual(job(ana, 1, t1, 'a1')['decision'], 'first_sent')
            second = job(bea, 1, t1, 'b1')
            self.assertEqual((second['decision'], second['reason']), ('skip', 'Ya hay otro par saliendo en la cuenta.'))
            self.assertEqual(job(ana, 2, t1 + PAIR, 'a2')['decision'], 'sent')
            spaced = job(bea, 1, t1 + timedelta(minutes=5), 'b2')
            self.assertEqual((spaced['decision'], spaced['reason']), ('skip', 'Todavía no pasa el espacio entre un par y el siguiente.'))
            t3 = t1 + timedelta(minutes=40)
            self.inbox_read(t3)
            self.assertEqual(job(bea, 1, t3, 'b3')['decision'], 'first_sent')
            self.assertEqual(job(bea, 2, t3 + PAIR, 'b4')['decision'], 'sent')
            capped = job(cora, 1, t3 + timedelta(hours=1), 'c1')
            self.assertEqual((capped['decision'], capped['reason']), ('skip', 'Se alcanzó el tope diario de pares.'))
            self.assertEqual((len(self.sends()), self.delivery(cora)['state']), (4, 'pending'))

    def test_a_card_he_closed_and_the_team_finished_is_one_line_in_the_recent_list(self):
        with self.on():
            (ana,), t0 = self.ready()
            self.tick(t0)
            card = self.card_at(ana, t0)
            self.close(card, 'enviado')
            AuditEvent.objects.create(action='buyer.dm_auto_sent', target=str(self.last(ana).pk),
                                      metadata={'how': 'cerrada_antes', 'contact': str(ana.pk), 'account': str(self.account.id)})
            lines = [r for r in self.recent_at(timezone.now() + timedelta(minutes=1)) if r['id'] == card['id']]
            self.assertEqual(len(lines), 1, lines)

    def test_pairs_to_different_people_are_spaced(self):
        with self.on():
            (ana, bea), t0 = self.ready(PEOPLE[:2])
            self.tick(t0)
            t1 = t0 + AFTER_VETO
            self.assertEqual(self.tick(t1), 1)
            self.assertEqual(self.tick(t1 + PAIR), 1)
            self.assertEqual(self.tick(t1 + timedelta(minutes=10)), 0)  # 20 minutes from the start of the last pair
            self.assertEqual(len(self.sends()), 2)
            self.assertEqual(self.tick(t1 + timedelta(minutes=21)), 1)
            self.assertEqual(len({person for person, _ in self.sends()}), 2)


class OnlyTheSoftPairIsSentTests(SimpleTestCase):
    """The guarantee, as it is since 28/12/2026: the app sends ONE thing by private message, the soft pair of a first
    contact, and only from envio_comprador. Replies, follow-ups 2–4 and notes are never sent."""

    def test_only_the_send_module_calls_the_connector(self):
        root = Path(envio_comprador.__file__).parent
        callers = sorted(str(p.relative_to(root)) for p in root.rglob('*.py')
                         if 'tests' not in p.parts and 'message_send(' in p.read_text(encoding='utf-8'))
        self.assertEqual(callers, ['connectors.py', 'connectors_directo.py', 'envio_comprador.py'])
        probes = sorted(str(p.relative_to(root)) for p in root.rglob('*.py')
                        if 'tests' not in p.parts and 'message_box(' in p.read_text(encoding='utf-8'))
        self.assertEqual(probes, ['connectors.py', 'connectors_directo.py'])  # nothing probes her box on its own

    def test_only_a_ready_soft_pair_of_a_first_message_is_eligible(self):
        soft = {'tipo': 'contexto_profesional'}
        pair = 'Hi Ana, I was looking at your profile.\n\nHow does Acme onboard a new client today?'

        def draft(**changes):
            return BuyerDraft(**{'kind': 'mensaje', 'number': 1, 'state': 'listo', 'text': pair, 'anchor': soft, **changes})
        self.assertTrue(envio_comprador.eligible(draft()))
        for name, changes in {'un seguimiento': {'number': 2}, 'una respuesta': {'kind': 'respuesta'}, 'una nota': {'kind': 'nota'},
                              'un primer mensaje con un hecho': {'anchor': {'tipo': 'comento_post'}},
                              'un solo mensaje': {'text': 'Hi Ana, how does Acme onboard a new client today?'},
                              'sin revisar': {'state': 'en_revision'}, 'descartado': {'state': 'descartado'},
                              'ya enviado': {'state': 'enviado'}, 'voz provisional': {'voice': {'tipo': 'provisional'}}}.items():
            with self.subTest(name):
                self.assertFalse(envio_comprador.eligible(draft(**changes)))

    def test_the_effective_state_never_trusts_a_claim_nobody_finished(self):
        now = datetime(2026, 12, 28, 15, 0, tzinfo=ZoneInfo('UTC'))
        ago = lambda **kw: (now - timedelta(**kw)).isoformat()  # noqa: E731
        cases = [({'state': 'sending_first', 'first': {'claimed_at': ago(minutes=1)}}, 'sending_first'),
                 ({'state': 'sending_first', 'first': {'claimed_at': ago(minutes=6)}}, 'uncertain'),
                 ({'state': 'sending_first'}, 'uncertain'),
                 ({'state': 'first_sent', 'first': {'at': ago(minutes=29)}}, 'first_sent'),
                 ({'state': 'first_sent', 'first': {'at': ago(minutes=31)}}, 'first_only'),
                 ({'state': 'sending_second', 'first': {'at': ago(minutes=2)}, 'second': {'claimed_at': ago(minutes=1)}}, 'sending_second'),
                 ({'state': 'sending_second', 'first': {'at': ago(minutes=9)}, 'second': {'claimed_at': ago(minutes=6)}}, 'first_only'),
                 ({'state': 'pending'}, 'pending'), ({'state': 'manual'}, 'manual'), ({}, '')]
        for delivery, expected in cases:
            with self.subTest(delivery=delivery):
                self.assertEqual(envio_comprador.effective(delivery, now), expected)

    def test_she_is_asked_for_by_her_public_identifier_when_barrio_has_it(self):
        # Real account, 29/12/2026: by profile id the service read her own top card's links as another person's.
        self.assertEqual(envio_comprador.identifier(Contact(provider_user_id='ACoAAB12', public_identifier='ana-acme')), 'ana-acme')
        self.assertEqual(envio_comprador.identifier(Contact(provider_user_id='ACoAAB12', public_identifier='')), 'ACoAAB12')
        self.assertEqual(envio_comprador.identifier(Contact(provider_user_id='ana-acme', public_identifier='ana-acme')), 'ana-acme')
        self.assertEqual(envio_comprador.identifier(Contact(provider_user_id='x-123', public_identifier='')), 'x-123')

    def test_the_veto_is_counted_inside_the_hours_a_pair_may_start(self):
        tz = ZoneInfo('America/Bogota')
        hour = timedelta(minutes=60)
        at = lambda day, h, m=0: datetime(2026, 12, day, h, m, tzinfo=tz)  # noqa: E731 - 28/12/2026 is a Monday
        with patch.dict(os.environ, {'OPERATOR_WINDOW': '07:00-21:00', 'OPERATOR_TIMEZONE': 'America/Bogota', 'BUYER_SOFT_AUTO_SEND_WEEKDAYS_ONLY': 'true'}):
            self.assertEqual(envio_comprador.deadline(at(28, 10), hour), at(28, 11))
            self.assertEqual(envio_comprador.deadline(at(28, 20, 30), hour), at(29, 7, 30))  # 30 minutes today, 30 tomorrow
            self.assertEqual(envio_comprador.deadline(at(28, 23), hour), at(29, 8))
            self.assertEqual(envio_comprador.deadline(at(28, 5), hour), at(28, 8))
            self.assertEqual(envio_comprador.deadline(at(28, 20), hour), at(29, 7))          # never at the closing minute
            friday = datetime(2027, 1, 1, 20, 30, tzinfo=tz)
            self.assertEqual(envio_comprador.deadline(friday, hour), datetime(2027, 1, 4, 7, 30, tzinfo=tz))
            saturday = datetime(2027, 1, 2, 10, 0, tzinfo=tz)
            self.assertEqual(envio_comprador.deadline(saturday, hour), datetime(2027, 1, 4, 8, 0, tzinfo=tz))
            self.assertEqual(envio_comprador.in_hours(saturday), datetime(2027, 1, 4, 7, 0, tzinfo=tz))
            self.assertFalse(envio_comprador.sendable(saturday))
            with patch.dict(os.environ, {'BUYER_SOFT_AUTO_SEND_WEEKDAYS_ONLY': 'false'}):
                self.assertEqual(envio_comprador.deadline(saturday, hour), datetime(2027, 1, 2, 11, 0, tzinfo=tz))
            self.assertEqual(envio_comprador.deadline(at(28, 10), timedelta(minutes=1440)), at(29, 20))  # 11 h on Monday and 13 h on Tuesday

    def test_weekdays_only_is_on_by_default(self):
        with patch.dict(os.environ, {}):
            os.environ.pop('BUYER_SOFT_AUTO_SEND_WEEKDAYS_ONLY', None)
            self.assertTrue(envio_comprador.weekdays_only())

    def test_the_hour_the_card_says_is_inside_the_working_hours(self):
        tz = ZoneInfo('America/Bogota')
        with patch.dict(os.environ, {'OPERATOR_WINDOW': '07:00-21:00', 'OPERATOR_TIMEZONE': 'America/Bogota'}):
            inside = datetime(2026, 12, 28, 10, 0, tzinfo=tz)
            self.assertEqual(envio_comprador.in_hours(inside), inside)
            self.assertEqual(envio_comprador.in_hours(datetime(2026, 12, 28, 21, 30, tzinfo=tz)), datetime(2026, 12, 29, 7, 0, tzinfo=tz))
            self.assertEqual(envio_comprador.in_hours(datetime(2026, 12, 28, 5, 0, tzinfo=tz)), datetime(2026, 12, 28, 7, 0, tzinfo=tz))

    def test_the_settings_are_clamped(self):
        with patch.dict(os.environ, {'BUYER_SOFT_AUTO_SEND_DAILY': '99', 'BUYER_SOFT_AUTO_SEND_VETO_MINUTES': '0',
                                     'BUYER_SOFT_AUTO_SEND_SPACING_MINUTES': '1', 'BUYER_SOFT_AUTO_SEND_PAIR_SECONDS': 'x'}):
            self.assertEqual((envio_comprador.daily(), envio_comprador.veto(), envio_comprador.spacing(), envio_comprador.pair_gap()),
                             (10, timedelta(minutes=10), timedelta(minutes=10), timedelta(seconds=60)))

    def test_the_switch_is_off_by_default(self):
        with patch.dict(os.environ, {'BUYER_SOFT_FIRST_MESSAGE_ENABLED': 'true'}):
            os.environ.pop('BUYER_SOFT_AUTO_SEND_ENABLED', None)
            self.assertFalse(envio_comprador.enabled())
            self.assertFalse(envio_comprador.active())

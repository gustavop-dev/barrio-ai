"""El primer mensaje suave (BAR-20, BUYER_SOFT_FIRST_MESSAGE_ENABLED; Gustavo, 17/12/2026: «empezar suave»): un comprador
que aceptó la invitación y no tiene un hecho que citar recibe, en vez de ningún mensaje, una pregunta casual sobre su
industria o un proceso de su empresa, armada con lo que Barrio ya guarda de su cargo y su empresa.

Camino real con las funciones de producción (test_comprador_e2e.FirstMessagePathBase): elegida, seguida, sin posts,
invitada, la aceptación que lee sync_network, el paso de borradores del autopiloto y Tu turno. Claude y Jev simulados;
sin red ni proveedores pagados. La app nunca envía el mensaje."""
import os
from datetime import timedelta
from unittest.mock import patch

from django.test import SimpleTestCase
from django.utils import timezone
from team_backend import calentamiento, lider, mensajes_comprador
from team_backend.models import BuyerDraft, Contact, Job
from team_backend.tests.test_comprador_e2e import FirstMessagePathBase

SOFT_TEXT = ('Hi {name}, I noticed you lead Acme as founder and CEO.\nI am curious how small product companies handle client '
             'onboarding.\nHow does Acme onboard a new client today?')
GENERIC_TEXT = 'Hi {name}, great to be connected. How are you thinking about growth these days?'
SOFT_ON = {'BUYER_SOFT_FIRST_MESSAGE_ENABLED': 'true'}
SOFT_ONLY = {'BUYER_SOFT_FIRST_MESSAGE_ENABLED': 'true', 'BUYER_FIRST_MESSAGE_ENABLED': 'false'}
DUE = timedelta(days=2, minutes=1)
BOTH_OFF = {'BUYER_SOFT_FIRST_MESSAGE_ENABLED': 'false', 'BUYER_FIRST_MESSAGE_ENABLED': 'false'}


class SoftBase(FirstMessagePathBase):
    def buyer(self, slug='ana-acme', name='Ana Acme', text=SOFT_TEXT):
        """Chosen, followed, without posts, invited at 14 days and accepted: nothing to cite."""
        contact, at = self.without_posts(slug, name)
        self.texts[('buyer-message', name)] = text.format(name=name.split()[0])
        self.assertEqual(self.invite(contact, at).state, 'confirmed')
        return self.accepted(contact)

    def accepted_at(self, contact):
        return self.journey(contact).accepted_at

    def last(self, contact):
        drafts = self.drafts_of(contact, 'mensaje')
        return drafts[-1] if drafts else None

    def level(self, contact, level):
        contact = Contact.objects.get(pk=contact.pk)
        buyer = dict(contact.classification.get('buyer') or {}, level=level)
        Contact.objects.filter(pk=contact.pk).update(classification=dict(contact.classification, buyer=buyer))


class SoftSwitchOffTests(SoftBase):
    def test_with_the_soft_switch_off_nothing_to_cite_stops_with_hecho_as_before(self):
        with patch.dict(os.environ, {'BUYER_SOFT_FIRST_MESSAGE_ENABLED': 'false'}):
            ana = self.buyer()
            self.prepare(self.accepted_at(ana) + DUE)
            self.assertIsNone(self.last(ana))  # the route without posts: due at 7 days, as before
            self.prepare(self.accepted_at(ana) + timedelta(days=7, minutes=1))
            draft = self.last(ana)
            self.assertEqual((draft.state, draft.stopped_by, draft.text), ('sin_borrador', 'hecho', ''))
            self.assertFalse(self.paid(ana, 'buyer-message'))
            self.assertEqual(self.cards_of(ana, timedelta(days=8)), [])

    def test_with_both_switches_off_nothing_runs(self):
        with patch.dict(os.environ, {'BUYER_SOFT_FIRST_MESSAGE_ENABLED': 'false', 'BUYER_FIRST_MESSAGE_ENABLED': 'false'}):
            ana = self.buyer()
            self.assertEqual(self.prepare(self.accepted_at(ana) + timedelta(days=22)), 0)
            self.assertFalse(BuyerDraft.objects.exists())
            self.assertFalse(Job.objects.filter(kind='prepare_buyer_draft').exists())
            self.assertEqual(self.cards_of(ana, timedelta(days=22)), [])


class SoftFirstMessageTests(SoftBase):
    def test_no_interaction_gets_a_casual_question_two_days_after_accepting(self):
        with patch.dict(os.environ, SOFT_ON):
            ana = self.buyer()
            accepted = self.accepted_at(ana)
            self.prepare(accepted + timedelta(days=1))
            self.assertIsNone(self.last(ana))  # not due yet: nothing written, nothing paid
            self.assertFalse(self.paid(ana, 'buyer-message'))
            at = accepted + DUE
            self.prepare(at)
            draft = self.last(ana)
            self.assertEqual((draft.state, draft.kind, draft.number, draft.stopped_by), ('listo', 'mensaje', 1, ''))
            self.assertEqual(draft.anchor['tipo'], 'contexto_profesional')
            self.assertEqual(draft.anchor['empresa'], 'Acme')
            # The drafter got the soft instructions and only her professional context.
            call = next(c for c in self.calls if c['purpose'] == 'buyer-message')
            self.assertIn('contexto_profesional', call['system'])
            self.assertIn('pregunta casual', call['system'])
            self.assertEqual([f['tipo'] for f in call['inputs']['hechos']], ['contexto_profesional'])
            self.assertIn('LI-09-M003-K03', call['context'])
            # The lead judged it with the questions of the soft message, the same ids and thresholds.
            review = next(j for j in self.jev if j['purpose'] == 'lead-review-message')
            self.assertIn('industria', review['questions']['dm_toque']['instructions'])
            self.assertEqual(draft.review['thresholds']['dm_toque'], ['min', 0.7])
            self.assertEqual(draft.review['thresholds']['dm_pitch'], ['max', 0.2])
            self.assertNotIn('dm_toque', draft.review['criterion_sources'])
            # Tu turno: the card says what the message leans on; Gustavo sends it himself.
            cards = self.cards_of(ana, at - timezone.now() + timedelta(minutes=5))
            self.assertEqual(len(cards), 1)
            message = cards[0]['message']
            self.assertEqual(message['text'], SOFT_TEXT.format(name='Ana'))
            self.assertEqual(message['comment_label'], 'Parte de su cargo y su empresa')
            self.assertIn('Cargo: Founder & CEO at Acme', message['comment'])
            self.assertIn('pregunta casual', cards[0]['body'])
            self.close(cards[0], 'enviado')
            self.assertEqual(self.journey(ana).step, 'mensaje_1')
            self.assertEqual(self.messages_sent(), 0)

    def test_a_generic_question_is_rejected_by_the_lead_and_never_shown(self):
        with patch.dict(os.environ, SOFT_ON):
            ana = self.buyer(text=GENERIC_TEXT)
            at = self.accepted_at(ana) + DUE
            self.prepare(at)
            self.assertEqual(self.stopped(ana, 'mensaje'), 'juez')
            self.assertEqual(self.cards_of(ana, at - timezone.now() + timedelta(hours=2)), [])

    def test_a_soft_message_that_claims_to_have_read_her_is_stopped_by_the_rules(self):
        with patch.dict(os.environ, SOFT_ON):
            ana = self.buyer(text='Hi {name}, I read your post about onboarding at Acme. How does Acme onboard a new client today?')
            self.prepare(self.accepted_at(ana) + DUE)
            draft = self.last(ana)
            self.assertEqual((draft.state, draft.stopped_by), ('descartado', 'reglas'))
            self.assertTrue(any('leyó o siguió' in issue for issue in draft.issues), draft.issues)

    def test_a_buyer_who_does_not_fit_waits_without_a_decision(self):
        with patch.dict(os.environ, SOFT_ON):
            ana = self.buyer()
            self.level(ana, 'no_encaja')
            self.prepare(self.accepted_at(ana) + DUE)
            self.assertIsNone(self.last(ana))
            self.assertFalse(self.paid(ana, 'buyer-message'))

    def test_at_most_the_weekly_number_best_buyers_first_and_the_rest_wait_without_a_decision(self):
        # Both accepted before the switch: inviting the second one runs the draft step days ahead, which would already
        # draft the first one.
        with patch.dict(os.environ, BOTH_OFF):
            ana = self.buyer('ana-acme', 'Ana Acme')
            bea = self.buyer('bea-acme', 'Bea Borda')
        self.level(ana, 'probable')  # she accepted first, but Bea is confirmed: Bea goes first
        # No wait, so the step runs in the week the drafts are decided in (decided_at is the real clock).
        with patch.dict(os.environ, dict(SOFT_ON, BUYER_SOFT_FIRST_MESSAGE_WEEKLY='1', BUYER_SOFT_FIRST_MESSAGE_AFTER_DAYS='0')):
            at = timezone.now()
            self.prepare(at)
            self.assertEqual(self.last(bea).state, 'listo')
            self.assertIsNone(self.last(ana))  # waits: no sin_borrador decision, no «borrador» touch, no paid call
            self.assertFalse(self.journey(ana).touches.filter(kind='borrador').exists())
            self.assertFalse(self.paid(ana, 'buyer-message'))
            self.assertEqual(mensajes_comprador.soft_shown(self.account, timezone.now()), 1)
            self.prepare(at + timedelta(days=7))  # the next week
            self.assertEqual(self.last(ana).state, 'listo')
            self.assertEqual(self.last(ana).anchor['tipo'], 'contexto_profesional')


class SoftOnlyTests(SoftBase):
    """BUYER_SOFT_FIRST_MESSAGE_ENABLED with phase 3 off: only the soft message, with the lead."""

    def test_a_buyer_who_accepted_before_the_switch_is_picked_up_and_the_rest_of_phase_3_stays_off(self):
        with patch.dict(os.environ, {'BUYER_SOFT_FIRST_MESSAGE_ENABLED': 'false', 'BUYER_FIRST_MESSAGE_ENABLED': 'false'}):
            ana = self.buyer()
            at = self.accepted_at(ana) + timedelta(days=30)
            self.assertEqual(self.prepare(at), 0)
        with patch.dict(os.environ, SOFT_ONLY):
            self.assertFalse(mensajes_comprador.enabled())
            self.assertEqual(calentamiento.second_touch(self.account), [])  # no extra comment
            self.assertEqual(mensajes_comprador.note_hold([ana], at), set())  # the notes as before
            self.prepare(at)
            draft = self.last(ana)
            self.assertEqual((draft.state, draft.anchor['tipo']), ('listo', 'contexto_profesional'))
            self.assertFalse(BuyerDraft.objects.filter(kind='nota').exists())
            cards = self.cards_of(ana, at - timezone.now() + timedelta(minutes=5))
            self.assertEqual(len(cards), 1)
            self.assertEqual(self.messages_sent(), 0)
        with patch.dict(os.environ, {'BUYER_SOFT_FIRST_MESSAGE_ENABLED': 'false', 'BUYER_FIRST_MESSAGE_ENABLED': 'false'}):
            self.assertEqual(self.cards_of(ana, at - timezone.now() + timedelta(minutes=5)), [])  # off again: hidden

    def test_a_buyer_with_a_fact_to_cite_waits_for_phase_3(self):
        with patch.dict(os.environ, SOFT_ONLY):
            ana = self.answered('ana-acme', 'Ana Acme')
            self.texts[('buyer-message', 'Ana Acme')] = SOFT_TEXT.format(name='Ana')
            self.assertEqual(self.invite(ana).state, 'confirmed')
            ana = self.accepted(ana)
            at = self.accepted_at(ana) + DUE
            self.prepare(at)
            self.assertIsNone(self.last(ana))
            with self.writer(), self.lead():  # the job itself, asked from a stale queue
                result = mensajes_comprador.prepare(self.bot, {'contact': str(ana.pk), 'kind': 'mensaje'})
            self.assertEqual(result['decision'], 'skip')
            self.assertFalse(self.paid(ana, 'buyer-message'))

    def test_without_the_lead_nothing_is_prepared(self):
        with patch.dict(os.environ, SOFT_ONLY):
            ana = self.buyer()
            at = self.accepted_at(ana) + DUE
            with patch.dict(os.environ, {'LEAD_ENABLED': 'false'}):
                from team_backend import autopiloto
                self.assertEqual(autopiloto._buyer_drafts(self.bot, self.account, at), 0)
            self.assertIsNone(self.last(ana))


def person(headline='', bio='', buyer=None, check=None):
    return Contact(display_name='Ana Acme', headline=headline, signals={'bio': bio} if bio else {},
                   classification={'role': 'comprador', 'fit': True, 'buyer': buyer or {}, 'stage_check': check or {}},
                   profile_url='https://www.linkedin.com/in/ana-acme')


class SoftRulesTests(SimpleTestCase):
    def test_the_context_needs_more_than_a_bare_headline(self):
        self.assertIsNone(mensajes_comprador.context_anchor(person()))
        self.assertIsNone(mensajes_comprador.context_anchor(person('CEO')))
        self.assertIsNone(mensajes_comprador.context_anchor(person('Founder & CEO')))
        from team_backend.red import STAGE_NOTHING
        self.assertIsNone(mensajes_comprador.context_anchor(person('Owner', check={'evidence': STAGE_NOTHING})))
        self.assertEqual(mensajes_comprador.context_anchor(person('CEO at Acme Robotics'))['empresa'], 'Acme Robotics')
        self.assertIsNotNone(mensajes_comprador.context_anchor(person('Owner', bio='We run fourteen stores and an online shop.')))
        self.assertIsNotNone(mensajes_comprador.context_anchor(person('Owner of a family HVAC business in Ohio')))

    def test_the_context_carries_what_barrio_keeps_and_its_sources(self):
        fact = mensajes_comprador.context_anchor(person(
            'Owner at Desert Plumbing Co.', bio='Family plumbing company, forty people.',
            buyer={'profile': 'dueno_empresa_tradicional', 'segment': 'servicios_locales', 'basis': 'web',
                   'evidence': 'La fuente muestra la empresa operando con 40 personas.', 'sources': ['https://example.test/desert']},
            check={'evidence': 'La fuente muestra la empresa operando con 40 personas.'}))
        self.assertEqual((fact['id'], fact['tipo'], fact['empresa']), ('h1', 'contexto_profesional', 'Desert Plumbing Co'))
        self.assertEqual(fact['verificacion_web'], ['La fuente muestra la empresa operando con 40 personas.'])
        self.assertEqual(fact['fuentes'], ['https://example.test/desert'])
        self.assertIn('Segmento (estimado por el equipo): servicios locales', fact['texto'])
        self.assertTrue(mensajes_comprador.is_soft([fact]))
        self.assertFalse(mensajes_comprador.is_soft([]))
        self.assertFalse(mensajes_comprador.is_soft([fact, {'tipo': 'senal_de_compra'}]))
        # The classifier's own reading of the profile is not web evidence.
        thin = person('Owner', buyer={'basis': 'perfil', 'evidence': 'Dueño de una empresa.'})
        self.assertIsNone(mensajes_comprador.context_anchor(thin))

    def test_the_soft_rules_one_question_and_no_claim_of_having_read_her(self):
        issues = mensajes_comprador.soft_text_issues
        self.assertEqual(issues('Hi Ana, you run Acme. How does Acme onboard a new client today?'), [])
        self.assertEqual(issues('Hola Ana, diriges Acme. ¿Cómo reciben hoy a un cliente nuevo?'), [])
        self.assertEqual(len(issues('Hi Ana. How is onboarding? And who owns it?')), 1)
        self.assertEqual(len(issues('Hi Ana, you run Acme. Curious about onboarding.')), 1)
        for text in ('Hi Ana, I saw your post on onboarding. How do you do it today?',
                     'Hi Ana, I have been following your work. How do you onboard clients?',
                     'Hola Ana, leí tu publicación sobre onboarding. ¿Cómo lo hacen hoy?',
                     'Hola Ana, vengo siguiendo tu contenido. ¿Cómo lo hacen hoy?'):
            self.assertTrue(any('leyó o siguió' in i for i in issues(text)), text)

    def test_only_a_soft_fact_brings_the_soft_instructions_and_questions(self):
        soft = {'hechos': [{'id': 'h1', 'tipo': 'contexto_profesional'}]}
        cited = {'hechos': [{'id': 'h1', 'tipo': 'comentario_en_su_post'}]}
        self.assertTrue(mensajes_comprador.SOFT_MESSAGE_SYSTEM.startswith('Eres el agente de Relaciones'))
        self.assertNotIn('contexto_profesional', mensajes_comprador.MESSAGE_SYSTEM)
        self.assertEqual(set(lider.dm_questions('contexto')), set(lider.dm_questions('recorrido')))
        self.assertEqual(lider.dm_questions('contexto')['dm_pitch'], lider.dm_questions('recorrido')['dm_pitch'])
        self.assertEqual([c[:3] for c in lider.SOFT_MESSAGE_CHECKS], [c[:3] for c in lider.BUYER_MESSAGE_CHECKS])
        self.assertTrue(mensajes_comprador.is_soft(soft['hechos']))
        self.assertFalse(mensajes_comprador.is_soft(cited['hechos']))

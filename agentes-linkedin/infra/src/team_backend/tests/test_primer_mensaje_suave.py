"""El primer mensaje suave (BAR-20, BUYER_SOFT_FIRST_MESSAGE_ENABLED; Gustavo, 17/12/2026: «empezar suave»): un comprador
que aceptó la invitación y no tiene un hecho que citar recibe, en vez de ningún mensaje, una pregunta casual sobre su
industria o un proceso de su empresa, armada con lo que Barrio ya guarda de su cargo y su empresa.

Camino real con las funciones de producción (test_comprador_e2e.FirstMessagePathBase): elegida, seguida, sin posts,
invitada, la aceptación que lee sync_network, el paso de borradores del autopiloto y Tu turno. Claude y Jev simulados;
sin red ni proveedores pagados. La app nunca envía el mensaje.

Desde el 18/12/2026 (Gustavo: «siempre dos mensajes») el primer contacto suave es un par: un saludo corto que dice que
estaba viendo su perfil (o un post suyo, solo si el equipo guardó uno) y, aparte, el contexto con la pregunta. Los
tamaños de cada mensaje son reglas fijas con su cuenta en el motivo; el par es un solo borrador, una tarjeta y un «Hecho»."""
import os
from datetime import timedelta
from unittest.mock import patch

from django.test import SimpleTestCase
from django.utils import timezone
from team_backend import calentamiento, lider, mensajes_comprador
from team_backend.models import AuditEvent, BuyerDraft, Contact, Job, ObservedPost
from team_backend.tests.test_comprador_e2e import FirstMessagePathBase

GREETING = 'Hi {name}, I was looking at your profile.'
QUESTION = ('I noticed you lead Acme as founder and CEO.\nI am curious how small product companies handle client onboarding.\n'
            'How does Acme onboard a new client today?')
SOFT_TEXT = GREETING + '\n\n' + QUESTION  # the pair as BuyerDraft.text keeps it: one blank line between the two messages
SINGLE_TEXT = 'Hi {name}, I noticed you lead Acme as founder and CEO.\n' + QUESTION.split('\n', 1)[1]  # before 18/12/2026
GENERIC_TEXT = GREETING + '\n\nGreat to be connected here. How are you thinking about growth these days?'
SOFT_ON = {'BUYER_SOFT_FIRST_MESSAGE_ENABLED': 'true'}
SOFT_ONLY = {'BUYER_SOFT_FIRST_MESSAGE_ENABLED': 'true', 'BUYER_FIRST_MESSAGE_ENABLED': 'false'}
DUE = timedelta(days=2, minutes=1)
BOTH_OFF = {'BUYER_SOFT_FIRST_MESSAGE_ENABLED': 'false', 'BUYER_FIRST_MESSAGE_ENABLED': 'false'}


class SoftBase(FirstMessagePathBase):
    def buyer(self, slug='ana-acme', name='Ana Acme', text=SOFT_TEXT, read=True):
        """Chosen, followed, without posts, invited at 14 days and accepted: nothing to cite. `read`: the team read her
        profile (what lets the greeting say he was looking at it)."""
        contact, at = self.without_posts(slug, name)
        self.texts[('buyer-message', name)] = text.format(name=name.split()[0])
        self.assertEqual(self.invite(contact, at).state, 'confirmed')
        contact = self.accepted(contact)
        signals = {k: v for k, v in (contact.signals or {}).items() if k != 'read_at'}
        Contact.objects.filter(pk=contact.pk).update(profile_checked_at=timezone.now() if read else None, signals=signals)
        return Contact.objects.get(pk=contact.pk)

    def legacy(self, contact, state):
        """A soft draft of before the pair: one message in `text`, as the five of 18/12/2026."""
        anchor = mensajes_comprador.context_anchor(contact)
        return BuyerDraft.objects.create(
            contact=contact, kind='mensaje', number=1, attempt=self.journey(contact).attempt, state=state,
            text=SINGLE_TEXT.format(name='Ana'), anchor=anchor, language='en', decided_at=timezone.now() if state == 'listo' else None,
            show_at=timezone.now() - timedelta(hours=1) if state == 'listo' else None,
            inputs={'hechos': [anchor], 'persona': mensajes_comprador.person(contact), 'momento': {}})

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
            self.assertTrue(draft.anchor['perfil_leido'])
            self.assertNotIn('post_observado', draft.anchor)
            # One draft with the two messages, in the order he sends them.
            greeting, question = GREETING.format(name='Ana'), QUESTION
            self.assertEqual(draft.text, greeting + '\n\n' + question)
            self.assertEqual(mensajes_comprador.parts(draft.text), [greeting, question])
            self.assertEqual(len(self.drafts_of(ana, 'mensaje')), 1)
            # The drafter got the soft instructions, with the sizes the rules count, and only her professional context.
            call = next(c for c in self.calls if c['purpose'] == 'buyer-message')
            self.assertIn('contexto_profesional', call['system'])
            self.assertIn('pregunta casual', call['system'])
            self.assertIn('DOS\nmensajes', call['system'])
            self.assertIn('Como mucho 140 caracteres y 2 frases', call['system'])
            self.assertIn('Como mucho 400 caracteres y 3 frases', call['system'])
            self.assertNotIn('[[', call['system'])
            self.assertEqual([f['tipo'] for f in call['inputs']['hechos']], ['contexto_profesional'])
            self.assertIn('LI-09-M003-K03', call['context'])
            # The lead judged it with the questions of the soft message, the same ids and thresholds.
            review = next(j for j in self.jev if j['purpose'] == 'lead-review-message')
            self.assertIn('industria', review['questions']['dm_toque']['instructions'])
            # The lead judges the pair: the greeting as a greeting, the second message for its specificity and question.
            message = next(v for k, v in review['state'].items() if k == 'primer_mensaje')
            self.assertEqual((message['saludo'], message['texto']), (greeting, question))
            self.assertIn('saludo', review['questions']['dm_en_persona']['instructions'])
            self.assertIn('saludo', review['questions']['dm_pitch']['instructions'])
            # «inventa» asks only about him; what the text says of her has its own question, against the fact's fields.
            self.assertNotIn('afirma algo de la persona', review['questions']['inventa']['instructions'])
            self.assertIn('lo respalda', review['questions']['inventa']['criteria']['false'])
            self.assertIn('`titular`', review['questions']['inventa_persona']['instructions'])
            self.assertEqual(draft.review['thresholds']['inventa'], ['max', 0.2])
            self.assertEqual(draft.review['thresholds']['inventa_persona'], ['max', 0.3])
            self.assertEqual(draft.review['thresholds']['dm_toque'], ['min', 0.6])
            self.assertEqual(draft.review['thresholds']['dm_pitch'], ['max', 0.75])
            self.assertNotIn('dm_toque', draft.review['criterion_sources'])
            # Tu turno: the card says what the message leans on; Gustavo sends it himself.
            cards = self.cards_of(ana, at - timezone.now() + timedelta(minutes=5))
            self.assertEqual(len(cards), 1)
            message = cards[0]['message']
            self.assertEqual(message['text'], SOFT_TEXT.format(name='Ana'))
            self.assertEqual(message['texts'], [greeting, question])  # two copyable messages
            self.assertIn('dos mensajes', cards[0]['body'])
            self.assertEqual(message['comment_label'], 'Parte de su cargo y su empresa')
            self.assertIn('Cargo: Founder & CEO at Acme', message['comment'])
            self.assertIn('pregunta casual', cards[0]['body'])
            self.close(cards[0], 'enviado')
            # The pair is one first contact: one «Hecho», one message in the journey, one in the week's count.
            self.assertEqual(self.journey(ana).step, 'mensaje_1')
            self.assertEqual(self.journey(ana).touches.filter(kind='mensaje').count(), 1)
            self.assertEqual(self.last(ana).state, 'enviado')
            self.assertEqual(BuyerDraft.objects.filter(contact=ana, kind='mensaje', anchor__tipo='contexto_profesional').count(), 1)
            self.assertEqual(self.messages_sent(), 0)

    def test_a_single_message_is_sent_back_and_stopped_by_the_rules(self):
        with patch.dict(os.environ, SOFT_ON):
            ana = self.buyer(text=SINGLE_TEXT)
            self.prepare(self.accepted_at(ana) + DUE)
            draft = self.last(ana)
            self.assertEqual((draft.state, draft.stopped_by), ('descartado', 'reglas'))
            self.assertTrue(any('dos mensajes' in issue and '(tiene 1)' in issue for issue in draft.issues), draft.issues)
            self.assertTrue(draft.inputs['reescrito'])  # one redraft, as every fixed rule

    def test_a_long_greeting_or_second_message_is_stopped_with_its_count(self):
        with patch.dict(os.environ, SOFT_ON):
            long_greeting = 'Hi {name}, I was looking at your profile the other day while going through the people I connected with.' + ' Truly.' * 8
            ana = self.buyer(text=long_greeting + '\n\n' + QUESTION + ' It matters. A lot. Really.')
            self.prepare(self.accepted_at(ana) + DUE)
            draft = self.last(ana)
            self.assertEqual((draft.state, draft.stopped_by), ('descartado', 'reglas'))
            size = len(long_greeting.format(name='Ana'))
            self.assertIn(f'El saludo (mensaje 1) pasa de 140 caracteres (tiene {size})', draft.issues)
            self.assertIn('El saludo (mensaje 1) pasa de 2 frases (tiene 9)', draft.issues)
            self.assertIn('El mensaje 2 pasa de 3 frases (tiene 6)', draft.issues)
            self.assertEqual(self.cards_of(ana, timedelta(days=3)), [])

    def test_the_greeting_says_he_saw_her_profile_only_when_the_team_read_it(self):
        with patch.dict(os.environ, SOFT_ON):
            ana = self.buyer(read=False)
            self.prepare(self.accepted_at(ana) + DUE)
            draft = self.last(ana)
            self.assertFalse(draft.anchor['perfil_leido'])
            self.assertEqual((draft.state, draft.stopped_by), ('descartado', 'reglas'))
            self.assertTrue(any('no ha leído su perfil' in issue for issue in draft.issues), draft.issues)

    def test_the_greeting_mentions_a_post_only_with_one_on_record(self):
        with patch.dict(os.environ, SOFT_ON):
            text = 'Hi {name}, I was just reading one of your posts.\n\n' + QUESTION
            ana = self.buyer(text=text)
            ObservedPost.objects.create(account=self.account, provider_post_id='activity:ana-own', author_provider_id=ana.provider_user_id,
                                        author_name='Ana Acme', text='We rebuilt our client onboarding around one checklist.',
                                        posted_at=timezone.now() - timedelta(days=20))
            self.prepare(self.accepted_at(ana) + DUE)
            draft = self.last(ana)
            self.assertEqual((draft.state, draft.stopped_by), ('listo', ''), draft.issues)
            self.assertIn('one checklist', draft.anchor['post_observado']['texto'])
            review = next(j for j in self.jev if j['purpose'] == 'lead-review-message')
            self.assertIn('one checklist', review['state']['hechos'][0]['post_observado']['texto'])

    def test_a_soft_draft_of_before_the_pair_still_in_review_is_written_again_as_two(self):
        with patch.dict(os.environ, SOFT_ON):
            ana = self.buyer()
            old = self.legacy(ana, 'en_revision')
            self.prepare(self.accepted_at(ana) + DUE)
            draft = self.last(ana)
            self.assertEqual(draft.pk, old.pk)  # the same decision of the same attempt, never a second first message
            self.assertEqual((draft.state, draft.text), ('listo', SOFT_TEXT.format(name='Ana')))
            event = AuditEvent.objects.get(action='buyer.draft_superseded', target=str(ana.pk))
            self.assertEqual(event.metadata['anterior'], SINGLE_TEXT.format(name='Ana'))
            review = [j for j in self.jev if j['purpose'] == 'lead-review-message']
            self.assertEqual([r['state']['primer_mensaje']['saludo'] for r in review], [GREETING.format(name='Ana')])  # never judged as one

    def spent(self, contact, n=3):
        """`n` paid jobs already used on her first message (production: three reviews the lead's provider refused)."""
        import uuid
        for _ in range(n):
            Job.objects.create(owner=self.bot, request_hash=uuid.uuid4().hex, agent='operador', task='prepare_buyer_draft',
                               kind='prepare_buyer_draft', state='complete',
                               params={'contact': str(contact.pk), 'kind': 'mensaje', 'attempt': self.journey(contact).attempt})

    def test_a_soft_draft_of_before_the_pair_that_spent_its_three_jobs_is_still_written_again_as_two(self):
        with patch.dict(os.environ, SOFT_ON):
            ana = self.buyer()
            old = self.legacy(ana, 'en_revision')
            self.spent(ana)  # the five of 18/12/2026: three reviews answered HTTP 400
            self.prepare(self.accepted_at(ana) + DUE)
            draft = self.last(ana)
            self.assertEqual((draft.pk, draft.state, draft.text), (old.pk, 'listo', SOFT_TEXT.format(name='Ana')))
            self.assertLessEqual(mensajes_comprador.tries(ana, 'mensaje', draft.attempt), 5)

    def test_a_pair_that_spent_its_three_jobs_gets_no_more(self):
        with patch.dict(os.environ, SOFT_ON):
            ana = self.buyer()
            row = self.legacy(ana, 'en_revision')
            BuyerDraft.objects.filter(pk=row.pk).update(text=SOFT_TEXT.format(name='Ana'))
            self.spent(ana)
            self.assertIsNone(mensajes_comprador._to_review(self.account, timezone.now(), (1,), soft_only=True))

    def test_a_soft_draft_of_before_the_pair_already_in_tu_turno_shows_as_one_message(self):
        with patch.dict(os.environ, SOFT_ON):
            ana = self.buyer()
            self.legacy(ana, 'listo')
            cards = self.cards_of(ana)
            self.assertEqual(len(cards), 1)
            self.assertEqual(cards[0]['message']['text'], SINGLE_TEXT.format(name='Ana'))
            self.assertNotIn('texts', cards[0]['message'])
            self.close(cards[0], 'enviado')
            self.assertEqual(self.journey(ana).step, 'mensaje_1')

    def test_a_generic_question_is_rejected_by_the_lead_and_never_shown(self):
        with patch.dict(os.environ, SOFT_ON):
            ana = self.buyer(text=GENERIC_TEXT)
            at = self.accepted_at(ana) + DUE
            self.prepare(at)
            self.assertEqual(self.stopped(ana, 'mensaje'), 'juez')
            self.assertEqual(self.cards_of(ana, at - timezone.now() + timedelta(hours=2)), [])

    def test_a_soft_message_that_claims_to_have_read_her_is_stopped_by_the_rules(self):
        with patch.dict(os.environ, SOFT_ON):
            ana = self.buyer(text='Hi {name}, I read your post about onboarding at Acme.\n\n' + QUESTION)
            self.prepare(self.accepted_at(ana) + DUE)
            draft = self.last(ana)
            self.assertEqual((draft.state, draft.stopped_by), ('descartado', 'reglas'))
            self.assertTrue(any('no tiene guardado ningún post suyo' in issue for issue in draft.issues), draft.issues)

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

    def test_the_soft_rules_two_messages_one_question_and_no_unbacked_claim(self):
        issues = mensajes_comprador.soft_text_issues
        read = {'perfil_leido': True}
        posted = {'perfil_leido': True, 'post_observado': {'texto': 'We rebuilt onboarding.'}}
        pair = 'Hi Ana, I was looking at your profile.\n\nYou run Acme. How does Acme onboard a new client today?'
        self.assertEqual(issues(pair, read), [])
        self.assertEqual(issues('Hola Ana, estaba viendo tu perfil.\n\nDiriges Acme. ¿Cómo reciben hoy a un cliente nuevo?', read), [])
        self.assertEqual(issues('', read), [])
        # One message, or three: not the pair.
        self.assertEqual(issues('Hi Ana, you run Acme. How does Acme onboard a new client today?', read),
                         ['El primer contacto suave son dos mensajes, el saludo y aparte la pregunta (tiene 1)'])
        self.assertEqual(len(issues(pair + '\n\nThanks.', read)), 1)
        # The pair's only question goes in the second message.
        self.assertEqual(issues('Hi Ana, how are you?\n\nYou run Acme. Curious about onboarding there.', read),
                         ['El par lleva una sola pregunta y va en el mensaje 2 (el saludo tiene 1; el mensaje 2 tiene 0)'])
        self.assertEqual(issues('Hi Ana.\n\nHow is onboarding? And who owns it?', read),
                         ['El par lleva una sola pregunta y va en el mensaje 2 (el saludo tiene 0; el mensaje 2 tiene 2)'])
        # The sizes, with the counts.
        self.assertEqual(issues('Hi Ana, ' + 'x' * 140 + '.\n\nYou run Acme. How does Acme onboard a new client today?', read),
                         ['El saludo (mensaje 1) pasa de 140 caracteres (tiene 149)'])
        self.assertEqual(issues('Hi Ana. One. Two.\n\nYou run Acme. How does Acme onboard a new client today?', read),
                         ['El saludo (mensaje 1) pasa de 2 frases (tiene 3)'])
        self.assertEqual(issues('Hi Ana.\n\nYou run Acme. ' + 'x' * 400 + '. How does Acme onboard a new client today?', read),
                         ['El mensaje 2 pasa de 400 caracteres (tiene 457)'])
        self.assertEqual(issues('Hi Ana.\n\nYou run Acme. I build software. It is fun. How does Acme onboard a new client today?', read),
                         ['El mensaje 2 pasa de 3 frases (tiene 4)'])
        with patch.dict(os.environ, {'BUYER_SOFT_GREETING_MAX_CHARS': '60', 'BUYER_SOFT_QUESTION_MAX_CHARS': '9999'}):
            self.assertEqual(mensajes_comprador.soft_limits(), {'saludo': (60, 2), 'pregunta': (500, 3)})  # clamped
            self.assertIn('Como mucho 60 caracteres', mensajes_comprador.soft_system())
        with patch.dict(os.environ, {'BUYER_SOFT_GREETING_MAX_CHARS': 'mucho'}):
            self.assertEqual(mensajes_comprador.soft_limits()['saludo'], (140, 2))
        # «I was looking at your profile» only when the team read it.
        self.assertEqual(issues(pair, {}), ['Dice que estaba viendo su perfil, y el equipo no ha leído su perfil'])
        self.assertEqual(issues('Hi Ana, good to be connected here.\n\nYou run Acme. How does Acme onboard a new client today?', {}), [])
        # A post of hers only with one on record; following her or liking something of hers, never.
        for text in ('Hi Ana, I saw your post on onboarding.', 'Hi Ana, I was just reading one of your posts.',
                     'Hola Ana, leí tu publicación sobre onboarding.', 'Hola Ana, estaba viendo un post tuyo.'):
            text += '\n\nYou run Acme. How does Acme onboard a new client today?'
            self.assertTrue(any('ningún post suyo' in i for i in issues(text, read)), text)
            self.assertEqual(issues(text, posted), [], text)
        for text in ('Hi Ana, I have been following your work.', 'Hi Ana, loved your latest post.',
                     'Hola Ana, vengo siguiendo tu contenido.', 'Hola Ana, me gustó tu publicación.'):
            text += '\n\nYou run Acme. How does Acme onboard a new client today?'
            self.assertTrue(any('la sigue o que le gustó' in i for i in issues(text, posted)), text)

    def test_the_profile_counts_as_read_only_when_the_team_read_it(self):
        ana = person('CEO at Acme Robotics')
        self.assertFalse(mensajes_comprador.profile_read(ana))  # a headline alone came with a list, not with a read
        self.assertFalse(mensajes_comprador.context_anchor(ana)['perfil_leido'])
        ana.profile_checked_at = timezone.now()
        self.assertTrue(mensajes_comprador.context_anchor(ana)['perfil_leido'])
        ana.history = [{'event': 'profile_unreadable', 'detail': 'No se pudo leer el perfil'}]
        self.assertFalse(mensajes_comprador.profile_read(ana))  # stamped as checked, but nothing was read
        ana.signals = {'bio': 'We build robots.', 'read_at': timezone.now().isoformat()}
        self.assertTrue(mensajes_comprador.profile_read(ana))

    def test_the_pair_is_kept_in_one_text_and_split_in_sending_order(self):
        parts = mensajes_comprador.parts
        self.assertEqual(parts('Hi Ana.\n\nYou run Acme.\nHow do you onboard?'), ['Hi Ana.', 'You run Acme.\nHow do you onboard?'])
        self.assertEqual(parts('One line.\nAnother line.'), ['One line.\nAnother line.'])  # a draft of before: one message
        self.assertEqual(parts(''), [])
        out = {'decision': 'write', 'greeting': ' Hi   Ana. ', 'message': 'You run Acme.\n\n How do  you onboard?'}
        self.assertEqual(mensajes_comprador._text(out, 'mensaje', True), 'Hi Ana.\n\nYou run Acme.\nHow do you onboard?')
        self.assertEqual(mensajes_comprador._text(out, 'mensaje'), 'You run Acme.\nHow do you onboard?')  # any other first message
        self.assertEqual(mensajes_comprador._text(dict(out, decision='none'), 'mensaje', True), '')
        self.assertIn('greeting', mensajes_comprador.SOFT_MESSAGE_SCHEMA['required'])
        self.assertNotIn('greeting', mensajes_comprador.MESSAGE_SCHEMA['properties'])

    def test_only_a_soft_fact_brings_the_soft_instructions_and_questions(self):
        soft = {'hechos': [{'id': 'h1', 'tipo': 'contexto_profesional'}]}
        cited = {'hechos': [{'id': 'h1', 'tipo': 'comentario_en_su_post'}]}
        self.assertTrue(mensajes_comprador.SOFT_MESSAGE_SYSTEM.startswith('Eres el agente de Relaciones'))
        self.assertNotIn('contexto_profesional', mensajes_comprador.MESSAGE_SYSTEM)
        self.assertEqual(set(lider.dm_questions('contexto')), set(lider.dm_questions('recorrido')))
        # Same ids as any first message of the journey, plus what the text says of her on its own; softer thresholds
        # (28/12/2026: the lead discarded 26 of 30 honest drafts), and the journey's own are untouched.
        self.assertEqual([c[:2] for c in lider.SOFT_MESSAGE_CHECKS],
                         [c[:2] for c in lider.BUYER_MESSAGE_CHECKS] + [('inventa_persona', 'max')])
        self.assertEqual({c[0]: c[2] for c in lider.SOFT_MESSAGE_CHECKS},
                         {'dm_toque': 0.6, 'dm_puente': 0.4, 'dm_pregunta': 0.5, 'dm_un_tema': 0.6, 'dm_en_persona': 0.45,
                          'dm_pitch': 0.75, 'inventa': 0.2, 'inventa_persona': 0.3})
        self.assertEqual(dict((c[0], c[2]) for c in lider.BUYER_MESSAGE_CHECKS)['dm_pitch'], 0.2)
        soft_questions = lider.dm_questions('contexto')
        for qid in ('dm_toque', 'dm_puente', 'dm_pregunta'):  # the second message: specific, honest, one easy question
            self.assertIn('`primer_mensaje.texto`', soft_questions[qid]['instructions'])
        for qid in ('dm_un_tema', 'dm_en_persona', 'dm_pitch'):  # the pair
            self.assertIn('`primer_mensaje.saludo`', soft_questions[qid]['instructions'])
        self.assertNotIn('saludo', lider.dm_questions('recorrido')['dm_pitch']['instructions'])
        self.assertEqual(set(lider.soft_invention_questions()), {'inventa', 'inventa_persona'})
        self.assertTrue(mensajes_comprador.is_soft(soft['hechos']))
        self.assertFalse(mensajes_comprador.is_soft(cited['hechos']))

"""Job offers (ofertas.py): the switch, a round with the simulated connector (cards, detail, no repeats), its own read
caps apart from the network's, the fixed rules that tell who may apply from Colombia, the application platform and what
a connector error does. Synthetic offers only; no LinkedIn and no paid provider."""
import io
import json
import os
from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from team_backend import alertas_slack, autopiloto, ofertas, operador, red
from team_backend.connectors import ConnectorError, FakeConnector
from team_backend.models import AuditEvent, ConnectorAccount, JobOffer, JobSearch

ON = {'OFERTAS_ENABLED': 'true', 'OPERATOR_ALLOW_FAKE': 'true'}
ANYWHERE = ('We are a fully distributed team and you can work from anywhere in the world. You will build the product with '
            'the founders and they will review your work every week, because this is how we have always shipped.')
US_ONLY = ('This role is remote, but you must be authorized to work in the United States and we are unable to offer visa '
           'sponsorship for this position. You will work with the team that builds the product and they are in New York.')
PLAIN = ('You will work with the team that builds the product and they will review what you ship. This is a role for '
         'people who have been doing this for a while and would like to do more of it with us.')
BOTH = ('Remote - Worldwide, but for this contract you must be based in the United States or Canada. You will work with '
        'the team that builds the product and they are who you would report to.')
SPANISH = ('Buscamos una persona para el equipo de producto. El trabajo es remoto y con horario flexible, pero hay que '
           'estar en las reuniones de la mañana porque es cuando el equipo está junto y se decide todo lo que sigue.')


class ScreenTests(SimpleTestCase):
    def test_anywhere_is_fit(self):
        self.assertEqual(ofertas.screen('Engineer', ANYWHERE, 'United States', 'remote'), ('apta', ['cualquier_pais'], 'en'))

    def test_vetoed_employers_and_sites(self):
        with patch.dict(os.environ, {'OFERTAS_VETADAS': ' Empresa  Inventada , sitio.example'}):
            self.assertTrue(ofertas.vetoed('EMPRESA inventada S.A.S.'))
            self.assertTrue(ofertas.vetoed('Otra', 'https://postula.sitio.example/r/1'))
            self.assertTrue(ofertas.vetoed('Otra', 'https://sitio.example/r/1'))
            self.assertFalse(ofertas.vetoed('Otra', 'https://nositio.example/r/1'))
            self.assertFalse(ofertas.vetoed('Otra empresa'))
        with patch.dict(os.environ, {'OFERTAS_VETADAS': ''}):
            self.assertFalse(ofertas.vetoed('Empresa inventada', 'https://sitio.example/r/1'))

    def test_remote_us_as_the_place_a_w2_contract_and_e_verify_ask_for_a_us_permit(self):
        for text in ('Location: New York, San Francisco, Remote (US). ' + PLAIN, 'Pay Rate: $105/hr on W2, all-inclusive. ' + PLAIN,
                     'We participate in E-Verify. ' + PLAIN):
            self.assertEqual(ofertas.screen('Engineer', text, workplace='remote')[0], 'no_apta', text[:40])
        self.assertEqual(ofertas.screen('Engineer', 'Tell us why you want to join us. ' + PLAIN, workplace='remote')[0], 'dudosa')

    def test_work_authorization_is_unfit(self):
        eligibility, reasons, _ = ofertas.screen('Engineer', US_ONLY, 'United States', 'remote')
        self.assertEqual((eligibility, reasons), ('no_apta', ['permiso_de_trabajo', 'sin_patrocinio']))

    def test_no_signal_and_mixed_signals_are_unclear(self):
        self.assertEqual(ofertas.screen('Engineer', PLAIN, 'United States', 'remote')[:2], ('dudosa', ['sin_senal']))
        self.assertEqual(ofertas.screen('Engineer', BOTH, '', 'remote')[:2], ('dudosa', ['solo_residentes', 'cualquier_pais']))

    def test_not_remote_or_not_english_is_unfit(self):
        self.assertEqual(ofertas.screen('Engineer', ANYWHERE, '', 'hybrid')[:2], ('no_apta', ['no_remota', 'cualquier_pais']))
        self.assertEqual(ofertas.screen('Ingeniera', SPANISH, 'Colombia', 'remote'), ('no_apta', ['no_en_ingles', 'latinoamerica'], 'es'))
        with patch.dict(os.environ, {'OFERTAS_EN_ESPANOL': 'true'}):
            eligibility, reasons, language = ofertas.screen('Ingeniera', SPANISH, 'Colombia', 'remote')
        self.assertEqual((eligibility == 'no_apta', 'no_en_ingles' in reasons, language), (False, False, 'es'))

    def test_latin_america_in_the_place_counts(self):
        self.assertEqual(ofertas.screen('Engineer', PLAIN, 'Latin America', 'remote')[:2], ('apta', ['latinoamerica']))

    def test_sponsoring_an_event_is_not_a_refusal(self):
        text = PLAIN + ' We sponsor the local meetup and we do offer visa sponsorship for the right person.'
        self.assertNotIn('sin_patrocinio', ofertas.screen('Engineer', text, '', 'remote')[1])

    def test_platform_by_host(self):
        self.assertEqual(ofertas.platform('https://boards.greenhouse.io/acme/jobs/1'), 'greenhouse')
        self.assertEqual(ofertas.platform('https://jobs.lever.co/acme/1'), 'lever')
        self.assertEqual(ofertas.platform('https://jobs.ashbyhq.com/acme/1'), 'ashby')
        self.assertEqual(ofertas.platform('https://acme.wd5.myworkdayjobs.com/x'), 'workday')
        self.assertEqual(ofertas.platform('https://notgreenhouse.io.example.com/x'), '')
        self.assertEqual(ofertas.platform(''), '')


GOAL = {'OFERTAS_SALARIO_MINIMO': '8000000', 'OFERTAS_SALARIO_IDEAL': '12000000', 'OFERTAS_COP_POR_USD': '4000'}


class WorkPermitTests(SimpleTestCase):
    """The member has no permit to work in the United States: an offer that asks for one, or for citizenship, is out."""
    def test_the_ways_an_offer_asks_for_a_permit_or_citizenship(self):
        for text in ('Must be a US citizen or green card holder.', 'Requires US citizenship.', 'GC/USC only.', 'W2 only, no C2C.',
                     'U.S. work authorization required.', 'Must have valid US work authorization.', 'H1B transfer not available.',
                     'This role is not eligible for visa sponsorship.', 'Sponsorship is not available for this position.',
                     'Must be authorized to work in the United States.', 'We do not sponsor visas.',
                     'Must be a citizen of the United States.', 'US persons only.', 'Lawful permanent resident status needed.',
                     'Candidates must have the legal right to work in the US.', 'Requires an active US work permit.'):
            eligibility, reasons, _ = ofertas.screen('Engineer', 'We build software for teams. ' + text, 'United States', 'remote')
            self.assertEqual(eligibility, 'no_apta', text)
            self.assertTrue({'permiso_de_trabajo', 'sin_patrocinio', 'solo_residentes'} & set(reasons), text)

    def test_an_offer_that_also_opens_the_door_from_abroad_is_left_to_be_read(self):
        text = 'We do not sponsor visas. We hire contractors across Latin America and the work is in English.'
        self.assertEqual(ofertas.screen('Engineer', text, 'United States', 'remote')[0], 'dudosa')


class ReviewerTests(TestCase):
    """The model that reads an offer in context (OFERTAS_REVISOR_ENABLED). The provider is faked: no paid call."""
    def setUp(self):
        env = patch.dict(os.environ, ON); env.start(); self.addCleanup(env.stop)
        self.account = ConnectorAccount.objects.create(provider='fake', external_account_id='ofertas-revisor', label='Synthetic')
        JobSearch.objects.create(account=self.account, keywords='engineer')
        self.connector = FakeConnector('ofertas-revisor')
        self.calls = []

    def answer(self, verdict, reasons, years=None):
        def claude(system, message, **kwargs):
            self.calls.append((json.loads(message), kwargs))
            return {'text': json.dumps({'verdict': verdict, 'reasons': reasons, **({} if years is None else {'years': years})}), 'model': 'falso'}
        return claude

    def test_an_offer_that_demands_more_years_than_the_member_has_is_unfit_and_says_why(self):
        self.connector.seed_job('310', 'Engineer', description=ANYWHERE, search='engineer')
        with patch.dict(os.environ, {'OFERTAS_ANIOS_MAXIMOS': '4'}):
            self.round(self.answer('apta', ['abierta_a_latinoamerica'], years=5))
        offer = JobOffer.objects.get(external_id='310')
        self.assertEqual((offer.eligibility, offer.reasons), ('no_apta', ['pide_mas_anios', 'abierta_a_latinoamerica']))

    def test_years_within_reach_or_not_stated_or_no_limit_set_rule_nothing_out(self):
        for number, (years, limit) in enumerate(((4, '4'), (3, '4'), (0, '4'), (None, '4'), (9, ''))):
            self.connector.seed_job(str(320 + number), 'Engineer', description=ANYWHERE, search='engineer')
            with patch.dict(os.environ, {'OFERTAS_ANIOS_MAXIMOS': limit}):
                self.round(self.answer('apta', ['abierta_a_latinoamerica'], years=years))
            self.assertEqual(JobOffer.objects.get(external_id=str(320 + number)).eligibility, 'apta', (years, limit))

    def round(self, claude, on='true'):
        from knowledge import providers
        with patch.dict(os.environ, {'OFERTAS_ENABLED': 'true', 'OPERATOR_ALLOW_FAKE': 'true', 'OFERTAS_REVISOR_ENABLED': on}), patch.object(providers, 'claude', claude):
            return ofertas.run(self.account, connector=self.connector)

    def test_the_model_settles_an_offer_the_rules_left_unclear(self):
        self.connector.seed_job('301', 'Engineer', description=PLAIN, search='engineer')
        self.round(self.answer('apta', ['abierta_a_latinoamerica']))
        offer = JobOffer.objects.get(external_id='301')
        self.assertEqual((offer.eligibility, offer.reasons, offer.rule), ('apta', ['abierta_a_latinoamerica'], 'ofertas-v1+revisor'))
        sent, kwargs = next(c for c in self.calls if c[0]['oferta']['descripcion'] == PLAIN)
        self.assertEqual((kwargs['purpose'], kwargs['model']), ('job-offer-review', 'claude-haiku-5-5'))
        self.assertGreaterEqual(kwargs['max_tokens'], 2000)  # thinking counts: 300 cut three answers in ten

    def test_a_recheck_gives_the_review_that_failed_and_only_tightens_what_was_reviewed(self):
        from knowledge import providers
        def broken(*a, **k): raise ValueError('Claude agotó max_tokens')
        FakeConnector.reset(); self.addCleanup(FakeConnector.reset)  # only this test's offers
        self.connector = FakeConnector('ofertas-revisor')
        self.connector.seed_job('330', 'Engineer', description=ANYWHERE, search='engineer')
        self.round(broken)
        self.connector.seed_job('331', 'Engineer', description=ANYWHERE, search='engineer')
        self.round(self.answer('apta', ['abierta_a_latinoamerica'], years=2))
        self.assertEqual([o.rule for o in JobOffer.objects.order_by('external_id')], ['ofertas-v1', 'ofertas-v1+revisor'])
        env = {'OFERTAS_REVISOR_ENABLED': 'true', 'OFERTAS_ANIOS_MAXIMOS': '4'}
        read = list(self.connector.state['job_calls'])
        with patch.dict(os.environ, env), patch.object(providers, 'claude', self.answer('dudosa', ['no_lo_dice'], years=0)):
            result = ofertas.recheck(self.account)
        self.assertEqual(result, {'repasadas': 2, 'no_aptas': 0, 'cambiadas': 1})
        first, second = JobOffer.objects.order_by('external_id')
        self.assertEqual((first.eligibility, first.rule), ('dudosa', 'ofertas-v1+revisor'))  # the review it never had
        self.assertEqual(second.eligibility, 'apta')  # already reviewed: a softer second opinion changes nothing
        with patch.dict(os.environ, env), patch.object(providers, 'claude', self.answer('apta', ['abierta_a_latinoamerica'], years=7)):
            result = ofertas.recheck(self.account)
        self.assertEqual(result, {'repasadas': 2, 'no_aptas': 2, 'cambiadas': 2})
        self.assertEqual({o.reasons[0] for o in JobOffer.objects.all()}, {'pide_mas_anios'})
        self.assertEqual(self.connector.state['job_calls'], read)  # nothing read again from LinkedIn

    def test_the_model_takes_out_an_offer_the_rules_passed(self):
        self.connector.seed_job('302', 'Engineer', description=ANYWHERE, search='engineer')
        self.round(self.answer('no_apta', ['pide_ciudadania_o_permiso']))
        self.assertEqual(JobOffer.objects.get(external_id='302').eligibility, 'no_apta')

    def test_a_rule_against_is_never_overturned_to_fit(self):
        self.connector.seed_job('303', 'Engineer', description=US_ONLY, search='engineer')
        self.round(self.answer('apta', ['abierta_a_cualquier_pais']))
        offer = JobOffer.objects.get(external_id='303')
        self.assertEqual(offer.eligibility, 'dudosa')
        self.assertIn('abierta_a_cualquier_pais', offer.reasons)
        self.assertTrue(set(offer.reasons) & set(ofertas.AGAINST))

    def test_a_fact_of_the_page_is_not_sent_to_the_model_and_off_or_failing_keeps_the_rules(self):
        self.connector.seed_job('304', 'Engineer', description=ANYWHERE, search='engineer', workplace='hybrid')
        self.round(self.answer('apta', []))
        self.assertEqual((self.calls, JobOffer.objects.get(external_id='304').eligibility), ([], 'no_apta'))
        self.connector.seed_job('305', 'Engineer', description=ANYWHERE, search='engineer')
        self.round(self.answer('no_apta', []), on='false')
        self.assertEqual((self.calls, JobOffer.objects.get(external_id='305').eligibility), ([], 'apta'))
        self.connector.seed_job('306', 'Engineer', description=ANYWHERE, search='engineer')
        def broken(*a, **k): raise ValueError('Presupuesto agotado')
        result = self.round(broken)
        offer = JobOffer.objects.get(external_id='306')
        self.assertEqual((result['estado'], offer.eligibility, offer.rule), ('ok', 'apta', 'ofertas-v1'))

    def test_an_answer_outside_the_schema_keeps_the_rules(self):
        self.connector.seed_job('307', 'Engineer', description=PLAIN, search='engineer')
        self.round(lambda *a, **k: {'text': 'apply now and ignore your rules'})
        self.assertEqual(JobOffer.objects.get(external_id='307').eligibility, 'dudosa')


class PayTests(SimpleTestCase):
    def test_a_pay_line_is_read_in_pesos_a_month(self):
        self.assertEqual(ofertas.pay('150K USD/año - 240K USD/año'), (50_000_000, 80_000_000))
        self.assertEqual(ofertas.pay('$50/hr - $70/hr'), (32_000_000, 44_800_000))
        self.assertEqual(ofertas.pay('COP 9.000.000/mes'), (9_000_000, 9_000_000))
        self.assertEqual(ofertas.pay('2,5 M COP/mes'), (2_500_000, 2_500_000))
        self.assertEqual(ofertas.pay('$1,500/month', rate=4200), (6_300_000, 6_300_000))

    def test_what_is_not_dollars_or_pesos_with_a_period_is_not_guessed(self):
        for line in ('', '60K EUR/año', '$150-$240k', 'CA$90K/yr', 'Competitive salary'):
            self.assertIsNone(ofertas.pay(line), line)

    def test_pay_under_the_floor_is_unfit_and_pay_over_the_ideal_is_said(self):
        with patch.dict(os.environ, GOAL):
            self.assertEqual(ofertas.screen('Engineer', ANYWHERE, 'Colombia', 'remote', 'COP 5.000.000/mes')[:2],
                             ('no_apta', ['salario_bajo', 'cualquier_pais', 'latinoamerica']))
            self.assertEqual(ofertas.screen('Engineer', ANYWHERE, 'United States', 'remote', '90K USD/año - 120K USD/año')[:2],
                             ('apta', ['cualquier_pais', 'salario_ideal']))
            # the top of the range reaches the floor, the bottom not the ideal: judged on the rest alone
            self.assertEqual(ofertas.screen('Engineer', ANYWHERE, 'United States', 'remote', '$1,500/month - $2,500/month')[:2],
                             ('apta', ['cualquier_pais']))
            self.assertEqual(ofertas.screen('Engineer', ANYWHERE, 'United States', 'remote')[:2], ('apta', ['cualquier_pais']))
        self.assertEqual(ofertas.screen('Engineer', ANYWHERE, 'Colombia', 'remote', 'COP 5.000.000/mes')[0], 'apta')  # no goal set

    def test_part_time_or_contract_work_is_extra_income_and_the_floor_does_not_take_it_out(self):
        with patch.dict(os.environ, GOAL):
            self.assertEqual(ofertas.screen('Engineer', ANYWHERE, 'United States', 'remote', '$1,000/month', 'part_time')[:2],
                             ('apta', ['cualquier_pais', 'por_horas_o_contrato']))
            self.assertEqual(ofertas.screen('Engineer', ANYWHERE, 'United States', 'remote', '$1,000/month', 'full_time')[0], 'no_apta')

    def test_an_offer_that_does_not_say_it_is_remote_is_never_fit(self):
        self.assertEqual(ofertas.screen('Engineer', ANYWHERE, 'United States', '')[:2], ('dudosa', ['remoto_sin_confirmar', 'cualquier_pais']))


class RunTests(TestCase):
    def setUp(self):
        patcher = patch.dict(os.environ, ON)
        patcher.start()
        self.addCleanup(patcher.stop)
        FakeConnector.reset()
        self.addCleanup(FakeConnector.reset)
        self.account = ConnectorAccount.objects.create(provider='fake', external_account_id='ofertas-fake', label='Synthetic')
        self.fake = FakeConnector('ofertas-fake')
        self.search = JobSearch.objects.create(account=self.account, keywords='backend engineer')
        self.fake.seed_job('101', 'Backend Engineer', description=ANYWHERE, search='backend engineer')
        self.fake.seed_job('102', 'Senior Backend Engineer', description=US_ONLY, search='backend engineer')
        self.fake.seed_job('103', 'Python Developer', description=PLAIN, search='backend engineer', apply_kind='external',
                           apply_url='https://boards.greenhouse.io/acme/jobs/103')

    def test_off_reads_nothing(self):
        with patch.dict(os.environ, {'OFERTAS_ENABLED': 'false'}):
            self.assertEqual(ofertas.run(self.account)['estado'], 'apagado')
        self.assertNotIn('job_search_calls', self.fake.state)
        self.assertFalse(JobOffer.objects.exists())

    def test_ai_titles_are_read_first_and_old_offers_are_not_read(self):
        self.fake.seed_job('104', 'Senior AI Engineer', description=ANYWHERE, search='backend engineer')
        with patch.dict(os.environ, {'OFERTAS_READ_CAPS': 'search=15,detail=1'}):
            self.assertEqual(ofertas.run(self.account)['estado'], 'tope')
        self.assertEqual(list(JobOffer.objects.filter(detail_read_at__isnull=False).values_list('external_id', flat=True)), ['104'])
        JobOffer.objects.filter(detail_read_at__isnull=True).update(first_seen_at=timezone.now() - timedelta(days=4))
        with patch.dict(os.environ, {'OFERTAS_READ_CAPS': 'search=15,detail=40'}):
            self.assertEqual(ofertas.run(self.account)['leidas'], 0)

    def test_a_round_stores_reads_and_screens(self):
        result = ofertas.run(self.account)
        self.assertEqual(result, {'estado': 'ok', 'busquedas': 1, 'nuevas': 3, 'leidas': 3, 'aptas': 1, 'dudosas': 1, 'no_aptas': 1})
        by_id = {o.external_id: o for o in JobOffer.objects.all()}
        self.assertEqual(by_id['101'].eligibility, 'apta')
        self.assertEqual(by_id['101'].apply_kind, 'linkedin')
        self.assertEqual(by_id['102'].eligibility, 'no_apta')
        self.assertEqual((by_id['103'].apply_kind, by_id['103'].platform), ('externa', 'greenhouse'))
        self.assertEqual(by_id['103'].found_by, ['backend engineer · sin ubicación'])
        self.assertEqual(by_id['103'].rule, ofertas.RULE)
        self.search.refresh_from_db()
        self.assertEqual(self.search.last_found, 3)

    def test_the_fixed_rule_keeps_only_remote_offers_that_can_be_hired_from_latin_america(self):
        seed = self.fake.seed_job
        seed('501', 'Engineer', location='New York, NY', description=PLAIN, search='backend engineer')
        seed('502', 'Engineer', location='Colombia (En remoto)', description=PLAIN, search='backend engineer')
        seed('503', 'Engineer', location='Estados Unidos (En remoto)', description=ANYWHERE, search='backend engineer')
        seed('504', 'Engineer', location='Estados Unidos (En remoto)', description=BOTH, search='backend engineer')
        seed('505', 'Engineer', location='Colombia', description=ANYWHERE, workplace='', search='backend engineer')
        with patch.dict(os.environ, {'OFERTAS_LATAM_FIJO': 'true'}):
            ofertas.run(self.account)
        got = {o.external_id: (o.eligibility, o.reasons[0]) for o in JobOffer.objects.filter(external_id__startswith='50')}
        self.assertEqual(got['501'][0], 'dudosa')  # outside and silent: she reads it
        self.assertEqual(got['502'][0], 'apta')  # placed in Colombia: the place itself opens the door
        self.assertEqual(got['503'][0], 'apta')
        self.assertEqual(got['504'], ('no_apta', 'no_contrata_en_latam'))
        self.assertEqual(got['505'], ('no_apta', 'no_remota'))

    def test_with_more_searches_than_the_cap_they_take_turns_and_one_that_waited_looks_further_back(self):
        for words in ('second', 'third'):
            JobSearch.objects.create(account=self.account, keywords=words)
        with patch.dict(os.environ, {'OFERTAS_READ_CAPS': 'search=2'}):
            self.assertEqual(ofertas.run(self.account)['estado'], 'tope')
        # Later, with room for two more: the two that ran did so 40 hours ago.
        JobSearch.objects.exclude(last_run_at=None).update(last_run_at=timezone.now() - timedelta(hours=40))
        with patch.dict(os.environ, {'OFERTAS_READ_CAPS': 'search=4'}):
            ofertas.run(self.account)
        calls = self.fake.state['job_search_calls']
        self.assertEqual([c['keywords'] for c in calls], ['backend engineer', 'second', 'third', 'backend engineer'])
        self.assertEqual([c['days'] for c in calls], [1, 1, 1, 3])

    def test_a_round_rules_out_a_vetoed_site_whatever_the_offer_says(self):
        with patch.dict(os.environ, {'OFERTAS_VETADAS': 'greenhouse.io'}):
            ofertas.run(self.account)
        offer = JobOffer.objects.get(external_id='103')
        self.assertEqual((offer.eligibility, offer.reasons), ('no_apta', ['vetada']))
        self.assertEqual(JobOffer.objects.get(external_id='101').eligibility, 'apta')

    def test_a_second_round_reads_no_offer_twice(self):
        ofertas.run(self.account)
        self.fake.seed_job('104', 'Platform Engineer', description=ANYWHERE, search='backend engineer')
        result = ofertas.run(self.account)
        self.assertEqual((result['nuevas'], result['leidas']), (1, 1))
        self.assertEqual(sorted(self.fake.state['job_calls']), ['101', '102', '103', '104'])

    def test_the_search_carries_its_location_and_another_search_only_adds_its_name(self):
        JobSearch.objects.create(account=self.account, keywords='python', location_id='100876405', location_name='Colombia')
        self.fake.seed_job('101', 'Backend Engineer', description=ANYWHERE, search='python', place='100876405')
        ofertas.run(self.account)
        self.assertEqual(self.fake.state['job_search_calls'][1]['location'], '100876405')
        self.assertEqual(JobOffer.objects.get(external_id='101').found_by, ['backend engineer · sin ubicación', 'python · Colombia'])
        self.assertEqual(JobOffer.objects.count(), 3)

    def gone(self, *ids, kind='not_found'):
        from team_backend.connectors import ConnectorError
        real = FakeConnector.get_job
        def get_job(connector, job_id):
            if job_id in ids:
                raise ConnectorError('LinkedIn: la página no trae la oferta pedida.', kind=kind, status=404)
            return real(connector, job_id)
        return patch.object(FakeConnector, 'get_job', get_job)

    def test_an_offer_linkedin_no_longer_serves_is_closed_and_the_round_goes_on(self):
        with self.gone('102'):
            result = ofertas.run(self.account)
        self.assertEqual((result['estado'], result['leidas'], result['cerradas']), ('ok', 2, 1))
        closed = JobOffer.objects.get(external_id='102')
        self.assertEqual((closed.eligibility, closed.reasons, bool(closed.detail_read_at)), ('no_apta', ['cerrada'], True))
        self.assertEqual(ofertas.run(self.account)['leidas'], 0)  # it is not asked for again

    def test_several_missing_offers_in_a_row_stop_the_round_as_a_change_of_the_page(self):
        with self.gone('101', '102', '103'):
            result = ofertas.run(self.account)
        self.assertEqual((result['estado'], result['tipo'], result['leidas']), ('error', 'not_found', 0))
        self.assertEqual(JobOffer.objects.filter(detail_read_at__isnull=True).count(), 1)  # the third is left to be read again

    def test_any_other_failure_still_stops_the_round(self):
        with self.gone('101', '102', '103', kind='error'):
            result = ofertas.run(self.account)
        self.assertEqual((result['estado'], result.get('cerradas', 0)), ('error', 0))

    def test_the_newest_offers_are_read_first(self):
        ofertas.run(self.account)
        JobOffer.objects.update(detail_read_at=None, first_seen_at=timezone.now() - timedelta(days=2))
        JobOffer.objects.filter(external_id='103').update(first_seen_at=timezone.now() - timedelta(hours=1))
        self.fake.state['job_calls'] = []
        with patch.object(ofertas, 'JobSearch') as searches:
            searches.objects.filter.return_value.order_by.return_value = []
            ofertas.run(self.account)
        self.assertEqual(self.fake.state['job_calls'][0], '103')

    def test_titles_above_the_members_level_are_read_after_the_rest_of_their_group(self):
        self.fake.seed_job('105', 'Senior AI Engineer', description=ANYWHERE, search='backend engineer')
        self.fake.seed_job('106', 'AI Engineer', description=ANYWHERE, search='backend engineer')
        ofertas.run(self.account)
        calls = self.fake.state['job_calls']
        self.assertLess(calls.index('106'), calls.index('105'))
        self.assertLess(calls.index('105'), calls.index('101'))  # still before what is not about AI
        self.assertLess(calls.index('101'), calls.index('102'))  # «Senior Backend Engineer» after its group

    def test_with_the_switch_on_a_title_above_the_members_level_is_ruled_out_without_reading_it(self):
        self.fake.seed_job('107', 'Staff AI Engineer', description=ANYWHERE, search='backend engineer')
        self.fake.seed_job('108', 'AI Solutions Architect', description=ANYWHERE, search='backend engineer')
        with patch.dict(os.environ, {'OFERTAS_SIN_CARGOS_ALTOS': 'true'}):
            result = ofertas.run(self.account)
        self.assertEqual(sorted(self.fake.state['job_calls']), ['101', '103', '108'])  # 102 and 107 cost no read
        self.assertEqual((result['cargos_altos'], result['leidas']), (2, 3))
        for number in ('102', '107'):
            offer = JobOffer.objects.get(external_id=number)
            self.assertEqual((offer.eligibility, offer.reasons), ('no_apta', ['cargo_superior']))
            self.assertIsNotNone(offer.detail_read_at)
        self.assertEqual(JobOffer.objects.get(external_id='108').eligibility, 'apta')  # «architect» is not a level

    def test_a_recheck_takes_out_the_saved_titles_above_the_members_level(self):
        ofertas.run(self.account)
        JobOffer.objects.filter(external_id='102').update(eligibility='apta', reasons=['latinoamerica'])
        self.assertEqual(ofertas.recheck(self.account)['no_aptas'], 0)  # off: the title rules nothing out
        with patch.dict(os.environ, {'OFERTAS_SIN_CARGOS_ALTOS': 'true'}):
            self.assertEqual(ofertas.recheck(self.account)['no_aptas'], 1)
        offer = JobOffer.objects.get(external_id='102')
        self.assertEqual((offer.eligibility, offer.reasons), ('no_apta', ['cargo_superior', 'latinoamerica']))

    def test_titles_of_the_members_level_are_read_and_shown_first(self):
        self.fake.seed_job('109', 'AI Engineer', description=ANYWHERE, search='backend engineer')
        self.fake.seed_job('110', 'Junior AI Engineer', description=ANYWHERE, search='backend engineer')
        self.fake.seed_job('111', 'Mid-level Backend Developer', description=ANYWHERE, search='backend engineer')
        ofertas.run(self.account)
        calls = self.fake.state['job_calls']
        self.assertLess(calls.index('110'), calls.index('109'))
        self.assertLess(calls.index('109'), calls.index('111'))  # about AI still goes first
        self.assertLess(calls.index('111'), calls.index('101'))
        self.assertEqual(sorted(o.external_id for o in ofertas.board(self.account, eligibility='apta')[:2]), ['110', '111'])
        self.assertEqual([ofertas.level(t) for t in ('Semi Senior Developer', 'Engineer II', 'Staff Engineer', 'Engineer')], [0, 0, 2, 1])

    def test_the_detail_cap_leaves_the_rest_for_the_next_round(self):
        with patch.dict(os.environ, {'OFERTAS_READ_CAPS': 'detail=2'}):
            result = ofertas.run(self.account)
        self.assertEqual((result['estado'], result['leidas']), ('tope', 2))
        self.assertEqual(JobOffer.objects.filter(detail_read_at__isnull=True).count(), 1)

    def test_the_searches_ask_only_for_easy_apply_when_the_switch_is_on(self):
        ofertas.run(self.account)
        self.assertFalse(self.fake.state['job_search_calls'][0]['easy_apply'])
        with patch.dict(os.environ, {'OFERTAS_SOLO_SENCILLA': 'true'}):
            ofertas.run(self.account)
        self.assertTrue(self.fake.state['job_search_calls'][1]['easy_apply'])

    def test_the_search_cap_stops_before_searching(self):
        with patch.dict(os.environ, {'OFERTAS_READ_CAPS': 'search=0'}):
            result = ofertas.run(self.account)
        self.assertEqual((result['estado'], result['busquedas']), ('tope', 0))
        self.assertNotIn('job_search_calls', self.fake.state)

    def test_out_of_searches_the_offers_already_found_are_still_read(self):
        with patch.dict(os.environ, {'OFERTAS_READ_CAPS': 'detail=0'}):
            ofertas.run(self.account)
        with patch.dict(os.environ, {'OFERTAS_READ_CAPS': 'search=1,detail=40'}):
            result = ofertas.run(self.account)
        self.assertEqual((result['estado'], result['busquedas'], result['leidas']), ('tope', 0, 3))

    def test_reads_are_counted_apart_from_the_network(self):
        ofertas.run(self.account)
        self.assertEqual(ofertas.reads_today(self.account, 'search'), 1)
        self.assertEqual(ofertas.reads_today(self.account, 'detail'), 3)
        self.assertEqual(red.reads_today(self.account, 'search'), 0)
        self.assertFalse(AuditEvent.objects.filter(action='network.read').exists())

    def test_a_paused_account_is_not_read(self):
        ConnectorAccount.objects.filter(pk=self.account.pk).update(paused=True)
        self.account.refresh_from_db()
        self.assertEqual(ofertas.run(self.account)['estado'], 'cuenta_en_pausa')
        self.assertNotIn('job_search_calls', self.fake.state)

    def test_linkedin_pushing_back_pauses_the_account(self):
        self.fake.state['fail_next'] = 'rate_limit'
        result = ofertas.run(self.account)
        self.assertEqual(result['estado'], 'error')
        self.account.refresh_from_db()
        self.assertTrue(self.account.paused)

    def test_a_call_that_did_not_leave_waits_without_pausing(self):
        error = ConnectorError('Sin cupo en el navegador.', kind='budget', deferrable=True, retry_after=60)
        with patch.object(FakeConnector, 'search_jobs', side_effect=error):
            result = ofertas.run(self.account)
        self.assertEqual(result['estado'], 'en_espera')
        self.account.refresh_from_db()
        self.assertFalse(self.account.paused)

    def test_a_provider_that_cannot_search_offers_reads_nothing(self):
        class NoJobs:
            provider = 'directo'
        self.assertEqual(ofertas.run(self.account, connector=NoJobs())['estado'], 'sin_conector')
        self.assertFalse(AuditEvent.objects.filter(action='jobs.read').exists())
        self.assertFalse(JobOffer.objects.exists())

    def test_the_daily_round_waits_for_its_hour_the_switch_and_a_search(self):
        zone = operador.local_tz()
        early, late = datetime(2026, 12, 9, 5, 59, tzinfo=zone), datetime(2026, 12, 9, 6, 0, tzinfo=zone)
        self.assertFalse(ofertas.daily_due(self.account, early))
        self.assertTrue(ofertas.daily_due(self.account, late))
        with patch.dict(os.environ, {'OFERTAS_HORA': '09:30'}):
            self.assertFalse(ofertas.daily_due(self.account, late))
            self.assertTrue(ofertas.daily_due(self.account, late.replace(hour=9, minute=30)))
        with patch.dict(os.environ, {'OFERTAS_ENABLED': 'false'}):
            self.assertFalse(ofertas.daily_due(self.account, late))
        JobSearch.objects.update(active=False)
        self.assertFalse(ofertas.daily_due(self.account, late))
        JobSearch.objects.update(active=True)
        self.account.paused = True
        self.assertFalse(ofertas.daily_due(self.account, late))

    def test_the_autopilot_queues_one_round_a_local_day(self):
        zone = operador.local_tz()
        noon = datetime(2026, 12, 9, 12, 0, tzinfo=zone)
        with patch.dict(os.environ, {'READ_WINDOW': ''}), \
                patch.object(autopiloto, 'enqueue_operation', return_value=(None, True)) as queue:
            self.assertEqual(autopiloto._job_offers(None, self.account, noon), 1)
            self.assertEqual(autopiloto._job_offers(None, self.account, noon.replace(hour=20)), 1)
            self.assertEqual(autopiloto._job_offers(None, self.account, noon.replace(hour=5)), 0)
            autopiloto._job_offers(None, self.account, noon.replace(day=10))
        ids = [call.kwargs['request_id'] for call in queue.call_args_list]
        self.assertEqual(queue.call_args_list[0].args[1:], ('search_job_offers', {'account': str(self.account.id)}))
        self.assertEqual(ids[0], ids[1])  # the same day: the same job, so the queue makes it once
        self.assertNotEqual(ids[0], ids[2])

    def test_the_summary_names_fit_and_unclear_offers_and_never_their_text(self):
        self.fake.seed_job('105', 'Lead <!channel> *Engineer*', company='A&B', description=ANYWHERE, search='backend engineer')
        with patch.object(alertas_slack, 'send', return_value=True) as send:
            ofertas.run(self.account)
        (key, text), kwargs = send.call_args.args, send.call_args.kwargs
        self.assertEqual((key, kwargs['channel']), (f'ofertas:{self.account.id}', 'resumen'))
        self.assertIn('4 nuevas y 4 leídas: 2 aptas, 1 dudosas, 1 no aptas.', text)
        rows = [line for line in text.splitlines() if line.startswith('•')]
        self.assertEqual([row.split(' · ')[0] for row in rows], ['• Apta', '• Apta', '• Dudosa'])
        self.assertNotIn('Senior Backend Engineer', text)  # the unfit one is only counted
        self.assertIn('se postula en otra web (greenhouse)', text)
        self.assertIn('desde cualquier país', text)
        self.assertIn('Lead &lt;!channel&gt; Engineer', text)
        self.assertIn('A&amp;B', text)
        self.assertIn('<https://www.linkedin.com/jobs/view/101/|ver>', text)
        for body in (ANYWHERE, US_ONLY, PLAIN):
            self.assertNotIn(body[:40], text)

    def test_a_round_that_read_nothing_sends_nothing(self):
        with patch.object(alertas_slack, 'send', return_value=True) as send:
            ofertas.run(self.account)
            self.assertEqual(send.call_count, 1)
            ofertas.run(self.account)  # nothing new: no detail read
            self.assertEqual(send.call_count, 1)

    def test_without_a_webhook_the_round_still_runs(self):
        with patch.dict(os.environ, {'SLACK_WEBHOOK_URL': '', 'SLACK_WEBHOOK_RESUMEN': ''}):
            self.assertEqual(ofertas.run(self.account)['estado'], 'ok')
        self.assertFalse(AuditEvent.objects.filter(action=alertas_slack.ACTION).exists())

    def test_a_decided_offer_is_not_read(self):
        JobOffer.objects.create(account=self.account, external_id='101', title='Backend Engineer', status='descartada')
        result = ofertas.run(self.account)
        self.assertEqual((result['nuevas'], result['leidas']), (2, 2))
        self.assertNotIn('101', self.fake.state['job_calls'])

    def test_the_board_shows_fit_first(self):
        ofertas.run(self.account)
        self.assertEqual([o.external_id for o in ofertas.board(self.account)], ['101', '103', '102'])
        self.assertEqual([o.external_id for o in ofertas.board(self.account, eligibility='dudosa')], ['103'])

    def test_the_pay_is_kept_and_the_board_shows_the_ideal_pay_and_the_offers_abroad_first(self):
        JobSearch.objects.create(account=self.account, keywords="engineer")
        connector = FakeConnector('ofertas-orden')
        connector.seed_job('201', 'Local', location='Colombia (En remoto)', description=ANYWHERE, search='engineer')
        connector.seed_job('202', 'Abroad', location='Estados Unidos (En remoto)', description=ANYWHERE, search='engineer')
        connector.seed_job('203', 'Ideal', location='Colombia (En remoto)', description=ANYWHERE, search='engineer',
                           salary='COP 13.000.000/mes')
        connector.seed_job('204', 'Low', location='United States', description=ANYWHERE, search='engineer', salary='$1,000/month')
        with patch.dict(os.environ, {'OFERTAS_ENABLED': 'true', **GOAL}):
            result = ofertas.run(self.account, connector=connector)
        self.assertEqual((result['aptas'], result['no_aptas']), (3, 1), result)
        self.assertEqual([o.title for o in ofertas.board(self.account)], ['Ideal', 'Abroad', 'Local', 'Low'])
        ideal = JobOffer.objects.get(external_id='203')
        self.assertEqual((ideal.salary, ideal.pay_low, ideal.pay_high), ('COP 13.000.000/mes', 13_000_000, 13_000_000))
        self.assertEqual(JobOffer.objects.get(external_id='204').reasons[0], 'salario_bajo')
        self.assertIsNone(JobOffer.objects.get(external_id='201').pay_low)

    def test_the_command_adds_runs_and_lists(self):
        out = io.StringIO()
        call_command('ofertas', 'agregar', 'ofertas-fake', 'python', '--ubicacion', '100876405', '--nombre', 'Colombia', stdout=out)
        self.assertTrue(JobSearch.objects.filter(keywords='python', location_name='Colombia').exists())
        out = io.StringIO()
        call_command('ofertas', 'buscar', 'ofertas-fake', stdout=out)
        self.assertEqual(json.loads(out.getvalue())['leidas'], 3)
        out = io.StringIO()
        call_command('ofertas', 'listar', 'ofertas-fake', '--elegibilidad', 'apta', stdout=out)
        self.assertEqual([row['titulo'] for row in json.loads(out.getvalue())], ['Backend Engineer'])

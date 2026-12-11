"""Job offers (ofertas.py): the switch, a round with the simulated connector (cards, detail, no repeats), its own read
caps apart from the network's, the fixed rules that tell who may apply from Colombia, the application platform and what
a connector error does. Synthetic offers only; no LinkedIn and no paid provider."""
import io
import json
import os
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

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

    def test_work_authorization_is_unfit(self):
        eligibility, reasons, _ = ofertas.screen('Engineer', US_ONLY, 'United States', 'remote')
        self.assertEqual((eligibility, reasons), ('no_apta', ['permiso_de_trabajo', 'sin_patrocinio']))

    def test_no_signal_and_mixed_signals_are_unclear(self):
        self.assertEqual(ofertas.screen('Engineer', PLAIN, 'United States', 'remote')[:2], ('dudosa', ['sin_senal']))
        self.assertEqual(ofertas.screen('Engineer', BOTH, '', 'remote')[:2], ('dudosa', ['solo_residentes', 'cualquier_pais']))

    def test_not_remote_or_not_english_is_unfit(self):
        self.assertEqual(ofertas.screen('Engineer', ANYWHERE, '', 'hybrid')[:2], ('no_apta', ['no_remota', 'cualquier_pais']))
        self.assertEqual(ofertas.screen('Ingeniera', SPANISH, 'Colombia', 'remote'), ('no_apta', ['no_en_ingles', 'latinoamerica'], 'es'))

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

    def test_the_detail_cap_leaves_the_rest_for_the_next_round(self):
        with patch.dict(os.environ, {'OFERTAS_READ_CAPS': 'detail=2'}):
            result = ofertas.run(self.account)
        self.assertEqual((result['estado'], result['leidas']), ('tope', 2))
        self.assertEqual(JobOffer.objects.filter(detail_read_at__isnull=True).count(), 1)

    def test_the_search_cap_stops_before_searching(self):
        with patch.dict(os.environ, {'OFERTAS_READ_CAPS': 'search=0'}):
            result = ofertas.run(self.account)
        self.assertEqual((result['estado'], result['busquedas']), ('tope', 0))
        self.assertNotIn('job_search_calls', self.fake.state)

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

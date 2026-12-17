"""BAR-26: yield per discovery source, the gate on discovery, the commenters' share, the classification queue by source
and the expiry of unread commenters. Every switch off: discovery and classification as before."""
import io
import os
from datetime import timedelta
from unittest.mock import patch
from django.core.management import call_command
from django.utils import timezone
from team_backend import fuentes, projectapp, red
from team_backend.models import AuditEvent, Contact, ObservedPost
from team_backend.tests.test_red import SUBSTANTIVE, NetworkBase

REFERENT='Ana Referente'
QUERY='founder pre-seed'
GATE={'NETWORK_YIELD_GATE_ENABLED':'true','NETWORK_YIELD_MIN_SAMPLE':'5','NETWORK_YIELD_MIN_BUYER_RATE':'0.10'}


class SourceBase(NetworkBase):
    def person(self,key,source,evidence,fit=None,role='comprador',days=0,version='v1',stage=None,**fields):
        """A contact of `source` discovered `days` ago; classified (fit, role) unless fit is None."""
        at=timezone.now()-timedelta(days=days)
        classification={} if fit is None else {'fit':fit,'role':role,'classified_at':at.isoformat(),
                                               **({'criterion_version':version} if version else {})}
        return Contact.objects.create(account=self.account,provider_user_id='uid-'+key,display_name=key,source=source,evidence=evidence,
            classification=classification,stage=stage or ('candidate' if fit is None else 'fit' if fit else 'discarded'),
            discovered_at=at,**fields)

    def judged(self,prefix,source,evidence,total,buyers=0,days=0):
        for i in range(total):self.person(f'{prefix}-{i}',source,evidence,fit=i<buyers,role='comprador' if i<buyers else 'par',days=days)

    def discover(self,**env):
        with patch.dict(os.environ,env):return red.discover(self.bot,self.account)


class YieldTests(SourceBase):
    def test_counts_by_referent_query_audience_and_source(self):
        self.judged('ana','commenter',{'referent':REFERENT},4,buyers=1)
        self.person('ana-par','commenter',{'referent':REFERENT},fit=True,role='par')  # fits, not a buyer
        self.person('ana-cola','commenter',{'referent':REFERENT})                     # still unclassified
        self.judged('q','search',{'query':'CTO retail','audience':'projectapp'},3,buyers=2)
        self.person('q-otra','search',{'query':'agencia [es]','audience':'partner'},fit=False)
        self.person('q-sin','search',{'query':QUERY},fit=False)
        self.person('inv','incoming',{},fit=True)
        table=fuentes.source_yield(self.account)
        ana=table['referents'][REFERENT]
        self.assertEqual((ana['classified'],ana['fit'],ana['buyers'],ana['waiting'],ana['rate']),(5,2,1,1,0.2))
        self.assertEqual({q:(r['classified'],r['buyers']) for q,r in table['queries'].items()},
                         {'CTO retail':(3,2),'agencia [es]':(1,0),QUERY:(1,0)})
        self.assertEqual({a:(r['classified'],r['buyers']) for a,r in table['audiences'].items()},
                         {'projectapp':(3,2),'partner':(1,0),'':(1,0)})
        self.assertEqual({s:(r['classified'],r['buyers']) for s,r in table['sources'].items()},
                         {'commenter':(5,1),'search':(5,2),'incoming':(1,1)})

    def test_only_the_current_criterion_counts_and_without_a_version_all_do(self):
        self.person('viejo','commenter',{'referent':REFERENT},fit=True,days=40,version='v0')
        self.person('sin-version','commenter',{'referent':REFERENT},fit=False,days=3,version='')
        table=fuentes.source_yield(self.account)
        self.assertEqual((table['criterion_version'],table['referents'][REFERENT]['classified']),('v0',1))
        self.person('nuevo','commenter',{'referent':REFERENT},fit=False,days=1,version='v1')
        table=fuentes.source_yield(self.account)  # the newest classification names the criterion
        row=table['referents'][REFERENT]
        self.assertEqual((table['criterion_version'],row['classified'],row['buyers']),('v1',1,0))
        Contact.objects.filter(classification__has_key='criterion_version').delete()
        table=fuentes.source_yield(self.account)
        self.assertEqual((table['criterion_version'],table['referents'][REFERENT]['classified']),('',1))

    def test_a_partner_search_yields_with_partners_and_a_copied_verdict_never_names_the_criterion(self):
        # Review of #174: a partner query brings partners, never buyers; counted by buyers alone it would always close.
        for i in range(4):self.person(f'p-{i}','search',{'query':'agency owner','audience':'partner'},fit=i<3,role='partner' if i<3 else 'par')
        row=fuentes.source_yield(self.account)['queries']['agency owner']
        self.assertEqual((row['classified'],row['buyers'],row['partners'],row['rate']),(4,0,3,0.75))
        with patch.dict(os.environ,dict(GATE,NETWORK_YIELD_MIN_SAMPLE='4')):
            self.assertEqual(fuentes.Gate(self.account).state('queries','agency owner'),fuentes.OPEN)
        # A verdict copied from a colleague's contact carries her criterion and a newer date: it counts, and the
        # account's criterion stays its own.
        copied=self.person('copiada','search',{'query':'agency owner','audience':'partner'},fit=True,role='partner',version='de-otra')
        copied.classification['shared_from']='ficha';copied.save()
        table=fuentes.source_yield(self.account)
        self.assertEqual((table['criterion_version'],table['queries']['agency owner']['classified']),('v1',5))

    def test_a_setting_out_of_range_falls_back_to_its_default(self):
        with patch.dict(os.environ,{'NETWORK_YIELD_MIN_BUYER_RATE':'nan','NETWORK_YIELD_RETEST_DAYS':'9999999999',
                                    'NETWORK_CANDIDATE_EXPIRY_DAYS':'9999999999'}):
            self.assertEqual((fuentes.min_buyer_rate(),fuentes.retest_after().days,red.candidate_expiry().days),(0.10,30,3650))

    def test_the_operator_command_prints_the_table(self):
        self.judged('ana','commenter',{'referent':REFERENT},6)
        self.judged('q','search',{'query':'CTO retail','audience':'projectapp'},2,buyers=1)
        out=io.StringIO()
        with patch.dict(os.environ,dict(GATE,NETWORK_YIELD_GATE_ENABLED='false')):
            call_command('operador','--usuario',self.gustavo.username,'rendimiento-fuentes','--cuenta',str(self.account.id),stdout=out)
        text=out.getvalue()
        self.assertIn('Compuerta apagada',text)
        self.assertIn(f'· {REFERENT}: 6 clasificados, 0 encajan, 0 compradores (0%); 0 en cola · cerrada',text)
        self.assertIn('· CTO retail: 2 clasificados, 1 encajan, 1 compradores (50%); 0 en cola\n',text)
        self.assertIn('· projectapp: 2 clasificados',text)


class GateTests(SourceBase):
    def seed(self,commenters=1):
        posts=self.observed()
        for i in range(commenters):
            self.fake.seed_person(f'nueva-{i}',f'Nueva {i}',comment_on=posts[0].provider_post_id,comment=SUBSTANTIVE)
        self.fake.seed_person('cto-carla','Carla CTO',headline='CTO',search=QUERY)
        self.fake.seed_person('cto-dora','Dora CTO',headline='CTO',search='cto startup')
        return posts

    def new(self):
        return set(Contact.objects.filter(classification={}).values_list('display_name',flat=True))

    def test_off_a_source_without_buyers_is_discovered_as_before(self):
        self.seed();self.judged('ana','commenter',{'referent':REFERENT},6);self.judged('q','search',{'query':QUERY},6)
        summary=self.discover(**dict(GATE,NETWORK_YIELD_GATE_ENABLED='false'))
        self.assertEqual(self.new(),{'Nueva 0','Carla CTO'})
        self.assertFalse([k for k in summary if k.startswith('yield_')])

    def test_on_a_closed_referent_is_still_read_and_a_closed_query_leaves_the_rotation(self):
        posts=self.seed();self.judged('ana','commenter',{'referent':REFERENT},6);self.judged('q','search',{'query':QUERY},6)
        summary=self.discover(**dict(GATE,NETWORK_SEARCH_QUERIES=QUERY+';cto startup'))
        self.assertEqual(self.new(),{'Dora CTO'})  # no commenter of hers, and the other query took the turn
        self.assertEqual((summary['yield_closed_referents'],summary['yield_closed_queries']),([REFERENT],[QUERY]))
        # The comments were read and kept for the evidence store: only the candidates were left out.
        self.assertEqual(summary['posts'],len(posts));self.assertEqual(red.reads_today(self.account,'comments'),len(posts))
        self.assertFalse(ObservedPost.objects.filter(commenters_scanned_at__isnull=True).exists())
        self.assertEqual(list(AuditEvent.objects.filter(action='network.searched').values_list('metadata__query',flat=True)),['cto startup'])

    def test_on_every_query_closed_searches_nothing(self):
        self.seed();self.judged('q','search',{'query':QUERY},6)
        summary=self.discover(**GATE)
        self.assertEqual((summary['searches'],self.new()),(0,{'Nueva 0'}))
        self.assertFalse(AuditEvent.objects.filter(action='network.searched').exists())

    def test_on_a_small_sample_or_enough_buyers_stays_open(self):
        self.seed();self.judged('ana','commenter',{'referent':REFERENT},4)       # under the minimum sample
        self.judged('q','search',{'query':QUERY},10,buyers=1)                     # 10 %: not below the minimum rate
        summary=self.discover(**GATE)
        self.assertEqual(self.new(),{'Nueva 0','Carla CTO'})
        self.assertFalse([k for k in summary if k.startswith('yield_')])

    def test_on_a_closed_source_is_retested_with_a_few_people_once_its_last_person_is_old(self):
        self.seed(commenters=4)
        self.judged('ana','commenter',{'referent':REFERENT},6,days=31);self.judged('q','search',{'query':QUERY},6,days=31)
        env=dict(GATE,NETWORK_YIELD_RETEST_DAYS='30',NETWORK_YIELD_RETEST_SAMPLE='2')
        self.discover(**env)
        self.assertEqual(Contact.objects.filter(classification={},source='commenter').count(),2)  # 2 of her 4 commenters
        self.assertEqual(Contact.objects.filter(classification={},source='search').count(),1)
        # The people the retest brought are her newest: closed again until they are 30 days old.
        self.fake.seed_person('cto-eva','Eva CTO',headline='CTO',search=QUERY)
        ObservedPost.objects.update(commenters_scanned_at=None)
        summary=self.discover(**env)
        self.assertEqual(Contact.objects.filter(classification={}).count(),3)
        self.assertEqual((summary['yield_closed_referents'],summary['yield_closed_queries']),([REFERENT],[QUERY]))

    def test_a_retest_search_that_brought_nobody_still_counts_as_the_last_try(self):
        self.judged('q','search',{'query':QUERY},6,days=31)
        with patch.dict(os.environ,GATE):
            self.assertEqual(fuentes.Gate(self.account).state('queries',QUERY),fuentes.RETEST)
            AuditEvent.objects.create(action='network.searched',target=str(self.account.id),metadata={'query':QUERY})
            self.assertEqual(fuentes.Gate(self.account).state('queries',QUERY),fuentes.CLOSED)

    def test_by_audience_a_skipped_query_leaves_its_rotation_and_an_empty_audience_gives_its_turn(self):
        env={'NETWORK_SEARCH_QUERIES_PROJECTAPP':'a;b','NETWORK_SEARCH_QUERIES_PARTNER':'p','NETWORK_SEARCH_QUERIES':'',
             'NETWORK_SEARCH_AUDIENCE_SHARE':'projectapp=1,partner=1'}
        with patch.dict(os.environ,env):
            self.assertEqual(projectapp.next_search({}),('projectapp','a'))  # no skip: as before
            self.assertEqual(projectapp.next_search({},skip={'a'}),('projectapp','b'))
            self.assertEqual(projectapp.next_search({},skip={'a','b'}),('partner','p'))
            self.assertIsNone(projectapp.next_search({},skip={'a','b','p'}))


class CommenterShareTests(SourceBase):
    def seed(self):
        posts=self.observed()
        for i in range(12):self.fake.seed_person(f'persona-{i}',f'Persona {i}',comment_on=posts[0].provider_post_id,comment=SUBSTANTIVE)
        for i in range(12):self.fake.seed_person(f'cto-{i}',f'CTO {i}',headline='CTO',search=QUERY)
        return posts

    def counts(self):
        return tuple(Contact.objects.filter(source=s).count() for s in ('commenter','search'))

    def test_unset_or_invalid_keeps_the_formula(self):
        self.seed();self.discover()
        self.assertEqual(self.counts(),(10,5))  # 15 - min(15//2, 5 x 1 search)
        Contact.objects.all().delete();ObservedPost.objects.update(commenters_scanned_at=None)
        self.discover(NETWORK_COMMENTER_SHARE='mucho')
        self.assertEqual(self.counts(),(10,5))

    def test_a_share_sets_the_commenters_part_of_the_run(self):
        self.seed();self.discover(NETWORK_COMMENTER_SHARE='0.2')
        self.assertEqual(self.counts(),(3,12))

    def test_a_zero_share_still_reads_the_comments(self):
        posts=self.seed();summary=self.discover(NETWORK_COMMENTER_SHARE='0')
        self.assertEqual(self.counts(),(0,12))
        self.assertEqual(summary['posts'],len(posts));self.assertFalse(ObservedPost.objects.filter(commenters_scanned_at__isnull=True).exists())

    def test_without_searches_the_commenters_keep_the_whole_run(self):
        self.seed();self.discover(NETWORK_COMMENTER_SHARE='0.2',NETWORK_SEARCH_QUERIES='')
        self.assertEqual(self.counts(),(12,0))


class QueueTests(SourceBase):
    ON={'NETWORK_CLASSIFY_PRIORITY':'true'}

    def queue(self):
        return [c.display_name for c in red.classify_queue(self.account)]

    def seed(self):
        """Oldest first: the order of arrival is the reverse of the order by source."""
        read={'headline':'CTO','profile_checked_at':timezone.now()}
        self.person('comentarista','commenter',{'referent':REFERENT},days=9,**read)
        self.person('busqueda-partner','search',{'query':'agencia','audience':'partner'},days=8,**read)
        self.person('busqueda-sin','search',{'query':QUERY},days=7,**read)
        self.person('busqueda-startup','search',{'query':'cto','audience':'startup'},days=6,**read)
        self.person('busqueda-projectapp','search',{'query':'CTO retail','audience':'projectapp'},days=5,**read)
        self.person('post-propio','own_post',{},days=4,**read)
        self.person('invitacion','incoming',{},days=3,stage='incoming',**read)

    def test_off_the_queue_is_by_arrival(self):
        self.seed()
        self.assertEqual(self.queue(),['comentarista','busqueda-partner','busqueda-sin','busqueda-startup','busqueda-projectapp',
                                       'post-propio','invitacion'])

    def test_on_the_queue_is_by_source_and_by_arrival_inside_each_group(self):
        self.seed()
        with patch.dict(os.environ,self.ON):
            self.assertEqual(self.queue(),['invitacion','post-propio','busqueda-startup','busqueda-projectapp','busqueda-partner',
                                           'busqueda-sin','comentarista'])
            with self.classifier({'invitacion':(True,0.9),'post-propio':(True,0.9)}):
                red.classify(self.bot,self.account,batch=2)
        self.assertEqual({p['name'] for p in self.classifier_calls[0]['data']['people']},{'invitacion','post-propio'})
        self.assertEqual(Contact.objects.get(display_name='comentarista').classification,{})


class ExpiryTests(SourceBase):
    ON={'NETWORK_CLASSIFY_PRIORITY':'true','NETWORK_CANDIDATE_EXPIRY_DAYS':'14'}

    def seed(self):
        self.person('vieja','commenter',{'referent':REFERENT},days=15)
        self.person('reciente','commenter',{'referent':REFERENT},days=13)
        self.person('leida','commenter',{'referent':REFERENT},days=15,headline='CTO',profile_checked_at=timezone.now())
        self.person('busqueda','search',{'query':QUERY},days=15,headline='CTO')

    def test_off_nobody_expires_and_everyone_counts_in_the_backlog(self):
        self.seed()
        with patch.dict(os.environ,{'NETWORK_DISCOVER_MAX_BACKLOG':'4'}):
            self.assertEqual((red.unclassified_backlog(self.account),red.discovery_room(self.account)),(4,0))
            self.assertEqual(red.expire_candidates(self.account),0)
        self.assertEqual(Contact.objects.filter(stage='candidate').count(),4)

    def test_on_an_old_unread_commenter_leaves_the_backlog_and_is_not_classified(self):
        self.seed()
        with patch.dict(os.environ,dict(self.ON,NETWORK_DISCOVER_MAX_BACKLOG='4')):
            self.assertEqual((red.unclassified_backlog(self.account),red.discovery_room(self.account)),(3,1))
            with self.classifier({'reciente':(True,0.9),'leida':(True,0.9),'busqueda':(True,0.9)}):red.classify(self.bot,self.account)
        vieja=Contact.objects.get(display_name='vieja')
        self.assertEqual((vieja.stage,vieja.classification,vieja.history[-1]['event']),('discarded',{},'expired'))
        self.assertIn('14 días',vieja.history[-1]['detail'])
        self.assertNotIn('vieja',{p['name'] for p in self.classifier_calls[0]['data']['people']})
        self.assertEqual(set(Contact.objects.exclude(classification={}).values_list('display_name',flat=True)),{'reciente','leida','busqueda'})
        self.assertEqual(AuditEvent.objects.get(action='network.candidates_expired').metadata['expired'],1)
        # Nobody judged her: she counts in no source's yield, and the row stays so she is not discovered again.
        self.assertEqual(fuentes.source_yield(self.account)['referents'][REFERENT]['classified'],2)

    def test_after_a_stall_nobody_expires_by_age_alone(self):
        # Nothing was read in days (account paused, no budget): the queue did not move, so nobody was passed over.
        self.seed()
        Contact.objects.filter(display_name='leida').update(profile_checked_at=timezone.now()-timedelta(days=10))
        with patch.dict(os.environ,self.ON):
            self.assertEqual((red.unclassified_backlog(self.account),red.expire_candidates(self.account)),(4,0))

    def test_a_closed_referents_retest_is_read_with_the_searches_and_does_not_expire(self):
        # With the gate on, what a closed referent still adds measures it again: it must be read, not expire unread.
        self.judged('malo','commenter',{'referent':REFERENT},6,days=40)
        self.seed()
        env=dict(self.ON,NETWORK_YIELD_GATE_ENABLED='true',NETWORK_YIELD_MIN_SAMPLE='5',NETWORK_YIELD_MIN_BUYER_RATE='0.10')
        with patch.dict(os.environ,env):
            self.assertEqual(red._retest_referents(self.account),[REFERENT])
            self.assertEqual(red.expire_candidates(self.account),0)
            order=list(red.classify_queue(self.account).values_list('display_name',flat=True))
        self.assertEqual(order,['vieja','leida','busqueda','reciente'])  # one group with the search, by arrival

    def test_an_expired_person_who_sends_an_invitation_is_judged(self):
        self.seed()
        with patch.dict(os.environ,self.ON):self.assertEqual(red.expire_candidates(self.account),1)
        vieja=Contact.objects.get(display_name='vieja')
        self.assertEqual((vieja.stage,vieja.classification),('discarded',{}))
        self.assertEqual(fuentes.source_yield(self.account)['referents'][REFERENT]['waiting'],2)  # she waits for nothing
        person=self.fake.seed_person('vieja-ceo','vieja',headline='CEO')
        Contact.objects.filter(pk=vieja.pk).update(provider_user_id=person['id'])
        rid=self.fake.receive_invitation(person['id'],'Hola')
        red.sync(self.bot,self.account)
        vieja.refresh_from_db()
        self.assertEqual((vieja.stage,vieja.invitation_id),('incoming',rid))

    def test_on_with_zero_days_nobody_expires(self):
        self.seed()
        with patch.dict(os.environ,dict(self.ON,NETWORK_CANDIDATE_EXPIRY_DAYS='0')):
            self.assertEqual((red.unclassified_backlog(self.account),red.expire_candidates(self.account)),(4,0))

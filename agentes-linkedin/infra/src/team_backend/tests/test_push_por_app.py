"""Each PWA gets its own questions and notices: 02 (employment) on EMPLEO_DOMAIN, the office on every other host."""
import json
import os
from unittest.mock import patch
from django.test import override_settings
from team_backend import notificaciones, preguntas, push
from team_backend.models import PushSubscription
from .test_postulaciones import EmploymentBase

DOMAIN='empleo.example.test'


@override_settings(ALLOWED_HOSTS=['testserver',DOMAIN])
class PushPerAppTests(EmploymentBase):
    def setUp(self):
        super().setUp()
        public,private=push.generate_keys()
        env=patch.dict(os.environ,{'VAPID_PUBLIC_KEY':public,'VAPID_PRIVATE_KEY':private,'VAPID_SUBJECT':'mailto:test@example.test',
                                   'EMPLEO_DOMAIN':DOMAIN})
        env.start();self.addCleanup(env.stop)

    def subscribe(self,name,**extra):
        body={'endpoint':f'https://push.example.test/{name}','keys':{'p256dh':'p'*20,'auth':'a'*20}}
        self.assertIn(self.human.post('/api/v1/push/subscriptions',body,format='json',**extra).status_code,(200,201))

    def pushed(self,call):
        with patch('team_backend.push.webpush') as webpush:call()
        return [(c.args[0]['endpoint'].rsplit('/',1)[1],json.loads(c.args[1])['url']) for c in webpush.call_args_list]

    def ask(self,agent,key):
        return preguntas.ask(agent,f'Pregunta sintética de {agent}','Para una prueba.',key,member=self.member)

    def test_each_installation_is_recorded_by_the_host_it_was_made_from_and_gets_only_its_own_notices(self):
        self.subscribe('oficina');self.subscribe('empleo',HTTP_HOST=DOMAIN)
        self.assertEqual(dict(PushSubscription.objects.values_list('endpoint','app')),
                         {'https://push.example.test/oficina':'oficina','https://push.example.test/empleo':'empleo'})
        self.assertEqual(self.pushed(lambda:self.ask('postulaciones','empleo.dato_sintetico')),[('empleo','/preguntas')])
        self.assertEqual(self.pushed(lambda:self.ask('director_editorial','dato_sintetico')),[('oficina','/tu-turno')])
        ready=lambda:notificaciones.empujar('job_application_ready','Lista','Engineer','/postulaciones/1','t',member=self.member,app='empleo')
        self.assertEqual(self.pushed(ready),[('empleo','/postulaciones/1')])
        sent=lambda:notificaciones.avisar('job_application_sent','Postulación enviada','Engineer',ref='postulacion:1',member=self.member)
        self.assertEqual(self.pushed(sent),[('empleo','/postulaciones')])

    def test_each_pwa_lists_only_its_own_questions(self):
        mine=self.ask('postulaciones','empleo.dato_sintetico');office=self.ask('director_editorial','dato_sintetico')
        ids=lambda **extra:{row['id'] for row in self.human.get('/api/v1/preguntas?state=open',**extra).json()['results']}
        self.assertEqual(ids(HTTP_HOST=DOMAIN),{str(mine.id)});self.assertEqual(ids(),{str(office.id)})

    def test_the_inbox_of_02_holds_only_the_employment_questions_and_the_office_keeps_the_rest(self):
        mine=self.ask('postulaciones','empleo.dato_sintetico');office=self.ask('director_editorial','dato_sintetico')
        inbox=lambda **extra:self.human.get('/api/v1/tu-turno',**extra).json()
        questions=lambda data:{card['question']['id'] for card in data['questions']+data['later']}
        own=inbox(HTTP_HOST=DOMAIN)
        self.assertEqual(questions(own),{str(mine.id)})
        self.assertEqual([card['type'] for card in own['items']],['pregunta'])
        self.assertEqual((own['count'],own['counts']['preguntas'],own['alerts'],own['notifications_unread']),(1,1,[],0))
        self.assertEqual(questions(inbox()),{str(office.id)})
        self.assertEqual(self.human.post(f'/api/v1/preguntas/{mine.id}/responder',{'text':'Dato sintético','public_use':False},format='json',
                                         HTTP_HOST=DOMAIN).status_code,200)
        answered=inbox(HTTP_HOST=DOMAIN)
        self.assertEqual((answered['count'],answered['items']),(0,[]))
        self.assertEqual([r['id'] for r in answered['recent']],[str(mine.id)])

    def test_without_the_employment_pwa_nothing_is_split(self):
        self.subscribe('oficina')
        with patch.dict(os.environ,{'EMPLEO_DOMAIN':''}):
            mine=self.ask('postulaciones','empleo.dato_sintetico')
            rows={row['id'] for row in self.human.get('/api/v1/preguntas?state=open').json()['results']}
            self.assertIn(str(mine.id),rows)
            self.assertEqual(self.pushed(lambda:self.ask('postulaciones','empleo.otro_dato')),[('oficina','/tu-turno')])

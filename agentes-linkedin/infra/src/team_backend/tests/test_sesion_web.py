"""The PWA's session lasts like the app's device token (ACC-06): DJANGO_SESSION_DAYS from the last day of use, renewed by
SessionRenewalMiddleware at most once a day instead of writing the session on every request."""
import os
from datetime import timedelta
from unittest.mock import patch
from django.conf import settings
from django.contrib.auth import SESSION_KEY
from django.contrib.auth.models import User
from django.contrib.sessions.backends.signed_cookies import SessionStore
from django.core.cache import cache
from django.http import HttpResponse
from django.test import Client, RequestFactory, SimpleTestCase, TestCase
from django.utils import timezone
from team_backend.middleware import RENEWED_KEY, SessionRenewalMiddleware

DAY=24*60*60
PASSWORD='local-only-password'

def expected_age():
    return int(os.environ.get('DJANGO_SESSION_DAYS') or '180')*DAY

class SessionSettingsTests(SimpleTestCase):
    def test_long_session_without_writing_it_on_every_request(self):
        self.assertEqual(settings.SESSION_COOKIE_AGE,expected_age())
        self.assertGreaterEqual(settings.SESSION_COOKIE_AGE,DAY)
        self.assertFalse(settings.SESSION_SAVE_EVERY_REQUEST)
        self.assertFalse(settings.SESSION_EXPIRE_AT_BROWSER_CLOSE)
        # The cookie keeps its protections.
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)
        self.assertEqual(settings.SESSION_COOKIE_SAMESITE,'Strict')
        self.assertIn('team_backend.middleware.SessionRenewalMiddleware',settings.MIDDLEWARE)
        self.assertGreater(settings.MIDDLEWARE.index('team_backend.middleware.SessionRenewalMiddleware'),
                           settings.MIDDLEWARE.index('django.contrib.sessions.middleware.SessionMiddleware'))

class SessionRenewalUnitTests(SimpleTestCase):
    def run_middleware(self,session,cookie=True,status=200):
        request=RequestFactory().get('/api/v1/tu-turno')
        if cookie:request.COOKIES[settings.SESSION_COOKIE_NAME]='abc'
        request.session=session
        SessionRenewalMiddleware(lambda _request:HttpResponse(status=status))(request)
        return session

    def signed_in(self,**data):
        session=SessionStore();session[SESSION_KEY]='7'
        for key,value in data.items():session[key]=value
        session.modified=False
        return session

    def test_marks_the_day_once(self):
        session=self.run_middleware(self.signed_in())
        self.assertTrue(session.modified)
        self.assertEqual(session[RENEWED_KEY],timezone.localdate().isoformat())
        session.modified=False
        self.run_middleware(session)
        self.assertFalse(session.modified,'a second request the same day must not write the session again')

    def test_renews_again_the_next_day(self):
        session=self.signed_in(**{RENEWED_KEY:timezone.localdate().isoformat()})
        with patch('team_backend.middleware.timezone.localdate',return_value=timezone.localdate()+timedelta(days=1)):
            self.run_middleware(session)
        self.assertTrue(session.modified)
        self.assertEqual(session[RENEWED_KEY],(timezone.localdate()+timedelta(days=1)).isoformat())

    def test_leaves_alone_requests_without_a_signed_in_cookie_session(self):
        anonymous=SessionStore();anonymous.modified=False
        self.assertFalse(self.run_middleware(anonymous).modified)
        self.assertNotIn(RENEWED_KEY,anonymous)
        without_cookie=self.signed_in()
        self.assertFalse(self.run_middleware(without_cookie,cookie=False).modified)
        failed=self.signed_in()
        self.assertFalse(self.run_middleware(failed,status=502).modified)

class SessionRenewalTests(TestCase):
    """Through Django's real session middleware: the cookie comes back with its whole age once a day."""
    def setUp(self):
        cache.clear()
        User.objects.create_user('gustavo-sesion',password=PASSWORD)
        self.browser=Client(enforce_csrf_checks=True)
        self.browser.get('/api/v1/auth/session')
        response=self.browser.post('/api/v1/auth/login',{'username':'gustavo-sesion','password':PASSWORD},content_type='application/json',
                                   HTTP_X_CSRFTOKEN=self.browser.cookies['csrftoken'].value)
        self.assertEqual(response.status_code,200,response.content)
        self.login_cookie=response.cookies[settings.SESSION_COOKIE_NAME]

    def test_login_cookie_lasts_the_configured_days(self):
        self.assertEqual(int(self.login_cookie['max-age']),expected_age())
        self.assertTrue(self.login_cookie['httponly'])
        self.assertEqual(self.login_cookie['samesite'],'Strict')

    def test_slides_once_a_day(self):
        self.assertTrue(self.browser.get('/api/v1/auth/session').json()['authenticated'])
        # Later the same day: the session is not written and no new cookie is sent.
        again=self.browser.get('/api/v1/auth/session')
        self.assertTrue(again.json()['authenticated'])
        self.assertNotIn(settings.SESSION_COOKIE_NAME,again.cookies)
        tomorrow=timezone.localdate()+timedelta(days=1)
        with patch('team_backend.middleware.timezone.localdate',return_value=tomorrow):
            renewed=self.browser.get('/api/v1/auth/session')
        self.assertTrue(renewed.json()['authenticated'])
        cookie=renewed.cookies[settings.SESSION_COOKIE_NAME]
        self.assertEqual(int(cookie['max-age']),expected_age())
        self.assertEqual(self.browser.session[RENEWED_KEY],tomorrow.isoformat())

    def test_logout_is_not_written_back(self):
        token=self.browser.cookies['csrftoken'].value
        self.assertEqual(self.browser.post('/api/v1/auth/logout',content_type='application/json',HTTP_X_CSRFTOKEN=token).status_code,204)
        self.assertFalse(self.browser.get('/api/v1/auth/session').json()['authenticated'])

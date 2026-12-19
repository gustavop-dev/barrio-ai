"""Jev's context: a request over the short limit asks for the long one (production, 18/12/2026: every review of a
buyer's first message was HTTP 400 max_tokens_exceeded, so no draft reached Tu turno)."""
import httpx
from django.test import SimpleTestCase
from knowledge import providers


class JevContextTests(SimpleTestCase):
    def test_a_long_request_asks_for_the_long_context_and_a_short_one_does_not(self):
        short=providers.typesafe_headers('k','x'*providers.TYPESAFE_LONG_CONTEXT_CHARS)
        long=providers.typesafe_headers('k','x'*(providers.TYPESAFE_LONG_CONTEXT_CHARS+1))
        self.assertNotIn('TypeSafe-Danger-Zone-Long-Context',short)
        self.assertEqual(long['TypeSafe-Danger-Zone-Long-Context'],'true')
        self.assertEqual((long['Authorization'],long['Content-Type']),('Bearer k','application/json'))

    def test_the_error_names_the_providers_code_and_nothing_else(self):
        code=lambda body:providers._typesafe_error(httpx.Response(400,**body))
        self.assertEqual(code({'json':{'detail':{'error_type':'max_tokens_exceeded'}}}),' (max_tokens_exceeded)')
        self.assertEqual(code({'json':{'detail':'overloaded'}}),'')
        self.assertEqual(code({'json':{'detail':{'error_type':'Bearer sk-secret key with spaces'}}}),'')
        self.assertEqual(code({'text':'not json'}),'')
        self.assertEqual(code({'json':['x']}),'')

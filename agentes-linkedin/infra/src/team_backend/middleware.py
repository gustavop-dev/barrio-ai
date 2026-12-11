import logging
import time
import uuid
from django.conf import settings
from django.contrib.auth import SESSION_KEY
from django.utils import timezone
logger=logging.getLogger('team_backend.http')

class RequestIdMiddleware:
    def __init__(self,get_response):self.get_response=get_response
    def __call__(self,request):
        request.request_id=str(uuid.uuid4());start=time.monotonic()
        response=self.get_response(request)
        response['X-Request-ID']=request.request_id
        # Never log headers, query strings, request bodies or generated answers.
        logger.info('request_id=%s method=%s status=%s duration_ms=%.1f',request.request_id,request.method,response.status_code,(time.monotonic()-start)*1000)
        return response

# The local day the PWA's session was last renewed (SessionRenewalMiddleware).
RENEWED_KEY='_renovada'

class SessionRenewalMiddleware:
    """Slides the PWA's session cookie (ACC-06): it lasts SESSION_COOKIE_AGE from the last day it was used, as the app's
    device token never expires. The first answered request of each day with a signed-in session writes the day into it, so
    SessionMiddleware saves it and sends the cookie again with its whole age: one session write a day, not one per request
    (no SESSION_SAVE_EVERY_REQUEST). Requests without the cookie (device tokens, services) and anonymous sessions are left
    alone; a logout (the session flushed) is never written back."""
    def __init__(self,get_response):self.get_response=get_response
    def __call__(self,request):
        response=self.get_response(request)
        session=getattr(request,'session',None)
        if session is None or settings.SESSION_COOKIE_NAME not in request.COOKIES or response.status_code>=500:return response
        if SESSION_KEY not in session:return response
        today=timezone.localdate().isoformat()
        if session.get(RENEWED_KEY)!=today:session[RENEWED_KEY]=today
        return response

import logging
import os
from aiohttp import web
from .servidor import build

# Agent logging can contain page content and confirmed answers; keep it out of service logs.
logging.disable(logging.CRITICAL)
web.run_app(build(os.environ.get('EXTERNO_TOKEN',''),os.environ.get('EXTERNO_DATOS','/datos')),
            host=os.environ.get('EXTERNO_HOST','127.0.0.1'),port=8791,access_log=None,print=None)

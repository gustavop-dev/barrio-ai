"""ASSUMED public ATS contracts. Every selector and success string needs observation before rollout."""
from dataclasses import dataclass
from urllib.parse import urlsplit
from . import greenhouse
from .contrato import ATS

@dataclass(frozen=True)
class Adapter:
    name:str
    form:str
    submit:str
    confirmation:str

# Form selectors OBSERVED 2026-12-15 on one public page each (Greenhouse job-boards: form#application-form, ~40 controls
# with employer questions; Lever: form#application-form with hCaptcha frames; Ashby: NO <form>, loose inputs and
# reCAPTCHA Enterprise frames). Submit buttons and confirmation texts remain ASSUMED. A captcha is never worked around:
# those pages stop for the member to send by hand.
ADAPTERS={
 'greenhouse':Adapter('greenhouse','form#application-form','button[type="submit"],input[type="submit"]','Application submitted'),
 'lever':Adapter('lever','form#application-form','button[type="submit"],input[type="submit"]','Application submitted'),
 'ashby':Adapter('ashby','form[data-testid="application-form"]','button[type="submit"]','Application submitted'),
}

def choose(url):return ADAPTERS.get(ATS.get(urlsplit(url).hostname,''))


async def run(session,adapter):
    session.result.engine=adapter.name
    if await session.page.locator(adapter.form).count()!=1:return False
    session.selector=adapter.form;confirmation=adapter.confirmation
    if adapter.name=='greenhouse' and await greenhouse.Greenhouse.matches(session):
        # The real board: its lists, file field and telephone are not native controls (greenhouse.py).
        session.dialect=greenhouse.Greenhouse();confirmation=session.dialect.confirmation
        await session.dialect.prepare(session)
    await session.fill()
    if session.result.state=='preguntas':return True
    # Stable public adapters handle one page only; a multi-step page belongs to the generic engine.
    if await session.page.locator(adapter.form).locator(adapter.submit).count()!=1:return False
    await session.ready(adapter.submit,confirmation)
    return True

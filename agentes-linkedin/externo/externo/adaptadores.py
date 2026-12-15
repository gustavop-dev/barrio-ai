"""ASSUMED public ATS contracts. Every selector and success string needs observation before rollout."""
from dataclasses import dataclass
from urllib.parse import urlsplit
from .contrato import ATS

@dataclass(frozen=True)
class Adapter:
    name:str
    form:str
    submit:str
    confirmation:str

# ASSUMED selectors: never interpret a partial match as evidence of a supported form.
ADAPTERS={
 'greenhouse':Adapter('greenhouse','form#application_form','button[type="submit"],input[type="submit"]','Application submitted'),
 'lever':Adapter('lever','form.application-form','button[type="submit"],input[type="submit"]','Application submitted'),
 'ashby':Adapter('ashby','form[data-testid="application-form"]','button[type="submit"]','Application submitted'),
}

def choose(url):return ADAPTERS.get(ATS.get(urlsplit(url).hostname,''))


async def run(session,adapter):
    session.result.engine=adapter.name
    if await session.page.locator(adapter.form).count()!=1:return False
    session.selector=adapter.form
    await session.fill()
    if session.result.state=='preguntas':return True
    # Stable public adapters handle one page only; a multi-step page belongs to the generic engine.
    if await session.page.locator(adapter.form).locator(adapter.submit).count()!=1:return False
    await session.ready(adapter.submit,adapter.confirmation)
    return True

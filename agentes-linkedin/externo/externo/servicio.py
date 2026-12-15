"""One run at a time, one temporary profile per run. Persistent data contains only attempt identifiers."""
import asyncio
import tempfile
from pathlib import Path
from . import adaptadores, generico
from .contrato import Request, Result, Stop
from .navegacion import browser
from .registro import Ledger

class Service:
    def __init__(self,data,opener=browser,generic=generico.run,local=False):
        self.data=Path(data);self.data.mkdir(parents=True,exist_ok=True)
        self.ledger=Ledger(self.data/'attempts.sqlite3');self.lock=asyncio.Lock()
        self.opener,self.generic,self.local=opener,generic,local
    async def run(self,data):
        request=Request(data,local=self.local)
        async with self.lock:
            if self.ledger.contains(request.application_id):
                return Result(reason='Ya hubo un intento para esta postulación; revisa el resultado a mano.',attempted=True)
            result=Result()
            try:
                async with asyncio.timeout(180):
                    with tempfile.TemporaryDirectory(prefix='externa-') as work:
                        (Path(work)/request.filename).write_bytes(request.resume)
                        async with self.opener(request,self.ledger,work) as session:
                            result=session.result
                            adapter=adaptadores.choose(session.page.url)
                            if adapter is None or not await adaptadores.run(session,adapter):await self.generic(session)
            except Stop as exc:result.state='detenida';result.reason=str(exc)
            except TimeoutError:result.state='detenida';result.reason='Se agotó el tiempo de la postulación; revisa el estado antes de continuar.'
            except Exception:result.state='detenida';result.reason='No se pudo comprobar la página; se detuvo la postulación.'
            return result

"""One run at a time, one temporary profile per run. Persistent data contains only attempt identifiers.

An assisted run (the site asks for a human check) fills the form and leaves it open on a screen of its own; the answer
comes back as soon as the form waits (`verificacion`), and the run goes on in the background until the member sends,
cancels or the time ends. Its outcome is asked for with `status`. Meanwhile the one browser is taken: any other run
answers `busy` at once, without touching anything."""
import asyncio
import tempfile
from collections import OrderedDict
from pathlib import Path
from . import adaptadores, generico, vista
from .contrato import Request, Result, Stop
from .navegacion import browser
from .registro import Ledger

class Service:
    def __init__(self,data,opener=browser,generic=generico.run,local=False,token='',view=vista.View,hold_seconds=vista.MINUTES*60):
        self.data=Path(data);self.data.mkdir(parents=True,exist_ok=True)
        self.ledger=Ledger(self.data/'attempts.sqlite3');self.lock=asyncio.Lock()
        self.opener,self.generic,self.local=opener,generic,local
        self.token,self.view,self.hold_seconds=token,view,hold_seconds
        self.active=None;self.task=None;self.finished=OrderedDict()

    async def run(self,data):
        request=Request(data,local=self.local)
        if self.active is not None:return Result(busy=True,reason='Hay una verificación en curso; se reintenta después.')
        if not request.assisted:
            async with self.lock:return await self._run(request)
        # Assisted: answer when the form waits for the member (or the run ended before that); the rest goes on behind.
        request.hold=vista.Hold(self.hold_seconds);self.active=request
        self.task=asyncio.create_task(self._assist(request))
        waiting=asyncio.create_task(request.hold.ready.wait())
        await asyncio.wait({self.task,waiting},return_when=asyncio.FIRST_COMPLETED)
        waiting.cancel()
        if self.task.done():return self.finished.get(request.application_id) or Result(reason='No se pudo preparar la verificación.')
        return Result(state='verificacion',seconds_left=request.hold.left(),captcha=True)

    async def _assist(self,request):
        view=None;result=Result()
        try:
            async with self.lock:
                if self.view is not None:
                    view=self.view(self.token,request.application_id);request.screen=(await view.start()).screen
                result=await self._run(request,seconds=180+self.hold_seconds)
        except Exception:result=Result(reason='No se pudo abrir la vista de la verificación.')
        finally:
            if view is not None:
                try:await view.stop()
                except Exception:pass
            self.finished[request.application_id]=result
            while len(self.finished)>50:self.finished.popitem(last=False)
            self.active=None

    def status(self,identifier):
        if self.active is not None and self.active.application_id==identifier:
            waiting=self.active.hold.ready.is_set()
            return Result(state='verificacion' if waiting else 'detenida',busy=not waiting,captcha=True,seconds_left=self.active.hold.left(),
                          reason='' if waiting else 'La verificación se está preparando.')
        if identifier in self.finished:return self.finished[identifier]
        if self.ledger.contains(identifier):
            return Result(reason='Ya hubo un intento para esta postulación; revisa el resultado a mano.',attempted=True)
        return None

    def cancel(self,identifier):
        if self.active is not None and self.active.application_id==identifier:self.active.hold.cancel.set();return True
        return False

    async def close(self):
        if self.active is not None:self.active.hold.cancel.set()
        if self.task is not None:
            try:await asyncio.wait_for(self.task,20)
            except Exception:pass

    async def _run(self,request,seconds=180):
        if self.ledger.contains(request.application_id):
            return Result(reason='Ya hubo un intento para esta postulación; revisa el resultado a mano.',attempted=True)
        result=Result()
        try:
            async with asyncio.timeout(seconds):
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

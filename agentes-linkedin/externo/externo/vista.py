"""The remote view of one assisted application: a virtual screen of its own, x11vnc on the loopback without a VNC
password, and a small web server bridging noVNC's WebSocket to it. Every request must carry X-Pantalla-Clave =
HMAC-SHA256(EXTERNO_TOKEN, 'pantalla:' + application id): the backend hands it to the proxy for a browser that holds the
member's session, so the member's browser never has it. Same design as the navegador's hand login (conexion.py); this
browser never holds a LinkedIn session. Nothing here is logged."""
import asyncio
import hashlib
import hmac
import os
import time
from pathlib import Path

from aiohttp import WSMsgType, web

HEADER='X-Pantalla-Clave'
SIZE='1280x900'
SCREEN=os.environ.get('EXTERNO_PANTALLA',':77')
VNC_PORT=5977
VIEW_PORT=8792
NOVNC=Path(os.environ.get('EXTERNO_NOVNC','/usr/share/novnc'))
MINUTES=15


def view_key(token,identifier):
    return hmac.new(token.encode(),('pantalla:'+identifier).encode(),hashlib.sha256).hexdigest()


class Hold:
    """How long the filled form waits for the member, and the two signals around it."""
    def __init__(self,seconds=MINUTES*60):
        self.ready=asyncio.Event();self.cancel=asyncio.Event();self.until=time.monotonic()+seconds
    def left(self):return max(0,int(self.until-time.monotonic()))


async def port_open(port):
    try:
        _,writer=await asyncio.wait_for(asyncio.open_connection('127.0.0.1',port),1)
        writer.close();return True
    except (OSError,asyncio.TimeoutError):return False


async def until(check,seconds=10.0):
    for _ in range(int(seconds/0.25)):
        if await check():return True
        await asyncio.sleep(0.25)
    return False


class View:
    """Screen, x11vnc and bridge for one application; `screen` is what the browser draws on."""
    def __init__(self,token,identifier,host='0.0.0.0'):
        self.key=view_key(token,identifier).encode();self.host=host;self.screen=SCREEN
        self.procs=[];self.runner=None;self.sockets=set();self.closing=False

    async def start(self):
        number=self.screen.lstrip(':').split('.')[0]
        for stale in (Path(f'/tmp/.X{number}-lock'),Path(f'/tmp/.X11-unix/X{number}')):
            try:stale.unlink(missing_ok=True)
            except OSError:pass
        quiet={'stdout':asyncio.subprocess.DEVNULL,'stderr':asyncio.subprocess.DEVNULL}
        self.procs.append(await asyncio.create_subprocess_exec('Xvfb',self.screen,'-screen','0',SIZE+'x24','-nolisten','tcp',**quiet))
        async def screen_up():return Path(f'/tmp/.X11-unix/X{number}').exists()
        if not await until(screen_up):raise RuntimeError('La pantalla virtual no arrancó.')
        self.procs.append(await asyncio.create_subprocess_exec('x11vnc','-display',self.screen,'-localhost','-rfbport',str(VNC_PORT),
            '-nopw','-forever','-nevershared','-dontdisconnect','-quiet',**quiet))
        if not await until(lambda:port_open(VNC_PORT)):raise RuntimeError('La vista remota no arrancó.')
        self.runner=web.AppRunner(self.app(),access_log=None,shutdown_timeout=2)
        await self.runner.setup();await web.TCPSite(self.runner,self.host,VIEW_PORT).start()
        return self

    def app(self):
        @web.middleware
        async def guard(request,handler):
            if self.closing or not hmac.compare_digest(request.headers.get(HEADER,'').encode(),self.key):
                return web.Response(status=403,text='sin permiso')
            return await handler(request)

        async def bridge(request):
            ws=web.WebSocketResponse(protocols=('binary',),heartbeat=30);await ws.prepare(request)
            try:reader,writer=await asyncio.wait_for(asyncio.open_connection('127.0.0.1',VNC_PORT),5)
            except (OSError,asyncio.TimeoutError):
                await ws.close();return ws
            self.sockets.add(ws)
            async def to_vnc():
                async for message in ws:
                    if message.type==WSMsgType.BINARY:
                        writer.write(message.data);await writer.drain()
            async def to_browser():
                while data:=await reader.read(65536):await ws.send_bytes(data)
            tasks=[asyncio.create_task(to_vnc()),asyncio.create_task(to_browser())]
            try:await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
            finally:
                for task in tasks:task.cancel()
                await asyncio.gather(*tasks,return_exceptions=True)
                writer.close();await ws.close();self.sockets.discard(ws)
            return ws

        app=web.Application(middlewares=[guard]);app.router.add_get('/websockify',bridge)
        if NOVNC.is_dir():app.router.add_static('/',NOVNC)
        return app

    async def stop(self):
        self.closing=True
        for ws in list(self.sockets):
            try:await asyncio.wait_for(ws.close(),3)
            except Exception:pass
        if self.runner is not None:
            try:await asyncio.wait_for(self.runner.cleanup(),5)
            except Exception:pass
            self.runner=None
        for proc in reversed(self.procs):
            try:
                proc.terminate();await asyncio.wait_for(proc.wait(),5)
            except ProcessLookupError:pass
            except Exception:
                try:proc.kill()
                except ProcessLookupError:pass
        self.procs=[]

"""Single authenticated operation. No request, answer, résumé or model transcript logging."""
import hmac
from aiohttp import web
from .contrato import Stop
from .servicio import Service


def build(token,data,service=None):
    if not token or len(token)<24:raise ValueError('EXTERNO_TOKEN debe tener al menos 24 caracteres.')
    service=service or Service(data)
    @web.middleware
    async def auth(request,handler):
        scheme,_,given=request.headers.get('Authorization','').partition(' ')
        if scheme.lower()!='bearer' or not given:return web.json_response({'reason':'Falta el token.'},status=401)
        if not hmac.compare_digest(given.encode(),token.encode()):return web.json_response({'reason':'Token incorrecto.'},status=403)
        return await handler(request)
    async def run(request):
        try:result=await service.run(await request.json())
        except (Stop,ValueError,TypeError):return web.json_response({'reason':'Solicitud inválida.'},status=400)
        return web.json_response(result.payload())
    app=web.Application(middlewares=[auth],client_max_size=4*1024*1024)
    app.router.add_post('/v1/postulaciones',run)
    return app

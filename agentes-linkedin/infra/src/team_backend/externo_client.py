"""One private HTTP operation; no browser paths, session cookies or caller-selected domains cross this boundary."""
import ipaddress
import os
import re
import socket
from urllib.parse import urljoin, urlsplit
import httpx

ATS={'boards.greenhouse.io','job-boards.greenhouse.io','jobs.lever.co','jobs.ashbyhq.com'}


def host(url):
    try:
        u=urlsplit(url);name=(u.hostname or '').lower()
        if u.scheme!='https' or u.username or u.password or u.port not in (None,443):raise ValueError()
        if not re.fullmatch(r'[a-z0-9-]+(?:\.[a-z0-9-]+)+',name):raise ValueError()
        if any(name==s or name.endswith('.'+s) for s in ('linkedin.com','localhost','local','internal')):raise ValueError()
        try:ipaddress.ip_address(name)
        except ValueError:pass
        else:raise ValueError()
        return name
    except (TypeError,ValueError):raise ValueError('El enlace externo no es un dominio HTTPS de empleador permitido.') from None


def public_host(name):
    addresses=socket.getaddrinfo(name,443,type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(row[4][0]).is_global for row in addresses):
        raise ValueError('El dominio externo no resuelve a una dirección pública.')


class Client:
    def __init__(self):
        self.url=os.environ.get('EXTERNO_URL','').rstrip('/');self.token=os.environ.get('EXTERNO_TOKEN','')
        if not self.url or not self.token:raise ValueError('Falta configurar EXTERNO_URL y EXTERNO_TOKEN.')
    def domains(self,url):
        """Inspect only explicit HTTP redirects. Never grant an entire ATS family or wildcard in advance."""
        original=host(url);allowed=[original]
        with httpx.Client(timeout=15,follow_redirects=False,trust_env=False) as client:
            for _ in range(5):
                name=host(url);public_host(name)
                response=client.head(url)
                if response.status_code not in (301,302,303,307,308):return allowed
                target=urljoin(url,response.headers.get('location',''));next_host=host(target)
                if next_host!=original and next_host not in ATS:raise ValueError('El enlace redirige a un dominio no autorizado.')
                if next_host not in allowed:allowed.append(next_host)
                url=target
        raise ValueError('El enlace supera el máximo de redirecciones.')
    def run(self,payload):
        with httpx.Client(timeout=200,follow_redirects=False,trust_env=False) as client:
            response=client.post(self.url+'/v1/postulaciones',json=payload,headers={'Authorization':'Bearer '+self.token})
            response.raise_for_status()
            data=response.json()
        if not isinstance(data,dict) or data.get('state') not in ('enviada','lista_para_enviar','preguntas','detenida'):
            raise ValueError('El servicio devolvió un estado inválido.')
        if type(data.get('attempted')) is not bool:raise ValueError('El servicio no confirmó si hubo intento.')
        if not isinstance(data.get('fields'),dict) or not isinstance(data.get('questions'),list):raise ValueError('Resultado externo inválido.')
        return data

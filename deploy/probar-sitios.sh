#!/usr/bin/env bash
# Smoke test of deploy/Caddyfile on this machine, without touching the server: the office's site must answer exactly
# as before with EMPLEO_DOMAIN unset and set, and the second site must serve the «02» PWA and reach the same API.
# Needs docker. Usage: deploy/probar-sitios.sh   (from the repository root; builds empleo/ once)
set -euo pipefail
cd "$(dirname "$0")/.."
N=barrio-prueba-sitios-$$
limpiar() { docker rm -f $N-web $N-api $N-empleo $N-externo > /dev/null 2>&1 || true; docker network rm $N > /dev/null 2>&1 || true; rm -rf "$T"; }
T=$(mktemp -d); trap limpiar EXIT
mkdir -p "$T/srv" && echo 'OFICINA' > "$T/srv/index.html"
# The fake backend lets the remote view through only with the member's session, and hands the key the service checks.
cat > "$T/api.caddy" << 'FIN'
{
	auto_https off
	admin off
}
:8787 {
	@permitir path /api/v1/empleo/pantalla/permitir
	handle @permitir {
		@sesion header Cookie sesion=si
		handle @sesion {
			header X-Pantalla-Clave clave-del-backend
			respond "ok" 200
		}
		respond "no" 401
	}
	respond "API {path}"
}
FIN
printf '{\n\tauto_https off\n\tadmin off\n}\n:8792 {\n\trespond "VISTA {path} clave={header.X-Pantalla-Clave}"\n}\n' > "$T/externo.caddy"
# A clean context with only what the image needs: works the same with or without BuildKit's per-Dockerfile ignore file.
mkdir -p "$T/ctx" && tar -c --exclude=node_modules --exclude=dist --exclude=coverage empleo compartido | tar -x -C "$T/ctx"
docker build -q -f "$T/ctx/empleo/Dockerfile" -t $N-empleo "$T/ctx" > /dev/null 2>&1
docker network create $N > /dev/null
docker run -d --name $N-api --network $N --network-alias api -v "$T/api.caddy":/etc/caddy/Caddyfile:ro caddy:2 > /dev/null
docker run -d --name $N-empleo --network $N --network-alias empleo -v "$PWD/deploy/Caddyfile.empleo":/etc/caddy/Caddyfile:ro \
  $N-empleo caddy run --config /etc/caddy/Caddyfile --adapter caddyfile > /dev/null
docker run -d --name $N-externo --network $N --network-alias externo -v "$T/externo.caddy":/etc/caddy/Caddyfile:ro caddy:2 > /dev/null
fallos=0
vista() { docker exec $N-web wget -q -O - --header "Host: $1" --header "X-Pantalla-Clave: falsa" ${2:+--header "Cookie: $2"} "http://127.0.0.1/verificar/vnc.html" 2> /dev/null || echo "ERROR"; }
pedir() { docker exec $N-web wget -q -O - --header "Host: $1" "http://127.0.0.1$2" 2> /dev/null || echo "ERROR"; }
esperar() { for _ in $(seq 1 30); do pedir oficina.localhost / | grep -q . && return; sleep 0.3; done; }
comprobar() { # description, got, expected substring
  if grep -q "$3" <<< "$2"; then echo "ok    $1"; else echo "FALLA $1 (llegó: ${2:0:80})"; fallos=$((fallos + 1)); fi
}
ronda() { # label, extra docker args
  docker rm -f $N-web > /dev/null 2>&1 || true
  docker run -d --name $N-web --network $N -e BARRIO_DOMAIN=http://oficina.localhost "${@:2}" \
    -v "$PWD/deploy/Caddyfile":/etc/caddy/Caddyfile:ro -v "$T/srv":/srv:ro caddy:2 > /dev/null
  esperar
  comprobar "$1: la oficina sirve su página" "$(pedir oficina.localhost /)" OFICINA
  comprobar "$1: la oficina sirve su página en una ruta interna" "$(pedir oficina.localhost /tu-turno)" OFICINA
  comprobar "$1: la oficina llega al API" "$(pedir oficina.localhost /api/v1/x)" 'API /api/v1/x'
  comprobar "$1: la oficina llega al admin" "$(pedir oficina.localhost /admin/)" 'API /admin/'
}
ronda "sin EMPLEO_DOMAIN"
if pedir empleo.localhost / | grep -q '<title>02'; then echo "FALLA sin EMPLEO_DOMAIN: otro nombre recibe la PWA 02"; fallos=$((fallos + 1))
else echo "ok    sin EMPLEO_DOMAIN: otro nombre no recibe la PWA 02"; fi
ronda "con EMPLEO_DOMAIN" -e EMPLEO_DOMAIN=http://empleo.localhost
comprobar "el sitio 02 sirve su PWA" "$(pedir empleo.localhost /)" '02'
comprobar "el sitio 02 sirve su PWA en una ruta interna" "$(pedir empleo.localhost /ofertas)" '02'
comprobar "el sitio 02 sirve su manifiesto" "$(pedir empleo.localhost /manifest.webmanifest)" '"name"'
comprobar "el sitio 02 llega al API" "$(pedir empleo.localhost /api/v1/empleo/resumen)" 'API /api/v1/empleo/resumen'
comprobar "el sitio 02 no expone el admin" "$(pedir empleo.localhost /admin/)" '<!doctype html\|<!DOCTYPE html'
comprobar "la vista remota no pasa sin la sesión del miembro" "$(vista empleo.localhost)" 'ERROR'
comprobar "la vista remota pasa con su sesión y lleva la clave del backend, no la del navegador" "$(vista empleo.localhost sesion=si)" 'VISTA /vnc.html clave=clave-del-backend'
comprobar "la oficina no da paso a la vista remota" "$(vista oficina.localhost sesion=si)" 'OFICINA'
[ "$fallos" = 0 ] && echo "Todo bien." || { echo "$fallos comprobaciones fallaron."; exit 1; }

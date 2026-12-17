# Postulaciones externas — fase 5

Implementación apagada por defecto, **sin aceptación contra sitios reales**. No se envió ninguna solicitud real.
Los cambios están en `feat/postulaciones-externas`, sin commit. No se modificó `deploy/` ni se publicó una imagen.
La aceptación del plan (10 confirmaciones reales aprobadas) sigue pendiente.

## Diseño y controles

`postulaciones.send` conserva el bloqueo de cuenta y deriva el canal `externa` a `postulaciones_externas.send`.
`externo_client.Client` llama a un único `POST /v1/postulaciones`, con `Authorization: Bearer EXTERNO_TOKEN`.
El servicio `agentes-linkedin/externo` admite una ejecución simultánea. Cada operación crea un directorio temporal,
un perfil Chromium vacío y un workspace con el currículum; los destruye al terminar. No recibe rutas de perfiles,
cookies, credenciales del empleador ni sesiones de otros navegadores. La imagen copia exclusivamente
`formularios_empleo.py` del backend para usar **el mismo `Question`, `FormPage` y `read_form`**, sin Django.

| Regla | Implementación |
| --- | --- |
| Apagado por defecto y alcance por cuenta | `postulaciones.sending_enabled(account, channel)`: `POSTULACIONES_ENABLED`, lista `POSTULACIONES_CUENTAS` y `POSTULACIONES_EXTERNAS_ENABLED=false`. El interruptor de LinkedIn es independiente. |
| Oferta de hasta tres días, distinta de `no_apta`, propietario, miembro activo, pausa y currículum | `_send_guard`, antes de abrir el servicio y antes de autorizar la operación. `expires_at` limita además el envío a la vigencia de la oferta y a 180 segundos desde la autorización. |
| Tope diario compartido | `_send_guard`: cuenta envíos manuales e intentos inciertos de ambos canales durante 24 horas, bajo bloqueo de cuenta. |
| Nunca dos intentos | `submit_attempted_at` en backend y `externo/registro.py`: SQLite durable reclama `application_id` antes del clic. Un timeout autorizado conserva el intento. No hay reintentos HTTP automáticos. |
| Teléfono confirmado | `postulaciones_externas.send` exige `empleo.telefono`; servicio comprueba fuente y coincidencia con `member.phone` para los controles telefónicos. |
| Respuestas sin inventar | Backend reutiliza `respuestas_empleo.answer_form` y `verify`; servicio solo acepta coincidencia exacta de texto, tipo, opciones y fuente del banco. Los valores prellenados no son fuentes. |
| Preguntas y reanudación | Resultado `preguntas` → verificador → `_ask_send` → `preguntas.ask`, estado `esperando_miembro`, `question_refs` y gancho `question_changed`. Una respuesta confirmada reencola `send_job_application`; repetir una pregunta ya verificada sin avance detiene el ciclo. |
| Aprobación | Sin aprobación: llena/verifica y devuelve `lista_para_enviar`, traducida a `lista`. Aprobar reabre con perfil nuevo. Hash de revisión incluye preguntas, valores, fuentes, archivo y URL/dominios. Un cambio revoca aprobación. `POSTULACIONES_SIN_APROBACION=true` omite solo esta aprobación. |
| Dominios | Backend deriva el host de `apply_url` e inspecciona hasta cinco redirecciones HEAD, sin cookies. Solo añade hosts ATS exactos observados: `boards.greenhouse.io`, `job-boards.greenhouse.io`, `jobs.lever.co`, `jobs.ashbyhq.com`. Guarda `form.apply_url` y `form.allowed_domains`. Otro host detiene. Sin comodines, IP literal, HTTP público ni LinkedIn. |
| Escrituras antes de aprobación | `Session.route` bloquea escrituras durante la carga inicial y todas las peticiones después de leer el formulario, incluso GET. Solo el envío nativo verificado abre la puerta. WebSockets y service workers bloqueados. Un wizard que necesita red durante llenado se detiene. |
| Cuenta/login, captcha, pagos, pruebas, documentos oficiales o banco | `politica.check` antes de actuar; también comprueba las preguntas de la herramienta. Expresiones conservadoras ASSUMED en español/inglés. No hay resolución de captcha ni creación de cuentas. |
| Éxito | Solo tras clic autorizado, una confirmación visible exacta y desaparición del formulario. La declaración del modelo no prueba envío. Sin confirmación, `detenida` con `attempted=true`. |
| Límites | 20 pasos / 120 s del agente; 180 s de operación completa; una ejecución simultánea. Cuerpos HTTP hasta 4 MiB, currículum menor de 2 MiB. |
| Consumo | Las respuestas/verificación del backend usan presupuestos/precios existentes de `knowledge.providers`. Browser-use llama directamente a Anthropic: `form.external_runs` registra propósito `job-application-external`, motor, pasos, tokens y costo reportados. No se inventa un débito del presupuesto del backend. Cancelación sin reporte: `cost=null`, motivo de uso no disponible y `model_steps_unavailable=true`; `steps` conserva solo los pasos nativos observados en ese caso. |

La aprobación y el estado de la oferta se comprueban al iniciar la operación autorizada; el contrato de una sola
operación no consulta de nuevo la elegibilidad del backend mientras está en vuelo. La vigencia sí se vuelve a
comprobar antes del clic con `expires_at`. La autorización dura como máximo 180 segundos.

## Contrato

La solicitud contiene `application_id` estable, `apply_url`, `allowed_domains`, `answers` (clave exacta de pregunta →
`text`, `kind`, `options`, `answer`, `source`), `member` (teléfono con fuente),
`resume: {name, base64}`, `approved` booleano, `review` de la preparación anterior y `expires_at` ISO con zona.
No contiene rutas locales del backend. El currículum y los datos del miembro son privados; no se registran cuerpos
HTTP, contenido de páginas ni transcripciones del agente en logs del servicio.

Respuesta: `state` (`enviada|lista_para_enviar|preguntas|detenida`), `questions` (mismo modelo de pregunta),
`fields` (etiqueta → valor), `confirmation`, `confirmation_url`, `reason`, `steps`, `cost`, `usage`,
`attempted`, `review` y `engine`. El backend conserva resultados y dominios en `JobApplication.form`, usando los
campos existentes; no hay migración. Los campos de la revisión quedan en `form.external_fields`.

## Motores y supuestos pendientes

**Todos los selectores de ATS son ASSUMED. No se observaron estos sitios desde el sandbox.**

| Plataforma | Contrato local supuesto |
| --- | --- |
| Greenhouse | `form#application_form`; un único `button[type=submit]` o `input[type=submit]`. |
| Lever | `form.application-form`; un único `button[type=submit]` o `input[type=submit]`. |
| Ashby | `form[data-testid=application-form]`; un único `button[type=submit]`. |

Son adaptadores de una página con controles HTML nativos etiquetados. Si no coinciden, pasan al motor genérico o se
detienen. Los nombres de campos no se convierten en respuestas por intuición. Las etiquetas de currículum, la
semántica de `Next/Continue/Siguiente/Continuar` con `type=button`, los controles de radio/select y el texto de
confirmación **`Application submitted`** también son ASSUMED. No se afirma que sean los mensajes reales de esos ATS.
No se usan APIs privadas. Widgets no nativos, iframes, dominios de CDN/API no autorizados, validaciones con red,
redirecciones JavaScript a hosts no descubiertos por HEAD y otros textos de confirmación pueden detenerse.
Los pasos previos de un wizard deben conservar sus campos en el DOM: se vuelven a verificar antes del envío.

El motor genérico está aislado detrás de `generico.create_agent` y se prueba con un runner de acciones guionadas,
**no con un LLM falso integrado a browser-use**. Recibe datos por `sensitive_data`, workspace para el archivo,
`Browser(cdp_url=..., allowed_domains=[...])`, `ChatAnthropic('claude-sonnet-5-5')` y esquema de salida tipado.
El endpoint CDP pertenece al Chromium efímero que acaba de crear el servicio. El agente puede inspeccionarlo y
sus herramientas llaman al llenado/avance verificado; la carga real usa el control nativo de archivo del workspace.
El prompt explica `upload_file` y prohíbe obedecer instrucciones de la página. El resumen del modelo no autoriza nada.
`preguntar_al_miembro` y `listo_para_enviar` fijan el resultado y disparan una cancelación controlada de la tarea.
`llenar_formulario`, `avanzar_formulario` y `detener` completan la interfaz.

Browser-use ejecuta Python arbitrario como el usuario del proceso: ni `allowed_domains`, el prompt ni los hooks de
Playwright constituyen un sandbox del código Python. Los controles de red descritos se aplican al contexto Chromium
creado por el servicio, no a procesos o sockets que un REPL malicioso pudiera abrir por su cuenta. Antes de activar
el motor genérico hay que validar el aislamiento del contenedor y la salida de red; no montar repositorios, secretos
ajenos ni ningún perfil existente. Estas pruebas no demuestran resistencia general a prompt injection: demuestran
procedencia, bloqueo de envíos del contexto y paradas bajo la interfaz controlada, con un fixture adversarial.

## browser-use 1.0.12: evidencia y límites

El pin es **`browser-use==1.0.12`**, Python ≥3.11, MIT según la [publicación de PyPI](https://pypi.org/project/browser-use/1.0.12/).
**No se pudo instalar ni inspeccionar una instalación de esa versión**: PyPI falló por DNS y el paquete no estaba en
la caché. Tampoco se pudo generar `uv.lock`; CI y Docker usan `uv sync` y mantienen el pin exacto del paquete principal.
Las dependencias transitivas aún no tienen lock; generarlo y revisar ese lock es una tarea pendiente antes de servir.

Se contrastó la interfaz contra los archivos del **tag oficial 1.0.12**, no contra una versión instalada:

- [agent/service.py](https://raw.githubusercontent.com/browser-use/browser-use/1.0.12/browser_use/agent/service.py): `tools`, `sensitive_data`, `workspace`, `output_model_schema`; `run(max_steps, timeout)`. El esquema debe ser un tipo compatible con Pydantic, no un diccionario JSON Schema sin envolver.
- [browser/browser.py](https://raw.githubusercontent.com/browser-use/browser-use/1.0.12/browser_use/browser/browser.py): `Browser()` usa cloud por defecto; se conecta explícitamente al CDP local propio. `allowed_domains`, `keep_alive` y `stop()` existen.
- [tools.py](https://raw.githubusercontent.com/browser-use/browser-use/1.0.12/browser_use/tools.py): `@tools.action` existe; **`ActionResult(is_done=True)` fue eliminado**. Por eso las paradas cancelan la tarea desde el servicio.
- [agent/views.py](https://raw.githubusercontent.com/browser-use/browser-use/1.0.12/browser_use/agent/views.py): `structured_output`, `number_of_steps()`, `usage` (`input`, `output`, `cache_read`, `cache_write`, `requests`) y `cost_usd`.

`tests/test_library_contract.py` comprueba firmas, versión y registro de herramientas cuando el paquete está instalado.
En este sandbox se omitió explícitamente ese test. La integración efectiva de browser-harness/CDP, la cancelación del
runner real y su consumo tras cancelar siguen sin verificar; no se hizo ninguna llamada real de modelo.

## Ejecución local

Desde este worktree, en un entorno que permita descargar dependencias y abrir sockets:

```bash
cd agentes-linkedin/externo
uv sync
uv lock
uv run playwright install chromium
PYTHONPATH=../infra/src uv run python -m unittest discover -s tests -t . -v
EXTERNO_TOKEN=synthetic-local-token-at-least-24-chars EXTERNO_DATOS=.datos \
  PYTHONPATH=../infra/src uv run python -m externo
```

El token del ejemplo es solo sintético. Configurar uno privado en uso real; no guardarlo en Git.
El servicio local escucha `127.0.0.1:8791`. Para el motor genérico hace falta `ANTHROPIC_API_KEY`; adaptadores y tests
no necesitan proveedor. Configurar `ANONYMIZED_TELEMETRY=false` y `DO_NOT_TRACK=1` (la imagen y CI ya los fijan).
Las pruebas usan únicamente fixtures locales y datos sintéticos.

Backend: `EXTERNO_URL=http://externo:8791`, `EXTERNO_TOKEN` y `POSTULACIONES_EXTERNAS_ENABLED=true`, además de
`POSTULACIONES_ENABLED=true` y el alcance por cuenta existente. `POSTULACIONES_ENVIO_ENABLED` no habilita externas.
El comando existente elige el canal de la oferta:

```bash
cd agentes-linkedin/infra
uv run python manage.py postulaciones CUENTA OFERTA_UUID --navegador --curriculum RESUME_UUID
```

## Qué necesita servirlo (sin modificar deploy)

Construcción prevista desde el worktree:

```bash
docker build --build-context formulario=./agentes-linkedin/infra/src/team_backend \
  -t barrio-externo:local ./agentes-linkedin/externo
```

No se construyó ni publicó esta imagen. Necesita su propio servicio Compose con esa imagen, usuario sin privilegios,
`init: true`, red privada accesible por el backend, `EXTERNO_HOST=0.0.0.0`, token, clave de Anthropic y un volumen
**exclusivo** para `/datos` (SQLite de intentos). No borrar ese volumen al recrear: perderlo elimina la protección
ante un rollback del backend. No configurar `ports:` ni proxy público; el puerto interno es 8791. No montar perfiles,
cookies, almacenamiento de otro navegador, `.env` del backend ni el socket Docker. El workspace/perfil es temporal,
no el volumen de intentos. Configurar límites de procesos/memoria, espacio temporal y salida de red separada.

El servidor actual tiene **4 GB / 1 vCPU y aproximadamente 800 MB libres**; este servicio añade su propio Chromium,
Playwright y, en genérico, browser-harness/REPL. No se midió su RSS aquí ni se afirma que quepa en esos 800 MB.
El propietario añadirá swap. Hay que medir una ejecución completa y el peor caso junto a los navegadores actuales
antes de habilitarlo; una sola ejecución simultánea limita concurrencia, no garantiza memoria suficiente. La swap
no añade CPU y puede empeorar tiempos. La imagen y el comportamiento bajo límites de recursos están sin verificar.

## Verificación realizada (15/12/2026)

Todo se ejecutó dentro de `/home/cerrotico/personal/barrio-ai/.wt/postulaciones-externas`.
No se ejecutó la suite completa del backend. Se copiaron distribuciones ya disponibles de la caché de uv a `.cache/uv`
dentro del worktree y se expusieron con `.pth` en venvs locales para las pruebas sin instalación de paquetes nuevos.
Esto permitió ejecutar pruebas sin red; **no sustituye `uv sync --frozen` ni prueba el conjunto resuelto de dependencias**.

Comandos efectivos y resultados:

```bash
# Desde la raíz del worktree: 17 OK; 1 omitida por browser-use ausente.
PYTHONPATH=agentes-linkedin/infra/src:agentes-linkedin/externo TMPDIR="$PWD/.cache/tmp" \
  agentes-linkedin/externo/.venv/bin/python -m unittest \
  agentes-linkedin/externo/tests/test_contract.py agentes-linkedin/externo/tests/test_library_contract.py -v

# Desde agentes-linkedin/externo: 7 errores de infraestructura en setUp;
# socket.socket(...): PermissionError [Errno 1] Operation not permitted. Chromium no llegó a iniciarse.
PYTHONPATH=../infra/src TMPDIR="$PWD/../../.cache/tmp" \
  PLAYWRIGHT_BROWSERS_PATH=/home/cerrotico/.cache/ms-playwright \
  .venv/bin/python -m unittest tests.test_local_browser -v

# Desde la raíz: Docker rechazó conectar al socket /var/run/docker.sock; no se creó contenedor.
docker run -d --rm --name externas-test-db -e POSTGRES_USER=knowledge -e POSTGRES_DB=knowledge \
  -e POSTGRES_PASSWORD=test-only-local -p 127.0.0.1:55531:5432 pgvector/pgvector:0.8.2-pg17
```

Para cada comando Django siguiente se usaron exactamente estas variables (desde `agentes-linkedin/infra`):

```bash
export DATABASE_URL=postgresql://knowledge:test-only-local@127.0.0.1:55531/knowledge
export DJANGO_SECRET_KEY=local-only-non-production-secret-0123456789
export LIVE_PROVIDERS=false LIVE_LINKEDIN_DIRECTO=false PYTHONPATH=src
export UV_CACHE_DIR="$PWD/../../.cache/uv"

# Falló instalando setuptools: DNS de pypi.org denegado, antes de ejecutar pruebas.
uv run python manage.py test team_backend.tests.test_postulaciones \
  team_backend.tests.test_postulaciones_envio team_backend.tests.test_postulaciones_evaluacion \
  team_backend.tests.test_postulaciones_externas --noinput

# Con dependencias de caché: 76 descubiertas en esa ejecución (77 tras añadir la prueba de progreso), ninguna ejecutada; PostgreSQL inaccesible al crear test DB.
uv run --no-sync python manage.py test team_backend.tests.test_postulaciones \
  team_backend.tests.test_postulaciones_envio team_backend.tests.test_postulaciones_evaluacion \
  team_backend.tests.test_postulaciones_externas --noinput

# Sin DB: 7 OK, comprobación de sistema sin problemas.
uv run --no-sync python manage.py test team_backend.tests.test_postulaciones_externas.ClientTests \
  team_backend.tests.test_postulaciones_envio.ApplicationProtocolTests --noinput
uv run --no-sync python manage.py check
uv run --no-sync python manage.py makemigrations --check --dry-run
```

Desde raíz: `python3 scripts/grafo/mermaid.py`, `python3 scripts/grafo/mermaid.py --check`,
validación AST de bindings del grafo, compilación Python de archivos tocados y `git diff --check`.
Grafo y bindings: OK. Compilación y diff: OK. `manage.py check`: sin problemas. Migraciones: «No changes detected», con advertencia de historial de DB inaccesible; no se añadió ningún campo.

No realizados: integración con browser-use instalado/LLM, Chromium y fixtures HTTP en funcionamiento, pruebas Django
con PostgreSQL, construcción Docker, medición de memoria, solicitudes reales, aceptación del empleador, CI remoto,
commit, push, PR ni cambios de producción. El job nuevo de CI instala Chromium y ejecuta las pruebas locales;
los otros jobs no se modificaron.

## Observado contra páginas reales (15/12/2026)

Un ensayo sin enviar, con respuestas ficticias, sobre tres ofertas aptas de la primera ronda:

- **Greenhouse** (`job-boards.greenhouse.io`): el formulario es `form#application-form`, con unas 40 casillas y muchas
  preguntas del empleador. Sin captcha visible.
- **Lever** (`jobs.lever.co/.../apply`): `form#application-form`, con marcos de hCaptcha.
- **Ashby** (`jobs.ashbyhq.com/.../application`): no hay `<form>`; las casillas están sueltas y carga reCAPTCHA Enterprise.
- Los tres cargan guiones, estilos y fuentes desde otros dominios: esas lecturas pasan solo durante la primera carga.

Consecuencia: un captcha nunca se esquiva, así que en Lever y Ashby el servicio prepara las respuestas y se detiene
para que el miembro envíe a mano. Los adaptadores fijos todavía no han llenado ningún formulario real de punta a
punta, y el motor genérico no se ha corrido con un modelo real.

## Verificación asistida (sitios con captcha)

Una verificación humana (reCAPTCHA, hCaptcha, Turnstile) nunca se resuelve ni se esquiva. El servicio lee y llena el formulario igual, y el envío lo hace el miembro:

1. Corrida de preparación: el resultado trae `captcha: true`; el backend lo guarda (`external_captcha`) y la postulación queda lista para el visto bueno.
2. Tras aprobar, el backend pide una corrida `assisted`: el servicio llena el formulario en una ventana real sobre una pantalla virtual propia (Xvfb), responde `verificacion` y lo deja abierto 15 minutos. No hace clic en nada más.
3. El miembro recibe el aviso en 02, abre «Abrir el formulario» (noVNC en `/verificar/`), pasa la verificación y presiona el botón de enviar del sitio.
4. El servicio da por enviada la postulación solo con la confirmación del sitio. Un envío que salió sin confirmación queda como intento y no se repite. Si nadie envía (tiempo agotado o «Cerrar sin enviar»), no hay intento y el formulario se puede preparar otra vez.

Mientras una verificación está abierta el servicio no corre nada más (`busy`).

Acceso a la vista: Caddy (sitio 02) pregunta a `GET /api/v1/empleo/pantalla/permitir` con la sesión del miembro; solo pasa si una postulación suya tiene la vista abierta, y la respuesta trae la clave por postulación (`X-Pantalla-Clave`, HMAC de `EXTERNO_TOKEN`) que el servicio exige en `externo:8792`. El navegador del miembro nunca la tiene. En una corrida asistida el navegador del servicio puede hablar con los dominios de la verificación (recaptcha.net, gstatic.com, google.com/recaptcha, hcaptcha.com, challenges.cloudflare.com) además de los del empleador.

Límites conocidos: solo los adaptadores fijos (Greenhouse, Lever) llegan a la verificación asistida; el motor genérico no. De los dos, solo el de Greenhouse está observado contra su formulario real (abajo); el de Lever sigue supuesto. El texto de confirmación de cada plataforma sigue siendo supuesto hasta observar un envío real. Un sitio puede puntuar bajo a un navegador automatizado aunque la verificación la pase una persona.

## Greenhouse: el tablero real

Observado el 15 y 16/12/2026 en un formulario público, solo lectura (`externo/greenhouse.py`):

- Las listas son un componente propio (react-select): sus opciones solo existen con el menú abierto. El adaptador abre cada lista una vez, lee sus opciones y la cierra; para responder hace clic en la opción exacta. Una lista de 100 opciones o más (nacionalidades, países; colegios y disciplinas llegan en páginas de 100) se pregunta como texto y se elige escribiendo la opción exacta; si es opcional, se deja vacía.
- Junto a cada lista obligatoria hay un campo auxiliar oculto sin etiqueta, y el teléfono trae su buscador de países: se ignoran.
- El currículum se sube en el momento de elegir el archivo (al depósito de Greenhouse en Amazon). Por eso solo se adjunta en la corrida asistida de una postulación aprobada, nunca al preparar.
- El tablero usa varios dominios del propio Greenhouse (textos, listas y la firma de la subida). Se le permite leer de ellos; escribir, solo cuando el miembro envía.
- La página tarda unos segundos en responder tras cargar: el adaptador espera a que la primera lista abra.
- Todos los formularios llevan reCAPTCHA Enterprise: el envío siempre lo hace el miembro en la vista remota.
- El texto de confirmación tras enviar sigue supuesto: al observar no se envió nada.

Simulación del agente (`externo/tests/test_greenhouse.py`): una página sintética con esos mismos comportamientos (listas que solo muestran opciones abiertas, campos auxiliares, teléfono que reescribe el número, archivo que se sube al elegirlo, verificación como script, envío por fetch) y un Chromium real. Cubre: preguntar lo que falta con las opciones reales, preparar sin subir ni enviar, detenerse si la respuesta no está entre las opciones, no subir el currículum sin el miembro o si el formulario cambió tras la aprobación, y la corrida asistida completa con el clic del miembro.

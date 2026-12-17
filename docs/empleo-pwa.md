# 02 · Empleo

PWA independiente en `empleo/` para que un miembro siga su búsqueda de empleo. Comparte backend y autenticación con `oficina/`; no modifica esa aplicación, `compartido/`, `movil/` ni `deploy/`.

## Pantallas

02 tiene tres pantallas y nada más:

- **Bandeja de entrada (`/tu-turno`):** es la bandeja de la oficina, sin copia. `empleo/` importa `oficina/src/pages/TuTurno` con sus tarjetas, sus respuestas por texto o voz, «Lo que el equipo sabe de ti» y sus hojas de estilo; lo único distinto es el color (`src/styles/tokens.css` cambia el 0ff1ce por el rosa). En el dominio de 02 (`EMPLEO_DOMAIN`) `GET /api/v1/tu-turno` responde solo las preguntas de los agentes de empleo.
- **Entrevistas (`/entrevistas`):** las entrevistas donde te aceptaron, sobre un calendario como el de Google: rejilla por horas con cada entrevista como un bloque, en vista de día, semana (tres días en el teléfono) o mes, con «Hoy» y anterior/siguiente. No hay tarjetas que se acumulen. Las aceptadas que aún no tienen fecha van en una fila «Por agendar» sobre la rejilla. Un bloque abre su ficha: fecha, etapa, enlace de la reunión, evento de Google Calendar y los correos del empleador con enlace a Gmail. Abajo dice cuándo revisó el equipo el correo por última vez, o arriba que falta conectarlo. Sin hora de fin en el servidor, cada bloque dura una hora.

- **Seguimiento (`/seguimiento`):** la hoja de cálculo de la búsqueda. Una fila por postulación que ya salió (enviada, respondieron, en entrevistas, oferta, no siguió) y columnas con lo que se va sabiendo: etapa, salario publicado, salario conversado, entrevistas y la próxima, próximo paso, notas y fecha de envío. La etapa, el salario conversado, el próximo paso y las notas se escriben en la celda y se guardan al salir (`POST /api/v1/empleo/postulaciones/<id>/seguimiento`, campo `tracking` de `JobApplication`, migración 0069); el resto lo pone el servidor. La primera columna queda fija al desplazar y se ordena por etapa, empresa o fecha de envío.

Ofertas, Postulaciones, Preguntas, Currículums e Inicio ya no tienen pantalla: cualquier dirección antigua (también las de los avisos, `/preguntas` y `/postulaciones/<id>`) lleva a la bandeja. El API de esas partes sigue en el servidor y en `src/api/empleo.ts`. **Pendiente:** el visto bueno de una postulación se daba en la pantalla de Postulaciones; hay que decidir si pasa a ser una tarjeta de la bandeja.

### Lo que el tablero espera del agente de seguimiento (aún no existe en el servidor)

`GET /api/v1/empleo/entrevistas` puede añadir, sin romper a un cliente anterior:

| Campo | Qué es |
| --- | --- |
| `seguimiento: {conectado, correo_revisado_en}` | Si el correo y el calendario de Google están conectados y cuándo se revisó el buzón por última vez. Sin él, el tablero dice que falta conectar. |
| `entrevistas[].oferta: {titulo, empresa}` | Si falta, el cliente lo lee de `/empleo/postulaciones`. |
| `entrevistas[].cuando` | Vacío o `null`: te aceptaron y aún no hay fecha («Por agendar»). |
| `entrevistas[].enlace_reunion`, `evento_calendario` | Enlace de la videollamada y del evento que el agente creó en Google Calendar. |
| `entrevistas[].correos: [{id, de, asunto, recibido_en, extracto, enlace}]` | Los mensajes del empleador asociados a la entrevista; `enlace` abre el mensaje en Gmail. |

## Ejecutar localmente

Node 24 y npm, como `oficina/`. Ejecutar desde este worktree:

```sh
cd empleo
npm ci
npm run dev:mock
```

Abrir `http://localhost:5174`. El modo `mock` no llama a ningún backend ni activa suscripciones push. Empieza con sesión ficticia abierta; tras salir, cualquier usuario/contraseña no vacíos permiten volver a la demo. Las ofertas, personas, documentos y empresas son inventados. Los cambios duran hasta recargar. Una carga de currículum simulada conserva el nombre, no el documento: el enlace abre siempre el PDF ficticio incluido.

Para compilar la demostración con manifiesto y service worker:

```sh
npm run build:mock
npm run preview
```

Abrir `http://localhost:4174`. El worker está deshabilitado en `dev`, como en oficina. Instalación y micrófono requieren HTTPS o localhost. En iPhone, abrir en Safari → Compartir → Añadir a pantalla de inicio y abrir desde ese icono.

Con el backend Django local en `127.0.0.1:8787`:

```sh
npm run dev
# Otro backend de desarrollo, si hace falta:
EMPLEO_BACKEND=http://127.0.0.1:8788 npm run dev
```

El proxy de Vite conserva el Host (`changeOrigin: false`). Configurar en Django el host usado y el origen local `http://localhost:5174` para CSRF según su configuración de desarrollo. La sesión se obtiene en `/api/v1/auth/session`; login/logout, cookie de sesión y `X-CSRFToken` son los de oficina. No hay tokens incrustados ni credenciales de producción. No ejecutar el modo demo contra cuentas reales: los modos están separados y no existe fallback automático a fixtures cuando falla la API.

`VITE_EMPLEO_MOCK=true` también activa fixtures explícitamente; omitirlo en compilaciones reales. `EMPLEO_BACKEND` solo configura el proxy de desarrollo/preview, no el bundle de producción.

## Contrato y puntos por confirmar con el backend

`src/api/empleo.ts` concentra los tipos, rutas y cuerpos de empleo. Las listas admiten arrays o paginación `{results,next}`; se siguen las páginas del mismo origen. Las mutaciones no se reintentan automáticamente. El transporte simulado de `src/api/mock.ts` ejecuta esas mismas llamadas, incluidos errores 401/409 y multipart; `src/fixtures/empleo.ts` contiene los ejemplos.

`src/api/empleo.ts` es la única frontera con el servidor: declara lo que envía (`*Wire`, igual a `team_backend/empleo_views.py` y a `docs/api-empleo.md`) y lo adapta a lo que usan las pantallas. La demo (`src/api/mock.ts`, `src/fixtures/empleo.ts`) responde con esa misma forma del servidor, así que ejercita los adaptadores; una prueba los compara con respuestas literales.

| Dato | Cómo lo trata el cliente |
| --- | --- |
| Listas | Vienen envueltas: `{ofertas}`, `{postulaciones}`, `{curriculums}`, `{entrevistas}`. |
| Elegibilidad | `apta`, `dudosa`, `no_apta` y `sin_leer` (el equipo aún no leyó el detalle). Ofertas agrupa por ella; «No aptas» y sin leer quedan plegadas. |
| Motivos | Códigos del servidor; `logic/empleo.ts` los pone en palabras y uno desconocido se muestra legible, nunca crudo. |
| Resumen | Se calcula de los mapas del servidor; `por_aprobar` excluye lo que ya aprobaste. |
| Aprobación | Aprobar deja la postulación en `lista` con `aprobada_en`: la pantalla muestra «Aprobada · por enviar» y ya no pide el visto bueno. |
| Respuestas | Se muestra el texto de la pregunta (o su identificador si falta), la fuente en palabras y la certeza como Alta/Media/Baja. |
| Currículum | Upload multipart con `archivo` y `nombre` (el del archivo completo, que es como LinkedIn lista el currículum guardado); el servidor toma la cuenta si el miembro tiene una sola. |
| Entrevista | Solo sobre una postulación ya enviada, como exige el servidor. |
| Decisiones | Aprobar, descartar una postulación y «Ya me postulé por mi cuenta» piden un segundo toque que dice la consecuencia. No se depende del cuerpo de la respuesta: se vuelve a leer el estado del servidor. |
| Preguntas | Las pendientes de «Tu turno» de todo el equipo; la API no tiene un filtro propio de empleo. |

Cambiar los adaptadores/tipos de ese módulo cuando se confirme el contrato. No hay endpoints nuevos de preguntas: se importan `listPreguntas`/`answerPregunta` de `compartido`; la voz usa `createCaptura` y `getCaptura` con `para=respuesta`, `contexto_tipo=pregunta` y `contexto_id`.

## Marca y PWA

`src/styles/tokens.css` contiene la única fuente del acento: `--accent: #f386a1`. Vite deriva de ella el `theme-color` HTML y el manifiesto (nombre y nombre corto **02**); `npm run icons` genera el SVG, favicon, iconos 192/512, maskable 512, apple-touch 180 y badge 96. Los scripts `prebuild` y `prebuild:mock` los regeneran automáticamente. Después de cambiar el acento, ejecutar también `npm run icons` antes de usar `dev`.

El texto sobre ese acento es `#1e1e2b`, contraste **6,85:1**: pasa WCAG AA para texto normal. Una prueba comprueba que el contraste siga siendo ≥ 4,5 al cambiar el color. Tipografía Ubuntu con su licencia UFL y colores neutros de la familia de oficina. No se añadieron imágenes de arranque específicas de cada iPhone.

El service worker precachea solo el shell y recursos estáticos. `/api`, `/admin`, `/static`, `/conectar` y `/health` quedan fuera del fallback de navegación y sus lecturas van a red. La actualización espera mientras hay texto en edición, formularios marcados sin guardar, envíos o grabaciones activos. El cierre de pestaña advierte si hay un borrador; cambiar de pantalla dentro de la app no conserva ese borrador.

## Push

La suscripción reutiliza `/api/v1/push/key` y `/api/v1/push/subscriptions`. Se pide permiso desde un clic; se sincroniza al abrir una sesión confirmada, se renueva al cambiar la suscripción y se intenta retirar antes del logout. El servidor determina qué eventos se envían.

Payload existente: `{title, body, url, tag}`. Rutas esperadas, relativas al origen de 02:

| Aviso | Destino |
| --- | --- |
| Nuevas ofertas aptas | `/ofertas` |
| Pregunta pendiente | `/preguntas` (también adapta `/tu-turno` de oficina) |
| Postulación lista | `/postulaciones/<id>` |
| Respuesta del empleador | `/postulaciones/<id>` |
| Entrevista próxima | `/entrevistas` |

El clic enfoca una ventana existente, navega la ventana de 02 o abre otra. Destinos externos se sustituyen por Inicio. Al recibir un push con la app abierta se actualizan las consultas de empleo. Los tests cubren permisos, renovación, sincronización, payloads y clics; no sustituyen una entrega real con VAPID y dispositivo instalado. El servidor deberá dirigir los eventos y URLs al origen correcto; el contrato compartido de suscripciones todavía no ofrece un campo de aplicación específico para 02.

## Código reutilizado

02 es una aplicación delgada sobre el código de la oficina. Importa de `oficina/src`, sin copiar: la bandeja (`pages/TuTurno` y `pages/turno`), los componentes (`components/ui`, iconos, movimiento entre vistas, hoja de captura), el cliente de notificaciones (`push/PushNotes`, `push/push`), las actualizaciones (`pwa/updates`) y las tres hojas de estilo. `vite.config.ts` resuelve `react`, `react-dom`, `react-router-dom` y `@tanstack/react-query` desde `empleo/node_modules` (`resolve.dedupe`), `tsconfig.app.json` hace lo mismo para los tipos, y `empleo/Dockerfile` copia `oficina/src/` además de `compartido/`. El nombre de la app en los títulos sale de `VITE_APP_NAME` (`02`).

Propio de 02: `src/Shell.tsx` (el armazón de la oficina con dos destinos), `src/pages/Entrevistas.tsx`, `src/api/entrevistas.ts`, el inicio de sesión y la sesión (`src/pages/Login.tsx`, `src/auth/session.tsx`), el service worker (`src/sw.ts`, `src/push/worker.ts`, `src/push/payload.ts`), el modo demo (`src/api/mock.ts`, `src/fixtures/empleo.ts`) y los colores. `public/brand/sprites-atlas.png` es el mismo atlas de personajes de la oficina (retratos de los agentes en las tarjetas).

Un cambio en la bandeja de la oficina llega solo a 02; por eso el trabajo `empleo` del CI también corre cuando cambia `oficina/`.

## Validación y CI

Desde `empleo/`:

```sh
npm run icons
npm run lint
npm run typecheck
npm run test -- --run
npm run test -- --run --coverage
npm run build
```

La suite comprueba contrato/filtros/paginación, subida y límites, decisiones y conflictos, estados/niveles, pantallas con fixtures, respuestas por voz/texto, errores recuperables, sesión/logout, push, actualizaciones y contraste.

`.github/workflows/barrio-ai.yml` añade el job `empleo`, usando Node 24, instalación bloqueada, lint, tipos, tests con cobertura, build y artefacto `cobertura-empleo`. Añade `empleo/**` a ambos filtros de paths. Los jobs anteriores, sus dependencias y el job de imágenes conservan su comportamiento.

### Resultado local (15/12/2026)

- `npm run lint`: correcto.
- `npm run typecheck`: correcto.
- `npm run test -- --run`: 83 pruebas correctas en 9 archivos.
- `npm run test -- --run --coverage`: correcto; 80,29 % de líneas en esa ejecución.
- `npm run build` y `npm run build:mock`: correctos. El plugin PWA emite un aviso no bloqueante de deprecación de `inlineDynamicImports`.
- Auditoría de artefactos: manifiesto 02, theme-color derivado, dimensiones de los seis PNG y eventos push del worker correctos. Comparación del workflow: los jobs existentes y sus configuraciones permanecen idénticos.
- La instalación inicial falló por DNS (`EAI_AGAIN`); `npm ci --prefix empleo --offline --cache empleo/.npm-cache --no-audit --no-fund`, desde la raíz del worktree y con una copia de la caché local, instaló las 514 dependencias.
- No se generaron commits: el intento de `git add` fue rechazado al crear `.git/worktrees/empleo-pwa/index.lock` por montaje de solo lectura. No se ejecutaron push, PR ni despliegue. Los cambios quedan en el worktree `feat/empleo-pwa`, pendientes de poder escribir los metadatos Git.

## Servir en producción: trabajo pendiente

Esta app está preparada para **un origen propio**, por ejemplo `empleo.example.org`, con el shell en `/`. No montar el worker de 02 en la raíz del origen de oficina: ambos reclamarían el mismo scope. Servir bajo `/empleo/` requeriría adaptar conjuntamente base de Vite, basename del router, URLs de recursos, manifiesto, worker y destinos push.

1. **Imagen:** ya existe `empleo/Dockerfile` (Node 24 → Caddy 2). Compilar desde la raíz con `docker build -f empleo/Dockerfile .`, sin modo mock. `empleo/Dockerfile.dockerignore` reemplaza el ignore raíz para este Dockerfile e incluye solo `empleo/` y `compartido/`, excluyendo dependencias/cachés. No hace falta cambiar el `.dockerignore` raíz. Aún no se construyó la imagen Docker ni se añadió publicación a GHCR.
2. **Compose, fuera de este cambio:** añadir un servicio `empleo` que use esa imagen, el mismo network del backend, `depends_on` del API y un Caddyfile interno montado en `/etc/caddy/Caddyfile`. Escuchar solo en el puerto 80 interno (sin nuevos puertos 80/443 del host, ya los ocupa `web`). El Caddyfile interno debe servir `/srv`, resolver rutas de la SPA con `try_files {path} /index.html`, enviar `/api/*`, `/admin/*`, `/static/*`, `/health` al mismo `api:8787`, y aplicar las cabeceras de caché siguientes. No basta con el Caddyfile predeterminado de la imagen.
3. **Caddy público, fuera de este cambio:** añadir en el `web` existente un bloque para el nuevo dominio con `reverse_proxy empleo:80`, HTTPS automático y las cabeceras de seguridad de oficina. Conservar el Host original hasta Django; no cambiar el sitio actual. Revalidar `/sw.js`, `/manifest.webmanifest` y `/index.html` (`Cache-Control: no-cache`); cachear `/_app/*` con `public, max-age=31536000, immutable`. Mantener `microphone=(self)` en Permissions-Policy. Permitir cuerpos de capturas como oficina y validar el límite real de currículum (<2 MiB) en el backend: un límite HTTP de 2 MiB incluiría además el overhead multipart.
4. **Backend/DNS:** crear el DNS del nuevo host, incluirlo en `DJANGO_ALLOWED_HOSTS` y su origen HTTPS en `DJANGO_CSRF_TRUSTED_ORIGINS`. Se usan las mismas cuentas del backend; una cookie host-only de oficina no inicia sesión automáticamente en el nuevo host. Confirmar persistencia privada y descargas autenticadas de currículums. Configurar VAPID y rutas/eventos de empleo en el emisor de push.
5. **Verificación antes de habilitarlo:** acordar los campos provisionales, probar con el backend de la otra rama, comprobar aislamiento entre miembros, sesiones/CSRF, cargas/descargas, decisiones, procesamiento de audio y push real. Revisar 360 px y escritorio en claro/oscuro, instalación Android/iOS, navegación desde notificaciones y actualización/offline en dispositivos reales. Añadir la imagen al pipeline y el servicio al despliegue únicamente cuando se autorice ese trabajo.

No se han tocado producción, `deploy/`, la configuración de oficina ni su imagen. No se implementan búsqueda de ofertas, envío a empleadores, transcripción ni generación de recordatorios: pertenecen al backend. La API real en desarrollo y los flujos de dispositivo todavía requieren validación conjunta. La navegación visual con Chromium no pudo ejecutarse en este entorno por `setsockopt: Operation not permitted`.

## Preguntas y avisos: cada PWA los suyos

Con `EMPLEO_DOMAIN` puesto, el servidor separa lo de empleo de lo de la oficina:

- Cada instalación con notificaciones queda marcada con la PWA desde la que se activó (por el dominio de la petición). Los avisos de empleo (pregunta de una postulación, postulación lista para el visto bueno, postulación enviada) llegan solo a los dispositivos de 02 y abren sus pantallas (`/preguntas`, `/postulaciones/<id>`). Los demás llegan solo a la oficina y a la app nativa.
- `GET /api/v1/preguntas` responde en 02 solo las preguntas de las postulaciones, y en la oficina (Tu turno, calendario) todas menos esas.
- Sin `EMPLEO_DOMAIN` nada se separa: las preguntas de empleo siguen en la oficina.

Una instalación de 02 hecha antes de este cambio se corrige sola la próxima vez que se abre la app con la sesión iniciada.

## Las postulaciones en la bandeja

02 ya no tiene pantalla de postulaciones: lo que una postulación necesita del miembro llega a la bandeja como tarjeta (`rediseno_views._applications`, solo en el dominio de 02).

- **Aprobar:** cuando queda lista, una tarjeta muestra la oferta, el currículum y cada respuesta que va a salir, con «Aprobar» y «Descartar». Sin esa aprobación no sale nada.
- **Verificación humana:** en un sitio con captcha, tras aprobar llega «Falta tu verificación» con «Abrir el formulario» (la vista remota, en otra pestaña) mientras la vista esté abierta. Si se cerró sin enviar, la tarjeta ofrece «Preparar el formulario» otra vez.
- Al listar la bandeja se consulta cómo terminó una corrida asistida, así que una postulación enviada sale de la bandeja y aparece en Seguimiento.
## Respuestas redactadas por el equipo

Una pregunta de texto libre que nadie pudo responder (experiencia con una tecnología, describe tu trabajo en algo) ya no llega en blanco: el equipo la redacta con el perfil profesional confirmado del miembro y se la deja en la bandeja como propuesta para confirmar o corregir (`respuestas_empleo.propose`).

- La fuente son solo sus hechos `empleo.perfil.*` (su currículum y lo que confirmó de su trabajo). Sin esos hechos no se redacta nada ni se paga ninguna llamada.
- Un segundo modelo revisa cada borrador contra el perfil; el que afirma algo que el perfil no dice se descarta y llega la pregunta normal.
- El borrador no es un hecho hasta que el miembro lo confirma. Confirmado, sirve para esa misma pregunta en otros formularios.
- No se redactan: salario, años, permisos, datos de contacto ni preguntas con opciones. Esas siguen yendo al miembro.
- Si el formulario pide responder con palabras propias o prohíbe texto generado, no se redacta nada en esa postulación.

Regla fija aparte: el aviso o la política de privacidad de un formulario se acepta siempre (decisión del miembro, 17/12/2026), cuando la pregunta es solo eso y sus opciones dejan claro cuál acepta.

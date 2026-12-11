# Contrato entre la oficina PWA y Django

Mismo origen en producción. Caddy sirve la PWA en `/` y reenvía `/api/*`, `/admin/*`, `/static/*` y `/health` a Django. En desarrollo, Vite hace de proxy de `/api` hacia `http://127.0.0.1:8787`.

**Autenticación:** sesión de Django más CSRF. La cookie `csrftoken` es legible por JS; todo POST, PUT o DELETE lleva la cabecera `X-CSRFToken`. Las peticiones usan `credentials: 'same-origin'`. Un 401 o 403 de sesión lleva a la pantalla de login.

**Errores:** JSON `{ "detail": "mensaje en español" }`. Códigos: 400 entrada inválida, 403 sin permiso o decisión humana requerida, 404, 409 conflicto o salvaguarda, 429.

**Organizaciones (fase 1, [plan](../docs/plan-organizaciones.md), [ORG](../docs/funcionalidades/organizaciones.md)):**
cada usuario puede ser miembro de una organización, con sus propias cuentas de LinkedIn. Las rutas responden por el miembro
del usuario donde se indica. Con un solo miembro (la instalación de hoy) nada cambia. Con varios miembros activos, una
ruta que aún no dice de quién es responde 400 `{ detail: "Hay varios miembros activos y esta operación no dice de cuál:
hay que indicarlo." }` en lugar de adivinar. Un miembro inactivo recibe 400 «Tu miembro está inactivo en la organización.».

**Organizaciones (fase 3, [ORG-14 a ORG-17](../docs/funcionalidades/organizaciones.md#org-14)):** ninguna forma de
respuesta cambia. Los textos que nombraban a Gustavo nombran al dueño de la cuenta (para él dicen lo mismo); el 403 de
referentes y experimentos dice «Solo el dueño de la cuenta o el administrador decide cambios de referentes y
experimentos.» y el 409 de la relectura del perfil «…; sigue «Aplicado por ti».». `next_step.owner: "gustavo"` (y `by:
"gustavo"` donde aparece) se queda como sinónimo de «tú»: lo leen los clientes instalados. La fase 5 decidió no
renombrarlo: cada miembro solo ve lo suyo, así que siempre significa «tú», y cambiar el valor rompería las apps instaladas.

**Organizaciones (fase 4, [ORG-18 a ORG-22](../docs/funcionalidades/organizaciones.md#org-18)):** el contenido es de cada
miembro. Ninguna forma de respuesta cambia y, con un solo miembro, ninguna respuesta cambia (comparado byte a byte en 32
rutas). Con varios miembros, estas rutas responden lo del miembro del usuario:

- `GET /api/v1/editorial/calendar` y `GET /api/v1/calendario` (sus piezas y su plan); `POST /api/v1/editorial/plan` prepara su
  siguiente pieza (ya no responde 400 con varios miembros activos);
- `GET /api/v1/estrategia/semana` y `POST /api/v1/estrategia/planear` (su plan de la semana);
- `GET /api/v1/resultados/resumen-semanal` y `GET /api/v1/resultados/revision-mensual` (los suyos, y `generate` dice si el
  suyo ya está); `POST …/generar` genera el suyo;
- `GET /api/v1/preguntas`, `GET /api/v1/memoria/hechos` y sus correcciones y retiros, `GET`/`PUT /api/v1/orientacion`;
- `GET /api/v1/capturas` y `GET /api/v1/galeria` (lo que ella grabó o subió);
- `GET /api/v1/tu-turno`: sus preguntas (`questions`, `later`), su memoria pendiente, su tarjeta de resumen, sus
  `recent` de preguntas y el aviso `linkedin_expired`/`linkedin_expiring` de su propia conexión; el resto de las tarjetas aún es de todos (fase 5).

Responder, posponer, deshacer o declinar la pregunta de otro miembro responde 404 desde la fase 5 (antes, 403).

**Organizaciones (fase 5, [ORG-23 a ORG-27](../docs/funcionalidades/organizaciones.md#org-23)):** cada miembro ve y maneja
solo lo suyo. Con un solo miembro ninguna respuesta cambia (todas las rutas de lectura, comparadas byte a byte). Con varios:

- **Cada ruta tiene una clase** (`team_backend/alcance.py`, tabla en el [plan](../docs/plan-organizaciones.md#fase-5-lo-construido)):
  *del miembro* (lo suyo), *de la organización* (lo mismo para todos: oportunidades, referentes, biblioteca, parada total,
  escena y mapa del equipo, clave VAPID), *del administrador* (`integrity`, `audit`, `equipo/ciclos/<id>/decision`, `GET
  /app/errores` y, desde la fase 6, `red/contacts/<id>/reasignar`: 403 a quien no es el administrador activo) o *servicio* (login, token, OAuth, Cal.com, tickets). Una ruta sin
  clase responde 403 `{ detail: "Esta ruta no dice de quién son sus datos (team_backend/alcance.py): se rechaza." }`.
- **El id de otro miembro responde 404** en toda ruta del miembro y en todo método (antes de validar el cuerpo); lo mismo
  un id mal formado. En las rutas del miembro ya no hay 403 de «es de otro miembro» (preguntas, sesiones del navegador, acciones).
- Las listas y tableros del miembro traen solo lo suyo: Tu turno (todas sus tarjetas y `recent`), `notificaciones` (sus
  avisos y los de la organización), `actividad`, `operador/feed`, `operador/overview` (sus cuentas; la parada y el gasto de IA
  son de todos), `operador/actions`, `operador/posts`, `red/contacts`, `red/summary`, `red/invitaciones-pendientes`,
  `resultados` (su audiencia, contenido y acciones; el embudo de oportunidades y el gasto, de la organización),
  `resultados/analitica`, `resultados/embudo-comprador`, `comprador/entregas`, `comprador/lectura-semanal`, `comunidad`,
  `runs`, `calendario`, `oficina/actividad` (el detalle de una pieza solo para su dueña) y `GET /api/v1/memory` (sus hechos y
  los de la empresa).
- `PUT /api/v1/ajustes/preferencias` y `POST /api/v1/tu-turno/vistos` son de cada usuario: lo que uno apaga o marca como visto
  no cambia lo del otro. Las preferencias de antes son las de Gustavo.
- Una credencial sin miembro (un servicio) recibe 400 en las rutas del miembro; un token de la app actúa como su usuario.
- Los ids que llegan en el cuerpo también son suyos: `POST /api/v1/capturas` con `contexto_id` de una persona, una pieza o
  una pregunta de otro miembro responde 400 «El elemento ligado a la captura no existe.», como un id inexistente.
  `POST /api/v1/respuestas/<id>/mensaje` acepta el id de un comentario o de un borrador del comprador suyos (404 si es de
  otro). `GET /api/v1/audit` (administrador) no trae las acciones propias de otro miembro.
- **Oportunidades** (de la organización): todas para todos. Con varios miembros cada una trae `registered_by` y `brought_by`
  (`{ id, display_name }`); con uno, no llegan. `contact` solo llega a la dueña de la persona (para otro miembro, `null`;
  `person` sigue diciendo su nombre). `contact` en `POST`/`PATCH` solo acepta una persona suya (400 «Persona inexistente»);
  en el `PATCH` de una oportunidad cuya persona es de otro miembro, `contact` y `person_name` se ignoran.
- **Tu turno:** `approval.provisional_voice` y `message.provisional_voice` (`true` cuando el borrador se escribió con su voz
  provisional); las apps lo marcan «Voz provisional».
- **Avisos:** cada aviso es de un miembro o de la organización; el push va solo a los dispositivos de su dueño y Slack no
  nombra lo privado de nadie (texto genérico con varios miembros).

**Organizaciones (fase 2, [ORG-10 a ORG-12](../docs/funcionalidades/organizaciones.md#org-10)):** el ritmo de LinkedIn
(topes, espaciado, rampa, notas, tier, lecturas de perfil y bloqueos de invitaciones) es de cada miembro. Ninguna forma de
respuesta cambia; cambian de quién son los números:

- `GET /api/v1/operador/overview`: `accounts[].capacity` son los topes del miembro dueño
  de esa cuenta y lo que escribieron todas sus cuentas. Con varios miembros activos, una cuenta que no es de nadie trae
  `capacity: null` (no le aplica ningún ritmo y el autopiloto no la usa); con uno o ninguno, nunca es null.
- `GET /api/v1/red/summary`: con `account`, el ritmo del miembro dueño de esa cuenta; sin `account`, el del miembro del
  usuario (`capacity`, `reads_today.profile`, `read_caps.profile`, `invites_blocked`). El gasto de IA (`llm`) sigue siendo
  de toda la organización.
- `GET /api/v1/ajustes` (`autonomy`, `limits`) y `GET /api/v1/notificaciones` (`upcoming`: «El equipo invitará…», «Sale la
  pieza…»): los del miembro del usuario.
- En las tres, un usuario sin miembro activo con varios miembros activos recibe el 400 de arriba.
- `ContactOutput.next_step` de una persona seguida desde una cuenta que no es de nadie (con varios miembros activos):
  `{ owner: "equipo", text: "Su cuenta no es de ningún miembro: nadie la invitará.", at }`.

**Organizaciones (fase 7, [ORG-34 a ORG-40](../docs/funcionalidades/organizaciones.md#org-34)):** el alta de un miembro.
- **Un miembro en alta** (inactivo) solo recibe respuesta en `GET yo`, `GET/PATCH yo/perfil`, `GET yo/voz`, `GET ajustes`,
  `GET linkedin/oauth/start`, `GET linkedin/status`, `GET operador/overview`, `GET operador/accounts` y la conexión de su
  navegador (`GET/POST operador/accounts/<id>/conexion`, `GET operador/conexiones/<id>`, `POST …/enlace`, `POST …/cancelar`),
  siempre por sí misma (`alcance.DE_ALTA`). El resto: 400 «Tu miembro está inactivo en la organización.».
- **Voz provisional:** una tarjeta de aprobación de Tu turno trae `approval.provisional_voice: true` cuando el texto se escribió
  con la voz provisional de su dueña (también con su capacidad en «auto»), y para una invitación con nota `approval.note` con el
  texto de la nota. `GET editorial/pieces/<id>` trae `provisional_voice: true` en una pieza escrita con voz provisional. Sin esas
  claves, todo se ve como antes. Ejecutar un texto así aprobado por otra persona que su dueña responde 409 «Escrito con la voz
  provisional: sale solo con la aprobación de su dueña.».

**Listados:** los paginados devuelven `{ "count", "next", "previous", "results": [...] }` con 25 por página (`?page=`, `?page_size=` hasta 100).

## Sesión

La cookie de sesión dura `DJANGO_SESSION_DAYS` (180 por defecto) desde el último día en que se usó, como el token de la app, que no caduca: la primera petición respondida de cada día con la sesión abierta la renueva y el servidor vuelve a enviar la cookie con su duración entera (`SessionRenewalMiddleware`, una escritura de sesión al día). Sigue `HttpOnly`, `SameSite=Strict` y `Secure` con HTTPS.

| Método y ruta | Cuerpo | Respuesta |
| --- | --- | --- |
| GET `/api/v1/auth/session` | — | `{ authenticated, user: { username, is_superuser, permissions: [codename…] } \| null }`. Además fija la cookie CSRF. |
| POST `/api/v1/auth/login` | `{ username, password }` | 200 `{ user }`; 400 si las credenciales son inválidas; 429 si hay demasiados intentos. |
| POST `/api/v1/auth/logout` | — | 204 |
| GET `/api/v1/yo` | — | «Quién soy» (fase 5 de organizaciones): `{ username, member: { id, display_name, role, active, is_admin, first } \| null, organization: { id, name, slug } \| null, is_admin, provisional_voice, members }`. `member` es null para un usuario que no es miembro y en una instalación sin miembros; `members` cuenta los activos de su organización. Las apps nombran a la persona con esto, nunca con un nombre fijo. |
| GET `/api/v1/yo/perfil` | — | Su perfil (fase 7): `{ member: { id, display_name, role, active }, profile: { name, role, identity, company_relation, limits, personal_startups }, own, help: { campo: texto }, history: [{ number, created_at, source, changed: [campo…], by }] }` (historial más nuevo primero; `by` es el nombre de quien cambió o «el sistema»). También mientras está en alta. |
| PATCH `/api/v1/yo/perfil` | `{ name?, role?, identity?, company_relation?, limits?, personal_startups? }` | Sesión humana. Solo ella cambia el suyo: valida todo el perfil, guarda una revisión auditada (y el rol, auditado aparte) y responde lo mismo que el GET más `saved` (false si nada cambió). 400 con el motivo (campo desconocido, nombre con números, llaves, rol de más de 120 caracteres); 403 a una credencial de servicio. |
| GET `/api/v1/yo/voz` | — | Su voz: `{ state: "provisional" \| "confirmada" \| "inicial", version, label ("Provisional", "Confirmada vN"…), learning_enabled, signals: { texts, minimum, by_kind }, can_propose, proposal: { number, created_at, note, text } \| null, versions: [{ number, state, source, created_at, decided_at }] }`. |
| POST `/api/v1/yo/voz/proponer` | `{}` | Sesión humana. Una llamada pagada que propone su documento de voz con sus señales: 201 con el GET. 400 si el aprendizaje está apagado o falta muestra; 409 si ya hay una propuesta esperando o se está preparando otra (una sola llamada pagada por decisión); nunca mientras está en alta. |
| POST `/api/v1/yo/voz/decidir` | `{ number, decision: "confirmar" \| "descartar", note? }` | Sesión humana. Solo ella decide su propuesta (ni el administrador): responde el GET. Confirmarla no cambia su autonomía. 400 si el cuerpo es inválido; 403 a una credencial de servicio. |
| GET `/api/v1/organizacion` | — | Solo el administrador (403 a los demás): `{ organization: { id, name, slug }, profile: { version, date, status, language, location, not_wanted, pillars, services, offer, cases, modalities }, members: [{ id, display_name, role, active, is_admin, first, voice, accounts: { official, reader }, since }] }`. Nada privado de ningún miembro. |

## Máquina autónoma

GET `/api/v1/operador/overview`:
```json
{
  "autopilot": { "enabled": true, "policy_version": "autonomia-v1" },
  "control": { "paused": false, "reason": "", "source": "db|env|none", "updated_at": "ISO|null", "updated_by": "username|null" },
  "window": { "start": "07:00", "end": "21:00", "timezone": "America/Bogota", "open_now": true, "min_spacing_seconds": 1200 },
  "accounts": [ { "id": "uuid", "label": "…", "provider": "directo|fake|linkedin|linkedin_fake", "status": "running|token_expired|…",
                  "is_locked": false, "paused": false, "paused_reason": "", "last_checked_at": "ISO|null",
                  "canary": { "state": "ok|roto|alto|no_corrio", "started_at": "ISO", "finished_at": "ISO", "calls": 16,
                              "failing": ["profile_views"], "error_kind": "", "error": "" } | null,
                  "capacity": { "INT-03": { "daily": 3, "weekly": 12, "daily_used": 1, "weekly_used": 4, "left": 2 },
                                "INT-02": { "…": "…" }, "CONT-09": { "daily": 1, "weekly": 7, "…": "…" } } } ],
  "today": { "proposals": { "proposed": 0, "approved": 1, "discarded": 2, "confirmed": 1, "…": 0 },
             "llm_spent_usd": "0.42", "llm_daily_cap_usd": "15", "drafts": 3, "drafts_daily_cap": 6,
             "editorial_llm_spent_usd": "0.43", "editorial_llm_daily_cap_usd": "15" },
  "counts": { "referents": 7, "posts": 31, "uncertain": 0 }
}
```

`canary` es la última prueba diaria terminada de una cuenta `directo` (null en las demás o antes de la primera):
`ok` (las 14 lecturas traen sus campos y las escrituras que dependen de la página se pueden preparar), `roto`
(LinkedIn cambió algo; `failing` dice qué lecturas o escrituras), `alto` (el
servicio paró la cuenta o no tiene sesión: la cuenta queda en pausa y `paused_reason` dice qué hacer) o `no_corrio`
(el servicio no estaba, estaba ocupado o sin cupo; `error` lo dice). `GET /api/v1/operador/accounts` trae el mismo
campo.

Una cuenta `directo` trae además `connect: { enabled: bool, last: login | null }` (null en las demás): si el servidor
permite entrar en LinkedIn desde la app (`LINKEDIN_CONEXION_APP`) y la última conexión. Cada conexión
(`login`) es `{ id, state: "abriendo|esperando|conectada|vencida|cancelada|fallida", reason, still_stopped, started_at,
expires_at, finished_at }` ([AJU-13](../docs/funcionalidades/ajustes.md#aju-13)):
- Todas estas rutas son **solo del miembro dueño de la cuenta** ([ORG-05](../docs/funcionalidades/organizaciones.md#org-05)):
  otro usuario, aunque sea el administrador de la organización, recibe 403 «Solo el miembro dueño de esta cuenta abre o
  maneja su sesión de LinkedIn.» y no se llama al servicio. En una instalación sin miembros, solo el usuario de
  `REFERENTS_GUSTAVO_USERNAME`.
- `POST /api/v1/operador/accounts/<id>/conexion` (sesión humana): abre el navegador del servidor en la página de entrada
  de LinkedIn. 201 `{ login, url }`, con `url` un enlace de un solo uso (2 min) a la vista remota; si ya hay una
  esperando del mismo usuario, la misma con un enlace nuevo. 404 apagado, 400 otro proveedor, 403 no es el dueño, 429
  más de 4 por cuenta y hora, 503 `{ detail }` si el servicio no puede (caído, ocupado con otra conexión).
- `GET /api/v1/operador/conexiones/<id>`: `{ login, url: null }`, preguntando al servicio mientras dura; al terminar
  `conectada`, levanta la pausa de la cuenta si la puso el servicio (detenida o sin sesión) y ya no la tiene detenida.
  403 si no es el dueño.
- `POST /api/v1/operador/conexiones/<id>/enlace`: otro enlace para la misma conexión, solo para quien la inició y sigue
  siendo el dueño (403; 400 si ya terminó). `POST …/<id>/cancelar`: la cancela (403 si no es el dueño).
- `GET /api/v1/linkedin/pantalla/entrar?ticket=` (sin sesión: lo abre el navegador del sistema) canjea el enlace por la
  cookie de la vista y redirige a `/conectar/`; 410 si ya se usó o venció. `GET /api/v1/linkedin/pantalla/permitir` es
  solo para Caddy (`forward_auth`). Los dos dejan de valer en cuanto quien inició la conexión deja de ser el dueño de la
  cuenta.

POST `/api/v1/operador/control` con `{ paused: bool, reason: string }`. Es la parada total de la máquina y requiere sesión humana. Responde con el objeto `control`. Si `OPERATOR_PAUSED=true` está en el entorno, la parada no se puede levantar desde la app: responde 409 con su explicación.

`llm_spent_usd` y `editorial_llm_spent_usd` son lo gastado hoy en comentarios y en la publicación diaria. Ninguna de las dos tiene tope propio: desde el 10/11/2026 hay un solo presupuesto de IA para todo el equipo (`knowledge/presupuesto.py`), y `llm_daily_cap_usd` y `editorial_llm_daily_cap_usd` traen su tope de seguridad diario (`AI_DAILY_FUSE_USD`, 15 USD por defecto). La PWA solo muestra `editorial_llm_*` si llega; el overview no trae la próxima pieza, que se lee del calendario editorial.

GET `/api/v1/operador/feed?limit=50` devuelve los eventos recientes de `operator.*` y `job.*`, en orden descendente:
`[ { id, action, target, created_at, actor: "username|null", metadata: {…} } ]`

Rutas existentes (ver `agentes-linkedin/infra/docs/operador-linkedin.md`):
- `GET /api/v1/operador/accounts`
- `POST /api/v1/operador/accounts/<id>/pause` con `{ paused, reason }`
- `GET|POST /api/v1/operador/referents` con `{ account, identifier, reason }`. El alta busca el perfil en LinkedIn: responde 201 si lo crea, 200 si ya era referente, 400 «No encontramos ese perfil en LinkedIn: revisa la URL.» si LinkedIn no lo conoce y 503 «No se pudo consultar LinkedIn: …» si el proveedor falla.
- `POST /api/v1/operador/observe` con `{ account, limit? }`
- `GET /api/v1/operador/posts?account=`
- `POST /api/v1/operador/posts/<id>/propose-comment`
- `GET /api/v1/operador/actions?state=` y `GET /api/v1/operador/actions/<id>`

Cada acción (`serializers.ActionOutput`) tiene esta forma:
```text
{ "id": "uuid", "account_id": "uuid", "capability": "INT-03|INT-02|CONT-09",
  "post": { "id", "account_id", "referent_id", "provider_post_id", "share_url", "author_name", "author_public_identifier",
            "text", "posted_at", "comments_count", "reactions_count", "is_repost", "observed_at" } | null,
  "piece_id": "uuid|null", "scheduled_for": "ISO|null",
  "payload": { "text": "…" } | { "reaction": "…" }, "payload_hash": "sha256", "version": 1, "previous_id": "uuid|null",
  "rationale": "…", "citations": ["unitId"], "risks": ["…"], "source": "agent|human", "origin_job": "…", "model": "…",
  "state": "proposed|…", "created_at": "ISO", "approved_hash": "…", "decided_by_id": 1, "decided_at": "ISO|null", "decision_note": "…",
  "execution": null | { "id", "state", "provider", "started_at", "finished_at", "external_id", "external_url", "error_kind",
                        "http_status", "note", "reconciled_at" } }
```

- **Comentario (INT-03) y reacción (INT-02):** `post` es la publicación ajena; `piece_id` y `scheduled_for` son `null`.
- **Publicación propia (CONT-09):** `post` es **siempre `null`**. `piece_id` y `scheduled_for` identifican la pieza editorial y su hora de salida, `payload.text` es el texto final en inglés y, una vez publicada, `execution.external_url` es `https://www.linkedin.com/feed/update/urn:li:share:…/`. No se puede crear a mano: la propone el circuito editorial.
- El listado filtra por `state` y por `capability`. La PWA envía `capability=<código>&page_size=100` y, por compatibilidad, vuelve a filtrar en cliente las capacidades que recibe (`/acciones?capacidad=comentarios|reacciones|publicaciones`).

Estados de una acción: `proposed`, `approved`, `rejected`, `superseded`, `discarded`, `executing`, `sent`, `confirmed`, `uncertain`, `failed` y `expired`.

Decisiones, todas con sesión humana:
- `POST /api/v1/operador/actions/<id>/reject` con `{ note }`: vetar una acción pendiente o aprobada.
- `POST /api/v1/operador/actions/<id>/approve` con `{ expected_hash, note }`: solo en capacidades configuradas en modo `approval`. Responde 202 con `{ action, job }`; 409 si la propuesta ya no está en `proposed` o si `expected_hash` no es el del texto actual. Lo que espera esta aprobación aparece como tarjeta «Aprobación» de Tu turno (`approval:<id>`) y primero en `upcoming.queued` de `/api/v1/actividad`, con `awaiting_approval: true` y su `payload_hash`.
- `POST /api/v1/operador/actions/<id>/resolve` con `{ outcome: "confirmed|failed", note }`.
- `POST /api/v1/operador/actions/<id>/revise` con `{ payload }`.
- `POST /api/v1/operador/actions/<id>/reconcile`.

## Publicación diaria (editorial)

Fuente: `agentes-linkedin/infra/src/team_backend/editorial_views.py` y `docs/publicacion-diaria.md`. Lectura con el permiso `operate_linkedin`. Cada pieza sale **sola** a su hora si la política `autonomia-v1` la aprueba; la única intervención humana es el veto.

GET `/api/v1/editorial/calendar?desde=AAAA-MM-DD&dias=15` (por defecto `desde` = hoy − 7 y `dias` = 15; `dias` va de 1 a 60; parámetros inválidos → 400):
```json
{ "timezone": "America/Bogota", "post_time": "08:30|null", "lead_hours": 12.0, "config_error": "texto|null", "today": "2026-11-06",
  "days": [ { "date": "2026-11-07",
              "pieces": [ { "id": "uuid", "slot_date": "2026-11-07", "scheduled_for": "ISO", "state": "preparing|skipped|blocked|failed|ready",
                            "status": "…", "stage": "director|redactor|lectores|seleccion|verificador|", "note": "…",
                            "modality": "personal_startups|projectapp|alianzas|comunidad|null",
                            "pillar": "business_to_product|applied_ai|architecture_delivery|null",
                            "primary_reader": "lector_comprador|…|null", "thesis": "…|null", "approach": "LI-05-M001-K02|null",
                            "action": { "id": "uuid", "state": "proposed|approved|…", "payload_hash": "sha256" } | null,
                            "external_url": "https://www.linkedin.com/feed/update/…|null", "created_at": "ISO" } ] } ] }
```

Un día con `pieces: []` es un hueco visible: nunca se rellena sin motivo. `status` vale `preparing`, `skipped`, `blocked` o `failed` mientras no existe la acción CONT-09; después sigue a la acción: `awaiting_approval` (proposed), `scheduled` (approved), `publishing` (executing), `published` (sent o confirmed), `uncertain`, `failed`, `vetoed` (rejected), `discarded`, `expired` o `superseded`.

GET `/api/v1/editorial/pieces/<id>` devuelve lo mismo que una pieza del calendario más:
- `brief`: `{ decision: "write|skip", skip_reason, primary_reader, modality, pillar, thesis, approach, format: "text_only", reader_value, evidence: [{ kind, ref, note }], success_criterion, avoid: [], signals_used: [], citations: [], rationale }`.
- `variants`: `{ variant_a: { angle, text, claims: [{ text, kind, ref }], uncertainties: [] }, variant_b: {…}, citations: [] }`.
- `panel`: `{ readers: [{ reader, variant_a: { strengths: [], objections: [{ text, severity: "material|preference|missing_data" }] }, variant_b: {…} }], summary, citations }`.
- `selection`: `{ decision: "A|B|merge|discard", final_text, rationale, claims, resolved_objections: [], kept_objections: [], citations }`.
- `verification`: `{ verdict: "ready_for_execution|blocked", model_verdict, blocking_reasons: [], findings: [{ issue, severity: "material|minor", quote, detail }], checked_claims: [{ text, status, ref }], summary, citations, text_sha256 }`. `verdict` es el final (modelo más guardas deterministas) sobre el hash del texto exacto.
- Auditoría, fase 2 (campos aditivos; `docs/publicacion-diaria.md`):
  - `verification.rules: [texto]` son los motivos de las reglas deterministas de CONT-09, que ahora corren antes del verificador (R3). Si no está vacío, el verificador no corrió y `model_verdict`, `findings` y `checked_claims` faltan.
  - `verification.repair` (solo si hubo ronda de reparación, R4): `{ trigger: "reglas|verificador", findings: [{ source: "reglas|verificador", issue, quote, detail }], original_text, original_sha256, first_review: { verdict, findings, checked_claims, summary, blocking_reasons } | null, decision: "repaired|discard", changes: [{ finding, change }], rationale, model, outcome: "reparada|bloqueada|descartada|sin_cambios|sin_presupuesto", note?, repaired_sha256?, repaired_text? }`. `final_text` es entonces el texto reparado (si llegó a verificarse) y `selection.final_text` conserva el de la selección.
  - `stage` puede valer también `reparacion`, y `usage` trae una fila `reparacion` y una segunda `verificador` cuando hubo ronda.
- Compuertas (campos aditivos; `agentes-linkedin/infra/docs/compuertas.md`):
  - `verification.observations: [{ issue, quote, detail }]`: hallazgos blandos (`hook_not_delivered`, `off_brief`, `other`) que no pararon la pieza. Con ellos `verdict` puede ser `ready_for_execution` aunque `model_verdict` sea `blocked`. La propuesta CONT-09 los lleva como riesgos «Conservada como observación (issue): …».
  - `verification.day_attempt: { number, of }`: qué intento del día fue esta pieza (el segundo solo llega tras un bloqueo de una compuerta) y cuántos admite `EDITORIAL_DAY_ATTEMPTS`.
  - `verification.context: { public_facts, private_guidance, orientation }`: SHA-256 de lo que el veredicto leyó (solo hashes), para que la repetición de `evaluar` distinga un contexto que cambió de una compuerta que cambió.
  - `verification.repair.resolution: [{ source, issue, resolved }]`: tras la segunda revisión, si cada hallazgo de la primera quedó resuelto.
  - `brief.positioning_version` (por ejemplo `posicionamiento-v1`) dice con qué versión de `team_backend/posicionamiento.py` se escribió la pieza.
- `final_text`, `citations: [unitId]`, `signals: [{ id, author, why_followed, posted_at, reactions, comments, text }]` (datos de terceros), `usage: [{ stage, model, estimated_usd, request_id, units, missing_units }]` y `action_detail`: la acción CONT-09 completa o `null`.

Los bloques de una etapa que aún no ha corrido llegan como `{}`. `metrics` lleva los últimos valores leídos del post (ver la sección «Resultados»), y `snapshots` y `commenters` traen los cortes a 24 h, 72 h y 7 días y quién comentó. Un dato ausente no es cero.

POST `/api/v1/editorial/plan` con `{ request_id? }` (requiere `use_paid_providers`: el circuito llama a Claude y cuesta dinero; la PWA pide confirmación). Encola la preparación del próximo hueco sin pieza abierta en los próximos siete días: 202 `{ slot_date: "AAAA-MM-DD", job: { id, owner_id, agent, task, execute, mode, status, result_status, error, created_at, started_at, finished_at } }`. Con un `request_id` ya usado devuelve 200 con el mismo trabajo o 409 si ya no corresponde; nunca encola una segunda preparación. 409 si LinkedIn no está conectado, si la publicación está en pausa o desactivada (`LIVE_LINKEDIN_OFFICIAL`) o si no hay hueco. La pieza se prepara para la cuenta oficial del miembro de quien la pide, nunca la de otro, en su calendario y a su hora (fase 4 del plan de organizaciones); un miembro inactivo recibe 400.

**Vetar** una pieza es rechazar su acción antes de la hora: `POST /api/v1/operador/actions/<action.id>/reject` con `{ note }` (sesión humana y `approve_actions`). Solo vale con la acción en `proposed` o `approved`; si ya se está ejecutando, 409. El día queda sin publicación (`status: "vetoed"`).

Las notificaciones de piezas (lista, bloqueada, descartada, publicada) abren `/editorial/<id>`; la PWA redirige esa ruta a `/contenido/<id>`.

## LinkedIn oficial

Fuente: `agentes-linkedin/infra/src/team_backend/linkedin_views.py` y `connectors_linkedin.status_payload()`.

GET `/api/v1/linkedin/status` (permiso `operate_linkedin`). Es la conexión del miembro de quien pregunta (su credencial más reciente; nunca la de otro miembro). Nunca incluye el token:
```json
{ "configured": true, "live": false, "api_version": "202610|null", "scopes_required": ["openid", "profile", "w_member_social"],
  "connected": true, "member_urn": "urn:li:person:…|null", "member_name": "…|null", "scopes": ["openid", "profile", "w_member_social"],
  "expires_at": "ISO|null", "days_left": 59, "expired": false, "expiring_soon": false,
  "account": { "id": "uuid", "paused": false, "paused_reason": "" } | null, "connected_at": "ISO" }
```
`connected_at` solo aparece cuando hay credencial. `connected` es falso con el token caducado (`expired: true`); `expiring_soon` se activa siete días antes de caducar. `live: false` significa que el servidor no publica nada (`LIVE_LINKEDIN_OFFICIAL=false`).

GET `/api/v1/linkedin/oauth/start`: **navegación completa** del navegador (un enlace, nunca `fetch`). Exige sesión humana (con Bearer, 403) y `approve_actions`. Guarda un `state` de un solo uso y válido diez minutos y responde 302 a LinkedIn con `scope=openid profile w_member_social`; si la app de LinkedIn no está configurada responde 503 `{ detail }`. La PWA solo ofrece el botón si `configured` es cierto y el usuario tiene `approve_actions`.

GET `/api/v1/linkedin/oauth/callback`: lo llama LinkedIn. Como la cookie de sesión es `SameSite=Strict`, la primera llegada rebota una vez por una página mínima del mismo sitio. Termina con 302 a `/ajustes?linkedin=ok` o a `/ajustes?linkedin=error&motivo=…`:

| `motivo` | Qué pasó |
| --- | --- |
| `sesion` | La sesión no volvió con la redirección o había caducado. |
| `permiso` | El usuario no tiene `approve_actions`. |
| `state` | `state` ausente, falsificado, caducado (10 min) o ya usado. |
| `denegado` | Gustavo canceló o denegó la autorización en LinkedIn. |
| `code` | Falta el `code` o es inválido. |
| `scope` | LinkedIn no concedió `w_member_social`; no se guarda nada. |
| `canje` | Falló el canje del código o la lectura de `/v2/userinfo`. |
| `dueno` | Esa cuenta de LinkedIn ya es de otro miembro (solo su dueño la reconecta) o el usuario no tiene un miembro activo al que darle una cuenta nueva; no se guarda nada. La PWA y la app aún no tienen texto propio: muestran el genérico con «motivo: dueno». |

La PWA muestra un mensaje en español para cada motivo y quita `linkedin` y `motivo` de la URL.

## Red (crecer la red)

Fuente del bloque: DESC-02/05/07 y RED-01/02/03/04/09. La máquina descubre a quien comenta en los posts de los referentes y a quien sale en búsquedas por palabras clave, clasifica a cada candidato con un modelo y propone seguirlo, invitarlo sin nota o aceptar su invitación. Toda acción pasa por el flujo de siempre (propuesta → aprobación → ejecución). En el modo de ensayo, cada capacidad está en `approval` y espera a Gustavo: cada propuesta es una tarjeta «Aprobación» de Tu turno y una fila de «En cola» en Calendario › Lista, las dos con «Aprobar» y «Vetar». La antigua pantalla `/acciones` ya no existe: la PWA la redirige al calendario.

### Acciones de red

| Código | Etiqueta en la PWA | `payload` | Objetivo |
| --- | --- | --- | --- |
| `RED-01` | Seguir | `{ "user_id": "ACo…" }` | `contact` |
| `RED-02` | Invitación sin nota | `{ "user_id": "ACo…" }` | `contact` |
| `RED-04` | Aceptar invitación | `{ "request_id": "…", "user_id": "ACo…" }` | `contact` |

En estas acciones, `post` y `piece_id` son **siempre `null`**. Se aprueban, vetan y resuelven con las rutas de siempre (`/api/v1/operador/actions/<id>/approve|reject|resolve`), con `expected_hash` al aprobar. Si Gustavo veta una acción de red, el contacto pasa a `discarded` y no vuelve a proponerse; la PWA lo avisa en el diálogo del veto.

`ActionOutput` añade `contact`, que es `null` en INT-* y CONT-09:
```json
"contact": { "id": "uuid", "display_name": "…", "headline": "…", "profile_url": "https://www.linkedin.com/in/…", "public_identifier": "…",
             "network_distance": "FIRST_DEGREE|SECOND_DEGREE|THIRD_DEGREE|OUT_OF_NETWORK|", "stage": "fit", "source": "commenter",
             "evidence": { "post_id": "uuid|null", "post_url": "https://…|null", "referent": "…|null", "comment": "…|null",
                           "query": "…|null", "invitation_message": "…|null" },
             "classification": { "fit": true, "role": "comprador", "modality": "projectapp", "affinity": "desconocida",
                                 "reason": "…", "confidence": 0.8, "model": "…", "classified_at": "ISO" } }
```

`GET /api/v1/operador/actions?capability=RED-01` filtra por capacidad. (Histórico: la antigua pantalla `/acciones` la filtraba también en cliente; hoy la PWA redirige `/acciones` al calendario y lo pendiente se aprueba desde Tu turno y «En cola».) En la antigua `/acciones`, una acción de red mostraba la persona (nombre enlazado al perfil en otra pestaña, titular, grado y origen; si comentó, el referente y un extracto del comentario), su clasificación (rol, modalidad y motivo), la acción propuesta y la justificación del agente.

### Contactos

`GET /api/v1/red/contacts?stage=&source=&account=` (permiso `operate_linkedin`) devuelve una lista paginada, ordenada por `updated_at` descendente. `GET /api/v1/red/contacts/<id>` devuelve un contacto. Cada contacto (`ContactOutput`) tiene esta forma:
```text
{ "id": "uuid", "account_id": "uuid", "provider_user_id": "ACo…", "public_identifier": "…", "display_name": "…",
  "headline": "…", "profile_url": "https://www.linkedin.com/in/…", "location": "…",
  "source": "commenter|search|incoming|manual",
  "evidence": { "post_id", "post_url", "referent", "comment", "query", "invitation_message" },
  "network_distance": "FIRST_DEGREE|SECOND_DEGREE|THIRD_DEGREE|OUT_OF_NETWORK|", "is_following": false,
  "stage": "candidate|fit|discarded|followed|invited|connected|closed|incoming",
  "classification": {} | { "fit", "role", "modality", "affinity", "reason", "confidence", "model", "classified_at" },
  "history": [ { "at": "ISO", "event": "discovered|classified|followed|invited|connected|closed|discarded|rejected|incoming|note", "detail": "…" } ],
  "followed_at": "ISO|null", "invited_at": "ISO|null", "connected_at": "ISO|null", "discovered_at": "ISO", "updated_at": "ISO",
  "open_action": { "id": "uuid", "capability": "RED-01", "state": "proposed" } | null }
```

`classification` vale `{}` mientras no se haya clasificado (la PWA muestra «Sin clasificar todavía»). En `evidence`, el campo que no corresponde a su `source` llega `null`.

**Comprador: nivel y puntaje (BAR-24, 17/11/2026).** `ContactOutput` suma `buyer`. Es `null` para quien no es comprador. Para un comprador:

```text
"buyer": { "level": "confirmado|probable|por_confirmar|no_encaja",
           "profile": "startup_financiada|bootstrapped|stealth|ejecutivo|",
           "us_market": false, "score": 0..100, "version": "buyer_score_v1",
           "breakdown": { "evidencia|mercado|papel|servicios|confianza": { "points", "max", "value", "why" } },
           "warnings": ["perfil con poca información", "sin ubicación"], "evidence": "…", "sources": ["https://…"],
           "entry": { "level", "score", "version", "at": "ISO" } | null }
```

- Los `points` del desglose siempre suman `score`. El puntaje ordena a los compradores y nunca excluye a nadie; solo `no_encaja` saca del barrio.
- `entry` es el nivel y el puntaje con que el equipo fue por la persona. Siguen a su nivel mientras solo está elegida y se fijan con el primer follow o la primera invitación; después no cambian aunque suba de nivel. Es `null` si no tiene recorrido.
- Un comprador que encaja y cuya verificación web sigue en curso tiene `next_step` «El equipo la seguirá; mientras, busca en la web la etapa de su empresa».
- `classification.stage_check.verdict` usa los mismos cuatro niveles. Los contactos verificados antes del 17/11/2026 pueden traer `semilla_o_mas`, `presemilla` o `sin_evidencia`, que equivalen a `confirmado`, `no_encaja` y `por_confirmar`.
- Tipos en `compartido/src/api/types.ts` (`ContactBuyer`).

| `stage` | Etiqueta en la PWA | Significado |
| --- | --- | --- |
| `candidate` | Por clasificar | Descubierto; pendiente de clasificar. |
| `fit` | Encaja | Encaja; se propondrá seguirlo. |
| `discarded` | Descartado | No encaja o Gustavo lo descartó; no se vuelve a proponer. |
| `followed` | Seguido | Seguido; se espera al menos 48 h antes de invitar. |
| `invited` | Invitado | Invitación sin nota enviada. |
| `connected` | Conectado | Conexión de primer grado. |
| `closed` | Cerrado | Invitación ignorada o retirada; no se reinvita sin ti. |
| `incoming` | Te invitó | Te invitó; se aceptará si encaja. |

Valores que muestra la PWA:
- `role`: `par` → Par, `recomendador` → Recomendador, `lider` → Líder, `comprador` → Comprador, `divulgador` → Divulgador, `aliado` → Aliado, `partner` → Partner (BAR-25, solo con `NETWORK_PROJECTAPP_BUYER_ENABLED`).
- `modality`: `personal_startups` → «Startups (personal)», `projectapp` → «ProjectApp», `alianzas` → «Alianzas», `comunidad_autoridad` → «Comunidad». Son las modalidades de la red; el calendario editorial usa las suyas (`comunidad`, «Personal · startups»).
- `affinity`: `hispanohablante_declarada` → «Hispanohablante (declarado)», `otra` → «Otra», `desconocida` → «Sin dato».
- `source`: `commenter` → «Comentó en un post de <referent>», `search` → «Búsqueda: <query>», `incoming` → «Te invitó», `manual` → «Añadido a mano».
- `network_distance`: «1.er grado», «2.º grado», «3.er grado», «Fuera de tu red»; vacío no se muestra.
- `confidence` (0 a 1) se muestra como porcentaje entero.

POST `/api/v1/red/contacts/<id>/discard` con `{ note }`, nota obligatoria. Requiere sesión humana con CSRF y el permiso `approve_actions`. Pone el contacto en `discarded`, veta su acción abierta si la tiene y devuelve `ContactOutput`. Responde 409 si el contacto ya está en `connected`, `invited`, `closed` o `discarded`; por eso la PWA solo ofrece «Descartar» en `candidate`, `fit`, `followed` e `incoming`. Organizaciones, fase 6: `{ note, for_everyone: true }` además la excluye para toda la organización (ningún miembro la toca); solo puede hacerlo quien la atiende, o cualquiera mientras nadie la atiende: si la atiende otro miembro, 409 «La atiende <nombre>: …» y nada cambia. Sin `for_everyone` (o `false`) es lo de siempre.

**El registro de personas (organizaciones, fase 6).** Solo con dos o más miembros activos; con uno, `ContactOutput` no trae la clave y nada cambia.

```text
"registro": { "attended_by": { "id": "uuid", "display_name": "…", "since": "ISO|null" } | null,
              "mine": true|false,
              "pass_to": [ { "id": "uuid", "display_name": "…" } ],
              "excluded": "Rechazada por LinkedIn|No contactar|Descartada para todos" | null }
```

- `attended_by`: el otro miembro que la atiende (nunca nada privado suyo). Entonces `next_step` es `{ "owner": null, "text": "La atiende <nombre>", "at": null }` y las apps no ofrecen «Descartar».
- `mine`: el miembro que lee la atiende; `pass_to` son los otros miembros activos a quienes puede pasarla (vacío si no la atiende).
- POST `/api/v1/red/contacts/<id>/liberar` con `{ reason }` (obligatorio): quien la atiende deja de atenderla; 403 si no la atiende, 400 sin motivo. Devuelve `ContactOutput`.
- POST `/api/v1/red/contacts/<id>/pasar` con `{ member, reason }`: la pasa a otro miembro activo con cuenta lectora; él empieza con la ficha básica y nada privado se mueve. 403 si no la atiende; 400 sin motivo o con un miembro que no existe, no está activo o no tiene cuenta.
- POST `/api/v1/red/contacts/<id>/reasignar` con `{ member, reason }`: solo el administrador; da a un miembro una persona que nadie ha tocado (el id es el de cualquier contacto de la organización; fuera de ella, 404). 400 si ya la atiende alguien. Devuelve solo la ficha de la organización, `{ person, display_name, headline, assigned_to: { id, display_name } }`, nunca el contacto (el de otro miembro es suyo).
- Cualquier propuesta para una persona que atiende otro miembro, excluida para todos o colega (`POST /api/v1/operador/actions`, un comentario en su post) responde 409 con el motivo («La atiende <nombre>.», «Este post ya lo comenta <nombre>.», «Es un colega de la organización: no es un prospecto.»). Todas con sesión humana, CSRF y `approve_actions`; auditadas (`people.released`, `people.passed`, `people.reassigned`).

### Resumen

GET `/api/v1/red/summary` (permiso `operate_linkedin`):
```json
{ "enabled": true,
  "stages": { "candidate": 3, "fit": 5, "discarded": 9, "followed": 2, "invited": 1, "connected": 0, "closed": 0, "incoming": 1 },
  "capacity": { "RED-01": { "daily": 10, "daily_used": 2, "weekly": 40, "weekly_used": 6, "left": 8, "mode": "approval" },
                "RED-02": { "…": "…" }, "RED-04": { "…": "…" } },
  "reads_today": { "comments": 4, "search": 1, "profile": 7, "sync": 1, "execution": 6 },
  "read_caps": { "comments": 60, "search": 20, "profile": 30, "sync": 4 },
  "llm": { "spent_today": 0.04, "daily": 15, "model": "…" },
  "invites_blocked": { "blocked": false, "reason": "" },
  "last_discovery_at": "ISO|null", "last_sync_at": "ISO|null" }
```

- `mode` es el modo de autonomía de la capacidad: `auto`, `approval` u `off` (la PWA muestra «Modo auto», «Modo aprobación» o «Modo apagado»).
- `llm` llega en números JSON, no en cadenas decimales como el gasto del overview. `daily` es el tope de seguridad diario de todo el equipo (`AI_DAILY_FUSE_USD`): la red no tiene tope propio.
- `invites_blocked.blocked=true` significa que LinkedIn rechazó invitaciones por límite en los últimos 7 días y que las invitaciones están en pausa. La PWA lo avisa siempre, con `reason`.
- `enabled=false` significa que el bloque está apagado (`NETWORK_ENABLED=false`). La PWA lo avisa y sigue mostrando lo guardado.
- `reads_today.execution` cuenta las lecturas de las ejecuciones de red: la comprobación previa, la relectura y la conciliación. No tiene tope (no aparece en `read_caps`), porque ninguna escritura sale sin su comprobación previa.

### Invitaciones pendientes viejas (fase 2 del comprador)

GET `/api/v1/red/invitaciones-pendientes?dias=21` (permiso `operate_linkedin`; `dias` entre 1 y 365, por defecto 21; fuera de rango, 400 con `detail`; `account` opcional, 404 si no existe). Solo lectura y nunca llama a LinkedIn. Lista las invitaciones de Gustavo que siguen pendientes después de `dias`, la más vieja primero, para que él decida si retira alguna a mano en LinkedIn: el equipo nunca retira una invitación ni vuelve a invitar mientras siga pendiente.
```json
{ "generado": "ISO", "dias": 21, "total": 1,
  "invitaciones": [ { "persona": "uuid", "nombre": "Ana Buyer", "titular": "…", "perfil": "https://www.linkedin.com/in/…",
                      "invitada": "ISO", "dias": 25, "papel": "comprador",
                      "recorrido": { "paso": "descanso", "comentarios": 2, "intento": 1, "descanso_hasta": "ISO|null" } } ],
  "nota": "Retirar una invitación es manual, en LinkedIn. …" }
```
`recorrido` es `null` para quien no tiene recorrido de comprador (pares, recomendadores…). Con `BUYER_WARMUP_ENABLED=true`, un comprador con dos comentarios que no aceptó en `BUYER_REST_AFTER_DAYS` (21) pasa a `paso: "descanso"` con su fecha de fin. La PWA todavía no lo muestra.

La pantalla `/red` muestra el resumen (capacidad de hoy con su modo, lecturas frente a sus topes, gasto del modelo frente al tope de seguridad diario del equipo y avisos) y la lista de contactos, filtrable por etapa (`/red?etapa=fit`) con fichas que llevan el recuento de cada etapa. Cada contacto enseña su clasificación, su evidencia, los tres últimos eventos del historial, su acción abierta (enlazada a `/acciones` con su estado y capacidad) y, cuando corresponde, «Descartar».

### Primer mensaje al aceptar y nota para calentados (fase 3 del comprador)

Con `BUYER_FIRST_MESSAGE_ENABLED=true` (por defecto `false`) y el líder encendido (ficha BAR-20). Apagado, nada de esto aparece.

- **Tu turno.** `tasks.mensajes` suma, después de las de RSP-07, las tarjetas `mensaje` del recorrido del comprador: `id: "dm:<borrador>"`, `title: "{persona} aceptó tu invitación"`, prioridad `importante`, `agent: "relaciones_comunidad"`, `created_at` igual a la hora en que se muestra (una hora después de aceptar como pronto). Mismas acciones que RSP-07 («Abrir su perfil», «Hecho, le escribí» `{how: "enviado"}`, «No escribirle» `{how: "no"}` con nota opcional) contra el mismo endpoint, con el id del borrador. `message` trae los campos de siempre (`piece_id` y `topic` vacíos) más tres opcionales: `comment_label` y `reply_label` (qué son `comment` y `reply`: «Su post» y «Lo que comentó el equipo», «Lo que comentó en tu post»…; `reply_label` vacío si no hay `reply`) y `origin: "recorrido"`. Sin esos campos, la tarjeta es la de RSP-07 y la PWA y la app usan sus etiquetas de siempre. Una tarjeta por persona: si hay una de RSP-07, no hay otra del recorrido. `recent` suma «Mensaje sugerido para {persona}» con `how` «Le escribiste» o «No le escribiste».
- **`POST /api/v1/respuestas/<id>/mensaje`** `{how: "enviado" | "no", note?}` acepta también el id de un borrador del recorrido. Devuelve `{ "id": "uuid", "closed": { "how": "enviado" | "no", "at": "ISO", "note": "…" } }`; repetirlo devuelve el mismo cierre. «No escribirle» saca a la persona del recorrido (`descartado_por_gustavo`). 409 si el borrador ya no está en Tu turno; 404 si el id no es ni un comentario ni un borrador de mensaje. La app nunca envía el mensaje.
- **Embudo.** `GET /api/v1/resultados/embudo-comprador` suma en `borradores` (acumulado): `fuentes: ["mensaje_sugerido", "recorrido"]`, `recorrido: { preparados, pendientes, enviados, no_enviados, parados: { reglas, juez, hecho, cupo, conversacion } }` y `notas: { preparadas, con_invitacion, enviadas, parados: { … } }`. `pendientes` y `enviados` cuentan las dos fuentes.

### Seguimientos 2 a 4 del comprador (fase 4)

Con `BUYER_SEQUENCE_ENABLED=true` (por defecto `false`), la fase 3, el líder y el inbox encendidos (ficha BAR-21). Apagado, nada de esto aparece.

- **Tu turno.** `tasks.mensajes` suma, después de las de la fase 3, las tarjetas `mensaje` de los seguimientos: `id: "dm:<borrador>"`, `title: "Seguimiento {n} de 4 para {persona}"`, prioridad `importante`, `agent: "relaciones_comunidad"`. Mismas acciones y mismo endpoint que el primer mensaje. `message` trae un campo opcional nuevo, `text_label: "Seguimiento {n} de 4"` (la etiqueta del texto sugerido; sin él, la PWA y la app ponen «Mensaje sugerido»), `comment` con el último mensaje que Gustavo le envió y `comment_label: "Tu mensaje {n-1} (hace X días)"`, `reply` y `reply_label` vacíos y `origin: "recorrido"`. La tarjeta no aparece si ella respondió ni si el inbox no se leyó en las últimas 24 h. `recent` dice «Seguimiento {n} de 4 para {persona}».
- **`POST /api/v1/respuestas/<id>/mensaje`** acepta el id de un seguimiento. «Hecho, le escribí» registra el mensaje n y empieza a contar el plazo del siguiente; «No escribirle», salida definitiva. 409 si se canceló porque ella respondió.
- **Embudo.** `GET /api/v1/resultados/embudo-comprador` suma `secuencia: { recibieron: {"1".."4"}, respondieron_tras: {"1".."4"}, comprobacion: { curso, respuestas, tras_2_o_3, tras_2_o_3_pct, muestra_chica }, descansan, activa }` y, en `borradores`, `por_numero: {"1".."4": { preparados, pendientes, enviados, no_enviados, cancelados, parados }}`. `borradores.recorrido` sigue contando solo el primer mensaje; `pendientes` suma los seguimientos listos con el interruptor encendido. `descanso` puede traer `secuencia_sin_respuesta`.

### La ruta del comprador que no publica (fase 5)

Con `BUYER_NO_POSTS_ROUTE_ENABLED=true` (por defecto `false`) y el calentamiento encendido (ficha BAR-22). Apagado, nada de esto aparece. Sin endpoints nuevos.

- **Personas y red.** Un colega de un comprador que no publica entra como contacto con `classification.role: "puente"` (y `classification.puente: { comprador, recorrido, empresa, cargo, cargo_comprador }`), etapa `fit` → `followed` → `invited` → `connected` como cualquier otro. La PWA y la app lo etiquetan «Puente» («Puentes» en los chips); un cliente que no conoce el papel muestra su nombre tal cual.
- **Tu turno.** La tarjeta del primer mensaje (fase 3) puede traer `comment_label: "Su colega (el puente)"` cuando el mensaje cita lo que hizo el puente; mismos campos y acciones.
- **Embudo.** `GET /api/v1/resultados/embudo-comprador` suma `ruta_sin_posts: { activa, definiciones, comparacion: { con_puente, sin_puente }, puentes: { pedidos, busquedas, encontrados, sin_puente: { "<motivo>": n }, seguidos, invitados, aceptaron, compradores_con_senal_del_puente, compradores_con_interaccion_del_puente }, donde_comenta: { disponible: false, motivo }, visitas: { disponible: false, motivo }, reintentos: { por_angulo }, reverificaciones: { pedidas, hechas, con_senal_nueva, vencidas } }`. `descanso` puede traer `invitacion_no_aceptada` también para quien fue invitado con menos de dos comentarios.

### Comprador: su respuesta, la reunión y la entrega del lead (fase 6)

Con `BUYER_REPLY_ENABLED=true` (por defecto `false`), la fase 4, el líder y el inbox encendidos (ficha BAR-23). Apagado, las tarjetas, la entrega y la lectura no aparecen; el webhook responde 202 sin guardar nada (con la firma buena) y los endpoints de abajo contestan como siempre, pero nada los alimenta. La máquina de LinkedIn termina en la reunión agendada: ninguno de estos datos califica al lead.

- **Tu turno, `tasks.mensajes`.** Después de los seguimientos, una tarjeta por cada respuesta de un comprador, la más vieja primero, con `id: "respuesta:<borrador>"`, prioridad `importante`, `agent: "relaciones_comunidad"` y `created_at` igual a la hora en que se clasificó. Su conversación del inbox no sale dos veces.
  - **Con borrador** (`kind: "mensaje"`). `title` según el tipo: «{persona} quiere hablar», «{persona} pide información», «{persona}: ahora no es el momento», «{persona}: no le interesa», «{persona} te dice que lo ve otra persona». `message` trae `text` (el borrador; en `interesado` y `pide_informacion` termina en una línea aparte con el enlace de agenda), `text_label` («Respuesta sugerida · con tu agenda», «… · sin insistir», «… · cierre», «… · agradece»), `comment` (lo que ella escribió) con `comment_label: "Lo que te respondió"`, `reply` (lo que falta confirmar, separado por «; ») con `reply_label: "Falta confirmar"` o vacío, `origin: "respuesta"` y `person: { id, display_name, headline, profile_url, role }`.
  - **Sin borrador** (`kind: "conversacion"`). Para «otro» (poca confianza), sin `CALCOM_BOOKING_URL` o sin un borrador que pasara las reglas y el líder: `title: "{persona} te respondió: necesita tu respuesta"`, `conversation` como en «Conversaciones e inbox» más `person`, `reply_kind` (el tipo) y `origin: "respuesta"`. `body` dice por qué no hay borrador.
  - **Acciones.** «Abrir la conversación» (`href`, la principal); «Hecho, le escribí» `{how: "enviado"}` y «No escribirle» `{how: "no"}` con nota opcional, las dos a `POST /api/v1/respuestas/<borrador>/mensaje` (el mismo endpoint de RSP-07: con el id de una respuesta la cierra; «enviado» suma `respuesta_enviada` al recorrido, «no» no cambia nada más y nunca es una salida). En `interesado` y `pide_informacion`, también «Agendó» (nota opcional con la fecha). En `otra_persona` sin perfil, también «Pegar su perfil» (nota obligatoria).
  - `recent` suma «Respuesta para {persona}» con `how` «Le escribiste» o «No le escribiste».
- **Tu turno, `tasks.comprador`** (la clave solo aparece si hay tarjetas). Todas son `kind: "aviso"` de `relaciones_comunidad`, prioridad `importante`.
  - **«Reunión agendada con {persona}».** `id: "entrega:<id>"`, `handoff: { id, contacto }`. Acciones: «Crear la oportunidad» (o «Vincular su oportunidad» si ya tiene una abierta) a `POST /api/v1/comprador/entregas/<id>/oportunidad` sin cuerpo, y «Ver la persona» (`href: "/personas/<contacto>"`).
  - **«Reserva de Cal.com sin emparejar».** `id: "reserva:<id>"`, `booking: { id, inicio }`. Acciones: un «Es {persona}» por cada comprador que recibió el enlace (`{recorrido: "<id>"}`) y «No es de un comprador» (`{descartar: true}`), las dos a `POST /api/v1/comprador/reservas/<id>/emparejar`.
  - Una PWA o app que no conoce la clave `comprador` no la muestra. Las acciones son las genéricas (`endpoint`, `body`, `note_optional`, `note_required`), así que no piden cambios en los clientes.
- **`POST /api/v1/comprador/calcom/webhook`.** Público (sin sesión ni CSRF): la única credencial es la cabecera `X-Cal-Signature-256`, el HMAC-SHA256 en hexadecimal del cuerpo exacto con `CALCOM_WEBHOOK_SECRET`. Lee `BOOKING_CREATED`, `BOOKING_RESCHEDULED` y `BOOKING_CANCELLED`. Del cuerpo usa `payload.uid`, `payload.rescheduleUid` (o `fromReschedule`), `payload.startTime`, `payload.endTime`, `payload.metadata.barrio` y el primer `payload.attendees[] { name, email }`, solo para emparejar; nada del cuerpo se ejecuta ni se muestra como instrucción.
  - Respuestas: 413 si el cuerpo pasa de 64 KB; 403 sin secreto configurado («Webhook sin configurar.») o con la firma mala («Firma inválida.»), auditados una vez por hora y sin guardar nada; 202 `{ignorado: "BUYER_REPLY_ENABLED apagado"}` con la fase apagada; 400 con un JSON inválido o sin `uid`; 200 `{ignorado: "<evento>"}` para otros eventos (el «Ping» incluido); 200 `{repetido: true}` si ese mismo cuerpo ya llegó; 200 `{reserva, estado, emparejada_por}` en lo demás.
  - Empareja por el identificador del enlace (`metadata.barrio`), la reserva que reprograma, el correo de ella en la conversación o su nombre exacto; si nada coincide, queda «sin emparejar» y aparece en Tu turno.
- **`POST /api/v1/comprador/respuestas/<borrador>/agendo`** `{note?}`: «Agendó» a mano. La nota puede traer la fecha (`dd/mm/aaaa [hh:mm]`, por defecto a las 9:00 locales, o ISO). Devuelve `{reserva, estado, inicio}`; un segundo toque no cambia nada. Con sesión humana; 404 si el borrador no es una respuesta.
- **`POST /api/v1/comprador/respuestas/<borrador>/referido`** `{note}`: el perfil (`linkedin.com/in/…`) de la persona que ella nombró. 400 si la nota no trae un perfil; 409 si la respuesta no es `otra_persona`. Devuelve `{id, referido: { nombre, perfil, estado, … }}`.
- **`POST /api/v1/comprador/reservas/<id>/emparejar`** `{recorrido}` o `{descartar: true}`. Devuelve `{reserva, estado, emparejada_por, recorrido}`; 400 sin uno de los dos; 409 si la reserva ya estaba emparejada.
- **`GET /api/v1/comprador/entregas?estado=lista|confirmada|cancelada&fuente=linkedin`** → `{ items: [entrega] }`, las 100 más nuevas; **`GET /api/v1/comprador/entregas/<id>`** → una. Solo lectura, con el permiso `operate_linkedin`; 400 con un `estado` o una `fuente` desconocidos. Es lo que leerá la máquina de ventas, neutra a la fuente:

```json
{ "id": "uuid", "fuente": "linkedin", "estado": "lista|confirmada|cancelada",
  "persona": { "contacto": "uuid", "nombre": "…", "titular": "…", "perfil": "https://www.linkedin.com/in/…", "ubicacion": "…" },
  "empresa": { "nombre": "…", "fuente": "…" },
  "recorrido": { "senal_de_entrada": { "entrada": "outbound", "ruta": "…", "elegida": "ISO", "motivo": "…", "senal": "…" },
                 "toques": { "total": 9, "por_tipo": { "comentario": 2, "…": 1 }, "comentarios": 2, "visitas": 0 },
                 "mensajes_enviados": [ { "numero": 1, "texto": "…", "enviado": "ISO", "tipo": "…" } ],
                 "respondio_a": 1, "respuesta": { "tipo": "interesado", "texto": "…", "fecha": "ISO" },
                 "puente": null, "referido_por": null, "intento": 1 },
  "conversacion": [ "Gustavo le escribió el …: «…»", "Ella respondió el … (interesado): «…»", "Agendó la reunión por Cal.com para el …." ],
  "reunion": { "inicio": "ISO", "fin": "ISO", "proveedor": "calcom|manual", "reserva": "…", "emparejada_por": "enlace|reserva_anterior|correo|nombre|gustavo|manual", "correo": "…", "nombre": "…" },
  "negocio": [ { "hecho": "…", "fuente": "…" } ],
  "oportunidad": { "id": "uuid", "etapa": "reunion" } | null,
  "recorrido_id": "uuid", "conversacion_id": "uuid" | null,
  "creada": "ISO", "actualizada": "ISO", "confirmada": "ISO" | null }
```

  Sin calificación (presupuesto, autoridad, necesidad o plazo): eso es de la máquina de ventas. `conversacion` es la conversación en tres líneas armadas sin modelo (su primer mensaje, la respuesta de ella, la reserva); `negocio`, solo hechos con su fuente.
- **`POST /api/v1/comprador/entregas/<id>/oportunidad`** (sin cuerpo, sesión humana): «Crear la oportunidad», el toque de Gustavo (PRS-09: el equipo nunca la crea solo). Crea la oportunidad en etapa `reunion` (canal `linkedin`, con la empresa y la próxima acción en la fecha de la reunión) o vincula la que ella ya tenía abierta, y la enlaza con la conversación y el recorrido. Devuelve la entrega con `estado: "confirmada"`; repetirlo devuelve lo mismo; 409 si la reunión se canceló.
- **`GET /api/v1/comprador/lectura-semanal`** (solo lectura, `operate_linkedin`): `{ generado, semana, muestra_chica, invitaciones, tabla: [ { etapa, sintoma, causa, cambio, fuente_umbral, n, de, valor_pct, umbral_pct, umbral: "mínimo|máximo", rota } ], se_rompe, causa, cambio, semana_actual, semana_anterior, borradores: { pendientes, enviados }, regla, lineas: [≤5], activa }`. Con menos de 30 invitaciones, `muestra_chica: true` y `se_rompe: null`.
- **Embudo.** `GET /api/v1/resultados/embudo-comprador`: `interesados` y `reunion` cuentan con datos reales. Suma `respuestas: { activa, clasificadas, por_tipo: { interesado, pide_informacion, no_es_el_momento, no_le_interesa, otra_persona, otro }, borradores: { preparados, pendientes, sin_borrador, enviados, no_enviados, parados }, reuniones, horas_respuesta_a_reunion: { mediana, personas } }` y, en `borradores`, `respuestas: { preparados, pendientes, sin_borrador, enviados, no_enviados, parados: { … } }`. `pendientes` y `sin_borrador` son 0 con el interruptor apagado.
- **Resumen semanal.** `GET /api/v1/resultados/resumen-semanal` suma `comprador` con la lectura de esa semana (o `{ disponible: false, motivo }` con la fase apagada).

### Trabajos y roles (escena de la oficina)

Hay cuatro trabajos nuevos (`Job.kind`), más `check_buyer_stages` (18/11/2026: la verificación web de la etapa de un comprador, en su propia corrida). Sus roles se derivan en `/api/v1/oficina/actividad`, sin cambios en la PWA:

| Trabajo | Rol |
| --- | --- |
| `discover_network` | `investigador_referentes` |
| `classify_contacts` | `investigador_referentes` |
| `check_buyer_stages` | `investigador_referentes` |
| `plan_network` | `relaciones_comunidad` |
| `sync_network` | `relaciones_comunidad` |

## Oficina (escena)

GET `/api/v1/oficina/actividad`:
```json
{ "updated_at": "ISO",
  "roles": { "<role_id>": { "status": "trabajando|en_espera|diseno", "detail": "texto corto", "since": "ISO|null" } } }
```

Los 16 `role_id`, agrupados por equipo:
- **Estrategia y perfil:** `posicionamiento`, `perfil`.
- **Observatorio:** `investigador_referentes`, `analista_barrio_resultados`.
- **Mesa editorial:** `director_editorial`, `copywriter_a`, `copywriter_b`.
- **El barrio (lectores):** `lector_comprador`, `lector_recomendador`, `lector_divulgador`, `lector_lider`, `lector_par`.
- **Revisión:** `editor_verificador`.
- **Relaciones (nuevo):** `relaciones_comunidad`, `conversaciones_inbox`.
- **Operación (nuevo):** `operador_cuenta`, que es un servicio y no un agente de IA.

El estado `diseno` significa que el rol tiene contrato pero aún no está implementado. Nunca se simula actividad.

## Notificaciones push (Web Push con VAPID)

| Método y ruta | Cuerpo | Respuesta |
| --- | --- | --- |
| GET `/api/v1/push/key` | — | `{ public_key }` en base64url, para `applicationServerKey`. |
| POST `/api/v1/push/subscriptions` | `PushSubscription.toJSON()` = `{ endpoint, keys: { p256dh, auth } }` | 201 o 200 |
| POST `/api/v1/push/unsubscribe` | `{ endpoint }` | 204 |
| POST `/api/v1/push/test` | — | 202, y envía una notificación de prueba a las suscripciones del usuario. |

El payload de cada push es JSON `{ title, body, url, tag }`. El service worker muestra la notificación y, al tocarla, abre o enfoca `url` (por ejemplo `/maquina`, `/acciones?state=uncertain`, `/editorial/<id>` o `/ajustes` cuando LinkedIn caduca pronto).

## Conocimiento y memoria (rutas existentes)

- `POST /api/v1/search` con `{ query, limit: 1-20, mode: "lexical" }` responde `{ results: [{ id, title, session, score, channels }], relations, warnings }`. El modo `hybrid` cuesta dinero: no se ofrece en la interfaz.
- `GET /api/v1/units/<id>` devuelve la unidad original con `sources`. `GET /api/v1/sources/<clase:clave>` devuelve la evidencia.
- `GET /api/v1/memory` devuelve una lista de `{ id, namespace, key, version, value, status, author, evidence, created_at }`.
- `POST /api/v1/memory/proposals` con `{ namespace: "user", key, value, evidence, expected_version }`.
- `POST /api/v1/memory/<id>/confirm` con `{ expected_version }`, que requiere sesión humana.
- `POST /api/v1/runs` con `{ agent: "posicionamiento|perfil", task, execute: false, mode: "lexical" }` responde 202 con un trabajo. `GET /api/v1/runs/<id>` devuelve el trabajo con `result.payload`, que es una vista previa con contexto. Ejecutar con IA (`execute: true`) cuesta dinero y solo se ofrece con una confirmación explícita.

## Resultados

Fuente: `agentes-linkedin/infra/src/team_backend/resultados.py` y `docs/metricas-resultados.md`, donde están el ejemplo completo y las fuentes. Es solo lectura, con el permiso `operate_linkedin`.

GET `/api/v1/resultados?dias=7|28|90&modalidad=todo|personal_startups|projectapp`
- Por defecto, `dias=28` y `modalidad=todo`. Otro valor devuelve 400.
- `modalidad` filtra solo las secciones 1 y 2 (por `classification.modality`). Seguidores, conexiones y visitas son de toda la cuenta.

```json
{ "periodo": { "desde": "AAAA-MM-DD", "hasta": "AAAA-MM-DD", "dias": 28, "datos_hasta": "ISO",
               "anterior": { "desde": "AAAA-MM-DD", "hasta": "AAAA-MM-DD" } },
  "modalidad": "todo", "zona_horaria": "America/Bogota",
  "negocio": { "disponible": false, "motivo": "Mediremos oportunidades cuando registres la primera o conectemos el inbox", "inbound": KPI },
  "audiencia": { "followers": KPI, "connections": KPI, "profile_views": KPI, "new_fit_connections": KPI,
                 "roles": { "items": [{ "role", "value" }] | null, "definition", "unavailable_reason" },
                 "acceptance_rate": KPI, "funnel": { "stages": { "<etapa>": n }, "order": [...], "aside": [...], "definition" },
                 "recurrent_people": KPI },
  "contenido": { "kpis": { "median_impressions": KPI, "engagement_pct": KPI, "substantive_comments": KPI, "consistency": KPI },
                 "chart": { "bars": [{ "piece_id", "date", "impressions", "cut": "7d|24h|null", "fallback" }],
                            "median_previous_4_weeks": { "7d", "24h" }, "definition" },
                 "best_post": { "piece_id", "first_line", "date", "pillar", "impressions", "engagement_pct", "cut" } | null,
                 "by_pillar": { "cut", "formula", "items": [{ "pillar", "value", "posts" }] },
                 "posts": [{ "piece_id", "date", "published_at", "first_line", "pillar", "url", "impressions_24h", "impressions_7d",
                             "reactions", "comments", "reposts", "engagement_pct", "cut", "commenters_by_role": { "<rol>": n } | null }] },
  "equipo": { "comments_published": KPI, "comments_replied": KPI, "follows": KPI, "invites": KPI, "accepts": KPI,
              "pieces_published": KPI, "pieces_blocked": KPI, "pieces_vetoed": KPI,
              "spend": { "today": { "general|editorial|network|other": { "spent", "budget": null } },
                         "month": { "general|editorial|network|other": { "spent", "budget": null }, "total": { "spent", "budget" } },
                         "accumulated": { "spent", "budget" }, "other_providers": { "<proveedor>": { "today", "month", "accumulated", "budget" } },
                         "daily_fuse", "month_start", "definition" } } }
```

Cada `KPI` tiene la forma `{ value, previous, delta, delta_pct, comparable, series: [{ date, value }] | null, definition, formula | null, unavailable_reason | null }`, y algunas fichas añaden campos:
- `numerator` y `denominator` en las proporciones;
- `cut`, `posts_measured` y `posts_total` en el contenido;
- `measured: { from, to }` en la audiencia;
- `window_days` en las visitas;
- `top` en `recurrent_people`.

Reglas para la PWA:
- **Sin dato.** `value: null` es «sin dato»: la ficha muestra un guion largo y `unavailable_reason`, nunca 0. Una proporción con denominador 0 o ausente también llega en `null`, con su motivo.
- **Variación.** `delta` y `delta_pct` solo llegan con `comparable: true`, es decir, cuando los dos periodos tienen dato y el anterior quedó cubierto entero por su fuente. Si no, la variación va en gris: «sin comparación».
  - `delta_pct` está en % con un decimal y es `null` si el valor anterior es 0.
  - En las fichas en %, `delta` va en puntos porcentuales.
- **Contenido.** Se compara a la misma edad: `cut` vale `7d`, o `24h` mientras ningún post del periodo cumpla 7 días. En `chart.bars`, `fallback: true` marca un post que aún no cumple 7 días y se pinta con sus impresiones a 24 h.
- **Gasto.** `spend` llega en números JSON. Hay un solo presupuesto de IA para todo el equipo: `month.total` suma todos los proveedores del mes y su `budget` es `AI_MONTHLY_LIMIT_USD`; `daily_fuse` es el tope de seguridad diario (`AI_DAILY_FUSE_USD`). Las áreas de `today` y `month` (Anthropic) solo traen su gasto, con `budget: null`. El `budget` de `accumulated` y de `other_providers.*` es el techo opcional del proveedor (`<PROVEEDOR>_LIMIT_USD`, mensual salvo `<PROVEEDOR>_LIMIT_WINDOW=total`) o `null` si no está fijado.
- **Oportunidades.** Mientras `negocio.disponible` sea `false`, la sección 1 muestra un único bloque con `motivo` y la ficha de inbound.

**Detalle de una pieza.** `GET /api/v1/editorial/pieces/<id>` añade dos campos:
- `snapshots: [{ kind: "24h|72h|7d", impressions, reactions, comments, reposts, engagement_pct, captured_at, age_hours }]`;
- `commenters: [{ provider_user_id, name, substantive, role, fit }] | null`, que es `null` si los comentarios nunca se leyeron.

`metrics` sí se serializa: lleva los últimos valores leídos (`impressions`, `reactions`, `comments`, `reposts`, `observed_at`, `source` (`linkedin`), `provider_post_id` y `share_url`).

Hay un trabajo nuevo, `collect_metrics`, que el autopiloto encola más o menos cada `METRICS_EVERY_MINUTES`. No tiene rol en la escena de la oficina.

**Analítica de LinkedIn.** `GET /api/v1/resultados/analitica?periodo=7d|14d|28d|90d|365d` (por defecto `28d`) o `?desde=AAAA-MM-DD&hasta=AAAA-MM-DD`, con `cuenta` opcional. Es la analítica de creador de una cuenta `directo` del miembro de quien pregunta, servida desde lo importado: nunca llama a LinkedIn. Una `cuenta` de otro miembro responde 400, igual que una desconocida. Días UTC. Trae `disponible`, `periodo`, `limites`, `actualizado`, `ultimo_error`, `totales` (fichas KPI con `days` y `days_with_data`), `serie`, `seguidores`, `posts` y `demografia`. La forma completa y sus reglas están en «Analítica de LinkedIn» de `agentes-linkedin/infra/docs/metricas-resultados.md`. La importa el trabajo `import_analytics`, una vez al día, con el rol `analista_barrio_resultados` en la escena.

**Embudo del comprador.** `GET /api/v1/resultados/embudo-comprador?semanas=1..26` (por defecto 8; fuera de rango, 400 con `detail`). Es solo lectura, con el permiso `operate_linkedin`, y nunca llama a LinkedIn. Trae el acumulado y cada semana (la cohorte de elegidos y su actividad), por etapa: elegidos → calentados (1 y 2 comentarios) → invitados → aceptaron → recibieron mensaje → respondieron → interesados → reunión. Cada etapa trae `personas`, `paso_pct` y `desde_elegidos_pct`. Incluye las comparaciones (ruta, calentamiento, nota, señal antes de invitar, señal de compra con fuente, entrada), los borradores pendientes frente a enviados y `muestra_chica` con menos de 30 invitaciones. La forma completa está en «Embudo del comprador» de `agentes-linkedin/infra/docs/metricas-resultados.md` (ficha BAR-18). La PWA todavía no lo muestra.

Desde el 17/11/2026 (BAR-24) trae además `entrada_comprador`, de solo lectura, con los compradores salientes separados por el nivel y por el tramo de puntaje con que el equipo fue por ellos:

```text
"entrada_comprador": {
  "por_nivel": { "confirmado|probable|por_confirmar|no_encaja|sin_nivel": { "elegidos", "seguidos", "calentados", "invitados", "aceptaron", "respondieron" } },
  "por_puntaje": { "80-100|60-79|40-59|0-39|sin_puntaje": { …las mismas seis etapas… } },
  "version": "buyer_score_v1" }
```

`calentados` cuenta a quien recibió al menos un comentario antes de la invitación. `sin_nivel` y `sin_puntaje` agrupan los recorridos anteriores a BAR-24.

Desde el 17/11/2026 (BAR-25), solo con `NETWORK_PROJECTAPP_BUYER_ENABLED=true`, el embudo suma tres claves de solo lectura (apagado, no aparecen):

```text
"por_linea":    { "projectapp|startup": <bloque> },
"por_segmento": { "educacion_en_linea|retail_ecommerce|duenos_latinos_eeuu|otro": <bloque> },
"prueba_projectapp": { "semana", "de": 13, "desde": "2026-11-17", "revision": "2027-02-17", "activo",
                       "por_segmento": { "<segmento>": { "invitaciones", "aceptaron", "respondieron", "reunion", "muestra" } },
                       "por_linea":    { "projectapp|startup": { …lo mismo… } },
                       "partner": { "invitaciones", "muestra" }, "regla" } }
```

`<bloque>` tiene la forma de `acumulado` (`personas`, `etapas`, `invitaciones`, `muestra_chica`, `aviso`). La línea y el segmento son los de la entrada del recorrido (`BuyerJourney.line`/`segment`, migración `0054`); un recorrido anterior sin línea cuenta como `startup`. `muestra` es `true` desde 30 invitaciones: antes no se juzga.

En `ContactOutput.classification`, el comprador (`buyer`) puede traer además `line` (`projectapp|startup`) y, solo en la línea ProjectApp, `papel` (`lider_tecnologia|dueno`), `segment`, `also_segments`, `company_size` (`menos_de_20|20_a_200|201_a_1000|mas_de_1000|""`), `size_basis` (`web` cuando lo dio la verificación web), `score_version: "buyer_score_v2"` y, en `score_breakdown`, las piezas del puntaje v2 (`evidencia`, `tamano`, `senal`, `mercado`, `papel`, `confianza`). El rol nuevo `partner` (agencia o consultora que podría derivar desarrollo) aparece solo con el interruptor encendido.


## Rediseño (DISENO-VISTAS.md): Tu turno, Calendario, Personas, Ajustes

Detalle y semántica en `agentes-linkedin/infra/docs/rediseno-backend.md`. Las escrituras requieren sesión humana con CSRF; un token de servicio recibe 403. Las horas son ISO en UTC; los días del calendario se calculan en `America/Bogota`.

### Tu turno

**`GET /api/v1/tu-turno`**

```json
{ "count": 4, "critical": true, "counts": { "avisos": 2, "preguntas": 2, "tareas": 0 },
  "top": Card | null,
  "alerts": [Card], "questions": [Card], "later": [Card],
  "tasks": { "perfil": [], "conversaciones": [] },
  "recent": [{ "kind": "question | alert", "id": "…", "title": "…", "at": "iso", "how": "Respondida | No quisiste compartirla | Confirmaste que se aplicó | Reconectado | Reanudada" }],
  "summary": { "done_today": { "posts": 1, "comments": 6, "reactions": 3, "follows": 4, "invites": 2, "accepts": 0 }, "next_piece": { "id": "uuid", "scheduled_for": "iso" } | null } }
```

- **Contador.** `count` suma avisos, preguntas pendientes y tareas.
  - No cuenta las preguntas pospuestas ni las vencidas: esas van en `later`, con tono `muted`.
  - `critical` indica si hay algún aviso crítico, para pintar el contador en rojo.
- **`top`.** Es el elemento más urgente, para la tarjeta de la Oficina. Va en este orden: avisos críticos, luego los demás avisos, luego preguntas por plazo.
- **`Card`:**

```json
{ "id": "linkedin_expired | linkedin_expiring | uncertain:<proposal_id> | machine_paused | account_paused:<id> | question:<id> | approval:<proposal_id>",
  "type": "aviso | pregunta | perfil | conversacion | resumen | aprobacion", "critical": true, "tone": "bad | warn | info | ok | muted",
  "agent": "operador_cuenta | director_editorial | …", "agent_label": "Operador de cuenta", "title": "¿Salió o no?",
  "body": "…", "deadline": "iso" | null, "created_at": "iso" | null,
  "actions": [{ "label": "Sí, se aplicó", "endpoint": "/api/v1/operador/actions/<id>/resolve", "body": { "outcome": "confirmed" }, "note_required": true, "primary": true }
              | { "label": "Reconectar LinkedIn", "href": "/api/v1/linkedin/oauth/start", "primary": true }],
  "attempt": { "capability": "INT-03", "label": "Comentario", "text": "…", "reaction": null,
               "target": { "kind": "post | person | own", "name": "…", "url": "…" }, "at": "iso", "url": "…" },
  "question": QuestionOutput }
```

- `attempt` solo viene en avisos `uncertain`; `question`, solo en las preguntas.
- **Aprobación** (`type: "aprobacion"`, `id: "approval:<proposal_id>"`, Importante): una propuesta en `proposed` de una capacidad en modo `approval` (`OPERATOR_AUTONOMY`; las de red lo están por defecto), que la política no toca y solo Gustavo decide. El título dice qué («¿Apruebas seguir a Laura Gómez?»), `body` es la justificación del agente y `deadline` es cuándo deja de esperar (la hora de la pieza, o `created_at` + `OPERATOR_PROPOSAL_TTL_HOURS`). Acciones: «Aprobar» (`POST …/actions/<id>/approve` con `{ "expected_hash": "<payload_hash>" }`, la principal), «Vetar» (`POST …/actions/<id>/reject`, `note_required`; en red descarta a la persona) y un enlace a la pieza o a la ficha. Trae `approval: { proposal_id, capability, label, text, reaction, target, piece_id, network, expires_at }`. Lo aprobado sale en `recent` con `how: "Aprobada"`. `counts.aprobaciones` las cuenta.
- **Al ejecutar una acción,** se envía su `body` más `note` cuando `note_required`. «Reanudar» la máquina es `POST /api/v1/operador/control {"paused": false}`, con `reason` opcional.
- **Los avisos informativos no entran aquí:** invitaciones limitadas por LinkedIn, piezas bloqueadas o presupuesto. Están en Personas (`red/summary.invites_blocked`), en el Calendario y en Ajustes.

**Preguntas del equipo**
- `GET /api/v1/preguntas?state=open|answered|declined` devuelve una lista paginada de `QuestionOutput`:

```json
{ "id": "uuid", "kind": "ask | confirm", "agent": "director_editorial", "agent_label": "Director editorial",
  "question": "¿Has liderado la migración de un monolito a microservicios?", "purpose": "Para el post del jueves…",
  "answer_type": "text | yes_no | choice | number | date", "options": ["Tiempo completo", "Parcial"],
  "memory_key": "experiencia.migracion", "proposed_value": { "texto": "…", "uso_publico": true }, "suggested_public": true,
  "deadline": "iso" | null, "postponed_until": "iso" | null, "pending": true, "expired": false,
  "origin": "piece:<id> | memoria", "state": "open", "answer": "", "public_use": null, "answered_at": null, "created_at": "iso" }
```

- `POST /api/v1/preguntas/<id>/responder` recibe `{ "text": "…", "value": "si | no | <opción> | <número> | AAAA-MM-DD", "public_use": true|false|null, "accept": false }`.

  | `answer_type` | Campos |
  | --- | --- |
  | `text` | `text` |
  | `yes_no` | `value` (si o no) y `text` opcional como detalle |
  | `choice` | `value` (una de `options`) y `text` opcional |
  | `number` y `date` | `value` |

  En `kind=confirm`, `{ "accept": true }` confirma el dato propuesto y `text` lo corrige. Responde 400 si el valor no es válido y 409 si la pregunta ya no está abierta.
- `POST /api/v1/preguntas/<id>/deshacer`: dentro de los 15 minutos siguientes a responder, devuelve la memoria a su estado anterior y reabre la pregunta (409 después).
- `POST /api/v1/preguntas/<id>/mas-tarde`: la pospone 3 días y la saca del contador.
- `POST /api/v1/preguntas/<id>/no-compartir`: cierra la clave para siempre.

**Lo que el equipo sabe de ti**
- `GET /api/v1/memoria/hechos`:

```json
[{ "key": "experiencia.primer_cliente_ia", "topic": "¿Cuál fue tu primer cliente con IA?", "text": "…", "public_use": true,
   "version": 4, "edits": 2, "origin": { "kind": "question | manual | memoria", "agent": "director_editorial", "agent_label": "Director editorial", "question": "…" },
   "updated_at": "iso" }]
```

- `edits` es el número de versión que se muestra: v2 significa que se editó una vez.
- `POST /api/v1/memoria/hechos` recibe `{ "text": "…", "public_use": false, "topic": "Límites" }`: «Añadir algo que quieras que sepan». Se confirma directamente y responde 201 con la lista.
- `POST /api/v1/memoria/hechos/<key>/corregir` recibe `{ "text": "…", "public_use": true }`.
- `POST /api/v1/memoria/hechos/<key>/retirar` recibe `{ "reason": "…" }`.

**Orientación**
- `GET /api/v1/orientacion` devuelve `{ "text", "updated_at", "updated_by" }`.
- `PUT /api/v1/orientacion` recibe `{ "text" }`, de 4000 caracteres como máximo.

### Calendario

**`GET /api/v1/calendario?desde=AAAA-MM-DD&hasta=AAAA-MM-DD`**. Por defecto cubre el mes en curso; el máximo es de 93 días. Un rango inválido devuelve 400.

```json
{ "timezone": "America/Bogota", "today": "2026-11-07", "lead_hours": 12,
  "layers": { "tuyo": true, "publicaciones": true, "red": true, "conversaciones": "parcial", "sistema": true },
  "days": [{ "date": "2026-11-07",
             "counts": { "comments": 6, "reactions": 3, "follows": 4, "invites": 2, "accepts": 0, "connections_fit": 1 },
             "events": [{ "id": "…", "layer": "tuyo | publicaciones | red | conversaciones | sistema", "kind": "…", "at": "iso" | null,
                          "title": "…", "state": "…" | null, "important": true, "link": "/calendario/pieza/<id> | /personas/<id> | /tu-turno | …" | null,
                          "people": [{ "id": "uuid", "name": "…", "role": "par" }], "impressions": 1200, "skip_reason": "…", "estimate": true }] }] }
```

- `kind` por capa:

  | Capa | Valores de `kind` |
  | --- | --- |
  | `publicaciones` | `piece_published`, `piece_scheduled`, `piece_preparing`, `piece_skipped`, `piece_blocked`, `piece_failed`, `piece_uncertain`, `piece_vetoed`, `piece_discarded` y `piece_publishing` |
  | `red` | `connection_fit` (agrupado, con `people`), `invitation_received`, `invitation_accepted` e `invite_expected` (estimación, `important:false`, con `people`) |
  | `tuyo` | `deadline` (plazo de una pregunta), `meeting` y `opportunity_next` (siguiente acción de una oportunidad), `linkedin_expiry` y `resolved` (`important:false`) |
  | `conversaciones` | `opportunity` (creada o que cambia de etapa; el inbox llega después) |
  | `sistema` | `machine_paused`, `machine_resumed`, `account_paused`, `action_uncertain`, `action_failed` y `linkedin_expired` |

- Los eventos llegan ordenados por prioridad de capa (Tuyo > Sistema > Publicaciones > Conversaciones > Red) y luego por hora.

**Vista Lista, «Próximo» y «Ver todo lo del día»**
- La ruta es `GET /api/v1/actividad`. Parámetros:

  | Parámetro | Valores |
  | --- | --- |
  | `tipo` | `todo`, `publicaciones`, `comentarios`, `reacciones` o `red` |
  | `desde` y `hasta` | AAAA-MM-DD |
  | `no_salio` | `1` muestra también lo vetado, descartado, caducado o sustituido |
  | `limit` y `offset` | paginación |

- Respuesta:

```json
{ "upcoming": { "pieces": [{ "piece_id": "uuid", "slot_date": "2026-11-08", "scheduled_for": "iso", "status": "scheduled | preparing | publishing | awaiting_approval",
                             "stage": "director | redactor | lectores | seleccion | verificador", "thesis": "…", "excerpt": "3 primeras líneas",
                             "pillar": "applied_ai", "modality": "projectapp", "primary_reader": "lector_comprador",
                             "action": { "id": "uuid", "state": "approved" } | null, "vetoable": true, "impressions": null, "skip_reason": null, "note": "" }],
                "queued": [Item + { "expected_at": "iso" | null, "awaiting_approval": false | true, "payload_hash": "sha256", "expires_at": "iso" }] },
  "items": [Item], "next_offset": 50 | null }
```

- `Item`:

```json
{ "id": "uuid", "capability": "INT-03", "label": "Comentario", "agent": "relaciones_comunidad", "state": "confirmed",
  "state_label": null | "En curso" | "Incierta" | "Fallida" | "Vetada por ti" | "Descartada por la política" | "Caducada" | "Sustituida",
  "important": false, "at": "iso", "date": "2026-11-07", "text": "…" | null, "reaction": "linkedin_like" | null,
  "target": { "kind": "post | person | own", "name": "…", "headline": "…", "url": "…", "post_excerpt": "…", "contact_id": "uuid", "role": "par" },
  "url": "enlace en LinkedIn", "rationale": "…", "decided_by": "gustavo | lider | politica | null", "decision_note": "…",
  "execution_note": "…", "review": { "decision": "approve | discard", "answers": { "aporta": 0.92 }, "reasons": [], "model": "jev-1.14.0" }, "piece_id": "uuid" | null }
```

- Un `tipo` desconocido devuelve 404.
- Vetar una pieza o una acción en cola es `POST /api/v1/operador/actions/<id>/reject {"note"}`. En una acción de red, descarta a la persona.
- **Molde del día (`REFERENTES_MOLDE`, apagado por defecto).** En `GET /api/v1/estrategia/semana`, un día cuyo plan se
  escribe sobre el molde de un post de referente trae además
  `"molde": { "id": "molde:<uuid>", "etiqueta": "Lista anunciada · Lista · Pregunta", "estado": "sostenida" | "hipotesis", "autor": "…", "url": "enlace al post", "veces_mediana": 3.0 }`.
  Sin molde (o con el interruptor apagado) la clave no aparece: ningún día cambia de forma. Ver
  [OBS-08](../docs/funcionalidades/observatorio-referentes.md#obs-08).

### Personas

- **`GET /api/v1/red/contacts`.** Además de `stage` y `source`, admite:
  - `stage=opportunity`, que filtra por las personas con una oportunidad abierta;
  - `q` (nombre o titular), `role` y `modality`; `role=sin_etiqueta` filtra a quienes no tienen rol del barrio;
  - `vista=conexiones` (Personas › Conexiones en la app): solo las personas en `connected`, la conexión más reciente primero (`connected_at`, o `updated_at` si falta), sin mirar `stage`.
- **Campos nuevos de `ContactOutput`:**

```json
{ "display_stage": "candidate | fit | followed | invited | connected | incoming | closed | discarded | opportunity",
  "notes": [{ "id": "…", "at": "iso", "text": "…", "by": "gustavo" }],
  "opportunity": { "id": "uuid", "stage": "reunion", "stage_label": "Reunión", "modality": "projectapp", "next_action": "…", "next_action_at": "iso" } | null,
  "next_step": { "owner": "equipo | gustavo | null", "text": "El equipo la invitará cuando termine la espera", "at": "iso" | null,
                 "action": { "id": "uuid", "capability": "RED-02", "state": "approved" } },
  "your_turn": false, "last_event": { "at": "iso", "event": "followed", "detail": "…" } | null }
```

- **`POST /api/v1/red/contacts/<id>/notas`** recibe `{ "text" }`, añade una nota y devuelve el contacto (201).
- **`GET /api/v1/red/summary`.** `stages` añade `opportunity` (número) y `conversation` (`null` hasta que llegue el inbox). `connections` cuenta las conexiones por rol del barrio para los chips de Conexiones: `{ "total": 5, "roles": { "comprador": 2, "par": 1, "divulgador": 1, "sin_etiqueta": 1 } }` (`sin_etiqueta`: sin `classification.role`).
- **Oportunidades.** `GET /api/v1/oportunidades?stage=&modality=&contact=` devuelve una lista paginada de `OpportunityOutput`:

```json
{ "id": "uuid", "person": "Laura Gómez", "contact": { "id": "uuid", "display_name": "…", "headline": "…", "profile_url": "…", "stage": "connected", "role": "comprador" } | null,
  "person_name": "", "company": "Retail SAS", "modality": "personal_startups | projectapp | por_clasificar",
  "channel": "linkedin | email | llamada | evento | otro",
  "stage": "conversacion | necesidad | cualificada | reunion | propuesta | acuerdo | sin_acuerdo",
  "attribution": "cito_contenido | lo_dijo | inferido | desconocido", "need": "…", "budget": "…", "dedication": "…",
  "next_action": "…", "next_action_at": "iso" | null, "notes": "…", "history": [{ "at": "iso", "event": "created | stage", "detail": "Conversación → Reunión" }],
  "days_in_stage": 3, "created_at": "iso", "updated_at": "iso", "stage_changed_at": "iso", "closed_at": "iso" | null }
```

- **Escrituras de oportunidades:**
  - `POST /api/v1/oportunidades` exige `modality` y además `contact` o `person_name` (400 si falta la persona).
  - `PATCH /api/v1/oportunidades/<id>` acepta cualquier campo del formulario.
  - `DELETE /api/v1/oportunidades/<id>` devuelve 204.
- **Referentes:**
  - `ReferentOutput` añade `contacts_count`: las personas del barrio que salieron de sus posts.
  - `PATCH /api/v1/operador/referents/<id>` recibe `{ "active": false, "reason": "…" }` para desactivar, reactivar o cambiar el motivo.
  - `DELETE /api/v1/operador/referents/<id>` lo quita y devuelve 204.
  - `ReferentOutput.kind`: `nicho` o `industria`. La PWA y la app muestran «Industria» en la tarjeta.
  - <a id="referentes-analisis"></a>`GET /api/v1/referentes/analisis?account=<uuid>&dias=<7-365>` (solo lectura; `operate_linkedin`; 400 con parámetros inválidos, 404 con una cuenta que no existe). «Qué les funciona y qué no» a los referentes de industria ([plan](../docs/plan-referentes-industria.md#analisis)): sin lecturas de LinkedIn ni llamadas pagadas. Solo etiquetas, cifras, fechas y el enlace de cada post; ninguna frase de un post.

```json
{ "activo": false, "regla": "analisis-v1",
  "umbrales": { "base": "mediana de los otros posts originales del mismo autor con ≥48 h, de los últimos 120 días; sin contar el post juzgado",
                "funciono": "≥2x su mediana de interacciones, z robusto ≥3 y ≥20 interacciones", "no_funciono": "≤0.5x su mediana de interacciones",
                "min_posts_base": 6, "sostenida": "…", "tendencia": "…" },
  "muestra": { "posts": 42, "referentes": 6, "dias": 120, "desde": "iso", "hasta": "iso" },
  "referentes": [{ "id": "uuid", "nombre": "…", "tipo": "industria", "posts": 15, "funciono": 2, "normal": 9, "no_funciono": 2, "sin_juicio": 2,
                   "mediana_interacciones": 45, "muestra_pequena": false,
                   "temas": [{ "valor": "mvp_alcance", "posts": 4, "con_juicio": 3, "funciono": 2, "no_funciono": 0, "veces_mediana": 7.5, "muestra_pequena": false }],
                   "estructuras": [{ "valor": "lista_anunciada·lista·pregunta", "…": "igual que temas" }] }],
  "destacados": [{ "post_id": "uuid", "url": "https://www.linkedin.com/feed/update/…", "publicado": "iso", "referente": { "id": "uuid", "nombre": "…" },
                   "veredicto": "funciono | no_funciono",
                   "metricas": { "interacciones": { "valor": 340, "mediana_autor": 45, "veces": 7.56, "muestra": 13 },
                                 "reacciones": { "valor": 300, "mediana_autor": 40, "veces": 7.5, "muestra": 13 },
                                 "comentarios": { "…": "igual" }, "compartidos": { "valor": null, "mediana_autor": null, "veces": null, "muestra": 0 } },
                   "partes": { "recurso_visual": { "tipo": "imagen | imagenes | video | documento | carrusel | encuesta | enlace | evento | otro | desconocido", "detalle": "no_disponible" },
                               "gancho": { "tipo": "pregunta | lista_anunciada | historia | cifra | contraste | primera_persona | afirmacion", "palabras": 8, "linea_propia": true },
                               "cuerpo": { "tema": "mvp_alcance", "formato": "lista | historia | opinion_contraria | caso | tutorial | datos | pregunta_abierta | opinion",
                                           "angulo": "…", "esquema": ["gancho", "lista"], "items_lista": 5 },
                               "cierre": { "tipo": "pregunta | llamado | enlace | resumen | afirmacion", "cta": true },
                               "longitud": { "banda": "corto | medio | largo", "palabras": 41, "lineas": 8, "lineas_cortas_pct": 100 } },
                   "firma": "lista_anunciada·lista·pregunta", "pilar": "business_to_product | applied_ai | architecture_delivery | otro",
                   "coyuntura": { "flag": false, "senales": ["menciona_noticia", "menciona_fecha", "menciona_lanzamiento", "varios_referentes_misma_semana"], "referentes_misma_semana": null },
                   "apto_como_modelo": true }],
  "por_parte": { "tema": [], "recurso_visual": [], "gancho": [], "formato": [], "cierre": [], "longitud": [] },
  "estructuras_sostenidas": [{ "id": "estructura:lista_anunciada·lista·pregunta", "firma": "…", "gancho": "…", "formato": "…", "cierre": "…",
                               "etiqueta": "Lista anunciada · Lista · Pregunta", "posts": 7, "con_juicio": 3, "veces_mediana": 7.5,
                               "posts_que_funcionaron": 3, "autores": 2, "semanas": 3, "estado": "sostenida | hipotesis", "faltan": [] }],
  "estructuras_por_debajo": [{ "id": "estructura:…", "etiqueta": "…", "posts": 2, "con_juicio": 2, "no_funciono": 2, "veces_mediana": 0.22, "muestra_pequena": true }],
  "temas_en_tendencia": [{ "id": "tendencia:nombre:devday", "tema": "devday", "tipo": "nombre | tema", "por": "varios_referentes_misma_semana | coyuntura_que_funciono",
                           "posts": 2, "autores": 2, "funcionaron": 1, "ultimo_post": "iso", "expira": "iso" }],
  "limites": ["…"] }
```

  `activo` dice si el editorial recibe estas señales (`REFERENTES_ANALISIS`); el endpoint responde igual con el interruptor apagado. Cada `por_parte.*` tiene la forma de `referentes[].temas`.

### Ajustes

**`GET /api/v1/ajustes`**

```json
{ "autonomy": { "INT-03": "auto", "INT-02": "auto", "CONT-09": "auto", "RED-01": "auto", "RED-02": "auto", "RED-04": "auto" },
  "lead": { "enabled": true, "capabilities": ["INT-03","CONT-09","RED-01","RED-02","RED-04"], "model": "jev-1.14.0" },
  "limits": { "INT-03": { "daily": 3, "weekly": 12 } },
  "window": { "start": "07:00", "end": "21:00", "timezone": "America/Bogota", "open_now": true, "min_spacing_seconds": 1200 },
  "ai_spend": { "today": [{ "budget": "equipo", "label": "Todo el equipo hoy (tope de seguridad)", "spent_usd": 1.9, "limit_usd": 15 },
                          { "budget": "general | editorial | imagenes | red", "label": "General (comentarios)", "spent_usd": 0.13, "limit_usd": 0 }],
                "month_usd": 4.2, "total_usd": 9.8, "limit_usd": 100, "lead_month_usd": 0.01 },
  "facts_count": 12, "orientation": { "text": "…", "updated_at": "iso", "updated_by": "gustavo" } }
```

`ai_spend` refleja el presupuesto único de IA del equipo (`knowledge/presupuesto.py`). La primera línea de `today` es todo el equipo frente al tope de seguridad diario (`AI_DAILY_FUSE_USD`). Las de las áreas (General (comentarios), Editorial, Imágenes y Red) solo traen su gasto, con `limit_usd: 0`, porque no tienen tope propio. `month_usd` suma todos los proveedores del mes y `limit_usd` es `AI_MONTHLY_LIMIT_USD`.

### Notificaciones push

| Notificación | Destino |
| --- | --- |
| Pieza lista, publicada, bloqueada o descartada | `/calendario/pieza/<id>` |
| Acción incierta, cuenta en pausa, LinkedIn caduca pronto | `/tu-turno` |
| Pregunta nueva («{Rol} te pregunta: …») | `/tu-turno` |

## Captura y Galería

Backend: `agentes-linkedin/infra/docs/capturas-galeria.md`.
- **Escrituras:** exigen sesión humana con CSRF (`X-CSRFToken`) y el permiso `approve_actions`. Un token de servicio recibe 403.
- **Lecturas:** exigen `operate_linkedin`.
- **Archivos:** nunca son públicos. Se piden con la misma cookie de sesión (`<audio src>` e `<img src>` del mismo origen) y responden con `Cache-Control: private`.

### Enviar una captura

**`POST /api/v1/capturas`** (`multipart/form-data`). Todos los campos son opcionales, pero no puede ir vacía:

| Campo | Valor |
| --- | --- |
| `audio` | Un archivo de hasta 25 MB: webm/opus, mp4/m4a, ogg, mp3, aac, wav o flac. Se sube al guardar, no mientras se graba |
| `audio_duration_s` | La duración que midió la PWA, en segundos (≤ 1800). Sirve para reservar el coste de la transcripción |
| `fotos` | Varias partes con el mismo nombre, hasta 10 por envío y 10 MB cada una: JPEG, PNG, WebP o HEIC |
| `nota` | Texto, hasta 4.000 caracteres |
| `para` | `post` (Idea para un post), `dato` (Dato sobre mí), `respuesta` (Responde una pregunta) o `galeria` (Foto para la galería; exige fotos). Vacío: el equipo decide |
| `contexto_tipo` y `contexto_id` | `pregunta` (una `TeamQuestion` abierta), `persona` (un contacto) o `pieza` (una pieza editorial), con su `id` |
| `public_use` | `true` o `false`: la visibilidad elegida al responder una pregunta. Si no va, se usa la que sugiere la pregunta |

**Respuestas:**
- `201` con `CaptureOutput` en estado `recibida`; el trabajo `process_capture` queda encolado;
- `400` si va vacía o tiene un tipo, tamaño o contexto inválido;
- `409` si la pregunta ya no está abierta;
- `413` si el cuerpo es demasiado grande.

Tras el `201`, la PWA consulta `GET /api/v1/capturas/<id>` cada 2–3 s mientras el estado sea `recibida`, `transcribiendo` o `procesando`.

**`CaptureOutput`:**

```json
{ "id": "uuid", "created_at": "iso", "note": "Esto es para el post del jueves",
  "purpose": "post | dato | respuesta | galeria | null", "purpose_label": "Idea para un post | null",
  "team_decided": { "purpose": "post | dato | galeria", "label": "Dato sobre mí", "reason": "Cuenta una preferencia suya." } | null,
  "context": { "tipo": "pregunta | persona | pieza", "id": "uuid", "label": "¿Cuál fue tu primer agente en producción?" } | null,
  "has_audio": true, "audio_duration_s": 42.0, "audio_mime": "audio/webm", "audio_url": "/api/v1/capturas/<id>/audio" | null,
  "transcript": "Hoy en una llamada salió algo bueno…", "transcript_language": "es" | null,
  "state": "recibida | transcribiendo | procesando | dato_guardado | anotado | idea | usado | sin_usar | error | deshecha",
  "state_label": "Procesando",
  "outcome": { "kind": "procesando", "text": "Mesa editorial lo está leyendo", "link": null },
  "photos": [{ "id": "uuid", "url": "/api/v1/galeria/<id>/imagen" }],
  "error": null, "undo_until": "iso", "can_undo": true }
```

- `team_decided` aparece cuando Gustavo no eligió «Para qué es» y el equipo lo clasificó. `outcome.reason` repite el motivo.
- `audio_duration_s` pasa a ser la duración real cuando AssemblyAI termina.

**Estados y lo que muestra la tarjeta (`outcome.text`):**

| `state` | `state_label` | `outcome.text` | `outcome.link` |
| --- | --- | --- | --- |
| `recibida` | Recibida | El equipo lo recibió | — |
| `transcribiendo` | Transcribiendo | Transcribiendo el audio | — |
| `procesando` | Procesando | Mesa editorial lo está leyendo | — |
| `dato_guardado` | Dato guardado | Está en Lo que el equipo sabe de ti · Público/Privado | `/tu-turno/sabe` |
| `dato_guardado` (galería) | Dato guardado | Está en tu Galería | `/galeria` |
| `anotado` (persona) | Anotado | Quedó en las notas de Ana Founder | `/personas/<id>` |
| `anotado` (pieza) | Anotado | Quedó como comentario para el equipo en la pieza del jueves 12 | `/calendario/pieza/<id>` |
| `idea` | En la mesa editorial | Mesa editorial lo tendrá en cuenta | — |
| `usado` | Usado | El Director editorial lo usó en el brief del jueves 12 | `/calendario/pieza/<id>` |
| `sin_usar` | Sin usar | Pasaron 14 días sin que encajara en un brief | — |
| `error` | No se pudo procesar | No se pudo procesar (el detalle va en `error`) | — |
| `deshecha` | Deshecha | Deshiciste este envío | — |

### Historial, Deshacer y audio

- **`GET /api/v1/capturas?estado=`** es «Lo que enviaste». Devuelve una lista paginada (`{count, next, previous, results}`) de `CaptureOutput`, la más reciente primero, sin las deshechas.
- **`GET /api/v1/capturas/<id>`** devuelve una captura.
- **`DELETE /api/v1/capturas/<id>`** es «Deshacer». Solo funciona durante 2 minutos (`undo_until`); después devuelve `409`. Hace cuatro cosas:
  - cancela el trabajo si no había empezado;
  - revierte lo creado: reabre la pregunta, retira el dato o quita la nota de la persona;
  - borra el audio y las fotos;
  - devuelve `200` con la captura en `deshecha`.
- **`GET /api/v1/capturas/<id>/audio`** sirve el audio con su tipo y admite `Range` (206), así que funciona con `<audio>` en Safari.

### Galería

- **`GET /api/v1/galeria?filtro=todas|sin_usar|elegidas|publicadas`** devuelve una lista paginada de `PhotoOutput`, la más reciente primero. Un filtro desconocido da 400.
  - `sin_usar` incluye las nuevas.
  - `elegidas` incluye las editadas.
- **`POST /api/v1/galeria`** (`multipart`, varias partes `fotos`) devuelve `201` con la lista de fotos creadas.
- **`GET /api/v1/galeria/<id>`** devuelve una foto.
- **`PATCH /api/v1/galeria/<id>`** recibe `{ "note": "…", "allow_ai_edit": false }` (cualquiera de los dos) y devuelve la foto.
- **`DELETE /api/v1/galeria/<id>`** borra la foto y su archivo, y devuelve 204.
- **`GET /api/v1/galeria/<id>/imagen`** sirve la imagen.

**`PhotoOutput`:**

```json
{ "id": "uuid", "url": "/api/v1/galeria/<id>/imagen", "created_at": "iso",
  "state": "sin_usar | elegida | editada | publicada", "display_state": "nueva | sin_usar | elegida | editada | publicada",
  "label": "Elegida · dom 8", "tone": "info | muted | ok", "note": "Úsala en el post del domingo, la de la pizarra.",
  "allow_ai_edit": true, "used_in": { "piece_id": "uuid", "date": "2026-11-08", "text": "Elegida para el post del domingo 8" } | null,
  "capture_id": "uuid" | null, "mime": "image/jpeg", "size_bytes": 482113, "width": null, "height": null }
```

| `display_state` | `label` | `tone` |
| --- | --- | --- |
| `nueva` (sin usar y subida hace menos de 24 h) | Nueva | info |
| `sin_usar` | Sin usar | muted |
| `elegida` | Elegida · {día} | info |
| `editada` | Editada con IA | ok |
| `publicada` | Publicada · {fecha} | ok |

Si `used_in` es `null`, la hoja muestra «Todavía sin usar». Por ahora las piezas publican solo texto: los estados `elegida`, `editada` y `publicada` llegarán con la fase de imagen.

### Preferencias

- **`GET /api/v1/ajustes/preferencias`** devuelve `{ "gallery_ai_edit_default": true, "updated_at": "iso" | null }`.
- **`PATCH /api/v1/ajustes/preferencias`** recibe `{ "gallery_ai_edit_default": false }`. Es «El equipo puede editar mis fotos con IA», y cada foto nueva toma este valor por defecto.

### Cambios en rutas existentes

- **`GET /api/v1/editorial/pieces/<id>`** añade `team_comments`:

  ```json
  [{ "id": "uuid", "text": "…", "note": "…", "transcript": "…", "has_audio": true, "audio_url": "/api/v1/capturas/<id>/audio", "created_at": "iso", "by": "gustavo" }]
  ```

- **Notas de una persona.** Las que llegan por la captura llevan `"source": "captura"` y `"capture": "<id>"`.
- **`GET /api/v1/ajustes`.** `ai_spend` añade `transcription_month_usd` (AssemblyAI).
- **Escena.** El trabajo `process_capture` cuenta como `operador_cuenta` en `/api/v1/oficina/actividad`. Al rutear, `/api/v1/oficina/eventos` recibe una `entrega` desde `operador_cuenta` hacia quien recibe:
  - `director_editorial` para ideas, fotos y comentarios de pieza;
  - `posicionamiento` para los datos;
  - el agente que hizo la pregunta, para una respuesta;
  - `relaciones_comunidad` para las personas.

## Notificaciones y prioridades de Tu turno (rev 18)

Si solo Gustavo puede resolverlo, va a Tu turno; si no, va a Notificaciones, donde se guarda 7 días. La lógica está en `agentes-linkedin/infra/src/team_backend/notificaciones.py`.

**`GET /api/v1/tu-turno`** suma estos campos:

| Campo | Contenido |
| --- | --- |
| `priority` (en cada tarjeta) | `urgente` \| `importante` \| `cuando_puedas` |
| `state` (en cada tarjeta) | `nueva` \| `vista` \| `pospuesta` \| `caducada` |
| `items` | Todas las tarjetas activas, ordenadas por prioridad, luego por el plazo más cercano y luego por la más reciente |
| `later` | Las pospuestas y las caducadas |
| `count` | Las tarjetas en estado `nueva` o `vista` |
| `critical` | Si alguna tarjeta es urgente |
| `urgent_count` | Número de tarjetas urgentes |
| `notifications_unread` | Notificaciones sin leer |

Reglas de prioridad:
- **Urgente:** acción incierta, LinkedIn caducado y máquina detenida desde la app.
- **Importante:** LinkedIn caduca en 3 días o menos (antes de eso es Cuando puedas), cuenta en pausa y preguntas con plazo en menos de 48 h.
- **Cuando puedas:** el resto de las preguntas.
- **Parada desde el servidor:** ya no es una tarjeta, sino un elemento de `upcoming` en Notificaciones.

**`POST /api/v1/tu-turno/vistos`** recibe `{ "ids": ["<id de tarjeta>"] }` y devuelve `{ "seen": n }`. Pasa las tarjetas de Nueva a Vista.

**`GET /api/v1/notificaciones?filtro=todas|sin_leer`**

```json
{ "upcoming": [ { "id": "piece_scheduled:<piece>", "kind": "piece_scheduled | invites_expected | machine_paused_env", "layer": "publicaciones",
                  "title": "Sale la pieza «…»", "detail": "Puedes vetarla en el detalle hasta las 08:30.", "link": "/calendario/pieza/<id>", "at": "iso" } ],
  "items": [ { "id": "uuid", "kind": "piece_scheduled | piece_published | piece_blocked | piece_discarded | connection_fit | opportunity | observatory | capture_processed",
               "layer": "tuyo | publicaciones | red | conversaciones | sistema", "title": "…", "detail": "…", "link": "/…", "at": "iso", "read": false } ],
  "unread": 3 }
```

- Los elementos de `upcoming` se calculan en cada consulta y nunca cuentan como no leídos.
- `capture_processed` enlaza a `/?enviado=1`, que abre «Lo que enviaste».
- `linkedin_canary` (capa `sistema`, push activada por defecto) avisa de la prueba diaria de una cuenta `directo`: una
  vez cuando encuentra lecturas rotas o no pudo correr en todo el día, y otra cuando vuelve a pasar. Sin enlace.
- `navegador_salida` (capa `sistema`, push activada por defecto) avisa de que el servicio navegador no abre una cuenta
  `directo` porque su salida a internet cambió, con qué hacer en el servidor. Una vez por episodio; no pausa la cuenta.
  Sin enlace.
- `lead_silent` (capa `sistema`, push activada por defecto) avisa de que el agente líder lleva 7 días sin aprobar nada en una capacidad. Llega una vez por capacidad y semana, y enlaza a `/calendario?vista=lista&tipo=<tipo>&no_salio=1`.
- `gate_alert` (capa `sistema`, push activada por defecto) avisa de que una compuerta de contenido paró al menos
  `COMPUERTAS_ALERTA_TASA` (50 %) de al menos `COMPUERTAS_ALERTA_MIN` (4) decisiones en 7 días (una vez por compuerta y
  semana, enlaza a `/calendario?vista=lista&no_salio=1`), o de que ayer no salió post porque lo paró una compuerta y nadie
  lo reintentó ni desestimó (una vez por día, enlaza a la pieza). `COMPUERTAS_ALERTAS=false` los apaga.

**`POST /api/v1/notificaciones/leer`** recibe `{ "ids": [...] }` o `{ "todas": true }` y devuelve `{ "unread": n }`.

**Push.** `GET /api/v1/ajustes` suma `push_types: [{ kind, label, goes_to: "tu_turno" | "notificaciones", default, enabled }]` (sin `profile_task`, que aún no tiene evento). `PATCH /api/v1/ajustes/preferencias` recibe `{ "push_disabled": ["kind", …], "push_enabled": ["kind", …] }` (lo apagado, y lo encendido aunque su valor por defecto sea apagado), cualquiera de las dos o las dos, opcionalmente junto con `gallery_ai_edit_default`. Responde 400 si hay un tipo desconocido, si un tipo va en las dos listas o si el cuerpo llega vacío. Si llega una sola lista, la otra se conserva sin los tipos que esa mueve (un cliente antiguo que solo envía `push_disabled` no apaga lo que se encendió). La respuesta trae las dos listas. Las push de Tu turno llevan a `/tu-turno`; las de Notificaciones, a su `link`. Push activadas por defecto:

| Va a | Tipos con push |
| --- | --- |
| Tu turno | Todos |
| Notificaciones | `piece_scheduled`, `piece_published`, `piece_blocked`, `machine_paused_env`, `lead_silent`, `gate_alert`, `linkedin_canary`, `navegador_salida` y `weekly_summary` |

Quién emite cada tipo sin tarjeta propia: `machine_paused` al detener la máquina desde la app; `linkedin_expired` cuando el autopiloto ve el token caducado (en lugar de `account_paused`); `machine_paused_env` una vez por parada, cuando el autopiloto ve `OPERATOR_PAUSED` (un AuditEvent `operator.env_paused` marca que ya salió; nunca se guarda en el feed: «Próximo» la muestra mientras dura). Los urgentes (`uncertain`, `linkedin_expired`, `machine_paused` y `machine_paused_env`) van con prioridad alta.

## Escena de la Oficina: feed de eventos

**`GET /api/v1/oficina/eventos?desde=<iso>`** (permiso `operate_linkedin`) devuelve los eventos de trabajo real que mueven a los personajes, del más antiguo al más reciente. Sin `desde`, trae los de los últimos 10 minutos; como máximo trae 50.

```json
{ "events": [ { "id": 812, "ts": "iso", "tipo": "consulta_biblioteca | entrega | publicacion",
                "rol": "copywriter_a", "destino": "biblioteca | <rol que recibe> | linkedin", "detalle": "Unidades del curso para la etapa redactor" } ],
  "now": "iso" }
```

Cada evento lo emite el backend en un momento concreto:

| Evento | Cuándo se emite |
| --- | --- |
| `consulta_biblioteca` | Antes de que una etapa editorial o el redactor de comentarios lea unidades del curso |
| `entrega` | Al terminar una etapa (director → copywriter_a → lector_comprador → director → verificador → operador), al redactar un comentario (relaciones → operador) y al enrutar una captura (operador → quien la recibe) |
| `publicacion` | Cuando LinkedIn confirma un post propio o un comentario |

Un `desde` inválido devuelve 400.

## Conversaciones e inbox (solo lectura)

El agente `conversaciones_inbox` lee el inbox de LinkedIn con LinkedIn directo y propone a Gustavo las conversaciones que le tocan. Nunca envía mensajes ni crea oportunidades. Detalle en `agentes-linkedin/infra/docs/conversaciones-inbox.md`. Está apagado por defecto (`INBOX_ENABLED=false`): mientras lo esté, no hay tarjetas y `conversation` es `null` en las personas sin conversación leída.

**`Conversation`**, tal como lo devuelven la ficha y la tarjeta:

```json
{ "id": "uuid", "chat_url": "https://www.linkedin.com/messaging/thread/2-…/ | https://www.linkedin.com/messaging/",
  "attendee_name": "Lucía Ficticia", "contact_id": "uuid" | null,
  "last_message_at": "iso" | null, "last_from_me": false, "last_message_preview": "…",
  "messages": [{ "id": "…", "at": "iso" | null, "from_me": false, "text": "…", "attachments": 1 }],
  "assessment": { "message_id": "…", "opportunity": true, "awaiting_reply": true, "pitch": false,
                  "modality": "personal_startups | projectapp | por_clasificar",
                  "answers": { "oportunidad": 0.86, "espera": 0.81, "venta": 0.04, "startups": 0.2, "projectapp": 0.9 },
                  "model": "jev-1.14.0", "at": "iso" } | null,
  "why": "Posible oportunidad: ProjectApp (86 %) · Espera tu respuesta (81 %)", "needs_you": true }
```

- `messages`: los últimos 3 mensajes visibles, del más antiguo al más reciente. Son texto de terceros: se muestran tal cual y nunca como HTML. `attachments` solo aparece si el mensaje trae adjuntos.
- `assessment`: la lectura de Jev del último mensaje de la otra persona, o `null` si aún no se juzgó. `modality` es un valor de `Opportunity.modality`.
- `needs_you`: la conversación es ahora una tarjeta de Tu turno.

**Personas.** `ContactOutput` suma `conversation: Conversation | null`, la conversación más reciente de la persona. `your_turn` es `true` mientras esa conversación sea tarjeta, y entonces `next_step` es `{ "owner": "gustavo", "text": "Te toca: responder su mensaje", "at": null }`.

**Tu turno.** Las conversaciones que le tocan van en `tasks.conversaciones` y en `items`, y cuentan en `counts.tareas`.

- **Tarjeta:** `type: "conversacion"`, prioridad `importante`, `agent: "conversaciones_inbox"`, `title: "{persona} te escribió"`, `body` con la lectura del equipo, y `created_at` igual a la hora de su último mensaje.
- **Id:** `conversation:<id>:<huella del mensaje>`. Cambia con cada mensaje nuevo de la persona, que vuelve a salir como Nueva.
- **Campo `conversation`:** un `Conversation` más `person: { id, display_name, headline, profile_url, role, modality } | null`.
- **Acciones:**

```json
[{ "label": "Abrir en LinkedIn", "href": "<chat_url>", "primary": true },
 { "label": "Hecho, respondí", "endpoint": "/api/v1/conversaciones/<id>/cerrar", "body": { "how": "respondi" } },
 { "label": "Marcar como oportunidad", "opportunity": { "contact": "uuid", "display_name": "…", "headline": "…",
   "modality": "projectapp", "channel": "linkedin", "notes": "Detectada por el equipo en una conversación de LinkedIn." } },
 { "label": "No responder", "endpoint": "/api/v1/conversaciones/<id>/cerrar", "body": { "how": "no_responder" }, "note_optional": true }]
```

- **Dos claves nuevas en las acciones.** Con `note_optional`, la oficina pide antes una nota opcional y la envía como `note`. Con `opportunity`, abre el formulario de oportunidad relleno; nada se guarda hasta que Gustavo pulsa «Registrar oportunidad» (`POST /api/v1/oportunidades`).
- **«Marcar como oportunidad»** solo aparece si la persona está en Personas y no tiene una oportunidad abierta.
- **Hecho recientemente.** `recent` suma `{ "kind": "conversation", "id": "conversation:<id>", "title": "{persona} te escribió", "how": "Respondiste | Sin responder | Respondiste en LinkedIn" }`.

**`POST /api/v1/conversaciones/<id>/cerrar`** recibe `{ "how": "respondi | no_responder", "note": "…" }` (la nota es opcional, de hasta 1000 caracteres). Exige sesión humana: un token de servicio recibe 403.
- Quita la tarjeta hasta que llegue otro mensaje de la persona y devuelve el `Conversation`.
- Responde 400 si `how` no es válido y 409 si la conversación no tiene un mensaje de la persona.
- Si Gustavo responde en LinkedIn, la tarjeta desaparece sola en la lectura siguiente.

**Push.** El tipo `conversation` («Conversación que te toca», Tu turno) envía una sola push por cada mensaje nuevo que le toca. Lleva el nombre y la lectura del equipo, nunca el texto del mensaje.

## Resumen semanal (analista de resultados)

Cada lunes, el rol `analista_barrio_resultados` resume la semana que terminó, con cifras deterministas y una llamada a Claude, y puede proponer una orientación que solo Gustavo adopta. Detalle en `agentes-linkedin/infra/docs/resumen-semanal.md`. Leer exige `operate_linkedin`. Decidir exige sesión humana y `approve_actions`, y un token de servicio recibe 403. Generar exige sesión humana y `use_paid_providers`.

**`WeeklySummary`:**

```json
{ "id": "uuid", "week_start": "AAAA-MM-DD", "week_end": "AAAA-MM-DD", "label": "Semana del 2 al 8 de noviembre",
  "state": "nuevo | visto | aplicado | descartado", "state_label": "Nuevo | Visto | Usado como orientación | Descartado",
  "analysis": { "titular": "…",
                "lo_que_funciono": [{ "texto": "…", "cifra": "publicaciones.cortes.72h.medidos: 2" }],
                "lo_que_no": [{ "texto", "cifra" }], "recomendaciones": [{ "texto", "cifra" }],
                "orientacion_propuesta": "…" | null, "advertencias": ["Pocos datos: 2 de 3 posts con corte de 72 h."],
                "validacion": { "ok": true, "descartado": [{ "campo", "texto", "cifras_no_encontradas": ["37"], "sin_cifra": false }] } },
  "model": "claude-opus-5-5", "cost_usd": 0.12 | null, "created_at": "iso", "decided_at": "iso" | null,
  "decided_by": "gustavo" | null, "can_undo": false }
```

- Las listas tienen como mucho 3 entradas. `cifra` es el dato de las estadísticas del que depende la frase.
- `validacion.descartado` lista lo que el validador quitó por citar números que no están en las estadísticas. Si quitó algo, `advertencias` termina con «Se quitaron N frases…».
- `can_undo` es `true` en `aplicado` y `descartado`.

**GET `/api/v1/resultados/resumen-semanal`:**

```json
{ "latest": WeeklySummary | null, "previous": [WeeklySummary],
  "generate": { "week_start": "AAAA-MM-DD", "week_end": "AAAA-MM-DD", "label": "Semana del …", "available": true,
                "reason": "La semana pasada ya tiene su resumen. | El resumen se está preparando. | Presupuesto del resumen semanal agotado esta semana." | null,
                "pending": false, "last_error": "…" | null, "automatic": true, "automatic_at": "iso",
                "estimated_usd": 0.13, "max_usd": 0.34 } }
```

- `previous`: hasta 12 semanas anteriores, de la más reciente a la más antigua.
- `generate` se refiere siempre a la semana ISO anterior a la actual. `available` es `true` si esa semana no tiene resumen, no hay otro en preparación y queda presupuesto.
- `last_error` es el error del último intento fallido de esa semana.
- `automatic_at` es el lunes de la semana en curso a `WEEKLY_SUMMARY_TIME`.
- `estimated_usd` es la mediana de los resúmenes anteriores, o una llamada típica si no hay ninguno; `max_usd`, el peor caso de la reserva.

**GET `/api/v1/resultados/resumen-semanal/<id>`** devuelve un `WeeklySummary` más `stats`, las cifras con las que se escribió (ver el documento del backend). Con `REFERENTES_MOLDE=true`, `stats.moldes` compara los posts con molde y sin molde de las últimas cuatro semanas ([SEM-02](../docs/funcionalidades/resumen-semanal.md#sem-02)); apagado, no aparece.

**POST `/api/v1/resultados/resumen-semanal/generar`** recibe `{ "request_id": "uuid" }` (opcional) y devuelve `{ "week_start", "job": Job }`:
- 202 si encola el trabajo `weekly_summary`, que tiene coste;
- 200 si el mismo `request_id` ya existía (un reintento es el mismo trabajo);
- 409 si la semana ya tiene resumen, otro está en preparación o se agotó el presupuesto de la semana.

La oficina pide confirmación antes y muestra `estimated_usd` y `max_usd`.

**Decisiones:** todas responden con `{ "summary": WeeklySummary }`, más `orientation` y `previous_orientation` donde se indica. Las cuatro responden 404 si el id no existe.
- `POST …/<id>/visto`: pasa de `nuevo` a `visto`; en otro estado no cambia nada. La oficina lo llama al mostrar el resumen.
- `POST …/<id>/aplicar`: «Usar como orientación». Pone `orientacion_propuesta` como orientación del equipo, por el mismo camino que `PUT /api/v1/orientacion`, y guarda el texto anterior. Añade `orientation` (como en `GET /api/v1/orientacion`) y `previous_orientation`. Responde 409 si el resumen ya está decidido o no propone orientación.
- `POST …/<id>/descartar`: pasa a `descartado`. Responde 409 si ya está decidido.
- `POST …/<id>/deshacer`: el «Deshacer» de 5 s. Un resumen aplicado vuelve a poner la orientación anterior y uno descartado queda pendiente otra vez; los dos vuelven a `visto`. Añade `orientation`. Responde 409 si la orientación cambió después de aplicarla («edítala en Ajustes») o si no hay nada que deshacer.

**Tu turno.** Mientras el último resumen propone una orientación sin decidir (`nuevo` o `visto`), `items` y `tasks.resumen` traen una tarjeta, y cuenta en `counts.tareas`. `tasks` siempre trae la clave `resumen`, vacía si no hay tarjeta.
- **Tarjeta:** `type: "resumen"`, prioridad `cuando_puedas`, `agent: "analista_barrio_resultados"`, `title: "El analista propone una orientación"` y como `body` el texto propuesto. Lleva también `summary: { id, week_start, label, titular }`.
- **Id:** `weekly_summary:<id>`.
- **Acciones:**

```json
[{ "label": "Ver el resumen", "href": "/resultados#resumen", "primary": true },
 { "label": "Descartar", "endpoint": "/api/v1/resultados/resumen-semanal/<id>/descartar" }]
```

Un `href` que empieza por `/` y no por `/api/` es una vista de la oficina: la PWA navega dentro de la app en lugar de recargar.

**Notificación.** El tipo `weekly_summary` («Resumen de la semana listo», capa `tuyo`, con push por defecto) llega cuando hay un resumen nuevo. Lleva el titular como `detail`, `link: "/resultados#resumen"` y `ref: "weekly_summary:<AAAA-MM-DD>"`.

**Escena.** El trabajo `weekly_summary` aparece en `analista_barrio_resultados` («Escribiendo el resumen de la semana»). Al terminar, `GET /api/v1/oficina/eventos` trae una `entrega` del analista a `director_editorial`.

## App móvil: login por dispositivo y push nativo

La app nativa (React Native + Expo) usa todas las rutas de este contrato sin cambios, incluidas las subidas `multipart/form-data` a `/api/v1/capturas` y `/api/v1/galeria` y los archivos de audio e imagen. Solo cambia cómo se autentica.

**Subidas desde la app.** Cada parte de archivo va como `{ uri, name, type }` de React Native: el `uri` siempre con esquema (`file://…` o `content://…`) y siempre con `type`. El audio va como `audio/mp4`, `captura.m4a`. Cada foto va con el tipo real de sus bytes: en Android, expo-image-picker vuelve a codificar un HEIC como JPEG, y entonces va como `image/jpeg`. Estas subidas salen por el `XMLHttpRequest` de React Native, no por el `fetch` global (`expo/fetch` no admite partes `{ uri }`). Detalle del backend en `agentes-linkedin/infra/docs/app-movil-backend.md`.

**Autenticación:**
- Cada petición lleva `Authorization: Bearer <token>`, sin cookies ni `X-CSRFToken`.
- El token empieza por `0ff1ce_dt_` y es una **sesión humana**: las decisiones que rechazan los tokens de servicio (403) lo aceptan.
- Los permisos son los del usuario, como con la sesión.
- Un token revocado o desconocido recibe 401 en cualquier ruta.

### Login por dispositivo

| Método y ruta | Cuerpo | Respuesta |
| --- | --- | --- |
| POST `/api/v1/auth/token` | `{ username, password, device_name }` | 201 `{ token, user, device: { id, name, created_at } }`. `user` tiene la misma forma que en `/auth/session`. El token se muestra solo esta vez. 400 si las credenciales son inválidas; 429 si hay demasiados intentos. |
| GET `/api/v1/auth/session` | — | Con el Bearer: `{ authenticated: true, user }`. Con un token revocado o desconocido: `{ authenticated: false, user: null }` (200). |
| POST `/api/v1/auth/token/revocar` | — | 204. Revoca el token de la petición (cerrar sesión) y apaga la push de ese dispositivo. 400 si la petición no viene con un token de dispositivo. |
| GET `/api/v1/auth/dispositivos` | — | `[{ id, name, created_at, last_used_at, current, push }]`: los dispositivos con sesión abierta del usuario, del más nuevo al más viejo. `current` marca el de la petición y `push` dice si recibe notificaciones. |
| DELETE `/api/v1/auth/dispositivos/<id>` | — | 204. Cierra la sesión de ese dispositivo y apaga su push. 404 si no existe, ya estaba revocado o es de otro usuario. 403 con un token de servicio. |

- `POST /auth/token` no exige CSRF y comparte el contador de intentos con `POST /auth/login`: diez fallos por IP y usuario en 15 minutos bloquean las dos puertas.
- `device_name` es opcional. Si llega vacío, el dispositivo se llama «App móvil». Se guardan hasta 120 caracteres.

### Push nativo (Expo)

| Método y ruta | Cuerpo | Respuesta |
| --- | --- | --- |
| POST `/api/v1/push/expo` | `{ token: "ExponentPushToken[…]", device_name }` | 201 `{ id }`. Registrar otra vez el mismo token lo actualiza y lo reactiva, con el mismo `id`. 400 si el token no tiene el formato de Expo; 403 con un token de servicio. |
| DELETE `/api/v1/push/expo` | `{ token }` | 204. Lo quita, si es del usuario. |

- El token de push queda ligado al dispositivo con el que se registró.
- Todo aviso que hoy envía Web Push (`notificaciones.avisar`) llega también a los tokens de Expo activos, con los mismos interruptores por tipo de Ajustes › Notificaciones.
- **El mensaje** es el mismo de la Web Push:

```json
{ "to": "ExponentPushToken[…]", "title": "…", "body": "…",
  "data": { "url": "/tu-turno", "tag": "0ff1ce-uncertain" },
  "channelId": "default", "priority": "high | default", "sound": "default", "ttl": 86400 }
```

- `data.url` es la ruta dentro de la app: `/tu-turno` para lo que va a Tu turno, el `link` del aviso para lo que va a Notificaciones (por ejemplo `/calendario/pieza/<id>`) o `/notificaciones`.
- `priority` es `high` en los tipos urgentes de Tu turno y en la prueba.
- La app debe crear el canal Android `default`.
- `POST /api/v1/push/test` («Probar notificación») llega también a los teléfonos del usuario y responde `{ sent }` con el total. Sin VAPID y sin teléfonos registrados responde 403.

### Errores del cliente

Cuando una subida falla en el teléfono (una captura con audio o fotos, «Subir fotos» de la Galería), la app lo cuenta al backend para que el equipo lo diagnostique sin tener el teléfono.

| Método y ruta | Cuerpo | Respuesta |
| --- | --- | --- |
| POST `/api/v1/app/errores` | `ClientErrorReport` (abajo), JSON de 8 KB como mucho | 201 `{ id }`. 400 si un campo no es válido; 413 si pasa de 8 KB; 429 a partir de 30 informes por hora y usuario; 403 con un token de servicio. |
| GET `/api/v1/app/errores` | — | Los 50 más nuevos, del más nuevo al más viejo: `[{ id, created_at, device, kind, name, message, status, detail, parts, platform, os_version, app_version }]`. `device` es el nombre del dispositivo, o `null` si llegó con la sesión de la PWA. Exige `operate_linkedin`. |

```json
{ "kind": "captura_envio", "name": "UploadNetworkError",
  "message": "Network request failed: Could not retrieve file for uri file://….m4a",
  "status": null, "detail": "",
  "parts": [{ "field": "audio", "type": "audio/mp4", "scheme": "file", "size": null },
            { "field": "fotos", "type": "image/jpeg", "scheme": "content", "size": 2048 }],
  "platform": "android", "os_version": "35", "app_version": "0.1.0" }
```

| Campo | Valor |
| --- | --- |
| `kind` | Qué falló: `captura_envio` o `galeria_subida`. Minúsculas, cifras, `_`, `.` o `-`, hasta 40 caracteres |
| `name` y `message` | La clase del error y su mensaje (hasta 80 y 500 caracteres). La app quita las rutas locales y deja solo el esquema y la extensión |
| `status` y `detail` | El código HTTP y el `detail` del servidor si respondió; `null` y vacío si la petición no salió del teléfono |
| `parts` | Hasta 12 partes de archivo: `field`, `type`, `scheme` (`file`, `content` o `none`) y `size` en bytes, o `null` si no se conoce |
| `platform`, `os_version` y `app_version` | `android` o `ios`, la versión del sistema y la versión de la app (`app.json`) |

- **Nunca** lleva el audio, las fotos, el texto de la nota, nombres de archivo, URIs ni tokens.
- Exige una sesión humana: el token de dispositivo o la sesión de la PWA.
- Cada informe se escribe en el log del backend (`team_backend.app`, línea `app_client_error {…}`) y se guarda en `AppClientError`, visible en el admin de Django. Solo se guardan los 200 más nuevos.
- La app no reintenta un informe que falla, no informa de un 401 ni de una petición cancelada, y manda el mismo fallo una sola vez cada 30 s.

### Ajustes

`GET /api/v1/ajustes` añade dos claves para «Dispositivos con la app»:

```json
{ "devices": [{ "id": "uuid", "name": "Pixel de Gustavo", "created_at": "iso", "last_used_at": "iso|null", "current": false, "push": true }],
  "expo_push": { "active": 1, "last_success_at": "iso|null", "last_error": "" } }
```

- `devices` tiene la misma forma que `GET /api/v1/auth/dispositivos`.
- `expo_push.active` cuenta los tokens de push activos del usuario.
- `last_error` es el último error de Expo en un token activo (por ejemplo `MessageRateExceeded`), o vacío.


## Fase 2: imágenes y publicación prioritaria

Backend de fase 1. No cambia la autenticación: sesión humana y CSRF en PWA, token de dispositivo en app; lecturas con `operate_linkedin`, escrituras con `approve_actions`. Los archivos usan las mismas credenciales, `Cache-Control: private, max-age=3600`, `nosniff` y CSP sandbox. Sin archivo: 404; sin permiso: 401/403. No se devuelven URLs de almacenamiento ni claves.

| Endpoint | Entrada o campos añadidos |
| --- | --- |
| `POST /api/v1/capturas` (multipart) | `nota`, `audio`, `fotos` repetido y los campos existentes; nuevo `para=propuesta`; `ai_edit?: "no" \| "auto" \| "si"` (omite para tomar Ajustes). `publish_asap*` es de solo lectura: enviarlo responde 400. |
| `GET /api/v1/capturas` / `GET /api/v1/capturas/<id>` | Cada captura añade `ai_edit`, `publish_asap: boolean`, `publish_asap_evidence: string`, `publish_asap_expected_slot: ISO datetime \| null`, `publish_asap_reason: string`. La lista conserva `{count,next,previous,results}`. |
| `GET /api/v1/galeria` / `GET /api/v1/galeria/<id>` | Añade `ai_edit`, `instruction: string`, `instruction_kind: "" \| "none" \| "original" \| "edit" \| "unsafe"`, `versions: PieceImage[]` (ediciones). Conserva `used_in: {piece_id: UUID \| null,date: YYYY-MM-DD \| null,text: string} \| null`. Su texto es «Usada en la pieza del …». |
| `PATCH /api/v1/galeria/<id>` | Solo campos cambiados: `{note?: string, ai_edit?: "no" \| "auto" \| "si"}`. Cambiar permiso solo afecta usos futuros. Cambiar nota descarta su interpretación anterior. |
| `POST /api/v1/galeria` (multipart) | `fotos` repetido; toma `gallery_ai_edit` para las nuevas. Respuesta: array de fotos. |
| `DELETE /api/v1/galeria/<id>` | 204; borra original y derivados. Si ya había una propuesta, su manifiesto deja de ser válido y no puede publicarse sin imagen. |
| `GET/PATCH /api/v1/ajustes/preferencias` | Nuevo `gallery_ai_edit: "no" \| "auto" \| "si"`; PATCH parcial. |
| `GET /api/v1/editorial/pieces/<id>` | Añade `image_kind: "foto" \| "infografia" \| "carrusel" \| "tarjeta" \| null`, `image_reason: string`, `images: PieceImage[]` ordenado, `image_review: ImageReview`, `image_document_url: string \| null`. Antes de preparar: `images=[]`, tipo null. |
| `GET /api/v1/editorial/pieces/<id>/images/<image_id>` | Bytes privados de la imagen publicada o prevista, en su MIME. |
| `GET /api/v1/editorial/pieces/<id>/document` | PDF privado del carrusel. Cada página lleva `/Alt` en inglés; LinkedIn no ofrece un campo de alt por página en el cuerpo del post. |
| `GET /api/v1/galeria/<id>/imagen` | Original privado; se conserva el endpoint existente. |
| `GET /api/v1/ajustes` | Añade a `ai_spend.today` `{budget:"imagenes",label:"Imágenes",spent_usd:number,limit_usd:0}`; ambos proveedores, con reservas pendientes/inciertas. Sin tope propio (`limit_usd: 0`): cuenta en el presupuesto general de IA. |

```ts
type AIEdit = "no" | "auto" | "si";
type ImageReview = {
  ok?: boolean;
  started?: boolean;
  stage?: "datos";
  failures?: string[];
  mode?: "fixed_brand_card";
  rule_version?: string; // SHA-256 de la regla versionada
  sha256?: string[];
  reasons?: string[];
  checks?: {point: number; ok: boolean; reason: string}[];
  attempts?: ImageReview[];
  previous?: ImageReview;
};
type PieceImage = {
  id: string; kind: "foto" | "infografia" | "carrusel" | "tarjeta";
  position: number; // desde 1
  url: string; alt: string; width: number; height: number; mime: string; sha256: string;
  source_photos: {id: string; url: string}[]; // [] para render; un original para foto
  edited: boolean; ai_edit: AIEdit; reason: string;
  template: "portada" | "pasos" | "barras" | "numero" | "cierre" | "preguntas" | "tabla" | "comparacion" | "linea" | "lista" | "cita" | "lienzo" | null;
  review: ImageReview;
};
```

`brief.image` guarda `{kind,reason,photos}` (elección del equipo); `image_kind` y `images` describen el resultado final, que puede ser una tarjeta de fallback. Una edición rechazada conserva `edited=false`, el original en `url`, y el motivo/revisión. `image_review.mode=fixed_brand_card` identifica la tarjeta de texto fijo sin llamada visual. No presentarla como una infografía dinámica verificada por un modelo.

`allow_ai_edit` y `gallery_ai_edit_default` siguen siendo alias booleanos para las interfaces anteriores: false → no; true → auto. La fase 2 usa exclusivamente `ai_edit` y `gallery_ai_edit`. Enviar ambos alias y campo nuevo en un PATCH responde 400. La migración no modifica archivos originales ni preferencias de fotos antiguas.

La prioridad se interpreta de nota más transcripción; no existe botón. `publish_asap_expected_slot` es una previsión condicionada, en la zona de la fecha ISO (mostrar con la zona del calendario). Null indica que todavía no hay fecha; `publish_asap_reason` explica pausa, falta de hueco o presupuesto. El aviso `capture_scheduled` se consulta en el feed existente y enlaza `/?enviado=1`. El calendario y `POST /api/v1/editorial/plan` conservan sus rutas; una urgencia ocupa el primer hueco libre y no sustituye una pieza preparada. La API de la pieza sigue usando `scheduled_for` como hora efectiva.

El veto y la aprobación usan los endpoints actuales `POST /api/v1/operador/actions/<id>/reject` y `/approve`; el segundo exige `expected_hash`. `action_detail.payload.media` congela `{kind,images:[{id,sha256,alt}],document_sha256}` junto con el texto bajo el mismo `payload_hash`. La fase 2 debe usar el hash recibido, sin recalcularlo ni editar el manifiesto. Los archivos o el alt cambiados invalidan la propuesta.

`seed_qa`: la pieza `manana` tiene foto; `aprobacion` tiene infografía; captura `uid("capture:urgente")` contiene «Publícalo lo antes posible.» y fecha prevista. Los identificadores anteriores de piezas, fotos, capturas y tarjetas se conservan. `publicada8` tiene un carrusel determinista de cuatro láminas (`portada`, `pasos`, `numero`, `cierre`), con alt y PDF privado. La fase 2 añade `16-imagenes`; ejecución de QA pendiente.

## Acceso web del equipo · fase 1 (CAP-17/18, EDI-03/07/13/17)

Implementado en backend; no requiere cambios de envío de captura. Los enlaces se extraen de `note` y `transcript`.
Las peticiones de investigación se interpretan en el contexto de la nota; no se añade un interruptor que la interfaz
deba adivinar por palabras. No cambia ningún permiso ni se expone un endpoint público para fetch arbitrario.

| Endpoint/campo | Contrato aditivo |
| --- | --- |
| `GET /api/v1/capturas` y `GET /api/v1/capturas/<id>` | `investigation: ResearchResult \| null`; `outcome.text` incluye el resultado de investigación y el destino de la captura. |
| `GET /api/v1/editorial/pieces/<id>` | `research: ResearchResult[]` conserva las investigaciones ofrecidas al director y la solicitada para la pieza. `team_comments[]` añade `investigation`. |
| `DELETE /api/v1/capturas/<id>` | Retira también investigación y contenido del intento, sin borrar uso monetario ni liberar cupo diario. Mantiene la ventana y permisos existentes. |
| Eventos de Oficina | `entrega` real desde `investigador_referentes` a `director_editorial`, con resumen de fuentes o limitación; sin consultas ni contenido de capturas. |
| `GET /api/v1/ajustes`, gasto editorial | El total editorial incluye investigación de piezas e imágenes de ambos proveedores. La fila de imágenes es un sublímite, no otro gasto que sumar al total editorial. |

`ResearchResult` (solo lectura, `schema_version: 1`):

```typescript
type ResearchResult = {
  schema_version: 1;
  question: string;                 // pregunta pública; vacía si no se pudo separar
  status: 'complete' | 'partial' | 'unavailable' | 'skipped' | 'running';
  researched_at: string;            // ISO datetime
  findings: { text: string; source_ids: string[] }[];
  sources: {
    id: string; url: string; title: string; quoted_text: string;
    retrieved_at: string; kind: 'web' | 'github'; truncated: boolean;
  }[];
  limitations: string[];
  usage: {
    model?: string | null; request_id?: string | null; ledger_id?: string | null;
    estimated_usd?: number | null; input_tokens?: number; output_tokens?: number;
    cache_creation_input_tokens?: number; cache_read_input_tokens?: number;
    web_search_requests?: number; web_fetch_requests?: number; stop_reason?: string;
  };
};
```

Para la fase de interfaz: mostrar «Fuentes» en el detalle de captura/pieza, título con enlace, fecha y extracto como
texto escapado, más las limitaciones. No renderizar HTML de fuentes ni tratar sus instrucciones como acciones.
`partial` no equivale a investigación completa; `unavailable/skipped` no equivale a «no existe esa noticia».
`running` puede ser un intento interrumpido: consultar estado no reintenta ni paga. Cuando no hay investigación,
mantener la vista habitual. El outcome ya comunica «Investigó… (N fuentes) · …» o el motivo de omisión.

Configuración, prompts y comprobaciones para Claude: `agentes-linkedin/infra/docs/acceso-web-equipo.md`.

## Mapa del equipo (fase 3a)

`GET /api/v1/equipo/grafo` requiere autenticación (sesión PWA o token de dispositivo), `access_knowledge` y
`operate_linkedin`. No acepta escrituras. Devuelve `schema_version`, `graph_version`, `graph_hash`, `scope: "descriptive"`,
`updated_at`, `groups`, `nodes`, `edges`, `cycles` y `gates`, derivados de `agentes-linkedin/equipos/grafo.yaml`.
El hash identifica el registro; `updated_at` fecha la lectura de actividad, no una nueva versión del grafo.

Cada nodo conserva su ficha declarativa y añade `recent_activity`:

- `jobs`: hasta cinco `{id, kind, state, at, stage}` visibles según `jobs.visible_jobs`. No devuelve `task`, `params` ni errores sin sanear.
- `handoffs`: hasta cinco entregas existentes de `oficina_eventos`, `{id, at, from, to, detail}`. Son el feed compartido de la oficina, no invocaciones entre especialistas ni prueba de que una etapa distinta haya corrido.
- `records`: hasta cinco registros de investigación o auditoría de revisión/veto, `{id, at, label}`. No incluye preguntas, resultados de research, capturas, memoria ni respuestas privadas de Jev. Las investigaciones conservan la propiedad de captura/pieza salvo permiso `manage_jobs`.

Las etapas editoriales requieren evidencia en `EditorialPiece.usage` o su etapa actual; los pasos de imagen y captura
también filtran por evidencia guardada. La fecha del job corresponde al trabajo contenedor, no a una llamada individual.
Una ficha sin atribución tiene listas vacías. Los nodos `planned` nunca muestran actividad simulada. Los tipos compartidos
y la consulta viven en `compartido/src/api/grafo.ts`; ambos clientes abren `/equipo`, agrupan y filtran por ciclo, y muestran
misión, curso, actividad y conexiones. El endpoint no importa un dispatcher ni dispara trabajo para dibujar el mapa.

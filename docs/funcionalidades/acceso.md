# Acceso (`ACC`)

Cómo entra Gustavo en la PWA (sesión de Django con cookie y CSRF) y en la app (token de dispositivo), cómo sale, y quién puede decidir.

- **Código:** backend `oficina_views.py` (`session_view`, `login_view`, `logout_view`, `check_login`), `movil_views.py` (`TokenIssue`, `TokenRevoke`, `Devices`, `DeviceDetail`), `authentication.py` (`DeviceTokenAuthentication`, prefijo `0ff1ce_dt_`), `operador_views.human_session`, `permissions.require`; PWA `oficina/src/pages/Login.tsx`, `oficina/src/auth/session.tsx`, `oficina/src/api/client.ts`; app `movil/src/app/login.tsx`, `movil/src/auth/session.tsx`, `loginProblems.ts`, `movil/src/api/token.ts`, `movil/src/entrada/*`; común `compartido/src/api/client.ts`, `errors.ts`.
- **Documentación:** «Sesión» y «App móvil: login por dispositivo y push nativo» de [`CONTRATO-API.md`](../../oficina/CONTRATO-API.md), [`app-movil-backend.md`](../../agentes-linkedin/infra/docs/app-movil-backend.md).

## Resumen

| ID | Función | Dónde | Estado |
| --- | --- | --- | --- |
| [ACC-01](#acc-01) | Entrar en la PWA | PWA · backend | funciona |
| [ACC-02](#acc-02) | Entrar en la app | app · backend | funciona |
| [ACC-03](#acc-03) | Bloqueo tras demasiados intentos | PWA · app · backend | funciona |
| [ACC-04](#acc-04) | Volver a donde estaba después de entrar | PWA | funciona |
| [ACC-05](#acc-05) | Sesión caducada o revocada | PWA · app · backend | funciona |
| [ACC-06](#acc-06) | Seguir dentro al abrir la app | app · PWA · backend | funciona |
| [ACC-07](#acc-07) | Cerrar sesión en la PWA | PWA · backend | funciona |
| [ACC-08](#acc-08) | Cerrar sesión en la app | app · backend | funciona |
| [ACC-09](#acc-09) | Dispositivos con la app | PWA · app · backend | parcial |
| [ACC-10](#acc-10) | Entrada animada a la oficina | app | funciona |
| [ACC-11](#acc-11) | Quién puede decidir | backend | funciona |

---

### ACC-01 · Entrar en la PWA <a id="acc-01"></a>

- **Dónde:** PWA · backend
- **Estado:** funciona
- **Qué hace para Gustavo:** entra con su usuario y su contraseña de Django.
- **Código:** `GET /api/v1/auth/session` (fija la cookie CSRF), `POST /api/v1/auth/login {username, password}`; `Login.tsx` (en Safari de un iPhone, sin instalar, muestra la pista «Instala 0ff1ce en tu iPhone»: `push/PushNotes.tsx`), `components/Splash.tsx` (la pantalla mientras se comprueba la sesión: el papel y el isotipo de la imagen de arranque).
- **Criterios de aceptación:**
  1. **Dado** que no tiene sesión, **cuando** abre la PWA, **entonces** ve «Comprobando sesión…» y después la pantalla de entrada con «La oficina de agentes de IA que trabaja tu LinkedIn.», «Entrar», «Usa tu usuario y contraseña de Django.», los campos «Usuario» y «Contraseña» (con «Mostrar contraseña») y «Entrar».
  2. **Dado** credenciales correctas, **cuando** pulsa «Entrar», **entonces** el botón dice «Entrando…», la API responde 200 con el usuario, la puerta pixel de la imagen se abre y la imagen salta a 2× y a 3× mientras el formulario se va (0,72 s en total, los tiempos de la entrada de la app) y llega a la Oficina (o a la ruta de `next`). Con movimiento reducido pasa al instante. La navegación la decide un reloj, no el final de una animación.
  3. **Dado** credenciales incorrectas, **cuando** pulsa «Entrar», **entonces** la API responde 400 y ve «Usuario o contraseña incorrectos.».
  4. **Dado** que no hay conexión, **cuando** pulsa «Entrar», **entonces** ve «No pudimos conectar con la oficina. Revisa tu conexión e intenta de nuevo.».
  5. **Dado** un campo vacío, **cuando** mira «Entrar», **entonces** está desactivado, como en la app (desde 12/2026).
  6. **Dado** que ya tiene sesión, **cuando** abre `/login`, **entonces** va directo a la Oficina.
- **Brechas código/docs:** si el `POST` entra pero la cookie no se guarda (por ejemplo una cookie `Secure` por HTTP en desarrollo), la PWA vuelve a `/login` sin ningún mensaje. En producción (HTTPS) no ocurre.
- **Cobertura QA:** Vitest `pages/Login.test.tsx` (la entrada, su reloj, movimiento reducido, el fallo que no la arranca, «Entrar» desactivado); en un iPhone de verdad, pendiente

### ACC-02 · Entrar en la app <a id="acc-02"></a>

- **Dónde:** app · backend
- **Estado:** funciona
- **Qué hace para Gustavo:** entra en la app con su usuario y su contraseña; el teléfono queda como un dispositivo de su cuenta.
- **Código:** `POST /api/v1/auth/token {username, password, device_name}` (201 `{token, user, device}`, `Cache-Control: no-store`); `movil/src/app/login.tsx` (con el teclado abierto el formulario se rellena y se desplaza para dejar los campos y «Entrar» a la vista), `loginProblems.ts`, `movil/src/api/transport.ts` (un fallo sin respuesta HTTP llega como `NetworkError`); token en `expo-secure-store` (`oficina.token-dispositivo`).
- **Criterios de aceptación:**
  1. **Dado** la app sin sesión, **cuando** la abre, **entonces** ve la puerta pixel, el logo, «Entrar», «Usa tu usuario y contraseña de Django.», los campos con «Mostrar la contraseña», «Entrar» y «Este teléfono queda como un dispositivo de tu cuenta. Puedes cerrarlo desde Ajustes.».
  2. **Dado** credenciales correctas, **cuando** pulsa «Entrar», **entonces** se envía el nombre del teléfono como `device_name`, la API responde 201 con un token que empieza por `0ff1ce_dt_`, el token queda en el almacén seguro y entra en la Oficina.
  3. **Dado** credenciales incorrectas, **cuando** pulsa «Entrar», **entonces** ve «Usuario o contraseña incorrectos.».
  4. **Dado** que no hay conexión, **cuando** pulsa «Entrar», **entonces** ve «No pudimos conectar con la oficina. Revisa tu conexión e intenta de nuevo.».
  5. **Dado** un campo vacío, **cuando** mira «Entrar», **entonces** está desactivado.
  6. **Dado** `device_name` vacío, **cuando** se crea el dispositivo, **entonces** se llama «App móvil»; se guardan como mucho 120 caracteres.
  7. **Dado** el token, **cuando** se guarda en el servidor, **entonces** solo queda su SHA-256 y se registra `auth.device_token` con el nombre del dispositivo.
- **Brechas código/docs:** —
- **Cobertura QA:** ACC-02.1–5 en `movil/.maestro/01-entrada.yaml` (también sin conexión y con el teclado abierto) · ACC-02.6–7 en las pruebas del backend · 2026-11-08 · pasa

### ACC-03 · Bloqueo tras demasiados intentos <a id="acc-03"></a>

- **Dónde:** PWA · app · backend
- **Estado:** funciona
- **Qué hace para Gustavo:** si alguien prueba contraseñas, la entrada se bloquea un rato.
- **Código:** `oficina_views.check_login` (10 fallos por IP y usuario en 15 minutos, contador compartido por `/auth/login` y `/auth/token`, guardado en la caché de la base de datos para que todos los procesos de gunicorn vean el mismo).
- **Criterios de aceptación:**
  1. **Dado** 10 fallos seguidos del mismo usuario desde la misma IP, **cuando** intenta otra vez, **entonces** la API responde 429 «Demasiados intentos; espera unos minutos.» y la interfaz muestra «Demasiados intentos. Espera unos minutos.» con el botón bloqueado 60 s.
  2. **Dado** 10 fallos en la PWA, **cuando** intenta entrar desde la app con el mismo usuario y la misma IP, **entonces** también recibe 429 (el contador es compartido).
  3. **Dado** un acierto, **cuando** entra, **entonces** el contador vuelve a cero.
  4. **Dado** que pasan 15 minutos desde el último fallo, **cuando** intenta, **entonces** ya no está bloqueado.
- **Brechas código/docs:** —
- **Cobertura QA:** sin prueba E2E: diez intentos fallidos dejarían bloqueado al usuario de QA para los demás flujos; lo cubren las pruebas del backend (`test_oficina`) · 2026-11-11

### ACC-04 · Volver a donde estaba después de entrar <a id="acc-04"></a>

- **Dónde:** PWA
- **Estado:** funciona
- **Qué hace para Gustavo:** si abre un enlace sin sesión, después de entrar llega a ese enlace.
- **Código:** `oficina/src/auth/session.tsx` (`RequireAuth`), `Login.tsx` (`safeNext`).
- **Criterios de aceptación:**
  1. **Dado** que no tiene sesión, **cuando** abre `/calendario/pieza/<id>`, **entonces** va a `/login?next=/calendario/pieza/<id>` y, tras entrar, llega a la pieza.
  2. **Dado** un `next` que apunta fuera de la PWA o a `/login`, **cuando** entra, **entonces** va a la Oficina.
  3. **Dado** la ruta `/`, **cuando** le falta sesión, **entonces** va a `/login` sin `next`.
- **Brechas código/docs:** —
- **Cobertura QA:** pendiente

### ACC-05 · Sesión caducada o revocada <a id="acc-05"></a>

- **Dónde:** PWA · app · backend
- **Estado:** funciona
- **Qué hace para Gustavo:** si su sesión caduca o se cierra desde otro dispositivo, vuelve a la pantalla de entrada sin quedarse en una pantalla rota.
- **Código:** `compartido/src/api/client.ts` (401 → `onUnauthorized`; 403 → comprueba la sesión); PWA `SessionBridge`; app `signOutLocally`.
- **Criterios de aceptación:**
  1. **Dado** una sesión caducada en la PWA, **cuando** cualquier petición responde 401, **entonces** se borran los datos en memoria y va a `/login?next=<ruta>`.
  2. **Dado** un 403 en la PWA, **cuando** pasa, **entonces** se comprueba la sesión: si ya no existe, es como un 401; si existe, se muestra el `detail` («No tienes permiso para esta acción.» por defecto).
  3. **Dado** un 403 por CSRF caducado en la PWA, **cuando** pasa, **entonces** se pide la sesión una vez para renovar la cookie y se reintenta la petición.
  4. **Dado** un token de dispositivo revocado, **cuando** la app hace cualquier petición, **entonces** la API responde 401, la app borra el token y va a la pantalla de entrada.
  5. **Dado** `GET /api/v1/auth/session` con un token revocado o desconocido, **cuando** se pide, **entonces** responde 200 `{authenticated: false, user: null}`.
- **Brechas código/docs:** —
- **Cobertura QA:** ACC-05.4 en `movil/.maestro/01-entrada.yaml` (sesión cerrada desde otro dispositivo con `comun/qa-api.js`: la siguiente petición recibe 401 y vuelve a la entrada) · ACC-05.1–3 son de la PWA · ACC-05.5 en las pruebas del backend · 2026-11-08 · pasa

### ACC-06 · Seguir dentro al abrir la app <a id="acc-06"></a>

- **Dónde:** app · PWA · backend
- **Estado:** funciona
- **Qué hace para Gustavo:** abre la app y sigue dentro, sin volver a escribir la contraseña, aunque esté sin conexión o el servidor esté reiniciando.
- **Código:** `movil/src/auth/session.tsx` (`restoreSession`: solo un 401 o `authenticated:false` olvidan el token; la consulta corre con `networkMode: 'always'` y, mientras falta el usuario, se repite al volver la red y cada 15 s), `movil/src/api/transport.ts` (`NetworkError`), `movil/src/api/token.ts`, `movil/src/app/_layout.tsx`.
- **Criterios de aceptación:**
  1. **Dado** un token válido, **cuando** abre la app con conexión, **entonces** la pantalla de inicio se mantiene hasta saber la sesión y entra en la Oficina sin pedir la contraseña.
  2. **Dado** un token válido y el teléfono sin conexión, **cuando** abre la app, **entonces** sigue dentro, las vistas muestran «Sin conexión. Mostrando lo último que cargó.» y sus errores, y al volver la red todo se recupera.
  3. **Dado** un token válido y el servidor respondiendo 502, **cuando** abre la app, **entonces** sigue dentro y reintenta.
  4. **Dado** un token revocado, **cuando** abre la app, **entonces** la sesión responde `authenticated: false`, se borra el token y ve la pantalla de entrada.
  5. **Dado** que el almacén seguro no se puede leer, **cuando** abre la app, **entonces** ve la pantalla de entrada.
  6. **Dado** que la app conserva la sesión sin conexión, **cuando** vuelve la red, **entonces** recupera el usuario (para «Tu nota» y los permisos de LinkedIn), en vez de quedarse con `user: null` todo el arranque.
  7. **PWA:** **Dado** una sesión abierta, **cuando** la usa al menos una vez cada `DJANGO_SESSION_DAYS` días (180 por defecto), **entonces** no caduca: la primera petición de cada día la renueva con su duración entera (`SessionRenewalMiddleware`, una escritura al día). La cookie sigue `HttpOnly`, `SameSite=Strict` y `Secure` con HTTPS.
  8. **PWA:** **Dado** que este dispositivo tenía la sesión abierta y abre la PWA sin conexión (o con el servidor respondiendo 5xx), **cuando** arranca, **entonces** entra en la oficina con la franja «Sin conexión. Mostrando lo último que cargó.» y pregunta la sesión cada 15 s; cuando responde, la franja se va. Un 401 o `authenticated: false` llevan a la entrada como siempre.
- **Código PWA:** `agentes-linkedin/infra/src/team_backend/middleware.py` (`SessionRenewalMiddleware`), `settings.py` (`SESSION_COOKIE_AGE` desde `DJANGO_SESSION_DAYS`); `oficina/src/auth/session.tsx` (`checkSession`, marca `oficina.sesion.abierta` en `localStorage`, `networkMode: 'always'`, reintento cada `SESSION_RETRY_MS`), `Layout.tsx` (`OfflineStrip`).
- **Brechas código/docs:** sin red, las consultas de las vistas quedan en pausa (React Query con NetInfo): muestran «Leyendo…» o su esqueleto en vez de un error; la franja «Sin conexión…» lo explica. Antes del arreglo, la propia consulta de la sesión también quedaba en pausa y la app se quedaba en la pantalla de inicio (QA 42467388870). PWA: en un arranque sin red las vistas no tienen nada guardado (la caché de React Query no se conserva entre arranques), así que muestran su error o su esqueleto hasta que vuelve la red.
- **Cobertura QA:** ACC-06.1 en `movil/.maestro/01-entrada.yaml` y `movil/.maestro/02-navegacion.yaml` · ACC-06.2 y ACC-06.6 en `movil/.maestro/02-navegacion.yaml` (modo avión) · ACC-06.3 en `movil/.maestro/02-navegacion.yaml` (interruptor de fallos: `/auth/session` responde 502) y en `movil/src/auth/session.test.tsx` · ACC-06.4–5 en `session.test.tsx` · 2026-11-08 · pasa · ACC-06.7 en `team_backend/tests/test_sesion_web.py` · ACC-06.8 en `oficina/src/components/Layout.test.tsx`

### ACC-07 · Cerrar sesión en la PWA <a id="acc-07"></a>

- **Dónde:** PWA · backend
- **Estado:** funciona
- **Qué hace para Gustavo:** sale de la PWA en este navegador, y ese navegador deja de recibir avisos (como en la app).
- **Código:** `POST /api/v1/push/unsubscribe` y `POST /api/v1/auth/logout`; `ajustes/Sesion.tsx`, `push/push.ts` (`disablePushForLogout`).
- **Criterios de aceptación:**
  1. **Dado** Ajustes › Sesión y Acerca de, **cuando** lo abre, **entonces** ve «Has entrado como <usuario>.», «Cerrar sesión», «Cerrar sesión en este dispositivo también apaga sus avisos.», «Versión: oficina 0.1.0» y «Arte: LimeZu — Modern Interiors».
  2. **Dado** «Cerrar sesión», **cuando** lo pulsa, **entonces** pide confirmación: «Cerrar sesión», «Este dispositivo deja de recibir avisos. Para volver, entra con tu usuario y contraseña.», con «Cancelar» y «Cerrar sesión».
  3. **Dado** que confirma, **cuando** sale, **entonces** dice «Cerrando…», primero se borra la suscripción push de este navegador (en el servidor y en el navegador; si no hay push, red o service worker, sigue igual, como mucho 4 s), la API responde 204, se borran los datos en memoria y va a `/login`.
  4. **Dado** un error del logout, **cuando** vuelve, **entonces** se ve dentro de la confirmación y sigue dentro.
- **Brechas código/docs:** —
- **Cobertura QA:** pendiente

### ACC-08 · Cerrar sesión en la app <a id="acc-08"></a>

- **Dónde:** app · backend
- **Estado:** funciona
- **Qué hace para Gustavo:** sale de la app en este teléfono, que deja de recibir avisos y olvida su acceso.
- **Código:** `movil/src/auth/session.tsx` (`signOut`: `DELETE /api/v1/push/expo`, `POST /api/v1/auth/token/revocar`, `signOutLocally`); `movil/src/ajustes/Sesion.tsx`.
- **Criterios de aceptación:**
  1. **Dado** Ajustes › Sesión, **cuando** lo abre, **entonces** ve «Has entrado como <usuario>.», «Oficina: office.projectapp.co», «Cerrar sesión» con «Cerrar sesión en este teléfono también apaga sus avisos.» y «Versión: app 0.1.0».
  2. **Dado** «Cerrar sesión», **cuando** lo pulsa, **entonces** pide confirmación: «Este teléfono deja de recibir avisos y olvida su acceso. Para volver, entra con tu usuario y contraseña.».
  3. **Dado** que confirma, **cuando** termina, **entonces** se quita el token de push (`DELETE /api/v1/push/expo`), se revoca el token del dispositivo (204), se borra del almacén seguro y ve la pantalla de entrada.
  4. **Dado** que el servidor no responde, **cuando** cierra sesión, **entonces** sale igualmente en el teléfono (los errores se ignoran a propósito).
  5. **Dado** un token revocado, **cuando** se usa en cualquier petición, **entonces** la API responde 401 y sus tokens de push quedan inactivos (`device_revoked`).
  6. **Dado** `POST /api/v1/auth/token/revocar` con la sesión de la PWA, **cuando** se llama, **entonces** responde 400 «Solo se revoca un token de dispositivo; la sesión de la oficina se cierra con /auth/logout.».
- **Brechas código/docs:** la app no muestra un estado «Cerrando…»; la confirmación se cierra al momento.
- **Cobertura QA:** pendiente

### ACC-09 · Dispositivos con la app <a id="acc-09"></a>

- **Dónde:** PWA · app · backend
- **Estado:** parcial
- **Qué hace para Gustavo:** ve los teléfonos con la app abierta en su cuenta, cuál es el actual y si reciben avisos, y cierra la sesión de uno perdido o viejo.
- **Código:** `GET /api/v1/auth/dispositivos`, `DELETE /api/v1/auth/dispositivos/<id>`, `ajustes.devices`, `ajustes.expo_push`; app `movil/src/ajustes/Notificaciones.tsx`; PWA `oficina/src/pages/ajustes/Notificaciones.tsx` (`Devices`).
- **Criterios de aceptación:**
  1. **Dado** dos teléfonos con sesión, **cuando** abre «Dispositivos con la app» en la app, **entonces** ve los dos, del más nuevo al más viejo, con el nombre, la última vez que se usó, cuál es este y si recibe avisos.
  2. **Dado** otro teléfono, **cuando** pulsa «Cerrar» y confirma «Cerrar la sesión de <nombre>» («Ese dispositivo tendrá que volver a entrar con usuario y contraseña, y deja de recibir avisos.»), **entonces** la API responde 204, desaparece de la lista y ese teléfono vuelve a la pantalla de entrada en su siguiente petición.
  3. **Dado** un id que no existe, ya revocado o de otro usuario, **cuando** se pide cerrarlo, **entonces** la API responde 404.
  4. **Dado** la PWA, **cuando** abre Ajustes, **entonces** ve también «Dispositivos con la app» para cerrar un teléfono perdido. Está en Ajustes › Notificaciones, con «Cerrar» por dispositivo (se envía al confirmar; un error queda en el diálogo) y cómo van los avisos de los teléfonos (`expo_push`). El navegador entra con su sesión web, no con una de dispositivo, así que no sale en la lista y la sección lo dice: sus avisos son «Este dispositivo».
- **Brechas código/docs:** `last_used_at` se actualiza como mucho cada 5 minutos.
- **Cobertura QA:** pendiente

### ACC-10 · Entrada animada a la oficina <a id="acc-10"></a>

- **Dónde:** app
- **Estado:** funciona
- **Qué hace para Gustavo:** al entrar, la puerta pixel se abre y la imagen se funde con la Oficina en vivo.
- **Código:** `movil/src/entrada/useEntrada.ts`, `PixelDoor.tsx`, `door.ts`; `movil/src/app/login.tsx`; `movil/src/app/(app)/_layout.tsx` (sin sesión, la app abre el login encima de sí misma, como modal transparente, para que la Oficina se monte debajo).
- **Criterios de aceptación:**
  1. **Dado** un acierto en «Entrar», **cuando** termina, **entonces** la puerta se pliega, la imagen se acerca en saltos (2× y 3×) y se funde con la Oficina, que ya está montada debajo.
  2. **Dado** «reducir movimiento» en el teléfono, **cuando** entra, **entonces** solo hay un fundido.
  3. **Dado** que la app arranca con la sesión ya abierta, **cuando** se abre, **entonces** no hay animación de entrada.
- **Brechas código/docs:** —
- **Cobertura QA:** ACC-10.1 y ACC-10.3 en `movil/.maestro/01-entrada.yaml` (capturas de la puerta y de la Oficina) y en `movil/src/components/shell/barraSuperior.test.tsx` (la Oficina montada bajo el login mientras se abre la puerta) · ACC-10.2 en `movil/src/entrada/entrada.test.tsx` · 2026-11-08 · pasa

### ACC-11 · Quién puede decidir <a id="acc-11"></a>

- **Dónde:** backend
- **Estado:** funciona
- **Qué hace para Gustavo:** solo él (con su sesión en la PWA o su teléfono) puede tomar decisiones; un token de servicio solo puede leer.
- **Código:** `operador_views.human_session` (acepta la sesión de Django o un `DeviceToken`), `permissions.require` (`operate_linkedin`, `approve_actions`, `confirm_memory`, `use_paid_providers`).
- **Criterios de aceptación:**
  1. **Dado** un token de servicio (`ApiCredential`), **cuando** intenta vetar, parar la máquina, responder una pregunta, enviar una captura o cambiar la Galería, **entonces** recibe 403.
  2. **Dado** el token de dispositivo de Gustavo, **cuando** hace esas mismas acciones, **entonces** se aceptan, sin cookie ni `X-CSRFToken`.
  3. **Dado** la sesión de la PWA sin `X-CSRFToken`, **cuando** hace una escritura, **entonces** recibe 403.
  4. **Dado** un usuario sin `approve_actions`, **cuando** intenta enviar una captura o vetar, **entonces** recibe 403, también desde la app.
  5. **Dado** un Bearer que empieza por `0ff1ce_dt_` pero no existe, **cuando** se usa, **entonces** recibe 401 y no tapa a un token de servicio con el mismo prefijo.
- **Brechas código/docs:** —
- **Cobertura QA:** pendiente

## Retiradas

Ninguna.

# Servicio navegador

Cómo Barrio habla con la cuenta de LinkedIn (fase 2 de `docs/plan-linkedin-directo.md`). Un Chromium por cuenta,
con su perfil guardado, que hace **cada** llamada a LinkedIn desde la página de LinkedIn con la sesión abierta, como
la haría la propia página. Nada sale hacia LinkedIn desde fuera de esa página. El servicio devuelve la respuesta de LinkedIn tal cual;
quien la juzga y la lee es el backend (`agentes-linkedin/infra/src/linkedin_directo`, conector `directo`).

El contrato entre los dos lados está en `agentes-linkedin/infra/docs/navegador-contrato.md`.

## Qué cuida el servicio

- **Una llamada a la vez por cuenta**, y antes de cada una una pausa al azar de 3 a 7 s (configurable, nunca
  menos de 3 s).
- **Topes por cuenta** por hora y por día, lecturas y escrituras por separado, y además un tope por día para cada
  tipo de escritura (comentarios y respuestas, reacciones, seguimientos, invitaciones, aceptaciones, postulaciones y
  mensajes privados). Agotado uno, la
  llamada no sale y el backend recibe `422` con `code: budget` y los segundos que faltan para que haya cupo
  (`retry_after`). El backend no pausa la cuenta ni lo toma por un límite de LinkedIn: la acción queda aprobada y se
  reintenta después. Los números salen del ritmo real (ver [Topes frente al ritmo real](#topes-frente-al-ritmo-real)).
- **Lista permitida** revisada otra vez aquí: una escritura que no está en la lista no sale aunque el backend la
  pida.
- **Una escritura no se repite.** Cada una lleva un `request_id`; si llega otra vez con el mismo, se devuelve la
  respuesta guardada o, si no se sabe cómo terminó, `409` sin volver a enviarla.
- **Parada.** Si LinkedIn pide entrar de nuevo, verificar, resolver un CAPTCHA, responde 401/403/429/999, redirige,
  o desaparece la cookie de sesión, la cuenta queda **detenida** (se guarda en disco) y todo recibe `409` hasta
  que alguien la revise y la reanude. Nunca intenta saltarse nada.
- **Sin sesión**, `423`: alguien tiene que entrar a mano.
- **Memoria.** Con el navegador de una cuenta abierto, el contenedor ocupaba en el servidor cerca de **1 GiB** (medido
  el 13/11/2026 tras un canario de 16 llamadas); en 4 GB caben dos cuentas, justas
  ([deploy/README.md «Memoria del servidor»](../../deploy/README.md#memoria-del-servidor)). Dos guardas:
  - **No abre un navegador sin memoria.** Antes de lanzar el Chromium de una cuenta mira cuántos MiB quedan libres
    (`navegador/memoria.py`: el menor entre `MemAvailable` del servidor y lo que queda bajo el tope `mem_limit` del
    contenedor). Por debajo de `NAVEGADOR_MEMORIA_MINIMA_MB` (en el servidor 1100: ~900 MiB que toma un navegador más
    ~200 que deben quedar para la base y los workers), la llamada recibe `503` con `code: memoria` y no sale nada; el
    backend la trata como cualquier «no salió» (`not_sent`): la acción sigue aprobada y se reintenta más tarde, sin
    pausar la cuenta. Con su navegador ya abierto, una cuenta no vuelve a preguntar. Lo mismo al conectar desde la app
    una cuenta sin navegador abierto (con él abierto, la conexión lo cierra y ocupa su lugar). Si la memoria no se
    puede leer, no bloquea. `0` la apaga (el valor por defecto fuera de compose, para la laptop).
  - **Un navegador se abre a la vez** en todo el servicio, para que el siguiente lea la memoria que tomó el anterior;
    quien espera su turno más allá del plazo de la llamada recibe `503` («otra cuenta está abriendo su navegador; no
    salió nada»).

  El navegador queda abierto. Opcional y **apagado** a propósito: `NAVEGADOR_CIERRE_INACTIVO_MIN` lo cierra tras esos
  minutos sin llamadas y la siguiente llamada lo abre otra vez. Por qué sigue apagado (fase 7 de organizaciones):
  - no baja el pico: con las dos cuentas trabajando a la vez hacen falta los dos navegadores, y ese pico ya lo cuidan
    la guarda de arriba y los topes de compose. Solo libera memoria cuando una cuenta está quieta, y el backend llama
    al menos cada hora (bandeja, comentarios de posts propios, referentes cada 3 h, acciones durante el día): con menos
    de 60 minutos casi siempre cerraría para volver a abrir;
  - cada reapertura es una carga más del inicio que LinkedIn ve, y en 1 vCPU el arranque de Chromium (segundos)
    se come parte de los 35 s de la llamada; si no alcanza, esa llamada recibe `503` y se reintenta (no se pierde);
  - la sesión sobrevive al cierre solo si Chromium escribe sus cookies al cerrarse limpio (lo mismo que supone la
    conexión desde la app). Las pruebas (`IdleTests`, con el navegador falso) muestran que nunca se cierra con una
    llamada en curso o esperando y que la siguiente lo vuelve a abrir; **no** pueden mostrar que Chromium guarde las
    cookies: eso solo se ve en el servidor.

  Encenderlo (p. ej. `30`) tiene sentido si llegan avisos de memoria baja con una de las cuentas casi siempre quieta;
  antes, probarlo una semana en el servidor con una cuenta y comprobar que tras cada reapertura sigue la sesión (sin
  `423`). No se usa ninguna bandera de Chromium ni bloqueo de imágenes para ahorrar memoria: cambiarían cómo LinkedIn
  ve el navegador.
- **Sin pantalla**, `503`: el navegador va con ventana sobre una pantalla virtual (Xvfb). Si no responde, no se abre
  nada, la llamada recibe `503` («sin pantalla») y `/health` contesta `503` con `sin_pantalla`. Al arrancar, el
  contenedor borra el candado y el socket que deja la pantalla de la vez anterior (un `restart` conserva `/tmp`), espera
  a que la nueva acepte conexiones y, si no lo hace, termina con error para que Docker lo vuelva a arrancar.
- **Una sola salida a internet por sesión.** Que una sesión aparezca desde otra IP es lo primero que hace que
  LinkedIn la cierre. El navegador de cada cuenta sale directo o por un proxy (`NAVEGADOR_PROXY`); la cuenta recuerda
  por cuál salió la última vez (solo una etiqueta: `directo` o un resumen del servidor y el puerto, nunca la dirección
  ni la clave). Si la salida configurada cambia, la cuenta no se abre (`503` con `code: egress` y desde cuándo,
  «no salió nada») hasta que alguien lo confirme con `python -m navegador salida <cuenta> --aceptar`. Un perfil
  importado de otro equipo también espera esa confirmación. El backend avisa de eso una vez en Notificaciones
  (`navegador_salida`), sin pausar la cuenta: lo pendiente espera y sale solo cuando la salida queda resuelta.
- **Registro sin datos**: solo método, ruta sin ids, estado y tiempos. Nunca cookies, tokens, cuerpos ni datos de
  otras personas.

## Dónde guarda las cosas

`NAVEGADOR_DATOS` (por defecto `./datos`, en el contenedor `/datos`):

```
cuentas/<cuenta>/perfil/          el perfil de Chromium (la sesión de LinkedIn vive aquí)
cuentas/<cuenta>/perfil-en-uso.lock  tomado (flock) mientras un navegador nuestro tiene abierto el perfil, también
                                  desde otro contenedor; el sistema lo suelta al terminar el proceso
cuentas/<cuenta>/detenida.json    existe solo si la cuenta está detenida: desde cuándo, por qué y si fue por la sesión
                                  (`sesion`: login, verificación o cookie perdida; una entrada desde la app la quita)
cuentas/<cuenta>/consumo.json     las llamadas de las últimas 24 h (para los topes)
cuentas/<cuenta>/salida.json      la etiqueta de la última salida a internet de su sesión
cuentas/<cuenta>/salida-rechazada.json  desde cuándo rechaza otra salida (solo una hora; se borra al resolverse)
cuentas/<cuenta>/escrituras/      una ficha por request_id de escritura (7 días)
cuentas/<cuenta>/mensajes/        fichas permanentes de cada mensaje privado intentado: por persona y número, y por
                                  persona y texto (persona y texto como resumen, nunca su nombre, su id ni lo
                                  escrito); cuándo salió el último (ultimo.json) y cuántos envíos seguidos quedaron
                                  sin comprobarse (fallos.json, el seguro del envío); no se borra
sondeos/                          las respuestas de `python -m navegador mensaje` (ver «Mensajes privados»)
mensajes-selectores.json          opcional, solo durante la calibración: correcciones a los selectores de mensajes sin
                                  reconstruir la imagen (ver «Corregir selectores sin reconstruir»)
cuentas/<cuenta>/rodaje/          el rodaje de la fase 4: un resumen por día y lo ya hecho (solo resúmenes con sal)
canario/                          los informes del canario
```

El nombre de la cuenta es el `external_account_id` de la cuenta en Barrio. Esa carpeta tiene sesiones abiertas de
LinkedIn: tratarla como una contraseña.

## Correrlo en la laptop

Necesita [uv](https://docs.astral.sh/uv/) y una pantalla (el navegador se ve; en WSL, `DISPLAY=:0`).
`linkedin_directo` no es una dependencia del proyecto: se toma del código del backend con `PYTHONPATH`.

```bash
cd agentes-linkedin/navegador
uv sync --frozen
uv run patchright install chromium            # una vez
export PYTHONPATH=../infra/src NAVEGADOR_DATOS=~/barrio-navegador
export NAVEGADOR_TOKEN=$(openssl rand -hex 32)  # el mismo valor va al backend

uv run python -m navegador login prueba        # abre LinkedIn; entras tú y cierras la ventana
# o, si ya hay un perfil con sesión (por ejemplo el del spike), se COPIA; el original no se toca:
uv run python -m navegador importar ../../spikes/linkedin-directo/.perfil-prueba prueba

uv run python -m navegador servir              # http://127.0.0.1:8790
uv run python -m navegador estado              # sesión, parada, salida y consumo de cada cuenta
uv run python -m navegador salida prueba       # su salida a internet; con --aceptar pasa a la configurada
uv run python -m navegador canario prueba      # la revisión diaria de solo lectura, con el servicio en marcha
uv run python -m navegador reanudar prueba     # quitar una parada, después de entender por qué ocurrió
```

En el backend: `LIVE_LINKEDIN_DIRECTO=true`, `NAVEGADOR_URL=http://127.0.0.1:8790` y el mismo `NAVEGADOR_TOKEN`.

`login` y `importar` no tocan un perfil que otro navegador tiene abierto (esperan 30 s hasta 5 veces); con el
servicio usando esa cuenta, hay que detenerlo antes.

El canario termina con 0 (todo bien), 2 (algo se rompió: LinkedIn cambió una respuesta), 3 (la cuenta se detuvo:
no reintentar, revisar a mano) o 4 (no corrió). Son las mismas 17 llamadas que el backend corre solo
una vez al día por cuenta `directo` (el trabajo `check_linkedin`, la «Prueba diaria» de
`docs/plan-linkedin-directo.md`); las dos pasan por `/llamadas`, así que gastan los mismos topes y respetan las
mismas paradas: las 14 lecturas del conector y la página del post cuyos comentarios lee, de la que se preparan sin enviarlas las
escrituras de comentario y respuesta (nunca se envía una escritura). Qué se lee y qué campos debe traer cada
respuesta está en `linkedin_directo/canario.py`.

## Ajustes

| Variable | Por defecto | Qué es |
|---|---|---|
| `NAVEGADOR_TOKEN` | — | Obligatorio (24 caracteres o más) para `servir` y `canario`; sin él no arranca |
| `NAVEGADOR_DATOS` | `./datos` | Carpeta de datos |
| `NAVEGADOR_HOST`, `NAVEGADOR_PUERTO` | `127.0.0.1`, `8790` | Dónde escucha (`0.0.0.0` en el contenedor) |
| `NAVEGADOR_PAUSA_MIN`, `NAVEGADOR_PAUSA_MAX` | `3`, `7` | Pausa antes de cada llamada, en segundos (mínimo 3, máximo 15) |
| `NAVEGADOR_LECTURAS_HORA`, `NAVEGADOR_LECTURAS_DIA` | `150`, `1000` | Topes de lecturas por cuenta |
| `NAVEGADOR_ESCRITURAS_HORA`, `NAVEGADOR_ESCRITURAS_DIA` | `15`, `100` | Topes de escrituras por cuenta, todas juntas |
| `NAVEGADOR_COMENTARIOS_DIA` | `30` | Comentarios y respuestas por día (INT-03 e INT-04) |
| `NAVEGADOR_REACCIONES_DIA` | `30` | Reacciones por día (INT-02) |
| `NAVEGADOR_SEGUIMIENTOS_DIA` | `30` | Seguimientos por día (RED-01) |
| `NAVEGADOR_INVITACIONES_DIA` | `30` | Invitaciones por día (RED-02) |
| `NAVEGADOR_ACEPTACIONES_DIA` | `15` | Aceptaciones por día (RED-04) |
| `NAVEGADOR_POSTULACIONES_DIA` | `5` | Solicitudes sencillas enviadas por día |
| `NAVEGADOR_MENSAJES_ENVIO` | `false` | Enviar mensajes privados. **Apagado**: el envío se rechaza (`422`, `message_off`) hasta ponerlo en `true`. El sondeo no depende de él. Ver «Mensajes privados» |
| `NAVEGADOR_MENSAJES_DIA` | `10` | Mensajes privados por día (cada globo cuenta: 10 son 5 personas con su par). **Nunca más de 25**, diga lo que diga la variable |
| `NAVEGADOR_MENSAJES_ESPACIO_S` | `600` | Segundos mínimos entre un mensaje y el siguiente a **otra** persona (nunca menos de 60) |
| `NAVEGADOR_MENSAJES_ESPACIO_PAR_S` | `45` | Segundos mínimos entre dos mensajes a la **misma** persona, el par (nunca menos de 20) |
| `NAVEGADOR_SONDEOS_MENSAJE_DIA` | `20` | Veces al día que se abre el perfil de alguien para mirar o usar su cuadro de mensajes (sondeos y envíos) |

Un número que no es finito (`nan`, `inf`) en cualquiera de estas variables no deja arrancar el servicio: `nan` no es
mayor ni menor que nada y habría dejado sin efecto el piso del espacio entre mensajes.
| `NAVEGADOR_RECARGA_HORAS` | `6` | Cada cuánto se recarga la página de inicio de una cuenta |
| `NAVEGADOR_CIERRE_INACTIVO_MIN` | vacío (`0`, nunca) | Cerrar el navegador de una cuenta tras estos minutos sin llamadas; ver «Memoria» arriba |
| `NAVEGADOR_MEMORIA_MINIMA_MB` | `0` (nunca se mira); `1100` en `deploy/compose.prod.yaml` | MiB libres que hacen falta para abrir el navegador de una cuenta; por debajo, `503` con `code: memoria`. Ver «Memoria» arriba |
| `NAVEGADOR_PROXY` | vacío (`directo`) | Por dónde sale a internet el navegador de cada cuenta: `esquema://servidor:puerto` con `http`, `https` o `socks5`. Sin usuario ni clave en la dirección |
| `NAVEGADOR_PROXY_CUENTAS` | vacío | Una salida propia por cuenta: `cuenta=esquema://servidor:puerto` o `cuenta=directo`, separadas por comas |
| `NAVEGADOR_PROXY_USUARIO`, `NAVEGADOR_PROXY_CLAVE` | vacío | Credenciales del proxy, juntas. Solo con `http` o `https` (Chromium no las admite en `socks5`). Se leen del entorno y no se escriben en disco ni en el registro |
| `NAVEGADOR_CONEXION` | `false` | Conectar desde la app (abajo). En compose sale de `LINKEDIN_CONEXION_APP` |
| `NAVEGADOR_CONEXION_MIN` | `10` | Cuánto puede durar como mucho una conexión desde la app (de 2 a 30 min) |
| `NAVEGADOR_PANTALLA_CONEXION`, `NAVEGADOR_PUERTO_PANTALLA` | `:98`, `8791` | La pantalla propia de esa conexión y el puerto de su vista remota (red interna) |
| `NAVEGADOR_HEADLESS` | `false` | Sin ventana. No se recomienda, y la imagen no trae ese Chromium: en el servidor la ventana va a una pantalla virtual |

Las horas y los días de los topes son ventanas móviles (las últimas 60 min, las últimas 24 h). `0` en un tope
cierra ese tipo de llamada.

## Salida a internet

Por qué: LinkedIn liga una sesión a la red desde la que se usa. Una sesión que salta de IP (la casa de alguien un
día, un centro de datos al siguiente) es la causa más probable de que la anule o pida verificarla. Por eso el
servicio no cambia de salida por su cuenta:

- La salida se aplica al abrir el navegador de la cuenta: en `servir`, en `login` y, como el canario va por el
  servicio, también en `canario`.
- La primera vez que una cuenta se abre, guarda su etiqueta en `salida.json`. `importar` guarda `otro-equipo`: esa
  sesión salía desde otra máquina.
- Si la salida configurada no coincide con la guardada, ni el servicio ni `login` la abren. `salida <cuenta>` muestra
  las dos; `salida <cuenta> --aceptar` guarda la configurada. Hacerlo solo cuando el cambio es a propósito (por
  ejemplo, al pasar al túnel de casa) y, si se puede, entrar a mano otra vez desde la nueva salida.
- El plan es salir por un equipo de la casa de Gustavo a través de un túnel (ver `docs/plan-linkedin-directo.md`):
  `NAVEGADOR_PROXY=socks5://<extremo del túnel en el servidor>:<puerto>`.

## Topes frente al ritmo real

Lo que cuesta en LinkedIn un día completo de producción de **una** cuenta, sacado del código el 13/11/2026 con los
ajustes de producción: hasta 10 comentarios al día (5 el fin de semana), respuestas y reacciones hasta sus topes,
20 seguimientos, 16 a 20 invitaciones (la rampa), 10 aceptaciones, 6 borradores de comentario
(`OPERATOR_DAILY_PROPOSALS`) y dos rondas de red (`NETWORK_BATCHES`). El post del día sale por la API oficial y no
pasa por este servicio. «Llamada» es una petición a LinkedIn; es lo que cuentan los topes.

Cambio del 17/11/2026 (rama `feat/outbound-comprador`, sin desplegar): el operador pasa a 15 comentarios al día y 20
borradores. Con 10 respuestas son 25 escrituras de tipo comentario, dentro de las 30 del presupuesto de este servicio;
la separación de 20 a 40 minutos deja unas 20 escrituras que no son de red al día, así que en la práctica salen menos.
Las cifras de abajo siguen siendo las del 13/11/2026.

**Escrituras.** Cada ejecución empieza leyendo `/me` (`operador.execute`) y confirma releyendo:

| Capacidad | Escrituras al día | Lecturas por escritura | Lecturas al día |
| --- | --- | --- | --- |
| INT-03 comentar | 10 | 4: `/me`, los comentarios del post (no repetir), la página del post (plantilla), la relectura | 40 |
| INT-04 responder en posts propios | 10 | 4: `/me`, el hilo, la página del post, la relectura del hilo | 40 |
| INT-02 reaccionar | 20 | 1 en un comentario (`/me`); 3 en un post (`/me`, el post antes y después) | hasta 60 |
| RED-01 seguir | 20 | 5: `/me`, el perfil antes (2) y después (2) | 100 |
| RED-02 invitar | 16 a 20 | 5, como seguir | hasta 100 |
| RED-04 aceptar | 10 | 4: `/me`, las invitaciones recibidas, el perfil después (2) | 40 |
| CONT-09 post del día | 0 aquí | 4: los posts propios antes y después (`/me` y la lista, dos veces) | 4 |
| **Total** | **hasta 90** | | **hasta 384** |

Fuentes: `operador.execute`, `red.execute_action`, `respuestas.execute_action`, `operador._publish` y el número de
llamadas de cada operación en `linkedin_directo/cliente.py`.

**Lecturas de los trabajos del autopiloto:**

| Trabajo | Cada cuánto | Llamadas por vez | Al día | Fuente |
| --- | --- | --- | --- | --- |
| Referentes (DESC-04) | cada 3 h | 1 por referente activo (hasta 15) | hasta 120 | `autopiloto._observe`, `operador.observe`, `referentes.py` |
| Borradores de comentario | 6 al día | 2: `/me` y los comentarios del post | 12 | `operador.propose_comment` |
| Bandeja | cada hora | 3: `/me` dos veces y la lista; más los hilos con mensajes nuevos | 72 + hasta 60 | `conversaciones.read_inbox` y sus topes |
| Descubrir (DESC-05) | cada 6 h | `/me`, hasta 5 posts de referentes y 2 búsquedas | 32 (+3 una vez: la ubicación) | `red.discover`, `red.search_location` |
| Sincronizar la red | cada 6 h | 2: invitaciones recibidas y enviadas | 8 | `red.sync` |
| Métricas (APRE-01) | cada 3 h, si toca | posts propios, post, comentarios, audiencia, visitas | ~15; tope 66 | `metricas.collect` y sus topes |
| Comentarios en posts propios | el más nuevo cada 2 h; otro de menos de 72 h cada 2 h si trae comentarios, hasta cada 4 h si no; luego cada 12 h hasta el día 7 | `/me`, comentarios e hilos | ~30 con 8 posts; tope 152 | `respuestas.read`, `respuestas.reading_room` y sus topes |
| Analítica | una vez al día | 5 exportaciones: 14 días y 7, 28, 90 y 365 | 5 | `analitica.run` |
| Prueba diaria | una vez al día; si no pudo correr, otra vez a la hora (hasta 3) | 17 | 17 (hasta 51) | `team_backend/canario.py`, `linkedin_directo/canario.py` |
| Conciliación | solo escrituras sin confirmar | 1 o 2 | ~10 | `operador.reconcile` |

**Ventana de lecturas (16/11/2026).** Todos estos trabajos, salvo la conciliación, se encolan solo dentro de
`READ_WINDOW` (07:00-21:00 de America/Bogota): de noche no se lee nada en segundo plano. Las lecturas de cada
escritura (antes y después) y lo que Gustavo pide desde la app no esperan. Lo que esperaba la noche se encola al abrir:
la primera hora (07:00-08:00) junta referentes, descubrir, clasificar, métricas, bandeja, la prueba diaria y la
primera vuelta de comentarios; según esta tabla, unas 100 lecturas (estimación del código, sin medir), por debajo de las
150 por hora del servicio. Los comentarios en posts propios reparten su tope (`comments=100` desde el 16/11/2026) a lo
largo de la ventana: el máximo del día sube 40 llamadas (hasta unas 920), pero un día normal lee menos que antes.

**Perfiles.** Leer un perfil son 2 llamadas (el perfil y su tarjeta). Las lecturas de perfil de seguir, invitar,
aceptar, clasificar (`red._enrich`, 10 personas cada 30 min), sincronizar y referentes comparten un tope de 80
perfiles al día (`OPERATOR_PROFILE_READ_DAILY_LIMIT`): como mucho 160 llamadas. Con 20 seguimientos y 20
invitaciones ese tope ya se llena solo con ellas (4 perfiles por persona).

**Total de un día:** hasta unas **880 lecturas** (204 de las ejecuciones fuera de perfiles, 513 de los trabajos y
160 de perfiles) y **90 escrituras**. Un día normal, con menos referentes y menos comentarios que leer, ronda las
650 lecturas. La hora más cargada es una de las rondas de red: unas 11 escrituras (espaciado de 3 a 8 min) con sus
55 lecturas, más una clasificación, referentes y bandeja: hasta unas 150 lecturas.

**Topes elegidos** (por cuenta; antes 60/300 lecturas y 6/30 escrituras, que frenaban una ronda de red):

| Tope | Valor | Frente al ritmo real |
| --- | --- | --- |
| Lecturas por hora | 150 | La hora más cargada estimada |
| Lecturas por día | 1000 | Unas 880 como mucho |
| Escrituras por hora | 15 | Una ronda hace unas 11 por hora; lo que pase de 15 espera |
| Escrituras por día, todas | 100 | 90 como mucho |
| Comentarios y respuestas, reacciones, seguimientos, invitaciones | 30 cada uno por día | 20 cada uno |
| Aceptaciones | 15 por día | 10 |

El operador cuenta por día local y aquí se cuentan 24 h móviles, que pueden juntar la tarde de un día con la mañana
del siguiente: por eso cada tipo tiene más o menos 1,5 veces el tope del operador. Siguen siendo una red de
seguridad detrás de los topes del operador, no el ritmo: si un error del backend repitiera llamadas, se cortan aquí.
Lo que más lee es la revisión de referentes (hasta 120 al día); pasarla a cada 6 h
(`OPERATOR_OBSERVE_EVERY_MINUTES=360`) la deja en la mitad.

## Mensajes privados

Decisión de Gustavo del 18/12/2026: el equipo debe poder mandar el primer mensaje a una conexión que aceptó. Hasta ese
día ningún mensaje privado podía salir de aquí ([INB-08](../../docs/funcionalidades/inbox.md#inb-08)). Lo que existe
ahora es **solo la pieza del navegador y los dos métodos del conector**: ningún trabajo, agente ni pantalla los llama
todavía, y **el envío está apagado** (`NAVEGADOR_MENSAJES_ENVIO=false`).

**Estado real, 29/12/2026: construido, apagado, y reconocido a medias contra LinkedIn.** Un sondeo en la cuenta real
(28/12/2026, sobre una conexión de primer grado con el hilo vacío, sin escribir nada) enseñó el perfil y el cuadro de
mensajes tal como son hoy. Lo que busca `navegador/mensajes.py` está en un solo diccionario, `MARKUP`, y cada clave
dice de qué lado está: `OBSERVED` (visto en ese sondeo) o `INFERRED` (**no visto**: se cree que el cuadro de mensajes
de siempre de LinkedIn lo escribe así). Lo que no reconoce lo rechaza: nunca adivina.

**Visto el 28/12/2026 (una sola vez, una sola persona):**

| Qué | Cómo es de verdad |
|---|---|
| Cabecera del perfil | La página la arma el servidor y **no tiene ningún `h1`**. El nombre es un `h2` que dice lo mismo que el título de la pestaña sin « \| LinkedIn». La cabecera no tiene clase ni id estables: se encuentra desde el nombre (lo más cercano por encima que tenga un control «Enviar mensaje») |
| Grado | Un `p` cuyo texto es «· 1er», pegado al nombre. Las tarjetas de otras personas en la misma página dicen «· 3er» |
| Control de mensaje | Un enlace `a` a `/messaging/compose/?…` con el texto «Enviar mensaje» y sin `aria-label`. Los de otras personas dicen «Enviar mensaje a *otra persona*». Hay una segunda copia del suyo en una barra fija que no se puede pulsar con la página arriba |
| Dónde se abre | **No navega.** Se abre un globo dentro de la raíz sombra **abierta** de `div#interop-outlet`, donde `document.querySelector` no ve nada: todos los guiones recorren la página entrando en las raíces sombra |
| El globo | `div.msg-overlay-conversation-bubble[role=dialog]`, el cuadro de mensajes de siempre. Con el hilo vacío es un **borrador** (`--is-compose`): el título de su cabecera **no** es el nombre de ella |
| De quién es | En el borrador: **una** pastilla de destinatario (un botón con su nombre, «Eliminar a *nombre*») y su tarjeta (`.msg-s-profile-card`, con enlaces a `/in/…`) |
| Hilo vacío | Su tarjeta, y en el globo **ninguna lista, ningún `li` y ninguna hora** |
| Cuadro de texto | `div.msg-form__contenteditable[contenteditable=true][role=textbox]`, «Escribe un mensaje…» |
| Enviar | `button.msg-form__send-button[type=submit]`, «Enviar», **deshabilitado** con el cuadro vacío |
| Cerrar | Un botón de la cabecera del globo: «Cierra el borrador de la conversación». El texto que se buscaba antes no lo encontraba, y por eso ese sondeo dejó el borrador abierto |

**No visto todavía, y por eso sigue siendo supuesto (falla cerrado):**

- **Un hilo con mensajes**: su lista, cada mensaje, la marca de quién es cada uno (`theirs`, `mine`), su cabecera (se
  espera el nombre de ella o un enlace a su perfil) y cómo se llama su control de cerrar.
- **El control de enviar ya activo**, porque no se escribió nada.
- **Lo que se ve mientras el hilo carga**, un **muro** de InMail o Premium, y **todo lo que pasa después de pulsar
  enviar** (cómo queda el globo, cómo aparece el mensaje).
- Si los enlaces de su tarjeta llevan su identificador público o su id de perfil (el sondeo nunca saca direcciones).

**El siguiente sondeo que hace falta:** uno solo, sobre un contacto **con historial**, mejor si hay mensajes de los
dos lados. Su respuesta trae `digest.events` y `digest.lists`: cada elemento del hilo como estructura (clases, y si
coincide con `theirs`, con `mine` y si tiene `body`), sin ningún texto. Con eso se corrigen las claves de `INFERRED`.

**¿Puede salir ya un primer mensaje a un hilo vacío?** Hasta pulsar enviar, todo lo que el envío comprueba está visto,
menos una cosa: que el control de enviar se active al escribir (si no se activa, no se pulsa y no sale nada). **Después
de pulsar, la comprobación es supuesta:** depende de que el mensaje aparezca como un `.msg-s-event-listitem` y de que
el globo siga nombrándola. Si eso no es así, el mensaje **sale** pero el servicio contesta que no pudo comprobarlo
(`504`, no se repite; dos seguidos traban el envío). El envío sigue **apagado** (`NAVEGADOR_MENSAJES_ENVIO=false`).

**Historia.** El primer sondeo real (28/12/2026) contestó «No se reconoce la cabecera del perfil» con todo en 0: se
buscaba un `h1` que no existe. De ahí salieron el **esquema** (`outline`), que no depende de ningún selector, una
«segunda mirada» que buscaba el control por su texto, y las **correcciones sin reconstruir**
(`mensajes-selectores.json`). El segundo sondeo, con esas piezas, es el de la tabla. El 29/12/2026 la regla de la
segunda mirada pasó a ser **la** forma de reconocer la cabecera, la misma para el sondeo y para el envío (`card`), y la
segunda mirada como paso aparte dejó de existir.

**El sondeo sí queda vivo al desplegar,** esté como esté el interruptor del envío: `message_box` abre el perfil de la
persona y pulsa «Enviar mensaje» en cuanto alguien lo llame (hoy, solo la orden a mano de abajo). No escribe ni envía.

**Lo que CI no prueba.** Los guiones que leen la página (`VALID`, `READY`, `LOOK`, `WHOSE`, `PICK`, `OPENED`,
`LOADED`, `SENT`, `DIGEST`, `OUTLINE` y `CARD` en `navegador/mensajes.py`) **no corren en CI**: allí no hay navegador.
De ellos, en la cuenta real solo corrieron, una vez, el recorrido de la página, la regla de la cabecera y el esquema.
**La lectura de la conversación está escrita a partir de lo que ese sondeo enseñó y no ha corrido en ningún
navegador:** solo se le revisó la sintaxis. Las pruebas de CI usan una página falsa que contesta lo que esos guiones
*deberían* contestar; demuestran qué decide el código con cada respuesta, no que los guiones lean bien una página. Los
guiones solo corren en `LocalMessageTests`, que necesita Chromium y en CI se salta, sobre un HTML escrito a mano que
imita lo visto. La prueba de verdad es el siguiente sondeo en la cuenta real.

### Qué ata un envío a esa persona y a ese hilo

Cada punto falla cerrado (`message_screen`, no sale nada) cuando no se puede leer:

- **El globo es el de ella.** Si es un borrador (no hay hilo todavía), debe tener **un solo** destinatario y su
  pastilla debe decir el nombre de ella tal como lo escribe el título del perfil. Si es un hilo, la cabecera del globo
  debe llevar su nombre o un enlace a su perfil. Un enlace a un perfil en la cabecera o en su tarjeta tiene que ser el
  suyo: la dirección en la que quedó la página, o el id de perfil que traía el propio control que se pulsó. Uno que se
  sepa de otra persona rechaza. Un globo de otra persona que aparezca en ese momento no recibe el texto. Se comprueba
  al abrir, después de escribir y otra vez al buscar la prueba del envío.
- **El hilo terminó de cargar.** Un hilo que aún carga se ve igual que uno vacío. Se espera una señal positiva (nada
  girando, y o bien mensajes o bien la tarjeta que LinkedIn pone en un hilo sin mensajes) y dos lecturas iguales.
- **Cada mensaje tiene dueño.** Los de la cuenta y los de ella se reconocen cada uno por su propia marca. Uno que no
  sea de nadie rechaza. Las dos marcas son supuestas, y la de «mío» es un marcador sin base: hasta corregirla con un
  sondeo sobre un hilo con historial, un hilo que ya tenga un mensaje de la cuenta se rechaza (**el segundo del par
  no sale**).
- **La prueba del primer mensaje no depende de esa marca.** Solo cuando el hilo se comprobó vacío antes de escribir:
  vale como prueba que el hilo tenga ahora **un único** mensaje, que no esté marcado como de ella y que diga
  exactamente el texto escrito, con el cuadro otra vez vacío. La respuesta dice cuál de las dos pruebas fue (`proof`:
  `direction` o `sole`).
- **El hilo sigue como se dijo.** Después de escribir se revisa otra vez con la misma expectativa de quien llama,
  incluidas las señales de contenido no reconocido.
- **El cursor está en su cuadro** antes y después de escribir (se lee a través de la raíz sombra). Si no, no se
  pulsa enviar.
- **Lo que quedó abierto se cierra antes.** Un globo abierto al cargar el perfil se cierra antes de pulsar. El cuadro
  de mensajes solo despierta con el clic, así que uno que quedó de antes puede aparecer entonces: si hay más de un
  globo y exactamente uno la nombra, los otros se cierran; si no, no se escribe nada y se cierran todos al salir.
- **El texto quedó igual, línea por línea.** Se compara con los saltos de línea; solo se ignoran espacios repetidos
  dentro de una línea y líneas en blanco (lo que el editor cambia por su cuenta).
- **El tiempo alcanza.** Antes de escribir se calcula el peor caso (600 caracteres tardan hasta 27 s) más la espera de
  la prueba. Si no cabe en lo que queda de los 90 s de la operación, no se escribe nada (`503`, se puede reintentar).

### Cómo se abre la conversación

Se carga el perfil de la persona (`/in/<id>/`), como haría alguien, y se pulsa el único control «Enviar mensaje» de la
cabecera (visto el 28/12/2026: abre el globo sobre el perfil, sin cambiar de página). Es la única página que muestra a la vez su grado de conexión y el control para escribirle, y es la misma
clase de navegación que el servicio ya hace con una oferta de empleo. No se usan las direcciones de mensajería: la de
un hilo necesita un id que no existe antes del primer mensaje, y la de redactar lleva parámetros que habría que
inventar.

### Las dos operaciones

Van por `/llamadas` con `kind: "message"`, `method: "POST"` y `path: "/in/<persona>/"` (su identificador público o su
id de perfil `ACo…`). No aceptan selectores, direcciones ni código de quien llama.

| Operación | Cuerpo | Qué hace |
|---|---|---|
| `message_box` (lectura) | `{"action": "box"}` o `{"action": "box", "force": true}` | Abre el cuadro, lo describe y lo cierra. **No escribe ni envía nada.** Solo pulsa «Enviar mensaje» si la persona se lee como de primer grado; con `force` lo pulsa igual. Nunca lo pulsa si la cabecera tiene dos, o enlaces a perfiles de otras personas |
| `message_send` (escritura) | `{"action": "send", "text": "…", "expect": "empty" \| "last_from_me", "count": n}` | Escribe **un** mensaje, pulsa enviar **una** vez y comprueba que quedó en el hilo. |

`expect` dice cómo tiene que estar el hilo antes de escribir: `empty` con `count: 0` (no hay nada), o `last_from_me`
con los `count` mensajes que la cuenta ya mandó (de 1 a 3: nunca más de cuatro sin respuesta) y **ninguno de ella**. Así el segundo mensaje de un par solo
sale cuando el primero ya se ve en el hilo. Si ella escribió algo, no sale nada: contestarle es cosa de Gustavo.

El sondeo devuelve: `degree` (1, 2, 3 o `null` si no se reconoce), `button` (cuántos controles «Enviar mensaje»),
`clicked` (si lo pulsó), `opened`, `owner` (a quién nombra el globo: `link`, `name`, `other` o `unknown`), `compose`
(si es un borrador, sin hilo todavía),
`wall` (`inmail`, `premium`, `connect` o vacío), `thread` (cuántos mensajes, cuántos de cada lado, de quién
es el último y, de los últimos 20, **solo dirección y hora**), `composer` y `send` (cuántos hay y su estado),
`counts`, `where`, `refusal` y `reason` (por qué el envío se negaría con esa pantalla, o vacío), `sending` (cómo está el
interruptor), `closed` y `digest`: un resumen del HTML de la cabecera del perfil, de la conversación, de lo que rodea a
cualquier cuadro de texto, de la cabecera del globo y de los diálogos (etiqueta, `role`, `data-testid` y parecidos,
clases, estado; texto solo de botones y horas). **Nunca el texto de un mensaje.** Los `aria-label` salen enteros solo en
la cabecera del perfil (pueden llevar el nombre de la persona); dentro de la conversación, de un diálogo o alrededor de
un cuadro de texto, **solo los de botones, campos y cuadros de texto**, porque cualquier otro podría llevar un mensaje
o la línea de quien lo mandó. Topes: 150 elementos por zona, 3 zonas de cada clase, 80 caracteres por etiqueta y 40 por
texto.

Desde el 28/12/2026 devuelve además `read` (si la pantalla se pudo leer), `overrides` (las claves corregidas por el
archivo) y `outline`; desde el 29/12/2026, `card`, y en `digest`, `events` y `lists`:

**`digest.events` y `digest.lists`, lo que falta por ver.** `lists`: cada lista del globo (etiqueta, `role`, clases,
cuántos hijos, si coincide con `list`). `events`: los 2 primeros y los 4 últimos elementos del hilo (lo que encuentra
`event`; si no encuentra nada, los `li` del globo, y `by` dice cuál), cada uno con sus clases, las de su padre, si
coincide con `theirs` y con `mine`, si tiene `body`, y hasta 30 elementos de dentro como etiqueta, `role` y clases
**solamente**: ningún nombre y ningún texto de nada.

**`outline`, el esquema.** No usa ningún selector: recorre la página entera (también las raíces sombra abiertas y
los marcos del mismo origen) y está aunque nada se haya reconocido. Si hubo clic, se toma después: enseña el globo
abierto. Trae:

- `page`: ruta, los primeros 40 caracteres del título y su largo, y cuántos `main`, `h1`, `h2`, diálogos, marcos,
  raíces sombra, listas, elementos de lista y horas hay; `hosts` y `frames` describen las primeras raíces sombra y
  marcos (si la conversación vive dentro de uno, ahí se ve).
- `headings`: cada `h1` y `h2` (texto hasta 60 caracteres, `is_name` si es el nombre de la persona).
- `controls`: cada botón y enlace visible (`button`, `a[href]`, `role=button`, `role=link`) de los primeros 1500 px
  y de todo lo que esté fijo sobre la página, hasta 150 (`controls_total` dice cuántos había): etiqueta, `role`,
  `aria-label`, texto hasta 40 caracteres, la **ruta** del enlace y los **nombres** de sus parámetros (nunca sus
  valores), `data-testid` y parecidos, `componentkey`, si está deshabilitado, su caja, `hit` (si una persona podría
  pulsarlo ahora) y `message_like`/`close_like` (si su nombre es el de «Mensaje» o el de cerrar una conversación).
  Primero salen los que tienen esos nombres.
- `degrees`: los textos cortos que son una marca de grado («· 1st», «1er», «2º»).
- `fields`: cada cuadro de texto, `textarea` y formulario; de un cuadro de texto solo si tiene algo escrito, nunca qué.
- `messaging`: las clases de elementos cuyo `class`, `id` o atributos `data-*` dicen mensajería (hasta 40 distintas,
  con cuántas veces aparece cada una).

Cada elemento lleva `chain`: sus seis antecesores, del más cercano al más lejano, como
`etiqueta#id[role=…][view=…][key=…]`, con «(shadow)» o «(frame)» donde la cadena sale de uno. **Nunca el texto de un
mensaje:** dentro de lo que pueda ser una conversación (algo cuya clase dice mensajería, todo lo que esté fijo sobre
la página, todo lo que esté en una raíz sombra o un marco, y las páginas `/messaging` enteras) solo salen estructura y
los nombres de botones y campos; el texto, solo de un `<button>` fuera de una lista y de 40 caracteres como mucho; la
dirección de un enlace, solo su primer tramo. Esa regla es prudente a propósito: si LinkedIn pone toda la página en un
contenedor fijo, los enlaces saldrán sin nombre, pero `message_like` seguirá diciendo cuál es.

**`card`, cómo se decidió la cabecera. La misma regla para el sondeo y para el envío.** Se decide dentro de la página,
solo por textos, y solo se pulsa si no queda duda:

- la página es un perfil y dice de quién (el título de la pestaña), y ese nombre está escrito en ella;
- hay controles visibles en los primeros 900 px, que una persona podría pulsar ahora, cuyo nombre o texto es
  exactamente «Message», «Enviar mensaje» o «Mensaje», o cuyo `aria-label` empieza por «Message » o «Enviar mensaje a».
  Uno cuyo `aria-label` nombra a otra persona se descarta;
- en el contenedor más cercano por encima del nombre que tenga alguno de esos controles (o uno de «Conectar») hay
  **exactamente uno** de mensaje, ningún enlace al perfil de otra persona, y de una a cuatro marcas de grado que dicen
  todas **1**.

Con cualquier otra cosa no se pulsa nada y `decision` dice cuál: `none`, `none_in_card`, `ambiguous`,
`ambiguous_name`, `none_near_name`, `no_name`, `not_profile`, `other_profiles_in_scope`, `no_degree`,
`degree_unclear` o `not_first`. Junto a ella van los conteos (`candidates`, `other_person`, `in_scope`, `connect`,
`levels`, `others`, `marks`, `badges`, `near`, `found`). Límite conocido: un perfil cuya cabecera sea tan alta que el
control quede fuera de la ventana no se reconoce (se rechaza, no se pulsa otra cosa).

Si el control lleva a una página entera de mensajería en vez de abrir un globo, el sondeo la describe (`where`,
`outline`) y el envío se niega (`message_screen`): no fue lo que se vio el 28/12/2026.

El envío devuelve `{"sent": true, "ordinal": n, "thread": {…}, "proof": "direction"|"sole", "closed": true|false}`.

### Cuándo se niega a enviar

Todo esto es `422`, no salió nada, y **ninguno detiene la cuenta**:

| `code` | Motivo |
|---|---|
| `message_off` | El envío está apagado en el servicio |
| `message_degree` | No es conexión de primer grado |
| `message_wall` | Hay un muro de InMail o Premium, o el perfil ofrece «Conectar» en vez de un mensaje |
| `message_thread` | El hilo no está como se dijo: ella ya escribió, o la cuenta lleva otro número de mensajes |
| `message_draft` | El cuadro de texto ya tenía algo escrito |
| `message_repeated` | Ese mensaje a esa persona ya tuvo un intento, enviado o incierto: ese número en su hilo, **o ese mismo texto** (sin contar mayúsculas ni espacios). No se repite nunca. La persona se reconoce por el identificador pedido y por la dirección en la que quedó su perfil, así que pedirla por su id `ACo…` y luego por su nombre público no la duplica |
| `message_latched` | El seguro saltó: dos envíos seguidos terminaron después de pulsar enviar sin poder comprobarse. No sale ningún mensaje más de esa cuenta hasta que alguien mire (abajo). La cuenta **no** se detiene |
| `message_screen` | La pantalla no es la que el código conoce: falta un control, hay más de uno, no se lee el grado, el hilo tiene algo que no se reconoce como mensajes, la página tardó. El motivo trae lo que se contó |
| `budget` | Tope de mensajes del día, tope de sondeos, o aún no pasa el espacio mínimo; trae `retry_after` |
| (sin código) | Fuera de la lista permitida: texto vacío, de más de 600 caracteres, con más de 4 saltos de línea, con caracteres de control, **con un enlace** o con «@» al inicio de una palabra (abriría la lista de menciones y las teclas siguientes elegirían a una persona); estado esperado inválido |

El filtro de enlaces es un **filtro de calidad, no una barrera**: rechaza lo que parece un enlace (`://`, `www.`, un
nombre con terminación conocida), pero una dirección escrita de otro modo («ejemplo punto com», una terminación que no
está en la lista) pasa. Que un mensaje no lleve una oferta disfrazada lo cuida quien lo redacta y lo aprueba.

Una pantalla que no se reconoce **no detiene la cuenta** (lección de las postulaciones del 18/12/2026, cuando un
diálogo que no se reconocía la detuvo cada 30 minutos). La cuenta solo se detiene por lo de siempre: LinkedIn pide
entrar o verificar, se pierde la cookie de sesión, o responde 429/999.

Después de pulsar enviar, el servicio busca el texto como último mensaje de la cuenta en el hilo. Si no lo ve,
contesta `504`: **incierto**, nunca «enviado», y no se reintenta. La ficha de ese mensaje queda para siempre y el
backend tiene que mirar la bandeja para saber qué pasó. Después de pulsar enviar el cuadro de texto no se vuelve a
tocar (el mensaje puede estar saliendo): solo se cierra el globo, para que nada posterior caiga en él.

### El seguro del envío

Dos `504` seguidos (dos envíos que se pulsaron y no se pudieron comprobar) traban el envío de mensajes de esa cuenta:
lo más probable es que la pantalla cambió y cada intento nuevo sería otro mensaje a ciegas. Queda guardado en disco
(sobrevive a un reinicio), los envíos reciben `422 message_latched` antes de abrir nada, y todo lo demás de la cuenta
sigue igual, también el sondeo. Un envío comprobado entre medias pone la cuenta a cero.

```bash
dc exec navegador python -m navegador mensajes <cuenta>              # cómo está
dc exec navegador python -m navegador mensajes <cuenta> --reanudar   # destrabar; no hace falta reiniciar
```

Antes de destrabar: mirar a mano en LinkedIn si esos dos mensajes salieron y volver a sondear el cuadro.

### Corregir selectores sin reconstruir

Solo para la calibración. Cada corrección de un selector costaba un cambio de código, CI, una imagen nueva y reiniciar
el servicio, que es quien tiene abierta la sesión de LinkedIn. Mientras se calibra, las correcciones van en un archivo
del volumen de datos, `<datos>/mensajes-selectores.json` (en el servidor, `/datos/mensajes-selectores.json` dentro del
contenedor), que el servicio lee **en cada operación**: no hay que reconstruir ni reiniciar nada.

```json
{
  "theirs": ".msg-s-event-listitem--other",
  "mine": ".msg-s-event-listitem--propio",
  "close": "^(cierra|cerrar) (tu|la) conversaci[oó]n"
}
```

Los valores de este ejemplo son **inventados**, solo enseñan la forma: los de verdad salen de un sondeo.

- Las claves son las de `MARKUP` en `navegador/mensajes.py`, y solo esas. Las que el archivo no nombra siguen como
  están en el código. Las de antes del 29/12/2026 que ya no existen (`top`, `broad_message`, `broad_message_label`,
  `broad_degree`) hacen inválido el archivo: `message`, `message_label` y `degree` son ahora las expresiones.
- Cada valor es un texto de una línea, de 300 caracteres como mucho, sin espacios alrededor. `message`,
  `message_label`, `degree`, `connect`, `close`, `inmail` y `premium` son expresiones regulares (se prueban sin distinguir mayúsculas);
  el resto son selectores CSS.
- **Falla cerrado.** Un archivo que no sea exactamente eso (JSON roto, una clave desconocida, un valor que no es
  texto, más de 16 KB) rechaza el sondeo y el envío con `422 message_screen` antes de abrir nada, y el motivo dice
  qué está mal. Un selector que el navegador no entiende se detecta al cargar el perfil: no se busca ni se pulsa nada
  con él (el esquema sí sale).
- Vale igual para el sondeo y para el envío. El envío sigue apagado por su interruptor, diga lo que diga el archivo.
- El sondeo dice qué claves vinieron del archivo (`overrides`), y también `python -m navegador mensajes <cuenta>`.
- No es una puerta para quien llama al servicio: ninguna operación acepta selectores. El archivo lo escribe quien
  tiene acceso al servidor.
- **Cuando los selectores estén probados se pasan a `MARKUP` en el código y el archivo se borra.** No es la forma de
  configurar el servicio.

```bash
dc exec navegador python -m navegador mensajes <cuenta>   # qué claves corrige el archivo, o por qué es inválido
```

### El sondeo a mano, una vez, en el servidor

```bash
dc exec navegador python -m navegador mensaje <cuenta> <persona> [--completo] [--aunque-no-sea-contacto]
```

`<persona>` es lo que va después de `linkedin.com/in/`. Imprime un resumen y la ruta del archivo; la respuesta entera
queda solo en `<datos>/sondeos/` (con `--completo` también se imprime: sin él no pasa por la terminal ni por lo que la
registre). Si la persona no se lee como conexión de primer grado, **no pulsa «Enviar mensaje»**: en una cuenta Premium
ese control abre un InMail. `--aunque-no-sea-contacto` lo pulsa igual; sirve cuando lo que está mal es el selector del
grado y se sabe que la persona sí es contacto. Sale con 0 si la pantalla es la que el envío conoce, 2 si no (lo normal al calibrar: con el
esquema y el resumen de esa respuesta se corrigen los selectores, primero en `mensajes-selectores.json`), 3 si la
cuenta está detenida o sin sesión y 4 si no llegó a correr (también si el archivo de correcciones es inválido). El
resumen que imprime añade una línea del esquema (cuántos títulos, controles, marcas de grado y cuadros de texto), otra
de cómo se decidió la cabecera, otra de la conversación (borrador o hilo, y sus conteos), otra de los elementos
del hilo descritos cuando los hay, y las claves corregidas; los nombres y las
rutas completas quedan en el archivo. Cada sondeo cuenta en el tope diario (`NAVEGADOR_SONDEOS_MENSAJE_DIA`). Elegir a alguien
de confianza: **puede ver la visita a su perfil**, y si tenía mensajes sin leer en ese hilo, pueden quedar leídos, como
cuando lo abre una persona.

### Lo que el servicio no puede cuidar solo

- No sabe si la persona es un comprador, si el mensaje fue aprobado ni cuántos van en la semana: eso es del backend.
- El hilo con mensajes se lee de la pantalla con selectores supuestos (no vistos). El backend debe comprobar antes, con sus lecturas de la
  bandeja (`list_chats`, `list_chat_messages`), que no hay hilo o que está como espera.
- Una invitación con nota puede aparecer como mensaje en el hilo (no comprobado): para esa persona `expect: "empty"`
  se rechazaría.

## Rodaje

La fase 4 de `docs/plan-linkedin-directo.md`: antes de pasar la cuenta real, una cuenta **de prueba** hace en el
servidor, durante una o dos semanas, un día de producción tras otro, para saber si LinkedIn tolera la IP del servidor
y el ritmo. `python -m navegador rodaje <cuenta>` habla solo con el servicio en marcha, igual que el backend (mismo
cliente, mismas llamadas, mismos topes, paradas, lista permitida y `request_id`), y nada más: sin backend, sin base de
datos, sin propuestas y sin IA.

**Un día entre semana**, entre las 08:00 y las 20:00 de America/Bogota, al ritmo por hora de producción:

| Rutina | Veces | Qué lee (como en producción) |
| --- | --- | --- |
| Descubrir | 2 | `/me`, el typeahead de ubicación (una vez al día) y 2 búsquedas de personas con ese lugar (`red.discover`) |
| Referentes | 4 | Los posts de las 15 personas del día (`operador.observe`) |
| Perfiles | 8 | 5 perfiles con su tarjeta (`red._enrich`) |
| Borradores | 6 | `/me` y los comentarios de un post (`operador.propose_comment`) |
| Bandeja | 12 | `/me`, los chats y los mensajes de los no leídos (`conversaciones.read_inbox`) |
| Posts propios | 6 | `/me`, los posts propios y los comentarios e hilos de los de la semana (`respuestas.read`) |
| Métricas | 4 | Posts propios, el último y sus comentarios, audiencia y visitas (`metricas.collect`) |
| Red | 3 | Invitaciones recibidas y enviadas, y aceptar las recibidas (`red.sync`, RED-04) |
| Analítica | 1 | Una exportación, los últimos 28 días |
| Canario | 1 | La prueba diaria: 17 llamadas (14 lecturas y lo que necesitan 4 escrituras, sin enviarlas) |

Y unas pocas escrituras inofensivas, cada una leída antes y después como en producción:

| Escritura | Por defecto al día | A quién |
| --- | --- | --- |
| Reacción «me gusta» | 6 | Posts públicos grandes (50 reacciones o más) de personas, nunca de páginas |
| Seguir | 4 | Autores de esos posts, si no se les sigue ni son contactos |
| Invitar, sin nota | 2 | Creadores (5000 seguidores o más) fuera de la red (3.er grado o más), sin invitación pendiente |
| Aceptar | 5 | Invitaciones reales recibidas de personas (la lista ya deja fuera boletines y páginas) |
| Comentar, responder | 0 | Solo con un número explícito y textos propios (`--textos`), cada uno una sola vez |

Comentar en posts ajenos desde una cuenta de prueba es spam para esas personas: por eso va en 0 y nunca se genera un
texto. Una respuesta solo va en un hilo de un post **propio** (INT-04). Nunca deja de seguir, retira, borra ni manda
un mensaje: el cliente no tiene esas llamadas y la lista permitida las rechaza.

En total, unas **290 a 330 lecturas y 12 escrituras** (más hasta 5 aceptaciones, si alguien invitó a la cuenta). El
fin de semana, la mitad: unas 150 lecturas, 3 reacciones, 2 seguimientos, 1 invitación y hasta 2 aceptaciones (la
analítica y el canario no bajan). `--escala` multiplica las lecturas (hasta 3, unas 880 al día: el día más cargado de
producción, por debajo del tope de 1000 del servicio).

**Cómo reparte el día.** Cada rutina se reparte en el horario con un desfase al azar (nunca una rejilla), alrededor
de una pausa larga de 60 a 120 min cerca del mediodía. Descubrir y referentes van en los primeros 25 min, para tener
de dónde escoger; la primera escritura, 45 min después de empezar, y entre dos escrituras al menos 20 min (las
aceptaciones de una misma ronda de red, de 3 a 8 min, como en producción). Un día se planea con una semilla de la
cuenta y la fecha: si el contenedor se reinicia, ese día sale igual, corre solo lo que queda por delante y lo que ya
salió cuenta en los topes del día.

**Nunca dos veces.** Ninguna publicación, persona, invitación o texto se toca dos veces, ni entre días ni tras un
reinicio: `rodaje/hecho.json` guarda un resumen con sal (SHA-256) y la fecha, nunca el id ni el nombre.

**Paradas.** Si el servicio tiene la cuenta detenida o sin sesión, o LinkedIn frena (401/403/429/999, redirección,
reto), el día termina en el acto y el comando sale con **3**. Si el servicio no abre la cuenta por otra salida a
internet o su configuración falla (token, cuenta desconocida), sale con **4**: eso lo arregla alguien en el servidor.
Un tope del servicio agotado, el servicio caído o una llamada sin respuesta cortan solo esa rutina; el día sigue.
Vuelto a arrancar el mismo día después de una parada, espera al día siguiente, y antes de cada paso lee la parada del
disco: con la cuenta detenida, no sale ni una llamada.

**El resumen de cada día**, `cuentas/<cuenta>/rodaje/rodaje-AAAA-MM-DD.json` (se reescribe tras cada paso): el plan
y la pausa larga, corridas y segundos por rutina, llamadas, rechazos y segundos por operación, las respuestas de
LinkedIn por estado HTTP, los rechazos del servicio por estado y tipo, los topes agotados, por tipo de escritura cuántas
salieron, se hicieron, se confirmaron releyendo, quedaron inciertas o rechazadas (y cuántas no tenían candidato, ya
estaban hechas o no encajaban), los errores por tipo, las paradas (hora, tipo, estado, motivo), el resultado del
canario y el código de salida. Nunca un nombre, un id o un texto.

```bash
uv run python -m navegador rodaje prueba          # con el servicio en marcha; hasta que se detenga (--dias N)
uv run python -m navegador rodaje estado          # los últimos 14 días (--dias N) de cada cuenta en una tabla
```

`estado` muestra por día: lecturas, escrituras hechas (reacciones/seguimientos/invitaciones/aceptaciones/
comentarios/respuestas), respuestas de LinkedIn que no fueron 200, topes agotados, rechazos del servicio, el canario,
la última parada y el código (0 bien, 3 parada, 4 no pudo, «en curso»).

| Variable | Por defecto | Qué es |
| --- | --- | --- |
| `RODAJE_CUENTA` | — | La cuenta de prueba (la de `login`); también como argumento |
| `RODAJE_HORARIO`, `RODAJE_ZONA` | `08:00-20:00`, `America/Bogota` | Horario de trabajo y su zona |
| `RODAJE_ESCALA` | `1` | Multiplica las lecturas (de 0 a 3) |
| `RODAJE_REACCIONES`, `_SEGUIMIENTOS`, `_INVITACIONES`, `_ACEPTACIONES` | `6`, `4`, `2`, `5` | Escrituras al día (de 0 a 30) |
| `RODAJE_COMENTARIOS`, `RODAJE_RESPUESTAS` | `0`, `0` | Con un número, hace falta `RODAJE_TEXTOS` |
| `RODAJE_TEXTOS` | vacío | Archivo con textos propios, uno por línea; cada uno sale una sola vez |
| `RODAJE_LUGAR`, `RODAJE_BUSQUEDAS` | `United States`, `founder,product manager,cto,software engineer` | El lugar del filtro y las búsquedas de personas |
| `NAVEGADOR_URL`, `NAVEGADOR_TOKEN` | `127.0.0.1:NAVEGADOR_PUERTO`, — | El servicio y su token |

En el servidor corre en el contenedor `rodaje` (perfil `rodaje` de `deploy/compose.prod.yaml`), con la misma imagen
y el mismo volumen que `navegador`; ver [En el servidor](#en-el-servidor). Qué señal es buena, cuál es alarma y el
criterio para pasar la cuenta real:
[plan, «Fase 4»](../../docs/plan-linkedin-directo.md#fase-4-rodaje-de-la-cuenta-de-prueba).

## Conectar desde la app

Para entrar a mano en LinkedIn desde el teléfono, sin túnel SSH: Ajustes › Máquina, en la tarjeta de una cuenta
`directo`, «Conectar LinkedIn» (o «Volver a conectar»). Lo mismo que el `login` por SSH de abajo, pero dentro del
servicio en marcha (`navegador/conexion.py`), porque la app no puede parar ni arrancar contenedores. Apagado: se
enciende con `LINKEDIN_CONEXION_APP=true` en `deploy/.env` y `up -d` de `web` y del servicio (backend, servicio y la ruta
`/conectar/` de Caddy leen la misma variable). La cuenta tiene que existir antes en Barrio (la app no la crea):

```bash
dc exec api python manage.py operador --usuario gustavo cuenta --proveedor directo --account-id <cuenta> --etiqueta "LinkedIn …"
```

**Cómo va.** La app pide la conexión al backend; el backend, al servicio. El servicio cierra la página de esa cuenta
(las llamadas reciben 503 `conexion`: nada sale, el backend reintenta después y no pausa) y abre su navegador, por la
salida a internet de su sesión, en una pantalla virtual propia (`:98`, del mismo tamaño que la del servicio), con la
página de entrada de LinkedIn. La app abre en el navegador del teléfono un enlace de un solo uso; la persona ve esa
pantalla (noVNC) y escribe allí la clave y el código. Cuando la pestaña llega al inicio con la cookie de sesión, el
servicio cierra ese navegador (Chromium guarda las cookies al cerrar), comprueba la sesión en el perfil y lo apaga todo;
la cuenta vuelve a abrirse en la pantalla del servicio en su próxima llamada. Si no, se acaba a los 10 minutos.

**Quién llega a qué y cuánto tiempo:**

| Qué | Dónde vive | Quién lo ve |
| --- | --- | --- |
| La vista remota (x11vnc + un puente noVNC del servicio) | Solo mientras dura la conexión: x11vnc en el loopback del contenedor, sin clave VNC; el puente en 8791 de la red interna, sin puerto publicado | Caddy, en `/conectar/`, y solo para peticiones que el backend deja pasar |
| La pantalla de la conexión | `:98`, aparte de la `:99` del servicio | Nadie ve las ventanas de las otras cuentas, que están en la `:99` |
| El boleto del enlace | En la base, solo su SHA-256; vale 2 min y una vez | La app (en la respuesta de su sesión) y el navegador que lo abre |
| La cookie de la vista (`barrio_pantalla`) | En la base, solo su SHA-256; HttpOnly, Secure, SameSite=Strict, `Path=/conectar/`, hasta el final de la conexión; un enlace nuevo la reemplaza | El navegador del teléfono |
| La clave de la vista | En ninguna parte: HMAC-SHA256 del token del servicio y del id de la conexión, calculada por el backend y por el servicio | Caddy la añade a cada petición que pasa al servicio (`forward_auth`); la que mande el navegador se borra antes |
| La clave y el código de LinkedIn | Los teclea la persona en la página de LinkedIn; pasan como pulsaciones por el puente | Nadie los guarda; nunca van a un log |

La app usa el navegador del sistema (expo-web-browser), no un WebView: sería un módulo nativo nuevo. En el teléfono la
pantalla se ve escalada (1366 × 900): se puede ampliar con los dedos; con una tableta o un computador es más cómodo.

Al terminar `conectada`, el servicio quita una parada de la cuenta solo si fue por la sesión (página de login o de
verificación, cookie perdida), y el backend quita la pausa que puso por eso (servicio detenido o sin sesión) si el
servicio ya no la tiene detenida. Una parada por un 429, un 999 o un reto se queda: una sesión que sigue viva llega al
inicio sin que nadie haya mirado nada. Nada más corre solo. Se pueden iniciar 4 conexiones por cuenta y hora, una a la
vez en el servicio; queda auditado quién la inició, la abrió, la canceló y cómo terminó.

Comprobado **[local]** (Docker, red privada, Caddy 2 con este mismo bloque, el backend sustituido por un doble que
contesta como `allow`, y la página de entrada cambiada por una local: nada fue a LinkedIn): la conexión abre `:98`,
x11vnc con `-localhost -nopw -nevershared -dontdisconnect` y el puente; sin cookie, con una cookie mala o con la clave
puesta a mano en la cabecera, Caddy contesta 401; con la cookie, noVNC carga y se conecta por WebSocket a través de
Caddy («Connected to navegador:98») y muestra la ventana con la página local; las llamadas de la cuenta reciben 503
`conexion`; al cancelar, x11vnc y `:98` terminan, Caddy contesta 502 y la clave no aparece en `docker logs`; dos
conexiones seguidas abren y cierran limpias. **[pendiente]** en el servidor: con HTTPS y el backend real, entrar de verdad
en LinkedIn desde el teléfono y que la sesión quede (`conectada`), y cómo se ve en una pantalla de teléfono.

## En el servidor

Montado y apagado hasta que se nombra su perfil:

- La imagen `ghcr.io/gustavop-dev/barrio-ai-navegador` se construye en cada push a `main`.
- En `deploy/compose.prod.yaml` el servicio `navegador` está bajo el perfil `navegador` y el rodaje bajo `rodaje`: un
  `up -d` normal no arranca ninguno. No publican puertos y Caddy no los expone; el backend alcanza el servicio en
  `http://navegador:8790` por la red interna. Los dos usan el volumen `navegador-datos`.
- Dentro del contenedor el navegador dibuja en una pantalla virtual (Xvfb) y corre con ventana, como en un
  escritorio. Un reinicio del contenedor (`restart`, `stop` + `up -d`, el servidor que se reinicia) la vuelve a
  levantar; si no arranca, el contenedor termina con error y Docker lo intenta otra vez.

Qué está comprobado y dónde: **[servidor]** probado en el servidor el 13/11/2026; **[local]** probado en Docker en la
laptop contra una página local, sin LinkedIn; **[pendiente]** solo se puede probar en el servidor y falta.

### Paso a paso

Todo en el servidor, salvo el túnel. Las órdenes repiten
`docker compose -f compose.prod.yaml --env-file .env --profile navegador`; abajo va como `dc`:

```bash
alias dc='docker compose -f compose.prod.yaml --env-file .env --profile navegador --profile rodaje'
```

1. **Preparar** [servidor]. `cd /opt/barrio-ai/deploy`. En `.env`: `NAVEGADOR_TOKEN` (`openssl rand -hex 32`, el
   mismo que usa el backend) y, para el rodaje, `RODAJE_CUENTA=<cuenta>`. Si cambió `deploy/`, el `rsync` de
   `deploy/README.md`. Luego `dc pull navegador`.
2. **Detener el servicio** si está corriendo [servidor]: `dc stop navegador`. Un perfil lo usa un solo navegador a
   la vez. Si no se detiene, `login` lo nota aunque corra en otro contenedor (el servicio tiene tomado
   `perfil-en-uso.lock` mientras su navegador está abierto), espera 30 s hasta 5 veces y se rinde sin abrir nada
   [local].
3. **Abrir el navegador de la cuenta con su pantalla** [servidor] [local]:
   ```bash
   dc run -d --name barrio-login -e NAVEGADOR_VNC=1 -p 127.0.0.1:6080:6080 navegador python -m navegador login <cuenta>
   docker logs barrio-login     # la dirección y la clave de un solo uso de la pantalla
   ```
   noVNC queda atado al `127.0.0.1` del servidor (`docker port barrio-login` dice `127.0.0.1:6080`), nunca a una
   dirección pública [local]. `docker ps` muestra ese contenedor como `unhealthy`: es normal, ahí no escucha el
   servicio (la prueba de salud es la de `servir`). La clave queda en el registro de ese contenedor hasta borrarlo
   (paso 6) y no sirve sin el túnel.
4. **El túnel, en la laptop** [servidor]: `ssh -N -L 6080:127.0.0.1:6080 barrio-ai`, y en el navegador de la laptop
   `http://127.0.0.1:6080/vnc.html` con esa clave.
5. **Entrar en LinkedIn** en esa ventana [servidor]. La clave y la verificación las escribe la persona en la página
   de LinkedIn; no pasan por ningún programa de Barrio. Al ver el inicio, cerrar la pestaña con Ctrl+W.
6. **Comprobar y limpiar** [servidor] [local]: `docker logs barrio-login` termina con «Sesión guardada.» y
   `docker wait barrio-login` dice `0` («No quedó sesión», `1`: repetir desde el paso 3). Luego
   `docker rm barrio-login` y cerrar el túnel (Ctrl+C).
7. **Encender el servicio** [servidor] [local]: `dc up -d navegador`. Abre el perfil que dejó `login` (mismo volumen,
   mismo usuario, mismo nombre de máquina `navegador`). Si la cuenta estaba detenida y ya se sabe por qué:
   `dc exec navegador python -m navegador reanudar <cuenta>`.
   Desde el 18/12/2026 la reanudación de la cuenta en la app (por su dueño) quita también esta parada
   (`POST /v1/cuentas/<cuenta>/reanudar`), salvo cuando fue la sesión la que se perdió: esa pide iniciar sesión otra vez.
8. **Verificar** [servidor] [local]: `dc exec navegador python -m navegador estado` dice `pantalla :99: lista` y
   `<cuenta>: sesión guardada sí; … activa; salida directo`. Con `exec` (no `run`) se ve la pantalla del propio
   servicio. Opcional, la prueba diaria a mano: `dc exec navegador python -m navegador canario <cuenta>` (17 llamadas, ninguna escritura;
   sale con 0 si todo bien). Desde la IP del servidor pasó 14 de 14 [servidor].
9. **Arrancar el rodaje** [local; contra LinkedIn, pendiente]: `dc up -d rodaje` (con `navegador` ya arriba).
   `dc logs -f rodaje` muestra cada paso; `dc run --rm rodaje estado`, la tabla de los últimos días. Pararlo:
   `dc stop rodaje`. Si se detuvo (código 3 o 4 en la tabla), revisar con el paso 8 antes de nada; el contenedor
   vuelve a arrancar solo y espera al día siguiente.

Para volver a entrar (sesión caducada, `423`), los pasos 2 a 8. El rodaje no hace falta pararlo: con la cuenta sin
sesión o detenida, termina el día sin llamar a nada.

## Pruebas

`tests/` corre el servicio entero sobre un navegador falso (sin Chromium y sin LinkedIn): token, códigos de
respuesta, una llamada a la vez, la pausa mínima, los topes, la lista permitida, los `request_id`, la parada y su
reanudación, la falta de sesión, la salida a internet y su guarda, las cabeceras y que el registro no guarde secretos;
que un perfil abierto se note desde otro proceso, la pantalla y el cierre por inactividad; la guarda de memoria
(`503` con `code: memoria` sin que salga nada, un navegador abriéndose a la vez, la lectura de `/proc/meminfo` y del
cgroup con archivos falsos); la conexión desde la app
con procesos falsos (una a la vez, la vista solo con su clave y solo mientras dura, sus cuatro finales, qué parada
quita y que la clave no va al registro);
el rodaje con un reloj falso (el plan del día, los topes, nada dos veces, las paradas y el resumen sin datos);
y los mensajes privados (`tests/test_mensajes.py`): el interruptor, los topes y el espacio, que nada se repite, lo
incierto, el seguro, que una pantalla desconocida no detiene la cuenta, y las decisiones de los pasos sobre una página
falsa; que el esquema sale aunque no se reconozca la cabecera, que una sola regla decide el clic para el sondeo y
para el envío, que nunca se escribe en un globo que no la nombra, la prueba del primer mensaje, que lo que quedó
abierto se cierra, y el archivo de correcciones (válido, inválido, clave desconocida). **CI no ejercita los guiones
que leen la página** (`VALID`, `READY`, `LOOK`, `WHOSE`, `PICK`, `OPENED`, `LOADED`, `SENT`, `DIGEST`, `OUTLINE`,
`CARD`): solo corren en `LocalMessageTests`, con un Chromium real sobre `tests/fixtures/mensaje.html` (HTML escrito a
mano que imita lo visto el 28/12/2026 y, donde no se vio nada, lo supuesto); en CI no hay Chromium y esas pruebas se saltan, igual que las de las postulaciones. Corren en CI (job
`navegador` de `.github/workflows/barrio-ai.yml`):

```bash
PYTHONPATH=../infra/src uv run python -m unittest discover -s tests -t . -v
```

## Agente general de formularios

`NAVEGADOR_AGENTE=true` enciende `navegador/agente.py`: un agente (browser-use, el mismo pin del servicio `externo`)
que abre la oferta en una pestaña propia del navegador de la cuenta, llena la solicitud sencilla con su criterio y la
envía. Reemplaza los pasos fijos de `solicitudes.py` cuando el backend tiene `POSTULACIONES_AGENTE=true`.

- El backend lo arranca (`application_agent`, con lo que el miembro confirmó de sí mismo) y le pregunta cómo va
  (`application_agent_status`); mientras corre, la cuenta no atiende otra llamada.
- En código queda lo que no se le cree al modelo: solo puede abrir `linkedin.com`; «enviada» es únicamente cuando la
  página muestra la confirmación de LinkedIn (si el agente dice que envió y no se ve, queda «incierta» y no se repite);
  si termina en un inicio de sesión o una verificación, la cuenta se detiene como en cualquier otra llamada.
- Usa el presupuesto diario de postulaciones y la marca permanente por oferta de siempre.
- El navegador se abre con un puerto de depuración en `127.0.0.1` del contenedor, que es por donde entra el agente.

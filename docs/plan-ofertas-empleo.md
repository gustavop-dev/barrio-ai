# Plan: ofertas de empleo en LinkedIn

Un solo lugar para lo que Gustavo pidió el 11/12/2026, lo que ya está construido, lo que falta y el orden de las
fases. Se trabaja en la rama `feat/ofertas-empleo`, en paralelo con la sesión de la PWA (que toca `oficina/`,
`compartido/` y `movil/` y despliega `main` tras cada mezcla). Por eso todo va detrás de un interruptor apagado y nada
se mezcla sin el visto bueno de Gustavo. Hoy hay código de la fase 1a y parte de la 1c, sin commit; no hay nada en producción.

## Objetivo

Que Barrio busque ofertas de empleo en LinkedIn para un miembro, las lea, diga cuáles puede hacer desde Colombia y se
las muestre ordenadas; y, más adelante, que ayude a postularse y a seguir las respuestas. El pedido de Gustavo, tal
cual: «que empiece a buscar ofertas de trabajo, sí o sí full remoto, en inglés, preferiblemente en el exterior pero
desde Colombia, porque algunas piden visa».

## Decisiones de Gustavo (11/12/2026)

| Tema | Decisión |
| --- | --- |
| Qué buscar | Solo full remoto, en inglés, preferiblemente en el exterior pero trabajando desde Colombia (algunas piden visa). |
| Desde dónde | Desde su propio perfil, con sesión, por el servicio navegador, no por las páginas públicas sin sesión: «sería mejor desde mi perfil, así no es tan raro». |
| Premium | Dijo que puede pagar LinkedIn Premium. No se sabe si cambia algo para la automatización; no es requisito. |
| Palabras clave y rol | Se definen después («luego le damos una orientación»). Hoy no hay ninguna `JobSearch` creada. |
| Postulación | Quiere automatizarla también: primero las que se postulan dentro de LinkedIn, después las que redirigen a otras webs. |
| Gmail | Quiere conectarlo para seguir entrevistas y respuestas. |
| Cómo se integra | Rama `feat/ofertas-empleo`, interruptor apagado y nada mezclado sin su visto bueno. |

## Por qué

- Buscar empleo remoto en el exterior es repetitivo: las mismas búsquedas cada día y, en cada oferta, leer si exige
  residir en un país, permiso de trabajo o no patrocina visa. Es lectura y criterio con reglas, lo que una máquina
  puede adelantar y la persona decide.
- La cuenta de Gustavo ya opera por el conector `directo` y el servicio navegador, con topes, paradas y prueba diaria
  ([plan-linkedin-directo.md](plan-linkedin-directo.md)). Las ofertas se apoyan en esa misma vía en vez de abrir otra.
- Buscar desde su perfil, con sesión, es lo que él pidió y lo que menos se diferencia de su uso normal.

## Lo ya construido (fase 1a y parte de la 1c, sin commit)

Todo en `agentes-linkedin/infra/src/team_backend/`. Solo lectura: nada aquí postula, guarda ni escribe a nadie.

- **Modelos y migración `0064_ofertas_de_empleo`.** `JobSearch`: palabras, ubicación opcional (el id numérico de
  LinkedIn y su nombre), activa, última ronda y cuántas encontró; única por cuenta, palabras y ubicación. `JobOffer`:
  una por cuenta e id de LinkedIn, con título, empresa, lugar, enlace, descripción, modalidad (remota, híbrida,
  presencial o desconocida), cómo se postula (dentro de LinkedIn, en otra web o sin saber), plataforma externa, idioma,
  elegibilidad, motivos, regla, qué búsquedas la mostraron y el estado del miembro (nueva, guardada, postulada,
  descartada).
- **Contrato del conector** en `FakeConnector` (`connectors.py`). `search_jobs(keywords, location=None, remote=True,
  days=1, page=1)` devuelve tarjetas con `id`, `title`, `company`, `location`, `url` y `listed_at`. `get_job(job_id)`
  devuelve la oferta entera: lo anterior más `description`, `workplace` y `apply` (`kind` `linkedin` o `external`, y
  `url`); una oferta inexistente es un `ConnectorError` 404. `seed_job` las siembra en las pruebas. Es el contrato que
  deberá cumplir el conector real.
- **Módulo `ofertas.py`.**
  - *Interruptor:* `OFERTAS_ENABLED`, apagado por defecto; apagado, `run` contesta `apagado` y no lee nada.
  - *Ronda* (`run`, una por cuenta): cada búsqueda activa una vez, guarda las ofertas nuevas, lee el detalle de las que
    faltan, las más recientes primero, y aplica `screen` a cada una. Una cuenta en pausa no se lee. Un error del
    conector corta la ronda y lo pendiente espera a la siguiente; solo pausa la cuenta si LinkedIn se queja
    (`exc.pause`), y una llamada que el servicio no dejó salir queda `en_espera`.
  - *Topes propios:* `OFERTAS_READ_CAPS`, por defecto `search=15,detail=40` al día. Cada lectura se cuenta antes de
    salir con la acción de auditoría `jobs.read`, aparte de los topes de la red: buscar ofertas no le quita cupo a
    comentarios, red ni referentes. Un tope agotado deja `estado: tope` y el resto para la ronda siguiente.
  - *Filtro `screen`* (regla `ofertas-v1`, USD 0, sin modelo): presencial o híbrida es `no_apta`; descripción en
    español es `no_apta`. Reglas en contra: solo residentes o ciudadanos de un país, permiso de trabajo, sin
    patrocinio de visa y autorización de seguridad. Reglas a favor: cualquier país, Latinoamérica (o Colombia, Bogotá,
    Medellín) y contratista. Solo en contra es `no_apta`; solo a favor, `apta`; ambas o ninguna, `dudosa`. `reasons`
    guarda las etiquetas de las reglas que saltaron, nunca una frase de la oferta.
  - *Tablero* (`board`): lo que el miembro no ha decidido, las aptas primero.
  - *Plataforma* (`platform`): reconoce por el dominio del enlace Greenhouse, Lever, Ashby, Workday, Workable,
    SmartRecruiters, BambooHR y Teamtailor.
- **Comando `manage.py ofertas`** (sección «Cómo probarlo a mano»).
- **Ronda diaria en el autopiloto** (fase 1c, `autopiloto._job_offers`): encola el trabajo `search_job_offers` una vez
  por día local y por cuenta, desde `OFERTAS_HORA` (por defecto `06:00`, hora del operador) y dentro de la ventana de
  lecturas (`READ_WINDOW`, por defecto 07:00 a 21:00, así que hoy sale desde las 07:00). Solo con el interruptor
  encendido, la cuenta sin pausa y al menos una búsqueda activa. Un intento al día, termine como termine. El trabajo
  está declarado en el grafo (`agentes-linkedin/equipos/grafo.yaml`) y en la actividad de la oficina.
- **Sin conector, no lee:** si el proveedor de la cuenta no tiene `search_jobs` y `get_job` (hoy `directo`), la ronda
  contesta `sin_conector` sin gastar lecturas ni guardar nada.
- **Resumen en Slack** (`ofertas.summary`, `announce`): tras una ronda que leyó al menos una oferta, al canal de
  resúmenes (`SLACK_WEBHOOK_RESUMEN`, o el de alertas si falta), una vez por día local y por cuenta. Trae los conteos y
  hasta 10 ofertas aptas o dudosas, las aptas primero: título, empresa, lugar, cómo se postula, motivos y enlace.
  Nunca la descripción. Lo que escribió la empresa va como texto plano, sin marcas ni enlaces de Slack. Sin webhook o
  sin ofertas leídas no envía nada.
- **Pruebas** en `tests/test_ofertas.py`, con el conector simulado y textos inventados.

Pruebas locales del 11/12/2026, con todo lo anterior: `test_ofertas`, `test_grafo`, `test_grafo_propositos`,
`test_ventana_lectura`, `test_alertas_slack`, `test_canario` y `test_backend` (128 OK); `manage.py check`,
`makemigrations --check` y `scripts/grafo/mermaid.py --check` sin cambios. Antes, solo con la fase 1a:
`test_connectors_fake`, `test_linkedin_directo`, `test_conversaciones` y `test_cambios_linkedin` en verde. La suite
completa no se corrió en local: corre en CI. El envío real a Slack no se probó: las pruebas lo simulan.

## Lo que falta y bloquea

El conector real `directo` (`connectors_directo.py`, `DirectoConnector`) no tiene `search_jobs` ni `get_job`. Nadie ha
observado cómo pide la web de LinkedIn la búsqueda de empleos ni el detalle de una oferta en 2026. Hay que
observarlo en la cuenta de prueba, como en el spike del 13/11/2026: las rutas de las librerías públicas pueden estar
retiradas, como pasó con dos rutas ese día. Hasta entonces, una ronda con una cuenta `directo` contesta
`sin_conector` y no lee nada: encender el interruptor no sirve de nada todavía.

Tampoco está, y no lo está a propósito:

- Ninguna búsqueda definida: faltan las palabras y las ubicaciones.
- La comprobación en la prueba diaria (canario) y en `cambios_linkedin`.
- Ninguna pantalla en la app ni en la PWA, y ningún endpoint.

## Lo que no está demostrado

- **Que el filtro por reglas acierte con ofertas reales.** Solo se probó con textos inventados. Los textos reales
  mezclan idiomas, hablan de varios países y callan lo importante; esperamos muchas «dudosas».
- **Cuántas lecturas reales gasta una ronda.** Los topes de 15 y 40 son una suposición. Una búsqueda por palabras ×
  ubicaciones multiplica rápido las lecturas, y cada oferta nueva pide una lectura de detalle.
- **Cómo reacciona LinkedIn a lecturas de empleos automatizadas en la cuenta principal.** No hay ninguna observación.
- **Si Premium cambia algo** para la automatización. No se sabe; no es requisito.
- **Ninguna herramienta de la fase 5 se ha ejecutado.** Todo lo que se dice de ellas es de lo publicado, no probado.

## Riesgos

- **Términos de LinkedIn:** automatizar sus lecturas y, después, la postulación los incumple, como el resto del
  conector `directo`. Postular es peor que leer: es una escritura a nombre del miembro, visible para la empresa.
- **Más lecturas en la cuenta principal:** las ofertas suman a unas 650 a 880 lecturas diarias que ya hace la cuenta.
  Los topes propios las separan de los de la red, pero LinkedIn ve una sola cuenta.
- **Mantenimiento:** cuando LinkedIn cambie rutas o formas de respuesta habrá que arreglar las dos lecturas. De ahí
  que entren en el canario y en `cambios_linkedin` antes de encender nada.
- **Repositorio público:** `gustavop-dev/barrio-ai` es público. Este plan y el código dejan a la vista cómo se
  automatiza la búsqueda y la postulación. Conviene decidirlo antes del primer PR, igual que con el conector.
- **El texto de una oferta lo escribe un tercero** y puede traer instrucciones dirigidas a un agente. Por eso `screen`
  usa reglas fijas y no modelo, y por eso el agente de navegador de la fase 5 nunca entra a la sesión de LinkedIn ni
  recibe sus credenciales.

## Fases

Cada una depende de la anterior; ninguna se mezcla sin el visto bueno de Gustavo.

| Fase | Qué incluye | De qué depende |
| --- | --- | --- |
| 1a | Modelos, contrato, módulo, comando y pruebas. Hecha. | Nada. |
| 1b | Observación y las dos lecturas en `linkedin_directo`. | Cuenta de prueba y el servicio navegador. |
| 1c | Ronda diaria y resumen en Slack (hechos); búsquedas definidas con Gustavo y medición (faltan). | 1b funcionando y su visto bueno. |
| 2 | Clasificador con modelo para las «dudosas» y encaje con el perfil. | Datos reales de 1c. |
| 3 | Postulación dentro de LinkedIn con aprobación por oferta. | Fase 2 y su banco de respuestas. |
| 4 | Gmail en solo lectura y seguimiento por etapas. | Postulaciones reales de la fase 3. |
| 5 | Postulación en webs externas con un agente de navegador. Sin probar. | Fases 3 y 4. |

### Fase 1b: observar y leer

Observar en la cuenta de prueba, igual que en el spike del 13/11/2026, cómo pide la web de LinkedIn la búsqueda de
empleos (con el filtro remoto, la fecha y la ubicación) y el detalle de una oferta (descripción, modalidad y cómo se
postula). Con eso:

- Rutas y lectura en `linkedin_directo`, y el cliente del servicio navegador. Si alguna va por página, su regla en la
  lista permitida del servicio.
- `search_jobs` y `get_job` en `DirectoConnector`, con las formas del contrato de arriba.
- La comprobación en el canario (`canario.py`) y en `cambios_linkedin.py`, para que un cambio de forma detenga la
  ronda en vez de guardar basura.
- Antes de encender nada: una ronda a mano en la cuenta de prueba y la lectura de lo guardado, para ver cuántas
  lecturas gastó y si el filtro acertó.

### Fase 1c: ronda diaria y búsquedas

- Hecho: la ronda en el autopiloto y el resumen en Slack (arriba, «Lo ya construido»).
- Definir con Gustavo las búsquedas: palabras × ubicaciones. Una oferta remota en LinkedIn va atada a un país, así que
  se busca en Colombia, Latinoamérica, EE. UU., Canadá y Europa, y el filtro descarta lo que no se puede desde aquí.
- Medir cuántas lecturas gasta de verdad y ajustar `OFERTAS_READ_CAPS`.

### Fase 2: clasificador y encaje

Un modelo lee solo las «dudosas» (y el filtro sigue fijo para el resto) y valora el encaje con el perfil del
miembro. Se arma también el banco de respuestas del miembro: las preguntas que los formularios repiten (años de
experiencia, pretensión salarial, disponibilidad, permiso de trabajo) con la respuesta que él dio.

### Fase 3: postular dentro de LinkedIn

Con aprobación por oferta y un tope bajo, de 5 a 10 al día. Es una escritura nueva y variable (cada oferta pregunta
cosas distintas), así que necesita su propia regla en la lista permitida del servicio, y su resultado se confirma con
una lectura posterior, como las demás escrituras del conector.

### Fase 4: Gmail

Gmail en solo lectura. Seguimiento por etapas: postulada, respondieron, entrevista, prueba, oferta o rechazo. Lo que
no empareje con una postulación va a revisión manual; nunca se adivina.

### Fase 5: postular en webs externas (sin probar)

Para las ofertas que redirigen a Greenhouse, Lever o Ashby, un agente de navegador en un navegador aparte, nunca en la
sesión de LinkedIn. Candidato a base: browser-use (Python, MIT). Skyvern queda descartado como base por su licencia
AGPL. Workday y los captchas quedan manuales. Además, las API públicas de ofertas de Greenhouse, Lever y Ashby sirven
como fuente que no gasta lecturas de LinkedIn. **Sin probar: ninguna de estas herramientas se ha ejecutado.**

## Cómo probarlo a mano

Con las búsquedas y la ronda en una cuenta (por su id o por su `external_account_id`):

```
manage.py ofertas agregar <cuenta> "<palabras>" [--ubicacion <id> --nombre <lugar>]
manage.py ofertas busquedas <cuenta>
manage.py ofertas buscar <cuenta>
manage.py ofertas listar <cuenta> [--elegibilidad apta|dudosa|no_apta]
```

- `--ubicacion` es el id numérico de LinkedIn del lugar; `--nombre` solo sirve para mostrarlo.
- `buscar` es la única orden que lee LinkedIn: solo con `OFERTAS_ENABLED=true` y dentro de `OFERTAS_READ_CAPS`
  (por ejemplo `OFERTAS_READ_CAPS='search=15,detail=40'`, que son los valores por defecto). Con el interruptor
  apagado contesta `estado: apagado`. Las otras tres no leen nada.
- Mientras `DirectoConnector` no tenga las dos lecturas, `buscar` solo sirve con el conector simulado de las pruebas;
  en una cuenta `directo` contesta `estado: sin_conector`.
- `OFERTAS_HORA='06:00'` es la hora local desde la que el autopiloto encola la ronda diaria.

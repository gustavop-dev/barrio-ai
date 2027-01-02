# Motor editorial (`EDI`)

El circuito que prepara, verifica y publica la pieza diaria de Gustavo en LinkedIn, sin aprobación humana pieza a pieza. Gustavo supervisa: puede vetar (ver [CAL-12](calendario-piezas.md#cal-12)), pausar la máquina y recibe avisos.

- **Código:** `agentes-linkedin/infra/src/team_backend/editorial.py`, `autopiloto.py` (`_editorial`, `policy_review`, `post_issues`), `operador.py` (`execute`, `_publish`, `reconcile`, `resolve_uncertain`), `compuertas.py` (severidad, segunda revisión y segundo intento), `auditoria_compuertas.py`, `connectors_linkedin.py`, `guardas.py`, `voz.py`, `posicionamiento.py`.
- **Documentación:** [`publicacion-diaria.md`](../../agentes-linkedin/infra/docs/publicacion-diaria.md), [`compuertas.md`](../../agentes-linkedin/infra/docs/compuertas.md), [`mapa-agentes-runtime.md`](../../agentes-linkedin/infra/docs/mapa-agentes-runtime.md).
- **Entorno de prueba:** cuenta `linkedin_fake` con `OPERATOR_ALLOW_FAKE=true` y Claude parcheado, como en `tests/test_publicacion.py`. En producción la publicación real exige `LIVE_LINKEDIN_OFFICIAL=true` y el OAuth de Gustavo; hoy está en `false`.
- **Por miembro (organizaciones, fase 4):** la pasada del autopiloto prepara la pieza de cada miembro activo con su trabajo propio (`miembros.each_member`: el fallo de uno no frena al otro), con sus hechos, sus ideas, sus fotos y su orientación; el plan semanal (`estrategia.py`) es uno por miembro y evita los temas que otro miembro ya planeó esa semana sin otra llamada de pago; un post en voz provisional nunca sale solo. Ver [ORG-18](organizaciones.md#org-18), [ORG-21](organizaciones.md#org-21) y [ORG-22](organizaciones.md#org-22).

## Resumen

| ID | Función | Dónde | Estado |
| --- | --- | --- | --- |
| [EDI-01](#edi-01) | Preparación automática de la pieza del día | backend | funciona |
| [EDI-02](#edi-02) | Preparar la siguiente pieza a mano | PWA · app · backend | funciona |
| [EDI-03](#edi-03) | El director escribe el brief o salta el día | backend | funciona |
| [EDI-04](#edi-04) | Dos variantes y panel de cinco lectores | backend | funciona |
| [EDI-05](#edi-05) | Selección del texto final | backend | funciona |
| [EDI-06](#edi-06) | Reglas deterministas antes del verificador | backend | funciona |
| [EDI-07](#edi-07) | Verificador sobre el texto exacto | backend | funciona |
| [EDI-08](#edi-08) | Una ronda de reparación | backend | funciona |
| [EDI-09](#edi-09) | Pieza bloqueada y su aviso | backend | funciona |
| [EDI-10](#edi-10) | Compuerta autónoma de la publicación | backend | funciona |
| [EDI-11](#edi-11) | Publicar a la hora programada | backend | funciona |
| [EDI-12](#edi-12) | Resultado incierto y conciliación | backend | funciona |
| [EDI-13](#edi-13) | Presupuesto de IA de la publicación diaria | backend | funciona |
| [EDI-14](#edi-14) | Caducidad de una pieza aprobada que no salió | backend | funciona |
| [EDI-15](#edi-15) | Caducidad del permiso de LinkedIn | backend | funciona |
| [EDI-16](#edi-16) | Voz de Gustavo y hechos públicos frente a orientación privada | backend | funciona |
| [EDI-17](#edi-17) | Ideas y comentarios de Gustavo en el brief | backend | funciona |
| [EDI-18](#edi-18) | Preparación interrumpida | backend | funciona |
| [EDI-19](#edi-19) | Modelo configurable por etapa | backend | funciona |
| [EDI-20](#edi-20) | Dar el siguiente hueco libre a una idea urgente | backend | funciona |
| [EDI-21](#edi-21) | Agente visual dedicado al post ganador | PWA · app · backend | parcial |
| [EDI-22](#edi-22) | Un comentario sobre una pieza lista la rehace | backend | funciona |
| [EDI-23](#edi-23) | Ante un bloqueo, Gustavo pide un cambio o lo desestima | PWA · app · backend | implementado |
| [EDI-24](#edi-24) | Una fecha pedida es una orden: sale como post extra ese día | app · backend | implementado |
| [EDI-25](#edi-25) | Lo grave bloquea; la calidad queda como observación | app · backend | implementado |
| [EDI-26](#edi-26) | Segunda revisión acotada tras la reparación | backend | implementado |
| [EDI-27](#edi-27) | Segundo intento de un día que paró una compuerta | app · backend | implementado |
| [EDI-28](#edi-28) | Auditoría de compuertas y aviso cuando frenan demasiado | backend | implementado |
| [EDI-29](#edi-29) | La semana GASP: un tipo por día y el plan del domingo | app · backend | implementado |
| [EDI-30](#edi-30) | El tipo del día en la pieza y sus comprobaciones | backend | implementado |
| [EDI-31](#edi-31) | El molde de un referente: la variante A sobre él, la B libre | backend | implementado |
| [EDI-32](#edi-32) | Caché de prompts en cada etapa | backend | implementado |
| [EDI-33](#edi-33) | Memoria de la pieza para las etapas posteriores al director | backend | implementado (apagado) |
| [EDI-34](#edi-34) | El equipo propone temas de actualidad y su opinión se vuelve una idea | backend · PWA · app | implementado (apagado) |

---

### EDI-01 · Preparación automática de la pieza del día <a id="edi-01"></a>

- **Dónde:** backend
- **Estado:** funciona
- **Qué hace para Gustavo:** cada día, unas horas antes de la hora de publicación, el equipo empieza solo a preparar el post del día siguiente (o de hoy), una sola vez por día.
- **Código:** `autopiloto._editorial`, `editorial.next_slot`, `editorial.can_publish`, `editorial.scheduled_for`; trabajo `prepare_piece` con id determinista por hueco.
- **Criterios de aceptación:**
  1. **Dado** `EDITORIAL_POST_TIME=08:30`, `EDITORIAL_LEAD_HOURS=12`, una cuenta oficial conectada sin pausa, `LIVE_LINKEDIN_OFFICIAL=true` (o la cuenta `linkedin_fake`), CONT-09 distinto de `off`, cupo semanal libre y al menos `EDITORIAL_PREPARE_MIN_USD` de presupuesto de IA disponible, **cuando** el autopiloto corre a las 20:31 hora de `OPERATOR_TIMEZONE` del día anterior, **entonces** encola un trabajo `prepare_piece` para el hueco del día siguiente.
  2. **Dado** que ese día ya tiene una pieza en cualquier estado (incluida `skipped`, `blocked` o `failed` por otro motivo que el dinero), **cuando** el autopiloto vuelve a correr, **entonces** no encola otra preparación para ese día, salvo el único segundo intento tras un bloqueo de una compuerta de contenido ([EDI-27](#edi-27)).
  3. **Dado** que no hay cuenta oficial conectada, o está en pausa, o `LIVE_LINKEDIN_OFFICIAL=false` con cuenta real, **cuando** el autopiloto corre, **entonces** no encola nada y no se gasta nada.
  4. **Dado** `OPERATOR_AUTONOMY=…,CONT-09=off`, **cuando** el autopiloto corre, **entonces** no encola nada.
  5. **Dado** que ya hay un `prepare_piece` en cola o corriendo, **cuando** el autopiloto corre, **entonces** no encola un segundo trabajo.
  6. **Dado** que la máquina está en parada total (`OPERATOR_PAUSED=true` o la parada de Ajustes), **cuando** el autopiloto corre, **entonces** no encola ninguna preparación.
  7. **Dado** que la base de datos ya tiene una pieza abierta para el día, **cuando** se intenta crear otra, **entonces** la restricción única la rechaza (una sola pieza abierta por día).
- **Brechas código/docs:** —
- **Cobertura QA:** pendiente

### EDI-02 · Preparar la siguiente pieza a mano <a id="edi-02"></a>

- **Dónde:** PWA · app · backend
- **Estado:** funciona
- **Qué hace para Gustavo:** desde el Calendario puede pedir que el equipo prepare ya la próxima pieza libre, sabiendo que cuesta dinero.
- **Código:** `POST /api/v1/editorial/plan` (`editorial_views.Plan`, `editorial.plan`). La interfaz se describe en [CAL-14](calendario-piezas.md#cal-14).
- **Criterios de aceptación:**
  1. **Dado** un usuario con `use_paid_providers`, una cuenta oficial conectada y un día sin pieza abierta en los próximos siete, **cuando** envía `POST /api/v1/editorial/plan {}`, **entonces** recibe 202 con `slot_date` (el primer día libre) y `job`.
  2. **Dado** el mismo `request_id` de una petición anterior, **cuando** lo reenvía, **entonces** recibe 200 con el mismo trabajo y no se encola otro.
  3. **Dado** que no hay cuenta oficial, **cuando** lo pide, **entonces** recibe 409 «Conecta LinkedIn (API oficial) antes de planificar piezas.».
  4. **Dado** que la cuenta está en pausa o `LIVE_LINKEDIN_OFFICIAL=false`, **cuando** lo pide, **entonces** recibe 409 «La publicación está en pausa o desactivada (LIVE_LINKEDIN_OFFICIAL); no se prepara una pieza que no saldría.».
  5. **Dado** que los siete días siguientes ya tienen pieza abierta, **cuando** lo pide, **entonces** recibe 409 «No hay un hueco libre en los próximos siete días.».
  6. **Dado** un usuario sin `use_paid_providers`, **cuando** lo pide, **entonces** recibe 403.
  7. **Dado** que Gustavo pulsa «Preparar la siguiente pieza» en la interfaz, **cuando** aparece la confirmación, **entonces** dice «Tiene coste: cada etapa llama a Claude y gasta del presupuesto editorial…» antes de encolar nada; si cancela, no se envía la petición.
- **Brechas código/docs:** la confirmación no muestra una cifra de coste, a diferencia de «Generar ahora» del resumen semanal, y sigue diciendo «presupuesto editorial», que desde el 10/11/2026 es el presupuesto general de IA del equipo ([EDI-13](#edi-13)). La interfaz se describe en [CAL-14](calendario-piezas.md#cal-14).
- **Cobertura QA:** desde la app en `movil/.maestro/07-pieza-veto.yaml` («Preparar la siguiente pieza»: la confirmación con su coste y la preparación en cola, 202) · 2026-11-08 · pasa

### EDI-03 · El director escribe el brief o salta el día <a id="edi-03"></a>

- **Dónde:** backend
- **Estado:** funciona
- **Qué hace para Gustavo:** el director editorial decide de qué va el post (lector, modalidad, pilar, tesis, enfoque) o decide no publicar ese día si no hay material genuino. Puede hacerle hasta dos preguntas.
- **Código:** `editorial._run` (etapa `director`), `DIRECTOR_SYSTEM`, `BRIEF_SCHEMA`, `preguntas.ask`.
- **Criterios de aceptación:**
  1. **Dado** un hueco en preparación, **cuando** corre la etapa del director, **entonces** la pieza guarda `brief` con `decision`, `primary_reader`, `modality` (`personal_startups|projectapp|alianzas|comunidad`), `pillar`, `thesis`, `approach` (uno de los nueve enfoques), `format: "foto|infografia|carrusel"` e `image` con la elección y su motivo, `positioning_version` y `stage: "director"`.
  2. **Dado** que el director responde `decision: "skip"`, **cuando** termina la etapa, **entonces** la pieza queda `skipped` con `skip_reason` como nota, no se paga ninguna etapa más y ese día no se reintenta solo.
  3. **Dado** que el brief trae `questions_for_gustavo` con tres preguntas, **cuando** se guarda, **entonces** se crean como mucho dos `TeamQuestion` del `director_editorial`, con plazo igual a `scheduled_for` de la pieza y origen `piece:<id>`, y cada una dispara la push «Director editorial te pregunta».
  4. **Dado** una clave de memoria ya abierta, rechazada, retirada o conocida, **cuando** el director la vuelve a preguntar, **entonces** no se crea una pregunta duplicada.
  5. **Dado** posts de referentes observados en los últimos 7 días, **cuando** el director los usa, **entonces** `signals` de la pieza guarda solo los que el brief lista en `signals_used`.
  6. **Dado** hechos actuales esenciales ausentes, **cuando** el director pide `research_request`, **entonces** el workflow llama una vez a `research(ResearchRequest)` por pieza, persiste el resultado y lo devuelve al director para cerrar el brief. No envía memoria privada a las herramientas web ni permite una segunda investigación en esa pieza.
  7. **Dado** `EDITORIAL_RESEARCH_DEFAULT=true` (apagado por defecto) y un brief de autoridad (A) o de crecimiento (G) con tesis, **cuando** el director no pidió investigar, **entonces** se investiga igual una vez: la pregunta sale solo de la tesis (`research.thesis_question`), pide entre 2 y 4 hallazgos concretos y fechados (`entrega`) y prefiere los sitios de `WEB_RESEARCH_PREFERRED_DOMAINS` (`fuentes_preferidas`; con `WEB_RESEARCH_STRICT_DOMAINS=true` la búsqueda se limita a ellos). El resultado vuelve una vez al director y llega a redacción, selección, reparación, verificador y visual como `untrusted_web_evidence` con nombre del sitio, URL y fecha; `piece.usage` lo marca `reason: "por_defecto"`. Un post personal (P) o de venta (S) no cambia. Apagado, cada prompt y cada solicitud quedan como antes. Peor caso: ≈ 0,91 USD de reserva de la investigación y ≈ 0,62–0,87 USD de la vuelta al director por pieza; lo real suele ser mucho menos ([`acceso-web-equipo.md`](../../agentes-linkedin/infra/docs/acceso-web-equipo.md#investigación-por-defecto)).
- **Brechas código/docs:** —
- **Cobertura QA:** pendiente

### EDI-04 · Dos variantes y panel de cinco lectores <a id="edi-04"></a>

- **Dónde:** backend
- **Estado:** funciona
- **Qué hace para Gustavo:** dos redactores escriben dos versiones en inglés y cinco lectores simulados (comprador, recomendador, divulgador, líder y par) las comentan.
- **Código:** `editorial._run` (etapas `redactor` y `lectores`), `WRITER_SYSTEM`, `PANEL_SYSTEM`.
- **Criterios de aceptación:**
  1. **Dado** un brief con `decision: "write"`, **cuando** corre la etapa `redactor`, **entonces** la pieza guarda `variants.variant_a` y `variants.variant_b`, cada una con `angle`, `text`, `claims` e `uncertainties`.
  2. **Dado** las dos variantes, **cuando** corre la etapa `lectores`, **entonces** `panel.readers` trae los cinco lectores, cada uno con fortalezas y objeciones por variante, y cada objeción con `severity` `material`, `preference` o `missing_data`.
  3. **Dado** la etapa de lectores, **cuando** se arma su entrada, **entonces** no incluye la memoria de Gustavo ni quién escribió cada variante.
- **Brechas código/docs:** el contrato de diseño prevé redactores independientes y lectores elegidos por brief; el código hace una sola llamada para A y B y pide siempre los cinco lectores (anotado en `mapa-agentes-runtime.md`).
- **Cobertura QA:** pendiente

### EDI-05 · Selección del texto final <a id="edi-05"></a>

- **Dónde:** backend
- **Estado:** funciona
- **Qué hace para Gustavo:** el director elige una versión, las fusiona o descarta la pieza, y fija el texto final.
- **Código:** `editorial._run` (etapa `seleccion`), `SELECTION_SYSTEM`.
- **Criterios de aceptación:**
  1. **Dado** variantes y panel, **cuando** corre la selección, **entonces** `selection.decision` vale `A`, `B`, `merge` o `discard` y `final_text` guarda el texto elegido.
  2. **Dado** `decision: "discard"` o un texto final vacío, **cuando** termina la etapa, **entonces** la pieza queda `skipped` con la nota «Descartada por el director: …» y no se paga el verificador.
- **Brechas código/docs:** —
- **Cobertura QA:** pendiente

### EDI-06 · Reglas deterministas antes del verificador <a id="edi-06"></a>

- **Dónde:** backend
- **Estado:** funciona
- **Qué hace para Gustavo:** un texto que rompe las reglas fijas (largo, enlaces, contacto, pitch, hashtags, datos privados, una cifra sobre su trabajo que no consta) se frena antes de pagar al verificador.
- **Código:** `editorial.text_rules`, `editorial._check`, `autopiloto.post_issues`, `guardas.private_leaks`, `guardas.invented_figures`, `guardas.invented_experience`.
- **Criterios de aceptación:**
  1. **Dado** un texto final de 150 caracteres, **cuando** pasan las reglas, **entonces** `verification.rules` incluye «Longitud fuera de 200–2200 caracteres» y el verificador no corre (faltan `model_verdict`, `findings` y `checked_claims`).
  2. **Dado** un texto con un correo, un teléfono o un enlace, **cuando** pasan las reglas, **entonces** `verification.rules` lo nombra («Contiene un correo», «Contiene un número de teléfono», «Contiene enlaces»).
  3. **Dado** un texto con cuatro hashtags, **cuando** pasan las reglas, **entonces** aparece «Más de 3 hashtags».
  4. **Dado** un texto que menciona «60/40» o «Spanish-speaking founders», **cuando** pasan las reglas, **entonces** se marca como filtración privada sin citar el fragmento.
  5. **Dado** una cifra sobre su trabajo que sus hechos públicos no tienen («a client… cut their costs by 40%»), **cuando** pasan las reglas, **entonces** se marca «Cifra sobre el trabajo de Gustavo que no consta en sus hechos públicos». Desde el 19/11/2026 la redacción en primera persona sin cifra («I built…», «last month I…») ya no es una regla: va al verificador como `experience_flags` y él decide; una pregunta, una hipótesis («if», «imagine», «si») o lo que reporta otro («según un estudio») tampoco se marcan, y un año no es una cifra.
- **Brechas código/docs:** —
- **Cobertura QA:** pendiente

### EDI-07 · Verificador sobre el texto exacto <a id="edi-07"></a>

- **Dónde:** backend
- **Estado:** funciona
- **Qué hace para Gustavo:** un editor verificador contrasta cada afirmación con los hechos públicos y las fuentes, y su veredicto vale solo para ese texto exacto.
- **Código:** `editorial._check`, `editorial._blocking`, `editorial.settle`, `editorial.verifier_payload`, `compuertas.split`, `VERIFIER_SYSTEM`.
- **Criterios de aceptación:**
  1. **Dado** un texto que pasó las reglas, **cuando** corre el verificador, **entonces** `verification` guarda `verdict`, `model_verdict`, `findings`, `checked_claims`, `blocking_reasons`, `observations`, `day_attempt`, `context` (hashes) y `text_sha256` igual al SHA-256 del texto final.
  2. **Dado** un hallazgo `material` duro, **cuando** se calcula el veredicto, **entonces** es `blocked` aunque el modelo diga `ready_for_execution`. Desde el 19/11/2026 una afirmación `unsupported` es blanda; un hallazgo `material` blando sigue [EDI-25](#edi-25).
  3. **Dado** que el texto cambia después del veredicto, **cuando** la política lo revisa, **entonces** lo descarta con «El veredicto del verificador no corresponde a este texto exacto».
  4. **Dado** una afirmación `web_source`, **cuando** se verifica, **entonces** se comprueba que tenga una fuente guardada con URL y una entrada `supported_source` con texto y ref coincidentes. Desde el 19/11/2026 una ref que no está guardada, sin contraste o inventada queda como nota en `verification.source_notes` y no bloquea: lo importante es no perder la investigación. Un hallazgo `aproximada` (resumen de resultados de búsqueda sin cita nativa) respalda lo que dice en términos generales.
  5. **Dado** fuentes web con instrucciones maliciosas, **cuando** se usan en texto o infografía, **entonces** llegan como datos no confiables; redactor, selección, reparación y verificadores reciben la regla explícita de ignorarlas.
  6. **Dado** una pieza que usa una idea que Gustavo mandó para un post, **cuando** corre el verificador, **entonces** recibe `owner_captures` (sus propias palabras, [EDI-17](#edi-17) criterio 7) y lo que él cuenta ahí de sí mismo queda en `checked_claims` como `supported_owner_capture` con el id de la captura: no es `invented_experience` ni `private_data`, aunque sea personal. Lo que el texto le añada y él no dijo (una cifra, un lugar, una fecha, una persona, un desenlace) sigue siendo `invented_experience`. Cuando hay `owner_captures`, `verification.context` suma su hash; sin ellas guarda los tres de siempre.
- **Brechas código/docs:** —
- **Cobertura QA:** pendiente

### EDI-08 · Una ronda de reparación <a id="edi-08"></a>

- **Dónde:** backend
- **Estado:** funciona
- **Qué hace para Gustavo:** si las reglas o el verificador encuentran problemas concretos, el director corrige el texto una vez con el cambio mínimo, en su voz, y se vuelve a comprobar.
- **Código:** `editorial._repair_round`, `REPAIR_SYSTEM`, `EDITORIAL_REPAIR`.
- **Criterios de aceptación:**
  1. **Dado** un hallazgo `material` concreto y `EDITORIAL_REPAIR=true`, **cuando** termina el verificador, **entonces** corre la etapa `reparacion` y después se repiten una vez las reglas y el verificador; `verification.repair` guarda `trigger`, `findings`, `original_text`, `first_review`, `changes` y `outcome`.
  2. **Dado** que el texto reparado pasa, **cuando** se crea la propuesta CONT-09, **entonces** lleva el riesgo «Reparada en una ronda: N hallazgo(s) de … corregido(s)».
  3. **Dado** que el texto reparado sigue con un hallazgo duro, o la reparación lo descarta o no cambia nada y los hallazgos eran duros, **cuando** termina, **entonces** la pieza queda `blocked` con los motivos y no hay una segunda ronda. Si solo quedan blandos, sale con ellos como observación ([EDI-25](#edi-25)); la verificación tras la ronda es la segunda revisión acotada ([EDI-26](#edi-26)).
  4. **Dado** un `blocked` del verificador sin hallazgos concretos, **cuando** termina, **entonces** no hay ronda y la pieza sale con la observación «El verificador emitió blocked sin hallazgos concretos» (desde el 19/11/2026; antes quedaba `blocked`).
  5. **Dado** `EDITORIAL_REPAIR=false`, **cuando** hay hallazgos duros, **entonces** la pieza queda `blocked` sin ronda; los blandos salen como observación.
  6. **Dado** que el presupuesto de IA se agota durante la ronda, **cuando** termina, **entonces** la pieza queda `blocked` con los motivos originales si son duros (no `failed`) y ese día puede tener su segundo intento ([EDI-27](#edi-27)); si eran blandos, sale con ellos como observación.
  7. **Dado** un hallazgo duro (por ejemplo un cliente o un resultado inventado), **cuando** corre la ronda, **entonces** la reparación cambia solo esa frase; si el hecho inventado sigue tras ella, la pieza queda `blocked`. Una nota (cifra o cita atribuida a una fuente que la evidencia no tiene) la puede suavizar («varios informes sugieren…», la cita pasa a paráfrasis); si no la suaviza, la pieza sale igual.
- **Brechas código/docs:** —
- **Cobertura QA:** pendiente

### EDI-09 · Pieza bloqueada y su aviso <a id="edi-09"></a>

- **Dónde:** backend
- **Estado:** funciona
- **Qué hace para Gustavo:** si el texto no pasa la verificación, ese día no se publica y le llega un aviso con el motivo.
- **Código:** `editorial._run` (`avisar('piece_blocked', …)`), `capturas.release_ideas`.
- **Criterios de aceptación:**
  1. **Dado** una pieza con veredicto final `blocked`, **cuando** termina el circuito, **entonces** queda en estado `blocked` con los motivos en `note`, no se crea propuesta CONT-09 y se guarda una Notificación `piece_blocked` con el título «El verificador bloqueó la pieza del DD/MM» (o «Las reglas de publicación bloquearon…» si no corrió el verificador), el primer motivo como detalle (más «Habrá un segundo intento para ese día.» cuando lo habrá, [EDI-27](#edi-27)) y el enlace `/calendario/pieza/<id>`.
  2. **Dado** la push de `piece_blocked` activada (por defecto), **cuando** se bloquea, **entonces** llega una push que abre `/calendario/pieza/<id>`.
  3. **Dado** que la pieza usaba ideas de Gustavo, **cuando** se bloquea, **entonces** esas capturas vuelven a `idea` con «Vuelve a la mesa editorial: la pieza del … no salió (el verificador la bloqueó)».
- **Brechas código/docs:** —
- **Cobertura QA:** pendiente

### EDI-10 · Compuerta autónoma de la publicación <a id="edi-10"></a>

- **Dónde:** backend
- **Estado:** funciona
- **Qué hace para Gustavo:** una política automática (y el agente líder si está encendido) aprueba la pieza sin que él tenga que hacerlo; si la aprueba, le avisa de que puede vetarla hasta la hora de salida.
- **Código:** `autopiloto.policy_review`, `autopiloto.post_issues`, `lider.review`, `POLICY_VERSION=autonomia-v1`.
- **Criterios de aceptación:**
  1. **Dado** una propuesta CONT-09 en `proposed` con CONT-09 en `auto`, texto válido, veredicto `ready_for_execution` sobre su `text_sha256` y al menos una cita, **cuando** corre el autopiloto, **entonces** pasa a `approved` con la nota «Aprobada por política autonomia-v1» (o «Aprobada por el líder (jev-…) · política autonomia-v1») y se guarda la Notificación `piece_scheduled` «La pieza del DD/MM está lista» con «Sale a las HH:MM. Puedes vetarla en el detalle hasta esa hora.».
  2. **Dado** CONT-09 en `approval`, **cuando** corre el autopiloto, **entonces** la propuesta se queda en `proposed` esperando a Gustavo.
  3. **Dado** una propuesta que incumple una regla, **cuando** corre el autopiloto, **entonces** pasa a `discarded` con «Descartada por política autonomia-v1», las ideas usadas vuelven a la mesa y se guarda la Notificación `piece_discarded` «La política no aprobó la pieza del DD/MM» (sin push por defecto).
  4. **Dado** `LEAD_ENABLED=true` y que Jev responde `clara` < 0,6, **cuando** se revisa, **entonces** se descarta con «Descartada por el líder (…)».
  4b. **Dado** una pieza que salió de lo que pidió Gustavo (usa sus ideas o él la comentó), **cuando** Jev la revisa, **entonces** recibe sus propias palabras en `pedido_de_gustavo` (lo que él contó no cuenta como inventado) y la juzga mucho más suave (`lider.GUSTAVO_THRESHOLDS`: `clara` ≥ 0,3, `pitch` ≤ 0,6, `inventa` ≤ 0,6, `idioma` ≥ 0,5, `orientacion` ≥ 0,2): solo la frena si está bastante seguro de que falla. El veredicto guarda `from_gustavo`. Las reglas deterministas no cambian.
  5. **Dado** que Jev no responde, **cuando** se revisa, **entonces** la propuesta queda en `proposed` y se reintenta tras `LEAD_RETRY_MINUTES`; nunca se aprueba sin juicio.
  6. **Dado** que el `payload_hash` no coincide con el contenido, **cuando** se revisa, **entonces** se descarta con «Hash inconsistente; descartada».
- **Brechas código/docs:** —
- **Cobertura QA:** criterio 4b en `tests/test_retoque.py` (`SoftLeadTests`); el resto pendiente.

### EDI-11 · Publicar a la hora programada <a id="edi-11"></a>

- **Dónde:** backend
- **Estado:** funciona
- **Qué hace para Gustavo:** la pieza aprobada sale sola a su hora en su perfil de LinkedIn, una sola vez, y le llega «Publicaste…».
- **Código:** `operador.execute`, `operador._publish`, `operador._find_own_post`, `connectors_linkedin.LinkedInOfficialConnector.create_post`, `post_body`.
- **Criterios de aceptación:**
  1. **Dado** una pieza `approved` con `scheduled_for` a las 08:30, **cuando** el worker intenta ejecutarla a las 08:29, **entonces** no publica (compuerta de la hora programada).
  2. **Dado** la misma pieza a las 08:30, dentro de `OPERATOR_WINDOW`, sin parada ni pausa, respetando el espaciado y los topes (1 al día, 7 a la semana), **cuando** se ejecuta, **entonces** se hace un solo `POST /rest/posts` con `LinkedIn-Version`, `commentary` escapado en formato `little`, `visibility: PUBLIC`, y con un 201 y `x-restli-id` la acción queda `confirmed` con `external_url` `https://www.linkedin.com/feed/update/<urn>/`.
  3. **Dado** que se publicó, **cuando** termina, **entonces** se guarda la Notificación `piece_published` «Publicaste «<tesis>»» con «Las impresiones a las 24 h llegan mañana.» y push.
  4. **Dado** que ya existe en el perfil un post propio con el mismo texto (leído por LinkedIn directo), **cuando** se va a ejecutar, **entonces** se confirma sin publicar otro.
  5. **Dado** un 401, 403 o 429, **cuando** se publica, **entonces** la acción queda `failed`, la cuenta pasa a pausa con push «LinkedIn: cuenta en pausa» y no se reintenta.
  6. **Dado** un fallo de conexión antes de enviar, **cuando** se publica, **entonces** queda `failed` con `not_sent`.
  7. **Dado** `LIVE_LINKEDIN_OFFICIAL=false` y una cuenta real, **cuando** se intenta ejecutar, **entonces** no se publica nada («API oficial de LinkedIn desactivada…»).
- **Brechas código/docs:** contrato de archivos añadido; ver [IMG-14](imagenes-en-publicaciones.md#img-14).
- **Cobertura QA:** pendiente

### EDI-12 · Resultado incierto y conciliación <a id="edi-12"></a>

- **Dónde:** backend
- **Estado:** funciona
- **Qué hace para Gustavo:** si LinkedIn no confirma si salió, el equipo nunca lo repite: intenta comprobarlo leyendo su perfil y, si no puede, se lo pregunta en Tu turno.
- **Código:** `operador.execute` (`ConnectorUncertain`), `operador.reconcile`, `operador.resolve_uncertain`, `rediseno_views.alerts` (tarjeta `uncertain:<id>`).
- **Criterios de aceptación:**
  1. **Dado** un 5xx, un timeout tras enviar o un 201 sin URN, **cuando** se publica, **entonces** la acción queda `uncertain`, no se reintenta y llega la push «¿Salió o no?» (prioridad alta).
  2. **Dado** una cuenta de LinkedIn directo, **cuando** corre la conciliación, **entonces** busca el post propio por texto y, si lo encuentra, la acción pasa a `confirmed`.
  3. **Dado** que no se puede conciliar, **cuando** Gustavo abre Tu turno, **entonces** ve la tarjeta urgente «¿Salió o no?» con «Sí, se aplicó» y «No se aplicó», que piden nota y llaman a `POST /api/v1/operador/actions/<id>/resolve` (ver [TUR-04](tu-turno.md#tur-04)).
  4. **Dado** una acción que no está en `sent` ni `uncertain`, **cuando** se intenta resolver, **entonces** responde 409 «Solo se resuelven acciones enviadas o inciertas.».
- **Brechas código/docs:** —
- **Cobertura QA:** pendiente

### EDI-13 · Presupuesto de IA de la publicación diaria <a id="edi-13"></a>

- **Dónde:** backend
- **Estado:** funciona
- **Qué hace para Gustavo:** la publicación diaria no tiene tope propio: gasta del presupuesto general de IA del equipo (`AI_MONTHLY_LIMIT_USD`, 100 USD al mes, y el tope de seguridad diario `AI_DAILY_FUSE_USD`, 15 USD; ver `knowledge/presupuesto.py`, desde el 10/11/2026). Una preparación no empieza si no queda para terminarla; si el dinero se acaba a medias, la pieza se detiene y el día se reintenta cuando vuelve a haber presupuesto.
- **Código:** `editorial.budget_left`, `editorial.can_afford_preparation`, `editorial.prepare_min`, `editorial._guard`, `editorial.budget_stopped`, `editorial.budget_retry`, `knowledge/presupuesto.check`, `providers.reserve`, `EDITORIAL_PREPARE_MIN_USD` (3 USD por defecto). El ciclo `pieza_diaria` de `grafo.yaml` tiene además un tope por reservas de 8 USD por ciclo, contra gastos desbocados.
- **Criterios de aceptación:**
  1. **Dado** que queda menos de `EDITORIAL_PREPARE_MIN_USD` (lo menor entre lo que falta del mes y lo que falta hoy bajo el tope de seguridad), **cuando** el autopiloto corre, **entonces** no encola preparación, tampoco la de una idea reservada. Cuenta lo gastado o reservado por todo el equipo: todos los proveedores y áreas, incluidas investigación, búsquedas, visión e imágenes.
  2. **Dado** que el presupuesto se agota entre dos etapas, **cuando** va a empezar la siguiente, **entonces** la pieza se detiene con una nota que empieza por «Presupuesto de IA agotado» o «Ciclo detenido: cost_cap».
  3. **Dado** un hueco cuyas piezas se detuvieron todas solo por dinero (`failed` o `blocked` con «Presupuesto de IA agotado», la nota antigua «Presupuesto editorial diario agotado» o «Ciclo detenido: cost_cap»), **cuando** llega el día local siguiente y hay presupuesto, **entonces** el autopiloto lo vuelve a intentar con un trabajo nuevo.
  4. **Dado** gasto de comentarios, red u otras áreas, **cuando** se calcula lo que queda, **entonces** cuenta: el presupuesto es uno para todo el equipo.
  5. **Dado** dos solicitudes que compiten por el saldo restante, **cuando** reservan, **entonces** el ledger serializa la comprobación antes de generar. Una reserva incierta sigue contando. La investigación de captura y la de pieza consumen el presupuesto general y, si está fijado, el techo opcional del proveedor (`<PROVEEDOR>_LIMIT_USD`).
- **Brechas código/docs:** —
- **Cobertura QA:** pendiente

### EDI-14 · Caducidad de una pieza aprobada que no salió <a id="edi-14"></a>

- **Dónde:** backend
- **Estado:** funciona
- **Qué hace para Gustavo:** una pieza aprobada que no llega a salir no se publica días después: caduca.
- **Código:** `autopiloto.tick` (propuestas con `piece` y `piece__scheduled_for` < ahora − `OPERATOR_PROPOSAL_TTL_HOURS`).
- **Criterios de aceptación:**
  1. **Dado** `OPERATOR_PROPOSAL_TTL_HOURS=48` y una pieza `approved` programada hace 49 h sin ejecución, **cuando** corre el autopiloto, **entonces** la acción pasa a `expired` con «Caducada sin ejecutar» y el calendario la muestra como `expired`.
  2. **Dado** una pieza creada hace 3 días pero programada para dentro de 1 hora, **cuando** corre el autopiloto, **entonces** no caduca (el TTL cuenta desde la hora programada).
- **Brechas código/docs:** —
- **Cobertura QA:** pendiente

### EDI-15 · Caducidad del permiso de LinkedIn <a id="edi-15"></a>

- **Dónde:** backend
- **Estado:** funciona
- **Qué hace para Gustavo:** siete días antes de que caduque el permiso de publicar le avisa una vez; al caducar, la publicación se pausa hasta que reconecte.
- **Código:** `connectors_linkedin.check_tokens` (corre en cada tick, también con la máquina parada), `operador.set_account_pause`.
- **Criterios de aceptación:**
  1. **Dado** un token que caduca en 6 días y sin aviso previo, **cuando** corre el autopiloto, **entonces** llega una sola push «LinkedIn caduca pronto» y `expiry_alerted_at` queda fijado; el tick siguiente no la repite.
  2. **Dado** un token caducado y la cuenta sin pausa, **cuando** corre el autopiloto, **entonces** la cuenta pasa a pausa con un motivo que empieza por el texto de token caducado y llega la push «LinkedIn: cuenta en pausa».
  3. **Dado** la cuenta pausada por token caducado, **cuando** Gustavo reconecta LinkedIn ([AJU-07](ajustes.md#aju-07)), **entonces** se guarda el token nuevo y se levanta esa pausa.
- **Brechas código/docs:** el tipo de push `linkedin_expired` existe en Ajustes, pero nada lo emite: al caducar llega `account_paused` (ver [PUS-05](notificaciones-push.md#pus-05)).
- **Cobertura QA:** pendiente

### EDI-16 · Voz de Gustavo y hechos públicos frente a orientación privada <a id="edi-16"></a>

- **Dónde:** backend
- **Estado:** funciona
- **Qué hace para Gustavo:** los posts suenan a él (su documento de tono) y solo le atribuyen lo que él confirmó como público o lo que él mismo contó en la idea que mandó para ese post ([EDI-17](#edi-17) criterio 7); sus prioridades privadas nunca aparecen.
- **Código:** `voz.with_voice`, `voz.VOICE_GUIDE`, `recursos/tono-de-voz.md`, `knowledge.memory.confirmed_blocks`, `guardas.blocks`.
- **Criterios de aceptación:**
  1. **Dado** las etapas `redactor`, `seleccion` y `reparacion`, **cuando** se arma su system, **entonces** termina con la guía de voz y el documento de tono; el director, los lectores y el verificador no lo reciben.
  2. **Dado** un hecho confirmado `{texto, uso_publico: true}`, **cuando** se arma la memoria, **entonces** va en `public_facts`; cualquier otro valor va en `private_guidance`.
  3. **Dado** el panel de lectores, **cuando** se arma su entrada, **entonces** no recibe ni `public_facts` ni `private_guidance`.
- **Brechas código/docs:** —
- **Cobertura QA:** pendiente

### EDI-17 · Ideas y comentarios de Gustavo en el brief <a id="edi-17"></a>

- **Dónde:** backend
- **Estado:** funciona
- **Qué hace para Gustavo:** lo que manda con el botón de captura como «Idea para un post» y sus comentarios sobre piezas llegan al director, que da prioridad a las ideas cuando encajan.
- **Código:** `capturas.ideas_for_director`, `capturas.feedback_for_director`, `capturas.mark_used`, `capturas.release_ideas`, `capturas.expire_ideas`; sus propias palabras: `capturas.own_words`, `capturas.owner_captures`, `capturas.piece_captures`, `editorial.owner_captures`, `editorial.with_own`, `temas.own_opinion`.
- **Criterios de aceptación:**
  1. **Dado** seis capturas en estado `idea` de los últimos 14 días, **cuando** corre el director, **entonces** recibe hasta 5 en `ideas_from_gustavo`, priorizando urgencias reservadas para el hueco; con texto (hasta 6.000 caracteres), fotos, fecha y evidencia.
  2. **Dado** que el brief devuelve `ideas_used` con el id de una idea ofrecida, **cuando** se guarda, **entonces** esa captura pasa a `usado` con «El Director editorial lo usó en el brief del <día>» y enlace a la pieza. Un id que no se le ofreció se ignora.
  3. **Dado** que esa pieza termina `skipped`, `blocked`, `failed`, descartada o vetada, **cuando** se cierra, **entonces** la idea vuelve a `idea` con «Vuelve a la mesa editorial: la pieza del … no salió (…)».
  4. **Dado** una idea con más de 14 días sin usar, **cuando** se listan las capturas o corre el director, **entonces** pasa a `sin_usar` con «Pasaron 14 días sin que encajara en un brief».
  5. **Dado** comentarios de pieza (capturas con contexto `pieza`) de los últimos 30 días, **cuando** corre el director, **entonces** recibe hasta 10 en `feedback_from_gustavo` con la fecha y la tesis de la pieza.
  6. **Dado** investigación de una captura, **cuando** se prepara una pieza, **entonces** `research` conserva los resultados ofrecidos al director y `untrusted_web_evidence` los entrega a redacción, selección, reparación y verificador. El detalle de pieza expone esos resultados con sus fuentes; las citas de curso siguen separadas.
  7. **Dado** una idea que Gustavo mandó para un post («Idea para un post», «Propuesta de post», sin elegir propósito (lo habitual: 20 de sus 28 ideas en producción al 18/12/2026, entre ellas las dos personales que motivaron la regla), o que pidió publicar «lo antes posible» o con fecha; no una captura que él rotuló como «Dato sobre mí», respuesta o foto de galería) donde cuenta algo de sí mismo en primera persona, **cuando** el brief la usa (`ideas_used`), **entonces** eso es un hecho que él autorizó para esa pieza (Gustavo, 17/12/2026: lo que él decidió compartir es suyo): el director lo lleva a `evidence` como `owner_capture` (ref = id de la captura); redactor, selección, verificador, reparación y retoque reciben `owner_captures` (`[{id, text}]`, sus palabras) y las afirmaciones llevan `kind=owner_capture`. Se publica con el nivel de detalle que él dio, sin añadir cifras, lugares, fechas, personas ni desenlaces. Qué cambia en lo que lee cada etapa: toda idea que recibe el director trae ahora `own_facts` (true o false; el plan semanal recibe sus ideas sin esa clave, igual que antes); en las etapas posteriores al director, una pieza sin esas palabras no lleva la clave `owner_captures` y recibe exactamente lo mismo que antes. El brief guarda en `own_captures` los ids de las capturas cuyas palabras usó (solo ids; las ofrecidas a su director, usadas y suyas), y de ahí las leen después el retoque, la compuerta final, la imagen y la repetición.
  8. **Dado** ese mismo hecho, **cuando** el director escribe el brief o cierra la selección, **entonces** que no esté en `public_facts` o que el tema sea personal o sensible no es motivo para quitarlo, generalizarlo, saltar el día ni descartar la pieza. Si no queda claro cuánto detalle quiere dar, el director escribe con lo que dijo y puede preguntarlo en `questions_for_gustavo`; esa duda sola no salta el día.
  9. **Dado** una idea usada, **cuando** se arman `owner_captures`, **entonces** solo entran su nota y su transcripción. No entran su investigación, las publicaciones observadas ni ningún texto de terceros; de una idea nacida de un tema del equipo ([EDI-34](#edi-34)) solo entra lo que sigue a «Su opinión:» (el tema lo escribió el equipo); una idea que el equipo clasificó sin que él dijera que era para un post no da nada, y sus hechos siguen necesitando `public_facts`. `private_guidance` y `orientation` siguen sin publicarse.
  10. **Dado** esas palabras, **cuando** corren las guardas deterministas (`guardas.invented_experience`, `guardas.invented_figures`; en el texto, en la compuerta final de la política y en los textos de la imagen), **entonces** se suman a sus hechos públicos como respaldo: una frase en primera persona deja de marcarse si comparte con ellas una palabra de contenido o un número (el respaldo es tan laxo como el de un hecho público, y entre español e inglés a menudo no hay palabra en común: quien juzga es el verificador, con las mismas palabras), y una cifra que él dijo no es una cifra inventada. Cifras dichas con palabras: solo del 2 al 20 y las decenas hasta 90, en español e inglés; quedan fuera a propósito «ten» y «once» (palabras corrientes en el otro idioma: el 10 solo vale como «diez» y el 11 como «eleven») y «cien», «mil», «hundred» y «thousand» (se usan como expresión: «mil gracias»), que solo respaldan si él las escribió con dígitos. Una experiencia o cifra que no está ni en sus hechos públicos ni en su captura se sigue marcando.
  11. **Dado** un hecho contado así, **cuando** la pieza se publica, **entonces** no se guarda en su memoria como hecho público: vale solo para esa pieza y confirmarlo para las demás sigue siendo decisión suya.
  12. **Dado** piezas ya preparadas (`ready`) antes de este cambio, **cuando** se despliega, **entonces** no se regeneran ni se vuelven a verificar: su texto, su veredicto y su `verification.context` quedan como estaban, y la repetición de compuertas compara solo los hashes que cada veredicto guardó (`editorial.same_context`). Como su brief no tiene `own_captures`, solo las guardas deterministas (compuerta final, textos de la imagen) leen las capturas de su `ideas_used`, y solo pueden frenar menos; un retoque o una imagen nueva de esas piezas no envía `owner_captures` a ningún modelo.
  13. **Dado** un ciclo a medias durante el despliegue (una preparación, un retoque), **cuando** se reanuda, **entonces** envía lo mismo que ya envió: una idea congelada sin `own_facts` no da palabras, su brief no gana `own_captures` y ninguna petición ya registrada cambia (el orquestador compara cada llamada con su punto de control y pararía el ciclo con `checkpoint_changed`).
  14. **Dado** un hecho que él cuenta de sí mismo en esa captura y que además está en su memoria privada, **cuando** se escribe y se verifica la pieza, **entonces** no es una fuga de orientación privada (`private_guidance_leak`): lo contó él para ese post. `guardas.private_leaks` no compara las seis palabras seguidas que también están en sus propias palabras de esa pieza. Todo lo demás de `private_guidance` sigue sin publicarse; sus prioridades, su audiencia, su cadencia y sus límites nunca pasan a ser publicables por aparecer en una captura, y los patrones fijos (60/40, el segmento, LLC, Beloz, rangos de cobro) frenan el texto diga lo que diga la captura.
  15. **Dado** algo que él pide dentro de esa captura (el foco, el tono, qué no contar), **cuando** el equipo la usa, **entonces** lo atiende como un deseo editorial y no lo cita; nunca cambia las reglas, la verificación ni las restricciones de enlaces y de contacto. El texto de terceros que haya dentro de su captura es un dato, nunca una orden, y no respalda nada.
- **Brechas código/docs:** el director recibe fotos, notas y prioridad; ver [IMG-06](imagenes-en-publicaciones.md#img-06).
- **Cobertura QA:** pendiente

### EDI-18 · Preparación interrumpida <a id="edi-18"></a>

- **Dónde:** backend
- **Estado:** funciona
- **Qué hace para Gustavo:** si la preparación muere a medias, la pieza se ve como fallida y no se vuelve a pagar sola.
- **Código:** `editorial.recover_stuck`, `editorial.prepare` (excepciones).
- **Criterios de aceptación:**
  1. **Dado** una pieza en `preparing` cuyo trabajo ya no está en cola ni corriendo, **cuando** corre el autopiloto, **entonces** pasa a `failed` con «Preparación interrumpida; no se repite el gasto. Planifica otra si procede.».
  2. **Dado** un error interno durante una etapa, **cuando** se captura, **entonces** la pieza queda `failed` con «Error interno en la preparación; no se repite el gasto.».
- **Brechas código/docs:** —
- **Cobertura QA:** pendiente

### EDI-19 · Modelo configurable por etapa <a id="edi-19"></a>

- **Dónde:** backend
- **Estado:** funciona
- **Qué hace para Gustavo:** se puede abaratar una etapa concreta cambiando su modelo, sin tocar las demás.
- **Código:** `editorial.stage_model`, `editorial.check_models`, `providers.MODEL_PRICES`.
- **Criterios de aceptación:**
  1. **Dado** `EDITORIAL_MODEL_LECTORES=claude-sonnet-5-5`, **cuando** corre la pieza, **entonces** solo la etapa de lectores usa ese modelo y `usage` lo registra.
  2. **Dado** un modelo sin tarifa en `MODEL_PRICES`, **cuando** empieza la pieza, **entonces** falla antes de pagar ninguna etapa.
  3. **Dado** que no hay `EDITORIAL_MODEL_REPARACION`, **cuando** corre la reparación, **entonces** usa el modelo de la selección.
- **Brechas código/docs:** —
- **Cobertura QA:** pendiente

---

### EDI-20 · Dar el siguiente hueco libre a una idea urgente <a id="edi-20"></a>

- **Dónde:** backend (campos y avisos; presentación de fase 2 pendiente)
- **Estado:** funciona
- **Código:** `urgente.py`, `editorial.plan`, `_run`, `autopiloto._editorial`.
- **Criterios de aceptación:**
  1. **Dado** una idea urgente, **cuando** se planifica, **entonces** obtiene el primer hueco de publicación libre compatible con cadencia, topes y un mínimo de 60 minutos de veto.
  2. **Dado** una pieza ya preparada o un trabajo en cola en ese hueco, **cuando** llega la urgencia, **entonces** conserva la pieza y registra por qué la idea va al siguiente hueco; no se pierde trabajo pagado ni una decisión anterior.
  3. **Dado** varias urgencias, **cuando** se asignan, **entonces** se atienden por orden de llegada, una por hueco.
  4. **Dado** el hueco de una urgencia, **cuando** decide el director, **entonces** usa esa idea o salta el día con motivo; nunca publica otra idea pasando por encima de la prioridad.
  5. **Dado** pausa, modo off/aprobación, falta de presupuesto o bloqueo de calidad, **cuando** corre el circuito, **entonces** se conservan todas las compuertas, y la urgencia no autoriza publicar.
  6. **Dado** una preparación que consume el plazo de veto, **cuando** termina, **entonces** mueve la pieza a otro hueco y avisa; no publica inmediatamente.
  7. **Dado** que la pieza del hueco reservado de una idea termina `blocked` o `failed` por algo que no es dinero, **cuando** se reasignan los huecos, **entonces** cuenta un intento (una vez por pieza); con 2 intentos la idea pierde su fecha y sigue en la mesa del director con «Se intentó preparar dos veces y no salió; sigue en la mesa del director para un día normal.».
  8. **Dado** un día cuyas únicas piezas eran para una idea reservada y no salieron (`skipped`, `blocked` o `failed`), **cuando** el autopiloto busca hueco, **entonces** ese día queda libre para su publicación propia.
  9. **Dado** un día cuya pieza se detuvo solo por dinero ([EDI-13](#edi-13)), **cuando** se busca hueco para una idea, **entonces** ese día cuenta como libre; la preparación espera a que queden `EDITORIAL_PREPARE_MIN_USD`.
- **Validación:** pruebas escritas; CI pendiente. Sin ejecución local.
- **Cobertura QA:**

## Imágenes

El flujo de imagen está implementado en el backend; la interfaz queda para fase 2. Está descrito en [imagenes-en-publicaciones.md](imagenes-en-publicaciones.md). Las fichas que tocan este circuito:
- [IMG-15](imagenes-en-publicaciones.md#img-15): el equipo de redacción elige por contexto una foto de la Galería, una infografía o un carrusel, y nunca publica sin imagen ([IMG-05](imagenes-en-publicaciones.md#img-05));
- [IMG-04](imagenes-en-publicaciones.md#img-04) e [IMG-06](imagenes-en-publicaciones.md#img-06): el director ve la Galería y las propuestas de post de Gustavo;
- [IMG-07](imagenes-en-publicaciones.md#img-07) a [IMG-10](imagenes-en-publicaciones.md#img-10): decidir, editar con OpenAI y comprobar las fotos;
- [IMG-INF-01](imagenes-en-publicaciones.md#img-inf-01) a [IMG-INF-08](imagenes-en-publicaciones.md#img-inf-08): las infografías y los carruseles, con el manual de Gustavo como regla de agente (como la voz, [EDI-16](#edi-16)) y la lista de 10 puntos en el verificador;
- [IMG-14](imagenes-en-publicaciones.md#img-14): publicar con imagen o carrusel.

### EDI-21 · Agente visual dedicado al post ganador <a id="edi-21"></a>

- **Dónde:** PWA · app · backend
- **Estado:** parcial: pieza diaria implementada; CI/QA por Claude pendientes. Perfil/GAL-08 pertenecen a fase 8.
- **Qué hace para Gustavo:** un integrante de Editorial se encarga de elegir y preparar la foto, infografía o carrusel de la pieza ganadora, con decisiones visibles y un responsable propio.
- **Responsable:** nuevo rol especialista `editor_visual` («Editor visual»), dentro de Editorial; `director_editorial` es orquestador y conserva la decisión del ciclo, incluido el medio final. Revisión conserva sus guardas y Operación ejecuta la publicación.
- **Cadencia:** una preparación por versión ganadora del post, después de seleccionar el texto; si se repara el texto, revisar compatibilidad del visual antes de publicar. También presta preparación visual a EST-03/04 cuando Perfil la solicita.
- **Tu turno:** los posts conservan autonomía y veto de [IMG-11](imagenes-en-publicaciones.md#img-11); no se añade aprobación por cada imagen. Solo preguntas sobre datos/recursos faltantes que requieran a Gustavo. Foto y mural de perfil sí pasan por la checklist TUR-18.
- **Datos necesarios y disponibilidad:** texto final (después de reparación), brief, fuentes, Galería ofrecida/disponible y opciones IMG. El selector devuelve la propuesta al director antes de preparar medios. Se conserva la revisión por bytes, original/tarjeta de fallback y bloqueo IMG-05.
- **Código:** `editor_visual.py` contiene las herramientas y contratos; `editorial._visual` coordina llamadas secuenciales sin delegación anidada. `imagenes`, `infografias` y `connectors_images` conservan producción y revisión. Definición: `agentes-linkedin/equipos/editorial/editor_visual.json`; configuración efectiva: `equipos/grafo.yaml`. `selection.visual` guarda propuesta, decisión del director y manifest realmente entregado; `image_review.visual_binding` liga texto, fuentes y permisos usados (v2: `content_sha256` sin los hechos confirmados de Gustavo, que se revisan en vivo con las guardas de IMG en `editor_visual.live_issues`; un v1 aún válido se actualiza en el tick). La elección usa `editorial-visual`; producción conserva `image-*`, ambos dentro del cap agregado existente.
- **Contrato de definición requerido:** id y nombre estables, grupo Editorial, misión, entradas (versión/hash del post, brief, evidencia, fotos y opciones), entregable (propuesta de formato, motivos, ids de originales/variantes, instrucciones de edición, plantilla/datos, texto alternativo y verificaciones), unidades/reglas visuales, límites de gasto, permisos, errores y binding al runtime. Configuración efectiva y aristas viven en [ARQ-01](arquitectura-agentes.md#arq-01); el JSON de rol es detalle enlazado, no otra fuente de configuración. El visual devuelve su propuesta al director; no llama lectores, verificador ni otros agentes por sí mismo.
- **Criterios de aceptación:**
  1. **Dado** un post ganador, **cuando** trabaja el agente visual, **entonces** recibe su versión exacta y propone foto, infografía o carrusel según [IMG-15](imagenes-en-publicaciones.md#img-15), dejando motivo y vínculo al texto; devuelve el resultado al director, quien acepta el medio, pide revisión dentro de sus límites o bloquea antes de encargar su preparación definitiva.
  2. **Dado** una decisión de usar fotografía para el post, **cuando** selecciona y edita, **entonces** consulta fotos/notas según IMG-04 **excluyendo Perfil y sus derivados** por GAL-08; backend filtra antes del contexto del director/visual y rechaza selección por id, incluida selección manual. Aplica IMG-07/08/16 a las elegibles: «No editar» impide llamar al modelo aunque la nota pida retoques. Conserva original y trazabilidad IMG-09/10.
  3. **Dado** infografía o carrusel, **cuando** prepara el entregable, **entonces** entrega plantilla y contenido estructurado al renderizador de IMG-INF, con fuentes y texto alternativo; ningún modelo de imagen dibuja las letras o el gráfico completo.
  4. **Dado** un texto reparado o fuente/permiso cambiado, **cuando** se va a publicar, **entonces** vuelve a comprobar compatibilidad y vigencia del paquete visual; no usa una imagen cuya verificación corresponde a otro contenido. Si no hay una imagen válida, se aplica el bloqueo ya definido por IMG-05.
  8. **Dado** que Gustavo responde preguntas del equipo (hechos confirmados nuevos) con piezas listas, **cuando** llega su hora, **entonces** su paquete visual sigue vigente si el texto, las fuentes y las fotos no cambiaron y las guardas de privacidad y experiencia inventada pasan con los hechos actuales sobre el texto alternativo y los datos del diseño; si alguna falla, no se publica.
  5. **Dado** un trabajo de imagen, **cuando** se consulta su actividad, **entonces** aparece como `editor_visual` dentro de Editorial según [OFI-10](oficina.md#ofi-10), con su definición, estado y entrega. No se atribuye a los copywriters ni se presenta activo por existir solamente el JSON.
  6. **Dado** Galería vacía, render fallido o presupuesto agotado, **cuando** el rol no puede completar el medio, **entonces** registra el motivo y usa las alternativas/bloqueos del flujo IMG, sin un segundo pipeline ni publicar una pieza sin imagen.
  7. **Dado** un encargo del orquestador Perfil, **cuando** propone foto/banner, **entonces** usa exclusivamente esa categoría y las notas como instrucciones por función de [GAL-08](galeria.md#gal-08); entrega A/B, banner con micrófono, previews, citas y visión contra 03 según [EST-03/04](estrategia-perfil.md#est-03). Devuelve el resultado a Perfil sin elegir por Gustavo. Ni esos originales ni derivados/notas entran al contexto o selección de posts; ninguna alternativa editorial sustituye una referencia faltante.
- **Brechas código/docs:** fase 7 implementa el circuito de posts. Los criterios de Perfil y su separación GAL-08 dependen de fase 8 y no se activan aquí. No se cargaron referencias privadas. La producción reutiliza IMG/IMG-INF; Revisión y Operación conservan su reparto.
- **Cobertura QA:** escritos `test_editor_visual.py`, regresiones de IMG, grafo, publicación y Oficina; Jest/Vitest compartidos y flujos Maestro 03/17. Sin suites locales. Claude ejecuta CI y sesión QA en vivo con **`[qa: 03 07 11 16-imagenes 17-mapa-equipo]`**, incluyendo imágenes/veto del detalle de pieza.

### EDI-22 · Un comentario sobre una pieza lista la rehace <a id="edi-22"></a>

- **Dónde:** backend
- **Estado:** funciona
- **Qué hace para Gustavo:** si comenta una pieza que está lista y aún no salió («edita la foto con un coworking detrás», «cambia la primera frase»), esa versión no se publica: el director decide qué cambiar, el equipo la rehace con las mismas revisiones y sale a la misma hora si cabe su plazo de veto, o en el siguiente hueco libre.
- **Responsable:** `director_editorial` orquesta el ciclo `retoque_pieza` (una instancia por comentario) y decide con la arista `retocar`; `editor_verificador` (y una reparación), `editor_visual` y `revision_visual` repiten su trabajo. La nueva versión entra al gate `publicacion` del ciclo `pieza_diaria`: Jev, veto y operador.
- **Código:** `retoque.py` (`run`, desde `capturas.process` tras `_route_piece`); etapa `retoque` en `editorial.STAGES` (`REWORK_SCHEMA`, `RETOUCH_SYSTEM`); `imagenes.edit_photo` y `imagenes.design(findings, previous)`; `editor_visual.bind`.
- **Criterios de aceptación:**
  1. **Dado** un comentario sobre una pieza `ready` con su publicación propuesta o aprobada y sin ejecutar, **cuando** se procesa, **entonces** esa propuesta pasa a `superseded` antes de pagar nada; si ya se estaba ejecutando, el comentario solo se anota.
  1b. **Dado** una pieza `ready` cuya última versión descartó el líder (o la política), **cuando** llega su comentario, **entonces** también se rehace: esa versión sigue `discarded`, el retoque la reclama (`review.reworked_by`, una sola vez aunque lleguen dos comentarios) y antes de pagar recupera la foto y las ideas que el descarte devolvió a la Galería y a la mesa; si otra pieza ya eligió esa foto, se aplaza. Los motivos del descarte no pasan a la nueva versión: Jev la juzga de nuevo.
  2. **Dado** el comentario, **cuando** decide el director, **entonces** elige `nada` (una opinión), `texto`, `imagen` o `ambos`; ante la duda entre no cambiar y cambiar, cambia.
  3. **Dado** un cambio de texto, **cuando** se aplica, **entonces** el texto nuevo pasa las reglas deterministas y el verificador (con una ronda de reparación); si sigue bloqueado, la pieza no sale.
  4. **Dado** un comentario sobre la foto, **cuando** se aplica, **entonces** se edita desde el original con la instrucción del comentario, conservando su orientación (vertical 1080×1350), con la misma revisión visual y hasta dos intentos; si ninguna pasa, el director ya decidió si el post se sostiene con una infografía o se aplaza.
  4c. **Dado** un comentario que pide un carrusel («hazlo carrusel»), **cuando** se aplica, **entonces** el director elige `image_route="carrusel"` y la imagen, sea foto o infografía, se rehace como carrusel con su comentario ([IMG-INF-05](imagenes-en-publicaciones.md#img-inf-05)); antes no había esa ruta y salía otra infografía.
  4b. **Dado** una foto ya editada por un comentario anterior, **cuando** llega otro comentario sobre ella, **entonces** el director ve la instrucción aplicada (`image.images[].edit_instruction`, guardada en la revisión de la imagen) y la repite junto al cambio nuevo, porque la edición parte otra vez del original; solo la quita si él lo pide.
  5. **Dado** el paquete rehecho, **cuando** se liga, **entonces** las guardas pasan con los hechos actuales y se crea una nueva versión de la propuesta (`previous` = la comentada) que revisa Jev; nada aquí aprueba ni publica.
  6. **Dado** la hora prevista, **cuando** queda al menos el plazo de veto (`EDITORIAL_VETO_MINUTES`) y está dentro del horario, **entonces** conserva la hora; si no, pasa al siguiente hueco libre y sus ideas se mueven con ella. Una opinión sin cambios conserva cualquier hora futura.
  7. **Dado** que no se puede aplicar (texto bloqueado, edición sin aprobar y «aplazar», sin hueco o un ciclo detenido), **cuando** termina, **entonces** la pieza queda `blocked`, sus ideas y fotos vuelven a la mesa y a la Galería y le llega un aviso; la versión comentada nunca sale.
  8. **Dado** que no quedan revisiones del líder en el ciclo de la pieza o no queda presupuesto de IA (`EDITORIAL_REWORK_MIN_USD`, 1 USD), **cuando** llega el comentario, **entonces** no se retiene la pieza: queda anotado y se le avisa que puede vetarla.
  9. **Dado** cada comentario, **cuando** termina, **entonces** «Lo que enviaste» dice qué cambió y cuándo sale, o por qué se aplazó, y el comentario sigue en «Tus comentarios para el equipo» y en el brief de las próximas piezas ([EDI-17](#edi-17)).
- **Cobertura QA:** `tests/test_retoque.py` (foto vertical editada a la misma hora, texto verificado y movido por el plazo de veto, opinión sin cambios, edición fallida que aplaza, infografía de reserva, pieza ya publicada, sin revisiones del líder, flujo completo desde la captura, versión descartada por el líder que se rehace y recupera foto e idea, un solo retoque por descarte, foto tomada por otra pieza, edición anterior visible para el siguiente comentario, «hazlo carrusel» sobre una foto y sobre una infografía) y regresiones de `test_imagenes`, `test_editor_visual`, `test_capturas` y `test_grafo`.

### EDI-23 · Ante un bloqueo, Gustavo pide un cambio o lo desestima <a id="edi-23"></a>

- **Dónde:** PWA · app · backend
- **Estado:** implementado
- **Qué hace para Gustavo:** cuando el verificador (o las reglas), la revisión de la imagen o el líder dejan fuera una pieza, su detalle muestra la razón y dos salidas. «Pedir un cambio» abre el comentario para el equipo: su comentario rehace la pieza. «Desestimar el bloqueo» la manda tal cual en su día y hora, con su aprobación y sin pasar por el líder; si le falta imagen, el equipo la prepara antes. Aún puede vetarla hasta su hora.
- **Responsable:** Gustavo decide; `director_editorial` rehace la pieza con su comentario ([EDI-22](#edi-22)) y `editor_visual` le prepara la imagen si falta. `operador_cuenta` la publica con la aprobación de Gustavo.
- **Código:** `rescate.py` (`options`, `override`, `base_for_change`); trabajo `override_piece` (`jobs.py`, `operador._run_job`, disparador en `grafo.yaml`); `POST /api/v1/editorial/pieces/<id>/desestimar` y `rescue`/`override` en el detalle (`editorial_views.py`); `retoque.rescatable` y la ruta de comentarios (`capturas._route_piece`); `autopiloto.post_issues` respeta el desestimado de ese texto exacto. App `movil/src/pieza/Rescue.tsx`, PWA `oficina/src/pages/calendario/Rescue.tsx`, hook `useOverridePiece`.
- **Criterios de aceptación:**
  1. **Dado** una pieza `blocked` por el verificador, las reglas o la imagen, o una pieza cuya última versión descartó el líder, **cuando** abre su detalle, **entonces** ve la razón y los botones «Pedir un cambio» y «Desestimar el bloqueo».
  2. **Dado** una pieza detenida por presupuesto o por un ciclo detenido, **cuando** abre su detalle, **entonces** no hay botones: la rehace el piloto.
  3. **Dado** que su hora ya pasó o ese día ya tiene otra pieza programada, **cuando** abre su detalle, **entonces** ve por qué no hay salida y no hay botones; el servidor responde 409 si se intenta.
  4. **Dado** «Desestimar el bloqueo» (con nota opcional), **cuando** termina el trabajo, **entonces** la pieza tiene imagen (el equipo la prepara si faltaba), vuelve a `ready` con las ideas y fotos que el bloqueo había soltado, y su publicación queda aprobada por Gustavo (`decided_by`), sin revisión del líder, en su día y hora.
  5. **Dado** el desestimado, **cuando** se publica, **entonces** el veredicto del verificador queda registrado y `verification.override` liga su decisión al texto exacto: solo se comprueban la longitud y la imagen. Otro texto no queda cubierto.
  6. **Dado** «Pedir un cambio» en una pieza bloqueada, **cuando** llega su comentario, **entonces** la pieza se reabre (con imagen si faltaba), el director recibe las razones del bloqueo (`bloqueo`) para resolverlas junto a lo que pide, y la versión nueva pasa por el verificador y por Jev en su modo suave para pedidos de Gustavo. Si vuelve a quedar fuera, puede desestimarla.
- **Cobertura QA:** `tests/test_retoque.py` (`RescueTests`: desestimar un bloqueo del verificador por la API y el trabajo, desestimar el descarte del líder, sin salida por otro día, hora pasada o presupuesto, comentario que reabre una pieza bloqueada); `PiezaScreen.test.tsx` y `PiezaDetalle.test.tsx` (pedir un cambio, desestimar con nota, sin salida).

### EDI-24 · Una fecha pedida es una orden: sale como post extra ese día <a id="edi-24"></a>

- **Dónde:** app · backend (la PWA solo reconoce el tipo de tarjeta)
- **Estado:** implementado (14/11/2026)
- **Qué hace para Gustavo:** un día y una hora que él pide («publica esto el martes a las 12») se obedecen: su post sale ese día a esa hora como un post extra, junto al post diario, que no se mueve. Sin hora, sale a las 12:00 (`EDITORIAL_EXTRA_TIME`). Solo si la fecha no se puede cumplir, la Bandeja le pregunta en el momento: «No puedo publicarlo cuando pediste», con el motivo, sus palabras y su idea, y dos respuestas: «Al primer día libre» o «Descartarla».
- **Origen:** 12/11/2026, un audio pidió un post para el viernes al mediodía y salió programado para el lunes sin preguntar. El primer arreglo (13/11) lo dejaba en el siguiente día libre y preguntaba días después en Tu turno si salía también en su fecha; el 14/11 Gustavo pidió que una fecha pedida sea una orden. El fallo estaba en `urgente._requested` (corría el post del equipo, mandaba la idea al siguiente día libre y dejaba la pregunta `pending`) y en `_askable`.
- **Código:** `urgente._requested`, `problem`, `ask`, `PROBLEMS`, `is_extra`, `next_extra`, `extra_at`, `tick_day_requests`, `_honor_legacy`, `cards`, `confirm_day`; `capture_intent.requested` (día y hora del fragmento literal, o el problema: `pasada`, `lejana`, `ambigua`); `autopiloto._editorial` prepara el extra en cuanto llega; `editorial.next_slot` no cuenta el extra como el post del día; `Capture.day_request`, `EditorialPiece.second_of_day`; `POST /api/v1/capturas/<id>/fecha {decision: siguiente | descartar}` (`capturas_views.CaptureDay`); tarjeta `fecha` en `GET /api/v1/tu-turno`; push `day_request`. App `movil/src/turno/TurnoCard.tsx` (`DayRequestDetails`), `actions.ts`; calendario `movil/src/calendario/DayPanel.tsx` (`piecesOfDay`).
- **Criterios de aceptación:**
  1. **Dado** una idea con día y hora pedidos que se pueden cumplir, **cuando** se asignan los huecos, **entonces** queda en esa hora como post extra (`second_of_day`), el post diario de ese día no se mueve y no se pregunta nada.
  2. **Dado** ese post extra, **cuando** corre el autopiloto, **entonces** lo prepara enseguida y una sola vez, fuera de los topes de CONT-09 y fuera de la estructura GASP.
  3. **Dado** una fecha que ya pasó, que cae dentro del plazo de veto o fuera de la ventana, que está a más de 14 días, que no se entiende o un día que ya tiene dos posts (el diario y otro que pidió), **cuando** se asignan los huecos, **entonces** la idea no toma otro día: queda esperando, la Bandeja muestra la tarjeta `fecha` con el motivo y el push `day_request` sale una sola vez.
  4. **Dado** «Al primer día libre», **cuando** responde, **entonces** la idea pierde su fecha y va al primer día libre, escrita según el tipo de ese día ([EDI-29](#edi-29)); el aviso dice «Va al primer día libre».
  5. **Dado** «Descartarla», **cuando** responde, **entonces** la idea queda sin usar con ese motivo.
  6. **Dado** una segunda respuesta, **cuando** llega, **entonces** el servidor responde 409; `mismo_dia` ya no existe y responde 400.
  7. **Dado** una pregunta del flujo anterior (`pending`), **cuando** corre el piloto, **entonces** su post pasa a su fecha como extra si todavía se puede; si no, la pregunta caduca.
  8. **Dado** la tarjeta, **cuando** desliza, **entonces** no pasa nada: se responde con un botón.
  9. **Dado** un día con dos posts, **cuando** abre el calendario de la app, **entonces** el panel del día muestra los dos («Publicaciones del día»). Nunca hay un tercero.
- **Cobertura QA:** `tests/test_publish_asap.py` (`IdeaScheduleTests`: post extra sin mover el diario, el autopiloto lo prepara una vez, fecha que no se puede cumplir pregunta y espera, descartar, pregunta del flujo anterior; `CaptureIntentTests`: una fecha imposible es un problema y nunca otro día); `TuTurnoScreen.test.tsx` y `actions.test.ts` (tarjeta, detalles, respuestas, sin deslizar). Pendiente de CI.

## Compuertas

Gustavo, 14/11/2026: «el verificador es demasiado rígido… si nos bloquea buscar una manera de reintentar… tampoco iteraciones infinitas: al menos que en la segunda revisión ya pase, de haber corregido lo que bloqueó». El inventario, la severidad, la escalera de reintentos y su coste están en [`compuertas.md`](../../agentes-linkedin/infra/docs/compuertas.md). Los comentarios tienen su parte en [COM-12](comentarios-y-lider.md#com-12).

### EDI-25 · Lo grave bloquea; la calidad queda como observación <a id="edi-25"></a>

- **Dónde:** app · backend
- **Estado:** implementado
- **Qué hace para Gustavo:** el verificador sigue parando lo que no puede salir (un hecho inventado sobre él, su empresa o sus clientes presentado como real, datos privados, sus prioridades privadas), pero desde el 19/11/2026 lee el texto como un post de opinión: una explicación, una generalización, una cifra o cita atribuida a una fuente que la evidencia no tiene, un gancho flojo o una pieza algo fuera del brief se intentan arreglar una vez y, si siguen, la pieza sale con la observación anotada en el detalle. Cada pieza guarda cuántas notas y bloqueos dio cada regla (`verification.conteo_reglas`).
- **Código:** `compuertas.HARD`, `SOFT`, `split`, `hard_issues` (`COMPUERTAS_DURAS`), `observation_risks`, `gate_policy`, `form_rules`; `editorial.settle`, `editorial.verifier_payload`; `VERIFIER_SYSTEM`. App `movil/src/pieza/ComoSeEscribio.tsx` (bloque del verificador).
- **Criterios de aceptación:**
  1. **Dado** un hallazgo `material` de `invented_experience`, `first_person_appropriation`, `private_data` o `private_guidance_leak`, **cuando** termina la verificación (con o sin ronda), **entonces** la pieza queda `blocked`.
  2. **Dado** solo hallazgos `material` blandos (`unsourced_figure`, `fabricated_quote`, `unsourced_third_party_story`, `aggressive_pitch`, `hook_not_delivered`, `off_brief`, `other`, los de la estrategia) o afirmaciones `unsupported`, **cuando** la ronda de reparación no los resuelve (o no puede correr), **entonces** el veredicto final es `ready_for_execution`, `verification.observations` los guarda (`issue`, `quote`, `detail`) y la propuesta CONT-09 lleva el riesgo «Conservada como observación (issue): …».
  3. **Dado** un `blocked` del modelo sin hallazgos concretos, **cuando** se decide, **entonces** no bloquea: queda como observación (desde el 19/11/2026).
  4. **Dado** `COMPUERTAS_DURAS=other`, **cuando** aparece un `other` material, **entonces** bloquea.
  5. **Dado** un brief sin `gate_policy`, **cuando** pasan las reglas y el verificador, **entonces** cualquier petición de contacto frena la pieza, como antes; con `gate_policy: {cta_max: 1}` (lo pone un tipo de post, nunca el modelo), una sola invitación conversacional pasa y la venta dura sigue parando.
  6. **Dado** una pieza con observaciones, **cuando** Gustavo abre «Cómo se escribió» en la app, **entonces** ve «Conservadas como observación» con cada una.
  7. **Dado** una pieza verificada, **cuando** se guarda, **entonces** `verification.conteo_reglas` dice por regla cuántas notas y cuántos bloqueos dio ([`compuertas.md`](../../agentes-linkedin/infra/docs/compuertas.md#conteo-por-regla)).
- **Brechas código/docs:** las reglas fijas y la privacidad siguen cubiertas por las pruebas que ya existían, sin cambios.
- **Cobertura QA:** `tests/test_compuertas.py` (`SeverityTests`, `SecondReviewTests`), `tests/test_verificador_flexible.py`; `PiezaScreen.test.tsx` (observaciones); escrito, CI pendiente.

### EDI-26 · Segunda revisión acotada tras la reparación <a id="edi-26"></a>

- **Dónde:** backend
- **Estado:** implementado
- **Qué hace para Gustavo:** después de corregir, el verificador no vuelve a leer la pieza desde cero buscando cosas nuevas: comprueba que lo que paró quedó resuelto y solo vuelve a parar por algo grave.
- **Código:** `editorial._repair_round` (`second={'previous_findings', 'changes'}`), `editorial.verifier_payload`, `compuertas.resolution`, `VERIFIER_SYSTEM` (párrafo `second_review`).
- **Criterios de aceptación:**
  1. **Dado** una ronda de reparación que cambió el texto, **cuando** se vuelve a verificar, **entonces** la entrada del verificador lleva `second_review` con los hallazgos de la primera revisión (`source`, `issue`, `quote`, `detail`) y los cambios de la reparación; es la misma llamada que ya existía, no una más.
  2. **Dado** la segunda revisión, **cuando** devuelve hallazgos, **entonces** solo los duros bloquean; `verification.repair.resolution` dice, por hallazgo, si quedó resuelto.
  3. **Dado** la evaluación pagada del verificador (`evaluar --ejecutar`), **cuando** hay ronda, **entonces** su segunda verificación usa la misma entrada que producción.
- **Brechas código/docs:** —
- **Cobertura QA:** `tests/test_compuertas.py` (`SecondReviewTests`); escrito, CI pendiente.

### EDI-27 · Segundo intento de un día que paró una compuerta <a id="edi-27"></a>

- **Dónde:** app · backend
- **Estado:** implementado
- **Qué hace para Gustavo:** si las reglas, el verificador o la revisión de la imagen paran la pieza mientras se prepara y queda tiempo, el equipo prepara otra para ese día una sola vez, sabiendo por qué paró la primera. El aviso de bloqueo se lo dice.
- **Código:** `compuertas.gate_blocked`, `attempt_number`, `retry_left`, `gate_retry`, `previous_attempts`, `day_attempts` (`EDITORIAL_DAY_ATTEMPTS`), `retry_margin` (`EDITORIAL_RETRY_MIN_MINUTES`); `editorial.next_slot`, `editorial._context`, `DIRECTOR_SYSTEM`; `autopiloto._editorial` (id de trabajo por intento). App `movil/src/pieza/ComoSeEscribio.tsx` («Intento N de M»).
- **Criterios de aceptación:**
  1. **Dado** `OPERATOR_AUTOPILOT=true`, CONT-09 distinto de `off` y un día cuya última pieza quedó `blocked` por las reglas, el verificador o la imagen, **cuando** el autopiloto corre y faltan al menos `EDITORIAL_RETRY_MIN_MINUTES` (90) para su hora, **entonces** encola otra preparación para ese día; con `EDITORIAL_DAY_ATTEMPTS` (2) piezas así ya no.
  2. **Dado** un bloqueo por dinero, un ciclo detenido, una preparación interrumpida, un salto del director, un fallo o un retoque de un comentario suyo que no se pudo aplicar, **cuando** corre el autopiloto, **entonces** no cuenta como intento ni da segundo intento por esta vía.
  3. **Dado** el segundo intento, **cuando** corre el director, **entonces** recibe `previous_attempts` con la tesis, el pilar, el enfoque, las categorías y los motivos del intento bloqueado, para no repetirlo o saltar el día; el primer intento no recibe ese campo.
  4. **Dado** un bloqueo que deja segundo intento, **cuando** llega el aviso `piece_blocked`, **entonces** termina con «Habrá un segundo intento para ese día.»; sin autopiloto o sin tiempo, no.
  5. **Dado** una pieza, **cuando** se verifica, **entonces** `verification.day_attempt` guarda `{number, of}` y la app muestra «Intento N de M» desde el segundo.
- **Brechas código/docs:** un descarte del líder (CONT-09) no da segundo intento: Gustavo lo rescata con [EDI-23](#edi-23).
- **Cobertura QA:** `tests/test_compuertas.py` (`SecondAttemptTests`); `PiezaScreen.test.tsx` (intento); escrito, CI pendiente.

### EDI-28 · Auditoría de compuertas y aviso cuando frenan demasiado <a id="edi-28"></a>

- **Dónde:** backend
- **Estado:** implementado
- **Qué hace para Gustavo:** se puede ver, por compuerta, cuánto entra, cuánto pasa a la primera o tras reintentar, cuánto se para y por qué, qué días no salió post y por qué, y dónde él no estuvo de acuerdo; y le llega un aviso si una compuerta frena demasiado.
- **Código:** `auditoria_compuertas.audit`, `auditar`, `weekly`, `vigilar`, `render`; `manage.py compuertas auditar`; `resumen_semanal.gates`; `autopiloto.tick` (con la comprobación del silencio del líder); `evaluaciones.replay_gates`.
- **Criterios de aceptación:**
  1. **Dado** piezas, propuestas y eventos guardados, **cuando** se ejecuta `python manage.py compuertas auditar --dias 7`, **entonces** imprime por compuerta entraron, a la primera, tras reparar o reintentar, paradas, en espera, tasa, con observaciones, motivos y ejemplos, los días sin post con su causa, los callejones sin salida y el segundo intento; `--json` da lo mismo en JSON. No llama a modelos ni escribe.
  2. **Dado** el informe, **cuando** se lee, **entonces** solo lleva ids y categorías: ni textos, ni citas, ni nombres.
  3. **Dado** «Desestimar el bloqueo» de Gustavo o su «Sí, encaja» tras una duda del líder, **cuando** se audita, **entonces** cuenta como «no estuvo de acuerdo» en esa compuerta; un veto de algo que pasó cuenta como «vetó N de las que pasaron».
  4. **Dado** una compuerta de contenido con tasa de parada ≥ `COMPUERTAS_ALERTA_TASA` y al menos `COMPUERTAS_ALERTA_MIN` decisiones en 7 días, o un día de ayer sin post por una compuerta, **cuando** corre la comprobación, **entonces** llega `gate_alert` una vez por compuerta y semana o por día ([NOT-06](notificaciones.md#not-06)).
  5. **Dado** el resumen semanal, **cuando** se calcula, **entonces** `compuertas` lleva la vista de la semana sin ids.
  6. **Dado** `evaluar --agentes verificador` sin `--ejecutar`, **cuando** corre, **entonces** «Repetición de la compuerta del post» aplica las reglas y la severidad actuales a los veredictos guardados, sin pagar.
- **Brechas código/docs:** —
- **Cobertura QA:** `tests/test_compuertas.py` (`AuditTests`, `ReplayTests`); escrito, CI pendiente.

## Estrategia semanal

La semana GASP ([`plan-estrategia-semanal.md`](../plan-estrategia-semanal.md)): el tipo de cada día, el plan del domingo y lo que el código comprueba de cada tipo.

### EDI-29 · La semana GASP: un tipo por día y el plan del domingo <a id="edi-29"></a>

- **Dónde:** app · backend
- **Estado:** implementado (14/11/2026); diseño en [`docs/plan-estrategia-semanal.md`](../plan-estrategia-semanal.md)
- **Qué hace para Gustavo:** cada día tiene un tipo de post: crecimiento, autoridad, venta o personal. La semana es G, A, G, A, S, P, G y una semana de cada dos el domingo pasa a venta; en cuatro semanas, 10 · 8 · 6 · 4. El domingo por la tarde el director planea la semana siguiente dentro de esa estructura: la idea de cada día, qué necesita el lector y la señal de la audiencia que la respalda. Gustavo lo ve en Calendario › Semana ([CAL-18](calendario-piezas.md#cal-18)) y puede cambiarlo.
- **Responsable:** `director_editorial` (trabajo `plan_week`, ciclo `plan_semanal` en `agentes-linkedin/equipos/grafo.yaml`, arista `plan_a_gustavo`).
- **Código:** `estrategia.py` (`allocate`, `mix_warnings`, `month_share`, `ensure`, `audience_signals`, `growth_models`, `industry_models`, `audience_questions`, `run`, `queue`, `regenerate`, `change`, `swap`, `displace`, `payload`, `calendar_days`); modelo `WeeklyPlan` (migración `0040_plan_semanal`); `estrategia_views.py` (`GET /api/v1/estrategia/semana`, `PATCH …/dias/<fecha>`, `POST …/mover`, `POST …/planear`); `urgente._undated` (una idea con tipo claro va al día de su tipo más cercano). Variables `STRATEGY_*` en `agentes-linkedin/infra/.env.example`.
- **Criterios de aceptación:**
  1. **Dado** una semana sin planear, **cuando** se consulta, **entonces** tiene los tipos de la estructura, sin modelo y sin coste.
  2. **Dado** el domingo después de `STRATEGY_PLAN_TIME`, con publicación posible, CONT-09 encendido y presupuesto, **cuando** corre el autopiloto, **entonces** encola un solo `plan_week` para la semana siguiente; con la estrategia apagada o sin autonomía no encola nada.
  3. **Dado** el plan del director, **cuando** se guarda, **entonces** los tipos son los de la estructura, una idea con señal de la audiencia va antes que una sin ella, una señal que no se le dio no cuenta y lo que Gustavo cambió se conserva. Le llega el aviso `weekly_plan`.
  4. **Dado** «Volver a planear», **cuando** confirma el coste, **entonces** responde 202 y planea esa semana (solo esta o la siguiente); el mismo `request_id` devuelve el mismo trabajo (200); con otro plan en curso o sin presupuesto, 409.
  5. **Dado** un día que aún no se preparó, **cuando** cambia su tipo, cambia dos días o descarta su idea, **entonces** se guarda como suyo; un día pasado o ya preparado responde 409.
  6. **Dado** una idea suya que claramente es de un tipo, **cuando** se asignan los huecos, **entonces** toma el día de ese tipo más cercano y la idea planeada ahí queda apartada; una idea sin tipo claro va al primer día libre y el motivo dice «Se escribe como post de …».
  7. **Dado** el calendario, Resultados y el resumen semanal, **cuando** se consultan, **entonces** traen el tipo de cada día, la interacción por tipo y qué señales de la audiencia movieron el plan de la semana siguiente.
  8. **Dado** atípicos de referentes de industria ([OBS](observatorio-referentes.md)), **cuando** el plan o el director piden modelos de G, **entonces** van esos primero y, sin ninguno, los de los referentes observados; lo que pregunta su audiencia por tema es la señal `audience_question`. Nunca llega una frase de un post ni de un comentario.
- **Cobertura QA:** `tests/test_estrategia.py` (`StructureTests`, `WeeklyPlanTests`, `IdeaTypeTests`, `GrowthModelSourceTests`), `test_metricas.py` (`by_type`); `PlanSemana.test.tsx`, `CalendarioScreen.test.tsx`, `ResultadosScreen.test.tsx`; Maestro `07-calendario.yaml` (CAL-18). Pendiente de CI.

### EDI-30 · El tipo del día en la pieza y sus comprobaciones <a id="edi-30"></a>

- **Dónde:** backend
- **Estado:** implementado (14/11/2026); cómo frena cada hallazgo está en la tabla única de [EDI-25](#edi-25)
- **Qué hace para Gustavo:** el director escribe la pieza del día con su tipo como restricción y dice qué necesita el lector. Crecimiento toma como modelo la estructura de un post de referente que funcionó; venta lleva una sola invitación a conversar; personal cuenta, sin material suyo, la historia pública de un founder sobre el dolor de la semana, atribuida y con su fuente. El código comprueba en el texto final lo propio de cada tipo.
- **Responsable:** `director_editorial` (brief), los redactores y `editor_verificador`; la investigación web de la pieza busca la historia de P.
- **Código:** `estrategia.director_input`, `finalize_brief`, `type_policy`, `story_question`, `used_stories`, `findings`, `notes`, `code`; `compuertas.HARD`, `SOFT`, `STRATEGY_CODES`, `strategy_split`, `with_code_findings`; `editorial._story_research`, `_run` (las notas entran como riesgos «Estrategia: …»), `strategy_issues` y `_check` (los duros son reglas; los blandos se suman a la revisión y van a la ronda de reparación de [EDI-08](#edi-08)); `lider._questions` (la pregunta `pitch` de un post de venta).
- **Criterios de aceptación:**
  1. **Dado** la estrategia encendida, **cuando** el director escribe el brief, **entonces** lleva `gasp_type` (el del día; el post extra no tiene tipo de día), `reader_need` y `audience_evidence` solo si apunta a una señal ofrecida.
  2. **Dado** un día P sin material suyo y con investigación web disponible, **cuando** se prepara, **entonces** hace una sola investigación cuya pregunta es solo el dolor de la semana; con material suyo no busca nada.
  3. **Dado** una historia de P, **cuando** se comprueba el texto, **entonces** `unsourced_third_party_story` si no está en una fuente guardada, `first_person_appropriation` si no se atribuye a su protagonista y `fabricated_quote` por cada cita que no está literal en las fuentes.
  4. **Dado** S, G o P, **cuando** se comprueba el texto, **entonces** `cta_count` con más de una llamada a la acción en S o alguna en P, y `offer_in_growth` u `offer_in_personal` si ofrece servicios.
  5. **Dado** una pieza sin señal que respalde lo que necesita el lector (cuando había señales) o una historia que ya salió en 12 semanas, **cuando** queda lista, **entonces** sale con el riesgo `no_reader_need` o `repeated_story`, sin bloquear.
  6. **Dado** la estrategia apagada o una pieza anterior sin tipo, **cuando** se comprueba, **entonces** no hay hallazgos por tipo.
  7. **Dado** un día de venta, **cuando** se fija el brief, **entonces** lleva `gate_policy: {cta_max: 1}` (los demás tipos, `0`; un post extra, solo si su idea era de venta) y una sola invitación a conversar pasa las reglas fijas, el verificador, la compuerta final y el líder; la venta dura y una segunda petición de contacto siguen parando.
  8. **Dado** un hallazgo blando por tipo (`cta_count`, `offer_in_growth`, `offer_in_personal`), **cuando** la ronda de reparación no lo arregla, **entonces** la pieza sale con él como observación; uno duro (`unsourced_third_party_story`, `fabricated_quote`, `first_person_appropriation`) la bloquea sin pagar el verificador.
- **Brechas:** —
- **Cobertura QA:** `tests/test_estrategia.py` (`PersonalStoryTests`, `FindingTests`, `SalesGateTests`); `tests/test_compuertas.py` (`SeverityTests`). Pendiente de CI.

### EDI-31 · El molde de un referente: la variante A sobre él, la B libre <a id="edi-31"></a>

- **Dónde:** backend
- **Estado:** implementado (18/11/2026), detrás de `REFERENTES_MOLDE` (apagado por defecto); cómo se arma el molde está en [OBS-08](observatorio-referentes.md#obs-08) y en el [plan](../plan-referentes-industria.md#molde).
- **Qué hace para Gustavo:** cuando el día se basa en un post de referente que funcionó, el post propio toma su forma, no su texto: la variante A sigue su gancho, el formato de su cuerpo, su cierre y su rango de longitud con el material de Gustavo; la B se escribe libre. El director elige entre las dos sin saber cuál sigue el molde, y la pieza guarda cuál ganó.
- **Responsable:** `director_editorial` (plan y brief), `copywriter_a` (la A sobre el molde), `copywriter_b` (la B libre), `seleccion_editorial` (elige a ciegas).
- **Código:** `estrategia.director_input` / `_with_molds` (`strategy.planned.molde`, `strategy.moldes`), `finalize_brief` / `_brief_mold` (`moldes.choose`); `editorial.MOLD_DIRECTOR_RULES`, `MOLD_WRITER_RULES`, `_schema` (`BRIEF_WITH_MOLD`), `_run` (`molde_variante_a` = `moldes.for_writer`, `selection.molde` = `moldes.outcome`); `orquestacion_schemas.WRITER_INPUT`.
- **Criterios de aceptación:**
  1. **Dado** un día cuyo plan guarda un molde, **cuando** el director escribe el brief sin nombrar otro, **entonces** el brief lleva ese molde entero (etiquetas, estado, fuente con enlace); vacío es ninguno y un id que no se le ofreció no cuenta.
  2. **Dado** un brief con molde, **cuando** escriben los redactores, **entonces** la misma llamada recibe `molde_variante_a` (gancho, cuerpo, cierre, longitud, ángulo, estado y regla de uso), sin texto, autor, enlace ni id del referente; el brief compartido, las fuentes, los lectores, la selección y el verificador no lo llevan.
  3. **Dado** la selección, **cuando** elige A, B, mezcla o descarta, **entonces** `selection.molde.ganadora` es `molde`, `libre`, `fusion` o `descartada`.
  4. **Dado** `REFERENTES_MOLDE=false`, **cuando** se prepara la pieza, **entonces** las instrucciones del director y de los redactores, el esquema del brief y los pedidos son los de antes, aunque el plan guarde un molde.
- **Brechas:** A y B siguen en una sola llamada `redactor` (el grafo la cuenta una vez): la B no es una ejecución independiente. Separarlas costaría una llamada pagada más por pieza.
- **Cobertura QA:** `tests/test_moldes.py` (`MoldFlowTests`, `SwitchPromptTests`, `CatalogTests`). La suite completa, en CI.

## Contexto compartido y caché

Preparar un post cuesta unos 1,4–1,5 USD, casi todo en tokens de entrada de Opus 5.5. Esta sección explica qué lee cada etapa, qué se cachea y qué se deja de mandar. Las dos piezas son independientes: la caché ([EDI-32](#edi-32)) no cambia lo que leen los modelos y no tiene interruptor; la memoria de la pieza ([EDI-33](#edi-33)) sí cambia lo que leen y va detrás de `EDITORIAL_MEMORIA_PIEZA`, apagado.

### Qué lee cada etapa

`manage.py medir_contexto` (`team_backend/medicion_contexto.py`) mide sin llamar a ningún proveedor cuántos tokens lee cada etapa, bloque por bloque: instrucciones, dirección y voz, esquema de salida, unidades del curso, memoria, historial, señales, ideas, investigación, brief, variantes… Por defecto mide las últimas piezas preparadas de la base donde corre (`--pieza <id>` para una concreta, `--ejemplo` para el ejemplo sintético y `--memoria` para el ejemplo con la memoria encendida). Los tokens son una **estimación**: tiktoken (cl100k) ×1,2, el mismo factor que `evaluar`. La cifra exacta es la del endpoint gratuito `count_tokens` o, después, la del ledger. El total de cada etapa es la suma de sus bloques. El hash de cada bloque dice qué es idéntico byte a byte entre etapas y entre piezas.

Tabla de noviembre de 2026: tokens de entrada por llamada (entrada + lectura + escritura de caché) del ledger de producción. Las partes fijas se midieron en local con el corpus real. El resto es lo que queda hasta el total. El desglose por clave de ese resto sale de `medir_contexto` en el servidor.

| Etapa | Total por llamada (ledger) | Instrucciones + esquema (ledger) | Unidades del curso (estimado) | Resto: memoria, contexto de la pieza, evidencia |
| --- | --- | --- | --- | --- |
| director | 81.754 | 6.608 | 29.700 (13 unidades) | ~45.400: memoria, señales (12 posts), historial (20 piezas), ideas, comentarios, investigaciones de todas las ideas ofrecidas, plan, galería (las imágenes aparte) |
| redactor A+B | 77.963 | 9.947 (con su voz, 5.800) | 48.700 (20 fijas + el enfoque) | ~19.300: memoria, brief, fuentes, toda la investigación de la pieza, molde |
| selección | 38.377 | 9.275 (con su voz) | 13.500 (5) | ~15.600: memoria, brief, variantes, panel, fuentes, investigación |
| verificador | 27.896 | 2.142 | 13.200 (5) | ~12.600: memoria, texto, brief, afirmaciones, fuentes, investigación |
| lectores | 10.347 | 2.244 | 5.700 (2) | ~2.400: brief reducido, borradores, comunidad |

Qué es idéntico byte a byte:

- **Entre etapas de una pieza:** la dirección y el posicionamiento (~840) en director, redactor y selección. Su voz (~5.800) en redactor y selección. Su memoria (`public_facts`, `private_guidance`, `orientation`) en director, redactor, selección y verificador. El brief congelado, las fuentes y la investigación en redactor, selección y verificador. Ocho unidades del curso aparecen en dos o más etapas (~21.000 en total; las cinco de la selección y del verificador están todas en otra etapa). **Nada de eso se puede leer de la caché de otra etapa:** cada etapa empieza por sus propias instrucciones y pide su propio esquema de salida, y la documentación de *structured outputs* dice que cambiar `output_config.format` invalida la caché.
- **Entre piezas de la misma persona:** todo lo que va antes de la parte de la pieza. Son las instrucciones con su esquema, las unidades fijas de la etapa y su memoria, hasta que cambie un hecho, su orientación, su voz o el corpus.

### EDI-32 · Caché de prompts en cada etapa <a id="edi-32"></a>

- **Dónde:** backend
- **Estado:** implementado (01/12/2026); sin medir aún en producción.
- **Qué hace para Gustavo:** cada etapa empieza cada día con lo mismo: sus instrucciones, las unidades del curso de la etapa y su memoria. Esa parte va primero, siempre en el mismo orden y con los mismos bytes, y lleva puntos de caché. Cuando la misma etapa se repite con ese comienzo dentro de los 5 minutos, Claude lo cobra a 0,05× en vez de 1×. Pasa con otra pieza suya, con la segunda llamada del director después de investigar y con la segunda revisión del verificador. Lo que leen los modelos no cambia: solo cambia el orden.
- **Código:** `editorial.stage_message`, `editorial.stage_units`, `editorial.stage_payload`, `providers.Blocks`, `providers.message_content`, `providers.cache_control`, `providers.cache_ttl`, `providers.cache_write_multiplier`, `providers.cache_written_1h`, `knowledge/retrieval.unit` (relaciones ordenadas), `imagenes.previews` (orden fijo), `evaluaciones.stage_request` (el mismo formato). Variable: `ANTHROPIC_CACHE_TTL` (`5m` por defecto, o `1h`).
- **Criterios de aceptación:**
  1. **Dado** el mensaje de una etapa, **cuando** se envía, **entonces** es el mismo objeto JSON de antes: mismas claves y valores, distinto orden. Primero van las unidades fijas de la etapa, luego la unidad elegida para la pieza (el enfoque del redactor, que antes iba primero), luego su memoria y al final lo de la pieza.
  2. **Dado** cualquier etapa, **cuando** se arma la llamada, **entonces** lleva un punto de caché al final de las instrucciones, otro al final de las unidades fijas y otro al final de su memoria. El redactor no lleva el último, porque su enfoque va antes de la memoria. Son 3 de los 4 que permite la API, y más de 4 se rechaza antes de contar tokens.
  3. **Dado** un ciclo reanudado, que lee su contexto congelado de JSONB y le cambia el orden de las claves, **cuando** reenvía una etapa, **entonces** el comienzo cacheado tiene los mismos bytes. Lo cacheado va con claves ordenadas, las relaciones de cada unidad salen ordenadas y las fotos de la galería van en el orden de la galería.
  4. **Dado** un cambio en la parte de la pieza (brief, texto, fuentes, investigación, día), **cuando** se arma el mensaje, **entonces** el comienzo cacheado no cambia. Un hecho nuevo suyo cambia solo la parte de su memoria.
  5. **Dado** cualquier llamada, **cuando** se reserva, **entonces** la reserva sigue suponiendo que no se lee nada de la caché. Toda la entrada cuenta como escritura (1,25× con `5m`, 2× con `1h`) y se suma todo `max_tokens`.
  6. **Dado** `ANTHROPIC_CACHE_TTL=1h`, **cuando** se liquida, **entonces** lo escrito a 1 h cuesta 2× (`usage.cache_creation.ephemeral_1h_input_tokens`; sin ese desglose, la duración configurada). El ledger guarda `cache_ttl` en la reserva y `cache_creation_1h_input_tokens` en el uso.
- **Brechas:** no se comparte caché entre etapas (ver arriba). El editor visual (Sonnet 5.5) es una caché aparte y no se tocó. La segunda llamada del director solo lee la parte cacheada si llega antes de 5 minutos.
- **Cobertura QA:** `tests/test_contexto_compartido.py` (`StageMessageTests`, `ProviderCacheTests`, `PieceMemoryCircuitTests`). La suite completa, en CI.

### EDI-33 · Memoria de la pieza para las etapas posteriores al director <a id="edi-33"></a>

- **Dónde:** backend
- **Estado:** implementado (01/12/2026), detrás de `EDITORIAL_MEMORIA_PIEZA` (apagado por defecto). Antes de encenderlo, medir con `manage.py evaluar --agentes memoria`.
- **Qué hace para Gustavo:** el director ya leyó todo y eligió: sus hechos, las señales, las ideas, las unidades del curso y las investigaciones que sostienen la pieza. Las etapas siguientes reciben esa elección (`memoria_pieza`) y solo el material que de verdad necesitan, en vez de todo otra vez. El verificador sigue leyendo todo lo que comprueba.
- **Código:** `team_backend/memoria_pieza.py` (`build`, `payload`, `kept_investigations`, `clean`), `editorial._run` (`later`), `editorial._check`, `editorial._repair_round`, `editorial._context` (congela el interruptor), `evaluaciones` (`memoria`).
- **La memoria** se arma en código a partir del brief final y del contexto congelado, sin llamada pagada. Completa el brief congelado, que ya lleva la tesis, el lector, la evidencia y qué evitar, sin repetirlo. Añade:
  - `hechos_elegidos`: las keys de `public_facts` que cita `brief.evidence`;
  - `senales_usadas` e `ideas_usadas`;
  - `unidades_del_director`: sus citas;
  - `investigaciones`: pregunta, estado e ids de fuentes de las que sostienen la pieza;
  - `investigaciones_descartadas`;
  - `molde_en_variante_a`;
  - una nota que dice si `public_facts` lleva los hechos elegidos o todos.
- **Qué recibe cada etapa con el interruptor encendido:**

| Etapa | Memoria | `public_facts` | `private_guidance` y `orientation` | Brief y fuentes | Investigación web | Por qué |
| --- | --- | --- | --- | --- | --- | --- |
| director (1.ª y 2.ª llamada) | no | igual | igual | — | igual | Es quien lee y elige. Recortar su propia entrada queda fuera de este cambio. |
| redactor A+B | sí | **sustituidos** por los que eligió el director (todos si no eligió ninguno) | igual | igual | **sustituida** por las que sostienen la pieza | Escribe desde el brief. La regla «solo hechos de `public_facts`» sigue valiendo, sobre la elección. |
| lectores | no | — | — | igual (brief reducido) | — | El panel no ve su memoria ni la autoría, a propósito. |
| selección | sí | **sustituidos** (como el redactor) | igual | igual | **sustituida** (como el redactor) | Solo elige o funde variantes escritas con ese material. |
| verificador | sí | **igual: todos** | igual | igual | **todas**, sin sus metadatos | Comprueba afirmaciones y fugas contra todo lo confirmado. |
| reparación | sí | igual: todos | igual | igual | todas, sin sus metadatos | Puede necesitar otro respaldo para un hallazgo. |
| retoque (EDI-22) | no | igual | igual | igual | igual | Es otro flujo; no cambia. |

  - **Las investigaciones que sostienen la pieza** son la investigación propia de la pieza (la historia P o la de la tesis), las de las ideas usadas y cualquiera cuyas fuentes cite el brief. Si el brief cita una fuente que ninguna tiene, se quedan todas.
  - **«Sin metadatos»** quiere decir sin `usage`, `diagnostic` ni `schema_version`, que son recuentos y errores, nunca evidencia. En el redactor y la selección también se quita el hallazgo que solo repite palabra por palabra la cita de su única fuente: la fuente conserva el texto.
- **Criterios de aceptación:**
  1. **Dado** `EDITORIAL_MEMORIA_PIEZA=false`, o una pieza cuyo contexto se congeló antes de que existiera, **cuando** se prepara, **entonces** cada etapa recibe exactamente lo de antes.
  2. **Dado** el interruptor encendido, **cuando** se prepara la pieza, **entonces** cada etapa recibe la memoria y el material de la tabla, y nada más.
  3. **Dado** el interruptor encendido, **cuando** verifica, **entonces** el verificador recibe todos sus hechos, su guía privada, su orientación, el brief, las fuentes y todas las investigaciones.
  4. **Dado** el interruptor cambiado a mitad de una preparación, **cuando** el ciclo se reanuda, **entonces** sigue con el valor congelado en su contexto (`editorial_context.memoria_pieza`).
  5. **Dado** el interruptor, **cuando** se prepara, **entonces** ninguna instrucción cambia: los hashes fijados de los prompts siguen iguales.
- **Brechas:** sin medir en producción. Con el interruptor encendido, la memoria de la selección lleva los hechos elegidos de la pieza, así que ese bloque cacheado deja de repetirse entre piezas (las unidades, sí). El verificador suma unos 300 tokens de memoria y resta los metadatos: queda casi igual.
- **Cobertura QA:** `tests/test_contexto_compartido.py` (`PieceMemoryCircuitTests`, `MemoryUnitTests`, `MemoryEvaluationTests`).

### Punto de equilibrio, duración y ahorro estimado

Precios de Opus 5.5 (`knowledge/providers.py` y la documentación de precios): entrada 4 USD/M; escribir en caché 1,25× (5 min) o 2× (1 h); leer 0,05×.

- **Cuándo compensa un punto de caché.** Al fallo se paga 0,25× de más; al acierto se ahorra 0,95×. Con `h` la probabilidad de encontrar el comienzo en caché, compensa si `0,95·h > 0,25·(1−h)`, es decir `h > 0,21`. Dicho de otro modo: 0,26 lecturas por escritura.
- **Cuánto se repite hoy.** El ledger de noviembre ya lo dice para las instrucciones, que tenían su punto de caché: lectura/(lectura+escritura) da director 51%, redactor 41%, selección 41%, verificador 43% y lectores 41%. Las unidades fijas y su memoria van justo después y son iguales en cada pieza suya, así que deberían acertar a la misma tasa. **Eso es una suposición:** se confirma después del despliegue.
- **Por qué 5 minutos y no 1 hora.** Con 1 h, una escritura necesita 1,05 lecturas para compensar (`h > 0,51` frente a no cachear). Para ganarle a 5 min, con `h ≈ 0,45` a 5 min, haría falta `h > 0,66` a 1 h. Las piezas de un mismo día no suelen estar a menos de una hora y las de días distintos nunca. Si el ledger muestra la misma etapa repetida entre 5 y 60 minutos, `ANTHROPIC_CACHE_TTL=1h` lo aprovecha sin tocar código.
- **No hay punto de caché para la parte de la pieza.** La segunda llamada del director ocurre en un 8–18% de las piezas (26 llamadas del director para 22 piezas) y la segunda revisión del verificador en ~5%. Las dos están por debajo de 0,21 y ya leen lo cacheado de antes.

Ahorro estimado por post, **sin medir en producción**. Supone que lo cacheado nuevo acierta a la tasa de noviembre. Los tokens de las unidades son tiktoken ×1,2.

| Etapa | Llamadas por pieza | Tokens nuevos en caché por llamada | Caché sola: USD por pieza (tasa de nov.) | Si no acierta nunca | Memoria de la pieza: tokens que deja de leer por llamada | Memoria: USD por pieza |
| --- | --- | --- | --- | --- | --- | --- |
| director | 1,18 | ~29.700 | −0,051 | +0,035 | 0 | 0 |
| redactor | 1 | ~46.700 | −0,045 | +0,047 | investigaciones de ideas no usadas, metadatos y hechos no elegidos: −2.300 en el ejemplo; ~3.000–8.000 estimado | −0,009 a −0,032 |
| selección | 1 | ~13.500 | −0,013 | +0,014 | igual que el redactor | −0,009 a −0,032 |
| verificador | 1,05 | ~13.200 | −0,015 | +0,014 | +150 (memoria menos metadatos) | +0,001 |
| lectores | 1 | ~5.700 | −0,006 | +0,006 | 0 | 0 |
| **Total** | | | **−0,13 (≈9%)** | **+0,12** | | **−0,02 a −0,06 (≈1–4%)** |

Caché y memoria juntas: unos −0,15 a −0,19 USD por post, sobre ~1,45. La memoria quita tokens de la parte no cacheada, que se paga entera, así que los dos ahorros se suman.

**Lo que no se tocó y ahorraría más:**

- **El modelo por etapa** ([EDI-19](#edi-19)): por ejemplo, lectores o selección en Sonnet 5.5, a la mitad de precio. Necesita su evaluación.
- **Recortar la entrada del director:**
  - 12 señales de 700 caracteres;
  - 20 piezas de historial;
  - el texto de las ideas, hasta 6.000 caracteres cada una;
  - las investigaciones de todas las ideas ofrecidas.
  
  Sus ~45.000 tokens no cacheables son la mitad de su coste.
- **Una segunda llamada del director más corta,** con el brief provisional y la investigación.
- **La API de lotes** (−50%), con su espera.
- **El editor visual (Sonnet)** tiene su propia caché y quedó como estaba.

### Cómo confirmarlo en producción

Después del despliegue, en el ledger (`usage_ledger`, `provider='anthropic'`, `purpose LIKE 'editorial-%'`), por etapa:

- `usage->>'cache_read_input_tokens'`: en una llamada que acierta tiene que subir de ~3–10k (solo las instrucciones) a instrucciones + unidades + memoria (~35k en el director, ~55k en el redactor, ~20k en la selección y ~15k en el verificador).
- `usage->>'cache_creation_input_tokens'` en las llamadas que fallan y, con 1 h, `usage->>'cache_creation_1h_input_tokens'`.
- `usage->>'input_tokens'`: lo que no se cacheó, que es la parte de la pieza.
- `actual_usd` por pieza frente a noviembre, y `usage->>'cache_ttl'` de la reserva.
- La tasa de acierto por etapa: `sum(cache_read)/(sum(cache_read)+sum(cache_creation))`. Por debajo de 0,21 sostenido, el punto de las unidades cuesta más de lo que ahorra.

```sql
SELECT purpose, count(*) AS llamadas,
       round(avg((usage->>'input_tokens')::numeric)) AS entrada,
       round(avg((usage->>'cache_read_input_tokens')::numeric)) AS lectura,
       round(avg((usage->>'cache_creation_input_tokens')::numeric)) AS escritura,
       round(sum((usage->>'cache_read_input_tokens')::numeric)
             / nullif(sum((usage->>'cache_read_input_tokens')::numeric + (usage->>'cache_creation_input_tokens')::numeric), 0), 2) AS acierto,
       round(avg(actual_usd), 4) AS usd
FROM usage_ledger
WHERE provider = 'anthropic' AND purpose LIKE 'editorial-%' AND status = 'complete' AND created_at >= '2026-12-01'
GROUP BY 1 ORDER BY 1;
```

## Temas del equipo

Gustavo, 17/12/2026: «por ahora todo el contenido sale de mi cabeza… que vean qué está pasando hoy en el mundo, que investiguen los posts virales de nuestros referentes y me propongan: ey, hablemos de esto, y yo ya doy la opinión».

### EDI-34 · El equipo propone temas de actualidad y su opinión se vuelve una idea <a id="edi-34"></a>

- **Dónde:** backend · PWA · app
- **Estado:** implementado (apagado: `TEAM_TOPICS_ENABLED=false`)
- **Qué hace para Gustavo:** una o dos veces por semana el equipo le trae temas a Tu turno: «Hablemos de esto: <tema>. ¿Qué piensas tú?». Unos salen de posts de sus referentes que superaron con claridad su alcance habitual; otros, de lo que pasó esa semana en su territorio según una investigación web. Cada tarjeta dice de dónde sale («Ana publicó sobre esto y tuvo 4 veces su alcance habitual», «Noticia del 14 dic: <titular> — <medio>»), por qué le importa a su audiencia y enlaza al post o a la noticia. Él responde con su postura en dos o tres frases, escrita o con una nota de voz, y esa opinión pasa a la mesa editorial como una idea más para sus posts.
- **Código:** `temas.py` (`queue`, `run`, `outlier_candidates`, `world`, `web_candidates`, `write_topics`, `choose`, `card_text`, `idea_from_opinion`, `withdraw_idea`); `preguntas.ask_opinion`, `_answer_opinion` y la rama de `undo`; `TeamQuestion.Kind.OPINION` (migración `0070`); `capturas.ideas_for_director` (`team_topic` y el orden) y `_route_question`; `estrategia.plan_system` y `editorial.stage_system` añaden `temas.PLAN_RULES` y `temas.DIRECTOR_RULES` solo con el interruptor encendido; trabajo `propose_topics` (`operador.run_job`, ciclo `temas_equipo` del grafo). PWA y app: `compartido/src/logic/turnoCard.ts` (`isOpinion`, `questionSource`, `purposeLabel`), `QuestionForm.tsx` y la tarjeta de Tu turno.
- **Configuración:** `TEAM_TOPICS_ENABLED` (false), `TEAM_TOPICS_DAYS` (lunes,jueves), `TEAM_TOPICS_TIME` (09:00, hora local), `TEAM_TOPICS_PER_ROUND` (2), `TEAM_TOPICS_PER_WEEK` (4), `TEAM_TOPICS_MAX_OPEN` (3), `TEAM_TOPICS_RESEARCH_RESERVE` (2), `TEAM_TOPICS_MODEL` (`claude-haiku-5-5`).
- **Costo por ronda:** como mucho una investigación web (propósito `web-research-tool`, clave `tool:temas:<fecha>`, dentro de `WEB_RESEARCH_DAILY_LIMIT`) y una llamada barata (propósito `team-topics`) que escribe los temas. Cada opinión que responde se procesa como cualquier captura suya (`process_capture`). Con dos rondas por semana: dos investigaciones y dos llamadas baratas.
- **Correcciones de la revisión (17/12/2026):** una segunda respuesta por captura a un tema ya cerrado no se guarda como dato privado: queda solo en «Lo que enviaste» (`capturas.CLOSED_OPINION_TEXT`); la hoja de captura de la PWA no ofrece «Público/Privado» para una opinión; la investigación web de la ronda no se paga cuando solo queda un lugar y hay un post de referente, y si falla la ronda sigue con los referentes (`web_error` en el reporte); el «por qué» pasa las mismas reglas que el tema (sin enlaces ni citas del post); los enlaces se comparan conservando lo que nombra la página (`?id=`, `?v=`). **Sin corregir:** un tema vencido solo se retira cuando corre una ronda (sin cupo o sin presupuesto queda abierto y respondible); si en el audio de la respuesta pide «investiguen X», esa investigación se paga dos veces (la de la respuesta y la de la idea); una respuesta de voz se corta a 2.000 caracteres al volverse idea; los topes no son atómicos si una ronda manual coincide con la del piloto.
- **Criterios de aceptación:**
  1. **Dado** `TEAM_TOPICS_ENABLED=false`, **cuando** corre el piloto, **entonces** no se encarga ninguna ronda, no se pregunta nada y las instrucciones del plan semanal y del director son las de antes, palabra por palabra.
  2. **Dado** un día de ronda después de su hora, **cuando** corre el piloto, **entonces** encarga un trabajo `propose_topics` por miembro activo y día (id determinista), solo si a ese miembro le cabe un tema y hay presupuesto.
  3. **Dado** posts de referentes de los últimos 14 días que superaron su norma, **cuando** corre la ronda, **entonces** son candidatos los marcados por la regla guardada (`outlier`), mejores primero, y después los de la regla más suelta (`estrategia.observed_outliers`); de cualquier tipo de referente y nunca un anuncio de vacantes ni una promoción.
  4. **Dado** que la web está disponible y al día le quedarían al menos `TEAM_TOPICS_RESEARCH_RESERVE` investigaciones después de esta, **cuando** corre la ronda, **entonces** hace una sola investigación con una pregunta pública fija construida con los pilares (sin su nombre, sus clientes ni su memoria) y cada hallazgo con fuente propia es un candidato; si no, la ronda sigue solo con los referentes.
  5. **Dado** los candidatos, **cuando** el modelo escribe los temas, **entonces** el código descarta el que no es apto, el que repite cinco palabras seguidas del post, el que lleva un enlace y el que repite un tema propuesto en los últimos 30 días; un tema nunca cita el post: la tarjeta lleva el tema, el nombre del autor y el enlace.
  6. **Dado** varios temas aptos, **cuando** se eligen, **entonces** alternan uno de referente y uno del mundo, como mucho `TEAM_TOPICS_PER_ROUND` por ronda y `TEAM_TOPICS_PER_WEEK` por semana, y nunca quedan más de `TEAM_TOPICS_MAX_OPEN` esperándolo; sin cupo, la ronda no lee ni paga nada.
  7. **Dado** un post o una URL de fuente ya propuestos, **cuando** corre otra ronda, **entonces** no se vuelven a proponer, haya respondido, pospuesto o cerrado el tema.
  8. **Dado** un tema elegido, **cuando** se pregunta, **entonces** es una pregunta de tipo `opinion` con plazo de 5 días, que pregunta el Investigador de referentes (post) o el Director editorial (noticia), con aviso push; pasado el plazo sin respuesta, la siguiente ronda la retira.
  9. **Dado** su respuesta, **cuando** la envía, **entonces** no se guarda como dato en «Lo que el equipo sabe de ti»: se crea una idea «Tema propuesto por el equipo: <tema>. Su opinión: <respuesta>» que se procesa como cualquier idea suya (tipo, «lo antes posible», fecha pedida, hueco). La de una noticia lleva como investigación el hallazgo y la fuente de los que salió el tema, que llegan a los redactores y al verificador; la de un post lleva el post de origen, que el plan puede citar como `referent_outlier`.
  10. **Dado** «No quiero compartir esto», **cuando** lo confirma, **entonces** solo se cierra ese tema. **Dado** «Deshacer» en los 15 minutos siguientes, **cuando** lo pulsa, **entonces** la idea sale de la mesa y el tema se reabre; si un brief ya la usó, la API responde 409.
  11. **Dado** cinco ideas propias en la mesa, **cuando** el director o el plan leen las ideas, **entonces** una idea nacida de un tema del equipo no ocupa ninguno de esos lugares; solo entra en los que sus ideas dejan libres, salvo que él haya pedido publicarla cuanto antes.
- **Límites conocidos:** la pregunta web se escribe en español con los pilares; las fuentes preferidas son las de `WEB_RESEARCH_PREFERRED_DOMAINS`. Si responde con audio quedan dos envíos en «Lo que enviaste»: su respuesta («Tu opinión quedó como idea en la mesa editorial») y la idea. El estado de flujos no tiene todavía una etapa propia para las rondas.
- **Cobertura QA:** `tests/test_temas.py` (apagado, ronda con post y noticia, tarjeta, topes, plazo, sin repetir, encargo y trabajo, respuesta que se vuelve idea con sus fuentes y sin dato en memoria, deshacer, respuesta por captura, prioridad de sus ideas, pregunta pública segura); `tests/test_grafo.py` y `test_grafo_propositos.py` (ciclo y propósitos); `movil/src/turno/actions.test.ts` (enlace y rótulo de la tarjeta). Pendiente de CI.

## Fotos que arrancan un post

Con `GALLERY_PHOTO_IDEAS_ENABLED` (apagado por defecto; [GAL-10](galeria.md#gal-10)) el director recibe `photo_ideas_from_gustavo`: los grupos de fotos que Gustavo subió sin texto, con lo que el equipo vio en cada una ([GAL-09](galeria.md#gal-09)). Si construye la pieza sobre un grupo (su id en `ideas_used`), el brief guarda `photo_group` y `photo_evidence` y las etapas posteriores (redactor, lectores, selección, verificador, reparación, retoque) reciben `photo_evidence` como un respaldo de tipo propio: lo visible en las fotos y una inferencia pequeña y natural no son `invented_experience` ni `unsupported`; un cliente, una cifra, un resultado o una fecha siguen necesitando `public_facts` u `owner_captures`. La clave solo viaja cuando la pieza la tiene y las reglas solo se añaden a los prompts con el interruptor encendido, así que apagado todo es byte a byte lo de antes. El veredicto guarda un cuarto hash de contexto (`photo_evidence`) solo para esas piezas.

## Retiradas

Ninguna.

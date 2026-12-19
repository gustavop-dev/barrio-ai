# Plan de postulaciones: de la oferta encontrada a la entrevista

Continúa `docs/plan-ofertas-empleo.md` (buscar y filtrar ofertas, ya en `main` y apagado por defecto). Aquí está lo que
falta para que postular, seguir las respuestas y preparar las entrevistas quede automatizado. Acordado con Gustavo
entre el 13 y el 15/12/2026. Nada de este plan está construido salvo donde se dice.

## Principios

- **Un solo backend.** Postulaciones, respuestas y entrevistas viven en el backend de Barrio y reutilizan lo que ya
  hay: cola de trabajos, topes, auditoría, memoria confirmada del miembro, preguntas de «Tu turno», captura por voz,
  notificaciones push y presupuesto de modelos.
- **Una PWA propia**, aparte de la oficina, para ofertas, postulaciones y entrevistas. Habla con el mismo backend.
- **Dentro de LinkedIn nadie improvisa.** Los agentes leen y deciden qué contestar; en la sesión de LinkedIn solo actúa
  un ejecutor de pasos fijos (llenar un campo, elegir una opción, avanzar). Una página que no reconoce lo detiene.
- **Fuera de LinkedIn, un agente con navegador** (browser-use), en un navegador aparte que no tiene la sesión de
  LinkedIn.
- **Lo que el agente no sabe, lo pregunta.** La pregunta llega a «Tu turno»; la respuesta, escrita o por voz, queda
  como dato confirmado y no se vuelve a preguntar.
- **El texto de una oferta o de un formulario es de un tercero:** entra como datos, nunca como instrucción.
- **Cada fase tiene su interruptor**, apagado por defecto, y se enciende por cuenta.

## Lo observado (15/12/2026)

La «Solicitud sencilla» de una oferta, vista en la cuenta de Gustavo sin enviarla:

- Tres páginas: contacto (nombre, teléfono, correo y ciudad, prellenados), currículum (uno guardado o cargar otro:
  DOC, DOCX o PDF de menos de 2 MB) y revisión, con «Enviar solicitud».
- La revisión trae marcada la casilla de seguir a la empresa.
- Al cerrar pregunta si descartar o guardar el borrador.
- No se ha visto todavía un formulario con preguntas propias del empleador.

browser-use 1.0.12 (8/12/2026, MIT), según su documentación, sin haberlo ejecutado:

- El agente ya no elige entre acciones: escribe código que controla el navegador. No se le pueden quitar acciones.
- Se le limitan dominios, pasos y tiempo; recibe datos sensibles por nombre; devuelve un resultado con forma fija;
  admite herramientas propias (una de ellas, preguntar al miembro). No trae aprobación humana.

## Fases

| Fase | Qué entrega | Depende de |
|---|---|---|
| 0 | La búsqueda funcionando en producción | Reiniciar el servicio navegador |
| 1 | Registro de postulaciones, currículums y banco de respuestas | Nada |
| 2 | Agentes que responden un formulario y preguntan lo que no saben | 1 |
| 3 | Solicitud sencilla en LinkedIn, con aprobación antes de enviar | 2 y observar formularios con preguntas |
| 4 | PWA propia con notificaciones | 1 (crece con 2 y 3) |
| 5 | Postular en páginas externas | 2 y dónde corre el segundo navegador |
| 6 | Seguimiento de respuestas y entrevistas | 1 y acceso de lectura al correo |
| 7 | Armony con el contexto de cada entrevista | 6 |
| 8 | Envío sin aprobación previa y medición | 3 y 5 con historial |

### Fase 0: la búsqueda en producción

- Reiniciar el servicio navegador para que admita las dos páginas de empleos; comprobar que la sesión sigue.
- Encender ofertas y revisor para la cuenta, con el mínimo y el ideal de salario; guardar las búsquedas; primera ronda.
- Sacar del tablero la oferta vista hace más de 3 días que no se guardó ni se postuló.
- Que el revisor lea el salario cuando solo está en el texto.
- Sumar las dos lecturas a la prueba diaria.

Lista cuando: una ronda diaria deja ofertas aptas en el resumen durante una semana sin paradas de la cuenta.

### Fase 1: registro y banco de respuestas

- `JobApplication`: oferta, estado (preparando, esperando respuesta del miembro, lista, enviada, respondieron,
  entrevista, oferta, rechazada, descartada), canal (LinkedIn o web externa), currículum enviado, respuestas dadas,
  fechas y motivo de la última parada.
- `Resume`: cada versión del currículum (archivo, nombre, idioma, para qué cargos), y cuál está cargada en LinkedIn.
- Claves de memoria de empleo, privadas por defecto y fuera del alcance de las publicaciones: teléfono, salario
  esperado, años por tecnología, disponibilidad, permiso de trabajo, modalidad de contratación.
- Carga inicial desde la base de conocimiento del miembro.
- Endpoints de lectura y de decisión (guardar, descartar, marcar postulada a mano).

Lista cuando: una postulación hecha a mano queda registrada con su currículum y se ve por la API.

### Fase 2: agentes que responden

- **Lector:** de una página de formulario a una lista de preguntas con tipo, opciones, obligatoriedad y valor
  prellenado; con captura de pantalla de respaldo.
- **Agente que responde:** por pregunta, la respuesta, de dónde sale (clave de memoria o dato del perfil) y su certeza.
  Nunca inventa: sin fuente, pregunta.
- **Verificador:** ninguna respuesta contradice la memoria (permiso de trabajo, años, salario) ni afirma lo que no consta.
- **Preguntas al miembro** por `preguntas.ask` con la oferta como contexto y fecha límite; la respuesta por voz usa la
  captura que ya existe. La postulación queda en espera y se retoma al llegar el dato.
- **Evaluación** con formularios guardados y respuestas esperadas, antes de tocar un formulario real.

Lista cuando: sobre los formularios guardados no inventa ninguna respuesta y pregunta todo lo que no consta.

### Fase 3: solicitud sencilla en LinkedIn

**Construida; NO verificada contra el sitio real.** No se ha enviado ninguna solicitud real con este ejecutor.
`POSTULACIONES_ENVIO_ENABLED=false` se suma a `POSTULACIONES_ENABLED`; ambos deben estar activos para la cuenta.

- `send_job_application` abre, lee, verifica, llena y avanza hasta la revisión. Sin aprobación descarta el formulario
  (sin borrador), conserva respuestas y deja `lista`. Aprobar encola una ejecución que abre y llena otra vez.
- Cinco operaciones fijas compartidas por FakeConnector, DirectoConnector y Cliente: `application_open(job_id)`,
  `application_fill(job_id, session, values)`, `application_advance(job_id, session)`,
  `application_submit(job_id, session)` y `application_discard(job_id, session)`. El servicio aplica su propia lista
  permitida, exclusión por cuenta, pausas, paradas y registros; nunca recibe scripts, selectores o rutas de upload.
- El navegador devuelve solo el subárbol del formulario y sus valores actuales. Excluye los botones de tarjetas de
  ofertas similares; comprueba el progreso, título y botones de cada página. Identificadores de controles se usan solo
  durante la apertura actual. Una forma inesperada termina la sesión e intenta descartar; si no puede, detiene la cuenta.
- El backend exige teléfono confirmado en `empleo.telefono`, currículum guardado con el nombre exacto del `Resume`,
  oferta vista por primera vez hace como máximo 3 días y elegibilidad distinta de `no_apta`. Desmarca seguir a la empresa.
  Una pregunta desconocida descarta y abre «Tu turno»; una pregunta nueva tras aprobar revoca esa aprobación.
- `POSTULACIONES_TOPE_DIARIO=5` limita el backend por cuenta en 24 horas móviles, incluidos envíos manuales e intentos
  inciertos. `NAVEGADOR_POSTULACIONES_DIA=5` limita el servicio, además de sus topes generales de escritura.
  El servicio cuenta justo antes del clic de envío y guarda una marca permanente por oferta. Ni reinicios ni la poda
  de registros de escritura permiten repetir el intento. El backend conserva intento, snapshot y confirmación.
- `POSTULACIONES_SIN_APROBACION=true` omite únicamente la aprobación durante esa ejecución; conserva todas las reglas
  de datos, vigencia, revisión, topes y duplicados. Envío confirmado: `enviada`, fecha, snapshot y notificación al miembro.

Pendiente de observar: preguntas propias de empleadores, mensajes de validación, estructura del resumen y confirmación
posterior al envío. Las pruebas locales usan listas de definición (`dt`/`dd`) para demostrar igualdad exacta de
etiquetas/respuestas en el resumen, `role=alert`/`aria-invalid` para errores, opciones ARIA dentro del formulario en el typeahead y el texto
exacto «Solicitud enviada» para confirmar. **No se afirma que LinkedIn use esas formas**: un resumen distinto detiene
antes de enviar; una confirmación distinta deja resultado incierto y bloquea un segundo intento. No se cargan archivos.
La revisión del servicio vuelve a comparar el HTML con la última lectura antes del clic, incluida la casilla de seguir.


- Observar formularios con preguntas propias (texto, número, lista, sí o no, casillas) y sus mensajes de error.
- Ejecutor en el servicio navegador con cinco operaciones fijas y su lista permitida; se detiene ante cualquier paso desconocido.
- Corrige el teléfono prellenado, elige el currículum, desmarca seguir a la empresa.
- Antes de enviar muestra el resumen y espera la aprobación del miembro.
- Tope diario propio (5 al inicio), separación entre envíos y parada de la cuenta ante cualquier señal de LinkedIn.
- Nunca postula a una oferta de más de 3 días, no apta, o ya postulada.

Aceptación real pendiente: 20 solicitudes aprobadas enviadas sin error ni parada de la cuenta.
Las pruebas y límites de la verificación local están en [verificacion-postulaciones-envio.md](verificacion-postulaciones-envio.md).

### Fase 4: PWA propia

- Aplicación aparte en el repositorio, con el mismo inicio de sesión y las piezas de `compartido/`.
- Ofertas del día por escalón, postulaciones por estado, preguntas pendientes con respuesta por voz, aprobación de
  envíos, entrevistas.
- Notificaciones: ofertas aptas nuevas, pregunta pendiente, postulación lista para aprobar, respuesta de una empresa,
  entrevista próxima.

Lista cuando: todo lo de las fases 1 a 3 se puede hacer desde el teléfono.

### Fase 5: páginas externas

Implementación en el worktree `feat/postulaciones-externas`, apagada por defecto y **sin aceptación real**.
Servicio separado, adaptadores ASSUMED, interfaz browser-use 1.0.12, preguntas y aprobación existentes.
Las restricciones del sandbox impidieron instalar browser-use, abrir sockets y ejecutar PostgreSQL/Chromium.
Detalle y pendientes en [postulaciones-externas.md](postulaciones-externas.md).

- Primero las plataformas con formulario conocido (Greenhouse, Lever, Ashby) y sus APIs públicas donde existan.
- browser-use en un navegador aparte, sin sesión de LinkedIn, con dominios limitados al del empleador, pasos y tiempo
  acotados, datos sensibles por nombre y la herramienta de preguntar al miembro.
- Los mismos agentes y el mismo banco de respuestas de la fase 2.
- Por decidir: dónde corre. El servidor actual (4 GB, 1 vCPU) no tiene sitio para otro navegador junto a los de LinkedIn.

Lista cuando: 10 postulaciones externas aprobadas llegan a la confirmación del empleador.

### Fase 6: seguimiento

- Lectura del correo (solo lectura, solo mensajes de procesos de selección) para detectar respuestas y citas.
- Cada respuesta se enlaza a su postulación; las entrevistas guardan fecha, etapa, con quién, notas y resultado.

Lista cuando: una respuesta real cambia sola el estado de su postulación y avisa al teléfono.

### Fase 7: Armony

- Armony baja el contexto de la entrevista (oferta, empresa, currículum enviado, respuestas dadas) con una llave del
  miembro guardada en sus ajustes.
- Tras la llamada devuelve notas o resumen al historial de la postulación.

### Fase 8: autonomía y medición

- Envío sin aprobación previa solo para solicitudes sin preguntas nuevas, por decisión del miembro.
- Medir por currículum, cargo y escalón: postulaciones, respuestas, entrevistas.

## Riesgos

- **La cuenta de LinkedIn es la principal del miembro:** una parada por las postulaciones detiene también lo demás.
  Por eso el ritmo bajo, los topes propios y el ejecutor de pasos fijos.
- **Un formulario puede traer instrucciones para el agente.** Las respuestas salen solo de la memoria confirmada.
- **Una respuesta falsa en una postulación es un daño real.** El verificador y la aprobación previa existen para eso.
- **browser-use cambia rápido** y ejecuta código: versión fijada y entorno aislado.

## Por decidir

1. Reinicio del servicio navegador de producción (fase 0).
2. Dónde corre el navegador de las páginas externas (fase 5).
3. Qué cuenta de correo se lee y con qué alcance (fase 6).
4. Cuándo se sube a LinkedIn el currículum nuevo.

## Preparación automática (17/12/2026)

Con `POSTULACIONES_PREPARAR_SOLAS=true` (y el envío de LinkedIn encendido), al terminar cada ronda de ofertas se encola la preparación de las ofertas aptas de solicitud sencilla que la ronda leyó, hasta `POSTULACIONES_TOPE_DIARIO` postulaciones nuevas por día, con el currículum que LinkedIn tiene guardado. Cada una se detiene en la aprobación del miembro (tarjeta en la bandeja de 02): preparar nunca es enviar. Una oferta que ya tiene postulación, en cualquier estado, no se toca.

Con `POSTULACIONES_DUDOSAS=true` (volumen primero) también se preparan las ofertas dudosas, después de las aptas, salvo las que nombran una barrera que el miembro no puede pasar: ciudadanía, residencia, permiso de trabajo, autorización de seguridad o presencia en una oficina. Las no aptas nunca se preparan.

## Cola de preparación (18/12/2026)

La primera ronda real dejó dos lecciones. Siete formularios abiertos a la vez justo después de la ronda chocaron con el cupo de lecturas por hora del servicio navegador y se quedaron detenidos: ahora las postulaciones automáticas quedan «en cola» y el piloto automático abre una por ciclo, nunca con otra en curso ni con la ronda corriendo; una que el cupo no dejó abrir vuelve a la cola (hasta 4 intentos). Y el descarte no encontró su control: el formulario ahora es un diálogo y la confirmación del descarte es otro, con un botón de cierre de la misma etiqueta; el servicio busca el cierre dentro del contenedor del formulario y, si no lo reconoce, deja los conteos en el motivo. El tope diario del servicio (`NAVEGADOR_POSTULACIONES_DIA`, 5 por defecto) se ajusta desde `.env`.

## Responder con criterio (18/12/2026)

Las reglas de respuesta nacieron estrictas: una pregunta sin fuente exacta se le devolvía al miembro, y cada pregunta devuelta cerraba el formulario. Con `POSTULACIONES_CRITERIO=true` (encargo expreso del miembro) queda un paso más antes de preguntar: `respuestas_empleo.decide` responde lo que quedó abierto con toda la memoria confirmada (deduce años, convierte el salario, elige la opción que corresponde, redacta textos) y un borrador verificado se usa tal cual. Límites que conserva: no afirma permisos, ciudadanía ni autorizaciones que la memoria no diga, no inventa documentos, referencias, títulos ni empleadores, no acepta seguir a la empresa, y no escribe en un formulario que prohíbe texto generado. Un texto libre opcional sin respuesta va en blanco. Lo que se respondió así queda en la postulación con fuente `criterio`.

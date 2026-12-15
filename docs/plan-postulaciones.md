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

- Observar formularios con preguntas propias (texto, número, lista, sí o no, casillas) y sus mensajes de error.
- Ejecutor en el servicio navegador con tres acciones y su lista permitida; se detiene ante cualquier paso desconocido.
- Corrige el teléfono prellenado, elige el currículum, desmarca seguir a la empresa.
- Antes de enviar muestra el resumen y espera la aprobación del miembro.
- Tope diario propio (5 al inicio), separación entre envíos y parada de la cuenta ante cualquier señal de LinkedIn.
- Nunca postula a una oferta de más de 3 días, no apta, o ya postulada.

Lista cuando: 20 solicitudes aprobadas se envían sin error ni parada de la cuenta.

### Fase 4: PWA propia

- Aplicación aparte en el repositorio, con el mismo inicio de sesión y las piezas de `compartido/`.
- Ofertas del día por escalón, postulaciones por estado, preguntas pendientes con respuesta por voz, aprobación de
  envíos, entrevistas.
- Notificaciones: ofertas aptas nuevas, pregunta pendiente, postulación lista para aprobar, respuesta de una empresa,
  entrevista próxima.

Lista cuando: todo lo de las fases 1 a 3 se puede hacer desde el teléfono.

### Fase 5: páginas externas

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

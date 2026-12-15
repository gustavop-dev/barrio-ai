# API de empleo — fases 1 y 2

Todas las rutas empiezan por `/api/v1/empleo`, **sin barra final**. Son del mismo backend que la Oficina. Requieren
sesión Django (cookie; CSRF en POST) o token humano de dispositivo. Un Bearer de servicio no accede a estos datos.
Se necesitan `access_knowledge` y `operate_linkedin`; los POST además requieren `approve_actions`.
Cada miembro solo ve sus cuentas. Un UUID ajeno devuelve 404, incluso para administradores.

`POSTULACIONES_ENABLED=false` por defecto: todas estas rutas devuelven 404 y no se prepara ningún formulario.
Con `true`, opcionalmente `POSTULACIONES_CUENTAS=<UUID>,<UUID>` limita las cuentas habilitadas; vacío habilita las propias.
No depende de `OFERTAS_ENABLED`: permite registrar ofertas ya encontradas sin encender búsquedas.

Fechas: ISO 8601 con zona horaria; identificadores: UUID string; fechas ausentes: `null`. Listas sin paginación en esta
primera versión. Las claves y estados del contrato son los siguientes; no se devuelven rutas físicas de archivos.

## Ofertas

`GET /ofertas?elegibilidad=apta&estado=guardada` → `{"ofertas": [Oferta]}`.

Ambos filtros son opcionales. `elegibilidad`: `sin_leer|apta|dudosa|no_apta`; `estado`:
`nueva|guardada|postulada|descartada`. Sin filtros devuelve todas las visibles, incluidas las descartadas recientes.
Orden: `ofertas.rank` (aptas, salario ideal, Estados Unidos, más nuevas). Omite las vistas por primera vez hace más de
`OFERTAS_DIAS_VIGENTES=3` días, salvo guardadas o postuladas (incluye registros con fecha de envío). Se cuenta desde
`vista_por_primera_vez`, no desde la última búsqueda; justo en el límite permanece visible.

Objeto `Oferta`:

```json
{"id":"UUID","cuenta":"UUID","titulo":"Engineer","empresa":"Empresa Ejemplo","ubicacion":"Remote",
 "enlace":"https://www.linkedin.com/jobs/view/123/","descripcion":"Texto de ejemplo",
 "modalidad":"remote","salario":"4000 USD/mes","salario_minimo":16000000,"salario_maximo":16000000,
 "idioma":"en","elegibilidad":"apta","motivos":["cualquier_pais"],"estado":"nueva",
 "canal":"linkedin","enlace_postulacion":"","plataforma":"",
 "vista_por_primera_vez":"2026-12-15T12:00:00Z","publicada_en":null}
```

`modalidad`: `remote|hybrid|onsite|""`. Los límites de salario son COP mensuales o `null`; `salario` conserva el texto
original. `canal`: `linkedin|externa|""`; `idioma` y `plataforma` pueden estar vacíos.

`POST /ofertas/<id>/decision`:

```json
{"decision":"postulada","curriculum":"UUID","canal":"linkedin"}
```

`decision`: `guardar|descartar|postulada`. `curriculum` y `canal` son opcionales; el currículum debe pertenecer a la
misma cuenta. `postulada` registra un envío **hecho manualmente**, crea o actualiza una sola postulación por
cuenta/oferta y conserva la primera fecha de envío. Permite indicar el currículum enviado. No escribe LinkedIn.
Guardar no crea una postulación. Descartar cierra también una preparación existente. No se puede guardar o descartar
una oferta ya enviada (409). Respuesta 200: `{"oferta": Oferta, "postulacion": Postulacion|null}`.

## Postulaciones

`GET /postulaciones?estado=esperando_miembro` → `{"postulaciones": [Postulacion]}`, actualización más reciente primero.
`GET /postulaciones/<id>` → `Postulacion`.

```json
{"id":"UUID","cuenta":"UUID","oferta":{},"estado":"esperando_miembro","canal":"linkedin",
 "curriculum":null,"respuestas":[{"pregunta":"years","respuesta":"preguntar","fuente":"","certeza":0}],
 "preguntas_pendientes":["UUID"],"motivo_parada":"Faltan tus respuestas.",
 "creada_en":"2026-12-15T12:00:00Z","actualizada_en":"2026-12-15T12:00:00Z",
 "aprobada_en":null,"enviada_en":null}
```

`oferta` es el objeto `Oferta` completo; `curriculum` es `Curriculum` o `null`. Estados:
`preparando|esperando_miembro|lista|enviada|respondieron|entrevista|oferta|rechazada|descartada`.
`pregunta` es el identificador del control de formulario; `respuesta` es string, incluso números y booleanos (`true`,
`false`); `certeza` está entre 0 y 1. `fuente` es una clave confirmada, `curriculum:<UUID>` para el archivo elegido o
una regla fija para no seguir a la empresa/no cargar otro archivo. Nunca se toma el valor prellenado como prueba.
Las referencias en `preguntas_pendientes` son UUID de las preguntas de «Tu turno».

`POST /postulaciones/<id>/decision {"decision":"aprobar"}` o `{"decision":"descartar"}` → `Postulacion`, 200.
Solo se aprueba una `lista` sin pendientes y cuya memoria no cambió desde la verificación. Aprobar establece
`aprobada_en`, conserva `lista` y **no envía**: el ejecutor corresponde a la fase 3. Una postulación enviada conserva
su historial y no admite estas decisiones (409).

## Currículums

`GET /curriculums` → `{"curriculums": [Curriculum]}`, más recientes primero.

`POST /curriculums` con `multipart/form-data`:

| Campo | Forma | Obligatorio |
| --- | --- | --- |
| `archivo` | PDF/DOC/DOCX, contenido verificado, estrictamente menos de 2 MiB | Sí |
| `cuenta` | UUID de una cuenta propia habilitada | Sí |
| `nombre` | Nombre visible, hasta 200 caracteres | Sí |
| `idioma` | Hasta 20 caracteres; por defecto `es` | No |
| `cargos` | JSON string, por ejemplo `["Engineer","Developer"]`; hasta 20 strings de 120 caracteres | No |
| `en_linkedin` | Booleano; por defecto false | No |

MIME admitidos: `application/pdf`, `application/msword`,
`application/vnd.openxmlformats-officedocument.wordprocessingml.document`; también `application/octet-stream` si
extensión y contenido coinciden. Se revisan firma PDF/CFB y estructura DOCX, con límites al ZIP y sin macros.
`en_linkedin` registra lo que dice el miembro; no sube archivos a LinkedIn. Al marcarlo, desmarca versiones previas de
esa cuenta. Respuesta 201, `Curriculum`:

```json
{"id":"UUID","cuenta":"UUID","nombre":"CV de ejemplo.pdf","idioma":"en","cargos":["Engineer"],
 "en_linkedin":true,"creado_en":"2026-12-15T12:00:00Z","archivo":"/api/v1/empleo/curriculums/UUID/archivo"}
```

`GET /curriculums/<id>/archivo`: descarga autenticada y privada, sin caché pública. Archivos almacenados bajo
`MEDIA_ROOT/empleo/curriculums`, con nombres aleatorios. El nombre original no decide la ruta física.

## Entrevistas y resumen

`GET /entrevistas` → `{"entrevistas": [Entrevista]}`, por fecha ascendente.

`POST /entrevistas`:

```json
{"postulacion":"UUID","cuando":"2026-12-18T09:00:00-05:00","etapa":"Técnica",
 "con_quien":"Equipo Ejemplo","notas":"Preparar ejemplos sintéticos","resultado":""}
```

Obligatorios: `postulacion`, `cuando`. Límites: `etapa` 120 caracteres, `con_quien` 200, `notas` y `resultado` 10000.
Solo sobre una postulación `enviada|respondieron|entrevista`; pasa a `entrevista`. Respuesta 201: el mismo objeto con
`id` y `creada_en`. No crea un evento externo ni envía invitaciones.

`GET /resumen`:

```json
{"ofertas":{"apta":3,"dudosa":1},"ofertas_por_estado":{"nueva":3,"guardada":1},
 "postulaciones":{"esperando_miembro":1,"enviada":2},"preguntas_pendientes":2,
 "curriculums":1,"entrevistas_proximas":1}
```

Conteos de ofertas usan la misma vigencia que `/ofertas`. Los mapas solo contienen categorías con filas; una clave
omitida equivale a cero. Preguntas se deduplican entre postulaciones; entrevistas próximas incluyen el instante actual.

Errores: 400 validación, 401/403 autenticación o permisos, 404 recurso ajeno/inexistente/función apagada, 409 transición
incompatible, 413 cuerpo de upload demasiado grande. Sigue el formato DRF existente (`detail` o mapa de campos).

## Banco privado y preparación de formularios

`POSTULACIONES_ENABLED=true manage.py empleo_memoria <cuenta> <ruta-jsonl>` carga únicamente hechos explícitamente
confirmados; es idempotente si no cambia el valor. Cuenta: UUID o identificador externo. El archivo privado puede vivir
fuera del repositorio. No se imprime su contenido ni se guarda su ruta. Ejemplo **inventado** de una línea:

```json
{"id":"ejemplo-1","tema":"Experiencia","clave":"empleo.anios.python","texto":"3 años de experiencia en Python","estado":"confirmado"}
```

Campos string obligatorios: `id`, `tema`, `clave`, `texto`, `estado`; estado `confirmado` o `confirmed`. Se valida todo el
archivo antes de empezar; una escritura interrumpida puede reejecutarse. Claves: `empleo.telefono`,
`empleo.salario_esperado`, `empleo.anios.<tecnologia>`, `empleo.disponibilidad`, `empleo.permiso_de_trabajo`,
`empleo.modalidad_contratacion`, `empleo.ubicacion`, `empleo.ingles`. Salario y permisos deben indicar moneda/período/país
para evitar inferencias. Toda clave `empleo.*` se fuerza privada y se excluye de los bloques de memoria editorial,
incluso las filas antiguas marcadas públicas. Tampoco se comparte como memoria de organización.

`POSTULACIONES_ENABLED=true manage.py postulaciones <cuenta> <oferta-UUID> <ruta-html> [--curriculum UUID]
[--captura referencia]` lee una página HTML guardada y encola `prepare_job_application`. Requiere miembro activo de la
cuenta con permisos de agente y proveedor pagado; el worker existente la prepara. No navega, no avanza páginas y no envía.
El lector conserva la referencia opcional de una captura de respaldo; estas fases no capturan una pantalla real.

El modelo (`POSTULACIONES_MODELO=claude-sonnet-5-5`) recibe solo memoria confirmada del miembro, formulario y oferta,
con propósitos `job-application-answer` y, solo para respuestas ambiguas, `job-application-verify`. Reutiliza presupuestos
y ledger de proveedores. Las pruebas parchean `knowledge.providers.claude`, nunca pagan.

Las preguntas desconocidas usan `preguntas.ask`, el texto/opciones/tipo del control y contexto de la oferta. Vencen
**tres días después de la primera observación** (independiente del filtro configurable de ofertas). Su clave privada
`empleo.formulario.<hash>` incorpora texto, tipo y opciones: permisos en países distintos y salarios con períodos
distintos no se fusionan por adivinación. Se reutilizan respuestas a la misma pregunta, aunque cambie el id HTML.

Se contestan en las rutas existentes `/api/v1/preguntas/<UUID>/responder` o mediante captura con
`contexto_tipo=pregunta`, `contexto_id=<UUID>`. El hook común retoma automáticamente tras todas las respuestas pendientes.
Declinar una pregunta descarta las postulaciones que la necesitan. Deshacer reabre la espera y revoca la aprobación.
Una referencia de currículum escrita en una respuesta no sustituye subir el archivo: se adjunta al preparar la página.

No hay envío automático, navegador, correo, seguimiento de respuestas ni PWA en estas fases. Las pruebas usan solo
HTML y datos personales inventados, guardados en `tests/fixtures/postulaciones/`.

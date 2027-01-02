# Galería (`GAL`)

Las fotos que Gustavo sube para sus posts, con una nota para el equipo y el selector «Edición con IA» en cada una. El backend selecciona, edita y publica las fotos; la fase 2 añade los controles de tres estados, con QA pendiente (ver «Imágenes» al final).

**En la app ya no hay Galería (12/11/2026).** Gustavo: «la de galería nunca la uso, solo existe ahí para las fotos de perfil»; las fotos de sus posts siempre llegan con una nota por el botón aguamarina ([captura](captura.md)). La pestaña de abajo la ocupa ahora la Bandeja de entrada y las fotos de categoría Perfil viven en **Ajustes › Fotos de perfil** (GAL-08): la rejilla ordenada por función, «Subir fotos de perfil», la hoja de cada foto (función, permiso, instrucciones para Perfil, «Edición con IA», «Quitar la foto») y el visor. Los enlaces viejos a `/galeria` abren Ajustes en esa sección. La PWA hace lo mismo en el teléfono (desde 12/2026): en su barra de abajo tampoco hay Galería, Ajustes tiene **Fotos de perfil** (`#fotos`, `pages/ajustes/FotosPerfil.tsx`, la misma rejilla por función, «Subir fotos de perfil» y la hoja con «Quitar la foto», el visor a pantalla completa y el progreso de la subida foto por foto) y `/galeria` lleva a `/ajustes#fotos`. En el escritorio la PWA conserva su Galería completa, en la barra lateral. Las fotos de los posts no se borraron: las piezas publicadas o programadas las usan.

- **Código:** backend `capturas_views.Gallery`, `PhotoDetail`, `PhotoImage`, `capturas.add_photos`, `delete_photo`, `photo_payload`, `photo_status`, `photo_used_in`, modelo `GalleryPhoto`; PWA `oficina/src/pages/Galeria.tsx` (`GaleriaRoute`: la página en escritorio, Ajustes en el teléfono), `pages/galeria/PhotoSheet.tsx` (`variant="perfil"`), `pages/galeria/usePhotoUpload.ts`, `pages/ajustes/FotosPerfil.tsx`; app `movil/src/ajustes/FotosPerfil.tsx` y `movil/src/fotos/*` (`PhotoSheet.tsx`, `PhotoViewer.tsx`, `upload.ts`, `UploadProgressCard.tsx`), `movil/src/components/ui/ApiImage.tsx`; común `compartido/src/api/capturas.ts`, `compartido/src/logic/galeria.ts`.
- **Documentación:** sección «Galería» de [`capturas-galeria.md`](../../agentes-linkedin/infra/docs/capturas-galeria.md) y de [`CONTRATO-API.md`](../../oficina/CONTRATO-API.md).
- **Por miembro (organizaciones, fase 4):** cada foto es de un miembro (el de su captura, o quien la subió); la Galería lista solo las del usuario y una pieza solo puede usar fotos de su dueño. Ver [ORG-20](organizaciones.md#org-20).

## Resumen

| ID | Función | Dónde | Estado |
| --- | --- | --- | --- |
| [GAL-01](#gal-01) | Ver la Galería y filtrar | PWA · backend | funciona |
| [GAL-02](#gal-02) | Subir fotos | PWA · app · backend | parcial |
| [GAL-03](#gal-03) | Dejar una nota para el equipo en una foto | PWA · app · backend | funciona |
| [GAL-04](#gal-04) | Prohibir o permitir la edición con IA de una foto | PWA · app · backend | funciona |
| [GAL-05](#gal-05) | Quitar una foto de la Galería | PWA · app · backend | funciona |
| [GAL-06](#gal-06) | Ver las fotos a pantalla completa | app | funciona |
| [GAL-07](#gal-07) | Las fotos son privadas | PWA · app · backend | funciona |
| [GAL-08](#gal-08) | Categoría Perfil para la foto y el banner | PWA · app · backend | funciona |
| [GAL-09](#gal-09) | El equipo mira cada foto y guarda lo que se ve | backend · PWA | implementado (apagado) |
| [GAL-10](#gal-10) | Las fotos que sube sin decir nada arrancan un post | backend | implementado (apagado) |

---

### GAL-01 · Ver la Galería y filtrar <a id="gal-01"></a>

- **Dónde:** PWA · backend
- **Estado:** funciona
- **Qué hace para Gustavo:** ve sus fotos en una rejilla, cada una con su estado, y filtra por las que están sin usar, elegidas o publicadas.
- **Código:** `GET /api/v1/galeria?filtro=todas|sin_usar|elegidas|publicadas&page=N`; PWA `Galeria.tsx`. La app la retiró el 12/11/2026; solo pide `filtro=perfil` desde Ajustes › Fotos de perfil (GAL-08).
- **Criterios de aceptación:**
  1. **Dado** fotos subidas, **cuando** abre la Galería, **entonces** ve «Fotos para tus posts.», «Subir fotos», la pista «Para usar la cámara, toca el botón aguamarina y elige «Foto para la galería».», la nota «El equipo decide cuándo usarlas y si las edita con IA. Tú puedes dejar una nota o prohibir la edición en cada foto.» y la rejilla, de la más reciente a la más antigua.
  2. **Dado** una foto subida hace menos de 24 h y sin usar, **cuando** se pinta, **entonces** su etiqueta es «Nueva»; pasadas 24 h, «Sin usar».
  3. **Dado** los chips «Todas», «Sin usar», «Elegidas» y «Publicadas», **cuando** elige uno, **entonces** la lista se filtra y el filtro queda en la URL (`?filtro=`). «Sin usar» incluye las nuevas y «Elegidas» incluye las editadas.
  4. **Dado** más de una página, **cuando** pulsa «Ver más fotos», **entonces** carga la siguiente.
  5. **Dado** ninguna foto, **cuando** abre la Galería, **entonces** ve «Todavía no hay fotos» y «Sube fotos tuyas, de eventos o de tu trabajo. El equipo las usará en tus posts cuando encajen.».
  6. **Dado** un filtro sin resultados, **cuando** lo elige, **entonces** ve «No hay fotos con este filtro.».
  7. **Dado** la carga en curso, **cuando** abre la vista, **entonces** ve «Cargando la galería…»; si falla, ve el error con «Reintentar».
  8. **Dado** un filtro desconocido, **cuando** se pide a la API, **entonces** responde 400 «Usa todas, sin_usar, elegidas o publicadas.».
- **Brechas código/docs:** en la app, una foto que no carga se queda gris, sin aviso. Las etiquetas «Elegida», «Editada con IA» y «Publicada» y la línea «Usada en la pieza del …» salen del flujo de imágenes ([IMG-12](imagenes-en-publicaciones.md#img-12)).
- **Cobertura QA:** Vitest de la PWA y backend. Los flujos E2E `10-galeria` y `10-galeria-subir` de la app se retiraron con su Galería (12/11/2026).

### GAL-02 · Subir fotos <a id="gal-02"></a>

- **Dónde:** PWA · app · backend
- **Estado:** parcial
- **Qué hace para Gustavo:** elige fotos de su teléfono o de su ordenador y las sube a la Galería.
- **Código:** `POST /api/v1/galeria` (multipart, partes `fotos` repetidas, lotes de 10, `capturas.add_photos`); PWA `Galeria.tsx` (botón y arrastrar y soltar); app `fotos/upload.ts` (`launchImageLibraryAsync`, partes `{uri, name, type}`) y `UploadProgressCard.tsx`, solo para las fotos de perfil desde Ajustes (`category=perfil`, `profile_edit=true`).
- **Lo que falta:** en la app funciona desde el PR #43 (las subidas van por `XMLHttpRequest`, `movil/src/api/multipart.ts`). En la PWA también (`pages/galeria/usePhotoUpload.ts`, `UploadProgress.tsx`): la misma tarjeta, en Ajustes › Fotos de perfil y en la Galería del escritorio.
- **Criterios de aceptación:**
  1. **Dado** tres fotos JPEG elegidas, **cuando** las sube, **entonces** la API responde 201 con las fotos creadas, aparecen en la rejilla como «Nueva» y se ve «3 fotos subidas. El equipo las verá en su próxima ronda.» (o «Foto subida. …» con una).
  2. **Dado** la app o la PWA, **cuando** sube fotos, **entonces** la tarjeta muestra «Subiendo X de N fotos…» con una barra y una miniatura por foto (en espera, enviando, subida).
  3. **Dado** 15 fotos, **cuando** las sube, **entonces** se envían en lotes de 10 y llegan las 15.
  4. **Dado** que el segundo lote falla, **cuando** vuelve el error, **entonces** ve cuántas se subieron y puede reintentar solo las que faltan (la app lo hace con «Reintentar» y «Descartar las que faltan»). Un 413 dice «Hay fotos demasiado grandes» con «Cada foto puede pesar hasta 10 MB. Descarta las que faltan o elige fotos más livianas.».
  5. **Dado** una foto de más de 10 MB o que no es JPEG, PNG, WebP o HEIC, **cuando** la elige, **entonces** ve «No se subió <nombres>: solo JPEG, PNG, WebP o HEIC de hasta 10 MB.» y las demás se suben.
  6. **Dado** cada foto nueva, **cuando** se crea, **entonces** toma `allow_ai_edit` del valor por defecto de Ajustes › Captura y galería ([AJU-09](ajustes.md#aju-09)).
  7. **Dado** que la subida falla, **cuando** vuelve el error, **entonces** se ve en español; nunca un mensaje técnico en inglés.
- **Brechas código/docs:** en la app la línea de fotos rechazadas no se borra tras una subida correcta posterior.
- **Cobertura QA:** E2E `18-perfil` (criterios 1 y 7 en la app: una foto elegida en el selector de Android llega al backend como foto de perfil, avisa «Fotos subidas a Perfil.» y aparece en la rejilla como «Sin asignar»). 2 a 6: Jest (`FotosPerfil.test.tsx`), Vitest y backend.

### GAL-03 · Dejar una nota para el equipo en una foto <a id="gal-03"></a>

- **Dónde:** PWA · app · backend
- **Estado:** funciona
- **Qué hace para Gustavo:** al tocar una foto escribe una nota («recórtala para que no se lean nombres de clientes») que el equipo verá.
- **Código:** `PATCH /api/v1/galeria/<id> {note}`; `PhotoSheet.tsx` en las dos interfaces (`photoPatch` envía solo lo que cambió).
- **Criterios de aceptación:**
  1. **Dado** una foto, **cuando** la toca, **entonces** se abre la hoja con la imagen, la etiqueta, `used_in.text` o «Todavía sin usar», «Nota para el equipo (opcional)» (con el ejemplo «Por ejemplo: recórtala para que no se lean nombres de clientes.»), el selector «Edición con IA», «Guardar» y «Quitar de la galería».
  2. **Dado** que escribe una nota, **cuando** pulsa «Guardar», **entonces** se envía solo `note`, aparece «Foto guardada.» y la hoja se cierra.
  3. **Dado** que no cambió nada, **cuando** mira «Guardar», **entonces** está desactivado.
  4. **Dado** una nota de más de 2.000 caracteres, **cuando** se envía, **entonces** la API responde 400.
  5. **Dado** un error al guardar, **cuando** vuelve, **entonces** se ve dentro de la hoja y la nota no se pierde.
- **Brechas código/docs:** el director recibe y usa las notas ([IMG-04](imagenes-en-publicaciones.md#img-04)).
- **Cobertura QA:** Jest (`FotosPerfil.test.tsx`: en la app la nota es «Instrucciones para Perfil» y se envía sola), Vitest y backend.

### GAL-04 · Prohibir o permitir la edición con IA de una foto <a id="gal-04"></a>

- **Dónde:** PWA · app · backend
- **Estado:** funciona
- **Qué hace para Gustavo:** en cada foto elige «No editar», «Que decida el equipo» o «Editar» ([IMG-16](imagenes-en-publicaciones.md#img-16)).
- **Código:** `PATCH /api/v1/galeria/<id> {ai_edit}`; `PhotoSheet.tsx` y `AIEditControl.tsx` de ambas interfaces; `compartido/src/logic/galeria.ts` calcula solo los campos cambiados.
- **Criterios de aceptación:**
  1. **Dado** una foto, **cuando** cambia la opción y guarda, **entonces** envía solo `ai_edit` (no/auto/si), muestra «Foto guardada.» y conserva la elección al abrirla otra vez.
  2. **Dado** una foto nueva, **cuando** se crea, **entonces** toma el valor por defecto de Ajustes, salvo elección explícita en captura.
  3. **Dado** `ai_edit=no`, **cuando** el equipo prepara un post, **entonces** no edita la foto aunque la nota lo pida.
  4. **Dado** una foto ya usada, **cuando** cambia su opción, **entonces** afecta a usos futuros.
- **Brechas código/docs:** implementación terminada; validación de fase 2 en CI pendiente.
- **Cobertura QA:** `05-captura-envios` y `11-ajustes`; Jest/Vitest comprueban PATCH parcial.

### GAL-05 · Quitar una foto de la Galería <a id="gal-05"></a>

- **Dónde:** PWA · app · backend
- **Estado:** funciona
- **Qué hace para Gustavo:** borra una foto y su archivo, con confirmación.
- **Código:** `DELETE /api/v1/galeria/<id>` (`capturas.delete_photo`); confirmación en `PhotoSheet.tsx`.
- **Criterios de aceptación:**
  1. **Dado** una foto, **cuando** pulsa «Quitar de la galería», **entonces** ve «¿Quitar esta foto de la galería?» con «Se borran la foto y su archivo; el equipo ya no podrá usarla.».
  2. **Dado** una foto elegida para un post, **cuando** aparece la confirmación, **entonces** añade «Ojo: elegida para el post del <día>.».
  3. **Dado** que confirma con «Quitar la foto», **cuando** termina, **entonces** la API responde 204, el archivo se borra del almacenamiento, aparece «Foto quitada de la galería.» y desaparece de la rejilla.
  4. **Dado** un error, **cuando** vuelve, **entonces** se ve dentro de la confirmación.
  5. **Dado** el borrado, **cuando** termina, **entonces** no hay «Deshacer» (comportamiento actual).
- **Brechas código/docs:** —
- **Cobertura QA:** Jest (`FotosPerfil.test.tsx`: la confirmación y el DELETE solo después de ella), Vitest y backend.

### GAL-06 · Ver las fotos a pantalla completa <a id="gal-06"></a>

- **Dónde:** app
- **Estado:** funciona
- **Qué hace para Gustavo:** en el teléfono abre una foto a pantalla completa, pasa a la siguiente y hace zoom.
- **Código:** `movil/src/fotos/PhotoViewer.tsx`, abierto desde la hoja de una foto de perfil en Ajustes.
- **Criterios de aceptación:**
  1. **Dado** la hoja de una foto, **cuando** toca la imagen, **entonces** se abre a pantalla completa con «N de M», «Cerrar» y el pie con la etiqueta y `used_in.text`.
  2. **Dado** el visor, **cuando** desliza a un lado, **entonces** pasa a la foto siguiente o anterior.
  3. **Dado** el visor, **cuando** pellizca o toca dos veces, **entonces** hace zoom y puede moverse por la foto.
  4. **Dado** el visor, **cuando** arrastra hacia arriba o abajo sin zoom, **entonces** se cierra.
- **Brechas código/docs:** la PWA tiene el mismo visor (`pages/galeria/PhotoViewer.tsx`), desde la hoja de Ajustes › Fotos de perfil y la de la Galería del escritorio, con flechas y Esc para el teclado; al cerrarlo la hoja sigue a la foto que estaba en pantalla salvo que haya cambios sin guardar. Sus gestos están probados con Vitest (`FotosPerfil.test.tsx`), no en un iPhone real.
- **Cobertura QA:** Jest (`FotosPerfil.test.tsx`: el fondo de tinta, «N de M» y pasar de foto). El E2E `10-galeria` se retiró con la Galería de la app.

### GAL-07 · Las fotos son privadas <a id="gal-07"></a>

- **Dónde:** PWA · app · backend
- **Estado:** funciona
- **Qué hace para Gustavo:** sus fotos nunca están en una URL pública: solo las ve él con su sesión.
- **Código:** `GET /api/v1/galeria/<id>/imagen` (`capturas_views.PhotoImage`, `serve`); PWA `<img src>` del mismo origen; app `ApiImage` con `Authorization: Bearer`.
- **Criterios de aceptación:**
  1. **Dado** una foto, **cuando** se pide su imagen sin sesión ni token, **entonces** la API responde 401 o 403.
  2. **Dado** una sesión con `operate_linkedin`, **cuando** se pide, **entonces** responde 200 con el tipo real del archivo, `Cache-Control: private, max-age=3600`, `Content-Security-Policy: … sandbox` y `X-Content-Type-Options: nosniff`.
  3. **Dado** un archivo que ya no existe en el disco, **cuando** se pide, **entonces** responde 404 «El archivo ya no está disponible.».
  4. **Dado** la PWA o la app, **cuando** recibe una URL de imagen de otro origen, **entonces** no la carga (la app muestra un recuadro azul con un icono).
  5. **Dado** una rejilla con muchas fotos, **cuando** se cargan, **entonces** estas lecturas no cuentan para el límite de peticiones de la API.
- **Brechas código/docs:** —
- **Cobertura QA:** backend (criterios 1 y 3 a 5) y la rejilla de Ajustes › Fotos de perfil en `18-perfil` (2, con su token).

---

## Imágenes

La Galería es la fuente del flujo de imagen, implementado en el backend; interfaz de fase 2 pendiente ([imagenes-en-publicaciones.md](imagenes-en-publicaciones.md)). Las fichas que la tocan:
- [IMG-03](imagenes-en-publicaciones.md#img-03): las fotos llegan siempre con la nota de su captura;
- [IMG-15](imagenes-en-publicaciones.md#img-15) e [IMG-04](imagenes-en-publicaciones.md#img-04): el equipo decide por contexto si un post lleva una foto de la Galería, una infografía o un carrusel; cuando es una foto, ve la Galería (notas, transcripciones, fecha, uso, `allow_ai_edit`) y elige;
- [IMG-07](imagenes-en-publicaciones.md#img-07) e [IMG-09](imagenes-en-publicaciones.md#img-09): cuándo se edita una foto y cómo se guarda la versión editada sin tocar el original;
- [IMG-12](imagenes-en-publicaciones.md#img-12): la Galería marca la foto «usada en la pieza del …», con enlace a la pieza.

### GAL-08 · Categoría Perfil para la foto y el banner <a id="gal-08"></a>

- **Dónde:** PWA · app · backend
- **Estado:** funciona
- **Qué hace para Gustavo:** reúne sus referencias privadas en «Perfil» para las dos opciones de retrato y el banner; esas fotos y sus derivados quedan excluidos de los posts.
- **Responsable:** Gustavo sube/etiqueta; Claude realiza la carga inicial 01–03 por su encargo cuando se implemente GAL-08. `perfil` interpreta sus notas como instrucciones y encarga la edición al visual; backend impone uso exclusivo y exclusión editorial.
- **Cadencia:** categoría asignable al subir o después en el detalle de una foto; consumo semestral o bajo demanda [EST-05](estrategia-perfil.md#est-05). Etiquetar no inicia gasto ni cambia LinkedIn.
- **Tu turno:** guardar la categoría es una acción explícita de Gustavo, sin tarjeta adicional. Los derivados requieren revisión y aplicación manual en TUR-18.
- **Datos necesarios y disponibilidad:** Categoría y autorización implementadas. Las tres referencias privadas y sus notas deben cargarse tras desplegar; su aptitud no se ha comprobado aquí.
- **Código:** `GalleryPhoto.category/profile_edit/profile_role/profile_version/profile_consent`, `perfil_galeria.py`, `capturas.add_photos`, PWA Galería y PhotoSheet, app y PWA en el teléfono Ajustes › Fotos de perfil (`FotosPerfil.tsx`; la hoja ya no ofrece cambiar la categoría: una foto pasada a «Posts» quedaría sin dónde verse; el orden por función y la etiqueta, `profilePhotosByRole` y `profileRoleLabel`, están en `compartido/src/logic/galeria.ts`); exclusión en `imagenes.py`, `editor_visual.gallery` e ideas de capturas.
- **Regla de edición para Perfil:** al elegir/guardar esta categoría la interfaz explica que prepara dos retratos para elegir —A en grises, B en color— y el banner con micrófono, con ropa/gafas y notas autorizadas, conservando identidad. La asignación autoriza estos tratamientos para Perfil sin aprobar resultados. Los addenda cuarto y quinto autorizan la carga y esos usos: 01 pose/sonrisa, 02 cuerpo, 03 identidad; sonrisa de 01 en A, B y banner, y transitions claras como 03, sin gafas de sol. Se conserva original y se registra alcance/fecha/versión; si revoca la edición para Perfil deja de ser elegible. La categoría no permite usar fotos ni derivados en posts, independientemente del permiso general de edición para publicaciones.
- **Criterios de aceptación:**
  1. **Dado** una subida de una o varias fotos, **cuando** Gustavo elige «Perfil» antes de enviarlas, **entonces** cada foto subida correctamente conserva categoría, original y autorización acotada explicada en ese flujo; aparece etiquetada en PWA y app y se puede filtrar por «Perfil». Una foto cuya categoría no se guardó no queda elegible.
  2. **Dado** una foto existente, **cuando** Gustavo asigna «Perfil» desde su detalle y guarda, **entonces** obtiene el mismo resultado, sin duplicar el archivo ni interpretar una nota libre como categoría. Se permiten varias fotos, sin reemplazar automáticamente otra ni limitarse a una única referencia activa.
  3. **Dado** una propuesta de foto/banner, **cuando** Perfil solicita insumos, **entonces** solo recibe fotos de Gustavo en Perfil, subidas por él o por Claude por su encargo, con edición vigente. Conserva ids/versiones y función de cada referencia: 01 pose de B y sonrisa de A/B/banner, 02 cuerpo/postura del banner, 03 identidad y gafas transitions claras; no amplía a otras categorías, web o imágenes del tablero.
  4. **Dado** una foto con «No editar» para posts, **cuando** Gustavo guarda explícitamente su uso en Perfil con la explicación anterior, **entonces** registra la autorización específica sin cambiar el permiso de posts; el visual aplica EST-03/04 solo en ese ciclo. Revocar el permiso de Perfil bloquea nuevas ediciones y marca sus propuestas pendientes para revisión.
  5. **Dado** una foto retirada de la categoría, borrada o con autorización revocada, **cuando** se consulta o descarga una propuesta pendiente, **entonces** deja de ofrecerla como lista para aplicar, señala la dependencia inválida y pide otra si hace falta. No modifica el perfil ya aplicado en LinkedIn.
  6. **Dado** categoría vacía o fallo de subida/guardado, **cuando** se consulta, **entonces** muestra «Añade fotos a Perfil» o el error/reintento, conserva los datos previamente válidos y no selecciona otra categoría. Originales, derivados, previews y documento mantienen acceso privado de GAL-07.
  7. **Dado** referencias de Perfil aptas, **cuando** produce A, B y banner, **entonces** reutiliza IMG para OpenAI image edit con `OPENAI_IMAGE_MODEL`, transparencia cuando se admita, conservación/versionado y coste; aplica las recetas diferenciadas y visión contra 03 de [EST-03/04](estrategia-perfil.md#est-03), con ocho puntos por opción y punto 3 de B en color natural. Comprueba sonrisa de 01 en los tres assets y gafas fotocromáticas claras como 03; nunca gafas de sol ni el gesto sin sonrisa de 02. No declara completa la foto hasta entregar A y B para elección de Gustavo.
  8. **Dado** GAL-08 desplegado y el encargo de Gustavo, **cuando** Claude importa las referencias desde el directorio privado externo al repo, **entonces** carga **solo** `01-pose-foto-perfil-sonriendo-de-lado.png`, `02-cuerpo-completo-referencia-portada.png` y `03-rostro-angulos-identidad.png` en Perfil del servidor, con las notas exactas/roles de EST. Usa lista explícita, no todo el directorio; reintentar reconoce originales ya cargados por id/hash y conserva notas/versiones sin duplicarlos. No carga `ref-externa-diandra-portada-microfono.png` a Galería ni a proveedores; esta tarea documental no realiza la carga.
  9. **Dado** las notas de 01–03, **cuando** el agente Perfil prepara el trabajo, **entonces** las recibe como instrucciones privadas con rol/versión, respeta qué referencia manda en pose, cuerpo e identidad y las adjunta al encargo del visual; no las interpreta como ideas para posts. Un conflicto con reglas explícitas de Gustavo se señala antes de producir, sin ignorar una nota ni cambiar identidad.
  10. **Dado** originales de Perfil o derivados de ellos, **cuando** director, visual o selección manual preparan un post, **entonces** backend los excluye del catálogo/contexto editorial y rechaza su selección por id aunque la nota o permiso de edición general permitan editar. Marcar como Perfil una foto previamente seleccionada invalida su uso en posts pendientes y obliga a elegir otra; no cambia posts ya publicados. Derivados heredan uso exclusivo de Perfil y no vuelven al catálogo de posts por perder una etiqueta.
  11. **Dado** el repositorio público y referencias privadas, **cuando** se importa, edita, evalúa o documenta este flujo, **entonces** ninguna foto de referencia, derivado o comparación se copia al repo, se añade a Git, se incrusta como base64/miniatura o se usa como fixture público. Se usan datos sintéticos para tests y almacenamiento privado para originales/artefactos; auditoría guarda ids/metadatos. La referencia externa de Diandra queda fuera de cualquier carga/almacenamiento nuevo y solo se describe verbalmente.
- **Brechas código/docs:** CI/QA y activación pendientes de Claude; [guía de verificación](../arquitectura/fase8-verificacion.md). Los assets privados no están en el repo.
- **Cobertura QA:** `test_perfil.py`, Jest (`FotosPerfil.test.tsx`), Vitest y Maestro `18-perfil` (la foto sembrada con su función y una subida desde Ajustes); regresiones `04-*` y seed.

## El equipo mira las fotos

Gustavo, 01/01/2027: «estoy subiendo fotos sin decir nada, solo subiendo fotos; quisiera que hagan parte de una galería interna, que los agentes miren la foto, sepan qué es y armen el post con base en ella», y «subo una foto, la IA dice algo pequeño para hacer referencia a la foto y lo bloquean». Dos interruptores, los dos apagados por defecto; apagados, prompts, esquemas, payloads y hashes son los de antes (la prueba de identidad de prompts fija sus hashes).

### GAL-09 · El equipo mira cada foto y guarda lo que se ve <a id="gal-09"></a>

- **Dónde:** backend · PWA
- **Estado:** implementado (apagado: `GALLERY_DESCRIBE_ENABLED=false`)
- **Qué hace para Gustavo:** cada foto para posts que sube (por el botón de captura o por «Subir fotos», una o varias a la vez) recibe una descripción de lo que se ve: la escena, el tipo de lugar, cuántas personas hay, los objetos, el texto grande legible, el ambiente, un texto alternativo neutro en inglés y dos o tres ángulos de post. El equipo ya no tiene que adivinar de qué es una foto sin nota. En el escritorio, la hoja de la foto muestra «Lo que ve el equipo» (solo lectura) o «Pendiente de describir» mientras llega. En el teléfono no hay pantallas nuevas.
- **Lo que nunca hace:** adivinar quién es alguien, nombres, empresas, cargos, clientes, fechas o cifras; transcribir correos, teléfonos, chats o documentos. El código además quita del texto leído en la foto los correos, los @usuarios y las cifras, y descarta de la descripción cualquier frase que deje ver su orientación privada (`guardas.private_leaks`) antes de guardarla. La descripción es la lectura de un modelo: no son palabras de Gustavo (`owner_captures`) ni un hecho de su memoria (`public_facts`).
- **Código:** `galeria_fotos.py` (`describe`, `run`, `queue_upload`, `queue`, `parse`, `status`); trabajo `describe_photos` (rol `editor_visual`, «Mirando las fotos que subiste»), encolado tras `capturas.create` y `capturas.add_photos`; `autopiloto.tick` encola el repaso diario; campos `description`, `description_data`, `described_at`, `description_provider`, `description_model`, `description_attempts` y `upload_group` de `GalleryPhoto` (migración `0072`); `capturas.photo_payload` (`description`, `description_angles`, `described_at`, `description_state`, `upload_group`); PWA `PhotoSheet.tsx` y `photoDescription` (`compartido/src/logic/galeria.ts`).
- **Configuración:** `GALLERY_DESCRIBE_ENABLED` (false), `GALLERY_DESCRIBE_DAILY` (20 fotos por repaso diario), `GALLERY_DESCRIBE_MODEL` (vacío: `ANTHROPIC_VISION_MODEL`, hoy `claude-sonnet-5-5`).
- **Costo:** una llamada de visión por foto (propósito `gallery-describe`) sobre la vista previa de 1.024 px, esfuerzo bajo y como mucho 2.000 tokens de salida: unos 2.000 tokens de entrada y 500 de salida, alrededor de 0,01 USD por foto con el modelo por defecto. Pasa por la reserva del presupuesto general; sin presupuesto no se intenta y la foto espera.
- **Criterios de aceptación:**
  1. **Dado** el interruptor apagado, **cuando** sube fotos, **entonces** no se encola ningún trabajo ni se llama a ningún modelo, y la API devuelve `description` vacío y `description_state: sin_descripcion`.
  2. **Dado** el interruptor encendido, **cuando** sube una o varias fotos por cualquiera de las dos rutas, **entonces** se encola un solo `describe_photos` con esas fotos, hay una llamada por foto y cada una guarda su descripción, quién la escribió y cuándo. Las fotos enviadas juntas comparten `upload_group` (el id de la captura, o uno nuevo por subida de la Galería).
  3. **Dado** una foto ya descrita, **cuando** el trabajo se repite o llega el repaso diario, **entonces** no se paga otra vez.
  4. **Dado** una foto que no se puede leer (un HEIC, que el servidor aún no decodifica) o un fallo del proveedor, **cuando** se intenta, **entonces** el trabajo termina bien, la foto sigue en la Galería y usable como antes, y se reintenta como mucho 3 veces en total (el intento se cuenta antes de la llamada); después queda `sin_descripcion`. Si el proveedor no llegó a reservar nada (sin presupuesto, proveedores apagados, sin clave), el intento se devuelve y el trabajo para ahí (`sin_proveedor`): la foto no pierde intentos por eso.
  5. **Dado** fotos sin describir (de antes de esta función o con un intento fallido), **cuando** pasa el autopiloto, **entonces** una vez por día local encola un repaso con las más recientes que sigan sin usar, como mucho `GALLERY_DESCRIBE_DAILY`.
  6. **Dado** una foto de categoría Perfil, **cuando** se sube o llega el repaso, **entonces** nunca se describe.
  7. **Dado** una foto descrita o pendiente, **cuando** abre su hoja en la Galería del escritorio, **entonces** ve «Lo que ve el equipo» con la descripción y los ángulos, o «Pendiente de describir. El equipo la mira en su próxima ronda.»; no se puede editar.
- **Brechas código/docs:** HEIC se acepta al subir pero el servidor no tiene decodificador (`pillow-heif`), así que esas fotos no se describen ni se publican; no se probó contra el proveedor real (CI usa un modelo simulado).
- **Cobertura QA:** `test_galeria_fotos.py` (`SwitchesOffTests`, `DescribeTests`), Vitest (`Galeria.test.tsx`, `ajustes.test.ts`).

### GAL-10 · Las fotos que sube sin decir nada arrancan un post <a id="gal-10"></a>

- **Dónde:** backend
- **Estado:** implementado (apagado: `GALLERY_PHOTO_IDEAS_ENABLED=false`; necesita GAL-09 encendida para tener descripciones)
- **Qué hace para Gustavo:** un grupo de fotos que subió sin texto, ya descritas, llega al director junto a sus ideas (`photo_ideas_from_gustavo`): puede construir el post del día sobre ellas. Cuando lo hace, el post sale con esas fotos (todas las del grupo, hasta 8, como publicación de varias imágenes) y todo el equipo sabe qué muestran: redactores, lectores, selección, verificador, reparación, retoque, editor visual y el líder reciben `photo_evidence`. Decir lo que se ve en la foto, o una inferencia pequeña y natural («working from a café today»), ya no cuenta como experiencia inventada. Un hecho concreto que una foto no puede mostrar (un cliente, una cifra, un resultado, una fecha, quiénes son las personas) sigue necesitando su propio respaldo.
- **Reglas:**
  - Se ofrecen los grupos de los últimos 14 días y como mucho 5 (la ventana y el límite de sus ideas), con todas sus fotos sin usar y ninguna esperando descripción. Las fotos de una captura con nota, audio o transcripción no entran, aunque el equipo las haya mandado a la Galería: lo que dijo con ellas es una instrucción suya. Un grupo solo se ofrece si todas sus fotos caben en la lista de la galería que ve el director (12). No se ofrecen en el post extra que él pidió ni cuando una idea suya tiene reservado el día.
  - **Fotos fijas:** el brief guarda `photo_group` y `photo_evidence` (las descripciones, congeladas). La imagen del brief y la elección del editor visual se fijan por código a esas fotos: el editor visual decide orden, alt, recorte y edición segura, pero no puede cambiarlas por otras ni por una infografía o un carrusel. Un retoque que él pida tampoco: puede editar la foto, no reemplazarla.
  - **Si no se pueden usar todas** (borró una, ya no se lee, no pasa la preparación): la pieza se bloquea («Las fotos sobre las que se escribió el post ya no se pueden usar; no sale con otra imagen») en vez de publicarse con otra imagen, porque su texto habla de ellas. Las fotos vuelven a «sin usar». La misma regla está en la compuerta final de publicación (`imagenes.issues`) y en «Desestimar el bloqueo» (`rescate._image`): una tarjeta de reemplazo nunca sale en su lugar. Un grupo sobre el que ya se construyeron dos piezas, terminaran como terminaran (bloqueo, fallo, veto suyo, descarte del líder), deja de ofrecerse, y mientras una pieza se prepara sobre él no se ofrece a otra.
  - **Alt de una foto de `photo_evidence`:** solo para las fotos sobre las que se construyó la pieza, la regla de redacción en primera persona pasa a ser una nota en la razón de la imagen y la foto no se descarta; una fuga de orientación privada y una cifra sobre su trabajo que no consta siguen descartándola ([imágenes](imagenes-en-publicaciones.md)).
  - **Líder:** para un post con `photo_evidence`, Jev recibe `fotos_del_post` (solo las fotos que de verdad están entre las imágenes de la pieza) y su pregunta `inventa` cuenta lo visible en las fotos como respaldo. Los umbrales no cambian.
- **Código:** `galeria_fotos.py` (`photo_ideas`, `used_group`, `with_photos`, `fix_choice`, `unavailable`, `missing`); `editorial._context`, `_run`, `_visual`, `verifier_payload`, `context_hashes` y `PHOTO_RULES`; `editor_visual.fixed` y `FIXED_PHOTOS`; `imagenes.alt_issues` y `candidates` (`description`); `evaluaciones.py`, `retoque.py`, `lider._questions`.
- **Criterios de aceptación:**
  1. **Dado** el interruptor apagado, **cuando** se prepara una pieza, **entonces** el director no recibe `photo_ideas_from_gustavo`, ninguna etapa recibe `photo_evidence`, los prompts son los de antes y el veredicto guarda los tres hashes de contexto de siempre.
  2. **Dado** un grupo de fotos sin texto ya descrito, **cuando** el director lo pone en `ideas_used`, **entonces** el brief guarda `photo_group` y `photo_evidence`, su formato es foto con esas fotos aunque el modelo haya respondido otra cosa, y cada etapa posterior recibe `photo_evidence`.
  3. **Dado** esa pieza, **cuando** se prepara la imagen, **entonces** sale con todas las fotos del grupo, con el alt guardado, y las fotos quedan «elegidas» para ella.
  4. **Dado** que el director no usa ningún grupo, **cuando** se prepara la pieza, **entonces** es una pieza normal: sin `photo_evidence` y con las fotos solo como candidatas de la galería.
  5. **Dado** una pieza construida sobre fotos que ya no se pueden usar, **cuando** llega a la imagen, **entonces** queda bloqueada, sin propuesta, y las fotos vuelven a «sin usar».
  6. **Dado** una foto de `photo_evidence` cuyo alt suena a experiencia, **cuando** se prepara, **entonces** sale con una nota; con una cifra que no consta, se descarta. Una foto descrita en una pieza sin `photo_evidence` conserva la regla de antes.
  7. **Dado** una pieza construida sobre fotos que quedó con una tarjeta de reemplazo, **cuando** él desestima el bloqueo o llega a la compuerta de publicación, **entonces** no se publica.
  8. **Dado** un retoque que pide infografía o carrusel para una pieza así, **cuando** se aplica, **entonces** se rechaza y la pieza conserva sus fotos.
- **Brechas código/docs:** las subidas de la Galería anteriores a la migración `0072` no tienen grupo: se describen y el director ve su descripción en `gallery`, pero no arrancan un post por sí solas. No se midió con el modelo real cuánto baja el bloqueo del verificador y del líder.
- **Cobertura QA:** `test_galeria_fotos.py` (`PhotoIdeasTests`, `PhotoReworkTests`, `SwitchesOffTests`).

## Retiradas

Ninguna.

# Oficina de Barrio AI (PWA)

App React + PWA que sustituye a la oficina pixel-art de `apartamento-agentes`. Muestra la oficina con la actividad real de los 16 roles, supervisa la máquina autónoma (parada total, cuenta, topes, gasto, ventana, feed), las acciones, la publicación diaria (calendario editorial, detalle de cada pieza y veto), los referentes, la red (contactos descubiertos, su clasificación y descarte), el conocimiento y la memoria, conecta la cuenta oficial de LinkedIn y recibe las alertas como notificaciones push.

El contrato con Django está en [`CONTRATO-API.md`](CONTRATO-API.md). La app solo habla con el backend propio (mismo origen), sin secretos, analítica ni llamadas a LinkedIn o a proveedores.

## Desarrollo

Requisitos: Node 24.

```sh
npm install
npm run dev        # http://localhost:5173, con proxy de /api, /admin, /static y /health a http://127.0.0.1:8787
```

El proxy conserva la cabecera `Host`, así que Django ve el mismo origen que el navegador y la comprobación CSRF pasa sin tocar `CSRF_TRUSTED_ORIGINS`. Si Django usa cookies `Secure`, en desarrollo por HTTP no se guardará la sesión.

En `npm run dev` no hay service worker. Para probar la instalación y las notificaciones usa `npm run build && npm run preview` (mismo proxy, puerto 4173) o el despliegue real con HTTPS.

| Script | Qué hace |
| --- | --- |
| `npm run dev` | Servidor de desarrollo con proxy al backend. |
| `npm run build` | `tsc -b` y build de producción en `dist/` (incluye `sw.js` y `manifest.webmanifest`). |
| `npm run preview` | Sirve `dist/` con el mismo proxy. |
| `npm test -- --run` | Vitest + Testing Library (jsdom). Las rutas nuevas del backend se simulan con `src/test/fakeServer.ts`. |
| `npm test -- --run --coverage` | Lo mismo con cobertura (`@vitest/coverage-v8`) en `coverage/`: `lcov-report/index.html`. Solo informe, sin umbrales; CI la publica en el resumen del job. |
| `npm run lint` | ESLint (TypeScript + reglas de hooks). |
| `npm run typecheck` | TypeScript estricto para app, service worker y configuración. |
| `npm run icons` | Regenera los iconos de la PWA (ver abajo). |

## Estructura

- `src/api/`: cliente `fetch` (`credentials: 'same-origin'`, cabecera `X-CSRFToken` desde la cookie `csrftoken`, 401/403 → login, `detail` de los 409), tipos del contrato y consultas con TanStack Query.
- `src/scene/`: la escena. El motor, el plano y los roles vienen de `../compartido/src/scene`; `render.ts` dibuja en canvas con los sprites de LimeZu. En escritorio y tableta `OfficeCanvas.tsx` la pinta a escala entera. En el teléfono (< 900px) es la de la app: `SceneViewport.tsx` ocupa el hueco entre las barras y `camera.ts` (una clase sin React, con la matemática de `compartido/src/scene/viewport.ts`) la mueve: pan, pellizco 1×–3×, inercia, doble toque, tirar para actualizar desde arriba del plano, foco inicial y centrado en lo elegido. `renderer.ts` pinta el plano a 1× fuera de pantalla y lo copia sin suavizado a un canvas con los píxeles reales del dispositivo, así que mover la cámara no renderiza React. `BottomSheet.tsx` es el panel con dos alturas (lo cierra el «atrás» del sistema), `OfficeNarration.tsx` la línea de «ahora» y `frames.ts` el bucle de fotogramas, que se detiene con la escena tapada o la página oculta.
- `src/pages/`: Login, Oficina, Máquina, Acciones, Contenido (calendario editorial) y Pieza (detalle), Referentes, Red (resumen y contactos), Conocimiento, Memoria y Ajustes (LinkedIn oficial y push). `/editorial/<id>`, la URL de las notificaciones de piezas, redirige a `/contenido/<id>`.
- `src/sw.ts`: service worker propio (`injectManifest`). Precarga el shell y los sprites, maneja `push`, `notificationclick` y `pushsubscriptionchange`, avisa a las ventanas abiertas de cada push y nunca cachea `/api/`.
- `src/pwa/updates.ts`: versiones nuevas. Al volver al primer plano se busca una (como mucho una vez por minuto); la recarga espera a que no se pierda nada (ni escribiendo, ni con una hoja o un modal abiertos, ni grabando) y llega al cambiar de vista o al irse la app al fondo.
- `src/components/ui/DialogSheet.tsx`: la hoja única del teléfono (Modal, ConfirmModal, captura y fotos): sube desde abajo, se arrastra para cerrarla, se coloca sobre el teclado de iOS (`visualViewport`) y bloquea la página de detrás (`scrollLock.ts`). Desde 640px es la tarjeta centrada.
- `src/components/ui/PullToRefresh.tsx`: tirar para actualizar en el teléfono, para todas las vistas (`useNoPullToRefresh()` lo apaga en una).
- `src/components/routeMotion.tsx`: cómo cambian las vistas en el teléfono (aparecer y subir entre vistas de la barra, entrar desde la derecha un detalle, salir hacia la derecha al volver), con `element.animate()` y sin dejar nunca una vista bloqueada si una animación no termina. La píldora de la barra inferior, el salto del icono, el balanceo de la campana y la entrada del login son CSS (`styles/global.css`); todo se apaga con `prefers-reduced-motion`.
- `src/lib/navTrail.ts` + `components/ui/BackLink.tsx` (el «‹» vuelve a la vista desde la que se abrió) y `src/lib/scrollMemory.ts` (cada vista recuerda su scroll).
- `src/pages/calendario/`: en el teléfono el Calendario es el de la app. `Pager.tsx` desliza la semana o el mes siguiendo el dedo (no toma un toque que empieza en el borde izquierdo ni uno vertical) y `period.ts` separa el periodo en pantalla del día elegido, que solo cambia al tocar uno; «Hoy» lo devuelve, y lo recuerda por entrada del historial (abrir una pieza y volver deja la semana a la que había deslizado). `PlanSemana.tsx` es «La semana» (tipo GASP de cada día; volver a planear pide confirmar su coste). `Veto.tsx` envía el veto en cuanto se confirma, sin el «Deshacer» de 5 s de la app: en la web un veto retenido se podía perder sin verse (página oculta, recarga por versión nueva) y un veto perdido es un post que sale contra la decisión de Gustavo; si falla, el error queda en la hoja y confirmar otra vez lo reintenta.
- `src/lib/media.ts`: los cortes del teléfono (`PHONE_LAYOUT` < 900px, `PHONE_SHEETS` < 640px) y `useMedia`, que se actualiza al girar o redimensionar. Lo que solo cambia en el teléfono (tarjetas recogidas con «Ver más», deslizar, listas de opciones, el filtro de Notificaciones, la hoja de captura sencilla) se decide con él; los tests, sin `stubMedia`, ven el escritorio.
- `src/pages/personas/`: en el teléfono la primera pestaña de Personas es `Conexiones.tsx`, como en la app (el escritorio conserva `Barrio.tsx` y su embudo). `useTouchDrag.ts` es el arrastre de Oportunidades con el dedo: una pulsación larga levanta la tarjeta y cada etapa es zona de destino; hasta que se levanta, un dedo que se mueve es scroll, y el cambio se envía una sola vez.
- `src/pages/galeria/`: `PhotoViewer.tsx` es el visor a pantalla completa (deslizar, pellizcar o tocar dos veces, mover la foto ampliada, arrastrar para cerrar; flechas y Esc), `usePhotoUpload.ts` + `UploadProgress.tsx` la subida de diez en diez con su progreso y «Reintentar» solo lo que falta, y `usePhotoBrowser.ts` qué foto tiene la hoja abierta y cuál queda al cerrar el visor. Los usan Ajustes › Fotos de perfil y la Galería del escritorio.
- `src/pages/ajustes/Maquina.tsx`: «Conectar LinkedIn» abre la pantalla del navegador del servidor (`/conectar/`, que el service worker deja pasar) y sigue preguntando cómo va; en la app instalada lo hace con un enlace que se toca.
- `src/pages/turno/`: Tu turno como en la app. Las reglas de cada tarjeta (título, resumen, qué acción pregunta antes y qué envía, los avisos, qué hace cada deslizamiento) vienen de `compartido/src/logic/turnoCard.ts`; `SwipeableCard.tsx` + `swipe.ts` (deslizar con el dedo), `exits.ts` (check, pausa y recogida al resolver; la lista y sus contadores esperan a que la tarjeta se vaya) y `heldCount.ts` (el contador de la Bandeja también espera).
- `src/pages/resultados/`: Resultados como en la app, en tres pestañas en la URL (`?pestana=linkedin|mensual`; `#revision-mensual` abre la revisión): `Panorama.tsx` (en el teléfono «Periodo» es un control segmentado), `AnaliticaLinkedin.tsx` (periodos de LinkedIn, rango propio en una hoja, gráfico diario que se lee tocando o con las flechas) y `RevisionMensual.tsx` (decidir, editar, rechazar y revertir cada cambio con las reglas de Tu turno; «Generar ahora» con su coste y un `request_id` por intento). El «ⓘ» de cada cifra (`components/ui/Definition.tsx`) es una hoja en el teléfono; las cifras cuentan y las barras crecen la primera vez que se ven (`components/ui/CountUp.tsx`, `resultados.css`), nada de eso con movimiento reducido. Con el dedo, la primera barra tocada del gráfico de impresiones dice su cifra y la segunda abre la pieza.
- `public/assets/`: arte original de LimeZu, copiado tal cual con su `CREDITS.txt`.

### Escena y estado real

Cada personaje refleja `GET /api/v1/oficina/actividad`:

- `trabajando`: animación de lectura (trabajo), monitor encendido y luz verde.
- `en_espera`: animación idle. Solo estos personajes dan los paseos ambientales a la cocina o al pasillo.
- `diseno`: figura atenuada e inmóvil con la etiqueta «en diseño».
- Sin dato: figura quieta y aviso en el panel. Nunca se simula trabajo.

Relaciones (`relaciones_comunidad`, `conversaciones_inbox`) se sienta en las dos sillas doradas de la mesa de la cocina. Operación (`operador_cuenta`, un servicio, no un agente de IA) está junto a la puerta, con un mueble bajo y la impresora. El paquete solo trae 13 personajes, así que los tres roles nuevos reutilizan las hojas `person5`, `person10` y `person4` en otras zonas del mapa.

Con `prefers-reduced-motion` la escena queda quieta, la cámara y el panel saltan en vez de deslizarse y la línea de «ahora» ni se mueve ni se retira.

## Iconos

`scripts/generate-icons.mjs` usa `sharp` para tomar el fotograma frontal de `public/assets/person0-idle_anim.png`, recortarlo a sus píxeles visibles y escalarlo por un factor entero con *nearest-neighbor* sobre el verde de la oficina. Genera en `public/icons/`:

- `icon-192.png` e `icon-512.png`;
- `icon-maskable-512.png`, con el personaje dentro de la zona segura;
- `apple-touch-icon.png` (180 px) y `favicon-32.png`;
- `badge-96.png`, una silueta blanca para la insignia de notificación en Android.

Además genera las imágenes de arranque del iPhone (`public/icons/arranque/`, papel con el isotipo, 13 tamaños en vertical) que `index.html` enlaza con `apple-touch-startup-image`; no se precargan en el service worker. El manifest fija `orientation: portrait`, como la app.

Los PNG generados se versionan, así que el build no necesita ejecutar el script.

## Notificaciones push

En **Ajustes**, «Activar notificaciones» pide permiso, obtiene la clave VAPID (`GET /api/v1/push/key`), suscribe el service worker y envía `PushSubscription.toJSON()` al backend. El permiso se pide antes de cualquier petición de red porque iOS solo lo muestra dentro del gesto del usuario.

En iPhone o iPad (iOS 16.4 o posterior), Web Push solo funciona con la app añadida a la pantalla de inicio: Safari → Compartir → «Añadir a pantalla de inicio». La propia pantalla de Ajustes lo explica, y en Safari la entrada y la app muestran una pista descartable con esos pasos. En la app instalada con el permiso sin pedir, una tarjeta «Activa las notificaciones» lo pide dentro del toque.

Con el permiso ya concedido, cada arranque con la sesión confirmada comprueba la suscripción y la vuelve a enviar en silencio (`syncPushSubscription`); si el navegador la renueva (`pushsubscriptionchange`), el service worker se suscribe otra vez y la guarda, o se lo pide a una ventana abierta. Cerrar sesión borra antes la suscripción de este dispositivo.

El service worker muestra `{title, body}` sin `tag` (cada aviso se ve; el servidor ya deduplica), guarda `url` y el tag en `data`, y avisa a las ventanas abiertas para que recarguen Notificaciones y la Bandeja. Al tocarla, enfoca una ventana que ya esté en esa URL, navega una ventana de la app o abre una nueva. Solo acepta URLs del mismo origen.

## Despliegue

```sh
# Desde la raíz del repositorio: la PWA importa ../compartido (código compartido con la app nativa).
docker build -f oficina/Dockerfile -t barrio-oficina .
```

Los tipos, endpoints, hooks y la lógica pura de la API viven en `../compartido/src` y los comparte la app nativa (`../movil`). Los módulos de `src/api/*`, `src/lib/format.ts` y similares los reexportan, así que los imports de la PWA no cambian. El `.dockerignore` de la raíz deja solo `oficina/` y `compartido/` en el contexto.

El `Dockerfile` es multi-etapa: compila con `node:24-alpine` y copia `dist/` a `/srv` de una imagen `caddy:2`. El Caddyfile de producción se escribe aparte. Para que la PWA funcione, ese Caddyfile debe:

- servir `/srv` con `try_files {path} /index.html`, para que las rutas del cliente (`/maquina`, `/acciones`…) abran la app;
- reenviar `/api/*`, `/admin/*`, `/static/*` y `/health` a Django;
- servir `sw.js`, `index.html` y `manifest.webmanifest` con `Cache-Control: no-cache`, para que las actualizaciones lleguen; los ficheros de `/_app/` llevan hash y admiten caché larga;
- usar HTTPS, que es obligatorio para service workers y push.

Los recursos con hash están en `/_app/` porque `/assets/` contiene los sprites y `/static/` pertenece a Django.

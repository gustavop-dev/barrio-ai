# App móvil: instalación (`APP`)

Cómo se compila e instala la app nativa de 0ff1ce, a qué servidor se conecta, qué permisos pide y qué falta para que todo funcione en un teléfono real.

- **Código:** `movil/eas.json`, `movil/app.json`, `movil/app.config.js`, `movil/src/api/config.ts`, `movil/src/api/transport.ts`, `movil/src/api/token.ts`, `movil/package.json`, `movil/jest.config.js`; CI `.github/workflows/barrio-ai.yml` (trabajo `movil`), `.github/workflows/eas-update.yml` y `.github/workflows/eas-ios.yml`.
- **Documentación:** [`movil/README.md`](../../movil/README.md), [`movil/AGENTS.md`](../../movil/AGENTS.md), [`docs/testflight.md`](../testflight.md), [`app-movil-backend.md`](../../agentes-linkedin/infra/docs/app-movil-backend.md).

## Resumen

| ID | Función | Dónde | Estado |
| --- | --- | --- | --- |
| [APP-01](#app-01) | Compilar e instalar la app (APK) | app | funciona |
| [APP-02](#app-02) | A qué oficina se conecta | app | funciona |
| [APP-03](#app-03) | Nombre, icono y paquete | app | funciona |
| [APP-04](#app-04) | Permisos del teléfono | app | parcial |
| [APP-05](#app-05) | Instalar una versión nueva sin perder la sesión | app | funciona |
| [APP-06](#app-06) | Probar con Expo Go | app | funciona |
| [APP-07](#app-07) | Build de desarrollo | app | no implementado |
| [APP-08](#app-08) | Mensajes de error de red en español | app | funciona |
| [APP-09](#app-09) | App para iPhone (TestFlight) | app | implementado; falta la cuenta de Apple |
| [APP-10](#app-10) | Comprobaciones automáticas de la app | app | funciona |
| [APP-11](#app-11) | Actualizaciones OTA sin reinstalar | app | funciona |

---

### APP-01 · Compilar e instalar la app (APK) <a id="app-01"></a>

- **Dónde:** app
- **Estado:** funciona
- **Qué hace para Gustavo:** compila la app en la nube de Expo y la instala en su Android con un enlace o un QR.
- **Código:** `movil/eas.json` (perfil `preview`: `distribution: internal`, `android.buildType: apk`; perfil `production`: `app-bundle`, `autoIncrement`); `extra.eas.projectId` en `app.json`.
- **Criterios de aceptación:**
  1. **Dado** la cuenta de Expo de Gustavo (`owner: gustavoperez`) y el proyecto `704ea73a-9382-4918-b361-ea6d83bd582e`, **cuando** ejecuta `npx eas-cli@latest build -p android --profile preview`, **entonces** la build termina (unos 10–15 minutos) y da un enlace y un QR para descargar el APK.
  2. **Dado** el APK, **cuando** lo abre en el teléfono y permite «instalar apps desconocidas», **entonces** queda instalada como «0ff1ce» con su icono.
  3. **Dado** la build, **cuando** compila, **entonces** lo hace solo para `arm64-v8a` (`ORG_GRADLE_PROJECT_reactNativeArchitectures`), para que Skia no se quede sin memoria en la máquina gratuita de EAS.
  4. **Dado** el perfil `production`, **cuando** se compila, **entonces** produce un `.aab` para Google Play e incrementa el número de build solo.
- **Brechas código/docs:** `movil/README.md` también dice, en otra sección, que «No hay cuentas de Expo ni builds de EAS hechas» y propone el paquete `co.projectapp.oficina`; ya hay proyecto de EAS y el paquete es `co.projectapp.office`.
- **Cobertura QA:** el APK x86_64 de la QA se compila e instala en cada ejecución de `qa-movil.yml`; APP-01.1–4 (EAS) sin prueba · 2026-11-08

### APP-02 · A qué oficina se conecta <a id="app-02"></a>

- **Dónde:** app
- **Estado:** funciona
- **Qué hace para Gustavo:** la app instalada habla con su oficina real; para desarrollo se puede apuntar a otro servidor.
- **Código:** `movil/src/api/config.ts` (`EXPO_PUBLIC_API_URL`, por defecto `https://office.projectapp.co`, sin barra final), `eas.json` (los dos perfiles fijan esa URL).
- **Criterios de aceptación:**
  1. **Dado** la build de `preview` o `production`, **cuando** hace cualquier petición, **entonces** va a `https://office.projectapp.co/api/v1/…` con `Authorization: Bearer <token>`, sin cookies ni `X-CSRFToken`.
  2. **Dado** `EXPO_PUBLIC_API_URL=https://otro.ejemplo` al arrancar Metro (o en `movil/.env.local`), **cuando** se empaqueta, **entonces** la app usa esa URL; cambiarla exige reiniciar con `--clear`.
  3. **Dado** las imágenes privadas, el audio y el enlace a la PWA para conectar LinkedIn, **cuando** se construyen, **entonces** usan la misma URL base.
  4. **Dado** Ajustes › Sesión, **cuando** lo abre, **entonces** ve «Oficina: office.projectapp.co».
- **Brechas código/docs:** —
- **Cobertura QA:** pendiente

### APP-03 · Nombre, icono y paquete <a id="app-03"></a>

- **Dónde:** app
- **Estado:** funciona
- **Qué hace para Gustavo:** la app se reconoce en el teléfono como 0ff1ce.
- **Código:** `movil/app.json` (`name: 0ff1ce`, `slug: oficina-0ff1ce`, `scheme: oficina0ff1ce`, `version: 0.1.0`, `android.package: co.projectapp.office`, icono adaptativo, `orientation: portrait`, pantalla de inicio).
- **Criterios de aceptación:**
  1. **Dado** la app instalada, **cuando** mira la pantalla de inicio, **entonces** ve «0ff1ce» con el icono adaptativo (fondo `#0FF1CE`) y, en Android 13+, el icono monocromo.
  2. **Dado** que la abre, **cuando** carga, **entonces** ve la pantalla de inicio de la marca hasta que cargan las fuentes y se conoce la sesión.
  3. **Dado** un enlace `oficina0ff1ce://…`, **cuando** lo abre, **entonces** abre la app.
  4. **Dado** la app, **cuando** gira el teléfono, **entonces** se queda en vertical.
  5. **Dado** Ajustes › Sesión, **cuando** lo abre, **entonces** ve «Versión: app 0.1.0».
- **Brechas código/docs:** la versión mostrada es la de `app.json`; el número de build de EAS no aparece en ninguna parte.
- **Cobertura QA:** APP-03.3 en `movil/.maestro/02-navegacion.yaml` (`oficina0ff1ce://tu-turno` y una pieza) · el resto sin prueba E2E · 2026-11-08 · pasa

### APP-04 · Permisos del teléfono <a id="app-04"></a>

- **Dónde:** app
- **Estado:** parcial
- **Qué hace para Gustavo:** la app pide el micrófono, la cámara y las notificaciones cuando hacen falta, explicando para qué.
- **Código:** `app.json` (permisos Android `RECORD_AUDIO`, `MODIFY_AUDIO_SETTINGS`, `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_MEDIA_PLAYBACK`; textos de `expo-audio` y `expo-image-picker`), `movil/src/capture/*`, `movil/src/push/register.ts`.
- **Criterios de aceptación:**
  1. **Dado** el micrófono, **cuando** va a grabar por primera vez, **entonces** la app explica antes «Para grabar, 0ff1ce necesita el micrófono» y después aparece el aviso del sistema ([CAP-13](captura.md#cap-13)).
  2. **Dado** la cámara, **cuando** pulsa «Tomar foto» por primera vez, **entonces** aparece el aviso del sistema y, si lo niega, una explicación con una forma de ir a los ajustes. **Hoy:** aparece el aviso sin explicación previa y, si lo niega, solo una línea roja sin botón a los ajustes.
  3. **Dado** las fotos, **cuando** pulsa «Galería», **entonces** se abre el selector de fotos del sistema sin pedir permiso.
  4. **Dado** las notificaciones, **cuando** entra en la app por primera vez, **entonces** se explica para qué antes del aviso del sistema. **Hoy falla:** el aviso del sistema aparece nada más entrar ([PUS-07](notificaciones-push.md#pus-07)).
  5. **Dado** iOS, **cuando** se pidan permisos, **entonces** se usan los textos «0ff1ce usa el micrófono solo mientras grabas un audio para el equipo.», «0ff1ce usa la cámara solo para tomar la foto que adjuntas a una captura.» y «0ff1ce abre tus fotos solo para adjuntar las que elijas a una captura.».
- **Brechas código/docs:** no se pudo comprobar el manifiesto final de Android (si quedan declarados `CAMERA` y `POST_NOTIFICATIONS`, que suelen venir de las bibliotecas).
- **Cobertura QA:** pendiente

### APP-05 · Instalar una versión nueva sin perder la sesión <a id="app-05"></a>

- **Dónde:** app
- **Estado:** funciona
- **Qué hace para Gustavo:** instala la build nueva encima de la anterior y sigue dentro.
- **Código:** token en `expo-secure-store` (`oficina.token-dispositivo`), mismo paquete `co.projectapp.office`.
- **Criterios de aceptación:**
  1. **Dado** la app instalada con sesión, **cuando** instala un APK nuevo del mismo paquete y firma, **entonces** al abrirla sigue dentro sin escribir la contraseña.
  2. **Dado** que desinstala la app, **cuando** la vuelve a instalar, **entonces** tiene que entrar de nuevo y el dispositivo viejo queda en la lista hasta que lo cierre ([ACC-09](acceso.md#acc-09)).
- **Brechas código/docs:** — (desde [APP-11](#app-11), solo los cambios nativos exigen un APK nuevo; los de JavaScript llegan como actualización OTA).
- **Cobertura QA:** pendiente

### APP-06 · Probar con Expo Go <a id="app-06"></a>

- **Dónde:** app
- **Estado:** funciona
- **Qué hace para Gustavo:** prueba la app en su Android sin compilar, con Expo Go.
- **Código:** `movil/README.md` («Probarla en tu Android con Expo Go»), `npx expo start --tunnel`.
- **Criterios de aceptación:**
  1. **Dado** Expo Go en Android, **cuando** escanea el QR de `npx expo start --tunnel`, **entonces** la app abre, entra con su usuario y funcionan la interfaz, los gestos, las vibraciones, la grabación, la cámara y las fotos privadas.
  2. **Dado** Expo Go en Android, **cuando** abre Ajustes › Notificaciones, **entonces** ve «Expo Go no recibe avisos push en Android: llegan con la build de desarrollo.» (los avisos remotos no llegan en Expo Go).
- **Brechas código/docs:** en Expo Go también se aplica el fallo de subida de audio y fotos ([CAP-04](captura.md#cap-04)), porque también usa `expo/fetch`.
- **Cobertura QA:** pendiente

### APP-07 · Build de desarrollo <a id="app-07"></a>

- **Dónde:** app
- **Estado:** no implementado
- **Qué hace para Gustavo:** tendría una build propia para desarrollar con avisos push reales, como pide el README.
- **Código:** no existe. `eas.json` no tiene perfil `development` y `package.json` no incluye `expo-dev-client`.
- **Criterios de aceptación:**
  1. **Dado** `npx eas-cli@latest build --profile development -p android`, **cuando** se ejecuta, **entonces** produce una build de desarrollo instalable.
  2. **Dado** esa build, **cuando** se conecta a Metro, **entonces** recarga al guardar como en Expo Go y recibe avisos push reales.
- **Brechas código/docs:** `movil/README.md` («Necesitará una build de desarrollo») manda usar `eas build --profile development`, que no existe en `eas.json`.
- **Cobertura QA:** pendiente

### APP-08 · Mensajes de error de red en español <a id="app-08"></a>

- **Dónde:** app
- **Estado:** funciona
- **Qué hace para Gustavo:** cuando el teléfono no tiene conexión, cada pantalla le dice en español que no hay conexión.
- **Código:** `compartido/src/api/errors.ts` (`errorMessage`), `movil/src/auth/loginProblems.ts`, `movil/src/auth/session.tsx`; `expo/src/winter/fetch/FetchErrors.ts` (`FetchError extends Error`).
- **Criterios de aceptación:**
  1. **Dado** el teléfono en modo avión, **cuando** cualquier pantalla falla al cargar, **entonces** muestra «No hay conexión con el servidor. Comprueba tu red.».
  2. **Dado** una acción que falla sin conexión (vetar, responder, enviar), **cuando** vuelve el error, **entonces** el mensaje está en español.
  3. **Dado** cualquier error, **cuando** se muestra, **entonces** nunca aparece texto técnico en inglés (`fetch failed: …`, `Unsupported FormDataPart implementation`).
  4. **Dado** la barra superior, **cuando** no hay red, **entonces** muestra «Sin conexión. Mostrando lo último que cargó.» (esto ya funciona, con NetInfo).
- **Brechas código/docs:** —
- **Cobertura QA:** APP-08.3 en `movil/.maestro/01-entrada.yaml` (sin conexión, la entrada en español, nunca «fetch failed») · APP-08.1–3 en `movil/src/api/transport.test.ts` (FetchError → NetworkError) · APP-08.4 en `movil/.maestro/02-navegacion.yaml` · 2026-11-08 · pasa

### APP-09 · App para iPhone (TestFlight) <a id="app-09"></a>

- **Dónde:** app
- **Estado:** implementado; sin compilar todavía, porque falta la cuenta del Apple Developer Program del dueño ([`docs/testflight.md`](../testflight.md)).
- **Qué hace para Gustavo:** tiene 0ff1ce en su iPhone y en los del equipo por TestFlight, del mismo código que el APK, con las mismas actualizaciones OTA y los avisos push por APNs.
- **Código:**
  - `movil/app.config.js` (`withIos`, solo con `OFFICE_IOS=1`): `bundleIdentifier` leído de `eas.json`, `usesNonExemptEncryption: false`, `CFBundleAllowMixedLocalizations`, y en iOS sin el modo de audio en segundo plano ni el texto de Face ID.
  - `movil/eas.json`: `build.*.ios.env.OFFICE_IOS`; `preview.ios` con `distribution: store`, `environment: preview` y `autoIncrement`; `submit.production.ios` con `bundleIdentifier` y `language`, y `submit.preview`.
  - `.github/workflows/eas-ios.yml`: build y envío a TestFlight, a mano.
  - `.github/workflows/eas-update.yml`: el paso de iOS, con la variable `ASC_APP_ID`.
  - `movil/src/push/register.ts` (`deviceName`): el modelo del iPhone.
  - `movil/src/capture/recorder.tsx` (`PLAYBACK_MODE`).
  - `movil/src/turno/TuTurnoScreen.tsx` (`automaticallyAdjustKeyboardInsets`).
- **Depende de:**
  - la cuenta del Apple Developer Program;
  - el primer build y el primer envío, interactivos, hechos por el dueño;
  - el secreto `EXPO_TOKEN` y la variable del repositorio `ASC_APP_ID`.
- **Criterios de aceptación:**
  1. **Dado** la configuración evaluada sin `OFFICE_IOS` (builds y OTA de Android, QA), **cuando** se calcula, **entonces** es `app.json` tal cual y el fingerprint de Android no cambia. Los APK instalados siguen recibiendo OTA.
  2. **Dado** el perfil `preview` de iOS, **cuando** el dueño lanza «iOS a TestFlight (a mano)», **entonces** EAS compila una build de tienda con el canal `preview` y un número de build mayor que el anterior. Luego la envía a TestFlight sin preguntar por el cifrado.
  3. **Dado** que falta `EXPO_TOKEN` o `ASC_APP_ID`, **cuando** se lanza ese workflow, **entonces** termina en rojo sin llamar a EAS y dice «Faltan credenciales de iOS» y cuál falta.
  4. **Dado** una persona en el grupo interno de TestFlight, **cuando** Apple termina de procesar la build, **entonces** puede instalar 0ff1ce desde TestFlight, sin revisión de Apple.
  5. **Dado** la variable `ASC_APP_ID` y un push a `main` que cambia la app, **cuando** corre «Actualización OTA (preview)», **entonces** publica también para iOS, con `OFFICE_IOS=1`, y el iPhone la recibe al abrir la app.
  6. **Dado** un iPhone con sesión y avisos permitidos, **cuando** se registra, **entonces** envía su token de Expo con el nombre de su modelo («iPhone 15 Pro», no «iPhone») y recibe los avisos por APNs. No crea ningún canal de Android.
  7. **Dado** el interruptor de silencio del iPhone activado, **cuando** se reproduce un audio en la app, **entonces** se oye, igual que en Android.
  8. **Dado** Tu turno con el teclado abierto en una respuesta, **cuando** escribe, **entonces** el campo queda a la vista por encima del teclado.
- **Brechas código/docs:**
  - Todavía no hay ninguna build de iOS.
  - Solo se puede comprobar en un iPhone real:
    - los avisos push;
    - la vista remota de LinkedIn en el navegador de la app;
    - el teclado en Tu turno y en Ajustes › Mi perfil;
    - las áreas seguras;
    - la grabación con interrupciones (una llamada);
    - la cámara y las fotos HEIC.
  - Tampoco está comprobado que el fingerprint de iOS calculado en Linux para las OTA coincida con el del build (`eas fingerprint:compare`).
  - La QA (`qa-movil.yml`) solo compila Android.
  - APP-09.1 y APP-09.6–7 tienen pruebas de Jest: `src/appConfig.test.ts`, `src/push/push.test.ts` y `src/capture/recorder.test.tsx`.
- **Cobertura QA:** pendiente

### APP-10 · Comprobaciones automáticas de la app <a id="app-10"></a>

- **Dónde:** app
- **Estado:** funciona
- **Qué hace para Gustavo:** cada PR que toca la app o el código compartido pasa tipos, lint, pruebas y un empaquetado de Android antes de fusionarse, y dice qué parte del código cubren las pruebas.
- **Código:** `.github/workflows/barrio-ai.yml`, trabajo `movil` (`npm ci && npm run typecheck && npm run lint && npm run test:cobertura -- --ci && npx expo export --platform android`); `movil/jest.config.js` (cobertura de `movil/src` y `compartido/src`); `.github/scripts/cobertura.py` (tabla del resumen).
- **Criterios de aceptación:**
  1. **Dado** un PR que cambia `movil/`, `compartido/`, el workflow o `.github/scripts/`, **cuando** corre CI, **entonces** pasa el trabajo `movil` completo.
  2. **Dado** un PR que no toca esas carpetas, **cuando** corre CI, **entonces** el trabajo `movil` se salta.
  3. **Dado** CI, **cuando** termina, **entonces** no compila ninguna build de EAS: el APK se compila a mano.
  4. **Dado** el trabajo `movil`, **cuando** terminan las pruebas, **entonces** su resumen muestra «Cobertura · movil + compartido» con sentencias, ramas, funciones y líneas de `movil/src/`, `compartido/src/` y el total, y el informe completo (lcov y HTML) queda en el artefacto `cobertura-movil`.
  5. **Dado** una cobertura más baja que la anterior, **cuando** corre CI, **entonces** el trabajo no falla por eso: la cobertura es solo informe, sin umbrales.
- **Brechas código/docs:** las pruebas de la app simulan `fetch` (`movil/src/test/server.ts`), así que no cubren el comportamiento real de `expo/fetch` (multipart y errores de red). El filtro de rutas del workflow no incluye `docs/`: un PR solo de documentación no dispara CI.
- **Cobertura QA:** pendiente

### APP-11 · Actualizaciones OTA sin reinstalar <a id="app-11"></a>

- **Dónde:** app
- **Estado:** funciona
- **Qué hace para Gustavo:** los cambios de pantallas, textos y lógica llegan solos a la app instalada, sin compilar ni reinstalar el APK. Solo los cambios nativos piden un APK nuevo.
- **Código:** `expo-updates` en `movil/package.json`; `movil/app.json` (`updates.url: https://u.expo.dev/704ea73a-9382-4918-b361-ea6d83bd582e`, `runtimeVersion: { policy: "fingerprint" }`); `movil/eas.json` (`channel: preview` y `channel: production`); `.github/workflows/eas-update.yml` (`eas update --branch preview --environment preview --platform android`, y lo mismo con `--platform ios` y `OFFICE_IOS=1` cuando existe la variable `ASC_APP_ID`: [APP-09](#app-09)).
- **Depende de:** el secreto `EXPO_TOKEN` del repositorio y un APK compilado con este código. Los APK anteriores no tienen `expo-updates` y no reciben nada.
- **Criterios de aceptación:**
  1. **Dado** un APK del perfil `preview`, **cuando** se compila, **entonces** lleva el canal `preview` y una `runtimeVersion` calculada con la política `fingerprint`. Uno del perfil `production` lleva el canal `production`.
  2. **Dado** un push a `main` que cambia `movil/src` o `compartido/src`, **cuando** corre «Actualización OTA (preview)», **entonces** pasa tipos, lint y pruebas y publica una actualización Android en la rama `preview`, con el asunto del commit como mensaje.
  3. **Dado** un push a `main` que solo cambia archivos `.md` o `movil/diseno-movimiento/`, **cuando** llega a GitHub, **entonces** no se publica nada.
  4. **Dado** que los tipos, el lint o las pruebas fallan en ese commit, **cuando** corre el workflow, **entonces** termina en rojo sin publicar.
  5. **Dado** que no existe el secreto `EXPO_TOKEN`, **cuando** corre el workflow, **entonces** termina en verde con el aviso «Actualización OTA omitida» y no publica nada.
  6. **Dado** un APK `preview` instalado y una actualización nueva publicada solo con cambios de JavaScript, **cuando** Gustavo cierra la app del todo y la abre, como mucho dos veces, **entonces** ve el cambio sin reinstalar y sin perder la sesión.
  7. **Dado** un cambio nativo (un módulo nativo nuevo, un plugin, un campo nativo de `app.json` o un `script` de `package.json`), **cuando** se publica su actualización, **entonces** tiene otro fingerprint y no llega a los APK anteriores, que siguen funcionando con su propio código.
  8. **Dado** el teléfono sin conexión o EAS caído, **cuando** abre la app, **entonces** arranca enseguida con el código que ya tenía (`checkAutomatically: ON_LOAD`, `fallbackToCacheTimeout: 0`).
  9. **Dado** una actualización mala, **cuando** se ejecuta `npx eas-cli@latest update:rollback` o `update:roll-back-to-embedded --branch preview`, **entonces** en el siguiente arranque los teléfonos vuelven a la actualización anterior o al código del APK.
  10. **Dado** un push a `main` cuya app depende de cambios de backend (`agentes-linkedin/`, sin contar los `.md`) que el servidor aún no corre, **cuando** corre el workflow, **entonces** espera, consultando `https://office.projectapp.co/health` cada minuto, a que el campo `revision` sea ese commit o uno posterior, y entonces publica solo, sin que nadie lo lance a mano. Si en unas 5 horas el despliegue no llega, termina en rojo sin publicar (GitHub avisa por correo) y se publica a mano después de desplegar. Una ejecución manual publica siempre.
  11. **Dado** el repositorio, **cuando** se revisa, **entonces** no contiene el token de Expo ni ningún otro secreto: el workflow lo lee de `secrets.EXPO_TOKEN` y solo lo pasa al paso que publica.
- **Brechas código/docs:** la rama `production` no se publica sola: cuando haya builds de producción, se publica a mano (`movil/README.md`, «Actualizaciones OTA»).
- **Cobertura QA:** pendiente

## Retiradas

Ninguna.

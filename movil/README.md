# 0ff1ce móvil

Es la app nativa de la oficina de 0ff1ce, hecha con Expo SDK 58, React Native 0.88 y Expo Router. Tiene el mismo diseño y las mismas funciones que la PWA (`../oficina`), pero con gestos, vibraciones y avisos nativos. Se prueba en Android con **Expo Go**, sin compilar nada, y se instala como APK. Al iPhone llega por TestFlight, del mismo código: [«iPhone (TestFlight)»](#iphone-testflight) y la guía del dueño de la cuenta de Apple, [`docs/testflight.md`](../docs/testflight.md).

En esta fase ya funcionan:

- la estructura de la app: barras de arriba y de abajo, botón de captura y navegación;
- la entrada con el token del dispositivo;
- **Tu turno**, completo, con acciones deslizando la tarjeta;
- **la captura**: mantener pulsado para grabar, foto, nota y envío con «Deshacer»;
- el registro de avisos push;
- **Galería**, **Ajustes** y **Notificaciones**, completas;
- **Calendario** (Mes, Semana y Lista, deslizando la semana o el mes y con el panel del día en una hoja) y **el detalle de una pieza**, con el veto y su «Deshacer»;
- **Resultados**, en dos pestañas: «Panorama» (el resumen de la semana y las cuatro preguntas) y «Analítica de LinkedIn» (la analítica de la cuenta de 7, 14, 28, 90 o 365 días, o de un periodo personalizado).

Las demás vistas (Oficina, Personas y la ficha de una persona) se ven por ahora como «En construcción».

## Probarla en tu Android con Expo Go (desde este portátil con WSL)

1. Instala **Expo Go** desde Google Play. No necesitas cuenta de Expo para esto.
2. En el portátil, dentro de WSL:

   ```bash
   cd movil
   npm ci                 # la primera vez, o cuando cambie package-lock.json
   npx expo start --tunnel
   ```

3. Escanea el código QR de la terminal con la app Expo Go. En Android, Expo Go trae su propio lector de QR.
4. Entra con tu usuario y tu contraseña de Django. El teléfono queda registrado como un dispositivo de tu cuenta y guarda su token en el almacén seguro del sistema.

**Por qué `--tunnel`.** Metro, el servidor que entrega el código a Expo Go, corre dentro de WSL, y WSL tiene una red propia detrás de Windows. Por eso el teléfono no alcanza la IP de WSL aunque esté en la misma wifi. El túnel publica Metro en una URL pública temporal que el teléfono sí alcanza.

- La primera vez, Expo puede pedir instalar `@expo/ngrok`. Acepta.
- No hace falta abrir puertos en Windows ni iniciar sesión en Expo.
- Si el túnel va lento, `npx expo start --lan` funciona solo si configuras WSL en modo de red *mirrored* (`networkingMode=mirrored` en `%UserProfile%\.wslconfig`) y permites el puerto 8081 en el firewall de Windows.

Con la app abierta:

- al guardar un archivo, la app se recarga sola;
- al agitar el teléfono, se abre el menú de desarrollo;
- `r` en la terminal recarga la app.

### A qué oficina se conecta (`EXPO_PUBLIC_API_URL`)

Por defecto la app habla con la oficina real, `https://office.projectapp.co`, con tu usuario de siempre. Para usar otro backend, por ejemplo el Django de este portátil:

```bash
EXPO_PUBLIC_API_URL=https://tu-backend.example npx expo start --tunnel
```

También puedes crear `movil/.env.local` (no se sube al repositorio) con una línea `EXPO_PUBLIC_API_URL=https://…`.

- El valor queda fijo al empaquetar la app: tras cambiarlo, reinicia con `npx expo start --tunnel --clear`.
- El teléfono tiene que poder alcanzar esa URL. `localhost` o `127.0.0.1` apuntan al propio teléfono.
- Para el Django de este portátil, expón `127.0.0.1:8787` con un túnel HTTPS y pon esa URL.

## Instalarla en tu teléfono como app (APK con EAS Build)

Expo Go sirve para desarrollar. Para tener 0ff1ce en la pantalla de inicio, con su icono y su nombre, se compila un APK en la nube de Expo (EAS Build). Se compila en sus servidores, no en este portátil. `eas.json` ya trae dos perfiles:

- `preview`: un APK para instalar directamente en tu Android.
- `production`: el `.aab` para Google Play, cuando toque.

En iOS los mismos perfiles compilan para TestFlight: ver [«iPhone (TestFlight)»](#iphone-testflight).

La primera vez, en `movil/`:

```
npx eas-cli@latest login                 # tu cuenta de Expo (la misma de `expo start`)
npx eas-cli@latest init                  # crea el proyecto en expo.dev y escribe su projectId en app.json
npx eas-cli@latest build -p android --profile preview
```

El build tarda unos 10 a 15 minutos. Al terminar, EAS da un enlace y un QR para descargar el APK:

1. Ábrelo en el teléfono e instálalo. Android pedirá permitir «instalar apps desconocidas» desde el navegador.
2. Queda como **0ff1ce**, con el icono de la marca, conectada a `https://office.projectapp.co`.
3. El `projectId` que escribe `eas init` en `app.json` se sube al repo.

Los dos perfiles compilan solo para `arm64-v8a`, la arquitectura de casi todos los Android actuales (`ORG_GRADLE_PROJECT_reactNativeArchitectures` en `eas.json`). Con las cuatro arquitecturas por defecto, el compilador de C++ de Skia se quedaba sin memoria en la máquina gratuita de EAS («Killed» en la fase Run gradlew).

Un APK nuevo se instala encima del anterior, sin perder la sesión. Solo hace falta cuando cambia algo nativo: los cambios de JavaScript llegan solos como actualización OTA (sección siguiente). Las notificaciones push en el APK necesitan Firebase (sección siguiente).

### Firebase para las notificaciones push

Sin Firebase, Expo no le da al APK su token de push y el servidor no tiene a dónde enviar las notificaciones ([PUS-07](../docs/funcionalidades/notificaciones-push.md#pus-07)). Hacen falta dos archivos del proyecto de Firebase (app Android `co.projectapp.office`), y ninguno va al repositorio, que es público:

1. **`google-services.json`.** Se sube en expo.dev como variable de entorno de tipo archivo, con nombre `GOOGLE_SERVICES_JSON` y visibilidad *Secret*, en los entornos `preview` y `production`. `app.config.js` la copia durante el build a `movil/google-services.json` (ignorado por git) y pone `android.googleServicesFile`. Sin la variable, la configuración no cambia.
2. **La cuenta de servicio de FCM (V1).** Se sube en expo.dev, en Credentials → Android → `co.projectapp.office` → FCM V1 service account key. Expo la usa para entregar las push que el servidor manda por su servicio.

`movil/.fingerprintignore` deja fuera `google-services.json`. Así el fingerprint de un build con Firebase es el mismo que el de uno sin Firebase: `eas update` no ve las variables secretas, y sin esa exclusión las OTA dejarían de llegar al APK con Firebase. Con los dos archivos cargados basta un build nuevo (`--profile preview`), y desde ahí la app pide permiso y registra el token sola.

## iPhone (TestFlight)

La app llega al iPhone por TestFlight, sin publicarla en la App Store. Los pasos que solo puede hacer el dueño de la cuenta de Apple, en orden y sin tecnicismos, están en [`docs/testflight.md`](../docs/testflight.md): inscribirse en el Apple Developer Program, el primer build y el primer envío interactivos, la variable `ASC_APP_ID` e invitar a quien prueba. Aquí está lo que necesita saber quien toca el código.

### `OFFICE_IOS`: iOS sin cambiar el fingerprint de Android

El fingerprint (la `runtimeVersion` de las OTA) se calcula con toda la configuración evaluada, incluido el bloque `ios`, también en Android. Si `app.json` ganara un `bundleIdentifier`, el fingerprint de Android cambiaría y los APK instalados dejarían de recibir OTA hasta compilar otro. Por eso `app.config.js` añade los campos de iOS solo cuando `OFFICE_IOS=1`:

| Campo | Por qué |
|---|---|
| `ios.bundleIdentifier` | `co.projectapp.office`, igual que el paquete de Android. Se lee de `submit.production.ios.bundleIdentifier` en `eas.json`, el único sitio donde se cambia (`eas submit` lo lee ahí). Se cambia antes del primer build de iOS: después nombra la app y sus credenciales en Apple. |
| `ios.config.usesNonExemptEncryption: false` | Escribe `ITSAppUsesNonExemptEncryption`. La app solo cifra con lo del sistema (HTTPS, el Llavero de `expo-secure-store`), sin librerías de cifrado propias, y así App Store Connect no pregunta por la exportación en cada build. Si algún día entra una librería de cifrado, hay que revisarlo. |
| `ios.infoPlist.CFBundleAllowMixedLocalizations: true` | Las piezas del sistema dentro de la app (la cámara, el menú de texto) hablan el idioma del teléfono y no inglés. |
| `expo-audio`: `enableBackgroundPlayback: false` | Quita el modo de fondo `audio`. La app no graba ni reproduce con la pantalla apagada, y App Review pregunta por los modos de fondo que no se usan. |
| `expo-secure-store`: `faceIDPermission: false` | Quita el texto de Face ID, que venía en inglés: la app no pide Face ID. |

Los textos de los permisos del micrófono, la cámara y las fotos ya están en español en las opciones de los plugins de `app.json`, y sirven para las dos plataformas.

- Los perfiles de `eas.json` ponen `OFFICE_IOS=1` solo en su `ios.env`. El paso de iOS de `eas-update.yml` también lo pone.
- Android, la QA y `npm run export` evalúan la configuración sin la variable: es `app.json` tal cual. `src/appConfig.test.ts` lo comprueba.
- Cualquier comando de EAS para iOS fuera de un perfil de build, como `eas update`, `eas credentials` o `eas fingerprint:compare`, se corre con `OFFICE_IOS=1` delante. Sin la variable, EAS no ve el `bundleIdentifier` y calcula otro fingerprint.
- Nunca se corre con `--platform all`: cada plataforma, con su comando.

### Perfiles de iOS

- **`preview`**: `distribution: store`, para TestFlight, con el canal `preview`. Recibe las mismas OTA que el APK.
  - No es *ad hoc* (`internal`) porque *ad hoc* obliga a registrar cada iPhone (`eas device:create`) y a compilar otra vez por cada teléfono nuevo. TestFlight no pide nada de eso, y las pruebas internas no pasan por la revisión de Apple.
  - Usa `environment: preview`, igual que el APK. Sin esa línea, una build `store` tomaría las variables de `production`.
  - `autoIncrement` sube el número de build en EAS (`appVersionSource: remote`).
- **`production`**: la build para la App Store, cuando toque. Canal `production`; las OTA se publican a mano.
- **`development`**: en iOS es *ad hoc*. El iPhone se registra antes con `npx eas-cli@latest device:create`.

`submit.preview` extiende `submit.production`, que solo trae el `bundleIdentifier` y el idioma con el que `eas submit` crea la app en App Store Connect (`es-MX`). En el repositorio, que es público, no va ninguna credencial: ni `ascAppId`, ni el Team ID, ni el Apple ID, ni la llave de la API de App Store Connect. EAS guarda el certificado, el perfil, la llave de APNs y la llave de la API en expo.dev desde el primer build y el primer envío interactivos.

### Builds y OTA desde GitHub

- **Build nuevo**: Actions › «iOS a TestFlight (a mano)» › Run workflow (`.github/workflows/eas-ios.yml`), o `gh workflow run eas-ios.yml -f perfil=preview`.
  - Nunca corre solo.
  - Si falta `EXPO_TOKEN` o la variable `ASC_APP_ID`, termina en rojo diciendo cuál falta.
  - Encola `eas build -p ios --auto-submit --no-wait` y escribe el `ascAppId` en `eas.json` solo en el runner. El build y el envío a TestFlight siguen en los servidores de Expo.
- **OTA**: `eas-update.yml` publica iOS en la rama `preview` después de Android, solo cuando existe la variable `ASC_APP_ID`, es decir, cuando ya hay una build en TestFlight.
- **Avisos push**: van por el servicio de Expo, como en Android. En iOS lo entrega APNs, con la llave que EAS crea en el primer build. No hace falta Firebase, y el servidor guarda y envía el token igual que en Android.

## Actualizaciones OTA (sin reinstalar el APK)

Desde el próximo APK, la app trae `expo-updates`. Los cambios de JavaScript llegan solos al teléfono, sin compilar ni reinstalar: es una actualización OTA («over the air») de EAS Update.

### Cómo funciona

- Cada APK lleva dentro su canal (`channel` en `eas.json`): `preview` si sale del perfil `preview`, `production` si sale del perfil `production`.
- Al abrirse, la app pregunta a `https://u.expo.dev/<projectId>` (`updates.url` en `app.json`) si hay una actualización más nueva para su canal y su `runtimeVersion`.
- Si la hay, la descarga en segundo plano y la usa **en el siguiente arranque**. La app nunca espera a la red para arrancar: son los valores por defecto, `checkAutomatically: ON_LOAD` y `fallbackToCacheTimeout: 0`.
- Para verla ya, cierra la app del todo y vuelve a abrirla. A veces hace falta dos veces: una la descarga y la otra la aplica.
- Cada canal lee la rama de EAS Update con su mismo nombre: el canal `preview` lee la rama `preview`.

### Quién publica: GitHub Actions

`.github/workflows/eas-update.yml` publica en la rama `preview`:

- en cada push a `main` que cambie `movil/` o `compartido/` (salvo los `.md` y `diseno-movimiento/`);
- a mano, desde Actions › «Actualización OTA (preview)» › Run workflow.

Nunca publica antes que el servidor. Si entre el commit que corre el servidor y el del push hay cambios de backend (`agentes-linkedin/`, sin contar los `.md`), la app llegaría a los teléfonos antes que el servidor que la entiende. Entonces espera: cada minuto consulta `https://office.projectapp.co/health`, cuyo campo `revision` es el commit de la imagen desplegada (el job `images` de CI lo graba como `BARRIO_REVISION`), y publica sola en cuanto el despliegue trae ese commit o uno posterior. Si en unas 5 horas no llega, termina en rojo sin publicar (GitHub avisa por correo); después de desplegar se publica a mano. Una ejecución manual publica siempre, sin esperar.

Antes de publicar repite las comprobaciones del job `movil` de CI (tipos, lint y pruebas) sobre ese commit. Si fallan, no publica nada. Después corre:

```bash
npx eas-cli@latest update --branch preview --environment preview --platform android \
  --non-interactive --message "<asunto del commit>"
```

- `--environment` es obligatorio desde el SDK 55: elige qué variables de entorno de EAS se usan. Hoy no hay ninguna.
- `eas update` no lee el `env` de los perfiles de `eas.json`. `EXPO_PUBLIC_API_URL` se queda en su valor por defecto, `https://office.projectapp.co` (`src/api/config.ts`), el mismo que usa el APK. Para cambiarlo en las OTA, crea la variable en expo.dev para el entorno `preview`.
- iOS se publica en un paso aparte, solo cuando existe la variable `ASC_APP_ID`. Corre lo mismo con `--platform ios` y `OFFICE_IOS=1` ([«iPhone (TestFlight)»](#iphone-testflight)).
- Sin el secreto `EXPO_TOKEN`, el workflow termina en verde con un aviso y no publica nada.

Producción no publica sola. Cuando haya builds de `production`, se publica a mano desde `movil/`:

```bash
npx eas-cli@latest update --channel production --environment production --platform android --message "…"
OFFICE_IOS=1 npx eas-cli@latest update --channel production --environment production --platform ios --message "…"
```

### `runtimeVersion`: política `fingerprint`

`app.json` lleva `"runtimeVersion": { "policy": "fingerprint" }`. Expo calcula un hash de todo lo que afecta al código nativo: las dependencias con código nativo y sus versiones, los plugins y campos nativos de `app.json`, y el SDK.

- Ese hash es la `runtimeVersion` del APK y de cada actualización.
- Una actualización solo llega a los APK que tienen el mismo hash.
- Si un cambio toca lo nativo, el hash cambia. La actualización se publica igual, pero ningún APK instalado la recibe hasta que se compila uno nuevo. Así, una OTA nunca llama a código nativo que el APK no tiene.

La otra opción era `appVersion`, donde la `runtimeVersion` es el campo `version` de `app.json`. Con ella hay que acordarse de subir `version` cada vez que cambia algo nativo. Si se olvida, la OTA llega a un APK incompatible y la app falla al usar ese código. Con `fingerprint` no hay nada que recordar, y el `versionCode` que sube EAS en cada build de producción no cambia el hash. El precio es compilar un APK cada vez que cambia algo nativo, que es justo cuando hace falta.

### ¿APK nuevo o actualización OTA?

| Cambio | Cómo llega |
|---|---|
| Código de `movil/src` o `compartido/src`: pantallas, textos, estilos, lógica, hooks | OTA |
| Imágenes y fuentes que se importan desde el código | OTA |
| Una dependencia solo de JavaScript, sin código nativo | OTA |
| Instalar, quitar o actualizar un módulo nativo: un `expo-*` con código nativo, un `react-native-*`, Skia… | APK nuevo |
| Subir el SDK de Expo o la versión de React Native | APK nuevo |
| Campos nativos de `app.json`: `plugins`, permisos, `android.*`, `ios.*`, icono, splash, nombre, `scheme`, `updates`, `runtimeVersion`, y lo que añade `app.config.js` | APK nuevo (y build de iOS nueva) |
| La compilación en `eas.json` (perfiles, `env`, arquitecturas) y las credenciales, como FCM | APK nuevo |
| Los `scripts` de `package.json` | No cambian el APK, pero sí el fingerprint: las OTA siguientes solo llegan a un APK nuevo |

El hash no cambia con `version` de `app.json`, con el `versionCode` o el `buildNumber` ni con `eas.json` (preset `balanced` de `@expo/fingerprint`). Si dudas, compara el hash del proyecto con el de un build:

```bash
npx eas-cli@latest fingerprint:compare --build-id <id del build>
```

El log de `eas update` muestra la `runtimeVersion` publicada, y expo.dev › Updates indica si algún build la comparte.

### El primer APK con OTA

Los APK compilados antes de este cambio no tienen `expo-updates` y no reciben nada. El primero con OTA será el próximo `npx eas-cli@latest build -p android --profile preview` desde `main`. Se instala una vez encima del anterior y, desde ahí, recibe las actualizaciones.

### Preparar el token (una vez)

1. En expo.dev, con la cuenta `gustavoperez`, abre https://expo.dev/settings/access-tokens y pulsa **Create token**. Ponle un nombre como `github-barrio-ai` y copia el token: solo se muestra una vez.
2. En GitHub, abre `gustavop-dev/barrio-ai` › Settings › Secrets and variables › Actions › **New repository secret**. Nombre: `EXPO_TOKEN`. Valor: el token.
   - Desde la terminal también vale: `gh secret set EXPO_TOKEN --repo gustavop-dev/barrio-ai`, y pega el token cuando lo pida.
3. Si el token se filtra, revócalo en la misma página de expo.dev y crea otro.

El token nunca va en el repositorio ni en `eas.json`.

### Ver y deshacer

Desde `movil/`:

```bash
npx eas-cli@latest update:list --branch preview       # lo publicado
npx eas-cli@latest channel:view preview               # qué rama sirve el canal
npx eas-cli@latest update:rollback                    # interactivo: la actualización anterior o el código del APK
npx eas-cli@latest update:roll-back-to-embedded --branch preview --platform android --message "Vuelta al APK"
npx eas-cli@latest update:republish --group <id>      # vuelve a publicar una actualización concreta
npx eas-cli@latest channel:pause preview              # deja de servir actualizaciones (channel:resume las reanuda)
```

- `update:rollback` vuelve a publicar la actualización anterior. Si no hay ninguna, vuelve al código del APK.
- `update:roll-back-to-embedded` hace que los teléfonos vuelvan a usar el código que trae el APK.
- Los teléfonos reciben la vuelta atrás como cualquier actualización: al abrir la app, y se ve en el siguiente arranque.
- La siguiente publicación, por ejemplo el próximo push a `main`, vuelve a llegar a todos.
- Si una actualización hace fallar la app al arrancar, `expo-updates` intenta volver solo a la última que funcionaba.

### Criterios de aceptación

Están en el catálogo de funcionalidades: [APP-11 · Actualizaciones OTA sin reinstalar](../docs/funcionalidades/app-movil-instalacion.md#app-11).

## Qué funciona en Expo Go y qué necesitará una build de desarrollo

Funciona en Expo Go:

- toda la interfaz, las animaciones (Reanimated 4) y los gestos (Gesture Handler 3);
- las vibraciones (`expo-haptics`) y las fuentes Ubuntu (`expo-font`);
- el token en el almacén seguro (`expo-secure-store`);
- grabar audio (`expo-audio`), con el permiso del micrófono explicado antes de que lo pida el sistema;
- la cámara y la galería (`expo-image-picker`);
- las fotos privadas de la Galería con el token (`expo-image`) y el navegador dentro de la app para conectar LinkedIn (`expo-web-browser`);
- la conexión de red (`@react-native-community/netinfo`);
- las notificaciones *locales*, y abrir la vista correcta al tocar una notificación.

Necesitará una **build de desarrollo** (`eas build --profile development` o `npx expo run:android`, con tu cuenta de Expo):

- **Los avisos push reales.** Expo Go para Android no recibe notificaciones remotas desde el SDK 53. Además, el token de Expo necesita un proyecto de EAS (`extra.eas.projectId` en `app.json`) y las credenciales de FCM de Google. Mientras tanto, la app no falla: Ajustes › Notificaciones explica por qué todavía no llegan avisos.
  - En cada arranque con sesión, la app registra su token con `POST /api/v1/push/expo`. El canal de Android se llama `default`.
  - Al tocar un aviso, se abre su `data.url` dentro de la app.
- El icono, la pantalla de inicio y el nombre propios de la app. En Expo Go se ven los de Expo Go; en una build salen de `app.json` y de `assets/`.
- Más adelante, la escena de la oficina con `@shopify/react-native-skia`. Skia viene en Expo Go, pero aún no está instalado: llegará con esa pantalla.
- Firmar y publicar en Google Play.

No hay cuentas de Expo ni builds de EAS hechas: eso le toca a Gustavo con su cuenta. Cuando exista el proyecto, se añade su `projectId` a `app.json` y se elige el identificador de Android, por ejemplo `co.projectapp.oficina`.

## Estructura

```
movil/
  app.json              nombre, esquema, icono, splash, permisos, plugins, OTA (updates, runtimeVersion)
  eas.json              perfiles de EAS Build (preview: APK, production: AAB) y sus canales OTA
  metro.config.js       vigila ../compartido y define los alias @/ y @compartido/
  jest.config.js        jest-expo, con los mismos alias y la cobertura de movil y compartido
  MOTION.md             todos los tokens de movimiento y dónde se usan
  src/
    app/                rutas de Expo Router (login, (app)/(tabs)/…, detalles)
    api/                transporte nativo (Bearer), token, QueryClient
    auth/               sesión con token del dispositivo
    capture/            botón para mantener pulsado, hoja de captura, grabadora
    turno/              Tu turno: lista, tarjetas, deslizar, preguntas, «lo que sabe»
    calendario/         Calendario: semana, mes, lista, panel del día, veto con «Deshacer»
    pieza/              detalle de una pieza: cortes, texto final, comentarios, «Cómo se escribió»
    components/         interfaz (ui/), barras (shell/) e iconos
    push/               registro de avisos y rutas de data.url
    theme/              tokens.ts (colores, tipos, espacios) y motion.ts
../compartido/src/      tipos, endpoints, claves, hooks y lógica pura que usa también la PWA
```

### Código compartido con la PWA

`../compartido` tiene lo que no depende de cómo viaja una petición:

- los tipos de la API, los endpoints, las claves de consulta y la tabla `REFRESH`;
- los hooks de TanStack Query;
- la lógica de Tu turno (orden, prioridades, fechas), los formatos, las fechas del calendario, las etiquetas de Personas y de la captura, y los roles del atlas.

El cliente HTTP es inyectable: cada app instala su transporte al arrancar.

- La PWA envía la cookie de sesión y CSRF (`oficina/src/api/client.ts`).
- La app nativa envía `Authorization: Bearer <token>` contra `EXPO_PUBLIC_API_URL` (`src/api/transport.ts`). Un 401 la devuelve a la pantalla de entrada.

`compartido/` no tiene `node_modules` propios. Su única dependencia (`@tanstack/react-query`) sale de la app que lo usa:

- los tipos, del `paths` de `tsconfig.json`;
- en Metro, de `nodeModulesPaths`;
- en Jest, de `modulePaths`;
- en la PWA, de `resolve.dedupe` de Vite.

Desde aquí se le pasan el lint, el chequeo de tipos y las pruebas, y la PWA vuelve a comprobar sus tipos.

## Comandos

```bash
npm run typecheck    # tsc (movil + compartido)
npm run lint         # eslint (movil + compartido)
npm test             # jest: movil y compartido, con red y módulos nativos simulados
npm run test:cobertura  # lo mismo con cobertura de movil y compartido en coverage/ (lcov-report/index.html)
npm run export       # npx expo export --platform android: prueba que el paquete se construye
npm run doctor       # npx expo-doctor (versión fija)
npm run icons        # regenera iconos, splash y retratos desde oficina/public/brand
```

Las pruebas no llaman a la red ni a servicios de pago: `fetch`, el almacén seguro, el audio, la cámara, las notificaciones y las vibraciones están simulados (`jest.setup.tsx`, `src/test/`).

## Seeing changes instantly on the phone (development build)

You don't need to rebuild the APK to see a JavaScript change. Install the **development build** once, and from then on every change shows on the phone in 1–2 seconds (Fast Refresh).

1. Build it once, about 15 min on EAS:
   ```bash
   cd movil && npx eas-cli@latest build -p android --profile development
   ```
   Install the APK from the link it prints. It shows up as «0ff1ce» with the Expo development menu.
2. Each working session, on the laptop:
   ```bash
   cd movil && npx expo start --dev-client
   ```
   Open the app on the phone and pick the laptop's server. The phone and the laptop must be on the same Wi-Fi; otherwise add `--tunnel`. Every file you save reloads on the phone right away.
3. The development build talks to `https://office.projectapp.co`, the same backend as the installed app.

Rebuild the development build only when a native dependency or `app.json` changes. Metro is much lighter than a local emulator or Gradle. The Maestro tests still run on GitHub (`qa-movil.yml`).

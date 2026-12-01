# 0ff1ce en iPhone, con TestFlight

Para el dueño de la cuenta de Apple. Así llega la app 0ff1ce a los iPhone del equipo sin publicarla en la App Store.

**TestFlight** es la app de Apple para probar apps antes de publicarlas. Tú subes una versión de 0ff1ce, las personas que
invitas la instalan desde TestFlight y, desde ahí, les llegan solas las versiones nuevas. Mientras solo la usen personas de
tu cuenta (las «pruebas internas»), **Apple no la revisa**: está disponible en cuanto Apple termina de procesarla.

Casi todo es una sola vez. Los pasos marcados **[Solo el dueño]** necesitan tu cuenta de Apple, tu clave y el código que
llega a tu teléfono, y nadie más puede hacerlos. El resto, después, lo hace GitHub solo.

## En resumen

| Paso | Quién | Cuánto tarda |
|---|---|---|
| 1. Inscribirte en el Apple Developer Program | **[Solo el dueño]** | De minutos a varios días, según Apple |
| 2. Instalar TestFlight en los iPhone | Cada persona | 1 minuto |
| 3. Preparar tu computador | **[Solo el dueño]** | 10 minutos |
| 4. El primer build de iOS | **[Solo el dueño]** | 5 minutos tuyos y unos 20 de espera |
| 5. El primer envío a TestFlight | **[Solo el dueño]** | 5 minutos tuyos y hasta 30 de espera |
| 6. Copiar el número de la app | **[Solo el dueño]** | 1 minuto |
| 7. Dárselo a GitHub | **[Solo el dueño]** | 1 minuto |
| 8. Invitar a quien va a probar | **[Solo el dueño]** | 5 minutos |
| 9. Instalar 0ff1ce en el iPhone | La persona invitada | 2 minutos |

## Antes de empezar: ¿cuenta personal o de empresa?

Para poner una app en un iPhone, aunque sea solo de prueba, Apple pide estar inscrito en el **Apple Developer Program**.
Cuesta **99 USD al año** (Apple cobra el equivalente en moneda local) y hay dos tipos de cuenta. Elige tú; el código sirve
igual para las dos.

| | Personal (individual) | Empresa (organización) |
|---|---|---|
| Qué nombre ve la gente como «vendedor» en TestFlight y en la App Store | El tuyo, con nombre y apellido | El nombre legal de la empresa |
| Qué pide Apple | Tu cuenta de Apple con verificación en dos pasos y tus datos legales | Lo mismo, más: que la empresa sea una entidad legal, su **número D-U-N-S** (gratuito, lo da Dun & Bradstreet y puede tardar días), una web con el dominio de la empresa y que tú puedas firmar por ella |
| Cuánto tarda | Lo más rápido. Apple dice que suele estar en unas 48 horas | Más: la verificación de la empresa puede llevar días o semanas |
| Invitar a otras personas a probar | Sí: ven solo tus apps en App Store Connect | Sí, y además pueden ser miembros del equipo de desarrollo |

Si quieres probar ya, la personal es la vía rápida. Si la app va a ser de la empresa, la de organización evita cambiar
después. Apple permite más adelante pasar de personal a organización (se pide a su soporte) o transferir la app a otra
cuenta, pero son trámites aparte.

## Los pasos, en orden

### 1. Inscribirte en el Apple Developer Program **[Solo el dueño]**

1. Entra en https://developer.apple.com/programs/enroll/ con tu cuenta de Apple. También se puede hacer desde la app
   **Apple Developer** del iPhone.
2. Elige personal u organización y sigue el formulario. Si es organización, ten a mano el número D-U-N-S.
3. Paga. Apple confirma por correo cuando la cuenta está activa.

Mientras no llegue ese correo no se puede seguir: los pasos 4 y 5 fallan sin la cuenta activa.

### 2. Instalar TestFlight en los iPhone (cada persona)

En la App Store, busca **TestFlight** (de Apple, gratuita) e instálala. Hace falta un iPhone con **iOS 16.4 o posterior**.
Sirve la misma cuenta de Apple que ya usa el teléfono.

### 3. Preparar tu computador **[Solo el dueño, una vez]**

No hace falta un Mac: la app se compila en los servidores de Expo. Sirve el mismo computador desde el que se hace el APK de
Android. En una terminal, dentro de la carpeta `movil/` del repositorio:

```bash
npm ci
npx eas-cli@latest login      # tu cuenta de Expo, gustavoperez
```

### 4. El primer build de iOS **[Solo el dueño, una vez]**

```bash
npx eas-cli@latest build -p ios --profile preview
```

Esta primera vez tiene que ser desde tu computador, no desde GitHub, porque Expo necesita entrar a tu cuenta de Apple para
crear los permisos de la app. Te va a preguntar varias cosas, en inglés. Responde así:

| Si pregunta… | Responde |
|---|---|
| *Do you want to log in to your Apple account?* | **Yes**. Luego tu correo de Apple, tu clave y el código que llega a tu iPhone. |
| *Select a team* o *Select a provider* (si tienes varias cuentas) | La cuenta del paso 1. |
| *Generate a new Apple Distribution Certificate?* | **Yes** |
| *Generate a new Apple Provisioning Profile?* | **Yes** |
| *Would you like to set up Push Notifications for your project?* | **Yes** |
| *Generate a new Apple Push Notifications service key?* | **Yes** |

Con eso, Expo registra la app en tu cuenta de Apple con el identificador `co.projectapp.office` y guarda en expo.dev el
certificado, el perfil y la llave de los avisos push. Nada de eso va al repositorio, que es público.

El build tarda unos 15 a 30 minutos. Al final da un enlace de expo.dev. Ese archivo no se instala directamente en el iPhone:
llega por TestFlight, en el paso siguiente.

### 5. El primer envío a TestFlight **[Solo el dueño, una vez]**

Cuando el build del paso 4 termine:

```bash
npx eas-cli@latest submit -p ios --profile preview --latest
```

Vuelve a pedir tu cuenta de Apple. Esta vez Expo:

- **Crea la app en App Store Connect** con el nombre «0ff1ce» y el idioma español (México). Si otra app del mundo ya usa ese
  nombre, Expo pone uno generado. Lo puedes cambiar después en App Store Connect. El nombre bajo el icono del iPhone sigue
  siendo 0ff1ce.
- Pregunta *Generate a new App Store Connect API Key?*: responde **Yes**. Esa llave es la que deja a GitHub subir las
  versiones siguientes sin tu clave.
- Crea en TestFlight un grupo interno llamado **«Team (Expo)»**, con los administradores de la cuenta, que recibe
  automáticamente cada versión nueva.
- Sube la versión.

Apple la procesa entre 10 y 30 minutos, a veces más, y te avisa por correo. No te va a preguntar por cifrado: la app declara
que solo usa el cifrado estándar del sistema (HTTPS).

### 6. Copiar el número de la app **[Solo el dueño]**

En https://appstoreconnect.apple.com abre **Apps › 0ff1ce › App Information** (Información de la app). En **General** está el
**Apple ID** de la app: un número de unos 10 dígitos, como `6741234567`. Cópialo.

No es tu correo ni el identificador `co.projectapp.office`: es ese número.

### 7. Dárselo a GitHub **[Solo el dueño]**

El número no es secreto, pero es de tu cuenta, así que no va en el código: se guarda como variable del repositorio.

- Desde la terminal: `gh variable set ASC_APP_ID --body 6741234567 --repo gustavop-dev/barrio-ai` (con tu número).
- O en la web: GitHub › `gustavop-dev/barrio-ai` › Settings › Secrets and variables › Actions › pestaña **Variables** ›
  **New repository variable**. Nombre: `ASC_APP_ID`. Valor: el número.

El repositorio ya tiene el secreto `EXPO_TOKEN` si las actualizaciones de Android funcionan. Si no, se crea como dice
`movil/README.md`, en «Preparar el token».

Desde este momento, GitHub puede lanzar builds de iOS, y cada actualización de la app se publica también para iPhone.

### 8. Invitar a quien va a probar **[Solo el dueño]**

1. En App Store Connect › **Users and Access** (Usuarios y acceso), pulsa **+**. Pon su nombre y su correo de Apple, elige
   un rol limitado como **Marketing** y, en el acceso a las apps, solo **0ff1ce**. Pulsa **Invite**.
2. Le llega un correo de App Store Connect y lo acepta con su cuenta de Apple.
3. Vuelve a **Apps › 0ff1ce › TestFlight**. En **Internal Testing** abre el grupo **Team (Expo)** y, en **Testers**, pulsa
   **+** y elige a esa persona. Si no aparece en la lista, cámbiale el rol a **Developer** en Users and Access y vuelve a
   intentarlo.

El grupo ya recibe cada versión nueva, así que no hay que añadirlas una a una. Caben hasta 100 personas por grupo, y funciona
igual con una cuenta personal.

### 9. Instalar 0ff1ce en el iPhone (la persona invitada)

1. Le llega un correo de TestFlight: *You're invited to test 0ff1ce*. Lo abre **en el iPhone** y pulsa **View in TestFlight**.
   O abre la app TestFlight con la misma cuenta de Apple: 0ff1ce aparece ahí.
2. Pulsa **Accept** y luego **Install**.
3. Abre 0ff1ce, entra con su usuario y su contraseña y **permite las notificaciones** cuando la app lo pida.

## Después: qué pasa solo y qué no

- **Los cambios de pantallas, textos o lógica llegan solos**, igual que al APK de Android: GitHub publica la actualización
  para Android y para iPhone en cada cambio de la app en `main`. El iPhone la descarga al abrir 0ff1ce y la usa la vez
  siguiente: si no la ves, cierra la app del todo y ábrela otra vez, a veces dos veces.
- **Los cambios nativos necesitan una versión nueva en TestFlight**: un módulo nuevo, una versión nueva de Expo, el icono,
  los permisos. Es la misma regla que el APK nuevo de Android (`movil/README.md`, «¿APK nuevo o actualización OTA?»). Se
  lanza desde GitHub:
  - **Actions › «iOS a TestFlight (a mano)» › Run workflow**, con el perfil **preview**.
  - O desde la terminal: `gh workflow run eas-ios.yml -f perfil=preview --repo gustavop-dev/barrio-ai`.
  - Este workflow nunca corre solo, porque cada build gasta minutos de Expo. Tarda unos 30 a 60 minutos en llegar a TestFlight.
    TestFlight avisa a quienes prueban, y basta con pulsar **Update**.
  - Cada versión nueva lleva un número de build mayor, que pone Expo solo.
- **Cada versión de TestFlight caduca a los 90 días.** Si en 90 días no hubo una nueva, lanza el workflow otra vez. La app
  TestFlight muestra cuántos días le quedan.
- **La cuenta de Apple se renueva cada año.** Si vence, TestFlight deja de servir la app.
- **El certificado de Apple dura un año.** Cuando venza, el workflow falla avisando de las credenciales. Se arregla repitiendo
  el paso 4 en tu computador: Expo ofrece crear uno nuevo.

## Cuánto tarda Apple y qué revisa

- **Pruebas internas** (personas de tu App Store Connect, como en el paso 8): **sin revisión**. Cada versión está lista en
  cuanto Apple la procesa, entre 10 y 30 minutos.
- **Pruebas externas** (cualquiera con un correo o un enlace público, hasta 10 000 personas): la primera versión pasa por la
  **revisión beta de Apple**, que suele tardar de horas a un par de días. Para eso hay que darle a Apple una descripción, un
  correo de contacto y un usuario de prueba, porque la app no muestra nada sin entrar.
- **La App Store**: revisión completa. No está planeada. Antes de intentarlo habría que revisar lo que Apple suele objetar a
  una app como esta: que maneje LinkedIn en nombre de la persona desde un navegador remoto (Apple pide permiso del servicio
  de terceros), que haya una forma de borrar la cuenta desde la app, y que la app no sea solo una puerta a una web.

## Si algo falla

- **El workflow de iOS termina en rojo con «Faltan credenciales de iOS».** Falta `EXPO_TOKEN` o `ASC_APP_ID`. El mensaje dice
  cuál. Ver el paso 7.
- **Termina en rojo con «Build de iOS no encolado» y habla de credenciales.** El certificado venció o se revocó, o los pasos
  4 y 5 no se hicieron. Repite el paso 4 (y el 5 si lo pide) en tu computador.
- **La versión no aparece en TestFlight.** En expo.dev › **Submissions** se ve si el envío terminó. En App Store Connect ›
  TestFlight se ve si Apple aún la procesa. Comprueba que la persona esté en el grupo **Team (Expo)** y que el iPhone use la
  misma cuenta de Apple del correo de invitación.
- **App Store Connect pide «Export Compliance» o «Missing Compliance».** No debería pasar. Si pasa, responde que la app solo
  usa el cifrado estándar del sistema (*None of the algorithms mentioned above* / exento) y avisa a quien mantiene el código.
- **No llegan los avisos.** En el iPhone, **Ajustes › Notificaciones › 0ff1ce**: deben estar permitidas. La app se registra
  sola al entrar. Si el paso 4 se hizo sin la llave de avisos push, repítelo y responde **Yes** a esa pregunta.
- **No llega una actualización.** Cierra la app del todo y ábrela dos veces. Si sigue igual, ese cambio era nativo y necesita
  una versión nueva en TestFlight.

## Para quien mantiene el código

- **Dónde está la configuración de iOS.** `movil/app.config.js` añade los campos de iOS solo cuando `OFFICE_IOS=1`:
  - el `bundleIdentifier`, que se lee de `submit.production.ios.bundleIdentifier` en `movil/eas.json`, el único sitio donde
    se cambia;
  - `usesNonExemptEncryption: false`;
  - `CFBundleAllowMixedLocalizations`;
  - y, solo en iOS, sin el modo de audio en segundo plano ni el texto de Face ID, que la app no usa.
- **Por qué `OFFICE_IOS`.** El fingerprint de las OTA cubre toda la configuración evaluada, también el bloque `ios`, en las
  dos plataformas. Así, sin la variable, Android sigue con el mismo fingerprint y los APK instalados siguen recibiendo
  actualizaciones. La ponen los perfiles de iOS de `eas.json` (`build.*.ios.env`) y el paso de iOS de `eas-update.yml`.
- **`preview` en iOS es una build de tienda (`distribution: store`), no *ad hoc*.** *Ad hoc* obliga a registrar el
  identificador de cada iPhone y a compilar otra vez por cada teléfono nuevo. TestFlight no pide nada de eso, y la build
  sigue en el canal `preview`, con las mismas OTA que el APK.
- **Los workflows.** `.github/workflows/eas-ios.yml` encola el build y su envío (`--auto-submit`), y escribe `ascAppId`
  solo en el runner. `eas-update.yml` publica iOS cuando existe la variable `ASC_APP_ID`.
- **Cómo comprobar el fingerprint.** El de las OTA de iOS se calcula en Linux (GitHub); el del build, en el computador que lo
  lanza y en el Mac de Expo. Tras el primer build de iOS, confirma que coinciden:
  `OFFICE_IOS=1 npx eas-cli@latest fingerprint:compare --build-id <id>`.
- **Más detalles.** `movil/README.md`, «iPhone (TestFlight)».

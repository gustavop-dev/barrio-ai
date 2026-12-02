// Dynamic config over app.json. For Android it changes nothing unless OFFICE_QA_BUILD=1, which only the QA workflow
// (.github/workflows/qa-movil.yml) sets. That build talks to a demo backend on the CI runner over plain HTTP
// (http://10.0.2.2:8787, the host as the Android emulator sees it), and release builds block cleartext traffic;
// it must also never ask Expo's update server for an OTA at launch. EAS profiles never set the variable, so the
// APK and the AAB keep Android's default (HTTPS only), their updates and the same native fingerprint.
//
// iOS: its fields are added only with OFFICE_IOS=1 (withIos below), which the `ios.env` of every eas.json profile
// and the iOS step of eas-update.yml set. The runtime fingerprint of each platform hashes the whole evaluated
// config, `ios` included, so iOS fields in app.json would change the Android fingerprint too and the APKs already
// installed would stop receiving OTAs until a new APK. Evaluated without the variable (Android builds, Android
// updates, QA), the config is app.json as it was.
const fs = require('fs');
const path = require('path');
const { withAndroidManifest } = require('expo/config-plugins');

/**
 * The iOS bundle identifier, in one place: eas.json › submit.production.ios.bundleIdentifier. `eas submit` reads it
 * there (it evaluates this file without the build profile's env, so without OFFICE_IOS), and withIos reads it from
 * there too. The same reverse-DNS id as the Android package; to change it, change only that line of eas.json before
 * the first iOS build (afterwards it names the app in App Store Connect and its credentials).
 */
const IOS_BUNDLE_IDENTIFIER = require('./eas.json').submit.production.ios.bundleIdentifier;

/**
 * iOS-only plugin options. expo-audio adds the `audio` background mode by default (enableBackgroundPlayback) and the
 * app never records or plays in the background (recorder.tsx: no allowsBackgroundRecording, no shouldPlayInBackground;
 * expo-audio pauses both when the app leaves the screen), so the mode would only be an unused capability that App
 * Review questions. expo-secure-store adds an English Face ID purpose string by default and the app never asks for
 * Face ID (no requireAuthentication). Android keeps its options: these props only exist in the iOS evaluation.
 */
const IOS_PLUGIN_OPTIONS = {
  'expo-audio': { enableBackgroundPlayback: false },
  'expo-secure-store': { faceIDPermission: false },
};

function withIosPluginOptions(plugin) {
  const [name, options] = Array.isArray(plugin) ? plugin : [plugin, undefined];
  const extra = IOS_PLUGIN_OPTIONS[name];
  return extra ? [name, { ...options, ...extra }] : plugin;
}

/**
 * iOS (TestFlight, docs/testflight.md). The microphone, camera and photo purpose strings come, in Spanish, from the
 * plugin options in app.json. ITSAppUsesNonExemptEncryption is false: the app's only encryption is the operating
 * system's (HTTPS through the system networking, the Keychain behind expo-secure-store), which Apple exempts; there is
 * no crypto library in package.json. CFBundleAllowMixedLocalizations lets the system's own pieces inside the app (the
 * camera, the text menu) speak the phone's language instead of English.
 */
function withIos(config) {
  const ios = config.ios ?? {};
  return {
    ...config,
    ios: {
      ...ios,
      bundleIdentifier: IOS_BUNDLE_IDENTIFIER,
      config: { ...ios.config, usesNonExemptEncryption: false },
      infoPlist: { ...ios.infoPlist, CFBundleAllowMixedLocalizations: true },
    },
    plugins: (config.plugins ?? []).map(withIosPluginOptions),
  };
}

/** QA build only: allow cleartext HTTP in the release manifest (the debug manifest already does). */
function withQaCleartext(config) {
  return withAndroidManifest(config, (mod) => {
    const application = mod.modResults.manifest.application?.[0];
    if (application) application.$['android:usesCleartextTraffic'] = 'true';
    return mod;
  });
}

/**
 * QA build only: the development client's menu stays out of the way of Maestro (qa-sesion). Its floating «Tools»
 * button sits over the top bar's Ajustes gear, and the menu opens by itself at launch and after clearState. These
 * manifest keys are the defaults expo-dev-menu reads (DevMenuPreferences); release builds don't include the menu.
 */
const QA_DEV_MENU = {
  EXDevMenuShowFloatingActionButton: 'false',
  EXDevMenuShowsAtLaunch: 'false',
  EXDevMenuIsOnboardingFinished: 'true',
};

function withQaDevMenu(config) {
  return withAndroidManifest(config, (mod) => {
    const application = mod.modResults.manifest.application?.[0];
    if (!application) return mod;
    const meta = (application['meta-data'] = application['meta-data'] ?? []);
    for (const [name, value] of Object.entries(QA_DEV_MENU)) {
      const existing = meta.find((item) => item.$['android:name'] === name);
      if (existing) existing.$['android:value'] = value;
      else meta.push({ $: { 'android:name': name, 'android:value': value } });
    }
    return mod;
  });
}

/**
 * Firebase for Android push (PUS-07). Expo needs google-services.json in the build to hand out the phone's push token.
 * The repository is public, so the file lives in EAS as the secret file variable GOOGLE_SERVICES_JSON (environments
 * preview and production) and only an EAS build sees it. It is copied to a fixed, git-ignored path that
 * .fingerprintignore leaves out, so builds with and without it share the runtime fingerprint: `eas update` never sees
 * secret variables, and the APKs already installed keep receiving OTAs. Without the variable nothing changes.
 */
function withFirebase(config) {
  const source = process.env.GOOGLE_SERVICES_JSON;
  if (!source || !fs.existsSync(source)) return config;
  const target = path.join(__dirname, 'google-services.json');
  if (path.resolve(source) !== target) fs.copyFileSync(source, target);
  return { ...config, android: { ...config.android, googleServicesFile: './google-services.json' } };
}

module.exports = ({ config: base }) => {
  let config = withFirebase(base);
  if (process.env.OFFICE_IOS === '1') config = withIos(config);
  if (process.env.OFFICE_QA_BUILD !== '1') return config;
  // The emulator runs the JS bundled in the APK: no OTA check against u.expo.dev.
  return withQaDevMenu(withQaCleartext({ ...config, updates: { ...config.updates, enabled: false } }));
};

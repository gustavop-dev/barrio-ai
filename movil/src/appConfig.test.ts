// app.config.js and eas.json for iOS (docs/testflight.md). The iOS fields only exist when OFFICE_IOS=1: evaluated
// without it (Android builds, Android OTAs, QA) the config must be app.json untouched, because the runtime fingerprint
// hashes the whole evaluated config and a different one would cut the installed APKs off from their OTAs.
import type { ExpoConfig } from 'expo/config';

const appJson = require('../app.json') as { expo: ExpoConfig };
const easJson = require('../eas.json');
const appConfig = require('../app.config') as (context: { config: ExpoConfig }) => ExpoConfig;

type Plugin = string | [string, Record<string, unknown>?];

const VARIABLES = ['OFFICE_IOS', 'OFFICE_QA_BUILD', 'GOOGLE_SERVICES_JSON'] as const;
const saved = Object.fromEntries(VARIABLES.map((name) => [name, process.env[name]]));

/** The evaluated config with only the given variables set, from a fresh copy of app.json. */
function evaluate(env: Partial<Record<(typeof VARIABLES)[number], string>> = {}): ExpoConfig {
  for (const name of VARIABLES) delete process.env[name];
  Object.assign(process.env, env);
  return appConfig({ config: structuredClone(appJson.expo) });
}

function pluginNamed(config: ExpoConfig, name: string): Plugin | undefined {
  return (config.plugins as Plugin[]).find((plugin) => (Array.isArray(plugin) ? plugin[0] : plugin) === name);
}

afterEach(() => {
  for (const name of VARIABLES) {
    if (saved[name] === undefined) delete process.env[name];
    else process.env[name] = saved[name];
  }
});

describe('app config without OFFICE_IOS (Android builds and OTAs)', () => {
  it('is app.json untouched, so the Android runtime fingerprint stays the same', () => {
    expect(evaluate()).toEqual(appJson.expo);
  });

  it('keeps the Android package and the iOS block that the installed APKs were fingerprinted with', () => {
    const config = evaluate();
    expect(config.android?.package).toBe('co.projectapp.office');
    expect(config.ios).toEqual({ supportsTablet: false });
    expect(config.runtimeVersion).toEqual({ policy: 'fingerprint' });
    expect(pluginNamed(config, 'expo-audio')).toEqual(['expo-audio', { microphonePermission: expect.any(String) }]);
    expect(pluginNamed(config, 'expo-secure-store')).toBe('expo-secure-store');
  });
});

describe('app config with OFFICE_IOS=1 (iOS builds and OTAs)', () => {
  it('adds the bundle identifier, the encryption answer and the mixed localizations', () => {
    const config = evaluate({ OFFICE_IOS: '1' });
    expect(config.ios).toEqual({
      supportsTablet: false,
      bundleIdentifier: 'co.projectapp.office',
      config: { usesNonExemptEncryption: false },
      infoPlist: { CFBundleAllowMixedLocalizations: true },
    });
  });

  it('takes the bundle identifier from eas.json, the one place to change it, and it matches the Android package', () => {
    const config = evaluate({ OFFICE_IOS: '1' });
    expect(config.ios?.bundleIdentifier).toBe(easJson.submit.production.ios.bundleIdentifier);
    expect(config.ios?.bundleIdentifier).toBe(appJson.expo.android?.package);
  });

  it('drops the unused audio background mode and Face ID string on iOS, and keeps the Spanish microphone text', () => {
    const config = evaluate({ OFFICE_IOS: '1' });
    expect(pluginNamed(config, 'expo-audio')).toEqual([
      'expo-audio',
      { microphonePermission: '0ff1ce usa el micrófono solo mientras grabas un audio para el equipo.', enableBackgroundPlayback: false },
    ]);
    expect(pluginNamed(config, 'expo-secure-store')).toEqual(['expo-secure-store', { faceIDPermission: false }]);
  });

  it('changes nothing else: Android, the other plugins and every other field stay as in app.json', () => {
    const config = evaluate({ OFFICE_IOS: '1' });
    const withoutIos = (value: ExpoConfig) => Object.fromEntries(Object.entries(value).filter(([key]) => key !== 'ios' && key !== 'plugins'));
    expect(withoutIos(config)).toEqual(withoutIos(appJson.expo));
    const plugins = config.plugins as Plugin[];
    const basePlugins = appJson.expo.plugins as Plugin[];
    const others = (list: Plugin[]) => list.filter((plugin) => !['expo-audio', 'expo-secure-store'].includes(Array.isArray(plugin) ? plugin[0] : plugin));
    expect(others(plugins)).toEqual(others(basePlugins));
    expect(plugins.length).toBe(basePlugins.length);
  });

  it('keeps the QA build Android-only and unaffected', () => {
    const qa = evaluate({ OFFICE_QA_BUILD: '1' });
    expect(qa.ios).toEqual({ supportsTablet: false });
    expect(qa.updates?.enabled).toBe(false);
  });
});

describe('eas.json for iOS', () => {
  const profiles = ['development', 'preview', 'production'] as const;

  it('sets OFFICE_IOS in the iOS env of every build profile, and never for Android', () => {
    for (const name of profiles) {
      const profile = easJson.build[name];
      expect(profile.ios?.env?.OFFICE_IOS).toBe('1');
      expect(profile.env?.OFFICE_IOS).toBeUndefined();
      expect(profile.android?.env?.OFFICE_IOS).toBeUndefined();
    }
  });

  it('builds preview for TestFlight on the preview channel, so the iPhone gets the same OTAs as the APKs', () => {
    const preview = easJson.build.preview;
    expect(preview.channel).toBe('preview');
    expect(preview.ios).toMatchObject({ distribution: 'store', environment: 'preview', autoIncrement: true });
    // The APK keeps its internal distribution.
    expect(preview.distribution).toBe('internal');
    expect(preview.android).toEqual({ buildType: 'apk' });
  });

  it('keeps the build numbers on EAS (remote, auto-incremented)', () => {
    expect(easJson.cli.appVersionSource).toBe('remote');
    expect(easJson.build.production.autoIncrement).toBe(true);
  });

  it('submits with the preview profile through production, and commits no account value or secret', () => {
    expect(easJson.submit.preview).toEqual({ extends: 'production' });
    const ios = easJson.submit.production.ios;
    for (const key of ['ascAppId', 'appleTeamId', 'appleId', 'ascApiKeyPath', 'ascApiKeyId', 'ascApiKeyIssuerId', 'companyName']) {
      expect(ios).not.toHaveProperty(key);
    }
  });
});

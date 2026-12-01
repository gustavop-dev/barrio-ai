// Native push: in-app routes for `data.url`, and registration with POST /api/v1/push/expo.
import * as Notifications from 'expo-notifications';
import * as SecureStore from 'expo-secure-store';
import '@/api/transport';
import { fakeServer } from '@/test/server';
import { ANDROID_CHANNEL, deviceName, registerForPush } from './register';
import { routeForUrl } from './routes';

jest.mock('expo', () => ({ isRunningInExpoGo: jest.fn(() => false) }));
jest.mock('expo-constants', () => ({ __esModule: true, default: { expoConfig: { extra: { eas: { projectId: 'proyecto-prueba' } } }, easConfig: null } }));
// As jest.setup's, but an ES module: `import * as Device` then reads this object, so a test can change the phone.
jest.mock('expo-device', () => ({ __esModule: true, isDevice: true, deviceName: 'Pixel de prueba', manufacturer: 'Google', modelName: 'Pixel 8' }));

const phone = jest.requireMock('expo-device') as { deviceName: string | null; manufacturer: string | null; modelName: string | null };
const ANDROID_PHONE = { ...phone };

/** Runs `body` as if on `os` ('ios' or 'android'), with the given device fields, and puts both back after. */
async function onPlatform<T>(os: 'ios' | 'android', device: Partial<typeof phone>, body: () => T | Promise<T>): Promise<T> {
  const { Platform } = require('react-native');
  const before = Platform.OS;
  Platform.OS = os;
  Object.assign(phone, device);
  try {
    return await body();
  } finally {
    Platform.OS = before;
    Object.assign(phone, ANDROID_PHONE);
  }
}

describe('routes for data.url', () => {
  it('maps app paths, query and anchors; refuses API routes and other origins', () => {
    expect(routeForUrl('/tu-turno')).toEqual({ pathname: '/tu-turno', params: {} });
    expect(routeForUrl('/tu-turno#turno-question-7')).toEqual({ pathname: '/tu-turno', params: { ancla: 'turno-question-7' } });
    expect(routeForUrl('/tu-turno/sabe')).toEqual({ pathname: '/tu-turno', params: { tab: 'sabe' } });
    expect(routeForUrl('/calendario/pieza/p-9')).toEqual({ pathname: '/calendario/pieza/p-9', params: {} });
    expect(routeForUrl('/?enviado=1')).toEqual({ pathname: '/', params: { enviado: '1' } });
    expect(routeForUrl('/resultados#resumen')).toEqual({ pathname: '/resultados', params: { ancla: 'resumen' } });
    // The monthly review is a tab of Resultados (its notification and «Ver la revisión» in Tu turno).
    expect(routeForUrl('/resultados#revision-mensual')).toEqual({ pathname: '/resultados', params: { pestana: 'mensual' } });
    expect(routeForUrl('/api/v1/linkedin/oauth/start')).toBeNull();
    expect(routeForUrl('//evil.example/x')).toBeNull();
    expect(routeForUrl('https://www.linkedin.com/')).toBeNull();
    expect(routeForUrl(undefined)).toBeNull();
  });
});

describe('push registration', () => {
  beforeEach(() => (SecureStore as unknown as { __store: Map<string, string> }).__store.clear());

  it('creates the «default» channel, asks permission and registers the Expo token', async () => {
    const server = fakeServer({ 'POST /api/v1/push/expo': { status: 201, body: { id: 'p1' } } });
    await expect(registerForPush()).resolves.toEqual({ status: 'registrado', token: 'ExponentPushToken[prueba]' });
    expect(ANDROID_CHANNEL).toBe('default');
    expect(Notifications.getExpoPushTokenAsync).toHaveBeenCalledWith({ projectId: 'proyecto-prueba' });
    expect(server.find('POST', '/api/v1/push/expo')[0]?.body).toEqual({ token: 'ExponentPushToken[prueba]', device_name: 'Pixel de prueba' });
    expect(await SecureStore.getItemAsync('oficina.push-expo')).toBe('ExponentPushToken[prueba]');
  });

  it('says when the person said no', async () => {
    jest.mocked(Notifications.getPermissionsAsync).mockResolvedValueOnce({ status: 'denied' } as never);
    jest.mocked(Notifications.requestPermissionsAsync).mockResolvedValueOnce({ status: 'denied' } as never);
    const server = fakeServer();
    await expect(registerForPush()).resolves.toEqual({ status: 'denegado' });
    expect(server.requests).toHaveLength(0);
  });

  it('on Android creates the «default» channel before asking for the token', async () => {
    fakeServer({ 'POST /api/v1/push/expo': { status: 201, body: { id: 'p1' } } });
    await onPlatform('android', {}, async () => {
      await expect(registerForPush()).resolves.toEqual({ status: 'registrado', token: 'ExponentPushToken[prueba]' });
    });
    expect(Notifications.setNotificationChannelAsync).toHaveBeenCalledWith('default', expect.objectContaining({ name: 'Avisos de 0ff1ce' }));
    const channelAt = jest.mocked(Notifications.setNotificationChannelAsync).mock.invocationCallOrder[0]!;
    expect(channelAt).toBeLessThan(jest.mocked(Notifications.getExpoPushTokenAsync).mock.invocationCallOrder[0]!);
  });

  it('on iOS registers the same Expo token (APNs behind it) without any Android channel', async () => {
    const server = fakeServer({ 'POST /api/v1/push/expo': { status: 201, body: { id: 'p2' } } });
    const iphone = { deviceName: 'iPhone', manufacturer: 'Apple', modelName: 'iPhone 15 Pro' };
    await onPlatform('ios', iphone, async () => {
      await expect(registerForPush()).resolves.toEqual({ status: 'registrado', token: 'ExponentPushToken[prueba]' });
    });
    expect(Notifications.setNotificationChannelAsync).not.toHaveBeenCalled();
    expect(Notifications.getExpoPushTokenAsync).toHaveBeenCalledWith({ projectId: 'proyecto-prueba' });
    expect(server.find('POST', '/api/v1/push/expo')[0]?.body).toEqual({ token: 'ExponentPushToken[prueba]', device_name: 'iPhone 15 Pro' });
  });

  it('names an iPhone by its model, since iOS 16 only answers «iPhone»; Android keeps the name she gave it', async () => {
    expect(await onPlatform('ios', { deviceName: 'iPhone', modelName: 'iPhone 15 Pro' }, deviceName)).toBe('iPhone 15 Pro');
    expect(await onPlatform('ios', { deviceName: null, modelName: 'iPhone 13' }, deviceName)).toBe('iPhone 13');
    // With Apple's entitlement the real name comes through, and it wins.
    expect(await onPlatform('ios', { deviceName: 'iPhone de Gustavo', modelName: 'iPhone 15 Pro' }, deviceName)).toBe('iPhone de Gustavo');
    expect(await onPlatform('ios', { deviceName: 'iPhone', modelName: null }, deviceName)).toBe('iPhone');
    expect(await onPlatform('android', {}, deviceName)).toBe('Pixel de prueba');
    expect(await onPlatform('android', { deviceName: null }, deviceName)).toBe('Google Pixel 8');
  });

  it('fails gracefully in Expo Go on Android (no remote pushes since SDK 53)', async () => {
    const expo = jest.requireMock('expo') as { isRunningInExpoGo: jest.Mock };
    const { Platform } = require('react-native');
    const os = Platform.OS;
    Platform.OS = 'android';
    expo.isRunningInExpoGo.mockReturnValueOnce(true);
    const server = fakeServer();
    await expect(registerForPush()).resolves.toEqual({ status: 'no-disponible', reason: 'expo-go-android' });
    expect(server.requests).toHaveLength(0);
    Platform.OS = os;
  });
});

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fakeServer } from '../test/fakeServer';
import { parsePushPayload, safeTargetUrl } from './payload';
import {
  detectPush,
  disablePush,
  disablePushForLogout,
  enablePush,
  PushError,
  syncPushSubscription,
  urlBase64ToUint8Array,
} from './push';
import { notificationOptions, renewSubscription } from './worker';

// A 65-byte P-256 public key in base64url, as the backend serves it.
const KEY_BYTES = Uint8Array.from({ length: 65 }, (_, i) => (i * 37 + 4) % 256);
const PUBLIC_KEY = btoa(String.fromCharCode(...KEY_BYTES))
  .replace(/\+/g, '-')
  .replace(/\//g, '_')
  .replace(/=+$/, '');

const SUBSCRIPTION_JSON = {
  endpoint: 'https://push.example/endpoint/123',
  expirationTime: null,
  keys: { p256dh: 'BPublicClientKey', auth: 'authSecret' },
};

function makeSubscription() {
  return {
    endpoint: SUBSCRIPTION_JSON.endpoint,
    options: { applicationServerKey: KEY_BYTES.buffer, userVisibleOnly: true },
    toJSON: () => SUBSCRIPTION_JSON,
    unsubscribe: vi.fn(async () => true),
  };
}

function installBrowser({
  permission = 'granted' as NotificationPermission,
  current = 'default' as NotificationPermission,
  existing = null as ReturnType<typeof makeSubscription> | null,
  userAgent = 'Mozilla/5.0 (X11; Linux x86_64) Chrome/140',
} = {}) {
  const created = makeSubscription();
  const pushManager = {
    getSubscription: vi.fn(async () => existing),
    subscribe: vi.fn(async () => created),
  };
  const registration = { pushManager };
  Object.defineProperty(navigator, 'serviceWorker', {
    configurable: true,
    value: { ready: Promise.resolve(registration) },
  });
  Object.defineProperty(navigator, 'userAgent', { configurable: true, value: userAgent });
  vi.stubGlobal('PushManager', function PushManager() {});
  const requestPermission = vi.fn(async () => permission);
  vi.stubGlobal(
    'Notification',
    Object.assign(function Notification() {}, { permission: current, requestPermission }),
  );
  return { pushManager, created, requestPermission };
}

beforeEach(() => {
  document.cookie = 'csrftoken=tok';
});

afterEach(() => {
  Reflect.deleteProperty(navigator, 'serviceWorker');
  Reflect.deleteProperty(navigator, 'userAgent');
});

describe('push subscription', () => {
  it('decodes the base64url VAPID key', () => {
    expect(Array.from(urlBase64ToUint8Array(PUBLIC_KEY))).toEqual(Array.from(KEY_BYTES));
  });

  it('asks permission first, subscribes with the backend VAPID key and sends the subscription', async () => {
    const browser = installBrowser();
    const server = fakeServer({
      'GET /api/v1/push/key': { body: { public_key: PUBLIC_KEY } },
      'POST /api/v1/push/subscriptions': { status: 201, body: { ok: true } },
    });

    await enablePush();

    expect(browser.requestPermission).toHaveBeenCalledOnce();
    // Permission is requested before any network call (iOS needs the user gesture).
    expect(browser.requestPermission.mock.invocationCallOrder[0]!).toBeLessThan(
      server.fetch.mock.invocationCallOrder[0]!,
    );
    expect(browser.pushManager.subscribe).toHaveBeenCalledOnce();
    const options = browser.pushManager.subscribe.mock.calls[0] as unknown as [PushSubscriptionOptionsInit];
    expect(options[0].userVisibleOnly).toBe(true);
    expect(Array.from(options[0].applicationServerKey as Uint8Array)).toEqual(Array.from(KEY_BYTES));
    const [saved] = server.find('POST', '/api/v1/push/subscriptions');
    expect(saved?.body).toEqual(SUBSCRIPTION_JSON);
    expect(saved?.headers['x-csrftoken']).toBe('tok');
  });

  it('reuses an existing subscription made with the same key', async () => {
    const browser = installBrowser({ existing: makeSubscription() });
    const server = fakeServer({
      'GET /api/v1/push/key': { body: { public_key: PUBLIC_KEY } },
      'POST /api/v1/push/subscriptions': { status: 200, body: {} },
    });
    await enablePush();
    expect(browser.pushManager.subscribe).not.toHaveBeenCalled();
    expect(server.find('POST', '/api/v1/push/subscriptions')).toHaveLength(1);
  });

  it('stops without subscribing when permission is denied', async () => {
    const browser = installBrowser({ permission: 'denied' });
    const server = fakeServer({});
    await expect(enablePush()).rejects.toBeInstanceOf(PushError);
    expect(browser.pushManager.subscribe).not.toHaveBeenCalled();
    expect(server.requests).toHaveLength(0);
  });

  it('requires the home-screen app on iPhone', async () => {
    const browser = installBrowser({
      userAgent: 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1',
    });
    expect(detectPush()).toMatchObject({ ios: true, standalone: false, needsInstall: true });
    await expect(enablePush()).rejects.toThrow(/pantalla de inicio/);
    expect(browser.requestPermission).not.toHaveBeenCalled();
  });

  it('unsubscribes on the backend and in the browser', async () => {
    const existing = makeSubscription();
    installBrowser({ existing });
    const server = fakeServer({ 'POST /api/v1/push/unsubscribe': { status: 204 } });
    await disablePush();
    const [sent] = server.find('POST', '/api/v1/push/unsubscribe');
    expect(sent?.body).toEqual({ endpoint: SUBSCRIPTION_JSON.endpoint });
    expect(existing.unsubscribe).toHaveBeenCalledOnce();
  });
});

describe('push kept in sync without Ajustes', () => {
  it('sends the subscription again at start when the permission is already granted, without asking', async () => {
    const browser = installBrowser({ current: 'granted', existing: makeSubscription() });
    const server = fakeServer({
      'GET /api/v1/push/key': { body: { public_key: PUBLIC_KEY } },
      'POST /api/v1/push/subscriptions': { status: 200, body: {} },
    });
    await expect(syncPushSubscription()).resolves.toBe('synced');
    expect(browser.requestPermission).not.toHaveBeenCalled();
    expect(browser.pushManager.subscribe).not.toHaveBeenCalled();
    expect(server.find('POST', '/api/v1/push/subscriptions')[0]?.body).toEqual(SUBSCRIPTION_JSON);
  });

  it('subscribes again when the browser dropped the subscription', async () => {
    const browser = installBrowser({ current: 'granted', existing: null });
    const server = fakeServer({
      'GET /api/v1/push/key': { body: { public_key: PUBLIC_KEY } },
      'POST /api/v1/push/subscriptions': { status: 201, body: {} },
    });
    await expect(syncPushSubscription()).resolves.toBe('synced');
    expect(browser.pushManager.subscribe).toHaveBeenCalledOnce();
    expect(server.find('POST', '/api/v1/push/subscriptions')).toHaveLength(1);
  });

  it('does nothing while the permission was never given, and never throws', async () => {
    const browser = installBrowser({ current: 'default' });
    const server = fakeServer({});
    await expect(syncPushSubscription()).resolves.toBe('skipped');
    expect(browser.requestPermission).not.toHaveBeenCalled();
    expect(server.requests).toHaveLength(0);
    installBrowser({ current: 'granted' });
    fakeServer({
      'GET /api/v1/push/key': {
        status: 503,
        body: { detail: 'Notificaciones no configuradas en el servidor (VAPID).' },
      },
    });
    await expect(syncPushSubscription()).resolves.toBe('failed');
  });

  it('turns push off before a logout without ever holding it up', async () => {
    const existing = makeSubscription();
    installBrowser({ current: 'granted', existing });
    const server = fakeServer({
      'POST /api/v1/push/unsubscribe': () => Promise.reject(new TypeError('Failed to fetch')),
    });
    await expect(disablePushForLogout()).resolves.toBeUndefined();
    expect(server.find('POST', '/api/v1/push/unsubscribe')).toHaveLength(1);
    expect(existing.unsubscribe).toHaveBeenCalledOnce();
  });
});

describe('service worker helpers', () => {
  it('shows every notification: no tag, the tag travels in data', () => {
    const options = notificationOptions(
      { title: 'Te toca', body: 'Una pregunta', url: '/tu-turno', tag: '02-question' },
      'https://barrio.example/tu-turno',
    );
    expect(options).not.toHaveProperty('tag');
    expect(options.data).toEqual({ url: 'https://barrio.example/tu-turno', tag: '02-question' });
  });

  it('renews a dropped subscription with the old key and saves it, or says it could not', async () => {
    const created = makeSubscription() as unknown as PushSubscription;
    const subscribe = vi.fn(async () => created);
    const fetchKey = vi.fn(async () => KEY_BYTES);
    const save = vi.fn(async () => true);
    await expect(
      renewSubscription({ newSubscription: null, oldKey: KEY_BYTES.buffer, fetchKey, subscribe, save }),
    ).resolves.toEqual({ subscription: created, saved: true });
    expect(fetchKey).not.toHaveBeenCalled();
    expect(subscribe).toHaveBeenCalledWith(KEY_BYTES.buffer);
    expect(save).toHaveBeenCalledWith(SUBSCRIPTION_JSON);

    const unsaved = await renewSubscription({
      newSubscription: created,
      oldKey: null,
      fetchKey,
      subscribe,
      save: async () => false,
    });
    expect(unsaved.saved).toBe(false);
    const noKey = await renewSubscription({
      newSubscription: null,
      oldKey: null,
      fetchKey: async () => null,
      subscribe,
      save,
    });
    expect(noKey).toEqual({ subscription: null, saved: false });
  });
});

describe('push payload (service worker)', () => {
  it('reads title, body, url and tag', () => {
    expect(
      parsePushPayload(
        JSON.stringify({ title: 'Máquina en pausa', body: '429 de LinkedIn', url: '/maquina', tag: 'pause' }),
      ),
    ).toEqual({
      title: 'Máquina en pausa',
      body: '429 de LinkedIn',
      url: '/maquina',
      tag: 'pause',
    });
    expect(parsePushPayload('texto plano')).toMatchObject({ title: '02', body: 'texto plano', url: '/' });
    expect(parsePushPayload(null)).toMatchObject({ title: '02', url: '/' });
  });

  it('opens only same-origin URLs', () => {
    const origin = 'https://barrio.example';
    expect(safeTargetUrl('/acciones?state=uncertain', origin)).toBe('https://barrio.example/acciones?state=uncertain');
    expect(safeTargetUrl('https://evil.example/x', origin)).toBe('https://barrio.example/');
    expect(safeTargetUrl(undefined, origin)).toBe('https://barrio.example/');
  });
});

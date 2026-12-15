// Web Push subscription with the backend's VAPID key.

import { deletePushSubscription, getPushKey, savePushSubscription } from '../api/endpoints';
import { urlBase64ToUint8Array } from './worker';

export interface PushSupport {
  /** Service worker, PushManager and Notification are all available. */
  supported: boolean;
  ios: boolean;
  /** Running as an installed app (home screen). */
  standalone: boolean;
  /** iPhone/iPad Safari: Web Push only works once added to the home screen. */
  needsInstall: boolean;
  permission: NotificationPermission | 'unsupported';
}

export class PushError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'PushError';
  }
}

export function detectPush(): PushSupport {
  const nav = navigator as Navigator & { standalone?: boolean };
  const ua = nav.userAgent ?? '';
  const ios = /iPad|iPhone|iPod/.test(ua) || (/Macintosh/.test(ua) && (nav.maxTouchPoints ?? 0) > 1);
  const standalone =
    (typeof window.matchMedia === 'function' && window.matchMedia('(display-mode: standalone)').matches) ||
    nav.standalone === true;
  const supported = 'serviceWorker' in nav && 'PushManager' in window && 'Notification' in window;
  return {
    supported,
    ios,
    standalone,
    needsInstall: ios && !standalone,
    permission: 'Notification' in window ? Notification.permission : 'unsupported',
  };
}

// Also used by the service worker (src/sw.ts), which cannot import the API client.
export { urlBase64ToUint8Array } from './worker';

function sameKey(current: ArrayBuffer | null | undefined, wanted: Uint8Array): boolean {
  if (!current) return false;
  const bytes = new Uint8Array(current);
  return bytes.length === wanted.length && bytes.every((b, i) => b === wanted[i]);
}

export async function getRegistration(timeoutMs = 10_000): Promise<ServiceWorkerRegistration> {
  if (!('serviceWorker' in navigator)) throw new PushError('Este navegador no admite service workers.');
  let timer: ReturnType<typeof setTimeout> | undefined;
  const timeout = new Promise<never>((_, reject) => {
    timer = setTimeout(
      () =>
        reject(
          new PushError(
            'El service worker no está activo. Abre la app instalada (no el modo de desarrollo) y vuelve a intentarlo.',
          ),
        ),
      timeoutMs,
    );
  });
  try {
    return await Promise.race([navigator.serviceWorker.ready, timeout]);
  } finally {
    clearTimeout(timer);
  }
}

export async function currentSubscription(): Promise<PushSubscription | null> {
  if (!detectPush().supported) return null;
  const registration = await getRegistration();
  return registration.pushManager.getSubscription();
}

/**
 * Must run from a click: iOS only shows the permission prompt inside a user
 * gesture, so permission is requested before any network round trip.
 */
export async function enablePush(): Promise<PushSubscription> {
  const support = detectPush();
  if (support.needsInstall)
    throw new PushError('En iPhone, primero añade 02 a la pantalla de inicio y ábrela desde allí.');
  if (!support.supported) throw new PushError('Este navegador no admite notificaciones push.');
  const permission = await Notification.requestPermission();
  if (permission !== 'granted') {
    throw new PushError(
      permission === 'denied'
        ? 'Las notificaciones están bloqueadas. Actívalas en los ajustes del navegador o del sistema para 02.'
        : 'No se concedió el permiso de notificaciones.',
    );
  }
  return subscribeAndSave(await getRegistration());
}

/** Subscribes with the server's key (again, if the browser holds one for another key) and tells the server. */
async function subscribeAndSave(registration: ServiceWorkerRegistration): Promise<PushSubscription> {
  const { public_key: publicKey } = await getPushKey();
  if (!publicKey) throw new PushError('El servidor no tiene clave VAPID configurada.');
  const applicationServerKey = urlBase64ToUint8Array(publicKey);
  let subscription = await registration.pushManager.getSubscription();
  if (subscription && !sameKey(subscription.options?.applicationServerKey, applicationServerKey)) {
    await subscription.unsubscribe();
    subscription = null;
  }
  subscription ??= await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey });
  await savePushSubscription(subscription.toJSON());
  return subscription;
}

/**
 * At every start with the session open, and when the service worker says the subscription changed: if this device
 * already allowed notifications, its subscription is checked and sent to the server again, silently (subscribing
 * anew if the browser dropped it, as iOS does after a while or after an update). el miembro never has to go to Ajustes
 * to «activate» them again. Never asks for the permission, never throws.
 */
export async function syncPushSubscription(): Promise<'synced' | 'skipped' | 'failed'> {
  const support = detectPush();
  if (!support.supported || support.needsInstall || support.permission !== 'granted') return 'skipped';
  try {
    await subscribeAndSave(await getRegistration(5_000));
    return 'synced';
  } catch {
    return 'failed';
  }
}

export async function disablePush(timeoutMs?: number): Promise<void> {
  const registration = await getRegistration(timeoutMs);
  const subscription = await registration.pushManager.getSubscription();
  if (!subscription) return;
  try {
    await deletePushSubscription(subscription.endpoint);
  } finally {
    await subscription.unsubscribe();
  }
}

/**
 * «Cerrar sesión» turns off this device's notifications first, while the session can still tell the server (as the
 * native app unregisters its token before revoking it). Never throws and never holds the logout for long: without
 * push, without a service worker or without network, the logout goes on.
 */
export async function disablePushForLogout(timeoutMs = 4000): Promise<void> {
  if (!detectPush().supported) return;
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    await Promise.race([
      disablePush(timeoutMs),
      new Promise<void>((resolve) => (timer = setTimeout(resolve, timeoutMs))),
    ]);
  } catch {
    // Best effort: the server also drops a subscription the push service reports as gone.
  } finally {
    clearTimeout(timer);
  }
}

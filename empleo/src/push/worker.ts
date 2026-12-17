// What the service worker does with a push and with a renewed subscription, without worker globals so the tests (and
// the page, for the message names) can use it. src/sw.ts wires it to the events.
import type { PushPayload } from './payload';

/** Posted to the open windows when a push arrives: the page reloads Notificaciones and the Bandeja (PUS-06). */
export const PUSH_RECEIVED = 'oficina:push-recibido';
/** Posted when the browser renewed the subscription and the worker could not tell the server itself. */
export const SUBSCRIPTION_CHANGED = 'oficina:suscripcion-cambiada';

/** The VAPID public key as the backend serves it (base64url) to the bytes PushManager.subscribe wants. */
export function urlBase64ToUint8Array(base64: string): Uint8Array<ArrayBuffer> {
  const padding = '='.repeat((4 - (base64.length % 4)) % 4);
  const normalized = (base64 + padding).replace(/-/g, '+').replace(/_/g, '/');
  const raw = atob(normalized);
  const output = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) output[i] = raw.charCodeAt(i);
  return output;
}

export interface WorkerMessage {
  type: typeof PUSH_RECEIVED | typeof SUBSCRIPTION_CHANGED;
  /** The notification's kind and object (`02-<kind>`), for a page that wants to know what arrived. */
  tag?: string;
}

/**
 * Every notification is shown, as the native app does: no `tag`, so a second «Te toca» does not silently replace the
 * first one in the notification centre (iOS does not even alert again for a replaced one). The server already sends
 * each event only once (it dedupes by `ref`); the tag travels in `data` for whoever needs it.
 */
export function notificationOptions(payload: PushPayload, url: string): NotificationOptions {
  return {
    body: payload.body,
    data: { url, tag: payload.tag ?? null },
    icon: '/icons/icon-192.png',
    badge: '/icons/badge-96.png',
    lang: 'es',
  };
}

export interface RenewDeps {
  /** The subscription the browser already made, if the event brings it. */
  newSubscription: PushSubscription | null | undefined;
  /** The key the old subscription used (the event's oldSubscription), or null. */
  oldKey: ArrayBuffer | null | undefined;
  /** GET /api/v1/push/key, decoded; null if it cannot be read. */
  fetchKey: () => Promise<BufferSource | null>;
  subscribe: (applicationServerKey: BufferSource) => Promise<PushSubscription>;
  /** POST /api/v1/push/subscriptions from the worker; false when it cannot (no CSRF token there, no network). */
  save: (subscription: PushSubscriptionJSON) => Promise<boolean>;
}

/**
 * `pushsubscriptionchange`: the browser dropped or renewed the subscription. Subscribe again with the same key (or
 * the server's), and save it. Returns whether the server was told; when it was not, the open windows are asked to do
 * it (they have the session's CSRF token) and the next start of the app does it anyway (syncPushSubscription).
 */
export async function renewSubscription(
  deps: RenewDeps,
): Promise<{ subscription: PushSubscription | null; saved: boolean }> {
  let subscription = deps.newSubscription ?? null;
  if (!subscription) {
    const key = deps.oldKey ?? (await deps.fetchKey());
    if (!key) return { subscription: null, saved: false };
    subscription = await deps.subscribe(key);
  }
  const saved = await deps.save(subscription.toJSON()).catch(() => false);
  return { subscription, saved };
}

interface PushWindow {
  url: string;
  focus(): Promise<unknown>;
  navigate(url: string): Promise<{ focus(): Promise<unknown> } | null>;
}
/** El clic enfoca la vista existente, reutiliza la ventana de 02 o abre una nueva. */
export async function openPushTarget(
  url: string,
  windows: readonly PushWindow[],
  openWindow: (url: string) => Promise<unknown>,
) {
  const exact = windows.find((client) => client.url === url);
  if (exact) return exact.focus();
  const sameApp = windows.find((client) => new URL(client.url).origin === new URL(url).origin);
  if (sameApp) {
    const navigated = await sameApp.navigate(url).catch(() => null);
    if (navigated) return navigated.focus();
    return openWindow(url);
  }
  return openWindow(url);
}

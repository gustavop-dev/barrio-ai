/// <reference lib="webworker" />
// Service worker of the office: app-shell precache, Web Push and notification clicks.
// Responses from /api/ are never cached.

import { clientsClaim } from 'workbox-core';
import { cleanupOutdatedCaches, createHandlerBoundToURL, precacheAndRoute } from 'workbox-precaching';
import { NavigationRoute, registerRoute } from 'workbox-routing';
import { NetworkOnly } from 'workbox-strategies';
import { parsePushPayload, safeTargetUrl } from './push/payload';
import { notificationOptions, PUSH_RECEIVED, renewSubscription, SUBSCRIPTION_CHANGED, urlBase64ToUint8Array, type WorkerMessage } from './push/worker';

declare const self: ServiceWorkerGlobalScope & { __WB_MANIFEST: (string | { url: string; revision: string | null })[] };

// `/conectar/` is the remote view of the server's browser («Conectar LinkedIn», served by Caddy): without it here the
// link's redirect would land on the app shell instead of LinkedIn's page.
const BACKEND = /^\/(api|admin|static|conectar)(\/|$)|^\/health$/;

self.skipWaiting();
clientsClaim();
cleanupOutdatedCaches();

// Build output only (JS, CSS, HTML, icons, sprites). Nothing from the backend.
precacheAndRoute(self.__WB_MANIFEST);

// Backend reads always go to the network, explicitly and without a cache. Writes
// (POST…) never match a Workbox route, so the browser sends them untouched.
registerRoute(({ url }) => url.origin === self.location.origin && BACKEND.test(url.pathname), new NetworkOnly(), 'GET');

// Client-side routes (/maquina, /acciones…) open the cached shell, even offline.
registerRoute(new NavigationRoute(createHandlerBoundToURL('index.html'), { denylist: [BACKEND] }));

self.addEventListener('push', (event: PushEvent) => {
  let raw: string | null;
  try {
    raw = event.data ? event.data.text() : null;
  } catch {
    raw = null;
  }
  const payload = parsePushPayload(raw);
  const url = safeTargetUrl(payload.url, self.location.origin);
  event.waitUntil(
    Promise.all([
      self.registration.showNotification(payload.title, notificationOptions(payload, url)),
      // An open app reloads Notificaciones and the Bandeja at once (PUS-06).
      tellWindows({ type: PUSH_RECEIVED, tag: payload.tag }),
    ]),
  );
});

async function tellWindows(message: WorkerMessage) {
  const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
  for (const client of windows) client.postMessage(message);
  return windows.length;
}

/** The session cookie travels with the worker's requests; the CSRF token only where the Cookie Store API exists. */
async function saveFromWorker(subscription: PushSubscriptionJSON): Promise<boolean> {
  const store = (self as unknown as { cookieStore?: { get(name: string): Promise<{ value?: string } | null> } }).cookieStore;
  const csrf = store ? ((await store.get('csrftoken').catch(() => null))?.value ?? '') : '';
  if (!csrf) return false;
  const response = await fetch('/api/v1/push/subscriptions', {
    method: 'POST',
    credentials: 'same-origin',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-CSRFToken': csrf },
    body: JSON.stringify(subscription),
  });
  return response.ok;
}

// The browser dropped or renewed the subscription (it may, at any time): subscribe again and tell the server, or ask
// an open window to (it has the CSRF token); the next start of the app re-syncs it in any case.
self.addEventListener('pushsubscriptionchange', (event: Event) => {
  const change = event as ExtendableEvent & { oldSubscription?: PushSubscription | null; newSubscription?: PushSubscription | null };
  change.waitUntil(
    (async () => {
      const { saved } = await renewSubscription({
        newSubscription: change.newSubscription,
        oldKey: change.oldSubscription?.options?.applicationServerKey,
        fetchKey: async () => {
          const response = await fetch('/api/v1/push/key', { credentials: 'same-origin', headers: { Accept: 'application/json' } });
          const data = response.ok ? ((await response.json()) as { public_key?: string }) : null;
          return data?.public_key ? urlBase64ToUint8Array(data.public_key) : null;
        },
        subscribe: (applicationServerKey) => self.registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey }),
        save: saveFromWorker,
      }).catch(() => ({ saved: false }));
      if (!saved) await tellWindows({ type: SUBSCRIPTION_CHANGED });
    })(),
  );
});

self.addEventListener('notificationclick', (event: NotificationEvent) => {
  event.notification.close();
  const data = event.notification.data as { url?: unknown } | null;
  const url = safeTargetUrl(data?.url, self.location.origin);
  event.waitUntil(
    (async () => {
      const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
      const exact = windows.find((client) => client.url === url);
      if (exact) return exact.focus();
      const sameApp = windows.find((client) => new URL(client.url).origin === self.location.origin);
      if (sameApp) {
        const navigated = await sameApp.navigate(url).catch(() => null);
        return (navigated ?? sameApp).focus();
      }
      return self.clients.openWindow(url);
    })(),
  );
});

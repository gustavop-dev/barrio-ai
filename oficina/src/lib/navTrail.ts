// Where each view was opened from, so «‹ Calendario» on a detail view goes back to the real previous place in the app
// (the native app's stack back, movil/src/push/push.ts BACK_LABEL) and not to a fixed parent. Each history entry
// (location.key) remembers the entry it was pushed from; a replace keeps the origin of the entry it replaced; a push
// that only changes the query or the anchor of the same view (a tab, a filter) keeps the origin and counts one more
// step. Kept in sessionStorage, so a reload of the installed app still knows. A view opened cold (a deep link, a
// notification, a reload of the first page) has no origin: the caller's fixed parent is the fallback.
import { useLayoutEffect, useSyncExternalStore } from 'react';
import { matchPath, useLocation, useNavigationType } from 'react-router-dom';

export interface Origin {
  /** pathname + search + hash of the place it was opened from. */
  path: string;
  /** History entries to go back to reach it (more than 1 after tab or filter changes on the same view). */
  steps: number;
}

const STORAGE_KEY = 'oficina.recorrido';
const LIMIT = 200;

function load(): Record<string, Origin> {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : {};
    return parsed && typeof parsed === 'object' ? (parsed as Record<string, Origin>) : {};
  } catch {
    return {};
  }
}

let origins: Record<string, Origin> = load();
let current: { key: string; path: string; pathname: string } | null = null;
const listeners = new Set<() => void>();

function save() {
  const keys = Object.keys(origins);
  if (keys.length > LIMIT) for (const key of keys.slice(0, keys.length - LIMIT)) delete origins[key];
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(origins));
  } catch {
    // Private mode: the trail lives as long as the page.
  }
}

/** Called on every location change (App), with react-router's navigation type. */
export function recordLocation(location: { key: string; pathname: string; search: string; hash: string }, action: string) {
  const path = `${location.pathname}${location.search}${location.hash}`;
  const previous = current;
  current = { key: location.key, path, pathname: location.pathname };
  if (!previous || previous.key === location.key) return;
  let next: Origin | undefined;
  if (action === 'PUSH') {
    if (previous.pathname === location.pathname) {
      const before = origins[previous.key];
      next = before ? { path: before.path, steps: before.steps + 1 } : undefined;
    } else {
      next = { path: previous.path, steps: 1 };
    }
  } else if (action === 'REPLACE') {
    next = origins[previous.key];
  } else {
    return;
  }
  if (!next || origins[location.key] === next) return;
  origins = { ...origins, [location.key]: next };
  save();
  listeners.forEach((listener) => listener());
}

/** Records every navigation of the app (AppRoutes), before paint so the back link already names its origin. */
export function useRecordNavigation() {
  const location = useLocation();
  const action = useNavigationType();
  useLayoutEffect(() => {
    recordLocation(location, action);
  }, [location, action]);
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** The origin of the history entry `key`, kept up to date. */
export function useOrigin(key: string): Origin | null {
  return useSyncExternalStore(
    subscribe,
    () => origins[key] ?? null,
    () => null,
  );
}

/** The views a back link can name, as the native app's BACK_LABEL. */
const PLACES: readonly [pattern: string, label: string][] = [
  ['/', 'Oficina'],
  ['/tu-turno', 'Bandeja'],
  ['/tu-turno/sabe', 'Bandeja'],
  ['/notificaciones', 'Notificaciones'],
  ['/calendario', 'Calendario'],
  ['/calendario/pieza/:pieceId', 'Pieza'],
  ['/resultados', 'Resultados'],
  ['/personas', 'Personas'],
  ['/personas/:contactId', 'Persona'],
  ['/galeria', 'Galería'],
  ['/ajustes', 'Ajustes'],
  ['/equipo', 'Equipo'],
];

/** «Calendario» for /calendario?fecha=…, null for a place the app does not name (the login, an unknown path). */
export function placeLabel(path: string): string | null {
  const pathname = path.split(/[?#]/)[0] || '/';
  return PLACES.find(([pattern]) => matchPath(pattern, pathname))?.[1] ?? null;
}

/** For tests: forget the trail. */
export function resetTrailForTests() {
  origins = {};
  current = null;
  try {
    sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // Nothing kept.
  }
}

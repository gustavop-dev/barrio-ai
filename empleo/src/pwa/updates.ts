// New versions of the app. The service worker activates a new version as soon as it is installed (sw.ts:
// skipWaiting + clientsClaim) and the page then has to reload to run it. On an iPhone the installed app is rarely
// closed, so: every time it comes back to the foreground it asks the server for a new version, and the reload waits
// for a moment that loses nothing. Never while typing in a field, with a sheet or a modal open, or recording; then it
// happens at the next change of view, or when the app goes to the background.
import { useEffect } from 'react';
import { useLocation } from 'react-router-dom';
import { isRecording } from '../capture/recorder';

const TYPING =
  'input:not([type="checkbox"]):not([type="radio"]):not([type="button"]):not([type="submit"]):not([type="range"]), textarea, select, [contenteditable=""], [contenteditable="true"]';
/** At most one update check per this time (iOS fires visibilitychange often). */
const CHECK_EVERY_MS = 60_000;

let reloadPending: (() => void) | null = null;

/** Something would be lost by a reload now: a field being typed in, an open sheet or modal, a recording. */
export function busyForReload(): boolean {
  const active = document.activeElement;
  if (active instanceof Element && active.matches(TYPING)) return true;
  if (document.querySelector('[aria-modal="true"]')) return true;
  return Boolean(document.querySelector('[data-unsaved="true"], [aria-busy="true"]')) || isRecording();
}

/** The new version is active: reload now if nothing would be lost, or at the next safe moment. */
export function reloadWhenSafe(reload: () => void = () => window.location.reload()) {
  if (!busyForReload()) {
    reloadPending = null;
    reload();
    return;
  }
  reloadPending = reload;
}

/** A safe moment (a change of view, the app going to the background): the pending reload happens if nothing is open. */
export function atSafeMoment() {
  if (!reloadPending || busyForReload()) return;
  const reload = reloadPending;
  reloadPending = null;
  reload();
}

export function updatePending(): boolean {
  return reloadPending !== null;
}

/**
 * From registerSW's onRegisteredSW: back in the foreground, ask for a new version (at most once a minute); going to
 * the background, a pending reload happens if it can.
 */
export function watchForUpdates(
  registration: ServiceWorkerRegistration | undefined,
  now: () => number = Date.now,
): () => void {
  let lastCheck = now();
  const onVisibility = () => {
    if (document.visibilityState === 'hidden') {
      atSafeMoment();
      return;
    }
    if (!registration || now() - lastCheck < CHECK_EVERY_MS) return;
    lastCheck = now();
    void registration.update().catch(() => undefined);
  };
  document.addEventListener('visibilitychange', onVisibility);
  return () => document.removeEventListener('visibilitychange', onVisibility);
}

/** Every change of view is a safe moment for a pending reload (AppRoutes). */
export function useReloadOnNavigation() {
  const { key } = useLocation();
  useEffect(() => {
    atSafeMoment();
  }, [key]);
}

/** For tests. */
export function resetUpdatesForTests() {
  reloadPending = null;
}

// The veto's «Deshacer» window in the PWA (the queue is shared with the native app: compartido/src/logic/pendingVeto.ts).
// The reject waits until the «Vetada» toast leaves the screen (5 s), or goes at once when the app stops being on screen:
// an installed PWA on the iPhone is suspended soon after it goes to the background, and a reload (a new version) or
// closing the page would drop a veto still waiting. So the queue sends everything pending on `visibilitychange` to
// hidden, on `pagehide` and on `freeze`, with fetch `keepalive` so the request outlives the page. Moving between views
// inside the app does not lose it either: the queue and the toast live outside the views.
import { useSyncExternalStore } from 'react';
import { createVetoQueue, type PendingVetoHandle, type ScheduleVeto } from '../../../../compartido/src/logic/pendingVeto';

export type { PendingVetoHandle, ScheduleVeto };

/** The «Deshacer» toast lasts this long (Toast.tsx). */
export const VETO_UNDO_MS = 5000;
/** Past the window, a veto whose toast never reported back goes anyway. */
const LATE_SEND_MS = 5000;

/** Calls `flush` whenever the page stops being on screen or is about to go away. */
function watchPage(flush: () => void): () => void {
  const onVisibility = () => {
    if (document.visibilityState === 'hidden') flush();
  };
  document.addEventListener('visibilitychange', onVisibility);
  window.addEventListener('pagehide', flush);
  document.addEventListener('freeze', flush);
  return () => {
    document.removeEventListener('visibilitychange', onVisibility);
    window.removeEventListener('pagehide', flush);
    document.removeEventListener('freeze', flush);
  };
}

const queue = createVetoQueue({ lateSendMs: VETO_UNDO_MS + LATE_SEND_MS, watchBackground: watchPage, keepalive: true });

/** Holds the reject until its window ends; returns «Deshacer» and the end of the window. */
export function scheduleVeto(veto: ScheduleVeto): PendingVetoHandle {
  return queue.schedule(veto);
}

export function cancelVeto(actionId: string): boolean {
  return queue.cancel(actionId);
}

/** Sends every pending veto now. */
export function flushVetoes(): Promise<void> {
  return queue.flush();
}

/** Whether some veto still waits its window (nothing is sent yet). */
export function hasPendingVetoes(): boolean {
  return queue.size() > 0;
}

/** True while the veto of this action waits its «Deshacer» window. */
export function usePendingVeto(actionId: string | null | undefined): boolean {
  return useSyncExternalStore(
    queue.subscribe,
    () => queue.isPending(actionId),
    () => false,
  );
}

// A veto waits the «Deshacer» window (toastDurations.withUndo, 5 s) before it reaches the backend: the
// API cannot take a reject back, so «Deshacer» cancels it before it is sent. The window is its toast's:
// the veto goes when the «Vetada» toast leaves the screen (Veto.tsx passes `send` as the toast's
// onExpire), never on a clock of its own that could run out while «Deshacer» still shows. A late timer
// only covers a toast that never reports back. The store lives outside the views, so leaving the screen
// does not lose a veto, and the app going to the background sends the pending ones at once (a killed
// app would lose them otherwise). The queue itself is shared with the PWA (compartido/src/logic/pendingVeto.ts);
// here the app says how it notices the background (AppState) and how long the window is.
import { createVetoQueue, type PendingVetoHandle, type ScheduleVeto } from '@compartido/logic/pendingVeto';
import { useSyncExternalStore } from 'react';
import { AppState } from 'react-native';
import { toastDurations } from '@/theme/motion';

export type { PendingVetoHandle, ScheduleVeto };

/** Past the «Deshacer» window, a veto whose toast never reported back goes anyway. */
const LATE_SEND_MS = 5000;

const queue = createVetoQueue({
  lateSendMs: toastDurations.withUndo + LATE_SEND_MS,
  watchBackground: (flush) => {
    const subscription = AppState.addEventListener('change', (state) => {
      if (state !== 'active') flush();
    });
    return () => subscription.remove();
  },
});

/** Holds the reject until its window ends; returns «Deshacer» and the end of the window. */
export function scheduleVeto(veto: ScheduleVeto): PendingVetoHandle {
  return queue.schedule(veto);
}

export function cancelVeto(actionId: string): boolean {
  return queue.cancel(actionId);
}

/** Sends every pending veto now (the app leaves the foreground). */
export function flushVetoes(): Promise<void> {
  return queue.flush();
}

/** True while the veto of this action waits its «Deshacer» window. */
export function usePendingVeto(actionId: string | null | undefined): boolean {
  return useSyncExternalStore(
    queue.subscribe,
    () => queue.isPending(actionId),
    () => false,
  );
}

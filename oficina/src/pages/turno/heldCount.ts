// The Bandeja counter counts down only once a card has left the list (with its group's counter), not when GET /tu-turno
// already says it is gone (the app's movil/src/turno/heldCount.ts). While Tu turno still shows a card that the backend
// no longer lists, it publishes it here and the shell's counter keeps counting it.
import { useSyncExternalStore } from 'react';

export interface HeldTurno {
  /** Cards still counted on screen that the backend no longer lists. */
  count: number;
  /** How many of them are urgent (they keep the counter in alerta). */
  urgent: number;
}

export const NO_HELD: HeldTurno = { count: 0, urgent: 0 };

let held: HeldTurno = NO_HELD;
const listeners = new Set<() => void>();

export function setHeldTurno(next: HeldTurno): void {
  if (next.count === held.count && next.urgent === held.urgent) return;
  held = next.count || next.urgent ? next : NO_HELD;
  for (const listener of listeners) listener();
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

const snapshot = () => held;

export function useHeldTurno(): HeldTurno {
  return useSyncExternalStore(subscribe, snapshot, snapshot);
}

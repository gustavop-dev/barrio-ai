// A veto waits the «Deshacer» window before it reaches the backend: the API cannot take a reject back, so «Deshacer»
// cancels it before it is sent. The window is its toast's: the veto goes when the «Vetada» toast leaves the screen (the
// VetoButton passes `send` as the toast's onExpire), never on a clock of its own that could run out while «Deshacer»
// still shows. A late timer only covers a toast that never reports back. The queue lives outside the views, so leaving
// the screen does not lose a veto, and the app leaving the foreground sends the pending ones at once (a suspended or
// killed app would lose them otherwise). Shared by both apps; each one says how it notices the foreground ending
// (movil/src/calendario/pendingVeto.ts: AppState; oficina/src/pages/calendario/pendingVeto.ts: visibilitychange and
// pagehide) and wraps `isPending` in its own React hook.
import type { QueryClient } from '@tanstack/react-query';
import { rejectAction } from '../api/endpoints';
import { keys } from '../api/queryClient';

export interface ScheduleVeto {
  actionId: string;
  note: string;
  client: QueryClient;
  /** Called once the backend answered: null on success, the error otherwise. */
  onSettled?: (error: unknown) => void;
}

export interface PendingVetoHandle {
  /** «Deshacer»: true when it was still in time (nothing was sent). */
  undo: () => boolean;
  /** The «Deshacer» window is over (its toast left the screen): send it now. */
  send: () => void;
}

export interface VetoQueueOptions {
  /** Past this (ms), a veto whose toast never reported back goes anyway. */
  lateSendMs: number;
  /** Starts listening for the app leaving the foreground, which calls `flush`; returns how to stop. Used while a veto waits. */
  watchBackground: (flush: () => void) => () => void;
  /** Sends the reject with fetch `keepalive`, so it outlives a page that is going away (the PWA). */
  keepalive?: boolean;
}

export interface VetoQueue {
  schedule: (veto: ScheduleVeto) => PendingVetoHandle;
  /** Drops a waiting veto without sending it; true when there was one. */
  cancel: (actionId: string) => boolean;
  /** Sends every waiting veto now (the app leaves the foreground). */
  flush: () => Promise<void>;
  isPending: (actionId: string | null | undefined) => boolean;
  /** How many vetoes wait. */
  size: () => number;
  subscribe: (listener: () => void) => () => void;
}

interface Waiting extends ScheduleVeto {
  timer: ReturnType<typeof setTimeout>;
}

/** The same refresh as useVeto (compartido/api/hooks): the piece, the days, the activity, the network and the Bandeja. */
function refresh(client: QueryClient) {
  for (const queryKey of [keys.editorialAll, keys.calendarioAll, keys.actividadAll, keys.actionsAll, keys.redAll, keys.tuTurno]) {
    void client.invalidateQueries({ queryKey });
  }
}

export function createVetoQueue({ lateSendMs, watchBackground, keepalive = false }: VetoQueueOptions): VetoQueue {
  const pending = new Map<string, Waiting>();
  const listeners = new Set<() => void>();
  let unwatch: (() => void) | null = null;

  function changed() {
    listeners.forEach((listener) => listener());
    if (!pending.size && unwatch) {
      unwatch();
      unwatch = null;
    }
  }

  async function send(actionId: string): Promise<void> {
    const veto = pending.get(actionId);
    if (!veto) return;
    clearTimeout(veto.timer);
    pending.delete(actionId);
    changed();
    let failure: unknown = null;
    try {
      await rejectAction(veto.actionId, veto.note, keepalive ? { keepalive } : {});
    } catch (error) {
      failure = error;
    }
    refresh(veto.client);
    veto.onSettled?.(failure);
  }

  function cancel(actionId: string): boolean {
    const veto = pending.get(actionId);
    if (!veto) return false;
    clearTimeout(veto.timer);
    pending.delete(actionId);
    changed();
    return true;
  }

  function flush(): Promise<void> {
    return Promise.all([...pending.keys()].map((actionId) => send(actionId))).then(() => undefined);
  }

  function schedule({ actionId, note, client, onSettled }: ScheduleVeto): PendingVetoHandle {
    const previous = pending.get(actionId);
    if (previous) clearTimeout(previous.timer);
    const timer = setTimeout(() => void send(actionId), lateSendMs);
    pending.set(actionId, { actionId, note, client, timer, onSettled });
    if (!unwatch) unwatch = watchBackground(() => void flush());
    changed();
    return { undo: () => cancel(actionId), send: () => void send(actionId) };
  }

  return {
    schedule,
    cancel,
    flush,
    isPending: (actionId) => Boolean(actionId && pending.has(actionId)),
    size: () => pending.size,
    subscribe(listener) {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
  };
}

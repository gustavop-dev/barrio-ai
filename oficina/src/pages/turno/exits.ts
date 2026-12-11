// How a resolved card leaves the Bandeja on the web: a simple version of the app's MovTuTurno (movil/src/turno/exits.ts).
//
//   resolved with its button   the button turns into a check and the card goes 0ff1ce-claro · hold DONE_HOLD_MS
//   «Más tarde» button         the card slides right and fades · SLIDE_MS
//   swiped                     it already flew off under the finger (right: hold DONE_HOLD_MS)
//   then, for all of them      the card collapses and the list closes the gap · COLLAPSE_MS
//   then                       it stops counting: its group's counter, the page summary and the Bandeja counter drop.
//
// A card only leaves once the backend has confirmed. From the POST to the end, the list holds what it showed (the
// refetch after the POST has usually dropped the card already) and plays these steps on it; then it follows
// GET /tu-turno again. With reduced motion every step is instant.
import { useQueryClient } from '@tanstack/react-query';
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { keys } from '../../api/queryClient';
import type { TuTurno, TurnoCard } from '../../api/types';
import { matchesMedia, REDUCED_MOTION } from '../../lib/media';
import { NO_HELD, setHeldTurno, type HeldTurno } from './heldCount';
import { activeCards, splitLater, type PriorityGroup } from './model';

/** The check holds this long before the card collapses (ms; the app's turnoMotion.doneHoldMs). */
export const DONE_HOLD_MS = 220;
/** «Más tarde» slides the card away (ms; turnoTimings.laterSlide). */
export const SLIDE_MS = 260;
/** The card collapses and the list closes the gap (ms; turnoTimings.collapse). */
export const COLLAPSE_MS = 260;

export type ExitKind = 'done' | 'later';
/** `check`: its button; `slide`: «Más tarde» button; `flown`: swiped off; `plain`: straight to the collapse. */
export type ExitLead = 'check' | 'slide' | 'flown' | 'plain';
export type ExitPhase = 'acting' | 'leading' | 'collapsing' | 'gone';

export interface CardExit {
  phase: ExitPhase;
  kind: ExitKind;
  lead: ExitLead;
  /** The control that resolved it (`buttonKey`): it turns into the check. */
  by?: string;
}

export interface ExitHow {
  kind: ExitKind;
  lead: ExitLead;
  by?: string;
}

/** The key of the button that resolves a card, for the check: a card action, or a question's «Responder». */
export const buttonKey = {
  action: (label: string) => `action:${label}`,
  answer: 'answer',
} as const;

/** How long a card shows how it was resolved before it collapses. */
export function leadMs({ kind, lead }: ExitHow): number {
  if (lead === 'check') return DONE_HOLD_MS;
  if (lead === 'slide') return SLIDE_MS;
  if (lead === 'flown' && kind === 'done') return DONE_HOLD_MS;
  return 0;
}

/** What Pendiente draws: the priority groups and the expired cards. */
export interface PendingCards {
  groups: PriorityGroup[];
  expired: TurnoCard[];
}

/** The cards GET /tu-turno lists on the page: active and expired. */
export function listedIds(data: TuTurno): Set<string> {
  return new Set([...activeCards(data), ...splitLater(data.later).expired].map((card) => card.id));
}

const shows = (exit: CardExit | undefined) => exit?.phase !== 'gone';

/** The held cards with the exits played on them: a card is out once gone, and so is a group left without cards. */
export function playExits(cards: PendingCards, exits: Record<string, CardExit>): PendingCards {
  return {
    groups: cards.groups.map((group) => ({ ...group, cards: group.cards.filter((card) => shows(exits[card.id])) })).filter((group) => group.cards.length > 0),
    expired: cards.expired.filter((card) => shows(exits[card.id])),
  };
}

/** Cards still counted on screen that GET /tu-turno no longer lists: the Bandeja counter keeps them until they are gone. */
export function heldCards(frozen: PendingCards | null, exits: Record<string, CardExit>, data: TuTurno | undefined): HeldTurno {
  if (!frozen || !data) return NO_HELD;
  const listed = listedIds(data);
  let count = 0;
  let urgent = 0;
  for (const group of frozen.groups) {
    for (const card of group.cards) {
      if (!shows(exits[card.id]) || listed.has(card.id)) continue;
      count += 1;
      if (group.priority === 'urgente') urgent += 1;
    }
  }
  return count ? { count, urgent } : NO_HELD;
}

// ---------------------------------------------------------------- the hook and its context

export interface TurnoExits {
  /** A card's request starts: the list holds still until the card has left (or the request failed). */
  begin: (id: string) => void;
  /** The backend confirmed: the card leaves this way, if GET /tu-turno no longer lists it (true when it leaves). */
  resolve: (id: string, how: ExitHow) => boolean;
  /** The request failed: the card stays. */
  cancel: (id: string) => void;
}

const NOOP: TurnoExits = { begin: () => undefined, resolve: () => false, cancel: () => undefined };

export const TurnoExitsContext = createContext<TurnoExits>(NOOP);

export function useTurnoExitsApi(): TurnoExits {
  return useContext(TurnoExitsContext);
}

interface ExitState {
  /** The cards held while one is leaving (null: the list follows GET /tu-turno). */
  frozen: PendingCards | null;
  exits: Record<string, CardExit>;
}

const IDLE: ExitState = { frozen: null, exits: {} };

/** Runs the exits over `live` (built from GET /tu-turno): the cards to draw, each card's exit and the API for the cards. */
export function useTurnoExits(live: PendingCards, data: TuTurno | undefined) {
  const client = useQueryClient();
  const [state, setState] = useState<ExitState>(IDLE);
  const current = useRef<ExitState>(IDLE);
  const latest = useRef(live);
  const timers = useRef(new Set<ReturnType<typeof setTimeout>>());

  useEffect(() => {
    latest.current = live;
  });

  const update = useCallback((change: (state: ExitState) => ExitState) => {
    current.current = change(current.current);
    setState(current.current);
  }, []);

  const after = useCallback((ms: number, run: () => void) => {
    if (ms <= 0) return run();
    const timer = setTimeout(() => {
      timers.current.delete(timer);
      run();
    }, ms);
    timers.current.add(timer);
  }, []);

  /** Everything has left: follow GET /tu-turno again. */
  const settle = useCallback(() => {
    if (Object.values(current.current.exits).some((exit) => exit.phase !== 'gone')) return;
    update(() => IDLE);
  }, [update]);

  const setPhase = useCallback(
    (id: string, phase: ExitPhase) => update((state) => (state.exits[id] ? { ...state, exits: { ...state.exits, [id]: { ...state.exits[id]!, phase } } } : state)),
    [update],
  );

  const gone = useCallback(
    (id: string) => {
      setPhase(id, 'gone');
      settle();
    },
    [setPhase, settle],
  );

  const begin = useCallback(
    (id: string) =>
      update((state) => ({
        frozen: state.frozen ?? latest.current,
        exits: { ...state.exits, [id]: { phase: 'acting', kind: 'done', lead: 'plain' } },
      })),
    [update],
  );

  const cancel = useCallback(
    (id: string) => {
      update((state) => {
        const exits = { ...state.exits };
        delete exits[id];
        return { ...state, exits };
      });
      settle();
    },
    [settle, update],
  );

  const resolve = useCallback(
    (id: string, how: ExitHow): boolean => {
      const listed = client.getQueryData<TuTurno>(keys.tuTurno);
      // Still listed (an adjustment, a refresh that has not come back): the card stays where it is.
      if (!current.current.exits[id] || (listed && listedIds(listed).has(id))) {
        cancel(id);
        return false;
      }
      update((state) => ({ ...state, exits: { ...state.exits, [id]: { ...how, phase: 'acting' } } }));
      if (matchesMedia(REDUCED_MOTION)) {
        gone(id);
        return true;
      }
      const lead = leadMs(how);
      if (lead > 0) setPhase(id, 'leading');
      after(lead, () => {
        setPhase(id, 'collapsing');
        after(COLLAPSE_MS, () => gone(id));
      });
      return true;
    },
    [after, cancel, client, gone, setPhase, update],
  );

  useEffect(() => {
    const pending = timers.current;
    return () => {
      for (const timer of pending) clearTimeout(timer);
      pending.clear();
      setHeldTurno(NO_HELD);
    };
  }, []);

  // The Bandeja counter drops with the group's, once the card is gone.
  const { count, urgent } = heldCards(state.frozen, state.exits, data);
  useEffect(() => {
    setHeldTurno({ count, urgent });
  }, [count, urgent]);

  const api = useMemo<TurnoExits>(() => ({ begin, resolve, cancel }), [begin, resolve, cancel]);
  const cards = useMemo(() => playExits(state.frozen ?? live, state.exits), [state, live]);
  return { cards, exits: state.exits, api };
}

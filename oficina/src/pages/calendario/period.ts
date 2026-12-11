// The period on screen (the week or the month) apart from the selected day, on the phone as in the app: swiping turns
// only the period, tapping a day moves only the selection. The rules are shared with the app
// (compartido/src/logic/period.ts); this is the page's memory of them.
//
// The memory is kept per history entry (its location key, like lib/scrollMemory.ts keeps the scroll): opening a piece
// from a week he swiped to and coming back shows that week again, not the selected day's. sessionStorage keeps it
// across a reload of the page (a new version), except for the first entry of a page load, whose key is always
// «default» and so says nothing about which entry it was; a key never seen starts on the selected day.
import { useCallback, useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { followSelection, inPeriod, rangeOf, shifted, type PeriodMemory } from '../../../../compartido/src/logic/period';
import { isIsoDay } from './dates';
import { isVista, type Vista } from './events';

export { inPeriod, rangeOf, shifted };

export interface VisiblePeriod {
  /** A day of the week or month on screen. */
  anchor: string;
  /** Turns the period (a swipe, «Semana siguiente»): the selected day stays. */
  setAnchor: (anchor: string) => void;
}

const STORAGE_PREFIX = 'calendario.periodo:';
/** The key of the page load's first entry (react-router gives it to every first entry). */
const FIRST_ENTRY = 'default';
const byEntry = new Map<string, PeriodMemory>();

/** Forgets every remembered period of this page load (tests start each render afresh). */
export function forgetVisiblePeriods() {
  byEntry.clear();
}

function valid(value: unknown): value is PeriodMemory {
  if (!value || typeof value !== 'object') return false;
  const memory = value as Record<string, unknown>;
  return isVista(memory.vista as string) && [memory.selected, memory.anchor, memory.before].every((day) => isIsoDay(day as string));
}

function recall(key: string): PeriodMemory | null {
  const kept = byEntry.get(key);
  if (kept || key === FIRST_ENTRY) return kept ?? null;
  try {
    const raw = window.sessionStorage.getItem(STORAGE_PREFIX + key);
    const parsed: unknown = raw ? JSON.parse(raw) : null;
    return valid(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

function keep(key: string, memory: PeriodMemory) {
  byEntry.set(key, memory);
  if (key === FIRST_ENTRY) return;
  try {
    window.sessionStorage.setItem(STORAGE_PREFIX + key, JSON.stringify(memory));
  } catch {
    // Private mode or full storage: the in-memory copy still covers going back within this page load.
  }
}

export function useVisiblePeriod(vista: Vista, selected: string): VisiblePeriod {
  const { key } = useLocation();
  const [memory, setMemory] = useState<PeriodMemory>(() => recall(key) ?? { vista, selected, anchor: selected, before: selected });
  const current = followSelection(memory, vista, selected);
  if (current !== memory) setMemory(current);
  useEffect(() => keep(key, current), [key, current]);
  const setAnchor = useCallback((anchor: string) => setMemory((value) => ({ ...value, anchor })), []);
  return { anchor: current.anchor, setAnchor };
}

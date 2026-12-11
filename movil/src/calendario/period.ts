// The period on screen (the week or the month) apart from the selected day. The selected day lives in the route
// (`fecha`, so a link selects a day); the period is the screen's own state, a day inside the week or month shown.
// Swiping moves only the period, and tapping a day moves only the selection, which is always on screen when tapped.
// The period follows the selection when it lands outside it (a link to another week) and when the view changes:
// Semana ↔ Mes opens on the selected day's week or month, so the selection travels to its cell.
// The rules are shared with the PWA (compartido/src/logic/period.ts); this is the screen's memory of them.
import { followSelection, inPeriod, rangeOf, shifted, type PeriodMemory } from '@compartido/logic/period';
import type { Vista } from '@compartido/logic/events';
import { useCallback, useState } from 'react';

export { inPeriod, rangeOf, shifted };

export interface VisiblePeriod {
  /** A day of the week or month on screen. */
  anchor: string;
  /** The period the previous view showed (the leaving grid of Semana ↔ Mes). */
  before: string;
  /** Turns the period (a swipe): the selected day stays. */
  setAnchor: (anchor: string) => void;
}

export function useVisiblePeriod(vista: Vista, selected: string): VisiblePeriod {
  const [memory, setMemory] = useState<PeriodMemory>({ vista, selected, anchor: selected, before: selected });
  const current = followSelection(memory, vista, selected);
  if (current !== memory) setMemory(current);
  const setAnchor = useCallback((anchor: string) => setMemory((value) => ({ ...value, anchor })), []);
  return { anchor: current.anchor, before: current.before, setAnchor };
}

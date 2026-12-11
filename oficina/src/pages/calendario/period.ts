// The period on screen (the week or the month) apart from the selected day, on the phone as in the app: swiping turns
// only the period, tapping a day moves only the selection. The rules are shared with the app
// (compartido/src/logic/period.ts); this is the page's memory of them.
import { useCallback, useState } from 'react';
import { followSelection, inPeriod, rangeOf, shifted, type PeriodMemory } from '../../../../compartido/src/logic/period';
import type { Vista } from './events';

export { inPeriod, rangeOf, shifted };

export interface VisiblePeriod {
  /** A day of the week or month on screen. */
  anchor: string;
  /** Turns the period (a swipe, «Semana siguiente»): the selected day stays. */
  setAnchor: (anchor: string) => void;
}

export function useVisiblePeriod(vista: Vista, selected: string): VisiblePeriod {
  const [memory, setMemory] = useState<PeriodMemory>({ vista, selected, anchor: selected, before: selected });
  const current = followSelection(memory, vista, selected);
  if (current !== memory) setMemory(current);
  const setAnchor = useCallback((anchor: string) => setMemory((value) => ({ ...value, anchor })), []);
  return { anchor: current.anchor, setAnchor };
}

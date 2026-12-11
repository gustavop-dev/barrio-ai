// The period on screen (the week or the month) apart from the selected day, for both apps' calendars. The selected day
// lives in the route (`fecha`, so a link selects a day); the period is the screen's own state, a day inside the week or
// month shown. Swiping moves only the period, and tapping a day moves only the selection, which is always on screen
// when tapped. The period follows the selection when it lands outside it (a link to another week) and when the view
// changes: Semana ↔ Mes opens on the selected day's week or month. Each app keeps the memory in its own hook
// (movil/src/calendario/period.ts, oficina/src/pages/calendario/period.ts).
import { addDays, addMonths, monthGrid, weekDays } from './dates';
import type { Vista } from './events';

/** The days a view asks for: the week, or the Monday-to-Sunday grid of the month. */
export function rangeOf(vista: Vista, fecha: string): [string, string] {
  const days = vista === 'mes' ? monthGrid(fecha) : weekDays(fecha);
  return [days[0]!, days[days.length - 1]!];
}

/** The same view one week or one month away. */
export function shifted(vista: Vista, fecha: string, direction: number): string {
  return vista === 'mes' ? addMonths(fecha, direction) : addDays(fecha, 7 * direction);
}

/** Whether `day` has a cell in the page of `anchor`: its week, or its month's grid (with the neighbours' days). */
export function inPeriod(vista: Vista, anchor: string, day: string): boolean {
  const [from, to] = rangeOf(vista, anchor);
  return day >= from && day <= to;
}

export interface PeriodMemory {
  vista: Vista;
  selected: string;
  anchor: string;
  /** The period of the view that just left, for its fading grid. */
  before: string;
}

/**
 * The period after the view or the selected day changed: it stays where it was while the selection is on its page, and
 * moves to the selection's otherwise (or when the view changes). The same memory when nothing changed.
 */
export function followSelection(memory: PeriodMemory, vista: Vista, selected: string): PeriodMemory {
  if (memory.vista === vista && memory.selected === selected) return memory;
  const keep = memory.vista === vista && inPeriod(vista, memory.anchor, selected);
  return { vista, selected, anchor: keep ? memory.anchor : selected, before: memory.vista !== vista ? memory.anchor : memory.before };
}

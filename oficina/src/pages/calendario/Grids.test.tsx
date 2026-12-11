// The phone week strip: its loading state does not collide with the shared `.loading` (a flex row that collapsed the
// cells), and the selection pill is measured again when loading ends, also when the request failed and the grid's box
// kept its size.
import { render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import type { CalendarioDay } from '../../api/types';
import { WeekStrip } from './Grids';

const original = {
  width: Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'offsetWidth')!,
  left: Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'offsetLeft')!,
};
/** Every day cell this wide, side by side (the layout jsdom does not compute). */
function cells(width: number) {
  Object.defineProperty(HTMLElement.prototype, 'offsetWidth', { configurable: true, get: () => width });
  Object.defineProperty(HTMLElement.prototype, 'offsetLeft', {
    configurable: true,
    get(this: HTMLElement) {
      const day = this.dataset.day;
      return day ? (Number(day.slice(-2)) - 2) * width : 0;
    },
  });
}
afterEach(() => {
  Object.defineProperty(HTMLElement.prototype, 'offsetWidth', original.width);
  Object.defineProperty(HTMLElement.prototype, 'offsetLeft', original.left);
});

function strip(loading: boolean) {
  return (
    <WeekStrip
      fecha="2026-11-07"
      selected="2026-11-04"
      today="2026-11-07"
      byDate={new Map<string, CalendarioDay>()}
      visible={new Set()}
      onSelect={() => {}}
      loading={loading}
      timeZone="America/Bogota"
    />
  );
}

describe('WeekStrip', () => {
  it('marks its loading state with its own class, never the shared `.loading`', () => {
    const { rerender } = render(strip(true));
    const group = screen.getByRole('group', { name: /Semana del/ });
    expect(group).toHaveClass('cal-strip', 'is-loading');
    expect(group).not.toHaveClass('loading');
    rerender(strip(false));
    expect(group).not.toHaveClass('is-loading');
  });

  it('measures the selection again when loading ends', () => {
    cells(20); // collapsed while loading
    const { rerender, container } = render(strip(true));
    const pill = container.querySelector<HTMLElement>('.cal-pill')!;
    expect(pill.style.width).toBe('20px');
    cells(48); // the cells take their size; the grid's own box does not change
    rerender(strip(false));
    expect(pill.style.width).toBe('48px');
    expect(pill.style.transform).toMatch(/^translate\(96px(, 0px)?\)$/);
  });
});

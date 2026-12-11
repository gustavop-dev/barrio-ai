// The phone's week and month pager: past a quarter of the width or a flick it turns, otherwise it slides back; a touch
// from the left edge (the installed app's back) or a mostly vertical one (the page scroll) is never taken.
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { useState } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { PAGER, pageDirection, Pager } from './Pager';

describe('pageDirection', () => {
  it('turns past a quarter of the width, either way', () => {
    expect(pageDirection(-90, 0, 360)).toBe(1);
    expect(pageDirection(-89, 0, 360)).toBe(0);
    expect(pageDirection(90, 0, 360)).toBe(-1);
    expect(pageDirection(89, 0, 360)).toBe(0);
  });

  it('turns with a flick, only towards where the finger went', () => {
    expect(pageDirection(-20, -PAGER.commitVelocity, 360)).toBe(1);
    expect(pageDirection(20, PAGER.commitVelocity, 360)).toBe(-1);
    expect(pageDirection(20, -PAGER.commitVelocity, 360)).toBe(0);
    expect(pageDirection(-20, -PAGER.commitVelocity / 2, 360)).toBe(0);
  });

  it('never turns without a width', () => {
    expect(pageDirection(-300, -5, 0)).toBe(0);
  });
});

function Weeks() {
  const [week, setWeek] = useState(0);
  return (
    <>
      <output data-testid="semana">{week}</output>
      <Pager pageKey={(offset) => String(week + offset)} onShift={(step) => setWeek((value) => value + step)} renderPage={(offset) => <p>{`Semana ${week + offset}`}</p>} />
    </>
  );
}

/** A finger through `points`, `stepMs` apart (the events' timeStamp follows the clock), then up `holdMs` later. */
function drag(target: Element, points: [number, number][], { stepMs = 50, holdMs = 0 } = {}) {
  const [first, ...rest] = points;
  fireEvent.touchStart(target, { touches: [{ clientX: first![0], clientY: first![1] }] });
  const moves = rest.map(([x, y]) => {
    vi.setSystemTime(Date.now() + stepMs);
    return fireEvent.touchMove(target, { touches: [{ clientX: x, clientY: y }] });
  });
  vi.setSystemTime(Date.now() + holdMs);
  fireEvent.touchEnd(target, { touches: [] });
  return moves;
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-11-07T15:00:00Z'));
});
afterEach(() => {
  vi.useRealTimers();
});

function setup() {
  render(<Weeks />);
  const page = screen.getByText('Semana 0');
  Object.defineProperty(document.querySelector('.cal-pager-track')!, 'clientWidth', { configurable: true, value: 360 });
  return page;
}

describe('Pager', () => {
  it('follows the finger with the neighbours beside it and turns past a quarter', async () => {
    const page = setup();
    fireEvent.touchStart(page, { touches: [{ clientX: 300, clientY: 100 }] });
    const taken = fireEvent.touchMove(page, { touches: [{ clientX: 200, clientY: 104 }] });
    expect(taken).toBe(false); // ours: the page does not scroll meanwhile
    expect(document.querySelector('.cal-pager-track')).toHaveStyle({ transform: 'translate3d(-100px, 0, 0)' });
    expect(screen.getByText('Semana -1').closest('[aria-hidden="true"]')).not.toBeNull();
    expect(screen.getByText('Semana 1').closest('[aria-hidden="true"]')).not.toBeNull();
    fireEvent.touchEnd(page, { touches: [] });
    await waitFor(() => expect(screen.getByTestId('semana')).toHaveTextContent('1'));
    expect(screen.queryByText('Semana 2')).toBeNull(); // at rest, only the page on screen
    expect(document.querySelector('.cal-pager-track')).not.toHaveStyle({ transform: 'translate3d(-376px, 0, 0)' });
  });

  it('slides back after a short, slow drag', async () => {
    const page = setup();
    drag(page, [
      [200, 100],
      [220, 100],
      [240, 100],
    ]);
    await waitFor(() => expect(document.querySelector('.cal-pager-page.side')).toBeNull());
    expect(screen.getByTestId('semana')).toHaveTextContent('0');
  });

  it('turns with a short flick, unless the finger stopped before lifting', async () => {
    const page = setup();
    drag(page, [[200, 100], [220, 100], [250, 100]], { stepMs: 16 }); // 30 px in 16 ms
    await waitFor(() => expect(screen.getByTestId('semana')).toHaveTextContent('-1'));
    await waitFor(() => expect(document.querySelector('.cal-pager-page.side')).toBeNull());
    const turned = screen.getByText('Semana -1');
    drag(turned, [[200, 100], [220, 100], [250, 100]], { stepMs: 16, holdMs: 300 });
    expect(document.querySelector('.cal-pager-page.side')).not.toBeNull(); // it did follow the finger
    await waitFor(() => expect(document.querySelector('.cal-pager-page.side')).toBeNull());
    expect(screen.getByTestId('semana')).toHaveTextContent('-1');
  });

  it('leaves a touch from the left edge and a vertical one to the system and the page', () => {
    const page = setup();
    const fromEdge = drag(page, [
      [10, 100],
      [200, 100],
      [320, 100],
    ]);
    expect(fromEdge.every(Boolean)).toBe(true);
    const vertical = drag(page, [
      [200, 100],
      [205, 130],
      [100, 300],
    ]);
    expect(vertical.every(Boolean)).toBe(true);
    expect(document.querySelector('.cal-pager-page.side')).toBeNull();
    expect(screen.getByTestId('semana')).toHaveTextContent('0');
  });
});

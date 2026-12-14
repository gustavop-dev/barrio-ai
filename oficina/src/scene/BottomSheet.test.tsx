import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { SHEET_EXIT_MS } from '../components/ui/DialogSheet';
import { isScrollLocked } from '../components/ui/scrollLock';
import { BottomSheet, SHEET_FULL, SHEET_HALF, dragVelocity, rubberBand, settleSnap } from './BottomSheet';

afterEach(() => {
  vi.useRealTimers();
});

describe('the snap points of the Oficina panel', () => {
  it('settles on the nearest snap, as the native app (motion.test.tsx)', () => {
    expect(settleSnap(0.3, 0)).toBe(SHEET_HALF);
    expect(settleSnap(0.24, 0)).toBe(0);
    expect(settleSnap(0.75, 0)).toBe(SHEET_FULL);
    expect(settleSnap(0.65, 0)).toBe(SHEET_HALF);
  });

  it('projects the release along its speed: a flick up opens it, a flick down closes it', () => {
    // Fractions of the room per ms: 0.002/ms over the 150 ms projection is 0.3 of the room.
    expect(settleSnap(0.5, 0.002)).toBe(SHEET_FULL);
    expect(settleSnap(0.9, -0.002)).toBe(SHEET_HALF);
    expect(settleSnap(0.5, -0.002)).toBe(0);
    expect(settleSnap(0.9, -0.01)).toBe(0);
  });

  it('resists past the full height', () => {
    expect(rubberBand(0.8, SHEET_FULL)).toBe(0.8);
    expect(rubberBand(1.1, SHEET_FULL)).toBeCloseTo(SHEET_FULL + 0.2 * 0.35);
  });

  it('measures the drag speed over the last moves and needs more than one move', () => {
    expect(dragVelocity([{ y: 0, t: 0 }, { y: 40, t: 20 }])).toBe(0);
    expect(dragVelocity([{ y: 0, t: 0 }, { y: 20, t: 20 }, { y: 40, t: 40 }])).toBe(1);
    // Only the last 100 ms count.
    expect(dragVelocity([{ y: 0, t: 0 }, { y: 500, t: 200 }, { y: 510, t: 250 }, { y: 520, t: 300 }])).toBeCloseTo(0.2);
  });
});

/** jsdom's window is 768 px high and has no bars: the room is the whole window. */
const ROOM = 768;

function open(props: Partial<Parameters<typeof BottomSheet>[0]> = {}) {
  const onClose = vi.fn();
  const onSnap = vi.fn();
  render(
    <BottomSheet labelledBy="titulo" onClose={onClose} onSnap={onSnap} reduced {...props}>
      <h2 id="titulo">Operación</h2>
    </BottomSheet>,
  );
  const sheet = screen.getByRole('dialog', { name: 'Operación' });
  const grip = screen.getByTestId('sheet-grip');
  /** A drag of the handle from `from` to `to` (clientY) in `steps` moves `every` ms apart. */
  const drag = (from: number, to: number, steps = 1, every = 16) => {
    let t = 1000;
    const event = (type: string, clientY: number) => {
      const init = new MouseEvent(type, { bubbles: true, clientY });
      Object.defineProperty(init, 'pointerId', { value: 1 });
      Object.defineProperty(init, 'timeStamp', { value: t });
      fireEvent(grip, init);
    };
    event('pointerdown', from);
    for (let step = 1; step <= steps; step++) {
      t += every;
      event('pointermove', from + ((to - from) * step) / steps);
    }
    event('pointerup', to);
  };
  return { sheet, grip, onClose, onSnap, drag };
}

describe('BottomSheet', () => {
  it('opens at half the room, not modal, and tells the snap it rests on', () => {
    const { sheet, onSnap } = open();
    expect(sheet).toHaveAttribute('aria-modal', 'false');
    expect(sheet).toHaveAttribute('data-snap', 'half');
    expect(sheet.style.height).toBe(`${ROOM * SHEET_HALF}px`);
    expect(onSnap).toHaveBeenLastCalledWith(SHEET_HALF);
  });

  it('goes to nearly all the room with a drag up or its handle, and back', () => {
    const { sheet, onSnap, drag } = open();
    drag(400, 150);
    expect(sheet).toHaveAttribute('data-snap', 'full');
    expect(sheet.style.height).toBe(`${ROOM * SHEET_FULL}px`);
    expect(onSnap).toHaveBeenLastCalledWith(SHEET_FULL);
    fireEvent.click(screen.getByRole('button', { name: 'Media pantalla' }));
    expect(sheet).toHaveAttribute('data-snap', 'half');
    fireEvent.click(screen.getByRole('button', { name: 'Ampliar' }));
    expect(sheet.style.height).toBe(`${ROOM * SHEET_FULL}px`);
  });

  it('stays after a short drag down and closes below a quarter of the room, or with a flick', () => {
    const { onClose, drag } = open();
    drag(400, 420);
    drag(400, 520);
    expect(onClose).not.toHaveBeenCalled();
    // A slow drag in several moves is no flick: it still snaps back.
    drag(400, 500, 5, 200);
    expect(onClose).not.toHaveBeenCalled();
    // The same distance quickly closes it.
    drag(400, 500, 5, 10);
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('closes when dragged below a quarter of the room', () => {
    const { onClose, drag } = open();
    drag(400, 400 + ROOM * 0.26);
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('a movement under 8 px on the handle is a tap, not a drag', () => {
    const { sheet, drag, onClose } = open();
    drag(400, 405);
    expect(sheet).toHaveAttribute('data-snap', 'half');
    expect(sheet).not.toHaveClass('dragging');
    expect(onClose).not.toHaveBeenCalled();
  });

  it('on the phone it holds the page while open and slides away before closing, by a timer', () => {
    vi.useFakeTimers();
    const { sheet, onClose } = open({ phone: true, reduced: false });
    expect(isScrollLocked()).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: 'Cerrar' }));
    expect(onClose).not.toHaveBeenCalled();
    expect(sheet).toHaveClass('closing');
    // No transition event ever comes in jsdom: the timer closes it.
    act(() => void vi.advanceTimersByTime(SHEET_EXIT_MS));
    expect(onClose).toHaveBeenCalledTimes(1);
    // Asked twice, it closes once.
    fireEvent.keyDown(document, { key: 'Escape' });
    act(() => void vi.advanceTimersByTime(SHEET_EXIT_MS));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('lets the page go when it is gone', () => {
    const { unmount } = render(
      <BottomSheet labelledBy="t" onClose={() => {}} phone reduced>
        <h2 id="t">Equipo</h2>
      </BottomSheet>,
    );
    expect(isScrollLocked()).toBe(true);
    unmount();
    expect(isScrollLocked()).toBe(false);
  });
});

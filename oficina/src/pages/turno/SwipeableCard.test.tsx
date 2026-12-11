import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { SwipeableCard } from './SwipeableCard';

/** A slow sideways drag of one finger from `x0` to `x1`, starting on `start` and moving over the swipe root. */
function drag(start: HTMLElement, x0: number, x1: number) {
  const root = start.closest('[data-swipe]') as HTMLElement;
  const at = (x: number) => ({ pointerId: 3, pointerType: 'touch', isPrimary: true, button: 0, clientX: x, clientY: 300 });
  let t = performance.now();
  const clock = vi.spyOn(performance, 'now').mockImplementation(() => t);
  fireEvent.pointerDown(start, at(x0));
  for (let i = 1; i <= 4; i += 1) {
    t += 100;
    fireEvent.pointerMove(root, at(x0 + ((x1 - x0) * i) / 4));
  }
  fireEvent.pointerUp(root, at(x1));
  clock.mockRestore();
}

describe('SwipeableCard', () => {
  it('a sideways drag on a sheet the card opened is not a swipe of the card', async () => {
    const onSwipe = vi.fn(async () => true);
    render(
      <SwipeableCard enabled rightLabel="Aprobar" leftLabel={null} onSwipe={onSwipe}>
        <p>Tarjeta</p>
        <div role="dialog" aria-modal="true" aria-label="Editar propuesta">
          <p>Texto de la hoja</p>
        </div>
      </SwipeableCard>,
    );
    drag(screen.getByText('Texto de la hoja'), 100, 600);
    await new Promise((resolve) => setTimeout(resolve, 400));
    expect(onSwipe).not.toHaveBeenCalled();
    // The card itself still swipes.
    drag(screen.getByText('Tarjeta'), 100, 600);
    await waitFor(() => expect(onSwipe).toHaveBeenCalledTimes(1));
  });

  it('takes no second swipe while the first one is still being sent', async () => {
    let finish: (stays: boolean) => void = () => {};
    const onSwipe = vi.fn(() => new Promise<boolean>((resolve) => (finish = resolve)));
    render(
      <SwipeableCard enabled rightLabel="Aprobar" leftLabel={null} onSwipe={onSwipe}>
        <p>Tarjeta</p>
      </SwipeableCard>,
    );
    drag(screen.getByText('Tarjeta'), 100, 600);
    await waitFor(() => expect(onSwipe).toHaveBeenCalledTimes(1));
    drag(screen.getByText('Tarjeta'), 100, 600);
    await new Promise((resolve) => setTimeout(resolve, 400));
    expect(onSwipe).toHaveBeenCalledTimes(1);
    // It failed and came back: now it can be swiped again.
    finish(false);
    await new Promise((resolve) => setTimeout(resolve, 0));
    drag(screen.getByText('Tarjeta'), 100, 600);
    await waitFor(() => expect(onSwipe).toHaveBeenCalledTimes(2));
  });
});

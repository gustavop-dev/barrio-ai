import { QueryClientProvider } from '@tanstack/react-query';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { PHONE_MEDIA, stubMedia } from '../../test/media';
import { testQueryClient } from '../../test/render';
import { PullToRefresh, useNoPullToRefresh } from './PullToRefresh';

/** A finger pulling down `dy` px from y=100 on `target`; returns whether the last move was let through. */
function pull(target: Element, dy: number) {
  fireEvent.touchStart(target, { touches: [{ clientX: 50, clientY: 100 }] });
  let allowed = true;
  for (let y = 10; y <= dy; y += 10) allowed = fireEvent.touchMove(target, { touches: [{ clientX: 50, clientY: 100 + y }] });
  fireEvent.touchEnd(target, { touches: [] });
  return allowed;
}

function NoPull() {
  useNoPullToRefresh();
  return null;
}

function setup({ optOut = false } = {}) {
  const client = testQueryClient();
  const onRefresh = vi.fn(async () => undefined);
  render(
    <QueryClientProvider client={client}>
      <PullToRefresh onRefresh={onRefresh} />
      {optOut ? <NoPull /> : null}
      <main>
        <p>Lista</p>
        <div data-no-pull>
          <p>Escena</p>
        </div>
      </main>
    </QueryClientProvider>,
  );
  return { onRefresh };
}

afterEach(() => {
  Reflect.deleteProperty(window, 'scrollY');
});

describe('PullToRefresh', () => {
  it('on the phone, a pull from the top past the threshold refreshes and says so', async () => {
    stubMedia(PHONE_MEDIA);
    const { onRefresh } = setup();
    // The page does not move while pulling: the pull is ours.
    expect(pull(screen.getByText('Lista'), 200)).toBe(false);
    expect(screen.getByRole('status')).toHaveTextContent('Actualizando…');
    await waitFor(() => expect(onRefresh).toHaveBeenCalledOnce());
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent(''), { timeout: 2000 });
  });

  it('does nothing on a short pull, below the top of the page, or where it must not', async () => {
    stubMedia(PHONE_MEDIA);
    const { onRefresh } = setup();
    pull(screen.getByText('Lista'), 60);
    pull(screen.getByText('Escena'), 200);
    Object.defineProperty(window, 'scrollY', { configurable: true, value: 300 });
    expect(pull(screen.getByText('Lista'), 200)).toBe(true);
    await act(() => new Promise((resolve) => setTimeout(resolve, 0)));
    expect(onRefresh).not.toHaveBeenCalled();
  });

  it('is off on the desktop', () => {
    stubMedia([]);
    const desktop = setup();
    pull(screen.getByText('Lista'), 200);
    expect(desktop.onRefresh).not.toHaveBeenCalled();
  });

  it('is off in a view that opts out', () => {
    stubMedia(PHONE_MEDIA);
    const { onRefresh } = setup({ optOut: true });
    pull(screen.getByText('Lista'), 200);
    expect(onRefresh).not.toHaveBeenCalled();
  });
});

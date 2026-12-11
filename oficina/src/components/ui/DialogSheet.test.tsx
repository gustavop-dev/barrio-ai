import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { DialogSheet, releaseCloses } from './DialogSheet';
import { Modal } from './Modal';

/** matchMedia answering true only for `matching` (a phone is '(max-width: 639.98px)'). */
function stubMedia(matching: string[]) {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: matching.includes(query),
    media: query,
    onchange: null,
    addEventListener: () => {},
    removeEventListener: () => {},
    addListener: () => {},
    removeListener: () => {},
    dispatchEvent: () => false,
  }));
}

const PHONE = ['(max-width: 639.98px)', '(max-width: 899.98px)'];

/** performance.now() that only moves when the test says so. */
function clock(start = 1000) {
  let now = start;
  vi.spyOn(performance, 'now').mockImplementation(() => now);
  return (ms: number) => {
    now += ms;
  };
}

function sheet(props: Partial<Parameters<typeof DialogSheet>[0]> = {}) {
  const onClose = vi.fn();
  const { unmount } = render(
    <DialogSheet label="Foto" onClose={onClose} backdropClassName="sheet-backdrop" panelClassName="sheet" {...props}>
      <div className="head" data-sheet-grab>
        <p>Foto</p>
        <button type="button">Cerrar</button>
      </div>
      <label>
        Nota
        <textarea />
      </label>
    </DialogSheet>,
  );
  const dialog = screen.getByRole('dialog', { name: 'Foto' });
  return { onClose, unmount, dialog, backdrop: dialog.parentElement!, grab: dialog.querySelector<HTMLElement>('.sheet-grab')! };
}

/** A drag on `from` of `dy` px, the finger moving `ms` per step of 20 px. */
function drag(from: HTMLElement, dy: number, tick: (ms: number) => void, ms = 16) {
  fireEvent.pointerDown(from, { pointerId: 1, clientY: 100, button: 0 });
  for (let y = 20; y <= dy; y += 20) {
    tick(ms);
    fireEvent.pointerMove(from, { pointerId: 1, clientY: 100 + y });
  }
  fireEvent.pointerUp(from, { pointerId: 1, clientY: 100 + dy });
}

afterEach(() => {
  Reflect.deleteProperty(window, 'visualViewport');
});

describe('DialogSheet', () => {
  it('projects a release with its speed: past half the height it closes', () => {
    expect(releaseCloses(500, 0, 800)).toBe(true);
    expect(releaseCloses(100, 0, 800)).toBe(false);
    // A flick: short, but fast enough.
    expect(releaseCloses(100, 2.5, 800)).toBe(true);
  });

  it('on a phone, slides away after a drag down from the handle and then closes', async () => {
    stubMedia(PHONE);
    const tick = clock();
    const { onClose, dialog, grab } = sheet();
    drag(grab, 500, tick);
    expect(dialog.style.transform).toMatch(/translateY\(\d+px\)/);
    await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1));
  });

  it('goes back up after a short, slow drag, and drags from the header but not from its buttons', async () => {
    stubMedia(PHONE);
    const tick = clock();
    const { onClose, dialog } = sheet();
    drag(screen.getByText('Foto', { selector: 'p' }), 60, tick, 120);
    expect(dialog.style.transform).toBe('');
    drag(screen.getByRole('button', { name: 'Cerrar' }), 500, tick);
    expect(dialog.style.transform).toBe('');
    await new Promise((resolve) => setTimeout(resolve, 260));
    expect(onClose).not.toHaveBeenCalled();
  });

  it('does not close while suspended, and asks the owner first without sliding away', async () => {
    stubMedia(PHONE);
    const tick = clock();
    const busy = sheet({ suspended: true });
    drag(busy.grab, 500, tick);
    fireEvent.click(busy.backdrop);
    fireEvent.keyDown(document, { key: 'Escape' });
    await new Promise((resolve) => setTimeout(resolve, 260));
    expect(busy.onClose).not.toHaveBeenCalled();
    busy.unmount();

    const asks = sheet({ canClose: () => false });
    fireEvent.pointerDown(asks.backdrop);
    fireEvent.click(asks.backdrop);
    // At once: the owner shows its own question, the sheet stays where it is.
    expect(asks.onClose).toHaveBeenCalledTimes(1);
    expect(asks.dialog.style.transform).toBe('');
  });

  it('never drags on a desktop: the backdrop and Esc close at once', () => {
    stubMedia([]);
    const tick = clock();
    const { onClose, dialog, grab, backdrop } = sheet();
    drag(grab, 500, tick);
    expect(dialog.style.transform).toBe('');
    expect(onClose).not.toHaveBeenCalled();
    fireEvent.pointerDown(backdrop);
    fireEvent.click(backdrop);
    expect(onClose).toHaveBeenCalledTimes(1);
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  it('sits on the part of the screen the iOS keyboard leaves visible', () => {
    stubMedia(PHONE);
    const viewport = Object.assign(new EventTarget(), { height: window.innerHeight, offsetTop: 0 });
    Object.defineProperty(window, 'visualViewport', { configurable: true, value: viewport });
    const { backdrop } = sheet();
    expect(backdrop).not.toHaveAttribute('data-keyboard');
    act(() => {
      viewport.height = 400;
      viewport.offsetTop = 30;
      viewport.dispatchEvent(new Event('resize'));
    });
    expect(backdrop).toHaveAttribute('data-keyboard', 'open');
    expect(backdrop.style.top).toBe('30px');
    expect(backdrop.style.height).toBe('400px');
    expect(backdrop.style.getPropertyValue('--sheet-viewport')).toBe('400px');
    act(() => {
      viewport.height = window.innerHeight;
      viewport.offsetTop = 0;
      viewport.dispatchEvent(new Event('resize'));
    });
    expect(backdrop).not.toHaveAttribute('data-keyboard');
  });

  it('on a touch device focuses the sheet, not its first field (no keyboard jump)', () => {
    stubMedia([...PHONE, '(pointer: coarse)']);
    render(
      <Modal title="Vetar" onClose={() => {}}>
        <textarea aria-label="Por qué" />
      </Modal>,
    );
    expect(screen.getByRole('dialog', { name: 'Vetar' })).toHaveFocus();
  });

  it('locks the page while open: touch moves outside the sheet are cancelled, and the scroll comes back', () => {
    stubMedia(PHONE);
    Object.defineProperty(window, 'scrollY', { configurable: true, value: 300 });
    try {
      const { backdrop, dialog } = sheet();
      expect(document.documentElement.style.overflow).toBe('hidden');
      expect(document.body.style.overflow).toBe('hidden');
      fireEvent.touchStart(backdrop, { touches: [{ clientY: 100 }] });
      expect(fireEvent.touchMove(backdrop, { touches: [{ clientY: 160 }] })).toBe(false);
      // Inside a field the finger can still move the caret.
      expect(fireEvent.touchMove(dialog.querySelector('textarea')!, { touches: [{ clientY: 160 }] })).toBe(true);
    } finally {
      Reflect.deleteProperty(window, 'scrollY');
    }
  });
});

describe('DialogSheet · scroll lock release', () => {
  it('gives the page back when it closes', () => {
    stubMedia([]);
    const scrollTo = vi.spyOn(window, 'scrollTo').mockImplementation(() => {});
    Object.defineProperty(window, 'scrollY', { configurable: true, value: 300 });
    try {
      const { unmount } = render(
        <DialogSheet label="Foto" onClose={() => {}} backdropClassName="sheet-backdrop" panelClassName="sheet">
          <p>Foto</p>
        </DialogSheet>,
      );
      Object.defineProperty(window, 'scrollY', { configurable: true, value: 120 });
      unmount();
      expect(scrollTo).toHaveBeenCalledWith(0, 300);
      expect(document.documentElement.style.overflow).toBe('');
      expect(document.body.style.overflow).toBe('');
      expect(fireEvent.touchMove(document.body, { touches: [{ clientY: 160 }] })).toBe(true);
    } finally {
      Reflect.deleteProperty(window, 'scrollY');
    }
  });
});

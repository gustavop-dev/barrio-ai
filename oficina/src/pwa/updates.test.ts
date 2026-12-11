import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { installFakeMedia, removeFakeMedia } from '../capture/fakeMedia';
import { Recorder } from '../capture/recorder';
import { atSafeMoment, reloadWhenSafe, resetUpdatesForTests, updatePending, watchForUpdates } from './updates';

const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

function setVisibility(state: DocumentVisibilityState) {
  Object.defineProperty(document, 'visibilityState', { configurable: true, value: state });
  document.dispatchEvent(new Event('visibilitychange'));
}

beforeEach(() => resetUpdatesForTests());
afterEach(() => {
  document.body.innerHTML = '';
  Reflect.deleteProperty(document, 'visibilityState');
  removeFakeMedia();
});

describe('updates', () => {
  it('reloads at once when nothing would be lost', () => {
    const reload = vi.fn();
    reloadWhenSafe(reload);
    expect(reload).toHaveBeenCalledOnce();
    expect(updatePending()).toBe(false);
  });

  it('waits while a field is being typed in, and reloads at the next safe moment', () => {
    const reload = vi.fn();
    const field = document.createElement('textarea');
    document.body.append(field);
    field.focus();
    reloadWhenSafe(reload);
    expect(reload).not.toHaveBeenCalled();
    expect(updatePending()).toBe(true);
    atSafeMoment();
    expect(reload).not.toHaveBeenCalled();
    field.blur();
    atSafeMoment();
    expect(reload).toHaveBeenCalledOnce();
  });

  it('waits while a sheet or a modal is open', () => {
    const reload = vi.fn();
    const dialog = document.createElement('div');
    dialog.setAttribute('aria-modal', 'true');
    document.body.append(dialog);
    reloadWhenSafe(reload);
    atSafeMoment();
    expect(reload).not.toHaveBeenCalled();
    dialog.remove();
    atSafeMoment();
    expect(reload).toHaveBeenCalledOnce();
  });

  it('waits while recording', async () => {
    installFakeMedia();
    const reload = vi.fn();
    const recorder = Recorder.start();
    await settle();
    reloadWhenSafe(reload);
    expect(reload).not.toHaveBeenCalled();
    await recorder.stop();
    atSafeMoment();
    expect(reload).toHaveBeenCalledOnce();
  });

  it('asks for a new version back in the foreground (at most once a minute) and reloads when the app goes away', () => {
    let now = 0;
    const update = vi.fn(async () => undefined);
    const stop = watchForUpdates({ update } as unknown as ServiceWorkerRegistration, () => now);
    try {
      now = 30_000;
      setVisibility('visible');
      expect(update).not.toHaveBeenCalled();
      now = 61_000;
      setVisibility('visible');
      expect(update).toHaveBeenCalledOnce();

      const reload = vi.fn();
      const field = document.createElement('input');
      document.body.append(field);
      field.focus();
      reloadWhenSafe(reload);
      field.blur();
      setVisibility('hidden');
      expect(reload).toHaveBeenCalledOnce();
    } finally {
      stop();
    }
  });
});

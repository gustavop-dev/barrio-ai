import { afterEach, expect, it, vi } from 'vitest';
import {
  atSafeMoment,
  busyForReload,
  reloadWhenSafe,
  resetUpdatesForTests,
  updatePending,
  watchForUpdates,
} from './updates';
afterEach(() => {
  document.body.innerHTML = '';
  resetUpdatesForTests();
});
it('espera a que no haya respuestas, archivos o formularios sin guardar', () => {
  const draft = document.createElement('form');
  draft.dataset.unsaved = 'true';
  document.body.append(draft);
  const reload = vi.fn();
  reloadWhenSafe(reload);
  expect(reload).not.toHaveBeenCalled();
  expect(updatePending()).toBe(true);
  draft.dataset.unsaved = 'false';
  atSafeMoment();
  expect(reload).toHaveBeenCalledOnce();
});
it('espera a que termine un envío aunque el campo pierda foco', () => {
  const form = document.createElement('form');
  form.setAttribute('aria-busy', 'true');
  document.body.append(form);
  expect(busyForReload()).toBe(true);
});
it('busca versiones al regresar al primer plano y limita las consultas', () => {
  const update = vi.fn(async () => {});
  let now = 0;
  const stop = watchForUpdates({ update } as unknown as ServiceWorkerRegistration, () => now);
  Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'visible' });
  now = 60_001;
  document.dispatchEvent(new Event('visibilitychange'));
  document.dispatchEvent(new Event('visibilitychange'));
  expect(update).toHaveBeenCalledOnce();
  stop();
  Reflect.deleteProperty(document, 'visibilityState');
});

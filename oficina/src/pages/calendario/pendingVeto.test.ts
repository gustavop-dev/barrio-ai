// The veto's «Deshacer» window in the PWA: nothing reaches the backend while it can be undone, and a veto is never lost
// when the page goes to the background, is hidden, frozen or closed (it goes at once, with fetch keepalive).
import { afterEach, describe, expect, it, vi } from 'vitest';
import '../../api/endpoints';
import { fakeServer, SESSION_OK } from '../../test/fakeServer';
import { testQueryClient } from '../../test/render';
import { cancelVeto, flushVetoes, hasPendingVetoes, scheduleVeto, VETO_UNDO_MS } from './pendingVeto';

const REJECT = '/api/v1/operador/actions/a1/reject';

function server() {
  return fakeServer({
    'GET /api/v1/auth/session': { body: SESSION_OK },
    'POST /api/v1/operador/actions/a1/reject': { body: {} },
    'POST /api/v1/operador/actions/a2/reject': { status: 409, body: { detail: 'La acción ya salió.' } },
  });
}

/** The page stops being on screen (another app, the home screen, the phone locked). */
function hide() {
  const visibility = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden');
  document.dispatchEvent(new Event('visibilitychange'));
  visibility.mockRestore();
}

afterEach(() => {
  cancelVeto('a1');
  cancelVeto('a2');
  vi.useRealTimers();
});

describe('pendingVeto (PWA)', () => {
  it('sends nothing while the veto waits, and «Deshacer» cancels it for good', async () => {
    const api = server();
    const veto = scheduleVeto({ actionId: 'a1', note: 'No', client: testQueryClient() });
    expect(hasPendingVetoes()).toBe(true);
    expect(veto.undo()).toBe(true);
    expect(hasPendingVetoes()).toBe(false);
    hide();
    window.dispatchEvent(new Event('pagehide'));
    await flushVetoes();
    expect(api.find('POST', REJECT)).toHaveLength(0);
    expect(veto.undo()).toBe(false);
  });

  it('sends it when its toast leaves, once, with the note', async () => {
    const api = server();
    const onSettled = vi.fn();
    const veto = scheduleVeto({ actionId: 'a1', note: 'No es el momento', client: testQueryClient(), onSettled });
    veto.send();
    veto.send();
    await vi.waitFor(() => expect(onSettled).toHaveBeenCalledWith(null));
    expect(api.find('POST', REJECT)).toHaveLength(1);
    expect(api.find('POST', REJECT)[0]!.body).toEqual({ note: 'No es el momento' });
    expect(veto.undo()).toBe(false);
  });

  it.each([
    ['the page is hidden', hide],
    ['the page goes away', () => window.dispatchEvent(new Event('pagehide'))],
    ['the page is frozen', () => document.dispatchEvent(new Event('freeze'))],
  ])('sends it at once with keepalive when %s', async (_, leave) => {
    const api = server();
    scheduleVeto({ actionId: 'a1', note: 'No', client: testQueryClient() });
    leave();
    await vi.waitFor(() => expect(api.find('POST', REJECT)).toHaveLength(1));
    expect(api.find('POST', REJECT)[0]!.keepalive).toBe(true);
    expect(hasPendingVetoes()).toBe(false);
  });

  it('stops listening once nothing waits: a later visit to the background sends nothing again', async () => {
    const api = server();
    scheduleVeto({ actionId: 'a1', note: 'No', client: testQueryClient() });
    window.dispatchEvent(new Event('pagehide'));
    await vi.waitFor(() => expect(api.find('POST', REJECT)).toHaveLength(1));
    hide();
    window.dispatchEvent(new Event('pagehide'));
    await flushVetoes();
    expect(api.find('POST', REJECT)).toHaveLength(1);
  });

  it('goes anyway if its toast never reports back', async () => {
    const api = server();
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
    scheduleVeto({ actionId: 'a1', note: 'No', client: testQueryClient() });
    vi.advanceTimersByTime(VETO_UNDO_MS);
    expect(api.find('POST', REJECT)).toHaveLength(0);
    vi.advanceTimersByTime(5000);
    vi.useRealTimers();
    await vi.waitFor(() => expect(api.find('POST', REJECT)).toHaveLength(1));
  });

  it('reports a failed reject to whoever scheduled it', async () => {
    server();
    const onSettled = vi.fn();
    scheduleVeto({ actionId: 'a2', note: 'No', client: testQueryClient(), onSettled }).send();
    await vi.waitFor(() => expect(onSettled).toHaveBeenCalledOnce());
    expect(String(onSettled.mock.calls[0]![0])).toContain('La acción ya salió.');
  });
});

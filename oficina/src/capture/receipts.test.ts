import { describe, expect, it, vi } from 'vitest';
import { createCaptura } from '../api/capturas';
import { fakeServer } from '../test/fakeServer';
import { testQueryClient } from '../test/render';
import { subscribeCaptureReceipts } from './receipts';

describe('capture receipts', () => {
  it('listens only to successful sends, once per capture, including sends before the Oficina mounts', async () => {
    const server = fakeServer({ 'POST /api/v1/capturas': { status: 201, body: { id: 'c1' } } });
    const client = testQueryClient();
    const onReceipt = vi.fn();
    const cache = client.getMutationCache();
    const send = () => cache.build(client, { mutationFn: createCaptura }).execute({ nota: 'Una idea' });
    await send();
    const unsubscribe = subscribeCaptureReceipts(client, onReceipt);
    expect(onReceipt).toHaveBeenCalledTimes(1);
    await send(); // The same backend id never makes a second receipt.
    expect(onReceipt).toHaveBeenCalledTimes(1);
    server.on('POST /api/v1/capturas', { status: 500 });
    await expect(send()).rejects.toThrow();
    await cache.build(client, { mutationFn: async () => ({ id: 'other' }) }).execute(undefined);
    expect(onReceipt).toHaveBeenCalledTimes(1);
    server.on('POST /api/v1/capturas', { status: 201, body: { id: 'c2' } });
    await send();
    expect(onReceipt).toHaveBeenCalledTimes(2);
    unsubscribe();
    // Coming back to the Oficina replays nothing.
    const again = vi.fn();
    const stop = subscribeCaptureReceipts(client, again);
    expect(again).not.toHaveBeenCalled();
    stop();
  });
});

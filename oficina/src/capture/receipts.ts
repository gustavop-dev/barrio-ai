// When a capture reaches the team, the Oficina shows an envelope arriving (OfficeEngine.receiveCapture), as the native
// app does (movil/src/scene/captureReceipts.ts). The signal is the send that already happened: the capture mutation's
// success in TanStack's mutation cache. No second request, and the capture sheet does not change. Each capture counts
// once per page, so coming back to the Oficina never replays one.
import type { QueryClient } from '@tanstack/react-query';
import { createCaptura, type CaptureOutput } from '../api/capturas';

const received = new WeakMap<QueryClient, Set<string>>();

/** Calls `onReceipt` once for every capture sent successfully, including those sent before subscribing. */
export function subscribeCaptureReceipts(client: QueryClient, onReceipt: () => void): () => void {
  const seen = received.get(client) ?? new Set<string>();
  received.set(client, seen);
  const cache = client.getMutationCache();
  const read = (mutation: ReturnType<typeof cache.getAll>[number]) => {
    if (mutation.options.mutationFn !== createCaptura || mutation.state.status !== 'success') return;
    const capture = mutation.state.data as CaptureOutput | undefined;
    if (!capture?.id || seen.has(capture.id)) return;
    seen.add(capture.id);
    onReceipt();
  };
  const unsubscribe = cache.subscribe((event) => {
    if (event.type === 'updated' && event.action.type === 'success') read(event.mutation);
  });
  // A capture sent from another view before opening the Oficina also arrives.
  cache.getAll().forEach(read);
  return unsubscribe;
}

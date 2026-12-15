// Misma política de errores de compartido; una lectura sin red debe fallar y permitir reintentar.
import './client';
import { createQueryClient as sharedClient } from '../../../compartido/src/api/queryClient';
export { keys } from '../../../compartido/src/api/queryClient';
export function createQueryClient() {
  const client = sharedClient();
  const defaults = client.getDefaultOptions();
  client.setDefaultOptions({ ...defaults, queries: { ...defaults.queries, networkMode: 'always' } });
  return client;
}

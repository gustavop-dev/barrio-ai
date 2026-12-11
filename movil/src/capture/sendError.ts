// What the capture sheet says when «Guardar y enviar al equipo» fails: the rules and texts are shared with the PWA
// (compartido/src/logic/sendError.ts); this app adds how its uploader reports a file the phone could not read and a
// request that never left because the phone knew it had no network.
import { describeSendError as describe, type SendProblem } from '@compartido/logic/sendError';
import { isFilePartFailure, OFFLINE_REASON, UploadNetworkError } from '@/api/multipart';

export { DRAFT_KEPT, type SendProblem } from '@compartido/logic/sendError';

export function describeSendError(error: unknown): SendProblem {
  return describe(error, {
    isFileFailure: isFilePartFailure,
    isOffline: (cause) => cause instanceof UploadNetworkError && cause.reason === OFFLINE_REASON,
  });
}

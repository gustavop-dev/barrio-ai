// What the capture sheet says when «Guardar y enviar al equipo» fails: the real reason (no network, the device could
// not read a file, the server's 400 message, 409, 413, 429, a server error), and the technical detail in small print so
// a screenshot is enough to diagnose it. Shared by the native app (movil/src/capture/sendError.ts, which says how its
// uploader reports a file it could not read and a request that never left) and the PWA (oficina/src/capture).
import { ApiError } from '../api/client';

export interface SendProblem {
  title: string;
  message: string;
  /** The error as the code saw it («HTTP 400», «UploadNetworkError: …»), or null. */
  technical: string | null;
  tone: 'error' | 'warn';
}

/** Always said under the problem: the draft stays in the sheet. */
export const DRAFT_KEPT = 'Tu audio, tus fotos y tu nota siguen aquí. Puedes reintentar.';

/** How each app's uploader reports what only it can tell apart. */
export interface SendErrorKinds {
  /** The device could not open the audio or a photo to upload it. */
  isFileFailure?: (error: unknown) => boolean;
  /** A network error the device knew about (it had no network): nothing technical to add. */
  isOffline?: (error: unknown) => boolean;
}

export function describeSendError(error: unknown, kinds: SendErrorKinds = {}): SendProblem {
  if (error instanceof ApiError) {
    const technical = `HTTP ${error.status}`;
    if (error.status === 413) {
      return {
        title: 'El envío es demasiado grande',
        message: 'El audio puede pesar hasta 25 MB y cada foto hasta 10 MB. Quita alguna foto o graba un audio más corto.',
        technical,
        tone: 'error',
      };
    }
    if (error.status === 409) {
      return { title: 'No se puede enviar así ahora', message: `${error.detail} Quita el contexto de arriba para enviarlo suelto.`, technical, tone: 'warn' };
    }
    if (error.status === 400) return { title: 'El servidor no aceptó el envío', message: error.detail, technical, tone: 'error' };
    if (error.status === 429) return { title: 'Demasiados envíos seguidos', message: error.detail, technical, tone: 'warn' };
    if (error.status >= 500) return { title: 'El servidor falló al recibirlo', message: error.detail, technical, tone: 'error' };
    return { title: 'No se pudo enviar', message: error.detail, technical, tone: 'error' };
  }
  if (kinds.isFileFailure?.(error)) {
    return {
      title: 'El teléfono no pudo leer un archivo',
      message: 'No se pudo abrir el audio o una de las fotos para subirla. Si vuelve a pasar, quita esa foto o graba el audio otra vez.',
      technical: error instanceof Error ? error.message : null,
      tone: 'error',
    };
  }
  if (error instanceof TypeError) {
    // The device knew it had no network: nothing technical to add (and no English, CAP-06).
    const offline = Boolean(kinds.isOffline?.(error));
    return {
      title: 'No hay conexión con el servidor',
      message: 'El envío no salió del teléfono. Comprueba tu red y vuelve a intentarlo.',
      technical: offline ? null : `${error.name}: ${error.message}`,
      tone: 'error',
    };
  }
  if (error instanceof Error) return { title: 'No se pudo enviar', message: error.message, technical: error.name, tone: 'error' };
  return { title: 'No se pudo enviar', message: 'Algo salió mal.', technical: null, tone: 'error' };
}

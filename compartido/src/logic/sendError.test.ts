// What the capture sheet says when a send fails, on both apps: each case, and what each app's uploader tells apart.
import { ApiError } from '../api/client';
import { describeSendError } from './sendError';

describe('describeSendError', () => {
  it('names each HTTP case, with the status as its technical detail', () => {
    expect(describeSendError(new ApiError(413, 'Too large', null))).toMatchObject({ title: 'El envío es demasiado grande', technical: 'HTTP 413', tone: 'error' });
    expect(describeSendError(new ApiError(409, 'Esa pregunta ya está respondida.', null))).toEqual({
      title: 'No se puede enviar así ahora',
      message: 'Esa pregunta ya está respondida. Quita el contexto de arriba para enviarlo suelto.',
      technical: 'HTTP 409',
      tone: 'warn',
    });
    expect(describeSendError(new ApiError(400, 'La nota es demasiado larga.', null))).toMatchObject({ title: 'El servidor no aceptó el envío', message: 'La nota es demasiado larga.' });
    expect(describeSendError(new ApiError(429, 'Espera un minuto.', null))).toMatchObject({ title: 'Demasiados envíos seguidos', tone: 'warn' });
    expect(describeSendError(new ApiError(502, 'Bad gateway', null))).toMatchObject({ title: 'El servidor falló al recibirlo', technical: 'HTTP 502' });
    expect(describeSendError(new ApiError(404, 'No encontrado', null))).toMatchObject({ title: 'No se pudo enviar', message: 'No encontrado' });
  });

  it('tells a file the device could not read from a network failure, as each app says', () => {
    const unreadable = new TypeError('Could not retrieve file');
    expect(describeSendError(unreadable, { isFileFailure: (error) => error === unreadable })).toMatchObject({
      title: 'El teléfono no pudo leer un archivo',
      technical: 'Could not retrieve file',
    });
    // Without that knowledge it is a network failure, with what the code saw.
    expect(describeSendError(unreadable)).toMatchObject({ title: 'No hay conexión con el servidor', technical: 'TypeError: Could not retrieve file' });
  });

  it('adds nothing technical when the device knew it had no network', () => {
    const failed = new TypeError('Load failed');
    expect(describeSendError(failed, { isOffline: () => true })).toEqual({
      title: 'No hay conexión con el servidor',
      message: 'El envío no salió del teléfono. Comprueba tu red y vuelve a intentarlo.',
      technical: null,
      tone: 'error',
    });
  });

  it('falls back to the error itself, or to «Algo salió mal.»', () => {
    expect(describeSendError(new Error('Boom'))).toEqual({ title: 'No se pudo enviar', message: 'Boom', technical: 'Error', tone: 'error' });
    expect(describeSendError('nope')).toEqual({ title: 'No se pudo enviar', message: 'Algo salió mal.', technical: null, tone: 'error' });
  });
});

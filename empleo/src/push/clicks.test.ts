import { expect, it, vi } from 'vitest';
import { openPushTarget } from './worker';
import { safeTargetUrl } from './payload';
const origin = 'https://empleo.example';
it.each(['/ofertas', '/preguntas', '/postulaciones/p-lista', '/postulaciones/p-respuesta', '/entrevistas'])(
  'abre la notificación en %s',
  async (path) => {
    const open = vi.fn(async () => null);
    await openPushTarget(safeTargetUrl(path, origin), [], open);
    expect(open).toHaveBeenCalledWith(`${origin}${path}`);
  },
);
it('adapta Tu turno existente a Preguntas', () => {
  expect(safeTargetUrl('/tu-turno?card=pregunta-1', origin)).toBe(`${origin}/preguntas`);
});
it('reutiliza la ventana correcta y enfoca una ruta ya abierta', async () => {
  const focus = vi.fn(async () => null);
  const navigate = vi.fn(async () => ({ focus }));
  const open = vi.fn(async () => null);
  await openPushTarget(`${origin}/ofertas`, [{ url: `${origin}/ofertas`, focus, navigate }], open);
  expect(focus).toHaveBeenCalledOnce();
  expect(navigate).not.toHaveBeenCalled();
  await openPushTarget(`${origin}/preguntas`, [{ url: `${origin}/ofertas`, focus, navigate }], open);
  expect(navigate).toHaveBeenCalledWith(`${origin}/preguntas`);
  expect(open).not.toHaveBeenCalled();
});
it('abre una ventana si falla navegar y nunca usa otro origen', async () => {
  const focus = vi.fn(async () => null);
  const navigate = vi.fn(async () => null);
  const open = vi.fn(async () => null);
  await openPushTarget(`${origin}/entrevistas`, [{ url: `${origin}/`, focus, navigate }], open);
  expect(open).toHaveBeenCalledWith(`${origin}/entrevistas`);
  expect(safeTargetUrl('https://example.org/api', origin)).toBe(`${origin}/`);
  expect(safeTargetUrl('javascript:alert(1)', origin)).toBe(`${origin}/`);
});

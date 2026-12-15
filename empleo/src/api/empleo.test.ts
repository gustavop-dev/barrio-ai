import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { setTransport } from '../../../compartido/src/api/client';
import { webTransport, onUnauthorized } from './client';
import { empleoApi, answerPregunta, createCaptura, MAX_CV_BYTES, validarCurriculum } from './empleo';
import { createMockTransport } from './mock';
let mock: ReturnType<typeof createMockTransport>;
beforeEach(() => {
  mock = createMockTransport();
  setTransport(mock.transport);
});
afterEach(() => {
  setTransport(webTransport);
  onUnauthorized(() => {});
});
describe('contrato de empleo', () => {
  it('envía ambos filtros y devuelve ofertas con claves españolas', async () => {
    const offers = await empleoApi.ofertas({ elegibilidad: 'apta', estado: 'guardada' });
    expect(offers).toHaveLength(1);
    expect(offers[0]?.id).toBe('o-extra');
    expect(mock.calls[0]?.path).toBe('/api/v1/empleo/ofertas?elegibilidad=apta&estado=guardada');
  });
  it.each(['guardar', 'descartar', 'postulada'] as const)(
    'envía la decisión %s sin campos inventados',
    async (decision) => {
      await empleoApi.decidirOferta('o-ideal', decision);
      expect(JSON.parse(mock.calls[0]!.request.body as string)).toEqual({ decision });
      expect(mock.calls[0]?.request.method).toBe('POST');
    },
  );
  it('codifica el identificador como un solo segmento', async () => {
    await expect(empleoApi.decidirOferta('a/b ?', 'guardar')).rejects.toMatchObject({ status: 404 });
    expect(mock.calls[0]?.path).toBe('/api/v1/empleo/ofertas/a%2Fb%20%3F/decision');
  });
  it('lista, detalla, aprueba e invalida una segunda decisión obsoleta', async () => {
    expect(await empleoApi.postulaciones()).toHaveLength(3);
    expect((await empleoApi.postulacion('p-lista')).respuestas[0]?.fuente).toMatch(/ejemplo/);
    await empleoApi.decidirPostulacion('p-lista', 'aprobar');
    await expect(empleoApi.decidirPostulacion('p-lista', 'aprobar')).rejects.toMatchObject({ status: 409 });
    expect((await empleoApi.resumen()).por_aprobar).toBe(0);
  });
  it('permite descartar una postulación lista', async () => {
    await empleoApi.decidirPostulacion('p-lista', 'descartar');
    expect((await empleoApi.postulacion('p-lista')).estado).toBe('descartada');
  });
  it('sube el currículum por multipart sin Content-Type manual', async () => {
    const file = new File(['documento ficticio'], 'perfil.pdf', { type: 'application/pdf' });
    const created = await empleoApi.subirCurriculum(file);
    const request = mock.calls[0]!.request;
    expect(request.body).toBeInstanceOf(FormData);
    expect((request.body as FormData).get('archivo')).toMatchObject({
      name: file.name,
      size: file.size,
      type: file.type,
    });
    expect(request.headers['Content-Type']).toBeUndefined();
    expect(created.nombre).toBe('perfil.pdf');
    expect(await empleoApi.curriculums()).toHaveLength(2);
  });
  it.each(['pdf', 'doc', 'docx'])('acepta %s sin MIME si el navegador lo omite', (extension) => {
    expect(() => validarCurriculum(new File(['x'], `cv.${extension}`))).not.toThrow();
  });
  it('rechaza vacío, tipo incorrecto y exactamente 2 MiB antes de enviar', async () => {
    for (const file of [
      new File([], 'cv.pdf'),
      new File(['x'], 'cv.exe'),
      new File(['x'], 'cv.pdf', { type: 'text/html' }),
      new File([new Uint8Array(MAX_CV_BYTES)], 'cv.docx'),
    ])
      await expect(empleoApi.subirCurriculum(file)).rejects.toThrow();
    expect(mock.calls).toHaveLength(0);
    expect(() => validarCurriculum(new File([new Uint8Array(MAX_CV_BYTES - 1)], 'cv.docx'))).not.toThrow();
  });
  it('crea entrevistas conservando fecha, zona y resultado', async () => {
    const input = {
      postulacion: 'p-lista',
      cuando: '2027-01-12T14:30:00-05:00',
      etapa: 'Técnica',
      con_quien: 'Equipo ficticio',
      notas: 'Preparar portfolio',
      resultado: '',
    };
    expect(await empleoApi.crearEntrevista(input)).toMatchObject(input);
    expect(await empleoApi.entrevistas()).toHaveLength(2);
  });
  it('reutiliza preguntas y respuestas de Tu turno', async () => {
    expect(await empleoApi.preguntas()).toHaveLength(1);
    await answerPregunta('q-equipo', { text: 'Experiencia de ejemplo', public_use: false });
    expect(mock.calls.at(-1)?.path).toBe('/api/v1/preguntas/q-equipo/responder');
    expect(await empleoApi.preguntas()).toHaveLength(0);
  });
  it('reutiliza los campos de captura y el contexto de la pregunta para la voz', async () => {
    await createCaptura({
      audio: { blob: new Blob(['audio']), filename: 'captura.webm', durationS: 3 },
      para: 'respuesta',
      contexto: { tipo: 'pregunta', id: 'q-equipo' },
      publicUse: false,
    });
    const request = mock.calls.at(-1)!;
    const form = request.request.body as FormData;
    expect(request.path).toBe('/api/v1/capturas');
    expect(form.get('contexto_tipo')).toBe('pregunta');
    expect(form.get('contexto_id')).toBe('q-equipo');
    expect(form.get('para')).toBe('respuesta');
    expect(form.get('public_use')).toBe('false');
    expect(form.get('audio')).toBeInstanceOf(File);
  });
  it('propaga errores y pérdida de sesión; no reintenta decisiones', async () => {
    const expired = vi.fn();
    onUnauthorized(expired);
    mock.faults.set('/api/v1/empleo/ofertas', 401);
    await expect(empleoApi.ofertas()).rejects.toMatchObject({ status: 401 });
    expect(expired).toHaveBeenCalledOnce();
    mock.faults.set('/api/v1/empleo/ofertas/o-ideal/decision', 500);
    await expect(empleoApi.decidirOferta('o-ideal', 'guardar')).rejects.toMatchObject({ status: 500 });
    expect(mock.calls.filter((c) => c.request.method === 'POST')).toHaveLength(1);
  });
  it('recorre la paginación sin omitir preguntas y rechaza destinos externos', async () => {
    const q = mock.data.preguntas[0]!;
    setTransport({
      send: async (path) =>
        new Response(
          JSON.stringify(path.includes('page=2') ? [q] : { results: [], next: '/api/v1/preguntas?page=2' }),
          { headers: { 'Content-Type': 'application/json' } },
        ),
    });
    expect(await empleoApi.preguntas()).toEqual([q]);
    setTransport({
      send: async () =>
        new Response(JSON.stringify({ results: [], next: 'https://example.org/api/v1/preguntas' }), {
          headers: { 'Content-Type': 'application/json' },
        }),
    });
    await expect(empleoApi.preguntas()).rejects.toThrow('Paginación no válida');
  });
});

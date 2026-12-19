import { esperaVerificacion } from '../logic/empleo';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { setTransport } from '../../../compartido/src/api/client';
import { webTransport, onUnauthorized } from './client';
import {
  empleoApi,
  answerPregunta,
  createCaptura,
  MAX_CV_BYTES,
  validarCurriculum,
  oferta,
  postulacion,
  curriculum,
  resumen,
} from './empleo';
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
  it('lista, detalla y aprueba: la postulación sigue lista con su fecha de aprobación', async () => {
    expect(await empleoApi.postulaciones()).toHaveLength(6);
    const antes = await empleoApi.postulacion('p-lista');
    expect(antes.respuestas[0]).toEqual({
      pregunta: '¿Cuántos años de experiencia tienes en producto?',
      respuesta: '3',
      fuente: 'empleo.anios.producto',
      certeza: 1,
    });
    expect(antes.aprobada_el).toBeNull();
    expect((await empleoApi.resumen()).por_aprobar).toBe(1);
    await empleoApi.decidirPostulacion('p-lista', 'aprobar');
    const despues = await empleoApi.postulacion('p-lista');
    expect(despues.estado).toBe('lista');
    expect(despues.aprobada_el).not.toBeNull();
    expect((await empleoApi.resumen()).por_aprobar).toBe(0);
  });
  it('una postulación ya enviada no admite decisiones', async () => {
    await expect(empleoApi.decidirPostulacion('p-entrevista', 'descartar')).rejects.toMatchObject({ status: 409 });
  });
  it('lee exactamente lo que envía el servidor (team_backend/empleo_views.py)', () => {
    const o = {
      id: 'o1',
      cuenta: 'c1',
      titulo: 'AI Engineer',
      empresa: 'Empresa',
      ubicacion: 'Estados Unidos (En remoto)',
      enlace: 'https://www.linkedin.com/jobs/view/1/',
      descripcion: 'Texto',
      modalidad: '',
      salario: '162K USD/año',
      salario_minimo: 54000000,
      salario_maximo: 54000000,
      idioma: 'en',
      elegibilidad: 'apta' as const,
      motivos: ['abierta_a_latinoamerica'],
      estado: 'nueva',
      canal: 'externa' as const,
      enlace_postulacion: 'https://jobs.example.com/1',
      plataforma: 'ashby',
      vista_por_primera_vez: '2026-12-15T07:00:00Z',
      publicada_en: null,
    };
    expect(oferta(o)).toEqual({
      id: 'o1',
      titulo: 'AI Engineer',
      empresa: 'Empresa',
      lugar: 'Estados Unidos (En remoto)',
      salario: '162K USD/año',
      elegibilidad: 'apta',
      motivos: ['abierta_a_latinoamerica'],
      postulacion: 'externa',
      plataforma: 'ashby',
      enlace: 'https://www.linkedin.com/jobs/view/1/',
      enlace_postulacion: 'https://jobs.example.com/1',
      visto_el: '2026-12-15T07:00:00Z',
      estado: 'nueva',
      descripcion: o.descripcion,
    });
    const cv = {
      id: 'r1',
      cuenta: 'c1',
      nombre: 'CV',
      idioma: 'en',
      cargos: ['AI Engineer'],
      en_linkedin: true,
      creado_en: '2026-12-15T08:00:00Z',
      archivo: '/api/v1/empleo/curriculums/r1/archivo',
    };
    expect(curriculum(cv)).toEqual({
      id: 'r1',
      nombre: 'CV',
      archivo: '/api/v1/empleo/curriculums/r1/archivo',
      creado_el: '2026-12-15T08:00:00Z',
      en_linkedin: true,
    });
    const p = postulacion({
      id: 'a1',
      cuenta: 'c1',
      oferta: o,
      estado: 'lista',
      canal: 'linkedin',
      curriculum: cv,
      respuestas: [
        { pregunta: 'years', texto: '', tipo: '', respuesta: 'preguntar', fuente: '', certeza: 0 },
        { pregunta: 'q2', texto: 'Years of Python?', tipo: 'number', respuesta: '4', fuente: 'empleo.anios.python', certeza: 1 },
      ],
      preguntas_pendientes: ['q-1'],
      motivo_parada: 'Faltan tus respuestas.',
      creada_en: '2026-12-15T12:00:00Z',
      actualizada_en: '2026-12-15T12:05:00Z',
      aprobada_en: '2026-12-15T12:10:00Z',
      enviada_en: null,
      intento_envio_en: null,
      envio: {},
      pide_verificacion: true,
      verificacion: { hasta: '2026-12-15T12:25:00Z', enlace: '/verificar/vnc.html?autoconnect=1' },
    });
    // Un sitio con verificación humana: el formulario lleno espera al miembro, y eso es lo que la pantalla sigue.
    expect(p.verificacion).toEqual({ hasta: '2026-12-15T12:25:00Z', enlace: '/verificar/vnc.html?autoconnect=1' });
    expect(esperaVerificacion(p)).toBe(true);
    expect(esperaVerificacion({ ...p, intento_el: '2026-12-15T12:20:00Z' })).toBe(false);
    expect(esperaVerificacion({ ...p, pide_verificacion: false })).toBe(false);
    expect(p).toMatchObject({
      estado: 'lista',
      canal: 'linkedin',
      motivo_parada: 'Faltan tus respuestas.',
      actualizado_el: '2026-12-15T12:05:00Z',
      aprobada_el: '2026-12-15T12:10:00Z',
      enviada_el: null,
      preguntas_pendientes: ['q-1'],
    });
    // Sin el texto de la pregunta se muestra su identificador; con él, el texto.
    expect(p.respuestas.map((r) => r.pregunta)).toEqual(['years', 'Years of Python?']);
    expect(
      resumen({
        ofertas: { apta: 18, sin_leer: 131 },
        ofertas_por_estado: { nueva: 160, guardada: 2 },
        postulaciones: { lista: 2, enviada: 1, descartada: 4, rechazada: 1 },
        preguntas_pendientes: 3,
        por_aprobar: 1,
        curriculums: 1,
        entrevistas_proximas: 0,
      }),
    ).toEqual({
      ofertas_nuevas: 160,
      postulaciones_activas: 3,
      preguntas_pendientes: 3,
      por_aprobar: 1,
      entrevistas_proximas: 0,
    });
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
    expect((request.body as FormData).get('nombre')).toBe('perfil.pdf');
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
      postulacion: 'p-entrevista',
      cuando: '2027-01-12T14:30:00-05:00',
      etapa: 'Técnica',
      con_quien: 'Equipo ficticio',
      notas: 'Preparar portfolio',
      resultado: '',
    };
    expect(await empleoApi.crearEntrevista(input)).toMatchObject(input);
    expect(await empleoApi.entrevistas()).toHaveLength(4);
    // Como el servidor: una entrevista solo se anota sobre una postulación que ya salió.
    await expect(empleoApi.crearEntrevista({ ...input, postulacion: 'p-lista' })).rejects.toMatchObject({ status: 400 });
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

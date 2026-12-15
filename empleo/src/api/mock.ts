// Transporte en memoria, explícito y sin red: ejercita las mismas llamadas que producción.
import { setTransport, type Transport, type TransportRequest } from '../../../compartido/src/api/client';
import { fixtures } from '../fixtures/empleo';
import { activa, proximas } from '../logic/empleo';
import type { CaptureOutput } from './capturas';
import type { EntrevistaInput } from './empleo';
const json = (data: unknown, status = 200) =>
  new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } });
export function createMockTransport({ authenticated = true, now = Date.now() } = {}) {
  const data = fixtures(now);
  let signedIn = authenticated;
  let sequence = 0;
  const captures = new Map<string, CaptureOutput>();
  const calls: { path: string; request: TransportRequest }[] = [];
  const faults = new Map<string, number>();
  const transport: Transport = {
    async send(path, request) {
      calls.push({ path, request });
      const url = new URL(path, 'http://localhost');
      const route = url.pathname;
      if (faults.has(route)) return json({ detail: 'No se pudo completar. Intenta de nuevo.' }, faults.get(route));
      const body = typeof request.body === 'string' ? (JSON.parse(request.body) as Record<string, string>) : {};
      if (route === '/api/v1/auth/session')
        return json({
          authenticated: signedIn,
          user: signedIn ? { username: 'miembro-demo', is_superuser: false, permissions: [] } : null,
        });
      if (route === '/api/v1/auth/login') {
        signedIn = true;
        return json({});
      }
      if (route === '/api/v1/auth/logout') {
        signedIn = false;
        return json(null);
      }
      if (!signedIn) return json({ detail: 'Tu sesión ha caducado.' }, 401);
      if (route === '/api/v1/empleo/ofertas')
        return json(
          data.ofertas.filter(
            (o) =>
              (!url.searchParams.get('elegibilidad') || o.elegibilidad === url.searchParams.get('elegibilidad')) &&
              (!url.searchParams.get('estado') || o.estado === url.searchParams.get('estado')),
          ),
        );
      const offer = route.match(/^\/api\/v1\/empleo\/ofertas\/([^/]+)\/decision$/);
      if (offer && request.method === 'POST') {
        const oferta = data.ofertas.find((o) => o.id === decodeURIComponent(offer[1]!));
        if (!oferta) return json({ detail: 'Oferta no encontrada.' }, 404);
        const state = { guardar: 'guardada', descartar: 'descartada', postulada: 'postulada' }[body.decision ?? ''];
        if (!state) return json({ detail: 'Decisión no válida.' }, 400);
        oferta.estado = state;
        return json(oferta);
      }
      if (route === '/api/v1/empleo/postulaciones') return json(data.postulaciones);
      const application = route.match(/^\/api\/v1\/empleo\/postulaciones\/([^/]+)(\/decision)?$/);
      if (application) {
        const item = data.postulaciones.find((p) => p.id === decodeURIComponent(application[1]!));
        if (!item) return json({ detail: 'Postulación no encontrada.' }, 404);
        if (request.method === 'POST') {
          if (item.estado !== 'lista')
            return json({ detail: 'La postulación ya cambió. Actualiza para revisarla.' }, 409);
          if (!['aprobar', 'descartar'].includes(body.decision ?? ''))
            return json({ detail: 'Decisión no válida.' }, 400);
          // Aprobar autoriza; la demo no simula un envío real al empleador.
          item.estado = body.decision === 'aprobar' ? 'preparando' : 'descartada';
        }
        return json(item);
      }
      if (route === '/api/v1/empleo/curriculums') {
        if (request.method === 'POST') {
          const file = request.body instanceof FormData ? request.body.get('archivo') : null;
          if (!(file instanceof File)) return json({ detail: 'Falta el archivo.' }, 400);
          const cv = {
            id: `cv-${++sequence}`,
            nombre: file.name,
            archivo: '/demo/curriculum.pdf',
            creado_el: new Date(now).toISOString(),
          };
          data.curriculums.push(cv);
          return json(cv, 201);
        }
        return json(data.curriculums);
      }
      if (route === '/api/v1/empleo/entrevistas') {
        if (request.method === 'POST') {
          const input = body as unknown as EntrevistaInput;
          if (!data.postulaciones.some((p) => p.id === input.postulacion) || !Number.isFinite(Date.parse(input.cuando)))
            return json({ detail: 'Revisa la postulación y la fecha.' }, 400);
          const interview = { ...input, id: `e-${++sequence}` };
          data.entrevistas.push(interview);
          return json(interview, 201);
        }
        return json(data.entrevistas);
      }
      if (route === '/api/v1/empleo/resumen')
        return json({
          ofertas_nuevas: data.ofertas.filter((o) => o.estado === 'nueva').length,
          postulaciones_activas: data.postulaciones.filter((p) => activa(p.estado)).length,
          preguntas_pendientes: data.preguntas.filter((q) => q.pending).length,
          por_aprobar: data.postulaciones.filter((p) => p.estado === 'lista').length,
          entrevistas_proximas: proximas(data.entrevistas, now).length,
        });
      if (route === '/api/v1/preguntas') return json(data.preguntas.filter((q) => q.state === 'open'));
      const answer = route.match(/^\/api\/v1\/preguntas\/([^/]+)\/responder$/);
      if (answer) {
        const question = data.preguntas.find((q) => q.id === answer[1]);
        if (!question || !question.pending) return json({ detail: 'Esta pregunta ya no está pendiente.' }, 409);
        question.pending = false;
        question.state = 'answered';
        question.answer = body.text || body.value || 'Confirmado';
        return json(question);
      }
      if (route === '/api/v1/capturas' && request.method === 'POST') {
        const form = request.body as FormData;
        const question = data.preguntas.find((q) => q.id === form.get('contexto_id'));
        if (!question?.pending) return json({ detail: 'Esta pregunta ya no está pendiente.' }, 409);
        const capture: CaptureOutput = {
          id: `c-${++sequence}`,
          created_at: new Date(now).toISOString(),
          note: '',
          purpose: 'respuesta',
          purpose_label: 'Respuesta',
          team_decided: null,
          context: { tipo: 'pregunta', id: question.id, label: question.question },
          has_audio: true,
          audio_duration_s: Number(form.get('audio_duration_s')),
          audio_mime: 'audio/webm',
          audio_url: null,
          transcript: '',
          transcript_language: null,
          state: 'recibida',
          state_label: 'Recibida',
          outcome: null,
          photos: [],
          error: null,
          undo_until: null,
          can_undo: false,
        };
        captures.set(capture.id, capture);
        return json(capture, 201);
      }
      if (route.startsWith('/api/v1/capturas/')) {
        const capture = captures.get(route.split('/').at(-1)!);
        if (!capture) return json({ detail: 'Audio no encontrado.' }, 404);
        const question = data.preguntas.find((q) => q.id === capture.context?.id);
        if (question) {
          question.pending = false;
          question.state = 'answered';
        }
        return json({
          ...capture,
          state: 'dato_guardado',
          state_label: 'Respuesta guardada',
          transcript: 'Respuesta de audio de ejemplo.',
        });
      }
      return json({ detail: `Ruta no simulada: ${route}` }, 404);
    },
  };
  return { transport, data, calls, faults };
}
export function installMock() {
  const mock = createMockTransport();
  setTransport(mock.transport);
  return mock;
}

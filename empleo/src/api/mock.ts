// Transporte en memoria, explícito y sin red: ejercita las mismas llamadas que producción.
import { setTransport, type Transport, type TransportRequest } from '../../../compartido/src/api/client';
import { cardFixture, turnoFixture } from '../../../compartido/src/fixtures/turno';
import { fixtures } from '../fixtures/empleo';
import type { CaptureOutput } from './capturas';
import type { EntrevistaInput } from './empleo';
const count = (values: string[]) =>
  values.reduce<Record<string, number>>((all, v) => ({ ...all, [v]: (all[v] ?? 0) + 1 }), {});
const json = (data: unknown, status = 200) =>
  new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
export function createMockTransport({ authenticated = true, now = Date.now() } = {}) {
  const data = fixtures(now);
  let signedIn = authenticated;
  let sequence = 0;
  const captures = new Map<string, CaptureOutput>();
  const seen = new Set<string>();
  const seguimiento = { conectado: true, correo_revisado_en: new Date(now - 4 * 60_000).toISOString() as string | null };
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
        return json({
          ofertas: data.ofertas.filter(
            (o) =>
              (!url.searchParams.get('elegibilidad') || o.elegibilidad === url.searchParams.get('elegibilidad')) &&
              (!url.searchParams.get('estado') || o.estado === url.searchParams.get('estado')),
          ),
        });
      const offer = route.match(/^\/api\/v1\/empleo\/ofertas\/([^/]+)\/decision$/);
      if (offer && request.method === 'POST') {
        const oferta = data.ofertas.find((o) => o.id === decodeURIComponent(offer[1]!));
        if (!oferta) return json({ detail: 'Oferta no encontrada.' }, 404);
        const state = {
          guardar: 'guardada',
          descartar: 'descartada',
          postulada: 'postulada',
        }[body.decision ?? ''];
        if (!state) return json({ detail: 'Decisión no válida.' }, 400);
        const sent = data.postulaciones.find((p) => p.oferta.id === oferta.id && p.enviada_en);
        if (body.decision !== 'postulada' && (oferta.estado === 'postulada' || sent))
          return json({ detail: 'La oferta ya tiene una postulación enviada.' }, 409);
        oferta.estado = state;
        let postulacion = data.postulaciones.find((p) => p.oferta.id === oferta.id) ?? null;
        const stamp = new Date(now).toISOString();
        if (body.decision === 'postulada') {
          // Como el servidor: registra un envío hecho a mano, una sola postulación por oferta.
          if (!postulacion) {
            postulacion = {
              id: `p-${++sequence}`,
              cuenta: oferta.cuenta,
              oferta,
              estado: 'enviada',
              canal: oferta.canal || 'linkedin',
              curriculum: null,
              respuestas: [],
              preguntas_pendientes: [],
              motivo_parada: '',
              creada_en: stamp,
              actualizada_en: stamp,
              aprobada_en: null,
              enviada_en: stamp,
              intento_envio_en: null,
              envio: {},
            };
            data.postulaciones.push(postulacion);
          } else if (!postulacion.enviada_en)
            Object.assign(postulacion, {
              estado: 'enviada',
              enviada_en: stamp,
            });
        } else if (body.decision === 'descartar' && postulacion) postulacion.estado = 'descartada';
        return json({ oferta, postulacion });
      }
      if (route === '/api/v1/empleo/postulaciones') return json({ postulaciones: data.postulaciones });
      const tracking = route.match(/^\/api\/v1\/empleo\/postulaciones\/([^/]+)\/seguimiento$/);
      if (tracking && request.method === 'POST') {
        const item = data.postulaciones.find((p) => p.id === decodeURIComponent(tracking[1]!));
        if (!item) return json({ detail: 'Postulación no encontrada.' }, 404);
        const out = ['enviada', 'respondieron', 'entrevista', 'oferta', 'rechazada'];
        const { estado, ...notes } = body;
        if (estado && estado !== item.estado) {
          if (!out.includes(item.estado) || !out.includes(estado)) return json({ estado: ['Esta postulación aún no ha salido.'] }, 400);
          item.estado = estado as typeof item.estado;
        }
        item.seguimiento = { salario_conversado: '', proximo_paso: '', notas: '', etapa: '', ...item.seguimiento, ...notes };
        return json(item);
      }
      const application = route.match(/^\/api\/v1\/empleo\/postulaciones\/([^/]+)(\/decision)?$/);
      if (application) {
        const item = data.postulaciones.find((p) => p.id === decodeURIComponent(application[1]!));
        if (!item) return json({ detail: 'Postulación no encontrada.' }, 404);
        if (request.method === 'POST') {
          if (!['aprobar', 'descartar'].includes(body.decision ?? ''))
            return json({ detail: 'Decisión no válida.' }, 400);
          if (item.enviada_en || item.intento_envio_en || (body.decision === 'aprobar' && item.estado !== 'lista'))
            return json({ detail: 'La postulación ya cambió. Actualiza para revisarla.' }, 409);
          // Como el servidor: aprobar deja la postulación en «lista» y anota cuándo; la demo no simula un envío.
          if (body.decision === 'aprobar') item.aprobada_en = new Date(now).toISOString();
          else item.estado = 'descartada';
          item.actualizada_en = new Date(now).toISOString();
        }
        return json(item);
      }
      if (route === '/api/v1/empleo/curriculums') {
        if (request.method === 'POST') {
          const file = request.body instanceof FormData ? request.body.get('archivo') : null;
          if (!(file instanceof File)) return json({ detail: 'Falta el archivo.' }, 400);
          const nombre = request.body instanceof FormData ? request.body.get('nombre') : null;
          if (typeof nombre !== 'string' || !nombre.trim()) return json({ nombre: ['Este campo es requerido.'] }, 400);
          const cv = {
            id: `cv-${++sequence}`,
            cuenta: 'cuenta-demo',
            nombre,
            idioma: 'es',
            cargos: [],
            en_linkedin: false,
            creado_en: new Date(now).toISOString(),
            archivo: '/demo/curriculum.pdf',
          };
          data.curriculums.unshift(cv);
          return json(cv, 201);
        }
        return json({ curriculums: data.curriculums });
      }
      if (route === '/api/v1/empleo/entrevistas') {
        if (request.method === 'POST') {
          const input = body as unknown as EntrevistaInput;
          const application = data.postulaciones.find((p) => p.id === input.postulacion);
          if (!application || !Number.isFinite(Date.parse(input.cuando)))
            return json({ detail: 'Revisa la postulación y la fecha.' }, 400);
          if (!['enviada', 'respondieron', 'entrevista'].includes(application.estado))
            return json(['Registra primero una postulación enviada.'], 400);
          application.estado = 'entrevista';
          const interview = {
            ...input,
            id: `e-${++sequence}`,
            creada_en: new Date(now).toISOString(),
          };
          data.entrevistas.push(interview);
          return json(interview, 201);
        }
        return json({
          entrevistas: data.entrevistas,
          seguimiento,
        });
      }
      if (route === '/api/v1/empleo/resumen')
        return json({
          ofertas: count(data.ofertas.map((o) => o.elegibilidad)),
          ofertas_por_estado: count(data.ofertas.map((o) => o.estado)),
          postulaciones: count(data.postulaciones.map((p) => p.estado)),
          por_aprobar: data.postulaciones.filter((p) => p.estado === 'lista' && !p.aprobada_en).length,
          preguntas_pendientes: data.preguntas.filter((q) => q.pending).length,
          curriculums: data.curriculums.length,
          entrevistas_proximas: data.entrevistas.filter((e) => Date.parse(e.cuando) >= now).length,
        });
      if (route === '/api/v1/tu-turno') {
        // Como el servidor en el dominio de 02: solo las preguntas de las postulaciones.
        const card = (q: (typeof data.preguntas)[number], postponed: boolean) =>
          cardFixture({
            id: `question:${q.id}`,
            type: 'pregunta',
            tone: postponed ? 'muted' : 'info',
            agent: q.agent,
            agent_label: q.agent_label,
            title: q.question,
            body: q.purpose,
            deadline: q.deadline,
            created_at: q.created_at,
            question: q,
            priority: 'importante',
            state: postponed ? 'pospuesta' : seen.has(`question:${q.id}`) ? 'vista' : 'nueva',
          });
        const open = data.preguntas.filter((q) => q.state === 'open');
        const questions = open.filter((q) => q.pending).map((q) => card(q, false));
        return json(
          turnoFixture({
            count: questions.length,
            counts: { avisos: 0, preguntas: questions.length, tareas: 0 },
            top: questions[0] ?? null,
            questions,
            items: questions,
            later: open.filter((q) => !q.pending).map((q) => card(q, true)),
            notifications_unread: 0,
          }),
        );
      }
      if (route === '/api/v1/tu-turno/vistos') {
        for (const id of (JSON.parse(String(request.body)) as { ids: string[] }).ids) seen.add(id);
        return json({ seen: seen.size });
      }
      if (route === '/api/v1/memoria/hechos') return json([]);
      const later = route.match(/^\/api\/v1\/preguntas\/([^/]+)\/(mas-tarde|no-compartir)$/);
      if (later) {
        const question = data.preguntas.find((q) => q.id === later[1]);
        if (!question) return json({ detail: 'Pregunta no encontrada.' }, 404);
        if (later[2] === 'mas-tarde') {
          question.pending = false;
          question.postponed_until = new Date(now + 86_400_000).toISOString();
        } else question.state = 'declined';
        return json(question);
      }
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
          context: {
            tipo: 'pregunta',
            id: question.id,
            label: question.question,
          },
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
  return { transport, data, calls, faults, seguimiento };
}
export function installMock() {
  const mock = createMockTransport();
  setTransport(mock.transport);
  return mock;
}

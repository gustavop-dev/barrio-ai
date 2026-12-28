// Única frontera del contrato de empleo. Los campos provisionales se detallan en docs/empleo-pwa.md.
import { api } from './client';
import { asList, listPreguntas } from './endpoints';
import type { Paginated, Question } from './types';
export { answerPregunta } from './endpoints';
export { createCaptura, getCaptura, isProcessing } from './capturas';
export type { Question, QuestionAnswer } from './types';
export type Elegibilidad = 'apta' | 'dudosa' | 'no_apta' | 'sin_leer';
export type Canal = 'linkedin' | 'externa' | '';
export type EstadoPostulacion =
  | 'preparando'
  | 'esperando_miembro'
  | 'lista'
  | 'enviada'
  | 'respondieron'
  | 'entrevista'
  | 'oferta'
  | 'rechazada'
  | 'descartada';

// --- Lo que envía el servidor (docs/api-empleo.md; team_backend/empleo_views.py). Solo este módulo lo conoce. ---
export interface OfertaWire {
  id: string;
  cuenta: string;
  titulo: string;
  empresa: string;
  ubicacion: string;
  enlace: string;
  descripcion: string;
  modalidad: string;
  salario: string;
  salario_minimo: number | null;
  salario_maximo: number | null;
  idioma: string;
  elegibilidad: Elegibilidad;
  motivos: string[];
  estado: string;
  canal: Canal;
  enlace_postulacion: string;
  plataforma: string;
  vista_por_primera_vez: string;
  publicada_en: string | null;
}
export interface CurriculumWire {
  id: string;
  cuenta: string;
  nombre: string;
  idioma: string;
  cargos: string[];
  en_linkedin: boolean;
  creado_en: string;
  archivo: string;
}
export interface PostulacionWire {
  id: string;
  cuenta: string;
  oferta: OfertaWire;
  estado: EstadoPostulacion;
  canal: Canal;
  curriculum: CurriculumWire | null;
  respuestas: {
    pregunta: string;
    texto: string;
    tipo: string;
    respuesta: string;
    fuente: string;
    certeza: number;
  }[];
  preguntas_pendientes: string[];
  motivo_parada: string;
  creada_en: string;
  actualizada_en: string;
  aprobada_en: string | null;
  enviada_en: string | null;
  intento_envio_en: string | null;
  envio: Record<string, unknown>;
  /** Lo que el miembro anota en la hoja de seguimiento de 02; un servidor anterior no lo envía. */
  seguimiento?: { salario_conversado: string; proximo_paso: string; notas: string; etapa?: string };
  pide_verificacion?: boolean;
  verificacion?: Verificacion | null;
}
/** El formulario del sitio, ya lleno y abierto en el servidor, espera a que el miembro verifique y envíe. */
export interface Verificacion {
  hasta: string;
  enlace: string;
}
/** Un correo del empleador que el equipo encontró en el buzón del miembro y asoció a la entrevista. */
export interface CorreoWire {
  id: string;
  de: string;
  asunto: string;
  recibido_en: string;
  extracto?: string;
  /** Enlace al mensaje en Gmail. */
  enlace?: string;
}
export interface EntrevistaWire extends EntrevistaInput {
  id: string;
  creada_en: string;
  /** Lo que añade el agente de seguimiento; un servidor anterior no los envía. `cuando` vacío: aceptada, sin fecha. */
  oferta?: { titulo: string; empresa: string };
  enlace_reunion?: string;
  evento_calendario?: string;
  correos?: CorreoWire[];
}
/** Estado del agente que revisa el correo y organiza el calendario; ausente si el servidor aún no lo tiene. */
export interface SeguimientoWire {
  conectado: boolean;
  correo_revisado_en: string | null;
}
export interface ResumenWire {
  ofertas: Partial<Record<Elegibilidad, number>>;
  ofertas_por_estado: Record<string, number>;
  postulaciones: Partial<Record<EstadoPostulacion, number>>;
  preguntas_pendientes: number;
  por_aprobar?: number;
  curriculums: number;
  entrevistas_proximas: number;
}

// --- Lo que usan las pantallas. ---
export interface Oferta {
  id: string;
  titulo: string;
  empresa: string;
  lugar: string;
  salario: string;
  elegibilidad: Elegibilidad;
  /** Códigos del servidor; logic/empleo.ts los pone en palabras. */
  motivos: string[];
  postulacion: Canal;
  plataforma: string;
  enlace: string;
  enlace_postulacion: string;
  visto_el: string | null;
  estado: string;
  /** El texto de la oferta, para leerlo sin salir de 02. */
  descripcion: string;
}
export interface Curriculum {
  id: string;
  nombre: string;
  archivo: string;
  creado_el: string;
  en_linkedin: boolean;
}
export interface Respuesta {
  pregunta: string;
  respuesta: string;
  fuente: string;
  certeza: number | null;
}
export interface Postulacion {
  id: string;
  oferta: Oferta;
  estado: EstadoPostulacion;
  canal: Canal;
  curriculum: Curriculum | null;
  respuestas: Respuesta[];
  preguntas_pendientes: string[];
  motivo_parada: string;
  actualizado_el: string;
  aprobada_el: string | null;
  enviada_el: string | null;
  intento_el: string | null;
  /** El sitio pide una verificación humana: el equipo llena el formulario y el miembro verifica y envía. */
  pide_verificacion: boolean;
  verificacion: Verificacion | null;
}
export interface Resumen {
  ofertas_nuevas: number;
  postulaciones_activas: number;
  preguntas_pendientes: number;
  por_aprobar: number;
  entrevistas_proximas: number;
}
export interface EntrevistaInput {
  postulacion: string;
  cuando: string;
  etapa: string;
  con_quien: string;
  notas: string;
  resultado: string;
}
export interface Entrevista extends EntrevistaInput {
  id: string;
}
export const oferta = (o: OfertaWire): Oferta => ({
  id: o.id,
  titulo: o.titulo,
  empresa: o.empresa,
  lugar: o.ubicacion ?? '',
  salario: o.salario ?? '',
  elegibilidad: o.elegibilidad,
  motivos: o.motivos ?? [],
  postulacion: o.canal ?? '',
  plataforma: o.plataforma ?? '',
  enlace: o.enlace ?? '',
  enlace_postulacion: o.enlace_postulacion ?? '',
  visto_el: o.vista_por_primera_vez ?? null,
  estado: o.estado,
  descripcion: o.descripcion ?? '',
});
export const curriculum = (c: CurriculumWire): Curriculum => ({
  id: c.id,
  nombre: c.nombre,
  archivo: c.archivo,
  creado_el: c.creado_en,
  en_linkedin: Boolean(c.en_linkedin),
});
export const postulacion = (p: PostulacionWire): Postulacion => ({
  id: p.id,
  oferta: oferta(p.oferta),
  estado: p.estado,
  canal: p.canal ?? '',
  curriculum: p.curriculum ? curriculum(p.curriculum) : null,
  respuestas: (p.respuestas ?? []).map((r) => ({
    pregunta: r.texto || r.pregunta,
    respuesta: r.respuesta,
    fuente: r.fuente ?? '',
    certeza: typeof r.certeza === 'number' ? r.certeza : null,
  })),
  preguntas_pendientes: p.preguntas_pendientes ?? [],
  motivo_parada: p.motivo_parada ?? '',
  actualizado_el: p.actualizada_en,
  aprobada_el: p.aprobada_en ?? null,
  enviada_el: p.enviada_en ?? null,
  intento_el: p.intento_envio_en ?? null,
  pide_verificacion: p.pide_verificacion ?? false,
  verificacion: p.verificacion?.enlace ? { hasta: p.verificacion.hasta, enlace: p.verificacion.enlace } : null,
});
const sum = (counts: Record<string, number | undefined>, skip: string[] = []) =>
  Object.entries(counts ?? {}).reduce((total, [key, n]) => total + (skip.includes(key) ? 0 : (n ?? 0)), 0);
export const resumen = (r: ResumenWire): Resumen => ({
  ofertas_nuevas: r.ofertas_por_estado?.nueva ?? 0,
  postulaciones_activas: sum(r.postulaciones, ['rechazada', 'descartada']),
  preguntas_pendientes: r.preguntas_pendientes ?? 0,
  // Un servidor anterior a `por_aprobar` cuenta también las ya aprobadas que esperan envío.
  por_aprobar: r.por_aprobar ?? r.postulaciones?.lista ?? 0,
  entrevistas_proximas: r.entrevistas_proximas ?? 0,
});
export interface FiltrosOfertas {
  elegibilidad?: Elegibilidad | '';
  estado?: string;
}
export type DecisionOferta = 'guardar' | 'descartar' | 'postulada';
export type DecisionPostulacion = 'aprobar' | 'descartar';
export const BASE = '/api/v1/empleo';
const id = encodeURIComponent;

// Acepta listas y la paginación de la API compartida. Nunca sigue un enlace fuera de /api/v1/.
async function allPages<T>(first: T[] | Paginated<T>): Promise<T[]> {
  let page = first;
  const result = [...asList(page)];
  const seen = new Set<string>();
  while (!Array.isArray(page) && page.next) {
    const next = new URL(page.next, window.location.origin);
    if (next.origin !== window.location.origin || !next.pathname.startsWith('/api/v1/') || seen.has(next.href))
      throw new Error('Paginación no válida.');
    seen.add(next.href);
    page = await api.get<T[] | Paginated<T>>(`${next.pathname}${next.search}`);
    result.push(...asList(page));
  }
  return result;
}
export const empleoApi = {
  ofertas: async (filters: FiltrosOfertas = {}) => {
    const query = new URLSearchParams();
    if (filters.elegibilidad) query.set('elegibilidad', filters.elegibilidad);
    if (filters.estado) query.set('estado', filters.estado);
    const data = await api.get<{ ofertas: OfertaWire[] }>(`${BASE}/ofertas${query.size ? `?${query}` : ''}`);
    return data.ofertas.map(oferta);
  },
  decidirOferta: (ofertaId: string, decision: DecisionOferta) =>
    api.post<unknown>(`${BASE}/ofertas/${id(ofertaId)}/decision`, { decision }),
  postulaciones: async () =>
    (await api.get<{ postulaciones: PostulacionWire[] }>(`${BASE}/postulaciones`)).postulaciones.map(postulacion),
  postulacion: async (postulacionId: string) =>
    postulacion(await api.get<PostulacionWire>(`${BASE}/postulaciones/${id(postulacionId)}`)),
  decidirPostulacion: (postulacionId: string, decision: DecisionPostulacion) =>
    api.post<unknown>(`${BASE}/postulaciones/${id(postulacionId)}/decision`, {
      decision,
    }),
  verificacion: async (postulacionId: string, accion: 'abrir' | 'cancelar') =>
    postulacion(await api.post<PostulacionWire>(`${BASE}/postulaciones/${id(postulacionId)}/verificacion`, { accion })),
  curriculums: async () =>
    (await api.get<{ curriculums: CurriculumWire[] }>(`${BASE}/curriculums`)).curriculums.map(curriculum),
  // El servidor toma la cuenta del miembro cuando tiene una sola. El nombre es el del archivo completo, con su
  // extensión: así lo lista LinkedIn entre los currículums guardados y por ese nombre exacto lo elige el envío.
  subirCurriculum: async (archivo: File) => {
    validarCurriculum(archivo);
    const form = new FormData();
    form.append('archivo', archivo, archivo.name);
    form.append('nombre', archivo.name.slice(0, 200));
    return curriculum(await api.postForm<CurriculumWire>(`${BASE}/curriculums`, form));
  },
  resumen: async () => resumen(await api.get<ResumenWire>(`${BASE}/resumen`)),
  entrevistas: async (): Promise<Entrevista[]> =>
    (await api.get<{ entrevistas: EntrevistaWire[] }>(`${BASE}/entrevistas`)).entrevistas,
  crearEntrevista: (entrevista: EntrevistaInput) => api.post<Entrevista>(`${BASE}/entrevistas`, entrevista),
  preguntas: async (): Promise<Question[]> =>
    (await allPages(await listPreguntas('open'))).filter((q) => q.pending && !q.expired),
};
export const MAX_CV_BYTES = 2 * 1024 * 1024;
export function validarCurriculum(file: File): void {
  if (!/\.(pdf|doc|docx)$/i.test(file.name)) throw new Error('Elige un archivo PDF, DOC o DOCX.');
  if (!file.size || file.size >= MAX_CV_BYTES) throw new Error('El archivo debe pesar menos de 2 MB y no estar vacío.');
  const types = [
    'application/pdf',
    'application/msword',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'application/octet-stream',
    '',
  ];
  if (!types.includes(file.type.toLowerCase())) throw new Error('El formato del archivo no es PDF, DOC o DOCX.');
}

// Única frontera del contrato de empleo. Los campos provisionales se detallan en docs/empleo-pwa.md.
import { api } from './client';
import { asList, listPreguntas } from './endpoints';
import type { Paginated, Question } from './types';
export { answerPregunta } from './endpoints';
export { createCaptura, getCaptura, isProcessing } from './capturas';
export type { Question, QuestionAnswer } from './types';
export type Elegibilidad = 'apta' | 'dudosa' | 'no_apta';
export type Nivel = 'ideal' | 'paso_arriba' | 'complemento';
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
export interface Oferta {
  id: string;
  titulo: string;
  empresa: string;
  lugar: string;
  salario: string | null;
  elegibilidad: Elegibilidad;
  motivos: string[];
  postulacion: 'linkedin' | 'externa' | '';
  plataforma: string;
  enlace: string;
  visto_el: string | null;
  estado: string;
  /** Extensión opcional; sin ella mostramos «Por clasificar», sin inventar el nivel. */
  nivel?: Nivel;
}
export interface Curriculum {
  id: string;
  nombre: string;
  archivo: string;
  creado_el: string;
}
export interface Postulacion {
  id: string;
  oferta: Oferta;
  estado: EstadoPostulacion;
  canal: string;
  curriculum: Curriculum | null;
  respuestas: { pregunta: string; respuesta: string; fuente: string; certeza: string | number }[];
  preguntas_pendientes: string[];
  actualizado_el: string;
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
const list = async <T>(path: string) => allPages(await api.get<T[] | Paginated<T>>(path));
export const empleoApi = {
  ofertas: (filters: FiltrosOfertas = {}) => {
    const query = new URLSearchParams();
    if (filters.elegibilidad) query.set('elegibilidad', filters.elegibilidad);
    if (filters.estado) query.set('estado', filters.estado);
    return list<Oferta>(`${BASE}/ofertas${query.size ? `?${query}` : ''}`);
  },
  decidirOferta: (oferta: string, decision: DecisionOferta) =>
    api.post<unknown>(`${BASE}/ofertas/${id(oferta)}/decision`, { decision }),
  postulaciones: () => list<Postulacion>(`${BASE}/postulaciones`),
  postulacion: (postulacion: string) => api.get<Postulacion>(`${BASE}/postulaciones/${id(postulacion)}`),
  decidirPostulacion: (postulacion: string, decision: DecisionPostulacion) =>
    api.post<unknown>(`${BASE}/postulaciones/${id(postulacion)}/decision`, { decision }),
  curriculums: () => list<Curriculum>(`${BASE}/curriculums`),
  subirCurriculum: async (archivo: File) => {
    validarCurriculum(archivo);
    const form = new FormData();
    form.append('archivo', archivo, archivo.name);
    return api.postForm<Curriculum>(`${BASE}/curriculums`, form);
  },
  resumen: () => api.get<Resumen>(`${BASE}/resumen`),
  entrevistas: () => list<Entrevista>(`${BASE}/entrevistas`),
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

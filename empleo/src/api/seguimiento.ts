// La hoja de seguimiento: una fila por proceso que ya salió, con lo que sabe el servidor (oferta, etapa, entrevistas) y lo
// que el miembro anota (salario conversado, próximo paso, notas).
import { api } from './client';
import type { EntrevistaWire, EstadoPostulacion, PostulacionWire } from './empleo';
/** Las etapas de un proceso que ya salió; el miembro las mueve a mano. */
export const ETAPAS = ['enviada', 'respondieron', 'entrevista', 'oferta', 'rechazada'] as const;
export type Etapa = (typeof ETAPAS)[number];
export const ETAPA_LABEL: Record<Etapa, string> = {
  enviada: 'Enviada',
  respondieron: 'Respondieron',
  entrevista: 'En entrevistas',
  oferta: 'Oferta',
  rechazada: 'No siguió',
};
export interface Proceso {
  id: string;
  empresa: string;
  cargo: string;
  enlace: string;
  lugar: string;
  etapa: Etapa;
  /** Una etapa que el miembro nombró él mismo («Prueba técnica»); vacía si usa las de siempre. */
  etapa_propia: string;
  /** Lo que decía la oferta, guardado para repasarlo antes de una entrevista. */
  descripcion: string;
  salario_publicado: string;
  salario_conversado: string;
  proximo_paso: string;
  notas: string;
  enviada_el: string | null;
  entrevistas: number;
  /** La entrevista que viene; si no hay, null. */
  proxima: string | null;
}
export type Nota = 'salario_conversado' | 'proximo_paso' | 'notas';
export type Cambio = Partial<Record<Nota | 'etapa', string>> & { estado?: Etapa };
/** El nombre de la etapa en que está un proceso: la que el miembro creó, o la de siempre. */
export const etapaDe = (p: Pick<Proceso, 'etapa' | 'etapa_propia'>) => p.etapa_propia || ETAPA_LABEL[p.etapa];
/** Las etapas que el miembro ha creado, en orden alfabético. */
export const etapasPropias = (procesos: Pick<Proceso, 'etapa_propia'>[]) =>
  [...new Set(procesos.map((p) => p.etapa_propia).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'es'));
const esEtapa = (estado: EstadoPostulacion): estado is Etapa => (ETAPAS as readonly string[]).includes(estado);
export function proceso(p: PostulacionWire, entrevistas: EntrevistaWire[], now: number): Proceso | null {
  if (!esEtapa(p.estado)) return null;
  const suyas = entrevistas.filter((e) => e.postulacion === p.id);
  const futuras = suyas.map((e) => e.cuando).filter((c) => c && Date.parse(c) >= now).sort();
  return {
    id: p.id,
    empresa: p.oferta.empresa,
    cargo: p.oferta.titulo,
    enlace: p.oferta.enlace,
    lugar: p.oferta.ubicacion ?? '',
    etapa: p.estado,
    etapa_propia: p.seguimiento?.etapa ?? '',
    descripcion: p.oferta.descripcion ?? '',
    salario_publicado: p.oferta.salario ?? '',
    salario_conversado: p.seguimiento?.salario_conversado ?? '',
    proximo_paso: p.seguimiento?.proximo_paso ?? '',
    notas: p.seguimiento?.notas ?? '',
    enviada_el: p.enviada_en,
    entrevistas: suyas.length,
    proxima: futuras[0] ?? null,
  };
}
export async function getProcesos(now = Date.now()): Promise<Proceso[]> {
  const [{ postulaciones }, { entrevistas }] = await Promise.all([
    api.get<{ postulaciones: PostulacionWire[] }>('/api/v1/empleo/postulaciones'),
    api.get<{ entrevistas: EntrevistaWire[] }>('/api/v1/empleo/entrevistas'),
  ]);
  return postulaciones.map((p) => proceso(p, entrevistas, now)).filter((p): p is Proceso => p !== null);
}
export const guardarSeguimiento = (id: string, cambio: Cambio) =>
  api.post<PostulacionWire>(`/api/v1/empleo/postulaciones/${encodeURIComponent(id)}/seguimiento`, cambio);
export type Orden = 'etapa' | 'empresa' | 'enviada';
/** Por etapa: lo más avanzado arriba (oferta, entrevistas, respondieron, enviada) y lo que no siguió al final. */
const PESO: Record<Etapa, number> = { oferta: 0, entrevista: 1, respondieron: 2, enviada: 3, rechazada: 4 };
export function ordenar(procesos: Proceso[], orden: Orden): Proceso[] {
  const recientes = (a: Proceso, b: Proceso) => Date.parse(b.enviada_el ?? '') - Date.parse(a.enviada_el ?? '') || 0;
  return [...procesos].sort((a, b) =>
    orden === 'empresa' ? a.empresa.localeCompare(b.empresa, 'es') : orden === 'enviada' ? recientes(a, b) : PESO[a.etapa] - PESO[b.etapa] || recientes(a, b),
  );
}

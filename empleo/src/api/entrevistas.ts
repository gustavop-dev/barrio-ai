// El tablero de entrevistas: lo que el servidor guarda de cada una más lo que el agente de seguimiento encuentra en el
// correo y deja en el calendario. Con un servidor anterior al agente, el tablero muestra solo lo básico.
import { api } from './client';
import type { CorreoWire, EntrevistaWire, PostulacionWire, SeguimientoWire } from './empleo';
export type EstadoEntrevista = 'por_agendar' | 'proxima' | 'hecha';
export interface Correo {
  id: string;
  de: string;
  asunto: string;
  recibido_el: string;
  extracto: string;
  enlace: string;
}
export interface EntrevistaAceptada {
  id: string;
  cargo: string;
  empresa: string;
  /** null: te aceptaron y aún no hay fecha. */
  cuando: string | null;
  etapa: string;
  con_quien: string;
  notas: string;
  resultado: string;
  reunion: string;
  evento: string;
  correos: Correo[];
}
export interface Seguimiento {
  conectado: boolean;
  correo_revisado_el: string | null;
}
export interface Tablero {
  entrevistas: EntrevistaAceptada[];
  seguimiento: Seguimiento;
}
const correo = (c: CorreoWire): Correo => ({
  id: c.id,
  de: c.de,
  asunto: c.asunto,
  recibido_el: c.recibido_en,
  extracto: c.extracto ?? '',
  enlace: c.enlace ?? '',
});
export function estadoDe(e: Pick<EntrevistaAceptada, 'cuando'>, now: number): EstadoEntrevista {
  if (!e.cuando || !Number.isFinite(Date.parse(e.cuando))) return 'por_agendar';
  return Date.parse(e.cuando) >= now ? 'proxima' : 'hecha';
}
/** Por agendar primero (piden algo), luego las próximas de la más cercana a la más lejana, y las hechas al final. */
export function agrupar(entrevistas: EntrevistaAceptada[], now: number): Record<EstadoEntrevista, EntrevistaAceptada[]> {
  const time = (e: EntrevistaAceptada) => Date.parse(e.cuando ?? '') || 0;
  const of = (estado: EstadoEntrevista) => entrevistas.filter((e) => estadoDe(e, now) === estado);
  return {
    por_agendar: of('por_agendar'),
    proxima: of('proxima').sort((a, b) => time(a) - time(b)),
    hecha: of('hecha').sort((a, b) => time(b) - time(a)),
  };
}
export async function getTablero(): Promise<Tablero> {
  const data = await api.get<{ entrevistas: EntrevistaWire[]; seguimiento?: SeguimientoWire }>('/api/v1/empleo/entrevistas');
  // Un servidor anterior no dice de qué oferta es cada entrevista: se lee de sus postulaciones.
  const ofertas = new Map<string, { titulo: string; empresa: string }>();
  if (data.entrevistas.some((e) => !e.oferta)) {
    const { postulaciones } = await api.get<{ postulaciones: PostulacionWire[] }>('/api/v1/empleo/postulaciones');
    for (const p of postulaciones) ofertas.set(p.id, { titulo: p.oferta.titulo, empresa: p.oferta.empresa });
  }
  return {
    entrevistas: data.entrevistas.map((e) => {
      const oferta = e.oferta ?? ofertas.get(e.postulacion);
      return {
        id: e.id,
        cargo: oferta?.titulo ?? 'Entrevista',
        empresa: oferta?.empresa ?? '',
        cuando: e.cuando || null,
        etapa: e.etapa ?? '',
        con_quien: e.con_quien ?? '',
        notas: e.notas ?? '',
        resultado: e.resultado ?? '',
        reunion: e.enlace_reunion ?? '',
        evento: e.evento_calendario ?? '',
        correos: (e.correos ?? []).map(correo).sort((a, b) => Date.parse(b.recibido_el) - Date.parse(a.recibido_el)),
      };
    }),
    seguimiento: {
      conectado: Boolean(data.seguimiento?.conectado),
      correo_revisado_el: data.seguimiento?.correo_revisado_en ?? null,
    },
  };
}

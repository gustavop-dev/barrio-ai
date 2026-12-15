import type { Entrevista, EstadoPostulacion, Oferta } from '../api/empleo';
export const niveles = {
  ideal: 'Ideal',
  paso_arriba: 'Paso arriba',
  complemento: 'Complemento',
  sin_clasificar: 'Por clasificar',
} as const;
export function nivelOferta(oferta: Oferta): keyof typeof niveles {
  return oferta.nivel && oferta.nivel in niveles ? oferta.nivel : 'sin_clasificar';
}
export const estados: Record<EstadoPostulacion, string> = {
  preparando: 'Preparando',
  esperando_miembro: 'Te necesita',
  lista: 'Por aprobar',
  enviada: 'Enviada',
  respondieron: 'Respondieron',
  entrevista: 'Entrevista',
  oferta: 'Oferta recibida',
  rechazada: 'Rechazada',
  descartada: 'Descartada',
};
export const elegibilidades = { apta: 'Apta', dudosa: 'Por revisar', no_apta: 'No apta' } as const;
export const puedeAprobar = (estado: EstadoPostulacion) => estado === 'lista';
export const activa = (estado: EstadoPostulacion) => !['rechazada', 'descartada'].includes(estado);
export function proximas(entrevistas: Entrevista[], now = Date.now()) {
  return entrevistas
    .filter((e) => Date.parse(e.cuando) >= now)
    .sort((a, b) => Date.parse(a.cuando) - Date.parse(b.cuando));
}
export function fecha(value: string | null) {
  if (!value || !Number.isFinite(Date.parse(value))) return 'Sin fecha';
  return new Intl.DateTimeFormat('es-CO', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value));
}
export function enlaceSeguro(value: string, localOnly = false): string | null {
  if (!value.trim()) return null;
  try {
    const url = new URL(value, window.location.origin);
    return /^https?:$/.test(url.protocol) && (!localOnly || url.origin === window.location.origin) ? url.href : null;
  } catch {
    return null;
  }
}

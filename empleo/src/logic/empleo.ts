import type { Canal, Entrevista, EstadoPostulacion, Postulacion } from '../api/empleo';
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
// Lo que pide una acción tuya va primero.
export const ordenEstados: EstadoPostulacion[] = [
  'lista',
  'esperando_miembro',
  'entrevista',
  'oferta',
  'respondieron',
  'enviada',
  'preparando',
  'rechazada',
  'descartada',
];
export const elegibilidades = {
  apta: 'Apta',
  dudosa: 'Por revisar',
  sin_leer: 'Sin revisar',
  no_apta: 'No apta',
} as const;
export const gruposOfertas = {
  apta: 'Puedes postular',
  dudosa: 'Por revisar',
  sin_leer: 'El equipo aún no las lee',
  no_apta: 'No aptas',
} as const;
export const estadosOferta: Record<string, string> = {
  nueva: 'Nueva',
  guardada: 'Guardada',
  postulada: 'Postulada',
  descartada: 'Descartada',
};
// Los mismos motivos que el servidor resume en sus avisos (team_backend/ofertas.py, REASONS).
const motivos: Record<string, string> = {
  pide_ciudadania_o_permiso: 'Pide ciudadanía o permiso de trabajo',
  pide_residir_en_el_pais: 'Pide residir en el país',
  no_patrocina_y_lo_exige: 'Exige un permiso que no patrocina',
  pide_autorizacion_de_seguridad: 'Pide autorización de seguridad',
  pide_presencia: 'Pide ir a una oficina o viajar con frecuencia',
  vetada: 'Empresa o sitio que descartaste',
  cerrada: 'LinkedIn ya no la muestra',
  pide_mas_anios: 'Pide más años de experiencia de los que tienes',
  abierta_a_latinoamerica: 'Abierta a Latinoamérica',
  abierta_a_cualquier_pais: 'Abierta a cualquier país',
  contrata_contratistas_fuera: 'Contrata contratistas fuera del país',
  solo_pide_zona_horaria: 'Solo pide zona horaria',
  no_lo_dice: 'No dice quién puede postular',
  sin_senal: 'No dice quién puede postular',
  cualquier_pais: 'Desde cualquier país',
  latinoamerica: 'Nombra Latinoamérica',
  contratista: 'Como contratista',
  remoto_sin_confirmar: 'No confirma que sea remota',
  salario_bajo: 'Paga menos de tu mínimo',
  salario_ideal: 'Paga tu ideal o más',
  por_horas_o_contrato: 'Medio tiempo o por contrato',
  no_remota: 'No es remota',
  no_en_ingles: 'No está en inglés',
};
/** Un motivo en palabras; uno que la app aún no conoce se muestra legible, nunca como código. */
/** Aprobada en un sitio con verificación humana y aún sin intento: el formulario se está llenando o ya espera. */
export const esperaVerificacion = (p: {
  estado: string;
  aprobada_el: string | null;
  intento_el: string | null;
  pide_verificacion: boolean;
}) => p.estado === 'lista' && !!p.aprobada_el && !p.intento_el && p.pide_verificacion;

export function motivo(code: string) {
  const text = motivos[code] ?? code.replaceAll('_', ' ');
  return text.charAt(0).toUpperCase() + text.slice(1);
}
export const canales: Record<Canal, string> = {
  linkedin: 'LinkedIn',
  externa: 'Sitio de la empresa',
  '': 'Canal por confirmar',
};
export const aprobada = (p: Pick<Postulacion, 'estado' | 'aprobada_el'>) =>
  p.estado === 'lista' && Boolean(p.aprobada_el);
export const puedeAprobar = (p: Pick<Postulacion, 'estado' | 'aprobada_el'>) => p.estado === 'lista' && !p.aprobada_el;
/** La etiqueta de estado: una aprobada sigue «lista» en el servidor hasta que se envía. */
export const estadoDe = (p: Pick<Postulacion, 'estado' | 'aprobada_el'>) =>
  aprobada(p) ? 'Aprobada · por enviar' : (estados[p.estado] ?? p.estado);
/** De dónde salió una respuesta, en palabras. */
export function fuente(value: string) {
  if (!value) return 'Sin fuente indicada';
  if (value.startsWith('curriculum:')) return 'Tu currículum';
  if (value.startsWith('regla:')) return 'Regla fija del equipo';
  if (value.startsWith('empleo.')) return 'Dato que confirmaste';
  return value;
}
export function certeza(value: number | null) {
  if (value === null) return 'Sin indicar';
  return value >= 0.8 ? 'Alta' : value >= 0.5 ? 'Media' : 'Baja';
}
export const respuesta = (value: string) => (value === 'true' ? 'Sí' : value === 'false' ? 'No' : value);
export const activa = (estado: EstadoPostulacion) => !['rechazada', 'descartada'].includes(estado);
export function proximas(entrevistas: Entrevista[], now = Date.now()) {
  return entrevistas
    .filter((e) => Date.parse(e.cuando) >= now)
    .sort((a, b) => Date.parse(a.cuando) - Date.parse(b.cuando));
}
export function fecha(value: string | null) {
  if (!value || !Number.isFinite(Date.parse(value))) return 'Sin fecha';
  const parts = new Intl.DateTimeFormat('es-CO', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
  }).format(new Date(value));
  // «mié, 16 dic, 4:11 p. m.»: sin el año ni las mayúsculas espaciadas de algunos motores.
  return parts.replace(/\s?([ap])\.?\s?m\.?$/i, (_, l: string) => ` ${l.toLowerCase()}. m.`);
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

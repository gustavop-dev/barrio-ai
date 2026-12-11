// Rules of the Tu turno card actions: shared with the PWA in compartido/src/logic/turnoCard.ts (which actions ask
// first, what the toast says, and what a swipe does on each card). Only the icons of each type live here.
import type { TurnoCardType } from '@compartido/api/types';
import type { IconName } from '@/components/icons';

export * from '@compartido/logic/turnoCard';

export const TYPE_ICON: Record<TurnoCardType, IconName> = {
  referente: 'personas',
  experimento: 'resultados',
  aviso: 'aviso',
  pregunta: 'pregunta',
  perfil: 'perfil',
  conversacion: 'conversacion',
  mensaje: 'conversacion',
  fecha: 'calendario',
  resumen: 'resultados',
  aprobacion: 'check',
  cambio_estrategia: 'resultados',
};

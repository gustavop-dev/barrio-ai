// «La semana» (Calendario › Semana; docs/plan-estrategia-semanal.md), the lines both apps write the same way: the
// audience signal behind a planned idea, the four-week share and what a day's state means.
import { GASP_LABEL, GASP_TYPES, SIGNAL_LABEL, type AudienceSignalKind, type PlanDay, type WeekPlan } from '../api/estrategia';

/** What a day's state means, when it is not simply «planned». */
export const PLAN_STATE_NOTE: Record<string, string> = {
  discarded: 'Idea descartada: el director decide ese día.',
  capture: 'Una idea tuya ocupa este día.',
  used: 'Ya se preparó el post de este día.',
};

/** «Algo que contaste de un comprador: …», or why the idea has no audience signal. */
export function evidenceLine(day: PlanDay): string | null {
  if (!day.idea) return null;
  if (!day.evidence_ok || !day.audience_evidence) return 'Sin señal de la audiencia todavía: el director la busca ese día.';
  const label = SIGNAL_LABEL[day.audience_evidence.kind as AudienceSignalKind] ?? 'Señal de la audiencia';
  return day.audience_evidence.note ? `${label}: ${day.audience_evidence.note}` : label;
}

/** «Crecimiento 36 % · Autoridad 29 % · Venta 21 % · Personal 14 %» over the four weeks from this one. */
export function monthLine(plan: WeekPlan): string {
  return GASP_TYPES.map((type) => `${GASP_LABEL[type]} ${Math.round(plan.month_share[type]?.pct ?? 0)} %`).join(' · ');
}

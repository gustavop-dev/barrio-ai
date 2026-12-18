// Rules of a Tu turno card and its actions, apart from the views so they can be tested and shared by the native app
// (movil/src/turno/actions.ts re-exports them with its icons) and the PWA (oficina/src/pages/turno/TurnoCardView.tsx):
// the type's label, the title, the two-line summary and whether «Ver más» has more, which actions ask first, the body
// they POST, what the toast says, and what a swipe does on each card.
import type { Question, TurnoAction, TurnoCard, TurnoCardType, TurnoPriority } from '../api/types';
import { APPROVED_MESSAGE, vetoConsequence } from './events';
import { messageText } from './personas';
import { CHANGE_APPROVED, CHANGE_REJECTED, EDIT_CHANGE_TEXT, isChangeEndpoint, REJECT_CHANGE_TEXT, STRATEGY_CHANGE_MAX } from './revisionMensual';
import { extras, longDate } from './turno';

/** The labels of the types the apps know; any other type (a newer backend) reads as «Aviso». */
export const TYPE_LABEL: Record<TurnoCardType, string> = {
  referente: 'Referentes del mes',
  experimento: 'Experimento',
  aviso: 'Aviso',
  pregunta: 'Pregunta',
  perfil: 'Perfil',
  conversacion: 'Conversación',
  mensaje: 'Mensaje sugerido',
  fecha: 'Fecha pedida',
  resumen: 'Resumen semanal',
  aprobacion: 'Aprobación',
  cambio_estrategia: 'Cambio de estrategia',
};

/** Colour of the type label: alerta for urgent notices, info for questions and conversations, hondo for profile tasks
 * and for the decisions that change what the team does (approvals, strategy changes). */
export function typeTone(card: TurnoCard, priority: TurnoPriority | null): 'suave' | 'alerta' | 'hondo' | 'info' {
  if (!priority) return 'suave';
  if (card.type === 'aviso') return priority === 'urgente' ? 'alerta' : 'suave';
  if (card.type === 'perfil' || card.type === 'aprobacion' || card.type === 'cambio_estrategia') return 'hondo';
  return 'info';
}

/** «Comprueba si salió tu comentario» for an uncertain action; the backend's title otherwise. */
const UNCERTAIN_TITLE: Record<string, string> = {
  'INT-03': 'Comprueba si salió tu comentario',
  'INT-04': 'Comprueba si salió tu respuesta',
  'INT-02': 'Comprueba si salió tu reacción',
  'CONT-09': 'Comprueba si salió tu publicación',
  'RED-01': 'Comprueba si se aplicó el seguimiento',
  'RED-02': 'Comprueba si salió tu invitación',
  'RED-04': 'Comprueba si se aceptó la invitación',
};

export function cardTitle(card: TurnoCard): string {
  if (card.question?.question) return card.question.question;
  if (card.attempt && UNCERTAIN_TITLE[card.attempt.capability]) return UNCERTAIN_TITLE[card.attempt.capability]!;
  // The type label already says «Cambio de estrategia»: the change's own title is enough.
  if (card.strategy_change?.title) return card.strategy_change.title;
  return card.title;
}

// ---------------------------------------------------------------- «Temas del equipo» (kind opinion)

/** A topic the team proposes: he answers with his stance, which becomes a post idea instead of a stored fact. */
export const isOpinion = (question: Pick<Question, 'kind'>) => question.kind === 'opinion';

export const OPINION_LABEL = 'Tu opinión';
export const OPINION_PLACEHOLDER = 'Tu postura en dos o tres frases; puede ser una nota de voz.';
export const OPINION_SAVED = 'Guardado. Tu opinión va a la mesa editorial';
export const OPINION_DECLINE_TEXT = 'El tema se cierra y el equipo no te lo vuelve a proponer.';
/** The heading of a question's purpose under «Ver más»: where an opinion's topic came from, what a fact is for. */
export const purposeLabel = (question: Pick<Question, 'kind'>) => (isOpinion(question) ? 'De dónde sale' : 'Para qué');

/** The link to the referent's post or the news item behind an opinion's topic; null for any other question or link. */
export function questionSource(question: Pick<Question, 'kind' | 'proposed_value'>): { url: string; label: string } | null {
  if (!isOpinion(question)) return null;
  const source = (question.proposed_value as { fuente?: Record<string, unknown> } | null)?.fuente;
  const url = typeof source?.url === 'string' ? source.url : '';
  if (!url.startsWith('https://')) return null;
  if (source?.tipo === 'referente') return { url, label: typeof source.autor === 'string' && source.autor ? `Ver el post de ${source.autor}` : 'Ver el post' };
  return { url, label: typeof source?.medio === 'string' && source.medio ? `Ver la noticia en ${source.medio}` : 'Ver la noticia' };
}

/** A notice's text: the LinkedIn permission that expires says when; any other notice, its body. */
export function noticeText(card: TurnoCard): string {
  const extra = extras(card);
  if (card.id === 'linkedin_expiring' && extra.expires_at && typeof extra.days_left === 'number') {
    const days = extra.days_left;
    return `El permiso para publicar caduca el ${longDate(extra.expires_at)} (${days === 1 ? 'queda 1 día' : `quedan ${days} días`}). LinkedIn no deja renovarlo solo.`;
  }
  return card.body ?? '';
}

/** The last message the other person wrote in a conversation card. */
export function lastInbound(card: TurnoCard) {
  return [...(card.conversation?.messages ?? [])].reverse().find((message) => !message.from_me);
}

/**
 * What a collapsed card says under its title (Gustavo, 11/11/2026: «solo el título con una mini descripción»): the text
 * it is about (the message, the comment to approve or check) or its body. Shown in two lines; the rest is under «Ver más».
 */
export function cardSummary(card: TurnoCard): string {
  if (card.conversation) {
    const last = lastInbound(card);
    return last ? `“${messageText(last)}”` : (card.body ?? '');
  }
  if (card.message) return `“${card.message.text}”`;
  if (card.day_request) return card.body ?? '';
  if (card.attempt?.text) return `“${card.attempt.text}”`;
  if (card.approval?.text) return `“${card.approval.text}”`;
  if (card.strategy_change?.proposal) return `“${card.strategy_change.proposal}”`;
  if (card.question) return card.question.purpose || card.body || '';
  return noticeText(card);
}

/** About two lines of body text on a phone: a shorter summary is already the whole text. */
export const SUMMARY_FITS = 90;

/**
 * Whether «Ver más» shows something the collapsed card does not: the details of a referent decision, a check, a
 * conversation or an approval, or a summary too long for two lines. The profile proposal has its own «Abrir».
 */
export function hasDetails(card: TurnoCard): boolean {
  if (card.profile_id) return cardSummary(card).length > SUMMARY_FITS;
  if (card.referent_change || card.referent_experiment || card.attempt || card.conversation || card.message || card.approval || card.day_request) return true;
  if (card.strategy_change) return true;
  if (card.question && questionSource(card.question)) return true; // the link to the post or the news item
  return cardSummary(card).length > SUMMARY_FITS;
}

export const isMachineResume = (action: TurnoAction) => action.endpoint === '/api/v1/operador/control' && action.body?.paused === false;
export const isResolve = (action: TurnoAction) => Boolean(action.endpoint?.endsWith('/resolve'));
export const isConversationClose = (action: TurnoAction) => Boolean(action.endpoint?.startsWith('/api/v1/conversaciones/') && action.endpoint.endsWith('/cerrar'));
/** «Hecho, le escribí» / «No escribirle» on a suggested message (INT-04): the team never sends it. */
export const isMessageClose = (action: TurnoAction) => Boolean(action.endpoint?.startsWith('/api/v1/respuestas/') && action.endpoint.endsWith('/mensaje'));
/** «Al primer día libre» / «Descartarla» on a date he asked for that cannot be kept. */
export const isDayDecision = (action: TurnoAction) => Boolean(action.endpoint?.startsWith('/api/v1/capturas/') && action.endpoint.endsWith('/fecha'));
export const isApprove = (action: TurnoAction) => Boolean(action.endpoint?.startsWith('/api/v1/operador/actions/') && action.endpoint.endsWith('/approve'));
export const isReject = (action: TurnoAction) => Boolean(action.endpoint?.startsWith('/api/v1/operador/actions/') && action.endpoint.endsWith('/reject'));
/** «Aprobar» / «Editar y aprobar» and «Rechazar» of a strategy change of the monthly review. */
export const isChangeApprove = (action: TurnoAction) =>
  isChangeEndpoint(action.endpoint, 'aprobar') || isChangeEndpoint(action.endpoint, 'editar');
export const isChangeReject = (action: TurnoAction) => isChangeEndpoint(action.endpoint, 'rechazar');

export function successMessage(action: TurnoAction): string {
  if (isChangeApprove(action)) return CHANGE_APPROVED;
  if (isChangeReject(action)) return CHANGE_REJECTED;
  if (isResolve(action)) return action.body?.outcome === 'failed' ? 'Anotado: no se aplicó' : 'Anotado: se aplicó';
  if (isConversationClose(action)) return action.body?.how === 'no_responder' ? 'Anotado: no responderás' : 'Anotado: respondiste';
  if (isMessageClose(action)) return action.body?.how === 'no' ? 'Anotado: no le escribirás' : 'Anotado: le escribiste';
  if (isDayDecision(action)) return action.body?.decision === 'descartar' ? 'Idea descartada' : 'Va al primer día libre';
  if (isApprove(action)) return APPROVED_MESSAGE;
  if (isReject(action)) return 'Vetada';
  if (isMachineResume(action)) return 'Máquina reanudada';
  if (action.endpoint?.endsWith('/pause') && action.body?.paused === false) return 'Cuenta reanudada';
  if (action.endpoint?.startsWith('/api/v1/resultados/resumen-semanal/') && action.endpoint.endsWith('/descartar')) return 'Resumen descartado';
  return 'Hecho';
}

export interface ModalSpec {
  title: string;
  text: string | null;
  note: 'required' | 'optional';
  noteLabel: string;
  placeholder?: string;
  /** The field's text when it opens (an `editable` action starts from its value). */
  initial?: string;
  /** Characters the field allows, with a counter. */
  max?: number;
  /** The sheet's button, when it is not the action's label. */
  confirmLabel?: string;
}

/** Which actions ask first: an `editable` text, a required note (uncertain actions, «Vetar» and any `note_required`) or
 * an optional one. `card` gives «Vetar» its consequence (a network action discards the person for good). */
export function modalFor(action: TurnoAction, card?: TurnoCard): ModalSpec | null {
  if (action.editable) {
    const change = isChangeApprove(action);
    return {
      title: action.label,
      text: change ? EDIT_CHANGE_TEXT : null,
      note: 'required',
      noteLabel: change ? 'Texto del cambio' : 'Texto',
      initial: action.editable.value ?? '',
      max: action.editable.max_length ?? (change ? STRATEGY_CHANGE_MAX : undefined),
      confirmLabel: change ? 'Aprobar' : undefined,
    };
  }
  if (isReject(action)) {
    const approval = card?.approval;
    return {
      title: approval?.piece_id ? 'Vetar la pieza' : 'Vetar la acción',
      text: vetoConsequence(approval?.piece_id ? { actionId: approval.proposal_id, kind: 'pieza' } : { actionId: approval?.proposal_id ?? '', kind: 'accion', network: approval?.network, person: approval?.target?.name }),
      note: 'required',
      noteLabel: 'Nota',
      placeholder: 'Por qué no debe salir',
    };
  }
  if (isResolve(action) && action.note_required) {
    const applied = action.body?.outcome !== 'failed';
    return {
      title: applied ? 'Confirmar que se aplicó' : 'Confirmar que no se aplicó',
      text: applied ? 'La acción queda como hecha en LinkedIn.' : 'La acción queda como no aplicada.',
      note: 'required',
      noteLabel: 'Qué comprobaste',
      placeholder: applied ? 'Por ejemplo: el comentario aparece en el post.' : 'Por ejemplo: no aparece en el post ni en mi actividad.',
    };
  }
  if (action.note_required) return { title: action.label, text: null, note: 'required', noteLabel: 'Nota' };
  if (action.note_optional) {
    return {
      title: isChangeReject(action) ? 'Rechazar el cambio' : action.label,
      text: isConversationClose(action)
        ? 'La tarjeta sale de la Bandeja hasta que te vuelva a escribir. Nadie le responde por ti.'
        : isMessageClose(action)
          ? 'La tarjeta sale de la Bandeja. Nadie le escribe por ti.'
          : isChangeReject(action)
            ? REJECT_CHANGE_TEXT
            : null,
      note: 'optional',
      noteLabel: 'Motivo',
    };
  }
  if (isMachineResume(action)) {
    return { title: 'Reanudar la máquina', text: 'El equipo vuelve a trabajar dentro de la ventana horaria y los topes.', note: 'optional', noteLabel: 'Motivo' };
  }
  return null;
}

/** The body to POST: an `editable` action sends the text as its `field` («Editar y aprobar»: `{text}`), the machine
 * takes its optional reason as `reason`, the rest as `note`. */
export function withNote(action: TurnoAction, note: string): { action: TurnoAction; note?: string } {
  if (action.editable) return { action: { ...action, body: { ...action.body, [action.editable.field]: note } } };
  if (isMachineResume(action)) return { action: { ...action, body: { ...action.body, ...(note ? { reason: note } : {}) } } };
  return note ? { action, note } : { action };
}

/** The primary action first, then the rest in order: first and second are buttons, the rest ghost links. */
export function orderedActions(actions: readonly TurnoAction[]): TurnoAction[] {
  if (!actions.length) return [];
  const primaryIndex = Math.max(
    0,
    actions.findIndex((action) => action.primary),
  );
  return [actions[primaryIndex]!, ...actions.filter((_, index) => index !== primaryIndex)];
}

// ---------------------------------------------------------------- swipe

/** What a committed swipe does. `run` POSTs the action (or opens its modal first); `postpone` is «Más tarde». */
export type SwipeIntent = { kind: 'run'; action: TurnoAction; label: string } | { kind: 'postpone'; questionId: string; label: string };

export interface SwipeIntents {
  /** Swipe right: the card's primary action («done»). */
  right: SwipeIntent | null;
  /** Swipe left: «Más tarde» (questions; the other cards have no postpone in the API). */
  left: SwipeIntent | null;
}

/**
 * Right runs the card's first request action, the primary one when it is a request (links and the
 * opportunity form are left to their buttons): «Hecho, respondí» on a conversation, «Sí, se aplicó»
 * (with its note) on an uncertain action. Left postpones a question 3 days. Expired cards and
 * questions have no «done» swipe: a question needs its answer typed.
 */
export function swipeIntents(card: TurnoCard, expired = false): SwipeIntents {
  if (expired) return { right: null, left: null };
  if (card.question) {
    return { right: null, left: card.question.state === 'open' || !card.question.state ? { kind: 'postpone', questionId: card.question.id, label: 'Más tarde' } : null };
  }
  // A second post that day is a decision he takes with a tap on its button, never with a swipe; so is a strategy
  // change, which rewrites the orientation every agent reads.
  if (card.day_request || card.strategy_change || card.type === 'cambio_estrategia') return { right: null, left: null };
  const runnable = orderedActions(card.actions ?? []).find((action) => action.endpoint && !action.href && !action.opportunity) ?? null;
  return { right: runnable ? { kind: 'run', action: runnable, label: runnable.label } : null, left: null };
}

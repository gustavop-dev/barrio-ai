// A Tu turno card: type, priority, deadline, who asks, title, what it rests on, actions and «Creada hace X». The rules
// (labels, summary, which actions ask first, what they POST, the toasts, the swipes) are shared with the app in
// compartido/src/logic/turnoCard.ts.
//
// On the phone (as in the app, Gustavo 11/11/2026) a card says what it is about in a title of up to three lines and a
// two-line summary; what it rests on is one «Ver más» away, and its buttons stay in view. A finger swipes it: right
// runs its primary action, left is «Más tarde» on a question. On the desktop everything is open.
// Once the backend confirms, the button that resolved it turns into a check and the card leaves (exits.ts).
import { useEffect, useId, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { usePostponePregunta, useTurnoAction } from '../../api/hooks';
import type { TurnoAction, TurnoCard, TurnoOpportunity, TurnoPriority } from '../../api/types';
import { turnoAnchor } from '../../components/Layout';
import { IconAviso, IconCalendario, IconCheck, IconChevronDown, IconConversacion, IconPerfil, IconPregunta, IconResultados } from '../../components/icons';
import { AgentPortrait, Avatar, Badge, Button, ButtonLink, ConfirmModal, CopyButton, ErrorRetry, ExternalLink, isHttps, LabelChip, useToast } from '../../components/ui';
import { CONTACT_MODALITY_LABEL, CONTACT_ROLE_LABEL, labelOf } from '../../lib/format';
import { PHONE_LAYOUT, useMedia } from '../../lib/media';
import { APPROVE_HINT, evidenceLines, metricName } from '../../../../compartido/src/logic/revisionMensual';
import {
  cardSummary,
  cardTitle,
  hasDetails,
  lastInbound,
  modalFor,
  noticeText,
  orderedActions,
  purposeLabel,
  questionSource,
  successMessage,
  swipeIntents,
  TYPE_LABEL,
  typeTone,
  withNote,
  type SwipeIntent,
} from '../../../../compartido/src/logic/turnoCard';
import { messageText } from '../personas/ConversationBlock';
import { OportunidadForm } from '../personas/OportunidadForm';
import { DoneButton } from './DoneButton';
import { buttonKey, useTurnoExitsApi, type CardExit } from './exits';
import { approvalNoteLabel, clock, createdText, dayAndTime, deadlineInfo, extras, longDate, PRIORITY_LABEL, PROVISIONAL_VOICE_LABEL, provisionalVoice } from './model';
import { OpportunitySheet } from './OpportunitySheet';
import { ProfileProposal } from './ProfileProposal';
import { QuestionForm } from './QuestionForm';
import { ReferentDecision, ReferentDetails } from './ReferentDecision';
import type { SwipeSide } from './swipe';
import { SwipeableCard } from './SwipeableCard';
import type { ObserveCard } from './useSeenCards';

const TYPE_ICON: Record<TurnoCard['type'], typeof IconAviso> = {
  referente: IconAviso,
  experimento: IconAviso,
  aviso: IconAviso,
  pregunta: IconPregunta,
  perfil: IconPerfil,
  conversacion: IconConversacion,
  mensaje: IconConversacion,
  fecha: IconCalendario,
  resumen: IconResultados,
  aprobacion: IconCheck,
  cambio_estrategia: IconResultados,
};

/** A view of the office («/resultados#resumen»): navigates inside the app. API routes (the LinkedIn OAuth start) stay full navigations. */
const isInApp = (href: string) => href.startsWith('/') && !href.startsWith('//') && !href.startsWith('/api/');

// ---------------------------------------------------------------- actions

/** Runs card actions: the POST (with its modal when it needs one), the toast and the exit. Shared by the buttons and the swipe. */
function useActionRunner(card: TurnoCard) {
  const toast = useToast();
  const run = useTurnoAction();
  const exits = useTurnoExitsApi();
  const [asking, setAsking] = useState<TurnoAction | null>(null);
  const [running, setRunning] = useState<TurnoAction | null>(null);

  /** Resolves true when the card leaves the list. `flown`: a swipe already took it off screen (no check in the button). */
  const execute = async (action: TurnoAction, note = '', flown = false): Promise<boolean> => {
    setRunning(action);
    exits.begin(card.id);
    try {
      await run.mutateAsync(withNote(action, note));
      setAsking(null);
      toast.show(successMessage(action));
      // An adjustment, or an experiment that still needs its other approval: the card stays.
      if (action.body?.decision === 'adjust' || (card.referent_experiment && action.body?.decision === 'approve')) {
        exits.cancel(card.id);
        return false;
      }
      return exits.resolve(card.id, { kind: 'done', lead: flown ? 'flown' : 'check', by: buttonKey.action(action.label) });
    } catch {
      // Shown in the modal, or under the buttons.
      exits.cancel(card.id);
      return false;
    } finally {
      setRunning(null);
    }
  };

  /** Tap or swipe: ask first when the action needs a note, a text or a confirmation. */
  const start = async (action: TurnoAction, flown = false): Promise<boolean> => {
    run.reset();
    if (modalFor(action, card)) {
      setAsking(action);
      return false;
    }
    return execute(action, '', flown);
  };

  return { run, asking, setAsking, running, execute, start };
}

type Runner = ReturnType<typeof useActionRunner>;

interface CardActionsProps {
  card: TurnoCard;
  runner: Runner;
  onOpportunity: (prefill: TurnoOpportunity) => void;
  /** The button that resolved the card (`buttonKey`): it shows the check. */
  resolvedBy: string | null;
}

/** The card's actions: POSTs (with their modal when they need one), in-app links and full navigations. */
function CardActions({ card, runner, onOpportunity, resolvedBy }: CardActionsProps) {
  const ordered = orderedActions(card.actions ?? []);
  if (!ordered.length) return null;
  const [first, second, ...rest] = ordered;

  const render = (action: TurnoAction, variant: 'primary' | 'secondary' | 'ghost') => {
    const block = variant !== 'ghost';
    if (resolvedBy === buttonKey.action(action.label)) return <DoneButton key={action.label} label={action.label} block={block} />;
    if (action.opportunity) {
      const prefill = action.opportunity;
      return (
        <Button key={action.label} variant={variant} block={block} onClick={() => onOpportunity(prefill)}>
          {action.label}
        </Button>
      );
    }
    if (action.href && isInApp(action.href)) {
      return (
        <ButtonLink key={action.label} to={action.href} variant={variant} block={block}>
          {action.label}
        </ButtonLink>
      );
    }
    if (action.href) {
      const external = isHttps(action.href);
      return (
        <ButtonLink key={action.label} href={action.href} variant={variant} block={block} {...(external ? { target: '_blank', rel: 'noopener noreferrer' } : {})}>
          {action.label}
        </ButtonLink>
      );
    }
    const spec = modalFor(action, card);
    return (
      <Button
        key={action.label}
        variant={variant}
        block={block}
        disabled={runner.run.isPending}
        loading={runner.running === action && !spec}
        onClick={() => void runner.start(action)}
      >
        {action.label}
      </Button>
    );
  };

  return (
    <div className="turno-actions">
      {first ? render(first, first.primary ? 'primary' : 'secondary') : null}
      {second ? render(second, 'secondary') : null}
      {rest.length ? <div className="turno-ghosts">{rest.map((action) => render(action, 'ghost'))}</div> : null}
      {!runner.asking ? <ErrorRetry error={runner.run.error} /> : null}
    </div>
  );
}

// ---------------------------------------------------------------- details

function Quote({ children }: { children: string }) {
  return <blockquote className="quote">“{children}”</blockquote>;
}

function attemptWhere(card: TurnoCard): string {
  const target = card.attempt?.target;
  return !target ? '' : target.kind === 'post' ? ` en el post de ${target.name}` : target.kind === 'own' ? ' en tu perfil' : target.name ? ` · ${target.name}` : '';
}

/** «Ver en LinkedIn» of a check: what Gustavo needs to resolve it, so it stays in view. */
function AttemptLink({ card }: { card: TurnoCard }) {
  return <ExternalLink href={card.attempt?.url ?? card.attempt?.target?.url}>Ver en LinkedIn</ExternalLink>;
}

/** What an uncertain action tried: kind, target and time, the text or reaction. */
function AttemptDetails({ card }: { card: TurnoCard }) {
  const attempt = card.attempt!;
  const when = dayAndTime(attempt.at);
  return (
    <div className="turno-block wide">
      <p className="turno-meta">
        {attempt.label}
        {attemptWhere(card)}
        {when ? ` · ${when}` : ''}
      </p>
      {attempt.text ? <Quote>{attempt.text}</Quote> : null}
      {attempt.reaction ? <p className="turno-body">Reacción: {attempt.reaction}</p> : null}
      {card.body ? <p className="turno-body">{card.body}</p> : null}
    </div>
  );
}

/** What an approval card asks for: the action and its target, the exact text when there is one, and why the team proposes it. */
function ApprovalDetails({ card }: { card: TurnoCard }) {
  const approval = card.approval!;
  const target = approval.target;
  const where = !target ? '' : target.kind === 'post' ? ` en el post de ${target.name}` : target.kind === 'own' ? '' : target.name ? ` · ${target.name}` : '';
  return (
    <div className="turno-block wide" data-testid={`approval-details-${approval.proposal_id}`}>
      <p className="turno-meta">
        {approval.label}
        {where}
      </p>
      {target?.kind === 'person' && target.headline ? <p className="turno-body suave">{target.headline}</p> : null}
      {approval.text ? <Quote>{approval.text}</Quote> : null}
      {approval.reaction ? <p className="turno-body">Reacción: {approval.reaction}</p> : null}
      {approval.note ? (
        <div className="turno-block" data-testid="approval-note">
          <p className="turno-label">{approvalNoteLabel(approval)}</p>
          <Quote>{approval.note}</Quote>
        </div>
      ) : null}
      {card.body ? (
        <div className="turno-block">
          <p className="turno-label">Por qué</p>
          <p className="turno-body">{card.body}</p>
        </div>
      ) : null}
      <p className="turno-meta">Si no la apruebas, no sale.</p>
    </div>
  );
}

/** A change proposed by the monthly review: the review it comes from, why, the figure behind it and what it is compared
 * with, what should improve and how it will be measured. «Ver la revisión» opens the whole report in Resultados. */
function StrategyDetails({ card }: { card: TurnoCard }) {
  const change = card.strategy_change!;
  const evidence = evidenceLines(change);
  const metric = metricName(change);
  return (
    <div className="turno-block wide" data-testid={`strategy-details-${change.id}`}>
      {card.review?.label ? (
        <p className="turno-meta">
          {card.review.label}
          {card.review.partial ? ' · parcial' : ''}
        </p>
      ) : null}
      {change.proposal ? <Quote>{change.proposal}</Quote> : null}
      {change.reason ? (
        <div className="turno-block">
          <p className="turno-label">Por qué</p>
          <p className="turno-body">{change.reason}</p>
        </div>
      ) : null}
      {evidence.length ? (
        <div className="turno-block">
          <p className="turno-label">En qué se basa</p>
          {evidence.map((line, index) => (
            <div key={index}>
              {line.cifra ? <p className="turno-detail">{`Dato: ${line.cifra}`}</p> : null}
              {line.comparado ? <p className="turno-meta">{`Comparado con: ${line.comparado}`}</p> : null}
            </div>
          ))}
        </div>
      ) : null}
      {change.expected ? (
        <div className="turno-block">
          <p className="turno-label">Qué se espera</p>
          <p className="turno-body">{change.expected}</p>
        </div>
      ) : null}
      {metric ? <p className="turno-meta">{`Se medirá con: ${metric}`}</p> : null}
      <p className="turno-meta">{APPROVE_HINT}</p>
    </div>
  );
}

/** «Detenida por qa · 10 nov, 09:12»: a one-line status, in view like the deadline. */
function NoticeMeta({ card }: { card: TurnoCard }) {
  const extra = extras(card);
  if (card.id !== 'machine_paused' || !(extra.stopped_by || card.created_at)) return null;
  return (
    <p className="turno-meta">
      Detenida{extra.stopped_by ? ` por ${extra.stopped_by}` : ''}
      {card.created_at ? ` · ${dayAndTime(card.created_at)}` : ''}
    </p>
  );
}

/** C2 «Conversación que te toca»: who wrote, why it matters (the team's read), the latest message, and a reminder that
 * Gustavo answers on LinkedIn himself. */
function ConversationDetails({ card }: { card: TurnoCard }) {
  const conversation = card.conversation!;
  const person = conversation.person;
  const name = person?.display_name || conversation.attendee_name || 'Esta persona';
  const last = lastInbound(card);
  const when = dayAndTime(last?.at);
  return (
    <>
      <div className="turno-person">
        <Avatar name={name} size={40} />
        <div className="turno-person-text">
          {person ? <Link to={`/personas/${person.id}`}>{name}</Link> : <p className="turno-body">{name}</p>}
          {person?.headline ? <p className="turno-meta">{person.headline}</p> : null}
          {person?.role || person?.modality ? (
            <span className="turno-chips">
              {person.role ? <LabelChip tone="info">{labelOf(CONTACT_ROLE_LABEL, person.role)}</LabelChip> : null}
              {person.modality ? <LabelChip tone="muted">{labelOf(CONTACT_MODALITY_LABEL, person.modality)}</LabelChip> : null}
            </span>
          ) : null}
        </div>
      </div>
      {card.body ? (
        <div className="turno-block">
          <p className="turno-label">Por qué importa</p>
          <p className="turno-body">{card.body}</p>
        </div>
      ) : null}
      {last ? (
        <div className="turno-block">
          <p className="turno-label">Último mensaje{when ? ` · ${when}` : ''}</p>
          <Quote>{messageText(last)}</Quote>
        </div>
      ) : null}
      <p className="turno-meta">La app nunca envía mensajes: respondes tú en LinkedIn.</p>
    </>
  );
}

const PAIR_LABELS = ['Mensaje 1 de 2 · el saludo', 'Mensaje 2 de 2 · la pregunta'];

/** «Mensaje sugerido»: someone who conversed with the team on his post is now a connection. The team drafts a first
 * private message; Gustavo copies it and sends it himself from LinkedIn. */
function MessageDetails({ card }: { card: TurnoCard }) {
  const message = card.message!;
  const person = message.person;
  // The soft first contact is two messages sent one after the other: each one with its own copy button.
  const pair = message.texts && message.texts.length > 1 ? message.texts : null;
  return (
    <>
      <div className="turno-person">
        <Avatar name={person.display_name} size={40} />
        <div className="turno-person-text">
          <Link to={`/personas/${person.id}`}>{person.display_name}</Link>
          {person.headline ? <p className="turno-meta">{person.headline}</p> : null}
          {person.role ? (
            <span className="turno-chips">
              <LabelChip tone="info">{labelOf(CONTACT_ROLE_LABEL, person.role)}</LabelChip>
            </span>
          ) : null}
        </div>
      </div>
      <div className="turno-block">
        <p className="turno-label">{message.comment_label || 'Lo que comentó en tu post'}</p>
        <Quote>{message.comment}</Quote>
      </div>
      {message.reply ? (
        <div className="turno-block">
          <p className="turno-label">{message.reply_label || 'Lo que le respondió el equipo'}</p>
          <Quote>{message.reply}</Quote>
        </div>
      ) : null}
      {pair ? (
        pair.map((text, index) => (
          <div className="turno-block" key={index}>
            <p className="turno-label">{PAIR_LABELS[index] ?? `Mensaje ${index + 1} de ${pair.length}`}</p>
            <p className="turno-body" data-testid={`suggested-message-${index + 1}`}>
              {text}
            </p>
            <CopyButton text={text} data-testid={`copy-suggested-message-${index + 1}`} />
          </div>
        ))
      ) : (
        <div className="turno-block">
          <p className="turno-label">{message.text_label || 'Mensaje sugerido'}</p>
          <p className="turno-body" data-testid="suggested-message">
            {message.text}
          </p>
          <CopyButton text={message.text} data-testid="copy-suggested-message" />
        </div>
      )}
      {message.auto ? (
        // The team sends this pair itself (BUYER_SOFT_AUTO_SEND_ENABLED): when, or what happened with the send.
        <p className="turno-meta" data-testid="auto-send">
          {message.auto.text}
        </p>
      ) : (
        <p className="turno-meta">
          {pair
            ? 'La app nunca envía mensajes: envías los dos tú desde LinkedIn, uno después del otro.'
            : 'La app nunca envía mensajes: lo envías tú desde LinkedIn.'}
        </p>
      )}
    </>
  );
}

/** «No puedo publicarlo cuando pediste» (14/11/2026): a date he asks for is an order; only one that cannot be kept asks
 * him, at once. Why, what he asked for, and his idea, which waits for his answer. */
function DayRequestDetails({ card }: { card: TurnoCard }) {
  const request = card.day_request!;
  const piece = request.piece;
  return (
    <>
      {request.problem_label ? (
        <div className="turno-block">
          <p className="turno-label">Por qué no</p>
          <p className="turno-body" data-testid="day-request-problem">
            {request.problem_label}
          </p>
        </div>
      ) : null}
      {request.evidence || request.asked_at ? (
        <div className="turno-block">
          <p className="turno-label">Lo que pediste</p>
          {request.evidence ? <Quote>{request.evidence}</Quote> : null}
          {request.asked_at ? <p className="turno-meta">{`${longDate(request.asked_at)}, ${clock(request.asked_at)}`}</p> : null}
        </div>
      ) : null}
      {request.idea ? (
        <div className="turno-block">
          <p className="turno-label">Tu idea, mientras decides</p>
          <p className="turno-body" data-testid="day-request-idea">
            {request.idea}
          </p>
        </div>
      ) : null}
      {piece ? (
        <div className="turno-block" data-testid="day-request-piece">
          <Link to={`/calendario/pieza/${piece.id}`}>{piece.thesis}</Link>
          <p className="turno-meta">{`${longDate(piece.scheduled_for)}, ${clock(piece.scheduled_for)}`}</p>
        </div>
      ) : null}
      <p className="turno-meta">Una fecha que se puede cumplir nunca se pregunta: sale ese día a esa hora, además del post diario.</p>
    </>
  );
}

/** Everything a card rests on: under «Ver más» on the phone, always open on the desktop. */
function CardDetails({ card }: { card: TurnoCard }) {
  if (card.referent_change || card.referent_experiment) return <ReferentDetails card={card} />;
  if (card.question) {
    const purpose = card.question.purpose || card.body;
    const source = questionSource(card.question);
    return purpose || source ? (
      <div className="turno-block">
        <p className="turno-label">{purposeLabel(card.question)}</p>
        {purpose ? <p className="turno-body suave">{purpose}</p> : null}
        {source ? <ExternalLink href={source.url}>{source.label}</ExternalLink> : null}
      </div>
    ) : null;
  }
  if (card.attempt) return <AttemptDetails card={card} />;
  if (card.conversation) return <ConversationDetails card={card} />;
  if (card.message) return <MessageDetails card={card} />;
  if (card.day_request) return <DayRequestDetails card={card} />;
  if (card.approval) return <ApprovalDetails card={card} />;
  if (card.strategy_change) return <StrategyDetails card={card} />;
  const text = noticeText(card);
  return text ? <p className="turno-body">{text}</p> : null;
}

// ---------------------------------------------------------------- card

export interface TurnoCardViewProps {
  card: TurnoCard;
  /** null for an expired card (neutral tone, no swipe). */
  priority: TurnoPriority | null;
  /** Shows «NUEVA». */
  isNew?: boolean;
  /** Reports the card as seen once it is on screen (only while it is new). */
  observe?: ObserveCard;
  /** The card is on its way out (exits.ts). */
  exit?: CardExit;
}

/** A Tu turno card: type, priority, deadline, who asks, title, details by type, actions and «Creada hace X». */
export function TurnoCardView({ card, priority, isNew = false, observe, exit }: TurnoCardViewProps) {
  const ref = useRef<HTMLElement>(null);
  const titleId = useId();
  const detailsId = useId();
  const toast = useToast();
  const runner = useActionRunner(card);
  const exits = useTurnoExitsApi();
  const postpone = usePostponePregunta();
  const phone = useMedia(PHONE_LAYOUT);
  const [open, setOpen] = useState(false);
  const [opportunity, setOpportunity] = useState<TurnoOpportunity | null>(null);
  useEffect(() => {
    if (!observe || !isNew) return;
    return observe(card.id, ref.current);
  }, [observe, isNew, card.id]);

  const expired = priority === null;
  const deadline = expired ? null : deadlineInfo(card);
  const created = createdText(card.created_at);
  const Icon = TYPE_ICON[card.type] ?? IconAviso;
  const intents = swipeIntents(card, expired);
  const summary = cardSummary(card);
  const collapsed = phone && !open;
  const more = phone && hasDetails(card);
  // Once the backend confirms, the resolving button holds a check and the card turns 0ff1ce-claro.
  const resolvedBy = exit && exit.phase !== 'acting' && exit.lead === 'check' ? (exit.by ?? null) : null;

  /** A committed swipe: the primary action, or «Más tarde» on a question. True when the card leaves. */
  const swipe = async (side: SwipeSide): Promise<boolean> => {
    const intent: SwipeIntent | null = side === 'right' ? intents.right : intents.left;
    if (!intent) return false;
    // A button of this card already sent its action and waits for the answer: the swipe does not send another.
    if (runner.run.isPending || postpone.isPending) return false;
    if (intent.kind === 'run') return runner.start(intent.action, true);
    exits.begin(card.id);
    try {
      const result = await postpone.mutateAsync(intent.questionId);
      const back = longDate(result?.postponed_until);
      toast.show(back ? `Pospuesta. Vuelve el ${back}` : 'Pospuesta 3 días');
      return exits.resolve(card.id, { kind: 'later', lead: 'flown' });
    } catch (error) {
      exits.cancel(card.id);
      toast.show(error instanceof Error ? error.message : 'No se pudo posponer', { tone: 'error' });
      return false;
    }
  };

  const spec = runner.asking ? modalFor(runner.asking, card) : null;
  const classes = ['card', 'turno-card', priority === 'urgente' ? 'tone-bad' : '', resolvedBy ? 'resolved' : ''].filter(Boolean).join(' ');

  return (
    <>
      <SwipeableCard enabled={phone && !expired} rightLabel={intents.right?.label ?? null} leftLabel={intents.left?.label ?? null} onSwipe={swipe}>
        <article ref={ref} id={turnoAnchor(card.id)} className={classes} aria-labelledby={titleId}>
          <div className="turno-head">
            <p className="turno-type" data-tone={typeTone(card, priority)}>
              <Icon size={18} />
              {TYPE_LABEL[card.type] ?? 'Aviso'}
            </p>
            <span className="turno-badges">
              {isNew ? <Badge tone="ok">Nueva</Badge> : null}
              {priority === 'urgente' ? (
                <Badge tone="bad" solid>
                  {PRIORITY_LABEL.urgente}
                </Badge>
              ) : null}
              {priority === 'importante' ? <Badge tone="warn">{PRIORITY_LABEL.importante}</Badge> : null}
              {priority === 'cuando_puedas' ? <Badge tone="info">{PRIORITY_LABEL.cuando_puedas}</Badge> : null}
              {expired ? <Badge tone="muted">Caducada</Badge> : null}
              {provisionalVoice(card) ? <Badge tone="info">{PROVISIONAL_VOICE_LABEL}</Badge> : null}
            </span>
          </div>
          {deadline ? <p className={deadline.soon ? 'turno-deadline soon' : 'turno-deadline'}>{deadline.text}</p> : null}
          {expired ? <p className="turno-meta">Ya no es urgente, pero sigue siendo útil.</p> : null}
          <AgentPortrait role={card.agent} showName name={card.agent_label} />
          <h3 className={collapsed ? 'turno-title turno-clamp-3' : 'turno-title'} id={titleId}>
            {cardTitle(card)}
          </h3>
          <NoticeMeta card={card} />
          {collapsed ? (
            summary ? (
              <p className="turno-body suave turno-clamp-2" data-testid={`turno-summary-${card.id}`}>
                {summary}
              </p>
            ) : null
          ) : (
            <div className="turno-details" id={detailsId}>
              <CardDetails card={card} />
            </div>
          )}
          {more ? (
            <button
              type="button"
              className="turno-more"
              aria-expanded={open}
              aria-controls={open ? detailsId : undefined}
              data-testid={`turno-more-${card.id}`}
              onClick={() => setOpen((value) => !value)}
            >
              {open ? 'Ver menos' : 'Ver más'}
              <IconChevronDown size={16} />
            </button>
          ) : null}
          {card.attempt ? <AttemptLink card={card} /> : null}
          {card.profile_id ? <ProfileProposal id={card.profile_id} /> : null}
          {card.referent_change || card.referent_experiment ? <ReferentDecision card={card} /> : null}
          {card.question ? (
            <QuestionForm question={card.question} cardId={card.id} resolved={resolvedBy === buttonKey.answer} />
          ) : (
            <CardActions card={card} runner={runner} onOpportunity={setOpportunity} resolvedBy={resolvedBy} />
          )}
          {created ? <p className="card-footer">{created}</p> : null}
        </article>
      </SwipeableCard>
      {runner.asking && spec ? (
        <ConfirmModal
          title={spec.title}
          confirmLabel={spec.confirmLabel ?? runner.asking.label}
          note={spec.note}
          noteLabel={spec.noteLabel}
          notePlaceholder={spec.placeholder}
          initialNote={spec.initial}
          noteMax={spec.max}
          busy={runner.run.isPending}
          error={runner.run.error}
          onConfirm={(note) => void runner.execute(runner.asking!, note)}
          onClose={() => {
            runner.run.reset();
            runner.setAsking(null);
          }}
        >
          {spec.text ? <p>{spec.text}</p> : null}
        </ConfirmModal>
      ) : null}
      {opportunity ? (
        phone ? (
          <OpportunitySheet prefill={opportunity} onClose={() => setOpportunity(null)} />
        ) : (
          <OportunidadForm
            person={{ id: opportunity.contact, display_name: opportunity.display_name, headline: opportunity.headline, modality: opportunity.modality }}
            defaults={{ channel: opportunity.channel, notes: opportunity.notes }}
            onClose={() => setOpportunity(null)}
          />
        )
      ) : null}
    </>
  );
}

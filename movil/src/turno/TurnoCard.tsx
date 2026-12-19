import { ProfileProposal } from './ProfileProposal';
import { ReferentDecision, ReferentDetails } from './ReferentDecision';
// A Tu turno card (the PWA's TurnoCardView): type, priority, deadline, who asks, title and a two-line summary («Ver más»
// opens the rest), actions and «Creada hace X», inside a SwipeableCard (right: the primary action; left: «Más tarde»).
// MovTuTurno: once the backend confirms, the button that resolved it turns into a check and the card
// goes 0ff1ce-claro, then it leaves the list (exits.ts runs the steps; a swipe skips the check).
import { usePostponePregunta, useTurnoAction } from '@compartido/api/hooks';
import type { TurnoAction, TurnoCard as TurnoCardData, TurnoOpportunity, TurnoPriority } from '@compartido/api/types';
import { CONTACT_MODALITY_LABEL, CONTACT_ROLE_LABEL, labelOf } from '@compartido/logic/format';
import { messageText } from '@compartido/logic/personas';
import { APPROVE_HINT, evidenceLines, metricName } from '@compartido/logic/revisionMensual';
import { purposeLabel, questionSource } from '@compartido/logic/turnoCard';
import { approvalNoteLabel, clock, createdText, dayAndTime, deadlineInfo, extras, longDate, PRIORITY_LABEL, PROVISIONAL_VOICE_LABEL, provisionalVoice } from '@compartido/logic/turno';
import { router } from 'expo-router';
import { useState } from 'react';
import { Linking, Pressable, StyleSheet, View } from 'react-native';
import { Icon } from '@/components/icons';
import { AgentPortrait, Avatar, Badge, Button, Card, ConfirmSheet, CopyButton, ErrorRetry, LabelChip, T, useToast, type ButtonVariant } from '@/components/ui';
import { ExternalLink } from '@/components/ui/ExternalLink';
import { isHttps, openLink } from '@/navigation';
import { haptic } from '@/theme/motion';
import { colors, space } from '@/theme/tokens';
import { cardSummary, cardTitle, hasDetails, lastInbound, modalFor, noticeText, orderedActions, successMessage, swipeIntents, TYPE_ICON, TYPE_LABEL, typeTone, withNote, type SwipeIntent } from './actions';
import { DoneButton } from './DoneButton';
import { buttonKey, useTurnoExitsApi, type CardExit } from './exits';
import { OpportunitySheet } from './OpportunitySheet';
import { QuestionForm } from './QuestionForm';
import { SwipeableCard } from './SwipeableCard';
import type { SwipeSide } from './swipe';

const TYPE_COLOR = { suave: colors.inkSoft, alerta: colors.alert, hondo: colors.brandDeep, info: colors.info } as const;

/** Runs card actions: the POST (with its modal when it needs one) and the toasts. Shared by the buttons and the swipe. */
function useActionRunner(card: TurnoCardData) {
  const cardId = card.id;
  const toast = useToast();
  const run = useTurnoAction();
  const exits = useTurnoExitsApi();
  const [asking, setAsking] = useState<TurnoAction | null>(null);
  const [running, setRunning] = useState<TurnoAction | null>(null);

  /** `flown`: a swipe already took the card off screen (no check in the button). */
  const execute = async (action: TurnoAction, note = '', flown = false): Promise<boolean> => {
    setRunning(action);
    exits.begin(cardId);
    try {
      await run.mutateAsync(withNote(action, note));
      setAsking(null);
      haptic('actionSuccess');
      toast.show(successMessage(action));
      if (action.body?.decision === 'adjust' || (card.referent_experiment && action.body?.decision === 'approve')) exits.cancel(cardId);
      else exits.resolve(cardId, { kind: 'done', lead: flown ? 'flown' : 'check', by: buttonKey.action(action.label) });
      return true;
    } catch {
      haptic('actionError');
      exits.cancel(cardId);
      return false;
    } finally {
      setRunning(null);
    }
  };

  /** Tap or swipe: ask first when the action needs a note or a confirmation. */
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
  card: TurnoCardData;
  runner: Runner;
  onOpportunity: (prefill: TurnoOpportunity) => void;
  /** The button that resolved the card (`buttonKey`): it shows the check. */
  resolvedBy: string | null;
}

function CardActions({ card, runner, onOpportunity, resolvedBy }: CardActionsProps) {
  const ordered = orderedActions(card.actions ?? []);
  if (!ordered.length) return null;
  const [first, second, ...rest] = ordered;

  const render = (action: TurnoAction, variant: ButtonVariant) => {
    const block = variant !== 'ghost';
    if (resolvedBy === buttonKey.action(action.label)) return <DoneButton key={action.label} label={action.label} block={block} />;
    if (action.opportunity) {
      const prefill = action.opportunity;
      return (
        <Button key={action.label} variant={variant} block={block} onPress={() => onOpportunity(prefill)}>
          {action.label}
        </Button>
      );
    }
    if (action.href) {
      const href = action.href;
      return (
        <Button
          key={action.label}
          variant={variant}
          block={block}
          icon={isHttps(href) || href.startsWith('/api/') ? <Icon name="external" size={18} color={variant === 'primary' ? colors.onBrand : colors.inkSoft} /> : undefined}
          accessibilityHint={href.startsWith('/api/') ? 'Se abre la oficina en el navegador para reconectar con tu sesión' : isHttps(href) ? 'Se abre en el navegador' : undefined}
          onPress={() => openLink(href)}
        >
          {action.label}
        </Button>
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
        onPress={() => void runner.start(action)}
      >
        {action.label}
      </Button>
    );
  };

  return (
    <View style={styles.actions}>
      {first ? render(first, first.primary ? 'primary' : 'secondary') : null}
      {second ? render(second, 'secondary') : null}
      {rest.length ? <View style={styles.ghosts}>{rest.map((action) => render(action, 'ghost'))}</View> : null}
      {!runner.asking ? <ErrorRetry error={runner.run.error} /> : null}
    </View>
  );
}

// ---------------------------------------------------------------- bodies
// Gustavo (11/11/2026): a card says what it is about in a title and two lines; what it rests on is one «Ver más» away.
// Its buttons (and a question's answer) stay in view, so he decides without opening anything.

function Quote({ children }: { children: string }) {
  return (
    <View style={styles.quote}>
      <T>“{children}”</T>
    </View>
  );
}

function attemptWhere(card: TurnoCardData): string {
  const target = card.attempt?.target;
  return !target ? '' : target.kind === 'post' ? ` en el post de ${target.name}` : target.kind === 'own' ? ' en tu perfil' : target.name ? ` · ${target.name}` : '';
}

/** «Ver en LinkedIn» of a check: what Gustavo needs to resolve it, so it stays in view. */
function AttemptLink({ card }: { card: TurnoCardData }) {
  const url = card.attempt?.url ?? card.attempt?.target?.url;
  if (!url || !isHttps(url)) return null;
  return (
    <Pressable accessibilityRole="link" accessibilityHint="Se abre en el navegador" onPress={() => void Linking.openURL(url)} style={styles.link}>
      <T color={colors.brandDeep}>Ver en LinkedIn</T>
      <Icon name="external" size={16} color={colors.brandDeep} />
    </Pressable>
  );
}

function AttemptDetails({ card }: { card: TurnoCardData }) {
  const attempt = card.attempt!;
  const when = dayAndTime(attempt.at);
  return (
    <View style={styles.block}>
      <T variant="detalle" soft>
        {attempt.label}
        {attemptWhere(card)}
        {when ? ` · ${when}` : ''}
      </T>
      {attempt.text ? <Quote>{attempt.text}</Quote> : null}
      {attempt.reaction ? <T>Reacción: {attempt.reaction}</T> : null}
      {card.body ? <T>{card.body}</T> : null}
    </View>
  );
}

/** What an approval card asks for: the action and its target, the exact text when there is one, and why the team proposes it. */
function ApprovalDetails({ card }: { card: TurnoCardData }) {
  const approval = card.approval!;
  const target = approval.target;
  const where = !target ? '' : target.kind === 'post' ? ` en el post de ${target.name}` : target.kind === 'own' ? '' : target.name ? ` · ${target.name}` : '';
  return (
    <View style={styles.block}>
      <T variant="detalle" soft>
        {approval.label}
        {where}
      </T>
      {target?.kind === 'person' && target.headline ? <T soft>{target.headline}</T> : null}
      {approval.text ? <Quote>{approval.text}</Quote> : null}
      {approval.reaction ? <T>Reacción: {approval.reaction}</T> : null}
      {approval.note ? (
        <View style={styles.block} testID="approval-note">
          <T variant="etiqueta" soft>
            {approvalNoteLabel(approval)}
          </T>
          <Quote>{approval.note}</Quote>
        </View>
      ) : null}
      {card.body ? (
        <View style={styles.block}>
          <T variant="etiqueta" soft>
            Por qué
          </T>
          <T>{card.body}</T>
        </View>
      ) : null}
      <T variant="detalle" soft>
        Si no la apruebas, no sale.
      </T>
    </View>
  );
}

/**
 * A change proposed by the monthly review: the review it comes from, why, the figure behind it and what it is compared
 * with, what should improve and how it will be measured. «Ver la revisión» opens the whole report in Resultados.
 */
function StrategyDetails({ card }: { card: TurnoCardData }) {
  const change = card.strategy_change!;
  const evidence = evidenceLines(change);
  return (
    <View style={styles.block} testID={`strategy-details-${change.id}`}>
      {card.review?.label ? (
        <T variant="detalle" soft>
          {card.review.label}
          {card.review.partial ? ' · parcial' : ''}
        </T>
      ) : null}
      {change.proposal ? <Quote>{change.proposal}</Quote> : null}
      {change.reason ? (
        <View style={styles.block}>
          <T variant="etiqueta" soft>
            Por qué
          </T>
          <T>{change.reason}</T>
        </View>
      ) : null}
      {evidence.length ? (
        <View style={styles.block}>
          <T variant="etiqueta" soft>
            En qué se basa
          </T>
          {evidence.map((line, index) => (
            <View key={index}>
              {line.cifra ? <T variant="detalle">{`Dato: ${line.cifra}`}</T> : null}
              {line.comparado ? <T variant="detalle" soft>{`Comparado con: ${line.comparado}`}</T> : null}
            </View>
          ))}
        </View>
      ) : null}
      {change.expected ? (
        <View style={styles.block}>
          <T variant="etiqueta" soft>
            Qué se espera
          </T>
          <T>{change.expected}</T>
        </View>
      ) : null}
      {metricName(change) ? (
        <T variant="detalle" soft>
          {`Se medirá con: ${metricName(change)}`}
        </T>
      ) : null}
      <T variant="detalle" soft>
        {APPROVE_HINT}
      </T>
    </View>
  );
}

/** «Detenida por qa · 10 nov, 09:12»: a one-line status, in view like the deadline. */
function NoticeMeta({ card }: { card: TurnoCardData }) {
  const extra = extras(card);
  if (card.id !== 'machine_paused' || !(extra.stopped_by || card.created_at)) return null;
  return (
    <T variant="detalle" soft>
      Detenida{extra.stopped_by ? ` por ${extra.stopped_by}` : ''}
      {card.created_at ? ` · ${dayAndTime(card.created_at)}` : ''}
    </T>
  );
}

function ConversationDetails({ card }: { card: TurnoCardData }) {
  const conversation = card.conversation!;
  const person = conversation.person;
  const name = person?.display_name || conversation.attendee_name || 'Esta persona';
  const last = lastInbound(card);
  const when = dayAndTime(last?.at);
  return (
    <>
      <View style={styles.person}>
        <Avatar name={name} />
        <View style={styles.personText}>
          {person ? (
            <Pressable accessibilityRole="link" onPress={() => router.push({ pathname: '/personas/[id]', params: { id: person.id } })}>
              <T color={colors.brandDeep}>{name}</T>
            </Pressable>
          ) : (
            <T>{name}</T>
          )}
          {person?.headline ? (
            <T variant="detalle" soft>
              {person.headline}
            </T>
          ) : null}
          {person?.role || person?.modality ? (
            <View style={styles.chips}>
              {person.role ? <LabelChip tone="info">{labelOf(CONTACT_ROLE_LABEL, person.role)}</LabelChip> : null}
              {person.modality ? <LabelChip tone="muted">{labelOf(CONTACT_MODALITY_LABEL, person.modality)}</LabelChip> : null}
            </View>
          ) : null}
        </View>
      </View>
      {card.body ? (
        <View style={styles.block}>
          <T variant="etiqueta" soft>
            Por qué importa
          </T>
          <T>{card.body}</T>
        </View>
      ) : null}
      {last ? (
        <View style={styles.block}>
          <T variant="etiqueta" soft>
            Último mensaje{when ? ` · ${when}` : ''}
          </T>
          <Quote>{messageText(last)}</Quote>
        </View>
      ) : null}
      <T variant="detalle" soft>
        La app nunca envía mensajes: respondes tú en LinkedIn.
      </T>
    </>
  );
}

const PAIR_LABELS = ['Mensaje 1 de 2 · el saludo', 'Mensaje 2 de 2 · la pregunta'];

/** «Mensaje sugerido» (INT-04): who, what they talked about on his post, and the drafted first message to copy. */
function MessageDetails({ card }: { card: TurnoCardData }) {
  const message = card.message!;
  const person = message.person;
  // The soft first contact is two messages sent one after the other: each one with its own copy button.
  const pair = message.texts && message.texts.length > 1 ? message.texts : null;
  return (
    <>
      <View style={styles.person}>
        <Avatar name={person.display_name} />
        <View style={styles.personText}>
          <Pressable accessibilityRole="link" onPress={() => router.push({ pathname: '/personas/[id]', params: { id: person.id } })}>
            <T color={colors.brandDeep}>{person.display_name}</T>
          </Pressable>
          {person.headline ? (
            <T variant="detalle" soft>
              {person.headline}
            </T>
          ) : null}
          {person.role ? (
            <View style={styles.chips}>
              <LabelChip tone="info">{labelOf(CONTACT_ROLE_LABEL, person.role)}</LabelChip>
            </View>
          ) : null}
        </View>
      </View>
      <View style={styles.block}>
        <T variant="etiqueta" soft>
          {message.comment_label || 'Lo que comentó en tu post'}
        </T>
        <Quote>{message.comment}</Quote>
        {message.reply ? (
          <>
            <T variant="etiqueta" soft>
              {message.reply_label || 'Lo que le respondió el equipo'}
            </T>
            <Quote>{message.reply}</Quote>
          </>
        ) : null}
      </View>
      {pair ? (
        pair.map((text, index) => (
          <View style={styles.block} key={index}>
            <T variant="etiqueta" soft>
              {PAIR_LABELS[index] ?? `Mensaje ${index + 1} de ${pair.length}`}
            </T>
            <View style={styles.quote}>
              <T selectable testID={`suggested-message-${index + 1}`}>
                {text}
              </T>
            </View>
            <View style={styles.chips}>
              <CopyButton text={text} testID={`copy-suggested-message-${index + 1}`} />
            </View>
          </View>
        ))
      ) : (
        <View style={styles.block}>
          <T variant="etiqueta" soft>
            {message.text_label || 'Mensaje sugerido'}
          </T>
          <View style={styles.quote}>
            <T selectable testID="suggested-message">
              {message.text}
            </T>
          </View>
          <View style={styles.chips}>
            <CopyButton text={message.text} testID="copy-suggested-message" />
          </View>
        </View>
      )}
      <T variant="detalle" soft>
        {pair
          ? 'La app nunca envía mensajes: envías los dos tú desde LinkedIn, uno después del otro.'
          : 'La app nunca envía mensajes: lo envías tú desde LinkedIn.'}
      </T>
    </>
  );
}

/** A post of a `fecha` card: its thesis (opens the piece) and when it goes out. */
function DayPost({ post, testID }: { post: { id: string; thesis: string; scheduled_for: string }; testID: string }) {
  return (
    <Pressable testID={testID} accessibilityRole="link" onPress={() => openLink(`/calendario/pieza/${post.id}`)}>
      <T color={colors.brandDeep}>{post.thesis}</T>
      <T variant="detalle" soft>
        {`${longDate(post.scheduled_for)}, ${clock(post.scheduled_for)}`}
      </T>
    </Pressable>
  );
}

/**
 * «No puedo publicarlo cuando pediste» (14/11/2026): a date he asks for is an order; only one that cannot be kept asks
 * him, at once. Why, what he asked for, and his idea, which waits for his answer.
 */
function DayRequestDetails({ card }: { card: TurnoCardData }) {
  const request = card.day_request!;
  return (
    <>
      {request.problem_label ? (
        <View style={styles.block}>
          <T variant="etiqueta" soft>
            Por qué no
          </T>
          <T testID="day-request-problem">{request.problem_label}</T>
        </View>
      ) : null}
      {request.evidence || request.asked_at ? (
        <View style={styles.block}>
          <T variant="etiqueta" soft>
            Lo que pediste
          </T>
          {request.evidence ? <Quote>{request.evidence}</Quote> : null}
          {request.asked_at ? (
            <T variant="detalle" soft>
              {`${longDate(request.asked_at)}, ${clock(request.asked_at)}`}
            </T>
          ) : null}
        </View>
      ) : null}
      {request.idea ? (
        <View style={styles.block}>
          <T variant="etiqueta" soft>
            Tu idea, mientras decides
          </T>
          <T testID="day-request-idea">{request.idea}</T>
        </View>
      ) : null}
      {request.piece ? <DayPost post={request.piece} testID="day-request-piece" /> : null}
      <T variant="detalle" soft>
        Una fecha que se puede cumplir nunca se pregunta: sale ese día a esa hora, además del post diario.
      </T>
    </>
  );
}

/** Everything a card rests on, under «Ver más». */
function CardDetails({ card }: { card: TurnoCardData }) {
  if (card.referent_change || card.referent_experiment) return <ReferentDetails card={card} />;
  if (card.question) {
    const purpose = card.question.purpose || card.body;
    const source = questionSource(card.question);
    return purpose || source ? (
      <View style={styles.block}>
        <T variant="etiqueta" soft>
          {purposeLabel(card.question)}
        </T>
        {purpose ? <T soft>{purpose}</T> : null}
        {source ? <ExternalLink href={source.url}>{source.label}</ExternalLink> : null}
      </View>
    ) : null;
  }
  if (card.attempt) return <AttemptDetails card={card} />;
  if (card.conversation) return <ConversationDetails card={card} />;
  if (card.message) return <MessageDetails card={card} />;
  if (card.day_request) return <DayRequestDetails card={card} />;
  if (card.approval) return <ApprovalDetails card={card} />;
  if (card.strategy_change) return <StrategyDetails card={card} />;
  const text = noticeText(card);
  return text ? <T>{text}</T> : null;
}

/** «Ver más» / «Ver menos». */
function MoreToggle({ open, onPress, testID }: { open: boolean; onPress: () => void; testID: string }) {
  return (
    <Pressable testID={testID} accessibilityRole="button" accessibilityState={{ expanded: open }} onPress={onPress} style={styles.more} hitSlop={4}>
      <T variant="detalle" color={colors.brandDeep}>
        {open ? 'Ver menos' : 'Ver más'}
      </T>
      <Icon name={open ? 'chevronUp' : 'chevronDown'} size={16} color={colors.brandDeep} />
    </Pressable>
  );
}

// ---------------------------------------------------------------- card

export interface TurnoCardProps {
  card: TurnoCardData;
  /** null for an expired card (neutral tone, no swipe). */
  priority: TurnoPriority | null;
  /** Shows «NUEVA». */
  isNew?: boolean;
  /** MovTuTurno: the card is on its way out (exits.ts). */
  exit?: CardExit;
}

export function TurnoCard({ card, priority, isNew = false, exit }: TurnoCardProps) {
  const toast = useToast();
  const runner = useActionRunner(card);
  const exits = useTurnoExitsApi();
  const postpone = usePostponePregunta();
  const [opportunity, setOpportunity] = useState<TurnoOpportunity | null>(null);
  const [open, setOpen] = useState(false);
  const summary = cardSummary(card);
  const more = hasDetails(card);
  const expired = priority === null;
  const deadline = expired ? null : deadlineInfo(card);
  const created = createdText(card.created_at);
  const tone = typeTone(card, priority);
  const intents = swipeIntents(card, expired);

  /** `flown`: the finger swiped the card off screen; false from the screen reader's actions (the card leaves as with its button). */
  const swipe = async (side: SwipeSide, flown: boolean): Promise<boolean> => {
    const intent: SwipeIntent | null = side === 'right' ? intents.right : intents.left;
    if (!intent) return false;
    if (intent.kind === 'run') return runner.start(intent.action, flown);
    exits.begin(card.id);
    try {
      const result = await postpone.mutateAsync(intent.questionId);
      const back = longDate(result?.postponed_until);
      haptic('turnoLater');
      toast.show(back ? `Pospuesta. Vuelve el ${back}` : 'Pospuesta 3 días');
      exits.resolve(card.id, { kind: 'later', lead: flown ? 'flown' : 'slide' });
      return true;
    } catch (error) {
      haptic('actionError');
      exits.cancel(card.id);
      toast.show(error instanceof Error ? error.message : 'No se pudo posponer', { tone: 'error' });
      return false;
    }
  };

  const spec = runner.asking ? modalFor(runner.asking, card) : null;
  // MovTuTurno: after the backend confirms, the resolving button holds a check and the card turns 0ff1ce-claro.
  const resolvedBy = exit && exit.phase !== 'acting' && exit.lead === 'check' ? (exit.by ?? null) : null;

  return (
    <>
      <SwipeableCard testID={`turno-card-${card.id}`} rightLabel={intents.right?.label ?? null} leftLabel={intents.left?.label ?? null} onSwipe={swipe}>
        <Card tone={priority === 'urgente' ? 'bad' : null} style={resolvedBy ? styles.resolved : null}>
          <View style={styles.head}>
            <View style={styles.type}>
              <Icon name={TYPE_ICON[card.type] ?? 'aviso'} size={18} color={TYPE_COLOR[tone]} />
              <T variant="etiqueta" color={TYPE_COLOR[tone]}>
                {TYPE_LABEL[card.type] ?? 'Aviso'}
              </T>
            </View>
            <View style={styles.badges}>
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
            </View>
          </View>
          {deadline ? (
            <T variant="detalle" color={deadline.soon ? colors.alert : colors.ink}>
              {deadline.text}
            </T>
          ) : null}
          {expired ? (
            <T variant="detalle" soft>
              Ya no es urgente, pero sigue siendo útil.
            </T>
          ) : null}
          <AgentPortrait role={card.agent} showName name={card.agent_label} />
          <T variant="subtitulo" accessibilityRole="header" numberOfLines={open ? undefined : 3}>
            {cardTitle(card)}
          </T>
          <NoticeMeta card={card} />
          {open ? (
            <CardDetails card={card} />
          ) : summary ? (
            <T soft numberOfLines={2} testID={`turno-summary-${card.id}`}>
              {summary}
            </T>
          ) : null}
          {more ? <MoreToggle open={open} onPress={() => setOpen((value) => !value)} testID={`turno-more-${card.id}`} /> : null}
          {card.attempt ? <AttemptLink card={card} /> : null}
          {card.profile_id ? <ProfileProposal id={card.profile_id} /> : null}
          {card.referent_change || card.referent_experiment ? <ReferentDecision card={card} /> : null}
          {card.question ? (
            <QuestionForm question={card.question} cardId={card.id} resolved={resolvedBy === buttonKey.answer} />
          ) : (
            <CardActions card={card} runner={runner} onOpportunity={setOpportunity} resolvedBy={resolvedBy} />
          )}
          {created ? (
            <T variant="detalle" soft>
              {created}
            </T>
          ) : null}
        </Card>
      </SwipeableCard>
      {runner.asking && spec ? (
        <ConfirmSheet
          title={spec.title}
          confirmLabel={spec.confirmLabel ?? runner.asking.label}
          note={spec.note}
          noteLabel={spec.noteLabel}
          notePlaceholder={spec.placeholder}
          noteInitial={spec.initial}
          noteMax={spec.max}
          busy={runner.run.isPending}
          error={runner.run.error}
          onConfirm={(note) => void runner.execute(runner.asking!, note)}
          onClose={() => {
            runner.run.reset();
            runner.setAsking(null);
          }}
        >
          {spec.text ?? undefined}
        </ConfirmSheet>
      ) : null}
      {opportunity ? <OpportunitySheet prefill={opportunity} onClose={() => setOpportunity(null)} /> : null}
    </>
  );
}

const styles = StyleSheet.create({
  head: { flexDirection: 'row', alignItems: 'flex-start', justifyContent: 'space-between', gap: space[2] },
  type: { flexDirection: 'row', alignItems: 'center', gap: 6, flexShrink: 1 },
  badges: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'flex-end', gap: 6, flexShrink: 1 },
  block: { gap: space[1] },
  quote: { paddingLeft: space[3], borderLeftWidth: 3, borderLeftColor: colors.line },
  link: { flexDirection: 'row', alignItems: 'center', gap: space[1], minHeight: 44 },
  person: { flexDirection: 'row', gap: space[3] },
  personText: { flex: 1, gap: 2 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: space[1] },
  actions: { gap: space[2] },
  ghosts: { flexDirection: 'row', flexWrap: 'wrap', gap: space[2], justifyContent: 'center' },
  resolved: { backgroundColor: colors.brandLight },
  more: { flexDirection: 'row', alignItems: 'center', alignSelf: 'flex-start', gap: space[1], minHeight: 44 },
});

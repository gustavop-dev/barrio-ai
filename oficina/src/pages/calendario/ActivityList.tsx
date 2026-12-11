// The full timeline of what the team did (GET /api/v1/actividad): vista Lista and «Ver todo lo del día». In the phone's
// day panel the rows are compact, as in the app: one line with «…» that a tap unfolds in place (CompactRows.tsx).
import { useId, type ReactNode } from 'react';
import { useActividad } from '../../api/hooks';
import type { ActividadTipo, ActivityItem, CalendarLayer, QueuedItem } from '../../api/types';
import { Button, ChipStrip, EmptyState, ErrorRetry, FilterChip, LAYER_COLOR, Skeleton, Timeline, TimelineItem } from '../../components/ui';
import { formatTime } from '../../lib/format';
import { dayOf, longDayTitle, relativeDay } from './dates';
import { awaitingSentence, isNetworkCapability, itemLayer, itemLink, itemSentence, itemSub, queuedSentence, queuedWhen, stateBadge, TIPOS } from './events';
import { CompactItem, OneLine } from './CompactRows';
import { ApproveButton, VetoButton } from './Veto';

/** One activity item as a timeline row, with the post excerpt, the full comment and «Por qué» folded. Compact (the
 * phone's day panel): one line that a tap unfolds with all of it. */
export function ActivityRow({ item, timeZone, compact = false }: { item: ActivityItem; timeZone: string; compact?: boolean }) {
  const layer = itemLayer(item);
  const link = itemLink(item);
  // A reply on his own post shows the comment it answers; a comment or reaction elsewhere, the post.
  const excerptText = item.target?.kind === 'comment' ? item.target.comment_excerpt : item.target?.post_excerpt;
  const writes = item.capability === 'INT-03' || item.capability === 'INT-04';
  const expandable = (writes || item.capability === 'INT-02') && Boolean(excerptText || item.text || item.rationale);
  const folded: ReactNode = expandable ? (
    <>
      {excerptText ? <p className="cal-excerpt">{excerptText}</p> : null}
      {writes && item.text ? <p className="cal-comment">{item.text}</p> : null}
      {item.rationale ? (
        <details className="cal-why">
          <summary>Por qué</summary>
          <p>{item.rationale}</p>
        </details>
      ) : null}
    </>
  ) : null;
  if (compact) {
    return (
      <CompactItem
        color={layer ? LAYER_COLOR[layer] : 'var(--color-tinta-suave)'}
        time={formatTime(item.at, timeZone)}
        title={itemSentence(item)}
        sub={itemSub(item)}
        badge={stateBadge(item)}
        agent={item.agent}
        to={link?.to}
        linkLabel={link?.label}
        externalUrl={item.url}
      >
        {folded}
      </CompactItem>
    );
  }
  return (
    <TimelineItem
      layer={layer ?? undefined}
      color={layer ? undefined : 'var(--color-tinta-suave)'}
      time={formatTime(item.at, timeZone)}
      title={itemSentence(item)}
      sub={itemSub(item)}
      badge={stateBadge(item)}
      agent={item.agent}
      to={link?.to}
      linkLabel={link?.label}
      externalUrl={item.url}
      expandLabel={item.capability === 'INT-04' ? 'Ver la respuesta' : item.capability === 'INT-03' ? 'Ver el comentario' : 'Ver el post'}
    >
      {folded}
    </TimelineItem>
  );
}

/**
 * A queued action with its Vetar (a network action discards the person); one that waits for approval also has Aprobar,
 * and on the phone its two buttons go under the text (beside it they squeezed it into a narrow column). Compact (the
 * phone's day panel): the sentence and when it goes out take one line each until a tap on them; the buttons stay.
 */
export function QueuedRow({
  item,
  today,
  timeZone,
  windowOpen,
  compact = false,
}: {
  item: QueuedItem;
  today: string;
  timeZone: string;
  windowOpen: boolean | undefined;
  compact?: boolean;
}) {
  const titleId = useId();
  const awaiting = Boolean(item.awaiting_approval && item.payload_hash);
  const sentence = queuedSentence(item);
  const when = awaiting ? awaitingSentence(item.expires_at, { today, timeZone }) : queuedWhen(item.expected_at, { today, timeZone, windowOpen });
  return (
    <li className={awaiting ? 'cal-row cal-queued awaiting' : 'cal-row cal-queued'} data-testid={`en-cola-${item.id}`}>
      {compact ? (
        <span className="cal-row-text">
          <OneLine id={titleId} title={sentence} sub={when} />
        </span>
      ) : (
        <span className="cal-row-text">
          <span id={titleId}>{sentence}</span>
          <span className="cal-row-sub">{when}</span>
        </span>
      )}
      <span className="cal-row-actions">
        {awaiting ? <ApproveButton size="small" describedBy={titleId} actionId={item.id} expectedHash={item.payload_hash!} /> : null}
        <VetoButton
          size="small"
          describedBy={titleId}
          target={{ actionId: item.id, kind: 'accion', network: isNetworkCapability(item.capability), person: item.target?.name }}
        />
      </span>
    </li>
  );
}

export interface ActivityListProps {
  desde?: string;
  hasta?: string;
  tipo: ActividadTipo;
  onTipo: (tipo: ActividadTipo) => void;
  noSalio: boolean;
  onNoSalio: (value: boolean) => void;
  /** Groups by day (Hoy, Ayer, «Jueves 5 de noviembre») for the Lista view. */
  grouped?: boolean;
  today: string;
  timeZone: string;
  /** Hides the important items of layers turned off. */
  visible?: ReadonlySet<CalendarLayer>;
  /** One-line rows that unfold in place (the phone's day panel). */
  compact?: boolean;
}

/** Type chips, «Mostrar lo que no salió», the items and «Cargar más». */
export function ActivityList({ desde = '', hasta = '', tipo, onTipo, noSalio, onNoSalio, grouped = false, today, timeZone, visible, compact = false }: ActivityListProps) {
  const query = useActividad({ tipo, desde, hasta, noSalio });
  const switchId = useId();
  const items = (query.data?.pages.flatMap((page) => page.items) ?? []).filter((item) => {
    const layer = itemLayer(item);
    return !layer || !visible || visible.has(layer);
  });

  const groups: { date: string; items: ActivityItem[] }[] = [];
  for (const item of items) {
    const date = item.date || dayOf(item.at, timeZone) || '';
    const last = groups[groups.length - 1];
    if (last && last.date === date) last.items.push(item);
    else groups.push({ date, items: [item] });
  }

  return (
    <div className="cal-activity">
      <ChipStrip label="Filtrar por tipo">
        {TIPOS.map((option) => (
          <FilterChip key={option.value} pressed={tipo === option.value} onClick={() => onTipo(option.value)}>
            {option.label}
          </FilterChip>
        ))}
      </ChipStrip>
      <label className="cal-switch" htmlFor={switchId}>
        <span>
          Mostrar lo que no salió
          <span className="cal-switch-hint">Vetadas, descartadas, caducadas y sustituidas. Las fallidas y las inciertas se ven siempre.</span>
        </span>
        <input id={switchId} type="checkbox" role="switch" checked={noSalio} onChange={(event) => onNoSalio(event.target.checked)} />
      </label>

      {query.isPending ? <Skeleton variant="row" count={3} label="Cargando la actividad…" /> : null}
      <ErrorRetry error={query.isError ? query.error : null} onRetry={() => void query.refetch()} />
      {query.isSuccess && !items.length ? (
        <EmptyState title={desde ? 'Nada registrado ese día con este filtro.' : 'No hay nada registrado con este filtro.'} align="start" />
      ) : null}

      {grouped
        ? groups.map((group) => (
            <section key={group.date} className="cal-group" aria-labelledby={`dia-${group.date}`}>
              <h3 className="section-label" id={`dia-${group.date}`}>
                {group.date ? relativeDay(group.date, today) : 'Sin fecha'}
                {group.date && relativeDay(group.date, today) !== longDayTitle(group.date) ? <span className="vh">, {longDayTitle(group.date)}</span> : null}
              </h3>
              <Timeline>
                {group.items.map((item) => (
                  <ActivityRow key={item.id} item={item} timeZone={timeZone} />
                ))}
              </Timeline>
            </section>
          ))
        : items.length ? (
            compact ? (
              <ul className="cal-crows" aria-label="Todo lo del día">
                {items.map((item) => (
                  <ActivityRow key={item.id} item={item} timeZone={timeZone} compact />
                ))}
              </ul>
            ) : (
              <Timeline label="Todo lo del día">
                {items.map((item) => (
                  <ActivityRow key={item.id} item={item} timeZone={timeZone} />
                ))}
              </Timeline>
            )
          ) : null}

      {query.hasNextPage ? (
        <Button variant="secondary" block loading={query.isFetchingNextPage} loadingLabel="Cargando…" onClick={() => void query.fetchNextPage()}>
          Cargar más
        </Button>
      ) : null}
    </div>
  );
}

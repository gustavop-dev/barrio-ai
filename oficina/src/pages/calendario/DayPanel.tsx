// «Panel del día»: what happened, what is scheduled and what is Gustavo's on the selected day.
//
// On the phone it is the app's panel (movil/src/calendario/DayPanel.tsx), top to bottom: its publication («Publicación
// del día», or «Publicaciones del día» with several), «Lo importante del día», «Programado», «De tu Bandeja» and, last,
// the day's summary with «Ver todo lo del día» folded. Its rows are compact (one line that a tap unfolds) and the piece
// card opens the piece with a tap. On the desktop, beside the grid, it keeps its order: summary, «Tu parte», the
// publication, «Programado», «Lo importante del día» and «Ver todo lo del día».
import { useId, useRef, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { GASP_PURPOSE } from '../../api/estrategia';
import { usePiece } from '../../api/hooks';
import type { Actividad, ActividadTipo, CalendarEvent, CalendarGasp, CalendarLayer, CalendarioDay } from '../../api/types';
import { Badge, ButtonLink, Card, EmptyState, ErrorRetry, LAYER_COLOR, Skeleton, Timeline, TimelineItem } from '../../components/ui';
import { IconCheck, IconChevronDown, IconChevronRight } from '../../components/icons';
import { pieceStatus, vetoable } from '../../lib/editorial';
import { formatTime } from '../../lib/format';
import { ActivityList, QueuedRow } from './ActivityList';
import { CompactItem, OneLine } from './CompactRows';
import { dayOf, daysBetween, longDayTitle } from './dates';
import { chronological, eventBadge, eventLink, eventSentence, eventSub, eventTime, FAR_FUTURE_DAYS, importantEvents, leadText, pieceIdFromLink, piecesOfDay, summaryParts } from './events';
import { firstLines, isOnItsWay, pieceMeta, pieceWhen, publishedAt, resultLine } from './piece';
import { PlanNextButton, VetoButton } from './Veto';

export { FAR_FUTURE_DAYS };

export interface DayPanelProps {
  date: string;
  day: CalendarioDay | undefined;
  today: string;
  timeZone: string;
  leadHours: number | undefined;
  visible: ReadonlySet<CalendarLayer>;
  /** Calendar data still loading for this day. */
  loading: boolean;
  /** The calendar failed and this day has no data: the panel says so instead of drawing an empty day. */
  failed?: boolean;
  upcoming: Actividad['upcoming'] | undefined;
  windowOpen: boolean | undefined;
  now: number;
  /** The phone's panel (the app's order, compact rows, the card that opens the piece). */
  phone?: boolean;
  className?: string;
}

function Block({ label, children, className }: { label: string; children: ReactNode; className?: string }) {
  const id = useId();
  return (
    <div className={['cal-block', className ?? ''].filter(Boolean).join(' ')} role="group" aria-labelledby={id}>
      <h3 className="section-label" id={id}>
        {label}
      </h3>
      {children}
    </div>
  );
}

const piecePath = (pieceId: string) => `/calendario/pieza/${encodeURIComponent(pieceId)}`;

/**
 * The day's piece: state, hour, thesis, first lines, result and Vetar. On the phone the card's text opens the piece (with
 * a chevron, the thesis and the first lines in two lines each); on the desktop «Ver cómo se escribió» does.
 */
function DayPiece({ event, today, timeZone, now, phone }: { event: CalendarEvent; today: string; timeZone: string; now: number; phone: boolean }) {
  const pieceId = pieceIdFromLink(event.link) ?? '';
  const query = usePiece(pieceId);
  const piece = query.data;
  const status = piece?.status ?? event.state ?? event.kind.replace(/^piece_/, '');
  const to = pieceId ? piecePath(pieceId) : null;
  const titleId = useId();

  // The piece could not be loaded: say so (with «Reintentar») rather than fall back to the bare thesis without its «Vetar».
  if (query.isError && !piece) {
    return (
      <Card className="cal-piece">
        <p className="t-subtitulo">{event.title}</p>
        <ErrorRetry error={query.error} onRetry={() => void query.refetch()} title="No se pudo cargar la pieza" />
      </Card>
    );
  }

  if (status === 'skipped') {
    const reason = event.skip_reason || piece?.brief?.skip_reason || piece?.note;
    return (
      <div className="cal-gap">
        <p>Sin publicación.{reason ? ` El director decidió no publicar: ${reason}` : ''}</p>
        {to ? (
          <Link to={to} className="cal-textlink">
            Ver cómo se decidió
          </Link>
        ) : null}
      </div>
    );
  }

  const badge = pieceStatus(status);
  const thesis = piece?.thesis ?? (event.title !== 'Publicación del día' ? event.title : null);
  const lines = firstLines(piece?.final_text);
  const meta = piece ? pieceMeta(piece) : '';
  const result = piece ? resultLine(piece, { today, timeZone }) : null;
  const when = pieceWhen(status, piece?.scheduled_for ?? event.at, { today, timeZone, now, published: piece ? publishedAt(piece) : null });
  const veto =
    piece?.action && vetoable(piece.action) ? (
      <VetoButton block describedBy={titleId} target={{ actionId: piece.action.id, kind: 'pieza', when: `a las ${formatTime(piece.scheduled_for, timeZone)}` }} />
    ) : null;
  const loadingPiece = query.isPending && pieceId ? <Skeleton variant="line" label="Cargando la pieza…" /> : null;

  if (phone) {
    const body = (
      <>
        <span className="cal-piece-head">
          <Badge tone={badge.tone}>{badge.label}</Badge>
          <span className="cal-piece-when">
            {when ? <span className="t-detalle text-suave">{when}</span> : null}
            {to ? <IconChevronRight size={20} className="cal-piece-chevron" /> : null}
          </span>
        </span>
        <span className="t-subtitulo cal-clamp" id={titleId} lang={thesis ? 'en' : undefined}>
          {thesis ?? 'El equipo prepara la pieza del día'}
        </span>
        {lines ? (
          <span lang="en" className="text-suave cal-clamp">
            {lines}
          </span>
        ) : null}
        {meta ? <span className="t-detalle text-suave cal-clamp one">{meta}</span> : null}
        {result ? <span className="t-detalle">{result}</span> : null}
      </>
    );
    return (
      <Card className="cal-piece">
        {to ? (
          <Link to={to} className="cal-piece-open" data-testid="pieza-del-dia">
            {body}
          </Link>
        ) : (
          <div className="cal-piece-open">{body}</div>
        )}
        {loadingPiece}
        {veto}
      </Card>
    );
  }

  return (
    <Card className="cal-piece" aria-labelledby={titleId}>
      <div className="cal-piece-head">
        <Badge tone={badge.tone}>{badge.label}</Badge>
        {when ? <span className="t-detalle text-suave">{when}</span> : null}
      </div>
      <p className="t-subtitulo" id={titleId} lang={thesis ? 'en' : undefined}>
        {thesis ?? 'El equipo prepara la pieza del día'}
      </p>
      {lines ? (
        <p lang="en" className="text-suave">
          {lines}
        </p>
      ) : null}
      {meta ? <p className="t-detalle text-suave">{meta}</p> : null}
      {result ? <p className="t-detalle">{result}</p> : null}
      {loadingPiece}
      {veto}
      {to ? (
        <Link to={to} className="cal-textlink">
          Ver cómo se escribió
        </Link>
      ) : null}
    </Card>
  );
}

/** The day's GASP type (estrategia.py): what it is for and, once the week is planned, its idea and the reader's need. */
function DayType({ gasp }: { gasp: CalendarGasp }) {
  return (
    <div className="cal-daytype" data-testid="tipo-del-dia">
      <p className="cal-daytype-head">
        <Badge tone="info">{`Post de ${gasp.label.toLowerCase()}`}</Badge>
        <span className="t-detalle text-suave">{GASP_PURPOSE[gasp.type]}</span>
      </p>
      {gasp.idea ? (
        <p className="cal-clamp" lang="en">
          {gasp.idea}
        </p>
      ) : null}
      {gasp.reader_need ? <p className="t-detalle text-suave cal-clamp">Para el lector: {gasp.reader_need}</p> : null}
    </div>
  );
}

/** «1 post · 6 comentarios…»: each number opens «Ver todo lo del día» filtered by its type. */
function Summary({ day, onPick }: { day: CalendarioDay | undefined; onPick: (tipo: ActividadTipo) => void }) {
  const parts = summaryParts(day);
  if (!parts.length) return <p className="text-suave">Sin actividad registrada.</p>;
  return (
    <p className="cal-summary">
      {parts.map((part, index) => (
        <span key={part.key} className="cal-summary-item">
          {index ? (
            <span className="cal-summary-sep" aria-hidden="true">
              ·
            </span>
          ) : null}
          <button type="button" className="cal-summary-part" onClick={() => onPick(part.tipo)}>
            {part.text}
          </button>
        </span>
      ))}
    </p>
  );
}

function ImportantItem({ event, timeZone, phone }: { event: CalendarEvent; timeZone: string; phone: boolean }) {
  const props = {
    time: eventTime(event, timeZone),
    title: eventSentence(event),
    sub: eventSub(event),
    badge: eventBadge(event),
    agent: (event as CalendarEvent & { agent?: string }).agent ?? null,
    to: eventLink(event),
    linkLabel: event.kind === 'action_uncertain' ? 'Resuélvela en la Bandeja' : 'Abrir',
  };
  return phone ? <CompactItem color={LAYER_COLOR[event.layer]} testId={`evento-${event.id}`} {...props} /> : <TimelineItem layer={event.layer} {...props} />;
}

function Done() {
  return (
    <span className="cal-done">
      Hecho <IconCheck size={16} />
    </span>
  );
}

export function DayPanel({ date, day, today, timeZone, leadHours, visible, loading, failed = false, upcoming, windowOpen, now, phone = false, className }: DayPanelProps) {
  const [allOpen, setAllOpen] = useState(false);
  const [tipo, setTipo] = useState<ActividadTipo>('todo');
  const [noSalio, setNoSalio] = useState(false);
  const allRef = useRef<HTMLDetailsElement>(null);
  const diff = daysBetween(today, date);
  const kind = diff === 0 ? 'hoy' : diff < 0 ? 'pasado' : 'programado';
  const panelClass = ['cal-panel', className ?? ''].filter(Boolean).join(' ');
  const heading = (
    <div className="cal-panel-head">
      <h2 className="t-subtitulo">{longDayTitle(date)}</h2>
      {kind === 'hoy' ? <Badge tone="ink">Hoy</Badge> : kind === 'pasado' ? <Badge tone="muted">Pasado</Badge> : <Badge tone="info">Programado</Badge>}
    </div>
  );

  if (diff > FAR_FUTURE_DAYS) {
    return (
      <section className={panelClass} aria-label="Detalle del día">
        {heading}
        <EmptyState title="Todavía no hay nada programado tan lejos." align="start">
          El equipo prepara cada pieza {leadText(leadHours)} antes de su hora.
        </EmptyState>
      </section>
    );
  }

  if (failed && !day) {
    return (
      <section className={panelClass} aria-label="Detalle del día">
        {heading}
        <p className="text-suave">No se pudo cargar este día.</p>
      </section>
    );
  }

  if (loading) {
    return (
      <section className={panelClass} aria-label="Detalle del día" aria-busy="true">
        {heading}
        <Skeleton variant="card" label="Cargando el día…" />
        <Skeleton variant="row" count={2} label="Cargando los eventos…" />
      </section>
    );
  }

  const tuyo = visible.has('tuyo') ? chronological((day?.events ?? []).filter((event) => event.layer === 'tuyo')) : [];
  const pieces = piecesOfDay(day);
  const queued = kind === 'pasado' ? [] : (upcoming?.queued ?? []).filter((item) => (dayOf(item.expected_at, timeZone) ?? today) === date);
  const expected = kind === 'pasado' ? [] : (day?.events ?? []).filter((event) => event.kind === 'invite_expected');
  const important = chronological(importantEvents(day, visible));
  const noUpcoming = upcoming !== undefined && !upcoming.pieces.some((p) => isOnItsWay(p.status));

  const pick = (value: ActividadTipo) => {
    setTipo(value);
    setAllOpen(true);
    window.setTimeout(() => {
      allRef.current?.scrollIntoView?.({ block: 'nearest' });
      allRef.current?.querySelector('summary')?.focus();
    }, 0);
  };

  const publication = (
    <Block label={pieces.length > 1 ? 'Publicaciones del día' : 'Publicación del día'}>
      {day?.gasp ? <DayType gasp={day.gasp} /> : null}
      {pieces.length ? (
        pieces.map((piece) => <DayPiece key={piece.id} event={piece} today={today} timeZone={timeZone} now={now} phone={phone} />)
      ) : (
        <div className="cal-gap">
          <p>{kind === 'pasado' ? 'Sin publicación.' : `Hueco libre. El equipo prepara cada pieza ${leadText(leadHours)} antes de su hora.`}</p>
          {kind !== 'pasado' && noUpcoming ? (
            <>
              <p className="t-detalle text-suave">No hay pieza programada para los próximos días.</p>
              <PlanNextButton block />
            </>
          ) : null}
        </div>
      )}
    </Block>
  );

  const scheduled =
    queued.length || expected.length ? (
      <Block label="Programado">
        <ul className="cal-rows">
          {queued.map((item) => (
            <QueuedRow key={item.id} item={item} today={today} timeZone={timeZone} windowOpen={windowOpen} compact={phone} />
          ))}
          {expected.map((event) => {
            const title = `Invitaciones previstas: ${event.people?.length ?? 0} ${event.people?.length === 1 ? 'persona' : 'personas'}`;
            return (
              <li key={event.id} className="cal-row">
                <span className="cal-row-text">
                  {phone ? (
                    <OneLine title={title} sub={eventSub(event)} />
                  ) : (
                    <>
                      <span>{title}</span>
                      <span className="cal-row-sub">{eventSub(event)}</span>
                    </>
                  )}
                </span>
              </li>
            );
          })}
        </ul>
      </Block>
    ) : null;

  const importantBlock = (
    <Block label="Lo importante del día">
      {important.length ? (
        phone ? (
          <ul className="cal-crows" aria-label="Lo importante del día">
            {important.map((event) => (
              <ImportantItem key={event.id} event={event} timeZone={timeZone} phone />
            ))}
          </ul>
        ) : (
          <Timeline label="Lo importante del día">
            {important.map((event) => (
              <ImportantItem key={event.id} event={event} timeZone={timeZone} phone={false} />
            ))}
          </Timeline>
        )
      ) : (
        <p className="t-detalle text-suave">Nada importante en las capas visibles.</p>
      )}
    </Block>
  );

  const goToBandeja = tuyo.some((event) => event.kind !== 'resolved') ? (
    <ButtonLink to="/tu-turno" variant="secondary" block>
      Ir a la Bandeja
    </ButtonLink>
  ) : null;

  const all =
    kind !== 'programado' ? (
      <details ref={allRef} className="cal-all" open={allOpen} onToggle={(event) => setAllOpen(event.currentTarget.open)}>
        <summary>
          Ver todo lo del día
          <IconChevronDown size={20} />
        </summary>
        {allOpen ? (
          <ActivityList desde={date} hasta={date} tipo={tipo} onTipo={setTipo} noSalio={noSalio} onNoSalio={setNoSalio} today={today} timeZone={timeZone} compact={phone} />
        ) : null}
      </details>
    ) : null;

  if (phone) {
    return (
      <section className={panelClass} aria-label="Detalle del día">
        {heading}
        {publication}
        {importantBlock}
        {scheduled}
        {tuyo.length ? (
          <Block label="De tu Bandeja">
            <ul className="cal-crows">
              {tuyo.map((event) => {
                const resolved = event.kind === 'resolved';
                return (
                  <CompactItem
                    key={event.id}
                    testId={`bandeja-${event.id}`}
                    color={LAYER_COLOR.tuyo}
                    time={eventTime(event, timeZone)}
                    title={resolved ? eventSentence(event) : event.title}
                    sub={event.at && !resolved ? `Plazo: ${formatTime(event.at, timeZone)}` : null}
                    aside={resolved ? <Done /> : null}
                  />
                );
              })}
            </ul>
            {goToBandeja}
          </Block>
        ) : null}
        {kind !== 'programado' ? (
          <div className="cal-block cal-day-end">
            <Summary day={day} onPick={pick} />
            {all}
          </div>
        ) : null}
      </section>
    );
  }

  return (
    <section className={panelClass} aria-label="Detalle del día">
      {heading}

      {kind !== 'programado' ? <Summary day={day} onPick={pick} /> : null}

      {tuyo.length ? (
        <Block label="Tu parte">
          <ul className="cal-rows">
            {tuyo.map((event) => (
              <li key={event.id} className="cal-row">
                <span className="cal-dot big" aria-hidden="true" style={{ background: 'var(--capa-tuyo)' }} />
                <span className="cal-row-text">
                  <span>{event.kind === 'resolved' ? eventSentence(event) : event.title}</span>
                  {event.at && event.kind !== 'resolved' ? <span className="cal-row-sub">Plazo: {formatTime(event.at, timeZone)}</span> : null}
                </span>
                {event.kind === 'resolved' ? <Done /> : null}
              </li>
            ))}
          </ul>
          {goToBandeja}
        </Block>
      ) : null}

      {publication}
      {scheduled}
      {importantBlock}
      {all}
    </section>
  );
}

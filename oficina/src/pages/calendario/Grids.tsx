// The calendar itself: the compact phone week strip and month dots, and the desktop month and week grids.
//
// On the phone (the app's Grids.tsx) the page shows a period and the selected day may be in another one: then no cell of
// the page is selected (today keeps its mark). The selection is one dark piece that slides from day to day
// (SelectionPill), drawn over the days' boxes and under their text; a neighbour page being swiped in (`preview`) has
// none. The week strip carries the GASP letter of each day under its dots.
import { useLayoutEffect, useRef, type CSSProperties } from 'react';
import { Link } from 'react-router-dom';
import type { CalendarEvent, CalendarGasp, CalendarLayer, CalendarioDay } from '../../api/types';
import { LAYER_COLOR, LAYER_LABEL } from '../../components/ui';
import {
  WEEKDAY_INITIALS,
  dayInitial,
  dayNumber,
  longDayTitle,
  minutesOfDay,
  monthGrid,
  monthOf,
  shortDay,
  weekDays,
  weekRangeLabel,
} from './dates';
import { chronological, dayDots, eventLink, eventSentence, eventShort, eventTime, hasPendingTuyo, importantEvents, isCritical, pieceOfDay, smallActions } from './events';

export interface GridProps {
  /** A day (AAAA-MM-DD) of the page's week or month. */
  fecha: string;
  /** The selected day: only a page with its cell shows the selection. */
  selected: string;
  today: string;
  byDate: ReadonlyMap<string, CalendarioDay>;
  visible: ReadonlySet<CalendarLayer>;
  onSelect: (day: string) => void;
  /** No data yet: cells render without dots or chips. */
  loading?: boolean;
  timeZone: string;
}

export interface PhoneGridProps extends GridProps {
  /** A page beside the current one, drawn while it is swiped in: no selection, out of the tab order. */
  preview?: boolean;
}

function Dots({ layers }: { layers: CalendarLayer[] }) {
  return (
    <span className="cal-dots" aria-hidden="true">
      {layers.map((layer) => (
        <span key={layer} className="cal-dot" style={{ background: LAYER_COLOR[layer] }} />
      ))}
    </span>
  );
}

/** «Sábado 7 de noviembre, hoy, post de crecimiento, Publicaciones y Red». */
function dayLabel(day: string, today: string, layers: CalendarLayer[], extra: string[] = [], gasp?: CalendarGasp | null): string {
  const parts = [longDayTitle(day)];
  if (day === today) parts.push('hoy');
  if (gasp) parts.push(`post de ${gasp.label.toLowerCase()}`);
  if (layers.length) parts.push(layers.map((layer) => LAYER_LABEL[layer]).join(', '));
  return [...parts, ...extra].join(', ');
}

function dayClass(base: string, day: string, { selected, today }: { selected: string | null; today: string }, extra: (string | false)[] = []) {
  return [base, day === today ? 'today' : '', day === selected ? 'selected' : '', day < today ? 'past' : '', ...extra].filter(Boolean).join(' ');
}

// ---------------------------------------------------------------- phone

/**
 * The dark piece under the selected day. It springs to a newly tapped day of the same page (a CSS transition, off with
 * reduced motion) and appears in place when the page changes, the first time, when the loading state changes and when
 * the grid or the day's cell resizes (the cells may change size without the grid doing so).
 */
function SelectionPill({ selected, page, loading }: { selected: string; page: string; loading: boolean }) {
  const pill = useRef<HTMLSpanElement>(null);
  const last = useRef<{ page: string; day: string } | null>(null);
  useLayoutEffect(() => {
    // The grid is the pill's parent (a ref of the grid is not attached yet when this first runs).
    const node = pill.current;
    const box = node?.parentElement;
    if (!box || !node) return;
    const place = (travel: boolean) => {
      const cell = box.querySelector<HTMLElement>(`[data-day="${selected}"]`);
      if (!cell) return;
      if (!travel) node.style.transition = 'none';
      node.style.width = `${cell.offsetWidth}px`;
      node.style.height = `${cell.offsetHeight}px`;
      node.style.transform = `translate(${cell.offsetLeft}px, ${cell.offsetTop}px)`;
      if (!travel) {
        void node.offsetWidth; // the jump is laid out before the transition comes back
        node.style.transition = '';
      }
    };
    const previous = last.current;
    place(Boolean(previous && previous.page === page && previous.day !== selected));
    last.current = { page, day: selected };
    if (typeof ResizeObserver !== 'function') return;
    const observer = new ResizeObserver(() => place(false));
    observer.observe(box);
    const cell = box.querySelector<HTMLElement>(`[data-day="${selected}"]`);
    if (cell) observer.observe(cell);
    return () => observer.disconnect();
  }, [selected, page, loading]);
  return <span ref={pill} className="cal-pill" aria-hidden="true" />;
}

/** Phone: 7 days with their initial, number, one dot per layer and the GASP letter. */
export function WeekStrip({ fecha, selected, today, byDate, visible, onSelect, loading, preview = false }: PhoneGridProps) {
  const days = weekDays(fecha);
  const shown = preview || !days.includes(selected) ? null : selected;
  return (
    <div
      role="group"
      aria-label={`Semana del ${weekRangeLabel(fecha)}`}
      aria-busy={loading || undefined}
      className={loading ? 'cal-strip is-loading' : 'cal-strip'}
    >
      {days.map((day) => {
        const data = byDate.get(day);
        const layers = loading ? [] : dayDots(data, visible);
        const gasp = data?.gasp;
        return (
          <button
            key={day}
            type="button"
            data-day={day}
            className={dayClass('cal-strip-day', day, { selected: shown, today })}
            aria-pressed={day === shown}
            aria-current={day === today ? 'date' : undefined}
            aria-label={dayLabel(day, today, layers, [], gasp)}
            tabIndex={preview ? -1 : undefined}
            onClick={() => onSelect(day)}
          >
            <span className="cal-ini" aria-hidden="true">
              {dayInitial(day)}
            </span>
            <span className="cal-num" aria-hidden="true">
              {dayNumber(day)}
            </span>
            <Dots layers={layers} />
            {gasp ? (
              <span className="cal-gasp" aria-hidden="true" data-testid={preview ? undefined : `tipo-${day}`}>
                {gasp.type}
              </span>
            ) : null}
          </button>
        );
      })}
      {shown ? <SelectionPill selected={shown} page={days[0]!} loading={Boolean(loading)} /> : null}
    </div>
  );
}

function WeekdayHeader({ className }: { className: string }) {
  return (
    <div className={className} aria-hidden="true">
      {WEEKDAY_INITIALS.map((initial) => (
        <span key={initial}>{initial}</span>
      ))}
    </div>
  );
}

/** Phone month: a compact grid of dots, no text. Tapping a day selects it. */
export function MonthDots({ fecha, selected, today, byDate, visible, onSelect, loading, preview = false }: PhoneGridProps) {
  const month = monthOf(fecha);
  const days = monthGrid(fecha);
  const shown = preview || !days.includes(selected) ? null : selected;
  return (
    <div className="cal-mdots-wrap">
      <WeekdayHeader className="cal-weekdays" />
      <div role="group" aria-label="Días del mes" aria-busy={loading || undefined} className={loading ? 'cal-mdots is-loading' : 'cal-mdots'}>
        {days.map((day) => {
          const layers = loading ? [] : dayDots(byDate.get(day), visible);
          const outside = monthOf(day) !== month;
          return (
            <button
              key={day}
              type="button"
              data-day={day}
              className={dayClass('cal-mdots-day', day, { selected: shown, today }, [outside && 'outside'])}
              aria-pressed={day === shown}
              aria-current={day === today ? 'date' : undefined}
              aria-label={dayLabel(day, today, layers)}
              tabIndex={preview ? -1 : undefined}
              onClick={() => onSelect(day)}
            >
              <span className="cal-num" aria-hidden="true">
                {dayNumber(day)}
              </span>
              <Dots layers={layers} />
            </button>
          );
        })}
        {shown ? <SelectionPill selected={shown} page={month} loading={Boolean(loading)} /> : null}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- desktop

/** Event chip: layer colour, optional hour and short text. Opens its destination directly. */
function EventChip({ event, timeZone, past }: { event: CalendarEvent; timeZone: string; past: boolean }) {
  const time = eventTime(event, timeZone);
  const to = eventLink(event);
  const sentence = eventSentence(event);
  const className = ['cal-chip', past ? 'past' : '', isCritical(event) ? 'critical' : ''].filter(Boolean).join(' ');
  const style = { '--chip-color': LAYER_COLOR[event.layer] } as CSSProperties;
  const content = (
    <>
      <span className="cal-chip-dot" aria-hidden="true" />
      {time ? <span className="cal-chip-time">{time}</span> : null}
      <span className="cal-chip-text">{eventShort(event)}</span>
    </>
  );
  const label = [time, sentence].filter(Boolean).join(' · ');
  return to ? (
    <Link to={to} className={className} style={style} title={sentence} aria-label={label}>
      {content}
    </Link>
  ) : (
    <span className={className} style={style} title={sentence}>
      {content}
      <span className="vh">{label}</span>
    </span>
  );
}

const MAX_CHIPS = 3;

/** Desktop month: up to 3 chips per day, «+N más», the «te toca» dot and «sin post» on past days without a piece. */
export function MonthGrid({ fecha, selected, today, byDate, visible, onSelect, loading, timeZone }: GridProps) {
  const month = monthOf(fecha);
  return (
    <div className="cal-month-wrap">
      <WeekdayHeader className="cal-weekdays cal-month-head" />
      <div className={loading ? 'cal-month is-loading' : 'cal-month'} aria-busy={loading || undefined}>
        {monthGrid(fecha).map((day) => {
          const data = byDate.get(day);
          const events = importantEvents(data, visible);
          const shown = events.slice(0, MAX_CHIPS);
          const more = events.length - shown.length;
          const outside = monthOf(day) !== month;
          const pending = visible.has('tuyo') && hasPendingTuyo(data);
          const noPost = Boolean(data) && day < today && !outside && !pieceOfDay(data);
          const layers = dayDots(data, visible);
          const extra = [pending ? 'te toca algo' : '', noPost ? 'sin post' : ''].filter(Boolean);
          return (
            <div key={day} className={dayClass('cal-mcell', day, { selected, today }, [outside && 'outside', noPost && 'nopost'])}>
              <button
                type="button"
                className="cal-mcell-select"
                aria-pressed={day === selected}
                aria-current={day === today ? 'date' : undefined}
                aria-label={dayLabel(day, today, layers, extra)}
                onClick={() => onSelect(day)}
              >
                <span className="cal-mcell-num" aria-hidden="true">
                  {dayNumber(day)}
                </span>
                {pending ? <span className="cal-mcell-pending" aria-hidden="true" /> : null}
                {noPost ? (
                  <span className="cal-mcell-nopost" aria-hidden="true">
                    sin post
                  </span>
                ) : null}
              </button>
              {shown.length ? (
                <ul className="cal-mcell-chips">
                  {shown.map((event) => (
                    <li key={event.id}>
                      <EventChip event={event} timeZone={timeZone} past={day < today} />
                    </li>
                  ))}
                </ul>
              ) : null}
              {more > 0 ? (
                <button type="button" className="cal-mcell-more" onClick={() => onSelect(day)} aria-label={`${more} más el ${longDayTitle(day)}`}>
                  +{more} más
                </button>
              ) : null}
            </div>
          );
        })}
      </div>
    </div>
  );
}

const HOUR_PX = 44;
const EVENT_MINUTES = 55;

function toMinutes(value: string | undefined, fallback: number): number {
  const match = /^(\d{1,2}):(\d{2})/.exec(value ?? '');
  return match ? Number(match[1]) * 60 + Number(match[2]) : fallback;
}

interface Placed {
  event: CalendarEvent;
  minute: number;
  lane: number;
}

function placeEvents(events: CalendarEvent[], timeZone: string): { placed: Placed[]; lanes: number } {
  const timed = events
    .map((event) => ({ event, minute: event.at ? minutesOfDay(event.at, timeZone) : null }))
    .filter((entry): entry is { event: CalendarEvent; minute: number } => entry.minute !== null)
    .sort((a, b) => a.minute - b.minute);
  const ends: number[] = [];
  const placed = timed.map(({ event, minute }) => {
    let lane = ends.findIndex((end) => end <= minute);
    if (lane === -1) {
      lane = ends.length;
      ends.push(0);
    }
    ends[lane] = minute + EVENT_MINUTES;
    return { event, minute, lane };
  });
  return { placed, lanes: Math.max(1, ends.length) };
}

/**
 * Desktop week: 7 columns, an all-day strip (deadlines, grouped connections, counts) and an hour axis bounded by
 * the activity window, with a «now» line on today.
 */
export function WeekGrid({
  fecha,
  selected,
  today,
  byDate,
  visible,
  onSelect,
  loading,
  timeZone,
  window: activityWindow,
  now,
}: GridProps & { window?: { start: string; end: string } | undefined; now: number }) {
  const days = weekDays(fecha);
  const perDay = days.map((day) => {
    const events = importantEvents(byDate.get(day), visible);
    return { day, allDay: chronological(events.filter((event) => !event.at)), ...placeEvents(events, timeZone) };
  });
  const minutes = perDay.flatMap((entry) => entry.placed.map((p) => p.minute));
  const start = Math.floor(Math.min(toMinutes(activityWindow?.start, 7 * 60), ...minutes) / 60) * 60;
  const end = Math.ceil(Math.max(toMinutes(activityWindow?.end, 21 * 60), ...minutes.map((m) => m + 60)) / 60) * 60;
  const hours = Array.from({ length: (end - start) / 60 }, (_, index) => start / 60 + index);
  const nowMinute = minutesOfDay(new Date(now).toISOString(), timeZone);
  const columns = { gridTemplateColumns: `56px repeat(7, minmax(0, 1fr))` };

  return (
    <div className={loading ? 'cal-week is-loading' : 'cal-week'} aria-busy={loading || undefined}>
      <div className="cal-week-row cal-week-head" style={columns}>
        <span />
        {days.map((day) => (
          <button
            key={day}
            type="button"
            className={dayClass('cal-week-day', day, { selected, today })}
            aria-pressed={day === selected}
            aria-current={day === today ? 'date' : undefined}
            aria-label={dayLabel(day, today, dayDots(byDate.get(day), visible))}
            onClick={() => onSelect(day)}
          >
            {shortDay(day)}
          </button>
        ))}
      </div>
      <div className="cal-week-row cal-week-allday" style={columns}>
        <span className="cal-week-axis-label">Todo el día</span>
        {perDay.map(({ day, allDay }) => {
          const small = smallActions(byDate.get(day));
          return (
            <ul key={day} className={day === selected ? 'cal-week-cell selected' : 'cal-week-cell'} aria-label={`Todo el día, ${longDayTitle(day)}`}>
              {allDay.map((event) => (
                <li key={event.id}>
                  <EventChip event={event} timeZone={timeZone} past={day < today} />
                </li>
              ))}
              {small ? (
                <li className="cal-week-small" title="Comentarios, reacciones, seguimientos e invitaciones">
                  {small === 1 ? '1 acción' : `${small} acciones`}
                </li>
              ) : null}
            </ul>
          );
        })}
      </div>
      <div className="cal-week-row cal-week-body" style={columns}>
        <div className="cal-week-axis" aria-hidden="true">
          {hours.map((hour) => (
            <span key={hour} style={{ height: HOUR_PX }}>
              {String(hour).padStart(2, '0')}:00
            </span>
          ))}
        </div>
        {perDay.map(({ day, placed, lanes }) => (
          <ul
            key={day}
            className={day === selected ? 'cal-week-col selected' : 'cal-week-col'}
            style={{ height: hours.length * HOUR_PX }}
            aria-label={`Con hora, ${longDayTitle(day)}`}
          >
            {placed.map(({ event, minute, lane }) => (
              <li
                key={event.id}
                className="cal-week-event"
                style={{ top: ((minute - start) / 60) * HOUR_PX, left: `${(lane / lanes) * 100}%`, width: `${100 / lanes}%` }}
              >
                <EventChip event={event} timeZone={timeZone} past={day < today} />
              </li>
            ))}
            {day === today && nowMinute !== null && nowMinute >= start && nowMinute <= end ? (
              <li className="cal-week-now" style={{ top: ((nowMinute - start) / 60) * HOUR_PX }}>
                <span className="vh">Ahora</span>
              </li>
            ) : null}
          </ul>
        ))}
      </div>
    </div>
  );
}

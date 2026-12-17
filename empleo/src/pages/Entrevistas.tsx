// Entrevistas: donde te aceptaron, sobre un calendario como el de Google (día, semana o tres días, mes). Cada bloque abre
// su ficha con el evento del calendario, la reunión y los correos del empleador; las que aún no tienen fecha van en una
// fila aparte, arriba, y no se acumulan como tarjetas.
import { useQuery } from '@tanstack/react-query';
import { useEffect, useRef, useState, type CSSProperties } from 'react';
import { IconChevronLeft, IconChevronRight } from '../../../oficina/src/components/icons';
import { Button, ErrorRetry, ExternalLink, Modal, Note, Page, Segmented, Skeleton } from '../../../oficina/src/components/ui';
import { PHONE_LAYOUT, useMedia } from '../../../oficina/src/lib/media';
import { agrupar, estadoDe, getTablero, type EntrevistaAceptada, type EstadoEntrevista, type Seguimiento } from '../api/entrevistas';
import { empleoKeys } from '../api/hooks';
import { fecha } from '../logic/empleo';
import { useNow } from '../logic/useNow';
const GOOGLE_CALENDAR = 'https://calendar.google.com/calendar/u/0/r';
const dayKey = (date: Date) => `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`;
/** «hace 4 min», «hace 3 h», «hace 2 d». */
export function hace(value: string, now: number): string {
  const minutes = Math.max(0, Math.round((now - Date.parse(value)) / 60_000));
  if (minutes < 1) return 'hace un momento';
  if (minutes < 60) return `hace ${minutes} min`;
  if (minutes < 60 * 24) return `hace ${Math.round(minutes / 60)} h`;
  return `hace ${Math.round(minutes / 1440)} d`;
}
/** «2 próximas · 1 por agendar». */
export function resumen(groups: Record<EstadoEntrevista, EntrevistaAceptada[]>): string | undefined {
  const parts = [
    groups.proxima.length ? `${groups.proxima.length} ${groups.proxima.length === 1 ? 'próxima' : 'próximas'}` : '',
    groups.por_agendar.length ? `${groups.por_agendar.length} por agendar` : '',
  ].filter(Boolean);
  return parts.length ? parts.join(' · ') : undefined;
}
function SeguimientoNote({ seguimiento, now }: { seguimiento: Seguimiento; now: number }) {
  if (!seguimiento.conectado)
    return (
      <Note tone="info" title="Tu correo y tu calendario aún no están conectados">
        Cuando lo estén, el equipo revisa tu correo, trae aquí las entrevistas que te acepten y las deja en tu calendario
        de Google.
      </Note>
    );
  return (
    <p className="t-detalle text-suave" role="status">
      {seguimiento.correo_revisado_el
        ? `El equipo revisó tu correo ${hace(seguimiento.correo_revisado_el, now)}.`
        : 'El equipo aún no ha revisado tu correo.'}
    </p>
  );
}
function Ficha({ entrevista: e, onClose }: { entrevista: EntrevistaAceptada; onClose: () => void }) {
  return (
    <Modal title={e.cargo} onClose={onClose}>
      <div className="ent-detail">
        <dl className="ent-facts">
          <dt>Empresa</dt>
          <dd>{e.empresa || 'Sin indicar'}</dd>
          <dt>Cuándo</dt>
          <dd>{e.cuando ? fecha(e.cuando) : 'Aún sin fecha'}</dd>
          {e.etapa ? (
            <>
              <dt>Etapa</dt>
              <dd>{e.etapa}</dd>
            </>
          ) : null}
          {e.con_quien ? (
            <>
              <dt>Con quién</dt>
              <dd>{e.con_quien}</dd>
            </>
          ) : null}
          {e.resultado ? (
            <>
              <dt>Resultado</dt>
              <dd>{e.resultado}</dd>
            </>
          ) : null}
        </dl>
        {e.notas ? <p className="t-cuerpo">{e.notas}</p> : null}
        {e.reunion || e.evento ? (
          <div className="ent-links">
            <ExternalLink href={e.reunion} className="btn primary small">
              Entrar a la reunión
            </ExternalLink>
            <ExternalLink href={e.evento} className="btn secondary small">
              Ver en Google Calendar
            </ExternalLink>
          </div>
        ) : null}
        <section aria-label="Correos">
          <p className="t-etiqueta text-suave">Correos</p>
          {e.correos.length ? (
            <ul className="ent-thread">
              {e.correos.map((c) => (
                <li key={c.id}>
                  <p className="t-detalle text-suave">
                    {c.de} · {fecha(c.recibido_el)}
                  </p>
                  <p className="t-cuerpo">{c.asunto}</p>
                  {c.extracto ? <p className="t-detalle text-suave">{c.extracto}</p> : null}
                  <ExternalLink href={c.enlace}>Abrir en Gmail</ExternalLink>
                </li>
              ))}
            </ul>
          ) : (
            <p className="t-detalle text-suave">Aún no hay correos asociados a esta entrevista.</p>
          )}
        </section>
      </div>
    </Modal>
  );
}
const HOUR_PX = 48;
const DEFAULT_MINUTES = 60;
type Vista = 'dia' | 'dias' | 'mes';
const startOfDay = (date: Date) => new Date(date.getFullYear(), date.getMonth(), date.getDate());
const addDays = (date: Date, days: number) => new Date(date.getFullYear(), date.getMonth(), date.getDate() + days);
const monday = (date: Date) => addDays(date, -((date.getDay() + 6) % 7));
const hora = (date: Date) => new Intl.DateTimeFormat('es-CO', { hour: 'numeric', minute: '2-digit', hour12: true }).format(date).replace(/\s/g, ' ');
const format = (options: Intl.DateTimeFormatOptions, date: Date) => new Intl.DateTimeFormat('es-CO', options).format(date);
interface Block {
  entrevista: EntrevistaAceptada;
  start: number;
  end: number;
  column: number;
  columns: number;
}
/** Los bloques de un día, en minutos desde medianoche; los que se cruzan se reparten el ancho en columnas. */
export function bloquesDelDia(entrevistas: EntrevistaAceptada[], day: Date): Block[] {
  const key = dayKey(day);
  const blocks: Block[] = entrevistas
    .filter((e) => e.cuando && dayKey(new Date(e.cuando)) === key)
    .map((e) => {
      const at = new Date(e.cuando!);
      const start = at.getHours() * 60 + at.getMinutes();
      return { entrevista: e, start, end: Math.min(start + DEFAULT_MINUTES, 24 * 60), column: 0, columns: 1 };
    })
    .sort((a, b) => a.start - b.start);
  let cluster: Block[] = [];
  let clusterEnd = -1;
  const close = () => {
    const columns = Math.max(0, ...cluster.map((b) => b.column)) + 1;
    for (const b of cluster) b.columns = columns;
    cluster = [];
  };
  for (const block of blocks) {
    if (cluster.length && block.start >= clusterEnd) close();
    const taken = new Set(cluster.filter((b) => b.end > block.start).map((b) => b.column));
    while (taken.has(block.column)) block.column += 1;
    cluster.push(block);
    clusterEnd = Math.max(clusterEnd, block.end);
  }
  close();
  return blocks;
}
function etiqueta(e: EntrevistaAceptada): string {
  const at = new Date(e.cuando!);
  return `${e.cargo}, ${e.empresa}, ${format({ weekday: 'long', day: 'numeric', month: 'long' }, at)}, ${hora(at)}`;
}
function Rejilla({ days, entrevistas, now, onOpen }: { days: Date[]; entrevistas: EntrevistaAceptada[]; now: number; onOpen: (id: string) => void }) {
  const scroller = useRef<HTMLDivElement>(null);
  const today = dayKey(new Date(now));
  const range = days.map(dayKey).join();
  const first = Math.min(8 * 60, ...days.flatMap((day) => bloquesDelDia(entrevistas, day).map((b) => b.start)));
  // Al abrir o cambiar de fechas, la rejilla queda una hora antes de lo primero que hay (o a las 7).
  useEffect(() => {
    scroller.current?.scrollTo?.({ top: Math.max(0, (first / 60 - 1) * HOUR_PX) });
  }, [range, first]);
  const nowDate = new Date(now);
  const nowTop = ((nowDate.getHours() * 60 + nowDate.getMinutes()) / 60) * HOUR_PX;
  return (
    <div className="gc" style={{ '--gc-days': days.length, '--gc-hour': `${HOUR_PX}px` } as CSSProperties}>
      <div className="gc-head">
        <span />
        {days.map((day) => (
          <div key={dayKey(day)} className="gc-dayhead" data-today={dayKey(day) === today}>
            <span className="gc-dow">{format({ weekday: 'short' }, day).replace('.', '')}</span>
            <span className="gc-num">{day.getDate()}</span>
          </div>
        ))}
      </div>
      <div className="gc-scroll" ref={scroller} tabIndex={0} role="group" aria-label="Horas del día">
        <div className="gc-body">
          <div className="gc-hours" aria-hidden="true">
            {Array.from({ length: 24 }, (_, h) => (
              <span key={h}>{h === 0 ? '' : format({ hour: 'numeric', hour12: true }, new Date(2000, 0, 1, h))}</span>
            ))}
          </div>
          {days.map((day) => (
            <div key={dayKey(day)} className="gc-col">
              {dayKey(day) === today ? <span className="gc-now" style={{ top: nowTop }} aria-hidden="true" /> : null}
              {bloquesDelDia(entrevistas, day).map(({ entrevista: e, start, end, column, columns }) => (
                <button
                  key={e.id}
                  type="button"
                  className="gc-event"
                  data-estado={estadoDe(e, now)}
                  aria-label={etiqueta(e)}
                  style={{
                    top: (start / 60) * HOUR_PX,
                    height: ((end - start) / 60) * HOUR_PX - 2,
                    left: `calc(${(column / columns) * 100}% + 2px)`,
                    width: `calc(${100 / columns}% - 4px)`,
                  }}
                  onClick={() => onOpen(e.id)}
                >
                  <strong>{e.cargo}</strong>
                  <span>
                    {hora(new Date(e.cuando!))}
                    {e.empresa ? ` · ${e.empresa}` : ''}
                  </span>
                </button>
              ))}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
function Mes({ month, entrevistas, now, onOpen, onDay }: { month: Date; entrevistas: EntrevistaAceptada[]; now: number; onOpen: (id: string) => void; onDay: (day: Date) => void }) {
  const first = monday(month);
  const weeks = addDays(first, 35).getMonth() === month.getMonth() ? 6 : 5;
  const today = dayKey(new Date(now));
  return (
    <div className="gm" role="group" aria-label="Días del mes">
      {['lun', 'mar', 'mié', 'jue', 'vie', 'sáb', 'dom'].map((d) => (
        <span key={d} className="gm-dow" aria-hidden="true">
          {d}
        </span>
      ))}
      {Array.from({ length: weeks * 7 }, (_, i) => addDays(first, i)).map((day) => {
        const blocks = bloquesDelDia(entrevistas, day);
        const name = format({ day: 'numeric', month: 'long' }, day);
        return (
          <div key={dayKey(day)} className="gm-cell" data-out={day.getMonth() !== month.getMonth()} data-today={dayKey(day) === today}>
            <button
              type="button"
              className="gm-num"
              aria-label={blocks.length ? `${name}, ${blocks.length} ${blocks.length === 1 ? 'entrevista' : 'entrevistas'}` : name}
              onClick={() => onDay(day)}
            >
              {day.getDate()}
            </button>
            {blocks.slice(0, 2).map(({ entrevista: e }) => (
              <button key={e.id} type="button" className="gm-event" data-estado={estadoDe(e, now)} aria-label={etiqueta(e)} onClick={() => onOpen(e.id)}>
                <span className="gm-time">{hora(new Date(e.cuando!))}</span> {e.cargo}
              </button>
            ))}
            {blocks.length > 2 ? (
              <button type="button" className="gm-more" onClick={() => onDay(day)}>
                +{blocks.length - 2} más
              </button>
            ) : null}
          </div>
        );
      })}
    </div>
  );
}
function titulo(vista: Vista, days: Date[], anchor: Date): string {
  if (vista === 'mes') return format({ month: 'long', year: 'numeric' }, anchor);
  if (days.length === 1) return format({ weekday: 'long', day: 'numeric', month: 'long' }, anchor);
  const [from, to] = [days[0]!, days[days.length - 1]!];
  const sameMonth = from.getMonth() === to.getMonth();
  return `${from.getDate()}${sameMonth ? '' : ` ${format({ month: 'short' }, from)}`} – ${to.getDate()} ${format({ month: 'short', year: 'numeric' }, to)}`;
}
export function Entrevistas() {
  const now = useNow();
  const phone = useMedia(PHONE_LAYOUT);
  const span = phone ? 3 : 7;
  const [vista, setVista] = useState<Vista>('dias');
  const [anchor, setAnchor] = useState(() => startOfDay(new Date(now)));
  const [open, setOpen] = useState<string | null>(null);
  const query = useQuery({ queryKey: empleoKeys.entrevistas, queryFn: getTablero, refetchInterval: 60_000 });
  const entrevistas = query.data?.entrevistas ?? [];
  const groups = agrupar(entrevistas, now);
  const shown = entrevistas.find((e) => e.id === open);
  // Semana de lunes a domingo en pantallas anchas; en el teléfono, tres días desde el elegido.
  const from = vista === 'dias' && !phone ? monday(anchor) : anchor;
  const days = Array.from({ length: vista === 'dia' ? 1 : span }, (_, i) => addDays(from, i));
  const move = (step: number) =>
    setAnchor(vista === 'mes' ? new Date(anchor.getFullYear(), anchor.getMonth() + step, 1) : addDays(anchor, step * (vista === 'dia' ? 1 : span)));
  const vistas = [
    { value: 'dia', label: 'Día' },
    { value: 'dias', label: phone ? '3 días' : 'Semana' },
    { value: 'mes', label: 'Mes' },
  ] as const;
  return (
    <Page title="Entrevistas" subtitle={resumen(groups)} width="full">
      <div className="gc-bar">
        <div className="gc-nav">
          <Button size="small" onClick={() => setAnchor(startOfDay(new Date(now)))}>
            Hoy
          </Button>
          <Button size="small" variant="ghost" quiet aria-label="Anterior" onClick={() => move(-1)} icon={<IconChevronLeft />} />
          <Button size="small" variant="ghost" quiet aria-label="Siguiente" onClick={() => move(1)} icon={<IconChevronRight />} />
          <h2 className="gc-title" aria-live="polite">
            {titulo(vista, days, anchor)}
          </h2>
        </div>
        <Segmented<Vista> label="Vista" options={vistas} value={vista} onChange={setVista} />
      </div>
      {query.isPending ? <Skeleton variant="card" count={1} label="Cargando entrevistas" /> : null}
      <ErrorRetry error={query.isError && !query.data ? query.error : null} onRetry={() => void query.refetch()} />
      {query.data ? (
        <>
          {groups.por_agendar.length ? (
            <div className="gc-pending" role="group" aria-label="Por agendar">
              <span className="t-etiqueta text-suave">Por agendar</span>
              {groups.por_agendar.map((e) => (
                <button key={e.id} type="button" className="gc-chip" onClick={() => setOpen(e.id)}>
                  {e.cargo}
                  {e.empresa ? <span className="text-suave"> · {e.empresa}</span> : null}
                </button>
              ))}
            </div>
          ) : null}
          {entrevistas.length === 0 ? <p className="t-detalle text-suave">Aún no te han aceptado a ninguna entrevista. Cuando llegue una, aparece en este calendario.</p> : null}
          {vista === 'mes' ? (
            <Mes
              month={new Date(anchor.getFullYear(), anchor.getMonth(), 1)}
              entrevistas={entrevistas}
              now={now}
              onOpen={setOpen}
              onDay={(day) => {
                setAnchor(day);
                setVista('dia');
              }}
            />
          ) : (
            <Rejilla days={days} entrevistas={entrevistas} now={now} onOpen={setOpen} />
          )}
          <div className="gc-foot">
            <SeguimientoNote seguimiento={query.data.seguimiento} now={now} />
            <ExternalLink href={GOOGLE_CALENDAR}>Abrir mi Google Calendar</ExternalLink>
          </div>
        </>
      ) : null}
      {shown ? <Ficha entrevista={shown} onClose={() => setOpen(null)} /> : null}
    </Page>
  );
}

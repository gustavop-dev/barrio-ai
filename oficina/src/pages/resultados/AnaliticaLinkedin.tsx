// Resultados › «Analítica de LinkedIn» (?pestana=linkedin), as the native app's AnaliticaLinkedin.tsx: LinkedIn's own
// analytics of the «directo» account, read from what the daily import stored (GET /api/v1/resultados/analitica, which
// never calls LinkedIn). The period lives in the URL, as in LinkedIn: ?periodo=7d|14d|28d|90d|365d (28 by default) or
// ?desde=&hasta= for «Personalizado», checked against the days already imported; changing it replaces the history entry.
// Without a «directo» account (production today) or before the first import it says so in one quiet card.
// The rules and texts live in compartido/src/logic/analitica.ts, shared with the app.
import { useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  ANALITICA_PRESETS,
  audienceLine,
  boundsLine,
  checkCustomRange,
  contentLine,
  coverageNote,
  demographicBars,
  followersView,
  freshnessLine,
  hasPayload,
  importErrorNote,
  nearestPoint,
  NOT_AVAILABLE_TEXT,
  NOT_AVAILABLE_TITLE,
  periodLine,
  pointText,
  postAsOf,
  postAudienceSplit,
  postFigures,
  postTitle,
  publicationsCount,
  rangeBounds,
  readPreset,
  readSelection,
  selectionParams,
  selectionQuery,
  SERIE_METRICS,
  serieChart,
  topBars,
  topLine,
  type AnaliticaSelection,
  type SerieChart,
  type SerieMetric,
  type SeriePoint,
} from '../../../../compartido/src/logic/analitica';
import { shortDate } from '../../../../compartido/src/logic/personas';
import { sparklinePoints, withPeriod } from '../../../../compartido/src/logic/resultados';
import { useAnalitica } from '../../api/hooks';
import type { AnaliticaData, AnaliticaDemographicGroup, AnaliticaPost } from '../../api/types';
import { Button, ErrorRetry, ExternalLink, FilterChip, KpiCard, Modal, Note, Section, Segmented, Skeleton } from '../../components/ui';
import { BarList, ChartCard } from './charts';

/** The value of «Periodo» while a custom range is shown: none of the presets is pressed. */
const CUSTOM = 'personalizado';

/** The selection of the URL, and how to change it (the other params, such as ?pestana=, stay). */
export function useAnaliticaSelection(): [AnaliticaSelection, (next: AnaliticaSelection) => void] {
  const [params, setParams] = useSearchParams();
  const selection = readSelection({ periodo: params.get('periodo') ?? undefined, desde: params.get('desde') ?? undefined, hasta: params.get('hasta') ?? undefined });
  const choose = (next: AnaliticaSelection) =>
    setParams(
      (current) => {
        const updated = new URLSearchParams(current);
        for (const [key, value] of Object.entries(selectionParams(next))) {
          if (value) updated.set(key, value);
          else updated.delete(key);
        }
        return updated;
      },
      { replace: true },
    );
  return [selection, choose];
}

export function AnaliticaLinkedin() {
  const [selection, choose] = useAnaliticaSelection();
  const query = useAnalitica(selectionQuery(selection));
  const data = hasPayload(query.data) ? query.data : undefined;
  const ready = data?.disponible ? data : undefined;
  const [metric, setMetric] = useState<SerieMetric>('impressions');
  const [picking, setPicking] = useState(false);
  const stale = query.isPlaceholderData;
  const retry = () => void query.refetch();

  const failed = data ? importErrorNote(data) : null;
  const errorNote = failed ? (
    <div data-testid="ana-error-importacion">
      <Note tone="warn" role={null} title={failed.title}>
        {failed.text}
      </Note>
    </div>
  ) : null;

  let status: ReactNode = null;
  if (query.isPending) status = <Skeleton variant="card" label="Cargando…" />;
  else if (query.data && !ready) {
    // No «directo» account, or no import yet: one quiet card, without controls nor empty figures.
    status = (
      <div className="res-card" data-testid="ana-no-disponible">
        <h2 className="res-unavailable-title">{NOT_AVAILABLE_TITLE}</h2>
        {query.data.motivo ? <p>{withPeriod(query.data.motivo)}</p> : null}
        <p className="res-muted">{NOT_AVAILABLE_TEXT}</p>
        {errorNote}
      </div>
    );
  }
  const freshness = ready ? freshnessLine(ready) : null;

  return (
    <div className="res-analitica">
      {ready ? (
        <div className="res-controls">
          <div className="res-period">
            <p className="res-control-label" aria-hidden="true">
              Periodo
            </p>
            <Segmented<string>
              label="Periodo"
              value={selection.kind === 'preset' ? selection.periodo : CUSTOM}
              options={ANALITICA_PRESETS}
              onChange={(value) => choose({ kind: 'preset', periodo: readPreset(value) })}
            />
          </div>
          <div className="res-custom">
            <FilterChip pressed={selection.kind === 'custom'} onClick={() => setPicking(true)} aria-haspopup="dialog">
              Personalizado
            </FilterChip>
          </div>
          <p className="res-muted" aria-live="polite" data-testid="ana-periodo-nota">
            {periodLine(ready)}
          </p>
          {freshness ? (
            <p className="res-muted" data-testid="ana-actualizado">
              {freshness}
            </p>
          ) : null}
          {errorNote}
        </div>
      ) : null}
      {status}
      {query.isError ? <ErrorRetry title={query.data ? 'No se pudo actualizar' : 'No se pudo cargar la analítica de LinkedIn'} error={query.error} onRetry={retry} /> : null}
      {ready ? (
        <div className={stale ? 'res-body stale' : 'res-body'} aria-busy={stale || undefined}>
          <Resumen data={ready} />
          <div className="res-charts">
            <PorDia data={ready} metric={metric} onMetric={setMetric} />
            <Seguidores data={ready} />
          </div>
          <Publicaciones data={ready} />
          <Principales data={ready} />
          <Publico data={ready} />
        </div>
      ) : null}
      {picking && ready ? (
        <CustomRange
          data={ready}
          initial={selection.kind === 'custom' ? selection : { desde: ready.periodo.desde, hasta: ready.periodo.hasta }}
          onClose={() => setPicking(false)}
          onApply={(desde, hasta) => {
            setPicking(false);
            choose({ kind: 'custom', desde, hasta });
          }}
        />
      ) : null}
    </div>
  );
}

// ---------------------------------------------------------------- «Periodo personalizado»

function CustomRange({ data, initial, onClose, onApply }: { data: AnaliticaData; initial: { desde: string; hasta: string }; onClose: () => void; onApply: (desde: string, hasta: string) => void }) {
  const bounds = rangeBounds(data.limites);
  const [desde, setDesde] = useState(initial.desde);
  const [hasta, setHasta] = useState(initial.hasta);
  const [touched, setTouched] = useState(false);
  const check = checkCustomRange(desde, hasta, bounds);
  const errors = touched ? check : { desde: null, hasta: null, rango: null };
  const apply = (event: React.FormEvent) => {
    event.preventDefault();
    setTouched(true);
    if (check.ok) onApply(desde.trim(), hasta.trim());
  };
  return (
    <Modal title="Periodo personalizado" onClose={onClose}>
      <form className="confirm res-range" onSubmit={apply} noValidate data-testid="ana-rango">
        <p className="res-muted">{boundsLine(bounds)}</p>
        <DayField id="ana-desde" label="Desde" value={desde} min={bounds.min} max={bounds.max} error={errors.desde} onChange={setDesde} />
        <DayField id="ana-hasta" label="Hasta" value={hasta} min={bounds.min} max={bounds.max} error={errors.hasta} onChange={setHasta} />
        {errors.rango ? (
          <p className="field-error" role="alert">
            {errors.rango}
          </p>
        ) : null}
        <div className="confirm-actions">
          <Button variant="secondary" onClick={onClose}>
            Cancelar
          </Button>
          <Button type="submit" variant="primary">
            Ver este periodo
          </Button>
        </div>
      </form>
    </Modal>
  );
}

function DayField({ id, label, value, min, max, error, onChange }: { id: string; label: string; value: string; min: string; max: string; error: string | null; onChange: (value: string) => void }) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type="date"
        value={value}
        min={min}
        max={max}
        placeholder="AAAA-MM-DD"
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${id}-error` : undefined}
        onChange={(event) => onChange(event.target.value)}
      />
      {error ? (
        <p id={`${id}-error`} className="field-error">
          {error}
        </p>
      ) : null}
    </div>
  );
}

// ---------------------------------------------------------------- the blocks

function Resumen({ data }: { data: AnaliticaData }) {
  const totals = data.totales;
  const note = coverageNote(data);
  return (
    <Section label="Resumen del periodo">
      <div className="kpi-grid res-kpi-five">
        <KpiCard label="Impresiones" kpi={totals.impressions} deltaAsPercent />
        <KpiCard label="Interacciones" kpi={totals.engagements} deltaAsPercent />
        <KpiCard label="Seguidores nuevos" kpi={totals.new_followers} />
        <KpiCard label="Tasa de interacción" kpi={totals.engagement_rate} unit="percent" />
        <KpiCard label="Miembros alcanzados" kpi={totals.members_reached} deltaAsPercent />
      </div>
      {note ? (
        <div data-testid="ana-cobertura">
          <Note tone="info" role={null}>
            {note}
          </Note>
        </div>
      ) : null}
    </Section>
  );
}

/** Height of the daily chart (px) and the room left above the top of the scale and under the line. */
const CHART_HEIGHT = 140;
const INSET = 4;
const BASE = CHART_HEIGHT - INSET;

function yOf(point: SeriePoint): number {
  return INSET + ((point.y ?? 100) / 100) * (CHART_HEIGHT - INSET * 2);
}

/**
 * The days of the period as a line (inline SVG stretched to the width: x in %, y in px); a missing day breaks it, it is
 * never drawn as 0. A tap (or a click) reads the day under it; the arrow keys move from day to day.
 */
function DailyChart({ chart, metric }: { chart: SerieChart; metric: SerieMetric }) {
  const plot = useRef<HTMLDivElement>(null);
  const [picked, setPicked] = useState<number | null>(null);
  const point = picked === null ? null : (chart.points[picked] ?? null);
  const shapes = useMemo(
    () =>
      chart.segments.map((segment) => {
        const line = segment.map((p, i) => `${i ? 'L' : 'M'}${p.x.toFixed(2)} ${yOf(p).toFixed(1)}`).join('');
        return { line, area: `${line}L${segment.at(-1)!.x.toFixed(2)} ${BASE}L${segment[0]!.x.toFixed(2)} ${BASE}Z`, dot: segment.length === 1 ? segment[0]! : null };
      }),
    [chart],
  );
  const pickAt = (clientX: number) => {
    const rect = plot.current?.getBoundingClientRect();
    const found = nearestPoint(chart, rect && rect.width > 0 ? (clientX - rect.left) / rect.width : 0);
    setPicked(found ? chart.points.indexOf(found) : null);
  };
  const onKey = (event: KeyboardEvent<HTMLDivElement>) => {
    const last = chart.points.length - 1;
    let next: number | null = null;
    if (event.key === 'ArrowRight') next = picked === null ? 0 : Math.min(last, picked + 1);
    else if (event.key === 'ArrowLeft') next = picked === null ? last : Math.max(0, picked - 1);
    else if (event.key === 'Home') next = 0;
    else if (event.key === 'End') next = last;
    if (next === null) return;
    event.preventDefault();
    setPicked(next);
  };

  return (
    <div className="ana-daily">
      <p className="res-muted" aria-hidden="true">
        {chart.topText}
      </p>
      <div
        className="ana-chart"
        role="img"
        aria-label={chart.summary}
        tabIndex={0}
        data-testid="ana-grafico"
        onClick={(event) => pickAt(event.clientX)}
        onKeyDown={onKey}
      >
        <span className="ana-topline" aria-hidden="true" />
        <div ref={plot} className="ana-plot" aria-hidden="true">
          <svg className="ana-svg" viewBox={`0 0 100 ${CHART_HEIGHT}`} preserveAspectRatio="none" focusable="false">
            {shapes.map((shape, index) => (shape.dot ? null : <path key={index} d={shape.area} className="ana-area" />))}
            {shapes.map((shape, index) => (shape.dot ? null : <path key={`l${index}`} d={shape.line} className="ana-line" vectorEffect="non-scaling-stroke" />))}
          </svg>
          {shapes.map((shape, index) => (shape.dot ? <span key={`d${index}`} className="ana-dot" style={{ left: `${shape.dot.x}%`, top: `${yOf(shape.dot)}px` }} /> : null))}
          {point ? <span className="ana-cursor" style={{ left: `${point.x}%` }} /> : null}
          {point && point.y !== null ? <span className="ana-marker" style={{ left: `${point.x}%`, top: `${yOf(point)}px` }} /> : null}
        </div>
      </div>
      <div className="ana-axis" aria-hidden="true">
        <span>{chart.first ? shortDate(chart.first) : ''}</span>
        <span>{chart.last ? shortDate(chart.last) : ''}</span>
      </div>
      <p className={point ? 'ana-day' : 'ana-day res-muted'} aria-live="polite" data-testid="ana-dia">
        {point ? pointText(point, metric) : 'Toca el gráfico para ver un día.'}
      </p>
    </div>
  );
}

function PorDia({ data, metric, onMetric }: { data: AnaliticaData; metric: SerieMetric; onMetric: (metric: SerieMetric) => void }) {
  const chart = useMemo(() => serieChart(data.serie, metric), [data.serie, metric]);
  return (
    <ChartCard title="Por día" definition="Las cifras diarias que da LinkedIn, en días UTC. Un día sin dato corta la línea: nunca se dibuja como 0.">
      <Segmented<SerieMetric> label="Cifra del gráfico" value={metric} options={SERIE_METRICS} onChange={onMetric} />
      {chart.empty ? (
        <p className="res-muted">{chart.summary}</p>
      ) : (
        // A new period or figure starts without a day picked.
        <DailyChart key={`${data.periodo.desde}-${data.periodo.hasta}-${metric}`} chart={chart} metric={metric} />
      )}
    </ChartCard>
  );
}

function Seguidores({ data }: { data: AnaliticaData }) {
  const view = followersView(data.seguidores);
  const points = sparklinePoints(view.series);
  return (
    <ChartCard title="Seguidores" definition={data.seguidores.definition}>
      {view.total !== null ? (
        <div className="ana-followers" role="group" aria-label={view.spoken}>
          <p className="kpi-value" aria-hidden="true">
            {view.total}
          </p>
          {view.at ? (
            <p className="res-muted" aria-hidden="true">
              {view.at}
            </p>
          ) : null}
          {view.growth ? (
            <p className={`kpi-delta ${view.tone}`} aria-hidden="true">
              {view.growth}
            </p>
          ) : null}
          {points ? (
            <svg className="kpi-spark" aria-hidden="true" width="100%" height="28" viewBox="0 0 100 30" preserveAspectRatio="none">
              <polyline points={points} fill="none" stroke="currentColor" strokeWidth="2" vectorEffect="non-scaling-stroke" />
            </svg>
          ) : null}
        </div>
      ) : (
        <>
          <p className="kpi-value empty">
            <span aria-hidden="true">—</span>
            <span className="vh">Sin dato</span>
          </p>
          <p className="res-muted">{data.seguidores.unavailable_reason}</p>
        </>
      )}
    </ChartCard>
  );
}

function PostCard({ post, position }: { post: AnaliticaPost; position: number }) {
  const split = postAudienceSplit(post);
  return (
    <li className="res-postcard" data-testid={`ana-post-${position}`}>
      <p className="res-postcard-text">{postTitle(post)}</p>
      <p className="res-muted">{postAsOf(post)}</p>
      <dl className="res-stats">
        {postFigures(post).map((item) => (
          <div key={item.key}>
            <dt>{item.label}</dt>
            <dd>
              {item.text === '—' ? (
                <>
                  <span aria-hidden="true">—</span>
                  <span className="vh">sin dato</span>
                </>
              ) : (
                item.text
              )}
            </dd>
          </div>
        ))}
      </dl>
      {split ? <p className="res-muted">{split}</p> : null}
      <div className="ana-links">
        {post.piece_id ? (
          <Link to={`/calendario/pieza/${encodeURIComponent(post.piece_id)}`} className="res-link">
            Abrir la pieza
          </Link>
        ) : null}
        <ExternalLink href={post.url}>Ver en LinkedIn</ExternalLink>
      </div>
    </li>
  );
}

function Publicaciones({ data }: { data: AnaliticaData }) {
  const posts = data.posts.publicados;
  return (
    <Section label="Publicaciones del periodo" intro={posts.length ? `${publicationsCount(posts.length)}. ${data.posts.definition}` : undefined}>
      {posts.length ? (
        <ul className="res-postcards ana-posts" aria-label="Publicaciones del periodo">
          {posts.map((post, position) => (
            <PostCard key={post.post_urn || position} post={post} position={position} />
          ))}
        </ul>
      ) : (
        <p className="res-muted">Sin publicaciones en este periodo.</p>
      )}
    </Section>
  );
}

function Principales({ data }: { data: AnaliticaData }) {
  const top = data.posts.top_linkedin;
  return (
    <Section label="Principales según LinkedIn" intro={top ? topLine(top) : undefined}>
      {top ? (
        <div className="res-charts">
          <ChartCard title="Por impresiones">
            {top.por_impresiones.length ? <BarList label="Principales por impresiones" items={topBars(top.por_impresiones)} /> : <p className="res-muted">LinkedIn no dio ninguna.</p>}
          </ChartCard>
          <ChartCard title="Por interacciones">
            {top.por_interacciones.length ? <BarList label="Principales por interacciones" items={topBars(top.por_interacciones)} /> : <p className="res-muted">LinkedIn no dio ninguna.</p>}
          </ChartCard>
        </div>
      ) : (
        <p className="res-muted" data-testid="ana-top-motivo">
          {data.posts.top_unavailable_reason}
        </p>
      )}
    </Section>
  );
}

function Groups({ groups }: { groups: AnaliticaDemographicGroup[] }) {
  return (
    <>
      {groups.map((group, index) => (
        <div key={`${group.group}-${index}`} className="ana-group">
          <h4 className="ana-group-title">{group.group || 'Sin grupo'}</h4>
          <BarList label={group.group || 'Sin grupo'} items={demographicBars(group)} color="var(--color-azul-sprite)" />
        </div>
      ))}
    </>
  );
}

function Publico({ data }: { data: AnaliticaData }) {
  const { audiencia, contenido } = data.demografia;
  return (
    <Section label="Público">
      <div className="res-charts">
        <ChartCard title="Tus seguidores">
          {audiencia && audiencia.groups.length ? (
            <>
              <p className="res-muted">{audienceLine(audiencia)}</p>
              <Groups groups={audiencia.groups} />
            </>
          ) : (
            <p className="res-muted">LinkedIn aún no dio la demografía de tus seguidores.</p>
          )}
        </ChartCard>
        <ChartCard title="Quienes vieron tus publicaciones">
          {contenido && contenido.groups.length ? (
            <>
              <p className="res-muted">{contentLine(contenido)}</p>
              <Groups groups={contenido.groups} />
            </>
          ) : (
            <p className="res-muted">LinkedIn aún no dio la demografía de quienes vieron tus publicaciones.</p>
          )}
        </ChartCard>
      </div>
    </Section>
  );
}

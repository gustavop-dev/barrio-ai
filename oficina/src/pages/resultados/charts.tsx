// Charts of Resultados, plain HTML and CSS (no chart dependency): a card with an ⓘ definition (a bottom sheet on the
// phone, as the native app's InfoButton), a bar list, the 60/40 modality split and the impressions per post with the
// median line. The numbers come from compartido/src/logic/resultados.ts, the same rules as the app.
// Motion (MovResultados of the app): the bars of a card grow in a cascade the first time the card is on screen
// (resultados.css), only without reduced motion; the figures count (components/ui/CountUp.tsx).
import { useRef, useState, type CSSProperties, type ReactNode, type RefObject } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { barRows, impressionsChart, MODALITY_SPLIT_MISSING, modalitySplit } from '../../../../compartido/src/logic/resultados';
import type { Resultados } from '../../api/types';
import { MOTION_OK, useDefinition, useFirstShow } from '../../components/ui';
import { TOUCH, useMedia } from '../../lib/media';
import type { NegocioOn } from './types';

/** The classes that let the bars of `ref` grow once it is on screen (none with reduced motion). */
export function useGrow(ref: RefObject<Element | null>): string {
  const motion = useMedia(MOTION_OK);
  const shown = useFirstShow(ref, motion);
  if (!motion) return '';
  return shown ? 'res-motion is-shown' : 'res-motion';
}

/** A superficie card with an UPPERCASE title, an optional ⓘ and its content. */
export function ChartCard({ title, definition, formula, children, className }: { title: string; definition?: ReactNode; formula?: string | null; children: ReactNode; className?: string }) {
  const info = useDefinition({ label: title, definition, formula, className: 'res-info' });
  const ref = useRef<HTMLDivElement>(null);
  const grow = useGrow(ref);
  return (
    <div ref={ref} className={['res-card', className ?? '', grow].filter(Boolean).join(' ')}>
      <div className="res-card-head">
        <h3 className="res-card-title">{title}</h3>
        {info.button}
      </div>
      {info.panel}
      {children}
    </div>
  );
}

export interface BarItem {
  key: string;
  label: ReactNode;
  /** null is «sin dato» (a dash), never 0. */
  value: number | null;
  /** Text on the right; defaults to the number. */
  display?: string;
}

/** Horizontal bars relative to the largest value, like the Funnel but with any value format. */
export function BarList({ items, color, label }: { items: BarItem[]; color?: string; label: string }) {
  return (
    <ul className="funnel-steps res-bars" aria-label={label}>
      {barRows(items).map((item, index) => (
        <li key={item.key} className="funnel-step" style={{ '--i': index } as CSSProperties}>
          <div className="funnel-head">
            <span>{item.label}</span>
            <span>
              {item.text}
              {item.value === null ? <span className="vh">, sin dato</span> : null}
            </span>
          </div>
          <div className="funnel-track" aria-hidden="true">
            <div className="funnel-bar" style={{ width: `${item.width}%`, background: color }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

/** Stacked Startups / ProjectApp bar against the 60/40 target, marked with a line. */
export function ModalitySplit({ data }: { data: NegocioOn['modalidades'] }) {
  const view = modalitySplit(data);
  const { startups, projectapp, target } = view;
  const pendingNote = view.pendingNote ? <p className="res-muted">{view.pendingNote}</p> : null;
  if (startups === null || projectapp === null) {
    return (
      <>
        <p className="res-muted">{MODALITY_SPLIT_MISSING}</p>
        {pendingNote}
      </>
    );
  }
  return (
    <>
      <div className="res-split" role="img" aria-label={view.spoken}>
        <div className="res-split-bar">
          {startups > 0 ? <span className="res-split-a" style={{ width: `${startups}%` }} /> : null}
          {projectapp > 0 ? <span className="res-split-b" style={{ width: `${projectapp}%` }} /> : null}
        </div>
        <span className="res-split-target" style={{ left: `${target}%` }} />
      </div>
      <div className="res-legend" aria-hidden="true">
        <span className="res-legend-item">
          <span className="res-dot a" />
          {view.legendStartups}
        </span>
        <span className="res-legend-item">
          <span className="res-dot b" />
          {view.legendProjectapp}
        </span>
        <span className="res-legend-target">{view.legendTarget}</span>
      </div>
      {pendingNote}
    </>
  );
}

type Chart = Resultados['contenido']['chart'];

/** Half the space between two bars: less when there are many, so 90 days of posts still fit a phone. */
function halfGap(count: number): string {
  if (count > 45) return '0.5px';
  if (count > 24) return '1px';
  return '2px';
}

const pieceLink = (pieceId: string) => `/calendario/pieza/${encodeURIComponent(pieceId)}`;

/**
 * Impressions per post over the period with the median of the 4 previous weeks. With a mouse each bar is a link to its
 * piece (its figure in the tooltip and in its name). A finger cannot hover: there the first tap on a bar says its figure
 * under the chart, with «Abrir la pieza», and a second tap on it opens the piece. The bars fill the width edge to edge
 * (the gap is drawn inside each one), so every tap lands on a bar.
 */
export function ImpressionsChart({ chart, cut }: { chart: Chart; cut: '7d' | '24h' | null }) {
  const view = impressionsChart(chart, cut);
  const { title, reference, referenceHeight, bars, anyFallback } = view;
  const touch = useMedia(TOUCH);
  const navigate = useNavigate();
  const [picked, setPicked] = useState<string | null>(null);
  const current = touch ? (bars.find((bar) => bar.key === picked) ?? null) : null;
  const slotStyle = { '--half-gap': halfGap(bars.length) } as CSSProperties;

  return (
    <ChartCard title={title} definition={chart.definition}>
      {bars.length ? (
        <>
          <div className={current ? 'res-chart has-pick' : 'res-chart'} style={slotStyle}>
            {bars.map((bar) => {
              const shape = (
                <span
                  className={['res-bar', bar.above ? 'above' : 'below', bar.fallback ? 'fallback' : '', bar.empty ? 'empty' : ''].filter(Boolean).join(' ')}
                  style={{ height: `${bar.height}%` }}
                />
              );
              if (!touch) {
                return (
                  <Link key={bar.key} to={pieceLink(bar.pieceId)} className="res-bar-slot" aria-label={bar.label} title={bar.label}>
                    {shape}
                  </Link>
                );
              }
              const isPicked = bar.key === current?.key;
              return (
                <button
                  key={bar.key}
                  type="button"
                  className={isPicked ? 'res-bar-slot is-picked' : 'res-bar-slot'}
                  aria-label={bar.label}
                  aria-pressed={isPicked}
                  onClick={() => (isPicked ? navigate(pieceLink(bar.pieceId)) : setPicked(bar.key))}
                >
                  {shape}
                </button>
              );
            })}
            {referenceHeight !== null ? <span className="res-median" aria-hidden="true" style={{ bottom: `${referenceHeight}%` }} /> : null}
          </div>
          {touch ? (
            <p className="res-chart-readout" aria-live="polite">
              {current ? (
                <>
                  <span>{current.label}</span>
                  <Link to={pieceLink(current.pieceId)} className="res-link">
                    Abrir la pieza
                  </Link>
                </>
              ) : null}
            </p>
          ) : null}
          <div className="res-legend" aria-hidden="true">
            {reference !== null ? (
              <>
                <span className="res-legend-item">
                  <span className="res-dot a" />
                  Sobre la mediana
                </span>
                <span className="res-legend-item">
                  <span className="res-dot b" />
                  Bajo la mediana
                </span>
              </>
            ) : null}
            {anyFallback ? (
              <span className="res-legend-item">
                <span className="res-dot hatch" />A las 24 h (aún sin 7 días)
              </span>
            ) : null}
          </div>
          <p className="res-muted">{touch ? `${view.median} Toca una barra para ver sus impresiones y otra vez para abrir la pieza.` : view.caption}</p>
        </>
      ) : (
        <p className="res-muted">Sin posts publicados en el periodo.</p>
      )}
    </ChartCard>
  );
}

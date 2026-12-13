import type { CSSProperties, ReactNode } from 'react';
import { funnelRows, type FunnelStepInput } from '../../../../compartido/src/logic/resultados';
import { CountUp } from './CountUp';

/** A step: null is «sin dato» (shown as —), never 0. The bar rules are shared with the native app. */
export type FunnelStep = FunnelStepInput;

export interface FunnelProps {
  steps: FunnelStep[];
  /** «3 · 75 %»: conversion from the previous step. Off for plain distributions (roles). */
  showConversion?: boolean;
  /** Bar colour: 0ff1ce-hondo by default; 'var(--color-azul-sprite)' for distributions. */
  color?: string;
  /** Under the bars, e.g. «Cerrada sin acuerdo: 1» or the discarded contacts. */
  aside?: ReactNode;
}

/**
 * Horizontal bars with their count and the conversion between steps. Widths are relative to the largest step. The counts
 * count up as the KPI figures (CountUp.tsx); `--i` places each bar in the cascade of a view that grows them
 * (resultados.css).
 */
export function Funnel({ steps, showConversion = true, color, aside }: FunnelProps) {
  return (
    <div className="funnel">
      <ol className="funnel-steps">
        {funnelRows(steps, showConversion).map((row, index) => (
          <li key={row.key} className="funnel-step" style={{ '--i': index } as CSSProperties}>
            <div className="funnel-head">
              <span>{row.label}</span>
              <span>
                {row.value === null ? row.valueText : <CountUp value={row.value} text={row.valueText} />}
                {row.conversion !== null ? ` · ${row.conversion} %` : null}
              </span>
            </div>
            <div className="funnel-track" role="img" aria-label={row.spoken}>
              <div className="funnel-bar" style={{ width: `${row.width}%`, background: color }} />
            </div>
          </li>
        ))}
      </ol>
      {aside ? <p className="funnel-aside">{aside}</p> : null}
    </div>
  );
}

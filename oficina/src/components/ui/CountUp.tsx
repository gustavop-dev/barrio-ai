// Figures that count, as the native app's Resultados (MovResultados, movil/src/resultados/CountUp.tsx): the first time
// a figure is on screen it counts up from 0 (600 ms); when it changes (another period, another modality, a refresh) it
// counts from the figure shown to the new one (400 ms). The last frame is the figure exactly as the screen writes it,
// and screen readers only ever get that final figure. One React render per frame, only while it moves.
// Motion only when the browser says the person did not ask to reduce it: with reduced motion (and in the tests, where no
// media query matches) the figure is simply there. «Sin dato» never comes through here: it is a dash, never a count.
import { useEffect, useRef, useState, type RefObject } from 'react';
import { formatKpiValue, type KpiUnit } from '../../../../compartido/src/logic/resultados';
import { useMedia } from '../../lib/media';

/** Motion is on only where this matches. */
export const MOTION_OK = '(prefers-reduced-motion: no-preference)';
/** The first count, from 0 (resultsTimings.countFirst of the app). */
export const COUNT_FIRST_MS = 600;
/** A count from the figure shown to a new one (resultsTimings.count, TOK.slow). */
export const COUNT_MS = 400;

/** True once `ref` has been on screen; at once when `enabled` is false or there is no IntersectionObserver. */
export function useFirstShow(ref: RefObject<Element | null>, enabled = true): boolean {
  const [seen, setSeen] = useState(false);
  const instant = !enabled || typeof IntersectionObserver === 'undefined';
  useEffect(() => {
    if (instant || seen) return;
    const element = ref.current;
    if (!element) return;
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) {
        setSeen(true);
        observer.disconnect();
      }
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, [instant, seen, ref]);
  return instant || seen;
}

/** Decimals a figure counts with: those its final value is written with. */
function countDecimals(value: number, unit: KpiUnit): number {
  if (unit === 'usd') return 2;
  return Number.isInteger(value) ? 0 : 1;
}

/** A figure on its way to `value`, rounded and written like the final one («1.520», «3,5 %», «3,10 USD»). */
export function countFrame(current: number, value: number, unit: KpiUnit = 'number'): string {
  const factor = 10 ** countDecimals(value, unit);
  return formatKpiValue(Math.round(current * factor) / factor, unit);
}

/** ease-out, close to the app's `enter` easing (cubic-bezier(0.2, 0, 0, 1)). */
function easeOut(t: number): number {
  return 1 - (1 - t) ** 3;
}

export interface CountUpProps {
  value: number;
  /** The final figure as the screen writes it (formatKpiValue). */
  text: string;
  unit?: KpiUnit;
}

/** A figure that counts to `value`: from 0 the first time it is on screen, from the figure shown afterwards. */
export function CountUp({ value, text, unit = 'number' }: CountUpProps) {
  const motion = useMedia(MOTION_OK);
  const ref = useRef<HTMLSpanElement>(null);
  const shown = useFirstShow(ref, motion);
  // The figure mid-count, and the last value a count reached (null before the first one).
  const [frame, setFrame] = useState<number | null>(null);
  const [reached, setReached] = useState<number | null>(null);
  const live = useRef(0);
  const first = useRef(true);

  useEffect(() => {
    if (!motion || !shown) return;
    const from = live.current;
    const duration = first.current ? COUNT_FIRST_MS : COUNT_MS;
    first.current = false;
    let start: number | null = null;
    let raf = 0;
    const step = (now: number) => {
      start ??= now;
      const t = from === value ? 1 : Math.min(1, (now - start) / duration);
      const at = from + (value - from) * easeOut(t);
      live.current = at;
      if (t < 1) {
        setFrame(at);
        raf = requestAnimationFrame(step);
      } else {
        live.current = value;
        setFrame(null);
        setReached(value);
      }
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [value, shown, motion]);

  const moving = motion && (frame !== null || reached !== value);
  // Still, it is just the text (it reads as one with what follows: «3 · 75 %»).
  if (!moving) return <>{text}</>;
  return (
    <span ref={ref} className="countup">
      <span aria-hidden="true" style={{ fontVariantNumeric: 'tabular-nums' }}>
        {countFrame(frame ?? reached ?? 0, value, unit)}
      </span>
      <span className="vh">{text}</span>
    </span>
  );
}

// Horizontal paging for the phone's week strip and month (the app's Pager.tsx): once the finger clearly moves sideways
// the page follows it, with the previous and next pages drawn beside it; past PAGER.commitFraction of the width (or a
// flick) it snaps to the neighbour, otherwise it slides back. Turning the page moves only the period on screen, never
// the selected day. A touch that starts at the left edge is left to iOS (in the installed app that edge goes back), and
// a mostly vertical one to the page scroll and the pull to refresh. Screen readers and keyboards have «Semana
// anterior» / «Semana siguiente» (the page's own buttons), which turn it without the slide.
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { flushSync } from 'react-dom';
import { matchesMedia, REDUCED_MOTION } from '../../lib/media';

/** The app's gestures.pager (movil/src/theme/motion.ts), in CSS pixels and px/ms. */
export const PAGER = {
  /** Horizontal travel before the page follows the finger. */
  activeOffsetX: 16,
  /** Vertical travel that leaves the touch to the page scroll instead. */
  failOffsetY: 14,
  /** Travel that turns the page when the finger lifts (fraction of the width). */
  commitFraction: 0.25,
  /** Or a flick this fast (px/ms: 700 points per second). */
  commitVelocity: 0.7,
  /** A touch that starts this close to the left edge of the screen is the system's (back in the installed app). */
  edge: 24,
  /** The snap to a page or back (ms). */
  snapMs: 260,
  /** Space between two pages while they slide (calendario.css, .cal-pager-page.previous / .next). */
  gap: 16,
  /** A finger held still this long (ms) before it lifts is no flick. */
  flickWindow: 100,
} as const;

export type PageOffset = -1 | 0 | 1;

/** Whether a released drag turns the page, and which way (1: next, -1: previous). Pure, so it can be tested. */
export function pageDirection(translationX: number, velocityX: number, width: number): 1 | -1 | 0 {
  if (width <= 0) return 0;
  if (translationX <= -width * PAGER.commitFraction || (velocityX <= -PAGER.commitVelocity && translationX < 0)) return 1;
  if (translationX >= width * PAGER.commitFraction || (velocityX >= PAGER.commitVelocity && translationX > 0)) return -1;
  return 0;
}

export interface PagerProps {
  /** The page at `offset` from the one on screen. */
  renderPage: (offset: PageOffset) => ReactNode;
  /** A key per page (its period): the page that slid in keeps its element when it becomes the current one. */
  pageKey: (offset: PageOffset) => string;
  /** The page turned: move the period on screen by one week or month. */
  onShift: (direction: 1 | -1) => void;
  className?: string;
}

interface Drag {
  x: number;
  y: number;
  /** null until the touch is clearly horizontal (true) or vertical (false). */
  horizontal: boolean | null;
  dx: number;
  lastX: number;
  lastT: number;
  velocity: number;
}

export function Pager({ renderPage, pageKey, onShift, className }: PagerProps) {
  const frame = useRef<HTMLDivElement>(null);
  const track = useRef<HTMLDivElement>(null);
  /** The neighbours are drawn only while a page is moving. */
  const [moving, setMoving] = useState(false);
  const latest = useRef(onShift);
  useEffect(() => {
    latest.current = onShift;
  });

  const place = useCallback((x: number, animate: boolean) => {
    const node = track.current;
    if (!node) return;
    node.style.transition = animate ? `transform ${PAGER.snapMs}ms cubic-bezier(0.2, 0.8, 0.2, 1)` : 'none';
    node.style.transform = x ? `translate3d(${x}px, 0, 0)` : '';
  }, []);

  useEffect(() => {
    const node = frame.current;
    if (!node) return;
    let drag: Drag | null = null;
    let settling: number | null = null;

    /** The page has slid to `direction` (0: back): the period turns and the track is back at rest under the new page. */
    const land = (direction: 1 | -1 | 0) => {
      settling = null;
      if (direction) flushSync(() => latest.current(direction));
      place(0, false);
      setMoving(false);
    };

    const onStart = (event: TouchEvent) => {
      const touch = event.touches[0];
      if (settling !== null || event.touches.length !== 1 || !touch) {
        drag = null;
        return;
      }
      // iOS standalone apps go back with a swipe from the left edge: never take it.
      if (touch.clientX < PAGER.edge) {
        drag = null;
        return;
      }
      drag = { x: touch.clientX, y: touch.clientY, horizontal: null, dx: 0, lastX: touch.clientX, lastT: event.timeStamp, velocity: 0 };
    };

    const onMove = (event: TouchEvent) => {
      const touch = event.touches[0];
      if (!drag || !touch || event.touches.length !== 1) return;
      const dx = touch.clientX - drag.x;
      const dy = touch.clientY - drag.y;
      if (drag.horizontal === null) {
        if (Math.abs(dy) > PAGER.failOffsetY && Math.abs(dy) >= Math.abs(dx)) {
          drag.horizontal = false;
          return;
        }
        if (Math.abs(dx) < PAGER.activeOffsetX || Math.abs(dx) <= Math.abs(dy)) return;
        drag.horizontal = true;
        setMoving(true);
      }
      if (!drag.horizontal) return;
      // Ours now: the page does not scroll while the week follows the finger.
      if (event.cancelable) event.preventDefault();
      const elapsed = event.timeStamp - drag.lastT;
      if (elapsed > 0) drag.velocity = (touch.clientX - drag.lastX) / elapsed;
      drag.lastX = touch.clientX;
      drag.lastT = event.timeStamp;
      drag.dx = dx;
      place(dx, false);
    };

    const onEnd = (event: TouchEvent) => {
      const released = drag;
      drag = null;
      if (!released?.horizontal) return;
      const width = track.current?.clientWidth ?? 0;
      const velocity = event.timeStamp - released.lastT > PAGER.flickWindow ? 0 : released.velocity;
      const direction = pageDirection(released.dx, velocity, width);
      if (matchesMedia(REDUCED_MOTION) || !width) {
        land(direction);
        return;
      }
      place(-direction * (width + PAGER.gap), true);
      // A timer, not transitionend: the page lands even if the transition never reports back.
      settling = window.setTimeout(() => land(direction), PAGER.snapMs);
    };

    node.addEventListener('touchstart', onStart, { passive: true });
    node.addEventListener('touchmove', onMove, { passive: false });
    node.addEventListener('touchend', onEnd);
    node.addEventListener('touchcancel', onEnd);
    return () => {
      if (settling !== null) window.clearTimeout(settling);
      node.removeEventListener('touchstart', onStart);
      node.removeEventListener('touchmove', onMove);
      node.removeEventListener('touchend', onEnd);
      node.removeEventListener('touchcancel', onEnd);
    };
  }, [place]);

  const offsets: PageOffset[] = moving ? [-1, 0, 1] : [0];
  return (
    <div ref={frame} className={['cal-pager', className ?? ''].filter(Boolean).join(' ')}>
      <div ref={track} className="cal-pager-track">
        {offsets.map((offset) =>
          offset === 0 ? (
            <div key={pageKey(0)} className="cal-pager-page">
              {renderPage(0)}
            </div>
          ) : (
            <div key={pageKey(offset)} className={offset < 0 ? 'cal-pager-page side previous' : 'cal-pager-page side next'} aria-hidden="true">
              {renderPage(offset)}
            </div>
          ),
        )}
      </div>
    </div>
  );
}

// A Bandeja card that a finger can swipe on the phone, as in the app (movil/src/turno/SwipeableCard.tsx): right runs its
// primary action, left is «Más tarde» on a question. The card follows the finger; past the commit point, or with a
// flick, it flies off when the finger lifts (the action runs) or springs back. Every swipe has its button too.
//
// It stays out of the way of everything else: only a finger (never a mouse) and only a clearly sideways move start it
// (`touch-action: pan-y` leaves vertical moves to the page scroll and to pull-to-refresh), never from the left edge
// (the system's back gesture) nor from a field being typed in.
import { useRef, type PointerEvent as ReactPointerEvent, type ReactNode } from 'react';
import { IconCheck } from '../../components/icons';
import { matchesMedia, REDUCED_MOTION } from '../../lib/media';
import { commitSide, dragOffset, revealProgress, SWIPE, swipeStarts, type SwipeSide } from './swipe';

/**
 * Where a swipe never starts: text being typed or selected, and a sheet or modal that the card opened. Those render
 * inside the card (no portal), so their pointer events bubble up here: a sideways drag on the sheet is not a swipe of
 * the card behind it.
 */
const NO_SWIPE = 'input, textarea, select, [contenteditable="true"], [role="dialog"], [aria-modal="true"]';

interface Drag {
  id: number;
  x0: number;
  y0: number;
  lastX: number;
  lastT: number;
  /** Horizontal speed, px/s. */
  vx: number;
  dx: number;
  width: number;
  active: boolean;
}

export interface SwipeableCardProps {
  children: ReactNode;
  /** Off: a plain wrapper (desktop, an expired card). */
  enabled: boolean;
  /** Label of the right swipe (the primary action), or null. */
  rightLabel: string | null;
  /** Label of the left swipe («Más tarde»), or null. */
  leftLabel: string | null;
  /** Runs the swipe. Resolves true when the card leaves the list (it stays off screen), false to bring it back. */
  onSwipe: (side: SwipeSide) => Promise<boolean>;
}

function IconReloj({ size = 22 }: { size?: number }) {
  return (
    <svg aria-hidden="true" focusable="false" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </svg>
  );
}

export function SwipeableCard({ children, enabled, rightLabel, leftLabel, onSwipe }: SwipeableCardProps) {
  const root = useRef<HTMLDivElement>(null);
  const card = useRef<HTMLDivElement>(null);
  const drag = useRef<Drag | null>(null);
  const quietUntil = useRef(0);
  // From a committed swipe until its action settles: the slot the card left behind takes no second swipe.
  const busy = useRef(false);
  const sides = { right: Boolean(rightLabel), left: Boolean(leftLabel) };
  const on = enabled && (sides.right || sides.left);

  /** Draws the card at `x` (with the settle transition when it is let go) and the action it reveals. */
  const paint = (x: number, settle: boolean, width: number) => {
    const node = card.current;
    const box = root.current;
    if (!node || !box) return;
    node.classList.toggle('settling', settle);
    node.style.transform = x ? `translateX(${x}px)` : '';
    box.dataset.dir = x > 0 ? 'right' : x < 0 ? 'left' : '';
    box.style.setProperty('--turno-reveal', String(0.6 + 0.4 * revealProgress(x, width)));
  };

  const onPointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (!on || busy.current || event.pointerType !== 'touch' || !event.isPrimary || drag.current) return;
    if (event.clientX < SWIPE.edge) return;
    if (event.target instanceof Element && event.target.closest(NO_SWIPE)) return;
    const width = root.current?.offsetWidth || window.innerWidth;
    drag.current = { id: event.pointerId, x0: event.clientX, y0: event.clientY, lastX: event.clientX, lastT: performance.now(), vx: 0, dx: 0, width, active: false };
  };

  const onPointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    const d = drag.current;
    if (!d || event.pointerId !== d.id) return;
    const dx = event.clientX - d.x0;
    if (!d.active) {
      const starts = swipeStarts(dx, event.clientY - d.y0);
      if (starts === false) drag.current = null;
      if (!starts) return;
      d.active = true;
      try {
        root.current?.setPointerCapture?.(event.pointerId);
      } catch {
        // jsdom and old browsers: the card still gets the moves while the finger stays on it.
      }
    }
    const now = performance.now();
    const dt = now - d.lastT;
    if (dt > 0) d.vx = 0.8 * (((event.clientX - d.lastX) / dt) * 1000) + 0.2 * d.vx;
    d.lastX = event.clientX;
    d.lastT = now;
    d.dx = dx;
    paint(dragOffset(dx, d.width, sides), false, d.width);
  };

  const onPointerUp = (event: ReactPointerEvent<HTMLDivElement>) => {
    const d = drag.current;
    if (!d || event.pointerId !== d.id) return;
    drag.current = null;
    if (!d.active) return;
    // The lift that ends a swipe is not a tap on the button under the finger.
    quietUntil.current = Date.now() + 400;
    const side: SwipeSide | null = commitSide(d.dx, d.vx, d.width, sides);
    if (!side) return paint(0, true, d.width);
    const reduced = matchesMedia(REDUCED_MOTION);
    paint((side === 'right' ? 1 : -1) * d.width * 1.1, !reduced, d.width);
    const settle = (stays: boolean) => {
      busy.current = false;
      if (!stays) paint(0, true, d.width);
    };
    busy.current = true;
    window.setTimeout(() => void onSwipe(side).then(settle, () => settle(false)), reduced ? 0 : SWIPE.exitMs);
  };

  const onPointerCancel = (event: ReactPointerEvent<HTMLDivElement>) => {
    const d = drag.current;
    if (!d || event.pointerId !== d.id) return;
    drag.current = null;
    if (d.active) paint(0, true, d.width);
  };

  if (!on) return <div className="turno-swipe">{children}</div>;
  return (
    <div
      ref={root}
      className="turno-swipe"
      data-swipe="on"
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerCancel={onPointerCancel}
      onClickCapture={(event) => {
        if (Date.now() >= quietUntil.current) return;
        event.preventDefault();
        event.stopPropagation();
      }}
    >
      <div className="turno-swipe-under" aria-hidden="true">
        {rightLabel ? (
          <span className="turno-swipe-side right">
            <IconCheck size={22} />
            <span>{rightLabel}</span>
          </span>
        ) : null}
        {leftLabel ? (
          <span className="turno-swipe-side left">
            <span>{leftLabel}</span>
            <IconReloj size={22} />
          </span>
        ) : null}
      </div>
      <div
        ref={card}
        className="turno-swipe-card"
        onTransitionEnd={(event) => {
          if (event.target === event.currentTarget) event.currentTarget.classList.remove('settling');
        }}
      >
        {children}
      </div>
    </div>
  );
}

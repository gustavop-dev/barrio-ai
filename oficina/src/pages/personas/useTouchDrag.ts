// The opportunity drag of the phone list (Personas › Oportunidades), as the native app's (movil/src/personas/
// Oportunidades.tsx): hold a card still for a moment and it lifts and follows the finger, every stage shows as a drop
// zone, the page scrolls near the top and bottom edges, and letting go over another stage moves the card there.
// The «Etapa» selector stays the accessible way; the desktop board keeps its mouse drag.
//
// Touch events, not pointer events: a long press must leave the page's scroll alone until it fires, and only a
// non-passive touchmove can hold the page still afterwards. Until the press fires nothing is cancelled, so a finger that
// moves is a scroll (or a pull to refresh) as always; once a card is lifted its moves are cancelled and stopped before
// the pull to refresh hears them. A second finger, a scroll that already began, the page hiding or unmounting cancel
// it. A touch that starts in the left edge (iOS back), on a control, or inside a dialog never starts one.
import { useCallback, useEffect, useRef, useState, type TouchEvent as ReactTouchEvent } from 'react';
import { autoScrollDelta, stageAt, type DropZone } from '../../../../compartido/src/logic/drag';

/** Hold this long before the card lifts (the app's gestures.drag.longPressMs). */
export const LONG_PRESS_MS = 400;
/** A finger that moves farther than this before the press fires is scrolling; below the pull to refresh's 8 px, so
 * a pull never starts while a press is still waiting. */
const MOVE_TOLERANCE = 6;
/** Touches that start this close to the left edge belong to iOS (back). */
const EDGE_GUARD = 24;
/** Distance from the top or bottom of the visible list where a lifted card scrolls the page, and its speed (px/s). */
const AUTO_SCROLL_EDGE = 80;
const AUTO_SCROLL_SPEED = 700;
/** Half the gap between stage groups: a finger in the gap counts for the closest group. */
const ZONE_SLACK = 12;
/** The finger has to travel this far after the lift before the page scrolls under it: a thumb that only drifts near an
 * edge does not send the list running. */
const AUTO_SCROLL_TRAVEL = 24;
const NO_START = 'select, button, input, textarea, label, [role="dialog"], [aria-modal="true"]';

export interface DragGhost {
  /** The lifted card's box when it lifted: the ghost keeps its width and the finger's hold on it. */
  left: number;
  width: number;
  grab: number;
}

export interface TouchDrag {
  /** The id of the lifted card, or null. */
  dragging: string | null;
  /** The stage under the finger while dragging ('' over none). */
  hover: string;
  ghost: DragGhost | null;
  /** The ghost's ref callback: it is moved without re-rendering. */
  holdGhost: (node: HTMLElement | null) => void;
  /** Props of a draggable card. */
  cardProps: (id: string) => { onTouchStart: (event: ReactTouchEvent<HTMLElement>) => void; onContextMenu: (event: { preventDefault: () => void }) => void };
}

interface Pending {
  id: string;
  card: HTMLElement;
  startX: number;
  startY: number;
  timer: number;
}

interface Active {
  id: string;
  fingerY: number;
  /** Whether the finger (or the page under it) moved since the card lifted: a press let go in place drops nowhere. */
  moved: boolean;
  /** What the page scrolled to keep the card under the finger when it lifted; given back if it is let go in place. */
  shift: number;
  /** The finger travelled enough for the edges to scroll the page. */
  travelled: boolean;
  lastFrame: number;
  frame: number;
}

/** The visible part of the page between the top bar and the bottom bar. */
function visibleBand(): { top: number; height: number } {
  const bar = document.querySelector('.topbar')?.getBoundingClientRect();
  const nav = document.querySelector('.bottomnav')?.getBoundingClientRect();
  const top = bar && bar.height > 0 ? bar.bottom : 0;
  const bottom = nav && nav.height > 0 ? nav.top : window.innerHeight;
  return { top, height: Math.max(0, bottom - top) };
}

/**
 * `zones()` gives the drop zones on screen (viewport coordinates); `canStart(id)` refuses a card whose move is still
 * on its way; `onDrop(id, stage)` is called once per drop over a stage (the caller ignores its own stage).
 */
export function useTouchDrag({
  enabled,
  zones,
  canStart,
  onDrop,
}: {
  enabled: boolean;
  zones: () => DropZone[];
  canStart: (id: string) => boolean;
  onDrop: (id: string, stage: string) => void;
}): TouchDrag {
  const [dragging, setDragging] = useState<string | null>(null);
  const [hover, setHover] = useState('');
  const [ghost, setGhost] = useState<DragGhost | null>(null);
  const pending = useRef<Pending | null>(null);
  const active = useRef<Active | null>(null);
  const hovered = useRef('');
  const ghostNode = useRef<HTMLElement | null>(null);
  const ghostBox = useRef<DragGhost | null>(null);
  const latest = useRef({ zones, canStart, onDrop });
  useEffect(() => {
    latest.current = { zones, canStart, onDrop };
  });

  const place = useCallback((fingerY: number) => {
    const node = ghostNode.current;
    const box = ghostBox.current;
    if (node && box) node.style.transform = `translate3d(0, ${Math.round(fingerY - box.grab)}px, 0) scale(1.03)`;
  }, []);

  const hoverAt = useCallback((fingerY: number) => {
    const stage = stageAt(latest.current.zones(), fingerY, ZONE_SLACK);
    if (stage !== hovered.current) {
      hovered.current = stage;
      setHover(stage);
    }
  }, []);

  // `listeners` holds the document listeners of the touch under way, so finish() can take them off.
  const listeners = useRef<(() => void) | null>(null);

  /** Ends the press or the drag; `drop` says whether a lifted card lands where the finger is. */
  const finish = useCallback((drop: boolean) => {
    const press = pending.current;
    if (press) window.clearTimeout(press.timer);
    pending.current = null;
    const lifted = active.current;
    active.current = null;
    if (lifted) cancelAnimationFrame(lifted.frame);
    listeners.current?.();
    listeners.current = null;
    if (!lifted) return;
    const stage = hovered.current;
    hovered.current = '';
    ghostBox.current = null;
    setDragging(null);
    setHover('');
    setGhost(null);
    if (!lifted.moved && lifted.shift) window.scrollBy(0, -lifted.shift);
    if (drop && stage && lifted.moved) latest.current.onDrop(lifted.id, stage);
  }, []);

  const lift = useCallback(() => {
    const press = pending.current;
    if (!press) return;
    pending.current = null;
    const box = press.card.getBoundingClientRect();
    const grab = { left: box.left, width: box.width, grab: press.startY - box.top };
    ghostBox.current = grab;
    const state: Active = { id: press.id, fingerY: press.startY, moved: false, shift: 0, travelled: false, lastFrame: performance.now(), frame: 0 };
    active.current = state;
    setGhost(grab);
    setDragging(press.id);
    hovered.current = '';
    // The groups re-render as drop zones first (the empty stages appear and push the list); the page scrolls by what
    // the card moved, so it stays under the finger and the stage read there is its own, not whichever group slid in.
    const card = press.card;
    requestAnimationFrame(() => {
      if (active.current !== state) return;
      if (card.isConnected) {
        const shift = card.getBoundingClientRect().top - box.top;
        if (Math.abs(shift) >= 1) {
          const before = window.scrollY;
          window.scrollBy(0, shift);
          state.shift = window.scrollY - before;
        }
      }
      hoverAt(state.fingerY);
    });
    // Near the top or bottom edge the page scrolls under the lifted card.
    const tick = (now: number) => {
      if (active.current !== state) return;
      const band = visibleBand();
      // Only a finger that has travelled scrolls the page: a still or drifting press near an edge would otherwise slide
      // another stage under it and drop there.
      const delta = !state.travelled ? 0 : autoScrollDelta(state.fingerY, band.top, band.height, AUTO_SCROLL_EDGE, AUTO_SCROLL_SPEED, Math.min(64, now - state.lastFrame));
      state.lastFrame = now;
      if (delta) {
        const max = Math.max(0, document.documentElement.scrollHeight - window.innerHeight);
        const target = Math.min(max, Math.max(0, window.scrollY + delta));
        if (Math.abs(target - window.scrollY) >= 0.5) {
          window.scrollTo(0, target);
          hoverAt(state.fingerY);
        }
      }
      state.frame = requestAnimationFrame(tick);
    };
    state.frame = requestAnimationFrame(tick);
  }, [hoverAt]);

  // Nothing survives the page going away, hiding or the list turning into the desktop board.
  useEffect(() => {
    if (!enabled) finish(false);
    const cancel = () => finish(false);
    const onHidden = () => {
      if (document.visibilityState === 'hidden') finish(false);
    };
    window.addEventListener('blur', cancel);
    document.addEventListener('visibilitychange', onHidden);
    return () => {
      window.removeEventListener('blur', cancel);
      document.removeEventListener('visibilitychange', onHidden);
      finish(false);
    };
  }, [enabled, finish]);

  const onTouchStart = useCallback(
    (id: string, event: ReactTouchEvent<HTMLElement>) => {
      if (!enabled || pending.current || active.current || event.touches.length !== 1) return;
      const touch = event.touches[0]!;
      const target = event.target instanceof Element ? event.target : null;
      if (!target || target.closest(NO_START) || touch.clientX < EDGE_GUARD) return;
      if (!latest.current.canStart(id)) return;
      const start = { x: touch.clientX, y: touch.clientY };

      // Capture on the document: these run before the pull to refresh's own listeners, which a lifted card stops.
      const onMove = (move: TouchEvent) => {
        const finger = move.touches[0];
        if (!finger || move.touches.length > 1) return finish(false);
        if (pending.current) {
          if (Math.hypot(finger.clientX - start.x, finger.clientY - start.y) > MOVE_TOLERANCE) finish(false);
          return;
        }
        const state = active.current;
        if (!state) return;
        // The page already took this touch for a scroll: let it go.
        if (!move.cancelable) return finish(false);
        move.preventDefault();
        move.stopPropagation();
        if (Math.abs(finger.clientY - start.y) > MOVE_TOLERANCE) state.moved = true;
        if (Math.abs(finger.clientY - start.y) > AUTO_SCROLL_TRAVEL) state.travelled = true;
        state.fingerY = finger.clientY;
        place(finger.clientY);
        hoverAt(finger.clientY);
      };
      const onEnd = (end: TouchEvent) => {
        if (active.current) {
          // No click (a link under the finger) after a drag.
          if (end.cancelable) end.preventDefault();
          finish(end.type === 'touchend');
        } else finish(false);
      };
      document.addEventListener('touchmove', onMove, { capture: true, passive: false });
      document.addEventListener('touchend', onEnd, { capture: true, passive: false });
      document.addEventListener('touchcancel', onEnd, { capture: true, passive: false });
      listeners.current = () => {
        document.removeEventListener('touchmove', onMove, { capture: true });
        document.removeEventListener('touchend', onEnd, { capture: true });
        document.removeEventListener('touchcancel', onEnd, { capture: true });
      };
      pending.current = { id, card: event.currentTarget, startX: start.x, startY: start.y, timer: window.setTimeout(lift, LONG_PRESS_MS) };
    },
    [enabled, finish, hoverAt, lift, place],
  );

  const holdGhost = useCallback(
    (node: HTMLElement | null) => {
      ghostNode.current = node;
      if (node && active.current) place(active.current.fingerY);
    },
    [place],
  );

  const cardProps = useCallback(
    (id: string) => ({
      onTouchStart: (event: ReactTouchEvent<HTMLElement>) => onTouchStart(id, event),
      // Android's long press opens the link menu: not while a card is being held.
      onContextMenu: (event: { preventDefault: () => void }) => {
        if (enabled && (pending.current || active.current)) event.preventDefault();
      },
    }),
    [enabled, onTouchStart],
  );

  return { dragging, hover, ghost, holdGhost, cardProps };
}

// The full-screen photo viewer, as the native app's (movil/src/fotos/PhotoViewer.tsx): swipe between photos, pinch or
// double-tap to zoom, drag the zoomed photo around, and drag an unzoomed photo up or down to close; the counter and
// the close button on top, the photo's state at the bottom. On a desktop the arrows, Esc and the buttons do the same.
// Its limits are the app's (motion.ts: gestures.zoom and gestures.viewer).
//
// One finger goes through pointer events (touch-action: none on the stage), two make a pinch. The page behind does not
// scroll (scrollLock) and the browser's own pinch is held off (gesturestart, two-finger touchmove). A touch that
// starts at the left edge is iOS's (back), never a swipe here. Focus goes in on open and comes back on close.
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react';
import { sameOrigin, type PhotoOutput } from '../../api/capturas';
import { IconCerrar, IconChevronLeft, IconChevronRight } from '../../components/icons';
import { lockScroll } from '../../components/ui/scrollLock';
import { matchesMedia, REDUCED_MOTION } from '../../lib/media';
import { photoName } from './photo';
import './viewer.css';

/** gestures.zoom of the app. */
const MAX_SCALE = 4;
const DOUBLE_TAP_SCALE = 2.5;
const DOUBLE_TAP_MS = 250;
/** gestures.viewer of the app: a vertical drag past ACTIVE_Y closes past DISMISS_DISTANCE (or fast); sideways past
 * PAGE_X is the pager's. Velocities in px/ms. */
const ACTIVE_Y = 16;
const PAGE_X = 14;
const DISMISS_DISTANCE = 140;
const DISMISS_VELOCITY = 1;
const DRAG_FADE = 0.4;
/** A swipe past this share of the width, or this fast, turns the page. */
const PAGE_SHARE = 0.2;
const PAGE_VELOCITY = 0.5;
const SETTLE_MS = 220;
const EDGE_GUARD = 24;
/** A tap moves less than this. */
const TAP_SLOP = 10;
const FOCUSABLE = 'button:not([disabled]), [href], [tabindex]:not([tabindex="-1"])';

interface Point {
  x: number;
  y: number;
}

type Mode = 'idle' | 'pending' | 'page' | 'dismiss' | 'pan' | 'pinch';

interface Gesture {
  mode: Mode;
  start: Point;
  startTime: number;
  /** The last moves, for the release's speed. */
  trail: { x: number; y: number; t: number }[];
  pinch: { distance: number; scale: number; mid: Point; x: number; y: number } | null;
  pan: { x: number; y: number } | null;
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

function distance(a: Point, b: Point): number {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

function velocity(trail: Gesture['trail']): Point {
  const last = trail[trail.length - 1];
  const first = trail.find((item) => last && last.t - item.t <= 100) ?? trail[0];
  if (!last || !first || last.t === first.t) return { x: 0, y: 0 };
  return { x: (last.x - first.x) / (last.t - first.t), y: (last.y - first.y) / (last.t - first.t) };
}

export interface PhotoViewerProps {
  photos: readonly PhotoOutput[];
  /** The photo shown first. */
  index: number;
  /** The photo on screen changed. */
  onIndex?: (index: number) => void;
  onClose: () => void;
}

export function PhotoViewer({ photos, index, onIndex, onClose }: PhotoViewerProps) {
  const root = useRef<HTMLDivElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const track = useRef<HTMLDivElement>(null);
  const image = useRef<HTMLImageElement | null>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const [current, setCurrent] = useState(() => clamp(index, 0, Math.max(0, photos.length - 1)));
  const [zoomed, setZoomed] = useState(false);
  const view = useRef({ scale: 1, x: 0, y: 0, drag: 0 });
  const pointers = useRef(new Map<number, Point>());
  const gesture = useRef<Gesture>({ mode: 'idle', start: { x: 0, y: 0 }, startTime: 0, trail: [], pinch: null, pan: null });
  const lastTap = useRef<{ t: number; x: number; y: number } | null>(null);
  const turning = useRef(false);
  const turnTimer = useRef<number | undefined>(undefined);
  const latest = useRef({ onClose, onIndex });
  useLayoutEffect(() => {
    latest.current = { onClose, onIndex };
  });
  // The list can shrink under the viewer (a reload): it stays on a photo that exists.
  if (photos.length && current > photos.length - 1) setCurrent(photos.length - 1);
  const photo = photos[current];
  const reduced = matchesMedia(REDUCED_MOTION);

  const size = () => {
    const box = stage.current?.getBoundingClientRect();
    return { width: box?.width || window.innerWidth, height: box?.height || window.innerHeight };
  };

  /** Puts the current photo where the view says, without a re-render. */
  const paint = useCallback(
    (animate = false) => {
      const { scale, x, y, drag } = view.current;
      const img = image.current;
      if (img) {
        img.style.transition = animate && !reduced ? `transform ${SETTLE_MS}ms ease-out, opacity ${SETTLE_MS}ms ease-out` : 'none';
        img.style.transform = scale === 1 && x === 0 && y === 0 && drag === 0 ? '' : `translate3d(${x}px, ${y + drag}px, 0) scale(${scale})`;
        img.style.opacity = drag ? String(1 - DRAG_FADE * Math.min(1, Math.abs(drag) / DISMISS_DISTANCE)) : '';
      }
      root.current?.style.setProperty('--viewer-shade', String(drag ? 1 - 0.5 * Math.min(1, Math.abs(drag) / DISMISS_DISTANCE) : 1));
    },
    [reduced],
  );

  const moveTrack = useCallback(
    (offset: number, animate = false) => {
      const node = track.current;
      if (!node) return;
      node.style.transition = animate && !reduced ? `transform ${SETTLE_MS}ms ease-out` : 'none';
      node.style.transform = offset ? `translate3d(${offset}px, 0, 0)` : '';
    },
    [reduced],
  );

  const setZoom = useCallback(
    (scale: number, x: number, y: number, animate: boolean) => {
      view.current = { ...view.current, scale, x, y };
      paint(animate);
      setZoomed(scale > 1);
    },
    [paint],
  );

  /** Keeps a zoomed photo covering the stage: no empty border past its edges. */
  const settle = useCallback(() => {
    const { scale, x, y } = view.current;
    if (scale <= 1.01) {
      setZoom(1, 0, 0, true);
      return;
    }
    const { width, height } = size();
    const maxX = (width * (scale - 1)) / 2;
    const maxY = (height * (scale - 1)) / 2;
    setZoom(scale, clamp(x, -maxX, maxX), clamp(y, -maxY, maxY), true);
  }, [setZoom]);

  /** Shows photo `next` (one step), sliding there unless motion is reduced. */
  const step = useCallback(
    (delta: number) => {
      const next = current + delta;
      if (turning.current) return;
      if (next < 0 || next >= photos.length) {
        moveTrack(0, true);
        return;
      }
      const { width } = size();
      const finish = () => {
        turning.current = false;
        view.current = { scale: 1, x: 0, y: 0, drag: 0 };
        setZoomed(false);
        setCurrent(next);
        latest.current.onIndex?.(next);
      };
      if (reduced) {
        moveTrack(0);
        finish();
        return;
      }
      turning.current = true;
      moveTrack(-delta * width, true);
      turnTimer.current = window.setTimeout(finish, SETTLE_MS);
    },
    [current, photos.length, moveTrack, reduced],
  );

  // The new page starts centred and unzoomed.
  useLayoutEffect(() => {
    moveTrack(0);
    paint();
  }, [current, moveTrack, paint]);

  // Open: the page holds still, the browser's own pinch is off, focus comes in; close: all of it back.
  useEffect(() => {
    const node = root.current;
    const previous = document.activeElement as HTMLElement | null;
    const unlock = lockScroll(node);
    const noPinch = (event: Event) => event.preventDefault();
    const noTwoFingers = (event: TouchEvent) => {
      if (event.touches.length > 1 && event.cancelable) event.preventDefault();
    };
    node?.addEventListener('gesturestart', noPinch);
    node?.addEventListener('touchmove', noTwoFingers, { passive: false });
    closeButton.current?.focus({ preventScroll: true });
    return () => {
      window.clearTimeout(turnTimer.current);
      node?.removeEventListener('gesturestart', noPinch);
      node?.removeEventListener('touchmove', noTwoFingers);
      unlock();
      if (previous && previous !== document.body && previous.isConnected) previous.focus?.({ preventScroll: true });
    };
  }, []);

  const toggleZoom = (at: Point) => {
    if (view.current.scale > 1) {
      setZoom(1, 0, 0, true);
      return;
    }
    const box = stage.current?.getBoundingClientRect();
    const { width, height } = size();
    const px = at.x - (box?.left ?? 0);
    const py = at.y - (box?.top ?? 0);
    const maxX = (width * (DOUBLE_TAP_SCALE - 1)) / 2;
    const maxY = (height * (DOUBLE_TAP_SCALE - 1)) / 2;
    setZoom(DOUBLE_TAP_SCALE, clamp((width / 2 - px) * (DOUBLE_TAP_SCALE - 1), -maxX, maxX), clamp((height / 2 - py) * (DOUBLE_TAP_SCALE - 1), -maxY, maxY), true);
  };

  const startPinch = () => {
    const [a, b] = [...pointers.current.values()];
    if (!a || !b) return;
    gesture.current.mode = 'pinch';
    gesture.current.pinch = { distance: Math.max(1, distance(a, b)), scale: view.current.scale, mid: { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }, x: view.current.x, y: view.current.y };
    view.current.drag = 0;
    moveTrack(0);
  };

  const onPointerDown = (event: PointerEvent<HTMLDivElement>) => {
    if (turning.current || (event.pointerType === 'mouse' && event.button !== 0)) return;
    // iOS's back swipe starts at the left edge.
    if (event.pointerType === 'touch' && pointers.current.size === 0 && event.clientX < EDGE_GUARD) return;
    pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
    // A press on the photo takes the focus off the buttons: it stays in the viewer, so Esc and the arrows keep working.
    if (!root.current?.contains(document.activeElement)) root.current?.focus({ preventScroll: true });
    try {
      event.currentTarget.setPointerCapture?.(event.pointerId);
    } catch {
      // jsdom: the stage still gets the moves.
    }
    if (pointers.current.size === 2) {
      startPinch();
      return;
    }
    if (pointers.current.size > 2) return;
    gesture.current = {
      mode: 'pending',
      start: { x: event.clientX, y: event.clientY },
      startTime: event.timeStamp || performance.now(),
      trail: [{ x: event.clientX, y: event.clientY, t: event.timeStamp || performance.now() }],
      pinch: null,
      pan: view.current.scale > 1 ? { x: view.current.x, y: view.current.y } : null,
    };
  };

  const onPointerMove = (event: PointerEvent<HTMLDivElement>) => {
    if (!pointers.current.has(event.pointerId)) return;
    pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
    const state = gesture.current;
    if (state.mode === 'pinch') {
      const [a, b] = [...pointers.current.values()];
      const pinch = state.pinch;
      if (!a || !b || !pinch) return;
      const scale = clamp((pinch.scale * distance(a, b)) / pinch.distance, 1, MAX_SCALE);
      const mid = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
      view.current = { ...view.current, scale, x: pinch.x + (mid.x - pinch.mid.x), y: pinch.y + (mid.y - pinch.mid.y) };
      paint();
      return;
    }
    const dx = event.clientX - state.start.x;
    const dy = event.clientY - state.start.y;
    state.trail.push({ x: event.clientX, y: event.clientY, t: event.timeStamp || performance.now() });
    if (state.trail.length > 12) state.trail.shift();
    if (state.mode === 'pending') {
      if (view.current.scale > 1) {
        if (Math.hypot(dx, dy) > 3) state.mode = 'pan';
      } else if (Math.abs(dx) > PAGE_X && Math.abs(dx) > Math.abs(dy)) {
        state.mode = photos.length > 1 ? 'page' : 'idle';
      } else if (Math.abs(dy) > ACTIVE_Y && Math.abs(dy) > Math.abs(dx)) {
        state.mode = 'dismiss';
      }
    }
    if (state.mode === 'pan' && state.pan) {
      view.current = { ...view.current, x: state.pan.x + dx, y: state.pan.y + dy };
      paint();
    } else if (state.mode === 'page') {
      // Past the first or the last photo the track resists.
      const atEnd = (dx > 0 && current === 0) || (dx < 0 && current === photos.length - 1);
      moveTrack(atEnd ? dx * 0.35 : dx);
    } else if (state.mode === 'dismiss') {
      view.current.drag = dy;
      paint();
    }
  };

  const onPointerEnd = (event: PointerEvent<HTMLDivElement>) => {
    if (!pointers.current.has(event.pointerId)) return;
    pointers.current.delete(event.pointerId);
    const state = gesture.current;
    const cancelled = event.type === 'pointercancel';
    if (state.mode === 'pinch') {
      if (pointers.current.size === 1) {
        // One finger stays: it goes on moving the zoomed photo.
        const [rest] = [...pointers.current.values()];
        settle();
        gesture.current = { mode: 'pan', start: rest!, startTime: performance.now(), trail: [], pinch: null, pan: { x: view.current.x, y: view.current.y } };
      } else if (pointers.current.size === 0) {
        settle();
        gesture.current.mode = 'idle';
      }
      return;
    }
    if (pointers.current.size > 0) return;
    const dx = event.clientX - state.start.x;
    const dy = event.clientY - state.start.y;
    const speed = velocity(state.trail);
    // `state` is the gesture itself: its mode is read before it goes back to idle.
    const mode = state.mode;
    state.mode = 'idle';
    if (mode === 'pan') {
      settle();
      return;
    }
    if (mode === 'page') {
      const { width } = size();
      const turn = !cancelled && (Math.abs(dx) > width * PAGE_SHARE || Math.abs(speed.x) > PAGE_VELOCITY);
      if (turn) step(dx < 0 ? 1 : -1);
      else moveTrack(0, true);
      return;
    }
    if (mode === 'dismiss') {
      if (!cancelled && (Math.abs(dy) > DISMISS_DISTANCE || Math.abs(speed.y) > DISMISS_VELOCITY)) {
        latest.current.onClose();
        return;
      }
      view.current.drag = 0;
      paint(true);
      return;
    }
    // A tap: two of them close together zoom in (or back out).
    if (cancelled || mode !== 'pending' || Math.hypot(dx, dy) > TAP_SLOP) return;
    const now = event.timeStamp || performance.now();
    const previous = lastTap.current;
    if (previous && now - previous.t <= DOUBLE_TAP_MS && Math.hypot(event.clientX - previous.x, event.clientY - previous.y) < 40) {
      lastTap.current = null;
      toggleZoom({ x: event.clientX, y: event.clientY });
    } else {
      lastTap.current = { t: now, x: event.clientX, y: event.clientY };
    }
  };

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      latest.current.onClose();
    } else if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
      event.preventDefault();
      step(event.key === 'ArrowRight' ? 1 : -1);
    } else if (event.key === 'Tab') {
      const items = Array.from(root.current?.querySelectorAll<HTMLElement>(FOCUSABLE) ?? []);
      const first = items[0];
      const last = items[items.length - 1];
      if (!first || !last) return;
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
  };

  const slide = (offset: number) => {
    const item = photos[current + offset];
    if (!item) return null;
    const src = sameOrigin(item.url);
    return (
      <div key={item.id} className="pv-slide" style={{ transform: offset ? `translate3d(${offset * 100}%, 0, 0)` : undefined }} aria-hidden={offset ? true : undefined}>
        {src ? (
          <img
            ref={
              offset === 0
                ? (node) => {
                    image.current = node;
                  }
                : undefined
            }
            src={src}
            alt={offset === 0 ? photoName(item) : ''}
            draggable={false}
          />
        ) : null}
      </div>
    );
  };

  const label = photo ? `${photoName(photo)}. Foto ${current + 1} de ${photos.length}` : 'Foto';

  return (
    <div ref={root} className={zoomed ? 'photo-viewer zoomed' : 'photo-viewer'} role="dialog" aria-modal="true" aria-label="Foto a pantalla completa" tabIndex={-1} onKeyDown={onKeyDown} data-no-pull>
      <div
        ref={stage}
        className="pv-stage"
        role="group"
        aria-label={label}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerEnd}
        onPointerCancel={onPointerEnd}
      >
        <div ref={track} className="pv-track">
          {slide(-1)}
          {slide(0)}
          {slide(1)}
        </div>
      </div>
      <div className="pv-top">
        <p className="pv-count" aria-live="polite">
          {photos.length > 1 ? `${current + 1} de ${photos.length}` : ''}
        </p>
        <button ref={closeButton} type="button" className="pv-button" aria-label="Cerrar" onClick={onClose}>
          <IconCerrar size={24} />
        </button>
      </div>
      {photos.length > 1 ? (
        <>
          <button type="button" className="pv-button pv-nav prev" aria-label="Foto anterior" disabled={current === 0} onClick={() => step(-1)}>
            <IconChevronLeft size={24} />
          </button>
          <button type="button" className="pv-button pv-nav next" aria-label="Foto siguiente" disabled={current === photos.length - 1} onClick={() => step(1)}>
            <IconChevronRight size={24} />
          </button>
        </>
      ) : null}
      {photo ? (
        <div className="pv-bottom">
          <p>
            {photo.label}
            {photo.used_in?.text ? ` · ${photo.used_in.text}` : ''}
          </p>
        </div>
      ) : null}
    </div>
  );
}

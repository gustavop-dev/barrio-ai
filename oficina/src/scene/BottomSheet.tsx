// The Oficina's panel over the bottom of the screen, as the native app's SnapSheet (movil/src/components/ui/SnapSheet.tsx
// with fitViewportToSnap): it opens at half the room between the bars and its handle drags it to nearly all of it (a
// rubber band past that) or down to close; a release goes to the snap its speed points at (the projection and the close
// threshold are the shared sheet's, components/ui/DialogSheet). Not modal: there is no backdrop and the scene above it
// can still be moved and tapped. It also closes with «Cerrar» and Esc. On the phone it slides away before closing and
// holds the page while open, so a toast moves to the top instead of covering it.
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type MutableRefObject, type PointerEvent, type ReactNode } from 'react';
import { IconCerrar } from '../components/icons';
import { SHEET_CLOSE_BELOW, SHEET_EXIT_MS, SHEET_PROJECTION_MS } from '../components/ui/DialogSheet';
import { lockScroll } from '../components/ui/scrollLock';

/** The open heights, as fractions of the room between the bars (the native app's sheetMotion.snaps). */
export const SHEET_HALF = 0.5;
export const SHEET_FULL = 0.9;
export const SHEET_SNAPS = [SHEET_HALF, SHEET_FULL] as const;
export type SheetSnap = (typeof SHEET_SNAPS)[number];
/** The handle moves this far before it drags (the native app's officeGestures.sheetActivation). */
export const SHEET_ACTIVATION_PX = 8;
/** Past the full height the sheet follows this fraction of the finger (motion.ts RUBBER). */
const RUBBER = 0.35;
/** A snap glides in this long (the native app's FIRM spring settles in about as much). */
export const SHEET_SNAP_MS = 260;
/** The finger's speed is measured over its last moves within this window (ms). */
const VELOCITY_WINDOW_MS = 100;

/**
 * Where a released sheet settles: 0 closes it, otherwise one of `snaps`. `position` is its height as a fraction of the
 * room, `velocity` in fractions of the room per ms (upwards > 0). As the native app's settleSnap, with the shared
 * sheet's projection (SHEET_PROJECTION_MS) and close threshold (SHEET_CLOSE_BELOW of the lowest snap).
 */
export function settleSnap(position: number, velocity: number, snaps: readonly number[] = SHEET_SNAPS): number {
  const projected = position + velocity * SHEET_PROJECTION_MS;
  const lowest = snaps[0] ?? 1;
  if (projected < lowest * SHEET_CLOSE_BELOW) return 0;
  let best = lowest;
  for (const snap of snaps) if (Math.abs(snap - projected) < Math.abs(best - projected)) best = snap;
  return best;
}

/** Past `limit` a drag gives less and less. */
export function rubberBand(value: number, limit: number): number {
  return value <= limit ? value : limit + (value - limit) * RUBBER;
}

/** The room between the top bar (and its banners) and the bottom bar, where the sheet lives. */
function measureRoom(): number {
  const head = document.querySelector('.shell-head')?.getBoundingClientRect();
  const nav = document.querySelector('.bottomnav')?.getBoundingClientRect();
  const top = head && head.height ? head.bottom : 0;
  const bottom = nav && nav.height ? nav.top : window.innerHeight;
  return Math.max(0, bottom - top);
}

interface Sample {
  y: number;
  t: number;
}

/** The finger's speed in px/ms (down > 0) over its last moves; none from a single move (a tap, a test's one step). */
export function dragVelocity(samples: readonly Sample[]): number {
  const last = samples[samples.length - 1];
  if (!last || samples.length < 3) return 0;
  const first = samples.find((sample) => last.t - sample.t <= VELOCITY_WINDOW_MS) ?? last;
  const elapsed = last.t - first.t;
  return elapsed > 0 ? (last.y - first.y) / elapsed : 0;
}

export interface BottomSheetProps {
  /** id of the panel's heading. */
  labelledBy: string;
  onClose: () => void;
  children: ReactNode;
  sheetRef?: MutableRefObject<HTMLElement | null>;
  /** Told the snap it rests on (the Oficina stops its scene while the sheet covers it). */
  onSnap?: (snap: SheetSnap) => void;
  /** The phone: it slides away before closing and holds the page while open. */
  phone?: boolean;
  /** With reduced motion it jumps between heights. */
  reduced?: boolean;
}

export function BottomSheet({ labelledBy, onClose, children, sheetRef, onSnap, phone = false, reduced = false }: BottomSheetProps) {
  const own = useRef<HTMLElement | null>(null);
  const [snap, setSnap] = useState<SheetSnap>(SHEET_HALF);
  const [room, setRoom] = useState(0);
  const drag = useRef<{ startY: number; startHeight: number; pointer: number; moved: boolean; samples: Sample[]; position: number } | null>(null);
  const frame = useRef(0);
  const closing = useRef(false);
  const exitTimer = useRef(0);
  const latest = useRef({ onClose, onSnap, phone, reduced, room });
  useEffect(() => {
    latest.current = { onClose, onSnap, phone, reduced, room };
  });

  /** Writes the height (px); `animate` glides there. Only writes: nothing is measured while it moves. */
  const place = useCallback((height: number, animate: boolean, ms = SHEET_SNAP_MS) => {
    const node = own.current;
    if (!node) return;
    node.style.transition = animate && !latest.current.reduced ? `height ${ms}ms var(--ease-enter, cubic-bezier(0.2, 0, 0, 1))` : 'none';
    node.style.height = `${Math.max(0, height)}px`;
  }, []);

  const finish = useCallback(() => {
    latest.current.onClose();
  }, []);

  /** «Cerrar», Esc or a drag down: on the phone the sheet slides down first (a timer ends it: no transition event). */
  const dismiss = useCallback(() => {
    if (closing.current) return;
    if (!latest.current.phone || latest.current.reduced || !own.current) {
      finish();
      return;
    }
    closing.current = true;
    own.current.classList.add('closing');
    place(0, true, SHEET_EXIT_MS);
    exitTimer.current = window.setTimeout(finish, SHEET_EXIT_MS);
  }, [finish, place]);
  useEffect(() => () => window.clearTimeout(exitTimer.current), []);

  /** The room and snap the height was last written for. */
  const placed = useRef('');
  const go = useCallback(
    (target: SheetSnap) => {
      placed.current = `${latest.current.room}:${target}`;
      setSnap(target);
      place(latest.current.room * target, true);
    },
    [place],
  );

  // The room, now and when the window changes (a rotation, a banner under the top bar).
  useLayoutEffect(() => {
    const update = () => setRoom(measureRoom());
    update();
    window.addEventListener('resize', update);
    return () => window.removeEventListener('resize', update);
  }, []);

  // Opening grows from nothing to the half snap; afterwards the height follows the room (a snap places itself).
  useLayoutEffect(() => {
    const node = own.current;
    const key = `${room}:${snap}`;
    if (!node || !room || placed.current === key || drag.current?.moved || closing.current) return;
    const first = placed.current === '';
    placed.current = key;
    if (first && !reduced) {
      place(0, false);
      void node.getBoundingClientRect().height;
      place(room * snap, true);
      return;
    }
    place(room * snap, false);
  }, [room, snap, place, reduced]);

  useEffect(() => {
    latest.current.onSnap?.(snap);
  }, [snap]);

  useEffect(() => {
    const previous = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    own.current?.focus({ preventScroll: true });
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') dismiss();
    };
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      if (previous && previous !== document.body && previous.isConnected) previous.focus({ preventScroll: true });
    };
  }, [dismiss]);

  // The phone's page is held while the panel is open: the toast goes to the top, nothing reloads under it.
  useEffect(() => (phone ? lockScroll(own.current) : undefined), [phone]);
  useEffect(() => () => cancelAnimationFrame(frame.current), []);

  const onPointerDown = (event: PointerEvent<HTMLDivElement>) => {
    if (closing.current || (event.target as Element).closest('.of-sheet-close')) return;
    if (event.pointerType === 'mouse' && event.button !== 0) return;
    const height = room * snap;
    drag.current = { startY: event.clientY, startHeight: height, pointer: event.pointerId, moved: false, samples: [{ y: event.clientY, t: event.timeStamp }], position: snap };
  };
  const onPointerMove = (event: PointerEvent<HTMLDivElement>) => {
    const current = drag.current;
    if (!current || current.pointer !== event.pointerId) return;
    const moved = event.clientY - current.startY;
    if (!current.moved) {
      if (Math.abs(moved) < SHEET_ACTIVATION_PX) return;
      // Only a real drag takes the pointer: a tap on the handle stays a click.
      current.moved = true;
      event.currentTarget.setPointerCapture?.(event.pointerId);
      own.current?.classList.add('dragging');
    }
    current.samples.push({ y: event.clientY, t: event.timeStamp });
    while (current.samples.length > 3 && event.timeStamp - current.samples[0]!.t > VELOCITY_WINDOW_MS) current.samples.shift();
    const span = Math.max(1, room);
    current.position = Math.max(0, rubberBand((current.startHeight - moved) / span, SHEET_FULL));
    if (frame.current || typeof requestAnimationFrame !== 'function') {
      if (typeof requestAnimationFrame !== 'function') place(current.position * span, false);
      return;
    }
    frame.current = requestAnimationFrame(() => {
      frame.current = 0;
      if (drag.current) place(drag.current.position * span, false);
    });
  };
  const onPointerEnd = (event: PointerEvent<HTMLDivElement>, canceled: boolean) => {
    const current = drag.current;
    if (!current || current.pointer !== event.pointerId) return;
    drag.current = null;
    own.current?.classList.remove('dragging');
    if (!current.moved) return;
    cancelAnimationFrame(frame.current);
    frame.current = 0;
    const span = Math.max(1, room);
    const position = Math.max(0, rubberBand((current.startHeight - (event.clientY - current.startY)) / span, SHEET_FULL));
    // The speed comes from the moves alone: the release repeats the last position, and a finger that stopped before
    // lifting has none.
    const last = current.samples[current.samples.length - 1];
    const stale = !last || event.timeStamp - last.t > VELOCITY_WINDOW_MS;
    const velocity = stale ? 0 : -dragVelocity(current.samples) / span;
    const target = canceled ? snap : settleSnap(position, velocity);
    if (target === 0) {
      dismiss();
      return;
    }
    go(target as SheetSnap);
  };

  const full = snap === SHEET_FULL;
  return (
    <section
      ref={(node) => {
        own.current = node;
        if (sheetRef) sheetRef.current = node;
      }}
      className="of-sheet"
      data-no-pull
      data-snap={full ? 'full' : 'half'}
      role="dialog"
      aria-modal="false"
      aria-labelledby={labelledBy}
      tabIndex={-1}
    >
      <div
        className="of-sheet-grip"
        data-testid="sheet-grip"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={(event) => onPointerEnd(event, false)}
        onPointerCancel={(event) => onPointerEnd(event, true)}
      >
        <button
          type="button"
          className="of-sheet-handle"
          aria-label={full ? 'Media pantalla' : 'Ampliar'}
          title={full ? 'Media pantalla' : 'Ampliar'}
          onClick={() => go(full ? SHEET_HALF : SHEET_FULL)}
        >
          <span aria-hidden="true" />
        </button>
        <button type="button" className="of-sheet-close" aria-label="Cerrar" onClick={dismiss}>
          <IconCerrar size={20} />
        </button>
      </div>
      <div className="of-sheet-body">{children}</div>
    </section>
  );
}

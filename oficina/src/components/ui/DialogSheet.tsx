// The one sheet of the office (MovHojas in the native app: movil/src/components/ui/Sheet.tsx). Modal, ConfirmModal and
// the capture and photo sheets are built on it.
//
// On a phone (below 640px) it is a bottom sheet: it slides up, its handle and its header ([data-sheet-grab]) drag it
// down, and a release past half its height (projected with the finger's speed) or a tap on the backdrop slides it away
// and closes it. With the keyboard open it sits on the visible part of the screen (visualViewport), so the focused
// field and the actions stay above the keyboard. From 640px it is the centred card it always was. Everywhere: focus
// goes in and stays in, Esc closes, focus returns where it was, and the page behind does not scroll (scrollLock).
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type MouseEvent, type PointerEvent, type ReactNode } from 'react';
import { matchesMedia, PHONE_SHEETS, REDUCED_MOTION, TOUCH } from '../../lib/media';
import { lockScroll } from './scrollLock';

const FOCUSABLE = 'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';
const INTERACTIVE = 'button, a, input, textarea, select, label, summary, [role="button"], [role="link"]';

/** MovHojas: a release projected this far ahead (ms of the finger's speed)… */
export const SHEET_PROJECTION_MS = 150;
/** …that ends below this fraction of the sheet's height closes it; otherwise it goes back up. */
export const SHEET_CLOSE_BELOW = 0.5;
/** How long the sheet takes to slide away (ui.css uses the same). */
export const SHEET_EXIT_MS = 200;
/** The keyboard is open when it hides more than this of the layout viewport. */
const KEYBOARD_MIN = 80;

/** Where a released drag goes: true closes. `offset` is how far down it was dragged, `velocity` in px/ms (down > 0). */
export function releaseCloses(offset: number, velocity: number, height: number): boolean {
  return offset + velocity * SHEET_PROJECTION_MS > Math.max(1, height) * SHEET_CLOSE_BELOW;
}

/** Past the top the sheet resists (rubber band): it follows a fraction of the finger. */
function rubberBand(offset: number): number {
  return offset >= 0 ? offset : -Math.sqrt(-offset) * 2;
}

/** The visible part of the screen while the iOS keyboard is open (null when it is closed). */
export interface KeyboardViewport {
  top: number;
  height: number;
}

/**
 * The visual viewport while the on-screen keyboard is open. iOS does not shrink the layout viewport for the keyboard,
 * so a bottom-anchored `position: fixed` panel ends up under it; this is the box to place it in instead.
 */
export function useKeyboardViewport(enabled: boolean): KeyboardViewport | null {
  const [box, setBox] = useState<KeyboardViewport | null>(null);
  useEffect(() => {
    const viewport = typeof window !== 'undefined' ? window.visualViewport : null;
    if (!enabled || !viewport) return;
    const update = () => {
      const hidden = window.innerHeight - viewport.height - viewport.offsetTop;
      setBox((current) => {
        if (hidden <= KEYBOARD_MIN) return current ? null : current;
        const next = { top: Math.round(viewport.offsetTop), height: Math.round(viewport.height) };
        return current && current.top === next.top && current.height === next.height ? current : next;
      });
    };
    update();
    viewport.addEventListener('resize', update);
    viewport.addEventListener('scroll', update);
    return () => {
      viewport.removeEventListener('resize', update);
      viewport.removeEventListener('scroll', update);
    };
  }, [enabled]);
  return enabled ? box : null;
}

/** Scrolls `container` (not the page) just enough to show `element` with a margin. */
function revealInside(container: HTMLElement, element: HTMLElement, margin = 16) {
  const box = container.getBoundingClientRect();
  const target = element.getBoundingClientRect();
  if (target.top < box.top + margin) container.scrollTop -= box.top + margin - target.top;
  else if (target.bottom > box.bottom - margin) container.scrollTop += target.bottom - (box.bottom - margin);
}

/** The open sheets, innermost last: only the top one answers the keyboard. */
const stack: object[] = [];
const stackListeners = new Set<() => void>();

/** How many sheets and modals are open (the Oficina stops its scene under them). */
export function openDialogSheets(): number {
  return stack.length;
}

/** Calls `listener` whenever a sheet or a modal opens or goes; returns the unsubscribe. */
export function subscribeDialogSheets(listener: () => void): () => void {
  stackListeners.add(listener);
  return () => {
    stackListeners.delete(listener);
  };
}

export interface DialogSheetProps {
  /** Accessible name («Captura para el equipo»), or `labelledBy` with the id of the title. */
  label?: string;
  labelledBy?: string;
  /** id of the element that explains the consequence, for aria-describedby. */
  describedBy?: string;
  onClose: () => void;
  /** While true (a request in flight, a confirmation on top) Esc, the backdrop and the drag do nothing. */
  suspended?: boolean;
  /**
   * Asked before a close from the backdrop, Esc or the drag: false keeps the sheet in place and calls onClose at once, so
   * the caller can ask first («¿Cerrar sin enviar?») without the sheet sliding away and back.
   */
  canClose?: () => boolean;
  /** `backdrop` + `modal` (Modal) or `sheet-backdrop` + `sheet …` (capture, photos). */
  backdropClassName: string;
  panelClassName: string;
  /** On open, focus the first field or button (Modal) or the panel. Touch devices always focus the panel: no keyboard jump. */
  initialFocus?: 'field' | 'panel';
  children: ReactNode;
}

export function DialogSheet({
  label,
  labelledBy,
  describedBy,
  onClose,
  suspended = false,
  canClose,
  backdropClassName,
  panelClassName,
  initialFocus = 'panel',
  children,
}: DialogSheetProps) {
  const panel = useRef<HTMLDivElement>(null);
  const backdrop = useRef<HTMLDivElement>(null);
  const latest = useRef({ onClose, suspended, canClose });
  const mounted = useRef(true);
  const closing = useRef(false);
  const pressStart = useRef<'backdrop' | 'panel' | null>(null);
  const drag = useRef<{ pointerId: number; startY: number; lastY: number; lastT: number; velocity: number; offset: number } | null>(null);
  const [phone] = useState(() => matchesMedia(PHONE_SHEETS));
  const keyboard = useKeyboardViewport(phone);
  useLayoutEffect(() => {
    latest.current = { onClose, suspended, canClose };
  });

  /** Moves the panel (and fades the backdrop) without a re-render; `animate` slides instead of following the finger. */
  const place = useCallback((offset: number, animate: boolean) => {
    const node = panel.current;
    if (!node) return;
    node.style.transition = animate ? `transform ${SHEET_EXIT_MS}ms ease` : 'none';
    node.style.transform = offset ? `translateY(${offset}px)` : '';
    const shade = backdrop.current;
    if (shade) {
      const height = node.getBoundingClientRect().height || window.innerHeight;
      shade.style.transition = animate ? `background-color ${SHEET_EXIT_MS}ms ease` : 'none';
      shade.style.setProperty('--sheet-shade', String(Math.max(0, Math.min(1, 1 - offset / height))));
    }
  }, []);

  /** Slides away and closes; if the owner keeps it open (it asks first, or is busy), it comes back up. */
  const dismiss = useCallback(() => {
    const { suspended: busy, canClose: ask, onClose: close } = latest.current;
    if (busy || closing.current) return;
    if (ask && !ask()) {
      place(0, true);
      close();
      return;
    }
    const node = panel.current;
    if (!phone || !node || matchesMedia(REDUCED_MOTION)) {
      close();
      return;
    }
    closing.current = true;
    place((node.getBoundingClientRect().height || window.innerHeight) + 20, true);
    window.setTimeout(() => {
      latest.current.onClose();
      window.setTimeout(() => {
        closing.current = false;
        if (mounted.current) place(0, true);
      }, 60);
    }, SHEET_EXIT_MS);
  }, [phone, place]);

  useEffect(() => {
    mounted.current = true;
    const token = {};
    stack.push(token);
    stackListeners.forEach((listener) => listener());
    const previous = document.activeElement as HTMLElement | null;
    const node = panel.current;
    const touch = matchesMedia(TOUCH);
    const first =
      initialFocus === 'field' && !touch
        ? (node?.querySelector<HTMLElement>('textarea:not([disabled]), input:not([disabled]), select:not([disabled])') ??
          node?.querySelector<HTMLElement>('button:not([disabled]):not([data-skip-focus])'))
        : null;
    (first ?? node)?.focus({ preventScroll: true });
    const unlock = lockScroll(node);

    const onKey = (event: KeyboardEvent) => {
      if (stack[stack.length - 1] !== token || !node) return;
      if (event.key === 'Escape') {
        if (latest.current.suspended) return;
        event.preventDefault();
        dismiss();
        return;
      }
      if (event.key !== 'Tab') return;
      const items = Array.from(node.querySelectorAll<HTMLElement>(FOCUSABLE)).filter((item) => !item.closest('[hidden]'));
      if (!items.length) return;
      const firstItem = items[0]!;
      const lastItem = items[items.length - 1]!;
      const active = document.activeElement;
      if (event.shiftKey && (active === firstItem || active === node)) {
        event.preventDefault();
        lastItem.focus();
      } else if (!event.shiftKey && active === lastItem) {
        event.preventDefault();
        firstItem.focus();
      }
    };
    document.addEventListener('keydown', onKey);
    return () => {
      mounted.current = false;
      const at = stack.indexOf(token);
      if (at >= 0) stack.splice(at, 1);
      stackListeners.forEach((listener) => listener());
      document.removeEventListener('keydown', onKey);
      unlock();
      if (previous && previous !== document.body && previous.isConnected) previous.focus?.({ preventScroll: true });
    };
    // Only on open: the callbacks are read through refs.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // With the keyboard open, the focused field stays in view inside the panel (never by scrolling the page).
  useEffect(() => {
    const node = panel.current;
    if (!node || !keyboard) return;
    const active = document.activeElement;
    if (active instanceof HTMLElement && node.contains(active) && active !== node) {
      const frame = requestAnimationFrame(() => revealInside(node, active));
      return () => cancelAnimationFrame(frame);
    }
  }, [keyboard]);

  const onFocusIn = () => {
    const node = panel.current;
    const active = document.activeElement;
    if (!keyboard || !node || !(active instanceof HTMLElement) || active === node) return;
    requestAnimationFrame(() => revealInside(node, active));
  };

  const onPointerDown = (event: PointerEvent<HTMLDivElement>) => {
    pressStart.current = event.target === event.currentTarget ? 'backdrop' : 'panel';
  };

  const onBackdropClick = (event: MouseEvent<HTMLDivElement>) => {
    const started = pressStart.current;
    pressStart.current = null;
    // A press that began inside the panel (selecting text, a drag) and ended outside is not a tap on the backdrop.
    if (event.target !== event.currentTarget || started === 'panel') return;
    dismiss();
  };

  const onGrabStart = (event: PointerEvent<HTMLDivElement>) => {
    if (!phone || closing.current || (event.pointerType === 'mouse' && event.button !== 0)) return;
    const target = event.target as Element;
    if (!target.closest('[data-sheet-grab]') || target.closest(INTERACTIVE)) return;
    drag.current = { pointerId: event.pointerId, startY: event.clientY, lastY: event.clientY, lastT: performance.now(), velocity: 0, offset: 0 };
    try {
      event.currentTarget.setPointerCapture?.(event.pointerId);
    } catch {
      // jsdom: the panel still gets the moves.
    }
  };

  const onGrabMove = (event: PointerEvent<HTMLDivElement>) => {
    const state = drag.current;
    if (!state || event.pointerId !== state.pointerId) return;
    const now = performance.now();
    const elapsed = Math.max(1, now - state.lastT);
    state.velocity = (event.clientY - state.lastY) / elapsed;
    state.lastY = event.clientY;
    state.lastT = now;
    state.offset = rubberBand(event.clientY - state.startY);
    place(state.offset, false);
  };

  const onGrabEnd = (event: PointerEvent<HTMLDivElement>) => {
    const state = drag.current;
    if (!state || event.pointerId !== state.pointerId) return;
    drag.current = null;
    // A finger that stopped before lifting has no speed left.
    if (performance.now() - state.lastT > 100) state.velocity = 0;
    const height = panel.current?.getBoundingClientRect().height || window.innerHeight;
    if (state.offset > 0 && releaseCloses(state.offset, state.velocity, height) && !latest.current.suspended) {
      dismiss();
      return;
    }
    place(0, true);
  };

  const style: CSSProperties | undefined = keyboard
    ? ({ top: keyboard.top, height: keyboard.height, bottom: 'auto', '--sheet-viewport': `${keyboard.height}px` } as CSSProperties)
    : undefined;

  return (
    <div
      ref={backdrop}
      className={backdropClassName}
      data-keyboard={keyboard ? 'open' : undefined}
      style={style}
      onPointerDown={onPointerDown}
      onClick={onBackdropClick}
    >
      <div
        ref={panel}
        className={panelClassName}
        role="dialog"
        aria-modal="true"
        aria-label={labelledBy ? undefined : label}
        aria-labelledby={labelledBy}
        aria-describedby={describedBy}
        tabIndex={-1}
        onFocus={onFocusIn}
        onPointerDown={onGrabStart}
        onPointerMove={onGrabMove}
        onPointerUp={onGrabEnd}
        onPointerCancel={onGrabEnd}
      >
        <div className="sheet-grab" data-sheet-grab aria-hidden="true">
          <span className="sheet-handle" />
        </div>
        {children}
      </div>
    </div>
  );
}

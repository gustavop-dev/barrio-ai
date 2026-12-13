// How the phone's views change, as the native app's navigation (movil/src/components/shell/tabTransitions.ts and its
// detail push): a destination of the bottom bar fades in and rises 8px; a detail (a person, a piece) and the top bar's
// screens (Notificaciones, Calendario, Ajustes) slide in from the right; going back, the view that leaves slides off to
// the right and uncovers the one under it.
//
// The router has already replaced the old view when the new one shows, so the view that leaves on the way back is a
// picture of it (a clone of its DOM, inert, taken just before React swaps it), dropped when its slide ends or, if no
// animation event comes, by a timer. Everything runs with element.animate(): an animation that never runs or never ends
// leaves the view exactly as it is without it, so a view is never left hidden, shifted or untouchable. Only on the
// phone layout and never with reduced motion. iOS already animates its own back swipe from the screen's edge, so a way
// back that follows a touch on an edge is not animated again.
import { Component, createRef, useEffect, useState, type ReactNode } from 'react';
import { matchPath } from 'react-router-dom';

export type RouteMove = 'fade' | 'push' | 'pop';

/** Detail views: they open with the push from wherever they are opened. */
const DETAILS = ['/calendario/pieza/:pieceId', '/personas/:contactId'] as const;
/** The top bar's screens, in the native app's order (TAB_ORDER): they open with the push. */
const TOP_BAR = ['/notificaciones', '/calendario', '/ajustes'] as const;

/** The native app's motion tokens (movil/src/theme/motion.ts), in ms and CSS easings. */
export const ROUTE_MOTION = {
  /** navTimings.tabIn: TOK.fast, EASE_OUT; the content rises navValues.tabRise. */
  fadeMs: 180,
  rise: 8,
  /** The push spring (FIRM) settles in about this long. */
  pushMs: 320,
  /** navValues.pushParallax: the view under a push sits this far to the left. */
  parallax: 0.3,
  enter: 'cubic-bezier(0.2, 0, 0, 1)',
  push: 'cubic-bezier(0.2, 0.9, 0.3, 1)',
  /** The picture of the view that left is dropped this long after its slide should have ended, whatever happens. */
  ghostGraceMs: 120,
  /** A touch that starts this close to a side edge is the system's back or forward swipe… */
  edgeWidth: 24,
  /** …and a way back up to this long after it ends was that swipe. */
  edgeMs: 700,
} as const;

const isDetail = (pathname: string) => DETAILS.some((pattern) => matchPath(pattern, pathname));
const topBarIndex = (pathname: string) => TOP_BAR.findIndex((path) => path === pathname);

/**
 * The kind of change from the view at `previous` to the one at `next` (pathnames); `action` is the router's (POP for
 * the history's back and forward). Null when the view is the same (only its query or anchor changed).
 */
export function routeMove(previous: string | null, next: string, action: string): RouteMove | null {
  if (previous === null || previous === next) return null;
  const back = action === 'POP';
  if (isDetail(next)) return back ? (isDetail(previous) ? 'pop' : 'fade') : 'push';
  // Leaving a detail backwards, or through its «‹» when it was opened cold (a link to its parent).
  if (isDetail(previous)) return back || previous.startsWith(`${next}/`) ? 'pop' : topBarIndex(next) >= 0 ? 'push' : 'fade';
  // As the native app's tabMove: a top-bar screen is pushed, and leaving one is the way back.
  const from = topBarIndex(previous);
  const to = topBarIndex(next);
  if (to >= 0) return from >= 0 && to < from ? 'pop' : 'push';
  return from >= 0 ? 'pop' : 'fade';
}

export interface RouteChange {
  /** Counts the changes of view: a new number is a new view. */
  token: number;
  move: RouteMove | null;
  pathname: string;
}

/** The change of view in course, known in the very render that shows the new one. */
export function useRouteChange(pathname: string, action: string): RouteChange {
  const [change, setChange] = useState<RouteChange>({ token: 0, move: null, pathname });
  if (change.pathname === pathname) return change;
  const next = { token: change.token + 1, move: routeMove(change.pathname, pathname, action), pathname };
  setChange(next);
  return next;
}

// ---------------------------------------------------------------- the system's edge swipe

let edgeUntil = 0;
/** Where a touch on a side edge began, until it ends; null for any other touch. */
let edgeStart: number | null = null;
/** A tap on the edge (a row, the back link) is not a swipe: the finger has to travel this far sideways. */
const EDGE_TRAVEL = 16;

function onEdgeStart(event: TouchEvent) {
  const x = event.touches[0]?.clientX;
  // Every new touch starts clean: an edge touch whose end never arrived does not switch the motion off for good.
  edgeUntil = 0;
  edgeStart = null;
  if (x === undefined) return;
  if (x <= ROUTE_MOTION.edgeWidth || x >= window.innerWidth - ROUTE_MOTION.edgeWidth) edgeStart = x;
}

function onEdgeMove(event: TouchEvent) {
  const x = event.touches[0]?.clientX;
  if (edgeStart === null || x === undefined) return;
  if (Math.abs(x - edgeStart) >= EDGE_TRAVEL) edgeUntil = Number.POSITIVE_INFINITY;
}

function onEdgeEnd(event: TouchEvent) {
  if (event.touches.length > 0) return;
  edgeStart = null;
  if (edgeUntil === Number.POSITIVE_INFINITY) edgeUntil = Date.now() + ROUTE_MOTION.edgeMs;
}

/** True during a touch that started on a side edge of the screen and shortly after it. */
export function edgeSwipeRecent(now: number = Date.now()): boolean {
  return now < edgeUntil;
}

/** Watches the touches on the screen's edges while the shell is mounted. */
export function useEdgeSwipeWatch() {
  useEffect(() => {
    document.addEventListener('touchstart', onEdgeStart, { passive: true });
    document.addEventListener('touchmove', onEdgeMove, { passive: true });
    document.addEventListener('touchend', onEdgeEnd, { passive: true });
    document.addEventListener('touchcancel', onEdgeEnd, { passive: true });
    return () => {
      document.removeEventListener('touchstart', onEdgeStart);
      document.removeEventListener('touchmove', onEdgeMove);
      document.removeEventListener('touchend', onEdgeEnd);
      document.removeEventListener('touchcancel', onEdgeEnd);
      edgeUntil = 0;
      edgeStart = null;
    };
  }, []);
}

// ---------------------------------------------------------------- the animations

/** The keyframes and timing of the view that arrives. `still`: fade only (a view with fixed layers of its own). */
export function enterAnimation(move: RouteMove, still: boolean): { keyframes: Keyframe[]; options: KeyframeAnimationOptions } {
  if (move === 'fade') {
    return {
      keyframes: [{ opacity: 0, transform: still ? 'none' : `translateY(${ROUTE_MOTION.rise}px)` }, { opacity: 1, transform: 'none' }],
      options: { duration: ROUTE_MOTION.fadeMs, easing: ROUTE_MOTION.enter },
    };
  }
  const from = move === 'push' ? 'translateX(100%)' : `translateX(${-ROUTE_MOTION.parallax * 100}%)`;
  return {
    keyframes: still ? [{ opacity: 0 }, { opacity: 1 }] : [{ transform: from }, { transform: 'none' }],
    options: { duration: still ? ROUTE_MOTION.fadeMs : ROUTE_MOTION.pushMs, easing: still ? ROUTE_MOTION.enter : ROUTE_MOTION.push },
  };
}

interface Ghost {
  node: HTMLElement;
  top: number;
  left: number;
  width: number;
  height: number;
}

/** A picture of `source` as it is on screen: an inert copy, without ids, to slide away over the next view. */
function takeGhost(source: HTMLElement): Ghost | null {
  const box = source.getBoundingClientRect();
  if (!box.width || !box.height) return null;
  const node = source.cloneNode(true) as HTMLElement;
  node.removeAttribute('id');
  node.querySelectorAll('[id]').forEach((element) => element.removeAttribute('id'));
  node.setAttribute('aria-hidden', 'true');
  node.setAttribute('inert', '');
  return { node, top: box.top, left: box.left, width: box.width, height: box.height };
}

/** Shows the ghost over the view and slides it off to the right; it is removed when it ends or after `ms`, whatever comes first. */
function slideGhostAway(host: HTMLElement, ghost: Ghost, ms: number): () => void {
  const frame = document.createElement('div');
  frame.className = 'route-ghost';
  frame.setAttribute('aria-hidden', 'true');
  const { node } = ghost;
  node.classList.add('route-ghost-view');
  node.style.top = `${ghost.top}px`;
  node.style.left = `${ghost.left}px`;
  node.style.width = `${ghost.width}px`;
  node.style.minHeight = `${Math.max(ghost.height, window.innerHeight - ghost.top)}px`;
  frame.appendChild(node);
  host.appendChild(frame);
  let removed = false;
  const remove = () => {
    if (removed) return;
    removed = true;
    window.clearTimeout(timer);
    frame.remove();
  };
  const timer = window.setTimeout(remove, ms + ROUTE_MOTION.ghostGraceMs);
  try {
    const animation = node.animate([{ transform: 'none' }, { transform: 'translateX(100%)' }], { duration: ms, easing: ROUTE_MOTION.push, fill: 'forwards' });
    animation.addEventListener('finish', remove);
    animation.addEventListener('cancel', remove);
  } catch {
    remove();
  }
  return remove;
}

export interface RouteViewProps {
  change: RouteChange;
  /** The phone layout without reduced motion; otherwise views just change. */
  animated: boolean;
  /** The view has fixed layers of its own (the Oficina's panel): it only fades, it is never moved. */
  still?: boolean;
  children: ReactNode;
}

/**
 * The view of the current route. A class for getSnapshotBeforeUpdate: the one moment the view that leaves is still in
 * the page and the change is already known.
 */
export class RouteView extends Component<RouteViewProps, object, Ghost | null> {
  private readonly view = createRef<HTMLDivElement>();
  private running: Animation | null = null;
  private dropGhost: (() => void) | null = null;

  private moves(previous: RouteViewProps): RouteMove | null {
    const { change, animated } = this.props;
    if (!animated || change.token === previous.change.token || !change.move) return null;
    // The system's back swipe already slid the screen away; a push or a tab change is never that gesture.
    if (change.move === 'pop' && edgeSwipeRecent()) return null;
    return change.move;
  }

  override getSnapshotBeforeUpdate(previous: RouteViewProps): Ghost | null {
    const node = this.view.current;
    if (!node || this.moves(previous) !== 'pop' || typeof node.animate !== 'function') return null;
    return takeGhost(node);
  }

  override componentDidUpdate(previous: RouteViewProps, _state: object, ghost: Ghost | null) {
    const node = this.view.current;
    const move = this.moves(previous);
    if (!node || !move || typeof node.animate !== 'function') return;
    this.stop();
    const still = Boolean(this.props.still);
    const { keyframes, options } = enterAnimation(move, still);
    try {
      this.running = node.animate(keyframes, options);
    } catch {
      this.running = null;
    }
    const host = node.parentElement;
    if (ghost && host && !still) this.dropGhost = slideGhostAway(host, ghost, ROUTE_MOTION.pushMs);
  }

  override componentWillUnmount() {
    this.stop();
  }

  private stop() {
    this.running?.cancel();
    this.running = null;
    this.dropGhost?.();
    this.dropGhost = null;
  }

  override render() {
    return (
      <div className="route-view" ref={this.view}>
        {this.props.children}
      </div>
    );
  }
}

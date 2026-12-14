// The Oficina's camera on the phone, as the native app's (movil/src/scene/OfficeCanvas.tsx): the plan fills the
// screen's width and pans up and down inside the scene; a pinch zooms (1× to 3×) and then it also pans sideways; let
// go with some speed, it glides on and slows down; a double tap goes back to the opening view, at the top of the office;
// a drag down from the top of the plan refreshes. Before the person moves the scene it rests on its focus (the office,
// or the game room when nobody works); selecting something moves the camera there.
//
// A plain class without React: OfficeCanvas feeds it pointer events in the scene's own pixels and redraws when it says
// so. The view math is shared with the native app (compartido/src/scene/viewport.ts).
import { centerOn, clampPan, restingY, zoomAt, type SceneFocus, type Viewport } from '../../../compartido/src/scene/viewport';
import { PLAN_HEIGHT, PLAN_WIDTH } from './plan';

export type { SceneFocus, Viewport };

/** The native app's officeGestures and motion tokens, in CSS px and ms. */
export const SCENE_GESTURES = {
  /** A finger travels this far before the scene pans (officeGestures.panDistance). */
  panDistance: 8,
  /** A tap moves less than this and lasts at most tapDurationMs (officeGestures.tapDistance, tapDurationMs). */
  tapDistance: 10,
  tapDurationMs: 250,
  /** A second tap this soon after the first goes back to the opening view; a single tap waits this long for it. */
  doubleTapMs: 280,
  /** …and this close to the first one. */
  doubleTapSlop: 40,
  /** A finger's target on a character, whatever the zoom (officeGestures.touchTarget). */
  touchTarget: 48,
  /** A drag down from the top of the plan past this distance refreshes on release (officeGestures.pullRefresh). */
  pullRefresh: 64,
  /** Touches that start this close to the left edge of the screen belong to iOS's back swipe: the scene ignores them. */
  edgeWidth: 24,
  /** A glide slows down by this factor every millisecond (officeGestures.flingDeceleration). */
  flingDeceleration: 0.998,
  /** Past an end, the plan follows this fraction of the finger (motion.ts RUBBER). */
  rubber: 0.35,
  /** The scene is never shorter than this, on a short screen (OficinaScreen: Math.max(240, …)). */
  minHeight: 240,
  /** Selecting something moves the camera there in this long (at once with reduced motion). */
  moveMs: 260,
  /** A released pull springs back in this long. */
  pullBackMs: 200,
} as const;

/** Below this speed (px/ms) a released pan does not glide. */
const GLIDE_MIN = 0.05;
/** A glide stops under this speed (px/ms). */
const GLIDE_STOP = 0.01;
/** The finger's speed is measured over its last moves within this window (ms); a finger still for longer has none. */
const VELOCITY_WINDOW_MS = 100;

/** Time and frames, replaceable in tests. */
export interface CameraClock {
  now(): number;
  frame(callback: (time: number) => void): number;
  cancelFrame(handle: number): void;
  later(callback: () => void, ms: number): number;
  cancelLater(handle: number): void;
}

export const BROWSER_CLOCK: CameraClock = {
  now: () => performance.now(),
  frame: (callback) => requestAnimationFrame(callback),
  cancelFrame: (handle) => cancelAnimationFrame(handle),
  later: (callback, ms) => window.setTimeout(callback, ms),
  cancelLater: (handle) => window.clearTimeout(handle),
};

export interface CameraEvents {
  /** The view or the pull changed: draw. */
  onChange(): void;
  /** A tap at the logical point (x, y) of the plan; `touch` for a finger (larger targets). */
  onTap(x: number, y: number, touch: boolean): void;
  /** A pull down from the top of the plan was released past the threshold. */
  onPullRefresh(): void;
}

export interface CameraSize {
  /** The scene's viewport in CSS px. */
  width: number;
  height: number;
  /** The part of the viewport the panel leaves free (the selection is centred in it; the plan can rise above it). */
  visibleHeight: number;
  /** Device pixels per CSS px: zoom levels snap to whole device pixels. */
  density: number;
}

interface Point {
  x: number;
  y: number;
}

interface Sample extends Point {
  t: number;
}

type Gesture =
  | {
      kind: 'press' | 'pan';
      /** Where the finger went down (the pull and the tap measure from here). */
      down: Point;
      /** Where the pan started (the view follows from here) and the view then. */
      anchor: Point;
      from: Viewport;
      downAt: number;
      /** The plan was at its top: a drag down is a pull to refresh. */
      top: boolean;
      /** This touch stopped a glide: it only stops it, it picks nothing (as in a scroll). */
      caught: boolean;
      touch: boolean;
      samples: Sample[];
    }
  | { kind: 'pinch'; startScale: number; startDistance: number }
  /** A pinch ended with a finger still down: nothing until every finger is up. */
  | { kind: 'spent' };

const SILENT: CameraEvents = { onChange: () => {}, onTap: () => {}, onPullRefresh: () => {} };

const distance = (a: Point, b: Point) => Math.hypot(a.x - b.x, a.y - b.y);

/** The finger's speed (px/ms) over its last moves; none when it stopped before lifting. */
export function releaseVelocity(samples: readonly Sample[], now: number): Point {
  const last = samples[samples.length - 1];
  if (!last || now - last.t > VELOCITY_WINDOW_MS) return { x: 0, y: 0 };
  const first = samples.find((sample) => last.t - sample.t <= VELOCITY_WINDOW_MS) ?? last;
  const elapsed = last.t - first.t;
  if (elapsed <= 0) return { x: 0, y: 0 };
  return { x: (last.x - first.x) / elapsed, y: (last.y - first.y) / elapsed };
}

export class OfficeCamera {
  /** Top-left of the plan in the viewport (CSS px) and CSS px per logical pixel. */
  readonly view: Viewport = { x: 0, y: 0, scale: 1 };
  /** How far the plan follows a drag past its top or bottom (CSS px); it springs back on release. */
  pull = 0;
  /** The person moved the scene (or picked something): the opening focus no longer moves the camera. */
  touched = false;
  /** With reduced motion the camera jumps instead of moving. */
  private reduced = false;

  private width = 0;
  private visible = 0;
  private base = 1;
  private density = 1;
  private focus: SceneFocus | null = null;
  private readonly pointers = new Map<number, Point>();
  private gesture: Gesture | null = null;
  private motion = 0;
  private gliding = false;
  private pendingTap: { at: Point; upAt: number; timer: number; fire: () => void } | null = null;

  private events: CameraEvents = SILENT;

  constructor(private readonly clock: CameraClock = BROWSER_CLOCK) {}

  /** Who hears the camera (one listener); returns the unsubscribe. */
  listen(events: CameraEvents): () => void {
    this.events = events;
    return () => {
      if (this.events === events) this.events = SILENT;
    };
  }

  /** With reduced motion the camera jumps to a selection and a pull goes back at once. */
  setReduced(reduced: boolean) {
    this.reduced = reduced;
  }

  /** The opening scale: the plan fills the viewport's width. */
  get baseScale(): number {
    return this.base;
  }

  /**
   * A new size (a banner over the scene, the panel opening or closing, a rotation). Before the person moves the scene it
   * rests on its focus; afterwards it keeps their place, only clamped to the new bounds.
   */
  resize({ width, height, visibleHeight, density }: CameraSize) {
    this.width = width;
    this.visible = Math.max(1, Math.min(height, visibleHeight));
    this.base = width / PLAN_WIDTH;
    this.density = density;
    this.stopMotion();
    if (!this.touched) this.rest();
    else {
      this.view.scale = Math.max(this.view.scale, this.base);
      this.clamp();
    }
    this.events.onChange();
  }

  /** Where the camera opens; applied only while the person has not moved the scene. */
  setFocus(focus: SceneFocus | null) {
    this.focus = focus;
    if (this.touched || !focus || !this.width) return;
    this.view.y = restingY(focus, this.visible, PLAN_HEIGHT * this.view.scale);
    this.events.onChange();
  }

  /** Moves the camera so the logical point (x, y) sits in the middle of the free part of the scene. */
  moveTo(x: number, y: number) {
    this.stopMotion();
    this.touched = true;
    const target: Viewport = { ...this.view };
    centerOn(target, x, y, this.width, this.visible);
    this.animateTo(target);
  }

  /** Back to the opening size, at the top of the office (the double tap). */
  reset() {
    this.stopMotion();
    this.touched = true;
    this.view.scale = this.base;
    this.view.x = clampPan((this.width - PLAN_WIDTH * this.base) / 2, this.width, PLAN_WIDTH * this.base);
    this.view.y = clampPan(0, this.visible, PLAN_HEIGHT * this.base);
    this.events.onChange();
  }

  /** A wheel or a trackpad moves the plan by (dx, dy) CSS px, inside its bounds (no glide, no pull). */
  scrollBy(dx: number, dy: number) {
    if (this.gesture) return;
    this.stopMotion();
    const x = clampPan(this.view.x - dx, this.width, PLAN_WIDTH * this.view.scale);
    const y = clampPan(this.view.y - dy, this.visible, PLAN_HEIGHT * this.view.scale);
    if (x === this.view.x && y === this.view.y) return;
    this.touched = true;
    this.view.x = x;
    this.view.y = y;
    this.events.onChange();
  }

  /** A finger (or the mouse) goes down at (x, y) of the scene. */
  pointerDown(id: number, x: number, y: number, touch: boolean) {
    if (this.pointers.size >= 2) return;
    this.pointers.set(id, { x, y });
    if (this.pointers.size === 1) {
      const caught = this.stopMotion();
      const now = this.clock.now();
      this.gesture = {
        kind: 'press',
        down: { x, y },
        anchor: { x, y },
        from: { ...this.view },
        downAt: now,
        top: this.view.y >= clampPan(0, this.visible, PLAN_HEIGHT * this.view.scale) - 0.5,
        caught,
        touch,
        samples: [{ x, y, t: now }],
      };
      return;
    }
    // A second finger: a pinch. The pan under the first finger ends where it is.
    const [a, b] = [...this.pointers.values()] as [Point, Point];
    if (this.pull) this.springPull();
    this.touched = true;
    this.gesture = { kind: 'pinch', startScale: this.view.scale, startDistance: Math.max(1, distance(a, b)) };
  }

  pointerMove(id: number, x: number, y: number) {
    const pointer = this.pointers.get(id);
    if (!pointer) return;
    pointer.x = x;
    pointer.y = y;
    const gesture = this.gesture;
    if (!gesture || gesture.kind === 'spent') return;
    if (gesture.kind === 'pinch') {
      if (this.pointers.size < 2) return;
      const [a, b] = [...this.pointers.values()] as [Point, Point];
      zoomAt(this.view, (gesture.startScale * distance(a, b)) / gesture.startDistance, (a.x + b.x) / 2, (a.y + b.y) / 2, this.width, this.visible, this.base, this.density);
      this.events.onChange();
      return;
    }
    const now = this.clock.now();
    gesture.samples.push({ x, y, t: now });
    while (gesture.samples.length > 2 && now - gesture.samples[0]!.t > VELOCITY_WINDOW_MS) gesture.samples.shift();
    if (gesture.kind === 'press') {
      if (Math.hypot(x - gesture.down.x, y - gesture.down.y) < SCENE_GESTURES.panDistance) return;
      gesture.kind = 'pan';
      gesture.anchor = { x, y };
      gesture.from = { ...this.view };
      this.touched = true;
    }
    const wantedY = gesture.from.y + (y - gesture.anchor.y);
    this.view.x = clampPan(gesture.from.x + (x - gesture.anchor.x), this.width, PLAN_WIDTH * this.view.scale);
    this.view.y = clampPan(wantedY, this.visible, PLAN_HEIGHT * this.view.scale);
    // Past either end the plan gives under the finger, as a scroll does; from the top it is also the pull to refresh.
    this.pull = (wantedY - this.view.y) * SCENE_GESTURES.rubber;
    this.events.onChange();
  }

  pointerUp(id: number, x: number, y: number) {
    if (!this.pointers.delete(id)) return;
    const gesture = this.gesture;
    if (!gesture) return;
    if (gesture.kind === 'pinch' || gesture.kind === 'spent') {
      this.gesture = this.pointers.size ? { kind: 'spent' } : null;
      return;
    }
    this.gesture = null;
    const now = this.clock.now();
    if (gesture.kind === 'press') {
      const still = Math.hypot(x - gesture.down.x, y - gesture.down.y) < SCENE_GESTURES.tapDistance;
      if (!gesture.caught && still && now - gesture.downAt <= SCENE_GESTURES.tapDurationMs) this.tap(x, y, gesture.touch, gesture.downAt, now);
      return;
    }
    const dx = x - gesture.down.x;
    const dy = y - gesture.down.y;
    if (gesture.top && dy >= SCENE_GESTURES.pullRefresh && dy > Math.abs(dx)) this.events.onPullRefresh();
    // Let go past an end, the plan only springs back; inside it, it glides on.
    if (this.pull !== 0) {
      this.springPull();
      return;
    }
    const velocity = releaseVelocity([...gesture.samples, { x, y, t: now }], now);
    this.glide(velocity.x, velocity.y);
  }

  /** The browser took the touch (or it was lost): nothing picks, a pull springs back. */
  pointerCancel(id: number) {
    if (!this.pointers.delete(id)) return;
    if (this.pointers.size) {
      if (this.gesture?.kind === 'pinch') this.gesture = { kind: 'spent' };
      return;
    }
    this.gesture = null;
    if (this.pull) this.springPull();
  }

  /** Forgets every finger (a new touch sequence after one that never ended, the page hidden mid-gesture). */
  releaseAll() {
    this.pointers.clear();
    this.gesture = null;
    if (this.pull) this.springPull();
  }

  dispose() {
    this.stopMotion();
    if (this.pendingTap) this.clock.cancelLater(this.pendingTap.timer);
    this.pendingTap = null;
    this.pointers.clear();
    this.gesture = null;
  }

  /** The logical point of the plan under (x, y) of the scene. */
  toPlan(x: number, y: number): Point {
    return { x: (x - this.view.x) / this.view.scale, y: (y - this.view.y - this.pull) / this.view.scale };
  }

  // ---------------------------------------------------------------- internals

  private rest() {
    this.view.scale = this.base;
    this.view.x = clampPan((this.width - PLAN_WIDTH * this.base) / 2, this.width, PLAN_WIDTH * this.base);
    this.view.y = restingY(this.focus, this.visible, PLAN_HEIGHT * this.base);
  }

  private clamp() {
    this.view.x = clampPan(this.view.x, this.width, PLAN_WIDTH * this.view.scale);
    this.view.y = clampPan(this.view.y, this.visible, PLAN_HEIGHT * this.view.scale);
  }

  /** A single tap waits for a second one: two close taps go back to the opening view, one alone picks. */
  private tap(x: number, y: number, touch: boolean, downAt: number, upAt: number) {
    const pending = this.pendingTap;
    if (pending && downAt - pending.upAt <= SCENE_GESTURES.doubleTapMs && distance(pending.at, { x, y }) <= SCENE_GESTURES.doubleTapSlop) {
      this.clock.cancelLater(pending.timer);
      this.pendingTap = null;
      this.reset();
      return;
    }
    // A second tap somewhere else: the first one picks now.
    if (pending) {
      this.clock.cancelLater(pending.timer);
      pending.fire();
    }
    const point = this.toPlan(x, y);
    const fire = () => {
      this.pendingTap = null;
      this.touched = true;
      this.events.onTap(point.x, point.y, touch);
    };
    this.pendingTap = { at: { x, y }, upAt, timer: this.clock.later(fire, SCENE_GESTURES.doubleTapMs), fire };
  }

  /** Stops a glide, a camera move or the pull springing back. True when it stopped a glide. */
  private stopMotion(): boolean {
    const wasGliding = this.gliding;
    if (this.motion) this.clock.cancelFrame(this.motion);
    this.motion = 0;
    this.gliding = false;
    if (this.pull && !this.gesture) {
      this.pull = 0;
      this.events.onChange();
    }
    return wasGliding;
  }

  /** The plan glides on with the finger's speed and slows down; it stops at the plan's ends. */
  private glide(vx: number, vy: number) {
    // Sideways only when zoomed in: at the opening size the plan fills the width and never moves sideways.
    let gx = PLAN_WIDTH * this.view.scale > this.width ? vx : 0;
    let gy = PLAN_HEIGHT * this.view.scale > this.visible ? vy : 0;
    if (Math.hypot(gx, gy) < GLIDE_MIN) return;
    this.gliding = true;
    let last = this.clock.now();
    const step = (time: number) => {
      const elapsed = Math.min(64, Math.max(0, time - last));
      last = time;
      const decay = Math.pow(SCENE_GESTURES.flingDeceleration, elapsed);
      gx *= decay;
      gy *= decay;
      const x = this.view.x + gx * elapsed;
      const y = this.view.y + gy * elapsed;
      this.view.x = clampPan(x, this.width, PLAN_WIDTH * this.view.scale);
      this.view.y = clampPan(y, this.visible, PLAN_HEIGHT * this.view.scale);
      if (this.view.x !== x) gx = 0;
      if (this.view.y !== y) gy = 0;
      this.events.onChange();
      if (Math.hypot(gx, gy) < GLIDE_STOP) {
        this.motion = 0;
        this.gliding = false;
        return;
      }
      this.motion = this.clock.frame(step);
    };
    this.motion = this.clock.frame(step);
  }

  private animateTo(target: Viewport) {
    if (this.reduced) {
      Object.assign(this.view, target);
      this.events.onChange();
      return;
    }
    const from = { ...this.view };
    const start = this.clock.now();
    const step = (time: number) => {
      const progress = Math.min(1, Math.max(0, (time - start) / SCENE_GESTURES.moveMs));
      const eased = 1 - Math.pow(1 - progress, 3);
      this.view.x = from.x + (target.x - from.x) * eased;
      this.view.y = from.y + (target.y - from.y) * eased;
      this.view.scale = from.scale + (target.scale - from.scale) * eased;
      this.events.onChange();
      this.motion = progress < 1 ? this.clock.frame(step) : 0;
    };
    this.motion = this.clock.frame(step);
  }

  private springPull() {
    if (this.motion) this.clock.cancelFrame(this.motion);
    this.gliding = false;
    const from = this.pull;
    if (this.reduced || !from) {
      this.pull = 0;
      this.motion = 0;
      this.events.onChange();
      return;
    }
    const start = this.clock.now();
    const step = (time: number) => {
      const progress = Math.min(1, Math.max(0, (time - start) / SCENE_GESTURES.pullBackMs));
      this.pull = progress < 1 ? from * Math.pow(1 - progress, 3) : 0;
      this.events.onChange();
      this.motion = progress < 1 ? this.clock.frame(step) : 0;
    };
    this.motion = this.clock.frame(step);
  }
}

// The press-and-hold rules of the capture button, apart from the gesture so they can be tested: the same numbers as
// the app (movil/src/capture/hold.ts, gestures.capture and captureMotion in movil/src/theme/motion.ts).

/** Hold this long before recording starts (shorter is a tap). */
export const HOLD_DELAY_MS = 220;
/** A hold released sooner than this (from the press) records nothing: it counts as a tap. */
export const MIN_HOLD_MS = 600;
/** Slide up this far to lock, or left this far to discard. */
export const LOCK_DISTANCE = 64;
export const DISCARD_DISTANCE = 110;
/** The first-use hint leaves by itself after this long, on each visit until it is used or dismissed (ms). */
export const HINT_MS = 4000;

export const HOLD_MOTION = {
  /** The button follows 60 % of the finger up and left. */
  follow: 0.6,
  /** The lock follows the finger up at this ratio. */
  lockFollow: 0.35,
  /** The lock's opacity and scale before the finger moves; 1 at the lock point. */
  lockRestOpacity: 0.55,
  lockRestScale: 0.85,
  /** At the discard point the strip keeps 40 % of its opacity. */
  barCancelFade: 0.6,
  /** The trash shows up once the finger has gone this share of the way left, from this scale. */
  trashShowAt: 0.05,
  trashRestScale: 0.8,
  /** The trash lid opens this far at the discard point (degrees). */
  lidOpenDeg: -28,
  /** Sliding up to lock dims the screen up to half the backdrop. */
  holdDim: 0.5,
  /** The lock reads as engaged from this share of the way up. */
  lockEngagedAt: 0.8,
} as const;

/** How far the button follows the finger, only up or left. */
export function holdFollow(distance: number): number {
  return Math.min(0, distance) * HOLD_MOTION.follow;
}

/** How far along the way to the lock the finger is (0–1), from its vertical travel. */
export function lockProgress(dy: number): number {
  return Math.min(1, Math.max(0, -dy / LOCK_DISTANCE));
}

/** How far along the way to the discard the finger is (0–1), from its horizontal travel. */
export function discardProgress(dx: number): number {
  return Math.min(1, Math.max(0, -dx / DISCARD_DISTANCE));
}

/** What the overlay draws for a finger at (dx, dy) from the press point. */
export function holdLook(dx: number, dy: number) {
  const m = HOLD_MOTION;
  const lockP = lockProgress(dy);
  const cancelP = discardProgress(dx);
  return {
    button: { x: holdFollow(dx), y: holdFollow(dy) },
    dim: lockP * m.holdDim,
    lock: {
      opacity: (m.lockRestOpacity + (1 - m.lockRestOpacity) * lockP) * (1 - cancelP),
      scale: m.lockRestScale + (1 - m.lockRestScale) * lockP,
      y: Math.min(0, dy) * m.lockFollow,
      engaged: lockP >= m.lockEngagedAt,
      arrow: 1 - lockP,
    },
    hint: 1 - cancelP,
    bar: 1 - cancelP * m.barCancelFade,
    trash: {
      on: cancelP > m.trashShowAt,
      scale: m.trashRestScale + (1 - m.trashRestScale) * (cancelP > m.trashShowAt ? 1 : 0),
      lid: m.lidOpenDeg * cancelP,
    },
  };
}

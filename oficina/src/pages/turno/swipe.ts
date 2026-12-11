// The swipe rules of a Bandeja card on the phone, the same as the app's (movil/src/turno/swipe.ts, gestures.swipe in
// movil/src/theme/motion.ts): right runs the card's primary action, left is «Más tarde» on a question.

export type SwipeSide = 'right' | 'left';

export interface SwipeSides {
  right: boolean;
  left: boolean;
}

export const SWIPE = {
  /** Horizontal travel before the card follows the finger (px). */
  activeOffsetX: 14,
  /** Vertical travel that leaves the touch to the page scroll instead (px). */
  failOffsetY: 12,
  /** Travel that commits the action when the finger lifts (fraction of the card width). */
  commitFraction: 0.33,
  /** Or a flick this fast in the action's direction (px per second). */
  commitVelocity: 900,
  /** Resistance past the commit point and on a side without an action (0 = rigid, 1 = free). */
  overdragResistance: 0.35,
  /** The action's icon grows to full size at this fraction of the commit distance. */
  revealFraction: 0.6,
  /** A touch that starts this close to the left edge belongs to the system's back gesture (px). */
  edge: 24,
  /** The card flies off this fast once committed (ms; the app's swipeExit). */
  exitMs: 180,
} as const;

/** Whether a move that has not started a swipe yet starts one (true), gives the touch to the scroll (false) or waits (null). */
export function swipeStarts(dx: number, dy: number): boolean | null {
  if (Math.abs(dy) > SWIPE.failOffsetY && Math.abs(dy) >= Math.abs(dx)) return false;
  if (Math.abs(dx) > SWIPE.activeOffsetX && Math.abs(dx) > Math.abs(dy)) return true;
  return null;
}

/** Where the card is drawn for a finger at dx: free up to the commit point, then resisting; a side without an action barely moves. */
export function dragOffset(dx: number, width: number, sides: SwipeSides): number {
  const { commitFraction, overdragResistance } = SWIPE;
  const allowed = dx > 0 ? sides.right : sides.left;
  const distance = Math.abs(dx);
  const sign = dx < 0 ? -1 : 1;
  if (!allowed) return sign * Math.min(distance * overdragResistance * 0.3, 24);
  const commit = width * commitFraction;
  if (distance <= commit) return dx;
  return sign * (commit + (distance - commit) * overdragResistance);
}

export function pastCommit(dx: number, width: number): boolean {
  return Math.abs(dx) >= width * SWIPE.commitFraction;
}

/** The side that commits when the finger lifts: past the commit point, or a fast flick that way. */
export function commitSide(dx: number, velocityX: number, width: number, sides: SwipeSides): SwipeSide | null {
  const { commitVelocity, activeOffsetX } = SWIPE;
  const far = pastCommit(dx, width);
  if (dx > 0 && sides.right && (far || (velocityX >= commitVelocity && dx > activeOffsetX))) return 'right';
  if (dx < 0 && sides.left && (far || (velocityX <= -commitVelocity && dx < -activeOffsetX))) return 'left';
  return null;
}

/** 0 → 1 as the finger approaches the commit point: the action's icon grows with it. */
export function revealProgress(dx: number, width: number): number {
  const full = width * SWIPE.commitFraction * SWIPE.revealFraction;
  return Math.min(1, Math.abs(dx) / Math.max(1, full));
}

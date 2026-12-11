import { describe, expect, it } from 'vitest';
import { commitSide, dragOffset, revealProgress, SWIPE, swipeStarts } from './swipe';

const BOTH = { right: true, left: true };
const RIGHT_ONLY = { right: true, left: false };

describe('Swipe de una tarjeta', () => {
  it('starts only on a clearly sideways move, and leaves a vertical one to the scroll', () => {
    expect(swipeStarts(10, 2)).toBeNull(); // not yet
    expect(swipeStarts(20, 5)).toBe(true);
    expect(swipeStarts(-20, 5)).toBe(true);
    expect(swipeStarts(4, 20)).toBe(false);
    expect(swipeStarts(16, 18)).toBe(false); // more down than sideways
  });

  it('commits past a third of the width or with a flick, only towards a side with an action', () => {
    const width = 360;
    expect(commitSide(width * SWIPE.commitFraction, 0, width, BOTH)).toBe('right');
    expect(commitSide(width * SWIPE.commitFraction - 1, 0, width, BOTH)).toBeNull();
    expect(commitSide(40, SWIPE.commitVelocity, width, BOTH)).toBe('right');
    expect(commitSide(10, SWIPE.commitVelocity, width, BOTH)).toBeNull(); // a flick still needs to move
    expect(commitSide(-200, 0, width, BOTH)).toBe('left');
    expect(commitSide(-200, -2000, width, RIGHT_ONLY)).toBeNull();
  });

  it('follows the finger up to the commit point, then resists; a side without an action barely moves', () => {
    const width = 300;
    expect(dragOffset(50, width, BOTH)).toBe(50);
    expect(dragOffset(199, width, BOTH)).toBeCloseTo(99 + 100 * SWIPE.overdragResistance);
    expect(Math.abs(dragOffset(-200, width, RIGHT_ONLY))).toBeLessThanOrEqual(24);
  });

  it('grows the action icon until 60 % of the way to the commit point', () => {
    expect(revealProgress(0, 300)).toBe(0);
    expect(revealProgress(300 * SWIPE.commitFraction * SWIPE.revealFraction, 300)).toBe(1);
    expect(revealProgress(-1000, 300)).toBe(1);
  });
});

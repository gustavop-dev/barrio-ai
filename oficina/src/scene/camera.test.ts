import { describe, expect, it, vi } from 'vitest';
import { OfficeCamera, SCENE_GESTURES, releaseVelocity, type CameraClock } from './camera';
import { PLAN_HEIGHT, PLAN_WIDTH } from './plan';
import { planRect } from './renderer';

/** A clock the test moves by hand: frames and timers run only when it advances. */
function fakeClock() {
  let now = 0;
  let next = 1;
  const frames = new Map<number, (time: number) => void>();
  const timers = new Map<number, { at: number; run: () => void }>();
  const clock: CameraClock = {
    now: () => now,
    frame: (callback) => {
      frames.set(next, callback);
      return next++;
    },
    cancelFrame: (handle) => void frames.delete(handle),
    later: (callback, ms) => {
      timers.set(next, { at: now + ms, run: callback });
      return next++;
    },
    cancelLater: (handle) => void timers.delete(handle),
  };
  /** Advances `ms` in 16 ms frames, running the timers that come due. */
  const advance = (ms: number) => {
    const end = now + ms;
    while (now < end) {
      now = Math.min(end, now + 16);
      for (const [handle, timer] of [...timers]) {
        if (timer.at <= now) {
          timers.delete(handle);
          timer.run();
        }
      }
      for (const [handle, callback] of [...frames]) {
        frames.delete(handle);
        callback(now);
      }
    }
  };
  return { clock, advance, pending: () => frames.size + timers.size };
}

const WIDTH = 390;
const HEIGHT = 700;
const BASE = WIDTH / PLAN_WIDTH;
const BOTTOM = HEIGHT - PLAN_HEIGHT * BASE;

function setup(focus: 'arriba' | 'sala' | null = 'arriba') {
  const time = fakeClock();
  const camera = new OfficeCamera(time.clock);
  const events = { onChange: vi.fn(), onTap: vi.fn(), onPullRefresh: vi.fn() };
  camera.listen(events);
  camera.resize({ width: WIDTH, height: HEIGHT, visibleHeight: HEIGHT, density: 3 });
  camera.setFocus(focus);
  return { camera, events, ...time };
}

/** A finger down at `from`, moved to `to` in `steps` moves 16 ms apart, and lifted. */
function drag(test: ReturnType<typeof setup>, from: [number, number], to: [number, number], steps = 6, hold = 0) {
  test.camera.pointerDown(1, from[0], from[1], true);
  for (let step = 1; step <= steps; step++) {
    test.advance(16);
    test.camera.pointerMove(1, from[0] + ((to[0] - from[0]) * step) / steps, from[1] + ((to[1] - from[1]) * step) / steps);
  }
  if (hold) test.advance(hold);
  test.camera.pointerUp(1, to[0], to[1]);
}

describe('the phone camera of the Oficina', () => {
  it('opens with the plan filling the width, at the top of the office or on the game room', () => {
    const top = setup('arriba');
    expect(top.camera.view).toEqual({ x: 0, y: 0, scale: BASE });
    expect(top.camera.baseScale).toBeCloseTo(BASE);
    const room = setup('sala');
    expect(room.camera.view.scale).toBe(BASE);
    expect(room.camera.view.y).toBeCloseTo(BOTTOM);
    expect(room.camera.view.y + PLAN_HEIGHT * BASE).toBeCloseTo(HEIGHT);
  });

  it('follows a late focus only until the person moves the scene', () => {
    const test = setup(null);
    test.camera.setFocus('sala');
    expect(test.camera.view.y).toBeCloseTo(BOTTOM);
    drag(test, [200, 300], [200, 400], 6, 200);
    const moved = test.camera.view.y;
    expect(moved).toBeGreaterThan(BOTTOM + 50);
    expect(moved).toBeLessThan(BOTTOM + 100);
    test.camera.setFocus('arriba');
    expect(test.camera.view.y).toBe(moved);
  });

  it('pans up and down inside the plan and never sideways at the opening size', () => {
    const test = setup();
    drag(test, [200, 500], [120, 380], 6, 200);
    expect(test.camera.view.x).toBe(0);
    // The scene follows the finger from where the pan started (after its first 8 px).
    expect(test.camera.view.y).toBe(-100);
    // Past the bottom it gives a little under the finger and comes back to the plan's end.
    test.camera.pointerDown(1, 200, 600, true);
    test.advance(16);
    test.camera.pointerMove(1, 200, 580);
    test.advance(16);
    test.camera.pointerMove(1, 200, -420);
    expect(test.camera.view.y).toBeCloseTo(BOTTOM);
    expect(test.camera.pull).toBeLessThan(0);
    expect(test.camera.pull).toBeGreaterThan(-1000 * SCENE_GESTURES.rubber);
    test.advance(200);
    test.camera.pointerUp(1, 200, -420);
    test.advance(400);
    expect(test.camera.view.y).toBeCloseTo(BOTTOM);
    expect(test.camera.pull).toBe(0);
    expect(test.events.onPullRefresh).not.toHaveBeenCalled();
  });

  it('keeps a kept place through a resize, clamped to the new bounds', () => {
    const test = setup();
    drag(test, [200, 600], [200, 300], 6, 200);
    const kept = test.camera.view.y;
    // The panel opens: half the scene is free. The plan can now rise further, and the place is kept.
    test.camera.resize({ width: WIDTH, height: HEIGHT, visibleHeight: HEIGHT / 2, density: 3 });
    expect(test.camera.view.y).toBe(kept);
    test.camera.resize({ width: WIDTH, height: 2000, visibleHeight: 2000, density: 3 });
    expect(test.camera.view.y).toBe(Math.round((2000 - PLAN_HEIGHT * BASE) / 2));
  });

  it('glides on after a quick release, slows down and stops at the end of the plan', () => {
    const test = setup();
    drag(test, [200, 600], [200, 400], 4);
    const released = test.camera.view.y;
    test.advance(48);
    expect(test.camera.view.y).toBeLessThan(released);
    test.advance(6000);
    expect(test.camera.view.y).toBeGreaterThanOrEqual(BOTTOM);
    expect(test.pending()).toBe(0);
    // A finger that stopped before lifting leaves the plan where it is.
    const still = setup();
    drag(still, [200, 600], [200, 400], 4, 300);
    const at = still.camera.view.y;
    still.advance(500);
    expect(still.camera.view.y).toBe(at);
  });

  it('measures the release speed over the last moves only', () => {
    expect(releaseVelocity([{ x: 0, y: 0, t: 0 }, { x: 0, y: 50, t: 50 }], 50)).toEqual({ x: 0, y: 1 });
    expect(releaseVelocity([{ x: 0, y: 0, t: 0 }, { x: 0, y: 50, t: 50 }], 400)).toEqual({ x: 0, y: 0 });
    expect(releaseVelocity([], 0)).toEqual({ x: 0, y: 0 });
  });

  it('refreshes on a pull down from the top past the threshold, with a rubber band, and springs back', () => {
    const test = setup();
    test.camera.pointerDown(1, 200, 100, true);
    test.advance(16);
    test.camera.pointerMove(1, 200, 110);
    test.advance(16);
    test.camera.pointerMove(1, 200, 210);
    expect(test.camera.view.y).toBe(0);
    expect(test.camera.pull).toBeCloseTo(100 * SCENE_GESTURES.rubber);
    test.camera.pointerUp(1, 200, 210);
    expect(test.events.onPullRefresh).toHaveBeenCalledTimes(1);
    test.advance(SCENE_GESTURES.pullBackMs + 32);
    expect(test.camera.pull).toBe(0);

    // Short of the threshold, or from the middle of the plan, nothing refreshes.
    const short = setup();
    drag(short, [200, 100], [200, 100 + SCENE_GESTURES.pullRefresh - 10], 4, 200);
    expect(short.events.onPullRefresh).not.toHaveBeenCalled();
    const middle = setup('sala');
    drag(middle, [200, 100], [200, 300], 4, 200);
    expect(middle.events.onPullRefresh).not.toHaveBeenCalled();
  });

  it('zooms with a pinch around its focal point, between 1× and 3×, then pans sideways too', () => {
    const test = setup();
    test.camera.pointerDown(1, 150, 300, true);
    test.camera.pointerDown(2, 250, 300, true);
    test.camera.pointerMove(1, 100, 300);
    // The spot of the plan between the two fingers stays between them as they open.
    const before = test.camera.toPlan(200, 300);
    test.camera.pointerMove(2, 300, 300);
    expect(test.camera.view.scale).toBe(4);
    // Whole device pixels per logical pixel: no blurred in-between levels.
    expect((test.camera.view.scale * 3) % 1).toBeCloseTo(0);
    const after = test.camera.toPlan(200, 300);
    expect(after.x).toBeCloseTo(before.x, 0);
    expect(after.y).toBeCloseTo(before.y, 0);
    test.camera.pointerMove(1, -2000, 300);
    test.camera.pointerMove(2, 2000, 300);
    expect(test.camera.view.scale).toBeLessThanOrEqual(BASE * 3 + 1 / 3);
    expect(test.camera.view.scale).toBeGreaterThan(BASE * 3 - 1 / 3);
    test.camera.pointerMove(1, 199, 300);
    test.camera.pointerMove(2, 201, 300);
    expect(test.camera.view.scale).toBe(BASE);
    // Lifting one finger of a pinch neither taps nor pans with the other.
    test.camera.pointerMove(1, 100, 300);
    test.camera.pointerMove(2, 300, 300);
    test.camera.pointerUp(1, 100, 300);
    const zoomed = { ...test.camera.view };
    test.camera.pointerMove(2, 320, 340);
    test.camera.pointerUp(2, 320, 340);
    test.advance(400);
    expect(test.camera.view).toEqual(zoomed);
    expect(test.events.onTap).not.toHaveBeenCalled();
    drag(test, [200, 300], [100, 300], 4, 200);
    expect(test.camera.view.x).toBeLessThan(zoomed.x);
  });

  it('taps once after waiting for a second tap, in the plan\'s own pixels', () => {
    const test = setup();
    test.camera.pointerDown(1, 195, 300, true);
    test.advance(40);
    test.camera.pointerUp(1, 195, 300);
    expect(test.events.onTap).not.toHaveBeenCalled();
    test.advance(SCENE_GESTURES.doubleTapMs + 16);
    expect(test.events.onTap).toHaveBeenCalledTimes(1);
    const [x, y, touch] = test.events.onTap.mock.calls[0]!;
    expect(x).toBeCloseTo(195 / BASE);
    expect(y).toBeCloseTo(300 / BASE);
    expect(touch).toBe(true);
    // A long press or a finger that moved is not a tap.
    test.camera.pointerDown(1, 195, 300, true);
    test.advance(SCENE_GESTURES.tapDurationMs + 50);
    test.camera.pointerUp(1, 195, 300);
    test.advance(400);
    expect(test.events.onTap).toHaveBeenCalledTimes(1);
  });

  it('goes back to the opening view on a double tap, without picking', () => {
    const test = setup();
    test.camera.pointerDown(1, 150, 300, true);
    test.camera.pointerDown(2, 250, 300, true);
    test.camera.pointerMove(1, 50, 300);
    test.camera.pointerMove(2, 350, 300);
    test.camera.pointerUp(1, 50, 300);
    test.camera.pointerUp(2, 350, 300);
    expect(test.camera.view.scale).toBeGreaterThan(BASE);
    for (let tap = 0; tap < 2; tap++) {
      test.camera.pointerDown(1, 200, 300, true);
      test.advance(32);
      test.camera.pointerUp(1, 200, 300);
      test.advance(64);
    }
    expect(test.camera.view).toEqual({ x: 0, y: 0, scale: BASE });
    test.advance(600);
    expect(test.events.onTap).not.toHaveBeenCalled();
  });

  it('a touch that stops a glide picks nothing', () => {
    const test = setup();
    test.camera.resize({ width: WIDTH, height: 300, visibleHeight: 300, density: 3 });
    drag(test, [200, 250], [200, 190], 4);
    test.advance(32);
    const gliding = test.camera.view.y;
    test.advance(16);
    expect(test.camera.view.y).toBeLessThan(gliding);
    test.camera.pointerDown(1, 200, 300, true);
    test.advance(32);
    test.camera.pointerUp(1, 200, 300);
    const stopped = test.camera.view.y;
    test.advance(600);
    expect(test.events.onTap).not.toHaveBeenCalled();
    expect(test.camera.view.y).toBe(stopped);
  });

  it('moves to a selection, centred in the part the panel leaves free; at once with reduced motion', () => {
    const test = setup();
    test.camera.resize({ width: WIDTH, height: HEIGHT, visibleHeight: HEIGHT / 2, density: 3 });
    test.camera.moveTo(96, 300);
    expect(test.camera.view.y).toBe(0);
    test.advance(SCENE_GESTURES.moveMs + 32);
    expect(test.camera.view.y).toBeCloseTo(HEIGHT / 4 - 300 * BASE);
    expect(test.pending()).toBe(0);
    const reduced = setup();
    reduced.camera.setReduced(true);
    reduced.camera.moveTo(96, 200);
    expect(reduced.camera.view.y).toBeCloseTo(HEIGHT / 2 - 200 * BASE);
    // A selection is the person's own view: the opening focus no longer applies.
    reduced.camera.setFocus('sala');
    expect(reduced.camera.view.y).toBeCloseTo(HEIGHT / 2 - 200 * BASE);
  });

  it('pans with a wheel inside the plan and forgets every finger when the page hides', () => {
    const test = setup();
    test.camera.scrollBy(0, 120);
    expect(test.camera.view.y).toBe(-120);
    test.camera.scrollBy(50, -5000);
    expect(test.camera.view).toEqual({ x: 0, y: 0, scale: BASE });
    test.camera.pointerDown(1, 200, 100, true);
    test.camera.pointerMove(1, 200, 200);
    test.camera.releaseAll();
    test.advance(400);
    expect(test.camera.pull).toBe(0);
    test.camera.pointerUp(1, 200, 200);
    expect(test.events.onPullRefresh).not.toHaveBeenCalled();
  });
});

describe('planRect', () => {
  it('lands the plan on whole device pixels at a fractional scale', () => {
    const rect = planRect({ x: 0, y: -120.4, scale: BASE }, 3);
    expect(rect).toEqual({ x: 0, y: -361, width: 1170, height: Math.round(PLAN_HEIGHT * BASE * 3) });
    for (const value of Object.values(rect)) expect(Number.isInteger(value)).toBe(true);
  });
});

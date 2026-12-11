import type { TestAPI } from './testAPI';
import { PLAN_HEIGHT, PLAN_WIDTH } from './plan';
import { OFFICE_ZOOM, centerOn, clampPan, restingY, zoomAt, type Viewport } from './viewport';

export function suite({ describe, it, expect }: TestAPI) {
  describe('the office camera', () => {
    it('clamps a pan inside the plan and centres a plan smaller than the viewport', () => {
      expect(clampPan(-900, 384, 500)).toBe(-116);
      expect(clampPan(90, 384, 500)).toBe(0);
      expect(clampPan(-40, 400, 300)).toBe(50);
    });

    it('keeps the pinch focal point over the same spot and snaps to whole physical pixels', () => {
      const v: Viewport = { x: 0, y: 0, scale: 2 };
      zoomAt(v, 3.1, 100, 200, 384, 500, 2, 2);
      expect((v.scale * 2) % 1).toBe(0);
      expect((100 - v.x) / v.scale).toBe(50);
      expect((200 - v.y) / v.scale).toBe(100);
      zoomAt(v, 200, 100, 200, 384, 500, 2, 2);
      expect(v.scale).toBe(2 * OFFICE_ZOOM.max);
    });

    it('opens filling the width and never zooms out below it', () => {
      const base = 390 / PLAN_WIDTH;
      const v: Viewport = { x: 0, y: 0, scale: base };
      zoomAt(v, base * 1.01, 195, 300, 390, 700, base, 2);
      expect(v.scale).toBe(base);
      expect(v.x).toBe(0);
      zoomAt(v, base * 0.5, 195, 300, 390, 700, base, 2);
      expect(v.scale).toBe(base);
      zoomAt(v, base * 2, 195, 300, 390, 700, base, 2);
      expect(v.scale).toBe(4);
      // Other limits (the native app passes its own).
      zoomAt(v, base * 10, 195, 300, 390, 700, base, 2, 1, 2);
      expect(v.scale).toBe(4);
    });

    it('rests at the top of the office or on the game room at the bottom', () => {
      const content = PLAN_HEIGHT * 2;
      expect(restingY('arriba', 600, content)).toBe(0);
      expect(restingY(null, 600, content)).toBe(0);
      expect(restingY('sala', 600, content)).toBe(600 - content);
      expect(restingY('sala', 1000, content)).toBe(Math.round((1000 - content) / 2));
    });

    it('centres a point of the plan, without leaving the plan', () => {
      const v: Viewport = { x: 0, y: 0, scale: 2 };
      centerOn(v, 96, 226, 384, 400);
      expect(v.x).toBe(0);
      expect(v.y).toBe(200 - 226 * 2);
      centerOn(v, 96, 0, 384, 400);
      expect(v.y).toBe(0);
      centerOn(v, 96, PLAN_HEIGHT, 384, 400);
      expect(v.y).toBe(400 - PLAN_HEIGHT * 2);
      const zoomed: Viewport = { x: 0, y: 0, scale: 4 };
      centerOn(zoomed, 150, 100, 384, 400);
      expect(zoomed.x).toBe(clampPan(192 - 600, 384, PLAN_WIDTH * 4));
    });
  });
}

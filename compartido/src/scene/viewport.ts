// The office camera: where the plan sits in the scene's viewport, and how a pinch zooms it. Shared by the native app
// (movil/src/scene/viewport.ts passes its own zoom limits, officeGestures) and the PWA (oficina/src/scene/camera.ts).
// Every function is a worklet: the native app runs them on the UI thread.
import { PLAN_HEIGHT, PLAN_WIDTH } from './plan';

/** Top-left of the plan in the viewport (px) and px per logical pixel. */
export interface Viewport { x: number; y: number; scale: number }

/** Where the camera opens: the top of the office, or the game room at the bottom when nobody works. */
export type SceneFocus = 'arriba' | 'sala';

/** The pinch stays between these multiples of the opening scale (native: officeGestures.minZoom / maxZoom). */
export const OFFICE_ZOOM = { min: 1, max: 3 } as const;

/** A pan along one axis, kept inside the plan; a plan smaller than the viewport is centred. */
export function clampPan(value: number, viewport: number, content: number): number {
  'worklet';
  return content <= viewport ? Math.round((viewport - content) / 2) : Math.max(viewport - content, Math.min(0, value));
}

/**
 * The opening scale fills the screen's width, whatever fraction of a pixel that takes; zoomed in, the pinch snaps to whole
 * physical pixels (no blurred in-between levels) and never goes below the opening scale. The focal point (fx, fy) stays
 * over the same spot of the plan.
 */
export function zoomAt(
  view: Viewport, requested: number, fx: number, fy: number, width: number, height: number, base: number, density: number,
  minZoom: number = OFFICE_ZOOM.min, maxZoom: number = OFFICE_ZOOM.max,
) {
  'worklet';
  const snapped = Math.round(Math.max(base * minZoom, Math.min(base * maxZoom, requested)) * density) / density;
  const scale = snapped <= base ? base : snapped;
  const ratio = scale / view.scale;
  view.x = clampPan(fx - (fx - view.x) * ratio, width, PLAN_WIDTH * scale);
  view.y = clampPan(fy - (fy - view.y) * ratio, height, PLAN_HEIGHT * scale);
  view.scale = scale;
}

/** The vertical pan at rest on `focus`: the top of the plan, or its bottom (the game room). */
export function restingY(focus: SceneFocus | null | undefined, height: number, content: number): number {
  'worklet';
  return focus === 'sala' ? clampPan(height - content, height, content) : clampPan(0, height, content);
}

/** Moves the view so that the logical point (px, py) sits in the middle of a `width` × `height` viewport, clamped. */
export function centerOn(view: Viewport, px: number, py: number, width: number, height: number) {
  'worklet';
  view.x = clampPan(width / 2 - px * view.scale, width, PLAN_WIDTH * view.scale);
  view.y = clampPan(height / 2 - py * view.scale, height, PLAN_HEIGHT * view.scale);
}

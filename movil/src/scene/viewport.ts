// The camera math is shared with the PWA (compartido/src/scene/viewport.ts); the app keeps its zoom limits in
// officeGestures, so the theme still decides them.
import { clampPan, zoomAt as zoomWithin, type Viewport } from '@compartido/scene/viewport';
import { officeGestures } from '@/theme/motion';

export { clampPan, type Viewport };
/**
 * The opening scale fills the screen's width, whatever fraction of a pixel that takes; zoomed in, the pinch snaps to whole
 * physical pixels (no blurred in-between levels) and never goes below the opening scale.
 */
export function zoomAt(view: Viewport, requested: number, fx: number, fy: number, width: number, height: number, base: number, density: number) {
  'worklet';
  zoomWithin(view, requested, fx, fy, width, height, base, density, officeGestures.minZoom, officeGestures.maxZoom);
}

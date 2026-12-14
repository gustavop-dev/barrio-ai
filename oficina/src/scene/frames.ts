// What both scene views share: the atlas, whether the page is on screen, and the frame loop that steps the engine.
import { useEffect, useState, useSyncExternalStore } from 'react';
import { loadAtlas, type AtlasImage } from './atlas';
import type { OfficeEngine } from './engine';
import { ZONE_LABELS } from './plan';
import type { ZoneId } from './roles';

/** The sprite atlas, once loaded (or the failure). */
export function useAtlas(): { atlas: AtlasImage | null; failed: boolean } {
  const [atlas, setAtlas] = useState<AtlasImage | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let alive = true;
    loadAtlas()
      .then((image) => {
        if (alive) setAtlas(image);
      })
      .catch(() => {
        if (alive) setFailed(true);
      });
    return () => {
      alive = false;
    };
  }, []);
  return { atlas, failed };
}

function subscribeVisibility(callback: () => void) {
  document.addEventListener('visibilitychange', callback);
  return () => document.removeEventListener('visibilitychange', callback);
}

/** False while the page is hidden (another app, the lock screen, another tab): the scene stops drawing. */
export function usePageVisible(): boolean {
  return useSyncExternalStore(
    subscribeVisibility,
    () => document.visibilityState !== 'hidden',
    () => true,
  );
}

/** The engine never jumps more than this in one frame (a slow frame, or the first one after a pause). */
export const MAX_FRAME_MS = 60;

/**
 * While `running`, steps the engine and calls `draw` every animation frame. Stopped (the scene is still, covered or the
 * page hidden), the engine's clock does not advance: nobody walks while nobody can see it. The first frame after a stop
 * does not count the time away.
 */
export function useFrameLoop(engine: OfficeEngine, running: boolean, draw: () => void) {
  useEffect(() => {
    if (!running || typeof requestAnimationFrame !== 'function') return;
    let frame = 0;
    let last: number | null = null;
    const loop = (time: number) => {
      if (last !== null) engine.step(Math.min(MAX_FRAME_MS, Math.max(0, time - last)));
      last = time;
      draw();
      frame = requestAnimationFrame(loop);
    };
    frame = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(frame);
  }, [running, engine, draw]);
}

/**
 * The zone whose name tag is under the logical point (x, y), measured from the tags in `layer` (laid out at `scale` CSS
 * px per logical pixel). Tags are tested before the people, as in the native app: a tag covers whoever stands under it.
 */
export function labelAt(layer: HTMLElement | null, x: number, y: number, scale: number): ZoneId | null {
  if (!layer || !scale) return null;
  for (const tag of layer.querySelectorAll<HTMLElement>('[data-zone]')) {
    const width = tag.offsetWidth / scale;
    const height = tag.offsetHeight / scale;
    const left = tag.offsetLeft / scale;
    const top = tag.offsetTop / scale;
    const zone = ZONE_LABELS.find((label) => label.zone === tag.dataset.zone)?.zone;
    if (zone && width && height && x >= left && x < left + width && y >= top && y < top + height) return zone;
  }
  return null;
}

// The phone's scene, as the native app's (movil/src/scene/OfficeCanvas.tsx): its own viewport between the bars, the plan
// filling the width (a fractional scale, as the app), panned up and down, pinched (1× to 3×), flung, double-tapped back
// to the opening view, pulled down from the top to refresh. The camera (camera.ts) is plain code fed with pointer
// events; moving it never renders React: it repeats the copy of the plan onto the canvas (renderer.ts) and moves the
// name tags' layer, once per frame at most.
import { useCallback, useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore, type PointerEvent, type ReactNode } from 'react';
import { OfficeCamera, SCENE_GESTURES, type SceneFocus } from './camera';
import type { OfficeEngine } from './engine';
import { labelAt, useAtlas, useFrameLoop, usePageVisible } from './frames';
import { SCENE_LABEL, type ScenePick } from './OfficeCanvas';
import { PLAN_HEIGHT, PLAN_WIDTH, zoneAt } from './plan';
import { SceneRenderer } from './renderer';
import type { CharacterId, ZoneId } from './roles';
import { useDeviceRatio } from './useMediaQuery';

/** Where selecting something moves the camera (logical px of the plan); a new object moves it again. */
export interface CameraTarget {
  x: number;
  y: number;
}

export interface SceneViewportProps {
  engine: OfficeEngine;
  selectedRole: CharacterId | null;
  selectedZone: ZoneId | null;
  onPick: (pick: ScenePick) => void;
  /** Something covers the scene (a modal, the capture sheet, the panel at full height): nobody walks, nothing draws. */
  covered: boolean;
  reduced: boolean;
  /** Where the camera opens, until the person moves the scene. */
  focus: SceneFocus | null;
  /** The part of the scene's height the open panel leaves free (1 without the panel). */
  visibleFraction: number;
  target: CameraTarget | null;
  /** A pull down from the top of the plan, released past the threshold. */
  onPullRefresh: () => void;
  /** The pull's spinner turns while this is true. */
  refreshing: boolean;
  /** The name tags, laid out at `scale` CSS px per logical pixel; they move with the camera. */
  labels: (scale: number) => ReactNode;
  /** Over the scene, fixed while it moves (the «now» line, the paused shade, the notes). */
  children?: ReactNode;
}

interface Size {
  width: number;
  height: number;
}

/** The element's size, kept up to date (ResizeObserver). */
function useSize(): [(node: HTMLElement | null) => void, Size | null] {
  const [size, setSize] = useState<Size | null>(null);
  const observer = useRef<ResizeObserver | null>(null);
  const ref = useCallback((node: HTMLElement | null) => {
    observer.current?.disconnect();
    observer.current = null;
    if (!node) return;
    const measure = (width: number, height: number) =>
      setSize((previous) => (previous && previous.width === width && previous.height === height ? previous : { width, height }));
    const box = node.getBoundingClientRect();
    if (box.width && box.height) measure(Math.round(box.width), Math.round(box.height));
    if (typeof ResizeObserver !== 'function') return;
    observer.current = new ResizeObserver((entries) => {
      const rect = entries[0]?.contentRect;
      if (rect && rect.width && rect.height) measure(Math.round(rect.width), Math.round(rect.height));
    });
    observer.current.observe(node);
  }, []);
  return [ref, size];
}

/** Touches that start here belong to iOS (the back swipe) or to a sheet: the scene leaves them alone. */
function ignoredTouch(event: PointerEvent<HTMLElement>): boolean {
  if (event.pointerType !== 'mouse' && event.clientX < SCENE_GESTURES.edgeWidth) return true;
  const target = event.target instanceof Element ? event.target : null;
  return Boolean(target?.closest('[role="dialog"], [aria-modal="true"]'));
}

export function SceneViewport(props: SceneViewportProps) {
  const { engine, selectedRole, selectedZone, covered, reduced, focus, visibleFraction, target, refreshing, labels, children } = props;
  const [measure, size] = useSize();
  const ratio = useDeviceRatio();
  const visible = usePageVisible();
  const { atlas, failed } = useAtlas();
  const snapshot = useSyncExternalStore(engine.subscribe, engine.getSnapshot, engine.getSnapshot);

  const canvas = useRef<HTMLCanvasElement>(null);
  const layer = useRef<HTMLDivElement>(null);
  const spinner = useRef<HTMLDivElement>(null);
  const box = useRef<DOMRect | null>(null);
  const latest = useRef({ props, atlas, size, running: false });
  const [renderer] = useState(() => new SceneRenderer(engine));
  const frame = useRef(0);
  const applied = useRef({ layer: '', spinner: '' });

  const [camera] = useState(() => new OfficeCamera());

  /** Copies the painted plan through the camera and moves the tags with it; no layout is read here. */
  const show = useCallback(() => {
    const element = canvas.current;
    const current = latest.current.size;
    if (!element || !current) return;
    const view = camera.view;
    renderer.present(element, { x: view.x, y: view.y + camera.pull, scale: view.scale }, element.width / current.width);
    const transform = `translate3d(${view.x}px, ${view.y + camera.pull}px, 0) scale(${view.scale / camera.baseScale})`;
    if (layer.current && applied.current.layer !== transform) {
      layer.current.style.transform = transform;
      applied.current.layer = transform;
    }
    const refreshing = latest.current.props.refreshing;
    const pulled = Math.max(0, camera.pull);
    const threshold = SCENE_GESTURES.pullRefresh * SCENE_GESTURES.rubber;
    const ready = pulled >= threshold;
    const state = refreshing ? 'refreshing' : `${Math.round(pulled)}:${ready}`;
    if (spinner.current && applied.current.spinner !== state) {
      applied.current.spinner = state;
      spinner.current.style.opacity = String(refreshing ? 1 : Math.min(1, pulled / threshold));
      spinner.current.style.transform = `translate(-50%, ${refreshing ? 12 : Math.min(pulled, 40) - 24}px) rotate(${Math.round(pulled * 8)}deg)`;
      spinner.current.classList.toggle('ready', ready);
    }
  }, [camera, renderer]);

  const paint = useCallback(() => {
    const current = latest.current;
    renderer.paint(current.atlas, current.props.selectedRole, current.props.selectedZone);
    show();
  }, [renderer, show]);

  // The camera moved: one copy at the next frame, unless the frame loop already draws every frame. A tap picks the
  // name tag under the finger first, then a person (a finger's target), then the zone.
  useEffect(() => {
    const stop = camera.listen({
      onChange: () => {
        if (latest.current.running || frame.current || typeof requestAnimationFrame !== 'function') return;
        frame.current = requestAnimationFrame(() => {
          frame.current = 0;
          show();
        });
      },
      onTap: (x, y, touch) => {
        const pick = latest.current.props.onPick;
        const tag = labelAt(layer.current, x, y, camera.baseScale);
        if (tag) return pick({ kind: 'zone', id: tag });
        const reach = touch ? SCENE_GESTURES.touchTarget / camera.view.scale : undefined;
        const role = engine.hit(x, y, reach, reach);
        if (role) return pick({ kind: 'role', id: role });
        const zone = zoneAt(x, y);
        if (zone) pick({ kind: 'zone', id: zone });
      },
      onPullRefresh: () => latest.current.props.onPullRefresh(),
    });
    return () => {
      stop();
      cancelAnimationFrame(frame.current);
      frame.current = 0;
    };
  }, [camera, engine, show]);

  const animated = !snapshot.still && !snapshot.halted;
  const running = animated && !covered && visible;
  useEffect(() => {
    latest.current = { props, atlas, size, running };
  });
  useFrameLoop(engine, running, paint);

  // Not running: paint when something on the plan changes (and after a resize, which clears the canvas).
  useEffect(() => {
    if (!running) paint();
  }, [running, paint, snapshot, atlas, selectedRole, selectedZone, size, ratio]);

  useEffect(() => {
    if (!visible) camera.releaseAll();
  }, [camera, visible]);
  useEffect(() => () => camera.dispose(), [camera]);

  // The viewport and the panel decide the camera's bounds; selecting moves it (after the bounds, in the same commit).
  useLayoutEffect(() => {
    camera.setReduced(reduced);
    if (!size) return;
    camera.resize({ width: size.width, height: size.height, visibleHeight: Math.round(size.height * visibleFraction), density: ratio });
  }, [camera, size, visibleFraction, ratio, reduced]);
  useLayoutEffect(() => {
    if (size) camera.setFocus(focus);
  }, [camera, size, focus]);
  const moved = useRef<CameraTarget | null>(null);
  useLayoutEffect(() => {
    if (!size || !target || moved.current === target) return;
    moved.current = target;
    camera.moveTo(target.x, target.y);
  }, [camera, size, target]);
  useEffect(() => {
    applied.current.spinner = '';
    show();
  }, [refreshing, show]);

  // iOS zooms the page with two fingers through its own gesture events: over the scene the pinch is the camera's.
  const surface = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    const node = surface.current;
    if (!node) return;
    const prevent = (event: Event) => event.preventDefault();
    // A mouse wheel or a trackpad on a narrow window pans the plan (the page itself does not scroll here).
    const wheel = (event: WheelEvent) => {
      if (event.ctrlKey) return;
      event.preventDefault();
      const unit = event.deltaMode === 1 ? 16 : 1;
      camera.scrollBy(event.deltaX * unit, event.deltaY * unit);
    };
    node.addEventListener('gesturestart', prevent);
    node.addEventListener('gesturechange', prevent);
    node.addEventListener('wheel', wheel, { passive: false });
    return () => {
      node.removeEventListener('gesturestart', prevent);
      node.removeEventListener('gesturechange', prevent);
      node.removeEventListener('wheel', wheel);
    };
  }, [camera]);

  const at = (event: PointerEvent<HTMLElement>) => {
    const rect = box.current ?? event.currentTarget.getBoundingClientRect();
    return { x: event.clientX - rect.left, y: event.clientY - rect.top };
  };

  // One ref for the element's life: a new function each render would run again on every commit, measure during it and
  // (with a size change pending) loop until React gives up and the whole app goes blank.
  const attach = useCallback(
    (node: HTMLDivElement | null) => {
      surface.current = node;
      measure(node);
    },
    [measure],
  );

  const base = size ? size.width / PLAN_WIDTH : 1;
  const width = size?.width ?? 0;
  const height = size?.height ?? 0;

  return (
    <div
      className="of-scene"
      ref={attach}
      data-no-pull
    >
      <div
        className="of-viewport"
        onPointerDown={(event) => {
          if (ignoredTouch(event)) return;
          if (event.pointerType === 'mouse' && event.button !== 0) return;
          box.current = event.currentTarget.getBoundingClientRect();
          event.currentTarget.setPointerCapture?.(event.pointerId);
          const point = at(event);
          camera.pointerDown(event.pointerId, point.x, point.y, event.pointerType !== 'mouse');
        }}
        onPointerMove={(event) => {
          const point = at(event);
          camera.pointerMove(event.pointerId, point.x, point.y);
        }}
        onPointerUp={(event) => {
          const point = at(event);
          camera.pointerUp(event.pointerId, point.x, point.y);
        }}
        onPointerCancel={(event) => camera.pointerCancel(event.pointerId)}
      >
        <canvas
          ref={canvas}
          className="of-canvas"
          width={Math.round(width * ratio)}
          height={Math.round(height * ratio)}
          style={{ width, height }}
          role="img"
          aria-label={SCENE_LABEL}
        />
        <div className="of-viewport-tags" ref={layer} style={{ width: PLAN_WIDTH * base, height: PLAN_HEIGHT * base }}>
          {labels(base)}
        </div>
        <div className={refreshing ? 'ptr of-pull refreshing' : 'ptr of-pull'} ref={spinner} aria-hidden="true">
          <span className="ptr-spinner" />
        </div>
      </div>
      {children}
      {failed ? (
        <p className="of-canvas-error" role="alert">
          No se pudo cargar el dibujo de la oficina. Recarga la página.
        </p>
      ) : null}
    </div>
  );
}

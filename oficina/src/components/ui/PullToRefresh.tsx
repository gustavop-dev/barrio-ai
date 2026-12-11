// Pull to refresh, as the native app's lists: on the phone layout, a finger pulling the page down from its top shows a
// small indicator under the top bar, and releasing it past the threshold reloads what is on screen (every active
// query). One mechanism for every view, mounted by the shell. It stays out of the way of everything that moves on its
// own: sheets and dialogs, anything marked `data-no-pull` (the office scene's sheet), fields, an inner list already
// scrolled, a page not at its top, a mouse. A view that must not have it calls useNoPullToRefresh().
import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { matchesMedia, PHONE_LAYOUT } from '../../lib/media';
import { isScrollLocked } from './scrollLock';

/** The indicator follows the finger at this fraction (it resists). */
const RESISTANCE = 0.5;
/** Indicator travel (px) past which a release refreshes: about 120px of finger. */
export const PULL_THRESHOLD = 60;
const PULL_MAX = 90;
/** A finger must move this far down, more down than sideways, before it counts as a pull. */
const SLOP = 8;
/** The indicator stays at least this long, so a quick refresh does not flash. */
const MIN_SPIN_MS = 500;
const SKIP = '[data-no-pull], [role="dialog"], [aria-modal="true"], .bottomnav, input, textarea, select, [contenteditable="true"]';

let optOuts = 0;

/** While the calling view is mounted, pulling does not refresh. */
export function useNoPullToRefresh() {
  useEffect(() => {
    optOuts += 1;
    return () => {
      optOuts -= 1;
    };
  }, []);
}

/** An inner scroller between the finger and the page that is not at its top: the finger scrolls it, not the page. */
function insideScrolled(target: Element): boolean {
  for (let node: Element | null = target; node && node !== document.body && node !== document.documentElement; node = node.parentElement) {
    if (node.scrollTop > 0) return true;
  }
  return false;
}

export function PullToRefresh({ onRefresh }: { onRefresh?: () => Promise<unknown> }) {
  const queryClient = useQueryClient();
  const [pull, setPull] = useState(0);
  const [refreshing, setRefreshing] = useState(false);
  const latest = useRef({ onRefresh, refreshing });
  useEffect(() => {
    latest.current = { onRefresh, refreshing };
  });

  useEffect(() => {
    let start: { x: number; y: number } | null = null;
    let pulling = false;
    let distance = 0;

    const reset = () => {
      start = null;
      pulling = false;
      distance = 0;
      document.removeEventListener('touchmove', onMove);
    };

    const onMove = (event: TouchEvent) => {
      const touch = event.touches[0];
      if (!start || !touch || event.touches.length !== 1) return reset();
      const dy = touch.clientY - start.y;
      const dx = touch.clientX - start.x;
      if (!pulling) {
        if (dy < -SLOP || Math.abs(dx) > SLOP || window.scrollY > 0) return reset();
        if (dy < SLOP || Math.abs(dx) > dy) return;
        pulling = true;
      }
      if (event.cancelable) event.preventDefault();
      distance = Math.max(0, Math.min(PULL_MAX, (dy - SLOP) * RESISTANCE));
      setPull(distance);
    };

    const onStart = (event: TouchEvent) => {
      reset();
      const touch = event.touches[0];
      if (!touch || event.touches.length !== 1 || latest.current.refreshing || optOuts > 0) return;
      if (!matchesMedia(PHONE_LAYOUT) || isScrollLocked() || window.scrollY > 0) return;
      const target = event.target instanceof Element ? event.target : null;
      if (!target || target.closest(SKIP) || insideScrolled(target)) return;
      start = { x: touch.clientX, y: touch.clientY };
      // Only now a non-passive listener: the rest of the time touch scrolling is never held up.
      document.addEventListener('touchmove', onMove, { passive: false });
    };

    const onEnd = () => {
      const pulled = pulling ? distance : 0;
      reset();
      if (pulled < PULL_THRESHOLD) {
        setPull(0);
        return;
      }
      setRefreshing(true);
      setPull(PULL_THRESHOLD);
      const started = Date.now();
      const refresh = latest.current.onRefresh ?? (() => queryClient.refetchQueries({ type: 'active' }));
      void Promise.resolve()
        .then(refresh)
        .catch(() => undefined)
        .then(() => new Promise((resolve) => setTimeout(resolve, Math.max(0, MIN_SPIN_MS - (Date.now() - started)))))
        .then(() => {
          setRefreshing(false);
          setPull(0);
        });
    };

    document.addEventListener('touchstart', onStart, { passive: true });
    document.addEventListener('touchend', onEnd);
    document.addEventListener('touchcancel', onEnd);
    return () => {
      reset();
      document.removeEventListener('touchstart', onStart);
      document.removeEventListener('touchend', onEnd);
      document.removeEventListener('touchcancel', onEnd);
    };
  }, [queryClient]);

  const ready = pull >= PULL_THRESHOLD;
  return (
    <>
      <div
        className={['ptr', refreshing ? 'refreshing' : '', ready ? 'ready' : ''].filter(Boolean).join(' ')}
        style={pull || refreshing ? { opacity: Math.min(1, pull / PULL_THRESHOLD), transform: `translate(-50%, ${pull}px)` } : undefined}
        aria-hidden="true"
      >
        <span className="ptr-spinner" style={refreshing ? undefined : { transform: `rotate(${pull * 4}deg)` }} />
      </div>
      <span className="vh" role="status" aria-live="polite">
        {refreshing ? 'Actualizando…' : ''}
      </span>
    </>
  );
}

// Each view keeps its scroll, like the tabs of the native app. Going back (POP) puts the page where it was in that
// history entry; opening a bar view (Oficina, Bandeja, Resultados…) puts it where it was the last time it was seen;
// any other new view starts at the top, and an #anchor scrolls to its section. Positions are saved while scrolling,
// never while a sheet holds the page (scrollLock), and the browser's own restoration is off so the two do not fight.
import { useEffect, useLayoutEffect, useRef } from 'react';
import { useLocation, useNavigationType } from 'react-router-dom';
import { isScrollLocked } from '../components/ui/scrollLock';

/** The views of the bars: opened again from a bar, they come back where they were. */
const BAR_VIEWS = new Set(['/', '/tu-turno', '/notificaciones', '/calendario', '/resultados', '/personas', '/ajustes']);
/** How long a restore waits for the content (a list still loading) to be tall enough. */
const RESTORE_WAIT_MS = 1500;
/** How long an #anchor keeps following its section while the sections above it are still loading. */
const ANCHOR_FOLLOW_MS = 10_000;

const byEntry = new Map<string, number>();
const byView = new Map<string, number>();

function scrollTop(y: number) {
  window.scrollTo?.(0, y);
}

/**
 * Repeats `step` every frame until it says it is done, the content had `maxMs` to load, or the person touches,
 * wheels or types (then the page is theirs). Returns the cancel.
 */
function settle(step: () => boolean, maxMs = RESTORE_WAIT_MS): () => void {
  let frame = 0;
  let cancelled = false;
  const started = Date.now();
  const stop = () => {
    cancelled = true;
    cancelAnimationFrame(frame);
    window.removeEventListener('touchstart', stop);
    window.removeEventListener('wheel', stop);
    window.removeEventListener('keydown', stop);
  };
  const attempt = () => {
    if (cancelled) return;
    if (step() || Date.now() - started > maxMs) {
      stop();
      return;
    }
    frame = requestAnimationFrame(attempt);
  };
  window.addEventListener('touchstart', stop, { passive: true });
  window.addEventListener('wheel', stop, { passive: true });
  window.addEventListener('keydown', stop);
  attempt();
  return stop;
}

/** Scrolls to `y` as soon as the page is tall enough (a list still loading). */
function restore(y: number): () => void {
  if (y <= 0) {
    scrollTop(0);
    return () => {};
  }
  return settle(() => {
    const reachable = document.documentElement.scrollHeight - window.innerHeight;
    scrollTop(Math.min(y, Math.max(0, reachable)));
    return reachable >= y;
  });
}

/** A section above `element` is still loading (its skeleton is on screen): it will grow and push `element` down. */
function loadingAbove(element: Element): boolean {
  for (const skeleton of document.querySelectorAll('.skeleton-group')) {
    if (!skeleton.contains(element) && skeleton.compareDocumentPosition(element) & Node.DOCUMENT_POSITION_FOLLOWING) return true;
  }
  return false;
}

/**
 * Scrolls to the #anchor's section (under the sticky top bar: its scroll-margin-top), and keeps it there while the
 * sections above it finish loading and grow (Ajustes › Fotos de perfil sits under five of them), as the native app
 * follows its target until Gustavo scrolls. A touch, the wheel or a key gives the page back at once.
 */
function scrollToAnchor(hash: string): () => void {
  const id = decodeURIComponent(hash.slice(1));
  let lastTop: number | null = null;
  let still = 0;
  return settle(() => {
    const element = document.getElementById(id);
    if (!element) return false;
    const top = element.getBoundingClientRect().top;
    if (lastTop === null || Math.abs(top - lastTop) > 1) element.scrollIntoView?.({ block: 'start' });
    still = lastTop !== null && Math.abs(top - lastTop) <= 1 ? still + 1 : 0;
    lastTop = element.getBoundingClientRect().top;
    // Done once it stayed put for a few frames and nothing above it is still loading.
    return still >= 10 && !loadingAbove(element);
  }, ANCHOR_FOLLOW_MS);
}

/** The shell's scroll on navigation (replaces the old «always to the top»). */
export function useScrollMemory() {
  const location = useLocation();
  const action = useNavigationType();
  const at = useRef({ key: location.key, pathname: location.pathname, view: `${location.pathname}${location.search}` });

  useEffect(() => {
    if ('scrollRestoration' in history) history.scrollRestoration = 'manual';
    let frame = 0;
    const onScroll = () => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        if (isScrollLocked()) return;
        byEntry.set(at.current.key, window.scrollY);
        byView.set(at.current.view, window.scrollY);
      });
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener('scroll', onScroll);
    };
  }, []);

  useLayoutEffect(() => {
    const view = `${location.pathname}${location.search}`;
    const sameView = at.current.pathname === location.pathname;
    at.current = { key: location.key, pathname: location.pathname, view };
    if (location.hash) return scrollToAnchor(location.hash);
    if (action === 'POP') {
      const saved = byEntry.get(location.key);
      if (saved !== undefined) return restore(saved);
    } else if (!sameView && BAR_VIEWS.has(location.pathname) && byView.has(view)) {
      return restore(byView.get(view)!);
    }
    // Only the query changed (a tab, a filter, the day of the calendar): the scroll stays.
    if (!sameView) scrollTop(0);
    // The key changes on every navigation, the pathname and the search not always.
  }, [location.key, location.pathname, location.search, location.hash, action]);
}

/** For tests. */
export function resetScrollMemoryForTests() {
  byEntry.clear();
  byView.clear();
}

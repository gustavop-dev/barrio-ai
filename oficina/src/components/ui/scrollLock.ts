// Page scroll lock for sheets and modals. `body.style.overflow = 'hidden'` alone does not hold on iOS Safari: a finger
// on the backdrop, or on a sheet whose content does not scroll, still moves the page behind (and the rubber band).
// While locked: body gets `overflow: hidden` (desktop, keyboard), a non-passive touchmove listener cancels every touch
// move that is not scrolling something inside an open sheet, and the page's scroll position is put back on unlock (iOS
// may pan the page to show a focused field). Only body is locked, never html: with html no longer `visible` the body
// stops handing its overflow to the viewport and becomes its own scroller at 0, and the sticky bars jump off screen.
// The page is never moved to `position: fixed` either: the sticky top bar stays where it is behind the backdrop.

let locks = 0;
/** Told when the page becomes locked or free again (the toast moves out of an open sheet's way). */
const listeners = new Set<() => void>();
let savedY = 0;
let savedOverflow: string | null = null;
const roots = new Set<HTMLElement>();
let startY = 0;

function canScroll(element: HTMLElement, towardsTop: boolean): boolean {
  const style = window.getComputedStyle(element);
  if (!/(auto|scroll)/.test(style.overflowY)) return false;
  if (element.scrollHeight <= element.clientHeight + 1) return false;
  return towardsTop ? element.scrollTop > 0 : element.scrollTop + element.clientHeight < element.scrollHeight - 1;
}

/** Whether a touch move on `target` scrolls something inside an open sheet (then it is allowed). */
function scrollsInsideSheet(target: EventTarget | null, deltaY: number): boolean {
  if (!(target instanceof Node)) return false;
  const root = [...roots].find((node) => node.contains(target));
  if (!root) return false;
  // A finger moving down (deltaY > 0) scrolls the content towards its top.
  const towardsTop = deltaY > 0;
  for (let node: Node | null = target; node && node !== root.parentNode; node = node.parentNode) {
    if (node instanceof HTMLElement && canScroll(node, towardsTop)) return true;
    if (node === root) break;
  }
  return false;
}

function onTouchStart(event: TouchEvent) {
  startY = event.touches[0]?.clientY ?? 0;
}

function onTouchMove(event: TouchEvent) {
  // Two fingers: pinch zoom stays possible.
  if (event.touches.length > 1) return;
  // Moving the caret or a selection inside a field.
  if (event.target instanceof Element && event.target.closest('input, textarea, select, [contenteditable="true"]')) return;
  const y = event.touches[0]?.clientY ?? startY;
  if (scrollsInsideSheet(event.target, y - startY)) return;
  if (event.cancelable) event.preventDefault();
}

/**
 * Locks the page's scroll while a sheet is open. `root` is the sheet's panel: its own scrolling keeps working. Returns
 * the unlock; locks nest (a confirmation over a sheet) and the page comes back only when the last one goes.
 */
export function lockScroll(root?: HTMLElement | null): () => void {
  if (root) roots.add(root);
  if (locks === 0) {
    savedY = window.scrollY;
    savedOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    document.addEventListener('touchstart', onTouchStart, { passive: true });
    document.addEventListener('touchmove', onTouchMove, { passive: false });
  }
  locks += 1;
  if (locks === 1) listeners.forEach((listener) => listener());
  let released = false;
  return () => {
    if (released) return;
    released = true;
    if (root) roots.delete(root);
    locks -= 1;
    if (locks > 0) return;
    document.removeEventListener('touchstart', onTouchStart);
    document.removeEventListener('touchmove', onTouchMove);
    if (savedOverflow !== null) {
      document.body.style.overflow = savedOverflow;
      savedOverflow = null;
    }
    if (Math.abs(window.scrollY - savedY) > 1) window.scrollTo?.(0, savedY);
    listeners.forEach((listener) => listener());
  };
}

/** True while a sheet or a modal holds the page (the scroll memory and pull to refresh leave it alone). */
export function isScrollLocked(): boolean {
  return locks > 0;
}

/** Calls `listener` when a first sheet locks the page and when the last one lets it go; returns the unsubscribe. */
export function subscribeScrollLock(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

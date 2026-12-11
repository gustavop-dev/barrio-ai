// The layout breakpoints as media queries, for code that must behave differently on a phone. The CSS uses the same
// widths: the shell switches to the sidebar at 900px (global.css), modals and sheets become centred cards at 640px (ui.css).

/** Phone shell: top bar and bottom bar (no sidebar). */
export const PHONE_LAYOUT = '(max-width: 899.98px)';
/** Modals and sheets slide up from the bottom (below this they are bottom sheets). */
export const PHONE_SHEETS = '(max-width: 639.98px)';
/** A finger, not a mouse. */
export const TOUCH = '(pointer: coarse)';
export const REDUCED_MOTION = '(prefers-reduced-motion: reduce)';

/** window.matchMedia(query).matches; false where there is no matchMedia (tests). */
export function matchesMedia(query: string): boolean {
  return typeof window !== 'undefined' && typeof window.matchMedia === 'function' && window.matchMedia(query).matches;
}

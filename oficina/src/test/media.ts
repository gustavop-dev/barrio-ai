// window.matchMedia for tests that need a layout: the default (setup.ts) answers false to everything, a phone
// without touch. Undone after each test (unstubGlobals in vite.config.ts).
import { vi } from 'vitest';

/** matchMedia answering true only for the queries in `matching`. */
export function stubMedia(matching: readonly string[]) {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: matching.includes(query),
    media: query,
    onchange: null,
    addEventListener: () => {},
    removeEventListener: () => {},
    addListener: () => {},
    removeListener: () => {},
    dispatchEvent: () => false,
  }));
}

/** The desktop shell (sidebar), from 900px. */
export const DESKTOP_MEDIA = ['(min-width: 900px)'] as const;
/** A phone: bottom sheets and the phone shell. */
export const PHONE_MEDIA = ['(max-width: 639.98px)', '(max-width: 899.98px)'] as const;

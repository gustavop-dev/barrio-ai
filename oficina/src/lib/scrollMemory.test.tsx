import { act, render } from '@testing-library/react';
import { useEffect } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter, useNavigate, type NavigateFunction } from 'react-router-dom';
import { resetScrollMemoryForTests, useScrollMemory } from './scrollMemory';

const router: { navigate: NavigateFunction } = { navigate: () => {} };
const navigate = (to: string | number) => (typeof to === 'number' ? router.navigate(to) : router.navigate(to));

function Shell() {
  useScrollMemory();
  const go = useNavigate();
  useEffect(() => {
    router.navigate = go;
  });
  return null;
}

/** The page is scrolled to `y` and a scroll event fires (saved on the next frame). */
async function scrollPage(y: number) {
  Object.defineProperty(window, 'scrollY', { configurable: true, value: y });
  window.dispatchEvent(new Event('scroll'));
  await act(() => new Promise((resolve) => requestAnimationFrame(() => resolve(null))));
}

let scrollTo: ReturnType<typeof vi.fn>;

beforeEach(() => {
  resetScrollMemoryForTests();
  scrollTo = vi.fn();
  window.scrollTo = scrollTo as unknown as typeof window.scrollTo;
  Object.defineProperty(document.documentElement, 'scrollHeight', { configurable: true, value: 5000 });
});
afterEach(() => {
  Reflect.deleteProperty(window, 'scrollY');
  Reflect.deleteProperty(document.documentElement, 'scrollHeight');
  window.scrollTo = (() => {}) as typeof window.scrollTo;
});

describe('useScrollMemory', () => {
  it('starts a new view at the top and puts the previous one back where it was on «back»', async () => {
    render(
      <MemoryRouter initialEntries={['/personas']}>
        <Shell />
      </MemoryRouter>,
    );
    await scrollPage(900);
    act(() => navigate('/personas/c-1'));
    expect(scrollTo).toHaveBeenLastCalledWith(0, 0);
    await scrollPage(200);
    act(() => navigate(-1));
    expect(scrollTo).toHaveBeenLastCalledWith(0, 900);
  });

  it('opens a bar view where it was the last time, and leaves the scroll alone for a filter', async () => {
    render(
      <MemoryRouter initialEntries={['/resultados']}>
        <Shell />
      </MemoryRouter>,
    );
    await scrollPage(1200);
    act(() => navigate('/calendario'));
    expect(scrollTo).toHaveBeenLastCalledWith(0, 0);
    act(() => navigate('/resultados'));
    expect(scrollTo).toHaveBeenLastCalledWith(0, 1200);
    scrollTo.mockClear();
    act(() => navigate('/resultados?dias=90'));
    expect(scrollTo).not.toHaveBeenCalled();
  });
});

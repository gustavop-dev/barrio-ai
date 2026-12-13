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

  it('keeps an #anchor on its section while the sections above it are still loading, until a touch', async () => {
    let top = 400;
    let loading = true;
    function Page() {
      return (
        <>
          {loading ? <div className="skeleton-group card" role="status" /> : <p>Cargado</p>}
          <section id="fotos" />
        </>
      );
    }
    const view = render(
      <MemoryRouter initialEntries={['/ajustes']}>
        <Shell />
        <Page />
      </MemoryRouter>,
    );
    const section = document.getElementById('fotos')!;
    const scrollIntoView = vi.fn(() => {
      top = 72;
    });
    section.scrollIntoView = scrollIntoView;
    section.getBoundingClientRect = () => ({ top, bottom: top + 200, left: 0, right: 390, width: 390, height: 200, x: 0, y: top, toJSON: () => ({}) });
    const frames = (count: number) =>
      act(async () => {
        for (let i = 0; i < count; i += 1) await new Promise((resolve) => requestAnimationFrame(() => resolve(null)));
      });

    act(() => navigate('/ajustes#fotos'));
    await frames(3);
    expect(scrollIntoView).toHaveBeenCalledTimes(1);
    // Still for many frames, but a section above is loading: it keeps watching.
    await frames(20);
    // The section above arrives and grows: the target moves down and is brought back.
    loading = false;
    top = 900;
    view.rerender(
      <MemoryRouter initialEntries={['/ajustes']}>
        <Shell />
        <Page />
      </MemoryRouter>,
    );
    await frames(3);
    expect(scrollIntoView).toHaveBeenCalledTimes(2);
    // Settled and nothing loading: done. A later change is the person's own scroll.
    await frames(15);
    top = 500;
    await frames(3);
    expect(scrollIntoView).toHaveBeenCalledTimes(2);
  });

  it('gives the page back as soon as the person touches it', async () => {
    let top = 400;
    render(
      <MemoryRouter initialEntries={['/ajustes']}>
        <Shell />
        <div className="skeleton-group card" role="status" />
        <section id="fotos" />
      </MemoryRouter>,
    );
    const section = document.getElementById('fotos')!;
    const scrollIntoView = vi.fn(() => {
      top = 72;
    });
    section.scrollIntoView = scrollIntoView;
    section.getBoundingClientRect = () => ({ top, bottom: top + 200, left: 0, right: 390, width: 390, height: 200, x: 0, y: top, toJSON: () => ({}) });
    act(() => navigate('/ajustes#fotos'));
    await act(() => new Promise((resolve) => requestAnimationFrame(() => resolve(null))));
    expect(scrollIntoView).toHaveBeenCalledTimes(1);
    window.dispatchEvent(new Event('touchstart'));
    top = 900;
    await act(() => new Promise((resolve) => setTimeout(resolve, 100)));
    expect(scrollIntoView).toHaveBeenCalledTimes(1);
  });
});

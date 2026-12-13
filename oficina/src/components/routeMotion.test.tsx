import { act, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ROUTE_MOTION, RouteView, edgeSwipeRecent, enterAnimation, routeMove, useEdgeSwipeWatch, type RouteChange } from './routeMotion';

describe('routeMove', () => {
  it('fades between the views of the bottom bar', () => {
    expect(routeMove('/', '/resultados', 'PUSH')).toBe('fade');
    expect(routeMove('/personas', '/tu-turno', 'PUSH')).toBe('fade');
    expect(routeMove('/resultados', '/', 'POP')).toBe('fade');
  });

  it('pushes a detail in and slides it out on the way back', () => {
    expect(routeMove('/personas', '/personas/c1', 'PUSH')).toBe('push');
    expect(routeMove('/tu-turno', '/calendario/pieza/p1', 'PUSH')).toBe('push');
    expect(routeMove('/personas/c1', '/personas', 'POP')).toBe('pop');
    expect(routeMove('/calendario/pieza/p1', '/tu-turno', 'POP')).toBe('pop');
    // From a piece to a person and back.
    expect(routeMove('/calendario/pieza/p1', '/personas/c1', 'PUSH')).toBe('push');
    expect(routeMove('/personas/c1', '/calendario/pieza/p1', 'POP')).toBe('pop');
  });

  it('goes back from a detail opened cold through the link to its parent', () => {
    expect(routeMove('/personas/c1', '/personas', 'PUSH')).toBe('pop');
    expect(routeMove('/calendario/pieza/p1', '/calendario', 'PUSH')).toBe('pop');
  });

  it('leaves a detail for another view of the bars as any change of view', () => {
    expect(routeMove('/personas/c1', '/resultados', 'PUSH')).toBe('fade');
    expect(routeMove('/personas/c1', '/ajustes', 'PUSH')).toBe('push');
    // Forward again into a detail: no push to replay.
    expect(routeMove('/resultados', '/personas/c1', 'POP')).toBe('fade');
  });

  it('treats the top bar\'s screens as the native app: pushed, and left backwards', () => {
    expect(routeMove('/', '/notificaciones', 'PUSH')).toBe('push');
    expect(routeMove('/notificaciones', '/calendario', 'PUSH')).toBe('push');
    expect(routeMove('/ajustes', '/calendario', 'PUSH')).toBe('pop');
    expect(routeMove('/ajustes', '/', 'PUSH')).toBe('pop');
    expect(routeMove('/calendario', '/resultados', 'POP')).toBe('pop');
  });

  it('does nothing when the view is the same or the first one', () => {
    expect(routeMove(null, '/', 'POP')).toBeNull();
    expect(routeMove('/calendario', '/calendario', 'PUSH')).toBeNull();
  });
});

describe('enterAnimation', () => {
  it('fades and rises 8 px in 180 ms, slides a push in from the right and a way back from 30 % to the left', () => {
    expect(enterAnimation('fade', false)).toEqual({
      keyframes: [{ opacity: 0, transform: 'translateY(8px)' }, { opacity: 1, transform: 'none' }],
      options: { duration: 180, easing: ROUTE_MOTION.enter },
    });
    expect(enterAnimation('push', false).keyframes).toEqual([{ transform: 'translateX(100%)' }, { transform: 'none' }]);
    expect(enterAnimation('pop', false).keyframes).toEqual([{ transform: 'translateX(-30%)' }, { transform: 'none' }]);
  });

  it('never moves a view with fixed layers of its own: it only fades', () => {
    for (const move of ['fade', 'push', 'pop'] as const) {
      for (const frame of enterAnimation(move, true).keyframes) expect(frame.transform ?? 'none').toBe('none');
    }
  });
});

interface FakeAnimation {
  keyframes: Keyframe[];
  options: KeyframeAnimationOptions;
  cancel: ReturnType<typeof vi.fn>;
  listeners: Record<string, () => void>;
  addEventListener: (type: string, listener: () => void) => void;
}

/** element.animate as the browser's, recorded: jsdom has none. */
function stubAnimate() {
  const animations: (FakeAnimation & { target: Element })[] = [];
  const original = (Element.prototype as { animate?: unknown }).animate;
  Element.prototype.animate = function (this: Element, keyframes: Keyframe[], options: KeyframeAnimationOptions) {
    const animation: FakeAnimation & { target: Element } = {
      target: this,
      keyframes,
      options,
      cancel: vi.fn(),
      listeners: {},
      addEventListener(type, listener) {
        this.listeners[type] = listener;
      },
    };
    animations.push(animation);
    return animation as unknown as Animation;
  } as unknown as Element['animate'];
  return {
    animations,
    restore: () => {
      if (original) (Element.prototype as { animate?: unknown }).animate = original;
      else delete (Element.prototype as { animate?: unknown }).animate;
    },
  };
}

const change = (token: number, move: RouteChange['move'], pathname = `/v${token}`): RouteChange => ({ token, move, pathname });

function sized(element: Element) {
  element.getBoundingClientRect = () => ({ top: 56, left: 0, width: 390, height: 600, right: 390, bottom: 656, x: 0, y: 56, toJSON: () => ({}) });
}

describe('RouteView', () => {
  let animate: ReturnType<typeof stubAnimate>;
  beforeEach(() => {
    animate = stubAnimate();
    vi.useFakeTimers();
  });
  afterEach(() => {
    animate.restore();
    vi.useRealTimers();
  });

  it('animates the arriving view once per change of view, and not the first one', () => {
    const { rerender } = render(
      <RouteView change={change(0, null)} animated>
        <p>Oficina</p>
      </RouteView>,
    );
    expect(animate.animations).toHaveLength(0);
    rerender(
      <RouteView change={change(1, 'fade')} animated>
        <p>Resultados</p>
      </RouteView>,
    );
    expect(animate.animations).toHaveLength(1);
    expect(animate.animations[0]!.target).toHaveClass('route-view');
    expect(animate.animations[0]!.options.duration).toBe(ROUTE_MOTION.fadeMs);
    // The same view rendering again (data arriving) replays nothing.
    rerender(
      <RouteView change={change(1, 'fade')} animated>
        <p>Resultados, con datos</p>
      </RouteView>,
    );
    expect(animate.animations).toHaveLength(1);
  });

  it('does not animate on a wide screen or with reduced motion, nor a change of query', () => {
    const { rerender } = render(
      <RouteView change={change(0, null)} animated={false}>
        <p>a</p>
      </RouteView>,
    );
    rerender(
      <RouteView change={change(1, 'push')} animated={false}>
        <p>b</p>
      </RouteView>,
    );
    rerender(
      <RouteView change={change(2, null)} animated>
        <p>c</p>
      </RouteView>,
    );
    expect(animate.animations).toHaveLength(0);
    expect(document.querySelector('.route-ghost')).toBeNull();
  });

  it('on the way back slides a picture of the view that left over the new one and drops it when it ends', () => {
    const { rerender, container } = render(
      <RouteView change={change(0, null)} animated>
        <h1 id="titulo">Ana Gómez</h1>
      </RouteView>,
    );
    sized(container.querySelector('.route-view')!);
    rerender(
      <RouteView change={change(1, 'pop')} animated>
        <h1 id="titulo">Personas</h1>
      </RouteView>,
    );
    const ghost = document.querySelector<HTMLElement>('.route-ghost')!;
    expect(ghost).toHaveAttribute('aria-hidden', 'true');
    const picture = ghost.querySelector<HTMLElement>('.route-ghost-view')!;
    expect(picture).toHaveTextContent('Ana Gómez');
    expect(picture).toHaveAttribute('inert');
    expect(picture.style.top).toBe('56px');
    // The picture keeps no id: the page's own are unique.
    expect(ghost.querySelector('[id]')).toBeNull();
    expect(screen.getByRole('heading', { name: 'Personas' })).toHaveAttribute('id', 'titulo');
    // The new view comes from the left under it; the picture leaves to the right.
    expect(animate.animations.map((animation) => animation.keyframes[0]!.transform)).toEqual(['translateX(-30%)', 'none']);
    expect(animate.animations[1]!.keyframes[1]!.transform).toBe('translateX(100%)');
    act(() => animate.animations[1]!.listeners.finish!());
    expect(document.querySelector('.route-ghost')).toBeNull();
  });

  it('drops the picture by its timer when no animation event ever comes', () => {
    const { rerender, container } = render(
      <RouteView change={change(0, null)} animated>
        <p>Pieza</p>
      </RouteView>,
    );
    sized(container.querySelector('.route-view')!);
    rerender(
      <RouteView change={change(1, 'pop')} animated>
        <p>Calendario</p>
      </RouteView>,
    );
    expect(document.querySelector('.route-ghost')).not.toBeNull();
    act(() => void vi.advanceTimersByTime(ROUTE_MOTION.pushMs + ROUTE_MOTION.ghostGraceMs - 1));
    expect(document.querySelector('.route-ghost')).not.toBeNull();
    act(() => void vi.advanceTimersByTime(1));
    expect(document.querySelector('.route-ghost')).toBeNull();
    // The view itself was never hidden or locked by the transition.
    const view = container.querySelector<HTMLElement>('.route-view')!;
    expect(view.getAttribute('style')).toBeNull();
    expect(view).not.toHaveAttribute('inert');
  });

  it('a new change of view cancels the one in course and its picture', () => {
    const { rerender, container } = render(
      <RouteView change={change(0, null)} animated>
        <p>a</p>
      </RouteView>,
    );
    sized(container.querySelector('.route-view')!);
    rerender(
      <RouteView change={change(1, 'pop')} animated>
        <p>b</p>
      </RouteView>,
    );
    rerender(
      <RouteView change={change(2, 'fade')} animated>
        <p>c</p>
      </RouteView>,
    );
    expect(animate.animations[0]!.cancel).toHaveBeenCalled();
    expect(document.querySelector('.route-ghost')).toBeNull();
  });

  it('shows the view all the same where element.animate is missing', () => {
    animate.restore();
    const { rerender } = render(
      <RouteView change={change(0, null)} animated>
        <p>a</p>
      </RouteView>,
    );
    rerender(
      <RouteView change={change(1, 'pop')} animated>
        <p>b</p>
      </RouteView>,
    );
    expect(screen.getByText('b')).toBeInTheDocument();
    expect(document.querySelector('.route-ghost')).toBeNull();
  });

  it('a view with fixed layers of its own only fades, without a picture', () => {
    const { rerender, container } = render(
      <RouteView change={change(0, null)} animated>
        <p>Ajustes</p>
      </RouteView>,
    );
    sized(container.querySelector('.route-view')!);
    rerender(
      <RouteView change={change(1, 'pop')} animated still>
        <p>Oficina</p>
      </RouteView>,
    );
    expect(animate.animations).toHaveLength(1);
    expect(animate.animations[0]!.keyframes).toEqual([{ opacity: 0 }, { opacity: 1 }]);
    expect(document.querySelector('.route-ghost')).toBeNull();
  });

  it('does not animate a way back that follows the system\'s swipe from the edge of the screen', () => {
    function Watch() {
      useEdgeSwipeWatch();
      return null;
    }
    const touch = (type: string, clientX?: number) => {
      const event = new Event(type, { bubbles: true });
      Object.defineProperty(event, 'touches', { value: clientX === undefined ? [] : [{ clientX, clientY: 300 }] });
      document.dispatchEvent(event);
    };
    const { rerender } = render(
      <>
        <Watch />
        <RouteView change={change(0, null)} animated>
          <p>a</p>
        </RouteView>
      </>,
    );
    touch('touchstart', 200);
    expect(edgeSwipeRecent()).toBe(false);
    // A tap on the edge (the back link, a row) is not the swipe.
    touch('touchstart', 10);
    touch('touchmove', 14);
    expect(edgeSwipeRecent()).toBe(false);
    touch('touchend');
    expect(edgeSwipeRecent()).toBe(false);
    touch('touchstart', 10);
    touch('touchmove', 120);
    expect(edgeSwipeRecent()).toBe(true);
    touch('touchend');
    rerender(
      <>
        <Watch />
        <RouteView change={change(1, 'pop')} animated>
          <p>b</p>
        </RouteView>
      </>,
    );
    expect(animate.animations).toHaveLength(0);
    // A little later a change of view animates again.
    act(() => void vi.advanceTimersByTime(ROUTE_MOTION.edgeMs + 1));
    expect(edgeSwipeRecent()).toBe(false);
    rerender(
      <>
        <Watch />
        <RouteView change={change(2, 'fade')} animated>
          <p>c</p>
        </RouteView>
      </>,
    );
    expect(animate.animations).toHaveLength(1);
  });
});

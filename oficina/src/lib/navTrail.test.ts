import { renderHook } from '@testing-library/react';
import { beforeEach, describe, expect, it } from 'vitest';
import { placeLabel, recordLocation, resetTrailForTests, useOrigin } from './navTrail';

const at = (key: string, path: string) => {
  const url = new URL(path, 'http://localhost');
  return { key, pathname: url.pathname, search: url.search, hash: url.hash };
};

const origin = (key: string) => renderHook(() => useOrigin(key)).result.current;

beforeEach(() => resetTrailForTests());

describe('navTrail', () => {
  it('names the places of the app as the native back button does', () => {
    expect(placeLabel('/')).toBe('Oficina');
    expect(placeLabel('/tu-turno#turno-x')).toBe('Bandeja');
    expect(placeLabel('/calendario?fecha=2026-11-07')).toBe('Calendario');
    expect(placeLabel('/calendario/pieza/p1')).toBe('Pieza');
    expect(placeLabel('/personas/c-9?pestana=red')).toBe('Persona');
    expect(placeLabel('/login?next=/')).toBeNull();
    expect(placeLabel('/no-existe')).toBeNull();
  });

  it('remembers where each entry was opened from, through replaces and tab changes', () => {
    recordLocation(at('a', '/notificaciones'), 'POP');
    recordLocation(at('b', '/calendario/pieza/p1'), 'PUSH');
    expect(origin('b')).toEqual({ path: '/notificaciones', steps: 1 });
    // A redirect keeps the origin of the entry it replaced.
    recordLocation(at('c', '/calendario/pieza/p2'), 'REPLACE');
    expect(origin('c')).toEqual({ path: '/notificaciones', steps: 1 });
    // A tab of the same view is one more step back to the same origin.
    recordLocation(at('d', '/calendario/pieza/p2?pestana=texto'), 'PUSH');
    expect(origin('d')).toEqual({ path: '/notificaciones', steps: 2 });
    // Going back changes nothing.
    recordLocation(at('c', '/calendario/pieza/p2'), 'POP');
    expect(origin('c')).toEqual({ path: '/notificaciones', steps: 1 });
  });

  it('has no origin for a view opened cold (a link from outside, a notification)', () => {
    recordLocation(at('default', '/personas/c-9'), 'POP');
    expect(origin('default')).toBeNull();
    recordLocation(at('e', '/personas/c-9?pestana=historial'), 'PUSH');
    expect(origin('e')).toBeNull();
  });

  it('survives a reload of the installed app (sessionStorage)', () => {
    recordLocation(at('a', '/'), 'POP');
    recordLocation(at('b', '/personas/c-1'), 'PUSH');
    expect(JSON.parse(sessionStorage.getItem('oficina.recorrido') ?? '{}')).toEqual({ b: { path: '/', steps: 1 } });
  });
});

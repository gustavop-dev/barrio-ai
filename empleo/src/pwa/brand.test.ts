/// <reference types="node" />
import { expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
const css = readFileSync(resolve('src/styles/tokens.css'), 'utf8');
const svg = readFileSync(resolve('public/brand/isotipo.svg'), 'utf8');
const accent = css.match(/--accent:\s*(#[\da-f]{6})/i)![1]!;
const ink = css.match(/--on-accent:\s*(#[\da-f]{6})/i)![1]!;
function luminance(hex: string) {
  const c = [1, 3, 5]
    .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0]! + 0.7152 * c[1]! + 0.0722 * c[2]!;
}
it('el texto oscuro sobre el acento supera WCAG AA en tamaño pequeño', () => {
  expect((luminance(accent) + 0.05) / (luminance(ink) + 0.05)).toBeGreaterThanOrEqual(4.5);
});
it('la marca se generó con el acento fuente', () => {
  expect(svg).toContain(accent);
  expect(svg).toContain('02');
});

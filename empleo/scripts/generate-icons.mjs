// Adaptación de oficina/scripts/generate-icons.mjs: la marca y los PNG salen de --accent.
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import sharp from 'sharp';
const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const css = await readFile(join(root, 'src/styles/tokens.css'), 'utf8');
const brand = css.match(/--accent:\s*(#[\da-f]{6})/i)?.[1];
if (!brand) throw new Error('Falta --accent');
const out = join(root, 'public/icons');
// Cero de la marca familiar; dos dibujado como contorno, sin dependencia de fuentes del sistema.
const zero =
  'M545 -348Q545 -173 478.5 -79.5Q412 14 295 14Q178 14 111.5 -79.5Q45 -173 45 -348Q45 -435 62.5 -502Q80 -569 113 -615Q146 -661 192 -685Q238 -709 295 -709Q412 -709 478.5 -615.5Q545 -522 545 -348ZM393 -348Q393 -400 388 -442.5Q383 -485 372 -516Q361 -547 342 -564Q323 -581 295 -581Q267 -581 248.5 -564Q230 -547 218.5 -516Q207 -485 202 -442.5Q197 -400 197 -348Q197 -296 202 -253Q207 -210 218.5 -179Q230 -148 248.5 -131Q267 -114 295 -114Q323 -114 342 -131Q361 -148 372 -179Q383 -210 388 -253Q393 -296 393 -348Z';
const two =
  'M640 -630Q735 -709 851 -709Q959 -709 1018 -653Q1077 -597 1077 -507Q1077 -445 1043 -389Q1009 -333 935 -269L790 -141H1090V0H620V-104Q657 -157 723 -219L844 -330Q924 -404 924 -482Q924 -576 836 -576Q762 -576 703 -521Z';
const glyph = (scale = 1, fill = '#1E1E2B') =>
  `<g transform="translate(256 256) scale(${scale}) translate(-256 -256)"><g transform="translate(98 354) scale(.283)"><path fill="${fill}" d="${zero}"/><path fill="${fill}" d="${two}"/></g></g>`;
const artboard = (body) =>
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512"><title>02 · Empleo</title>${body}</svg>`;
const svg = artboard(`<rect width="512" height="512" rx="128" fill="${brand}"/>${glyph()}`);
await mkdir(out, { recursive: true });
await mkdir(join(root, 'public/brand'), { recursive: true });
await writeFile(join(root, 'public/brand/isotipo.svg'), svg + '\n');
async function render(file, size, source) {
  await sharp(Buffer.from(source), { density: 384 })
    .resize(size, size)
    .png({ compressionLevel: 9 })
    .toFile(join(out, file));
  console.log(`${file} ${size}×${size}`);
}
for (const [name, size] of [
  ['icon-192', 192],
  ['icon-512', 512],
  ['favicon-32', 32],
])
  await render(`${name}.png`, size, svg);
await render('icon-maskable-512.png', 512, artboard(`<rect width="512" height="512" fill="${brand}"/>${glyph(0.82)}`));
await render('apple-touch-icon.png', 180, artboard(`<rect width="512" height="512" fill="${brand}"/>${glyph()}`));
await render('badge-96.png', 96, artboard(glyph(1.6, '#FFFFFF')));

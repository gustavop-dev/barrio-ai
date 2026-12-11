// Generates the PWA icons from the 0ff1ce isotype (public/brand/isotipo.svg).
//
//   npm run icons
//
// Output: public/icons/{icon-192,icon-512,icon-maskable-512,apple-touch-icon,favicon-32,badge-96}.png and the iPhone
// launch images, public/icons/arranque/arranque-<w>x<h>.png (linked from index.html with their media queries).
import { mkdir, readFile } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import sharp from 'sharp';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const source = join(root, 'public/brand/isotipo.svg');
const out = join(root, 'public/icons');

const BRAND = '#0FF1CE';
const svg = await readFile(source, 'utf8');
// The "01" glyph group, already placed on the 512×512 artboard of the isotype.
const glyph = svg.match(/<g transform="[^"]+">[\s\S]*?<\/g>/)?.[0];
if (!glyph) throw new Error('No encuentro el glifo del isotipo');

/** The glyph centred on 512×512, scaled around the centre (the isotype draws it at scale 1). */
const centred = (scale, fill) =>
  `<g transform="translate(256 256) scale(${scale}) translate(-256 -256)">${fill ? glyph.replaceAll('#1E1E2B', fill) : glyph}</g>`;

const artboard = (body) => Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">${body}</svg>`);

async function render(file, size, input) {
  await sharp(input, { density: 384 }).resize(size, size).png({ compressionLevel: 9 }).toFile(join(out, file));
  console.log(`${file} ${size}×${size}`);
}

await mkdir(out, { recursive: true });
// "any": the isotype as drawn, rounded corners included.
await render('icon-192.png', 192, Buffer.from(svg));
await render('icon-512.png', 512, Buffer.from(svg));
await render('favicon-32.png', 32, Buffer.from(svg));
// Maskable: full-bleed brand colour with the glyph inside the 80 % safe zone.
await render('icon-maskable-512.png', 512, artboard(`<rect width="512" height="512" fill="${BRAND}"/>${centred(0.82)}`));
// iOS rounds the corners itself and shows transparency as black: full-bleed square.
await render('apple-touch-icon.png', 180, artboard(`<rect width="512" height="512" fill="${BRAND}"/>${centred(1)}`));
// Android notification badge: only the alpha channel matters, white glyph on transparent.
await render('badge-96.png', 96, artboard(centred(1.6, '#FFFFFF')));

// iPhone launch images (apple-touch-startup-image): what iOS shows while the installed app opens, instead of a white
// screen. The manifest's background (papel) with the isotype in the middle, 112 pt wide, portrait only (the manifest
// locks the orientation). One per screen size; index.html links each one with its media query.
const LAUNCH_SCREENS = [
  // [width, height, pixel ratio] in CSS px.
  [440, 956, 3], // 16 Pro Max, 17 Pro Max
  [430, 932, 3], // 14 Pro Max, 15 Plus, 15 Pro Max, 16 Plus
  [420, 912, 3], // Air
  [402, 874, 3], // 16 Pro, 17, 17 Pro
  [393, 852, 3], // 14 Pro, 15, 15 Pro, 16
  [428, 926, 3], // 12 Pro Max, 13 Pro Max, 14 Plus
  [390, 844, 3], // 12, 12 Pro, 13, 13 Pro, 14
  [375, 812, 3], // X, XS, 11 Pro, 12 mini, 13 mini
  [414, 896, 3], // XS Max, 11 Pro Max
  [414, 896, 2], // XR, 11
  [414, 736, 3], // 6s Plus, 7 Plus, 8 Plus
  [375, 667, 2], // 6s, 7, 8, SE (2nd and 3rd)
  [320, 568, 2], // SE (1st)
];
const PAPEL = '#f7f6f0';
const launch = join(out, 'arranque');
await mkdir(launch, { recursive: true });
for (const [width, height, ratio] of LAUNCH_SCREENS) {
  const w = width * ratio;
  const h = height * ratio;
  const icon = 112 * ratio;
  const logo = await sharp(Buffer.from(svg), { density: 384 }).resize(icon, icon).png().toBuffer();
  const file = `arranque-${w}x${h}.png`;
  await sharp({ create: { width: w, height: h, channels: 3, background: PAPEL } })
    .composite([{ input: logo, left: Math.round((w - icon) / 2), top: Math.round((h - icon) / 2) }])
    .png({ compressionLevel: 9, palette: true })
    .toFile(join(launch, file));
  console.log(`arranque/${file}`);
}

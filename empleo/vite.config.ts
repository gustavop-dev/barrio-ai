import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import { searchForWorkspaceRoot } from 'vite';
import { VitePWA } from 'vite-plugin-pwa';
import { defineConfig } from 'vitest/config';

const COMPARTIDO = fileURLToPath(new URL('../compartido', import.meta.url));
// 02 monta la bandeja, el inicio de sesión y los estilos de la oficina: su código se importa, no se copia.
const OFICINA = fileURLToPath(new URL('../oficina/src', import.meta.url));
const accent = readFileSync(new URL('./src/styles/tokens.css', import.meta.url), 'utf8').match(
  /--accent:\s*(#[\da-f]{6})/i,
)?.[1];
if (!accent) throw new Error('Falta --accent en tokens.css');
const proxy = Object.fromEntries(
  ['/api', '/admin', '/static', '/health'].map((path) => [
    path,
    { target: process.env.EMPLEO_BACKEND || 'http://127.0.0.1:8787', changeOrigin: false },
  ]),
);
export default defineConfig({
  plugins: [
    react(),
    { name: 'empleo-theme', transformIndexHtml: (html) => html.replace('__ACCENT__', accent) },
    VitePWA({
      strategies: 'injectManifest',
      srcDir: 'src',
      filename: 'sw.ts',
      registerType: 'autoUpdate',
      injectRegister: false,
      includeManifestIcons: false,
      manifest: {
        id: '/',
        name: '02',
        short_name: '02',
        description: 'Tu búsqueda de empleo, contigo en cada paso.',
        lang: 'es',
        dir: 'ltr',
        start_url: '/',
        scope: '/',
        display: 'standalone',
        theme_color: accent,
        background_color: '#f7f6f0',
        icons: [
          { src: '/icons/icon-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
          { src: '/icons/icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
          { src: '/icons/icon-maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      injectManifest: { globPatterns: ['**/*.{js,css,html,png,svg,woff2,json,txt}'] },
      devOptions: { enabled: false },
    }),
  ],
  // oficina/ y compartido/ no tienen node_modules en esta compilación: sus dependencias son las de esta app.
  resolve: { dedupe: ['@tanstack/react-query', 'react', 'react-dom', 'react-router-dom'] },
  define: { 'import.meta.env.VITE_APP_NAME': JSON.stringify('02') },
  build: { assetsDir: '_app', sourcemap: false },
  server: { port: 5174, strictPort: true, proxy, fs: { allow: [searchForWorkspaceRoot(process.cwd()), COMPARTIDO, OFICINA] } },
  preview: { port: 4174, strictPort: true, proxy },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    css: false,
    restoreMocks: true,
    unstubGlobals: true,
    testTimeout: 20_000,
    coverage: {
      provider: 'v8',
      include: ['src/**/*.{ts,tsx}'],
      exclude: ['src/**/*.test.{ts,tsx}', 'src/test/**', 'src/**/*.d.ts'],
      reporter: ['text-summary', 'json-summary', 'lcov'],
    },
  },
});

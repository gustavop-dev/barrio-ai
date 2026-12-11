import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import { searchForWorkspaceRoot } from 'vite';
import { VitePWA } from 'vite-plugin-pwa';
import { defineConfig } from 'vitest/config';

// API types, endpoints, hooks and pure logic shared with the native app (movil/). It has no
// node_modules of its own: `dedupe` makes its imports of TanStack Query use this app's single copy.
const COMPARTIDO = fileURLToPath(new URL('../compartido', import.meta.url));

// Django runs on 8787 in development. The host header is kept (changeOrigin
// false) so Django's CSRF origin check sees the same origin as the browser.
const BACKEND = 'http://127.0.0.1:8787';
const proxy = {
  '/api': { target: BACKEND, changeOrigin: false },
  '/admin': { target: BACKEND, changeOrigin: false },
  '/static': { target: BACKEND, changeOrigin: false },
  '/health': { target: BACKEND, changeOrigin: false },
};

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      strategies: 'injectManifest',
      srcDir: 'src',
      filename: 'sw.ts',
      registerType: 'autoUpdate',
      injectRegister: false,
      // Icons are already matched by globPatterns; avoid duplicate precache entries.
      includeManifestIcons: false,
      manifest: {
        id: '/',
        name: '0ff1ce',
        short_name: '0ff1ce',
        description: 'La oficina de 0ff1ce: el equipo de agentes de IA que trabaja tu LinkedIn, y sus avisos.',
        lang: 'es',
        dir: 'ltr',
        start_url: '/',
        scope: '/',
        display: 'standalone',
        // As the native app (app.json «orientation: portrait»): the phone layout is built for portrait.
        orientation: 'portrait',
        theme_color: '#fffef8',
        background_color: '#f7f6f0',
        icons: [
          { src: '/icons/icon-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
          { src: '/icons/icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
          { src: '/icons/icon-maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      injectManifest: {
        // App shell, fonts, brand and the office artwork. Nothing under /api/ is ever precached.
        globPatterns: ['**/*.{js,css,html,png,svg,woff2,json,txt}'],
        // The iPhone launch images are read by iOS when the app is installed, never by the app: not precached.
        globIgnores: ['**/node_modules/**', 'icons/arranque/**'],
      },
      devOptions: { enabled: false },
    }),
  ],
  resolve: { dedupe: ['@tanstack/react-query'] },
  build: {
    // `/static/` belongs to Django; the app's bundles go to `/_app/`.
    assetsDir: '_app',
    sourcemap: false,
  },
  server: { proxy, fs: { allow: [searchForWorkspaceRoot(process.cwd()), COMPARTIDO] } },
  preview: { proxy },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    css: false,
    restoreMocks: true,
    unstubGlobals: true,
    // Generous limits: the suite renders the whole app and runs on shared, sometimes busy machines.
    testTimeout: 20_000,
    // `npx vitest run --coverage` (always on in CI). Report-only: no thresholds. compartido/ is
    // measured from movil/, where its tests run.
    coverage: {
      provider: 'v8',
      include: ['src/**/*.{ts,tsx}'],
      exclude: ['src/**/*.test.{ts,tsx}', 'src/test/**', 'src/**/*.d.ts'],
      reporter: ['text-summary', 'json-summary', 'lcov'],
    },
  },
});

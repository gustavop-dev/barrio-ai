import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { registerSW } from 'virtual:pwa-register';
import { createQueryClient } from './api/queryClient';
import { MOCK } from './api/mode';
import { App } from './App';
import { reloadWhenSafe, watchForUpdates } from './pwa/updates';
import './styles/tokens.css';
import './styles/global.css';
async function start() {
  if (MOCK) {
    const { installMock } = await import('./api/mock');
    installMock();
  }
  registerSW({
    immediate: true,
    onNeedReload: () => reloadWhenSafe(),
    onRegisteredSW: (_url, registration) => {
      watchForUpdates(registration);
    },
  });
  const root = document.getElementById('root');
  if (!root) throw new Error('Falta #root');
  createRoot(root).render(
    <StrictMode>
      <BrowserRouter>
        <App queryClient={createQueryClient()} demo={MOCK} />
      </BrowserRouter>
    </StrictMode>,
  );
}
void start();

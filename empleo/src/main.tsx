import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { registerSW } from 'virtual:pwa-register';
import { reloadWhenSafe, watchForUpdates } from '../../oficina/src/pwa/updates';
import { createQueryClient } from './api/queryClient';
import { MOCK } from './api/mode';
import { App } from './App';
// La misma interfaz de la oficina: sus hojas de estilo, y encima solo el color de 02.
import '../../oficina/src/styles/tokens.css';
import '../../oficina/src/styles/global.css';
import '../../oficina/src/styles/ui.css';
import './styles/tokens.css';
import './styles/empleo.css';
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

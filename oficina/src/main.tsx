import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { registerSW } from 'virtual:pwa-register';
import { createQueryClient } from './api/queryClient';
import { App } from './App';
import { reloadWhenSafe, watchForUpdates } from './pwa/updates';
import './styles/tokens.css';
import './styles/global.css';
import './styles/ui.css';

// A new version reloads the app only when nothing would be lost (pwa/updates.ts), and the app looks for one each
// time it comes back to the foreground.
registerSW({
  immediate: true,
  onNeedReload: () => reloadWhenSafe(),
  onRegisteredSW: (_url, registration) => {
    watchForUpdates(registration);
  },
});

const root = document.getElementById('root');
if (!root) throw new Error('Falta el elemento #root');

createRoot(root).render(
  <StrictMode>
    <BrowserRouter>
      <App queryClient={createQueryClient()} />
    </BrowserRouter>
  </StrictMode>,
);

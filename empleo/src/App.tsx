import { QueryClientProvider, type QueryClient, useMutation, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { Link, NavLink, Outlet, Route, Routes, useLocation } from 'react-router-dom';
import { logout } from './api/endpoints';
import { keys } from './api/queryClient';
import {
  RequireAuth,
  SessionBridge,
  SIGNED_OUT,
  forgetOpenSession,
  useSession,
  sessionUnconfirmed,
} from './auth/session';
import { ErrorNote, Page } from './components/ui';
import { Inicio } from './pages/Inicio';
import { Ofertas } from './pages/Ofertas';
import { Postulaciones, PostulacionDetalle } from './pages/Postulaciones';
import { Preguntas } from './pages/Preguntas';
import { Entrevistas } from './pages/Entrevistas';
import { Curriculums } from './pages/Curriculums';
import { Login } from './pages/Login';
import { usePushBridge } from './push/PushNotes';
import { disablePushForLogout } from './push/push';
import { useReloadOnNavigation } from './pwa/updates';
const navigation = [
  ['/', 'Inicio', '⌂'],
  ['/ofertas', 'Ofertas', '↗'],
  ['/postulaciones', 'Postulaciones', '▤'],
  ['/preguntas', 'Preguntas', '?'],
  ['/entrevistas', 'Entrevistas', '◷'],
  ['/curriculums', 'Currículums', '▧'],
] as const;
function Shell({ demo }: { demo: boolean }) {
  const [online, setOnline] = useState(navigator.onLine);
  const [theme, setTheme] = useState(() => {
    try {
      return localStorage.getItem('empleo.theme') || 'system';
    } catch {
      return 'system';
    }
  });
  const client = useQueryClient();
  const location = useLocation();
  useReloadOnNavigation();
  const session = useSession();
  usePushBridge(!demo && !sessionUnconfirmed(session.data));
  const exit = useMutation({
    mutationFn: async () => {
      if (!demo) await disablePushForLogout();
      await logout();
    },
    onSuccess: async () => {
      await client.cancelQueries();
      forgetOpenSession();
      client.removeQueries({
        predicate: (query) => query.queryKey[0] !== keys.session[0],
      });
      client.setQueryData(keys.session, SIGNED_OUT);
    },
    networkMode: 'always',
  });
  useEffect(() => {
    const update = () => setOnline(navigator.onLine);
    window.addEventListener('online', update);
    window.addEventListener('offline', update);
    return () => {
      window.removeEventListener('online', update);
      window.removeEventListener('offline', update);
    };
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem('empleo.theme', theme);
    } catch {
      /* Preferencia opcional. */
    }
  }, [theme]);
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [location.pathname]);
  useEffect(() => {
    const protect = (event: BeforeUnloadEvent) => {
      if (document.querySelector('[data-unsaved="true"], [aria-busy="true"]')) {
        event.preventDefault();
        event.returnValue = '';
      }
    };
    window.addEventListener('beforeunload', protect);
    return () => window.removeEventListener('beforeunload', protect);
  }, []);
  return (
    <div className="shell">
      <a className="skip" href="#contenido">
        Saltar al contenido
      </a>
      <header className="topbar">
        <Link to="/" className="brand" aria-label="02 · Inicio">
          <img src="/brand/isotipo.svg" alt="02" width="40" height="40" />
          <span>Tu próximo paso</span>
        </Link>
        <div className="top-actions">
          <label className="theme-control">
            <span className="sr-only">Apariencia</span>
            <select value={theme} onChange={(e) => setTheme(e.target.value)}>
              <option value="system">Sistema</option>
              <option value="light">Claro</option>
              <option value="dark">Oscuro</option>
            </select>
          </label>
          <button className="logout" disabled={exit.isPending} onClick={() => exit.mutate()}>
            Salir
          </button>
        </div>
      </header>
      <nav className="navigation" aria-label="Navegación principal">
        {navigation.map(([path, label, icon]) => (
          <NavLink key={path} to={path} end={path === '/'}>
            <span className="nav-icon" aria-hidden="true">
              {icon}
            </span>
            <span>{label}</span>
          </NavLink>
        ))}
        <p className="nav-foot">
          02 · Empleo
          <br />
          Una oportunidad a la vez.
        </p>
      </nav>
      <main id="contenido" tabIndex={-1}>
        {demo && <p className="demo-label">Demostración · datos ficticios · cambios en memoria</p>}
        {!online && (
          <p className="offline" role="status">
            Sin conexión. Puedes ver lo ya cargado; vuelve a conectarte para guardar.
          </p>
        )}
        <ErrorNote error={exit.error} />
        <Outlet />
      </main>
    </div>
  );
}
export function App({ queryClient, demo = false }: { queryClient: QueryClient; demo?: boolean }) {
  return (
    <QueryClientProvider client={queryClient}>
      <SessionBridge>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route
            element={
              <RequireAuth>
                <Shell demo={demo} />
              </RequireAuth>
            }
          >
            <Route index element={<Inicio demo={demo} />} />
            <Route path="ofertas" element={<Ofertas />} />
            <Route path="postulaciones" element={<Postulaciones />} />
            <Route path="postulaciones/:id" element={<PostulacionDetalle />} />
            <Route path="preguntas" element={<Preguntas />} />
            <Route path="entrevistas" element={<Entrevistas />} />
            <Route path="curriculums" element={<Curriculums />} />
            <Route
              path="*"
              element={
                <Page title="Página no encontrada" subtitle="Esa dirección no existe en 02.">
                  <Link className="tap" to="/">
                    Volver al inicio
                  </Link>
                </Page>
              }
            />
          </Route>
        </Routes>
      </SessionBridge>
    </QueryClientProvider>
  );
}

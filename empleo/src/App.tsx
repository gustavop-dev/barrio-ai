import { QueryClientProvider, type QueryClient } from '@tanstack/react-query';
import { Navigate, Route, Routes } from 'react-router-dom';
import { CaptureProvider } from '../../oficina/src/capture/CaptureContext';
import { openCaptureSheet } from '../../oficina/src/capture/store';
import { ToastProvider } from '../../oficina/src/components/ui/Toast';
import { useReloadOnNavigation } from '../../oficina/src/pwa/updates';
// La bandeja de 02 es la de la oficina, sin copia: mismas tarjetas, mismas respuestas por texto o voz.
import { TuTurno } from '../../oficina/src/pages/TuTurno';
import { RequireAuth, SessionBridge } from './auth/session';
import { Entrevistas } from './pages/Entrevistas';
import { Login } from './pages/Login';
import { PorAplicar } from './pages/PorAplicar';
import { Seguimiento } from './pages/Seguimiento';
import { Shell } from './Shell';
function AppRoutes({ demo }: { demo: boolean }) {
  useReloadOnNavigation();
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route
        element={
          <RequireAuth>
            <Shell demo={demo} />
          </RequireAuth>
        }
      >
        {/* Desde el 19/12/2026 el equipo solo busca: la entrada de 02 es la hoja de ofertas por aplicar. La bandeja
            sigue en su dirección para los avisos y las preguntas que aún lleguen, sin entrada en el menú. */}
        <Route path="por-aplicar" element={<PorAplicar />} />
        <Route path="tu-turno" element={<TuTurno />} />
        <Route path="tu-turno/sabe" element={<TuTurno />} />
        <Route path="entrevistas" element={<Entrevistas />} />
        <Route path="seguimiento" element={<Seguimiento />} />
        <Route path="*" element={<Navigate to="/por-aplicar" replace />} />
      </Route>
    </Routes>
  );
}
export function App({ queryClient, demo = false }: { queryClient: QueryClient; demo?: boolean }) {
  return (
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <CaptureProvider onCapture={openCaptureSheet}>
          <SessionBridge>
            <AppRoutes demo={demo} />
          </SessionBridge>
        </CaptureProvider>
      </ToastProvider>
    </QueryClientProvider>
  );
}

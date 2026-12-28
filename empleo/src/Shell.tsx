// El armazón de 02: el de la oficina (mismas clases y piezas) con tres destinos: Por aplicar, Entrevistas y Seguimiento.
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState, type CSSProperties } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigationType } from 'react-router-dom';
import { useTuTurno } from '../../oficina/src/api/hooks';
import { CaptureSheetHost } from '../../oficina/src/capture/CaptureSheet';
import { IconCalendario, IconResultados, IconTuTurno } from '../../oficina/src/components/icons';
import { OfflineStrip, ShellProvider, turnLabel } from '../../oficina/src/components/Layout';
import { RouteView, useEdgeSwipeWatch, useRouteChange } from '../../oficina/src/components/routeMotion';
import { ConfirmModal } from '../../oficina/src/components/ui';
import { EXTERNAL_HINT_ID } from '../../oficina/src/components/ui/ExternalLink';
import { PullToRefresh } from '../../oficina/src/components/ui/PullToRefresh';
import { PHONE_LAYOUT, REDUCED_MOTION, useMedia } from '../../oficina/src/lib/media';
import { useScrollMemory } from '../../oficina/src/lib/scrollMemory';
import { useHeldTurno } from '../../oficina/src/pages/turno/heldCount';
import { InstallHint, PushPrompt, usePushBridge } from '../../oficina/src/push/PushNotes';
import { disablePushForLogout } from '../../oficina/src/push/push';
import { logout } from './api/endpoints';
import { empleoKeys } from './api/hooks';
import { keys } from './api/queryClient';
import { SIGNED_OUT, forgetOpenSession, sessionUnconfirmed, useSession } from './auth/session';
const NAV = [
  { to: '/por-aplicar', label: 'Por aplicar', short: 'Por aplicar', icon: IconTuTurno },
  { to: '/entrevistas', label: 'Entrevistas', short: 'Entrevistas', icon: IconCalendario },
  { to: '/seguimiento', label: 'Seguimiento', short: 'Seguimiento', icon: IconResultados },
] as const;
function IconSalir() {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M14 4h4a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-4M10 16l-4-4 4-4M6 12h10" />
    </svg>
  );
}
function Counter({ count, critical }: { count: number; critical: boolean }) {
  if (count <= 0) return null;
  return (
    <span className="navcount" data-tone={critical ? 'critical' : 'neutral'} aria-hidden="true">
      {count > 99 ? '99+' : count}
    </span>
  );
}
function Frame({ demo }: { demo: boolean }) {
  const location = useLocation();
  const action = useNavigationType();
  const client = useQueryClient();
  const session = useSession();
  const turno = useTuTurno();
  const held = useHeldTurno();
  const [leaving, setLeaving] = useState(false);
  useScrollMemory();
  usePushBridge(!demo && !sessionUnconfirmed(session.data));
  useEdgeSwipeWatch();
  const phone = useMedia(PHONE_LAYOUT);
  const reduced = useMedia(REDUCED_MOTION);
  const change = useRouteChange(location.pathname, action);
  const exit = useMutation({
    mutationFn: async () => {
      if (!demo) await disablePushForLogout();
      await logout();
    },
    onSuccess: async () => {
      await client.cancelQueries();
      forgetOpenSession();
      client.removeQueries({ predicate: (query) => query.queryKey[0] !== keys.session[0] });
      client.setQueryData(keys.session, SIGNED_OUT);
    },
    networkMode: 'always',
  });
  const turn = {
    count: (turno.data?.count ?? 0) + held.count,
    critical: Boolean(turno.data?.critical) || held.urgent > 0,
    urgent: (turno.data?.urgent_count ?? 0) + held.urgent,
  };
  const label = (to: string, text: string) => (to === '/tu-turno' ? turnLabel(turn) : text);
  const badge = (to: string) => (to === '/tu-turno' ? <Counter count={turn.count} critical={turn.critical} /> : null);
  const slot = NAV.findIndex((item) => location.pathname.startsWith(item.to));
  return (
    <div className="shell empleo">
      <a className="skiplink" href="#contenido">
        Saltar al contenido
      </a>
      <aside className="sidebar">
        <Link to="/por-aplicar" className="sidebar-brand" aria-label="02, ir a Por aplicar">
          <img src="/brand/isotipo.svg" alt="02" width={40} height={40} />
        </Link>
        <nav aria-label="Secciones">
          <ul>
            {NAV.map(({ to, label: text, icon: Icon }) => (
              <li key={to}>
                <NavLink to={to} aria-label={label(to, text)}>
                  <Icon />
                  <span>{text}</span>
                  {badge(to)}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <button type="button" className="btn ghost quiet small sidebar-exit" onClick={() => setLeaving(true)}>
          Salir
        </button>
      </aside>
      <div className="shell-main">
        <div className="shell-head">
          <header className="topbar">
            <Link to="/por-aplicar" className="topbar-brand" aria-label="02, ir a Por aplicar">
              <img src="/brand/isotipo.svg" alt="02" width={32} height={32} />
            </Link>
            <nav className="topbar-nav" aria-label="Accesos">
              <button type="button" className="topbar-icon" aria-label="Salir" onClick={() => setLeaving(true)}>
                <IconSalir />
              </button>
            </nav>
          </header>
          {demo ? (
            <p className="demo-strip" role="note">
              Demostración · datos ficticios
            </p>
          ) : null}
          <OfflineStrip />
          <PullToRefresh
            onRefresh={() => Promise.all([client.invalidateQueries({ queryKey: keys.tuTurno }), client.invalidateQueries({ queryKey: empleoKeys.all })])}
          />
        </div>
        <main id="contenido" className="shell-content" tabIndex={-1}>
          {demo ? null : (
            <div className="shell-notes">
              <InstallHint />
              <PushPrompt />
            </div>
          )}
          <RouteView change={change} animated={phone && !reduced} still={false}>
            <Outlet />
          </RouteView>
        </main>
      </div>
      <nav className="bottomnav" aria-label="Secciones">
        <span className="navslider" data-on={slot >= 0 ? 'true' : 'false'} style={{ '--tab': Math.max(0, slot) } as CSSProperties} aria-hidden="true" />
        {NAV.map(({ to, label: text, short, icon: Icon }) => (
          <NavLink key={to} to={to} aria-label={label(to, text)}>
            <span className="navpill" aria-hidden="true">
              <span className="navicon">
                <Icon />
              </span>
              {badge(to)}
            </span>
            <span className="navlabel">{short}</span>
          </NavLink>
        ))}
      </nav>
      <CaptureSheetHost />
      {leaving ? (
        <ConfirmModal
          title="¿Salir de 02?"
          confirmLabel="Salir"
          busyLabel="Saliendo…"
          busy={exit.isPending}
          error={exit.error}
          onConfirm={() => exit.mutate()}
          onClose={() => setLeaving(false)}
        >
          Dejarás de recibir avisos en este dispositivo hasta que vuelvas a entrar.
        </ConfirmModal>
      ) : null}
      <span id={EXTERNAL_HINT_ID} hidden>
        Se abre en otra pestaña
      </span>
    </div>
  );
}
export function Shell({ demo }: { demo: boolean }) {
  return (
    <ShellProvider>
      <Frame demo={demo} />
    </ShellProvider>
  );
}

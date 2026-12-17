import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, type ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { ApiError, onUnauthorized } from '../api/client';
import { getSession } from '../api/endpoints';
import { keys } from '../api/queryClient';
import type { Session } from '../api/types';
import { Splash } from '../../../oficina/src/components/Splash';
import { ErrorRetry } from '../../../oficina/src/components/ui';

export const SIGNED_OUT: Session = { authenticated: false, user: null };

/**
 * This device had an open session the last time the server answered. Opening the installed app without network (or
 * with the server down) then keeps el miembro in the office, offline, instead of a «no se pudo cargar» or the login
 * (as the native app, movil/src/auth/session.tsx). A «no» from the server (not signed in, a 401) or «Cerrar sesión»
 * forgets it.
 */
const OPEN_FLAG = 'empleo.sesion.abierta';
/** While the session is unconfirmed, it is asked again this often (the native app's SESSION_RETRY_MS). */
export const SESSION_RETRY_MS = 15_000;

export function rememberOpenSession(open: boolean) {
  try {
    if (open) localStorage.setItem(OPEN_FLAG, '1');
    else localStorage.removeItem(OPEN_FLAG);
  } catch {
    // Private mode: an offline start shows the error, as before.
  }
}

function hadOpenSession(): boolean {
  try {
    return localStorage.getItem(OPEN_FLAG) === '1';
  } catch {
    return false;
  }
}

export function forgetOpenSession() {
  rememberOpenSession(false);
}

/** No answer: no network, a timeout, or the server down (5xx). A 401 or a «not signed in» is an answer. */
function unreachable(error: unknown): boolean {
  return !(error instanceof ApiError) || error.status >= 500;
}

/** Signed in on this device, but the server has not confirmed it yet (offline start): no user until it does. */
export function sessionUnconfirmed(session: Session | undefined): boolean {
  return Boolean(session?.authenticated && !session.user);
}

async function checkSession(): Promise<Session> {
  try {
    const session = await getSession();
    rememberOpenSession(session.authenticated);
    return session;
  } catch (error) {
    if (unreachable(error) && hadOpenSession()) return { authenticated: true, user: null };
    throw error;
  }
}

const unconfirmed = (query: { state: { data: Session | undefined } }) => sessionUnconfirmed(query.state.data);

export function useSession() {
  return useQuery({
    queryKey: keys.session,
    queryFn: checkSession,
    // Asked even offline (a paused query would leave «Abriendo tu búsqueda…» on screen), once: an unconfirmed session
    // is asked again every SESSION_RETRY_MS until the server answers.
    networkMode: 'always',
    retry: false,
    staleTime: (query) => (unconfirmed(query) ? 0 : 60_000),
    refetchInterval: (query) => (unconfirmed(query) ? SESSION_RETRY_MS : false),
  });
}

/** When any request finds the session gone, forget cached data and show the login. */
export function SessionBridge({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  useEffect(
    () =>
      onUnauthorized(() => {
        forgetOpenSession();
        queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== keys.session[0] });
        queryClient.setQueryData(keys.session, SIGNED_OUT);
      }),
    [queryClient],
  );
  return <>{children}</>;
}

export function RequireAuth({ children }: { children: ReactNode }) {
  const session = useSession();
  const location = useLocation();
  if (session.isPending) return <Splash label="Abriendo 02…" />;
  if (session.isError && !session.data) {
    return (
      <div className="page narrow">
        <ErrorRetry error={session.error} onRetry={() => void session.refetch()} />
      </div>
    );
  }
  if (!session.data?.authenticated) {
    const next = `${location.pathname}${location.search}`;
    return <Navigate to={next === '/' ? '/login' : `/login?next=${encodeURIComponent(next)}`} replace />;
  }
  return <>{children}</>;
}

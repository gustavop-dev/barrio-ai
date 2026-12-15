import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState, type FormEvent } from 'react';
import { Navigate, useSearchParams } from 'react-router-dom';
import { ApiError, readCookie } from '../api/client';
import { getSession, login } from '../api/endpoints';
import { keys } from '../api/queryClient';
import { rememberOpenSession, useSession } from '../auth/session';
import { ErrorNote, Loading } from '../components/ui';
export function safeNext(value: string | null) {
  try {
    const url = new URL(value || '/', window.location.origin);
    return url.origin === window.location.origin && !url.pathname.startsWith('/login')
      ? `${url.pathname}${url.search}${url.hash}`
      : '/';
  } catch {
    return '/';
  }
}
export function Login() {
  const session = useSession();
  const client = useQueryClient();
  const [params] = useSearchParams();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [locked, setLocked] = useState(false);
  const mutation = useMutation({
    mutationFn: async () => {
      if (!readCookie('csrftoken')) await getSession();
      await login(username.trim(), password);
      return getSession();
    },
    onSuccess: (fresh) => {
      rememberOpenSession(fresh.authenticated);
      client.setQueryData(keys.session, fresh);
      setPassword('');
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 429) setLocked(true);
    },
    networkMode: 'always',
  });
  useEffect(() => {
    if (!locked) return;
    const timer = window.setTimeout(() => setLocked(false), 60_000);
    return () => clearTimeout(timer);
  }, [locked]);
  useEffect(() => {
    document.title = 'Entrar · 02';
  }, []);
  if (session.isPending) return <Loading full label="Comprobando sesión…" />;
  if (session.data?.authenticated) return <Navigate to={safeNext(params.get('next'))} replace />;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!mutation.isPending && !locked) mutation.mutate();
  };
  return (
    <main className="login centered">
      <div className="card">
        <img src="/brand/isotipo.svg" alt="02" width="72" height="72" />
        <p className="eyebrow">Tu próximo paso</p>
        <h1>Tu búsqueda, contigo.</h1>
        <p>Entra con la misma cuenta que usas en la oficina.</p>
        <form onSubmit={submit}>
          <label>
            Usuario
            <input
              name="username"
              autoComplete="username"
              autoCapitalize="none"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
          </label>
          <label>
            Contraseña
            <input
              name="password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          <ErrorNote error={mutation.error || session.error} />
          <button className="primary" disabled={mutation.isPending || locked}>
            {mutation.isPending ? 'Entrando…' : 'Entrar'}
          </button>
        </form>
      </div>
    </main>
  );
}

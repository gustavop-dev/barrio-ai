import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { flushSync } from 'react-dom';
import { Navigate, useNavigate, useSearchParams } from 'react-router-dom';
import { ApiError, readCookie } from '../api/client';
import { getSession, login } from '../api/endpoints';
import { keys } from '../api/queryClient';
import { rememberOpenSession, useSession } from '../auth/session';
import { Splash } from '../components/Splash';
import { REDUCED_MOTION, matchesMedia } from '../lib/media';
import { IconEye, IconEyeOff } from '../components/icons';
import { errorMessage } from '../components/ui/ErrorRetry';
import { usePageTitle } from '../components/ui/Page';
import { InstallHint } from '../push/PushNotes';

/** Only same-app paths are accepted as a destination after login. */
export function safeNext(value: string | null): string {
  if (!value || !value.startsWith('/') || value.startsWith('//') || value.startsWith('/login')) return '/';
  return value;
}

/** After a 429 the button stays locked this long; the server keeps its own limit anyway. */
export const LOCK_MS = 60_000;

type LoginProblem = 'credentials' | 'offline' | 'too-many' | 'other';

function problemOf(error: unknown): LoginProblem | null {
  if (!error) return null;
  if (error instanceof ApiError) {
    if (error.status === 429) return 'too-many';
    if (error.status === 400 || error.status === 401) return 'credentials';
    return 'other';
  }
  if (error instanceof TypeError || (typeof navigator !== 'undefined' && !navigator.onLine)) return 'offline';
  return 'other';
}

/**
 * The entrance into the Oficina after a successful login, as the native app's (movil/src/entrada/useEntrada.ts and
 * theme/motion.ts `entrada`), in ms from the moment the server says yes: the doorway darkens and the door leaf folds to
 * half and, at `leafStepMs`, to an eighth; at `zoom2Ms` the picture jumps to 2× on the top of the door while the form
 * and the tagline leave; at `zoom3Ms` it jumps to 3×; at `fadeMs` the login fades out, and `totalMs` is when the app
 * moves on. The steps themselves are CSS (global.css, `.login.is-entering`); the navigation only waits for this clock,
 * never for an animation event.
 */
export const ENTRADA = { leafStepMs: 80, zoom2Ms: 160, zoom3Ms: 310, fadeMs: 460, totalMs: 720 } as const;

/** Login, as Main.dc.html: office hero on tinta, then the Django username and password. */
export function Login() {
  usePageTitle('Entrar');
  const session = useSession();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params.get('next'));
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [locked, setLocked] = useState(false);
  /** The server said yes and the door is opening: the login no longer takes touches and the app moves on when it ends. */
  const [entering, setEntering] = useState(false);
  const userRef = useRef<HTMLInputElement>(null);
  const passRef = useRef<HTMLInputElement>(null);

  const mutation = useMutation({
    mutationFn: async (typed: { username: string; password: string }) => {
      // GET session sets the CSRF cookie that the login POST needs.
      if (!readCookie('csrftoken')) await getSession();
      await login(typed.username.trim(), typed.password);
      return getSession();
    },
    onSuccess: (fresh) => {
      // Before the session reaches the cache: the render that sees it must already know the entrance is running.
      const enters = fresh.authenticated && !matchesMedia(REDUCED_MOTION);
      // Committed now: the cache write below re-renders at once, and a render that still read `entering` as false
      // would leave the login before the door opened.
      if (enters) flushSync(() => setEntering(true));
      rememberOpenSession(fresh.authenticated);
      queryClient.setQueryData(keys.session, fresh);
      setPassword('');
      if (!enters) navigate(next, { replace: true });
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 429) setLocked(true);
    },
  });

  useEffect(() => {
    if (!locked) return;
    const timer = window.setTimeout(() => setLocked(false), LOCK_MS);
    return () => window.clearTimeout(timer);
  }, [locked]);

  // The entrance is a fixed clock: when it runs out the app moves on, whatever the animations did.
  useEffect(() => {
    if (!entering) return;
    const timer = window.setTimeout(() => navigate(next, { replace: true }), ENTRADA.totalMs);
    return () => window.clearTimeout(timer);
  }, [entering, navigate, next]);

  if (session.isPending) return <Splash label="Comprobando sesión…" />;
  if (session.data?.authenticated && !mutation.isPending && !entering) return <Navigate to={next} replace />;

  const sending = mutation.isPending || entering;
  const problem = problemOf(mutation.error) ?? (session.isError && session.error instanceof TypeError ? 'offline' : null);

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (sending || locked) return;
    // What the fields hold, not only what was typed: a password manager can fill them without telling React.
    const typed = { username: userRef.current?.value ?? username, password: passRef.current?.value ?? password };
    if (typed.username !== username) setUsername(typed.username);
    if (typed.password !== password) setPassword(typed.password);
    if (!typed.username.trim()) return userRef.current?.focus();
    if (!typed.password) return passRef.current?.focus();
    mutation.mutate(typed);
  };

  return (
    <div className={entering ? 'login is-entering' : 'login'} data-testid="login">
      <div className="login-card">
        <div className="login-hero">
          <div className="login-picture">
            <div className="login-door">
              <img
                src="/brand/login-oficina-tarde.png"
                alt="La oficina de 0ff1ce de tarde: la biblioteca con su bibliotecario, la entrada con Operación y la cocina"
                width={384}
                height={224}
              />
              {/* The pixel door (movil/src/entrada/door.ts): the dark doorway and the leaf that folds on its hinge. */}
              {entering ? (
                <>
                  <span className="login-door-hole" aria-hidden="true" />
                  <span className="login-door-leaf" aria-hidden="true" />
                </>
              ) : null}
            </div>
          </div>
          <div className="login-brand">
            <img src="/brand/logo-inverso.svg" alt="0ff1ce" width={120} height={34} />
            <p>La oficina de agentes de IA que trabaja tu LinkedIn.</p>
          </div>
        </div>

        <form className="login-form" onSubmit={onSubmit} noValidate>
          <div className="page-head">
            <h1 className="page-title">Entrar</h1>
            <p className="page-subtitle">Usa tu usuario y contraseña de Django.</p>
          </div>
          <InstallHint />

          {problem === 'credentials' ? (
            <p className="login-alert" role="alert">
              Usuario o contraseña incorrectos.
            </p>
          ) : null}
          {problem === 'too-many' ? (
            <p className="login-alert warn" role="alert">
              Demasiados intentos. Espera unos minutos.
            </p>
          ) : null}
          {problem === 'offline' ? (
            <p className="login-alert" role="alert">
              No pudimos conectar con la oficina. Revisa tu conexión e intenta de nuevo.
            </p>
          ) : null}
          {problem === 'other' ? (
            <p className="login-alert" role="alert">
              {errorMessage(mutation.error)}
            </p>
          ) : null}

          <div className="field">
            <label htmlFor="usuario">Usuario</label>
            <input
              ref={userRef}
              id="usuario"
              name="username"
              type="text"
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              required
              value={username}
              onChange={(event) => setUsername(event.target.value)}
            />
          </div>

          <div className="field">
            <label htmlFor="clave">Contraseña</label>
            <div className="password">
              <input
                ref={passRef}
                id="clave"
                name="password"
                type={showPassword ? 'text' : 'password'}
                autoComplete="current-password"
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
              <button type="button" aria-label={showPassword ? 'Ocultar contraseña' : 'Mostrar contraseña'} aria-pressed={showPassword} onClick={() => setShowPassword((v) => !v)}>
                {showPassword ? <IconEyeOff /> : <IconEye />}
              </button>
            </div>
          </div>

          <button
            type="submit"
            className="login-submit"
            disabled={sending || locked}
            aria-disabled={!sending && !locked && (!username.trim() || !password) ? true : undefined}
            data-locked={locked && !sending ? 'true' : undefined}
            data-empty={!sending && !locked && (!username.trim() || !password) ? 'true' : undefined}
            aria-busy={sending || undefined}
          >
            {sending ? 'Entrando…' : 'Entrar'}
          </button>
        </form>
      </div>
    </div>
  );
}

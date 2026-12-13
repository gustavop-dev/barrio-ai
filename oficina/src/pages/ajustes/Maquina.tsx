// Ajustes › Máquina: total stop and resume (overview.control), the operating account's pause, its daily LinkedIn
// test and «Conectar LinkedIn» (a directo account), as the native app (movil/src/ajustes/Maquina.tsx).
import { useQueryClient } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import {
  accountStatus,
  canaryLine,
  connectLabel,
  controlReason,
  LOGIN_PRIVACY,
  loginActive,
  loginLine,
  providerLabel,
  stoppedFromServer,
  operatingAccounts,
} from '../../../../compartido/src/logic/ajustes';
import { ApiError } from '../../api/client';
import { useCancelLinkedInLogin, useLinkedInLogin, useOverview, useReopenLinkedInLogin, useSetAccountPaused, useSetControl, useStartLinkedInLogin } from '../../api/hooks';
import { keys } from '../../api/queryClient';
import type { Account, AccountLogin, AccountLoginAnswer, Control, Overview } from '../../api/types';
import { whenLabel } from '../../capture/parts';
import { Badge, Button, ButtonLink, Card, ConfirmModal, ErrorRetry, Note, Section, Skeleton, useToast } from '../../components/ui';
import { timeAgo } from '../../lib/format';
import { isStandalone } from '../../lib/media';
import { Row } from './shared';

// Shared with the native app: compartido/src/logic/ajustes.ts.
export { operatingAccounts } from '../../../../compartido/src/logic/ajustes';

function ControlCard({ control }: { control: Control }) {
  const client = useQueryClient();
  const toast = useToast();
  const mutation = useSetControl();
  const [asking, setAsking] = useState(false);
  const fromEnv = stoppedFromServer(control);

  const submit = (note: string) =>
    mutation.mutate(
      { paused: !control.paused, reason: note },
      {
        onSuccess: (next) => {
          client.setQueryData<Overview>(keys.overview, (old) => (old ? { ...old, control: next } : old));
          setAsking(false);
          toast.show(next.paused ? 'Máquina detenida.' : 'Máquina en marcha.');
        },
      },
    );

  const open = () => {
    mutation.reset();
    setAsking(true);
  };

  if (!control.paused) {
    return (
      <Card className="aj-card">
        <div>
          <Badge tone="ok">En marcha</Badge>
        </div>
        <p className="t-cuerpo">La máquina está en marcha. Observa, redacta y actúa dentro de los topes.</p>
        <Button variant="stop" onClick={open}>
          Parada total
        </Button>
        <p className="t-detalle text-suave">Pide un motivo: se detiene todo el ciclo y ninguna acción se ejecuta hasta que la reanudes.</p>
        {asking ? (
          <ConfirmModal
            title="Parada total"
            tone="stop"
            note="required"
            noteLabel="Motivo"
            notePlaceholder="Por ejemplo: reviso los topes de la semana"
            confirmLabel="Detener la máquina"
            busy={mutation.isPending}
            error={mutation.error}
            onConfirm={submit}
            onClose={() => setAsking(false)}
          >
            Se detiene todo el ciclo y ninguna acción se ejecuta hasta que la reanudes.
          </ConfirmModal>
        ) : null}
      </Card>
    );
  }

  return (
    <Card tone="bad" className="aj-card">
      <div>
        <Badge tone="bad" solid>
          Detenida
        </Badge>
      </div>
      <p className="t-cuerpo">{controlReason(control)}</p>
      <div className="aj-rows">
        <Row label="Origen">{fromEnv ? 'Desde el servidor' : 'Desde la app'}</Row>
        {control.updated_by ? <Row label="Quién">{control.updated_by}</Row> : null}
        {control.updated_at ? <Row label="Cuándo">{whenLabel(control.updated_at)}</Row> : null}
      </div>
      <Button variant="resume" disabled={fromEnv} onClick={open}>
        Reanudar
      </Button>
      {fromEnv ? (
        <p className="t-detalle text-suave">
          La parada viene del servidor (<code>OPERATOR_PAUSED=true</code>). No se puede levantar desde la app.
        </p>
      ) : null}
      {!asking ? <ErrorRetry error={mutation.error} /> : null}
      {asking ? (
        <ConfirmModal
          title="¿Reanudar la máquina?"
          note="optional"
          noteLabel="Nota"
          confirmLabel="Reanudar"
          busy={mutation.isPending}
          error={mutation.error}
          onConfirm={submit}
          onClose={() => setAsking(false)}
        >
          La máquina vuelve a observar, redactar y actuar según la política, la ventana horaria y los topes.
        </ConfirmModal>
      ) : null}
    </Card>
  );
}

/** The daily LinkedIn test: a quiet line when fine, a note otherwise. */
function CanaryLine({ canary }: { canary: NonNullable<ReturnType<typeof canaryLine>> }) {
  if (canary.tone === 'ok' || canary.tone === 'muted') return <p className="t-detalle text-suave">{canary.text}</p>;
  return (
    <Note tone={canary.tone === 'bad' ? 'error' : 'warn'} title={canary.text}>
      {canary.detail || undefined}
    </Note>
  );
}

/** A state line: quiet when fine, a note otherwise. */
function StateNote({ line }: { line: { text: string; tone: string } }) {
  if (line.tone === 'ok' || line.tone === 'muted' || line.tone === 'info') return <p className="t-detalle text-suave">{line.text}</p>;
  return <Note tone={line.tone === 'bad' ? 'error' : 'warn'}>{line.text}</Note>;
}

/**
 * The server's browser page (same origin, a single-use ticket of two minutes) in a new window, while this page keeps
 * asking how the login goes and shows it on return. In a browser the window opens in the tap itself (a popup opened
 * after the answer would be blocked) and gets its address when the answer comes; it closes if there is none. If the
 * browser refused it anyway, a link opens it with one more tap. In the app installed on the home screen no window is
 * opened ahead (what iOS does with an empty one there is not known: it could leave a blank screen over the app): the
 * answer brings the link «Abrir la pantalla de LinkedIn», opened by a tap of its own.
 */
function sameOrigin(url: string): boolean {
  try {
    return new URL(url, window.location.origin).origin === window.location.origin;
  } catch {
    return false;
  }
}

function useRemoteView() {
  const waiting = useRef<Window | null>(null);
  const [link, setLink] = useState<string | null>(null);
  const prepare = () => {
    setLink(null);
    waiting.current = null;
    if (isStandalone()) return;
    try {
      waiting.current = window.open('', '_blank');
    } catch {
      waiting.current = null;
    }
  };
  const show = (url: string | null) => {
    const win = waiting.current;
    waiting.current = null;
    // The screen where he types his LinkedIn password is only ever this server's: an address elsewhere is not opened.
    if (url && !sameOrigin(url)) url = null;
    if (!url) {
      win?.close();
      return;
    }
    if (win && !win.closed) {
      win.opener = null;
      win.location.href = url;
      return;
    }
    const opened = isStandalone() ? null : window.open(url, '_blank');
    if (opened) opened.opener = null;
    else setLink(url);
  };
  const drop = () => {
    waiting.current?.close();
    waiting.current = null;
  };
  // The ticket is single-use: once tapped, the link goes (after the tap opened it: a link taken out of the page
  // during its own click would not open).
  return { prepare, show, drop, link, clearLink: () => setLink(null) };
}

/** «Conectar LinkedIn» of a directo account: start or open again, the state while it lasts, cancel. */
function ConnectLinkedIn({ account }: { account: Account }) {
  const start = useStartLinkedInLogin();
  const reopen = useReopenLinkedInLogin();
  const cancel = useCancelLinkedInLogin();
  const view = useRemoteView();
  const [current, setCurrent] = useState<AccountLogin | null>(null);
  const known = current ?? account.connect?.last ?? null;
  const poll = useLinkedInLogin(known?.id ?? null, loginActive(known));
  // The poll's answer is newer than what started it, unless a cancel came after (current is then already ended).
  const login = poll.data && poll.data.login.id === known?.id && loginActive(known) ? poll.data.login : known;
  const failed = start.error ?? reopen.error;
  const label = connectLabel(account, login);

  const open = (answer: AccountLoginAnswer) => {
    setCurrent(answer.login);
    view.show(answer.url);
  };
  const connect = () => {
    if (start.isPending) return;
    reopen.reset();
    view.prepare();
    start.mutate(account.id, { onSuccess: open, onError: view.drop });
  };
  const again = (id: string) => {
    if (reopen.isPending) return;
    start.reset();
    view.prepare();
    reopen.mutate(id, { onSuccess: open, onError: view.drop });
  };

  return (
    <>
      {login ? <StateNote line={loginLine(login)} /> : null}
      {failed instanceof ApiError && failed.status === 503 ? (
        <Note tone="warn" title="El navegador del servidor no está disponible ahora.">
          {failed.detail}
        </Note>
      ) : (
        <ErrorRetry error={failed} />
      )}
      {view.link && loginActive(login) ? (
        <ButtonLink href={view.link} target="_blank" rel="noopener" variant="primary" block onClick={() => window.setTimeout(view.clearLink, 0)}>
          Abrir la pantalla de LinkedIn
        </ButtonLink>
      ) : null}
      {loginActive(login) && login ? (
        <>
          <Button variant={view.link ? 'secondary' : 'primary'} block loading={reopen.isPending} loadingLabel="Abriendo…" onClick={() => again(login.id)}>
            Abrir de nuevo
          </Button>
          <Button
            block
            loading={cancel.isPending}
            loadingLabel="Cancelando…"
            onClick={() => {
              if (cancel.isPending) return;
              reopen.reset();
              cancel.mutate(login.id, {
                onSuccess: (answer) => {
                  view.clearLink();
                  setCurrent(answer.login);
                },
              });
            }}
          >
            Cancelar la conexión
          </Button>
          <ErrorRetry error={cancel.error} />
        </>
      ) : (
        <Button variant="primary" block loading={start.isPending} loadingLabel="Abriendo el navegador del servidor…" onClick={connect} aria-label={`${label}: ${account.label}`}>
          {label}
        </Button>
      )}
      <p className="t-detalle text-suave">{LOGIN_PRIVACY}</p>
    </>
  );
}

function AccountCard({ account }: { account: Account }) {
  const toast = useToast();
  const mutation = useSetAccountPaused();
  const [asking, setAsking] = useState(false);
  const status = accountStatus(account);
  const provider = providerLabel(account);
  const canary = canaryLine(account);

  const setPaused = (paused: boolean, reason = '') =>
    mutation.mutate(
      { accountId: account.id, paused, reason },
      {
        onSuccess: () => {
          setAsking(false);
          toast.show(paused ? 'Cuenta en pausa.' : 'Cuenta reanudada.');
        },
      },
    );

  return (
    <Card className="aj-card">
      <div className="aj-cardhead">
        <p className="t-cuerpo">
          {account.label} ({provider})
        </p>
        <span className="aj-badges">
          <Badge tone={status.tone}>{status.label}</Badge>
          {account.paused ? <Badge tone="bad">En pausa</Badge> : null}
          {account.is_locked ? <Badge tone="warn">Bloqueada</Badge> : null}
        </span>
      </div>
      <p className="t-detalle text-suave">{account.last_checked_at ? `Comprobada ${timeAgo(account.last_checked_at)}` : 'Todavía sin comprobar'}</p>
      {canary ? <CanaryLine canary={canary} /> : null}
      {account.paused && account.paused_reason ? (
        <Note tone="warn" role={null}>
          {account.paused_reason}
        </Note>
      ) : null}
      {account.provider === 'directo' && account.connect?.enabled ? <ConnectLinkedIn account={account} /> : null}
      {account.paused ? (
        <Button variant="primary" block loading={mutation.isPending} loadingLabel="Reanudando…" onClick={() => setPaused(false)}>
          Reanudar la cuenta
        </Button>
      ) : (
        <Button
          variant="secondary"
          block
          onClick={() => {
            mutation.reset();
            setAsking(true);
          }}
        >
          Pausar solo esta cuenta
        </Button>
      )}
      {!asking ? <ErrorRetry error={mutation.error} /> : null}
      {asking ? (
        <ConfirmModal
          title="¿Pausar solo esta cuenta?"
          tone="danger"
          note="required"
          noteLabel="Motivo"
          confirmLabel="Pausar la cuenta"
          busy={mutation.isPending}
          error={mutation.error}
          onConfirm={(reason) => setPaused(true, reason)}
          onClose={() => setAsking(false)}
        >
          El equipo deja de actuar con esta cuenta hasta que la reanudes. El resto de la máquina sigue en marcha.
        </ConfirmModal>
      ) : null}
    </Card>
  );
}

export function MaquinaSection() {
  const overview = useOverview();
  const accounts = operatingAccounts(overview.data?.accounts);
  return (
    <Section label="Máquina" id="maquina">
      {overview.isPending ? <Skeleton variant="card" count={2} label="Cargando la máquina…" /> : null}
      <ErrorRetry error={overview.error} onRetry={() => void overview.refetch()} />
      {overview.data ? <ControlCard control={overview.data.control} /> : null}
      {accounts.map((account) => (
        <AccountCard key={account.id} account={account} />
      ))}
      {overview.data && !accounts.length ? <p className="t-detalle text-suave">No hay ninguna cuenta de LinkedIn configurada.</p> : null}
    </Section>
  );
}

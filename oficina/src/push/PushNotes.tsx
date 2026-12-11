// The iPhone pieces of push and installation, shared by Ajustes › Notificaciones, the login and the shell:
// - IphoneSteps: how to install 0ff1ce on the home screen (Ajustes).
// - InstallHint: in plain Safari (not installed), a hint to install it, until it is dismissed.
// - PushPrompt: in the installed app with the permission never asked, one card to turn notifications on, until
//   they are on or it is dismissed (Ajustes still has the button). Its button asks for the permission inside the tap,
//   the only way iOS shows the prompt.
// - usePushBridge: a push arriving with the app open reloads Notificaciones and the Bandeja; at every start the
//   subscription is checked and sent again, silently, if the permission is already granted.
import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { keys } from '../api/queryClient';
import { notificacionesKeys } from '../api/notificaciones';
import { Button, ErrorRetry, Note, useToast } from '../components/ui';
import { detectPush, enablePush, syncPushSubscription } from './push';
import { PUSH_RECEIVED, SUBSCRIPTION_CHANGED, type WorkerMessage } from './worker';

/** The first steps to install it (Safari › Compartir › Añadir a pantalla de inicio). */
export const INSTALL_STEPS = ['Abre esta página en Safari.', 'Toca Compartir y elige «Añadir a pantalla de inicio».'] as const;

const INSTALL_DISMISSED = 'oficina.instalar.descartado';
const PUSH_PROMPT_DISMISSED = 'oficina.avisos.descartado';

function readFlag(key: string): boolean {
  try {
    return localStorage.getItem(key) === '1';
  } catch {
    return false;
  }
}

function setFlag(key: string) {
  try {
    localStorage.setItem(key, '1');
  } catch {
    // Private mode: it comes back next time, nothing worse.
  }
}

/** Ajustes › Notificaciones: the four steps from Safari to an installed app with notifications. */
export function IphoneSteps({ highlight }: { highlight: boolean }) {
  return (
    <Note tone={highlight ? 'warn' : 'info'} title="En iPhone o iPad" role={null}>
      <p>Las notificaciones solo funcionan con 0ff1ce instalada en la pantalla de inicio (iOS 16.4 o posterior):</p>
      <ol className="aj-steps">
        {INSTALL_STEPS.map((step) => (
          <li key={step}>{step}</li>
        ))}
        <li>Abre 0ff1ce desde el icono nuevo, entra y vuelve a Ajustes.</li>
        <li>Toca «Activar notificaciones» y acepta el permiso.</li>
      </ol>
    </Note>
  );
}

/** iPhone or iPad in the browser (not installed): how to install it. Dismissed once, gone on this device. */
export function InstallHint({ className }: { className?: string }) {
  const [support] = useState(detectPush);
  const [dismissed, setDismissed] = useState(() => readFlag(INSTALL_DISMISSED));
  if (!support.needsInstall || dismissed) return null;
  return (
    <Note
      tone="info"
      title="Instala 0ff1ce en tu iPhone"
      role={null}
      className={['install-hint', className ?? ''].filter(Boolean).join(' ')}
      actions={
        <Button
          variant="ghost"
          size="small"
          onClick={() => {
            setFlag(INSTALL_DISMISSED);
            setDismissed(true);
          }}
        >
          Ahora no
        </Button>
      }
    >
      <p>Desde la pantalla de inicio se abre a pantalla completa, como una app, y te pueden llegar los avisos.</p>
      <ol className="install-steps">
        {INSTALL_STEPS.map((step) => (
          <li key={step}>{step}</li>
        ))}
        <li>Abre 0ff1ce desde el icono nuevo y entra.</li>
      </ol>
    </Note>
  );
}

/** The installed app on an iPhone, with the notification permission never asked: one card to turn them on. */
export function PushPrompt() {
  const toast = useToast();
  const [support, setSupport] = useState(detectPush);
  const [dismissed, setDismissed] = useState(() => readFlag(PUSH_PROMPT_DISMISSED));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  if (!support.ios || !support.standalone || !support.supported || support.permission !== 'default' || dismissed) return null;

  // Not through a mutation: enablePush() must call Notification.requestPermission() inside this tap, before any await.
  const enable = () => {
    setBusy(true);
    setError(null);
    enablePush()
      .then(
        () => toast.show('Notificaciones activadas en este dispositivo.'),
        (problem: unknown) => setError(problem),
      )
      .finally(() => {
        setBusy(false);
        setSupport(detectPush());
      });
  };

  return (
    <Note
      tone="info"
      title="Activa las notificaciones"
      role={null}
      className="push-prompt"
      actions={
        <>
          <Button variant="primary" size="small" loading={busy} loadingLabel="Activando…" onClick={enable}>
            Activar notificaciones
          </Button>
          <Button
            variant="ghost"
            size="small"
            disabled={busy}
            onClick={() => {
              setFlag(PUSH_PROMPT_DISMISSED);
              setDismissed(true);
            }}
          >
            Ahora no
          </Button>
        </>
      }
    >
      <p>Para que te avisemos cuando algo te toca en la Bandeja o pasa algo importante, aunque la app esté cerrada.</p>
      <ErrorRetry error={error} />
    </Note>
  );
}

/**
 * The shell's link with the service worker: a push received with the app open reloads Notificaciones and the
 * Bandeja (as movil/src/notificaciones/arrival.ts); a subscription renewed by the browser is sent to the server; and
 * at each start with the session confirmed the subscription is synced (syncPushSubscription).
 */
export function usePushBridge(sessionConfirmed: boolean) {
  const queryClient = useQueryClient();
  useEffect(() => {
    const worker = typeof navigator !== 'undefined' ? navigator.serviceWorker : undefined;
    if (!worker) return;
    const onMessage = (event: MessageEvent) => {
      const data = event.data as WorkerMessage | null;
      if (data?.type === PUSH_RECEIVED) {
        void queryClient.invalidateQueries({ queryKey: notificacionesKeys.all });
        void queryClient.invalidateQueries({ queryKey: keys.tuTurno });
      } else if (data?.type === SUBSCRIPTION_CHANGED) {
        void syncPushSubscription();
      }
    };
    worker.addEventListener('message', onMessage);
    return () => worker.removeEventListener('message', onMessage);
  }, [queryClient]);

  useEffect(() => {
    if (sessionConfirmed) void syncPushSubscription();
  }, [sessionConfirmed]);
}

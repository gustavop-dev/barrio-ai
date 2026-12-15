// Adaptación mínima de oficina/src/push/PushNotes.tsx para las consultas de empleo.
import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { empleoKeys } from '../api/hooks';
import { ErrorNote } from '../components/ui';
import { detectPush, enablePush, disablePush, syncPushSubscription } from './push';
import { PUSH_RECEIVED, SUBSCRIPTION_CHANGED, type WorkerMessage } from './worker';
export function usePushBridge(enabled: boolean) {
  const client = useQueryClient();
  useEffect(() => {
    if (!enabled || !navigator.serviceWorker) return;
    const worker = navigator.serviceWorker;
    const receive = (event: MessageEvent) => {
      const data = event.data as WorkerMessage | null;
      if (data?.type === PUSH_RECEIVED) void client.invalidateQueries({ queryKey: empleoKeys.all });
      if (data?.type === SUBSCRIPTION_CHANGED) void syncPushSubscription();
    };
    worker.addEventListener('message', receive);
    void syncPushSubscription();
    return () => worker.removeEventListener('message', receive);
  }, [client, enabled]);
}
export function PushNotes({ demo }: { demo: boolean }) {
  const [support] = useState(detectPush);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [message, setMessage] = useState('');
  const change = (enable: boolean) => {
    setBusy(true);
    setError(null);
    setMessage('');
    // El permiso se pide directamente desde el clic, antes de cualquier await (iOS).
    const task = enable ? enablePush() : disablePush();
    void task
      .then(() => setMessage(enable ? 'Notificaciones activadas.' : 'Notificaciones desactivadas.'), setError)
      .finally(() => setBusy(false));
  };
  return (
    <details className="card push-settings">
      <summary>Instalar 02 y recibir avisos</summary>
      <p>
        Recibe ofertas aptas, preguntas del equipo, postulaciones por aprobar, respuestas de empresas y recordatorios de
        entrevistas.
      </p>
      {support.ios ? (
        <p>
          En Safari, toca Compartir → Añadir a pantalla de inicio. Abre 02 desde el nuevo icono y activa los avisos.
        </p>
      ) : (
        <p>En el menú del navegador, elige «Instalar aplicación» o «Añadir a pantalla de inicio» si está disponible.</p>
      )}
      {demo ? (
        <p className="muted">Los avisos se activan al conectar tu cuenta. Estás viendo una demostración.</p>
      ) : support.needsInstall ? (
        <p>Instala y abre 02 para activar las notificaciones.</p>
      ) : !support.supported ? (
        <p>Este navegador no permite notificaciones push.</p>
      ) : (
        <div className="actions">
          <button onClick={() => change(true)} disabled={busy}>
            Activar notificaciones
          </button>
          <button onClick={() => change(false)} disabled={busy}>
            Desactivar notificaciones
          </button>
        </div>
      )}
      <ErrorNote error={error} />
      <p role="status">{busy ? 'Actualizando notificaciones…' : message}</p>
    </details>
  );
}

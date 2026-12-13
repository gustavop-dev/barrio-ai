// Ajustes › Notificaciones: Web Push of this browser (src/push) with activate, test and disable, the iPhone steps,
// one switch per push type (`push_types`, PATCH /preferencias push_disabled and push_enabled), and, as the native
// app, the devices with the app (GET/DELETE /auth/dispositivos) and how the phones' notices are being delivered.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { pushPreferencesPatch, pushToggledMessage, pushTypeHint, pushTypesOf } from '../../../../compartido/src/logic/ajustes';
import { useSavePreferencias, type PushType } from '../../api/capturas';
import { asList, listDevices, revokeDevice, sendTestPush } from '../../api/endpoints';
import { useAjustes } from '../../api/hooks';
import type { Device as AppDevice } from '../../api/types';
import { whenLabel } from '../../capture/parts';
import { timeAgo } from '../../lib/format';
import { IconChevronDown } from '../../components/icons';
import { Badge, Button, Card, ConfirmModal, ErrorRetry, Note, Section, Skeleton, errorMessage, useToast } from '../../components/ui';
import { IphoneSteps } from '../../push/PushNotes';
import { currentSubscription, detectPush, disablePush, enablePush } from '../../push/push';
import { Row, SwitchRow, Unavailable } from './shared';

/** Shared with the native app's list (movil/src/ajustes/Notificaciones.tsx). */
export const DEVICES_KEY = ['auth', 'dispositivos'] as const;

const PUSH_KEY = ['push-subscription'] as const;

function Device() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [support, setSupport] = useState(detectPush);
  const [confirmOff, setConfirmOff] = useState(false);
  const usable = support.supported && !support.needsInstall;
  const subscription = useQuery({ queryKey: PUSH_KEY, queryFn: currentSubscription, enabled: usable, retry: false });
  const refresh = () => {
    setSupport(detectPush());
    void queryClient.invalidateQueries({ queryKey: PUSH_KEY });
  };
  const enable = useMutation({ mutationFn: enablePush, onSuccess: () => toast.show('Notificaciones activadas en este dispositivo.'), onSettled: refresh });
  const disable = useMutation({
    mutationFn: disablePush,
    onSuccess: () => {
      setConfirmOff(false);
      toast.show('Notificaciones desactivadas en este dispositivo.');
    },
    onSettled: refresh,
  });
  const test = useMutation({ mutationFn: sendTestPush, onSuccess: () => toast.show('Notificación de prueba enviada. Debería llegar en unos segundos.') });
  const active = Boolean(subscription.data);
  const blocked = support.permission === 'denied';
  const badge = !usable
    ? { label: support.needsInstall ? 'Instala la app' : 'No disponibles', tone: 'muted' as const }
    : subscription.isPending
      ? { label: 'Comprobando…', tone: 'muted' as const }
      : active
        ? { label: 'Activadas', tone: 'ok' as const }
        : blocked
          ? { label: 'Bloqueadas', tone: 'bad' as const }
          : { label: 'Desactivadas', tone: 'muted' as const };

  return (
    <>
      <div className="aj-cardhead">
        <p className="t-cuerpo">Este dispositivo</p>
        <Badge tone={badge.tone}>{badge.label}</Badge>
      </div>
      <p className="t-detalle text-suave">Te avisan aquí de lo que pide tu acción (la Bandeja) y de lo importante que pasa (Notificaciones).</p>
      {support.ios || support.needsInstall ? <IphoneSteps highlight={support.needsInstall} /> : null}
      {!support.supported && !support.needsInstall ? (
        <Note tone="warn" role={null}>
          Este navegador no admite notificaciones push. Prueba con Chrome, Edge, Firefox o la app instalada en iPhone.
        </Note>
      ) : null}
      {usable && blocked ? (
        <Note tone="warn" role={null}>
          Has bloqueado las notificaciones. Permítelas para 0ff1ce en los ajustes del navegador o del sistema.
        </Note>
      ) : null}
      {usable ? (
        active ? (
          <div className="aj-buttons">
            <Button variant="secondary" block loading={test.isPending} onClick={() => test.mutate()}>
              Probar notificación
            </Button>
            <Button
              variant="danger"
              block
              onClick={() => {
                disable.reset();
                setConfirmOff(true);
              }}
            >
              Desactivar
            </Button>
          </div>
        ) : (
          <Button variant="primary" block disabled={subscription.isPending} loading={enable.isPending} loadingLabel="Activando…" onClick={() => enable.mutate()}>
            Activar notificaciones
          </Button>
        )
      ) : null}
      <ErrorRetry error={subscription.error ?? enable.error ?? test.error ?? (confirmOff ? null : disable.error)} />
      {confirmOff ? (
        <ConfirmModal
          title="¿Desactivar las notificaciones aquí?"
          tone="danger"
          confirmLabel="Desactivar"
          busyLabel="Desactivando…"
          busy={disable.isPending}
          error={disable.error}
          onConfirm={() => disable.mutate()}
          onClose={() => setConfirmOff(false)}
        >
          Este dispositivo deja de recibir avisos. Los demás siguen igual y puedes volver a activarlas cuando quieras.
        </ConfirmModal>
      ) : null}
    </>
  );
}

/** One switch per push type; the notice itself still reaches Tu turno or Notificaciones. */
function PerType() {
  const ajustes = useAjustes();
  const save = useSavePreferencias();
  const toast = useToast();
  const [overrides, setOverrides] = useState<Record<string, boolean>>({});
  const types: PushType[] | undefined = pushTypesOf(ajustes.data);
  const enabled = (type: PushType) => overrides[type.kind] ?? type.enabled;

  const toggle = (type: PushType, next: boolean) => {
    const previous = overrides;
    const updated = { ...overrides, [type.kind]: next };
    setOverrides(updated);
    save.mutate(
      pushPreferencesPatch(types ?? [], updated),
      {
        onSuccess: () => toast.show(pushToggledMessage(type, next)),
        onError: (error) => {
          setOverrides(previous);
          toast.show(errorMessage(error), { tone: 'error' });
        },
      },
    );
  };

  return (
    <details className="fold aj-fold-inner">
      <summary>
        Por tipo de notificación
        <IconChevronDown size={22} />
      </summary>
      <div className="fold-body">
        {ajustes.isSuccess && !types ? <Unavailable>El servidor todavía no envía los tipos de notificación.</Unavailable> : null}
        <ErrorRetry error={ajustes.error} onRetry={() => void ajustes.refetch()} />
        {types?.length ? (
          <>
            <p className="t-detalle text-suave">Apagar la push de un tipo no lo borra: el aviso sigue llegando a la Bandeja o a Notificaciones.</p>
            <div className="aj-switches">
              {types.map((type) => (
                <SwitchRow
                  key={type.kind}
                  label={type.label}
                  hint={pushTypeHint(type)}
                  checked={enabled(type)}
                  disabled={save.isPending}
                  onChange={(next) => toggle(type, next)}
                />
              ))}
            </div>
          </>
        ) : null}
      </div>
    </details>
  );
}

function DeviceRow({ device, onRevoke }: { device: AppDevice; onRevoke: () => void }) {
  return (
    <li className="aj-device">
      <span className="aj-device-text">
        <span className="aj-device-name">
          <span className="t-cuerpo">{device.name}</span>
          {device.current ? <Badge tone="ok">Este</Badge> : null}
        </span>
        <span className="t-detalle text-suave">
          {device.last_used_at ? `Usado ${whenLabel(device.last_used_at).toLocaleLowerCase('es-CO')}` : `Desde ${whenLabel(device.created_at).toLocaleLowerCase('es-CO')}`}
          {device.push ? ' · recibe avisos' : ''}
        </span>
      </span>
      <Button size="small" variant="danger" onClick={onRevoke} aria-label={`Cerrar la sesión de ${device.name}`}>
        Cerrar
      </Button>
    </li>
  );
}

/**
 * The phones with the app (their device session): close one's session from here. This browser enters with its web
 * session, not a device one, so it is never in the list; its notices are «Este dispositivo», above.
 */
function Devices() {
  const client = useQueryClient();
  const toast = useToast();
  const ajustes = useAjustes();
  const expo = ajustes.data?.expo_push;
  const devices = useQuery({ queryKey: DEVICES_KEY, queryFn: async () => asList(await listDevices()) });
  const revoke = useMutation({ mutationFn: revokeDevice, onSettled: () => client.invalidateQueries({ queryKey: DEVICES_KEY }) });
  const [revoking, setRevoking] = useState<AppDevice | null>(null);

  const confirm = () => {
    if (!revoking || revoke.isPending) return;
    const device = revoking;
    revoke.mutate(device.id, {
      onSuccess: () => {
        toast.show(`Sesión cerrada en ${device.name}.`);
        setRevoking(null);
      },
    });
  };

  return (
    <div className="aj-devices">
      <h3 className="aj-subhead">Dispositivos con la app</h3>
      <p className="t-detalle text-suave">Este navegador entra con su sesión web y no aparece aquí: sus avisos se activan o se desactivan arriba, en «Este dispositivo».</p>
      {expo ? (
        <div className="aj-rows">
          <Row label="Teléfonos que reciben avisos">{String(expo.active)}</Row>
          {expo.last_success_at ? <Row label="Último aviso entregado">{timeAgo(expo.last_success_at)}</Row> : null}
          {expo.last_error ? <Row label="Último error de Expo">{expo.last_error}</Row> : null}
        </div>
      ) : null}
      {devices.isPending ? <Skeleton variant="row" count={2} label="Cargando los dispositivos…" /> : null}
      <ErrorRetry error={devices.error} onRetry={() => void devices.refetch()} />
      {devices.data?.length ? (
        <ul className="aj-device-list" aria-label="Dispositivos con la app">
          {devices.data.map((device) => (
            <DeviceRow
              key={device.id}
              device={device}
              onRevoke={() => {
                revoke.reset();
                setRevoking(device);
              }}
            />
          ))}
        </ul>
      ) : null}
      {devices.isSuccess && !devices.data.length ? <p className="t-detalle text-suave">Ningún dispositivo con sesión.</p> : null}
      {revoking ? (
        <ConfirmModal
          title={`Cerrar la sesión de ${revoking.name}`}
          tone="danger"
          confirmLabel="Cerrar su sesión"
          busyLabel="Cerrando…"
          busy={revoke.isPending}
          error={revoke.error}
          onConfirm={confirm}
          onClose={() => setRevoking(null)}
        >
          Ese dispositivo tendrá que volver a entrar con usuario y contraseña, y deja de recibir avisos.
        </ConfirmModal>
      ) : null}
    </div>
  );
}

export function NotificacionesSection() {
  return (
    <Section label="Notificaciones" id="notificaciones">
      <Card className="aj-card">
        <Device />
        <PerType />
        <Devices />
      </Card>
    </Section>
  );
}

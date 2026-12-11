// «Vetar» (the confirm sheet with its mandatory note, then «Vetada» with «Deshacer» for 5 s: the reject waits that window
// in pendingVeto.ts, as in the app), «Aprobar» for what waits in `approval` mode, and «Preparar la siguiente pieza»
// behind the cost confirmation.
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useApproveAction, usePlanPiece } from '../../api/hooks';
import { Button, ConfirmModal, errorMessage, Note, useToast } from '../../components/ui';
import { longDay } from './dates';
import { APPROVED_MESSAGE, vetoConsequence, type VetoTarget } from './events';
import { scheduleVeto, usePendingVeto } from './pendingVeto';

export type { VetoTarget };

/** «Aprobar» for what waits in `approval` mode: approves the exact version shown (`expectedHash`); an error is a toast. */
export function ApproveButton({
  actionId,
  expectedHash,
  size,
  block = false,
  describedBy,
}: {
  actionId: string;
  expectedHash: string;
  size?: 'normal' | 'small';
  block?: boolean;
  describedBy?: string;
}) {
  const approve = useApproveAction();
  const toast = useToast();
  return (
    <Button
      variant="primary"
      size={size}
      block={block}
      aria-describedby={describedBy}
      loading={approve.isPending}
      loadingLabel="Aprobando…"
      onClick={() =>
        approve.mutate(
          { actionId, expectedHash },
          {
            onSuccess: () => toast.show(APPROVED_MESSAGE),
            onError: (error) => toast.show(`No se pudo aprobar. ${errorMessage(error)}`, { tone: 'error' }),
          },
        )
      }
    >
      Aprobar
    </Button>
  );
}

/**
 * «Vetar» with the mandatory-note modal. Confirming does not send the reject yet: «Vetada» shows with «Deshacer» for 5 s
 * and the button waits as a disabled «Vetada»; the reject goes when the toast leaves (or at once if the app goes to the
 * background), and an error then shows as a toast.
 */
export function VetoButton({
  target,
  block = false,
  size,
  describedBy,
}: {
  target: VetoTarget;
  block?: boolean;
  size?: 'normal' | 'small';
  describedBy?: string;
}) {
  const [open, setOpen] = useState(false);
  const toast = useToast();
  const client = useQueryClient();
  const waiting = usePendingVeto(target.actionId);

  const confirm = (note: string) => {
    setOpen(false);
    const veto = scheduleVeto({
      actionId: target.actionId,
      note,
      client,
      onSettled: (error) => {
        if (error) toast.show(`No se pudo vetar. ${errorMessage(error)}`, { tone: 'error' });
      },
    });
    // The veto goes when this toast leaves the screen: «Deshacer» is never on screen once it has gone.
    toast.show('Vetada', {
      undo: () => toast.show(veto.undo() ? 'Veto deshecho' : 'El veto ya se había enviado'),
      onExpire: veto.send,
    });
  };

  if (waiting) {
    return (
      <Button variant="danger" block={block} size={size} disabled aria-describedby={describedBy} title="Puedes deshacerlo en el aviso de abajo">
        Vetada
      </Button>
    );
  }

  return (
    <>
      <Button variant="danger" block={block} size={size} aria-describedby={describedBy} onClick={() => setOpen(true)}>
        Vetar
      </Button>
      {open ? (
        <ConfirmModal
          title={target.kind === 'pieza' ? 'Vetar la pieza' : 'Vetar la acción'}
          tone="danger"
          note="required"
          noteLabel="Nota"
          notePlaceholder="Por qué no debe salir"
          confirmLabel="Vetar"
          onClose={() => setOpen(false)}
          onConfirm={confirm}
        >
          <p>{vetoConsequence(target)}</p>
        </ConfirmModal>
      ) : null}
    </>
  );
}

function newRequestId(): string | undefined {
  try {
    return typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function' ? crypto.randomUUID() : undefined;
  } catch {
    return undefined;
  }
}

/** «Preparar la siguiente pieza» behind the cost confirmation (POST /editorial/plan). */
export function PlanNextButton({ block = false }: { block?: boolean }) {
  const plan = usePlanPiece();
  const [asking, setAsking] = useState(false);
  // One id per intent: a retry after a network error never queues a second preparation.
  const [requestId, setRequestId] = useState<string | undefined>(undefined);
  const open = () => {
    plan.reset();
    setRequestId(newRequestId());
    setAsking(true);
  };
  return (
    <>
      <Button variant="secondary" block={block} onClick={open} disabled={plan.isPending}>
        Preparar la siguiente pieza
      </Button>
      {plan.isSuccess ? (
        <Note tone="ok">
          Preparación en cola para el {longDay(plan.data.slot_date)}. El circuito tarda unos minutos y la pieza aparecerá en el calendario.
        </Note>
      ) : null}
      {asking ? (
        <ConfirmModal
          title="Preparar la siguiente pieza"
          confirmLabel="Preparar"
          busy={plan.isPending}
          error={plan.error}
          onClose={() => setAsking(false)}
          onConfirm={() =>
            plan.mutate(requestId, { onSuccess: () => setAsking(false) })
          }
        >
          <p>
            Pone en cola el circuito editorial para el próximo día libre (como mucho a siete días): director, dos redactores, panel de lectores,
            selección y verificador.
          </p>
          <Note tone="warn" role={null}>
            Tiene coste: cada etapa llama a Claude y gasta del presupuesto editorial. Si la pieza pasa el verificador, saldrá sola a su hora salvo
            que la vetes.
          </Note>
        </ConfirmModal>
      ) : null}
    </>
  );
}

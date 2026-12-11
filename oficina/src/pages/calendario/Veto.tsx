// «Vetar» (the confirm sheet with its mandatory note; the reject is sent at once), «Aprobar» for what waits in
// `approval` mode, and «Preparar la siguiente pieza» behind the cost confirmation.
//
// The PWA vetoes at once, without the app's 5 s «Deshacer» (movil/src/calendario/pendingVeto.ts): a web page can be
// suspended, reloaded for a new version or closed while a veto waits, and a veto lost or sent late (when the piece may
// already be going out) publishes what Gustavo rejected. Sent at once, the sheet stays open until the backend answers
// and an error shows inside it, so he can try again.
import { useState } from 'react';
import { useApproveAction, usePlanPiece, useVeto } from '../../api/hooks';
import { Button, ConfirmModal, errorMessage, Note, useToast } from '../../components/ui';
import { longDay } from './dates';
import { APPROVED_MESSAGE, vetoConsequence, type VetoTarget } from './events';

export type { VetoTarget };

/** The note the backend keeps with a decision (DecisionInput, max_length=2000). */
export const VETO_NOTE_MAX = 2000;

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
 * «Vetar» with the mandatory-note sheet (POST /operador/actions/<id>/reject). Confirming sends it at once: the sheet
 * stays open while it goes and with the error if it fails (confirming again retries); it closes with «Vetada» once sent.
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
  const veto = useVeto();
  const toast = useToast();
  const close = () => {
    setOpen(false);
    veto.reset();
  };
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
          noteMax={VETO_NOTE_MAX}
          confirmLabel="Vetar"
          busyLabel="Vetando…"
          busy={veto.isPending}
          error={veto.error}
          onClose={close}
          onConfirm={(note) =>
            veto.mutate(
              { actionId: target.actionId, note },
              {
                onSuccess: () => {
                  setOpen(false);
                  toast.show('Vetada');
                },
              },
            )
          }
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

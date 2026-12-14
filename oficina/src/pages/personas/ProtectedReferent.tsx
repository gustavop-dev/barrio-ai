// «Gestionar protección de …» of a referent, as the native app: «Protección» (Main protegido or Variable) and
// «Actividad» (Activo or Inactivo) as selects, the position and the replacement. The PATCH is the same as before.
import { useId, useState } from 'react';
import { useUpdateReferent } from '../../api/hooks';
import type { Referent } from '../../api/types';
import { referentName } from '../../../../compartido/src/logic/barrio';
import { Button, ErrorRetry, Modal } from '../../components/ui';

export function ProtectedReferent({ referent, candidates }: { referent: Referent; candidates: Referent[] }) {
  const [open, setOpen] = useState(false);
  const [protectedFlag, setProtected] = useState(Boolean(referent.protected));
  const [active, setActive] = useState(referent.active !== false);
  const [position, setPosition] = useState(referent.position ?? 0);
  const [replacement, setReplacement] = useState('');
  const update = useUpdateReferent();
  const ids = { protection: useId(), activity: useId(), position: useId(), replacement: useId() };
  if (!referent.can_manage_protected) return null;
  return (
    <>
      <Button
        size="small"
        onClick={() => {
          setProtected(Boolean(referent.protected));
          setActive(referent.active !== false);
          setPosition(referent.position ?? 0);
          setReplacement('');
          setOpen(true);
        }}
      >{`Gestionar protección de ${referentName(referent)}`}</Button>
      {open ? (
        <Modal title={`Gestionar a ${referent.display_name}`} onClose={() => setOpen(false)} busy={update.isPending}>
          <p>Solo el dueño de la cuenta o el administrador. El equipo conserva la evidencia y no cambia seguimientos en LinkedIn.</p>
          <div className="field">
            <label htmlFor={ids.protection}>Protección</label>
            <select id={ids.protection} value={protectedFlag ? 'main' : 'variable'} onChange={(event) => setProtected(event.target.value === 'main')}>
              <option value="main">Main protegido</option>
              <option value="variable">Variable</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor={ids.activity}>Actividad</label>
            <select id={ids.activity} value={active ? 'active' : 'inactive'} onChange={(event) => setActive(event.target.value === 'active')}>
              <option value="active">Activo</option>
              <option value="inactive">Inactivo</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor={ids.position}>Posición</label>
            <input id={ids.position} type="number" inputMode="numeric" min={0} max={15} value={position} onChange={(event) => setPosition(Number(event.target.value))} />
          </div>
          <div className="field">
            <label htmlFor={ids.replacement}>Reemplazar por</label>
            <select id={ids.replacement} value={replacement} onChange={(event) => setReplacement(event.target.value)}>
              <option value="">Conservar este perfil</option>
              {candidates
                .filter((r) => r.id !== referent.id && !r.protected)
                .map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.display_name}
                  </option>
                ))}
            </select>
          </div>
          <p>
            {replacement
              ? `Sale ${referent.display_name} · entra ${candidates.find((r) => r.id === replacement)?.display_name}. Se transfiere su protección y posición.`
              : `${referent.protected ? 'Main protegido' : 'Variable'} → ${protectedFlag ? 'Main protegido' : 'Variable'}; ${active ? 'activo' : 'inactivo'}; posición ${referent.position ?? 0} → ${position}.`}
          </p>
          <p>Máximo cinco main y diez variables activos; una vacante main no se rellena automáticamente.</p>
          {referent.protection_history?.map((entry, i) => (
            <p key={i}>
              {entry.actor__username ?? 'Agente'} · {entry.created_at} · {entry.metadata.source}: protegido {String(entry.metadata.before.protected ?? false)} →{' '}
              {String(entry.metadata.after.protected ?? false)}, activo {String(entry.metadata.before.active ?? false)} → {String(entry.metadata.after.active ?? false)}
            </p>
          ))}
          <ErrorRetry error={update.error} />
          <Button
            variant="primary"
            loading={update.isPending}
            onClick={() =>
              update.mutate(
                {
                  referentId: referent.id,
                  patch: { version: referent.revision, source: 'personas', ...(replacement ? { replacement } : { protected: protectedFlag, active, position }) },
                },
                { onSuccess: () => setOpen(false) },
              )
            }
          >
            Guardar decisión
          </Button>
        </Modal>
      ) : null}
    </>
  );
}

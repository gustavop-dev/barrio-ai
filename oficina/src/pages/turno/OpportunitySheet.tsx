// «Marcar como oportunidad» from a conversation card on the phone, as the app's short sheet
// (movil/src/turno/OpportunitySheet.tsx): the person, modality, channel and a note, prefilled by the card; nothing is
// created until Gustavo saves it. The full form (stage, need, budget, next step…) stays in Personas and on the desktop.
import { useId, useState } from 'react';
import { useCreateOportunidad } from '../../api/hooks';
import type { OpportunityChannel, OpportunityModality, TurnoOpportunity } from '../../api/types';
import { Avatar, Button, ErrorRetry, Modal, useToast } from '../../components/ui';
import { CHANNEL_LABEL, OPPORTUNITY_MODALITY_LABEL } from '../personas/labels';
import { OptionList } from './OptionList';

const MODALITIES: OpportunityModality[] = ['personal_startups', 'projectapp'];
const CHANNELS = Object.keys(CHANNEL_LABEL) as OpportunityChannel[];

export function OpportunitySheet({ prefill, onClose }: { prefill: TurnoOpportunity; onClose: () => void }) {
  const toast = useToast();
  const create = useCreateOportunidad();
  const notesId = useId();
  const [modality, setModality] = useState<OpportunityModality | null>(prefill.modality === 'personal_startups' || prefill.modality === 'projectapp' ? prefill.modality : null);
  const [channel, setChannel] = useState<OpportunityChannel>(prefill.channel ?? 'linkedin');
  const [notes, setNotes] = useState(prefill.notes ?? '');

  const save = async () => {
    if (!modality || create.isPending) return;
    try {
      await create.mutateAsync({ contact: prefill.contact, modality, channel, stage: 'conversacion', notes: notes.trim() });
      toast.show('Oportunidad creada');
      onClose();
    } catch {
      // Shown above the buttons.
    }
  };

  return (
    <Modal title="Nueva oportunidad" onClose={onClose} busy={create.isPending}>
      <form
        className="turno-opportunity"
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
        noValidate
      >
        <div className="turno-person">
          <Avatar name={prefill.display_name} size={40} />
          <div className="turno-person-text">
            <p className="turno-body">{prefill.display_name}</p>
            {prefill.headline ? <p className="turno-meta turno-clamp-2">{prefill.headline}</p> : null}
          </div>
        </div>
        <OptionList legend="Modalidad" value={modality} onChange={setModality} options={MODALITIES.map((value) => ({ value, label: OPPORTUNITY_MODALITY_LABEL[value] }))} />
        <OptionList legend="Canal" value={channel} onChange={setChannel} options={CHANNELS.map((value) => ({ value, label: CHANNEL_LABEL[value] }))} />
        <div className="field">
          <label htmlFor={notesId}>
            Notas<span className="field-flag"> · opcional</span>
          </label>
          <textarea id={notesId} rows={3} value={notes} onChange={(event) => setNotes(event.target.value)} />
        </div>
        <ErrorRetry error={create.error} />
        <div className="turno-actions">
          <Button type="submit" variant="primary" block disabled={!modality} loading={create.isPending} loadingLabel="Guardando…">
            Guardar oportunidad
          </Button>
          <Button block onClick={onClose} disabled={create.isPending}>
            Cancelar
          </Button>
        </div>
      </form>
    </Modal>
  );
}

// The ⓘ of a KPI, a chart or a compact stat: what it measures (and its formula). On the phone it opens a bottom sheet,
// as the native app's InfoButton (movil/src/resultados/charts.tsx); on wider screens it unfolds in place, as before.
// The sheet is rendered in <body>: the cards it comes from may sit in a block faded while it refreshes (an opacity makes
// a stacking context), and a sheet inside it would fade too and slip under the tab bar.
import { useId, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { PHONE_LAYOUT, useMedia } from '../../lib/media';
import { IconInfo } from '../icons';
import { Modal } from './Modal';

export interface DefinitionProps {
  /** What it defines («Tasa de aceptación»): the button reads «Definición de …» and the sheet takes it as its title. */
  label: string;
  definition?: ReactNode;
  formula?: string | null;
  /** Extra class of the button (its margins in a card head). */
  className?: string;
}

/**
 * The ⓘ button and what it opens. `button` goes where the ⓘ sits; `panel` where the definition unfolds on wider screens
 * (on the phone it is the sheet, wherever it is placed). Both are null without a definition nor a formula.
 */
export function useDefinition({ label, definition, formula, className }: DefinitionProps): { button: ReactNode; panel: ReactNode } {
  const phone = useMedia(PHONE_LAYOUT);
  const [open, setOpen] = useState(false);
  const panelId = useId();
  if (!definition && !formula) return { button: null, panel: null };

  const body = (
    <>
      {typeof definition === 'string' ? <p>{definition}</p> : definition ? <div>{definition}</div> : null}
      {formula ? <p className="definition-formula">Fórmula: {formula}</p> : null}
    </>
  );
  const button = (
    <button
      type="button"
      className={['kpi-info', className ?? ''].filter(Boolean).join(' ')}
      aria-label={`Definición de ${label}`}
      aria-haspopup={phone ? 'dialog' : undefined}
      aria-expanded={phone ? undefined : open}
      aria-controls={!phone && open ? panelId : undefined}
      onClick={() => setOpen((value) => !value)}
      onKeyDown={(event) => {
        if (event.key === 'Escape') setOpen(false);
      }}
    >
      <IconInfo size={16} />
    </button>
  );
  let panel: ReactNode = null;
  if (open && phone) {
    panel = createPortal(
      <Modal title={label} onClose={() => setOpen(false)}>
        <div className="definition-sheet">{body}</div>
      </Modal>,
      document.body,
    );
  } else if (open) {
    panel = (
      <div id={panelId} className="kpi-definition">
        {body}
      </div>
    );
  }
  return { button, panel };
}

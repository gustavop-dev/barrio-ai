import { useId, type ReactNode } from 'react';
import { IconCerrar } from '../icons';
import { DialogSheet } from './DialogSheet';

export interface ModalProps {
  title: string;
  onClose: () => void;
  children: ReactNode;
  /** Action row, pinned under the body. */
  footer?: ReactNode;
  /** While true, Esc, the close button, the backdrop and the drag do nothing (a request is in flight). */
  busy?: boolean;
  /** id of the element that explains the consequence, for aria-describedby. */
  describedBy?: string;
}

/**
 * Accessible modal without <dialog>, so it behaves the same in every browser and in tests (DialogSheet): focus goes to
 * the first field (or button; on touch devices the panel, so the keyboard does not jump up), Tab stays inside, Esc and a
 * tap outside close it, and focus returns to where it was. A draggable bottom sheet on phones (the header drags it
 * down), a centred card from 640px.
 */
export function Modal({ title, onClose, children, footer, busy = false, describedBy }: ModalProps) {
  const titleId = useId();
  return (
    <DialogSheet
      labelledBy={titleId}
      describedBy={describedBy}
      onClose={onClose}
      suspended={busy}
      backdropClassName="backdrop"
      panelClassName="modal"
      initialFocus="field"
    >
      <div className="modal-head" data-sheet-grab>
        <h2 id={titleId} className="modal-title">
          {title}
        </h2>
        <button type="button" className="modalclose" aria-label="Cerrar" onClick={onClose} disabled={busy} data-skip-focus>
          <IconCerrar size={20} />
        </button>
      </div>
      <div className="modal-body">{children}</div>
      {footer ? <div className="modal-footer">{footer}</div> : null}
    </DialogSheet>
  );
}

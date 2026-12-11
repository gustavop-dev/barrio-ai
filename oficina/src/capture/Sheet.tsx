import type { ReactNode } from 'react';
import { DialogSheet } from '../components/ui/DialogSheet';

export interface SheetProps {
  /** Accessible name of the dialog («Captura para el equipo», «Foto»). */
  label: string;
  /** Esc, a tap outside and a drag down. */
  onClose: () => void;
  /** While true (a request in flight, or a confirmation open on top) Esc, the backdrop and the drag do nothing here. */
  suspended?: boolean;
  /** Asked before closing from outside (backdrop, Esc, drag): false keeps the sheet and calls onClose to ask first. */
  canClose?: () => boolean;
  className?: string;
  children: ReactNode;
}

/**
 * Bottom sheet (phone) or centred panel (from 640px) of Captura.dc.html and Galeria.dc.html, on the shared DialogSheet:
 * it slides up, the handle and the element marked `data-sheet-grab` (its header) drag it down, focus moves into it and
 * stays there, Esc and a tap outside close it, focus returns where it was, and the page behind does not scroll.
 */
export function Sheet({ label, onClose, suspended = false, canClose, className, children }: SheetProps) {
  return (
    <DialogSheet
      label={label}
      onClose={onClose}
      suspended={suspended}
      canClose={canClose}
      backdropClassName="sheet-backdrop"
      panelClassName={['sheet', className ?? ''].filter(Boolean).join(' ')}
    >
      {children}
    </DialogSheet>
  );
}

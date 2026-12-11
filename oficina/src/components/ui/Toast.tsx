import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, useSyncExternalStore, type ReactNode } from 'react';
import { isScrollLocked, subscribeScrollLock } from './scrollLock';

export interface ToastOptions {
  /** Shows «Deshacer»; the toast then stays 5 s (the reversible-action window of the spec). */
  undo?: () => unknown;
  /** Label of the undo button; «Deshacer» by default («Recuperar» for a discarded recording). */
  undoLabel?: string;
  /** Milliseconds; 5000 with undo, 4000 without. */
  duration?: number;
  tone?: 'default' | 'error';
}

interface ToastState extends ToastOptions {
  id: number;
  message: string;
}

export interface ToastApi {
  /** «Guardado», «Vetada», «Marcada como hecha»… One at a time: a new toast replaces the current one. */
  show: (message: string, options?: ToastOptions) => void;
  dismiss: () => void;
}

const NOOP: ToastApi = { show: () => {}, dismiss: () => {} };
const ToastContext = createContext<ToastApi>(NOOP);

export function useToast(): ToastApi {
  return useContext(ToastContext);
}

/**
 * Mount once near the root. The live region is always present so screen readers announce each toast.
 *
 * While a sheet or a modal is open the region carries `over-sheet`: on the phone the toast then goes to the top of the
 * screen, over the backdrop, instead of over the sheet's buttons at the bottom, where it would hide them and take their
 * taps (the app draws it above its sheet, in the sheet's window). On wider screens the modal is a centred card and the
 * toast stays where it is.
 */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<ToastState | null>(null);
  const nextId = useRef(1);
  const sheetOpen = useSyncExternalStore(subscribeScrollLock, isScrollLocked, () => false);

  const dismiss = useCallback(() => setToast(null), []);
  const show = useCallback((message: string, options: ToastOptions = {}) => {
    setToast({ id: nextId.current++, message, ...options });
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast((current) => (current?.id === toast.id ? null : current)), toast.duration ?? (toast.undo ? 5000 : 4000));
    return () => window.clearTimeout(timer);
  }, [toast]);

  const api = useMemo(() => ({ show, dismiss }), [show, dismiss]);

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div className={sheetOpen ? 'toast-region over-sheet' : 'toast-region'} role="status" aria-live="polite">
        {toast ? (
          <div key={toast.id} className={toast.tone === 'error' ? 'toast error' : 'toast'}>
            <span className="toast-message">{toast.message}</span>
            {toast.undo ? (
              <button
                type="button"
                className="toast-undo"
                onClick={() => {
                  const undo = toast.undo;
                  setToast(null);
                  undo?.();
                }}
              >
                {toast.undoLabel ?? 'Deshacer'}
              </button>
            ) : null}
          </div>
        ) : null}
      </div>
    </ToastContext.Provider>
  );
}

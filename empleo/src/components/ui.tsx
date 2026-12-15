import { useEffect, type ReactNode } from 'react';
import { ApiError } from '../api/client';
export function Loading({ label = 'Cargando…', full = false }: { label?: string; full?: boolean }) {
  return (
    <p role="status" className={full ? 'centered' : 'loading'}>
      {label}
    </p>
  );
}
export function ErrorNote({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  if (!error) return null;
  const message =
    error instanceof ApiError
      ? error.message
      : error instanceof TypeError
        ? 'No hay conexión. Revisa tu red e intenta de nuevo.'
        : error instanceof Error
          ? error.message
          : 'No se pudo completar. Intenta de nuevo.';
  return (
    <div className="error" role="alert">
      <p>{message}</p>
      {onRetry && <button onClick={onRetry}>Reintentar</button>}
    </div>
  );
}
export function Page({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) {
  useEffect(() => {
    document.title = `${title} · 02`;
  }, [title]);
  return (
    <>
      <header className="page-head">
        <p className="eyebrow">Tu búsqueda, paso a paso</p>
        <h1>{title}</h1>
        <p className="muted">{subtitle}</p>
      </header>
      {children}
    </>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return <p className="empty">{children}</p>;
}
export function QueryState({
  query,
}: {
  query: { isPending: boolean; isError: boolean; error: unknown; refetch: () => unknown };
}) {
  if (query.isPending) return <Loading />;
  return query.isError ? (
    <ErrorNote
      error={query.error}
      onRetry={() => {
        void query.refetch();
      }}
    />
  ) : null;
}

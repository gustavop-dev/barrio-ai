// A file to download from the profile proposal. In the app installed on the iPhone's home screen, `<a download>` opens
// the file in a viewer with no way back to the app; there the file goes through the share sheet instead (Guardar en
// Archivos, AirDrop, Mail…) when the browser can share files. Everywhere else it is a plain download link.
import { useEffect, useState, type MouseEvent, type ReactNode } from 'react';
import { isStandalone } from '../../lib/media';

type ShareNavigator = Navigator & { canShare?: (data: ShareData) => boolean; share?: (data: ShareData) => Promise<void> };

/** The browser can share files (Web Share with files: iOS 15+ Safari, Android Chrome). */
function canShareFiles(file?: File): boolean {
  const nav = navigator as ShareNavigator;
  if (typeof nav.share !== 'function' || typeof nav.canShare !== 'function') return false;
  try {
    return nav.canShare({ files: [file ?? new File([''], 'x.txt', { type: 'text/plain' })] });
  } catch {
    return false;
  }
}

/** Whether a download should go through the share sheet: only in the installed app, where `download` traps the user. */
function shareInstead(): boolean {
  return typeof window !== 'undefined' && isStandalone() && canShareFiles();
}

const EXTENSION: Record<string, string> = { 'image/png': 'png', 'image/jpeg': 'jpg', 'image/webp': 'webp', 'text/markdown': 'md' };

export interface DownloadLinkProps {
  href: string | null | undefined;
  /** The file's name without extension: the extension comes from its type. */
  name: string;
  /** The file's text when the page already has it (the Markdown document); otherwise it is fetched from `href`. */
  text?: string;
  /** The share sheet failed (not closed: failed). */
  onError?: (error: unknown) => void;
  children: ReactNode;
}

export function DownloadLink({ href, name, text, onError, children }: DownloadLinkProps) {
  const [fetched, setFetched] = useState<File | null>(null);

  // The share sheet must open in the tap itself (iOS drops a share that waits for the network), so in the installed
  // app the file is fetched ahead, while the proposal is open. Same URL as its preview: usually from the cache.
  useEffect(() => {
    if (text !== undefined || !href || !shareInstead()) return;
    let live = true;
    void fetch(href, { credentials: 'same-origin' })
      .then(async (response) => (response.ok ? { blob: await response.blob(), type: response.headers.get('content-type') ?? '' } : null))
      .then((got) => {
        if (!live || !got) return;
        const type = got.blob.type || got.type.split(';')[0]!.trim();
        setFetched(new File([got.blob], `${name}.${EXTENSION[type] ?? 'bin'}`, { type }));
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [href, name, text]);

  const onClick = (event: MouseEvent<HTMLAnchorElement>) => {
    if (!isStandalone()) return;
    const file = text !== undefined ? new File([text], `${name}.md`, { type: 'text/markdown' }) : fetched;
    if (!file || !canShareFiles(file)) return;
    event.preventDefault();
    const nav = navigator as ShareNavigator;
    // Closing the sheet without choosing (AbortError) is not a failure.
    nav.share!({ files: [file], title: file.name }).then(
      () => onError?.(null),
      (error: unknown) => {
        if (error instanceof DOMException && error.name === 'AbortError') return;
        onError?.(error);
      },
    );
  };

  return (
    <a href={href ?? undefined} download onClick={onClick}>
      {children}
    </a>
  );
}

// Which photo's sheet is open and whether the full-screen viewer is on top, as the native app's Fotos de perfil
// (movil/src/ajustes/FotosPerfil.tsx). Back from the viewer, the sheet follows the photo that was on screen, unless the
// open one has unsaved changes. Shared by Ajustes › Fotos de perfil and the Galería (desktop).
import { useCallback, useRef, useState } from 'react';
import type { PhotoOutput } from '../../api/capturas';

export function usePhotoBrowser(items: readonly PhotoOutput[]) {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  /** The photo as it was opened: the sheet keeps it if the list reloads without it. */
  const [snapshot, setSnapshot] = useState<PhotoOutput | null>(null);
  const [viewerAt, setViewerAt] = useState<number | null>(null);
  const viewed = useRef<number | null>(null);
  const dirty = useRef(false);

  const current = selectedId ? (items.find((photo) => photo.id === selectedId) ?? snapshot) : null;
  const inList = current ? items.findIndex((photo) => photo.id === current.id) : -1;
  /** What the viewer swipes through: the list, or just the open photo if the list no longer has it. */
  const viewerPhotos: readonly PhotoOutput[] = inList >= 0 ? items : current ? [current] : [];

  const open = useCallback((photo: PhotoOutput) => {
    setSnapshot(photo);
    setSelectedId(photo.id);
    dirty.current = false;
  }, []);

  const onViewed = useCallback((index: number) => {
    viewed.current = index;
  }, []);
  const onDirtyChange = useCallback((next: boolean) => {
    dirty.current = next;
  }, []);

  const close = useCallback(() => {
    setSelectedId(null);
    setSnapshot(null);
    dirty.current = false;
  }, []);

  const openViewer = () => {
    viewed.current = null;
    setViewerAt(inList >= 0 ? inList : 0);
  };

  const closeViewer = () => {
    const landed = viewed.current !== null ? viewerPhotos[viewed.current] : undefined;
    if (landed && !dirty.current && landed.id !== selectedId) open(landed);
    setViewerAt(null);
  };

  return {
    current,
    open,
    close,
    viewerAt,
    viewerPhotos,
    openViewer,
    closeViewer,
    onViewed,
    onDirtyChange,
  };
}

// Uploading photos from the file picker (or a drop), as the native app's (movil/src/fotos/upload.ts): only the accepted
// ones go, the rejected ones are named, they go ten per request with the progress of each request for the card
// (UploadProgress.tsx), and a toast says how it went. On a failure «Reintentar» sends only what did not get in (the
// requests that went through are not repeated) and «Descartar las que faltan» forgets them. Shared by the Galería
// (desktop) and Ajustes › Fotos de perfil.
import { useCallback, useEffect, useRef, useState } from 'react';
import { CAPTURE_LIMITS, isAcceptedPhoto, useUploadFotos, type PhotoCategory, type UploadProgress } from '../../api/capturas';
import { useToast } from '../../components/ui';
import { rejectedMessage, uploadedMessage } from './photo';

/** A photo of the upload under way, with a local preview for its thumbnail. */
export interface UploadingPhoto {
  id: string;
  file: File;
  /** An object URL, or null where the browser has none. */
  preview: string | null;
}

let nextId = 0;

function preview(file: File): string | null {
  return typeof URL.createObjectURL === 'function' ? URL.createObjectURL(file) : null;
}

function release(photos: readonly UploadingPhoto[]) {
  for (const photo of photos) if (photo.preview && typeof URL.revokeObjectURL === 'function') URL.revokeObjectURL(photo.preview);
}

export interface PhotoUpload {
  upload: ReturnType<typeof useUploadFotos>;
  /** «No se subió …: solo JPEG, PNG, WebP o HEIC de hasta 10 MB.» */
  rejected: string | null;
  send: (files: File[]) => void;
  /** The photos of the upload under way (or of the last one that failed, until it is dismissed). */
  photos: UploadingPhoto[];
  progress: UploadProgress | null;
  pending: boolean;
  error: unknown;
  retry: () => void;
  dismiss: () => void;
}

export function usePhotoUpload(category: PhotoCategory): PhotoUpload {
  const [progress, setProgress] = useState<UploadProgress | null>(null);
  const upload = useUploadFotos({ category, onProgress: setProgress });
  const toast = useToast();
  const [rejected, setRejected] = useState<string | null>(null);
  const [photos, setPhotos] = useState<UploadingPhoto[]>([]);
  /** Every preview still alive, so none outlives the page. */
  const alive = useRef<UploadingPhoto[]>([]);

  const show = useCallback((next: UploadingPhoto[]) => {
    release(alive.current.filter((photo) => !next.includes(photo)));
    alive.current = next;
    setPhotos(next);
  }, []);

  useEffect(() => () => release(alive.current), []);

  /** The category of the upload under way: a retry keeps it even if the Galería's selector changed since. */
  const [batchCategory, setBatchCategory] = useState<PhotoCategory>(category);

  const go = useCallback(
    (batch: UploadingPhoto[], selected: PhotoCategory) => {
      show(batch);
      setBatchCategory(selected);
      setProgress({ done: 0, sending: 0, total: batch.length });
      upload.mutate(
        { files: batch.map((photo) => photo.file), category: selected },
        {
          onSuccess: (created) => {
            toast.show(selected === 'perfil' ? 'Fotos subidas a Perfil.' : uploadedMessage(created.length || batch.length));
            show([]);
            setProgress(null);
          },
        },
      );
    },
    [upload, toast, show],
  );

  const send = (files: File[]) => {
    if (!files.length || upload.isPending) return;
    const ok = files.filter((file) => isAcceptedPhoto(file) && file.size <= CAPTURE_LIMITS.photoBytes);
    const bad = files.filter((file) => !ok.includes(file)).map((file) => file.name || 'una foto');
    setRejected(rejectedMessage(bad));
    if (!ok.length) return;
    go(
      ok.map((file) => ({ id: `subida-${(nextId += 1)}`, file, preview: preview(file) })),
      category,
    );
  };

  const retry = () => {
    if (upload.isPending) return;
    const left = photos.slice(progress?.done ?? 0);
    if (left.length) go(left, batchCategory);
  };

  const dismiss = () => {
    if (upload.isPending) return;
    upload.reset();
    show([]);
    setProgress(null);
  };

  return { upload, rejected, send, photos, progress, pending: upload.isPending, error: upload.error, retry, dismiss };
}

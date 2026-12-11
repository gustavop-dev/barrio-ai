// Uploading photos from the file picker (or a drop): only the accepted ones go, the rejected ones are named, and a
// toast says how it went. Shared by the Galería (desktop) and Ajustes › Fotos de perfil.
import { useState } from 'react';
import { CAPTURE_LIMITS, isAcceptedPhoto, useUploadFotos, type PhotoCategory } from '../../api/capturas';
import { useToast } from '../../components/ui';
import { rejectedMessage, uploadedMessage } from './photo';

export function usePhotoUpload(category: PhotoCategory) {
  const upload = useUploadFotos({ category });
  const toast = useToast();
  const [rejected, setRejected] = useState<string | null>(null);

  const send = (files: File[]) => {
    if (!files.length) return;
    const ok = files.filter((file) => isAcceptedPhoto(file) && file.size <= CAPTURE_LIMITS.photoBytes);
    const bad = files.filter((file) => !ok.includes(file)).map((file) => file.name || 'una foto');
    setRejected(rejectedMessage(bad));
    if (!ok.length) return;
    upload.mutate(ok, {
      onSuccess: (created) => {
        toast.show(category === 'perfil' ? 'Fotos subidas a Perfil.' : uploadedMessage(created.length || ok.length));
      },
    });
  };

  return { upload, rejected, send };
}

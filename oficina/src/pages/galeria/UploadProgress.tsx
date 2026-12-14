// The upload under way, as the native app's UploadProgressCard: «Subiendo 10 de 23 fotos…», a bar that moves as each
// request of up to ten photos gets in, and a thumbnail per photo marked as waiting, on its way or uploaded. On a
// failure, «Reintentar» sends only what did not get in, and a 413 says why.
import { ApiError } from '../../api/client';
import { IconCheck } from '../../components/icons';
import { Button, Card, ErrorRetry } from '../../components/ui';
import { photoState, UPLOAD_STATE_LABEL, UPLOAD_TOO_BIG, uploadTitle } from './photo';
import type { PhotoUpload } from './usePhotoUpload';

export function UploadProgress({ upload }: { upload: PhotoUpload }) {
  const { photos, progress, pending, error } = upload;
  const total = progress?.total ?? photos.length;
  const done = progress?.done ?? 0;
  const sending = pending ? (progress?.sending ?? 0) : 0;
  const fraction = total > 0 ? done / total : 0;
  const title = uploadTitle(total, done, sending, pending);

  return (
    <Card compact className="gal-progress">
      <p className="t-detalle" aria-live="polite">
        {title}
      </p>
      <div className="gal-progress-bar" role="progressbar" aria-label="Subida de fotos" aria-valuemin={0} aria-valuemax={total} aria-valuenow={done} aria-valuetext={title}>
        <span className="gal-progress-fill" style={{ width: `${fraction * 100}%` }} />
      </div>
      <ul className="gal-progress-thumbs" aria-label="Fotos de la subida">
        {photos.map((photo, index) => {
          const state = photoState(index, done, sending);
          return (
            <li key={photo.id} className={`gal-progress-thumb ${state}`} aria-label={`Foto ${index + 1}, ${UPLOAD_STATE_LABEL[state]}`}>
              {photo.preview ? <img src={photo.preview} alt="" /> : null}
              {state === 'subiendo' ? <span className="gal-progress-spin" aria-hidden="true" /> : null}
              {state === 'subida' ? (
                <span className="gal-progress-done" aria-hidden="true">
                  <IconCheck size={12} />
                </span>
              ) : null}
            </li>
          );
        })}
      </ul>
      {error && !pending ? (
        <>
          {/* A 413 says why, as the capture sheet does (backlog #27): one from the proxy carries no readable detail. */}
          {error instanceof ApiError && error.status === 413 ? (
            <ErrorRetry error={error} title="Hay fotos demasiado grandes" message={UPLOAD_TOO_BIG} onRetry={upload.retry} />
          ) : (
            <ErrorRetry error={error} title="No se pudieron subir todas las fotos" onRetry={upload.retry} />
          )}
          <Button size="small" variant="ghost" quiet onClick={upload.dismiss}>
            Descartar las que faltan
          </Button>
        </>
      ) : null}
    </Card>
  );
}

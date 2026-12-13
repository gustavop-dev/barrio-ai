// Ajustes › Fotos de perfil, as the native app's section (movil/src/ajustes/FotosPerfil.tsx). On a phone the Galería
// is gone (Gustavo, 12/11/2026: «nunca la uso, solo existe ahí para las fotos de perfil»): his post photos arrive with
// the capture button, and the profile photos live here. They are the photos Perfil works from for his portraits and
// banner (roles 01 Pose y sonrisa, 02 Cuerpo del banner, 03 Identidad y gafas) and are never used in posts. A tap opens
// the photo's sheet (role, permission, instructions for Perfil, remove) and, from its image, the full-screen viewer;
// «Subir fotos de perfil» adds more, with the upload's progress under it.
import type { ChangeEvent } from 'react';
import { sameOrigin, useGaleria, type PhotoOutput } from '../../api/capturas';
import { IconGaleria } from '../../components/icons';
import { Button, ErrorRetry, Section, Skeleton } from '../../components/ui';
import { photoName, profilePhotosByRole, profileRoleLabel } from '../galeria/photo';
import { PhotoSheet } from '../galeria/PhotoSheet';
import { PhotoViewer } from '../galeria/PhotoViewer';
import { UploadProgress } from '../galeria/UploadProgress';
import { usePhotoBrowser } from '../galeria/usePhotoBrowser';
import { usePhotoUpload } from '../galeria/usePhotoUpload';
import '../../capture/capture.css';
import '../galeria/galeria.css';

function Tile({ photo, onOpen }: { photo: PhotoOutput; onOpen: () => void }) {
  const src = sameOrigin(photo.url);
  const role = profileRoleLabel(photo);
  return (
    <li>
      <button type="button" className="gal-tile" onClick={onOpen} aria-label={`${role}. ${photoName(photo)}`}>
        {src ? <img src={src} alt="" loading="lazy" /> : null}
        <span className="aj-foto-role" aria-hidden="true">
          {role}
        </span>
      </button>
    </li>
  );
}

export function FotosPerfilSection() {
  const fotos = useGaleria('perfil');
  const upload = usePhotoUpload('perfil');
  const items = profilePhotosByRole(fotos.items);
  const browser = usePhotoBrowser(items);
  const { current } = browser;

  const onPick = (event: ChangeEvent<HTMLInputElement>) => {
    upload.send(Array.from(event.target.files ?? []));
    event.target.value = '';
  };

  return (
    <Section label="Fotos de perfil" id="fotos" intro="Las fotos con las que Perfil prepara tus retratos y el banner. Nunca se usan en posts.">
      {fotos.isPending ? <Skeleton variant="line" count={2} label="Cargando las fotos de perfil…" /> : null}
      <ErrorRetry error={fotos.error} onRetry={() => void fotos.refetch()} />
      {fotos.isSuccess && !items.length ? (
        <p className="t-detalle text-suave">Todavía no hay fotos de perfil. Sube una pose con sonrisa, una de cuerpo para el banner y una de identidad.</p>
      ) : null}
      {items.length ? (
        <ul className="gal-grid aj-fotos" aria-label="Fotos de perfil">
          {items.map((photo) => (
            <Tile key={photo.id} photo={photo} onOpen={() => browser.open(photo)} />
          ))}
        </ul>
      ) : null}
      {fotos.hasNextPage ? (
        <Button variant="secondary" block loading={fotos.isFetchingNextPage} loadingLabel="Cargando…" onClick={() => void fotos.fetchNextPage()}>
          Ver más fotos
        </Button>
      ) : null}
      <label className={upload.pending ? 'gal-upload busy' : 'gal-upload'}>
        <IconGaleria size={22} />
        {upload.pending ? 'Subiendo…' : 'Subir fotos de perfil'}
        <input type="file" accept="image/*" multiple onChange={onPick} disabled={upload.pending} className="cap-file" />
      </label>
      {upload.rejected ? <p className="field-error">{upload.rejected}</p> : null}
      {upload.photos.length ? <UploadProgress upload={upload} /> : null}
      {current ? (
        <PhotoSheet
          key={current.id}
          photo={current}
          variant="perfil"
          onClose={browser.close}
          onOpenViewer={browser.openViewer}
          onDirtyChange={browser.onDirtyChange}
          covered={browser.viewerAt !== null}
        />
      ) : null}
      {browser.viewerAt !== null && browser.viewerPhotos.length ? (
        <PhotoViewer photos={browser.viewerPhotos} index={browser.viewerAt} onIndex={browser.onViewed} onClose={browser.closeViewer} />
      ) : null}
    </Section>
  );
}

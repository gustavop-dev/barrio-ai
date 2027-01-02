// The sheet of one photo (Galeria.dc.html): the big image (tap it for the full-screen viewer), its state, where it was
// used, the note, «Edición con IA», Guardar (only what changed is PATCHed) and «Quitar …» (with confirmation).
import { useEffect, useId, useState } from 'react';
import { sameOrigin, useDeleteFoto, useUpdateFoto, type PhotoOutput, type PhotoPatch, type PhotoCategory, type ProfileRole } from '../../api/capturas';
import { Sheet } from '../../capture/Sheet';
import { IconCerrar } from '../../components/icons';
import { Badge, Button, ConfirmModal, ErrorRetry, FilterChip, Note, useToast } from '../../components/ui';
import { AIEditControl } from '../../components/ui/AIEditControl';
import { inUseWarning, photoDescription, photoName, photoPatch, photoTone, PROFILE_CONSENT, PROFILE_ROLES, profilePhotoPatch } from './photo';

export interface PhotoSheetProps {
  photo: PhotoOutput;
  onClose: () => void;
  /**
   * `perfil`: opened from Ajustes › Fotos de perfil, as the native app's sheet: no category to change, the permission
   * and the role as chips, «Quitar la foto» instead of «Quitar de la galería» (there is no galería on the phone). The
   * desktop Galería keeps its category selector, checkbox and select.
   */
  variant?: 'galeria' | 'perfil';
  /** Tapping the image opens the full-screen viewer on this photo. */
  onOpenViewer?: () => void;
  /** Unsaved changes: the viewer then keeps this photo when it closes. */
  onDirtyChange?: (dirty: boolean) => void;
  /** The viewer is on top: Esc, the backdrop and the drag leave the sheet alone meanwhile. */
  covered?: boolean;
}

function changes(photo: PhotoOutput, note: string, aiEdit: PhotoOutput['ai_edit'], category: PhotoCategory, profileEdit: boolean, role: ProfileRole): PhotoPatch {
  return { ...photoPatch(photo, note, aiEdit), ...profilePhotoPatch(photo, category, profileEdit, role) };
}

export function PhotoSheet({ photo, onClose, variant = 'galeria', onOpenViewer, onDirtyChange, covered = false }: PhotoSheetProps) {
  const profileOnly = variant === 'perfil';
  const toast = useToast();
  const update = useUpdateFoto();
  const remove = useDeleteFoto();
  const noteId = useId();
  const roleId = useId();
  const [category, setCategory] = useState<PhotoCategory>(photo.category ?? 'posts');
  const [profileEdit, setProfileEdit] = useState(photo.profile_edit ?? false);
  const [role, setRole] = useState<ProfileRole>(photo.profile_role ?? '');
  const [note, setNote] = useState(photo.note ?? '');
  const [aiEdit, setAiEdit] = useState(photo.ai_edit);
  const [confirming, setConfirming] = useState(false);
  // The photo the fields started from. When a fresher copy arrives (the list reloaded) and nothing was touched, the
  // fields follow it instead of keeping the old values (as the native app's sheet).
  const [base, setBase] = useState(photo);
  if (base !== photo) {
    const untouched = Object.keys(changes(base, note, aiEdit, category, profileEdit, role)).length === 0;
    setBase(photo);
    if (untouched) {
      setNote(photo.note ?? '');
      setAiEdit(photo.ai_edit);
      setCategory(photo.category ?? 'posts');
      setProfileEdit(photo.profile_edit ?? false);
      setRole(photo.profile_role ?? '');
    }
  }
  const src = sameOrigin(photo.url);
  const warning = inUseWarning(photo);
  const patch = changes(photo, note, aiEdit, category, profileEdit, role);
  const dirty = Object.keys(patch).length > 0;

  useEffect(() => {
    onDirtyChange?.(dirty);
  }, [dirty, onDirtyChange]);

  const save = () => {
    if (!dirty || update.isPending) return;
    update.mutate(
      { photoId: photo.id, patch },
      {
        onSuccess: () => {
          toast.show('Foto guardada.');
          onClose();
        },
      },
    );
  };

  const confirmRemove = () => {
    if (remove.isPending) return;
    remove.mutate(photo.id, {
      onSuccess: () => {
        setConfirming(false);
        toast.show(profileOnly ? 'Foto quitada.' : 'Foto quitada de la galería.');
        onClose();
      },
    });
  };

  // What the team saw in the photo, read-only and only in the Galería (the phone's Perfil sheet stays as it was).
  const seen = profileOnly ? null : photoDescription(photo);
  const alt = photo.note ? `Foto: ${photo.note}` : profileOnly ? 'Foto' : 'Foto de la galería';

  return (
    <>
      <Sheet label="Foto" onClose={onClose} suspended={confirming || update.isPending || covered} className="gal-sheet">
        <div className="gal-sheet-head" data-sheet-grab>
          <p className="section-label">Foto</p>
          <button type="button" className="gal-close" aria-label="Cerrar" onClick={onClose} disabled={update.isPending}>
            <IconCerrar size={22} />
          </button>
        </div>
        {onOpenViewer ? (
          <button type="button" className="gal-big gal-big-open" onClick={onOpenViewer} aria-label={`${alt}. Ver a pantalla completa`} aria-haspopup="dialog">
            {src ? <img src={src} alt="" /> : null}
          </button>
        ) : (
          <div className="gal-big">{src ? <img src={src} alt={alt} /> : null}</div>
        )}
        <div className="gal-state">
          <Badge tone={photoTone(photo.tone)}>{photo.label}</Badge>
          <span className="t-detalle text-suave">{photo.used_in?.text || 'Todavía sin usar'}</span>
        </div>
        {seen ? (
          <section className="gal-seen" aria-label="Lo que ve el equipo">
            <p className="section-label">Lo que ve el equipo</p>
            {seen.pending ? (
              <p className="t-detalle text-suave">Pendiente de describir. El equipo la mira en su próxima ronda.</p>
            ) : (
              <>
                <p className="t-detalle">{seen.text}</p>
                {seen.angles.length ? (
                  <ul className="gal-seen-angles t-detalle text-suave" aria-label="Ángulos posibles">
                    {seen.angles.map((angle) => (
                      <li key={angle}>{angle}</li>
                    ))}
                  </ul>
                ) : null}
              </>
            )}
          </section>
        ) : null}
        <form
          className="gal-form"
          onSubmit={(event) => {
            event.preventDefault();
            save();
          }}
        >
          {profileOnly ? (
            category === 'perfil' ? (
              <>
                <Note tone="info" role={null}>
                  {PROFILE_CONSENT}
                </Note>
                <div className="gal-chips">
                  <FilterChip pressed={profileEdit} onClick={() => setProfileEdit(!profileEdit)}>
                    Autorizar edición para Perfil
                  </FilterChip>
                </div>
                <div className="gal-chips" role="group" aria-labelledby={roleId}>
                  <p id={roleId} className="t-detalle gal-chips-label">
                    Función de referencia
                  </p>
                  {PROFILE_ROLES.map((item) => (
                    <FilterChip key={item.value} pressed={role === item.value} onClick={() => setRole(item.value)}>
                      {item.label}
                    </FilterChip>
                  ))}
                </div>
              </>
            ) : null
          ) : (
            <div className="field">
              <label>
                Categoría
                <select
                  aria-label="Categoría"
                  value={category}
                  onChange={(e) => {
                    const next = e.target.value as PhotoCategory;
                    setCategory(next);
                    setProfileEdit(next === 'perfil');
                  }}
                >
                  <option value="posts">Posts</option>
                  <option value="perfil">Perfil</option>
                </select>
              </label>
              {category === 'perfil' ? (
                <>
                  <p>{PROFILE_CONSENT}</p>
                  <label>
                    <input type="checkbox" checked={profileEdit} onChange={(e) => setProfileEdit(e.target.checked)} />
                    Autorizar edición para Perfil
                  </label>
                  <label>
                    Función de referencia
                    <select aria-label="Función de referencia" value={role} onChange={(e) => setRole(e.target.value as ProfileRole)}>
                      {PROFILE_ROLES.map((item) => (
                        <option key={item.value} value={item.value}>
                          {item.label}
                        </option>
                      ))}
                    </select>
                  </label>
                </>
              ) : null}
            </div>
          )}
          <div className="field">
            <label htmlFor={noteId}>{category === 'perfil' ? 'Instrucciones para Perfil' : 'Nota para el equipo (opcional)'}</label>
            <textarea
              id={noteId}
              rows={3}
              value={note}
              readOnly={update.isPending}
              placeholder="Por ejemplo: recórtala para que no se lean nombres de clientes."
              onChange={(event) => setNote(event.target.value)}
            />
          </div>
          <AIEditControl value={aiEdit} onChange={setAiEdit} disabled={update.isPending} testID="photo-ai" />
          <ErrorRetry error={update.error} />
          <Button type="submit" variant="primary" block disabled={!dirty} loading={update.isPending} loadingLabel="Guardando…">
            Guardar
          </Button>
          <Button
            variant="ghost"
            block
            className="gal-remove"
            aria-label={profileOnly ? `Quitar la foto: ${photoName(photo)}` : undefined}
            onClick={() => {
              remove.reset();
              setConfirming(true);
            }}
          >
            {profileOnly ? 'Quitar la foto' : 'Quitar de la galería'}
          </Button>
        </form>
      </Sheet>
      {confirming ? (
        <ConfirmModal
          title={profileOnly ? '¿Quitar esta foto?' : '¿Quitar esta foto de la galería?'}
          tone="danger"
          confirmLabel="Quitar la foto"
          busyLabel="Quitando…"
          busy={remove.isPending}
          error={remove.error}
          onConfirm={confirmRemove}
          onClose={() => setConfirming(false)}
        >
          <p>Se borran la foto y su archivo; el equipo ya no podrá usarla.</p>
          {warning ? <p>{warning}</p> : null}
        </ConfirmModal>
      ) : null}
    </>
  );
}

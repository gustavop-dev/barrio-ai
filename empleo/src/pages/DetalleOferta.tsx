// El detalle de una oferta, guardado en 02: lo que pedía y ofrecía, para repasarlo antes de aplicar o de una entrevista
// aunque la empresa ya haya cerrado la publicación.
import { ExternalLink, Modal } from '../../../oficina/src/components/ui';
export function DetalleOferta({ empresa, cargo, lugar, salario, descripcion, enlace, onClose }: { empresa: string; cargo: string; lugar: string; salario: string; descripcion: string; enlace: string; onClose: () => void }) {
  return (
    <Modal title={`${cargo} · ${empresa}`} onClose={onClose} footer={<ExternalLink href={enlace}>Abrir la oferta original</ExternalLink>}>
      <p className="t-detalle text-suave">{[lugar, salario].filter(Boolean).join(' · ') || 'Sin lugar ni salario publicados'}</p>
      <p className="sg-detalle">{descripcion || 'El equipo no alcanzó a guardar el texto de esta oferta. Ábrela con el enlace de abajo.'}</p>
    </Modal>
  );
}

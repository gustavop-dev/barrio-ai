// Por aplicar: la hoja de lo que el equipo encontró y el miembro postula por su cuenta. Una tarjeta por oferta con su
// enlace y su detalle, solo para leer: marcarla como aplicada o descartarla se hace por el conector MCP
// (docs/empleo-mcp.md), sin controles aquí (decisión del miembro, 19/12/2026).
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Button, ButtonLink, ErrorRetry, isHttps, Page, Skeleton } from '../../../oficina/src/components/ui';
import { DetalleOferta } from './DetalleOferta';
import { empleoApi, type Oferta } from '../api/empleo';
import { empleoKeys } from '../api/hooks';
import { getProcesos, type Proceso } from '../api/seguimiento';
import { canales, elegibilidades, motivo } from '../logic/empleo';
import { useNow } from '../logic/useNow';
/** Cuántas postulaciones al día se propone el miembro. */
export const META_DIARIA = 10;
const dia = (value: string | null) =>
  value && Number.isFinite(Date.parse(value)) ? new Intl.DateTimeFormat('es-CO', { day: 'numeric', month: 'short' }).format(new Date(value)) : '—';
/** Lo que falta por aplicar, lo más reciente arriba: una oferta nueva tiene menos candidatos por delante. */
export function porAplicar(ofertas: Oferta[]): Oferta[] {
  const peso = (o: Oferta) => (o.elegibilidad === 'apta' ? 0 : 1);
  const visto = (o: Oferta) => Date.parse(o.visto_el ?? '') || 0;
  return ofertas
    .filter((o) => (o.estado === 'nueva' || o.estado === 'guardada') && (o.elegibilidad === 'apta' || o.elegibilidad === 'dudosa'))
    .sort((a, b) => visto(b) - visto(a) || peso(a) - peso(b));
}
/** Las que el miembro ya envió hoy, en su hora local. */
export function hechasHoy(procesos: Pick<Proceso, 'enviada_el'>[], now: number): number {
  const hoy = new Date(now).toDateString();
  return procesos.filter((p) => p.enviada_el && new Date(p.enviada_el).toDateString() === hoy).length;
}
/** El enlace por el que se aplica: el del sitio de la empresa si lo hay, si no el de LinkedIn. */
export const enlaceDe = (o: Pick<Oferta, 'enlace' | 'enlace_postulacion'>) => o.enlace_postulacion || o.enlace;
export function PorAplicar() {
  const now = useNow();
  const ofertas = useQuery({ queryKey: [...empleoKeys.ofertas, 'por-aplicar'], queryFn: () => empleoApi.ofertas() });
  const procesos = useQuery({ queryKey: [...empleoKeys.all, 'seguimiento'], queryFn: () => getProcesos() });
  const filas = porAplicar(ofertas.data ?? []);
  const [abierta, setAbierta] = useState<Oferta | null>(null);
  const hoy = hechasHoy(procesos.data ?? [], now);
  return (
    <Page title="Por aplicar" subtitle={ofertas.data ? `${filas.length} por aplicar · ${hoy} de ${META_DIARIA} hoy` : undefined} width="full">
      {ofertas.isPending ? <Skeleton variant="row" count={4} label="Cargando ofertas" /> : null}
      <ErrorRetry error={ofertas.isError && !ofertas.data ? ofertas.error : null} onRetry={() => void ofertas.refetch()} />
      {ofertas.data && !filas.length ? (
        <p className="t-detalle text-suave">No hay ofertas por aplicar. El equipo busca cada mañana; las que encajen aparecen aquí con su enlace.</p>
      ) : null}
      {filas.length ? (
        <ul className="pa-lista" aria-label="Ofertas por aplicar">
          {filas.map((o) => (
            <li key={o.id} className="pa-oferta" data-encaje={o.elegibilidad}>
              <div className="pa-texto">
                <p className="pa-empresa">
                  <span>{o.empresa || 'Sin empresa'}</span>
                  <span className="pa-fecha">{dia(o.visto_el)}</span>
                </p>
                <p className="pa-cargo">{[o.titulo, o.lugar].filter(Boolean).join(' · ')}</p>
                <p className="pa-datos" title={o.motivos.map(motivo).join(' · ')}>
                  {[elegibilidades[o.elegibilidad], o.postulacion === 'linkedin' ? 'Solicitud sencilla' : o.plataforma || canales[o.postulacion], o.salario].filter(Boolean).join(' · ')}
                </p>
              </div>
              <div className="pa-acciones">
                {/* El enlace viene de fuera: solo https, como ExternalLink. */}
                {isHttps(enlaceDe(o)) ? (
                  <ButtonLink href={enlaceDe(o)} target="_blank" rel="noopener noreferrer" variant="primary" size="small" aria-label={`Abrir la oferta de ${o.empresa}`}>
                    Abrir oferta
                  </ButtonLink>
                ) : null}
                <Button variant="ghost" size="small" aria-label={`Ver el detalle de ${o.empresa}`} onClick={() => setAbierta(o)}>
                  Detalle
                </Button>
              </div>
            </li>
          ))}
        </ul>
      ) : null}
      {abierta ? (
        <DetalleOferta empresa={abierta.empresa} cargo={abierta.titulo} lugar={abierta.lugar} salario={abierta.salario} descripcion={abierta.descripcion} enlace={enlaceDe(abierta)} onClose={() => setAbierta(null)} />
      ) : null}
    </Page>
  );
}

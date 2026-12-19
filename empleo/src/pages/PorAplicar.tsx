// Por aplicar: la hoja de lo que el equipo encontró y el miembro postula por su cuenta. Una fila por oferta con su
// enlace; al marcar «Ya apliqué» la fila pasa a Seguimiento como un proceso enviado. El equipo solo busca y clasifica.
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { ErrorRetry, ExternalLink, Page, Skeleton, useToast } from '../../../oficina/src/components/ui';
import { DetalleOferta } from './DetalleOferta';
import { copyText } from '../../../oficina/src/components/ui/copy';
import { errorMessage } from '../../../oficina/src/components/ui/ErrorRetry';
import { empleoApi, type DecisionOferta, type Oferta } from '../api/empleo';
import { empleoKeys, useEmpleoMutation } from '../api/hooks';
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
const COLUMNAS = ['Empresa y cargo', 'Ya apliqué', 'Encaje', 'Dónde se aplica', 'Salario', 'Vista', ''];
export function PorAplicar() {
  const now = useNow();
  const toast = useToast();
  const ofertas = useQuery({ queryKey: [...empleoKeys.ofertas, 'por-aplicar'], queryFn: () => empleoApi.ofertas() });
  const procesos = useQuery({ queryKey: [...empleoKeys.all, 'seguimiento'], queryFn: () => getProcesos() });
  const decidir = useEmpleoMutation(({ id, decision }: { id: string; decision: DecisionOferta }) => empleoApi.decidirOferta(id, decision));
  const filas = porAplicar(ofertas.data ?? []);
  const [abierta, setAbierta] = useState<Oferta | null>(null);
  // Las filas elegidas para copiar sus enlaces de una vez (uno por línea). Solo cuentan las que siguen en la hoja.
  const [seleccion, setSeleccion] = useState<ReadonlySet<string>>(new Set());
  const elegidas = filas.filter((o) => seleccion.has(o.id));
  const alternar = (id: string) =>
    setSeleccion((antes) => {
      const next = new Set(antes);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  const copiar = async (ofertas: Oferta[]) => {
    const ok = await copyText(ofertas.map(enlaceDe).join('\n'));
    toast.show(ok ? (ofertas.length === 1 ? 'Enlace copiado' : `${ofertas.length} enlaces copiados`) : 'No se pudo copiar', ok ? undefined : { tone: 'error' });
  };
  const hoy = hechasHoy(procesos.data ?? [], now);
  const marcar = (oferta: Oferta, decision: DecisionOferta) =>
    decidir.mutate(
      { id: oferta.id, decision },
      {
        onSuccess: () => toast.show(decision === 'postulada' ? 'Marcada: ya está en Seguimiento' : 'Descartada'),
        onError: (error) => toast.show(`No se guardó: ${errorMessage(error)}`, { tone: 'error' }),
      },
    );
  const ocupada = (oferta: Oferta) => decidir.isPending && decidir.variables?.id === oferta.id;
  return (
    <Page title="Por aplicar" subtitle={ofertas.data ? `${filas.length} por aplicar · ${hoy} de ${META_DIARIA} hoy` : undefined} width="full">
      {ofertas.isPending ? <Skeleton variant="row" count={4} label="Cargando ofertas" /> : null}
      <ErrorRetry error={ofertas.isError && !ofertas.data ? ofertas.error : null} onRetry={() => void ofertas.refetch()} />
      {ofertas.data && !filas.length ? (
        <p className="t-detalle text-suave">No hay ofertas por aplicar. El equipo busca cada mañana; las que encajen aparecen aquí con su enlace.</p>
      ) : null}
      {filas.length ? (
        <div className="sg-etapas" role="group" aria-label="Copiar enlaces">
          <button type="button" className="sg-sort" onClick={() => setSeleccion(elegidas.length === filas.length ? new Set() : new Set(filas.map((o) => o.id)))}>
            {elegidas.length === filas.length ? 'Quitar selección' : 'Seleccionar todas'}
          </button>
          <button type="button" className="sg-sort" disabled={!elegidas.length} onClick={() => void copiar(elegidas)}>
            {elegidas.length ? `Copiar ${elegidas.length} ${elegidas.length === 1 ? 'enlace' : 'enlaces'}` : 'Selecciona filas para copiar sus enlaces'}
          </button>
        </div>
      ) : null}
      {filas.length ? (
        <div className="sg-wrap" role="region" aria-label="Hoja de ofertas por aplicar" tabIndex={0}>
          <table className="sg">
            <thead>
              <tr>
                {COLUMNAS.map((label, index) => (
                  <th key={label || index} scope="col">
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {filas.map((o) => (
                <tr key={o.id} data-encaje={o.elegibilidad}>
                  <th scope="row">
                    <span className="sg-top">
                      <input type="checkbox" className="pa-pick" checked={seleccion.has(o.id)} aria-label={`Seleccionar ${o.empresa}`} onChange={() => alternar(o.id)} />
                      <span className="sg-company">{o.empresa || 'Sin empresa'}</span>
                      <ExternalLink href={enlaceDe(o)} className="sg-link">
                        Abrir oferta
                      </ExternalLink>
                      <button type="button" className="sg-sort" aria-label={`Copiar el enlace de ${o.empresa}`} onClick={() => void copiar([o])}>
                        Copiar enlace
                      </button>
                      <button type="button" className="sg-sort" aria-label={`Ver el detalle de ${o.empresa}`} onClick={() => setAbierta(o)}>
                        Detalle
                      </button>
                    </span>
                    <span className="sg-role" title={[o.titulo, o.lugar].filter(Boolean).join(' · ')}>
                      {o.titulo}
                      {o.lugar ? <span className="sg-place"> · {o.lugar}</span> : null}
                    </span>
                  </th>
                  <td className="sg-read">
                    <label className="pa-check">
                      <input type="checkbox" checked={false} disabled={ocupada(o)} aria-label={`Ya apliqué a ${o.empresa}`} onChange={() => marcar(o, 'postulada')} />
                      <span>Ya apliqué</span>
                    </label>
                  </td>
                  <td className="sg-read" title={o.motivos.map(motivo).join(' · ')}>
                    {elegibilidades[o.elegibilidad]}
                  </td>
                  <td className="sg-read">{o.postulacion === 'linkedin' ? 'Solicitud sencilla' : o.plataforma || canales[o.postulacion]}</td>
                  <td className="sg-read">{o.salario || '—'}</td>
                  <td className="sg-read">{dia(o.visto_el)}</td>
                  <td className="sg-read">
                    <button type="button" className="sg-sort" disabled={ocupada(o)} aria-label={`Descartar ${o.empresa}`} onClick={() => marcar(o, 'descartar')}>
                      Descartar
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {abierta ? (
        <DetalleOferta empresa={abierta.empresa} cargo={abierta.titulo} lugar={abierta.lugar} salario={abierta.salario} descripcion={abierta.descripcion} enlace={enlaceDe(abierta)} onClose={() => setAbierta(null)} />
      ) : null}
    </Page>
  );
}

// Seguimiento: la hoja de cálculo de la búsqueda. Una fila por proceso que ya salió y columnas con lo que se va sabiendo:
// etapa, salario publicado y conversado, entrevistas, próximo paso y notas. Las celdas claras se escriben ahí mismo y se
// guardan al salir de ellas, como en una hoja de cálculo.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type KeyboardEvent } from 'react';
import { ErrorRetry, ExternalLink, Page, Skeleton, useToast } from '../../../oficina/src/components/ui';
import { errorMessage } from '../../../oficina/src/components/ui/ErrorRetry';
import { empleoKeys } from '../api/hooks';
import { ETAPAS, ETAPA_LABEL, etapaDe, etapasPropias, getProcesos, guardarSeguimiento, ordenar, type Cambio, type Etapa, type Nota, type Orden, type Proceso } from '../api/seguimiento';
import { DetalleOferta } from './DetalleOferta';
import { useNow } from '../logic/useNow';
const KEY = [...empleoKeys.all, 'seguimiento'] as const;
const dia = (value: string | null) =>
  value && Number.isFinite(Date.parse(value)) ? new Intl.DateTimeFormat('es-CO', { day: 'numeric', month: 'short' }).format(new Date(value)) : '—';
/** «5 procesos · 1 oferta · 1 en entrevistas». */
export function resumenProcesos(procesos: Proceso[]): string | undefined {
  if (!procesos.length) return undefined;
  const count = (etapa: Etapa) => procesos.filter((p) => p.etapa === etapa).length;
  return [
    `${procesos.length} ${procesos.length === 1 ? 'proceso' : 'procesos'}`,
    count('oferta') ? `${count('oferta')} ${count('oferta') === 1 ? 'oferta' : 'ofertas'}` : '',
    count('entrevista') ? `${count('entrevista')} en entrevistas` : '',
  ]
    .filter(Boolean)
    .join(' · ');
}
/**
 * Una celda que se escribe: guarda al salir o con Intro, y Esc deja lo que había. No guarda estado propio: lo escrito vive
 * en el campo y `key` lo reinicia cuando cambia el valor guardado o, con `rev`, cuando el servidor rechaza lo escrito.
 */
function Celda({ value, label, wide, rev, onSave }: { value: string; label: string; wide?: boolean; rev: number; onSave: (next: string) => void }) {
  const onKey = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Escape') event.currentTarget.value = value;
    if (event.key === 'Enter' || event.key === 'Escape') event.currentTarget.blur();
  };
  return (
    <input
      key={`${rev}:${value}`}
      className={wide ? 'sg-input wide' : 'sg-input'}
      aria-label={label}
      placeholder="Anotar"
      defaultValue={value}
      maxLength={wide ? 4000 : 200}
      onBlur={(event) => {
        const next = event.currentTarget.value.trim();
        if (next !== value) onSave(next);
      }}
      onKeyDown={onKey}
    />
  );
}
const NUEVA = '__nueva__';
const PROPIA = 'propia:';
const COLUMNAS: { label: string; orden?: Orden }[] = [
  { label: 'Empresa y cargo', orden: 'empresa' },
  { label: 'Etapa', orden: 'etapa' },
  { label: 'Salario publicado' },
  { label: 'Salario conversado' },
  { label: 'Entrevistas' },
  { label: 'Próximo paso' },
  { label: 'Notas' },
  { label: 'Enviada', orden: 'enviada' },
];
export function Seguimiento() {
  const now = useNow();
  const client = useQueryClient();
  const toast = useToast();
  const [orden, setOrden] = useState<Orden>('etapa');
  // Sube con cada guardado rechazado: las celdas vuelven a mostrar lo que había.
  const [rev, setRev] = useState(0);
  const query = useQuery({ queryKey: KEY, queryFn: () => getProcesos() });
  const save = useMutation({
    mutationFn: ({ id, cambio }: { id: string; cambio: Cambio }) => guardarSeguimiento(id, cambio),
    networkMode: 'always',
    // La celda muestra lo escrito al instante; si el servidor no lo acepta, vuelve lo que había.
    onMutate: async ({ id, cambio }) => {
      await client.cancelQueries({ queryKey: KEY });
      const before = client.getQueryData<Proceso[]>(KEY);
      const { estado, ...notas } = cambio;
      const { etapa: propia, ...texto } = notas;
      client.setQueryData<Proceso[]>(KEY, (rows) =>
        rows?.map((p) => (p.id === id ? { ...p, ...texto, ...(estado ? { etapa: estado } : {}), ...(propia !== undefined ? { etapa_propia: propia } : {}) } : p)),
      );
      return { before };
    },
    onError: (error, _vars, context) => {
      client.setQueryData(KEY, context?.before);
      setRev((n) => n + 1);
      toast.show(`No se guardó: ${errorMessage(error)}`, { tone: 'error' });
    },
    onSuccess: () => toast.show('Guardado'),
    onSettled: () => client.invalidateQueries({ queryKey: empleoKeys.all }),
  });
  const todos = ordenar(query.data ?? [], orden);
  // Las etapas de arriba: las que tienen procesos, con su cuenta. Tocar una deja solo sus filas.
  const [filtro, setFiltro] = useState('');
  const [abierto, setAbierto] = useState<Proceso | null>(null);
  const propias = etapasPropias(query.data ?? []);
  const nombres = [...ETAPAS.map((e) => ETAPA_LABEL[e]), ...propias].filter((nombre) => todos.some((p) => etapaDe(p) === nombre));
  const procesos = filtro && nombres.includes(filtro) ? todos.filter((p) => etapaDe(p) === filtro) : todos;
  /** De la lista: una etapa de siempre, una propia, o crear una nueva con el nombre que él le ponga. */
  const mover = (p: Proceso, value: string) => {
    if (value === NUEVA) {
      const nombre = (window.prompt('Nombre de la nueva etapa (por ejemplo «Prueba técnica»)') ?? '').trim().slice(0, 60);
      if (nombre) save.mutate({ id: p.id, cambio: { etapa: nombre } });
    } else if (value.startsWith(PROPIA)) save.mutate({ id: p.id, cambio: { etapa: value.slice(PROPIA.length) } });
    else save.mutate({ id: p.id, cambio: { estado: value as Etapa, etapa: '' } });
  };
  const nota = (p: Proceso, campo: Nota) => (next: string) => save.mutate({ id: p.id, cambio: { [campo]: next } });
  return (
    <Page title="Seguimiento" subtitle={resumenProcesos(todos)} width="full">
      {nombres.length > 1 ? (
        <div className="sg-etapas" role="group" aria-label="Etapas">
          <button type="button" className="sg-sort" aria-pressed={!filtro || !nombres.includes(filtro)} onClick={() => setFiltro('')}>
            Todas · {todos.length}
          </button>
          {nombres.map((nombre) => (
            <button key={nombre} type="button" className="sg-sort" aria-pressed={filtro === nombre} onClick={() => setFiltro(nombre)}>
              {nombre} · {todos.filter((p) => etapaDe(p) === nombre).length}
            </button>
          ))}
        </div>
      ) : null}
      {query.isPending ? <Skeleton variant="row" count={4} label="Cargando seguimiento" /> : null}
      <ErrorRetry error={query.isError && !query.data ? query.error : null} onRetry={() => void query.refetch()} />
      {query.data && !todos.length ? (
        <p className="t-detalle text-suave">Aún no hay procesos. Cuando una postulación salga, aparece aquí como una fila.</p>
      ) : null}
      {procesos.length ? (
        <div className="sg-wrap" role="region" aria-label="Hoja de seguimiento" tabIndex={0}>
          <table className="sg">
            <thead>
              <tr>
                {COLUMNAS.map(({ label, orden: by }) => (
                  <th key={label} scope="col" aria-sort={by && by === orden ? 'ascending' : undefined}>
                    {by ? (
                      <button type="button" className="sg-sort" aria-pressed={by === orden} onClick={() => setOrden(by)}>
                        {label}
                      </button>
                    ) : (
                      label
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {procesos.map((p) => (
                <tr key={p.id} data-etapa={p.etapa}>
                  <th scope="row">
                    <span className="sg-top">
                      <span className="sg-company">{p.empresa || 'Sin empresa'}</span>
                      <ExternalLink href={p.enlace} className="sg-link">
                        Oferta
                      </ExternalLink>
                      <button type="button" className="sg-sort" aria-label={`Ver el detalle de ${p.empresa}`} onClick={() => setAbierto(p)}>
                        Detalle
                      </button>
                    </span>
                    <span className="sg-role" title={[p.cargo, p.lugar].filter(Boolean).join(' · ')}>
                      {p.cargo}
                      {p.lugar ? <span className="sg-place"> · {p.lugar}</span> : null}
                    </span>
                  </th>
                  <td>
                    <select
                      className="sg-stage"
                      data-etapa={p.etapa}
                      aria-label={`Etapa de ${p.empresa}`}
                      value={p.etapa_propia ? PROPIA + p.etapa_propia : p.etapa}
                      onChange={(e) => mover(p, e.target.value)}
                    >
                      {ETAPAS.map((etapa) => (
                        <option key={etapa} value={etapa}>
                          {ETAPA_LABEL[etapa]}
                        </option>
                      ))}
                      {propias.map((nombre) => (
                        <option key={nombre} value={PROPIA + nombre}>
                          {nombre}
                        </option>
                      ))}
                      <option value={NUEVA}>Nueva etapa…</option>
                    </select>
                  </td>
                  <td className="sg-read">{p.salario_publicado || '—'}</td>
                  <td>
                    <Celda rev={rev} value={p.salario_conversado} label={`Salario conversado con ${p.empresa}`} onSave={nota(p, 'salario_conversado')} />
                  </td>
                  <td className="sg-read">
                    {p.entrevistas || '—'}
                    {p.proxima ? <span className="sg-next"> · próxima {dia(p.proxima)}</span> : null}
                  </td>
                  <td>
                    <Celda rev={rev} value={p.proximo_paso} label={`Próximo paso con ${p.empresa}`} onSave={nota(p, 'proximo_paso')} />
                  </td>
                  <td>
                    <Celda wide rev={rev} value={p.notas} label={`Notas de ${p.empresa}`} onSave={nota(p, 'notas')} />
                  </td>
                  <td className="sg-read">
                    {dia(p.enviada_el)}
                    {p.enviada_el ? <span className="sg-next"> · {Math.max(0, Math.round((now - Date.parse(p.enviada_el)) / 86_400_000))} d</span> : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {abierto ? (
        <DetalleOferta empresa={abierto.empresa} cargo={abierto.cargo} lugar={abierto.lugar} salario={abierto.salario_publicado} descripcion={abierto.descripcion} enlace={abierto.enlace} onClose={() => setAbierto(null)} />
      ) : null}
    </Page>
  );
}

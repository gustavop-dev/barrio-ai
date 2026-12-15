import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { empleoApi, type DecisionOferta, type Elegibilidad, type Oferta } from '../api/empleo';
import { empleoKeys, useEmpleoMutation } from '../api/hooks';
import { Empty, ErrorNote, Page, QueryState } from '../components/ui';
import { elegibilidades, enlaceSeguro, niveles, nivelOferta } from '../logic/empleo';
function OfertaCard({ oferta }: { oferta: Oferta }) {
  const [message, setMessage] = useState('');
  const mutation = useEmpleoMutation((decision: DecisionOferta) => empleoApi.decidirOferta(oferta.id, decision));
  const decide = (decision: DecisionOferta) => {
    setMessage('');
    mutation.mutate(decision, {
      onSuccess: () =>
        setMessage(
          { guardar: 'Oferta guardada.', descartar: 'Oferta descartada.', postulada: 'Marcada como postulada.' }[
            decision
          ],
        ),
    });
  };
  const href = enlaceSeguro(oferta.enlace);
  return (
    <article className="card offer">
      <div className="row">
        <span className={`badge ${oferta.elegibilidad}`}>{elegibilidades[oferta.elegibilidad]}</span>
        <span className="muted small">{oferta.estado}</span>
      </div>
      <h3>{oferta.titulo}</h3>
      <p>{oferta.empresa}</p>
      <p className="muted">{oferta.lugar || 'Lugar sin especificar'}</p>
      <p className="salary">{oferta.salario || 'Sin salario'}</p>
      <ul className="reasons">
        {oferta.motivos.map((motivo, i) => (
          <li key={i}>{motivo}</li>
        ))}
      </ul>
      <p className="small muted">
        Postulación:{' '}
        {oferta.postulacion === 'linkedin'
          ? 'En LinkedIn'
          : oferta.postulacion === 'externa'
            ? 'En el sitio de la empresa'
            : 'Canal por confirmar'}
      </p>
      {href && (
        <a className="external" href={href} target="_blank" rel="noopener noreferrer">
          Ver en {oferta.plataforma || 'LinkedIn'} <span aria-hidden="true">↗</span>
        </a>
      )}
      <div className="actions">
        <button disabled={mutation.isPending || oferta.estado === 'guardada'} onClick={() => decide('guardar')}>
          Guardar
        </button>
        <button disabled={mutation.isPending || oferta.estado === 'descartada'} onClick={() => decide('descartar')}>
          Descartar
        </button>
        <button
          className="wide"
          disabled={mutation.isPending || oferta.estado === 'postulada'}
          onClick={() => decide('postulada')}
        >
          Marcar postulada
        </button>
      </div>
      <ErrorNote error={mutation.error} />
      <p role="status" className="small">
        {mutation.isPending ? 'Guardando…' : message}
      </p>
    </article>
  );
}
export function Ofertas() {
  const [elegibilidad, setElegibilidad] = useState<Elegibilidad | ''>('');
  const [estado, setEstado] = useState('');
  const query = useQuery({
    queryKey: [...empleoKeys.ofertas, elegibilidad, estado],
    queryFn: () => empleoApi.ofertas({ elegibilidad, estado }),
  });
  return (
    <Page title="Ofertas" subtitle="Explora lo que el equipo encontró para ti.">
      <div className="filters">
        <label>
          Elegibilidad
          <select value={elegibilidad} onChange={(e) => setElegibilidad(e.target.value as Elegibilidad | '')}>
            <option value="">Todas</option>
            {Object.entries(elegibilidades).map(([key, label]) => (
              <option value={key} key={key}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Estado
          <select value={estado} onChange={(e) => setEstado(e.target.value)}>
            <option value="">Todos</option>
            <option value="nueva">Nuevas</option>
            <option value="guardada">Guardadas</option>
            <option value="postulada">Postuladas</option>
            <option value="descartada">Descartadas</option>
          </select>
        </label>
      </div>
      <QueryState query={query} />
      {query.data?.length === 0 && <Empty>No hay ofertas con estos filtros. Vuelve a revisar más tarde.</Empty>}
      {Object.entries(niveles).map(([key, label]) => {
        const items = query.data?.filter((o) => nivelOferta(o) === key) ?? [];
        return items.length ? (
          <section key={key} className="section">
            <div className="section-head">
              <h2>{label}</h2>
              <span className="count">{items.length}</span>
            </div>
            {key === 'complemento' && (
              <p className="muted small">Medio tiempo o contrato para complementar tu trabajo.</p>
            )}
            <div className="cards">
              {items.map((o) => (
                <OfertaCard key={o.id} oferta={o} />
              ))}
            </div>
          </section>
        ) : null;
      })}
    </Page>
  );
}

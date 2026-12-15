import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { empleoApi, type DecisionOferta, type Elegibilidad, type Oferta } from '../api/empleo';
import { empleoKeys, useEmpleoMutation } from '../api/hooks';
import { Confirm, Empty, ErrorNote, Page, QueryState } from '../components/ui';
import { canales, elegibilidades, enlaceSeguro, estadosOferta, gruposOfertas, motivo } from '../logic/empleo';
type Decide = (oferta: Oferta, decision: DecisionOferta) => void;
function OfertaCard({ oferta, busy, decide }: { oferta: Oferta; busy: boolean; decide: Decide }) {
  const [asking, setAsking] = useState(false);
  const href = enlaceSeguro(oferta.enlace);
  const apply = oferta.postulacion === 'externa' ? enlaceSeguro(oferta.enlace_postulacion) : null;
  const closed = oferta.estado === 'postulada';
  return (
    <article className={`card offer ${oferta.elegibilidad}`}>
      <div className="row">
        <span className={`badge ${oferta.elegibilidad}`}>
          {elegibilidades[oferta.elegibilidad] ?? oferta.elegibilidad}
        </span>
        <span className="muted small">{estadosOferta[oferta.estado] ?? oferta.estado}</span>
      </div>
      <h3>{oferta.titulo}</h3>
      <p>{oferta.empresa}</p>
      <p className="muted small">
        {oferta.lugar || 'Lugar sin especificar'} · {oferta.salario || 'No publica salario'}
      </p>
      {oferta.motivos.length > 0 && <p className="reasons small">{oferta.motivos.map(motivo).join(' · ')}</p>}
      <p className="links small">
        {href && (
          <a className="tap" href={href} target="_blank" rel="noopener noreferrer">
            Ver en LinkedIn <span aria-hidden="true">↗</span>
          </a>
        )}
        {apply ? (
          <a className="tap" href={apply} target="_blank" rel="noopener noreferrer">
            Postular en el sitio de la empresa <span aria-hidden="true">↗</span>
          </a>
        ) : (
          <span className="muted">Se postula en: {canales[oferta.postulacion] ?? oferta.postulacion}</span>
        )}
      </p>
      {asking ? (
        <Confirm
          label="Sí, ya me postulé"
          busy={busy}
          onConfirm={() => {
            setAsking(false);
            decide(oferta, 'postulada');
          }}
          onCancel={() => setAsking(false)}
        >
          Vas a registrar que ya te postulaste por tu cuenta a {oferta.empresa}. Queda en Postulaciones como enviada y
          el equipo no la volverá a preparar. No se puede deshacer.
        </Confirm>
      ) : (
        !closed && (
          <div className="actions">
            <button
              className={oferta.estado === 'guardada' ? '' : 'primary'}
              disabled={busy || oferta.estado === 'guardada'}
              onClick={() => decide(oferta, 'guardar')}
            >
              {oferta.estado === 'guardada' ? 'Guardada' : 'Guardar'}
            </button>
            <button disabled={busy || oferta.estado === 'descartada'} onClick={() => decide(oferta, 'descartar')}>
              {oferta.estado === 'descartada' ? 'Descartada' : 'Descartar'}
            </button>
            <button className="quiet wide" disabled={busy} onClick={() => setAsking(true)}>
              Ya me postulé por mi cuenta
            </button>
          </div>
        )
      )}
    </article>
  );
}
const HECHO: Record<DecisionOferta, string> = {
  guardar: 'guardada',
  descartar: 'descartada',
  postulada: 'registrada como postulada',
};
export function Ofertas() {
  const [elegibilidad, setElegibilidad] = useState<Elegibilidad | ''>('');
  const [estado, setEstado] = useState('');
  const [done, setDone] = useState<{
    oferta: Oferta;
    decision: DecisionOferta;
  } | null>(null);
  const query = useQuery({
    queryKey: [...empleoKeys.ofertas, elegibilidad, estado],
    queryFn: () => empleoApi.ofertas({ elegibilidad, estado }),
  });
  const mutation = useEmpleoMutation(({ oferta, decision }: { oferta: Oferta; decision: DecisionOferta }) =>
    empleoApi.decidirOferta(oferta.id, decision),
  );
  const decide: Decide = (oferta, decision) => {
    setDone(null);
    mutation.mutate({ oferta, decision }, { onSuccess: () => setDone({ oferta, decision }) });
  };
  return (
    <Page title="Ofertas" subtitle="Lo que el equipo encontró para ti, lo más prometedor primero.">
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
      <div className="notice" role="status">
        {mutation.isPending && 'Guardando…'}
        {!mutation.isPending && done && (
          <>
            <span>
              «{done.oferta.titulo}» quedó {HECHO[done.decision]}.
            </span>
            {done.decision === 'descartar' && (
              <button onClick={() => decide(done.oferta, 'guardar')}>Recuperarla como guardada</button>
            )}
          </>
        )}
      </div>
      <ErrorNote error={mutation.error} />
      <QueryState query={query} />
      {query.data?.length === 0 && <Empty>No hay ofertas con estos filtros. Vuelve a revisar más tarde.</Empty>}
      {(Object.keys(gruposOfertas) as Elegibilidad[]).map((key) => {
        const items = query.data?.filter((o) => o.elegibilidad === key) ?? [];
        if (!items.length) return null;
        const cards = (
          <div className="cards">
            {items.map((o) => (
              <OfertaCard key={o.id} oferta={o} busy={mutation.isPending} decide={decide} />
            ))}
          </div>
        );
        // Lo que no pide tu atención queda plegado, salvo que lo hayas filtrado a propósito.
        return key === 'apta' || key === 'dudosa' || elegibilidad === key ? (
          <section key={key} className="section">
            <div className="section-head">
              <h2>{gruposOfertas[key]}</h2>
              <span className="count">{items.length}</span>
            </div>
            {cards}
          </section>
        ) : (
          <details key={key} className="section fold">
            <summary>
              <h2>{gruposOfertas[key]}</h2>
              <span className="count">{items.length}</span>
            </summary>
            {cards}
          </details>
        );
      })}
    </Page>
  );
}

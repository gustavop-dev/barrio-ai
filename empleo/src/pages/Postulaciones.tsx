import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import { empleoApi, type DecisionPostulacion, type EstadoPostulacion } from '../api/empleo';
import { empleoKeys, useEmpleoMutation } from '../api/hooks';
import { Empty, ErrorNote, Page, QueryState } from '../components/ui';
import { enlaceSeguro, estados, fecha, puedeAprobar } from '../logic/empleo';
export function Postulaciones() {
  const [estado, setEstado] = useState('');
  const query = useQuery({ queryKey: empleoKeys.postulaciones, queryFn: empleoApi.postulaciones });
  return (
    <Page title="Postulaciones" subtitle="Cada paso de tu búsqueda, en un solo lugar.">
      <label className="filter-single">
        Estado
        <select value={estado} onChange={(e) => setEstado(e.target.value)}>
          <option value="">Todos los estados</option>
          {Object.entries(estados).map(([key, label]) => (
            <option value={key} key={key}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <QueryState query={query} />
      {query.data && !query.data.some((p) => !estado || p.estado === estado) && (
        <Empty>No hay postulaciones en este estado.</Empty>
      )}
      {Object.entries(estados)
        .filter(([key]) => !estado || estado === key)
        .map(([key, label]) => {
          const items = query.data?.filter((p) => p.estado === key) ?? [];
          return items.length ? (
            <section className="section" key={key}>
              <div className="section-head">
                <h2>{label}</h2>
                <span className="count">{items.length}</span>
              </div>
              <div className="cards">
                {items.map((p) => (
                  <Link className="card application" to={`/postulaciones/${encodeURIComponent(p.id)}`} key={p.id}>
                    <span className="eyebrow">{p.canal || 'Canal por confirmar'}</span>
                    <h3>{p.oferta.titulo}</h3>
                    <p>{p.oferta.empresa}</p>
                    <p className="small muted">Actualizada {fecha(p.actualizado_el)}</p>
                    <span className="text-link">Revisar postulación →</span>
                  </Link>
                ))}
              </div>
            </section>
          ) : null;
        })}
    </Page>
  );
}
export function PostulacionDetalle() {
  const { id = '' } = useParams();
  const [message, setMessage] = useState('');
  const query = useQuery({ queryKey: [...empleoKeys.postulaciones, id], queryFn: () => empleoApi.postulacion(id) });
  const mutation = useEmpleoMutation((decision: DecisionPostulacion) => empleoApi.decidirPostulacion(id, decision));
  const p = query.data;
  const cv = p?.curriculum;
  const href = cv && enlaceSeguro(cv.archivo, true);
  const decide = (decision: DecisionPostulacion) =>
    mutation.mutate(decision, {
      onSuccess: () =>
        setMessage(
          decision === 'aprobar'
            ? 'Aprobación registrada. El equipo continuará la postulación.'
            : 'Postulación descartada.',
        ),
      onError: () => {
        void query.refetch();
      },
    });
  return (
    <Page
      title={p?.oferta.titulo || 'Detalle de postulación'}
      subtitle={p?.oferta.empresa || 'Revisa los datos antes de decidir.'}
    >
      <Link to="/postulaciones" className="back">
        ← Postulaciones
      </Link>
      <QueryState query={query} />
      {p && (
        <>
          <section className="card">
            <div className="row">
              <span className="badge">{estados[p.estado as EstadoPostulacion] || p.estado}</span>
              <span>{p.canal}</span>
            </div>
            <h2>Currículum enviado o preparado</h2>
            {cv ? (
              <p>
                {href ? (
                  <a href={href} target="_blank" rel="noopener noreferrer">
                    {cv.nombre} ↗
                  </a>
                ) : (
                  cv.nombre
                )}
              </p>
            ) : (
              <p className="muted">Todavía no hay un currículum asociado.</p>
            )}
            <p className="small muted">Última actualización: {fecha(p.actualizado_el)}</p>
          </section>
          <section className="section">
            <h2>Respuestas de la postulación</h2>
            {p.respuestas.length ? (
              p.respuestas.map((r, i) => (
                <article className="card" key={i}>
                  <h3>{r.pregunta}</h3>
                  <p className="preserve">{r.respuesta}</p>
                  <dl>
                    <dt>Fuente</dt>
                    <dd>{r.fuente || 'Sin fuente indicada'}</dd>
                    <dt>Certeza</dt>
                    <dd>{r.certeza === '' ? 'Sin indicar' : r.certeza}</dd>
                  </dl>
                </article>
              ))
            ) : (
              <Empty>Aún no hay respuestas preparadas.</Empty>
            )}
          </section>
          {p.preguntas_pendientes.length > 0 && (
            <section className="card attention">
              <h2>El equipo te necesita</h2>
              <p>{p.preguntas_pendientes.length} pregunta(s) pendiente(s).</p>
              <Link to="/preguntas">Responder preguntas →</Link>
            </section>
          )}
          {puedeAprobar(p.estado) && (
            <section className="card attention">
              <h2>Tu visto bueno</h2>
              <p>Revisa las respuestas y el currículum. Al aprobar, autorizas al equipo a continuar.</p>
              <div className="actions">
                <button className="primary" disabled={mutation.isPending} onClick={() => decide('aprobar')}>
                  Aprobar
                </button>
                <button disabled={mutation.isPending} onClick={() => decide('descartar')}>
                  Descartar postulación
                </button>
              </div>
            </section>
          )}
        </>
      )}
      <ErrorNote error={mutation.error} />
      <p role="status">{mutation.isPending ? 'Guardando decisión…' : message}</p>
    </Page>
  );
}

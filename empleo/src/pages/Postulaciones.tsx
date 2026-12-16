import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { ApiError } from '../api/client';
import { empleoApi, type DecisionPostulacion } from '../api/empleo';
import { empleoKeys, useEmpleoMutation } from '../api/hooks';
import { Confirm, Empty, ErrorNote, Page, QueryState } from '../components/ui';
import {
  aprobada,
  canales,
  certeza,
  enlaceSeguro,
  esperaVerificacion,
  estadoDe,
  estados,
  fecha,
  fuente,
  ordenEstados,
  puedeAprobar,
  respuesta,
} from '../logic/empleo';
export function Postulaciones() {
  const [params, setParams] = useSearchParams();
  const wanted = params.get('estado') ?? '';
  const estado = wanted in estados ? wanted : '';
  const query = useQuery({
    queryKey: empleoKeys.postulaciones,
    queryFn: empleoApi.postulaciones,
  });
  return (
    <Page title="Postulaciones" subtitle="Cada paso de tu búsqueda, en un solo lugar.">
      <label className="filter-single">
        Estado
        <select
          value={estado}
          onChange={(e) =>
            setParams(e.target.value ? { estado: e.target.value } : {}, {
              replace: true,
            })
          }
        >
          <option value="">Todos los estados</option>
          {ordenEstados.map((key) => (
            <option value={key} key={key}>
              {estados[key]}
            </option>
          ))}
        </select>
      </label>
      <QueryState query={query} />
      {query.data && !query.data.some((p) => !estado || p.estado === estado) && (
        <Empty>
          {estado
            ? 'No hay postulaciones en este estado.'
            : 'Aún no hay postulaciones. El equipo las prepara a partir de tus ofertas.'}
        </Empty>
      )}
      {ordenEstados
        .filter((key) => !estado || estado === key)
        .map((key) => {
          const items = query.data?.filter((p) => p.estado === key) ?? [];
          return items.length ? (
            <section className="section" key={key}>
              <div className="section-head">
                <h2>{estados[key]}</h2>
                <span className="count">{items.length}</span>
              </div>
              <div className="cards">
                {items.map((p) => (
                  <Link className="card application" to={`/postulaciones/${encodeURIComponent(p.id)}`} key={p.id}>
                    <span className="eyebrow">
                      {canales[p.canal] ?? p.canal}
                      {aprobada(p) ? ' · ya aprobada' : ''}
                    </span>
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
  const [asking, setAsking] = useState<DecisionPostulacion | null>(null);
  const query = useQuery({
    queryKey: [...empleoKeys.postulaciones, id],
    queryFn: () => empleoApi.postulacion(id),
    retry: (count, error) => !(error instanceof ApiError && error.status === 404) && count < 2,
    // Mientras el equipo llena el formulario o este espera tu verificación, la pantalla se pone al día sola.
    refetchInterval: (q) => (q.state.data && esperaVerificacion(q.state.data) ? 5000 : false),
  });
  const vista = useEmpleoMutation((accion: 'abrir' | 'cancelar') => empleoApi.verificacion(id, accion));
  const mutation = useEmpleoMutation((decision: DecisionPostulacion) => empleoApi.decidirPostulacion(id, decision));
  const p = query.data;
  const cv = p?.curriculum;
  const href = cv && enlaceSeguro(cv.archivo, true);
  const missing = query.error instanceof ApiError && query.error.status === 404;
  const decide = (decision: DecisionPostulacion) =>
    mutation.mutate(decision, {
      onSuccess: () => {
        setAsking(null);
        setMessage(
          decision === 'aprobar'
            ? 'Visto bueno registrado. El equipo enviará la postulación en tu nombre.'
            : 'Postulación descartada.',
        );
      },
      onError: () => {
        setAsking(null);
        void query.refetch();
      },
    });
  const destino = p ? `${p.oferta.empresa} por ${canales[p.canal] ?? p.canal}` : '';
  const pendientes = p?.preguntas_pendientes.length ?? 0;
  return (
    <Page
      title={p?.oferta.titulo || (missing ? 'Postulación no encontrada' : 'Detalle de postulación')}
      subtitle={
        p?.oferta.empresa ||
        (missing ? 'Puede que ya no exista o que el enlace esté incompleto.' : 'Revisa los datos antes de decidir.')
      }
    >
      <Link to="/postulaciones" className="back">
        ← Postulaciones
      </Link>
      {missing ? <Empty>No encontramos esta postulación.</Empty> : <QueryState query={query} />}
      {p && (
        <>
          <section className="card">
            <div className="row badge-row">
              <span className="badge">{estadoDe(p)}</span>
              <span>{canales[p.canal] ?? p.canal}</span>
            </div>
            <h2>Currículum</h2>
            {cv ? (
              <p>
                {href ? (
                  <a className="tap" href={href} target="_blank" rel="noopener noreferrer">
                    {cv.nombre} ↗
                  </a>
                ) : (
                  cv.nombre
                )}
              </p>
            ) : (
              <p className="muted">Todavía no hay un currículum asociado.</p>
            )}
            <p className="small muted">
              {p.enviada_el ? `Enviada ${fecha(p.enviada_el)}` : `Última actualización: ${fecha(p.actualizado_el)}`}
            </p>
          </section>
          <section className="section">
            <h2>Respuestas de la postulación</h2>
            {p.respuestas.length ? (
              p.respuestas.map((r, i) => (
                <article className="card" key={i}>
                  <h3>{r.pregunta}</h3>
                  <p className="preserve">{respuesta(r.respuesta)}</p>
                  <dl>
                    <dt>Fuente</dt>
                    <dd>{fuente(r.fuente)}</dd>
                    <dt>Certeza</dt>
                    <dd>{certeza(r.certeza)}</dd>
                  </dl>
                </article>
              ))
            ) : (
              <Empty>Aún no hay respuestas preparadas.</Empty>
            )}
          </section>
          {pendientes > 0 && (
            <section className="card attention">
              <h2>El equipo te necesita</h2>
              <p>
                {p.motivo_parada ? `${p.motivo_parada} ` : ''}
                {pendientes === 1 ? 'Hay 1 pregunta pendiente.' : `Hay ${pendientes} preguntas pendientes.`}
              </p>
              <Link className="tap" to="/preguntas">
                Responder preguntas →
              </Link>
            </section>
          )}
          {puedeAprobar(p) && (
            <section className="card attention">
              <h2>Tu visto bueno</h2>
              {asking ? (
                <Confirm
                  label={asking === 'aprobar' ? 'Sí, aprobar el envío' : 'Sí, descartar'}
                  busy={mutation.isPending}
                  onConfirm={() => decide(asking)}
                  onCancel={() => setAsking(null)}
                >
                  {asking === 'aprobar'
                    ? `Vas a autorizar al equipo a enviar esta postulación en tu nombre a ${destino}${cv ? `, con el currículum «${cv.nombre}»` : ''}. Un envío no se puede retirar.`
                    : `Vas a descartar tu postulación a ${p.oferta.empresa}. El equipo no la enviará.`}
                </Confirm>
              ) : (
                <>
                  <p>
                    Revisa las respuestas y el currículum. Al aprobar, el equipo enviará esta postulación en tu nombre a{' '}
                    {destino}.
                  </p>
                  <button className="primary block" onClick={() => setAsking('aprobar')}>
                    Aprobar el envío
                  </button>
                  <button className="quiet block" onClick={() => setAsking('descartar')}>
                    Descartar postulación
                  </button>
                </>
              )}
            </section>
          )}
          {aprobada(p) && p.verificacion && (
            <section className="card attention">
              <h2>Falta tu verificación</h2>
              <p>
                El formulario de {p.oferta.empresa} ya está lleno. Ábrelo, pasa la verificación del sitio y presiona su
                botón de enviar. Queda abierto hasta {fecha(p.verificacion.hasta)}.
              </p>
              <a className="primary block tap" href={enlaceSeguro(p.verificacion.enlace, true) ?? '#'} target="_blank" rel="noopener">
                Abrir el formulario
              </a>
              <button className="quiet block" disabled={vista.isPending} onClick={() => vista.mutate('cancelar')}>
                Cerrar sin enviar
              </button>
            </section>
          )}
          {aprobada(p) && !p.verificacion && (
            <section className="card attention">
              <h2>Ya diste tu visto bueno</h2>
              {p.pide_verificacion && !p.intento_el ? (
                <>
                  <p>
                    Este sitio pide una verificación humana. El equipo llena el formulario y lo deja abierto para que tú
                    la pases y envíes; te avisamos cuando esté listo.
                    {p.motivo_parada ? ` ${p.motivo_parada}` : ''}
                  </p>
                  <button className="primary block" disabled={vista.isPending} onClick={() => vista.mutate('abrir')}>
                    Preparar el formulario otra vez
                  </button>
                </>
              ) : (
                <p>
                  Lo aprobaste {fecha(p.aprobada_el)}. El equipo la enviará en tu nombre a {destino}; aquí verás cuándo
                  sale.
                </p>
              )}
              {asking === 'descartar' ? (
                <Confirm
                  label="Sí, descartar"
                  busy={mutation.isPending}
                  onConfirm={() => decide('descartar')}
                  onCancel={() => setAsking(null)}
                >
                  Vas a descartar tu postulación a {p.oferta.empresa}. Si todavía no salió, el equipo no la enviará.
                </Confirm>
              ) : (
                <button className="quiet block" onClick={() => setAsking('descartar')}>
                  Descartar postulación
                </button>
              )}
            </section>
          )}
        </>
      )}
      <ErrorNote error={mutation.error} />
      <ErrorNote error={vista.error} />
      <p role="status">{mutation.isPending ? 'Guardando decisión…' : message}</p>
    </Page>
  );
}

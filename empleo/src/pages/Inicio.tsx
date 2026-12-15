import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { empleoApi } from '../api/empleo';
import { empleoKeys } from '../api/hooks';
import { Page, QueryState, Empty } from '../components/ui';
import { fecha, proximas } from '../logic/empleo';
import { useNow } from '../logic/useNow';
import { PushNotes } from '../push/PushNotes';
export function Inicio({ demo = false }: { demo?: boolean }) {
  const now = useNow();
  const summary = useQuery({
    queryKey: empleoKeys.resumen,
    queryFn: empleoApi.resumen,
  });
  const interviews = useQuery({
    queryKey: empleoKeys.entrevistas,
    queryFn: empleoApi.entrevistas,
  });
  const s = summary.data;
  const next = proximas(interviews.data ?? [], now).slice(0, 3);
  const turno = s ? s.preguntas_pendientes + s.por_aprobar : 0;
  return (
    <Page
      title="Inicio"
      subtitle={new Intl.DateTimeFormat('es-CO', {
        weekday: 'long',
        day: 'numeric',
        month: 'long',
      }).format(new Date(now))}
    >
      <QueryState query={summary} />
      {s && (
        <>
          {turno > 0 ? (
            <section className="section first">
              <div className="section-head">
                <h2>Tu turno</h2>
                <span className="count">{turno}</span>
              </div>
              <div className="stack">
                {s.por_aprobar > 0 && (
                  <Link className="card todo attention" to="/postulaciones?estado=lista">
                    <span className="todo-number">{s.por_aprobar}</span>
                    <div>
                      <h3>{s.por_aprobar === 1 ? 'Lista para tu visto bueno' : 'Listas para tu visto bueno'}</h3>
                      <p className="muted small">Revisa lo que el equipo enviará en tu nombre.</p>
                    </div>
                    <span aria-hidden="true">→</span>
                  </Link>
                )}
                {s.preguntas_pendientes > 0 && (
                  <Link className="card todo attention" to="/preguntas">
                    <span className="todo-number">{s.preguntas_pendientes}</span>
                    <div>
                      <h3>El equipo te pregunta</h3>
                      <p className="muted small">Responde con texto o una nota de voz.</p>
                    </div>
                    <span aria-hidden="true">→</span>
                  </Link>
                )}
              </div>
            </section>
          ) : (
            <section className="hero">
              <span className="eyebrow">Estás al día</span>
              <h2>Nada espera por ti.</h2>
              <p>El equipo sigue buscando. Te avisa cuando necesite tu visto bueno o una respuesta.</p>
              <Link className="button primary" to="/ofertas">
                Explorar ofertas <span aria-hidden="true">↗</span>
              </Link>
              <span className="hero-mark" aria-hidden="true">
                02
              </span>
            </section>
          )}
          <div className="stats">
            <Link to="/ofertas">
              <strong>{s.ofertas_nuevas}</strong>
              <span>Ofertas nuevas</span>
            </Link>
            <Link to="/postulaciones">
              <strong>{s.postulaciones_activas}</strong>
              <span>Postulaciones activas</span>
            </Link>
            <Link to="/entrevistas">
              <strong>{s.entrevistas_proximas}</strong>
              <span>Entrevistas próximas</span>
            </Link>
          </div>
        </>
      )}
      <section className="section">
        <div className="section-head">
          <h2>En tu agenda</h2>
          <Link className="tap" to="/entrevistas">
            Ver todas →
          </Link>
        </div>
        <QueryState query={interviews} />
        {interviews.data && !next.length && <Empty>No hay entrevistas próximas. Tu agenda está al día.</Empty>}
        {next.map((e) => (
          <Link className="card agenda" key={e.id} to="/entrevistas">
            <span className="eyebrow">{fecha(e.cuando)}</span>
            <h3>{e.etapa}</h3>
            <p className="muted">{e.con_quien || 'Participantes por confirmar'}</p>
          </Link>
        ))}
      </section>
      <PushNotes demo={demo} />
    </Page>
  );
}

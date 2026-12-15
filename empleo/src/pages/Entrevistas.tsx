import { useState, type FormEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { empleoApi, type EntrevistaInput } from '../api/empleo';
import { empleoKeys, useEmpleoMutation } from '../api/hooks';
import { Empty, ErrorNote, Page, QueryState } from '../components/ui';
import { fecha } from '../logic/empleo';
import { useNow } from '../logic/useNow';
const blank: EntrevistaInput = { postulacion: '', cuando: '', etapa: '', con_quien: '', notas: '', resultado: '' };
export function Entrevistas() {
  const now = useNow();
  const query = useQuery({ queryKey: empleoKeys.entrevistas, queryFn: empleoApi.entrevistas });
  const applications = useQuery({ queryKey: empleoKeys.postulaciones, queryFn: empleoApi.postulaciones });
  const [draft, setDraft] = useState(blank);
  const [open, setOpen] = useState(false);
  const [saved, setSaved] = useState(false);
  const mutation = useEmpleoMutation((input: EntrevistaInput) => empleoApi.crearEntrevista(input));
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (mutation.isPending) return;
    mutation.mutate(
      { ...draft, cuando: new Date(draft.cuando).toISOString() },
      {
        onSuccess: () => {
          setDraft(blank);
          setOpen(false);
          setSaved(true);
        },
      },
    );
  };
  return (
    <Page title="Entrevistas" subtitle="Prepara tu próxima conversación.">
      <button
        className="primary"
        onClick={() => {
          setOpen(!open);
          setSaved(false);
        }}
      >
        {' '}
        {open ? 'Cerrar formulario' : 'Añadir entrevista'}
      </button>
      {saved && <p role="status">Entrevista guardada.</p>}
      {open && (
        <form
          className="card interview-form"
          onSubmit={submit}
          data-unsaved={Object.values(draft).some(Boolean)}
          aria-busy={mutation.isPending}
        >
          <h2>Nueva entrevista</h2>
          <QueryState query={applications} />
          <label>
            Postulación
            <select
              required
              value={draft.postulacion}
              onChange={(e) => setDraft({ ...draft, postulacion: e.target.value })}
            >
              <option value="">Elige una postulación</option>
              {applications.data?.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.oferta.titulo} · {p.oferta.empresa}
                </option>
              ))}
            </select>
          </label>
          <label>
            Fecha y hora
            <input
              required
              type="datetime-local"
              value={draft.cuando}
              onChange={(e) => setDraft({ ...draft, cuando: e.target.value })}
            />
          </label>
          <p className="small muted">Hora de tu dispositivo ({Intl.DateTimeFormat().resolvedOptions().timeZone}).</p>
          <label>
            Etapa
            <input
              required
              maxLength={200}
              placeholder="Primera conversación"
              value={draft.etapa}
              onChange={(e) => setDraft({ ...draft, etapa: e.target.value })}
            />
          </label>
          <label>
            Con quién
            <input
              maxLength={200}
              value={draft.con_quien}
              onChange={(e) => setDraft({ ...draft, con_quien: e.target.value })}
            />
          </label>
          <label>
            Notas
            <textarea
              maxLength={4000}
              value={draft.notas}
              onChange={(e) => setDraft({ ...draft, notas: e.target.value })}
            />
          </label>
          <label>
            Resultado (opcional)
            <textarea
              maxLength={4000}
              value={draft.resultado}
              onChange={(e) => setDraft({ ...draft, resultado: e.target.value })}
            />
          </label>
          <ErrorNote error={mutation.error} />
          <button className="primary" disabled={mutation.isPending || !applications.data?.length}>
            {mutation.isPending ? 'Guardando…' : 'Guardar entrevista'}
          </button>
        </form>
      )}
      <QueryState query={query} />
      {query.data?.length === 0 && <Empty>Aún no tienes entrevistas. Cuando llegue una, anótala aquí.</Empty>}
      <div className="stack section">
        {query.data
          ?.toSorted((a, b) => Date.parse(a.cuando) - Date.parse(b.cuando))
          .map((e) => (
            <article className="card" key={e.id}>
              <p className="eyebrow">{Date.parse(e.cuando) >= now ? 'Próxima entrevista' : 'Entrevista anterior'}</p>
              <h2>{e.etapa}</h2>
              <p>
                <time dateTime={e.cuando}>{fecha(e.cuando)}</time>
              </p>
              <p>{e.con_quien || 'Participantes por confirmar'}</p>
              {e.notas && <p className="preserve muted">{e.notas}</p>}
              {e.resultado && <p className="preserve">Resultado: {e.resultado}</p>}
              <Link to={`/postulaciones/${encodeURIComponent(e.postulacion)}`}>Ver postulación →</Link>
            </article>
          ))}
      </div>
    </Page>
  );
}

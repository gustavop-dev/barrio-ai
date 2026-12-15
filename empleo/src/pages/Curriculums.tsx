import { useRef, useState, type FormEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import { empleoApi } from '../api/empleo';
import { empleoKeys, useEmpleoMutation } from '../api/hooks';
import { Empty, ErrorNote, Page, QueryState } from '../components/ui';
import { enlaceSeguro, fecha } from '../logic/empleo';
export function Curriculums() {
  const query = useQuery({
    queryKey: empleoKeys.curriculums,
    queryFn: empleoApi.curriculums,
  });
  const [file, setFile] = useState<File | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const mutation = useEmpleoMutation(empleoApi.subirCurriculum);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (file && !mutation.isPending)
      mutation.mutate(file, {
        onSuccess: () => {
          setFile(null);
          if (input.current) input.current.value = '';
        },
      });
  };
  return (
    <Page title="Currículums" subtitle="Tu experiencia, lista para el siguiente paso.">
      <form className="card" onSubmit={submit} data-unsaved={Boolean(file)} aria-busy={mutation.isPending}>
        <h2>Subir un currículum</h2>
        <label htmlFor="cv">Archivo PDF, DOC o DOCX</label>
        <input
          id="cv"
          ref={input}
          type="file"
          accept=".pdf,.doc,.docx,application/pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
          onChange={(e) => {
            setFile(e.target.files?.[0] ?? null);
            mutation.reset();
          }}
          aria-describedby="cv-limit"
        />
        <p id="cv-limit" className="muted small">
          Menos de 2 MB. El equipo podrá usarlo para preparar tus postulaciones.
        </p>
        <button className="primary" disabled={!file || mutation.isPending}>
          {mutation.isPending ? 'Subiendo…' : 'Subir currículum'}
        </button>
        <ErrorNote error={mutation.error} />
        {mutation.isSuccess && <p role="status">Currículum guardado.</p>}
      </form>
      <QueryState query={query} />
      {query.data?.length === 0 && <Empty>Aún no has subido un currículum.</Empty>}
      <div className="stack section">
        {query.data?.map((cv) => {
          const href = enlaceSeguro(cv.archivo, true);
          return (
            <article className="card row" key={cv.id}>
              <div>
                <h2>{cv.nombre}</h2>
                <p className="small muted">
                  Subido {fecha(cv.creado_el)}
                  {cv.en_linkedin ? ' · también está en tu LinkedIn' : ''}
                </p>
              </div>
              {href && (
                <a className="button" href={href} target="_blank" rel="noopener noreferrer">
                  Abrir ↗
                </a>
              )}
            </article>
          );
        })}
      </div>
    </Page>
  );
}

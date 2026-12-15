import { useId, useState, type FormEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import { answerPregunta, empleoApi, type Question } from '../api/empleo';
import { empleoKeys, useEmpleoMutation } from '../api/hooks';
import { Empty, ErrorNote, Page, QueryState } from '../components/ui';
import { buildAnswer } from '../logic/question';
import { VoiceAnswer } from '../capture/VoiceAnswer';
function Pregunta({ question: q, onSent }: { question: Question; onSent: () => void }) {
  const id = useId();
  const [text, setText] = useState('');
  const [value, setValue] = useState('');
  const [voice, setVoice] = useState(false);
  const mutation = useEmpleoMutation(async () => {
    const answer = buildAnswer(q, value, text, false);
    if (!answer) throw new Error('Completa tu respuesta.');
    return answerPregunta(q.id, answer);
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!mutation.isPending) mutation.mutate(undefined, { onSuccess: onSent });
  };
  return (
    <article className="card question">
      <p className="eyebrow">{q.agent_label}</p>
      <h2>{q.question}</h2>
      <p className="muted">{q.purpose}</p>
      {voice ? (
        <VoiceAnswer questionId={q.id} onClose={() => setVoice(false)} />
      ) : (
        <form onSubmit={submit} data-unsaved={Boolean(text || value)} aria-busy={mutation.isPending}>
          {q.kind === 'confirm' ? (
            <>
              <p>{String(q.proposed_value?.texto || 'Confirma la información propuesta.')}</p>
              <label htmlFor={id}>Corrección (opcional)</label>
              <textarea id={id} value={text} onChange={(e) => setText(e.target.value)} />
            </>
          ) : q.answer_type === 'choice' || q.answer_type === 'yes_no' ? (
            <label>
              Tu respuesta
              <select required value={value} onChange={(e) => setValue(e.target.value)}>
                <option value="">Elige una opción</option>
                {(q.answer_type === 'yes_no' ? ['si', 'no'] : q.options).map((o) => (
                  <option value={o} key={o}>
                    {o === 'si' ? 'Sí' : o === 'no' ? 'No' : o}
                  </option>
                ))}
              </select>
            </label>
          ) : q.answer_type === 'number' || q.answer_type === 'date' ? (
            <label>
              Tu respuesta
              <input
                type={q.answer_type}
                step={q.answer_type === 'number' ? 'any' : undefined}
                required
                value={value}
                onChange={(e) => setValue(e.target.value)}
              />
            </label>
          ) : (
            <label htmlFor={id}>
              Tu respuesta
              <textarea
                id={id}
                required
                maxLength={4000}
                rows={4}
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder="Cuéntale al equipo…"
              />
            </label>
          )}
          <p className="small muted">Se guarda como información privada para el equipo.</p>
          <div className="actions">
            <button className="primary" disabled={!buildAnswer(q, value, text, false) || mutation.isPending}>
              {mutation.isPending ? 'Enviando…' : q.kind === 'confirm' ? 'Confirmar respuesta' : 'Enviar respuesta'}
            </button>
            <button type="button" disabled={mutation.isPending} onClick={() => setVoice(true)}>
              Responder con voz
            </button>
          </div>
          <ErrorNote error={mutation.error} />
        </form>
      )}
    </article>
  );
}
export function Preguntas() {
  const query = useQuery({
    queryKey: empleoKeys.preguntas,
    queryFn: empleoApi.preguntas,
  });
  const [sent, setSent] = useState(false);
  return (
    <Page title="Preguntas" subtitle="Tu turno: lo que el equipo necesita saber de ti.">
      <p role="status">{sent ? 'Respuesta enviada al equipo.' : ''}</p>
      <QueryState query={query} />
      {query.data?.length === 0 && <Empty>Estás al día. No tienes preguntas pendientes.</Empty>}
      <div className="stack">
        {query.data?.map((q) => (
          <Pregunta question={q} key={q.id} onSent={() => setSent(true)} />
        ))}
      </div>
    </Page>
  );
}

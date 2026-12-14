// «Revisiones y resultados» of Personas › Referentes, as the native app: one toggle button that shows or hides the last
// two monthly reviews (the dossier, the changes and the experiments).
import { useId, useState } from 'react';
import { useReferentReviews } from '../../../../compartido/src/api/referentes';
import { Button, ErrorRetry, ExternalLink } from '../../components/ui';

export function ReferentHistory({ account }: { account: string }) {
  const query = useReferentReviews(account);
  const [open, setOpen] = useState(false);
  const panelId = useId();
  return (
    <div className="ref-history">
      <Button block aria-expanded={open} aria-controls={panelId} onClick={() => setOpen(!open)}>
        {open ? 'Ocultar revisiones' : 'Revisiones y resultados'}
      </Button>
      <ErrorRetry error={query.error} onRetry={() => void query.refetch()} />
      {open ? (
        <div id={panelId} className="ref-reviews">
          {query.data?.slice(0, 2).map((review) => (
            <div key={review.id} className="ref-review">
              <p className="persona-text">
                Revisión {review.month} · {review.dossier.status ?? review.state}
              </p>
              <p className="persona-meta">{review.dossier.summary}</p>
              {review.dossier.sources?.map((source) => (
                <p key={source.id} className="persona-meta">
                  <ExternalLink href={source.url}>{source.title}</ExternalLink> · {source.retrieved_at}
                </p>
              ))}
              {review.changes.map((change) => (
                <p key={change.id} className="persona-meta">
                  {change.proposal.incoming?.display_name ?? 'Baja de referente'}: {change.state === 'aplicada_por_plazo' ? 'Aplicada por plazo autorizado' : change.state} {change.conflict} ·{' '}
                  {change.proposal.reason}
                </p>
              ))}
              {review.experiments.map((exp) => (
                <div key={exp.id}>
                  <p className="persona-meta">Experimento: {exp.results.final?.outcome ?? exp.state}</p>
                  {exp.results.final ? (
                    <p className="persona-meta">
                      Personas con encaje por semana: base {exp.results.final.base_fit_week}, foco {exp.results.final.focus_fit_week}. {exp.results.final.limitations}
                    </p>
                  ) : null}
                </div>
              ))}
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}

// Resultados › «Revisión mensual» (?pestana=mensual, and /resultados#revision-mensual from its notification and from
// «Ver la revisión» in Tu turno): the monthly review of the results analyst (GET /resultados/revision-mensual), as the
// native app's RevisionMensual.tsx. Gustavo reads what happened in the month, what worked, what did not and what came of
// last month's changes, and decides each proposed strategy change apart: «Aprobar», «Editar y aprobar» or «Rechazar»,
// with the texts, the 600-character limit and the toasts of its Tu turno card (compartido/src/logic/revisionMensual.ts,
// which turnoCard.ts also reads) and the same confirmation sheet (ConfirmModal); an approved one can be reverted here,
// after confirming. A decision is sent as soon as it is confirmed; if it fails the error stays in the sheet (or under
// the buttons) and confirming again retries. «Generar ahora» is paid: it sits behind its cost, sends one request per
// confirmation with a `request_id` per intent, and never runs by itself.
// RevisionResumen is its teaser in «Panorama», under the weekly summary.
import { useEffect, useRef, useState } from 'react';
import {
  APPROVE_HINT,
  automaticSentence,
  baselineText,
  changeBadge,
  changeToast,
  decidedSentence,
  EDIT_CHANGE_TEXT,
  EMPTY_TITLE,
  emptyText,
  evidenceLines,
  generateCost,
  generateText,
  generatingText,
  metricName,
  outcomeFigures,
  partialSentence,
  pendingSentence,
  REJECT_CHANGE_TEXT,
  REVERT_CHANGE_TEXT,
  REVIEW_LISTS,
  REVIEW_STATE_BADGE,
  reviewFooter,
  reviewItems,
  reviewLines,
  reviewPhrase,
  REVISION_ANCHOR,
  STRATEGY_CHANGE_MAX,
  verdictBadge,
} from '../../../../compartido/src/logic/revisionMensual';
import { newRequestId, RESUMEN_ROLE, RESUMEN_ROLE_NAME, RESUMEN_SPRITE } from '../../../../compartido/src/logic/resultados';
import { useCambioEstrategia, useGenerarRevision, useRevisionMensual, useRevisionVista, type CambioDecision } from '../../api/hooks';
import type { MonthlyReview, MonthlyReviewGenerate, StrategyChange } from '../../api/types';
import { IconChevronDown } from '../../components/icons';
import { AgentPortrait, Badge, Button, Card, ConfirmModal, EmptyState, ErrorRetry, Note, Section, Skeleton, useToast } from '../../components/ui';
import { Items } from './ResumenSemanal';

function Lines({ title, lines }: { title: string; lines: string[] }) {
  if (!lines.length) return null;
  return (
    <div>
      <h4 className="res-resumen-heading">{title}</h4>
      <ul className="res-lines">
        {lines.map((line, index) => (
          <li key={index}>{`• ${line}`}</li>
        ))}
      </ul>
    </div>
  );
}

/** «Qué pasó con los cambios del mes anterior»: each approved change with its verdict. */
function PreviousChanges({ review }: { review: MonthlyReview }) {
  const previous = Array.isArray(review.cambios_previos) ? review.cambios_previos : [];
  if (!previous.length) return null;
  return (
    <div className="res-resumen-list" data-testid="revision-cambios-previos">
      <h4 className="res-resumen-heading">Qué pasó con los cambios del mes anterior</h4>
      <ul className="res-previos">
        {previous.map((change, index) => {
          const verdict = verdictBadge(change.veredicto);
          return (
            <li key={change.id || index} data-testid={`revision-previo-${change.id || index}`}>
              <span className="res-previo-head">
                <span>{change.titulo}</span>
                <Badge tone={verdict.tone}>{verdict.label}</Badge>
              </span>
              {change.texto ? <span className="res-muted">{change.texto}</span> : null}
              {change.cifra ? <span className="res-resumen-cifra">Dato: {change.cifra}</span> : null}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/** The report: the three lists, what cannot be concluded yet, last month's changes and the data warnings. */
function ReviewBody({ review }: { review: MonthlyReview }) {
  const warnings = reviewLines(review.advertencias);
  const notices = reviewLines(review.avisos);
  return (
    <>
      <div className="res-resumen-grid">
        {REVIEW_LISTS.map((list) => (
          <Items key={list.key} title={list.title} items={reviewItems(review, list.key)} empty={list.empty} />
        ))}
      </div>
      <Lines title="Lo que todavía no se puede concluir" lines={reviewLines(review.no_concluyente)} />
      <PreviousChanges review={review} />
      {warnings.length ? (
        <Note tone="warn" role={null} title="Advertencias">
          <ul className="res-resumen-warnings">
            {warnings.map((warning, index) => (
              <li key={index}>{`• ${warning}`}</li>
            ))}
          </ul>
        </Note>
      ) : null}
      {notices.length ? (
        <details className="fold">
          <summary>
            Avisos sobre los datos · {notices.length}
            <IconChevronDown size={20} />
          </summary>
          <div className="fold-body">
            <ul className="res-lines res-muted">
              {notices.map((notice, index) => (
                <li key={index}>{`• ${notice}`}</li>
              ))}
            </ul>
          </div>
        </details>
      ) : null}
    </>
  );
}

/** The «Nueva» and «Parcial» chips of a review. */
function ReviewBadges({ review }: { review: MonthlyReview }) {
  const badge = REVIEW_STATE_BADGE[review.state] ?? null;
  if (!review.partial && !badge) return null;
  return (
    <>
      {review.partial ? <Badge tone="warn">Parcial</Badge> : null}
      {badge ? <Badge tone={badge.tone}>{badge.label}</Badge> : null}
    </>
  );
}

function PartialLine({ review }: { review: MonthlyReview }) {
  const partial = partialSentence(review);
  return partial ? (
    <p className="res-muted" data-testid="revision-parcial">
      {partial}
    </p>
  ) : null;
}

function ReviewCard({ review }: { review: MonthlyReview }) {
  return (
    <Card as="article" className="res-resumen-card" eyebrow={review.label} title={review.titular || undefined} titleAs="h3" badges={<ReviewBadges review={review} />} footer={reviewFooter(review)}>
      <PartialLine review={review} />
      <AgentPortrait role={RESUMEN_ROLE} showName name={RESUMEN_ROLE_NAME} />
      {review.metodo ? <p className="res-muted">{review.metodo}</p> : null}
      <ReviewBody review={review} />
    </Card>
  );
}

type Asking = 'editar' | 'rechazar' | 'revertir';

/** One proposed change: what it says, why, what it rests on and how it will be measured; his decision or its result. */
function ChangeCard({ change }: { change: StrategyChange }) {
  const decide = useCambioEstrategia();
  const toast = useToast();
  const [asking, setAsking] = useState<Asking | null>(null);
  // A second tap while the first decision is on its way sends nothing.
  const sending = useRef(false);
  const badge = changeBadge(change);
  const decided = decidedSentence(change);
  const evidence = evidenceLines(change);
  const metric = metricName(change);
  const baseline = baselineText(change);
  const outcome = change.outcome ?? null;
  const verdict = outcome ? verdictBadge(outcome.veredicto) : null;
  const figures = outcome ? outcomeFigures(outcome) : null;
  const approved = change.state === 'aprobado';
  const busy = decide.isPending;

  const run = (input: CambioDecision) => {
    if (sending.current) return;
    sending.current = true;
    decide
      .mutateAsync(input)
      .then((answer) => {
        setAsking(null);
        toast.show(changeToast(input.decision, answer));
      })
      .catch(() => {
        // Shown in the sheet, or under the buttons («Aprobar» asks nothing first). Confirming again retries.
      })
      .finally(() => {
        sending.current = false;
      });
  };
  const ask = (next: Asking) => {
    decide.reset();
    setAsking(next);
  };
  const close = () => {
    setAsking(null);
    decide.reset();
  };

  return (
    <>
      <Card as="article" className="res-cambio" data-testid={`revision-cambio-${change.id}`} title={change.title} titleAs="h3" badges={<Badge tone={badge.tone}>{badge.label}</Badge>}>
        {decided ? (
          <div className="res-cambio-block">
            <p className="res-muted">{decided}</p>
            {approved && change.final_text ? <blockquote className="quote">{change.final_text}</blockquote> : null}
            {approved && change.final_text && change.proposal && change.final_text !== change.proposal ? (
              <p className="res-muted">{`Propuesta original: «${change.proposal}»`}</p>
            ) : null}
            {change.decision_note ? <p className="res-muted">{`Tu nota: ${change.decision_note}`}</p> : null}
          </div>
        ) : null}
        {!approved && change.proposal ? <blockquote className="quote">{change.proposal}</blockquote> : null}
        {change.reason ? (
          <div className="res-cambio-block">
            <h4 className="res-resumen-heading">Por qué</h4>
            <p>{change.reason}</p>
          </div>
        ) : null}
        {evidence.length ? (
          <div className="res-cambio-block">
            <h4 className="res-resumen-heading">En qué se basa</h4>
            {evidence.map((line, index) => (
              <div key={index}>
                {line.cifra ? <p className="res-resumen-cifra res-cifra-strong">{`Dato: ${line.cifra}`}</p> : null}
                {line.comparado ? <p className="res-resumen-cifra">{`Comparado con: ${line.comparado}`}</p> : null}
              </div>
            ))}
          </div>
        ) : null}
        {change.expected ? (
          <div className="res-cambio-block">
            <h4 className="res-resumen-heading">Qué se espera</h4>
            <p>{change.expected}</p>
          </div>
        ) : null}
        {metric ? (
          <div className="res-cambio-block">
            <p className="res-muted">{`Se medirá con: ${metric}`}</p>
            {baseline ? <p className="res-muted">{baseline}</p> : null}
          </div>
        ) : null}
        {outcome && verdict ? (
          <div className="res-cambio-block" data-testid={`cambio-resultado-${change.id}`}>
            <span className="res-previo-head">
              <h4 className="res-resumen-heading">Qué pasó después</h4>
              <Badge tone={verdict.tone}>{verdict.label}</Badge>
            </span>
            {outcome.texto ? <p>{outcome.texto}</p> : null}
            {figures ? <p className="res-muted">{figures}</p> : null}
          </div>
        ) : null}
        {change.can_decide ? (
          <div className="res-cambio-actions">
            <p className="res-muted">{APPROVE_HINT}</p>
            <Button variant="primary" disabled={busy} loading={busy && !asking} onClick={() => run({ changeId: change.id, decision: 'aprobar' })} data-testid={`cambio-aprobar-${change.id}`}>
              Aprobar
            </Button>
            <Button disabled={busy} onClick={() => ask('editar')} data-testid={`cambio-editar-${change.id}`}>
              Editar y aprobar
            </Button>
            <Button variant="danger" disabled={busy} onClick={() => ask('rechazar')} data-testid={`cambio-rechazar-${change.id}`}>
              Rechazar
            </Button>
          </div>
        ) : null}
        {change.can_revert ? (
          <div className="res-cambio-actions">
            <Button variant="danger" disabled={busy} onClick={() => ask('revertir')} data-testid={`cambio-revertir-${change.id}`}>
              Revertir
            </Button>
          </div>
        ) : null}
        <ErrorRetry error={asking ? null : decide.error} />
      </Card>
      {asking === 'editar' ? (
        <ConfirmModal
          title="Editar y aprobar"
          confirmLabel="Aprobar"
          note="required"
          noteLabel="Texto del cambio"
          initialNote={change.proposal}
          noteMax={STRATEGY_CHANGE_MAX}
          busy={busy}
          error={decide.error}
          onClose={close}
          onConfirm={(text) => run({ changeId: change.id, decision: 'aprobar', text })}
        >
          <p>{EDIT_CHANGE_TEXT}</p>
        </ConfirmModal>
      ) : null}
      {asking === 'rechazar' ? (
        <ConfirmModal
          title="Rechazar el cambio"
          confirmLabel="Rechazar"
          tone="danger"
          note="optional"
          noteLabel="Motivo"
          busy={busy}
          error={decide.error}
          onClose={close}
          onConfirm={(note) => run({ changeId: change.id, decision: 'rechazar', note })}
        >
          <p>{REJECT_CHANGE_TEXT}</p>
        </ConfirmModal>
      ) : null}
      {asking === 'revertir' ? (
        <ConfirmModal title="Revertir el cambio" confirmLabel="Revertir" tone="danger" busy={busy} error={decide.error} onClose={close} onConfirm={() => run({ changeId: change.id, decision: 'revertir' })}>
          <p>{REVERT_CHANGE_TEXT}</p>
          {change.final_text ? <blockquote className="quote">{change.final_text}</blockquote> : null}
        </ConfirmModal>
      ) : null}
    </>
  );
}

/** «Cambios propuestos»: up to three, each decided apart. */
function Changes({ review }: { review: MonthlyReview }) {
  const changes = Array.isArray(review.changes) ? review.changes : [];
  return (
    <Section label="Cambios propuestos" intro={pendingSentence(review)} className="res-cambios">
      {changes.map((change) => (
        <ChangeCard key={change.id} change={change} />
      ))}
    </Section>
  );
}

/** «Generar ahora» behind the cost confirmation (POST /resultados/revision-mensual/generar). */
function Generate({ offer }: { offer: MonthlyReviewGenerate }) {
  const generate = useGenerarRevision();
  const [asking, setAsking] = useState(false);
  // One id per intent: a retry after a network error never queues a second review.
  const [requestId, setRequestId] = useState<string | undefined>(undefined);
  // One request per confirmation: a second tap while it is on its way sends nothing.
  const sending = useRef(false);
  if (generate.isSuccess || offer.pending) return <Note tone="info">{generatingText(offer)}</Note>;
  if (!offer.available) return null;
  const open = () => {
    generate.reset();
    setRequestId(newRequestId());
    setAsking(true);
  };
  const confirm = () => {
    if (sending.current) return;
    sending.current = true;
    generate.mutate(requestId, {
      onSuccess: () => setAsking(false),
      onSettled: () => {
        sending.current = false;
      },
    });
  };
  return (
    <div className="res-resumen-generate">
      {offer.last_error ? (
        <Note tone="warn" role={null} title="El último intento no terminó">
          {offer.last_error}
        </Note>
      ) : null}
      <Button variant="secondary" onClick={open} data-testid="revision-generar">
        Generar ahora
      </Button>
      {asking ? (
        <ConfirmModal title="Generar la revisión mensual" confirmLabel="Generar" busy={generate.isPending} error={generate.error} onClose={() => setAsking(false)} onConfirm={confirm}>
          <p>{generateText(offer)}</p>
          <Note tone="warn" role={null}>
            {generateCost(offer)}
          </Note>
        </ConfirmModal>
      ) : null}
    </div>
  );
}

/** One previous month, folded: its label and headline; open, the report and its changes (an approved one can still be
 * reverted). */
function Month({ review }: { review: MonthlyReview }) {
  const changes = Array.isArray(review.changes) ? review.changes : [];
  return (
    <li>
      <details className="fold">
        <summary>
          <span className="res-resumen-week">
            <span className="res-muted">{review.label}</span>
            {review.titular ? <span>{review.titular}</span> : null}
          </span>
          {review.partial ? <Badge tone="warn">Parcial</Badge> : null}
          <IconChevronDown size={20} />
        </summary>
        <div className="fold-body">
          <ReviewBody review={review} />
          {changes.map((change) => (
            <ChangeCard key={change.id} change={change} />
          ))}
          <p className="res-muted">{reviewFooter(review)}</p>
        </div>
      </details>
    </li>
  );
}

function PreviousMonths({ reviews }: { reviews: MonthlyReview[] }) {
  if (!reviews.length) return null;
  return (
    <details className="fold res-resumen-previous">
      <summary>
        Ver meses anteriores · {reviews.length}
        <IconChevronDown size={20} />
      </summary>
      <div className="fold-body">
        <ul className="res-resumen-weeks">
          {reviews.map((review) => (
            <Month key={review.id} review={review} />
          ))}
        </ul>
      </div>
    </details>
  );
}

/** The tab «Revisión mensual» of Resultados. */
export function RevisionMensual() {
  const query = useRevisionMensual();
  const seen = useRevisionVista();
  const data = query.data;
  const latest = data?.latest ?? null;
  const markedSeen = useRef<string | null>(null);

  // nuevo → visto once the review is on screen.
  const latestId = latest?.id;
  const latestState = latest?.state;
  const markSeen = seen.mutate;
  useEffect(() => {
    if (!latestId || latestState !== 'nuevo' || markedSeen.current === latestId) return;
    markedSeen.current = latestId;
    markSeen(latestId);
  }, [latestId, latestState, markSeen]);

  let content;
  if (!data) {
    content = query.isError ? (
      <ErrorRetry title="No se pudo cargar la revisión mensual" error={query.error} onRetry={() => void query.refetch()} />
    ) : (
      <Skeleton variant="card" label="Cargando la revisión mensual…" />
    );
  } else {
    const offer = data.generate;
    const missingMonth = offer.available || offer.pending ? offer : null;
    content = (
      <>
        {latest ? (
          <>
            {missingMonth && latest.month_start !== offer.month_start ? (
              <Note tone="info" role={null}>{`Aún no está ${reviewPhrase(offer.label)}.${automaticSentence(offer)}`}</Note>
            ) : null}
            {missingMonth ? <Generate offer={offer} /> : null}
            <ReviewCard review={latest} />
            <Changes review={latest} />
          </>
        ) : (
          <Card>
            <EmptyState title={EMPTY_TITLE} sprite={RESUMEN_SPRITE} align="start" action={missingMonth ? <Generate offer={offer} /> : undefined}>
              <p>{emptyText(offer)}</p>
              {!missingMonth && offer.reason ? <p>{offer.reason}</p> : null}
            </EmptyState>
          </Card>
        )}
        <PreviousMonths reviews={Array.isArray(data.previous) ? data.previous : []} />
      </>
    );
  }

  return (
    <div id={REVISION_ANCHOR} className="res-revision" data-testid="revision-mensual">
      {content}
    </div>
  );
}

/** Its teaser at the top of «Panorama», under the weekly summary: only once there is a review. */
export function RevisionResumen({ onOpen }: { onOpen: () => void }) {
  const query = useRevisionMensual();
  const latest = query.data?.latest ?? null;
  if (!latest) return null;
  return (
    <div data-testid="revision-mensual-resumen">
      <Section label="Revisión mensual" className="res-section">
        <Card as="article" eyebrow={latest.label} title={latest.titular || undefined} titleAs="h3" badges={<ReviewBadges review={latest} />} className="res-resumen-card">
          <PartialLine review={latest} />
          <p className="res-muted">{pendingSentence(latest)}</p>
          <div className="res-resumen-actions">
            <Button variant="secondary" onClick={onOpen} data-testid="revision-mensual-abrir">
              Ver la revisión
            </Button>
          </div>
        </Card>
      </Section>
    </div>
  );
}

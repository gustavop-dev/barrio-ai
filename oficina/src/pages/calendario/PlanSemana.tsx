// «La semana» (Calendario › Semana; the app's movil/src/calendario/PlanSemana.tsx, docs/plan-estrategia-semanal.md): the
// GASP type of each day of the week on screen, the idea the director planned for it, what the reader needs and the
// audience signal behind it, the warnings of the mix and the four-week share. Gustavo changes a day's type, swaps two
// days or discards an idea in a sheet; «Volver a planear» is one paid call of the director, asked with its cost first and
// never on its own. A week that already passed is not shown: the calendar tells what went out.
import { useEffect, useId, useRef, useState } from 'react';
import {
  GASP_LABEL,
  GASP_PURPOSE,
  GASP_TYPES,
  useCambiarDia,
  useMoverDias,
  usePlanearSemana,
  useSemana,
  type GaspType,
  type PlanDay,
  type WeekPlan,
} from '../../api/estrategia';
import { Badge, Button, Card, ConfirmModal, ErrorRetry, Modal, Note, Skeleton, useToast } from '../../components/ui';
import { formatUsd } from '../../lib/format';
import { evidenceLine, monthLine, PLAN_STATE_NOTE } from '../../../../compartido/src/logic/estrategia';
import { newRequestId } from '../../../../compartido/src/logic/resultados';
import { longDayTitle, shortDay, weekDays } from './dates';

function DayRow({ day, onPick }: { day: PlanDay; onPick: (day: PlanDay) => void }) {
  const evidence = evidenceLine(day);
  return (
    <li>
      <button
        type="button"
        className="plan-day"
        data-testid={`plan-dia-${day.date}`}
        aria-label={`${longDayTitle(day.date)}, post de ${day.label.toLowerCase()}${day.idea ? `: ${day.idea}` : ''}`}
        aria-haspopup="dialog"
        onClick={() => onPick(day)}
      >
        <span className="plan-letter" aria-hidden="true">
          {day.type}
        </span>
        <span className="plan-day-text">
          <span className="t-detalle text-suave">
            {shortDay(day.date)} · {day.label}
            {day.owner_edited ? ' · lo cambiaste tú' : ''}
          </span>
          <span className="cal-clamp" lang={day.idea ? 'en' : undefined}>
            {day.idea ?? GASP_PURPOSE[day.type]}
          </span>
          {day.reader_need ? <span className="t-detalle text-suave cal-clamp">Para el lector: {day.reader_need}</span> : null}
          {evidence ? (
            <span className="t-detalle text-suave cal-clamp" data-testid={`plan-senal-${day.date}`}>
              {evidence}
            </span>
          ) : null}
          {PLAN_STATE_NOTE[day.state] ? <span className="t-detalle text-suave">{PLAN_STATE_NOTE[day.state]}</span> : null}
        </span>
      </button>
    </li>
  );
}

/** A radio group whose choice acts at once (a day's type, the day to swap with). */
function Choices<V extends string>({
  legend,
  options,
  value,
  disabled,
  onChange,
  testId,
}: {
  legend: string;
  options: { value: V; label: string; hint?: string | null }[];
  value: V | null;
  disabled: boolean;
  onChange: (value: V) => void;
  testId: string;
}) {
  const name = useId();
  return (
    <fieldset className="plan-choices" disabled={disabled} data-testid={testId}>
      <legend className="section-label">{legend}</legend>
      {options.map((option) => (
        <label key={option.value} className="plan-choice">
          <input type="radio" name={name} value={option.value} checked={value === option.value} onChange={() => onChange(option.value)} />
          <span className="plan-choice-text">
            <span>{option.label}</span>
            {option.hint ? <span className="t-detalle text-suave">{option.hint}</span> : null}
          </span>
        </label>
      ))}
    </fieldset>
  );
}

/** The sheet of one day: its type, a swap with another day of the week and «Descartar la idea». */
function DaySheet({ plan, day, onClose }: { plan: WeekPlan; day: PlanDay; onClose: () => void }) {
  const cambiar = useCambiarDia();
  const mover = useMoverDias();
  const toast = useToast();
  const busy = cambiar.isPending || mover.isPending;
  const error = cambiar.error ?? mover.error;
  const others = plan.days.filter((other) => other.date !== day.date && other.editable);
  const done = (message: string) => {
    toast.show(message);
    onClose();
  };
  // A failure is said at the top of the sheet and brought into view: on a phone the sheet is taller than the screen
  // and at its foot the error went unseen (QA at 390×844). Each action clears the other's old error.
  const errorBox = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (error) errorBox.current?.scrollIntoView?.({ block: 'nearest' });
  }, [error]);
  const change = (variables: Parameters<typeof cambiar.mutate>[0], message: string) => {
    mover.reset();
    cambiar.mutate(variables, { onSuccess: () => done(message) });
  };
  return (
    <Modal title={longDayTitle(day.date)} onClose={onClose} busy={busy}>
      <div className="plan-sheet" data-testid="plan-dia-hoja">
        {error ? (
          <div ref={errorBox} data-testid="plan-dia-error">
            <ErrorRetry error={error} />
          </div>
        ) : null}
        {day.editable ? (
          <>
            <Choices<GaspType>
              legend="Tipo del día"
              testId="plan-tipo"
              disabled={busy}
              value={day.type}
              options={GASP_TYPES.map((type) => ({ value: type, label: GASP_LABEL[type], hint: GASP_PURPOSE[type] }))}
              onChange={(tipo) => {
                if (tipo === day.type) return;
                change({ dia: day.date, tipo }, `El ${shortDay(day.date)} es de ${GASP_LABEL[tipo].toLowerCase()}`);
              }}
            />
            {day.idea ? <p className="t-detalle text-suave">Si cambias el tipo, su idea queda apartada para otro día.</p> : null}
            {others.length ? (
              <Choices<string>
                legend="Cambiar con otro día"
                testId="plan-mover"
                disabled={busy}
                value={null}
                options={others.map((other) => ({ value: other.date, label: `${shortDay(other.date)} · ${other.label}`, hint: other.idea }))}
                onChange={(hasta) => {
                  cambiar.reset();
                  mover.mutate({ desde: day.date, hasta }, { onSuccess: () => done('Días cambiados') });
                }}
              />
            ) : null}
            {day.idea && day.state === 'planned' ? (
              <Button
                variant="ghost"
                disabled={busy}
                data-testid="plan-descartar"
                onClick={() => change({ dia: day.date, descartar_idea: true }, 'Idea descartada')}
              >
                Descartar la idea
              </Button>
            ) : null}
          </>
        ) : (
          <p className="text-suave">Ese día ya pasó o su post ya está preparado: su tipo no cambia.</p>
        )}
      </div>
    </Modal>
  );
}

/** «Volver a planear» behind the cost confirmation (POST /estrategia/planear): a paid call, only when he confirms. */
function Regenerate({ plan }: { plan: WeekPlan }) {
  const planear = usePlanearSemana();
  const [asking, setAsking] = useState(false);
  // One id per intent: a retry after a network error never queues a second plan.
  const [requestId, setRequestId] = useState<string | undefined>(undefined);
  if (plan.regenerate.pending || planear.isSuccess) {
    return <Note tone="info">El director está planeando la semana. Tarda uno o dos minutos y aparecerá aquí.</Note>;
  }
  if (!plan.regenerate.available) return null;
  return (
    <>
      <Button
        variant="secondary"
        block
        data-testid="plan-volver-a-planear"
        onClick={() => {
          planear.reset();
          setRequestId(newRequestId());
          setAsking(true);
        }}
      >
        {plan.state === 'planeada' ? 'Volver a planear' : 'Planear la semana'}
      </Button>
      {asking ? (
        <ConfirmModal
          title="Planear la semana"
          confirmLabel="Planear"
          busy={planear.isPending}
          error={planear.error}
          onClose={() => setAsking(false)}
          onConfirm={() => planear.mutate({ semana: plan.week_start, requestId }, { onSuccess: () => setAsking(false) })}
        >
          <p>El director planea la idea de cada día dentro de su tipo, con lo que pide la audiencia. Lo que cambiaste se queda.</p>
          <Note tone="warn" role={null}>
            {`Tiene coste: unos ${formatUsd(plan.regenerate.estimated_usd)} (como mucho ${formatUsd(plan.regenerate.max_usd)}).`}
          </Note>
        </ConfirmModal>
      ) : null}
    </>
  );
}

/** «La semana» of the week holding `fecha`; nothing for a week that already passed or with the strategy off. */
export function PlanSemana({ fecha, today }: { fecha: string; today: string }) {
  const days = weekDays(fecha);
  const past = days[days.length - 1]! < today;
  const query = useSemana(past ? today : fecha);
  const [editing, setEditing] = useState<string | null>(null);
  const titleId = useId();
  if (past) return null;
  const plan = query.data;
  if (query.isPending) return <Skeleton variant="card" label="Cargando la semana…" />;
  if (!plan || !plan.enabled) return null;
  const day = editing ? plan.days.find((item) => item.date === editing) : undefined;
  return (
    <Card as="section" className="plan-semana" aria-labelledby={titleId} data-testid="plan-semana">
      <div className="plan-head">
        <h2 className="t-subtitulo" id={titleId}>
          La semana
        </h2>
        <Badge tone={plan.state === 'planeada' ? 'info' : 'muted'}>{plan.state_label}</Badge>
      </div>
      <p className="t-detalle text-suave">{plan.summary ?? 'Cada día tiene un tipo. El director planea las ideas el domingo; mientras tanto decide cada día.'}</p>
      <ul className="plan-days">
        {plan.days.map((item) => (
          <DayRow key={item.date} day={item} onPick={(picked) => setEditing(picked.date)} />
        ))}
      </ul>
      {plan.warnings.slice(0, 3).map((warning) => (
        <Note key={warning} tone="warn" role={null}>
          {warning}
        </Note>
      ))}
      <p className="t-detalle text-suave" data-testid="plan-mes">
        En cuatro semanas: {monthLine(plan)}
      </p>
      {plan.kept_ideas.length ? (
        <details className="cal-all plan-kept">
          <summary>Ideas apartadas · {plan.kept_ideas.length}</summary>
          <ul className="plan-kept-list">
            {plan.kept_ideas.map((idea) => (
              <li key={`${idea.date}-${idea.idea}`} className="text-suave">
                {GASP_LABEL[idea.type] ?? idea.type}: <span lang="en">{idea.idea}</span>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
      <Regenerate plan={plan} />
      {day ? <DaySheet plan={plan} day={day} onClose={() => setEditing(null)} /> : null}
    </Card>
  );
}

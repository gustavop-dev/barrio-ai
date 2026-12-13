import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useRef, useState, type DragEvent, type TouchEvent } from 'react';
import { Link } from 'react-router-dom';
import { useUpdateOportunidad } from '../../api/hooks';
import type { Opportunity, OpportunityStage } from '../../api/types';
import { OPPORTUNITY_STAGES } from '../../api/types';
import { IconChevronDown, IconPlus } from '../../components/icons';
import { Avatar, Badge, Button, EmptyState, ErrorRetry, Skeleton, useToast } from '../../components/ui';
import { broughtByText, nextActionText, stageGroups, undoFailedToast } from '../../../../compartido/src/logic/barrio';
import type { DropZone } from '../../../../compartido/src/logic/drag';
import { OPPORTUNITY_BOARD_KEY, useOpportunityBoard } from './api';
import { BOARD_STAGES, daysInStage, longDate, MODALITY_SHORT, OPPORTUNITY_STAGE_LABEL } from './labels';
import { OportunidadForm } from './OportunidadForm';
import { useMediaQuery, WIDE } from './useMediaQuery';
import { useTouchDrag } from './useTouchDrag';

const BOARD_KEY = OPPORTUNITY_BOARD_KEY;

/** Read by the phone's cards: the long press is the alternative to the «Etapa» selector. */
const DRAG_HINT_ID = 'opp-drag-hint';

function PersonName({ opportunity, interactive = true }: { opportunity: Opportunity; interactive?: boolean }) {
  const name = opportunity.person || opportunity.person_name || 'Sin nombre';
  if (opportunity.contact && interactive) {
    return (
      <Link className="opp-name" to={`/personas/${encodeURIComponent(opportunity.contact.id)}`}>
        {name}
      </Link>
    );
  }
  return <span className="opp-name plain">{name}</span>;
}

interface CardProps {
  opportunity: Opportunity;
  onMove: (opportunity: Opportunity, stage: OpportunityStage) => void;
  onEdit: (opportunity: Opportunity) => void;
  /** The desktop board's mouse drag (HTML5). */
  draggable?: boolean;
  /** The phone's long-press drag: its touch start, and whether this card is the one lifted (dimmed). */
  touch?: { onTouchStart: (event: TouchEvent<HTMLElement>) => void; onContextMenu: (event: { preventDefault: () => void }) => void; lifted: boolean };
}

function OpportunityCard({ opportunity, onMove, onEdit, draggable = false, touch }: CardProps) {
  const name = opportunity.person || opportunity.person_name || 'Sin nombre';
  return (
    <article
      className={['opp-card', touch ? 'touch-drag' : '', touch?.lifted ? 'lifted' : ''].filter(Boolean).join(' ')}
      draggable={draggable || undefined}
      onDragStart={
        draggable
          ? (event: DragEvent) => {
              event.dataTransfer.setData('text/plain', opportunity.id);
              event.dataTransfer.effectAllowed = 'move';
            }
          : undefined
      }
      onTouchStart={touch?.onTouchStart}
      onContextMenu={touch?.onContextMenu}
      aria-label={`${name}, ${OPPORTUNITY_STAGE_LABEL[opportunity.stage]}`}
      aria-describedby={touch ? DRAG_HINT_ID : undefined}
    >
      <CardBody opportunity={opportunity} />
      <label className="opp-stage">
        <span>
          Etapa <span className="vh">de {name}</span>
        </span>
        <select value={opportunity.stage} onChange={(event) => onMove(opportunity, event.target.value as OpportunityStage)}>
          {OPPORTUNITY_STAGES.map((stage) => (
            <option key={stage} value={stage}>
              {OPPORTUNITY_STAGE_LABEL[stage]}
            </option>
          ))}
        </select>
      </label>
      <Button variant="ghost" size="small" className="opp-edit" onClick={() => onEdit(opportunity)}>
        Editar <span className="vh">la oportunidad con {name}</span>
      </Button>
    </article>
  );
}

/** What a card shows, without its controls: the card itself and the copy lifted under the finger. */
function CardBody({ opportunity, ghost = false }: { opportunity: Opportunity; ghost?: boolean }) {
  const next = nextActionText(opportunity);
  const brought = broughtByText(opportunity);
  const name = opportunity.person || opportunity.person_name || 'Sin nombre';
  return (
    <>
      <div className="opp-card-head">
        <Avatar name={name} />
        <div className="opp-card-who">
          <PersonName opportunity={opportunity} interactive={!ghost} />
          {opportunity.company ? <p className="opp-sub">{opportunity.company}</p> : null}
          {brought ? <p className="opp-sub">{brought}</p> : null}
        </div>
        <Badge tone="muted">{MODALITY_SHORT[opportunity.modality] ?? opportunity.modality}</Badge>
      </div>
      {next ? (
        <div className="opp-next">
          <p className="opp-label">Siguiente acción</p>
          <p>{next}</p>
        </div>
      ) : null}
      {daysInStage(opportunity.days_in_stage) ? <p className="opp-sub">{daysInStage(opportunity.days_in_stage)}</p> : null}
    </>
  );
}

function ClosedList({ items, onEdit }: { items: Opportunity[]; onEdit: (opportunity: Opportunity) => void }) {
  if (!items.length) return null;
  return (
    <details className="opp-closed">
      <summary>
        Cerradas sin acuerdo · {items.length}
        <IconChevronDown size={20} />
      </summary>
      <ul className="opp-closed-list">
        {items.map((opportunity) => {
          const name = opportunity.person || opportunity.person_name || 'Sin nombre';
          const meta = [opportunity.company, MODALITY_SHORT[opportunity.modality], opportunity.closed_at ? `cerrada el ${longDate(opportunity.closed_at)}` : '']
            .filter(Boolean)
            .join(' · ');
          return (
            <li key={opportunity.id} className="opp-closed-row">
              <Avatar name={name} />
              <div className="opp-card-who">
                <PersonName opportunity={opportunity} />
                {meta ? <p className="opp-sub">{meta}</p> : null}
              </div>
              <Button variant="ghost" size="small" onClick={() => onEdit(opportunity)}>
                Editar <span className="vh">la oportunidad con {name}</span>
              </Button>
            </li>
          );
        })}
      </ul>
    </details>
  );
}

/**
 * Personas → Oportunidades: a stage board on desktop (mouse drag between columns), a list grouped by stage on the
 * phone, where a long press lifts a card to drop it on another stage (useTouchDrag). The «Etapa» selector works
 * everywhere. Every move is optimistic, sent once, and the toast offers «Deshacer».
 */
export function Oportunidades() {
  const wide = useMediaQuery(WIDE);
  const board = useOpportunityBoard();
  const update = useUpdateOportunidad();
  const client = useQueryClient();
  const toast = useToast();
  const [form, setForm] = useState<{ opportunity: Opportunity | null } | null>(null);
  const [dropTarget, setDropTarget] = useState<OpportunityStage | null>(null);
  /** Cards whose stage change is on its way: a drag does not pick them up again until it lands. */
  const moving = useRef(new Set<string>());
  const list = useRef<HTMLDivElement>(null);

  const setStageLocally = (id: string, stage: OpportunityStage) => {
    client.setQueryData<Opportunity[]>(BOARD_KEY, (items) => items?.map((item) => (item.id === id ? { ...item, stage, days_in_stage: 0 } : item)));
  };

  const move = (opportunity: Opportunity, stage: OpportunityStage) => {
    if (stage === opportunity.stage) return;
    const previous = opportunity.stage;
    setStageLocally(opportunity.id, stage);
    moving.current.add(opportunity.id);
    // mutateAsync, not mutate's own callbacks: those only run for the last call of this hook, so a second card moved
    // while the first is on its way would leave the first without its toast, its way back or its release from `moving`.
    update
      .mutateAsync({ opportunityId: opportunity.id, patch: { stage } })
      .then(
        () =>
          toast.show(`Movida a «${OPPORTUNITY_STAGE_LABEL[stage]}»`, {
            undo: () => {
              if (moving.current.has(opportunity.id)) return;
              setStageLocally(opportunity.id, previous);
              moving.current.add(opportunity.id);
              update
                .mutateAsync({ opportunityId: opportunity.id, patch: { stage: previous } })
                // The undo failed: the card goes back to where the server still has it, and Gustavo is told.
                .catch(() => {
                  setStageLocally(opportunity.id, stage);
                  toast.show(undoFailedToast(stage), { tone: 'error' });
                })
                .finally(() => moving.current.delete(opportunity.id));
            },
          }),
        () => {
          setStageLocally(opportunity.id, previous);
          toast.show('No se pudo cambiar la etapa', { tone: 'error' });
        },
      )
      .finally(() => moving.current.delete(opportunity.id));
  };

  const edit = (opportunity: Opportunity) => setForm({ opportunity });
  const items = board.data ?? [];
  const byStage = (stage: OpportunityStage) => items.filter((item) => item.stage === stage);
  const closed = byStage('sin_acuerdo');
  const latestItems = useRef(items);
  useEffect(() => {
    latestItems.current = items;
  });

  const drop = (stage: OpportunityStage) => (event: DragEvent) => {
    event.preventDefault();
    setDropTarget(null);
    const id = event.dataTransfer.getData('text/plain');
    const opportunity = items.find((item) => item.id === id);
    if (opportunity) move(opportunity, stage);
  };

  // The phone's drop zones: the stage groups on screen, top to bottom.
  const zones = useCallback((): DropZone[] => {
    const groups = list.current?.querySelectorAll<HTMLElement>('[data-drop-stage]') ?? [];
    return Array.from(groups, (group) => {
      const box = group.getBoundingClientRect();
      return { stage: group.dataset.dropStage ?? '', top: box.top, bottom: box.bottom };
    });
  }, []);
  const { dragging, hover, ghost, holdGhost, cardProps } = useTouchDrag({
    enabled: !wide && items.length > 0,
    zones,
    canStart: (id) => !moving.current.has(id),
    onDrop: (id, stage) => {
      const opportunity = latestItems.current.find((item) => item.id === id);
      if (!opportunity || moving.current.has(id) || !(BOARD_STAGES as readonly string[]).includes(stage)) return;
      move(opportunity, stage as OpportunityStage);
    },
  });
  const lifted = dragging ? items.find((item) => item.id === dragging) : undefined;

  return (
    <div className={dragging ? 'oportunidades dragging' : 'oportunidades'}>
      <Button variant="primary" block className="opp-new" icon={<IconPlus size={20} />} onClick={() => setForm({ opportunity: null })}>
        Nueva oportunidad
      </Button>
      {board.isPending ? <Skeleton variant="card" count={2} label="Cargando oportunidades…" /> : null}
      <ErrorRetry error={board.error} onRetry={() => void board.refetch()} />
      {board.isSuccess && !items.length ? (
        <EmptyState title="Aún no hay oportunidades">
          Regístrala cuando una conversación tenga una necesidad real. Así Resultados empieza a medir el negocio.
        </EmptyState>
      ) : null}

      {items.length && wide ? (
        <div className="opp-board" role="list" aria-label="Tablero de oportunidades por etapa">
          {BOARD_STAGES.map((stage) => {
            const column = byStage(stage);
            return (
              <section
                key={stage}
                role="listitem"
                className={dropTarget === stage ? 'opp-column droptarget' : 'opp-column'}
                aria-label={`${OPPORTUNITY_STAGE_LABEL[stage]}: ${column.length}`}
                onDragOver={(event) => {
                  event.preventDefault();
                  event.dataTransfer.dropEffect = 'move';
                  if (dropTarget !== stage) setDropTarget(stage);
                }}
                onDragLeave={() => setDropTarget((current) => (current === stage ? null : current))}
                onDrop={drop(stage)}
              >
                <h3 className="opp-label">
                  {OPPORTUNITY_STAGE_LABEL[stage]} · {column.length}
                </h3>
                {column.map((opportunity) => (
                  <OpportunityCard key={opportunity.id} opportunity={opportunity} onMove={move} onEdit={edit} draggable />
                ))}
              </section>
            );
          })}
        </div>
      ) : null}

      {items.length && !wide ? (
        <div ref={list} className="opp-list">
          <p id={DRAG_HINT_ID} className="vh">
            Mantén pulsada la tarjeta para arrastrarla a otra etapa, o usa el selector Etapa.
          </p>
          {stageGroups(items, Boolean(dragging)).map((group) => (
            <section
              key={group.stage}
              data-drop-stage={group.stage}
              className={['opp-group', dragging ? 'zone' : '', dragging && hover === group.stage ? 'zone-on' : ''].filter(Boolean).join(' ')}
              aria-label={`${group.label}: ${group.items.length}`}
            >
              <h3 className="opp-label">
                {group.label} · {group.items.length}
              </h3>
              {group.items.map((opportunity) => (
                <OpportunityCard
                  key={opportunity.id}
                  opportunity={opportunity}
                  onMove={move}
                  onEdit={edit}
                  touch={{ ...cardProps(opportunity.id), lifted: dragging === opportunity.id }}
                />
              ))}
              {dragging && !group.items.length ? <p className="opp-drop">Suéltala aquí</p> : null}
            </section>
          ))}
        </div>
      ) : null}

      {lifted && ghost ? (
        <div ref={holdGhost} className="opp-ghost" style={{ left: ghost.left, width: ghost.width }} aria-hidden="true">
          <div className="opp-card lifted-copy">
            <CardBody opportunity={lifted} ghost />
          </div>
        </div>
      ) : null}

      <ClosedList items={closed} onEdit={edit} />

      {form ? <OportunidadForm opportunity={form.opportunity} onClose={() => setForm(null)} /> : null}
    </div>
  );
}

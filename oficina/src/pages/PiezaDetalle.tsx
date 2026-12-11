// /calendario/pieza/:pieceId: the result, the veto, the final text and how it was written (DISENO-VISTAS «Detalle de una pieza»).
// Like the app (movil/src/pieza/PiezaScreen.tsx), a block shows its way out first and its reasons folded. Unlike the app,
// a veto is sent at once, without «Deshacer» (calendario/Veto.tsx says why).
import { Link, useParams } from 'react-router-dom';
import { usePiece } from '../api/hooks';
import { useCapture } from '../capture/CaptureContext';
import { useTopBarBack, turnoAnchor } from '../components/Layout';
import { IconChevronDown, IconChevronLeft, IconMicrofono } from '../components/icons';
import { Badge, Button, Card, charCount, CopyButton, ErrorRetry, Note, Page, Section, Skeleton, StageTrack } from '../components/ui';
import { pieceStatus } from '../lib/editorial';
import { formatNumber, formatTime, timeAgo } from '../lib/format';
import { ComoSeEscribio } from './calendario/ComoSeEscribio';
import { CALENDAR_TZ, longDay, todayIn } from './calendario/dates';
import { finalTextNote, isOnItsWay, pieceLeaves, pieceWhen, pieceVetoable, preparationStages, publishedAt, stageShort } from './calendario/piece';
import { Resultado } from './calendario/Resultado';
import { PostComments } from './calendario/PostComments';
import { PieceImages } from './calendario/PieceImages';
import type { PieceDetailFull, TeamComment } from './calendario/types';
import { useIsDesktop, useNow } from './calendario/useMedia';
import { RescueActions } from './calendario/Rescue';
import { PROVISIONAL_VOICE_LABEL } from './turno/model';
import { ApproveButton, VetoButton } from './calendario/Veto';
import './calendario/calendario.css';

/** Why it was blocked, folded: the long reasons are there only when he opens them (as in the app). */
function Reasons({ summary, reasons }: { summary: string; reasons: string[] }) {
  return (
    <details className="pz-fold pz-reasons">
      <summary>
        {reasons.length > 1 ? `${summary} · ${reasons.length}` : summary}
        <IconChevronDown size={20} />
      </summary>
      <div className="pz-fold-body">
        {reasons.map((reason, index) => (
          <p key={index} className="t-detalle">
            {reason}
          </p>
        ))}
      </div>
    </details>
  );
}

function StatusNote({ piece, label }: { piece: PieceDetailFull; label: string }) {
  const action = piece.action_detail;
  // EDI-23: on a block he decides first (the buttons go right under the title) and opens the reasons only if he wants.
  const rescue = piece.rescue ? <RescueActions piece={piece} label={label} /> : null;
  switch (piece.status) {
    case 'blocked': {
      const reasons = piece.verification?.blocking_reasons?.length ? piece.verification.blocking_reasons : piece.note ? [piece.note] : [];
      return (
        <Note tone="error" title="El verificador bloqueó la pieza" role={null}>
          {rescue}
          {reasons.length ? <Reasons summary="Por qué se bloqueó" reasons={reasons} /> : null}
        </Note>
      );
    }
    case 'skipped':
      return (
        <Note tone="info" title="Ese día no hubo publicación" role={null}>
          {piece.brief?.skip_reason || piece.note || 'El director decidió no publicar: no había material genuino.'}
        </Note>
      );
    case 'vetoed':
      return (
        <Note tone="info" title="La vetaste" role={null}>
          {action?.decision_note ? `Tu nota: ${action.decision_note}` : 'Ese día quedó sin publicación.'}
        </Note>
      );
    case 'discarded': {
      const why = action?.decision_note || piece.note;
      return (
        <Note tone="info" title="La política no aprobó la pieza" role={null}>
          {rescue}
          {why ? <Reasons summary="Por qué no la aprobó" reasons={[why]} /> : null}
        </Note>
      );
    }
    case 'failed':
      return (
        <Note tone="error" title="La publicación falló" role={null}>
          {action?.execution?.note || piece.note || null}
        </Note>
      );
    case 'uncertain':
      return (
        <Note
          tone="error"
          title="No se sabe si salió"
          role={null}
          actions={action ? <Link to={`/tu-turno#${turnoAnchor(`uncertain:${action.id}`)}`}>Resuélvela en la Bandeja</Link> : null}
        >
          Comprueba en LinkedIn si el post está publicado y dilo en la Bandeja.
        </Note>
      );
    default:
      return null;
  }
}

function FinalText({ piece }: { piece: PieceDetailFull }) {
  const text = piece.final_text || piece.selection?.final_text || '';
  if (!text) {
    if (piece.status === 'skipped') return null;
    return (
      <Section label="Texto final" id="texto">
        <p className="text-suave">El texto final aparece cuando termine la selección.</p>
      </Section>
    );
  }
  const lines = text.split('\n').filter((line) => line.trim());
  const note = finalTextNote(piece.status);
  return (
    <Section label="Texto final" id="texto">
      <Card>
        <div className="pz-final" lang="en">
          {lines.map((line, index) => (
            <p key={index}>{line}</p>
          ))}
        </div>
        <div className="pz-final-foot">
          <p className="t-detalle text-suave">{formatNumber(charCount(text), 0)} caracteres</p>
          <CopyButton text={text} size="small" />
        </div>
        {note ? <p className="t-detalle text-suave">{note}</p> : null}
      </Card>
    </Section>
  );
}

function TeamComments({ comments, now }: { comments: TeamComment[]; now: number }) {
  return (
    <ul className="pz-comments">
      {comments.map((comment) => {
        const body = [comment.note, comment.transcript].filter(Boolean);
        return (
          <li key={comment.id} className="card compact">
            <p className="t-detalle text-suave">{timeAgo(comment.created_at, now)}</p>
            {(body.length ? body : [comment.text]).filter(Boolean).map((paragraph, index) => (
              <p key={index}>{paragraph}</p>
            ))}
            {comment.has_audio && comment.audio_url && comment.audio_url.startsWith('/') ? (
              <audio controls preload="none" src={comment.audio_url} className="pz-audio">
                Tu navegador no puede reproducir el audio.
              </audio>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}

export function PiezaDetalle() {
  const { pieceId = '' } = useParams();
  const query = usePiece(pieceId);
  const piece = query.data;
  const { openCapture } = useCapture();
  const desktop = useIsDesktop();
  const now = useNow();
  const timeZone = CALENDAR_TZ;
  const today = todayIn(timeZone, now);
  const backTo = piece ? `/calendario?fecha=${piece.slot_date}` : '/calendario';
  useTopBarBack(piece ? { to: backTo, label: 'Calendario' } : null);

  const back = (
    <Link to={backTo} className="pz-back">
      <IconChevronLeft size={20} />
      Calendario
    </Link>
  );

  if (!piece) {
    return (
      <Page title="Detalle de la pieza" width="narrow">
        {back}
        {query.isPending ? <Skeleton variant="card" count={2} label="Cargando la pieza…" /> : null}
        <ErrorRetry error={query.isError ? query.error : null} onRetry={() => void query.refetch()} title="No se pudo cargar la pieza" />
      </Page>
    );
  }

  const status = pieceStatus(piece.status);
  const day = longDay(piece.slot_date);
  const when =
    piece.status === 'preparing'
      ? `Etapa: ${stageShort(piece.stage)}`
      : isOnItsWay(piece.status)
        ? pieceLeaves(piece.scheduled_for, { today, timeZone })
        : pieceWhen(piece.status, piece.scheduled_for, { today, timeZone, now, published: publishedAt(piece) });
  const canVeto = pieceVetoable(piece, now);
  const hour = formatTime(piece.scheduled_for, timeZone);
  const comments = piece.team_comments ?? [];
  const captureButton = (
    <Button variant="secondary" block icon={<IconMicrofono size={20} />} onClick={() => openCapture({ tipo: 'pieza', id: piece.id, label: piece.brief?.thesis?.trim() || `Pieza del ${day}` })}>
      Comentario para el equipo
    </Button>
  );

  return (
    <Page
      title={`Pieza del ${day}`}
      width="narrow"
      subtitle={
        <span className="pz-status">
          <Badge tone={status.tone}>{status.label}</Badge>
          {piece.provisional_voice ? <Badge tone="info">{PROVISIONAL_VOICE_LABEL}</Badge> : null}
          {when && when !== 'Día sin pieza' ? <span className="t-detalle">{when}</span> : null}
        </span>
      }
    >
      {back}
      <ErrorRetry error={query.isError ? query.error : null} onRetry={() => void query.refetch()} title="No se pudo actualizar la pieza" />
      <StatusNote piece={piece} label={`Pieza del ${day}`} />

      {piece.status === 'published' || piece.snapshots?.length ? <Resultado piece={piece} timeZone={timeZone} now={now} desktop={desktop} /> : null}
      <PostComments comments={piece.comments} now={now} />

      {canVeto && piece.status === 'awaiting_approval' && piece.action?.payload_hash ? (
        <Section label="Aprobación" id="veto">
          <Card>
            <p>La publicación diaria espera tu aprobación: si la apruebas, sale a las {hour}; si la vetas, ese día quedará sin publicación.</p>
            <ApproveButton block actionId={piece.action.id} expectedHash={piece.action.payload_hash} />
            <VetoButton block target={{ actionId: piece.action.id, kind: 'pieza', when: `a las ${hour}` }} />
          </Card>
        </Section>
      ) : canVeto ? (
        <Section label="Veto" id="veto">
          <Card>
            <p>El equipo publica solo. Si no quieres que salga, vétala antes de las {hour}: ese día quedará sin publicación.</p>
            <VetoButton block target={{ actionId: piece.action!.id, kind: 'pieza', when: `a las ${hour}` }} />
          </Card>
        </Section>
      ) : null}

      {piece.status === 'preparing' ? (
        <Section label="Preparándose" id="preparando">
          <Card>
            <StageTrack variant="numbered" stages={preparationStages(piece.stage)} label="Etapas de la preparación" />
            <p className="t-detalle text-suave">{pieceLeaves(piece.scheduled_for, { today, timeZone })}. Puedes vetarla cuando esté lista.</p>
          </Card>
        </Section>
      ) : null}

      <PieceImages piece={piece} />
      <FinalText piece={piece} />

      {comments.length ? (
        <Section label="Tus comentarios para el equipo" id="comentarios">
          <TeamComments comments={comments} now={now} />
          {captureButton}
        </Section>
      ) : (
        captureButton
      )}

      <ComoSeEscribio piece={piece} desktop={desktop} />
    </Page>
  );
}

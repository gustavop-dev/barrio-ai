// The floating «now» line over the scene, as the native app's (movil/src/scene/OfficeNarration.tsx): each narration
// comes in (rising, after a short delay), stays a while and then the box retires; a new one replaces the text while the
// old one leaves upwards. With reduced motion it neither moves nor retires.
import { useEffect, useState } from 'react';
import type { NowLine } from '../../../compartido/src/scene/presentation';
import { AgentPortrait } from '../components/ui';

/** The native app's officeNarration and its timings (theme/motion.ts), in ms. */
export const NARRATION = {
  /** The new text comes in after this… */
  enterDelayMs: 60,
  /** …in this long (officeNowIn). */
  enterMs: 180,
  /** The previous text leaves in this long (officeNowOut). */
  exitMs: 120,
  /** Each narration stays this long before the box retires… */
  holdMs: 3500,
  /** …in this long (officeNowRetire). */
  retireMs: 180,
} as const;

interface Shown {
  identity: string;
  line: NowLine | null;
}

/** `revision` changes with every narration of the engine, so the same words said again count as a new line. */
export function OfficeNarration({ line, revision, reduced }: { line: NowLine | null; revision: number; reduced: boolean }) {
  const identity = line ? `${revision}:${line.role}:${line.text}` : '';
  const [retired, setRetired] = useState<string | null>(null);
  // The line on screen and the one leaving it (kept only for its exit).
  const [shown, setShown] = useState<Shown>({ identity, line });
  const [leaving, setLeaving] = useState<Shown | null>(null);
  if (shown.identity !== identity) {
    setShown({ identity, line });
    setLeaving(!reduced && line && shown.line && retired !== shown.identity ? shown : null);
  }

  // The box retires after its hold; the node goes once its exit is over (a timer: no animation event is awaited).
  useEffect(() => {
    if (!identity || reduced) return;
    const timer = window.setTimeout(() => setRetired(identity), NARRATION.holdMs + NARRATION.retireMs);
    return () => window.clearTimeout(timer);
  }, [identity, reduced]);
  useEffect(() => {
    if (!leaving) return;
    const timer = window.setTimeout(() => setLeaving(null), NARRATION.exitMs);
    return () => window.clearTimeout(timer);
  }, [leaving]);

  const visible = line && (reduced || retired !== identity);
  // The live region stays in the page, so each new line is read out; only the box inside it comes and goes.
  return (
    <div className="of-now-region" aria-live="polite">
      {visible ? (
        <div key={identity} className={reduced ? 'of-now' : 'of-now animated'} data-testid="office-narration">
          <div className="of-now-line">
            <AgentPortrait role={line.role} size="md" />
            <p>{line.text}</p>
          </div>
          {leaving?.line ? (
            <div className="of-now-line leaving" aria-hidden="true">
              <AgentPortrait role={leaving.line.role} size="md" />
              <p>{leaving.line.text}</p>
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

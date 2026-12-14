import { PLAN_WIDTH, ZONE_LABELS } from './plan';
import type { Role } from './roles';

/**
 * The zone name tags and the «EN DISEÑO» tags, laid out at `scale` CSS px per logical pixel. Hidden from screen readers:
 * the team strip says the same, and the tags are only targets for a finger (the scene hit-tests them first).
 */
export function SceneLabels({ scale, designTags }: { scale: number; designTags: readonly Role[] }) {
  return (
    <>
      {ZONE_LABELS.map((label) => (
        <span key={label.zone} data-zone={label.zone} className="of-zone-label" aria-hidden="true" style={{ left: label.at[0] * scale, top: label.at[1] * scale }}>
          {label.text}
        </span>
      ))}
      {designTags.map((role) => (
        <span
          key={role.id}
          className="of-design-tag"
          aria-hidden="true"
          style={{ left: Math.max(4, Math.min(role.home[0] * scale - 45, PLAN_WIDTH * scale - 98)), top: (role.home[1] - 7) * scale }}
        >
          EN DISEÑO
        </span>
      ))}
    </>
  );
}

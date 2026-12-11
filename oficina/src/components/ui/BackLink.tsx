import type { MouseEvent } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { placeLabel, useOrigin } from '../../lib/navTrail';
import { IconChevronLeft } from '../icons';

export interface BackTarget {
  to: string;
  label: string;
}

/**
 * Where «‹ …» goes: the place this view was opened from in the app (lib/navTrail), with its name, or `fallback` (the
 * fixed parent) when the view was opened cold: a deep link, a notification, a reload of the first page.
 */
export function useBackTarget(fallback: BackTarget): BackTarget & { steps: number | null } {
  const { key } = useLocation();
  const origin = useOrigin(key);
  const label = origin ? placeLabel(origin.path) : null;
  return origin && label ? { to: origin.path, label, steps: origin.steps } : { ...fallback, steps: null };
}

/**
 * «‹ Calendario»: a real link (its href is where it goes, so it opens in a new tab too), that walks the history back
 * when the view was opened from inside the app, so the previous view comes back as it was (scroll, filters).
 */
export function BackLink({ fallback, className }: { fallback: BackTarget; className?: string }) {
  const navigate = useNavigate();
  const target = useBackTarget(fallback);
  const onClick = (event: MouseEvent<HTMLAnchorElement>) => {
    if (target.steps === null || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    navigate(-target.steps);
  };
  return (
    <Link to={target.to} className={className} onClick={onClick}>
      <IconChevronLeft size={20} />
      {target.label}
    </Link>
  );
}

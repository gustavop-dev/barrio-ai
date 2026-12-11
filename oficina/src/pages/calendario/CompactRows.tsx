// The phone day panel's rows (the app's TimelineItem `compact` and OneLine): one line with «…» and a chevron; a tap
// unfolds it in place with the whole sentence, the line under it, the state, the folded content and the links, and
// another tap folds it again. What stays at the row's end (`aside`, the «Hecho» of a resolved item) shows folded too.
import { useId, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { IconChevronDown } from '../../components/icons';
import { AgentPortrait, Badge, ExternalLink, type Tone } from '../../components/ui';

export interface CompactItemProps {
  /** Dot colour: the layer's, or tinta-suave for the small items. */
  color: string;
  /** «09:00», or null for all-day items. */
  time?: string | null;
  title: string;
  sub?: string | null;
  badge?: { label: string; tone: Tone } | null;
  agent?: string | null;
  /** In-app destination: «Abrir» (or `linkLabel`). */
  to?: string | null;
  linkLabel?: string;
  /** LinkedIn URL: «Ver en LinkedIn ↗» (https only). */
  externalUrl?: string | null;
  /** Folded content (post excerpt, the full comment, «Por qué»). */
  children?: ReactNode;
  /** At the row's end, also while it is folded. */
  aside?: ReactNode;
  testId?: string;
}

/** A row of «Lo importante del día», «De tu Bandeja» or «Ver todo lo del día»: one line until a tap unfolds it. */
export function CompactItem({ color, time, title, sub, badge, agent, to, linkLabel = 'Abrir', externalUrl, children, aside, testId }: CompactItemProps) {
  const [open, setOpen] = useState(false);
  const moreId = useId();
  return (
    <li className={open ? 'cal-crow open' : 'cal-crow'} data-testid={testId}>
      <button type="button" className="cal-crow-head" aria-expanded={open} aria-controls={open ? moreId : undefined} onClick={() => setOpen((value) => !value)}>
        <span className="cal-dot big" aria-hidden="true" style={{ background: color }} />
        <span className="cal-crow-time">{time || ''}</span>
        {agent ? <AgentPortrait role={agent} size="sm" /> : null}
        <span className="cal-crow-title">{title}</span>
        {aside}
        <IconChevronDown size={20} className="cal-crow-chevron" />
      </button>
      {open ? (
        <div id={moreId} className="cal-crow-more">
          {sub ? <p className="cal-row-sub">{sub}</p> : null}
          {badge ? (
            <span className="tl-badge">
              <Badge tone={badge.tone}>{badge.label}</Badge>
            </span>
          ) : null}
          {children ? <div className="tl-content">{children}</div> : null}
          {to || externalUrl ? (
            <span className="tl-links">
              {to ? (
                <Link to={to} className="tl-link">
                  {linkLabel}
                </Link>
              ) : null}
              <ExternalLink href={externalUrl} className="tl-link">
                Ver en LinkedIn
              </ExternalLink>
            </span>
          ) : null}
        </div>
      ) : null}
    </li>
  );
}

/**
 * A row's text, each line in one line with «…»; a tap shows it whole and another folds it again. For rows whose buttons
 * stay beside or under the text (the queue) and for the expected invitations.
 */
export function OneLine({ title, sub, id }: { title: string; sub?: string | null; id?: string }) {
  const [open, setOpen] = useState(false);
  return (
    <button type="button" className={open ? 'cal-oneline open' : 'cal-oneline'} aria-expanded={open} onClick={() => setOpen((value) => !value)}>
      <span id={id} className="cal-oneline-title">
        {title}
      </span>
      {sub ? <span className="cal-row-sub cal-oneline-sub">{sub}</span> : null}
    </button>
  );
}

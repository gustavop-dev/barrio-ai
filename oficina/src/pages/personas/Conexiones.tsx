// Personas › Conexiones on the phone, as the native app's first tab (movil/src/personas/Conexiones.tsx; Gustavo,
// 12/11/2026): his people database, only the people who accepted. The network warnings, the role chips with their
// counts, the search box by name (with its clear button) and the connections grouped by when they accepted («Esta
// semana», «Este mes», «Antes»), most recent first, with «Cargar más». The agents' queue is never listed here; the
// desktop keeps the whole funnel (Barrio). Filters live in the URL (?q=&rol=); the old ?etapa= links are ignored here.
import { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { displayName } from '../../../../compartido/src/logic/barrio';
import { acceptedLabel, connectionSections, roleChips, roleLabel } from '../../../../compartido/src/logic/conexiones';
import { asList } from '../../api/endpoints';
import { useRedSummary } from '../../api/hooks';
import type { Contact } from '../../api/types';
import { IconCerrar, IconSearch } from '../../components/icons';
import { Avatar, Badge, Button, ChipStrip, EmptyState, ErrorRetry, FilterChip, LabelChip, Skeleton } from '../../components/ui';
import { useConnectionPages } from './api';
import { NetworkWarnings } from './Barrio';

/** The search box writes ?q= after this pause (as Barrio and the app). */
const SEARCH_PAUSE_MS = 300;

function ConnectionRow({ contact, search, selected, now }: { contact: Contact; search: string; selected: boolean; now: Date }) {
  const accepted = acceptedLabel(contact, now);
  return (
    <li>
      <Link to={{ pathname: `/personas/${encodeURIComponent(contact.id)}`, search }} className="person-row conn-row" aria-current={selected ? 'page' : undefined}>
        <Avatar name={contact.display_name} />
        <span className="person-row-body">
          <span className="person-row-top">
            <span className="person-row-name conn-name">{displayName(contact)}</span>
            {contact.your_turn ? <Badge tone="warn">Te toca</Badge> : null}
          </span>
          <span className="person-row-chips">
            <LabelChip tone={contact.classification?.role ? 'info' : 'muted'}>{roleLabel(contact)}</LabelChip>
          </span>
          {contact.headline ? <span className="person-row-headline">{contact.headline}</span> : null}
          {contact.location ? <span className="person-row-headline">{contact.location}</span> : null}
          {accepted ? <span className="person-row-meta">{accepted}</span> : null}
        </span>
      </Link>
    </li>
  );
}

export function Conexiones({ selectedId }: { selectedId: string }) {
  const [params, setParams] = useSearchParams();
  const q = params.get('q') ?? '';
  const role = params.get('rol') ?? '';
  const [text, setText] = useState(q);
  const [lastQ, setLastQ] = useState(q);
  /** The last search this box wrote to ?q= itself. */
  const [written, setWritten] = useState(q);
  const summary = useRedSummary();
  const list = useConnectionPages({ q, role });

  // A new link (or «Quitar filtros») brings its own search text; the box's own search coming back never does, so a
  // letter typed in the instant it was written is not lost (the app's 09-personas lesson).
  if (q !== lastQ) {
    setLastQ(q);
    if (q !== written && q !== text.trim()) setText(q);
  }

  const update = (changes: Record<string, string>) => {
    setParams(
      (current) => {
        const next = new URLSearchParams(current);
        next.delete('pestana');
        for (const [key, value] of Object.entries(changes)) {
          if (value) next.set(key, value);
          else next.delete(key);
        }
        return next;
      },
      { replace: true },
    );
  };
  const latest = useRef(update);
  useEffect(() => {
    latest.current = update;
  });

  // The search box writes ?q= after a short pause.
  useEffect(() => {
    if (text.trim() === q) return;
    const timer = window.setTimeout(() => {
      setWritten(text.trim());
      latest.current({ q: text.trim() });
    }, SEARCH_PAUSE_MS);
    return () => window.clearTimeout(timer);
  }, [text, q]);

  const now = new Date();
  const people = (list.data?.pages ?? []).flatMap((page) => asList(page));
  const sections = connectionSections(people, now);
  const anyFilter = Boolean(q || role);
  const chips = roleChips(summary.data);
  const rowSearch = (() => {
    const next = new URLSearchParams(params);
    next.delete('pestana');
    const value = next.toString();
    return value ? `?${value}` : '';
  })();

  const clearAll = () => {
    setText('');
    update({ q: '', rol: '' });
  };

  return (
    <div className="barrio conexiones">
      <NetworkWarnings summary={summary.data} />
      <ChipStrip label="Filtrar por etiqueta">
        <FilterChip pressed={!role} onClick={() => update({ rol: '' })}>
          {chips.all}
        </FilterChip>
        {chips.chips.map((chip) => (
          <FilterChip key={chip.value} pressed={role === chip.value} onClick={() => update({ rol: role === chip.value ? '' : chip.value })}>
            {chip.label}
          </FilterChip>
        ))}
      </ChipStrip>

      <div className="barrio-search">
        <label className="barrio-searchbox">
          <IconSearch size={20} />
          <span className="vh">Buscar por nombre</span>
          <input
            type="search"
            placeholder="Buscar por nombre"
            autoComplete="off"
            autoCorrect="off"
            spellCheck={false}
            enterKeyHint="search"
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
        </label>
        {text ? (
          <button type="button" className="barrio-filterbutton conn-clear" aria-label="Borrar la búsqueda" onClick={() => setText('')}>
            <IconCerrar size={18} />
          </button>
        ) : null}
      </div>

      {list.isPending ? <Skeleton variant="row" count={6} label="Cargando conexiones…" /> : null}
      {list.isError && !list.data ? <ErrorRetry error={list.error} onRetry={() => void list.refetch()} /> : null}
      {list.isError && list.data ? <ErrorRetry title="No se pudo actualizar la lista" error={list.error} onRetry={() => void list.refetch()} /> : null}

      {list.data && !people.length ? (
        anyFilter ? (
          <EmptyState
            title="Nadie coincide"
            action={
              <Button block onClick={clearAll}>
                Quitar filtros
              </Button>
            }
          />
        ) : (
          <EmptyState title="Todavía no hay conexiones">Aquí aparece cada persona cuando acepta la invitación.</EmptyState>
        )
      ) : null}

      {sections.map((section) => (
        <section key={section.key} className="conn-section" aria-labelledby={`conexiones-${section.key}`}>
          <h3 id={`conexiones-${section.key}`} className="persona-label conn-head">
            {section.title}
          </h3>
          <ul className="person-list" aria-label={section.title} aria-busy={list.isFetching && list.isPlaceholderData ? true : undefined}>
            {section.data.map((contact) => (
              <ConnectionRow key={contact.id} contact={contact} search={rowSearch} selected={contact.id === selectedId} now={now} />
            ))}
          </ul>
        </section>
      ))}
      {list.hasNextPage ? (
        <Button block onClick={() => void list.fetchNextPage()} loading={list.isFetchingNextPage} loadingLabel="Cargando…">
          Cargar más
        </Button>
      ) : null}
    </div>
  );
}

// /resultados, in three tabs as the native app (movil/src/resultados/ResultadosScreen.tsx): «Panorama» (the weekly
// summary, the monthly review's teaser and «¿vamos bien?»), «Analítica de LinkedIn» (?pestana=linkedin) and «Revisión
// mensual» (?pestana=mensual, with the changes waiting for a decision in its label). The tab lives in the URL: changing
// it is a history step (back returns to the previous tab), and /resultados#revision-mensual (the review's notification,
// Tu turno) opens the review. The filters of each tab (?dias=, ?modalidad=, ?periodo=…) stay when switching.
import { useEffect, useRef } from 'react';
import { useLocation, useSearchParams } from 'react-router-dom';
import { dataUntil } from '../../../compartido/src/logic/resultados';
import { REVISION_ANCHOR, REVISION_TAB, revisionTabLabel } from '../../../compartido/src/logic/revisionMensual';
import { useRevisionMensual } from '../api/hooks';
import { Page, TabBar } from '../components/ui';
import { AnaliticaLinkedin } from './resultados/AnaliticaLinkedin';
import { Panorama } from './resultados/Panorama';
import { RevisionMensual } from './resultados/RevisionMensual';
import './resultados/resultados.css';

// Shared with the native app (compartido/src/logic/resultados.ts).
export { dataUntil };

type Tab = 'panorama' | 'linkedin' | typeof REVISION_TAB;

/** The tab of the URL: ?pestana=, or the review's anchor (#revision-mensual) when there is none. */
export function readTab(pestana: string | null, hash: string): Tab {
  if (pestana === 'linkedin' || pestana === REVISION_TAB) return pestana;
  if (!pestana && hash === `#${REVISION_ANCHOR}`) return REVISION_TAB;
  return 'panorama';
}

export function Resultados() {
  const [params, setParams] = useSearchParams();
  const location = useLocation();
  const tab = readTab(params.get('pestana'), location.hash);
  // The label of the last tab counts the changes waiting for a decision (the same query as the tab, cached).
  const pending = useRevisionMensual().data?.latest?.pending;
  const tabsRef = useRef<HTMLDivElement>(null);
  const reveal = useRef(false);

  const choose = (next: Tab) => {
    if (next === tab) return;
    reveal.current = true;
    // A history step, as the tabs of Personas: back returns to the previous tab.
    setParams((current) => {
      const updated = new URLSearchParams(current);
      if (next === 'panorama') updated.delete('pestana');
      else updated.set('pestana', next);
      return updated;
    });
  };

  useEffect(() => {
    const bar = tabsRef.current;
    if (!bar) return;
    // The selected tab in sight when the bar scrolls sideways (a phone, «Revisión mensual · 2» off the edge).
    const list = bar.querySelector<HTMLElement>('[role="tablist"]');
    const selected = list?.querySelector<HTMLElement>('[aria-selected="true"]');
    if (list && selected) {
      const box = list.getBoundingClientRect();
      const item = selected.getBoundingClientRect();
      if (item.left < box.left) list.scrollLeft -= box.left - item.left;
      else if (item.right > box.right) list.scrollLeft += item.right - box.right;
    }
    // Opened from below («Ver la revisión» in Panorama): the new tab starts at the bar, not halfway down.
    if (reveal.current) {
      reveal.current = false;
      if (bar.getBoundingClientRect().top < 0) bar.scrollIntoView?.({ block: 'start' });
    }
    // `pending` too: the label grows to «Revisión mensual · 2» when the review arrives and must stay in sight.
  }, [tab, pending]);

  const tabs: { value: Tab; label: string }[] = [
    { value: 'panorama', label: 'Panorama' },
    { value: 'linkedin', label: 'Analítica de LinkedIn' },
    { value: REVISION_TAB, label: revisionTabLabel(pending) },
  ];

  return (
    <Page title="Resultados">
      <div ref={tabsRef} className="res-tabs">
        <TabBar<Tab> label="Resultados" tabs={tabs} value={tab} onChange={choose} idPrefix="resultados" />
      </div>
      <div id={`resultados-${tab}-panel`} role="tabpanel" aria-labelledby={`resultados-${tab}`} className="res-panel">
        {tab === 'linkedin' ? <AnaliticaLinkedin /> : tab === REVISION_TAB ? <RevisionMensual /> : <Panorama onOpenRevision={() => choose(REVISION_TAB)} />}
      </div>
    </Page>
  );
}

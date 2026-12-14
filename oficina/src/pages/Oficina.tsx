// Oficina (home, `/`): the pixel-art office where the 16 agents and the librarian move only when the
// backend records something. Rev 18: nothing above the scene; the scene goes full width under the top
// bar with the zone labels and the floating «now» line; below it the legend and the team strip.
// Tapping a character or a zone opens its panel in a sheet (phone, tablet) or the side panel (desktop).
//
// On the phone (below 900px) it is the native app's OficinaScreen: the scene fills the room between the bars, with its
// own camera (pan, pinch, fling, double tap, pull to refresh); only the error notes stay over it (the legend, the map
// link and the art credit are gone; the team strip stays for the keyboard and screen readers, shown when focused). The
// panel is a snapping sheet that the system back closes.

import { nowLine } from '../../../compartido/src/scene/presentation';
import { Link } from 'react-router-dom';
export { nowLine, type NowLine } from '../../../compartido/src/scene/presentation';
import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useId, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import { feedUnavailable } from '../../../compartido/src/api/oficinaQueries';
import { useOficinaEventos } from '../api/oficina';
import { useActivity, useOverview } from '../api/hooks';
import { subscribeCaptureReceipts } from '../capture/receipts';
import { Button, ChipStrip, ErrorRetry, FilterChip, Note, Page } from '../components/ui';
import { openDialogSheets, subscribeDialogSheets } from '../components/ui/DialogSheet';
import { useNoPullToRefresh } from '../components/ui/PullToRefresh';
import { PHONE_LAYOUT, useMedia } from '../lib/media';
import { timeAgo } from '../lib/format';
import { statusesFrom, type SceneStatus } from '../scene/activity';
import { BottomSheet, SHEET_FULL, SHEET_HALF, type SheetSnap } from '../scene/BottomSheet';
import type { SceneFocus } from '../scene/camera';
import { OfficeEngine } from '../scene/engine';
import { OfficeCanvas, type ScenePick } from '../scene/OfficeCanvas';
import { OfficeNarration } from '../scene/OfficeNarration';
import { RolePanel, TeamPanel, type PanelData } from '../scene/OfficePanels';
import { PLAN_HEIGHT, PLAN_WIDTH, sceneScale } from '../scene/plan';
import { CHARACTER_BY_ID, LIBRARIAN_ID, ROLES, TEAMS, type CharacterId, type TeamId, type ZoneId } from '../scene/roles';
import { SceneLabels } from '../scene/SceneLabels';
import { SceneViewport, type CameraTarget } from '../scene/SceneViewport';
import { OFICINA_WIDE, REDUCED_MOTION, useMediaQuery, useViewport } from '../scene/useMediaQuery';
import '../scene/oficina.css';

type Selection = { kind: 'team'; id: TeamId } | { kind: 'role'; id: CharacterId };

/** Room above the scene and below it (top bar, bottom bar) when choosing the scale. */
const CHROME_HEIGHT = 120;

/** Where the open panel is kept in the history entry (the phone's back closes it, forward opens it again). */
const PANEL_STATE = 'oficinaPanel';
/** How long a close waits for the history to go back before giving up on it. */
const BACK_WAIT_MS = 600;

function useNow(every: number): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), every);
    return () => window.clearInterval(id);
  }, [every]);
  return now;
}

/** Width of an element, kept up to date (ResizeObserver; the viewport where it is missing). */
function useWidth(viewportWidth: number) {
  const [width, setWidth] = useState<number | null>(null);
  const observer = useRef<ResizeObserver | null>(null);
  const ref = useCallback((node: HTMLElement | null) => {
    observer.current?.disconnect();
    observer.current = null;
    if (!node || typeof ResizeObserver !== 'function') return;
    observer.current = new ResizeObserver((entries) => setWidth(entries[0]?.contentRect.width ?? null));
    observer.current.observe(node);
  }, []);
  return [ref, width ?? viewportWidth] as const;
}

/** Logical y to keep visible for a selection: the character's body or the zone's middle. */
function revealY(selection: Selection, engine: OfficeEngine): number {
  if (selection.kind === 'role') return engine.byId[selection.id].y - 14;
  const box = TEAMS.find((t) => t.id === selection.id)?.box;
  return box ? box[1] + box[3] / 2 : 0;
}

/** Where the camera goes for a selection: the character, or the middle of the zone. */
function cameraTarget(selection: Selection, engine: OfficeEngine): CameraTarget {
  if (selection.kind === 'role') {
    const actor = engine.byId[selection.id];
    return { x: actor.x, y: actor.y - 14 };
  }
  const box = TEAMS.find((t) => t.id === selection.id)?.box;
  return box ? { x: box[0] + box[2] / 2, y: box[1] + box[3] / 2 } : { x: PLAN_WIDTH / 2, y: 0 };
}

function isSelection(value: unknown): value is Selection {
  if (!value || typeof value !== 'object') return false;
  const { kind, id } = value as { kind?: unknown; id?: unknown };
  if (kind === 'team') return TEAMS.some((team) => team.id === id);
  return kind === 'role' && typeof id === 'string' && id in CHARACTER_BY_ID;
}

/** The panel kept in the current history entry, if any. */
function panelInHistory(): Selection | null {
  const state: unknown = typeof window !== 'undefined' ? window.history.state : null;
  const value = state && typeof state === 'object' ? (state as Record<string, unknown>)[PANEL_STATE] : null;
  return isSelection(value) ? value : null;
}

function withPanel(selection: Selection | null): Record<string, unknown> {
  const state: unknown = window.history.state;
  const base = state && typeof state === 'object' ? { ...(state as Record<string, unknown>) } : {};
  if (selection) base[PANEL_STATE] = selection;
  else delete base[PANEL_STATE];
  return base;
}

export function Oficina() {
  const activity = useActivity();
  const overview = useOverview();
  const reduced = useMediaQuery(REDUCED_MOTION);
  const wide = useMediaQuery(OFICINA_WIDE);
  const phone = useMedia(PHONE_LAYOUT);
  const viewport = useViewport();
  const now = useNow(15_000);
  const headingId = useId();
  const client = useQueryClient();
  // The phone's scene has its own pull to refresh; the page's would fight its pan.
  useNoPullToRefresh();

  const [engine] = useState(
    () => new OfficeEngine({ still: typeof window.matchMedia === 'function' && window.matchMedia(REDUCED_MOTION).matches, frozen: true }),
  );
  const snapshot = useSyncExternalStore(engine.subscribe, engine.getSnapshot, engine.getSnapshot);

  const loading = activity.isPending;
  const unavailable = activity.isError;
  const live = Boolean(activity.data) && !unavailable;
  const statuses = useMemo(() => statusesFrom(live ? activity.data : null), [live, activity.data]);
  const paused = Boolean(overview.data?.control?.paused);

  useEffect(() => engine.setStatuses(statuses), [engine, statuses]);
  // The machine's state must be known before anyone moves: a missing one must not look like a running one (as the app).
  const canPlay = live && Boolean(overview.data) && !overview.isError;
  useEffect(() => engine.setFrozen(!canPlay), [engine, canPlay]);
  useEffect(() => engine.setPaused(paused), [engine, paused]);
  useEffect(() => engine.setStill(reduced), [engine, reduced]);
  const events = useOficinaEventos(useCallback((page) => engine.ingest(page.events, page.now), [engine]));
  // A capture that reaches the team arrives at the office as an envelope (also one sent before opening it).
  useEffect(() => subscribeCaptureReceipts(client, () => engine.receiveCapture()), [client, engine]);

  const [stageRef, stageWidth] = useWidth(viewport.width);
  const scale = sceneScale(stageWidth, viewport.height - CHROME_HEIGHT);

  // ---------------------------------------------------------------- camera focus
  // With the first real activity the phone's camera opens where the agents are: the office if someone works, the game
  // room (where the free ones rest) otherwise. Decided once, as in the native app.
  const [focus, setFocus] = useState<SceneFocus | null>(null);
  if (focus === null && live) setFocus(Object.values(statuses).some((status) => status === 'trabajando') ? 'arriba' : 'sala');

  // ---------------------------------------------------------------- selection
  // On the phone, a panel kept in the history entry (back from another view) opens again.
  const [selection, setSelection] = useState<Selection | null>(() => (typeof window !== 'undefined' && window.matchMedia?.(PHONE_LAYOUT).matches ? panelInHistory() : null));
  const [target, setTarget] = useState<CameraTarget | null>(() => (selection ? cameraTarget(selection, engine) : null));
  // On desktop the side panel always shows something: Operación by default.
  const shown: Selection | null = selection ?? (wide ? { kind: 'team', id: 'operacion' } : null);
  const selectedRole = shown?.kind === 'role' ? shown.id : null;
  const selectedZone: ZoneId | null = shown ? (shown.kind === 'team' ? shown.id : CHARACTER_BY_ID[shown.id].team) : null;
  const sheetOpen = !wide && selection !== null;
  const [sheetSnap, setSheetSnap] = useState<SheetSnap>(SHEET_HALF);

  const sheetRef = useRef<HTMLElement | null>(null);
  const stageEl = useRef<HTMLDivElement | null>(null);
  const reveal = useRef(false);
  /** A close asked the history to go back; until it does, the panel's entry is still the current one. */
  const goingBack = useRef(false);
  const backTimer = useRef(0);
  const [sheetRun, setSheetRun] = useState(0);
  // Written next to every setSelection, never from an effect: a render that still held the old selection would
  // write it back after a close, and the history's answer would then re-push the panel's entry.
  const latestSelection = useRef(selection);

  const select = useCallback(
    (next: Selection) => {
      reveal.current = true;
      setTarget(cameraTarget(next, engine));
      setSelection(next);
      // At once, not after the render: the history's answer to a close can arrive before React's effects.
      latestSelection.current = next;
      // The «now» line says what the chosen person is doing.
      if (next.kind === 'role') engine.narrateSelection(next.id);
      // The phone's back closes the panel: it lives in a history entry of its own (the same view and key: the router,
      // the back links' trail and the scroll memory do not see it).
      if (!phone || goingBack.current) return;
      if (panelInHistory()) window.history.replaceState(withPanel(next), '');
      else window.history.pushState(withPanel(next), '');
    },
    [engine, phone],
  );
  const onPick = useCallback(
    (pick: ScenePick) => {
      if (pick.kind === 'role') select({ kind: 'role', id: pick.id });
      else select(pick.id === 'biblioteca' ? { kind: 'role', id: LIBRARIAN_ID } : { kind: 'team', id: pick.id });
    },
    [select],
  );
  const closeSheet = useCallback(() => {
    // A new sheet next time: a choice landing in the same render as this close must not inherit the one that just
    // slid away (height 0, no touches), which would leave it open but invisible.
    setSheetRun((run) => run + 1);
    setSelection(null);
    latestSelection.current = null;
    setSheetSnap(SHEET_HALF);
    if (phone && panelInHistory() && !goingBack.current) {
      goingBack.current = true;
      window.history.back();
      // The history answers with a popstate; if it never does, the next panel still gets its entry.
      window.clearTimeout(backTimer.current);
      backTimer.current = window.setTimeout(() => {
        goingBack.current = false;
      }, BACK_WAIT_MS);
    }
  }, [phone]);
  useEffect(() => () => window.clearTimeout(backTimer.current), []);

  // Back (the system's, the edge swipe) closes the panel; forward opens it again.
  useEffect(() => {
    if (!phone) return;
    const onPop = () => {
      const kept = panelInHistory();
      if (goingBack.current) {
        goingBack.current = false;
        window.clearTimeout(backTimer.current);
        // Something was chosen while the history was going back: it gets its own entry now.
        const chosen = latestSelection.current;
        if (chosen && !kept) window.history.pushState(withPanel(chosen), '');
        return;
      }
      setSelection(kept);
      latestSelection.current = kept;
      if (kept) setTarget(cameraTarget(kept, engine));
      else setSheetSnap(SHEET_HALF);
    };
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, [phone, engine]);

  // Tablet: the sheet never hides what was chosen. If the character or zone ends up under the sheet (or under the top
  // bar), scroll the page so it sits in the visible band above the sheet. (The phone's camera moves instead.)
  useEffect(() => {
    if (!reveal.current) return;
    reveal.current = false;
    const sheet = sheetRef.current;
    const stage = stageEl.current;
    if (phone || !selection || !sheet || !stage || typeof window.scrollBy !== 'function') return;
    const y = revealY(selection, engine);
    const point = stage.getBoundingClientRect().top + y * scale;
    const top = document.querySelector('.shell-head')?.getBoundingClientRect().bottom ?? 0;
    const bottom = sheet.getBoundingClientRect().top;
    const margin = 32;
    if (point < top + margin || point > bottom - margin) window.scrollBy({ top: point - (top + bottom) / 2, behavior: reduced ? 'auto' : 'smooth' });
  }, [selection, engine, scale, reduced, phone]);

  // ---------------------------------------------------------------- pausing
  // Nobody walks under a modal or the capture sheet, nor under the panel at full height.
  const dialogs = useSyncExternalStore(subscribeDialogSheets, openDialogSheets, () => 0);
  const covered = dialogs > 0 || (sheetOpen && sheetSnap === SHEET_FULL);

  // ---------------------------------------------------------------- refresh (the phone's pull on the scene)
  const [refreshing, setRefreshing] = useState(false);
  const queries = useRef({ activity, overview, events });
  useEffect(() => {
    queries.current = { activity, overview, events };
  });
  const busy = useRef(false);
  const refresh = useCallback(async () => {
    if (busy.current) return;
    busy.current = true;
    setRefreshing(true);
    try {
      const { activity: a, overview: o, events: e } = queries.current;
      await Promise.allSettled([a.refetch(), o.refetch(), e.refetch()]);
    } finally {
      busy.current = false;
      setRefreshing(false);
    }
  }, []);

  const statusOf = useCallback((id: CharacterId): SceneStatus => (id === LIBRARIAN_ID ? engine.statusOf(id) : statuses[id]), [engine, statuses]);
  const panelData: PanelData = { statusOf, activity: live ? activity.data : undefined, snapshot, now };

  const panel = shown ? (
    shown.kind === 'team' ? (
      <TeamPanel team={shown.id} data={panelData} onRole={(id) => select({ kind: 'role', id })} headingId={headingId} />
    ) : (
      <RolePanel id={shown.id} data={panelData} onTeam={(id) => select({ kind: 'team', id })} headingId={headingId} />
    )
  ) : null;

  // ---------------------------------------------------------------- scene geometry
  const line = nowLine({ loading, unavailable, paused, entry: snapshot.now, statuses, activity: activity.data, now });
  const designTags = live ? ROLES.filter((r) => statuses[r.id] === 'diseno') : [];

  const activityLine = activity.data && !unavailable ? `Actividad real · ${timeAgo(activity.data.updated_at, now)}` : loading ? 'Leyendo actividad…' : 'Actividad no disponible';

  const notes = (
    <>
      {unavailable ? (
        <Note
          tone="error"
          title="No se pudo leer la actividad."
          actions={
            <Button variant="secondary" size="small" onClick={() => void activity.refetch()}>
              Reintentar
            </Button>
          }
        >
          <p>Mientras tanto los personajes quedan quietos: la oficina no simula trabajo.</p>
        </Note>
      ) : null}
      <ErrorRetry error={overview.error} title="No se pudo leer el estado de la máquina." onRetry={() => void overview.refetch()} />
      {feedUnavailable(events.error) ? (
        <Note title="Aún no disponible">
          <p>El registro de eventos no está disponible. Se muestra la actividad real de cada rol.</p>
        </Note>
      ) : (
        <ErrorRetry error={events.error} title="No se pudieron leer los eventos." onRetry={() => void events.refetch()} />
      )}
    </>
  );
  const narration = <OfficeNarration line={line} revision={snapshot.now?.key ?? 0} reduced={reduced} />;
  const shade = paused ? <div className="of-paused" data-testid="oficina-pausa" aria-hidden="true" /> : null;

  return (
    <div className={['of-root', sheetOpen ? 'has-sheet' : '', phone ? 'is-phone' : ''].filter(Boolean).join(' ')}>
      <Page title="Oficina" hideTitle width="full">
        <div className="of-layout">
          <div className="of-main">
            {phone ? (
              <SceneViewport
                engine={engine}
                selectedRole={selectedRole}
                selectedZone={selectedZone}
                onPick={onPick}
                covered={covered}
                reduced={reduced}
                focus={focus}
                visibleFraction={sheetOpen ? 1 - SHEET_HALF : 1}
                target={sheetOpen ? target : null}
                onPullRefresh={() => void refresh()}
                refreshing={refreshing}
                labels={(at) => <SceneLabels scale={at} designTags={designTags} />}
              >
                {shade}
                {narration}
                {/* Only the error notes, over the bottom of the scene (above the capture button). */}
                <div className="of-pie">{notes}</div>
              </SceneViewport>
            ) : (
              <div className="of-stage-wrap" ref={stageRef}>
                <div className="of-stage" ref={stageEl} style={{ width: PLAN_WIDTH * scale, height: PLAN_HEIGHT * scale }}>
                  <OfficeCanvas engine={engine} scale={scale} selectedRole={selectedRole} selectedZone={selectedZone} onPick={onPick} covered={covered} labels={stageEl} />
                  <SceneLabels scale={scale} designTags={designTags} />
                  {shade}
                  {narration}
                </div>
              </div>
            )}

            <div className="of-below">
              <Link to="/equipo">Mapa del equipo</Link>
              <div className="of-legend">
                <span>
                  <i className="of-dot trabajando" aria-hidden="true" />
                  Trabajando
                </span>
                <span>
                  <i className="of-dot en_espera" aria-hidden="true" />
                  En espera
                </span>
                <span>
                  <i className="of-dot diseno" aria-hidden="true" />
                  En diseño
                </span>
                <span className="of-activity">{activityLine}</span>
              </div>

              {phone ? null : notes}

              <ChipStrip label="Equipos" scroll={!wide} className="of-teams">
                {TEAMS.map((team) => (
                  <FilterChip key={team.id} pressed={shown?.kind === 'team' && shown.id === team.id} onClick={() => select({ kind: 'team', id: team.id })}>
                    {team.name}
                  </FilterChip>
                ))}
                <FilterChip pressed={selectedRole === LIBRARIAN_ID} onClick={() => select({ kind: 'role', id: LIBRARIAN_ID })}>
                  Biblioteca
                </FilterChip>
              </ChipStrip>

              {/* The phone refreshes with a pull on the scene; this is the same for a keyboard or a screen reader. */}
              {phone ? (
                <button type="button" className="of-refresh" onClick={() => void refresh()} disabled={refreshing}>
                  {refreshing ? 'Actualizando…' : 'Actualizar'}
                </button>
              ) : null}

              <p className="of-credit mobile-only">Arte: LimeZu — Modern Interiors</p>
            </div>
          </div>

          {wide && panel ? (
            <aside className="of-side" aria-labelledby={headingId}>
              {panel}
            </aside>
          ) : null}
        </div>
      </Page>

      {sheetOpen && panel ? (
        <BottomSheet key={sheetRun} labelledBy={headingId} onClose={closeSheet} sheetRef={sheetRef} onSnap={setSheetSnap} phone={phone} reduced={reduced}>
          {panel}
        </BottomSheet>
      ) : null}
    </div>
  );
}

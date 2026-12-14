import { createContext, useContext, useEffect, useMemo, useRef, useState, useSyncExternalStore, type CSSProperties, type ReactNode } from 'react';
import { Link, NavLink, Outlet, matchPath, useLocation, useNavigationType } from 'react-router-dom';
import { PHONE_LAYOUT, REDUCED_MOTION, useMedia } from '../lib/media';
import { useScrollMemory } from '../lib/scrollMemory';
import { useOverview, useTuTurno } from '../api/hooks';
import { sessionUnconfirmed, useSession } from '../auth/session';
import { CaptureButton } from '../capture/CaptureButton';
import { useCapture } from '../capture/CaptureContext';
import { CaptureSheetHost } from '../capture/CaptureSheet';
import {
  IconAjustes,
  IconCalendario,
  IconChevronRight,
  IconGaleria,
  IconMicrofono,
  IconNotificaciones,
  IconOficina,
  IconPausa,
  IconPersonas,
  IconResultados,
  IconTuTurno,
} from './icons';
import { InstallHint, PushPrompt, usePushBridge } from '../push/PushNotes';
import { RouteView, useEdgeSwipeWatch, useRouteChange } from './routeMotion';
import { BackLink } from './ui/BackLink';
import { PullToRefresh } from './ui/PullToRefresh';
import { EXTERNAL_HINT_ID } from './ui/ExternalLink';
import { turnoAnchor } from '../../../compartido/src/logic/turno';
import { useHeldTurno } from '../pages/turno/heldCount';

type IconComponent = typeof IconOficina;

interface NavItem {
  to: string;
  label: string;
  icon: IconComponent;
  end?: boolean;
}

const OFICINA: NavItem = { to: '/', label: 'Oficina', icon: IconOficina, end: true };
const TU_TURNO: NavItem = { to: '/tu-turno', label: 'Bandeja de entrada', icon: IconTuTurno };
const NOTIFICACIONES: NavItem = { to: '/notificaciones', label: 'Notificaciones', icon: IconNotificaciones };
const CALENDARIO: NavItem = { to: '/calendario', label: 'Calendario', icon: IconCalendario };
const RESULTADOS: NavItem = { to: '/resultados', label: 'Resultados', icon: IconResultados };
const PERSONAS: NavItem = { to: '/personas', label: 'Personas', icon: IconPersonas };
const GALERIA: NavItem = { to: '/galeria', label: 'Galería', icon: IconGaleria };
const AJUSTES: NavItem = { to: '/ajustes', label: 'Ajustes', icon: IconAjustes };

/** Desktop sidebar: the eight views. */
export const SIDEBAR_NAV: readonly NavItem[] = [OFICINA, TU_TURNO, NOTIFICACIONES, CALENDARIO, RESULTADOS, PERSONAS, GALERIA, AJUSTES];
/**
 * Phone bottom bar, around the capture button in the centre, as the native app's tabs: Oficina, Resultados · capture ·
 * Personas, Bandeja (with its counter). The Galería is not here: on a phone its profile photos live in Ajustes.
 */
export const BOTTOM_NAV_LEFT: readonly NavItem[] = [OFICINA, RESULTADOS];
export const BOTTOM_NAV_RIGHT: readonly NavItem[] = [PERSONAS, { ...TU_TURNO, label: 'Bandeja' }];
/** Phone top bar, right side. */
export const TOP_NAV: readonly NavItem[] = [NOTIFICACIONES, CALENDARIO, AJUSTES];

const ART_CREDIT_URL = 'https://limezu.itch.io/moderninteriors';

// ---------------------------------------------------------------- shell helpers

/** Anchor id of a Tu turno card (shared with the native app: compartido/src/logic/turno.ts). */
export { turnoAnchor };

function subscribeOnline(callback: () => void) {
  window.addEventListener('online', callback);
  window.addEventListener('offline', callback);
  return () => {
    window.removeEventListener('online', callback);
    window.removeEventListener('offline', callback);
  };
}

/** navigator.onLine, kept up to date. */
export function useOnline(): boolean {
  return useSyncExternalStore(
    subscribeOnline,
    () => navigator.onLine,
    () => true,
  );
}

export interface TopBarBack {
  to: string;
  label: string;
}

interface ShellState {
  back: TopBarBack | null;
  setBack: (back: TopBarBack | null) => void;
}

const ShellContext = createContext<ShellState>({ back: null, setBack: () => {} });

/**
 * On mobile, detail views replace the logo with «‹ {label}». /calendario/pieza/:id and /personas/:id get one by
 * default; call this to point it somewhere else (e.g. the piece's day). It is the fallback: when the view was opened
 * from inside the app, the link goes back there and names it (components/ui/BackLink).
 */
export function useTopBarBack(back: TopBarBack | null) {
  const { setBack } = useContext(ShellContext);
  const to = back?.to;
  const label = back?.label;
  useEffect(() => {
    setBack(to && label ? { to, label } : null);
    return () => setBack(null);
  }, [setBack, to, label]);
}

function defaultBack(pathname: string): TopBarBack | null {
  if (matchPath('/calendario/pieza/:pieceId', pathname)) return { to: '/calendario', label: 'Calendario' };
  if (matchPath('/personas/:contactId', pathname)) return { to: '/personas', label: 'Personas' };
  return null;
}

// ---------------------------------------------------------------- banners

/**
 * Global pause banner, under the top bar on every view, from `overview.control`. When the machine runs
 * but a LinkedIn account is paused, it says so and links to that notice in Tu turno.
 */
export function PauseBanner() {
  const overview = useOverview();
  const control = overview.data?.control;
  if (control?.paused) {
    const detail = [control.reason, control.source === 'env' ? 'fijada en el entorno' : ''].filter(Boolean);
    return (
      <div role="status" aria-live="polite">
        <Link to="/ajustes#maquina" className="pausebanner">
          <span className="pauseicon" aria-hidden="true">
            <IconPausa size={20} />
          </span>
          <span className="pausetext">
            <span className="pausetitle">Máquina en pausa</span>
            {detail.map((part) => (
              <span key={part}> · {part}</span>
            ))}
          </span>
          <IconChevronRight size={20} />
        </Link>
      </div>
    );
  }
  const account = overview.data?.accounts?.find((a) => a.paused);
  if (account) {
    return (
      <div role="status" aria-live="polite">
        <Link to={`/tu-turno#${turnoAnchor(`account_paused:${account.id}`)}`} className="pausebanner">
          <span className="pauseicon" aria-hidden="true">
            <IconPausa size={20} />
          </span>
          <span className="pausetext">
            <span className="pausetitle">La cuenta de LinkedIn está en pausa</span>
            {account.paused_reason ? <span> · {account.paused_reason}</span> : null}
          </span>
          <IconChevronRight size={20} />
        </Link>
      </div>
    );
  }
  return null;
}

/** Offline, or opened without the server confirming the session yet (it is asked again every 15 s). */
export function OfflineStrip() {
  const online = useOnline();
  const session = useSession();
  if (online && !sessionUnconfirmed(session.data)) return null;
  return (
    <p className="offlinestrip" role="status">
      Sin conexión. Mostrando lo último que cargó.
    </p>
  );
}

// ---------------------------------------------------------------- navigation pieces

interface TurnCount {
  count: number;
  critical: boolean;
  /** Urgent items (critical cards), for the accessible label. */
  urgent: number;
  /** Unread notifications: only drives the bell dot, never a number. */
  unread: number;
  /** GET /tu-turno has answered at least once (its first answer is not news: nothing pops). */
  loaded: boolean;
}

/**
 * Badges from GET /api/v1/tu-turno: the Tu turno number (hidden at 0, alerta when `critical`) and
 * `notifications_unread` for the bell dot.
 */
/**
 * A card that Tu turno is still taking off the list keeps counting (useHeldTurno), so the counter drops together with
 * the group's, once the card has left.
 */
function useTurnCount(): TurnCount {
  const turno = useTuTurno();
  const held = useHeldTurno();
  const data = turno.data;
  const cards = data ? [...(data.alerts ?? []), ...(data.questions ?? []), ...(data.tasks?.perfil ?? []), ...(data.tasks?.conversaciones ?? [])] : [];
  return {
    count: (data?.count ?? 0) + held.count,
    critical: Boolean(data?.critical) || held.urgent > 0,
    urgent: (data?.urgent_count ?? cards.filter((card) => card.critical).length) + held.urgent,
    unread: data?.notifications_unread ?? 0,
    loaded: data !== undefined,
  };
}

/**
 * How many times `value` has changed since GET /tu-turno first answered: the counter and the bell dot give a small pop
 * each time (the first load is not news; reduced motion turns the pop off in CSS). With `risesOnly` only the arrivals
 * count: a new notification also sways the bell, as in the native app (MovNotificaciones).
 */
function usePops(value: number, loaded: boolean, risesOnly = false): number {
  const [pops, setPops] = useState(0);
  const last = useRef<{ value: number; loaded: boolean }>({ value, loaded });
  useEffect(() => {
    const before = last.current;
    last.current = { value, loaded };
    if (before.loaded && loaded && (risesOnly ? value > before.value : before.value !== value)) setPops((count) => count + 1);
  }, [value, loaded, risesOnly]);
  return pops;
}

/** «Bandeja de entrada, 6 pendientes, 1 urgente». */
export function turnLabel({ count, critical, urgent }: Pick<TurnCount, 'count' | 'critical' | 'urgent'>): string {
  if (count <= 0) return 'Bandeja de entrada';
  const pending = `${count} ${count === 1 ? 'pendiente' : 'pendientes'}`;
  const urgentText = critical ? (urgent > 0 ? `, ${urgent} ${urgent === 1 ? 'urgente' : 'urgentes'}` : ', con algo urgente') : '';
  return `Bandeja de entrada, ${pending}${urgentText}`;
}

function notificationsLabel(unread: number): string {
  return unread > 0 ? 'Notificaciones, hay novedades' : 'Notificaciones';
}

function Counter({ count, critical, loaded }: Pick<TurnCount, 'count' | 'critical' | 'loaded'>) {
  const pops = usePops(count, loaded);
  if (count <= 0) return null;
  return (
    <span key={pops} className={pops ? 'navcount pop' : 'navcount'} data-tone={critical ? 'critical' : 'neutral'} aria-hidden="true">
      {count > 99 ? '99+' : count}
    </span>
  );
}

function UnreadDot({ unread, loaded }: { unread: number; loaded: boolean }) {
  const pops = usePops(unread, loaded);
  if (unread <= 0) return null;
  return <span key={pops} className={pops ? 'navdot pop' : 'navdot'} aria-hidden="true" />;
}

function navLabel(item: NavItem, turn: TurnCount): string | undefined {
  if (item.to === TU_TURNO.to) return turnLabel(turn);
  if (item.to === NOTIFICACIONES.to) return notificationsLabel(turn.unread);
  return undefined;
}

/**
 * A tab's icon. The bell hangs from its top and sways when a notification arrives (the dot pops with it); every other
 * icon is drawn as it is.
 */
function NavIcon({ item, turn }: { item: NavItem; turn: TurnCount }) {
  const Icon = item.icon;
  const arrivals = usePops(turn.unread, turn.loaded, true);
  if (item.to !== NOTIFICACIONES.to) return <Icon />;
  return (
    <span key={arrivals} className={arrivals ? 'navbell sway' : 'navbell'} data-testid="bell">
      <Icon />
    </span>
  );
}

function NavBadge({ item, turn }: { item: NavItem; turn: TurnCount }) {
  if (item.to === TU_TURNO.to) return <Counter count={turn.count} critical={turn.critical} loaded={turn.loaded} />;
  if (item.to === NOTIFICACIONES.to) return <UnreadDot unread={turn.unread} loaded={turn.loaded} />;
  return null;
}

function Sidebar({ turn }: { turn: TurnCount }) {
  const { openCapture } = useCapture();
  return (
    <aside className="sidebar">
      <Link to="/" className="sidebar-brand" aria-label="0ff1ce, ir a la Oficina">
        <img src="/brand/firma-horizontal.svg" alt="0ff1ce" width={105} height={32} />
      </Link>
      <button type="button" className="btn primary block capture-side" onClick={() => openCapture()}>
        <IconMicrofono size={22} />
        Capturar
      </button>
      <nav aria-label="Secciones">
        <ul>
          {SIDEBAR_NAV.map((item) => {
            const Icon = item.icon;
            return (
              <li key={item.to}>
                <NavLink to={item.to} end={item.end} aria-label={navLabel(item, turn)}>
                  <Icon />
                  <span>{item.label}</span>
                  <NavBadge item={item} turn={turn} />
                </NavLink>
              </li>
            );
          })}
        </ul>
      </nav>
      <p className="credit">
        Arte:{' '}
        <a href={ART_CREDIT_URL} target="_blank" rel="noopener noreferrer">
          LimeZu · Modern Interiors
        </a>
      </p>
    </aside>
  );
}

function TopBar({ turn, back }: { turn: TurnCount; back: TopBarBack | null }) {
  return (
    <header className="topbar">
      {back ? (
        <BackLink fallback={back} className="topbar-back" />
      ) : (
        <Link to="/" className="topbar-brand" aria-label="0ff1ce, ir a la Oficina">
          <img src="/brand/firma-horizontal.svg" alt="0ff1ce" width={92} height={28} />
        </Link>
      )}
      <nav className="topbar-nav" aria-label="Accesos">
        {TOP_NAV.map((item) => (
          <NavLink key={item.to} to={item.to} className="topbar-icon" aria-label={navLabel(item, turn) ?? item.label}>
            <NavIcon item={item} turn={turn} />
            <NavBadge item={item} turn={turn} />
          </NavLink>
        ))}
      </nav>
    </header>
  );
}

function BottomLink({ item, turn, popped }: { item: NavItem; turn: TurnCount; popped: boolean }) {
  const Icon = item.icon;
  return (
    <NavLink to={item.to} end={item.end} aria-label={navLabel(item, turn)}>
      <span className="navpill" aria-hidden="true">
        <span className={popped ? 'navicon pop' : 'navicon'}>
          <Icon />
        </span>
        <NavBadge item={item} turn={turn} />
      </span>
      <span className="navlabel">{item.label}</span>
    </NavLink>
  );
}

/** The bar's five columns: two views, the capture button, two views. */
const BOTTOM_SLOTS: readonly (NavItem | null)[] = [...BOTTOM_NAV_LEFT, null, ...BOTTOM_NAV_RIGHT];

/** The column of the bar's view shown at `pathname`, or -1 on a view that is not in the bar (the top bar's, a redirect). */
export function activeSlot(pathname: string): number {
  return BOTTOM_SLOTS.findIndex((item) => item !== null && matchPath({ path: item.to, end: Boolean(item.end) }, pathname) !== null);
}

/**
 * As the native app's bottom bar (MovNavegacion): one pill slides under the active view and the icon of the view just
 * opened pops. On a view that is not in the bar the pill hides where it was, and slides from there when one comes back.
 */
function BottomNav({ turn }: { turn: TurnCount }) {
  const { pathname } = useLocation();
  const active = activeSlot(pathname);
  // The last column the pill was under, and whether the active view has changed since the bar first showed (the icon
  // does not pop on the first load).
  const [memory, setMemory] = useState({ active, slot: Math.max(0, active), changed: false });
  if (memory.active !== active) setMemory({ active, slot: active >= 0 ? active : memory.slot, changed: true });
  const slot = active >= 0 ? active : memory.slot;
  const changed = memory.changed || memory.active !== active;
  const link = (item: NavItem) => <BottomLink key={item.to} item={item} turn={turn} popped={changed && BOTTOM_SLOTS[active] === item} />;
  return (
    <nav className="bottomnav" aria-label="Secciones">
      <span className="navslider" data-on={active >= 0 ? 'true' : 'false'} data-testid="tab-pill" style={{ '--tab': slot } as CSSProperties} aria-hidden="true" />
      {BOTTOM_NAV_LEFT.map(link)}
      <CaptureButton />
      {BOTTOM_NAV_RIGHT.map(link)}
    </nav>
  );
}

// ---------------------------------------------------------------- layout

export function ShellProvider({ children }: { children: ReactNode }) {
  const [back, setBack] = useState<TopBarBack | null>(null);
  const value = useMemo(() => ({ back, setBack }), [back]);
  return <ShellContext.Provider value={value}>{children}</ShellContext.Provider>;
}

function Shell() {
  const location = useLocation();
  const action = useNavigationType();
  const { back } = useContext(ShellContext);
  const turn = useTurnCount();
  const session = useSession();
  useScrollMemory();
  usePushBridge(Boolean(session.data?.user));
  const topBack = back ?? defaultBack(location.pathname);
  // The phone's views change as the native app's (routeMotion); the Oficina is a scene that fills the screen.
  const phone = useMedia(PHONE_LAYOUT);
  const reduced = useMedia(REDUCED_MOTION);
  const change = useRouteChange(location.pathname, action);
  useEdgeSwipeWatch();
  const scene = location.pathname === '/';

  return (
    <div className={scene ? 'shell is-scene' : 'shell'}>
      <a className="skiplink" href="#contenido">
        Saltar al contenido
      </a>
      <Sidebar turn={turn} />
      <div className="shell-main">
        <div className="shell-head">
          <TopBar turn={turn} back={topBack} />
          <PauseBanner />
          <OfflineStrip />
          <PullToRefresh />
        </div>
        <main id="contenido" className="shell-content" tabIndex={-1}>
          <div className="shell-notes">
            <InstallHint />
            <PushPrompt />
          </div>
          <RouteView change={change} animated={phone && !reduced} still={scene}>
            <Outlet />
          </RouteView>
        </main>
      </div>
      <BottomNav turn={turn} />
      <CaptureSheetHost />
      <span id={EXTERNAL_HINT_ID} hidden>
        Se abre en otra pestaña
      </span>
    </div>
  );
}

/** App shell: sidebar (desktop), top bar + bottom bar with the capture button (mobile), banners. */
export function Layout() {
  return (
    <ShellProvider>
      <Shell />
    </ShellProvider>
  );
}

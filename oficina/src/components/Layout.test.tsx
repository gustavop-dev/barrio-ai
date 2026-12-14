import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { TurnoCard } from '../api/types';
import { latestNavigate, latestNavigationType, overviewFixture, renderApp, tuTurnoFixture } from '../test/app';
import { fakeServer, SESSION_OK } from '../test/fakeServer';
import { DESKTOP_MEDIA, PHONE_MEDIA, stubMedia } from '../test/media';
import { keys } from '../api/queryClient';
import { setHeldTurno } from '../pages/turno/heldCount';
import { activeSlot, turnoAnchor, turnLabel } from './Layout';

function card(overrides: Partial<TurnoCard> = {}): TurnoCard {
  return {
    id: 'question:q1',
    type: 'pregunta',
    critical: false,
    tone: 'info',
    agent: 'director_editorial',
    agent_label: 'Director editorial',
    title: '¿Aceptas proyectos de 3 meses?',
    body: '',
    deadline: null,
    created_at: null,
    actions: [],
    ...overrides,
  };
}

function server(turno = tuTurnoFixture(), overview = overviewFixture()) {
  return fakeServer({
    'GET /api/v1/auth/session': { body: SESSION_OK },
    'GET /api/v1/tu-turno': { body: turno },
    'GET /api/v1/operador/overview': { body: overview },
  });
}

/** The top bar (mobile) and the sidebar (desktop) both exist in the DOM; CSS shows one. */
function topBar() {
  return screen.getByRole('navigation', { name: 'Accesos' });
}

/** The phone's bottom bar (the sidebar is the other «Secciones»). */
function bottomBar() {
  return screen.getAllByRole('navigation', { name: 'Secciones' })[1]!;
}

async function bottomBarReady() {
  await screen.findByRole('navigation', { name: 'Accesos' });
  return bottomBar();
}

describe('Layout · navegación', () => {
  it('shows the mobile bars and the desktop sidebar with every view', async () => {
    server();
    renderApp('/calendario');
    expect(await screen.findByRole('heading', { name: 'Calendario', level: 1 })).toBeInTheDocument();

    const [sidebar, bottom] = screen.getAllByRole('navigation', { name: 'Secciones' });
    expect(within(sidebar!).getAllByRole('link').map((a) => a.textContent)).toEqual([
      'Oficina',
      'Bandeja de entrada',
      'Notificaciones',
      'Calendario',
      'Resultados',
      'Personas',
      'Galería',
      'Ajustes',
    ]);
    // As the native app: Oficina, Resultados · capture · Personas, Bandeja below; Notificaciones, Calendario, Ajustes above.
    expect(within(bottom!).getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual(['/', '/resultados', '/personas', '/tu-turno']);
    expect(within(bottom!).getAllByRole('link').map((a) => a.textContent)).toEqual(['Oficina', 'Resultados', 'Personas', 'Bandeja']);
    expect(within(topBar()).getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual(['/notificaciones', '/calendario', '/ajustes']);

    // The active view sits on its highlight in the top bar and the sidebar.
    expect(within(topBar()).getByRole('link', { name: 'Calendario' })).toHaveAttribute('aria-current', 'page');
    expect(within(sidebar!).getByRole('link', { name: 'Calendario' })).toHaveAttribute('aria-current', 'page');
    expect(screen.getByText('LimeZu · Modern Interiors')).toHaveAttribute('href', 'https://limezu.itch.io/moderninteriors');
  });

  it('hides the Tu turno counter at 0 and the bell dot without unread notifications', async () => {
    server(tuTurnoFixture({ count: 0, notifications_unread: 0 }));
    renderApp('/resultados');
    const link = await within(await bottomBarReady()).findByRole('link', { name: 'Bandeja de entrada' });
    expect(link.querySelector('.navcount')).toBeNull();
    expect(within(topBar()).getByRole('link', { name: 'Notificaciones' }).querySelector('.navdot')).toBeNull();
  });

  it('paints the counter neutral with questions only and puts a dot on the bell', async () => {
    server(tuTurnoFixture({ count: 3, critical: false, questions: [card(), card({ id: 'question:q2' }), card({ id: 'question:q3' })], notifications_unread: 4 }));
    renderApp('/resultados');
    const link = await within(await bottomBarReady()).findByRole('link', { name: 'Bandeja de entrada, 3 pendientes' });
    const counter = link.querySelector('.navcount');
    expect(counter).toHaveTextContent('3');
    expect(counter).toHaveAttribute('data-tone', 'neutral');
    const bell = within(topBar()).getByRole('link', { name: 'Notificaciones, hay novedades' });
    expect(bell.querySelector('.navdot')).not.toBeNull();
    expect(bell).not.toHaveTextContent('4');
  });

  it('pops the counter and the bell dot when they change, never on the first load', async () => {
    let turno = tuTurnoFixture({ count: 2, questions: [card(), card({ id: 'question:q2' })], notifications_unread: 0 });
    fakeServer({
      'GET /api/v1/auth/session': { body: SESSION_OK },
      'GET /api/v1/tu-turno': () => ({ body: turno }),
      'GET /api/v1/operador/overview': { body: overviewFixture() },
    });
    const { client } = renderApp('/resultados');
    const first = await within(await bottomBarReady()).findByRole('link', { name: 'Bandeja de entrada, 2 pendientes' });
    expect(first.querySelector('.navcount')).not.toHaveClass('pop');
    turno = tuTurnoFixture({ count: 3, questions: [card(), card({ id: 'question:q2' }), card({ id: 'question:q3' })], notifications_unread: 1 });
    await act(() => client.invalidateQueries({ queryKey: keys.tuTurno }));
    const next = await within(bottomBar()).findByRole('link', { name: 'Bandeja de entrada, 3 pendientes' });
    expect(next.querySelector('.navcount')).toHaveClass('pop');
    expect(within(topBar()).getByRole('link', { name: 'Notificaciones, hay novedades' }).querySelector('.navdot')).toHaveClass('pop');
  });

  it('keeps counting a card that Tu turno is still taking off the list', async () => {
    server(tuTurnoFixture({ count: 1, questions: [card()] }));
    renderApp('/resultados');
    await within(await bottomBarReady()).findByRole('link', { name: 'Bandeja de entrada, 1 pendiente' });
    act(() => setHeldTurno({ count: 1, urgent: 1 }));
    const held = within(bottomBar()).getByRole('link', { name: 'Bandeja de entrada, 2 pendientes, 1 urgente' });
    expect(held.querySelector('.navcount')).toHaveAttribute('data-tone', 'critical');
    act(() => setHeldTurno({ count: 0, urgent: 0 }));
    expect(within(bottomBar()).getByRole('link', { name: 'Bandeja de entrada, 1 pendiente' })).toBeInTheDocument();
  });

  it('paints the counter red when there is a critical notice', async () => {
    server(
      tuTurnoFixture({
        count: 6,
        critical: true,
        alerts: [card({ id: 'uncertain:a1', type: 'aviso', critical: true, tone: 'bad' }), card({ id: 'linkedin_expiring', type: 'aviso', tone: 'warn' })],
      }),
    );
    renderApp('/resultados');
    const link = await within(await bottomBarReady()).findByRole('link', { name: 'Bandeja de entrada, 6 pendientes, 1 urgente' });
    expect(link.querySelector('.navcount')).toHaveAttribute('data-tone', 'critical');
    // Same counter in the sidebar.
    const [sidebar] = screen.getAllByRole('navigation', { name: 'Secciones' });
    expect(within(sidebar!).getByRole('link', { name: 'Bandeja de entrada, 6 pendientes, 1 urgente' }).querySelector('.navcount')).toHaveTextContent('6');
  });

  it('opens the capture from the centre button and from the sidebar', async () => {
    server();
    const user = userEvent.setup();
    const { onCapture } = renderApp('/personas');
    await screen.findByRole('heading', { name: 'Personas', level: 1 });
    await user.click(screen.getByRole('button', { name: 'Capturar: mantén oprimido para grabar audio, o toca para foto o nota' }));
    await user.click(screen.getByRole('button', { name: 'Capturar' }));
    expect(onCapture).toHaveBeenCalledTimes(2);
    expect(onCapture).toHaveBeenCalledWith(undefined);
  });

  it('replaces the logo with a back link on detail views', async () => {
    server();
    renderApp('/calendario/pieza/p1');
    expect(await screen.findByRole('heading', { name: 'Detalle de la pieza', level: 1 })).toBeInTheDocument();
    expect(document.querySelector('.topbar-brand')).toBeNull();
    const back = document.querySelector('.topbar-back');
    expect(back).toHaveAttribute('href', '/calendario');
    expect(back).toHaveTextContent('Calendario');
  });

  it('goes back to the view a detail was opened from, and names it', async () => {
    server();
    const user = userEvent.setup();
    renderApp('/notificaciones');
    await screen.findByRole('heading', { name: 'Notificaciones', level: 1 });
    act(() => {
      latestNavigate.current?.('/calendario/pieza/p1');
    });
    expect(await screen.findByRole('heading', { name: 'Detalle de la pieza', level: 1 })).toBeInTheDocument();
    const back = document.querySelector<HTMLAnchorElement>('.topbar-back')!;
    expect(back).toHaveTextContent('Notificaciones');
    expect(back).toHaveAttribute('href', '/notificaciones');
    await user.click(back);
    await waitFor(() => expect(screen.getByTestId('location').textContent).toBe('/notificaciones'));
    // It went back in the history (POP), not forward to a new copy of the page.
    expect(latestNavigationType.current).toBe('POP');
  });

  it('does not keep the Galería on the phone: /galeria opens Ajustes › Fotos de perfil', async () => {
    server();
    renderApp('/galeria');
    await waitFor(() => expect(screen.getByTestId('location').textContent).toBe('/ajustes'));
    expect(await screen.findByRole('heading', { name: 'Ajustes', level: 1 })).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Fotos de perfil' })).toBeInTheDocument();
  });

  it('keeps the Galería page on the desktop', async () => {
    stubMedia(DESKTOP_MEDIA);
    server();
    renderApp('/galeria');
    expect(await screen.findByRole('heading', { name: 'Galería', level: 1 })).toBeInTheDocument();
  });
});

describe('Layout · movimiento', () => {
  const pill = () => screen.getByTestId('tab-pill');
  const go = (to: string | number) =>
    act(() => {
      if (typeof to === 'number') latestNavigate.current?.(to);
      else latestNavigate.current?.(to);
    });

  it('slides one pill under the active view of the bottom bar and hides it on the top bar\'s views', async () => {
    server();
    renderApp('/resultados');
    await bottomBarReady();
    expect(pill()).toHaveAttribute('data-on', 'true');
    expect(pill().style.getPropertyValue('--tab')).toBe('1');
    expect(activeSlot('/')).toBe(0);
    expect(activeSlot('/personas/c1')).toBe(3);
    expect(activeSlot('/tu-turno/sabe')).toBe(4);
    expect(activeSlot('/calendario')).toBe(-1);

    go('/tu-turno');
    await screen.findByRole('heading', { name: 'Bandeja de entrada', level: 1 });
    expect(pill().style.getPropertyValue('--tab')).toBe('4');
    // On a view that is not in the bar it hides where it was, and slides from there to the next one.
    go('/ajustes');
    await screen.findByRole('heading', { name: 'Ajustes', level: 1 });
    expect(pill()).toHaveAttribute('data-on', 'false');
    expect(pill().style.getPropertyValue('--tab')).toBe('4');
    go('/personas');
    await waitFor(() => expect(pill().style.getPropertyValue('--tab')).toBe('3'));
    expect(pill()).toHaveAttribute('data-on', 'true');
  });

  it('pops the icon of the view just opened, never on the first load', async () => {
    server();
    renderApp('/resultados');
    const bar = await bottomBarReady();
    const icon = (name: string | RegExp) => within(bar).getByRole('link', { name }).querySelector('.navicon')!;
    expect(icon('Resultados')).not.toHaveClass('pop');
    go('/personas');
    await waitFor(() => expect(icon('Personas')).toHaveClass('pop'));
    expect(icon('Resultados')).not.toHaveClass('pop');
  });

  it('sways the bell when a notification arrives, not when they are read', async () => {
    let turno = tuTurnoFixture({ notifications_unread: 1 });
    fakeServer({
      'GET /api/v1/auth/session': { body: SESSION_OK },
      'GET /api/v1/tu-turno': () => ({ body: turno }),
      'GET /api/v1/operador/overview': { body: overviewFixture() },
    });
    const { client } = renderApp('/resultados');
    await bottomBarReady();
    await within(topBar()).findByRole('link', { name: 'Notificaciones, hay novedades' });
    const bell = () => within(topBar()).getByTestId('bell');
    expect(bell()).not.toHaveClass('sway');
    turno = tuTurnoFixture({ notifications_unread: 2 });
    await act(() => client.invalidateQueries({ queryKey: keys.tuTurno }));
    await waitFor(() => expect(bell()).toHaveClass('sway'));
    const swayed = bell();
    expect(within(topBar()).getByRole('link', { name: 'Notificaciones, hay novedades' }).querySelector('.navdot')).toHaveClass('pop');
    // Read: the dot goes, the bell does not sway again (the same node, not a new one).
    turno = tuTurnoFixture({ notifications_unread: 0 });
    await act(() => client.invalidateQueries({ queryKey: keys.tuTurno }));
    await within(topBar()).findByRole('link', { name: 'Notificaciones' });
    expect(bell()).toBe(swayed);
    // Only the bell hangs: the other icons of the top bar are plain.
    expect(within(topBar()).getAllByTestId('bell')).toHaveLength(1);
  });

  it('marks the shell as a scene only on the Oficina', async () => {
    server();
    renderApp('/resultados');
    await bottomBarReady();
    expect(document.querySelector('.shell')).not.toHaveClass('is-scene');
    go('/');
    await waitFor(() => expect(document.querySelector('.shell')).toHaveClass('is-scene'));
    expect(document.querySelector('.route-view .of-root')).not.toBeNull();
  });

  it('on the phone animates each change of view by its kind, and nothing on the desktop or with reduced motion', async () => {
    const seen: { transform: unknown; duration: unknown }[] = [];
    const prototype = Element.prototype as { animate?: unknown };
    prototype.animate = function (keyframes: Keyframe[], options: KeyframeAnimationOptions) {
      seen.push({ transform: keyframes[0]?.transform, duration: options.duration });
      return { cancel: () => {}, addEventListener: () => {} };
    };
    try {
      stubMedia(PHONE_MEDIA);
      server();
      const first = renderApp('/resultados');
      await bottomBarReady();
      expect(seen).toEqual([]);
      go('/personas');
      await waitFor(() => expect(seen).toEqual([{ transform: 'translateY(8px)', duration: 180 }]));
      go('/calendario/pieza/p1');
      await screen.findByRole('heading', { name: 'Detalle de la pieza', level: 1 });
      expect(seen.at(-1)).toEqual({ transform: 'translateX(100%)', duration: 320 });
      // A change of query on the same view is not a change of view.
      const count = seen.length;
      go('/calendario/pieza/p1?x=1');
      await waitFor(() => expect(screen.getByTestId('location').textContent).toBe('/calendario/pieza/p1?x=1'));
      expect(seen).toHaveLength(count);
      go(-2);
      await waitFor(() => expect(screen.getByTestId('location').textContent).toBe('/personas'));
      expect(seen.slice(count).map((entry) => entry.transform)).toContain('translateX(-30%)');
      first.unmount();

      seen.length = 0;
      stubMedia([...PHONE_MEDIA, '(prefers-reduced-motion: reduce)']);
      const reduced = renderApp('/resultados');
      await bottomBarReady();
      go('/personas');
      await waitFor(() => expect(screen.getByTestId('location').textContent).toBe('/personas'));
      reduced.unmount();
      stubMedia(DESKTOP_MEDIA);
      renderApp('/resultados');
      await bottomBarReady();
      go('/personas');
      await waitFor(() => expect(screen.getByTestId('location').textContent).toBe('/personas'));
      expect(seen).toEqual([]);
    } finally {
      delete prototype.animate;
    }
  });
});

describe('Layout · banners', () => {
  it('shows the pause banner on every view, linking to Ajustes › Máquina', async () => {
    server(tuTurnoFixture(), overviewFixture({ control: { paused: true, reason: 'Reviso los topes', source: 'db', updated_at: null, updated_by: 'gustavo' } }));
    renderApp('/personas');
    const banner = await screen.findByRole('link', { name: /Máquina en pausa/ });
    expect(banner).toHaveTextContent('Máquina en pausa · Reviso los topes');
    expect(banner).not.toHaveTextContent('fijada en el entorno');
    expect(banner).toHaveAttribute('href', '/ajustes#maquina');
  });

  it('says when the stop comes from the environment', async () => {
    server(tuTurnoFixture(), overviewFixture({ control: { paused: true, reason: 'Mantenimiento', source: 'env', updated_at: null, updated_by: null } }));
    renderApp('/personas');
    expect(await screen.findByRole('link', { name: /Máquina en pausa/ })).toHaveTextContent('Mantenimiento · fijada en el entorno');
  });

  it('shows the account-paused variant and links to its Tu turno notice', async () => {
    server(
      tuTurnoFixture(),
      overviewFixture({
        accounts: [
          { id: 'acc-1', label: 'LinkedIn Gustavo', provider: 'directo', status: 'running', is_locked: false, paused: true, paused_reason: 'LinkedIn limitó las invitaciones', last_checked_at: null },
        ],
      }),
    );
    renderApp('/personas');
    const banner = await screen.findByRole('link', { name: /La cuenta de LinkedIn está en pausa/ });
    expect(banner).toHaveTextContent('LinkedIn limitó las invitaciones');
    expect(banner).toHaveAttribute('href', `/tu-turno#${turnoAnchor('account_paused:acc-1')}`);
  });

  it('shows no banner while the machine runs', async () => {
    server();
    renderApp('/personas');
    await screen.findByRole('heading', { name: 'Personas', level: 1 });
    await waitFor(() => expect(screen.queryByText(/en pausa/)).not.toBeInTheDocument());
  });

  it('opens offline with a session this device had: the office, the offline strip, and a retry', async () => {
    localStorage.setItem('oficina.sesion.abierta', '1');
    let up = false;
    fakeServer({
      'GET /api/v1/auth/session': () => {
        if (!up) throw new TypeError('Failed to fetch');
        return { body: SESSION_OK };
      },
      'GET /api/v1/tu-turno': { body: tuTurnoFixture() },
      'GET /api/v1/operador/overview': { body: overviewFixture() },
    });
    try {
      const { client } = renderApp('/personas');
      expect(await screen.findByRole('heading', { name: 'Personas', level: 1 })).toBeInTheDocument();
      expect(screen.getByText('Sin conexión. Mostrando lo último que cargó.')).toBeInTheDocument();
      expect(screen.queryByText('Entrar')).not.toBeInTheDocument();
      up = true;
      await act(() => client.refetchQueries({ queryKey: ['session'] }));
      await waitFor(() => expect(screen.queryByText('Sin conexión. Mostrando lo último que cargó.')).not.toBeInTheDocument());
    } finally {
      localStorage.removeItem('oficina.sesion.abierta');
    }
  });

  it('still asks to sign in when this device had no session and the server cannot be reached', async () => {
    localStorage.removeItem('oficina.sesion.abierta');
    fakeServer({
      'GET /api/v1/auth/session': () => {
        throw new TypeError('Failed to fetch');
      },
    });
    renderApp('/personas');
    expect(await screen.findByRole('button', { name: 'Reintentar' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Personas', level: 1 })).not.toBeInTheDocument();
  });

  it('shows the offline strip while the device is offline', async () => {
    server();
    const online = Object.getOwnPropertyDescriptor(Navigator.prototype, 'onLine');
    Object.defineProperty(navigator, 'onLine', { configurable: true, get: () => false });
    try {
      renderApp('/personas');
      expect(await screen.findByText('Sin conexión. Mostrando lo último que cargó.')).toBeInTheDocument();
    } finally {
      delete (navigator as { onLine?: boolean }).onLine;
      if (online) Object.defineProperty(Navigator.prototype, 'onLine', online);
    }
  });
});

describe('turnLabel', () => {
  it('names the count and the urgent items', () => {
    expect(turnLabel({ count: 0, critical: false, urgent: 0 })).toBe('Bandeja de entrada');
    expect(turnLabel({ count: 1, critical: false, urgent: 0 })).toBe('Bandeja de entrada, 1 pendiente');
    expect(turnLabel({ count: 4, critical: true, urgent: 2 })).toBe('Bandeja de entrada, 4 pendientes, 2 urgentes');
  });
});

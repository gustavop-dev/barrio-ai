import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { useState } from 'react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { oficinaEventosKey } from '../api/oficina';
import type { Activity } from '../api/types';
import { overviewFixture } from '../test/app';
import { fakeServer, type Handler, type Reply } from '../test/fakeServer';
import { createCaptura } from '../api/capturas';
import { Modal } from '../components/ui';
import { REDUCED_MOTION } from '../lib/media';
import { PHONE_MEDIA, stubMedia } from '../test/media';
import { renderAt } from '../test/render';
import { OfficeEngine } from '../scene/engine';
import { SHEET_FULL, SHEET_HALF } from '../scene/BottomSheet';
import { Oficina } from './Oficina';

const ACTIVIDAD = 'GET /api/v1/oficina/actividad';
const EVENTOS = 'GET /api/v1/oficina/eventos';
const OVERVIEW = 'GET /api/v1/operador/overview';

function activity(): Activity {
  const now = new Date().toISOString();
  return {
    updated_at: now,
    roles: {
      operador_cuenta: { status: 'trabajando', detail: 'Ejecutando comentario aprobado', since: now },
      relaciones_comunidad: { status: 'en_espera', detail: '', since: null },
      conversaciones_inbox: { status: 'diseno', detail: 'Contrato diseñado; aún sin implementar', since: null },
      copywriter_a: { status: 'en_espera', detail: '', since: null },
    },
  };
}

function server(routes: Record<string, Handler | Reply> = {}) {
  return fakeServer({
    [ACTIVIDAD]: { body: activity() },
    [OVERVIEW]: { body: overviewFixture() },
    [EVENTOS]: { body: { events: [], now: new Date().toISOString() } },
    ...routes,
  });
}

const renderOficina = () => renderAt('/', [{ path: '/', element: <Oficina /> }]);

function mockWide(wide: boolean) {
  vi.spyOn(window, 'matchMedia').mockImplementation(
    (query: string) =>
      ({
        matches: wide && query.includes('min-width: 1100px'),
        media: query,
        onchange: null,
        addEventListener: () => {},
        removeEventListener: () => {},
        addListener: () => {},
        removeListener: () => {},
        dispatchEvent: () => false,
      }) as unknown as MediaQueryList,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe('Oficina · states', () => {
  it('paints the scene still while the activity loads, with nothing above it', async () => {
    server({ [ACTIVIDAD]: () => new Promise<Reply>(() => {}) });
    renderOficina();
    expect(screen.getByText('Leyendo actividad…')).toBeInTheDocument();
    expect(screen.getByText('Abriendo la oficina…')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: /La oficina en pixel art/ })).toBeInTheDocument();
    // Rev 18: no scene bar, no light or ambient toggles, no Tu turno card above the scene.
    expect(screen.queryByText(/PLANTA ABIERTA/)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /ambiente|Luz de mañana|Tarde en el estudio/ })).not.toBeInTheDocument();
    expect(screen.queryByText(/dependen de ti/)).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1, name: 'Oficina' })).toBeInTheDocument();
  });

  it('says the activity is unavailable, keeps everyone still and retries', async () => {
    const api = server({ [ACTIVIDAD]: { status: 503, body: { detail: 'Servicio no disponible' } } });
    const user = userEvent.setup();
    renderOficina();
    expect(await screen.findByText('No se pudo leer la actividad.')).toBeInTheDocument();
    expect(screen.getByText('Mientras tanto los personajes quedan quietos: la oficina no simula trabajo.')).toBeInTheDocument();
    expect(screen.getByText('Actividad no disponible')).toBeInTheDocument();
    // No «now» line while the activity is unknown.
    expect(screen.queryByText('Abriendo la oficina…')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Operación/ }));
    expect(within(screen.getByRole('dialog')).getByRole('button', { name: /Operador de cuenta/ })).toHaveTextContent('Sin datos');

    api.on(ACTIVIDAD, { body: activity() });
    await user.click(screen.getByRole('button', { name: 'Reintentar' }));
    await waitFor(() => expect(screen.queryByText('No se pudo leer la actividad.')).not.toBeInTheDocument());
    expect(api.find('GET', '/api/v1/oficina/actividad').length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText(/^Actividad real · /)).toBeInTheDocument();
  });

  it('darkens the frozen scene while the machine is paused', async () => {
    server({ [OVERVIEW]: { body: overviewFixture({ control: { paused: true, reason: 'Revisando los topes', source: 'db', updated_at: null, updated_by: null } }) } });
    renderOficina();
    expect(await screen.findByTestId('oficina-pausa')).toBeInTheDocument();
    expect(await screen.findByText('La máquina está en pausa. Nadie toca tu LinkedIn.')).toBeInTheDocument();
  });

  it('shows the real activity and tags roles in design', async () => {
    server();
    renderOficina();
    expect(await screen.findByText(/^Actividad real · hace un momento/)).toBeInTheDocument();
    expect(screen.queryByTestId('oficina-pausa')).not.toBeInTheDocument();
    expect(screen.getByText('EN DISEÑO')).toBeInTheDocument();
    // Without events, the line says who is really working.
    expect(screen.getByText('Operación: Ejecutando comentario aprobado')).toBeInTheDocument();
  });
});

describe('Oficina · panel sheet', () => {
  it('includes the visual editor, its mission and registry link without inventing activity', async () => {
    server();
    const user = userEvent.setup();
    renderOficina();
    await screen.findByText(/^Actividad real/);
    await user.click(screen.getByRole('button', { name: 'Mesa editorial' }));
    const team = screen.getByRole('dialog', { name: 'Mesa editorial' });
    expect(within(team).getByText('4 INTEGRANTES · LA MESA LARGA')).toBeInTheDocument();
    await user.click(within(team).getByRole('button', { name: /Editor visual/ }));
    const role = screen.getByRole('dialog', { name: 'Editor visual' });
    expect(within(role).getByText('Propone y prepara la foto, infografía o carrusel de la pieza; el director decide.')).toBeInTheDocument();
    expect(within(role).getByText('Sin datos de actividad.')).toBeInTheDocument();
    expect(within(role).getByRole('link', { name: 'Ver definición y conexiones' })).toHaveAttribute('href', '/equipo?agente=editor_visual');
  });

  it('opens a team in a half-height sheet and closes it with «Cerrar»', async () => {
    server();
    const user = userEvent.setup();
    renderOficina();
    await screen.findByText(/^Actividad real/);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Relaciones', pressed: false }));
    const sheet = screen.getByRole('dialog', { name: 'Relaciones' });
    expect(sheet).toHaveAttribute('aria-modal', 'false');
    expect(within(sheet).getByText('ESPACIO DEL EQUIPO')).toBeInTheDocument();
    expect(within(sheet).getByText('2 INTEGRANTES · LA MESA DE LA COCINA')).toBeInTheDocument();
    expect(within(sheet).getByText('0 trabajando · 1 en espera · 1 en diseño')).toBeInTheDocument();
    expect(within(sheet).getByRole('button', { name: /Relaciones con la comunidad/ })).toHaveTextContent('En espera');
    expect(within(sheet).getByRole('button', { name: /Conversaciones e inbox/ })).toHaveTextContent('En diseño');
    expect(screen.getByRole('button', { name: 'Relaciones', pressed: true })).toBeInTheDocument();
    // The scene stays in the page, untouched.
    expect(screen.getByRole('img', { name: /La oficina en pixel art/ })).toBeInTheDocument();

    await user.click(within(sheet).getByRole('button', { name: 'Cerrar' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('opens a role from its team and closes when swiped down, or with Esc', async () => {
    server();
    const user = userEvent.setup();
    renderOficina();
    await screen.findByText(/^Actividad real/);

    await user.click(screen.getByRole('button', { name: 'Operación' }));
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: /Operador de cuenta/ }));
    const sheet = screen.getByRole('dialog', { name: 'Operador de cuenta' });
    expect(within(sheet).getByText('SERVICIO · OPERACIÓN')).toBeInTheDocument();
    expect(within(sheet).getByText(/no un agente de IA/)).toBeInTheDocument();
    expect(within(sheet).getByText('Trabajando · Ejecutando comentario aprobado')).toBeInTheDocument();
    expect(within(sheet).getByText('Nada todavía en esta sesión.')).toBeInTheDocument();
    expect(within(sheet).getByRole('link', { name: 'Ver en el Calendario' })).toHaveAttribute('href', '/calendario');

    // A short drag snaps back; one below a quarter of the room closes (the native app's snap sheet; jsdom's room is
    // its 768 px window, and the sheet opens at half of it).
    const grip = screen.getByTestId('sheet-grip');
    fireEvent.pointerDown(grip, { clientY: 400, pointerId: 1 });
    fireEvent.pointerMove(grip, { clientY: 420, pointerId: 1 });
    fireEvent.pointerUp(grip, { clientY: 420, pointerId: 1 });
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    fireEvent.pointerDown(grip, { clientY: 400, pointerId: 1 });
    fireEvent.pointerMove(grip, { clientY: 620, pointerId: 1 });
    fireEvent.pointerUp(grip, { clientY: 620, pointerId: 1 });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Mesa editorial' }));
    expect(screen.getByRole('dialog', { name: 'Mesa editorial' })).toBeInTheDocument();
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('shows the librarian as a service of the library, pointing to who uses it', async () => {
    server();
    const user = userEvent.setup();
    renderOficina();
    await screen.findByText(/^Actividad real/);

    await user.click(screen.getByRole('button', { name: 'Biblioteca' }));
    const sheet = screen.getByRole('dialog', { name: 'Bibliotecario' });
    expect(within(sheet).getByText('SERVICIO · BIBLIOTECA')).toBeInTheDocument();
    expect(within(sheet).getByText('Busca en la biblioteca lo que cada agente necesita: las clases del curso y lo que el equipo sabe de ti.')).toBeInTheDocument();
    expect(within(sheet).getByText(/Cada visita a la biblioteca es una consulta real de un agente/)).toBeInTheDocument();
    // It links to no knowledge view.
    expect(within(sheet).queryByRole('link')).not.toBeInTheDocument();

    await user.click(within(sheet).getByRole('button', { name: 'Ver quién la usa · Observatorio' }));
    const team = screen.getByRole('dialog', { name: 'Observatorio' });
    expect(within(team).getByText('2 INTEGRANTES · JUNTO A LA BIBLIOTECA')).toBeInTheDocument();
  });

  it('uses the side panel on desktop, with Operación by default', async () => {
    mockWide(true);
    server();
    const user = userEvent.setup();
    renderOficina();
    await screen.findByText(/^Actividad real/);
    const side = screen.getByRole('complementary', { name: 'Operación' });
    expect(within(side).getByRole('button', { name: /Operador de cuenta/ })).toHaveTextContent('Trabajando');
    await user.click(screen.getByRole('button', { name: 'El barrio' }));
    expect(screen.getByRole('complementary', { name: 'El barrio' })).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});

describe('Oficina · events', () => {
  it('narrates real events, polls from the last one seen and lists them in the role panel', async () => {
    const ts = new Date().toISOString();
    const api = server({
      [EVENTOS]: { body: { events: [{ id: 7, ts, tipo: 'consulta_biblioteca', rol: 'copywriter_a', destino: 'biblioteca', detalle: 'clase 03' }], now: ts } },
    });
    const user = userEvent.setup();
    const { client } = renderOficina();
    await screen.findByText(/^Actividad real/);
    expect(await screen.findByText('Copywriter A va a la biblioteca: “clase 03”')).toBeInTheDocument();
    expect(api.find('GET', '/api/v1/oficina/eventos')[0]!.search.get('desde')).toBeNull();

    api.on(EVENTOS, { body: { events: [], now: new Date().toISOString() } });
    await client.refetchQueries({ queryKey: oficinaEventosKey });
    await waitFor(() => expect(api.find('GET', '/api/v1/oficina/eventos').length).toBe(2));
    expect(api.find('GET', '/api/v1/oficina/eventos')[1]!.search.get('desde')).toBe(ts);

    await user.click(screen.getByRole('button', { name: 'Mesa editorial' }));
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: /Copywriter A/ }));
    const sheet = screen.getByRole('dialog', { name: 'Copywriter A' });
    expect(within(sheet).getByText('LO ÚLTIMO QUE HIZO')).toBeInTheDocument();
    expect(within(sheet).getAllByText('Copywriter A va a la biblioteca: “clase 03”').length).toBeGreaterThan(0);
  });

  it('stops polling when the feed is not available to this user', async () => {
    const api = server({ [EVENTOS]: { status: 403, body: { detail: 'Sin permiso' } } });
    renderOficina();
    await screen.findByText(/^Actividad real/);
    await waitFor(() => expect(api.find('GET', '/api/v1/oficina/eventos').length).toBe(1));
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });
});

/** The phone layout with reduced motion: the panel and the camera jump, so nothing waits for a timer. */
const phone = () => stubMedia([...PHONE_MEDIA, REDUCED_MOTION]);

/** The history goes back (the system's back, the edge swipe) and the page hears it. */
async function goBack() {
  const heard = new Promise<void>((resolve) => window.addEventListener('popstate', () => resolve(), { once: true }));
  window.history.back();
  await act(async () => {
    await heard;
  });
}

describe('Oficina · phone', () => {
  afterEach(() => {
    window.history.replaceState(null, '');
  });

  it('shows the scene in its own viewport, away from the shell\'s pull, and keeps the teams for assistive tech', async () => {
    phone();
    server();
    renderOficina();
    const canvas = await screen.findByRole('img', { name: /La oficina en pixel art/ });
    const scene = canvas.closest('.of-scene')!;
    expect(scene).toHaveAttribute('data-no-pull');
    expect(canvas.closest('.of-root')).toHaveClass('is-phone');
    // No integer-scale stage: the camera decides the size.
    expect(document.querySelector('.of-stage')).toBeNull();
    // The team strip stays in the page (CSS shows it only when focused): the canvas is not the only way in.
    const teams = screen.getByRole('group', { name: 'Equipos' });
    expect(within(teams).getAllByRole('button').map((button) => button.textContent)).toContain('Biblioteca');
    // The name tags are only targets for a finger.
    for (const tag of document.querySelectorAll('.of-zone-label')) expect(tag).toHaveAttribute('aria-hidden', 'true');
  });

  it('refreshes activity, machine and events from its own control', async () => {
    phone();
    const api = server();
    const user = userEvent.setup();
    renderOficina();
    await waitFor(() => expect(api.find('GET', '/api/v1/oficina/eventos').length).toBe(1));
    const counts = () => ['/api/v1/oficina/actividad', '/api/v1/operador/overview', '/api/v1/oficina/eventos'].map((path) => api.find('GET', path).length);
    const before = counts();
    await user.click(screen.getByRole('button', { name: 'Actualizar' }));
    await waitFor(() => expect(counts()).toEqual(before.map((count) => count + 1)));
    expect(await screen.findByRole('button', { name: 'Actualizar' })).toBeEnabled();
  });

  it('opens the panel at half height, says what the chosen agent is doing, and the system back closes it', async () => {
    phone();
    server();
    const user = userEvent.setup();
    renderOficina();
    await screen.findByRole('img', { name: /La oficina en pixel art/ });
    await screen.findByText('Operación: Ejecutando comentario aprobado');
    const entries = window.history.length;

    await user.click(screen.getByRole('button', { name: 'Operación' }));
    const team = screen.getByRole('dialog', { name: 'Operación' });
    expect(team).toHaveAttribute('data-snap', 'half');
    expect(team).toHaveAttribute('aria-modal', 'false');
    expect(window.history.length).toBe(entries + 1);

    // A role from the team: the same history entry, and the «now» line narrates the selection.
    await user.click(within(team).getByRole('button', { name: /Operador de cuenta/ }));
    expect(screen.getByRole('dialog', { name: 'Operador de cuenta' })).toBeInTheDocument();
    expect(window.history.length).toBe(entries + 1);
    expect(within(screen.getByTestId('office-narration')).getByText('Operador de cuenta · Trabajando en su puesto')).toBeInTheDocument();

    await goBack();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    // Still the Oficina: the router never saw the panel's entry.
    expect(screen.getByTestId('location')).toHaveTextContent('/');
    expect(screen.getByRole('img', { name: /La oficina en pixel art/ })).toBeInTheDocument();
  });

  it('«Cerrar» also takes the panel\'s entry out of the history, once', async () => {
    phone();
    server();
    const user = userEvent.setup();
    renderOficina();
    await screen.findByRole('img', { name: /La oficina en pixel art/ });
    const state = () => (window.history.state as { oficinaPanel?: unknown } | null)?.oficinaPanel;

    await user.click(screen.getByRole('button', { name: 'Relaciones' }));
    expect(state()).toEqual({ kind: 'team', id: 'relaciones' });
    const left = new Promise<void>((resolve) => window.addEventListener('popstate', () => resolve(), { once: true }));
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Cerrar' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    await act(async () => {
      await left;
    });
    expect(state()).toBeUndefined();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    // The next panel gets an entry of its own again.
    await user.click(screen.getByRole('button', { name: 'El barrio' }));
    expect(state()).toEqual({ kind: 'team', id: 'barrio' });
    expect(screen.getByRole('dialog', { name: 'El barrio' })).toBeInTheDocument();
  });

  it('stops the scene under the panel at full height and under a modal', async () => {
    stubMedia([...PHONE_MEDIA]);
    server();
    const user = userEvent.setup();
    // The frame loop is the only caller of OfficeEngine.step.
    const step = vi.spyOn(OfficeEngine.prototype, 'step');
    const frames: FrameRequestCallback[] = [];
    vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => frames.push(callback));
    vi.stubGlobal('cancelAnimationFrame', (handle: number) => void (frames[handle - 1] = () => {}));
    let time = 0;
    const tick = (count = 3) =>
      act(() => {
        for (let n = 0; n < count; n++) {
          time += 16;
          for (const callback of frames.splice(0)) callback(time);
        }
      });
    function Host() {
      const [open, setOpen] = useState(false);
      return (
        <>
          <Oficina />
          <button type="button" onClick={() => setOpen(true)}>
            Abrir aviso
          </button>
          {open ? (
            <Modal title="Aviso" onClose={() => setOpen(false)}>
              <p>Algo encima de la escena.</p>
            </Modal>
          ) : null}
        </>
      );
    }
    renderAt('/', [{ path: '/', element: <Host /> }]);
    await screen.findByText('Operación: Ejecutando comentario aprobado');
    tick();
    const running = step.mock.calls.length;
    expect(running).toBeGreaterThan(0);
    tick();
    expect(step.mock.calls.length).toBeGreaterThan(running);

    // The panel at half height leaves the scene in sight: it keeps moving.
    await user.click(screen.getByRole('button', { name: 'Operación' }));
    tick();
    const half = step.mock.calls.length;
    tick();
    expect(step.mock.calls.length).toBeGreaterThan(half);
    await user.click(screen.getByRole('button', { name: 'Ampliar' }));
    tick();
    const full = step.mock.calls.length;
    tick(6);
    expect(step.mock.calls.length).toBe(full);
    await user.click(screen.getByRole('button', { name: 'Media pantalla' }));
    tick();
    expect(step.mock.calls.length).toBeGreaterThan(full);

    // A modal over the scene.
    await user.click(screen.getByRole('button', { name: 'Abrir aviso' }));
    await screen.findByRole('dialog', { name: 'Aviso' });
    tick();
    const covered = step.mock.calls.length;
    tick(6);
    expect(step.mock.calls.length).toBe(covered);
    expect(SHEET_HALF).toBeLessThan(SHEET_FULL);
  });

  it('receives a capture sent to the team, once', async () => {
    phone();
    const api = server({ 'POST /api/v1/capturas': { status: 201, body: { id: 'c1' } } });
    const receive = vi.spyOn(OfficeEngine.prototype, 'receiveCapture');
    const { client } = renderOficina();
    await screen.findByRole('img', { name: /La oficina en pixel art/ });
    expect(receive).not.toHaveBeenCalled();
    const cache = client.getMutationCache();
    await act(async () => {
      await cache.build(client, { mutationFn: createCaptura }).execute({ nota: 'Una idea' });
    });
    expect(api.find('POST', '/api/v1/capturas')).toHaveLength(1);
    expect(receive).toHaveBeenCalledTimes(1);
  });

  it('keeps everyone still until the machine\'s state is known, and offers the retries over the scene', async () => {
    phone();
    const api = server({ [OVERVIEW]: { status: 500, body: { detail: 'Fallo' } }, [EVENTOS]: { status: 500, body: { detail: 'Fallo' } } });
    const frozen = vi.spyOn(OfficeEngine.prototype, 'setFrozen');
    const user = userEvent.setup();
    renderOficina();
    const machine = (await screen.findByText('No se pudo leer el estado de la máquina.')).closest('.of-pie')!;
    expect(machine).not.toBeNull();
    expect(await screen.findByText('No se pudieron leer los eventos.')).toBeInTheDocument();
    expect(frozen.mock.calls.every(([value]) => value === true)).toBe(true);
    api.on(OVERVIEW, { body: overviewFixture() });
    const retries = within(machine as HTMLElement).getAllByRole('button', { name: 'Reintentar' });
    await user.click(retries[0]!);
    await waitFor(() => expect(screen.queryByText('No se pudo leer el estado de la máquina.')).not.toBeInTheDocument());
    await waitFor(() => expect(frozen).toHaveBeenLastCalledWith(false));
  });
});

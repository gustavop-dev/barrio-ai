import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { overviewFixture, renderApp, tuTurnoFixture } from '../test/app';
import { fakeServer, SESSION_OK, type Handler, type Reply } from '../test/fakeServer';
import { accountFixture, contactFixture, opportunityFixture, page, redSummaryFixture, referentFixture } from '../test/fixtures/personas';
import { PHONE_MEDIA, stubMedia } from '../test/media';
import { LONG_PRESS_MS } from './personas/useTouchDrag';

function server(routes: Record<string, Handler | Reply>) {
  return fakeServer({
    'GET /api/v1/auth/session': { body: SESSION_OK },
    'GET /api/v1/tu-turno': { body: tuTurnoFixture() },
    'GET /api/v1/operador/overview': { body: overviewFixture() },
    ...routes,
  });
}

function wide() {
  vi.spyOn(window, 'matchMedia').mockImplementation(
    (query: string) =>
      ({
        matches: query === '(min-width: 1100px)' || query === '(min-width: 900px)',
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

const lucia = contactFixture('c-1', {
  your_turn: true,
  display_stage: 'opportunity',
  stage: 'connected',
  last_event: { at: new Date(Date.now() - 2 * 86_400_000).toISOString(), event: 'followed', detail: '' },
});
const diego = contactFixture('c-2', {
  display_name: 'Diego Supuesto',
  headline: 'Founder @ Rumbo Pagos (seed)',
  source: 'search',
  evidence: { query: 'founders pre-seed Colombia' },
  classification: {},
  display_stage: 'candidate',
  stage: 'candidate',
});

describe('Personas · Barrio', () => {
  it('shows the funnel chips with counts and the rows of people', async () => {
    server({ 'GET /api/v1/red/summary': { body: redSummaryFixture() }, 'GET /api/v1/red/contacts': page([lucia, diego]) });
    renderApp('/personas');

    expect(await screen.findByRole('heading', { level: 1, name: 'Personas' })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Barrio' })).toHaveAttribute('aria-selected', 'true');
    const chips = within(await screen.findByRole('group', { name: 'Filtrar por etapa' }));
    expect(await chips.findByRole('button', { name: 'Todas · 51' })).toHaveAttribute('aria-pressed', 'true');
    expect(chips.getAllByRole('button').map((chip) => chip.textContent)).toEqual([
      'Todas · 51',
      'Por clasificar · 12',
      'Encaja · 9',
      'Seguido · 8',
      'Invitado · 6',
      'Conectado · 7',
      'En conversación · aún no disponible',
      'Oportunidad · 1',
      'Te invitó · 1',
      'Cerrado · 2',
      'Descartado · 6',
    ]);
    expect(chips.getByRole('button', { name: 'En conversación · aún no disponible' })).toBeDisabled();

    const list = within(await screen.findByRole('list', { name: 'Personas del barrio' }));
    const first = list.getByRole('link', { name: /Lucía Ficticia/ });
    expect(first).toHaveAttribute('href', '/personas/c-1');
    expect(within(first).getByText('Oportunidad')).toBeInTheDocument();
    expect(within(first).getByText('Comprador')).toBeInTheDocument();
    expect(within(first).getByText('ProjectApp')).toBeInTheDocument();
    expect(within(first).getByText('Comentó en un post de Elena Prueba · Seguida hace 2 días')).toBeInTheDocument();
    expect(within(first).getByText('Te toca')).toBeInTheDocument();

    const second = list.getByRole('link', { name: /Diego Supuesto/ });
    expect(within(second).getByText('Sin clasificar todavía')).toBeInTheDocument();
    expect(within(second).getByText(/Búsqueda: founders pre-seed Colombia/)).toBeInTheDocument();
    expect(within(second).queryByText('Te toca')).not.toBeInTheDocument();
  });

  it('filters by stage from a chip and says so when nobody is there', async () => {
    const api = server({
      'GET /api/v1/red/summary': { body: redSummaryFixture() },
      'GET /api/v1/red/contacts': ({ search }) => (search.get('stage') === 'fit' ? page([]) : page([lucia])),
    });
    renderApp('/personas');
    const chips = within(await screen.findByRole('group', { name: 'Filtrar por etapa' }));
    await userEvent.click(await chips.findByRole('button', { name: 'Encaja · 9' }));
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/personas?etapa=fit'));
    expect(await screen.findByText('Nadie en «Encaja» ahora mismo')).toBeInTheDocument();
    expect(api.find('GET', '/api/v1/red/contacts').at(-1)!.search.get('stage')).toBe('fit');
    await userEvent.click(screen.getByRole('button', { name: 'Quitar filtros' }));
    expect(await screen.findByRole('link', { name: /Lucía Ficticia/ })).toBeInTheDocument();
  });

  it('keeps the old /red?etapa= links and asks for the opportunity stage', async () => {
    const api = server({ 'GET /api/v1/red/summary': { body: redSummaryFixture() }, 'GET /api/v1/red/contacts': page([lucia]) });
    renderApp('/personas?etapa=opportunity');
    expect(await screen.findByRole('button', { name: 'Oportunidad · 1' })).toHaveAttribute('aria-pressed', 'true');
    await waitFor(() => expect(api.find('GET', '/api/v1/red/contacts')[0]!.search.get('stage')).toBe('opportunity'));
  });

  it('searches by name and filters by role, modality and origin', async () => {
    const api = server({ 'GET /api/v1/red/summary': { body: redSummaryFixture() }, 'GET /api/v1/red/contacts': page([lucia]) });
    renderApp('/personas');
    await screen.findByRole('link', { name: /Lucía Ficticia/ });

    await userEvent.type(screen.getByRole('searchbox', { name: 'Buscar por nombre' }), 'luc');
    await waitFor(() => expect(api.find('GET', '/api/v1/red/contacts').at(-1)!.search.get('q')).toBe('luc'));

    const more = screen.getByRole('button', { name: 'Más filtros: rol, modalidad y origen' });
    expect(more).toHaveAttribute('aria-expanded', 'false');
    await userEvent.click(more);
    await userEvent.selectOptions(screen.getByLabelText('Rol del barrio'), 'comprador');
    await userEvent.selectOptions(screen.getByLabelText('Modalidad'), 'projectapp');
    await userEvent.selectOptions(screen.getByLabelText('Origen'), 'commenter');
    await waitFor(() => {
      const last = api.find('GET', '/api/v1/red/contacts').at(-1)!.search;
      expect([last.get('q'), last.get('role'), last.get('modality'), last.get('source')]).toEqual(['luc', 'comprador', 'projectapp', 'commenter']);
    });
    expect(screen.getByRole('button', { name: 'Más filtros: rol, modalidad y origen (3 activos)' })).toBeInTheDocument();
    // The row link keeps the filters, so the list comes back the same.
    expect(screen.getByRole('link', { name: /Lucía Ficticia/ }).getAttribute('href')).toContain('rol=comprador');
  });

  it('warns when the network is off and when invitations are paused', async () => {
    server({
      'GET /api/v1/red/summary': { body: redSummaryFixture({ enabled: false, invites_blocked: { blocked: true, reason: 'LinkedIn rechazó invitaciones por límite semanal.' } }) },
      'GET /api/v1/red/contacts': page([lucia]),
    });
    renderApp('/personas');
    expect(await screen.findByText('La red está apagada en el servidor')).toBeInTheDocument();
    const paused = screen.getByText('Invitaciones en pausa: LinkedIn las limitó').closest('.note') as HTMLElement;
    expect(paused).toHaveTextContent('LinkedIn rechazó invitaciones por límite semanal.');
    expect(paused).toHaveTextContent('El equipo sigue observando y siguiendo.');
  });

  it('shows the empty state, and an error with retry', async () => {
    let fail = true;
    server({
      'GET /api/v1/red/summary': { body: redSummaryFixture() },
      'GET /api/v1/red/contacts': () => (fail ? { status: 500, body: { detail: 'Error del servidor' } } : page([])),
    });
    renderApp('/personas');
    expect(await screen.findByText('Error del servidor')).toBeInTheDocument();
    fail = false;
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }));
    expect(await screen.findByText('Aún no hay personas')).toBeInTheDocument();
    expect(screen.getByText('El equipo empieza a descubrir cuando lee los comentarios de los referentes.')).toBeInTheDocument();
  });

  it('loads more people page by page', async () => {
    const api = server({
      'GET /api/v1/red/summary': { body: redSummaryFixture() },
      'GET /api/v1/red/contacts': ({ search }) => (search.get('page') === '2' ? page([diego]) : page([lucia], 'http://x/api/v1/red/contacts?page=2')),
    });
    renderApp('/personas');
    await userEvent.click(await screen.findByRole('button', { name: 'Cargar más' }));
    expect(await screen.findByRole('link', { name: /Diego Supuesto/ })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Lucía Ficticia/ })).toBeInTheDocument();
    expect(api.find('GET', '/api/v1/red/contacts').map((r) => r.search.get('page'))).toContain('2');
    expect(screen.queryByRole('button', { name: 'Cargar más' })).not.toBeInTheDocument();
  });
});

describe('Personas · Conexiones (teléfono)', () => {
  // Connections only, as the native app (Gustavo, 12/11/2026): the agents' queue never reaches this list.
  const sofia = contactFixture('c-1', {
    display_name: 'Sofía Inventada',
    headline: 'Gerente de una cooperativa de ahorro que abre oficinas en tres ciudades',
    location: 'Medellín, Colombia',
    stage: 'connected',
    display_stage: 'opportunity',
    // 10 November, 22:00 in Bogotá.
    connected_at: '2026-11-11T03:00:00Z',
    your_turn: true,
  });
  const tomas = contactFixture('c-2', {
    display_name: 'Tomás Supuesto',
    headline: 'Fundador de una edtech en etapa semilla',
    location: '',
    stage: 'connected',
    display_stage: 'connected',
    classification: { fit: true, role: 'par' },
    connected_at: '2026-11-03T15:00:00Z',
  });
  // Connected before connected_at existed and never labelled.
  const ines = contactFixture('c-3', {
    display_name: 'Inés Ejemplo',
    headline: '',
    location: 'Bogotá, Colombia',
    stage: 'connected',
    display_stage: 'connected',
    classification: {},
    connected_at: null,
    updated_at: '2026-09-20T15:00:00Z',
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('lists only the connections, grouped by when they accepted, each with its role, headline, place and date', async () => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date('2026-11-12T20:00:00Z'));
    stubMedia(PHONE_MEDIA);
    const api = server({ 'GET /api/v1/red/summary': { body: redSummaryFixture() }, 'GET /api/v1/red/contacts': page([sofia, tomas, ines]) });
    renderApp('/personas');
    expect(await screen.findByRole('tab', { name: 'Conexiones' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.queryByRole('tab', { name: 'Barrio' })).not.toBeInTheDocument();
    await screen.findByRole('link', { name: /Sofía Inventada/ });
    const asked = api.find('GET', '/api/v1/red/contacts')[0]!.search;
    expect(asked.get('vista')).toBe('conexiones');
    expect(asked.get('stage')).toBeNull();

    // Most recent first, under «Esta semana», «Este mes» and «Antes» (Bogotá days).
    expect(screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual(['Esta semana', 'Este mes', 'Antes']);
    const first = screen.getByRole('link', { name: /Sofía Inventada/ });
    expect(first).toHaveAttribute('href', '/personas/c-1');
    expect(within(first).getByText('Comprador')).toBeInTheDocument();
    expect(within(first).getByText('Gerente de una cooperativa de ahorro que abre oficinas en tres ciudades')).toBeInTheDocument();
    expect(within(first).getByText('Medellín, Colombia')).toBeInTheDocument();
    expect(within(first).getByText('Aceptó el 10/11')).toBeInTheDocument();
    expect(within(first).getByText('Te toca')).toBeInTheDocument();
    // No funnel stage on a row: everybody here is connected.
    expect(within(first).queryByText('Oportunidad')).not.toBeInTheDocument();

    const second = within(within(screen.getByRole('list', { name: 'Este mes' })).getByRole('link', { name: /Tomás Supuesto/ }));
    expect(second.getByText('Par')).toBeInTheDocument();
    expect(second.getByText('Aceptó el 03/11')).toBeInTheDocument();
    expect(second.queryByText('Te toca')).not.toBeInTheDocument();

    const third = within(within(screen.getByRole('list', { name: 'Antes' })).getByRole('link', { name: /Inés Ejemplo/ }));
    expect(third.getByText('Sin etiqueta')).toBeInTheDocument();
    expect(third.getByText('Bogotá, Colombia')).toBeInTheDocument();
    expect(third.queryByText(/^Aceptó el/)).not.toBeInTheDocument();

    // The funnel chips and «Más filtros» are the desktop's.
    expect(screen.queryByRole('group', { name: 'Filtrar por etapa' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Más filtros/ })).not.toBeInTheDocument();
  });

  it('filters by role from a chip with its count, toggles back to «Todas», and searches by name with a clear button', async () => {
    stubMedia(PHONE_MEDIA);
    const api = server({
      'GET /api/v1/red/summary': { body: redSummaryFixture() },
      'GET /api/v1/red/contacts': ({ search }) => (search.get('role') === 'par' ? page([tomas]) : search.get('q') === 'zzz' ? page([]) : page([sofia, tomas, ines])),
    });
    renderApp('/personas');
    const chips = within(await screen.findByRole('group', { name: 'Filtrar por etiqueta' }));
    expect(await chips.findByRole('button', { name: 'Todas · 7' })).toHaveAttribute('aria-pressed', 'true');
    expect(chips.getAllByRole('button').map((chip) => chip.textContent)).toEqual(['Todas · 7', 'Compradores · 3', 'Pares · 2', 'Divulgadores · 1', 'Sin etiqueta · 1']);
    await screen.findByRole('link', { name: /Sofía Inventada/ });

    await userEvent.click(chips.getByRole('button', { name: 'Pares · 2' }));
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/personas?rol=par'));
    await waitFor(() => expect(screen.queryByRole('link', { name: /Sofía Inventada/ })).not.toBeInTheDocument());
    expect(api.find('GET', '/api/v1/red/contacts').at(-1)!.search.get('role')).toBe('par');
    expect(api.find('GET', '/api/v1/red/contacts').at(-1)!.search.get('vista')).toBe('conexiones');
    await userEvent.click(chips.getByRole('button', { name: 'Pares · 2' }));
    expect(chips.getByRole('button', { name: 'Todas · 7' })).toHaveAttribute('aria-pressed', 'true');
    expect(await screen.findByRole('link', { name: /Sofía Inventada/ })).toBeInTheDocument();

    const box = screen.getByRole('searchbox', { name: 'Buscar por nombre' });
    expect(screen.queryByRole('button', { name: 'Borrar la búsqueda' })).not.toBeInTheDocument();
    await userEvent.type(box, 'zzz');
    await waitFor(() => expect(api.find('GET', '/api/v1/red/contacts').at(-1)!.search.get('q')).toBe('zzz'));
    expect(await screen.findByText('Nadie coincide')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Borrar la búsqueda' }));
    expect(box).toHaveValue('');
    expect(await screen.findByRole('link', { name: /Sofía Inventada/ })).toBeInTheDocument();
  });

  it('ignores the funnel filters of old links (?etapa=, ?modalidad=, ?origen=) and keeps the role', async () => {
    stubMedia(PHONE_MEDIA);
    const api = server({ 'GET /api/v1/red/summary': { body: redSummaryFixture() }, 'GET /api/v1/red/contacts': page([sofia]) });
    renderApp('/personas?etapa=connected&modalidad=projectapp&origen=search&rol=comprador');
    expect(await screen.findByRole('button', { name: 'Compradores · 3' })).toHaveAttribute('aria-pressed', 'true');
    await screen.findByRole('link', { name: /Sofía Inventada/ });
    const asked = api.find('GET', '/api/v1/red/contacts')[0]!.search;
    expect([asked.get('vista'), asked.get('role'), asked.get('stage'), asked.get('modality'), asked.get('source')]).toEqual(['conexiones', 'comprador', null, null, null]);
  });

  it('says so when there are no connections yet, and offers «Quitar filtros» when a filter leaves nobody', async () => {
    stubMedia(PHONE_MEDIA);
    server({ 'GET /api/v1/red/summary': { body: redSummaryFixture() }, 'GET /api/v1/red/contacts': page([]) });
    renderApp('/personas?rol=par');
    expect(await screen.findByText('Nadie coincide')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Quitar filtros' }));
    expect(await screen.findByText('Todavía no hay conexiones')).toBeInTheDocument();
    expect(screen.getByText('Aquí aparece cada persona cuando acepta la invitación.')).toBeInTheDocument();
  });
});

describe('Personas · Oportunidades', () => {
  const board = [
    opportunityFixture('o-1'),
    opportunityFixture('o-2', {
      person: 'Marta Inventada',
      contact: null,
      person_name: 'Marta Inventada',
      company: 'Cosecha Data',
      modality: 'personal_startups',
      stage: 'conversacion',
      next_action: 'Responder su mensaje',
      next_action_at: null,
      days_in_stage: 4,
    }),
    opportunityFixture('o-3', { person: 'Pablo Ficticio', company: 'Faro Salud', stage: 'sin_acuerdo', closed_at: '2026-10-30T15:00:00Z', contact: null, person_name: 'Pablo Ficticio' }),
  ];

  it('groups the opportunities by stage on mobile and moves one with the stage selector', async () => {
    const api = server({
      'GET /api/v1/oportunidades': page(board),
      'PATCH /api/v1/oportunidades/o-2': ({ body }) => ({ body: { ...board[1], ...(body as object) } }),
    });
    renderApp('/personas?pestana=oportunidades');
    expect(await screen.findByRole('tab', { name: 'Oportunidades' })).toHaveAttribute('aria-selected', 'true');
    const groups = await screen.findAllByRole('heading', { level: 3 });
    expect(groups.map((h) => h.textContent)).toEqual(['Necesidad identificada · 1', 'Conversación · 1']);

    const lucia = screen.getByRole('article', { name: 'Lucía Ficticia, Necesidad identificada' });
    expect(within(lucia).getByRole('link', { name: 'Lucía Ficticia' })).toHaveAttribute('href', '/personas/c-1');
    expect(within(lucia).getByText('Huerta Labs')).toBeInTheDocument();
    expect(within(lucia).getByText('ProjectApp')).toBeInTheDocument();
    expect(within(lucia).getByText(/Enviar la propuesta de piloto · /)).toBeInTheDocument();
    expect(within(lucia).getByText('1 día en esta etapa')).toBeInTheDocument();

    const marta = screen.getByRole('article', { name: 'Marta Inventada, Conversación' });
    expect(within(marta).queryByRole('link')).not.toBeInTheDocument();
    await userEvent.selectOptions(within(marta).getByRole('combobox', { name: /^Etapa de Marta Inventada/ }), 'reunion');
    await waitFor(() => expect(api.find('PATCH', '/api/v1/oportunidades/o-2')).toHaveLength(1));
    expect(api.find('PATCH', '/api/v1/oportunidades/o-2')[0]!.body).toEqual({ stage: 'reunion' });
    expect(await screen.findByText('Movida a «Reunión»')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Deshacer' }));
    await waitFor(() => expect(api.find('PATCH', '/api/v1/oportunidades/o-2')).toHaveLength(2));
    expect(api.find('PATCH', '/api/v1/oportunidades/o-2')[1]!.body).toEqual({ stage: 'conversacion' });

    const closed = screen.getByText('Cerradas sin acuerdo · 1');
    expect(closed.closest('details')).not.toHaveAttribute('open');
    expect(screen.getByText('Faro Salud · ProjectApp · cerrada el 30 de octubre')).toBeInTheDocument();
  });

  it('says so when «Deshacer» fails, and the card stays in the stage it was moved to (PRS-07)', async () => {
    // The server keeps what it saved: it accepts the move and refuses the undo.
    let stage = 'conversacion';
    let patches = 0;
    const api = server({
      'GET /api/v1/oportunidades': () => page(board.map((item) => (item.id === 'o-2' ? { ...item, stage } : item))),
      'PATCH /api/v1/oportunidades/o-2': ({ body }) => {
        patches += 1;
        if (patches > 1) return { status: 500, body: { detail: 'Error del servidor' } };
        stage = (body as { stage: string }).stage;
        return { body: { ...board[1], stage } };
      },
    });
    renderApp('/personas?pestana=oportunidades');
    const marta = await screen.findByRole('article', { name: 'Marta Inventada, Conversación' });
    await userEvent.selectOptions(within(marta).getByRole('combobox', { name: /^Etapa de Marta Inventada/ }), 'reunion');
    expect(await screen.findByText('Movida a «Reunión»')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Deshacer' }));
    await waitFor(() => expect(api.find('PATCH', '/api/v1/oportunidades/o-2')).toHaveLength(2));
    expect(await screen.findByText('No se pudo deshacer: sigue en «Reunión»')).toBeInTheDocument();
    expect(screen.getByRole('article', { name: 'Marta Inventada, Reunión' })).toBeInTheDocument();
    expect(screen.queryByRole('article', { name: 'Marta Inventada, Conversación' })).not.toBeInTheDocument();
  });

  describe('drag on the phone', () => {
    /** Where each stage group sits on screen while dragging (newest stage first, as the list). */
    const ZONES: Record<string, [number, number]> = {
      acuerdo: [100, 180],
      propuesta: [200, 280],
      reunion: [300, 380],
      cualificada: [400, 480],
      necesidad: [500, 640],
      conversacion: [660, 760],
    };
    function placeGroups() {
      const original = HTMLElement.prototype.getBoundingClientRect;
      vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
        const zone = ZONES[this.dataset.dropStage ?? ''];
        if (!zone) return original.call(this);
        return { top: zone[0], bottom: zone[1], left: 16, right: 374, width: 358, height: zone[1] - zone[0], x: 16, y: zone[0], toJSON: () => ({}) };
      });
    }
    const hold = () => act(() => new Promise((resolve) => setTimeout(resolve, LONG_PRESS_MS + 50)));
    const finger = (x: number, y: number) => ({ touches: [{ clientX: x, clientY: y }] });

    afterEach(() => {
      vi.restoreAllMocks();
    });

    it('lifts a card after a long press, shows every stage as a drop zone and moves it once on release', async () => {
      stubMedia(PHONE_MEDIA);
      placeGroups();
      const api = server({
        'GET /api/v1/oportunidades': page(board),
        'PATCH /api/v1/oportunidades/o-1': ({ body }) => ({ body: { ...board[0], ...(body as object) } }),
      });
      renderApp('/personas?pestana=oportunidades');
      const lucia = await screen.findByRole('article', { name: 'Lucía Ficticia, Necesidad identificada' });
      expect(lucia).toHaveAccessibleDescription('Mantén pulsada la tarjeta para arrastrarla a otra etapa, o usa el selector Etapa.');
      expect(screen.queryByText('Suéltala aquí')).not.toBeInTheDocument();

      fireEvent.touchStart(within(lucia).getByText('Huerta Labs'), finger(120, 560));
      await hold();
      expect(lucia).toHaveClass('lifted');
      expect(screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual([
        'Acuerdo · 0',
        'Propuesta · 0',
        'Reunión · 0',
        'Cualificada · 0',
        'Necesidad identificada · 1',
        'Conversación · 1',
      ]);
      expect(screen.getAllByText('Suéltala aquí')).toHaveLength(4);

      // A lifted card holds the page still: its moves are neither the page's scroll nor a pull to refresh (it ends
      // well below where it started, at the top of the page).
      expect(fireEvent.touchMove(lucia, finger(120, 640))).toBe(false);
      expect(fireEvent.touchMove(lucia, finger(120, 720))).toBe(false);
      expect(screen.getByRole('region', { name: 'Conversación: 1' })).toHaveClass('zone-on');
      expect(fireEvent.touchMove(lucia, finger(120, 340))).toBe(false);
      expect(screen.getByRole('region', { name: 'Reunión: 0' })).toHaveClass('zone-on');
      expect(screen.getByRole('region', { name: 'Conversación: 1' })).not.toHaveClass('zone-on');
      expect(fireEvent.touchMove(lucia, finger(120, 720))).toBe(false);
      fireEvent.touchEnd(lucia, { touches: [] });
      expect(screen.queryByText('Actualizando…')).not.toBeInTheDocument();

      await waitFor(() => expect(api.find('PATCH', '/api/v1/oportunidades/o-1')).toHaveLength(1));
      expect(api.find('PATCH', '/api/v1/oportunidades/o-1')[0]!.body).toEqual({ stage: 'conversacion' });
      expect(await screen.findByText('Movida a «Conversación»')).toBeInTheDocument();
      expect(screen.queryByText('Suéltala aquí')).not.toBeInTheDocument();
      expect(document.querySelector('.opp-card.lifted')).toBeNull();
      expect(screen.queryByText('Actualizando…')).not.toBeInTheDocument();
      await new Promise((resolve) => setTimeout(resolve, 50));
      expect(api.find('PATCH', '/api/v1/oportunidades/o-1')).toHaveLength(1);
    });

    it('a long press let go in place moves nothing, even with another stage now under the finger', async () => {
      stubMedia(PHONE_MEDIA);
      placeGroups();
      const api = server({ 'GET /api/v1/oportunidades': page(board) });
      renderApp('/personas?pestana=oportunidades');
      const lucia = await screen.findByRole('article', { name: 'Lucía Ficticia, Necesidad identificada' });

      // Lifting adds the empty stages above and they slide under the finger; it has not moved.
      fireEvent.touchStart(lucia, finger(120, 340));
      await hold();
      expect(lucia).toHaveClass('lifted');
      await act(() => new Promise((resolve) => requestAnimationFrame(() => resolve(undefined))));
      fireEvent.touchMove(lucia, finger(121, 342));
      fireEvent.touchEnd(lucia, { touches: [] });
      expect(document.querySelector('.opp-card.lifted')).toBeNull();
      await new Promise((resolve) => setTimeout(resolve, 50));
      expect(api.find('PATCH', '/api/v1/oportunidades/o-1')).toHaveLength(0);
      expect(screen.queryByText(/Movida a/)).not.toBeInTheDocument();
    });

    it('a finger that moves before the press fires is a scroll; a cancel, the left edge or the same stage move nothing', async () => {
      stubMedia(PHONE_MEDIA);
      placeGroups();
      const api = server({ 'GET /api/v1/oportunidades': page(board) });
      renderApp('/personas?pestana=oportunidades');
      const lucia = await screen.findByRole('article', { name: 'Lucía Ficticia, Necesidad identificada' });

      // Scrolling: the page keeps the move and the card never lifts.
      fireEvent.touchStart(lucia, finger(120, 560));
      expect(fireEvent.touchMove(lucia, finger(120, 540))).toBe(true);
      await hold();
      expect(lucia).not.toHaveClass('lifted');
      fireEvent.touchEnd(lucia, { touches: [] });

      // iOS's back swipe starts at the left edge.
      fireEvent.touchStart(lucia, finger(10, 560));
      await hold();
      expect(lucia).not.toHaveClass('lifted');
      fireEvent.touchEnd(lucia, { touches: [] });

      // The system takes the touch away: the card goes back, nothing is sent.
      fireEvent.touchStart(lucia, finger(120, 560));
      await hold();
      expect(lucia).toHaveClass('lifted');
      fireEvent.touchMove(lucia, finger(120, 340));
      fireEvent.touchCancel(lucia, { touches: [] });
      expect(lucia).not.toHaveClass('lifted');
      expect(screen.queryByText('Suéltala aquí')).not.toBeInTheDocument();

      // Dropped on its own stage.
      fireEvent.touchStart(lucia, finger(120, 560));
      await hold();
      fireEvent.touchMove(lucia, finger(120, 600));
      fireEvent.touchEnd(lucia, { touches: [] });
      expect(lucia).not.toHaveClass('lifted');

      // The stage selector never starts a drag.
      fireEvent.touchStart(within(lucia).getByRole('combobox'), finger(120, 600));
      await hold();
      expect(lucia).not.toHaveClass('lifted');
      fireEvent.touchEnd(lucia, { touches: [] });
      expect(api.find('PATCH', '/api/v1/oportunidades/o-1')).toHaveLength(0);
    });

    it('does not pick up a card again while its move is on its way', async () => {
      stubMedia(PHONE_MEDIA);
      placeGroups();
      let answer: () => void = () => {};
      const api = server({
        'GET /api/v1/oportunidades': page(board),
        'PATCH /api/v1/oportunidades/o-1': ({ body }) =>
          new Promise((resolve) => {
            answer = () => resolve({ body: { ...board[0], ...(body as object) } });
          }),
      });
      renderApp('/personas?pestana=oportunidades');
      const lucia = await screen.findByRole('article', { name: 'Lucía Ficticia, Necesidad identificada' });
      fireEvent.touchStart(lucia, finger(120, 560));
      await hold();
      fireEvent.touchMove(lucia, finger(120, 340));
      fireEvent.touchEnd(lucia, { touches: [] });
      await waitFor(() => expect(api.find('PATCH', '/api/v1/oportunidades/o-1')).toHaveLength(1));

      const moved = screen.getByRole('article', { name: 'Lucía Ficticia, Reunión' });
      fireEvent.touchStart(moved, finger(120, 340));
      await hold();
      expect(moved).not.toHaveClass('lifted');
      fireEvent.touchEnd(moved, { touches: [] });
      act(() => answer());
      expect(await screen.findByText('Movida a «Reunión»')).toBeInTheDocument();
      expect(api.find('PATCH', '/api/v1/oportunidades/o-1')).toHaveLength(1);
    });

    it('a second card moved meanwhile leaves the first one its way back and frees it for another drag', async () => {
      stubMedia(PHONE_MEDIA);
      placeGroups();
      let fail: () => void = () => {};
      const api = server({
        'GET /api/v1/oportunidades': page(board),
        'PATCH /api/v1/oportunidades/o-1': () =>
          new Promise((resolve) => {
            fail = () => resolve({ status: 500, body: { detail: 'Error del servidor' } });
          }),
        'PATCH /api/v1/oportunidades/o-2': ({ body }) => ({ body: { ...board[1], ...(body as object) } }),
      });
      renderApp('/personas?pestana=oportunidades');
      const lucia = await screen.findByRole('article', { name: 'Lucía Ficticia, Necesidad identificada' });
      fireEvent.touchStart(lucia, finger(120, 560));
      await hold();
      fireEvent.touchMove(lucia, finger(120, 340));
      fireEvent.touchEnd(lucia, { touches: [] });
      await waitFor(() => expect(api.find('PATCH', '/api/v1/oportunidades/o-1')).toHaveLength(1));

      // Another card moves while the first is still on its way.
      const marta = screen.getByRole('article', { name: 'Marta Inventada, Conversación' });
      await userEvent.selectOptions(within(marta).getByRole('combobox', { name: /^Etapa de Marta Inventada/ }), 'propuesta');
      expect(await screen.findByText('Movida a «Propuesta»')).toBeInTheDocument();

      // The first one fails: it goes back to its stage, says so, and can be lifted again.
      act(() => fail());
      expect(await screen.findByText('No se pudo cambiar la etapa')).toBeInTheDocument();
      const back = await screen.findByRole('article', { name: 'Lucía Ficticia, Necesidad identificada' });
      fireEvent.touchStart(back, finger(120, 560));
      await hold();
      expect(back).toHaveClass('lifted');
      fireEvent.touchCancel(back, { touches: [] });
      expect(api.find('PATCH', '/api/v1/oportunidades/o-1')).toHaveLength(1);
    });
  });

  it('shows a board with a column per stage on desktop', async () => {
    wide();
    server({ 'GET /api/v1/oportunidades': page(board) });
    renderApp('/personas?pestana=oportunidades');
    const columns = within(await screen.findByRole('list', { name: 'Tablero de oportunidades por etapa' })).getAllByRole('listitem');
    expect(columns.map((column) => column.getAttribute('aria-label'))).toEqual([
      'Conversación: 1',
      'Necesidad identificada: 1',
      'Cualificada: 0',
      'Reunión: 0',
      'Propuesta: 0',
      'Acuerdo: 0',
    ]);
  });

  it('creates an opportunity picking someone from Personas, with the required fields', async () => {
    const api = server({
      'GET /api/v1/oportunidades': page([]),
      'GET /api/v1/red/contacts': page([contactFixture('c-1')]),
      'POST /api/v1/oportunidades': ({ body }) => ({ status: 201, body: opportunityFixture('o-9', body as object) }),
    });
    renderApp('/personas?pestana=oportunidades');
    expect(await screen.findByText('Aún no hay oportunidades')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Nueva oportunidad' }));
    const dialog = within(screen.getByRole('dialog', { name: 'Nueva oportunidad' }));

    await userEvent.click(dialog.getByRole('button', { name: 'Registrar oportunidad' }));
    expect(dialog.getByText('Elige a alguien de Personas.')).toBeInTheDocument();
    expect(dialog.getByText('Elige la modalidad.')).toBeInTheDocument();
    expect(dialog.getByText('Elige cómo llegó.')).toBeInTheDocument();
    expect(api.find('POST', '/api/v1/oportunidades')).toHaveLength(0);

    await userEvent.type(dialog.getByLabelText('Buscar en Personas'), 'luc');
    await userEvent.click(await dialog.findByRole('button', { name: /Lucía Ficticia/ }));
    expect(api.find('GET', '/api/v1/red/contacts').at(-1)!.search.get('q')).toBe('luc');
    // The classification prefills the modality.
    expect(dialog.getByLabelText('Modalidad')).toHaveValue('projectapp');
    await userEvent.selectOptions(dialog.getByLabelText('Etapa'), 'reunion');
    await userEvent.selectOptions(dialog.getByLabelText('Cómo llegó'), 'cito_contenido');
    await userEvent.type(dialog.getByLabelText(/Siguiente acción/), 'Enviar la propuesta');
    await userEvent.type(dialog.getByLabelText(/^Fecha/), '2026-11-12');
    await userEvent.click(dialog.getByRole('button', { name: 'Registrar oportunidad' }));

    await waitFor(() => expect(api.find('POST', '/api/v1/oportunidades')).toHaveLength(1));
    const body = api.find('POST', '/api/v1/oportunidades')[0]!.body as Record<string, unknown>;
    expect(body).toMatchObject({ contact: 'c-1', person_name: '', modality: 'projectapp', stage: 'reunion', attribution: 'cito_contenido', next_action: 'Enviar la propuesta' });
    expect(String(body.next_action_at)).toMatch(/^2026-11-1[12]T/);
  });

  it('edits and deletes an opportunity', async () => {
    const api = server({
      'GET /api/v1/oportunidades': page([board[0]!]),
      'PATCH /api/v1/oportunidades/o-1': ({ body }) => ({ body: { ...board[0], ...(body as object) } }),
      'DELETE /api/v1/oportunidades/o-1': { status: 204 },
    });
    renderApp('/personas?pestana=oportunidades');
    await userEvent.click(await screen.findByRole('button', { name: 'Editar la oportunidad con Lucía Ficticia' }));
    let dialog = within(screen.getByRole('dialog', { name: 'Editar oportunidad' }));
    expect(dialog.getByText('Lucía Ficticia')).toBeInTheDocument();
    expect(dialog.getByLabelText('Cómo llegó')).toHaveValue('cito_contenido');
    await userEvent.clear(dialog.getByLabelText(/Presupuesto/));
    await userEvent.type(dialog.getByLabelText(/Presupuesto/), '8.000 USD');
    await userEvent.click(dialog.getByRole('button', { name: 'Guardar cambios' }));
    await waitFor(() => expect(api.find('PATCH', '/api/v1/oportunidades/o-1')).toHaveLength(1));
    expect(api.find('PATCH', '/api/v1/oportunidades/o-1')[0]!.body).toMatchObject({ budget: '8.000 USD', contact: 'c-1' });

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    await userEvent.click(screen.getByRole('button', { name: 'Editar la oportunidad con Lucía Ficticia' }));
    dialog = within(screen.getByRole('dialog', { name: 'Editar oportunidad' }));
    await userEvent.click(dialog.getByRole('button', { name: 'Eliminar' }));
    dialog = within(screen.getByRole('dialog', { name: 'Eliminar la oportunidad' }));
    await userEvent.click(dialog.getByRole('button', { name: 'Eliminar' }));
    await waitFor(() => expect(api.find('DELETE', '/api/v1/oportunidades/o-1')).toHaveLength(1));
    expect(await screen.findByText('Oportunidad eliminada')).toBeInTheDocument();
  });
});

describe('Personas · Referentes', () => {
  it('lists the referents and deactivates one with undo', async () => {
    const api = server({
      'GET /api/v1/operador/accounts': { body: [accountFixture()] },
      'GET /api/v1/operador/referents': page([
        referentFixture('r-1', { last_observed_at: new Date(Date.now() - 3 * 3_600_000).toISOString() }),
        referentFixture('r-2', { display_name: 'Inés Ejemplo', active: false, contacts_count: 1, last_observed_at: new Date(Date.now() - 12.2 * 86_400_000).toISOString() }),
        referentFixture('r-3', { display_name: 'Tomás Demo', contacts_count: 0 }),
      ]),
      'PATCH /api/v1/operador/referents/r-1': ({ body }) => ({ body: referentFixture('r-1', body as object) }),
    });
    renderApp('/referentes');
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/personas?pestana=referentes'));
    const list = within(await screen.findByRole('list', { name: 'Referentes' }));
    const elena = list.getByRole('link', { name: /Elena Prueba/ });
    expect(elena).toHaveAttribute('href', 'https://www.linkedin.com/in/ref-r-1/');
    expect(elena).toHaveAttribute('target', '_blank');
    expect(list.getByText('Observado hace 3 h · 14 personas del barrio salieron de sus posts')).toBeInTheDocument();
    expect(list.getByText('Observado hace 12 días · 1 persona del barrio salió de sus posts')).toBeInTheDocument();
    expect(list.getByText('Aún sin observar · 0 personas del barrio salieron de sus posts')).toBeInTheDocument();
    expect(list.getByText('Inactivo')).toBeInTheDocument();
    expect(list.getByRole('button', { name: 'Reactivar a Inés Ejemplo' })).toBeInTheDocument();
    expect(screen.queryByLabelText('Cuenta')).not.toBeInTheDocument();

    await userEvent.click(list.getByRole('button', { name: 'Desactivar a Elena Prueba' }));
    await waitFor(() => expect(api.find('PATCH', '/api/v1/operador/referents/r-1')).toHaveLength(1));
    expect(api.find('PATCH', '/api/v1/operador/referents/r-1')[0]!.body).toEqual({ active: false });
    await userEvent.click(await screen.findByRole('button', { name: 'Deshacer' }));
    await waitFor(() => expect(api.find('PATCH', '/api/v1/operador/referents/r-1')).toHaveLength(2));
    expect(api.find('PATCH', '/api/v1/operador/referents/r-1')[1]!.body).toEqual({ active: true });
  });

  it('shows Gustavo «Gestionar protección de …» with its text on main and variable cards, and only to him', async () => {
    const api = server({
      'GET /api/v1/operador/accounts': { body: [accountFixture()] },
      'GET /api/v1/operador/referents': page([
        referentFixture('r-1', { protected: true, position: 1, revision: 3, can_manage_protected: true }),
        referentFixture('r-2', { display_name: 'Inés Ejemplo', kind: 'industria', revision: 2, can_manage_protected: true }),
        referentFixture('r-3', { display_name: 'Tomás Demo', can_manage_protected: false }),
      ]),
      'PATCH /api/v1/operador/referents/r-2': ({ body }) => ({ body: referentFixture('r-2', { display_name: 'Inés Ejemplo', ...(body as object) }) }),
    });
    renderApp('/personas?pestana=referentes');
    const list = within(await screen.findByRole('list', { name: 'Referentes' }));
    const main = list.getByRole('button', { name: 'Gestionar protección de Elena Prueba' });
    expect(main).toHaveTextContent('Gestionar protección de Elena Prueba');
    expect(list.queryByRole('button', { name: 'Quitar a Elena Prueba' })).not.toBeInTheDocument();
    expect(list.getByText('Industria')).toBeInTheDocument();
    expect(list.queryByRole('button', { name: /Gestionar protección de Tomás/ })).not.toBeInTheDocument();
    await userEvent.click(list.getByRole('button', { name: 'Gestionar protección de Inés Ejemplo' }));
    const dialog = within(screen.getByRole('dialog', { name: 'Gestionar a Inés Ejemplo' }));
    expect(dialog.getByText('Variable → Variable; activo; posición 0 → 0.')).toBeInTheDocument();
    await userEvent.click(dialog.getByRole('button', { name: 'Guardar decisión' }));
    await waitFor(() => expect(api.find('PATCH', '/api/v1/operador/referents/r-2')).toHaveLength(1));
    expect(api.find('PATCH', '/api/v1/operador/referents/r-2')[0]!.body).toEqual({ version: 2, source: 'personas', protected: false, active: true, position: 0 });
  });

  it('decides the protection with selects as the app, sending the same decision', async () => {
    const api = server({
      'GET /api/v1/operador/accounts': { body: [accountFixture()] },
      'GET /api/v1/operador/referents': page([
        referentFixture('r-2', { display_name: 'Inés Ejemplo', kind: 'industria', revision: 2, position: 3, can_manage_protected: true }),
        referentFixture('r-4', { display_name: 'Tomás Demo', kind: 'industria', can_manage_protected: true }),
      ]),
      'PATCH /api/v1/operador/referents/r-2': ({ body }) => ({ body: referentFixture('r-2', { display_name: 'Inés Ejemplo', ...(body as object) }) }),
    });
    renderApp('/personas?pestana=referentes');
    const list = within(await screen.findByRole('list', { name: 'Referentes' }));
    await userEvent.click(list.getByRole('button', { name: 'Gestionar protección de Inés Ejemplo' }));
    const dialog = within(screen.getByRole('dialog', { name: 'Gestionar a Inés Ejemplo' }));
    expect(dialog.getByRole('combobox', { name: 'Protección' })).toHaveValue('variable');
    expect(dialog.getByRole('combobox', { name: 'Actividad' })).toHaveValue('active');
    expect(dialog.getByRole('combobox', { name: 'Reemplazar por' })).toHaveValue('');
    expect(dialog.queryByRole('checkbox')).not.toBeInTheDocument();
    await userEvent.selectOptions(dialog.getByRole('combobox', { name: 'Protección' }), 'Main protegido');
    await userEvent.selectOptions(dialog.getByRole('combobox', { name: 'Actividad' }), 'Inactivo');
    await userEvent.clear(dialog.getByRole('spinbutton', { name: 'Posición' }));
    await userEvent.type(dialog.getByRole('spinbutton', { name: 'Posición' }), '1');
    expect(dialog.getByText('Variable → Main protegido; inactivo; posición 3 → 1.')).toBeInTheDocument();
    await userEvent.click(dialog.getByRole('button', { name: 'Guardar decisión' }));
    await waitFor(() => expect(api.find('PATCH', '/api/v1/operador/referents/r-2')).toHaveLength(1));
    expect(api.find('PATCH', '/api/v1/operador/referents/r-2')[0]!.body).toEqual({ version: 2, source: 'personas', protected: true, active: false, position: 1 });

    // A replacement sends only the replacement.
    await userEvent.click(list.getByRole('button', { name: 'Gestionar protección de Inés Ejemplo' }));
    const again = within(screen.getByRole('dialog', { name: 'Gestionar a Inés Ejemplo' }));
    await userEvent.selectOptions(again.getByRole('combobox', { name: 'Reemplazar por' }), 'Tomás Demo');
    await userEvent.click(again.getByRole('button', { name: 'Guardar decisión' }));
    await waitFor(() => expect(api.find('PATCH', '/api/v1/operador/referents/r-2')).toHaveLength(2));
    expect(api.find('PATCH', '/api/v1/operador/referents/r-2')[1]!.body).toEqual({ version: 2, source: 'personas', replacement: 'r-4' });
  });

  it('shows the reviews and results behind one toggle button', async () => {
    server({
      'GET /api/v1/operador/accounts': { body: [accountFixture()] },
      'GET /api/v1/operador/referents': page([referentFixture('r-1')]),
      'GET /api/v1/referentes/revisiones': {
        body: [
          {
            id: 'rev-1',
            month: '2026-11',
            state: 'abierta',
            deadline: '2026-11-20T15:00:00Z',
            dossier: { summary: 'Dos referentes bajaron de actividad.', status: 'lista', sources: [] },
            changes: [],
            experiments: [],
          },
        ],
      },
    });
    renderApp('/personas?pestana=referentes');
    const toggle = await screen.findByRole('button', { name: 'Revisiones y resultados' });
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByText('Dos referentes bajaron de actividad.')).not.toBeInTheDocument();
    await userEvent.click(toggle);
    expect(screen.getByRole('button', { name: 'Ocultar revisiones' })).toHaveAttribute('aria-expanded', 'true');
    expect(await screen.findByText('Revisión 2026-11 · lista')).toBeInTheDocument();
    expect(screen.getByText('Dos referentes bajaron de actividad.')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Ocultar revisiones' }));
    expect(screen.queryByText('Dos referentes bajaron de actividad.')).not.toBeInTheDocument();
  });

  it('removes a referent after confirming', async () => {
    const api = server({
      'GET /api/v1/operador/accounts': { body: [accountFixture()] },
      'GET /api/v1/operador/referents': page([referentFixture('r-1')]),
      'DELETE /api/v1/operador/referents/r-1': { status: 204 },
    });
    renderApp('/personas?pestana=referentes');
    await userEvent.click(await screen.findByRole('button', { name: 'Quitar a Elena Prueba' }));
    const dialog = within(screen.getByRole('dialog', { name: 'Quitar a Elena Prueba' }));
    await userEvent.click(dialog.getByRole('button', { name: 'Quitar' }));
    await waitFor(() => expect(api.find('DELETE', '/api/v1/operador/referents/r-1')).toHaveLength(1));
    expect(await screen.findByText('Referente quitado')).toBeInTheDocument();
  });

  it('adds a referent with a validated profile URL and queues an observation', async () => {
    const api = server({
      'GET /api/v1/operador/accounts': { body: [accountFixture(), accountFixture('acc-2', 'Otra cuenta')] },
      'GET /api/v1/operador/referents': page([]),
      'POST /api/v1/operador/referents': ({ body }) => ({ status: 201, body: referentFixture('r-9', body as object) }),
      'POST /api/v1/operador/observe': { status: 202, body: { id: 'job-1', status: 'queued' } },
    });
    renderApp('/personas?pestana=referentes');
    expect(await screen.findByLabelText('Cuenta')).toHaveValue('acc-1');
    expect(await screen.findByText('Aún no hay referentes')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Añadir referente' }));
    const dialog = within(screen.getByRole('dialog', { name: 'Añadir referente' }));
    await userEvent.type(dialog.getByLabelText('URL del perfil en LinkedIn'), 'https://example.com/in/x');
    await userEvent.type(dialog.getByLabelText(/Motivo/), 'Habla de arquitectura en startups.');
    await userEvent.click(dialog.getByRole('button', { name: 'Añadir referente' }));
    expect(dialog.getByLabelText('URL del perfil en LinkedIn')).toHaveAttribute('aria-invalid', 'true');
    expect(dialog.getByText('Pega la URL de un perfil: https://www.linkedin.com/in/…')).toBeInTheDocument();
    expect(api.find('POST', '/api/v1/operador/referents')).toHaveLength(0);

    await userEvent.clear(dialog.getByLabelText('URL del perfil en LinkedIn'));
    await userEvent.type(dialog.getByLabelText('URL del perfil en LinkedIn'), 'linkedin.com/in/tomas-demo');
    await userEvent.click(dialog.getByRole('button', { name: 'Añadir referente' }));
    await waitFor(() => expect(api.find('POST', '/api/v1/operador/referents')).toHaveLength(1));
    expect(api.find('POST', '/api/v1/operador/referents')[0]!.body).toEqual({
      account: 'acc-1',
      identifier: 'https://www.linkedin.com/in/tomas-demo/',
      reason: 'Habla de arquitectura en startups.',
    });

    await userEvent.click(await screen.findByRole('button', { name: 'Observar ahora' }));
    await waitFor(() => expect(api.find('POST', '/api/v1/operador/observe')).toHaveLength(1));
    expect(api.find('POST', '/api/v1/operador/observe')[0]!.body).toEqual({ account: 'acc-1' });
    expect(await screen.findByText('Observación encolada. Los posts nuevos aparecerán en unos minutos')).toBeInTheDocument();
  });
});

// Resultados › «Analítica de LinkedIn» on the web, as the native app's AnaliticaLinkedin.test.tsx: the tab of
// ?pestana=linkedin, the request each period sends (presets, a custom range checked against the imported days, a
// link's range), the figures with their formats, the daily chart read by tap and by keyboard, and each state: partial,
// members reached and top lists missing, a failed import, an error with «Reintentar», and the answer without a
// «directo» account that production gives today.
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { analiticaFixture, SIN_CUENTA } from '../../../../compartido/src/fixtures/analitica';
import type { AnaliticaData, WeeklySummaries } from '../../api/types';
import { fakeServer, type Handler, type RecordedRequest, type Reply } from '../../test/fakeServer';
import { kpi, resultadosFixture } from '../../test/fixtures/resultados';
import { renderAt } from '../../test/render';
import { Resultados } from '../Resultados';

const routes = [{ path: '/resultados', element: <Resultados /> }];
const URL = '/api/v1/resultados/analitica';

const NO_SUMMARY: WeeklySummaries = {
  latest: null,
  previous: [],
  generate: {
    week_start: '2026-11-02',
    week_end: '2026-11-08',
    label: 'Semana del 2 al 8 de noviembre',
    available: false,
    reason: null,
    pending: false,
    last_error: null,
    automatic: false,
    automatic_at: null,
    estimated_usd: 0.13,
    max_usd: 0.34,
  },
};

const FAILED = { at: '2026-11-13T07:10:00Z', tipo: 'diaria', kind: 'blocked', error: 'Analítica detenida por el proveedor: LinkedIn pidió verificar la cuenta' };

function query(request: RecordedRequest): Record<string, string> {
  return Object.fromEntries(request.search.entries());
}

/** The fixture with the period the request asked for, as the backend answers it. */
function answer(request: RecordedRequest): { body: AnaliticaData } {
  const asked = query(request);
  const base = analiticaFixture();
  if (asked.desde && asked.hasta) {
    const days = Math.round((Date.parse(asked.hasta) - Date.parse(asked.desde)) / 86_400_000) + 1;
    return { body: analiticaFixture({ periodo: { ...base.periodo, desde: asked.desde, hasta: asked.hasta, dias: days, preset: null } }) };
  }
  return { body: analiticaFixture({ periodo: { ...base.periodo, preset: (asked.periodo as AnaliticaData['periodo']['preset']) ?? null } }) };
}

function renderAnalitica(routesOverride: Record<string, Handler | Reply> = {}, path = '/resultados?pestana=linkedin') {
  const server = fakeServer({
    [`GET ${URL}`]: answer,
    'GET /api/v1/resultados': { body: resultadosFixture() },
    'GET /api/v1/resultados/resumen-semanal': { body: NO_SUMMARY },
    'GET /api/v1/resultados/revision-mensual': { status: 404, body: { detail: 'No encontrado.' } },
    ...routesOverride,
  });
  renderAt(path, routes);
  return server;
}

/** A KPI tile by its label. */
function tile(label: string) {
  const name = screen.getAllByText(label, { selector: '.kpi-label' })[0]!;
  return within(name.closest('.kpi') as HTMLElement);
}

/** Fakes only `Date`: timers stay real so the queries keep working. */
function fakeNow(iso: string) {
  vi.useFakeTimers({ now: new Date(iso), toFake: ['Date'] });
}

afterEach(() => {
  vi.useRealTimers();
});

describe('Resultados › Analítica de LinkedIn', () => {
  it('is a tab of Resultados kept in ?pestana=, next to «Panorama»', async () => {
    const user = userEvent.setup();
    const server = renderAnalitica({}, '/resultados');
    expect(screen.getByRole('tab', { name: 'Panorama' })).toHaveAttribute('aria-selected', 'true');
    expect(server.find('GET', URL)).toHaveLength(0);

    await user.click(screen.getByRole('tab', { name: 'Analítica de LinkedIn' }));
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/resultados?pestana=linkedin'));
    expect(await screen.findByTestId('ana-periodo-nota')).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Analítica de LinkedIn' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.queryByText('1 · ¿Genera negocio?')).not.toBeInTheDocument();

    await user.click(screen.getByRole('tab', { name: 'Panorama' }));
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/resultados$/));
    expect(await screen.findByText('1 · ¿Genera negocio?')).toBeInTheDocument();
  });

  it('asks for 28 days by default and for each preset chosen, kept in ?periodo=', async () => {
    const user = userEvent.setup();
    const server = renderAnalitica();
    await screen.findByTestId('ana-periodo-nota');
    expect(query(server.find('GET', URL)[0]!)).toEqual({ periodo: '28d' });
    const period = within(screen.getByRole('group', { name: 'Periodo' }));
    expect(period.getByRole('button', { name: '28 días' })).toHaveAttribute('aria-pressed', 'true');
    expect(period.getAllByRole('button').map((button) => button.textContent)).toEqual(['7 días', '14 días', '28 días', '90 días', '365 días']);

    await user.click(period.getByRole('button', { name: '90 días' }));
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/resultados?pestana=linkedin&periodo=90d'));
    await waitFor(() => expect(query(server.find('GET', URL).at(-1)!)).toEqual({ periodo: '90d' }));
    expect(period.getByRole('button', { name: '90 días' })).toHaveAttribute('aria-pressed', 'true');

    await user.click(period.getByRole('button', { name: '365 días' }));
    await waitFor(() => expect(query(server.find('GET', URL).at(-1)!)).toEqual({ periodo: '365d' }));
    // The default has no param.
    await user.click(period.getByRole('button', { name: '28 días' }));
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/resultados\?pestana=linkedin$/));
  });

  it('checks «Personalizado» against the imported days, then asks for desde and hasta', async () => {
    const user = userEvent.setup();
    const server = renderAnalitica();
    await screen.findByTestId('ana-periodo-nota');
    await user.click(screen.getByRole('button', { name: 'Personalizado' }));
    const sheet = within(await screen.findByRole('dialog', { name: 'Periodo personalizado' }));
    expect(sheet.getByText('Hay datos del 10 oct de 2025 al 12 nov de 2026 (UTC). Como mucho 366 días.')).toBeInTheDocument();
    // It starts from the period on screen, within the imported days.
    const desde = sheet.getByLabelText('Desde');
    const hasta = sheet.getByLabelText('Hasta');
    expect(desde).toHaveValue('2026-11-06');
    expect(hasta).toHaveValue('2026-11-12');
    expect(desde).toHaveAttribute('min', '2025-10-10');
    expect(desde).toHaveAttribute('max', '2026-11-12');
    const sent = server.find('GET', URL).length;

    fireEvent.change(desde, { target: { value: '2025-10-01' } });
    await user.click(sheet.getByRole('button', { name: 'Ver este periodo' }));
    expect(sheet.getByText('Elige un día entre el 10 oct de 2025 y el 12 nov de 2026.')).toBeInTheDocument();

    fireEvent.change(desde, { target: { value: '2026-10-12' } });
    fireEvent.change(hasta, { target: { value: '2026-10-01' } });
    await user.click(sheet.getByRole('button', { name: 'Ver este periodo' }));
    expect(sheet.getByText('«Desde» no puede ser posterior a «Hasta».')).toBeInTheDocument();
    expect(server.find('GET', URL)).toHaveLength(sent);

    fireEvent.change(desde, { target: { value: '2026-10-01' } });
    fireEvent.change(hasta, { target: { value: '2026-10-10' } });
    await user.click(sheet.getByRole('button', { name: 'Ver este periodo' }));
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/resultados?pestana=linkedin&desde=2026-10-01&hasta=2026-10-10'));
    await waitFor(() => expect(query(server.find('GET', URL).at(-1)!)).toEqual({ desde: '2026-10-01', hasta: '2026-10-10' }));
    expect(await screen.findByText('Del 1 oct al 10 oct de 2026 · 10 días (UTC). Se compara con los 10 días anteriores.')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(screen.getByRole('button', { name: 'Personalizado' })).toHaveAttribute('aria-pressed', 'true');
    for (const label of ['7 días', '28 días', '365 días']) expect(screen.getByRole('button', { name: label })).toHaveAttribute('aria-pressed', 'false');
  });

  it('reads the custom range of a link (?desde=&hasta=)', async () => {
    const server = renderAnalitica({}, '/resultados?pestana=linkedin&desde=2026-10-01&hasta=2026-10-10');
    await waitFor(() => expect(query(server.find('GET', URL)[0]!)).toEqual({ desde: '2026-10-01', hasta: '2026-10-10' }));
    expect(await screen.findByRole('button', { name: 'Personalizado' })).toHaveAttribute('aria-pressed', 'true');
  });

  it('asks for the preset of a link when its range is reversed', async () => {
    const server = renderAnalitica({}, '/resultados?pestana=linkedin&periodo=14d&desde=2026-10-10&hasta=2026-10-01');
    await waitFor(() => expect(query(server.find('GET', URL)[0]!)).toEqual({ periodo: '14d' }));
  });

  it('shows the figures with their formats: KPIs, the daily chart, followers, posts, top lists and the audience', async () => {
    const user = userEvent.setup();
    fakeNow('2026-11-13T09:10:00Z');
    renderAnalitica();
    expect(await screen.findByText('Del 6 nov al 12 nov de 2026 · 7 días (UTC). Se compara con los 7 días anteriores.')).toBeInTheDocument();
    expect(screen.getByText('Actualizado hace 3 h.')).toBeInTheDocument();

    expect(tile('Impresiones').getByText('840')).toBeInTheDocument();
    expect(tile('Impresiones').getByText('▲ 20 %')).toBeInTheDocument();
    expect(tile('Seguidores nuevos').getByText('▼ −2')).toBeInTheDocument();
    expect(tile('Tasa de interacción').getByText('5 %')).toBeInTheDocument();
    expect(tile('Tasa de interacción').getByText('= igual que antes')).toBeInTheDocument();
    expect(tile('Miembros alcanzados').getByText('612')).toBeInTheDocument();
    expect(tile('Miembros alcanzados').getByText('sin comparación')).toBeInTheDocument();
    expect(screen.queryByTestId('ana-cobertura')).not.toBeInTheDocument();
    expect(screen.queryByTestId('ana-error-importacion')).not.toBeInTheDocument();

    // The daily chart: its summary for screen readers, another figure, a tapped day and the arrow keys.
    expect(screen.getByRole('img', { name: 'Impresiones por día del 6 nov al 12 nov de 2026: 840 impresiones en total; el día con más fue el 9 nov de 2026, con 150.' })).toBeInTheDocument();
    await user.click(within(screen.getByRole('group', { name: 'Cifra del gráfico' })).getByRole('button', { name: 'Interacciones' }));
    const chart = screen.getByTestId('ana-grafico');
    expect(chart).toHaveAccessibleName('Interacciones por día del 6 nov al 12 nov de 2026: 42 interacciones en total; el día con más fue el 9 nov de 2026, con 8.');
    expect(screen.getByTestId('ana-dia')).toHaveTextContent('Toca el gráfico para ver un día.');
    const plot = chart.querySelector('.ana-plot') as HTMLElement;
    vi.spyOn(plot, 'getBoundingClientRect').mockReturnValue({ left: 10, width: 300, top: 0, height: 140, right: 310, bottom: 140, x: 10, y: 0, toJSON: () => ({}) } as DOMRect);
    fireEvent.click(chart, { clientX: 12 });
    expect(screen.getByTestId('ana-dia')).toHaveTextContent('6 nov de 2026: 5 interacciones');
    // Half the width is the fourth of seven days.
    fireEvent.click(chart, { clientX: 160 });
    expect(screen.getByTestId('ana-dia')).toHaveTextContent('9 nov de 2026: 8 interacciones');
    chart.focus();
    await user.keyboard('{ArrowRight}');
    expect(screen.getByTestId('ana-dia')).toHaveTextContent('10 nov de 2026: 7 interacciones');
    await user.keyboard('{End}');
    expect(screen.getByTestId('ana-dia')).toHaveTextContent('12 nov de 2026: 7 interacciones');

    expect(screen.getByRole('group', { name: '1.480 seguidores, según LinkedIn el 13 nov de 2026, suben 7 desde el 6 nov' })).toBeInTheDocument();
    expect(screen.getByText('+7 desde el 6 nov')).toBeInTheDocument();

    // Posts: lifetime figures as of their day, «—» for what LinkedIn did not give, the piece when it is one of ours.
    expect(screen.getByText(/^2 publicaciones\. Publicaciones del periodo con sus cifras de toda la vida/)).toBeInTheDocument();
    const first = within(screen.getByTestId('ana-post-0'));
    expect(first.getByText('Publicada el 10 nov de 2026 · Imagen')).toBeInTheDocument();
    expect(first.getByText('Desde que se publicó, al 13 nov de 2026')).toBeInTheDocument();
    expect(first.getByText('Impresiones').nextElementSibling).toHaveTextContent('1.840');
    expect(first.getByText('De tu red 62,5 % · fuera 37,5 %')).toBeInTheDocument();
    expect(first.getByRole('link', { name: 'Abrir la pieza' })).toHaveAttribute('href', '/calendario/pieza/pieza-analitica-1');
    const second = within(screen.getByTestId('ana-post-1'));
    expect(second.getByText('Alcanzados').nextElementSibling).toHaveTextContent('—sin dato');
    expect(second.queryByRole('link', { name: 'Abrir la pieza' })).not.toBeInTheDocument();
    expect(second.getByRole('link', { name: /Ver en LinkedIn/ })).toHaveAttribute('target', '_blank');

    expect(screen.getByText('Según LinkedIn, del 6 nov al 12 nov de 2026.')).toBeInTheDocument();
    const byImpressions = within(screen.getByRole('list', { name: 'Principales por impresiones' }));
    expect(byImpressions.getByText('Post del 10 nov').closest('li')).toHaveTextContent('1.840');
    const byEngagement = within(screen.getByRole('list', { name: 'Principales por interacciones' }));
    expect(byEngagement.getByText('Post del 7 nov').closest('li')).toHaveTextContent('14');

    expect(screen.getByText('Tus seguidores, según LinkedIn el 13 nov de 2026.')).toBeInTheDocument();
    expect(screen.getByText('Gerente de producto').closest('li')).toHaveTextContent('< 1 %');
    expect(screen.getByText('Fundador').closest('li')).toHaveTextContent('18,5 %');
    expect(screen.getByText('Quienes vieron tus publicaciones del 6 nov al 12 nov de 2026.')).toBeInTheDocument();
    expect(screen.getByText('Desarrollo de software').closest('li')).toHaveTextContent('33 %');
  });

  it('says when days are missing, members reached and the top lists are not for this period, and the nearest content range', async () => {
    const base = analiticaFixture();
    const partial = analiticaFixture({
      totales: {
        ...base.totales,
        impressions: { ...base.totales.impressions, value: 600, comparable: false, delta: null, delta_pct: null, days_with_data: 5 },
        members_reached: kpi(null, {
          previous: null,
          comparable: false,
          unavailable_reason: 'LinkedIn da los miembros alcanzados solo para un rango completo y no se pueden sumar por días; este periodo exacto no se ha importado.',
        }),
      },
      posts: { ...base.posts, publicados: [], top_linkedin: null, top_unavailable_reason: 'LinkedIn da sus publicaciones principales solo para el rango que se le pide; este periodo exacto no se ha importado.' },
      demografia: { ...base.demografia, contenido: { ...base.demografia.contenido!, desde: '2026-10-16', exacto: false } },
    });
    renderAnalitica({ [`GET ${URL}`]: { body: partial } });
    await screen.findByTestId('ana-cobertura');
    expect(tile('Impresiones').getByText('600')).toBeInTheDocument();
    expect(tile('Impresiones').getByText('sin comparación')).toBeInTheDocument();
    expect(within(screen.getByTestId('ana-cobertura')).getByText('Hay datos de 5 de 7 días: las cifras suman solo esos días y no se comparan con el periodo anterior.')).toBeInTheDocument();

    expect(tile('Miembros alcanzados').getByText('Sin dato')).toBeInTheDocument();
    expect(tile('Miembros alcanzados').getByText(/^LinkedIn da los miembros alcanzados solo para un rango completo/)).toBeInTheDocument();
    expect(tile('Miembros alcanzados').queryByText('0')).not.toBeInTheDocument();

    expect(screen.getByText('Sin publicaciones en este periodo.')).toBeInTheDocument();
    expect(screen.getByTestId('ana-top-motivo')).toHaveTextContent(/^LinkedIn da sus publicaciones principales solo para el rango que se le pide/);
    expect(screen.getByText('Quienes vieron tus publicaciones del 16 oct al 12 nov de 2026: el rango importado más cercano, no exactamente este periodo.')).toBeInTheDocument();
  });

  it('notes a previous period without all its days: the figures do not compare', async () => {
    const base = analiticaFixture();
    const body = analiticaFixture({ totales: { ...base.totales, impressions: { ...base.totales.impressions, comparable: false, delta: null, delta_pct: null } } });
    renderAnalitica({ [`GET ${URL}`]: { body } });
    expect(await screen.findByText('El periodo anterior (del 30 oct al 5 nov de 2026) no tiene todos sus días importados: las cifras no se comparan.')).toBeInTheDocument();
  });

  it('warns about a failed import above the figures it did not change', async () => {
    fakeNow('2026-11-13T09:10:00Z');
    renderAnalitica({ [`GET ${URL}`]: { body: analiticaFixture({ ultimo_error: FAILED }) } });
    const note = within(await screen.findByTestId('ana-error-importacion'));
    expect(note.getByText('La última importación de LinkedIn falló')).toBeInTheDocument();
    expect(note.getByText('Analítica detenida por el proveedor: LinkedIn pidió verificar la cuenta. Fue hace 2 h; las cifras son de la última importación que salió bien.')).toBeInTheDocument();
    expect(tile('Impresiones').getByText('840')).toBeInTheDocument();
  });

  it('without a «directo» account (production today): one quiet card, no controls and no figures', async () => {
    renderAnalitica({ [`GET ${URL}`]: { body: SIN_CUENTA } });
    const card = within(await screen.findByTestId('ana-no-disponible'));
    expect(card.getByText('Aún no hay analítica de LinkedIn')).toBeInTheDocument();
    expect(card.getByText('Aún no hay una cuenta de LinkedIn conectada por el navegador (proveedor «directo»).')).toBeInTheDocument();
    expect(card.getByText(/^Cuando el equipo la traiga, aquí verás impresiones/)).toBeInTheDocument();
    expect(screen.queryByRole('group', { name: 'Periodo' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Personalizado' })).not.toBeInTheDocument();
    expect(screen.queryByText('Impresiones', { selector: '.kpi-label' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Reintentar' })).not.toBeInTheDocument();
  });

  it('with an account never imported: the same card, with the failed attempt', async () => {
    fakeNow('2026-11-13T09:10:00Z');
    const body = analiticaFixture({ disponible: false, motivo: 'Aún no se ha importado la analítica de LinkedIn de esta cuenta.', actualizado: null, ultimo_error: FAILED });
    renderAnalitica({ [`GET ${URL}`]: { body } });
    const card = within(await screen.findByTestId('ana-no-disponible'));
    expect(card.getByText('Aún no se ha importado la analítica de LinkedIn de esta cuenta.')).toBeInTheDocument();
    expect(card.getByText('Analítica detenida por el proveedor: LinkedIn pidió verificar la cuenta. Fue hace 2 h.')).toBeInTheDocument();
    expect(screen.queryByText('Impresiones', { selector: '.kpi-label' })).not.toBeInTheDocument();
  });

  it('says it could not load, and «Reintentar» brings the figures', async () => {
    const user = userEvent.setup();
    const server = renderAnalitica({ [`GET ${URL}`]: { status: 500, body: { detail: 'Error interno' } } });
    expect(await screen.findByText('No se pudo cargar la analítica de LinkedIn')).toBeInTheDocument();
    expect(screen.queryByTestId('ana-no-disponible')).not.toBeInTheDocument();
    server.on(`GET ${URL}`, answer);
    await user.click(screen.getByRole('button', { name: 'Reintentar' }));
    expect(await screen.findByTestId('ana-periodo-nota')).toBeInTheDocument();
    expect(tile('Impresiones').getByText('840')).toBeInTheDocument();
    expect(screen.queryByText('No se pudo cargar la analítica de LinkedIn')).not.toBeInTheDocument();
  });
});

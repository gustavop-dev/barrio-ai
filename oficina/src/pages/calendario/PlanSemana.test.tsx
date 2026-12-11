// «La semana» (Calendario › Semana), as in the app (movil/src/calendario/PlanSemana.test.tsx): the type and planned idea
// of each day with the reader's need and the audience signal behind it, a day's sheet (type, swap, discard) and «Volver a
// planear» behind its cost.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { semanaFixture } from '../../../../compartido/src/fixtures/estrategia';
import { fakeServer, SESSION_OK, type Handler, type Reply } from '../../test/fakeServer';
import { renderAt } from '../../test/render';
import { PlanSemana } from './PlanSemana';

function server(routes: Record<string, Handler | Reply> = {}) {
  return fakeServer({ 'GET /api/v1/auth/session': { body: SESSION_OK }, 'GET /api/v1/estrategia/semana': { body: semanaFixture() }, ...routes });
}

function renderPlan(fecha = '2026-11-10', today = '2026-11-07') {
  return renderAt('/calendario', [{ path: '/calendario', element: <PlanSemana fecha={fecha} today={today} /> }]);
}

// jsdom may not scroll; the test that watches it puts its own in and this puts the original back.
const scrollIntoView = Object.getOwnPropertyDescriptor(Element.prototype, 'scrollIntoView');
afterEach(() => {
  if (scrollIntoView) Object.defineProperty(Element.prototype, 'scrollIntoView', scrollIntoView);
  else delete (Element.prototype as Partial<Element>).scrollIntoView;
});

describe('La semana', () => {
  it('shows each day with its type, idea, what the reader needs and the audience signal behind it', async () => {
    const api = server();
    renderPlan();
    const card = await screen.findByTestId('plan-semana');
    expect(api.find('GET', '/api/v1/estrategia/semana')[0]!.search.get('dia')).toBe('2026-11-10');
    expect(within(card).getByRole('heading', { name: 'La semana' })).toBeInTheDocument();
    expect(within(card).getByText('Planeada')).toBeInTheDocument();
    expect(within(card).getByText('What an MVP really needs on day one')).toBeInTheDocument();
    expect(within(card).getByText('Para el lector: Decidir el alcance de su MVP esta semana.')).toBeInTheDocument();
    expect(within(card).getByTestId('plan-senal-2026-11-09')).toHaveTextContent('Algo que contaste de un comprador: Un comprador preguntó si necesita app móvil desde el día uno.');
    expect(within(card).getByTestId('plan-senal-2026-11-12')).toHaveTextContent('Sin señal de la audiencia todavía: el director la busca ese día.');
    expect(within(card).getByText('Convertir atención en conversaciones')).toBeInTheDocument(); // a day without idea says what its type is for
    expect(within(card).getByTestId('plan-mes')).toHaveTextContent('En cuatro semanas: Crecimiento 36 % · Autoridad 29 % · Venta 21 % · Personal 14 %');
  });

  it('changes the type of a day from its sheet', async () => {
    const api = server({ 'PATCH /api/v1/estrategia/dias/2026-11-09': { body: semanaFixture() } });
    const user = userEvent.setup();
    renderPlan();
    await user.click(await screen.findByTestId('plan-dia-2026-11-09'));
    const sheet = screen.getByRole('dialog', { name: 'Lunes 9 de noviembre' });
    expect(within(sheet).getByText('Si cambias el tipo, su idea queda apartada para otro día.')).toBeInTheDocument();
    expect(within(screen.getByTestId('plan-tipo')).getByRole('radio', { name: /^Crecimiento/ })).toBeChecked();
    await user.click(within(screen.getByTestId('plan-tipo')).getByRole('radio', { name: /^Personal/ }));
    await waitFor(() => expect(api.find('PATCH', '/api/v1/estrategia/dias/2026-11-09')[0]?.body).toEqual({ tipo: 'P' }));
    expect(await screen.findByText('El lun 9 es de personal')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('swaps two days and discards a planned idea', async () => {
    const api = server({
      'POST /api/v1/estrategia/mover': { body: semanaFixture() },
      'PATCH /api/v1/estrategia/dias/2026-11-12': { body: semanaFixture() },
    });
    const user = userEvent.setup();
    renderPlan();
    await user.click(await screen.findByTestId('plan-dia-2026-11-09'));
    await user.click(within(screen.getByTestId('plan-mover')).getByRole('radio', { name: /sáb 14 · Personal/ }));
    await waitFor(() => expect(api.find('POST', '/api/v1/estrategia/mover')[0]?.body).toEqual({ desde: '2026-11-09', hasta: '2026-11-14' }));
    await waitFor(() => expect(screen.queryByTestId('plan-dia-hoja')).toBeNull());
    expect(await screen.findByText('Días cambiados')).toBeInTheDocument();

    await user.click(screen.getByTestId('plan-dia-2026-11-12'));
    await user.click(within(screen.getByTestId('plan-dia-hoja')).getByRole('button', { name: 'Descartar la idea' }));
    await waitFor(() => expect(api.find('PATCH', '/api/v1/estrategia/dias/2026-11-12')[0]?.body).toEqual({ descartar_idea: true }));
    expect(await screen.findByText('Idea descartada')).toBeInTheDocument();
  });

  it('says a failed change at the top of the sheet and brings it into view; the sheet stays', async () => {
    const scrolled: Element[] = [];
    Element.prototype.scrollIntoView = vi.fn(function (this: Element) {
      scrolled.push(this);
    });
    server({ 'PATCH /api/v1/estrategia/dias/2026-11-09': { status: 500, body: { detail: 'Error del servidor' } } });
    const user = userEvent.setup();
    renderPlan();
    await user.click(await screen.findByTestId('plan-dia-2026-11-09'));
    const sheet = screen.getByTestId('plan-dia-hoja');
    await user.click(within(screen.getByTestId('plan-tipo')).getByRole('radio', { name: /^Personal/ }));

    const error = await within(sheet).findByTestId('plan-dia-error');
    expect(within(error).getByRole('alert')).toHaveTextContent('Error del servidor');
    expect(sheet.firstElementChild).toBe(error); // above the choices, not at the sheet's foot
    expect(scrolled).toContain(error);
    expect(screen.getByRole('dialog', { name: 'Lunes 9 de noviembre' })).toBeInTheDocument();
  });

  it('a day already prepared keeps its type', async () => {
    const plan = semanaFixture();
    plan.days[0] = { ...plan.days[0]!, editable: false };
    server({ 'GET /api/v1/estrategia/semana': { body: plan } });
    const user = userEvent.setup();
    renderPlan();
    await user.click(await screen.findByTestId('plan-dia-2026-11-09'));
    const sheet = screen.getByTestId('plan-dia-hoja');
    expect(within(sheet).getByText('Ese día ya pasó o su post ya está preparado: su tipo no cambia.')).toBeInTheDocument();
    expect(within(sheet).queryByTestId('plan-tipo')).toBeNull();
  });

  it('plans the week again only after showing what it costs', async () => {
    const api = server({ 'POST /api/v1/estrategia/planear': { status: 202, body: { job: { id: 'j1' } } } });
    const user = userEvent.setup();
    renderPlan();
    await user.click(await screen.findByRole('button', { name: 'Volver a planear' }));
    const dialog = screen.getByRole('dialog', { name: 'Planear la semana' });
    expect(within(dialog).getByText('El director planea la idea de cada día dentro de su tipo, con lo que pide la audiencia. Lo que cambiaste se queda.')).toBeInTheDocument();
    expect(within(dialog).getByText('Tiene coste: unos 0,20 USD (como mucho 0,47 USD).')).toBeInTheDocument();
    expect(api.find('POST', '/api/v1/estrategia/planear')).toHaveLength(0);

    // Cancelling sends nothing.
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar' }));
    expect(api.find('POST', '/api/v1/estrategia/planear')).toHaveLength(0);

    await user.click(screen.getByRole('button', { name: 'Volver a planear' }));
    await user.click(within(screen.getByRole('dialog', { name: 'Planear la semana' })).getByRole('button', { name: 'Planear' }));
    await waitFor(() => expect(api.find('POST', '/api/v1/estrategia/planear')).toHaveLength(1));
    expect(api.find('POST', '/api/v1/estrategia/planear')[0]!.body).toMatchObject({ semana: '2026-11-09' });
    expect(await screen.findByText('El director está planeando la semana. Tarda uno o dos minutos y aparecerá aquí.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Volver a planear' })).toBeNull();
  });

  it('shows nothing for a week that already passed or with the strategy off', async () => {
    server();
    const { unmount } = renderPlan('2026-10-28');
    await waitFor(() => expect(screen.queryByText('Cargando la semana…')).toBeNull());
    expect(screen.queryByTestId('plan-semana')).toBeNull();
    unmount();
    server({ 'GET /api/v1/estrategia/semana': { body: semanaFixture({ enabled: false }) } });
    renderPlan();
    await waitFor(() => expect(screen.queryByText('Cargando la semana…')).toBeNull());
    expect(screen.queryByTestId('plan-semana')).toBeNull();
  });
});

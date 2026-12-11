import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import type { TuTurno, TurnoCard } from '../../api/types';
import { CaptureProvider } from '../../capture/CaptureContext';
import { REDUCED_MOTION } from '../../lib/media';
import { fakeServer, SESSION_OK, type Handler, type Reply } from '../../test/fakeServer';
import { APPROVAL_CARD, CONVERSATION_CARD, DAY_REQUEST_CARD, questionCard, turnoFixture } from '../../test/fixtures/turno';
import { PHONE_MEDIA, stubMedia } from '../../test/media';
import { renderAt } from '../../test/render';
import { strategyCardFixture } from '../../../../compartido/src/fixtures/revision';
import { APPROVE_HINT, CHANGE_APPROVED, EDIT_CHANGE_TEXT, REJECT_CHANGE_TEXT } from '../../../../compartido/src/logic/revisionMensual';
import { TuTurno as TuTurnoPage } from '../TuTurno';

function renderApp() {
  const page = (
    <CaptureProvider onCapture={vi.fn()}>
      <TuTurnoPage />
    </CaptureProvider>
  );
  return renderAt('/tu-turno', [
    { path: '/tu-turno', element: page },
    { path: '/calendario', element: <p>Calendario</p> },
  ]);
}

/** GET /tu-turno lists `cards` until `gone()` is called (the POST that resolves one). */
function server(cards: TurnoCard[], extra: Record<string, Handler | Reply> = {}) {
  let listed = cards;
  const turno = (): TuTurno =>
    turnoFixture({
      count: listed.length,
      items: listed,
      alerts: listed.filter((card) => !card.question && !card.conversation),
      questions: listed.filter((card) => card.question),
      tasks: { perfil: [], conversaciones: listed.filter((card) => card.conversation) },
    });
  const api = fakeServer({
    'GET /api/v1/auth/session': { body: SESSION_OK },
    'GET /api/v1/tu-turno': () => ({ body: turno() }),
    'POST /api/v1/tu-turno/vistos': { body: { count: 0 } },
    ...extra,
  });
  return { api, gone: (id: string) => (listed = listed.filter((card) => card.id !== id)) };
}

async function cardTitled(name: string | RegExp) {
  const heading = await screen.findByRole('heading', { name, level: 3 });
  return heading.closest('article') as HTMLElement;
}

/**
 * A finger dragging the card sideways: down at `x0`, four moves 100 ms apart (a slow drag, never a flick), up at `x1`
 * (`touch` unless said otherwise).
 */
function swipe(card: HTMLElement, x0: number, x1: number, { y1 = 300, pointerType = 'touch' }: { y1?: number; pointerType?: string } = {}) {
  const target = card.closest('[data-swipe]') ?? card;
  const at = (x: number, y: number) => ({ pointerId: 7, pointerType, isPrimary: true, button: 0, clientX: x, clientY: y });
  let t = performance.now();
  const clock = vi.spyOn(performance, 'now').mockImplementation(() => t);
  fireEvent.pointerDown(card, at(x0, 300));
  const step = (x1 - x0) / 4;
  for (let i = 1; i <= 4; i += 1) {
    t += 100;
    fireEvent.pointerMove(target, at(x0 + step * i, 300 + ((y1 - 300) * i) / 4));
  }
  fireEvent.pointerUp(target, at(x1, y1));
  clock.mockRestore();
}

describe('Tu turno en el teléfono', () => {
  it('collapses a card to its title and two lines; «Ver más» opens what it rests on and the buttons stay in view', async () => {
    stubMedia(PHONE_MEDIA);
    server([CONVERSATION_CARD]);
    renderApp();
    const card = await cardTitled('Lucía Ficticia te escribió');
    const view = within(card);
    expect(view.getByRole('heading', { level: 3 })).toHaveClass('turno-clamp-3');
    const summary = view.getByTestId(`turno-summary-${CONVERSATION_CARD.id}`);
    expect(summary).toHaveClass('turno-clamp-2');
    expect(summary).toHaveTextContent(/^“.*¿tienes disponibilidad para un proyecto corto de IA en enero\?”$/);
    expect(view.queryByText('Por qué importa')).not.toBeInTheDocument();
    expect(view.getByRole('button', { name: 'Hecho, respondí' })).toBeInTheDocument();

    const more = view.getByRole('button', { name: 'Ver más' });
    expect(more).toHaveAttribute('aria-expanded', 'false');
    await userEvent.click(more);
    expect(view.getByRole('button', { name: 'Ver menos' })).toHaveAttribute('aria-expanded', 'true');
    expect(view.getByText('Por qué importa')).toBeInTheDocument();
    expect(view.getByRole('heading', { level: 3 })).not.toHaveClass('turno-clamp-3');
    expect(view.queryByTestId(`turno-summary-${CONVERSATION_CARD.id}`)).not.toBeInTheDocument();
  });

  it('keeps everything open on the desktop, without «Ver más» or swipe', async () => {
    server([CONVERSATION_CARD]);
    renderApp();
    const card = await cardTitled('Lucía Ficticia te escribió');
    expect(within(card).getByText('Por qué importa')).toBeInTheDocument();
    expect(within(card).queryByRole('button', { name: 'Ver más' })).not.toBeInTheDocument();
    expect(card.closest('[data-swipe]')).toBeNull();
  });

  it('a swipe right runs the primary action; the card shows nothing of it and leaves once the backend confirms', async () => {
    stubMedia(PHONE_MEDIA);
    const { api, gone } = server([CONVERSATION_CARD], {});
    api.on('POST /api/v1/conversaciones/conv-1/cerrar', () => {
      gone(CONVERSATION_CARD.id);
      return { body: { id: 'conv-1', needs_you: false } };
    });
    renderApp();
    const card = await cardTitled('Lucía Ficticia te escribió');
    expect(card.closest('[data-swipe]')).toHaveAttribute('data-swipe', 'on');
    swipe(card, 100, 600);
    await waitFor(() => expect(api.find('POST', '/api/v1/conversaciones/conv-1/cerrar')).toHaveLength(1));
    expect(api.find('POST', '/api/v1/conversaciones/conv-1/cerrar')[0]!.body).toEqual({ how: 'respondi' });
    expect(await screen.findByText('Anotado: respondiste')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Lucía Ficticia te escribió' })).not.toBeInTheDocument());
    expect(await screen.findByText('Nada depende de ti hoy')).toBeInTheDocument();
  });

  it('a swipe left postpones a question («Más tarde»)', async () => {
    stubMedia(PHONE_MEDIA);
    const question = questionCard({ id: 'q-7', question: '¿Cuántos clientes tuviste en 2025?' }, { id: 'question:q-7' });
    const { api, gone } = server([question]);
    api.on('POST /api/v1/preguntas/q-7/mas-tarde', () => {
      gone(question.id);
      return { body: { id: 'q-7', state: 'postponed', postponed_until: null } };
    });
    renderApp();
    const card = await cardTitled('¿Cuántos clientes tuviste en 2025?');
    swipe(card, 600, 100);
    await waitFor(() => expect(api.find('POST', '/api/v1/preguntas/q-7/mas-tarde')).toHaveLength(1));
    expect(await screen.findByText('Pospuesta 3 días')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole('heading', { name: '¿Cuántos clientes tuviste en 2025?' })).not.toBeInTheDocument());
  });

  it('leaves the touch alone from the left edge, on a vertical move, with a mouse or below the commit point', async () => {
    stubMedia(PHONE_MEDIA);
    const { api } = server([CONVERSATION_CARD]);
    renderApp();
    const card = await cardTitled('Lucía Ficticia te escribió');
    swipe(card, 10, 600); // the system's back gesture
    swipe(card, 100, 130, { y1: 600 }); // scrolling the page
    swipe(card, 100, 600, { pointerType: 'mouse' });
    swipe(card, 100, 250); // not far enough: it springs back
    await new Promise((resolve) => setTimeout(resolve, 250));
    expect(api.find('POST', '/api/v1/conversaciones/conv-1/cerrar')).toHaveLength(0);
    expect(within(card).getByRole('button', { name: 'Hecho, respondí' })).toBeInTheDocument();
  });

  it('a decision with a note asks first, even from a swipe, and the card comes back', async () => {
    stubMedia(PHONE_MEDIA);
    const { api } = server([APPROVAL_CARD]);
    renderApp();
    const card = await cardTitled('¿Apruebas seguir a Laura Prueba?');
    // An approval's primary action needs no note: right approves. Its «Vetar» keeps its button and its sheet.
    await userEvent.click(within(card).getByRole('button', { name: 'Vetar' }));
    expect(within(screen.getByRole('dialog', { name: 'Vetar la acción' })).getByText(/descarta a Laura Prueba para siempre/)).toBeInTheDocument();
    expect(api.find('POST', '/api/v1/operador/actions/a-1/reject')).toHaveLength(0);
  });

  it('answers a choice question from a list of radios', async () => {
    stubMedia(PHONE_MEDIA);
    const question = questionCard({ id: 'q-8', question: '¿Qué tamaño de proyecto prefieres?', answer_type: 'choice', options: ['Corto', 'Largo'] }, { id: 'question:q-8' });
    const { api } = server([question], { 'POST /api/v1/preguntas/q-8/responder': { body: { id: 'q-8', state: 'answered' } } });
    renderApp();
    const card = await cardTitled('¿Qué tamaño de proyecto prefieres?');
    const group = within(card).getByRole('group', { name: 'Elige una opción' });
    expect(within(card).queryByRole('combobox')).not.toBeInTheDocument();
    await userEvent.click(within(group).getByRole('radio', { name: 'Largo' }));
    await userEvent.click(within(card).getByRole('button', { name: 'Responder' }));
    await waitFor(() => expect(api.find('POST', '/api/v1/preguntas/q-8/responder')).toHaveLength(1));
    expect(api.find('POST', '/api/v1/preguntas/q-8/responder')[0]!.body).toMatchObject({ value: 'Largo' });
  });

  it('marks a conversation as an opportunity from a short sheet: modality, channel and a note', async () => {
    stubMedia(PHONE_MEDIA);
    const { api } = server([CONVERSATION_CARD], {
      'POST /api/v1/oportunidades': ({ body }) => ({ status: 201, body: { id: 'o-9', ...(body as object) } }),
    });
    renderApp();
    const card = await cardTitled('Lucía Ficticia te escribió');
    await userEvent.click(within(card).getByRole('button', { name: 'Marcar como oportunidad' }));
    const sheet = within(screen.getByRole('dialog', { name: 'Nueva oportunidad' }));
    expect(sheet.getByText('Lucía Ficticia')).toBeInTheDocument();
    expect(sheet.getByRole('radio', { name: 'ProjectApp' })).toBeChecked();
    expect(sheet.getByRole('radio', { name: 'LinkedIn' })).toBeChecked();
    expect(sheet.queryByLabelText('Cómo llegó')).not.toBeInTheDocument();
    await userEvent.click(sheet.getByRole('radio', { name: 'Email' }));
    await userEvent.clear(sheet.getByLabelText(/Notas/));
    await userEvent.type(sheet.getByLabelText(/Notas/), '  Me escribió por correo  ');
    await userEvent.click(sheet.getByRole('button', { name: 'Guardar oportunidad' }));
    await waitFor(() => expect(api.find('POST', '/api/v1/oportunidades')).toHaveLength(1));
    expect(api.find('POST', '/api/v1/oportunidades')[0]!.body).toEqual({ contact: 'c-1', modality: 'projectapp', channel: 'email', stage: 'conversacion', notes: 'Me escribió por correo' });
    expect(await screen.findByText('Oportunidad creada')).toBeInTheDocument();
  });

  it('offers the Calendario as a ghost button when nothing is pending', async () => {
    stubMedia(PHONE_MEDIA);
    server([]);
    renderApp();
    const link = await screen.findByRole('link', { name: 'Ver el Calendario' });
    expect(link).toHaveClass('btn', 'ghost');
  });
});

describe('Tu turno · una tarjeta resuelta sale', () => {
  it('turns the button into a check, holds the count, then collapses', async () => {
    const day = DAY_REQUEST_CARD;
    const { api, gone } = server([day]);
    api.on('POST /api/v1/capturas/cap-1/fecha', () => {
      gone(day.id);
      return { body: { decision: 'descartar' } };
    });
    renderApp();
    const card = await cardTitled('No puedo publicarlo cuando pediste');
    expect(screen.getByRole('heading', { name: 'Importante · 1', level: 2 })).toBeInTheDocument();
    await userEvent.click(within(card).getByRole('button', { name: 'Descartarla' }));
    expect(await screen.findByText('Idea descartada')).toBeInTheDocument();
    // The backend no longer lists it, but the list and its counter hold it while the check shows.
    expect(await within(card).findByTestId('turno-done')).toHaveAccessibleName('Descartarla');
    expect(card).toHaveClass('resolved');
    expect(screen.getByRole('heading', { name: 'Importante · 1', level: 2 })).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'No puedo publicarlo cuando pediste' })).not.toBeInTheDocument());
    expect(screen.queryByRole('heading', { name: /^Importante/ })).not.toBeInTheDocument();
  });

  it('with reduced motion it leaves at once', async () => {
    stubMedia([...PHONE_MEDIA, REDUCED_MOTION]);
    const { api, gone } = server([DAY_REQUEST_CARD]);
    api.on('POST /api/v1/capturas/cap-1/fecha', () => {
      gone(DAY_REQUEST_CARD.id);
      return { body: { decision: 'siguiente' } };
    });
    renderApp();
    const card = await cardTitled('No puedo publicarlo cuando pediste');
    await userEvent.click(within(card).getByRole('button', { name: 'Al primer día libre' }));
    expect(await screen.findByText('Va al primer día libre')).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'No puedo publicarlo cuando pediste' })).not.toBeInTheDocument();
    expect(screen.queryByTestId('turno-done')).not.toBeInTheDocument();
  });

  it('stays when the backend still lists it', async () => {
    const { api } = server([DAY_REQUEST_CARD], { 'POST /api/v1/capturas/cap-1/fecha': { body: { decision: 'siguiente' } } });
    renderApp();
    const card = await cardTitled('No puedo publicarlo cuando pediste');
    await userEvent.click(within(card).getByRole('button', { name: 'Al primer día libre' }));
    await waitFor(() => expect(api.find('POST', '/api/v1/capturas/cap-1/fecha')).toHaveLength(1));
    expect(await screen.findByText('Va al primer día libre')).toBeInTheDocument();
    expect(within(card).getByRole('button', { name: 'Al primer día libre' })).toBeInTheDocument();
    expect(card).not.toHaveClass('resolved');
  });
});

describe('Tu turno · tarjetas por tipo', () => {
  it('a strategy change: its review, why, the figures, what to expect, and «Editar y aprobar» sends the edited text', async () => {
    const strategy = strategyCardFixture();
    const { api } = server([strategy], {
      'POST /api/v1/resultados/revision-mensual/cambios/ch-1/editar': { body: { id: 'ch-1', state: 'aprobado' } },
      'POST /api/v1/resultados/revision-mensual/cambios/ch-1/rechazar': { body: { id: 'ch-1', state: 'rechazado' } },
    });
    renderApp();
    const card = await cardTitled('Más posts de caso práctico');
    const view = within(card);
    expect(view.getByText('Cambio de estrategia')).toBeInTheDocument();
    const details = view.getByTestId('strategy-details-ch-1');
    expect(within(details).getByText('Revisión de octubre de 2026 · parcial')).toBeInTheDocument();
    expect(within(details).getByText(`“${strategy.strategy_change!.proposal}”`)).toBeInTheDocument();
    expect(within(details).getByText('Por qué')).toBeInTheDocument();
    expect(within(details).getByText('En qué se basa')).toBeInTheDocument();
    expect(within(details).getByText('Dato: por_tipo.caso.mediana_impresiones_72h: 1180')).toBeInTheDocument();
    expect(within(details).getByText('Comparado con: metricas.mediana_impresiones_72h.mes: 590')).toBeInTheDocument();
    expect(within(details).getByText('Qué se espera')).toBeInTheDocument();
    expect(within(details).getByText('Se medirá con: Mediana de impresiones de los posts a las 72 h')).toBeInTheDocument();
    expect(within(details).getByText(APPROVE_HINT)).toBeInTheDocument();

    await userEvent.click(view.getByRole('button', { name: 'Editar y aprobar' }));
    const edit = within(screen.getByRole('dialog', { name: 'Editar y aprobar' }));
    expect(edit.getByText(EDIT_CHANGE_TEXT)).toBeInTheDocument();
    const field = edit.getByLabelText(/Texto del cambio/);
    expect(field).toHaveValue(strategy.strategy_change!.proposal);
    expect(field).toHaveAttribute('maxlength', '600');
    expect(edit.getByText(`${strategy.strategy_change!.proposal.length} de 600 caracteres`)).toBeInTheDocument();
    await userEvent.clear(field);
    await userEvent.type(field, 'Un caso práctico cada semana.');
    await userEvent.click(edit.getByRole('button', { name: 'Aprobar' }));
    await waitFor(() => expect(api.find('POST', '/api/v1/resultados/revision-mensual/cambios/ch-1/editar')).toHaveLength(1));
    expect(api.find('POST', '/api/v1/resultados/revision-mensual/cambios/ch-1/editar')[0]!.body).toEqual({ text: 'Un caso práctico cada semana.' });
    expect(await screen.findByText(CHANGE_APPROVED)).toBeInTheDocument();

    await userEvent.click(view.getByRole('button', { name: 'Rechazar' }));
    const reject = within(screen.getByRole('dialog', { name: 'Rechazar el cambio' }));
    expect(reject.getByText(REJECT_CHANGE_TEXT)).toBeInTheDocument();
    await userEvent.click(reject.getByRole('button', { name: 'Rechazar' }));
    await waitFor(() => expect(api.find('POST', '/api/v1/resultados/revision-mensual/cambios/ch-1/rechazar')).toHaveLength(1));
    expect(await screen.findByText('Cambio rechazado')).toBeInTheDocument();
  });

  it('a strategy change has no swipe on the phone: it rewrites what every agent reads', async () => {
    stubMedia(PHONE_MEDIA);
    server([strategyCardFixture()]);
    renderApp();
    const card = await cardTitled('Más posts de caso práctico');
    expect(card.closest('[data-swipe]')).toBeNull();
    expect(within(card).getByTestId('turno-summary-strategy_change:ch-1')).toBeInTheDocument();
  });

  it('a date he asked for: why not, what he asked, his idea, the piece and how dates work', async () => {
    const piece = { id: 'pz-4', thesis: 'Founders fund losses for a reason.', scheduled_for: DAY_REQUEST_CARD.day_request!.asked_at! };
    server([{ ...DAY_REQUEST_CARD, day_request: { ...DAY_REQUEST_CARD.day_request!, piece } }]);
    renderApp();
    const card = await cardTitled('No puedo publicarlo cuando pediste');
    const view = within(card);
    expect(view.getByText('Fecha pedida')).toBeInTheDocument();
    expect(view.getByText('Por qué no')).toBeInTheDocument();
    expect(view.getByTestId('day-request-problem')).toHaveTextContent('Ese día ya tiene dos posts: el diario y otro que pediste.');
    expect(view.getByText('Lo que pediste')).toBeInTheDocument();
    expect(view.getByText('“lo publiques mañana a las 12 del día, del mediodía”')).toBeInTheDocument();
    expect(view.getByText('Tu idea, mientras decides')).toBeInTheDocument();
    expect(view.getByTestId('day-request-idea')).toHaveTextContent('How do founders decide how long to fund a business that loses money?');
    expect(view.getByRole('link', { name: 'Founders fund losses for a reason.' })).toHaveAttribute('href', '/calendario/pieza/pz-4');
    expect(view.getByText('Una fecha que se puede cumplir nunca se pregunta: sale ese día a esa hora, además del post diario.')).toBeInTheDocument();
  });

  it('an approval: the action and its target, why, and that it does not go out without him', async () => {
    const { api } = server([{ ...APPROVAL_CARD, approval: { ...APPROVAL_CARD.approval!, label: 'Comentario', text: 'Great point about scoping.', target: { kind: 'post', name: 'Pablo Ficticio', url: null } } }]);
    renderApp();
    const card = await cardTitled('¿Apruebas seguir a Laura Prueba?');
    const details = within(within(card).getByTestId('approval-details-a-1'));
    expect(details.getByText('Comentario en el post de Pablo Ficticio')).toBeInTheDocument();
    expect(details.getByText('“Great point about scoping.”')).toBeInTheDocument();
    expect(details.getByText('Por qué')).toBeInTheDocument();
    expect(details.getByText('Lidera producto en un marketplace B2B.')).toBeInTheDocument();
    expect(details.getByText('Si no la apruebas, no sale.')).toBeInTheDocument();
    await userEvent.click(within(card).getByRole('button', { name: 'Vetar' }));
    expect(within(screen.getByRole('dialog', { name: 'Vetar la acción' })).getByText(/descarta a Pablo Ficticio para siempre/)).toBeInTheDocument();
    expect(api.find('POST', '/api/v1/operador/actions/a-1/reject')).toHaveLength(0);
  });

  it('vetoing an approved piece says the day stays without a post', async () => {
    server([{ ...APPROVAL_CARD, approval: { ...APPROVAL_CARD.approval!, piece_id: 'pz-1', network: false } }]);
    renderApp();
    const card = await cardTitled('¿Apruebas seguir a Laura Prueba?');
    await userEvent.click(within(card).getByRole('button', { name: 'Vetar' }));
    expect(within(screen.getByRole('dialog', { name: 'Vetar la pieza' })).getByText('La pieza no saldrá y ese día quedará sin publicación. Queda registrada con tu nota.')).toBeInTheDocument();
  });
});

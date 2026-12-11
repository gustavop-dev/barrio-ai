// Resultados › «Revisión mensual» on the web, as the native app's RevisionMensual.test.tsx: a tab of Resultados
// (?pestana=mensual, and #revision-mensual from the notification), the whole report, nuevo → visto, each proposed change
// with «Aprobar», «Editar y aprobar» (his text, 600 characters), «Rechazar» (his reason) and «Revertir» behind its
// confirmation, a refused decision that keeps the buttons, «Generar ahora» behind its cost with one request per
// confirmation, and the teaser in «Panorama» that opens the tab.
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { monthlyGenerateFixture, monthlyReviewFixture, monthlyReviewsFixture, strategyChangeFixture } from '../../../../compartido/src/fixtures/revision';
import type { MonthlyReviews, StrategyChange, WeeklySummaries } from '../../api/types';
import { fakeServer, type Handler, type Reply } from '../../test/fakeServer';
import { resultadosFixture } from '../../test/fixtures/resultados';
import { latestNavigate, renderAt } from '../../test/render';
import { Resultados } from '../Resultados';

const routes = [{ path: '/resultados', element: <Resultados /> }];
const URL = '/api/v1/resultados/revision-mensual';
const CHANGE = `${URL}/cambios/ch-1`;
const PROPOSAL = strategyChangeFixture().proposal;
const TITULAR = monthlyReviewFixture().titular!;
const EDITED = 'Publica un caso práctico cada semana, con el problema del cliente arriba.';
const APPROVED_TOAST = 'Cambio aprobado. El equipo lo usa desde su próxima tarea.';

const NO_SUMMARY: WeeklySummaries = {
  latest: null,
  previous: [],
  generate: {
    week_start: '2026-11-09',
    week_end: '2026-11-15',
    label: 'Semana del 9 al 15 de noviembre',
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

function renderRevision(data: MonthlyReviews, routesOverride: Record<string, Handler | Reply> = {}, path = '/resultados?pestana=mensual') {
  const server = fakeServer({
    'GET /api/v1/resultados': { body: resultadosFixture() },
    'GET /api/v1/resultados/resumen-semanal': { body: NO_SUMMARY },
    [`GET ${URL}`]: { body: data },
    ...routesOverride,
  });
  renderAt(path, routes);
  return server;
}

/** The overview with one change, as the backend answers once that change is decided. */
function withChange(change: StrategyChange): MonthlyReviews {
  return monthlyReviewsFixture({ latest: monthlyReviewFixture({ changes: [change] }) });
}

const block = () => within(screen.getByTestId('revision-mensual'));
const change = (id = 'ch-1') => within(screen.getByTestId(`revision-cambio-${id}`));
const sheet = async (name: string) => within(await screen.findByRole('dialog', { name }));

describe('Resultados › Revisión mensual', () => {
  it('is a tab of Resultados with the whole report: headline, method, the lists with their figure and what cannot be concluded', async () => {
    const user = userEvent.setup();
    renderRevision(monthlyReviewsFixture());
    expect(await screen.findByText(TITULAR)).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Revisión mensual · 1' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('tabpanel')).toHaveAttribute('aria-labelledby', 'resultados-mensual');
    expect(block().getByText('Revisión de octubre de 2026')).toBeInTheDocument();
    expect(block().getByText('Analista del barrio')).toBeInTheDocument();
    expect(block().getByText(/señala pistas, no es una prueba estadística/)).toBeInTheDocument();
    for (const title of ['Lo que pasó', 'Lo que funcionó', 'Lo que no', 'Lo que todavía no se puede concluir']) expect(block().getByText(title)).toBeInTheDocument();
    expect(block().getByText('Se publicaron 9 posts, 2 más que en septiembre.')).toBeInTheDocument();
    expect(block().getByText('Dato: metricas.publicaciones.mes: 9')).toBeInTheDocument();
    expect(block().getByText('Los casos prácticos llegaron a 1.180 impresiones de mediana.')).toBeInTheDocument();
    expect(block().getByText('Solo 3 de 12 invitaciones resueltas acabaron en conexión.')).toBeInTheDocument();
    expect(block().getByText('• Con 2 posts de opinión no se puede decir si funcionan peor.')).toBeInTheDocument();
    expect(block().getByText('• Se quitaron 2 frases con cifras que no están en los datos del mes.')).toBeInTheDocument();
    expect(block().getByText(/0,19 USD/)).toBeInTheDocument();
    expect(block().queryByText('Parcial')).not.toBeInTheDocument();
    expect(block().queryByRole('button', { name: 'Generar ahora' })).not.toBeInTheDocument();
    // Panorama is not rendered under another tab.
    expect(screen.queryByText('1 · ¿Genera negocio?')).not.toBeInTheDocument();

    // The data notices stay folded.
    const notices = block().getByText('Avisos sobre los datos · 1').closest('details') as HTMLDetailsElement;
    expect(notices.open).toBe(false);
    await user.click(block().getByText('Avisos sobre los datos · 1'));
    expect(notices.open).toBe(true);
    expect(within(notices).getByText('• La semana del 2026-10-26 no tiene posts medidos a las 72 h.')).toBeInTheDocument();
  });

  it('opens from the notification link /resultados#revision-mensual', async () => {
    renderRevision(monthlyReviewsFixture(), {}, '/resultados#revision-mensual');
    expect(await screen.findByText(TITULAR)).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Revisión mensual · 1' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByTestId('revision-mensual')).toHaveAttribute('id', 'revision-mensual');
  });

  it('shows each proposed change: the proposal, why, the evidence, what is expected and how it will be measured', async () => {
    renderRevision(monthlyReviewsFixture());
    await screen.findByTestId('revision-cambio-ch-1');
    expect(block().getByRole('heading', { name: 'Cambios propuestos' })).toBeInTheDocument();
    expect(block().getByText('1 cambio de estrategia espera tu decisión.')).toBeInTheDocument();
    expect(change().getByText('Más posts de caso práctico')).toBeInTheDocument();
    expect(change().getByText('Por decidir')).toBeInTheDocument();
    expect(change().getByText(PROPOSAL)).toBeInTheDocument();
    expect(change().getByText('Los dos casos prácticos del mes tuvieron el doble de impresiones a las 72 h que el resto.')).toBeInTheDocument();
    expect(change().getByText('Dato: por_tipo.caso.mediana_impresiones_72h: 1180')).toBeInTheDocument();
    expect(change().getByText('Comparado con: metricas.mediana_impresiones_72h.mes: 590')).toBeInTheDocument();
    expect(change().getByText('Que la mediana de impresiones a las 72 h suba el mes que viene.')).toBeInTheDocument();
    expect(change().getByText('Se medirá con: Mediana de impresiones de los posts a las 72 h')).toBeInTheDocument();
    expect(change().getByText('Valor del mes revisado: 590')).toBeInTheDocument();
    expect(change().getByRole('button', { name: 'Aprobar' })).toBeInTheDocument();
    expect(change().getByRole('button', { name: 'Editar y aprobar' })).toBeInTheDocument();
    expect(change().getByRole('button', { name: 'Rechazar' })).toBeInTheDocument();
    expect(change().queryByRole('button', { name: 'Revertir' })).not.toBeInTheDocument();
  });

  it('marks a new review as seen once', async () => {
    const server = renderRevision(monthlyReviewsFixture({ latest: monthlyReviewFixture({ state: 'nuevo', state_label: 'Nueva' }) }), {
      [`POST ${URL}/rv-10/visto`]: { body: { review: monthlyReviewFixture() } },
    });
    expect(await block().findByText('Nueva')).toBeInTheDocument();
    await waitFor(() => expect(server.find('POST', `${URL}/rv-10/visto`)).toHaveLength(1));
    await waitFor(() => expect(server.find('GET', URL).length).toBeGreaterThan(1));
    expect(server.find('POST', `${URL}/rv-10/visto`)).toHaveLength(1);
  });

  it('says a partial review is partial and why', async () => {
    renderRevision(monthlyReviewsFixture({ latest: monthlyReviewFixture({ partial: true, semanas_con_datos: 2, semanas_del_mes: 4 }) }));
    expect(await block().findByText('Parcial')).toBeInTheDocument();
    expect(block().getByTestId('revision-parcial')).toHaveTextContent(
      'Parcial: solo 2 de 4 semanas tienen posts medidos y hacen falta 4 para comparar el mes. Léela como pistas, no como conclusiones.',
    );
  });

  it('says what came of last month’s changes, each with its verdict', async () => {
    renderRevision(monthlyReviewsFixture());
    const previous = within(await screen.findByTestId('revision-cambios-previos'));
    expect(previous.getByText('Qué pasó con los cambios del mes anterior')).toBeInTheDocument();
    expect(within(previous.getByTestId('revision-previo-ch-0')).getByText('Se conserva')).toBeInTheDocument();
    expect(within(previous.getByTestId('revision-previo-ch-0')).getByText('Responder antes a los comentarios')).toBeInTheDocument();
    expect(within(previous.getByTestId('revision-previo-ch-00')).getByText('Empeoró')).toBeInTheDocument();
    expect(within(previous.getByTestId('revision-previo-ch-000')).getByText('Sin dato')).toBeInTheDocument();
    expect(previous.getByText('La tasa de respuesta pasó de 20 a 31.')).toBeInTheDocument();
    expect(previous.getByText('Dato: metricas.tasa_respuesta_comentarios.mes: 31')).toBeInTheDocument();
  });

  it('«Aprobar» approves the proposal as it is at once, and the change then says so', async () => {
    const user = userEvent.setup();
    const approved = strategyChangeFixture({ state: 'aprobado', state_label: 'Aprobado', final_text: PROPOSAL, decided_at: '2026-11-16T15:00:00Z', can_decide: false, can_revert: true });
    let current = monthlyReviewsFixture();
    const server = renderRevision(current, {
      [`GET ${URL}`]: () => ({ body: current }),
      [`POST ${CHANGE}/aprobar`]: () => {
        current = withChange(approved);
        return { body: { change: approved, orientation: { text: PROPOSAL } } };
      },
    });
    await screen.findByTestId('revision-cambio-ch-1');
    await user.click(change().getByRole('button', { name: 'Aprobar' }));
    await waitFor(() => expect(server.find('POST', `${CHANGE}/aprobar`)).toHaveLength(1));
    expect(server.find('POST', `${CHANGE}/aprobar`)[0]!.body).toEqual({});
    expect(await screen.findByText(APPROVED_TOAST)).toBeInTheDocument();
    expect(await change().findByText(/^Lo aprobaste el .*\. Entró en la orientación del equipo con este texto:$/)).toBeInTheDocument();
    expect(change().getByText('Aprobado')).toBeInTheDocument();
    expect(change().getByText(PROPOSAL)).toBeInTheDocument();
    expect(change().queryByRole('button', { name: 'Aprobar' })).not.toBeInTheDocument();
    expect(change().getByRole('button', { name: 'Revertir' })).toBeInTheDocument();
    expect(server.find('POST', `${CHANGE}/aprobar`)).toHaveLength(1);
  });

  it('«Editar y aprobar» opens the proposal to edit, counts its characters up to 600 and sends his text', async () => {
    const user = userEvent.setup();
    const approved = strategyChangeFixture({ state: 'aprobado', state_label: 'Aprobado', final_text: EDITED, decided_at: '2026-11-16T15:00:00Z', can_decide: false, can_revert: true });
    const server = renderRevision(monthlyReviewsFixture(), { [`POST ${CHANGE}/aprobar`]: { body: { change: approved } } });
    await screen.findByTestId('revision-cambio-ch-1');
    await user.click(change().getByRole('button', { name: 'Editar y aprobar' }));
    const confirm = await sheet('Editar y aprobar');
    expect(confirm.getByText('Lo que escribas entra tal cual en la orientación del equipo. Podrás revertirlo desde Resultados.')).toBeInTheDocument();
    const field = confirm.getByLabelText(/Texto del cambio/);
    expect(field).toHaveValue(PROPOSAL);
    expect(field).toHaveAttribute('maxLength', '600');
    expect(confirm.getByText(`${PROPOSAL.length} de 600 caracteres`)).toBeInTheDocument();
    await user.clear(field);
    await user.type(field, EDITED);
    expect(confirm.getByText(`${EDITED.length} de 600 caracteres`)).toBeInTheDocument();
    await user.click(confirm.getByRole('button', { name: 'Aprobar' }));
    await waitFor(() => expect(server.find('POST', `${CHANGE}/aprobar`)).toHaveLength(1));
    expect(server.find('POST', `${CHANGE}/aprobar`)[0]!.body).toEqual({ text: EDITED });
    expect(await screen.findByText(APPROVED_TOAST)).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('«Rechazar» asks for an optional reason and sends it', async () => {
    const user = userEvent.setup();
    const rejected = strategyChangeFixture({ state: 'rechazado', state_label: 'Rechazado', decided_at: '2026-11-16T15:00:00Z', decision_note: 'Ya publicamos casos de sobra.', can_decide: false });
    const server = renderRevision(monthlyReviewsFixture(), { [`POST ${CHANGE}/rechazar`]: { body: { change: rejected } } });
    await screen.findByTestId('revision-cambio-ch-1');
    await user.click(change().getByRole('button', { name: 'Rechazar' }));
    const confirm = await sheet('Rechazar el cambio');
    expect(confirm.getByText('No entra en la orientación. El analista no lo volverá a proponer igual en los próximos tres meses.')).toBeInTheDocument();
    await user.type(confirm.getByLabelText(/Motivo/), 'Ya publicamos casos de sobra.');
    await user.click(confirm.getByRole('button', { name: 'Rechazar' }));
    await waitFor(() => expect(server.find('POST', `${CHANGE}/rechazar`)).toHaveLength(1));
    expect(server.find('POST', `${CHANGE}/rechazar`)[0]!.body).toEqual({ note: 'Ya publicamos casos de sobra.' });
    expect(await screen.findByText('Cambio rechazado')).toBeInTheDocument();
  });

  it('shows a rejected change with his reason and without its buttons', async () => {
    const rejected = strategyChangeFixture({ state: 'rechazado', state_label: 'Rechazado', decided_at: '2026-11-16T15:00:00Z', decision_note: 'Ya publicamos casos de sobra.', can_decide: false });
    renderRevision(withChange(rejected));
    await screen.findByTestId('revision-cambio-ch-1');
    expect(change().getByText('Rechazado')).toBeInTheDocument();
    expect(change().getByText(/^Lo rechazaste el .*próximos tres meses\.$/)).toBeInTheDocument();
    expect(change().getByText('Tu nota: Ya publicamos casos de sobra.')).toBeInTheDocument();
    expect(change().queryByRole('button', { name: 'Aprobar' })).not.toBeInTheDocument();
    expect(change().queryByRole('button', { name: 'Revertir' })).not.toBeInTheDocument();
    expect(block().getByText('Ningún cambio espera tu decisión.')).toBeInTheDocument();
  });

  it('reverts an approved change only after confirming it', async () => {
    const user = userEvent.setup();
    const approved = strategyChangeFixture({ state: 'aprobado', state_label: 'Aprobado', final_text: EDITED, decided_at: '2026-11-03T15:00:00Z', can_decide: false, can_revert: true });
    const reverted = { ...approved, state: 'revertido' as const, state_label: 'Revertido', reverted_at: '2026-11-16T15:00:00Z', can_revert: false };
    const server = renderRevision(withChange(approved), { [`POST ${CHANGE}/revertir`]: { body: { change: reverted, found: true } } });
    await screen.findByTestId('revision-cambio-ch-1');
    expect(change().getByText(EDITED)).toBeInTheDocument();
    expect(change().getByText(`Propuesta original: «${PROPOSAL}»`)).toBeInTheDocument();

    await user.click(change().getByRole('button', { name: 'Revertir' }));
    let confirm = await sheet('Revertir el cambio');
    expect(confirm.getByText('Se quita de la orientación del equipo exactamente lo que añadió este cambio; lo demás no se toca.')).toBeInTheDocument();
    expect(confirm.getByText(EDITED)).toBeInTheDocument();
    await user.click(confirm.getByRole('button', { name: 'Cancelar' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(server.find('POST', `${CHANGE}/revertir`)).toHaveLength(0);

    await user.click(change().getByRole('button', { name: 'Revertir' }));
    confirm = await sheet('Revertir el cambio');
    await user.click(confirm.getByRole('button', { name: 'Revertir' }));
    await waitFor(() => expect(server.find('POST', `${CHANGE}/revertir`)).toHaveLength(1));
    expect(server.find('POST', `${CHANGE}/revertir`)[0]!.body).toEqual({});
    expect(await screen.findByText('Cambio revertido: ya no está en la orientación.')).toBeInTheDocument();
  });

  it('a decision the backend refuses keeps the change and its buttons, and says why', async () => {
    const user = userEvent.setup();
    const server = renderRevision(monthlyReviewsFixture(), { [`POST ${CHANGE}/aprobar`]: { status: 409, body: { detail: 'Este cambio ya se decidió.' } } });
    await screen.findByTestId('revision-cambio-ch-1');
    await user.click(change().getByRole('button', { name: 'Aprobar' }));
    await waitFor(() => expect(server.find('POST', `${CHANGE}/aprobar`)).toHaveLength(1));
    expect(await change().findByText('Este cambio ya se decidió.')).toBeInTheDocument();
    expect(change().getByText('No se puede ahora')).toBeInTheDocument();
    expect(change().getByText('Por decidir')).toBeInTheDocument();
    expect(change().getByRole('button', { name: 'Aprobar' })).toBeEnabled();
    expect(screen.queryByText(APPROVED_TOAST)).not.toBeInTheDocument();
  });

  it('a rejection that fails stays in its sheet with the error, and confirming again retries it', async () => {
    const user = userEvent.setup();
    const rejected = strategyChangeFixture({ state: 'rechazado', state_label: 'Rechazado', decided_at: '2026-11-16T15:00:00Z', can_decide: false });
    let calls = 0;
    const server = renderRevision(monthlyReviewsFixture(), {
      [`POST ${CHANGE}/rechazar`]: () => (++calls === 1 ? { status: 500, body: { detail: 'Fallo del servidor.' } } : { body: { change: rejected } }),
    });
    await screen.findByTestId('revision-cambio-ch-1');
    await user.click(change().getByRole('button', { name: 'Rechazar' }));
    const confirm = await sheet('Rechazar el cambio');
    await user.click(confirm.getByRole('button', { name: 'Rechazar' }));
    expect(await confirm.findByText('Fallo del servidor.')).toBeInTheDocument();
    expect(screen.getByRole('dialog', { name: 'Rechazar el cambio' })).toBeInTheDocument();
    await user.click(confirm.getByRole('button', { name: 'Rechazar' }));
    expect(await screen.findByText('Cambio rechazado')).toBeInTheDocument();
    expect(server.find('POST', `${CHANGE}/rechazar`)).toHaveLength(2);
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('without a review, offers «Generar ahora» behind the cost confirmation and sends one request', async () => {
    const user = userEvent.setup();
    const server = renderRevision(monthlyReviewsFixture({ latest: null, generate: monthlyGenerateFixture({ available: true, reason: null }) }), {
      [`POST ${URL}/generar`]: { status: 202, body: { month_start: '2026-10-01', job: { id: 'j-1', status: 'queued' } } },
    });
    expect(await block().findByText('Todavía no hay revisiones mensuales')).toBeInTheDocument();
    expect(block().getByText(/Necesita alrededor de un mes de datos\./)).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Revisión mensual' })).toHaveAttribute('aria-selected', 'true');
    // Never by itself.
    expect(server.find('POST', `${URL}/generar`)).toHaveLength(0);
    await user.click(block().getByRole('button', { name: 'Generar ahora' }));
    const confirm = await sheet('Generar la revisión mensual');
    expect(confirm.getByText(/El analista escribe la revisión de octubre de 2026/)).toBeInTheDocument();
    expect(confirm.getByText('Tiene coste: unos 0,19 USD (como mucho 0,47 USD), del presupuesto de la revisión mensual.')).toBeInTheDocument();
    expect(server.find('POST', `${URL}/generar`)).toHaveLength(0);
    await user.click(confirm.getByRole('button', { name: 'Generar' }));
    await waitFor(() => expect(server.find('POST', `${URL}/generar`)).toHaveLength(1));
    expect(server.find('POST', `${URL}/generar`)[0]!.body).toEqual({ request_id: expect.any(String) });
    expect(await block().findByText(/El analista está escribiendo la revisión de octubre de 2026/)).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(server.find('POST', `${URL}/generar`)).toHaveLength(1);
  });

  it('a «Generar ahora» that fails keeps its sheet and retries with the same request id', async () => {
    const user = userEvent.setup();
    let calls = 0;
    const server = renderRevision(monthlyReviewsFixture({ latest: null, generate: monthlyGenerateFixture({ available: true, reason: null }) }), {
      [`POST ${URL}/generar`]: () => (++calls === 1 ? { status: 500, body: { detail: 'Fallo del servidor.' } } : { status: 202, body: { month_start: '2026-10-01', job: { id: 'j-1', status: 'queued' } } }),
    });
    await user.click(await block().findByRole('button', { name: 'Generar ahora' }));
    const confirm = await sheet('Generar la revisión mensual');
    await user.click(confirm.getByRole('button', { name: 'Generar' }));
    expect(await confirm.findByText('Fallo del servidor.')).toBeInTheDocument();
    expect(server.find('POST', `${URL}/generar`)).toHaveLength(1);
    await user.click(confirm.getByRole('button', { name: 'Generar' }));
    await waitFor(() => expect(server.find('POST', `${URL}/generar`)).toHaveLength(2));
    const [first, second] = server.find('POST', `${URL}/generar`).map((request) => (request.body as { request_id: string }).request_id);
    expect(first).toEqual(expect.any(String));
    expect(second).toBe(first);
    expect(await block().findByText(/El analista está escribiendo la revisión de octubre de 2026/)).toBeInTheDocument();
  });

  it('without a review nor one to generate, says why', async () => {
    const offer = monthlyGenerateFixture({ available: false, reason: 'Todavía no hay un mes con posts medidos.' });
    const server = renderRevision(monthlyReviewsFixture({ latest: null, generate: offer }));
    expect(await block().findByText('Todavía no hay revisiones mensuales')).toBeInTheDocument();
    expect(block().getByText('Todavía no hay un mes con posts medidos.')).toBeInTheDocument();
    expect(block().queryByRole('button', { name: 'Generar ahora' })).not.toBeInTheDocument();
    expect(server.find('POST', `${URL}/generar`)).toHaveLength(0);
  });

  it('says when the review cannot load, with «Reintentar»', async () => {
    const user = userEvent.setup();
    const server = renderRevision(monthlyReviewsFixture(), { [`GET ${URL}`]: { status: 500, body: { detail: 'Fallo del servidor.' } } });
    expect(await block().findByText('No se pudo cargar la revisión mensual')).toBeInTheDocument();
    expect(block().getByText('Fallo del servidor.')).toBeInTheDocument();
    server.on(`GET ${URL}`, { body: monthlyReviewsFixture() });
    await user.click(block().getByRole('button', { name: 'Reintentar' }));
    expect(await block().findByText(TITULAR)).toBeInTheDocument();
  });
});

describe('Resultados › tabs', () => {
  it('switches tabs as history steps, keeping the filters, and back returns to the previous tab', async () => {
    const user = userEvent.setup();
    renderRevision(monthlyReviewsFixture(), {}, '/resultados?dias=7');
    expect(await screen.findByText('1 · ¿Genera negocio?')).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Panorama' })).toHaveAttribute('aria-selected', 'true');
    await screen.findByRole('tab', { name: 'Revisión mensual · 1' });
    expect(screen.getAllByRole('tab').map((tab) => tab.textContent)).toEqual(['Panorama', 'Analítica de LinkedIn', 'Revisión mensual · 1']);

    await user.click(screen.getByRole('tab', { name: 'Revisión mensual · 1' }));
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/resultados?dias=7&pestana=mensual'));
    expect(await screen.findByTestId('revision-mensual')).toBeInTheDocument();
    expect(screen.queryByText('1 · ¿Genera negocio?')).not.toBeInTheDocument();

    await user.click(screen.getByRole('tab', { name: 'Panorama' }));
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/resultados\?dias=7$/));
    expect(await screen.findByText('1 · ¿Genera negocio?')).toBeInTheDocument();

    // A history step: back returns to the review.
    await act(async () => {
      await latestNavigate.current!(-1);
    });
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/resultados?dias=7&pestana=mensual'));
    expect(screen.getByRole('tab', { name: 'Revisión mensual · 1' })).toHaveAttribute('aria-selected', 'true');
  });
});

describe('Resultados › Panorama with a monthly review', () => {
  it('shows its headline under the weekly summary and opens the tab', async () => {
    const user = userEvent.setup();
    renderRevision(monthlyReviewsFixture(), {}, '/resultados');
    const teaser = within(await screen.findByTestId('revision-mensual-resumen'));
    expect(teaser.getByText(TITULAR)).toBeInTheDocument();
    expect(teaser.getByText('Revisión de octubre de 2026')).toBeInTheDocument();
    expect(teaser.getByText('1 cambio de estrategia espera tu decisión.')).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Panorama' })).toHaveAttribute('aria-selected', 'true');
    await user.click(teaser.getByRole('button', { name: 'Ver la revisión' }));
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/resultados?pestana=mensual'));
    expect(await screen.findByTestId('revision-mensual')).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Revisión mensual · 1' })).toHaveAttribute('aria-selected', 'true');
  });

  it('shows nothing of it while there is no review', async () => {
    renderRevision(monthlyReviewsFixture({ latest: null }), {}, '/resultados');
    expect(await screen.findByText('1 · ¿Genera negocio?')).toBeInTheDocument();
    expect(screen.queryByTestId('revision-mensual-resumen')).not.toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Revisión mensual' })).toBeInTheDocument();
  });
});

import { CAROUSEL_IMAGES, pieceImage } from '../../../compartido/src/fixtures/imagenes';
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fakeServer, SESSION_OK, type Reply } from '../test/fakeServer';
import { piece, shellOverview, shellTurno } from '../test/fixtures/calendario';
import { renderCalendario } from '../test/fixtures/calendarioRender';
import { cancelVeto, hasPendingVetoes } from './calendario/pendingVeto';
import type { PieceDetailFull } from './calendario/types';

function server(detail: PieceDetailFull | Reply, extra: Record<string, Reply> = {}) {
  return fakeServer({
    'GET /api/v1/auth/session': { body: SESSION_OK },
    'GET /api/v1/tu-turno': { body: shellTurno() },
    'GET /api/v1/operador/overview': { body: shellOverview() },
    [`GET /api/v1/editorial/pieces/${'id' in detail ? detail.id : 'p7'}`]: 'id' in detail ? { body: detail } : detail,
    ...extra,
  });
}

const PUBLISHED = piece({
  snapshots: [{ kind: '24h', impressions: 1210, reactions: 31, comments: 9, reposts: null, engagement_pct: 3.5, captured_at: '2026-11-08T14:00:00Z', age_hours: 24 }],
  commenters: [
    { provider_user_id: 'u1', name: 'Ana', substantive: true, role: 'comprador', fit: true },
    { provider_user_id: 'u2', name: 'Beto', substantive: false, role: 'comprador', fit: true },
    { provider_user_id: 'u3', name: 'Ciro', substantive: true, role: 'par', fit: true },
    { provider_user_id: 'u4', name: 'Dani', substantive: false, role: null, fit: null },
  ],
});

const SCHEDULED = piece({
  id: 'p8',
  slot_date: '2026-11-08',
  scheduled_for: '2026-11-08T14:00:00Z',
  status: 'scheduled',
  action: { id: 'act-8', state: 'approved', payload_hash: 'h' },
  metrics: null,
  external_url: null,
});

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-11-08T20:00:00Z')); // 15:00 on Sunday 8 in Bogotá
});
afterEach(() => {
  cancelVeto('act-8');
  vi.useRealTimers();
});

/** The toast on screen (the live region at the root). */
const toast = () => document.querySelector<HTMLElement>('.toast-region')!;

describe('Detalle de una pieza', () => {
  it('shows a published piece: result by cut, who commented, the final text and the way back to its day', async () => {
    server(PUBLISHED);
    renderCalendario('/calendario/pieza/p7');

    expect(await screen.findByRole('heading', { name: 'Pieza del sábado 7 de noviembre', level: 1 })).toBeInTheDocument();
    expect(screen.getByText('Publicada')).toBeInTheDocument();
    expect(screen.getByText('Salió a las 09:00')).toBeInTheDocument();
    await waitFor(() => expect(document.querySelector('.topbar-back')).toHaveAttribute('href', '/calendario?fecha=2026-11-07'));
    expect(document.querySelector('.pz-back')).toHaveAttribute('href', '/calendario?fecha=2026-11-07');

    const result = screen.getByRole('region', { name: 'Resultado' });
    expect(within(result).getByText('Interacción = (reacciones + comentarios + republicaciones) / impresiones.')).toBeInTheDocument();
    expect(within(result).getByText('Interacción 3,5 %')).toBeInTheDocument();
    expect(within(result).getByText('1.210')).toBeInTheDocument();
    expect(within(result).getByText('—')).toBeInTheDocument(); // reposts missing: never 0
    expect(within(result).getAllByText('Aún no')).toHaveLength(2);
    expect(within(result).getByText('Llega el martes 10 de noviembre a las 09:00.')).toBeInTheDocument();
    expect(within(result).getByText('Llega el sábado 14 de noviembre a las 09:00.')).toBeInTheDocument();
    const who = within(result).getByRole('list', { name: 'Quién comentó, por rol' });
    expect(within(who).getAllByRole('listitem').map((li) => li.textContent)).toEqual(['Comprador · 2', 'Par · 1', 'Sin clasificar · 1']);
    expect(within(result).getByRole('link', { name: /Ver el post en LinkedIn/ })).toHaveAttribute('href', 'https://www.linkedin.com/feed/update/urn:li:share:7/');

    expect(screen.queryByRole('region', { name: 'Veto' })).toBeNull();
    const text = screen.getByRole('region', { name: 'Texto final' });
    expect(within(text).getByText('Most feature requests arrive as a solution.')).toBeInTheDocument();
    expect(within(text).getByText('178 caracteres')).toBeInTheDocument();
    expect(within(text).getByRole('button', { name: 'Copiar' })).toBeInTheDocument();
    expect(within(text).getByText('Se publicó tal cual, en inglés.')).toBeInTheDocument(); // backlog #13: it already went out
  });

  it('says the comments were never read and shows the last reading when there are no cuts yet', async () => {
    server(piece());
    renderCalendario('/calendario/pieza/p7');
    const result = await screen.findByRole('region', { name: 'Resultado' });
    expect(within(result).getAllByText('Aún no')).toHaveLength(2);
    expect(within(result).getByText('Sin dato')).toBeInTheDocument();
    expect(within(result).getByText('El corte no se pudo leer a tiempo.')).toBeInTheDocument();
    expect(within(result).getByText(/Última lectura: 1\.210 impresiones/)).toBeInTheDocument();
    expect(within(result).getByText('Los comentarios aún no se han leído.')).toBeInTheDocument();
  });

  it('marks a piece written in the member’s provisional voice (organizaciones, phase 7)', async () => {
    server({ ...SCHEDULED, provisional_voice: true });
    vi.setSystemTime(new Date('2026-11-07T15:00:00Z'));
    renderCalendario('/calendario/pieza/p8');
    expect(await screen.findByRole('heading', { name: 'Pieza del domingo 8 de noviembre' })).toBeInTheDocument();
    expect(screen.getByText('Programada')).toBeInTheDocument();
    expect(screen.getByText('Voz provisional')).toBeInTheDocument();
  });

  it('shows no voice mark when the piece does not carry provisional_voice', async () => {
    server(SCHEDULED);
    vi.setSystemTime(new Date('2026-11-07T15:00:00Z'));
    renderCalendario('/calendario/pieza/p8');
    expect(await screen.findByRole('heading', { name: 'Pieza del domingo 8 de noviembre' })).toBeInTheDocument();
    expect(screen.getByText('Programada')).toBeInTheDocument();
    expect(screen.queryByText('Voz provisional')).not.toBeInTheDocument();
  });

  it('vetoes a scheduled piece from its detail', async () => {
    const api = server(SCHEDULED, { 'POST /api/v1/operador/actions/act-8/reject': { body: {} } });
    const user = userEvent.setup();
    vi.setSystemTime(new Date('2026-11-07T15:00:00Z'));
    renderCalendario('/calendario/pieza/p8');

    expect(await screen.findByRole('heading', { name: 'Pieza del domingo 8 de noviembre' })).toBeInTheDocument();
    expect(screen.getByText('Programada')).toBeInTheDocument();
    expect(screen.getByText('Sale mañana a las 09:00')).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Resultado' })).toBeNull();
    const veto = screen.getByRole('region', { name: 'Veto' });
    expect(within(veto).getByText('El equipo publica solo. Si no quieres que salga, vétala antes de las 09:00: ese día quedará sin publicación.')).toBeInTheDocument();

    await user.click(within(veto).getByRole('button', { name: 'Vetar' }));
    const dialog = screen.getByRole('dialog', { name: 'Vetar la pieza' });
    await user.type(within(dialog).getByLabelText(/Nota/), 'Prefiero otro tema');
    await user.click(within(dialog).getByRole('button', { name: 'Vetar' }));
    // «Vetada» with «Deshacer» for 5 s: the button waits and nothing is sent yet.
    expect(within(toast()).getByText('Vetada')).toBeInTheDocument();
    expect(within(toast()).getByRole('button', { name: 'Deshacer' })).toBeInTheDocument();
    expect(within(veto).getByRole('button', { name: 'Vetada' })).toBeDisabled();
    expect(api.find('POST', '/api/v1/operador/actions/act-8/reject')).toHaveLength(0);
    // The page goes away (closed, or reloaded for a new version) before the toast does: the veto goes now.
    act(() => void window.dispatchEvent(new Event('pagehide')));
    await waitFor(() => expect(api.find('POST', '/api/v1/operador/actions/act-8/reject')).toHaveLength(1));
    expect(api.find('POST', '/api/v1/operador/actions/act-8/reject')[0]!.body).toEqual({ note: 'Prefiero otro tema' });
    expect(api.find('POST', '/api/v1/operador/actions/act-8/reject')[0]!.keepalive).toBe(true);
    expect(hasPendingVetoes()).toBe(false);
  });

  it('«Deshacer» keeps the piece: no veto is sent', async () => {
    const api = server(SCHEDULED, { 'POST /api/v1/operador/actions/act-8/reject': { body: {} } });
    const user = userEvent.setup();
    vi.setSystemTime(new Date('2026-11-07T15:00:00Z'));
    renderCalendario('/calendario/pieza/p8');
    const veto = await screen.findByRole('region', { name: 'Veto' });
    await user.click(within(veto).getByRole('button', { name: 'Vetar' }));
    const dialog = screen.getByRole('dialog', { name: 'Vetar la pieza' });
    await user.type(within(dialog).getByLabelText(/Nota/), 'Prefiero otro tema');
    await user.click(within(dialog).getByRole('button', { name: 'Vetar' }));
    await user.click(within(toast()).getByRole('button', { name: 'Deshacer' }));
    expect(within(toast()).getByText('Veto deshecho')).toBeInTheDocument();
    expect(within(veto).getByRole('button', { name: 'Vetar' })).toBeEnabled();
    act(() => void window.dispatchEvent(new Event('pagehide')));
    expect(api.find('POST', '/api/v1/operador/actions/act-8/reject')).toHaveLength(0);
  });

  it('shows the 5 preparation steps while the piece is being prepared', async () => {
    server(piece({ status: 'preparing', state: 'preparing', stage: 'lectores', action: null, final_text: '', selection: {}, verification: {}, panel: {}, metrics: null }));
    vi.setSystemTime(new Date('2026-11-07T08:00:00Z'));
    renderCalendario('/calendario/pieza/p7');

    expect(await screen.findByText('Etapa: panel de lectores')).toBeInTheDocument();
    const steps = within(screen.getByRole('region', { name: 'Preparándose' })).getByRole('list', { name: 'Etapas de la preparación' });
    const items = within(steps).getAllByRole('listitem');
    expect(items).toHaveLength(5);
    expect(items[2]).toHaveAttribute('aria-current', 'step');
    expect(items[2]).toHaveTextContent('Panel de lectores');
    expect(within(items[0]!).getByText('Hecho')).toBeInTheDocument();
    expect(screen.getByText('Sale hoy a las 09:00. Puedes vetarla cuando esté lista.')).toBeInTheDocument();
    expect(screen.getByText('El texto final aparece cuando termine la selección.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Vetar' })).toBeNull();
  });

  it('opens the capture sheet tied to the piece and lists what Gustavo already told the team', async () => {
    server(
      piece({
        team_comments: [
          { id: 'cap-1', text: '', note: 'Usa el ejemplo de la llamada del martes', transcript: '', has_audio: true, audio_url: '/api/v1/capturas/cap-1/audio', created_at: '2026-11-08T18:00:00Z', by: 'gustavo' },
        ],
      }),
    );
    const user = userEvent.setup();
    const { onCapture } = renderCalendario('/calendario/pieza/p7');
    const comments = await screen.findByRole('region', { name: 'Tus comentarios para el equipo' });
    expect(within(comments).getByText('Usa el ejemplo de la llamada del martes')).toBeInTheDocument();
    expect(within(comments).getByText('hace 2 h')).toBeInTheDocument();
    expect(comments.querySelector('audio')).toHaveAttribute('src', '/api/v1/capturas/cap-1/audio');

    await user.click(within(comments).getByRole('button', { name: 'Comentario para el equipo' }));
    expect(onCapture).toHaveBeenCalledWith({ tipo: 'pieza', id: 'p7', label: 'Scope features from the decision they support.' });
  });

  it('folds «Cómo se escribió» and shows the variants as tabs on mobile', async () => {
    server(PUBLISHED);
    const user = userEvent.setup();
    renderCalendario('/calendario/pieza/p7');
    const how = await screen.findByRole('region', { name: 'Cómo se escribió' });
    const folds = how.querySelectorAll('details');
    expect(folds).toHaveLength(6);
    expect([...folds].every((fold) => !fold.open)).toBe(true);
    expect([...folds].map((fold) => fold.querySelector('summary')?.textContent)).toEqual([
      'Brief',
      'Variantes A y B',
      'Panel de lectores',
      'Selección',
      'Verificador',
      'Fuentes y coste',
    ]);

    // Brief
    expect(within(folds[0]!).getByText('Lector comprador')).toBeInTheDocument();
    expect(within(folds[0]!).getByText('LI-05-M001-K02')).toBeInTheDocument();
    expect(within(folds[0]!).getByText('Solo texto')).toBeInTheDocument();

    // Variants: tabs, A chosen
    const tabs = within(folds[1]!).getByRole('tablist', { name: 'Variante' });
    expect(within(tabs).getByRole('tab', { name: 'Variante A · Elegida' })).toHaveAttribute('aria-selected', 'true');
    expect(within(folds[1]!).getByText('Elegida')).toBeInTheDocument();
    await user.click(within(tabs).getByRole('tab', { name: 'Variante B' }));
    expect(within(folds[1]!).getByText('Everyone wants AI everywhere.')).toBeInTheDocument();

    // Readers, selection, verifier, cost
    expect(within(folds[2]!).getByText('Faltan datos')).toBeInTheDocument();
    expect(within(folds[2]!).getByText('Objeción menor')).toBeInTheDocument();
    expect(within(folds[3]!).getByText('Variante A')).toBeInTheDocument();
    expect(within(folds[4]!).getByText('Aprobada')).toBeInTheDocument();
    expect(within(folds[4]!).getByText('Sin correcciones de las guardas')).toBeInTheDocument();
    expect(within(folds[4]!).getByText('2 de 3')).toBeInTheDocument();
    expect(within(folds[5]!).getByText('LI-04-M005-K01 · LI-06-M002-K09')).toBeInTheDocument();
    expect(within(folds[5]!).getByText('0,14 USD')).toBeInTheDocument();
    expect(within(folds[5]!).getByText('0,26 USD')).toBeInTheDocument();
  });

  it('explains a blocked piece, its reasons folded under the title', async () => {
    server(piece({ status: 'blocked', state: 'blocked', action: null, verification: { verdict: 'blocked', model_verdict: 'ready_for_execution', blocking_reasons: ['Afirma una experiencia que no está en tu memoria confirmada.'] } }));
    const user = userEvent.setup();
    renderCalendario('/calendario/pieza/p7');
    const note = (await screen.findByText('El verificador bloqueó la pieza')).closest('.note') as HTMLElement;
    const reason = within(note).getByText('Afirma una experiencia que no está en tu memoria confirmada.');
    expect(reason).not.toBeVisible();
    await user.click(within(note).getByText('Por qué se bloqueó'));
    expect(reason).toBeVisible();
    expect(screen.getByText('Iba a salir a las 09:00')).toBeInTheDocument();
    expect(screen.getByText('Las guardas corrigieron al modelo')).toBeInTheDocument();
  });

  // EDI-23: on a block he sees why and decides.
  it('on a block he asks for a change with a comment or dismisses it with an optional note', async () => {
    const blocked = piece({
      status: 'blocked',
      state: 'blocked',
      action: null,
      images: [],
      verification: { verdict: 'blocked', blocking_reasons: ['Contiene pitch agresivo o petición de contacto'] } as PieceDetailFull['verification'],
      rescue: { kind: 'verificador', override: true, change: true, why_not: '' },
    });
    const api = server(blocked, { 'POST /api/v1/editorial/pieces/p7/desestimar': { status: 202, body: { job: { id: 'job-1' } } } });
    const user = userEvent.setup();
    const { onCapture } = renderCalendario('/calendario/pieza/p7');
    expect((await screen.findAllByText('Contiene pitch agresivo o petición de contacto'))[0]).toBeInTheDocument();
    // The two ways out come first; the reason is one tap away.
    const note = screen.getByText('El verificador bloqueó la pieza').closest('.note') as HTMLElement;
    const fold = within(note).getByText('Por qué se bloqueó').closest('details')!;
    expect(within(note).getByRole('button', { name: 'Desestimar el bloqueo' }).compareDocumentPosition(fold) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(fold.open).toBe(false);

    await user.click(screen.getByRole('button', { name: 'Pedir un cambio' }));
    expect(onCapture).toHaveBeenCalledWith({ tipo: 'pieza', id: 'p7', label: 'Pieza del sábado 7 de noviembre' });

    await user.click(screen.getByRole('button', { name: 'Desestimar el bloqueo' }));
    const dialog = screen.getByRole('dialog', { name: 'Desestimar el bloqueo' });
    expect(within(dialog).getByText(/sin pasar por el líder\. Antes, el equipo le prepara la imagen/)).toBeInTheDocument();
    await user.type(within(dialog).getByLabelText(/Nota para el equipo/), 'Sale así');
    await user.click(within(dialog).getByRole('button', { name: 'Desestimar' }));
    await waitFor(() => expect(api.find('POST', '/api/v1/editorial/pieces/p7/desestimar')).toHaveLength(1));
    expect((api.find('POST', '/api/v1/editorial/pieces/p7/desestimar')[0]!.body as { note: string }).note).toBe('Sale así');
    expect(await screen.findByText('Bloqueo desestimado: el equipo la deja lista para salir con tu aprobación.')).toBeInTheDocument();
  });

  it('says why a block has no way out, without its buttons', async () => {
    server(piece({ status: 'blocked', state: 'blocked', action: null, rescue: { kind: 'lider', override: false, change: false, why_not: 'Su hora ya pasó: ya no se puede publicar ni rehacer.' } }));
    renderCalendario('/calendario/pieza/p7');
    expect(await screen.findByText('Su hora ya pasó: ya no se puede publicar ni rehacer.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Desestimar el bloqueo' })).toBeNull();
  });

  it('shows the repair round when the rules or the verifier asked for one', async () => {
    const repaired = piece({
      verification: {
        verdict: 'ready_for_execution',
        model_verdict: 'ready_for_execution',
        blocking_reasons: [],
        rules: [],
        repair: {
          trigger: 'reglas',
          findings: [{ source: 'reglas', issue: 'regla', quote: '', detail: 'Contiene enlaces' }],
          original_text: 'Most feature requests arrive as a solution. More at https://example.com',
          changes: [{ finding: 'Contiene enlaces', change: 'Quité el enlace del cierre.' }],
          outcome: 'reparada',
        },
      },
      usage: [
        { stage: 'seleccion', model: 'claude', estimated_usd: 0.05 },
        { stage: 'reparacion', model: 'claude', estimated_usd: 0.03 },
      ],
    });
    server(repaired);
    renderCalendario('/calendario/pieza/p7');
    const how = await screen.findByRole('region', { name: 'Cómo se escribió' });
    const folds = [...how.querySelectorAll('details')];
    const repair = folds.find((fold) => fold.querySelector('summary')?.textContent === 'Ronda de reparación')!;
    expect(repair).toBeTruthy();
    expect(within(repair).getByText('Reparada y verificada')).toBeInTheDocument();
    expect(within(repair).getByText('La pidieron las reglas de publicación')).toBeInTheDocument();
    expect(within(repair).getByText('Contiene enlaces')).toBeInTheDocument();
    expect(within(repair).getByText('Quité el enlace del cierre.')).toBeInTheDocument();
    expect(within(repair).getByText('Most feature requests arrive as a solution. More at https://example.com')).toBeInTheDocument();
    expect(within(folds.at(-1)!).getByText('Reparación')).toBeInTheDocument();
  });

  it('shows what went out as an observation, the second review and the attempt of the day', async () => {
    server(
      piece({
        verification: {
          verdict: 'ready_for_execution',
          model_verdict: 'blocked',
          blocking_reasons: [],
          rules: [],
          findings: [{ issue: 'hook_not_delivered', severity: 'material', quote: 'Which decision', detail: 'The close is softer than the hook.' }],
          observations: [{ issue: 'hook_not_delivered', quote: 'Which decision', detail: 'The close is softer than the hook.' }],
          day_attempt: { number: 2, of: 2 },
          repair: {
            trigger: 'verificador',
            findings: [{ source: 'verificador', issue: 'hook_not_delivered', quote: 'Which decision', detail: 'The close is softer than the hook.' }],
            original_text: 'Most feature requests arrive as a solution.',
            changes: [{ finding: 'hook_not_delivered', change: 'Cerré con la decisión que promete el gancho.' }],
            outcome: 'reparada',
            resolution: [{ source: 'verificador', issue: 'hook_not_delivered', resolved: false }],
          },
        },
      }),
    );
    renderCalendario('/calendario/pieza/p7');
    const how = await screen.findByRole('region', { name: 'Cómo se escribió' });
    const fold = (title: string) => [...how.querySelectorAll('details')].find((item) => item.querySelector('summary')?.textContent === title)!;
    const verifier = fold('Verificador');
    const kept = within(verifier).getByText('Conservadas como observación').closest('.pz-field')!;
    expect(kept.querySelector('li')?.textContent).toBe('Gancho incumplido Which decision · The close is softer than the hook.');
    expect(within(verifier).getByText('Intento 2 de 2')).toBeInTheDocument();
    expect(within(fold('Ronda de reparación')).getByText('0 de 1 resueltos')).toBeInTheDocument();
  });

  it('says nothing about observations or attempts when there are none', async () => {
    server(piece({ verification: { verdict: 'ready_for_execution', model_verdict: 'ready_for_execution', blocking_reasons: [], rules: [], day_attempt: { number: 1, of: 2 } } }));
    renderCalendario('/calendario/pieza/p7');
    await screen.findByRole('region', { name: 'Cómo se escribió' });
    expect(screen.queryByText('Conservadas como observación')).toBeNull();
    expect(screen.queryByText('Intento del día')).toBeNull();
  });

  it('a discarded piece offers its way out first and folds why the policy did not approve it', async () => {
    server(
      piece({
        status: 'discarded',
        state: 'ready',
        action: null,
        note: 'El modo de aprobación no permite publicar este formato.',
        rescue: { kind: 'verificador', override: false, change: true, why_not: '' },
      }),
    );
    const user = userEvent.setup();
    renderCalendario('/calendario/pieza/p7');
    const note = (await screen.findByText('La política no aprobó la pieza')).closest('.note') as HTMLElement;
    expect(within(note).getByRole('button', { name: 'Pedir un cambio' })).toBeInTheDocument();
    const why = within(note).getByText('El modo de aprobación no permite publicar este formato.');
    expect(why).not.toBeVisible();
    await user.click(within(note).getByText('Por qué no la aprobó'));
    expect(why).toBeVisible();
  });

  it('swipes between the variants on the phone, and the tab follows', async () => {
    server(PUBLISHED);
    const user = userEvent.setup();
    renderCalendario('/calendario/pieza/p7');
    const how = await screen.findByRole('region', { name: 'Cómo se escribió' });
    const variants = [...how.querySelectorAll('details')][1]!;
    await user.click(within(variants).getByText('Variantes A y B'));
    const pager = within(variants).getByTestId('variantes');
    const tabs = within(variants).getByRole('tablist', { name: 'Variante' });
    // Both cards are in the pager; only the one on screen is exposed.
    expect(within(variants).getAllByRole('tabpanel')).toHaveLength(1);
    Object.defineProperty(pager, 'clientWidth', { configurable: true, value: 300 });
    fireEvent.scroll(pager, { target: { scrollLeft: 300 } });
    expect(within(tabs).getByRole('tab', { name: 'Variante B' })).toHaveAttribute('aria-selected', 'true');
    expect(within(variants).getByRole('tabpanel')).toHaveTextContent('Everyone wants AI everywhere.');
    fireEvent.scroll(pager, { target: { scrollLeft: 0 } });
    expect(within(tabs).getByRole('tab', { name: 'Variante A · Elegida' })).toHaveAttribute('aria-selected', 'true');
  });

  it('says when the rules stopped a piece before the verifier read it', async () => {
    server(piece({ status: 'blocked', state: 'blocked', action: null, verification: { verdict: 'blocked', blocking_reasons: ['Contiene enlaces'], rules: ['Contiene enlaces'] } }));
    renderCalendario('/calendario/pieza/p7');
    expect(await screen.findByText('El verificador no llegó a leerla: las reglas de publicación la frenaron antes')).toBeInTheDocument();
    const how = screen.getByRole('region', { name: 'Cómo se escribió' });
    expect(how.querySelectorAll('details')).toHaveLength(6); // no repair round, no repair fold
  });

  it('shows the error with a retry and keeps the way back', async () => {
    server({ status: 404, body: { detail: 'No encontrado.' } });
    renderCalendario('/calendario/pieza/p7');
    expect(await screen.findByText('No se pudo cargar la pieza')).toBeInTheDocument();
    expect(screen.getByText('No encontrado.')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Detalle de la pieza', level: 1 })).toBeInTheDocument();
    expect(document.querySelector('.topbar-back')).toHaveAttribute('href', '/calendario');
  });
});

describe('Detalle de una pieza · escritorio', () => {
  beforeEach(() => {
    vi.spyOn(window, 'matchMedia').mockImplementation(
      (query: string) =>
        ({ matches: query.includes('min-width: 900px'), media: query, addEventListener: () => {}, removeEventListener: () => {}, addListener: () => {}, removeListener: () => {}, onchange: null, dispatchEvent: () => false }) as unknown as MediaQueryList,
    );
  });

  it('uses a table for the cuts and puts the variants side by side', async () => {
    server(PUBLISHED);
    renderCalendario('/calendario/pieza/p7');
    const table = await screen.findByRole('table', { name: 'Resultado por corte' });
    expect(within(table).getAllByRole('row')).toHaveLength(4);
    expect(within(table).getByRole('rowheader', { name: 'A las 24 h' })).toBeInTheDocument();
    const how = screen.getByRole('region', { name: 'Cómo se escribió' });
    expect(within(how).queryByRole('tablist')).toBeNull();
    expect(within(how).getByText('Variante A · Copywriter A')).toBeInTheDocument();
    expect(within(how).getByText('Variante B · Copywriter B')).toBeInTheDocument();
  });
});


describe('IMG-11 · imágenes de la pieza', () => {
  it('shows a photo with its alt and reason, retaining the whole-piece veto', async () => {
    vi.setSystemTime(new Date('2026-11-07T15:00:00Z'));
    server({ ...SCHEDULED, image_kind: 'foto' as const, images: [pieceImage()] });
    renderCalendario('/calendario/pieza/p8');
    expect(await screen.findByRole('img', { name: 'People sharing a product demonstration.' })).toHaveAttribute('src', pieceImage().url);
    expect(screen.getByText('Se publica tal cual')).toBeInTheDocument();
    expect(screen.getByText('Instrucción de Gustavo: úsala tal cual')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Vetar' })).toBeInTheDocument();
  });

  it('offers the original of an edited photo and retries a failed private image', async () => {
    server({ ...PUBLISHED, images: [pieceImage({ edited: true, ai_edit: 'si', reason: 'Más luz', review: { ok: true } })] });
    const user = userEvent.setup();
    renderCalendario('/calendario/pieza/p7');
    const image = await screen.findByRole('img', { name: 'People sharing a product demonstration.' });
    expect(screen.getByText('Más luz')).toBeInTheDocument();
    expect(screen.getByText('Comprobación aprobada')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Ver original' }));
    expect(screen.getByAltText('Original de la foto. People sharing a product demonstration.')).toHaveAttribute('src', '/api/v1/galeria/f1/imagen');
    await user.click(screen.getByRole('button', { name: 'Ver editada' }));
    fireEvent.error(image);
    expect(screen.getByText('No se pudo cargar la imagen')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Reintentar' }));
    expect(screen.getByRole('img', { name: 'People sharing a product demonstration.' })).toHaveAttribute('src', pieceImage().url);
    expect(screen.queryByRole('button', { name: 'Vetar' })).toBeNull();
  });

  it('shows an infographic with its template and actual checklist', async () => {
    server({ ...PUBLISHED, image_kind: 'infografia' as const, images: [pieceImage({ ...CAROUSEL_IMAGES[1]!, kind: 'infografia' })] });
    renderCalendario('/calendario/pieza/p7');
    expect(await screen.findByText('Infografía')).toBeInTheDocument();
    expect(screen.getByText('Plantilla: Pasos')).toBeInTheDocument();
    expect(screen.getByText('1. Correcto: Texto legible')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: CAROUSEL_IMAGES[1]!.alt })).toBeInTheDocument();
  });

  it('orders and browses the carousel and exposes only the active slide to screen readers', async () => {
    server({ ...PUBLISHED, image_kind: 'carrusel' as const, images: [...CAROUSEL_IMAGES].reverse() });
    const user = userEvent.setup();
    renderCalendario('/calendario/pieza/p7');
    expect(await screen.findByText('1/3')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: CAROUSEL_IMAGES[0]!.alt })).toBeInTheDocument();
    expect(screen.queryByRole('img', { name: CAROUSEL_IMAGES[1]!.alt })).toBeNull();
    const pager = screen.getByRole('region', { name: 'Imágenes de la pieza' });
    Object.defineProperty(pager, 'clientWidth', { configurable: true, value: 300 });
    fireEvent.scroll(pager, { target: { scrollLeft: 300 } });
    expect(screen.getByText('2/3')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: CAROUSEL_IMAGES[1]!.alt })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Siguiente' }));
    expect(screen.getByText('3/3')).toBeInTheDocument();
    expect(screen.getByText('Plantilla: Cierre')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Siguiente' })).toBeDisabled();
  });

  it('keeps unsafe media URLs out of requests and shows preparation without an image', async () => {
    server({ ...PUBLISHED, images: [pieceImage({ url: 'https://elsewhere.example/private.png' })] });
    renderCalendario('/calendario/pieza/p7');
    expect(await screen.findByText('No se pudo cargar la imagen')).toBeInTheDocument();
    expect(screen.queryByRole('img', { name: pieceImage().alt })).toBeNull();
  });

  it('explains the empty preparation state', async () => {
    server(piece({ status: 'preparing', images: [] }));
    renderCalendario('/calendario/pieza/p7');
    expect(await screen.findByText('La imagen aparece cuando el equipo la prepare')).toBeInTheDocument();
  });
});


it('approves the received text-and-media hash without rebuilding it', async () => {
  vi.setSystemTime(new Date('2026-11-07T15:00:00Z'));
  const api = server({ ...SCHEDULED, status: 'awaiting_approval', action: { id: 'act-8', state: 'proposed', payload_hash: 'frozen-text-and-images' }, images: CAROUSEL_IMAGES }, {
    'POST /api/v1/operador/actions/act-8/approve': { body: {} },
  });
  const user = userEvent.setup();
  renderCalendario('/calendario/pieza/p8');
  const approve = await within(await screen.findByRole('region', { name: 'Aprobación' })).findByRole('button', { name: 'Aprobar' });
  expect(approve).toHaveClass('block'); // the whole width, as Vetar
  await user.click(approve);
  await waitFor(() => expect(api.find('POST', '/api/v1/operador/actions/act-8/approve')[0]?.body).toEqual({ expected_hash: 'frozen-text-and-images', note: '' }));
});

it('says in a toast when the approval failed', async () => {
  vi.setSystemTime(new Date('2026-11-07T15:00:00Z'));
  server({ ...SCHEDULED, status: 'awaiting_approval', action: { id: 'act-8', state: 'proposed', payload_hash: 'h' } }, {
    'POST /api/v1/operador/actions/act-8/approve': { status: 409, body: { detail: 'El texto cambió.' } },
  });
  const user = userEvent.setup();
  renderCalendario('/calendario/pieza/p8');
  await user.click(await screen.findByRole('button', { name: 'Aprobar' }));
  expect(await within(toast()).findByText('No se pudo aprobar. El texto cambió.')).toBeInTheDocument();
});

it('hides the veto after the scheduled time even if the cached action still says approved', async () => {
  server({ ...SCHEDULED, images: [pieceImage()] });
  renderCalendario('/calendario/pieza/p8');
  await screen.findByTestId('piece-images');
  expect(screen.queryByRole('button', { name: 'Vetar' })).toBeNull();
});


it('explains a rejected edit while showing the original that will be published', async () => {
  server({ ...PUBLISHED, images: [pieceImage({ reason: 'Se conserva el original: la edición cambió un rostro', review: { ok: false, reasons: ['La edición cambió un rostro'] } })] });
  renderCalendario('/calendario/pieza/p7');
  expect(await screen.findByText('Se conserva el original: la edición cambió un rostro')).toBeInTheDocument();
  expect(screen.getByRole('img', { name: pieceImage().alt })).toHaveAttribute('src', pieceImage().url);
  expect(screen.getByText('Comprobación no aprobada')).toBeInTheDocument();
  expect(screen.queryByText('Editada con IA')).toBeNull();
  expect(screen.queryByRole('button', { name: 'Ver original' })).toBeNull();
});

it('shows the AI edit the check rejected, with why, next to the original that goes out', async () => {
  const rejected = { url: '/api/v1/editorial/pieces/p7/images/img-1/descartada?v=abc', reasons: ['La edición cambió un rostro'], width: 1080, height: 1350 };
  server({ ...PUBLISHED, images: [pieceImage({ reason: 'Instrucción de Gustavo; edición descartada', review: { ok: false, reasons: ['La edición cambió un rostro'] }, rejected_edit: rejected })] });
  renderCalendario('/calendario/pieza/p7');
  const block = await screen.findByTestId('piece-image-rejected');
  expect(within(block).getByText('Edición con IA descartada')).toBeInTheDocument();
  expect(within(block).getByText('No se publica')).toBeInTheDocument();
  expect(within(block).getByText('Por qué la descartó el verificador:')).toBeInTheDocument();
  expect(within(block).getByText('• La edición cambió un rostro')).toBeInTheDocument();
  expect(within(block).getByRole('img', { name: /^Edición con IA descartada\./ })).toHaveAttribute('src', rejected.url);
  expect(screen.getByText('Se publica tal cual')).toBeInTheDocument();
});

it('keeps a rejected edit from another origin out of the page', async () => {
  const rejected = { url: 'https://elsewhere.example/descartada.png', reasons: ['La edición cambió un rostro'] };
  server({ ...PUBLISHED, images: [pieceImage({ rejected_edit: rejected })] });
  renderCalendario('/calendario/pieza/p7');
  await screen.findByTestId('piece-images');
  expect(screen.queryByTestId('piece-image-rejected')).toBeNull();
});

it('marks a plain crop without AI apart from an AI edit and compares it with the original', async () => {
  const reason = 'Decisión del equipo: adaptar el encuadre para LinkedIn; sale recortada a 1080×1350, centrada y sin IA';
  server({ ...PUBLISHED, images: [pieceImage({ cropped: true, ai_edit: 'auto', width: 1080, height: 1350, mime: 'image/jpeg', reason })] });
  const user = userEvent.setup();
  renderCalendario('/calendario/pieza/p7');
  expect(await screen.findByText(reason)).toBeInTheDocument();
  expect(screen.getAllByText('Recortada, sin IA')[0]).toBeInTheDocument();
  expect(screen.queryByText('Editada con IA')).toBeNull();
  expect(screen.queryByText('Se publica tal cual')).toBeNull();
  await user.click(screen.getByRole('button', { name: 'Ver original' }));
  expect(screen.getByAltText('Original de la foto. People sharing a product demonstration.')).toHaveAttribute('src', '/api/v1/galeria/f1/imagen');
  await user.click(screen.getByRole('button', { name: 'Ver recortada' }));
  expect(screen.getByRole('button', { name: 'Ver original' })).toBeInTheDocument();
});

it('labels the fixed brand card without claiming a dynamic visual verification', async () => {
  server({ ...PUBLISHED, image_kind: 'tarjeta' as const, images: [pieceImage({ kind: 'tarjeta', review: { ok: true, mode: 'fixed_brand_card' } })] });
  renderCalendario('/calendario/pieza/p7');
  expect(await screen.findByText('Plantilla fija de marca; sin revisión visual dinámica.')).toBeInTheDocument();
  expect(screen.queryByText('Comprobación aprobada')).toBeNull();
});

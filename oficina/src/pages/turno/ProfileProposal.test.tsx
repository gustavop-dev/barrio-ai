import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { PROFILE_PROPOSAL } from '../../../../compartido/src/fixtures/perfil';
import { fakeServer, SESSION_OK } from '../../test/fakeServer';
import { stubMedia } from '../../test/media';
import { renderAt } from '../../test/render';
import { ProfileProposal } from './ProfileProposal';

describe('Private profile proposal', () => {
  it('queues only missing visuals and disables repeated clicks while preserving copy', async () => {
    const user = userEvent.setup();
    let proposal = { ...structuredClone(PROFILE_PROPOSAL), can_prepare_assets: true, assets_pending: false };
    const server = fakeServer({
      'GET /api/v1/auth/session': { body: SESSION_OK },
      'GET /api/v1/perfil/profile-qa': () => ({ body: proposal }),
      'POST /api/v1/perfil/profile-qa/decision': () => {
        proposal = { ...proposal, assets_pending: true };
        return { body: proposal };
      },
    });
    renderAt('/perfil', [{ path: '/perfil', element: <ProfileProposal id="profile-qa" /> }]);
    await user.click(screen.getByRole('button', { name: 'Abrir propuesta de perfil' }));
    await user.click(await screen.findByRole('button', { name: 'Generar fotos y banner' }));
    expect(await screen.findByText('Preparando fotos y banner; el texto se conserva.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Generar fotos y banner' })).toBeDisabled();
    expect(server.requests.filter((r) => r.method === 'POST').map((r) => r.body)).toEqual([
      { revision: 1, action: 'prepare_assets' },
    ]);
    expect(proposal.sections).toEqual(PROFILE_PROPOSAL.sections);
  });

  it('shows per-section citations and records applied without claiming checked', async () => {
    const user = userEvent.setup();
    let proposal = structuredClone(PROFILE_PROPOSAL);
    const server = fakeServer({
      'GET /api/v1/auth/session': { body: SESSION_OK },
      'GET /api/v1/perfil/profile-qa': () => ({ body: proposal }),
      'POST /api/v1/perfil/profile-qa/decision': (request) => {
        const data = request.body as { action: string };
        proposal = { ...proposal, revision: proposal.revision + 1, sections: proposal.sections.map((row) => ({ ...row,
          decision: 'accepted' as const, application: data.action === 'applied' ? 'applied' as const : 'pending' as const })) };
        return { body: proposal };
      },
    });
    renderAt('/perfil', [{ path: '/perfil', element: <ProfileProposal id="profile-qa" /> }]);
    await user.click(screen.getByRole('button', { name: 'Abrir propuesta de perfil' }));
    await user.click(await screen.findByText(/Titular · Pendiente de revisar/));
    expect(screen.getByText(/^\[LI-02-V015-K03\]/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Descargar Markdown' })).toHaveAttribute('href', '/api/v1/perfil/profile-qa/documento');
    await user.click(screen.getByRole('button', { name: 'Aceptar propuesta' }));
    await user.click(await screen.findByRole('button', { name: 'Hecho, lo apliqué' }));
    await waitFor(() => expect(screen.getByText(/Titular · Aplicado por ti, pendiente de comprobar/)).toBeInTheDocument());
    expect(screen.queryByText(/^Comprobado$/)).not.toBeInTheDocument();
    expect(server.requests.filter((r) => r.method === 'POST').map((r) => (r.body as { action: string }).action)).toEqual(['accept', 'applied']);
  });
  it('retains a written adjustment when saving fails', async () => {
    const user = userEvent.setup();
    fakeServer({ 'GET /api/v1/auth/session': { body: SESSION_OK }, 'GET /api/v1/perfil/profile-qa': { body: PROFILE_PROPOSAL },
      'POST /api/v1/perfil/profile-qa/decision': { status: 409, body: { detail: 'La propuesta cambió; revisa la versión vigente.' } } });
    renderAt('/perfil', [{ path: '/perfil', element: <ProfileProposal id="profile-qa" /> }]);
    await user.click(screen.getByRole('button', { name: 'Abrir propuesta de perfil' }));
    await user.click(await screen.findByText(/Titular · Pendiente/));
    await user.type(screen.getByLabelText('Nota · Titular'), 'Shorten this headline');
    await user.click(screen.getByRole('button', { name: 'Pedir ajuste' }));
    expect(await screen.findByText('La propuesta cambió; revisa la versión vigente.')).toBeInTheDocument();
    expect(screen.getByLabelText('Nota · Titular')).toHaveValue('Shorten this headline');
  });
  it('shows available copy and downloads separately from pending questions in a partial proposal', async () => {
    const user = userEvent.setup();
    const proposal = structuredClone(PROFILE_PROPOSAL);
    const [first] = proposal.sections;
    if (!first) throw new Error('PROFILE_PROPOSAL needs a section');
    proposal.sections.push({ ...first, id: 'experience', title: 'Experiencia', readiness: 'needs_input',
      copy: '[exact title] — Built useful software.',
      missing: [{ key: 'perfil.experience.title', question: '¿Cuál fue el cargo exacto?', purpose: 'Completar el cargo.' }] });
    const asset = { id: 'asset-a', kind: 'A', width: 800, height: 800, url: '/api/v1/perfil/profile-qa/assets/asset-a', review: { ok: true } } as const;
    proposal.assets = [asset];
    fakeServer({ 'GET /api/v1/auth/session': { body: SESSION_OK }, 'GET /api/v1/perfil/profile-qa': { body: proposal } });
    renderAt('/perfil', [{ path: '/perfil', element: <ProfileProposal id="profile-qa" /> }]);
    await user.click(screen.getByRole('button', { name: 'Abrir propuesta de perfil' }));
    expect(await screen.findByText('Secciones listas: 1 · Assets descargables: 1')).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Preguntas pendientes' })).toHaveTextContent('¿Cuál fue el cargo exacto?');
    await user.click(screen.getByText('Fotos, banner y previews'));
    expect(screen.getByRole('link', { name: 'Descargar Foto A · grises' })).toHaveAttribute('href', asset.url);
    await user.click(screen.getByText(/Experiencia · Copy preparado/));
    expect(screen.getByText('[exact title] — Built useful software.')).toBeInTheDocument();
    expect(screen.getByText('Completa los placeholders con tus datos antes de pegar.')).toBeInTheDocument();
    await user.click(screen.getByText(/Titular · Pendiente de revisar/));
    expect(screen.getByRole('button', { name: 'Aceptar propuesta' })).toBeEnabled();
  });
});

describe('Profile proposal downloads in the installed app', () => {
  const share = vi.fn<(data: ShareData) => Promise<void>>();
  /** The iPhone home-screen app: standalone, and a browser that can share files. */
  function standaloneWithShare() {
    stubMedia(['(display-mode: standalone)']);
    share.mockReset().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'share', { value: share, configurable: true });
    Object.defineProperty(navigator, 'canShare', { value: (data: ShareData) => Boolean(data.files?.length), configurable: true });
  }
  afterEach(() => {
    delete (navigator as { share?: unknown }).share;
    delete (navigator as { canShare?: unknown }).canShare;
  });

  it('shares the Markdown and the photos as files instead of opening them with no way back', async () => {
    standaloneWithShare();
    const user = userEvent.setup();
    const proposal = structuredClone(PROFILE_PROPOSAL);
    proposal.assets = [{ id: 'asset-a', kind: 'A', width: 800, height: 800, url: '/api/v1/perfil/profile-qa/assets/asset-a', review: { ok: true } }] as typeof proposal.assets;
    const server = fakeServer({ 'GET /api/v1/auth/session': { body: SESSION_OK }, 'GET /api/v1/perfil/profile-qa': { body: proposal } });
    server.fetch.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (String(input) === '/api/v1/perfil/profile-qa/assets/asset-a') return new Response('png', { status: 200, headers: { 'Content-Type': 'image/png' } });
      if (String(input) === '/api/v1/perfil/profile-qa') return new Response(JSON.stringify(proposal), { status: 200, headers: { 'Content-Type': 'application/json' } });
      if (String(input).endsWith('/auth/session')) return new Response(JSON.stringify(SESSION_OK), { status: 200, headers: { 'Content-Type': 'application/json' } });
      throw new Error(`unexpected ${String(input)} ${init?.method ?? 'GET'}`);
    });
    renderAt('/perfil', [{ path: '/perfil', element: <ProfileProposal id="profile-qa" /> }]);
    await user.click(screen.getByRole('button', { name: 'Abrir propuesta de perfil' }));

    const markdown = await screen.findByRole('link', { name: 'Descargar Markdown' });
    expect(markdown).toHaveAttribute('href', '/api/v1/perfil/profile-qa/documento');
    await user.click(markdown);
    expect(share).toHaveBeenCalledTimes(1);
    const [document] = share.mock.calls[0]![0].files!;
    expect(document!.name).toBe('perfil-v1.md');
    expect(document!.type).toBe('text/markdown');
    expect(await document!.text()).toBe(proposal.markdown);

    // A photo is fetched ahead, so the share sheet opens in the tap itself.
    await waitFor(() => expect(server.fetch.mock.calls.some(([input]) => String(input) === '/api/v1/perfil/profile-qa/assets/asset-a')).toBe(true));
    await user.click(screen.getByText('Fotos, banner y previews'));
    await new Promise((resolve) => setTimeout(resolve, 20)); // the fetched photo becomes a File
    await user.click(screen.getByRole('link', { name: 'Descargar Foto A · grises' }));
    expect(share).toHaveBeenCalledTimes(2);
    expect(share.mock.calls[1]![0].files![0]!.name).toBe('perfil-A-asset-a.png');
  });

  it('keeps the plain download link in the browser', async () => {
    share.mockReset();
    Object.defineProperty(navigator, 'share', { value: share, configurable: true });
    Object.defineProperty(navigator, 'canShare', { value: () => true, configurable: true });
    const user = userEvent.setup();
    fakeServer({ 'GET /api/v1/auth/session': { body: SESSION_OK }, 'GET /api/v1/perfil/profile-qa': { body: PROFILE_PROPOSAL } });
    renderAt('/perfil', [{ path: '/perfil', element: <ProfileProposal id="profile-qa" /> }]);
    await user.click(screen.getByRole('button', { name: 'Abrir propuesta de perfil' }));
    const markdown = await screen.findByRole('link', { name: 'Descargar Markdown' });
    expect(markdown).toHaveAttribute('download');
    markdown.addEventListener('click', (event) => event.preventDefault()); // jsdom does not download
    await user.click(markdown);
    expect(share).not.toHaveBeenCalled();
  });
});

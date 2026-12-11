import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { PhotoOutput } from '../../api/capturas';
import { fakeServer, SESSION_OK, type Handler, type Reply } from '../../test/fakeServer';
import { renderAt } from '../../test/render';
import { FotosPerfilSection } from './FotosPerfil';

function foto(overrides: Partial<PhotoOutput> = {}): PhotoOutput {
  return {
    id: 'f1',
    url: '/api/v1/galeria/f1/imagen',
    created_at: '2026-11-03T15:00:00Z',
    state: 'sin_usar',
    display_state: 'sin_usar',
    label: 'Sin usar',
    tone: 'muted',
    note: '',
    ai_edit: 'auto',
    used_in: null,
    capture_id: null,
    mime: 'image/jpeg',
    size_bytes: 1000,
    width: null,
    height: null,
    category: 'perfil',
    profile_edit: true,
    profile_role: '',
    ...overrides,
  };
}

// As the server sends them: newest first, whatever the role.
const PHOTOS = [
  foto({ id: 'p0', url: '/api/v1/galeria/p0/imagen' }),
  foto({ id: 'p3', url: '/api/v1/galeria/p3/imagen', profile_role: '03' }),
  foto({ id: 'p1', url: '/api/v1/galeria/p1/imagen', profile_role: '01' }),
  foto({ id: 'p2', url: '/api/v1/galeria/p2/imagen', profile_role: '02' }),
];

const page = (results: PhotoOutput[]) => ({ count: results.length, next: null, previous: null, results });

function server(photos = PHOTOS, extra: Record<string, Handler | Reply> = {}) {
  return fakeServer({
    'GET /api/v1/auth/session': { body: SESSION_OK },
    'GET /api/v1/galeria': { body: page(photos) },
    ...extra,
  });
}

const routes = [{ path: '/ajustes', element: <FotosPerfilSection /> }];

describe('Ajustes · Fotos de perfil', () => {
  it('asks only for the profile photos and shows them by role, with the role on each one', async () => {
    const api = server();
    renderAt('/ajustes', routes);
    const grid = await screen.findByRole('list', { name: 'Fotos de perfil' });
    expect(within(grid).getAllByRole('button').map((tile) => tile.getAttribute('aria-label'))).toEqual([
      '01 · Pose y sonrisa. Foto del 3 nov, sin usar',
      '02 · Cuerpo del banner. Foto del 3 nov, sin usar',
      '03 · Identidad y gafas. Foto del 3 nov, sin usar',
      'Sin asignar. Foto del 3 nov, sin usar',
    ]);
    expect(api.find('GET', '/api/v1/galeria')[0]?.search.get('filtro')).toBe('perfil');
    expect(screen.getByRole('region', { name: 'Fotos de perfil' })).toHaveTextContent('Nunca se usan en posts.');
  });

  it('opens the photo sheet without a category to change, and removes it as «Quitar la foto»', async () => {
    const api = server(PHOTOS, { 'DELETE /api/v1/galeria/p1': { status: 204 } });
    const user = userEvent.setup();
    renderAt('/ajustes', routes);
    await user.click(await screen.findByRole('button', { name: /^01 · Pose y sonrisa/ }));
    const sheet = screen.getByRole('dialog', { name: 'Foto' });
    expect(within(sheet).queryByRole('combobox', { name: /^Categoría$/ })).not.toBeInTheDocument();
    expect(within(sheet).getByRole('combobox', { name: 'Función de referencia' })).toHaveValue('01');
    expect(within(sheet).getByLabelText('Instrucciones para Perfil')).toBeInTheDocument();
    await user.click(within(sheet).getByRole('button', { name: 'Quitar la foto' }));
    const confirm = screen.getByRole('dialog', { name: '¿Quitar esta foto?' });
    await user.click(within(confirm).getByRole('button', { name: 'Quitar la foto' }));
    expect(await screen.findByText('Foto quitada.')).toBeInTheDocument();
    expect(api.find('DELETE', '/api/v1/galeria/p1')).toHaveLength(1);
  });

  it('uploads new photos as Perfil', async () => {
    document.cookie = 'csrftoken=tok';
    const api = server([], { 'POST /api/v1/galeria': { status: 201, body: [foto({ id: 'n1' })] } });
    const user = userEvent.setup();
    renderAt('/ajustes', routes);
    expect(await screen.findByText(/Todavía no hay fotos de perfil/)).toBeInTheDocument();
    await user.upload(screen.getByLabelText('Subir fotos de perfil'), [new File(['a'], 'a.jpg', { type: 'image/jpeg' })]);
    expect(await screen.findByText('Fotos subidas a Perfil.')).toBeInTheDocument();
    const call = api.fetch.mock.calls.find(([input, init]) => String(input) === '/api/v1/galeria' && init?.method === 'POST');
    const form = call![1]!.body as FormData;
    await waitFor(() => expect(form.get('category')).toBe('perfil'));
  });
});

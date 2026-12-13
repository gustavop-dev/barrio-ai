import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { captureKeys } from '../../api/capturas';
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
    expect(within(sheet).getByRole('button', { name: '01 · Pose y sonrisa' })).toHaveAttribute('aria-pressed', 'true');
    expect(within(sheet).getByLabelText('Instrucciones para Perfil')).toBeInTheDocument();
    await user.click(within(sheet).getByRole('button', { name: /^Quitar la foto/ }));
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

  it('sets the permission and the role with chips, as the app, and saves only what changed', async () => {
    const api = server(PHOTOS, { 'PATCH /api/v1/galeria/p0': (request) => ({ body: { ...PHOTOS[0], ...(request.body as object) } }) });
    const user = userEvent.setup();
    renderAt('/ajustes', routes);
    await user.click(await screen.findByRole('button', { name: /^Sin asignar/ }));
    const sheet = within(screen.getByRole('dialog', { name: 'Foto' }));
    expect(sheet.getByText(/Estas fotos no se usan en posts/)).toBeInTheDocument();
    expect(sheet.queryByRole('checkbox')).not.toBeInTheDocument();
    const permission = sheet.getByRole('button', { name: 'Autorizar edición para Perfil' });
    expect(permission).toHaveAttribute('aria-pressed', 'true');
    const roles = within(sheet.getByRole('group', { name: 'Función de referencia' }));
    expect(roles.getAllByRole('button').map((chip) => chip.textContent)).toEqual(['Sin asignar', '01 · Pose y sonrisa', '02 · Cuerpo del banner', '03 · Identidad y gafas']);
    await user.click(permission);
    await user.click(roles.getByRole('button', { name: '02 · Cuerpo del banner' }));
    expect(roles.getByRole('button', { name: '02 · Cuerpo del banner' })).toHaveAttribute('aria-pressed', 'true');
    await user.click(sheet.getByRole('button', { name: 'Guardar' }));
    expect(await screen.findByText('Foto guardada.')).toBeInTheDocument();
    expect(api.find('PATCH', '/api/v1/galeria/p0')[0]?.body).toEqual({ profile_edit: false, profile_role: '02' });
  });

  it('follows a fresher copy of the photo when nothing was touched, and keeps what was typed otherwise', async () => {
    let photos = PHOTOS;
    server(PHOTOS, { 'GET /api/v1/galeria': () => ({ body: page(photos) }) });
    const user = userEvent.setup();
    const { client } = renderAt('/ajustes', routes);
    await user.click(await screen.findByRole('button', { name: /^01 · Pose y sonrisa/ }));
    const sheet = within(screen.getByRole('dialog', { name: 'Foto' }));
    expect(sheet.getByLabelText('Instrucciones para Perfil')).toHaveValue('');

    photos = PHOTOS.map((photo) => (photo.id === 'p1' ? { ...photo, note: 'Sonrisa amplia' } : photo));
    await act(() => client.invalidateQueries({ queryKey: captureKeys.galeriaAll }));
    await waitFor(() => expect(sheet.getByLabelText('Instrucciones para Perfil')).toHaveValue('Sonrisa amplia'));

    await user.type(sheet.getByLabelText('Instrucciones para Perfil'), ' y gafas');
    photos = PHOTOS.map((photo) => (photo.id === 'p1' ? { ...photo, note: 'Otra cosa', profile_role: '01' as const } : photo));
    await act(() => client.invalidateQueries({ queryKey: captureKeys.galeriaAll }));
    await waitFor(() => expect(screen.getAllByRole('button', { name: /^01 · Pose y sonrisa/ }).length).toBeGreaterThan(0));
    expect(sheet.getByLabelText('Instrucciones para Perfil')).toHaveValue('Sonrisa amplia y gafas');
  });

  it('shows the upload under way, says why a 413 failed, retries only what is left and can drop it', async () => {
    document.cookie = 'csrftoken=tok';
    let calls = 0;
    let release: () => void = () => {};
    const api = server([], {
      'POST /api/v1/galeria': async () => {
        calls += 1;
        if (calls === 1) {
          await new Promise<void>((resolve) => {
            release = resolve;
          });
          return { status: 201, body: [foto({ id: 'n1' })] };
        }
        if (calls === 2) return { status: 413, body: { detail: 'Request Entity Too Large' } };
        return { status: 201, body: [foto({ id: 'n2' })] };
      },
    });
    const user = userEvent.setup();
    renderAt('/ajustes', routes);
    await screen.findByText(/Todavía no hay fotos de perfil/);
    const files = Array.from({ length: 12 }, (_, i) => new File(['a'], `f${i + 1}.jpg`, { type: 'image/jpeg' }));
    await user.upload(screen.getByLabelText('Subir fotos de perfil'), files);

    // The first ten are on their way.
    expect(await screen.findByText('Subiendo 10 de 12 fotos…')).toBeInTheDocument();
    const bar = screen.getByRole('progressbar', { name: 'Subida de fotos' });
    expect(bar).toHaveAttribute('aria-valuenow', '0');
    expect(bar).toHaveAttribute('aria-valuemax', '12');
    const thumbs = within(screen.getByRole('list', { name: 'Fotos de la subida' }));
    expect(thumbs.getAllByRole('listitem')).toHaveLength(12);
    expect(thumbs.getByRole('listitem', { name: 'Foto 1, subiendo' })).toBeInTheDocument();
    expect(thumbs.getByRole('listitem', { name: 'Foto 11, en espera' })).toBeInTheDocument();
    expect(screen.getByLabelText('Subiendo…')).toBeDisabled();
    act(() => release());

    // The last two fail with a 413: said plainly, the first ten are kept.
    expect(await screen.findByText('Hay fotos demasiado grandes')).toBeInTheDocument();
    expect(screen.getByText('Cada foto puede pesar hasta 10 MB. Descarta las que faltan o elige fotos más livianas.')).toBeInTheDocument();
    expect(screen.getByText('10 de 12 fotos subidas')).toBeInTheDocument();
    expect(thumbs.getByRole('listitem', { name: 'Foto 10, subida' })).toBeInTheDocument();
    expect(thumbs.getByRole('listitem', { name: 'Foto 11, en espera' })).toBeInTheDocument();

    // «Reintentar» sends only the two that did not get in.
    await user.click(screen.getByRole('button', { name: 'Reintentar' }));
    expect(await screen.findByText('Fotos subidas a Perfil.')).toBeInTheDocument();
    const posts = api.fetch.mock.calls.filter(([input, init]) => String(input) === '/api/v1/galeria' && init?.method === 'POST');
    expect(posts.map(([, init]) => (init!.body as FormData).getAll('fotos').map((f) => (f as File).name))).toEqual([
      ['f1.jpg', 'f2.jpg', 'f3.jpg', 'f4.jpg', 'f5.jpg', 'f6.jpg', 'f7.jpg', 'f8.jpg', 'f9.jpg', 'f10.jpg'],
      ['f11.jpg', 'f12.jpg'],
      ['f11.jpg', 'f12.jpg'],
    ]);
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument();
  });

  it('drops what is left of a failed upload', async () => {
    document.cookie = 'csrftoken=tok';
    server([], { 'POST /api/v1/galeria': { status: 500, body: { detail: 'Error del servidor' } } });
    const user = userEvent.setup();
    renderAt('/ajustes', routes);
    await screen.findByText(/Todavía no hay fotos de perfil/);
    await user.upload(screen.getByLabelText('Subir fotos de perfil'), [new File(['a'], 'a.jpg', { type: 'image/jpeg' })]);
    expect(await screen.findByText('No se pudieron subir todas las fotos')).toBeInTheDocument();
    expect(screen.getByText('0 de 1 foto subida')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Descartar las que faltan' }));
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument();
    expect(screen.queryByText('No se pudieron subir todas las fotos')).not.toBeInTheDocument();
  });

  describe('full-screen viewer', () => {
    afterEach(() => {
      vi.useRealTimers();
    });

    const stage = () => screen.getByRole('group', { name: /Foto \d de 4$/ });

    it('opens from the sheet on its photo, moves with the arrows and the buttons, and the sheet follows on close', async () => {
      server();
      const user = userEvent.setup();
      renderAt('/ajustes', routes);
      await user.click(await screen.findByRole('button', { name: /^01 · Pose y sonrisa/ }));
      const image = within(screen.getByRole('dialog', { name: 'Foto' })).getByRole('button', { name: /Ver a pantalla completa$/ });
      await user.click(image);
      const viewer = screen.getByRole('dialog', { name: 'Foto a pantalla completa' });
      expect(viewer).toHaveAttribute('aria-modal', 'true');
      expect(within(viewer).getByText('1 de 4')).toBeInTheDocument();
      expect(within(viewer).getByRole('button', { name: 'Cerrar' })).toHaveFocus();
      expect(within(viewer).getByRole('button', { name: 'Foto anterior' })).toBeDisabled();
      expect(within(viewer).getByText('Sin usar')).toBeInTheDocument();
      // The page behind holds still.
      expect(document.body.style.overflow).toBe('hidden');

      await user.keyboard('{ArrowRight}');
      await waitFor(() => expect(within(viewer).getByText('2 de 4')).toBeInTheDocument());
      await user.click(within(viewer).getByRole('button', { name: 'Foto siguiente' }));
      await waitFor(() => expect(within(viewer).getByText('3 de 4')).toBeInTheDocument());
      await user.click(within(viewer).getByRole('button', { name: 'Foto anterior' }));
      await waitFor(() => expect(within(viewer).getByText('2 de 4')).toBeInTheDocument());

      // Esc closes the viewer only; the sheet now shows the photo that was on screen (nothing was typed).
      await user.keyboard('{Escape}');
      expect(screen.queryByRole('dialog', { name: 'Foto a pantalla completa' })).not.toBeInTheDocument();
      const sheet = within(screen.getByRole('dialog', { name: 'Foto' }));
      expect(sheet.getByRole('button', { name: '02 · Cuerpo del banner' })).toHaveAttribute('aria-pressed', 'true');
    });

    it('keeps the open photo when it has unsaved changes', async () => {
      server();
      const user = userEvent.setup();
      renderAt('/ajustes', routes);
      await user.click(await screen.findByRole('button', { name: /^01 · Pose y sonrisa/ }));
      const sheet = within(screen.getByRole('dialog', { name: 'Foto' }));
      await user.type(sheet.getByLabelText('Instrucciones para Perfil'), 'Más luz');
      await user.click(sheet.getByRole('button', { name: /Ver a pantalla completa$/ }));
      await user.keyboard('{ArrowRight}');
      await waitFor(() => expect(screen.getByText('2 de 4')).toBeInTheDocument());
      await user.click(within(screen.getByRole('dialog', { name: 'Foto a pantalla completa' })).getByRole('button', { name: 'Cerrar' }));
      expect(sheet.getByLabelText('Instrucciones para Perfil')).toHaveValue('Más luz');
      expect(sheet.getByRole('button', { name: '01 · Pose y sonrisa' })).toHaveAttribute('aria-pressed', 'true');
      // Focus is back where it was: the sheet's image.
      expect(sheet.getByRole('button', { name: /Ver a pantalla completa$/ })).toHaveFocus();
    });

    it('swipes to the next photo, ignores a swipe from the left edge, and closes with a drag down', async () => {
      server();
      const user = userEvent.setup();
      renderAt('/ajustes', routes);
      await user.click(await screen.findByRole('button', { name: /^01 · Pose y sonrisa/ }));
      await user.click(within(screen.getByRole('dialog', { name: 'Foto' })).getByRole('button', { name: /Ver a pantalla completa$/ }));
      const swipe = (from: [number, number], to: [number, number], id: number) => {
        fireEvent.pointerDown(stage(), { pointerId: id, pointerType: 'touch', clientX: from[0], clientY: from[1], button: 0 });
        for (let i = 1; i <= 4; i += 1) {
          fireEvent.pointerMove(stage(), { pointerId: id, pointerType: 'touch', clientX: from[0] + ((to[0] - from[0]) * i) / 4, clientY: from[1] + ((to[1] - from[1]) * i) / 4 });
        }
        fireEvent.pointerUp(stage(), { pointerId: id, pointerType: 'touch', clientX: to[0], clientY: to[1] });
      };
      // From the left edge: iOS's back, not a swipe here.
      swipe([10, 300], [600, 300], 1);
      await new Promise((resolve) => setTimeout(resolve, 300));
      expect(screen.getByText('1 de 4')).toBeInTheDocument();
      swipe([800, 300], [200, 300], 2);
      await waitFor(() => expect(screen.getByText('2 de 4')).toBeInTheDocument());
      // A short, slow drag down comes back (a fast flick would close, as in the app); a long one closes.
      fireEvent.pointerDown(stage(), { pointerId: 3, pointerType: 'touch', clientX: 400, clientY: 300, button: 0 });
      for (let i = 1; i <= 4; i += 1) {
        await new Promise((resolve) => setTimeout(resolve, 30));
        fireEvent.pointerMove(stage(), { pointerId: 3, pointerType: 'touch', clientX: 400, clientY: 300 + 15 * i });
      }
      fireEvent.pointerUp(stage(), { pointerId: 3, pointerType: 'touch', clientX: 400, clientY: 360 });
      expect(screen.getByRole('dialog', { name: 'Foto a pantalla completa' })).toBeInTheDocument();
      swipe([400, 300], [400, 600], 4);
      expect(screen.queryByRole('dialog', { name: 'Foto a pantalla completa' })).not.toBeInTheDocument();
      expect(screen.getByRole('dialog', { name: 'Foto' })).toBeInTheDocument();
    });

    it('zooms with a double tap and pans the zoomed photo instead of turning the page', async () => {
      server();
      const user = userEvent.setup();
      renderAt('/ajustes', routes);
      await user.click(await screen.findByRole('button', { name: /^01 · Pose y sonrisa/ }));
      await user.click(within(screen.getByRole('dialog', { name: 'Foto' })).getByRole('button', { name: /Ver a pantalla completa$/ }));
      const viewer = screen.getByRole('dialog', { name: 'Foto a pantalla completa' });
      const tap = (id: number) => {
        fireEvent.pointerDown(stage(), { pointerId: id, pointerType: 'touch', clientX: 400, clientY: 300, button: 0 });
        fireEvent.pointerUp(stage(), { pointerId: id, pointerType: 'touch', clientX: 400, clientY: 300 });
      };
      tap(1);
      tap(2);
      expect(viewer).toHaveClass('zoomed');
      const img = viewer.querySelector<HTMLImageElement>('img[alt^="Foto del"]')!;
      expect(img.style.transform).toContain('scale(2.5)');
      fireEvent.pointerDown(stage(), { pointerId: 3, pointerType: 'touch', clientX: 800, clientY: 300, button: 0 });
      fireEvent.pointerMove(stage(), { pointerId: 3, pointerType: 'touch', clientX: 500, clientY: 300 });
      fireEvent.pointerUp(stage(), { pointerId: 3, pointerType: 'touch', clientX: 500, clientY: 300 });
      await new Promise((resolve) => setTimeout(resolve, 300));
      expect(within(viewer).getByText('1 de 4')).toBeInTheDocument();
      tap(4);
      tap(5);
      expect(viewer).not.toHaveClass('zoomed');
    });

    it('zooms with a pinch up to its limit, and a pinch back out leaves the photo fitted', async () => {
      server();
      const user = userEvent.setup();
      renderAt('/ajustes', routes);
      await user.click(await screen.findByRole('button', { name: /^01 · Pose y sonrisa/ }));
      await user.click(within(screen.getByRole('dialog', { name: 'Foto' })).getByRole('button', { name: /Ver a pantalla completa$/ }));
      const viewer = screen.getByRole('dialog', { name: 'Foto a pantalla completa' });
      const img = viewer.querySelector<HTMLImageElement>('img[alt^="Foto del"]')!;
      const at = (id: number, x: number) => ({ pointerId: id, pointerType: 'touch', clientX: x, clientY: 300, button: 0 });
      const pinch = (from: number, to: number) => {
        fireEvent.pointerDown(stage(), at(1, 400 - from / 2));
        fireEvent.pointerDown(stage(), at(2, 400 + from / 2));
        fireEvent.pointerMove(stage(), at(1, 400 - to / 2));
        fireEvent.pointerMove(stage(), at(2, 400 + to / 2));
      };
      const lift = () => {
        fireEvent.pointerUp(stage(), at(1, 0));
        fireEvent.pointerUp(stage(), at(2, 0));
      };
      pinch(100, 200);
      expect(img.style.transform).toContain('scale(2)');
      lift();
      expect(viewer).toHaveClass('zoomed');
      // Never past four times; two fingers never turn the page nor close the viewer.
      pinch(100, 1000);
      expect(img.style.transform).toContain('scale(4)');
      lift();
      pinch(400, 50);
      lift();
      expect(viewer).not.toHaveClass('zoomed');
      expect(img.style.transform).toBe('');
      expect(within(viewer).getByText('1 de 4')).toBeInTheDocument();
    });
  });
});

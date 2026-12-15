import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { setTransport } from '../../../compartido/src/api/client';
import { webTransport } from '../api/client';
import { createMockTransport } from '../api/mock';
import { createQueryClient } from '../api/queryClient';
import { App } from '../App';
import { installFakeMedia, removeFakeMedia } from '../capture/fakeMedia';
import { resetMicStateForTests } from '../capture/recorder';
let mock: ReturnType<typeof createMockTransport>;
const clients: ReturnType<typeof createQueryClient>[] = [];
function open(path = '/') {
  const client = createQueryClient();
  client.setDefaultOptions({ queries: { retry: false, networkMode: 'always' }, mutations: { retry: false } });
  clients.push(client);
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App queryClient={client} demo />
    </MemoryRouter>,
  );
}
beforeEach(() => {
  localStorage.clear();
  mock = createMockTransport();
  setTransport(mock.transport);
  resetMicStateForTests();
});
afterEach(() => {
  clients.splice(0).forEach((c) => c.clear());
  setTransport(webTransport);
  removeFakeMedia();
});
describe('pantallas con el transporte simulado', () => {
  it('Inicio muestra contadores, preguntas, aprobaciones y próxima entrevista', async () => {
    open();
    expect(await screen.findByRole('heading', { name: 'Inicio' })).toBeVisible();
    expect(await screen.findByText('Ofertas nuevas')).toBeVisible();
    expect(await screen.findByText('El equipo te pregunta')).toBeVisible();
    expect(screen.getByText('Listas para tu visto bueno')).toBeVisible();
    expect(await screen.findByText('Primera conversación')).toBeVisible();
    expect(within(screen.getByRole('navigation')).getAllByRole('link')).toHaveLength(6);
  });
  it('Ofertas agrupa niveles, muestra motivos y permite guardar, marcar y filtrar', async () => {
    const user = userEvent.setup();
    open('/ofertas');
    await screen.findByRole('heading', { name: 'Ideal' });
    for (const name of ['Paso arriba', 'Complemento', 'Por clasificar'])
      expect(screen.getByRole('heading', { name })).toBeVisible();
    const card = screen.getByRole('heading', { name: 'Diseñador de producto' }).closest('article')!;
    expect(within(card).getByText('Experiencia en producto alineada con el rol.')).toBeVisible();
    await user.click(within(card).getByRole('button', { name: 'Guardar' }));
    expect(await within(card).findByText('Oferta guardada.')).toBeVisible();
    await user.click(within(card).getByRole('button', { name: 'Marcar postulada' }));
    expect(await within(card).findByText('Marcada como postulada.')).toBeVisible();
    await user.selectOptions(screen.getByLabelText('Elegibilidad'), 'dudosa');
    expect(await screen.findByRole('heading', { name: 'Líder de diseño' })).toBeVisible();
    await waitFor(() =>
      expect(screen.queryByRole('heading', { name: 'Diseñador de producto' })).not.toBeInTheDocument(),
    );
    expect(screen.getByText('Sin salario')).toBeVisible();
    await user.selectOptions(screen.getByLabelText('Estado'), 'descartada');
    expect(await screen.findByText(/No hay ofertas con estos filtros/)).toBeVisible();
  });
  it('permite descartar una oferta', async () => {
    const user = userEvent.setup();
    open('/ofertas');
    const card = (await screen.findByRole('heading', { name: 'Líder de diseño' })).closest('article')!;
    await user.click(within(card).getByRole('button', { name: 'Descartar' }));
    expect(await within(card).findByText('Oferta descartada.')).toBeVisible();
  });
  it('filtra postulaciones y abre el detalle con fuente, certeza, currículum y aprobación', async () => {
    const user = userEvent.setup();
    open('/postulaciones');
    await screen.findByRole('heading', { name: 'Por aprobar' });
    await user.selectOptions(screen.getByLabelText('Estado'), 'lista');
    await user.click(screen.getByRole('link', { name: /Diseñador de producto/ }));
    expect(await screen.findByText('Tres años diseñando productos digitales.')).toBeVisible();
    expect(screen.getByText('Perfil de ejemplo, confirmado por el miembro')).toBeVisible();
    expect(screen.getByText('alta')).toBeVisible();
    expect(screen.getByRole('link', { name: /Perfil de ejemplo.pdf/ })).toHaveAttribute(
      'href',
      expect.stringContaining('/demo/curriculum.pdf'),
    );
    await user.click(screen.getByRole('button', { name: 'Aprobar' }));
    expect(await screen.findByText(/Aprobación registrada/)).toBeVisible();
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Aprobar' })).not.toBeInTheDocument());
    expect(mock.data.postulaciones[0]?.estado).toBe('preparando');
  });
  it('permite descartar una postulación lista y retira las acciones', async () => {
    const user = userEvent.setup();
    open('/postulaciones/p-lista');
    await user.click(await screen.findByRole('button', { name: 'Descartar postulación' }));
    expect(await screen.findByText('Postulación descartada.')).toBeVisible();
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Aprobar' })).not.toBeInTheDocument());
  });
  it('un conflicto de aprobación muestra el error y actualiza el estado real', async () => {
    const user = userEvent.setup();
    open('/postulaciones/p-lista');
    await screen.findByRole('button', { name: 'Aprobar' });
    mock.data.postulaciones[0]!.estado = 'enviada';
    await user.click(screen.getByRole('button', { name: 'Aprobar' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('ya cambió');
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Aprobar' })).not.toBeInTheDocument());
  });
  it('Preguntas conserva texto al fallar y permite responder por Tu turno', async () => {
    const user = userEvent.setup();
    open('/preguntas');
    const field = await screen.findByLabelText('Tu respuesta');
    expect(screen.getByRole('button', { name: 'Enviar respuesta' })).toBeDisabled();
    await user.type(field, 'Respuesta conservada');
    mock.faults.set('/api/v1/preguntas/q-equipo/responder', 500);
    await user.click(screen.getByRole('button', { name: 'Enviar respuesta' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo completar');
    expect(screen.getByLabelText('Tu respuesta')).toHaveValue('Respuesta conservada');
    expect(mock.calls.filter((c) => c.path.includes('/responder'))).toHaveLength(1);
    mock.faults.clear();
    await user.click(screen.getByRole('button', { name: 'Enviar respuesta' }));
    expect(await screen.findByText(/No tienes preguntas pendientes/)).toBeVisible();
  });
  it('graba, revisa y envía voz con el grabador de oficina y contexto de pregunta', async () => {
    const user = userEvent.setup();
    const { track } = installFakeMedia();
    open('/preguntas');
    await user.click(await screen.findByRole('button', { name: 'Responder con voz' }));
    await user.click(screen.getByRole('button', { name: 'Empezar grabación' }));
    const stop = await screen.findByRole('button', { name: 'Detener grabación' });
    await waitFor(() => expect(stop).toBeEnabled());
    await user.click(stop);
    expect(await screen.findByRole('button', { name: 'Escuchar audio' })).toBeVisible();
    expect(mock.calls.filter((c) => c.path === '/api/v1/capturas')).toHaveLength(0);
    await user.click(screen.getByRole('button', { name: 'Enviar audio' }));
    await waitFor(() => expect(mock.calls.filter((c) => c.path === '/api/v1/capturas')).toHaveLength(1));
    expect(track.stop).toHaveBeenCalled();
    expect(await screen.findByText(/No tienes preguntas pendientes/)).toBeVisible();
  });
  it('un micrófono denegado permite volver al texto', async () => {
    const user = userEvent.setup();
    installFakeMedia({ deny: true });
    open('/preguntas');
    await user.click(await screen.findByRole('button', { name: 'Responder con voz' }));
    await user.click(screen.getByRole('button', { name: 'Empezar grabación' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('micrófono está bloqueado');
    await user.click(screen.getByRole('button', { name: 'Cancelar audio' }));
    expect(screen.getByLabelText('Tu respuesta')).toBeVisible();
  });
  it('Entrevistas añade la fecha local convertida a ISO y datos del encuentro', async () => {
    const user = userEvent.setup();
    open('/entrevistas');
    await user.click(await screen.findByRole('button', { name: 'Añadir entrevista' }));
    await screen.findByRole('option', { name: /Diseñador de producto/ });
    await user.selectOptions(screen.getByLabelText('Postulación'), 'p-lista');
    await user.type(screen.getByLabelText('Fecha y hora'), '2027-01-20T10:30');
    await user.type(screen.getByLabelText('Etapa'), 'Conversación técnica');
    await user.type(screen.getByLabelText('Con quién'), 'Equipo ficticio');
    await user.type(screen.getByLabelText('Notas'), 'Llevar portfolio');
    await user.click(screen.getByRole('button', { name: 'Guardar entrevista' }));
    expect(await screen.findByText('Entrevista guardada.')).toBeVisible();
    expect(await screen.findByRole('heading', { name: 'Conversación técnica' })).toBeVisible();
    expect(mock.data.entrevistas.at(-1)?.cuando).toBe(new Date('2027-01-20T10:30').toISOString());
  });
  it('Currículums lista, valida peso y sube archivos', async () => {
    const user = userEvent.setup();
    open('/curriculums');
    await screen.findByRole('heading', { name: 'Perfil de ejemplo.pdf' });
    const file = new File(['Contenido ficticio'], 'Nuevo perfil.docx', {
      type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    });
    await user.upload(screen.getByLabelText('Archivo PDF, DOC o DOCX'), file);
    await user.click(screen.getByRole('button', { name: 'Subir currículum' }));
    expect(await screen.findByText('Currículum guardado.')).toBeVisible();
    expect(await screen.findByRole('heading', { name: 'Nuevo perfil.docx' })).toBeVisible();
    await user.upload(
      screen.getByLabelText('Archivo PDF, DOC o DOCX'),
      new File([new Uint8Array(2 * 1024 * 1024)], 'grande.pdf', { type: 'application/pdf' }),
    );
    await user.click(screen.getByRole('button', { name: 'Subir currículum' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('menos de 2 MB');
  });
  it('muestra errores de lectura recuperables y estados vacíos', async () => {
    const user = userEvent.setup();
    mock.faults.set('/api/v1/empleo/ofertas', 503);
    open('/ofertas');
    expect(await screen.findByRole('alert')).toBeVisible();
    mock.faults.clear();
    mock.data.ofertas.splice(0);
    await user.click(screen.getByRole('button', { name: 'Reintentar' }));
    expect(await screen.findByText(/No hay ofertas con estos filtros/)).toBeVisible();
  });
  it('el login restaura el destino solicitado y salir limpia la sesión', async () => {
    const user = userEvent.setup();
    mock = createMockTransport({ authenticated: false });
    setTransport(mock.transport);
    open('/curriculums');
    await user.type(await screen.findByLabelText('Usuario'), 'miembro-demo');
    await user.type(screen.getByLabelText('Contraseña'), 'clave-ficticia');
    await user.click(screen.getByRole('button', { name: 'Entrar' }));
    expect(await screen.findByRole('heading', { name: 'Currículums' })).toBeVisible();
    expect(localStorage.getItem('empleo.sesion.abierta')).toBe('1');
    await user.click(screen.getByRole('button', { name: 'Salir' }));
    expect(await screen.findByRole('button', { name: 'Entrar' })).toBeVisible();
    expect(localStorage.getItem('empleo.sesion.abierta')).toBeNull();
  });
  it('una respuesta 401 elimina datos y abre el login', async () => {
    mock.faults.set('/api/v1/empleo/ofertas', 401);
    open('/ofertas');
    expect(await screen.findByRole('button', { name: 'Entrar' })).toBeVisible();
    expect(screen.queryByRole('heading', { name: 'Diseñador de producto' })).not.toBeInTheDocument();
  });
  it('la navegación es accesible y la apariencia se recuerda', async () => {
    const user = userEvent.setup();
    open();
    await screen.findByRole('heading', { name: 'Inicio' });
    await user.selectOptions(screen.getByLabelText('Apariencia'), 'dark');
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(localStorage.getItem('empleo.theme')).toBe('dark');
    await user.click(within(screen.getByRole('navigation')).getByRole('link', { name: 'Preguntas' }));
    expect(await screen.findByRole('heading', { name: 'Preguntas' })).toBeVisible();
  });
});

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
  it('Inicio pone primero lo que espera por ti, con los contadores y la próxima entrevista', async () => {
    open();
    expect(await screen.findByRole('heading', { name: 'Inicio' })).toBeVisible();
    const turno = (await screen.findByRole('heading', { name: 'Tu turno' })).closest('section')!;
    expect(within(turno).getByRole('link', { name: /El equipo te pregunta/ })).toHaveAttribute('href', '/preguntas');
    expect(within(turno).getByRole('link', { name: /Lista para tu visto bueno/ })).toHaveAttribute(
      'href',
      '/postulaciones?estado=lista',
    );
    expect(screen.queryByText('Estás al día')).not.toBeInTheDocument();
    expect(turno.compareDocumentPosition(screen.getByText('Ofertas nuevas'))).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(await screen.findByText('Primera conversación')).toBeVisible();
    expect(within(screen.getByRole('navigation')).getAllByRole('link')).toHaveLength(6);
  });
  it('Inicio sin pendientes dice que estás al día', async () => {
    mock.data.preguntas.length = 0;
    mock.data.postulaciones[0]!.aprobada_en = '2026-12-15T10:00:00Z';
    open();
    expect(await screen.findByText('Estás al día')).toBeVisible();
    expect(screen.queryByRole('heading', { name: 'Tu turno' })).not.toBeInTheDocument();
  });
  it('Ofertas agrupa por elegibilidad, pone los motivos en palabras y pliega lo que no pide atención', async () => {
    const user = userEvent.setup();
    open('/ofertas');
    await screen.findByRole('heading', { name: 'Puedes postular' });
    expect(screen.getByRole('heading', { name: 'Por revisar' })).toBeVisible();
    for (const name of ['No aptas', 'El equipo aún no las lee'])
      expect(screen.getByRole('heading', { name }).closest('details')).not.toHaveAttribute('open');
    const card = screen.getByRole('heading', { name: 'Diseñador de producto' }).closest('article')!;
    expect(within(card).getByText('Abierta a Latinoamérica · Paga tu ideal o más')).toBeVisible();
    expect(within(card).getByText(/30K USD\/año - 60K USD\/año/)).toBeVisible();
    expect(within(card).getByText('Nueva')).toBeVisible();
    await user.click(within(card).getByRole('button', { name: 'Guardar' }));
    expect(await screen.findByText('«Diseñador de producto» quedó guardada.')).toBeVisible();
    expect(await within(card).findByRole('button', { name: 'Guardada' })).toBeDisabled();
    const externa = screen.getByRole('heading', { name: 'Líder de diseño' }).closest('article')!;
    expect(within(externa).getByRole('link', { name: /Postular en el sitio de la empresa/ })).toHaveAttribute(
      'href',
      'https://example.com/empleo/lider-de-diseno',
    );
    expect(within(externa).getByText(/No publica salario/)).toBeVisible();
    await user.selectOptions(screen.getByLabelText('Elegibilidad'), 'dudosa');
    await waitFor(() =>
      expect(screen.queryByRole('heading', { name: 'Diseñador de producto' })).not.toBeInTheDocument(),
    );
    expect(screen.getByRole('heading', { name: 'Líder de diseño' })).toBeVisible();
    await user.selectOptions(screen.getByLabelText('Estado'), 'descartada');
    expect(await screen.findByText(/No hay ofertas con estos filtros/)).toBeVisible();
  });
  it('registrar que ya te postulaste pide confirmación y crea la postulación enviada', async () => {
    const user = userEvent.setup();
    open('/ofertas');
    const card = (await screen.findByRole('heading', { name: 'Diseño UX · medio tiempo' })).closest('article')!;
    await user.click(within(card).getByRole('button', { name: 'Ya me postulé por mi cuenta' }));
    expect(mock.calls.filter((c) => c.request.method === 'POST')).toHaveLength(0);
    expect(within(card).getByText(/No se puede deshacer/)).toBeVisible();
    await user.click(within(card).getByRole('button', { name: 'Volver' }));
    expect(mock.calls.filter((c) => c.request.method === 'POST')).toHaveLength(0);
    await user.click(within(card).getByRole('button', { name: 'Ya me postulé por mi cuenta' }));
    await user.click(within(card).getByRole('button', { name: 'Sí, ya me postulé' }));
    expect(await screen.findByText(/quedó registrada como postulada/)).toBeVisible();
    expect(mock.data.ofertas[2]?.estado).toBe('postulada');
  });
  it('descartar una oferta con filtro activo avisa y deja recuperarla', async () => {
    const user = userEvent.setup();
    open('/ofertas');
    await screen.findByRole('heading', { name: 'Líder de diseño' });
    await user.selectOptions(screen.getByLabelText('Estado'), 'nueva');
    const card = (await screen.findByRole('heading', { name: 'Líder de diseño' })).closest('article')!;
    await user.click(within(card).getByRole('button', { name: 'Descartar' }));
    expect(await screen.findByText('«Líder de diseño» quedó descartada.')).toBeVisible();
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Líder de diseño' })).not.toBeInTheDocument());
    await user.click(screen.getByRole('button', { name: 'Recuperarla como guardada' }));
    expect(await screen.findByText('«Líder de diseño» quedó guardada.')).toBeVisible();
    expect(mock.data.ofertas[1]?.estado).toBe('guardada');
  });
  it('Postulaciones pone primero lo que pide tu acción y abre el detalle con sus respuestas en palabras', async () => {
    const user = userEvent.setup();
    open('/postulaciones');
    await screen.findByRole('heading', { name: 'Por aprobar' });
    expect(screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)).toEqual([
      'Por aprobar',
      'Te necesita',
      'Entrevista',
    ]);
    await user.selectOptions(screen.getByLabelText('Estado'), 'lista');
    await user.click(screen.getByRole('link', { name: /Diseñador de producto/ }));
    expect(await screen.findByRole('heading', { name: '¿Cuántos años de experiencia tienes en producto?' })).toBeVisible();
    expect(screen.getByText('Dato que confirmaste')).toBeVisible();
    expect(screen.getByText('Regla fija del equipo')).toBeVisible();
    expect(screen.getAllByText('Alta')).toHaveLength(2);
    expect(screen.getByText('No')).toBeVisible();
    expect(screen.getByRole('link', { name: /Perfil de ejemplo/ })).toHaveAttribute(
      'href',
      expect.stringContaining('/demo/curriculum.pdf'),
    );
  });
  it('aprobar pide confirmación diciendo a quién, por dónde y con qué currículum; luego queda aprobada', async () => {
    const user = userEvent.setup();
    open('/postulaciones/p-lista');
    await user.click(await screen.findByRole('button', { name: 'Aprobar el envío' }));
    expect(mock.calls.filter((c) => c.request.method === 'POST')).toHaveLength(0);
    expect(
      screen.getByText(
        /enviar esta postulación en tu nombre a Estudio Horizonte \(ejemplo\) por LinkedIn, con el currículum «Perfil de ejemplo»/,
      ),
    ).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Volver' }));
    expect(mock.calls.filter((c) => c.request.method === 'POST')).toHaveLength(0);
    await user.click(screen.getByRole('button', { name: 'Aprobar el envío' }));
    await user.click(screen.getByRole('button', { name: 'Sí, aprobar el envío' }));
    expect(await screen.findByText(/Visto bueno registrado/)).toBeVisible();
    expect(await screen.findByRole('heading', { name: 'Ya diste tu visto bueno' })).toBeVisible();
    expect(screen.getByText('Aprobada · por enviar')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Aprobar el envío' })).not.toBeInTheDocument();
    expect(mock.data.postulaciones[0]).toMatchObject({ estado: 'lista' });
    expect(mock.data.postulaciones[0]?.aprobada_en).not.toBeNull();
  });
  it('descartar una postulación también pide confirmación y retira las acciones', async () => {
    const user = userEvent.setup();
    open('/postulaciones/p-lista');
    await user.click(await screen.findByRole('button', { name: 'Descartar postulación' }));
    expect(mock.calls.filter((c) => c.request.method === 'POST')).toHaveLength(0);
    await user.click(screen.getByRole('button', { name: 'Sí, descartar' }));
    expect(await screen.findByText('Postulación descartada.')).toBeVisible();
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Aprobar el envío' })).not.toBeInTheDocument());
    expect(mock.data.postulaciones[0]?.estado).toBe('descartada');
  });
  it('un conflicto de aprobación muestra el error y actualiza el estado real', async () => {
    const user = userEvent.setup();
    open('/postulaciones/p-lista');
    await user.click(await screen.findByRole('button', { name: 'Aprobar el envío' }));
    Object.assign(mock.data.postulaciones[0]!, { estado: 'enviada', enviada_en: '2026-12-15T10:00:00Z' });
    await user.click(screen.getByRole('button', { name: 'Sí, aprobar el envío' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('ya cambió');
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Aprobar el envío' })).not.toBeInTheDocument());
  });
  it('una postulación que no existe lo dice sin ofrecer reintentar', async () => {
    open('/postulaciones/no-existe');
    expect(await screen.findByText('No encontramos esta postulación.')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Reintentar' })).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: '← Postulaciones' })).toBeVisible();
  });
  it('la postulación que te necesita dice por qué y cuántas preguntas faltan', async () => {
    open('/postulaciones/p-pregunta');
    expect(await screen.findByText('Faltan tus respuestas. Hay 1 pregunta pendiente.')).toBeVisible();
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
    expect(screen.getByText('Respuesta enviada al equipo.')).toBeVisible();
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
    expect(screen.getByText(/Para desbloquearlo/)).toBeVisible();
    expect(screen.getByRole('button', { name: 'Intentar de nuevo' })).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Responder con texto' }));
    expect(screen.getByLabelText('Tu respuesta')).toBeVisible();
  });
  it('Entrevistas añade la fecha local convertida a ISO y datos del encuentro', async () => {
    const user = userEvent.setup();
    open('/entrevistas');
    await user.click(await screen.findByRole('button', { name: 'Añadir entrevista' }));
    await screen.findByRole('option', { name: /Diseño UX · medio tiempo/ });
    await user.selectOptions(screen.getByLabelText('Postulación'), 'p-entrevista');
    await user.type(screen.getByLabelText('Fecha y hora'), '2027-01-20T10:30');
    await user.type(screen.getByLabelText('Etapa'), 'Conversación técnica');
    await user.type(screen.getByLabelText('Con quién (opcional)'), 'Equipo ficticio');
    await user.type(screen.getByLabelText('Notas (opcional)'), 'Llevar portfolio');
    await user.click(screen.getByRole('button', { name: 'Guardar entrevista' }));
    expect(await screen.findByText('Entrevista guardada.')).toBeVisible();
    expect(await screen.findByRole('heading', { name: 'Conversación técnica' })).toBeVisible();
    expect(mock.data.entrevistas.at(-1)?.cuando).toBe(new Date('2027-01-20T10:30').toISOString());
  });
  it('Currículums lista, valida peso y sube archivos', async () => {
    const user = userEvent.setup();
    open('/curriculums');
    await screen.findByRole('heading', { name: 'Perfil de ejemplo' });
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

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { setTransport } from '../../../compartido/src/api/client';
import { webTransport } from '../api/client';
import { createMockTransport } from '../api/mock';
import { createQueryClient } from '../api/queryClient';
import { oferta } from '../api/empleo';
import { App } from '../App';
import { enlaceDe, porAplicar } from './PorAplicar';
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
});
afterEach(() => {
  clients.splice(0).forEach((c) => c.clear());
  setTransport(webTransport);
});
describe('02: la bandeja de la oficina y el tablero de entrevistas', () => {
  it('abre en Por aplicar, con solo tres destinos: una fila por oferta que encaja, con su enlace', async () => {
    open();
    expect(await screen.findByRole('heading', { name: 'Por aplicar' })).toBeVisible();
    for (const nav of screen.getAllByRole('navigation', { name: 'Secciones' }))
      expect(within(nav).getAllByRole('link')).toHaveLength(3);
    const hoja = await screen.findByRole('region', { name: 'Hoja de ofertas por aplicar' });
    const filas = within(hoja).getAllByRole('row').slice(1);
    expect(filas.length).toBeGreaterThan(0);
    expect(filas.length).toBe(porAplicar(mock.data.ofertas.map(oferta)).length);
    expect(within(filas[0]!).getByRole('link', { name: /Abrir oferta/ })).toHaveAttribute('href');
  });
  it('marcar «Ya apliqué» saca la oferta de la hoja y la deja como proceso enviado', async () => {
    const user = userEvent.setup();
    open('/por-aplicar');
    const hoja = await screen.findByRole('region', { name: 'Hoja de ofertas por aplicar' });
    const antes = porAplicar(mock.data.ofertas.map(oferta)).length;
    await user.click(within(hoja).getAllByRole('checkbox', { name: /^Ya apliqué a / })[0]!);
    await waitFor(() => expect(mock.calls.some((c) => c.path.endsWith('/decision'))).toBe(true));
    await waitFor(() => expect(porAplicar(mock.data.ofertas.map(oferta)).length).toBe(antes - 1));
  });
  it('Seguimiento deja crear una etapa propia y ver el detalle guardado de la oferta', async () => {
    const user = userEvent.setup();
    const ask = vi.spyOn(window, 'prompt').mockReturnValue('Prueba técnica');
    open('/seguimiento');
    await user.selectOptions(await screen.findByLabelText('Etapa de Casa Lumen (ejemplo)'), '__nueva__');
    await waitFor(() => expect(mock.data.postulaciones.find((p) => p.id === 'p-enviada')?.seguimiento?.etapa).toBe('Prueba técnica'));
    expect(await screen.findByRole('button', { name: /^Prueba técnica · 1$/ })).toBeVisible();
    ask.mockRestore();
    await user.click(screen.getByRole('button', { name: 'Ver el detalle de Casa Lumen (ejemplo)' }));
    expect(await screen.findByRole('link', { name: /Abrir la oferta original/ })).toBeVisible();
  });
  it('copia el enlace de una fila, o los de varias seleccionadas, uno por línea', async () => {
    const user = userEvent.setup();
    open('/por-aplicar');
    const hoja = await screen.findByRole('region', { name: 'Hoja de ofertas por aplicar' });
    const filas = porAplicar(mock.data.ofertas.map(oferta));
    await user.click(within(hoja).getAllByRole('button', { name: /^Copiar el enlace de / })[0]!);
    await waitFor(async () => expect(await navigator.clipboard.readText()).toBe(enlaceDe(filas[0]!)));
    await user.click(screen.getByRole('button', { name: 'Seleccionar todas' }));
    await user.click(screen.getByRole('button', { name: new RegExp(`^Copiar ${filas.length} enlaces?$`) }));
    await waitFor(async () => expect(await navigator.clipboard.readText()).toBe(filas.map(enlaceDe).join('\n')));
  });
  it('la bandeja sigue en su dirección', async () => {
    open('/tu-turno');
    expect(await screen.findByRole('heading', { name: 'Bandeja de entrada' })).toBeVisible();
    expect(await screen.findByText('¿Has acompañado o liderado a otros diseñadores?')).toBeVisible();
    expect(screen.getByRole('tab', { name: 'Lo que el equipo sabe de ti' })).toBeVisible();
  });
  it('las direcciones antiguas y las de los avisos llevan a Por aplicar', async () => {
    open('/postulaciones/p-lista');
    expect(await screen.findByRole('heading', { name: 'Por aplicar' })).toBeVisible();
  });
  it('responder una pregunta la saca de la bandeja', async () => {
    const user = userEvent.setup();
    open('/tu-turno');
    await user.type(await screen.findByLabelText('Tu respuesta'), 'Sí, a un equipo de tres personas.');
    await user.click(screen.getByRole('button', { name: 'Responder' }));
    await waitFor(() => expect(mock.calls.some((c) => c.path === '/api/v1/preguntas/q-equipo/responder')).toBe(true));
    await waitFor(() => expect(mock.data.preguntas[0]?.state).toBe('answered'));
  });
  it('Entrevistas es un calendario: bloques por hora, lo que no tiene fecha en una fila aparte, sin tarjetas', async () => {
    open('/entrevistas');
    expect(await screen.findByRole('heading', { name: 'Entrevistas' })).toBeVisible();
    expect(await screen.findByText('1 próxima · 1 por agendar')).toBeVisible();
    expect(screen.getByText(/El equipo revisó tu correo hace 4 min/)).toBeVisible();
    // Semana de lunes a domingo, con la de hoy y sus horas.
    expect(document.querySelectorAll('.gc-dayhead')).toHaveLength(7);
    expect(document.querySelectorAll('.gc-dayhead[data-today="true"]')).toHaveLength(1);
    const pendientes = screen.getByRole('group', { name: 'Por agendar' });
    expect(within(pendientes).getByRole('button', { name: /Diseñador de producto/ })).toBeVisible();
  });
  it('un bloque abre la ficha con la reunión, el evento del calendario y los correos del empleador', async () => {
    const user = userEvent.setup();
    open('/entrevistas');
    await user.click(await screen.findByRole('button', { name: 'Mes' }));
    await user.click(await screen.findByRole('button', { name: /^Diseño UX · medio tiempo, Taller Semilla/ }));
    const ficha = await screen.findByRole('dialog');
    expect(within(ficha).getByRole('link', { name: /Entrar a la reunión/ })).toHaveAttribute('href', 'https://meet.google.com/ejemplo-demo');
    expect(within(ficha).getByRole('link', { name: /Ver en Google Calendar/ })).toHaveAttribute(
      'href',
      expect.stringContaining('calendar.google.com'),
    );
    expect(within(ficha).getByText('Confirmada: primera conversación')).toBeVisible();
    expect(within(ficha).getAllByRole('link', { name: /Abrir en Gmail/ })).toHaveLength(2);
  });
  it('lo que está por agendar abre su ficha con el correo donde te aceptaron', async () => {
    const user = userEvent.setup();
    open('/entrevistas');
    await user.click(await screen.findByRole('button', { name: /Diseñador de producto/ }));
    const ficha = await screen.findByRole('dialog');
    expect(within(ficha).getByText('Aún sin fecha')).toBeVisible();
    expect(within(ficha).getByText('Pasaste a la entrevista técnica')).toBeVisible();
  });
  it('cambia entre día, semana y mes; un día del mes abre ese día', async () => {
    const user = userEvent.setup();
    open('/entrevistas');
    await user.click(await screen.findByRole('button', { name: 'Día' }));
    expect(document.querySelectorAll('.gc-dayhead')).toHaveLength(1);
    await user.click(screen.getByRole('button', { name: 'Mes' }));
    expect(document.querySelector('.gc')).toBeNull();
    const marked = await screen.findAllByRole('button', { name: /, 1 entrevista$/ });
    await user.click(marked[marked.length - 1]!);
    expect(document.querySelectorAll('.gc-dayhead')).toHaveLength(1);
    expect(document.querySelectorAll('.gc-event')).toHaveLength(1);
    expect(screen.getByRole('button', { name: 'Día' })).toHaveAttribute('aria-pressed', 'true');
  });
  it('Seguimiento es una hoja: una fila por proceso que ya salió, lo más avanzado arriba', async () => {
    open('/seguimiento');
    expect(await screen.findByRole('heading', { name: 'Seguimiento' })).toBeVisible();
    expect(await screen.findByText('4 procesos · 1 oferta · 1 en entrevistas')).toBeVisible();
    const rows = within(screen.getByRole('table')).getAllByRole('row').slice(1);
    expect(rows.map((row) => within(row).getAllByRole('rowheader')[0]!.textContent)).toEqual([
      expect.stringContaining('Río Abierto'),
      expect.stringContaining('Taller Semilla'),
      expect.stringContaining('Casa Lumen'),
      expect.stringContaining('Puente Sur'),
    ]);
    // Lo que aún no sale (por aprobar, te necesita) no es un proceso en curso.
    expect(screen.queryByText(/Estudio Horizonte/)).not.toBeInTheDocument();
    expect(within(rows[0]!).getByText('70K USD/año - 90K USD/año')).toBeVisible();
    expect(within(rows[0]!).getByLabelText(/Salario conversado/)).toHaveValue('82K USD/año');
    expect(within(rows[1]!).getByText(/próxima/)).toBeVisible();
  });
  it('una celda se escribe y se guarda al salir; la etapa se mueve con su lista', async () => {
    const user = userEvent.setup();
    open('/seguimiento');
    const salario = await screen.findByLabelText('Salario conversado con Casa Lumen (ejemplo)');
    await user.type(salario, '3.500 USD al mes{Enter}');
    await waitFor(() => expect(mock.data.postulaciones.find((p) => p.id === 'p-enviada')?.seguimiento?.salario_conversado).toBe('3.500 USD al mes'));
    await user.selectOptions(screen.getByLabelText('Etapa de Casa Lumen (ejemplo)'), 'respondieron');
    await waitFor(() => expect(mock.data.postulaciones.find((p) => p.id === 'p-enviada')?.estado).toBe('respondieron'));
    expect(mock.calls.filter((c) => c.path.endsWith('/seguimiento'))).toHaveLength(2);
    // Esc deja lo que había y no guarda.
    const notas = screen.getByLabelText('Notas de Casa Lumen (ejemplo)');
    await user.type(notas, 'borrador{Escape}');
    expect(notas).toHaveValue('');
    expect(mock.calls.filter((c) => c.path.endsWith('/seguimiento'))).toHaveLength(2);
  });
  it('si el servidor no guarda, la celda vuelve a lo que había y lo dice', async () => {
    const user = userEvent.setup();
    open('/seguimiento');
    const paso = await screen.findByLabelText('Próximo paso con Casa Lumen (ejemplo)');
    mock.faults.set('/api/v1/empleo/postulaciones/p-enviada/seguimiento', 500);
    await user.type(paso, 'Escribirles{Enter}');
    expect(await screen.findByText(/No se guardó/)).toBeVisible();
    await waitFor(() => expect(screen.getByLabelText('Próximo paso con Casa Lumen (ejemplo)')).toHaveValue(''));
  });
  it('con un servidor sin el agente, avisa que falta conectar y toma la oferta de la postulación', async () => {
    mock.data.entrevistas.splice(1);
    delete mock.data.entrevistas[0]!.oferta;
    mock.seguimiento.conectado = false;
    open('/entrevistas');
    expect(await screen.findByText('Tu correo y tu calendario aún no están conectados')).toBeVisible();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Mes' }));
    expect(await screen.findByRole('button', { name: /^Diseño UX · medio tiempo, Taller Semilla/ })).toBeVisible();
  });
  it('sin entrevistas lo dice', async () => {
    mock.data.entrevistas.splice(0);
    open('/entrevistas');
    expect(await screen.findByText(/Aún no te han aceptado a ninguna entrevista/)).toBeVisible();
  });
  it('el login lleva al destino pedido y salir pide confirmación y limpia la sesión', async () => {
    const user = userEvent.setup();
    mock = createMockTransport({ authenticated: false });
    setTransport(mock.transport);
    open('/entrevistas');
    await user.type(await screen.findByLabelText('Usuario'), 'miembro-demo');
    await user.type(screen.getByLabelText('Contraseña'), 'clave-ficticia');
    await user.click(screen.getByRole('button', { name: 'Entrar' }));
    expect(await screen.findByRole('heading', { name: 'Entrevistas' })).toBeVisible();
    expect(localStorage.getItem('empleo.sesion.abierta')).toBe('1');
    await user.click(screen.getAllByRole('button', { name: 'Salir' })[0]!);
    await user.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Salir' }));
    expect(await screen.findByRole('button', { name: 'Entrar' })).toBeVisible();
    expect(localStorage.getItem('empleo.sesion.abierta')).toBeNull();
  });
  it('una respuesta 401 abre el login', async () => {
    mock.faults.set('/api/v1/empleo/entrevistas', 401);
    open('/entrevistas');
    expect(await screen.findByRole('button', { name: 'Entrar' })).toBeVisible();
  });
});

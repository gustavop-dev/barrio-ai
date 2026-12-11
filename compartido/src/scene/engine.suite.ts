import type { TestAPI } from './testAPI';
import type { SceneStatus, StatusMap } from './activity';
import { atWork } from './art';
import { OfficeEngine } from './engine';
import type { OfficeEvent } from './events';
import { SCENE_MOTION as M } from './motion';
import { REST_IDS } from './plan';
import { sceneBracketLength, sceneHop, selectScene, startSceneParty } from './runtime';
import { ROLES, ROLE_IDS, type CharacterId } from './roles';

const BASE = Date.parse('2026-11-07T15:00:00Z');
const at = (s: number) => new Date(BASE + s * 1000).toISOString();
const NOW = at(30);

function ev(id: number, tipo: OfficeEvent['tipo'], rol: string, extra: Partial<OfficeEvent> = {}): OfficeEvent {
  return { id, ts: at(id), tipo, rol, destino: '', detalle: '', ...extra };
}

function all(status: SceneStatus, overrides: StatusMap = {}): StatusMap {
  return { ...Object.fromEntries(ROLE_IDS.map((id) => [id, status])), ...overrides };
}

function engine(statuses: StatusMap = all('trabajando')) {
  const e = new OfficeEngine({ wallClock: () => 0 });
  e.setStatuses(statuses);
  return e;
}

const atHome = (e: OfficeEngine, id: CharacterId) => {
  const a = e.byId[id];
  return a.x === a.role.home[0] && a.y === a.role.home[1] && !a.away && a.path === null;
};

/** Advances in 100 ms steps until `done` holds (or `limit` ms pass). Returns the elapsed ms. */
function until(e: OfficeEngine, done: () => boolean, limit = 60_000): number {
  let t = 0;
  while (!done() && t < limit) {
    e.advance(100);
    t += 100;
  }
  if (!done()) throw new Error(`no ocurrió en ${limit} ms`);
  return t;
}

function narrations(e: OfficeEngine): string[] {
  const seen: string[] = [];
  let last: number | null = null;
  e.subscribe(() => {
    const now = e.getSnapshot().now;
    if (now && now.key !== last) {
      last = now.key;
      seen.push(now.text);
    }
  });
  return seen;
}

export function suite({ describe, it, expect }: TestAPI) {
describe('OfficeEngine · library visits', () => {
  it('walks to the library, the librarian fetches a book from the shelf, and the visitor reads and goes back', () => {
    const e = engine();
    e.ingest([ev(1, 'consulta_biblioteca', 'copywriter_a', { destino: 'biblioteca', detalle: 'clase 03' })], NOW);
    expect(e.now?.text).toBe('Copywriter A va a la biblioteca: “clase 03”');
    expect(e.now?.role).toBe('copywriter_a');
    const visitor = e.byId.copywriter_a;
    const librarian = e.byId.bibliotecario;
    expect(visitor.busy).toBe(true);
    expect(visitor.path).not.toBeNull();
    expect(e.getSnapshot().doing.copywriter_a).toBe('Consultando la biblioteca: “clase 03”');

    until(e, () => visitor.x === 32 && visitor.y === 112 && visitor.path === null);
    expect(visitor.bubble?.icon).toBe('pregunta');
    until(e, () => librarian.y === 66 && librarian.path === null);
    expect(e.statusOf('bibliotecario')).toBe('trabajando');
    until(e, () => visitor.reading);
    expect(atHome(e, 'bibliotecario')).toBe(true);
    until(e, () => !visitor.busy);
    expect(atHome(e, 'copywriter_a')).toBe(true);
    expect(librarian.busy).toBe(false);
    expect(e.statusOf('bibliotecario')).toBe('en_espera');
    const feed = e.getSnapshot().feed;
    expect(feed.find((f) => f.role === 'copywriter_a')?.text).toBe('Copywriter A va a la biblioteca: “clase 03”');
    expect(feed.find((f) => f.role === 'bibliotecario')?.text).toBe('Atiende a Copywriter A: “clase 03”');
  });

  it('lets two visitors use the two counter spots while the librarian serves them in turn', () => {
    const e = engine();
    e.ingest([ev(1, 'consulta_biblioteca', 'copywriter_a'), ev(2, 'consulta_biblioteca', 'copywriter_b')], NOW);
    const a = e.byId.copywriter_a;
    const b = e.byId.copywriter_b;
    until(e, () => b.busy);
    until(e, () => !a.busy && !b.busy, 90_000);
    expect(atHome(e, 'copywriter_a') && atHome(e, 'copywriter_b') && atHome(e, 'bibliotecario')).toBe(true);
  });
});

describe('OfficeEngine · queue', () => {
  it('replays director and visual handoffs at the editorial table and leaves missing activity still', () => {
    const e = engine(all('desconocido', { director_editorial: 'trabajando', editor_visual: 'trabajando' }));
    const said = narrations(e);
    e.ingest([
      ev(1, 'entrega', 'director_editorial', { destino: 'editor_visual', detalle: 'Solicitud: proponer_visual' }),
      ev(2, 'entrega', 'editor_visual', { destino: 'director_editorial', detalle: 'Respuesta: proponer_visual' }),
    ], NOW);
    until(e, () => said.length === 2);
    until(e, () => !e.byId.editor_visual.busy && !e.byId.director_editorial.busy);
    expect(said).toEqual([
      'Director editorial entrega a Editor visual: “Solicitud: proponer_visual”',
      'Editor visual entrega a Director editorial: “Respuesta: proponer_visual”',
    ]);
    expect(atHome(e, 'editor_visual')).toBe(true);
    expect(atHome(e, 'copywriter_a')).toBe(true);
    expect(e.getSnapshot().feed.some((item) => item.role === 'editor_visual')).toBe(true);
    const quiet = engine(all('desconocido'));
    quiet.advance(60_000);
    expect(atHome(quiet, 'editor_visual')).toBe(true);
    expect(quiet.getSnapshot().doing.editor_visual).toBe(undefined);
  });

  it('starts plays in order, two at most, a moment apart', () => {
    const e = engine();
    const said = narrations(e);
    e.ingest(
      [
        ev(1, 'consulta_biblioteca', 'analista_barrio_resultados'),
        ev(2, 'entrega', 'perfil', { destino: 'posicionamiento' }),
        ev(3, 'publicacion', 'operador_cuenta'),
      ],
      NOW,
    );
    expect(said).toEqual(['Analista del barrio va a la biblioteca']);
    until(e, () => said.length === 2);
    expect(said[1]).toBe('Perfil entrega a Posicionamiento');
    // The third waits until one of the two running plays ends.
    e.advance(2_000);
    expect(said).toHaveLength(2);
    until(e, () => said.length === 3);
    expect(said[2]).toBe('Operación publica en LinkedIn');
  });

  it('keeps a role’s events in order: the delivery waits until it is back from the library', () => {
    const e = engine();
    const said = narrations(e);
    const a = e.byId.copywriter_a;
    const where: [number, number][] = [];
    e.subscribe(() => {
      if (where.length < said.length) where.push([a.x, a.y]);
    });
    e.ingest([ev(1, 'consulta_biblioteca', 'copywriter_a'), ev(2, 'entrega', 'copywriter_a', { destino: 'lector_comprador' })], NOW);
    e.advance(5_000);
    expect(said).toEqual(['Copywriter A va a la biblioteca']);
    until(e, () => said.length === 2);
    expect(said[1]).toBe('Copywriter A entrega a Lector comprador');
    // The delivery started from the seat, once the visit had ended.
    expect(where[1]).toEqual([...a.role.home]);
  });

  it('carries the sheet to the receiving team, they talk, and it comes back', () => {
    const e = engine();
    e.ingest([ev(1, 'entrega', 'copywriter_a', { destino: 'lector_comprador', detalle: 'Etapa redactor terminada' })], NOW);
    const a = e.byId.copywriter_a;
    until(e, () => a.x === 128 && a.y === 290 && a.path === null);
    expect(a.bubble?.icon).toBe('hoja');
    until(e, () => e.byId.lector_comprador.bubble?.icon === 'charla');
    until(e, () => !a.busy);
    expect(atHome(e, 'copywriter_a')).toBe(true);
  });

  it('takes Operación out of the door and back for a publication', () => {
    const e = engine();
    e.ingest([ev(1, 'publicacion', 'operador_cuenta', { destino: 'linkedin', detalle: 'Publicación propia' })], NOW);
    const o = e.byId.operador_cuenta;
    until(e, () => o.y === 34);
    until(e, () => o.alpha === 0);
    until(e, () => !o.busy);
    expect(o.alpha).toBe(1);
    expect(atHome(e, 'operador_cuenta')).toBe(true);
  });

  it('summarizes a burst and only walks the newest events', () => {
    const e = engine();
    const said = narrations(e);
    const burst = [1, 2, 3, 4, 5, 6].map((id) => ev(id, 'consulta_biblioteca', ROLES[id]!.id));
    e.ingest(burst, NOW);
    expect(said[0]).toBe('Mientras tanto: 4 consultas a la biblioteca.');
    expect(e.byId[ROLES[1]!.id].busy).toBe(false);
    until(e, () => said.length === 2);
    expect(said[1]).toBe(`${ROLES[5]!.short} va a la biblioteca`);
    // Summarized events still appear in each role's «Lo último que hizo».
    expect(e.getSnapshot().feed.map((f) => f.role)).toContain(ROLES[1]!.id);
  });

  it('only narrates old events and events of unknown roles: nobody walks', () => {
    const e = engine();
    e.ingest([{ ...ev(1, 'consulta_biblioteca', 'perfil'), ts: at(-600) }], NOW);
    expect(e.now?.text).toBe('Hace un rato: 1 consulta a la biblioteca.');
    e.advance(3_000);
    e.ingest([ev(40, 'consulta_biblioteca', 'quien_sabe')], at(45));
    expect(e.now?.text).toBe('El equipo va a la biblioteca');
    e.advance(5_000);
    expect(e.actors.every((a) => !a.busy && !a.away)).toBe(true);
  });
});

describe('OfficeEngine · paused machine and stillness', () => {
  it('freezes everything while the machine is paused; events wait and play when it resumes', () => {
    const e = engine();
    e.setPaused(true);
    e.ingest([ev(1, 'consulta_biblioteca', 'copywriter_a')], NOW);
    expect(e.now).toBeNull();
    e.advance(10_000);
    expect(e.clock).toBe(0);
    expect(atHome(e, 'copywriter_a')).toBe(true);
    expect(e.queue.size).toBe(1);

    e.setPaused(false);
    e.advance(16);
    expect(e.now?.text).toBe('Copywriter A va a la biblioteca');
    expect(e.byId.copywriter_a.busy).toBe(true);
  });

  it('stops a walker where it is when the machine pauses mid-walk', () => {
    const e = engine();
    e.ingest([ev(1, 'consulta_biblioteca', 'lector_par')], NOW);
    const a = e.byId.lector_par;
    e.advance(1_500);
    const frozen = { x: a.x, y: a.y };
    expect(atHome(e, 'lector_par')).toBe(false);
    e.setPaused(true);
    e.advance(5_000);
    expect({ x: a.x, y: a.y }).toEqual(frozen);
    e.setPaused(false);
    e.advance(500);
    expect({ x: a.x, y: a.y }).not.toEqual(frozen);
  });

  it('summarizes what piled up during a long pause', () => {
    const e = engine();
    e.setPaused(true);
    for (let i = 1; i <= 9; i++) e.ingest([ev(i, 'entrega', 'perfil', { destino: 'posicionamiento' })], NOW);
    e.setPaused(false);
    e.advance(16);
    expect(e.now?.text).toBe('Mientras tanto: 6 entregas.');
  });

  it('does not play anything while the activity is unknown (frozen)', () => {
    const e = engine();
    e.setFrozen(true);
    e.ingest([ev(1, 'publicacion', 'operador_cuenta')], NOW);
    e.advance(5_000);
    expect(e.now).toBeNull();
    expect(atHome(e, 'operador_cuenta')).toBe(true);
  });

  it('with reduced motion only narrates: nobody walks, and turning it on sends everyone home', () => {
    const e = engine();
    e.ingest([ev(1, 'consulta_biblioteca', 'copywriter_a')], NOW);
    e.advance(1_000);
    expect(atHome(e, 'copywriter_a')).toBe(false);
    e.setStill(true);
    expect(atHome(e, 'copywriter_a')).toBe(true);
    expect(e.byId.copywriter_a.busy).toBe(false);
    e.ingest([ev(2, 'publicacion', 'operador_cuenta')], NOW);
    expect(e.now?.text).toBe('Operación publica en LinkedIn');
    expect(atHome(e, 'operador_cuenta')).toBe(true);
    expect(e.activeTasks).toBe(0);
  });
});

describe('OfficeEngine · the game room', () => {
  const free = (e: OfficeEngine) => e.actors.filter((a) => !a.role.service);

  it('keeps everyone at its seat with every light on while the activity is unknown', () => {
    for (const statuses of [{}, all('desconocido')]) {
      const e = engine(statuses);
      e.advance(20_000);
      expect(e.actors.filter((a) => a.away || a.spot).map((a) => a.id)).toEqual([]);
      expect(Object.values(e.state.light).every((level) => level === 1)).toBe(true);
    }
  });

  it('never moves anyone without an event while everyone works or is in design', () => {
    for (const statuses of [all('trabajando'), all('diseno')]) {
      const e = engine(statuses);
      for (let t = 0; t < 40_000; t += 500) {
        e.advance(500);
        expect(e.actors.filter((a) => a.away || a.bubble).map((a) => a.id)).toEqual([]);
      }
    }
  });

  it('opens with every free agent already at a pastime of its own, the services at their posts and the office dark', () => {
    const e = engine(all('en_espera'));
    e.step(16);
    const spots = free(e).map((a) => a.spot).filter((spot) => spot !== null);
    expect(spots).toHaveLength(Math.min(free(e).length, REST_IDS.length));
    expect(new Set(spots).size).toBe(spots.length);
    for (const a of free(e)) if (a.spot) {
      expect(e.state.occupied[a.spot], a.id).toBe(a.id);
      expect(a.pastime, a.id).not.toBeNull();
    }
    expect(atHome(e, 'bibliotecario')).toBe(true);
    expect(atHome(e, 'operador_cuenta')).toBe(true);
    e.advance(3_000);
    expect(e.state.light.juegos).toBe(1);
    for (const zone of ['operacion', 'observatorio', 'estrategia', 'editorial', 'revision', 'barrio', 'pasillo'] as const) expect(e.state.light[zone], zone).toBe(0);
  });

  it('changes pastimes: there are more spots than agents, so even with the whole team resting they move around', () => {
    expect(REST_IDS.length).toBeGreaterThan(free(engine()).length);
    const e = engine(all('en_espera'));
    e.step(16);
    const first = new Map(e.actors.map((a) => [a.id, a.spot]));
    e.advance(90_000);
    const moved = free(e).filter((a) => a.spot !== first.get(a.id));
    expect(moved.length).toBeGreaterThan(free(e).length / 2);
  });

  it('calls the director to the desk for a capture, lights Editorial, and lets the director rest again after it', () => {
    const e = engine(all('en_espera')), d = e.byId.director_editorial;
    e.step(16);
    expect(d.spot).not.toBeNull();
    e.receiveCapture();
    // Called away from a pastime, the director hurries.
    until(e, () => d.hurry);
    expect(d.spot).toBeNull();
    until(e, () => atHome(e, 'director_editorial'));
    // Operación waits at Editorial until the director sits, then hands the capture over.
    until(e, () => d.bubble?.icon === 'charla');
    until(e, () => e.state.light.editorial === 1);
    until(e, () => !e.state.captureActive);
    expect(atHome(e, 'operador_cuenta')).toBe(true);
    until(e, () => d.spot !== null, 90_000);
  });

  it('sends a resting agent with a delivery to its desk first, screen on, then to its colleague, called to its seat', () => {
    const e = engine(all('en_espera')), p = e.byId.perfil, q = e.byId.posicionamiento;
    e.step(16);
    expect(p.spot).not.toBeNull();
    e.ingest([ev(1, 'entrega', 'perfil', { destino: 'posicionamiento' })], NOW);
    expect(p.spot).toBeNull();
    expect(p.busy).toBe(true);
    expect(p.hurry).toBe(true);
    until(e, () => atHome(e, 'perfil'));
    expect(atWork(e.state, p.index)).toBe(true);
    until(e, () => q.bubble?.icon === 'charla');
    expect(atHome(e, 'posicionamiento')).toBe(true);
    until(e, () => !p.busy);
    until(e, () => p.spot !== null && q.spot !== null, 90_000);
  });

  it('walks an agent whose state turns «trabajando» to its seat, and back to a pastime when it waits again', () => {
    const e = engine(all('en_espera')), c = e.byId.copywriter_a;
    e.step(16);
    expect(c.spot).not.toBeNull();
    e.setStatuses(all('en_espera', { copywriter_a: 'trabajando' }));
    until(e, () => atHome(e, 'copywriter_a'));
    until(e, () => e.state.light.editorial === 1);
    expect(atWork(e.state, c.index)).toBe(true);
    e.setStatuses(all('en_espera'));
    until(e, () => c.spot !== null && c.pastime !== null && c.path === null);
  });

  it('lets the resting agents talk: every one says something and a partner answers', () => {
    const e = engine(all('en_espera'));
    const waiting = new Map<string, string>();
    const talkers = new Set<string>();
    let answers = 0;
    for (let t = 0; t < 60_000; t += 16) {
      e.step(16);
      for (const a of e.actors) {
        if (a.reply) waiting.set(a.id, a.reply);
        if (!a.bubble) continue;
        talkers.add(a.id);
        if (waiting.get(a.id) === a.bubble.icon) { answers++; waiting.delete(a.id); }
      }
    }
    for (const a of free(e)) expect(talkers.has(a.id), a.id).toBe(true);
    expect(talkers.has('bibliotecario')).toBe(false);
    expect(answers).toBeGreaterThan(0);
  });

  it('dozes off at night: «zzz» only between 22:00 and 6:00 on the phone', () => {
    const icons = (hour: number) => {
      const e = new OfficeEngine({ wallClock: () => new Date(2026, 10, 7, hour, 30).getTime() });
      e.setStatuses(all('en_espera'));
      const seen = new Set<string>();
      for (let t = 0; t < 30_000; t += 100) {
        e.advance(100);
        for (const a of e.actors) if (a.bubble) seen.add(a.bubble.icon);
      }
      return seen;
    };
    expect(icons(23).has('zzz')).toBe(true);
    expect(icons(15).has('zzz')).toBe(false);
  });

  it('throws a party: someone joins the dance floor, the chat or the microphone', () => {
    const e = engine(all('en_espera'));
    e.step(16);
    const party = (a: OfficeEngine['actors'][number]) => a.pastime === 'baila' || a.pastime === 'charla' || a.pastime === 'canta';
    const before = new Set(e.actors.filter(party).map((a) => a.id));
    startSceneParty(e.state);
    const joined = new Set<string>();
    for (let t = 0; t < 25_000; t += 100) {
      e.advance(100);
      for (const a of e.actors) if (party(a) && !a.path && !before.has(a.id)) joined.add(a.id);
    }
    expect(e.state.partyUntil).toBeGreaterThan(e.clock);
    expect(joined.size).toBeGreaterThan(0);
  });

  it('with reduced motion sets the free agents at the rest spots in a fixed order, the lights already set', () => {
    const e = engine(all('en_espera'));
    e.setStill(true);
    free(e).forEach((a, i) => expect(a.spot, a.id).toBe(REST_IDS[i] ?? null));
    expect(atHome(e, 'operador_cuenta')).toBe(true);
    expect(e.activeTasks).toBe(0);
    expect(e.state.light.juegos).toBe(1);
    expect(e.state.light.editorial).toBe(0);
  });
});

describe('OfficeEngine · reads', () => {
  it('finds the front-most character under a point', () => {
    const e = engine();
    expect(e.hit(58, 200)).toBe('copywriter_a');
    expect(e.hit(42, 70)).toBe('bibliotecario');
    expect(e.hit(2, 2)).toBeNull();
  });

  it('gives the librarian no status until the activity is known', () => {
    const e = new OfficeEngine();
    expect(e.statusOf('bibliotecario')).toBe('desconocido');
    e.setStatuses(all('desconocido'));
    expect(e.statusOf('bibliotecario')).toBe('desconocido');
    e.setStatuses(all('en_espera'));
    expect(e.statusOf('bibliotecario')).toBe('en_espera');
  });
});

describe('MovOficina · selection and capture receipt', () => {
  it('hops in integer pixels for 90 + 90 ms and draws corners linearly in 120 ms', () => {
    const e = engine(), s = e.state;
    selectScene(s, 'perfil', 'estrategia');
    expect(sceneHop(s, 'perfil')).toBe(M.hopPx);
    expect(sceneHop(s, 'posicionamiento')).toBe(0);
    expect(sceneBracketLength(s)).toBe(1);
    e.step(M.bracketMs / 2);
    expect(sceneBracketLength(s)).toBe(4);
    e.step(M.hopStepMs - M.bracketMs / 2);
    expect(sceneHop(s, 'perfil')).toBe(M.hopSettlePx);
    selectScene(s, 'perfil', 'estrategia'); // Same selection does not restart the board's feedback.
    e.step(M.hopEndMs - M.hopStepMs);
    expect(sceneHop(s, 'perfil')).toBe(0);
    expect(sceneBracketLength(s)).toBe(M.bracketPx);
    selectScene(s, null, 'editorial');
    expect(sceneBracketLength(s)).toBe(1);
    selectScene(s, 'perfil', 'estrategia');
    expect(sceneHop(s, 'perfil')).toBe(M.hopPx);
  });

  it('drops the envelope, picks it up, delivers to Editorial and returns Operación home', () => {
    const e = engine(), s = e.state, o = e.byId.operador_cuenta;
    const said = narrations(e);
    e.receiveCapture();
    expect(s.mail?.x).toBe(M.mailX);
    expect(s.mail?.y).toBe(M.mailStartY + M.mailAcceleration);
    e.step(M.mailStepMs);
    expect(Math.round(s.mail!.y * 10)).toBe(Math.round((M.mailStartY + M.mailAcceleration * 3) * 10));
    until(e, () => o.busy);
    expect(s.mail?.y).toBe(M.mailLandingY);
    expect(o.bubble?.icon).toBe('pregunta');
    until(e, () => s.mail === null);
    expect(o.bubble?.icon).toBe('hoja');
    expect(o.path).toBeNull();
    until(e, () => o.x === 82 && o.y === 214 && o.path === null);
    expect(e.byId.director_editorial.bubble?.icon).toBe('charla');
    until(e, () => !s.captureActive);
    expect(atHome(e, 'operador_cuenta')).toBe(true);
    expect(o.busy).toBe(false);
    expect(said).toEqual(['Llegó tu captura a la oficina.', 'Operación lleva tu captura a Mesa editorial.', 'Director editorial recibe tu captura.']);
    expect(e.feed).toEqual([]); // Receipt motion must not invent a backend work event.
  });

  it('waits for a publication and serializes consecutive captures without overwriting a path', () => {
    const e = engine(), s = e.state;
    e.ingest([ev(1, 'publicacion', 'operador_cuenta')]);
    e.receiveCapture(); e.receiveCapture();
    e.advance(500);
    expect(e.byId.operador_cuenta.doing).toBe('Publicando en LinkedIn');
    expect(s.captures).toBe(2);
    until(e, () => s.captures === 0, 60_000);
    expect(atHome(e, 'operador_cuenta')).toBe(true);
    expect(e.feed).toHaveLength(1);
    expect(s.mail).toBeNull();
  });

  it('freezes a receipt while paused or offscreen and resumes without catching up', () => {
    const e = engine(); e.setPaused(true); e.receiveCapture();
    const y = e.state.mail?.y;
    e.advance(5000); expect(e.state.mail?.y).toBe(y);
    e.setPaused(false); e.setFrozen(true);
    e.advance(5000); expect(e.state.mail?.y).toBe(y);
    e.setFrozen(false); e.advance(16);
    expect(e.state.mail!.y).toBeGreaterThan(y!);
    until(e, () => !e.state.captureActive);
  });

  it('reduced motion narrates receipts, cancels deliveries and shows complete static selection', () => {
    const e = engine(); e.receiveCapture(); e.advance(2000);
    selectScene(e.state, 'operador_cuenta', 'operacion');
    e.setStill(true);
    expect(e.state.mail).toBeNull();
    expect(e.state.captures).toBe(0);
    expect(atHome(e, 'operador_cuenta')).toBe(true);
    e.receiveCapture();
    expect(e.now?.text).toBe('Llegó tu captura a la oficina.');
    expect(e.activeTasks).toBe(0);
    expect(sceneHop(e.state, 'operador_cuenta')).toBe(0);
    expect(sceneBracketLength(e.state)).toBe(M.bracketPx);
    e.setStill(false); e.advance(1000);
    expect(e.activeTasks).toBe(0);
  });

  it('narrates a selected character, tells its listeners and never moves it', () => {
    const e = engine(all('trabajando', { perfil: 'diseno' }));
    let told = 0;
    e.subscribe(() => { told++; });
    const before = e.now?.key ?? 0;
    e.narrateSelection('operador_cuenta');
    expect(e.now?.text).toBe('Operador de cuenta · Trabajando en su puesto');
    expect(e.now?.role).toBe('operador_cuenta');
    expect(e.now?.key).toBe(before + 1);
    expect(told).toBe(1);
    e.narrateSelection('perfil');
    expect(e.now?.text).toBe('Perfil · Todavía no trabaja');
    expect(atHome(e, 'operador_cuenta')).toBe(true);
    e.setPaused(true);
    e.narrateSelection('operador_cuenta');
    expect(e.now?.text).toBe('Operador de cuenta · Quieto: la máquina está en pausa');
  });
});

}

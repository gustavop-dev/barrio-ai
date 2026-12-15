import { describe, expect, it } from 'vitest';
import { fixtures } from '../fixtures/empleo';
import {
  activa,
  aprobada,
  certeza,
  enlaceSeguro,
  estadoDe,
  estados,
  fecha,
  fuente,
  motivo,
  proximas,
  puedeAprobar,
  respuesta,
} from './empleo';
import { buildAnswer } from './question';
const data = fixtures(Date.parse('2026-12-15T10:00:00Z'));
describe('estados y etiquetas', () => {
  it('solo pide el visto bueno de una lista que aún no aprobaste', () => {
    for (const estado of Object.keys(estados) as (keyof typeof estados)[])
      expect(puedeAprobar({ estado, aprobada_el: null })).toBe(estado === 'lista');
    const ya = { estado: 'lista', aprobada_el: '2026-12-15T10:00:00Z' } as const;
    expect(puedeAprobar(ya)).toBe(false);
    expect(aprobada(ya)).toBe(true);
    expect(estadoDe(ya)).toBe('Aprobada · por enviar');
    expect(estadoDe({ estado: 'lista', aprobada_el: null })).toBe('Por aprobar');
    expect(activa('rechazada')).toBe(false);
    expect(activa('descartada')).toBe(false);
    expect(activa('enviada')).toBe(true);
  });
  it('pone en palabras los códigos del servidor y nunca muestra uno crudo', () => {
    expect(motivo('pide_ciudadania_o_permiso')).toBe('Pide ciudadanía o permiso de trabajo');
    expect(motivo('codigo_nuevo_del_servidor')).toBe('Codigo nuevo del servidor');
    expect(fuente('empleo.anios.python')).toBe('Dato que confirmaste');
    expect(fuente('curriculum:1234')).toBe('Tu currículum');
    expect(fuente('regla:no_seguir_empresa')).toBe('Regla fija del equipo');
    expect(fuente('')).toBe('Sin fuente indicada');
    expect([certeza(1), certeza(0.6), certeza(0), certeza(null)]).toEqual(['Alta', 'Media', 'Baja', 'Sin indicar']);
    expect([respuesta('true'), respuesta('false'), respuesta('3')]).toEqual(['Sí', 'No', '3']);
  });
  it('escribe las fechas sin año y con la hora en minúsculas', () => {
    // Sin depender de la zona horaria de quien corre la prueba.
    expect(fecha('2026-12-16T21:11:00Z')).toMatch(/^[a-záé]{3}, 1[67] (de )?dic,? \d{1,2}:11 [ap]\. m\.$/);
    expect(fecha('no es fecha')).toBe('Sin fecha');
  });
  it('ordena entrevistas próximas sin mutar la respuesta original', () => {
    const template = data.entrevistas[0]!;
    const input = [
      { ...template, id: 'late', cuando: '2027-01-03T10:00:00Z' },
      { ...template, id: 'past', cuando: '2026-01-01T10:00:00Z' },
      { ...template, id: 'soon', cuando: '2027-01-02T10:00:00Z' },
    ];
    expect(proximas(input, Date.parse('2027-01-01T00:00:00Z')).map((e) => e.id)).toEqual(['soon', 'late']);
    expect(input[0]?.id).toBe('late');
  });
  it('bloquea scripts en ofertas y currículums fuera del origen autenticado', () => {
    expect(enlaceSeguro('javascript:alert(1)')).toBeNull();
    expect(enlaceSeguro('https://example.org/cv.pdf', true)).toBeNull();
    expect(enlaceSeguro('/api/v1/empleo/curriculums/1', true)).toContain('/api/v1/empleo/curriculums/1');
  });
});
describe('respuestas compartidas con oficina', () => {
  const q = data.preguntas[0]!;
  it('conserva respuestas privadas y no envía texto vacío', () => {
    expect(buildAnswer(q, '', '  ', false)).toBeNull();
    expect(buildAnswer(q, '', 'Texto', false)).toEqual({ text: 'Texto', public_use: false });
  });
  it('respeta confirmación, sí/no, opciones, número y fecha', () => {
    expect(buildAnswer({ ...q, kind: 'confirm' }, '', '', false)).toEqual({ accept: true, public_use: false });
    expect(buildAnswer({ ...q, answer_type: 'yes_no' }, 'si', '', false)).toMatchObject({ value: 'si' });
    expect(buildAnswer({ ...q, answer_type: 'choice' }, 'opción', '', false)).toMatchObject({ value: 'opción' });
    expect(buildAnswer({ ...q, answer_type: 'number' }, 'x', '', false)).toBeNull();
    expect(buildAnswer({ ...q, answer_type: 'date' }, '2027-01-20', '', false)).toMatchObject({ value: '2027-01-20' });
  });
});

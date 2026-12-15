import { describe, expect, it } from 'vitest';
import { fixtures } from '../fixtures/empleo';
import { activa, estados, nivelOferta, puedeAprobar, proximas, enlaceSeguro } from './empleo';
import { buildAnswer } from './question';
const data = fixtures(Date.parse('2026-12-15T10:00:00Z'));
describe('niveles y estados', () => {
  it('mantiene los tres niveles separados de la elegibilidad', () => {
    expect(data.ofertas.map(nivelOferta)).toEqual(['ideal', 'paso_arriba', 'complemento', 'sin_clasificar']);
    expect(nivelOferta({ ...data.ofertas[0]!, elegibilidad: 'no_apta' })).toBe('ideal');
    expect(nivelOferta({ ...data.ofertas[0]!, nivel: undefined })).toBe('sin_clasificar');
  });
  it('solo permite aprobar lista y excluye estados cerrados de activas', () => {
    for (const estado of Object.keys(estados) as (keyof typeof estados)[])
      expect(puedeAprobar(estado)).toBe(estado === 'lista');
    expect(activa('rechazada')).toBe(false);
    expect(activa('descartada')).toBe(false);
    expect(activa('enviada')).toBe(true);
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

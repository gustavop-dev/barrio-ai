import { describe, expect, it } from 'vitest';
import type { EntrevistaAceptada } from '../api/entrevistas';
import { bloquesDelDia } from './Entrevistas';
const day = new Date(2026, 11, 17);
const at = (hour: number, minute = 0, id = `${hour}:${minute}`): EntrevistaAceptada => ({
  id,
  cargo: 'Cargo',
  empresa: 'Empresa',
  cuando: new Date(2026, 11, 17, hour, minute).toISOString(),
  etapa: '',
  con_quien: '',
  notas: '',
  resultado: '',
  reunion: '',
  evento: '',
  correos: [],
});
describe('bloques del calendario', () => {
  it('solo los del día, ordenados, con una hora de duración', () => {
    const otro = { ...at(9), id: 'otro', cuando: new Date(2026, 11, 18, 9).toISOString() };
    const sinFecha = { ...at(9), id: 'sin', cuando: null };
    const blocks = bloquesDelDia([at(15), otro, sinFecha, at(10)], day);
    expect(blocks.map((b) => [b.start, b.end, b.column, b.columns])).toEqual([
      [600, 660, 0, 1],
      [900, 960, 0, 1],
    ]);
  });
  it('las que se cruzan se reparten el ancho y las siguientes vuelven a ocuparlo entero', () => {
    const blocks = bloquesDelDia([at(10), at(10, 30), at(11, 15), at(14)], day);
    expect(blocks.map((b) => [b.column, b.columns])).toEqual([
      [0, 2],
      [1, 2],
      [0, 2],
      [0, 1],
    ]);
  });
});

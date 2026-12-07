import { describe, expect, it } from 'vitest';
import { SIN_FILTROS, aParams, leerFiltros, mismosFiltros, paraApi } from './filtros';

describe('filtros en la URL', () => {
  it('sin parámetros son los filtros por defecto', () => {
    expect(leerFiltros({})).toEqual(SIN_FILTROS);
  });

  it('lee los valores y descarta los que no tienen sentido', () => {
    expect(leerFiltros({ q: 'java', busqueda: '3', estado: 'pendiente', min: '60' })).toEqual({
      q: 'java',
      busqueda: 3,
      estado: 'pendiente',
      min: 60,
    });
    expect(leerFiltros({ busqueda: 'x', min: '500' })).toEqual({ ...SIN_FILTROS, min: 100 });
    expect(leerFiltros({ busqueda: '-2', min: '' })).toEqual(SIN_FILTROS);
  });

  it('quita de la URL los valores por defecto y solo toca lo que cambia', () => {
    expect(aParams({ q: '  ', min: 0, estado: '', busqueda: null })).toEqual({
      q: null,
      min: null,
      estado: null,
      busqueda: null,
    });
    expect(aParams({ min: 40 })).toEqual({ min: 40 });
  });

  it('ida y vuelta: lo que se escribe en la URL se lee igual', () => {
    const f = { q: 'python ', busqueda: 2, estado: 'apta', min: 30 };
    const p = Object.fromEntries(Object.entries(aParams(f)).map(([k, v]) => [k, String(v)]));
    expect(mismosFiltros(leerFiltros(p), f)).toBe(true);
  });

  it('sin estado pide las activas a la API', () => {
    expect(paraApi({ ...SIN_FILTROS, q: ' java ' })).toEqual({
      estado: null,
      activas: true,
      q: 'java',
      min_encaje: null,
      busqueda_id: null,
    });
    expect(paraApi({ ...SIN_FILTROS, estado: 'descartada' }).activas).toBe(false);
  });
});

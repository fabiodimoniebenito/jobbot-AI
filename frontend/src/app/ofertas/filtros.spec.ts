import { describe, expect, it } from 'vitest';
import { Filtros, SIN_FILTROS, aParams, hayLugar, leerFiltros, mismosFiltros, paraApi } from './filtros';

/** Lo que Angular pone en la URL y vuelve a leer: los números como texto y las listas tal cual. */
function porLaUrl(f: Partial<Filtros>) {
  const p = Object.fromEntries(
    Object.entries(aParams(f))
      .filter(([, v]) => v != null)
      .map(([k, v]) => [k, Array.isArray(v) ? v.map(String) : String(v)]),
  );
  return leerFiltros(p);
}

describe('filtros en la URL', () => {
  it('sin parámetros son los filtros por defecto: alto y medio, por encaje', () => {
    expect(leerFiltros({})).toEqual(SIN_FILTROS);
    expect(SIN_FILTROS.encaje).toEqual(['alto', 'medio']);
  });

  it('lee los valores, una o varias veces, y descarta los que no tienen sentido', () => {
    const f = leerFiltros({
      q: 'java',
      busqueda: '3',
      estado: 'pendiente',
      encaje: 'bajo',
      ciudad: ['Madrid', 'Getafe', 'Madrid', ' '],
      pais: 'ES',
      remoto: '1',
      orden: 'fecha',
    });
    expect(f).toEqual({
      ...SIN_FILTROS,
      q: 'java',
      busqueda: 3,
      estado: 'pendiente',
      encaje: ['bajo'],
      ciudades: ['Madrid', 'Getafe'],
      paises: ['es'],
      remoto: true,
      orden: 'fecha',
    });
    expect(leerFiltros({ busqueda: 'x', encaje: ['altisimo'], orden: 'azar', remoto: 'quizá' })).toEqual(SIN_FILTROS);
  });

  it('quita de la URL los valores por defecto y solo toca lo que cambia', () => {
    expect(aParams(SIN_FILTROS)).toEqual({
      q: null,
      busqueda: null,
      estado: null,
      encaje: null,
      ciudad: null,
      pais: null,
      remoto: null,
      hibrido: null,
      sin_ubicacion: null,
      orden: null,
    });
    expect(aParams({ ciudades: ['Madrid'] })).toEqual({ ciudad: ['Madrid'] });
    expect(aParams({ encaje: ['medio', 'alto'] })).toEqual({ encaje: null }); // es el defecto, en otro orden
  });

  it('ida y vuelta: lo que se escribe en la URL se lee igual', () => {
    const f: Filtros = {
      q: 'python ',
      busqueda: 2,
      estado: 'apta',
      encaje: ['alto', 'bajo'],
      ciudades: ['Madrid', 'Zürich'],
      paises: ['es', 'ch'],
      remoto: true,
      hibrido: true,
      sinUbicacion: true,
      orden: 'fecha',
    };
    expect(mismosFiltros(porLaUrl(f), f)).toBe(true);
    expect(mismosFiltros(porLaUrl(SIN_FILTROS), SIN_FILTROS)).toBe(true);
    expect(porLaUrl({ ciudades: ['Madrid'] }).ciudades).toEqual(['Madrid']); // una sola ciudad llega como texto
  });

  it('pide a la API lo mismo que dice la URL', () => {
    expect(paraApi({ ...SIN_FILTROS, q: ' java ' })).toEqual({
      estado: null,
      activas: true,
      q: 'java',
      busqueda_id: null,
      encaje: ['alto', 'medio'],
      ciudad: [],
      pais: [],
      remoto: null,
      hibrido: false,
      sin_ubicacion: false,
    });
    expect(paraApi({ ...SIN_FILTROS, estado: 'descartada' }).activas).toBe(false);
    expect(paraApi({ ...SIN_FILTROS, encaje: ['alto', 'medio', 'bajo'] }).encaje).toEqual([]); // todas: sin filtro
  });

  it('sabe si hay algún filtro de ubicación', () => {
    expect(hayLugar(SIN_FILTROS)).toBe(false);
    expect(hayLugar({ ...SIN_FILTROS, hibrido: true })).toBe(true);
  });
});

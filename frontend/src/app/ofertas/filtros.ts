import { Params } from '@angular/router';

/** Filtros de ofertas. Viven en la URL para compartirse entre la lista y el mapa y sobrevivir a una recarga (D53). */
export interface Filtros {
  q: string;
  busqueda: number | null;
  /** '' = activas (sin descartadas ni enviadas). */
  estado: string;
  min: number;
}

export const SIN_FILTROS: Filtros = { q: '', busqueda: null, estado: '', min: 0 };

function numero(v: unknown): number | null {
  if (typeof v !== 'string' || !v.trim()) return null;
  const n = Number(v);
  return Number.isFinite(n) ? Math.trunc(n) : null;
}

/** Lee los filtros de los query params; lo que no tenga sentido se ignora (la URL la puede escribir cualquiera). */
export function leerFiltros(p: Params): Filtros {
  const busqueda = numero(p['busqueda']);
  const min = numero(p['min']);
  return {
    q: typeof p['q'] === 'string' ? p['q'] : '',
    busqueda: busqueda != null && busqueda > 0 ? busqueda : null,
    estado: typeof p['estado'] === 'string' ? p['estado'] : '',
    min: min != null ? Math.max(0, Math.min(100, min)) : 0,
  };
}

/** Query params de un cambio de filtros; los valores por defecto se quitan de la URL (null). */
export function aParams(c: Partial<Filtros>): Params {
  const p: Params = {};
  if ('q' in c) p['q'] = c.q?.trim() ? c.q : null;
  if ('busqueda' in c) p['busqueda'] = c.busqueda ?? null;
  if ('estado' in c) p['estado'] = c.estado || null;
  if ('min' in c) p['min'] = c.min || null;
  return p;
}

export function mismosFiltros(a: Filtros, b: Filtros): boolean {
  return a.q === b.q && a.busqueda === b.busqueda && a.estado === b.estado && a.min === b.min;
}

/** Parámetros de `listarOfertas` que salen de los filtros. */
export function paraApi(f: Filtros) {
  return {
    estado: f.estado || null,
    activas: !f.estado,
    q: f.q.trim() || null,
    min_encaje: f.min || null,
    busqueda_id: f.busqueda,
  };
}

import { Params } from '@angular/router';
import { ListarOfertas$Params } from '../api/fn/operations/listar-ofertas';

export type Nivel = 'alto' | 'medio' | 'bajo';
export type Orden = 'encaje' | 'fecha';

export const NIVELES: readonly Nivel[] = ['alto', 'medio', 'bajo'];
/** Por defecto se ven alto y medio; las de encaje bajo no se descartan, salen al marcar "bajo" (D54). */
export const NIVELES_POR_DEFECTO: readonly Nivel[] = ['alto', 'medio'];

/** Filtros de ofertas. Viven en la URL para compartirse entre la lista y el mapa y sobrevivir a una recarga (D53, D54). */
export interface Filtros {
  q: string;
  busqueda: number | null;
  /** '' = activas (sin descartadas ni enviadas). */
  estado: string;
  encaje: Nivel[];
  ciudades: string[];
  paises: string[];
  /** Suma las ofertas en remoto a las ciudades elegidas. */
  remoto: boolean;
  /** Se queda con las híbridas de lo demás. */
  hibrido: boolean;
  sinUbicacion: boolean;
  orden: Orden;
}

export const SIN_FILTROS: Filtros = {
  q: '',
  busqueda: null,
  estado: '',
  encaje: [...NIVELES_POR_DEFECTO],
  ciudades: [],
  paises: [],
  remoto: false,
  hibrido: false,
  sinUbicacion: false,
  orden: 'encaje',
};

function numero(v: unknown): number | null {
  if (typeof v !== 'string' || !v.trim()) return null;
  const n = Number(v);
  return Number.isFinite(n) ? Math.trunc(n) : null;
}

/** Un parámetro que puede repetirse (`?ciudad=Madrid&ciudad=Getafe`) llega como texto o como lista. */
function lista(v: unknown): string[] {
  const valores = Array.isArray(v) ? v : v == null ? [] : [v];
  return [...new Set(valores.filter((x): x is string => typeof x === 'string').map((x) => x.trim()).filter(Boolean))];
}

const si = (v: unknown) => v === '1' || v === 'true';

/** Lee los filtros de los query params; lo que no tenga sentido se ignora (la URL la puede escribir cualquiera). */
export function leerFiltros(p: Params): Filtros {
  const busqueda = numero(p['busqueda']);
  const encaje = NIVELES.filter((n) => lista(p['encaje']).includes(n));
  return {
    q: typeof p['q'] === 'string' ? p['q'] : '',
    busqueda: busqueda != null && busqueda > 0 ? busqueda : null,
    estado: typeof p['estado'] === 'string' ? p['estado'] : '',
    encaje: encaje.length ? encaje : [...NIVELES_POR_DEFECTO],
    ciudades: lista(p['ciudad']),
    paises: lista(p['pais']).map((x) => x.toLowerCase()),
    remoto: si(p['remoto']),
    hibrido: si(p['hibrido']),
    sinUbicacion: si(p['sin_ubicacion']),
    orden: p['orden'] === 'fecha' ? 'fecha' : 'encaje',
  };
}

const iguales = (a: readonly string[], b: readonly string[]) =>
  a.length === b.length && a.every((x) => b.includes(x));

/** Query params de un cambio de filtros; los valores por defecto se quitan de la URL (null). */
export function aParams(c: Partial<Filtros>): Params {
  const p: Params = {};
  if ('q' in c) p['q'] = c.q?.trim() ? c.q : null;
  if ('busqueda' in c) p['busqueda'] = c.busqueda ?? null;
  if ('estado' in c) p['estado'] = c.estado || null;
  if ('encaje' in c) {
    const e = NIVELES.filter((n) => c.encaje?.includes(n));
    p['encaje'] = !e.length || iguales(e, NIVELES_POR_DEFECTO) ? null : e;
  }
  if ('ciudades' in c) p['ciudad'] = c.ciudades?.length ? c.ciudades : null;
  if ('paises' in c) p['pais'] = c.paises?.length ? c.paises : null;
  if ('remoto' in c) p['remoto'] = c.remoto ? 1 : null;
  if ('hibrido' in c) p['hibrido'] = c.hibrido ? 1 : null;
  if ('sinUbicacion' in c) p['sin_ubicacion'] = c.sinUbicacion ? 1 : null;
  if ('orden' in c) p['orden'] = c.orden === 'fecha' ? 'fecha' : null;
  return p;
}

export function mismosFiltros(a: Filtros, b: Filtros): boolean {
  return (
    a.q === b.q &&
    a.busqueda === b.busqueda &&
    a.estado === b.estado &&
    iguales(a.encaje, b.encaje) &&
    iguales(a.ciudades, b.ciudades) &&
    iguales(a.paises, b.paises) &&
    a.remoto === b.remoto &&
    a.hibrido === b.hibrido &&
    a.sinUbicacion === b.sinUbicacion &&
    a.orden === b.orden
  );
}

/** ¿Hay algún filtro de ubicación puesto? */
export function hayLugar(f: Filtros): boolean {
  return !!(f.ciudades.length || f.paises.length || f.remoto || f.hibrido || f.sinUbicacion);
}

/** Parámetros de `listarOfertas` y `contarUbicaciones` que salen de los filtros (el orden lo añade la lista). */
export function paraApi(f: Filtros): ListarOfertas$Params {
  return {
    estado: f.estado || null,
    activas: !f.estado,
    q: f.q.trim() || null,
    busqueda_id: f.busqueda,
    encaje: f.encaje.length === NIVELES.length ? [] : f.encaje,
    ciudad: f.ciudades,
    pais: f.paises,
    remoto: f.remoto ? true : null,
    hibrido: f.hibrido,
    sin_ubicacion: f.sinUbicacion,
  };
}

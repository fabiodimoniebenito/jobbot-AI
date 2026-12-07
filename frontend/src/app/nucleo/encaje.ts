import { OfertaResumen } from '../api/models';

/** Nota que se enseña: la del modelo si la oferta está analizada; si no, el encaje rápido (D25). */
export function nota(o: Pick<OfertaResumen, 'puntuacion' | 'encaje_rapido'>): number | null {
  return o.puntuacion ?? o.encaje_rapido ?? null;
}

/** Niveles de encaje, los mismos que filtra la API (`storage.NIVELES`, D54): alto ≥ 70, medio 40-69, bajo < 40. */
export function nivel(valor: number | null | undefined): 'alto' | 'medio' | 'bajo' {
  if (valor != null && valor >= 70) return 'alto';
  if (valor != null && valor >= 40) return 'medio';
  return 'bajo';
}

/** Escala de un solo tono (ultramar) por nivel: más oscuro = encaja más. Se lee igual sin distinguir colores. */
export function colorEncaje(valor: number | null | undefined): string {
  if (valor == null) return '#8a97a6';
  return { alto: '#1b3e99', medio: '#3f6fc2', bajo: '#7f93ad' }[nivel(valor)];
}

const MODALIDADES: Record<string, string> = { remoto: 'En remoto', hibrido: 'Híbrido', presencial: 'Presencial' };

export function nombreModalidad(m: string | null | undefined): string | null {
  return m ? (MODALIDADES[m] ?? m) : null;
}

/** "Madrid · Híbrido", "En remoto", "Zürich (Suiza)"... Lo mismo en la lista y en la ficha. */
export function lugarOferta(
  o: Pick<OfertaResumen, 'ciudad' | 'ubicacion' | 'modalidad' | 'pais'>,
): string {
  const sitio = o.ciudad || (o.modalidad === 'remoto' ? '' : o.ubicacion);
  const texto = [sitio, nombreModalidad(o.modalidad)].filter(Boolean).join(' · ');
  if (!texto) return 'Sin ubicación';
  return o.pais && o.ciudad && o.pais !== 'es' ? `${texto} (${nombrePais(o.pais)})` : texto;
}

const regiones = new Intl.DisplayNames(['es'], { type: 'region' });

/** "es" -> "España"; un código raro se enseña tal cual. */
export function nombrePais(codigo: string | null | undefined): string {
  if (!codigo) return 'Sin país';
  try {
    return regiones.of(codigo.toUpperCase()) ?? codigo.toUpperCase();
  } catch {
    return codigo.toUpperCase();
  }
}

/** "2026-12-05T10:00:00Z" o "2026-12-05" -> "5 dic". */
export function fechaCorta(f: string | null | undefined): string | null {
  const d = f ? new Date(f.length === 10 ? f + 'T12:00:00' : f) : null;
  if (!d || isNaN(d.getTime())) return null;
  return d.toLocaleDateString('es', { day: 'numeric', month: 'short' }).replace('.', '');
}

const ESTADOS: Record<string, string> = {
  nueva: 'Nueva',
  apta: 'Lista para preparar',
  'falta descripción': 'Falta la descripción',
  pendiente: 'Borrador listo',
  enviada: 'Enviada',
  'enviada a mano': 'Enviada a mano',
  descartada: 'Descartada',
  'descartada por mí': 'Descartada por ti',
};

export function nombreEstado(estado: string): string {
  return ESTADOS[estado] ?? estado;
}

/** Orden de las pestañas: lo que pide una acción primero. */
export const ORDEN_ESTADOS = ['nueva', 'falta descripción', 'apta', 'pendiente', 'enviada', 'enviada a mano'];

export function salario(min?: number | null, max?: number | null): string | null {
  const f = (n: number) => `${Math.round(n / 1000)} k€`;
  if (min && max) return min === max ? f(min) : `${f(min)} – ${f(max)}`;
  if (min || max) return f((min || max)!);
  return null;
}

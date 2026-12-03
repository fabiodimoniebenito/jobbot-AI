import { OfertaResumen } from '../api/models';

/** Nota que se enseña: la del modelo si la oferta está analizada; si no, el encaje rápido (D25). */
export function nota(o: Pick<OfertaResumen, 'puntuacion' | 'encaje_rapido'>): number | null {
  return o.puntuacion ?? o.encaje_rapido ?? null;
}

/** Escala de un solo tono (ultramar): más oscuro = encaja más. Se lee igual sin distinguir colores. */
export function colorEncaje(valor: number | null | undefined): string {
  if (valor == null) return '#8a97a6';
  if (valor >= 80) return '#1b3e99';
  if (valor >= 60) return '#3f6fc2';
  if (valor >= 40) return '#8fb0d9';
  return '#b9c6d6';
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

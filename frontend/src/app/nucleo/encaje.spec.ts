import { describe, expect, it } from 'vitest';
import { colorEncaje, fechaCorta, fechaLarga, nivel, nombreEstado, nombrePais, nota, salario } from './encaje';

describe('encaje', () => {
  it('usa la nota del modelo si existe y si no el encaje rápido', () => {
    expect(nota({ puntuacion: 72, encaje_rapido: 40 })).toBe(72);
    expect(nota({ puntuacion: null, encaje_rapido: 40 })).toBe(40);
    expect(nota({})).toBeNull();
  });

  it('oscurece el color cuanto más encaja', () => {
    expect(colorEncaje(90)).toBe('#1b3e99');
    expect(colorEncaje(65)).toBe('#3f6fc2');
    expect(colorEncaje(null)).toBe('#8a97a6');
  });

  it('usa los mismos niveles que la API', () => {
    expect([nivel(70), nivel(69), nivel(40), nivel(39), nivel(null)]).toEqual(['alto', 'medio', 'medio', 'bajo', 'bajo']);
  });

  it('nombra países y fechas en español', () => {
    expect(nombrePais('es')).toBe('España');
    expect(nombrePais(null)).toBe('Sin país');
    expect(fechaCorta('2026-12-05')).toBe('5 dic');
    expect(fechaCorta('basura')).toBeNull();
    expect(fechaLarga('2026-12-05')).toBe(new Date('2026-12-05T12:00:00').toLocaleString('es', { dateStyle: 'medium' }));
    expect(fechaLarga('2026-12-05 10:30:00')).toContain('10:30');
    expect(fechaLarga('basura')).toBe('basura');
  });

  it('nombra los estados para personas', () => {
    expect(nombreEstado('falta descripción')).toBe('Falta la descripción');
    expect(nombreEstado('raro')).toBe('raro');
  });

  it('formatea salarios', () => {
    expect(salario(24000, 28000)).toBe('24 k€ – 28 k€');
    expect(salario(null, null)).toBeNull();
  });
});

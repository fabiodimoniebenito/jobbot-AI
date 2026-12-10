import { TestBed } from '@angular/core/testing';
import { beforeEach, describe, expect, it } from 'vitest';
import { Api } from '../api/api';
import { ConfigService } from './config.service';

describe('ConfigService', () => {
  let llamadas: number;
  let respuestas: (() => Promise<unknown>)[];

  beforeEach(() => {
    llamadas = 0;
    respuestas = [];
    TestBed.configureTestingModule({
      providers: [{ provide: Api, useValue: { invoke: () => (llamadas++, respuestas.shift()!()) } }],
    });
  });

  it('las cargas a la vez comparten una sola petición', async () => {
    respuestas = [async () => ({ demo: true }), async () => Promise.reject(new Error('no debería pedirse'))];
    const servicio = TestBed.inject(ConfigService);
    const [a, b] = await Promise.all([servicio.cargar(), servicio.cargar()]);
    expect(llamadas).toBe(1);
    expect(a).toEqual({ demo: true });
    expect(b).toBe(a);
    expect(servicio.config()).toEqual({ demo: true });
  });

  it('tras un fallo, la siguiente carga vuelve a pedirla', async () => {
    respuestas = [async () => Promise.reject(new Error('sin red')), async () => ({ demo: false })];
    const servicio = TestBed.inject(ConfigService);
    await expect(servicio.cargar()).rejects.toThrow('sin red');
    await expect(servicio.cargar()).resolves.toEqual({ demo: false });
    expect(llamadas).toBe(2);
  });
});

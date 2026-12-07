import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { beforeEach, describe, expect, it } from 'vitest';
import { Api } from '../api/api';
import { contarEstados, contarUbicaciones, listarBusquedas, listarOfertas } from '../api/functions';
import { OfertasPage, POR_PAGINA } from './ofertas.page';

function oferta(i: number) {
  return {
    huella: String(i).padStart(40, '0'),
    id: String(i).padStart(8, '0'),
    fecha: '2026-12-01',
    empresa: `Empresa ${i}`,
    puesto: `Puesto ${i}`,
    ubicacion: 'Madrid',
    ciudad: 'Madrid',
    pais: 'es',
    modalidad: 'hibrido',
    url: '',
    estado: 'nueva',
    encaje_rapido: 80,
    encaje_competencias: ['Java'],
    huecos: [],
    tiene_borrador: false,
  };
}

/** API falsa: 60 ofertas; apunta qué se le pide. */
function apiFalsa(llamadas: { fn: unknown; params: Record<string, unknown> }[]) {
  const todas = Array.from({ length: 60 }, (_, i) => oferta(i));
  return {
    invoke: async (fn: unknown, params: Record<string, unknown> = {}) => {
      llamadas.push({ fn, params });
      if (fn === listarOfertas) {
        const desde = (params['desplazamiento'] as number) ?? 0;
        return { total: todas.length, elementos: todas.slice(desde, desde + (params['limite'] as number)) };
      }
      if (fn === contarUbicaciones)
        return { total: 60, ciudades: [{ ciudad: 'Madrid', pais: 'es', n: 60 }], paises: [], remoto: 0, hibrido: 60, sin_ubicacion: 0 };
      if (fn === contarEstados) return { nueva: 60 };
      if (fn === listarBusquedas) return [{ id: 1, nombre: 'Java' }];
      throw new Error('no simulada');
    },
  };
}

const esperar = () => new Promise((r) => setTimeout(r, 0));

describe('OfertasPage', () => {
  let llamadas: { fn: unknown; params: Record<string, unknown> }[];

  beforeEach(() => {
    llamadas = [];
    TestBed.configureTestingModule({
      providers: [
        provideRouter([{ path: 'ofertas', component: OfertasPage }]),
        { provide: Api, useValue: apiFalsa(llamadas) },
      ],
    });
  });

  it('pide a la API los filtros de la URL y pagina con "Cargar más"', async () => {
    const harness = await RouterTestingHarness.create();
    await harness.navigateByUrl('/ofertas?ciudad=Madrid&ciudad=Getafe&encaje=bajo&orden=fecha');
    await esperar();
    harness.detectChanges();

    const primera = llamadas.find((l) => l.fn === listarOfertas)!.params;
    expect(primera).toMatchObject({ ciudad: ['Madrid', 'Getafe'], encaje: ['bajo'], orden: 'fecha', limite: POR_PAGINA });
    const ubic = llamadas.find((l) => l.fn === contarUbicaciones)!.params;
    expect(ubic['ciudad']).toEqual(['Madrid', 'Getafe']); // la API ignora la ubicación al contar, no la página

    const el: HTMLElement = harness.routeNativeElement!;
    expect(el.querySelectorAll('li button').length).toBe(POR_PAGINA);
    expect(el.textContent).toContain('60 ofertas');
    expect(el.textContent).toContain('Madrid · Híbrido');

    const mas = [...el.querySelectorAll('button')].find((b) => b.textContent?.includes('Cargar más'))!;
    mas.click();
    await esperar();
    harness.detectChanges();
    expect(llamadas.filter((l) => l.fn === listarOfertas).at(-1)!.params['desplazamiento']).toBe(POR_PAGINA);
    expect(el.querySelectorAll('li button').length).toBe(60);
    expect([...el.querySelectorAll('button')].some((b) => b.textContent?.includes('Cargar más'))).toBe(false);
  });
});

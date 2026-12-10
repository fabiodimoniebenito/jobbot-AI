import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { describe, expect, it } from 'vitest';
import { Api } from '../api/api';
import { ConfigService } from '../nucleo/config.service';
import { GuiaPage } from './guia.page';

async function pintar(demo: boolean) {
  TestBed.configureTestingModule({
    providers: [provideRouter([]), { provide: Api, useValue: { invoke: async () => ({ demo }) } }],
  });
  await TestBed.inject(ConfigService).cargar();
  const f = TestBed.createComponent(GuiaPage);
  f.detectChanges();
  return f.nativeElement as HTMLElement;
}

describe('GuiaPage', () => {
  it('explica el recorrido de una oferta en siete pasos', async () => {
    const el = await pintar(false);
    expect(el.querySelectorAll('ol > li')).toHaveLength(7);
    expect(el.textContent).toContain('Preparar CV y carta');
    expect(el.querySelector('a[href="/enviar"]')).not.toBeNull();
  });

  it('solo en la demo dice qué se puede probar', async () => {
    expect((await pintar(false)).textContent).not.toContain('En esta demo');
    TestBed.resetTestingModule();
    expect((await pintar(true)).textContent).toContain('En esta demo');
  });
});

import { TestBed } from '@angular/core/testing';
import { describe, expect, it, beforeEach } from 'vitest';
import { Api } from '../api/api';
import { TareaCancelada, TareasService, mensajeError } from './tareas.service';

describe('TareasService', () => {
  let estados: string[];
  beforeEach(() => {
    estados = ['en_curso', 'en_curso', 'hecha'];
    TestBed.configureTestingModule({
      providers: [
        {
          provide: Api,
          useValue: {
            invoke: async () => ({ id: 7, estado: estados.shift(), progreso: 0, mensajes: [], error: null }),
          },
        },
      ],
    });
  });

  it('consulta hasta que la tarea termina y la quita de las activas', async () => {
    const servicio = TestBed.inject(TareasService);
    const tarea = await servicio.seguir('Radar', Promise.resolve({ tarea_id: 7 }), 1);
    expect(tarea.estado).toBe('hecha');
    expect(servicio.activas()).toEqual([]);
  });

  it('rechaza con el error de la tarea', async () => {
    estados = ['error'];
    const api = TestBed.inject(Api) as unknown as { invoke: () => Promise<unknown> };
    api.invoke = async () => ({ id: 7, estado: 'error', error: 'Falta la clave de Adzuna', mensajes: [] });
    const servicio = TestBed.inject(TareasService);
    await expect(servicio.seguir('Radar', Promise.resolve({ tarea_id: 7 }), 1)).rejects.toThrow('Falta la clave');
  });

  it('distingue una tarea cancelada de un error y la quita de las activas', async () => {
    estados = ['en_curso', 'cancelada'];
    const servicio = TestBed.inject(TareasService);
    await expect(servicio.seguir('Adaptación', Promise.resolve({ tarea_id: 7 }), 1)).rejects.toBeInstanceOf(
      TareaCancelada,
    );
    expect(servicio.activas()).toEqual([]);
  });
});

describe('mensajeError', () => {
  it('lee el detail de FastAPI', () => {
    expect(mensajeError({ error: { detail: 'No existe' } })).toBe('No existe');
    expect(mensajeError({ error: { detail: [{ msg: 'a' }, { msg: 'b' }] } })).toBe('a. b');
  });
});

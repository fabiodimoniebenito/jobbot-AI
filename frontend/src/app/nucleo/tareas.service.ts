import { Injectable, computed, inject, signal } from '@angular/core';
import { Api } from '../api/api';
import { verTarea } from '../api/functions';
import { Tarea, TareaLanzada } from '../api/models';

export interface TareaEnCurso {
  id: number;
  titulo: string;
  tarea?: Tarea;
}

/** Sigue las tareas largas del servidor (radar, analizar, preparar...) consultando su progreso (D20). */
@Injectable({ providedIn: 'root' })
export class TareasService {
  private api = inject(Api);
  readonly activas = signal<TareaEnCurso[]>([]);
  readonly hayActivas = computed(() => this.activas().length > 0);

  /** Lanza una tarea y resuelve cuando termina. Si falla, rechaza con el mensaje del servidor. */
  async seguir(titulo: string, lanzar: Promise<TareaLanzada>, cadaMs = 800): Promise<Tarea> {
    const { tarea_id } = await lanzar;
    const entrada: TareaEnCurso = { id: tarea_id, titulo };
    this.activas.update((t) => [...t, entrada]);
    try {
      while (true) {
        const tarea = await this.api.invoke(verTarea, { tarea_id });
        this.activas.update((t) => t.map((x) => (x.id === tarea_id ? { ...x, tarea } : x)));
        if (tarea.estado === 'hecha') return tarea;
        if (tarea.estado === 'error') throw new Error(tarea.error || $localize`${titulo}:titulo:: ha fallado`);
        if (tarea.estado === 'cancelada') throw new TareaCancelada(titulo);
        await new Promise((r) => setTimeout(r, cadaMs));
      }
    } finally {
      this.activas.update((t) => t.filter((x) => x.id !== tarea_id));
    }
  }
}

/** La tarea la canceló el usuario: no es un error que haya que enseñar como tal. */
export class TareaCancelada extends Error {
  constructor(titulo: string) {
    super($localize`${titulo}:titulo:: cancelada`);
  }
}

/** Mensaje legible de un error de la API (detail de FastAPI) o de una tarea. */
export function mensajeError(e: unknown): string {
  const err = e as { error?: { detail?: unknown }; message?: string };
  const detail = err?.error?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map((d: { msg?: string }) => d.msg).join('. ');
  return err?.message || $localize`Algo ha fallado. Revisa la consola del servidor.`;
}

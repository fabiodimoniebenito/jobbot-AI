import { Component, OnInit, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Api } from '../api/api';
import { verPrimerosPasos } from '../api/functions';
import { PrimerosPasos } from '../api/models';
import { mensajeError } from '../nucleo/tareas.service';

/** Primeros pasos (W4.3): qué falta para usar jobbot y dónde se arregla. */
@Component({
  selector: 'app-primeros-pasos',
  imports: [RouterLink],
  template: `
    <div class="mx-auto max-w-3xl p-6">
      <h1 class="text-2xl font-semibold tracking-tight">Primeros pasos</h1>
      <p class="mt-1 max-w-prose text-sm text-grafito">
        Lo que hace falta para que jobbot busque ofertas, las puntúe y te prepare la carta y el CV. Los marcados como
        esenciales son imprescindibles para analizar y preparar.
      </p>

      @if (error()) {
        <p class="mt-4 rounded-md border border-peligro/30 px-3 py-2 text-sm text-peligro" role="alert">{{ error() }}</p>
      }

      @if (estado(); as e) {
        <p class="mt-4 text-sm" role="status">
          {{ e.listo ? 'Lo esencial está listo.' : 'Falta algo esencial: empieza por lo que no está hecho.' }}
        </p>
        <ol class="mt-4 space-y-3">
          @for (p of e.pasos; track p.id; let i = $index) {
            <li class="flex gap-3 rounded-lg border border-linea bg-white p-4">
              <span class="grid size-7 shrink-0 place-items-center rounded-full text-sm font-semibold"
                    [class]="p.hecho ? 'bg-e3 text-white' : 'border border-linea text-grafito'" aria-hidden="true">
                {{ p.hecho ? '✓' : i + 1 }}
              </span>
              <div class="min-w-0 flex-1">
                <p class="font-medium">
                  {{ p.titulo }}
                  <span class="sr-only">{{ p.hecho ? '(hecho)' : '(pendiente)' }}</span>
                  @if (p.esencial) {
                    <span class="ml-1 text-xs font-normal text-grafito">esencial</span>
                  }
                </p>
                <p class="mt-0.5 text-sm text-grafito">{{ p.detalle }}</p>
              </div>
              @if (!p.hecho) {
                <a [routerLink]="p.enlace" class="boton self-center">Ir</a>
              }
            </li>
          }
        </ol>
      }

      <button type="button" class="boton mt-6" (click)="cargar()" [disabled]="cargando()">
        {{ cargando() ? 'Comprobando…' : 'Volver a comprobar' }}
      </button>
    </div>
  `,
  host: { class: 'block h-full overflow-y-auto' },
})
export class PrimerosPasosPage implements OnInit {
  private api = inject(Api);
  protected estado = signal<PrimerosPasos | null>(null);
  protected error = signal<string | null>(null);
  protected cargando = signal(false);
  private peticion = 0;

  ngOnInit() {
    this.cargar();
  }

  protected async cargar() {
    const mia = ++this.peticion;
    this.cargando.set(true);
    try {
      const e = await this.api.invoke(verPrimerosPasos);
      if (mia !== this.peticion) return;
      this.estado.set(e);
      this.error.set(null);
    } catch (e) {
      if (mia !== this.peticion) return;
      this.error.set(`No pude comprobarlo: ${mensajeError(e)}`);
    } finally {
      if (mia === this.peticion) this.cargando.set(false);
    }
  }
}

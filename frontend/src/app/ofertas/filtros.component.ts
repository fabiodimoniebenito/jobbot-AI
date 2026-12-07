import { Component, computed, input, output } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Busqueda } from '../api/models';
import { ORDEN_ESTADOS, nombreEstado } from '../nucleo/encaje';
import { Filtros } from './filtros';

/** Panel de filtros, el mismo en la lista y en el mapa. No guarda estado: la página los lleva a la URL. */
@Component({
  selector: 'app-filtros',
  imports: [FormsModule],
  template: `
    <div class="grid gap-2">
      <label class="sr-only" for="texto">Buscar en puesto, empresa o lugar</label>
      <input id="texto" class="campo" type="search" placeholder="Buscar puesto, empresa o lugar"
             [ngModel]="filtros().q" (ngModelChange)="cambio.emit({ q: $event })" />
      <label class="sr-only" for="busqueda">Búsqueda</label>
      <select id="busqueda" class="campo" [ngModel]="filtros().busqueda" (ngModelChange)="cambio.emit({ busqueda: $event })">
        <option [ngValue]="null">Todas las búsquedas</option>
        @for (b of busquedas(); track b.id) {
          <option [ngValue]="b.id">{{ b.nombre }}</option>
        }
      </select>
    </div>
    <div>
      <label class="etiqueta" for="minimo">Encaje mínimo: {{ filtros().min }}</label>
      <input id="minimo" type="range" min="0" max="90" step="10" class="w-full accent-e3"
             [ngModel]="filtros().min" (ngModelChange)="cambio.emit({ min: +$event })" />
    </div>
    <div class="-mx-1 flex flex-wrap gap-1" role="tablist" aria-label="Estado de las ofertas">
      @for (p of pestanas(); track p.valor) {
        <button type="button" role="tab" [attr.aria-selected]="filtros().estado === p.valor"
                class="rounded-full px-2.5 py-1 text-xs"
                [class]="filtros().estado === p.valor ? 'bg-tinta text-white' : 'text-grafito hover:bg-papel'"
                (click)="cambio.emit({ estado: p.valor })">
          {{ p.nombre }} <span class="opacity-70">{{ p.n }}</span>
        </button>
      }
    </div>
  `,
  host: { class: 'block space-y-3' },
})
export class FiltrosComponent {
  readonly filtros = input.required<Filtros>();
  readonly busquedas = input<Busqueda[]>([]);
  /** Ofertas por estado (`contarEstados`). */
  readonly estados = input<Record<string, number>>({});
  readonly cambio = output<Partial<Filtros>>();

  protected pestanas = computed(() => {
    const c = this.estados();
    const activas = Object.entries(c)
      .filter(([e]) => !e.startsWith('descartada') && !e.startsWith('enviada'))
      .reduce((s, [, n]) => s + n, 0);
    return [
      { valor: '', nombre: 'Activas', n: activas },
      ...ORDEN_ESTADOS.filter((e) => c[e]).map((e) => ({ valor: e, nombre: nombreEstado(e), n: c[e] })),
      { valor: 'descartada', nombre: 'Descartadas', n: c['descartada'] ?? 0 },
    ];
  });
}

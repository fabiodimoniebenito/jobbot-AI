import { Component, computed, inject, output, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Api } from '../api/api';
import { ejecutarRadar } from '../api/functions';
import { ConfigService } from '../nucleo/config.service';
import { TareasService, mensajeError } from '../nucleo/tareas.service';

/** "Buscar ofertas nuevas" (todas las búsquedas activas) con su resultado y el aviso si falta la clave de Adzuna. */
@Component({
  selector: 'app-buscar-nuevas',
  imports: [RouterLink],
  template: `
    <div class="flex flex-wrap items-center gap-2">
      <!-- la demo (D77) no busca en las fuentes: sus ofertas son inventadas -->
      @if (!demo()) {
        <button type="button" class="boton-fuerte" (click)="buscar()" [disabled]="buscando()">
          @if (buscando()) {
            <ng-container i18n>Buscando…</ng-container>
          } @else {
            <ng-container i18n>Buscar ofertas nuevas</ng-container>
          }
        </button>
      }
      <ng-content />
    </div>
    @if (config.config() && !config.config()!.adzuna_configurada && !demo()) {
      <p class="rounded-md bg-ocre-claro px-3 py-2 text-xs text-tinta" i18n>
        Falta tu clave de Adzuna: ponla en <a routerLink="/herramientas/ajustes" class="text-e3 underline">Ajustes</a>
        (gratis en developer.adzuna.com).
      </p>
    }
    @if (aviso()) {
      <p class="text-sm text-grafito" role="status">{{ aviso() }}</p>
    }
  `,
  host: { class: 'block space-y-3' },
})
export class BuscarNuevasComponent {
  private api = inject(Api);
  private tareas = inject(TareasService);
  protected config = inject(ConfigService);
  protected readonly demo = computed(() => this.config.config()?.demo === true);

  /** Ha terminado una búsqueda: la página debe recargar. */
  readonly hecho = output<void>();
  protected buscando = signal(false);
  protected aviso = signal<string | null>(null);

  constructor() {
    this.config.cargar().catch(() => undefined); // si la API no responde, ya lo dice la página
  }

  /** Para avisos de la página (p. ej. "Situar en el mapa"), en el mismo sitio. */
  avisar(texto: string) {
    this.aviso.set(texto);
  }

  protected async buscar() {
    this.buscando.set(true);
    this.aviso.set(null);
    try {
      const t = await this.tareas.seguir($localize`Buscando ofertas`, this.api.invoke(ejecutarRadar));
      const res = (t.resultado as { busqueda: string; nuevas?: number; error?: string }[]) ?? [];
      const nuevas = res.reduce((s, r) => s + (r.nuevas ?? 0), 0);
      const fallos = res.filter((r) => r.error).map((r) => `${r.busqueda}: ${r.error}`);
      this.aviso.set([nuevas === 1 ? $localize`1 oferta nueva.` : $localize`${nuevas}:n: ofertas nuevas.`, ...fallos].join(' '));
      this.hecho.emit();
    } catch (e) {
      this.aviso.set(mensajeError(e));
    } finally {
      this.buscando.set(false);
    }
  }
}

import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Api } from '../api/api';
import { verPrimerosPasos } from '../api/functions';
import { PrimerosPasos } from '../api/models';

/** Aviso en Ofertas mientras falte algo esencial (modelo o CV), con enlace a Primeros pasos. Sin redirigir. */
@Component({
  selector: 'app-aviso-primeros-pasos',
  imports: [RouterLink],
  template: `
    @if (faltan().length) {
      <p class="rounded-md bg-ocre-claro px-3 py-2 text-xs text-tinta">
        Antes de analizar ofertas te falta: {{ faltan().join(' y ') }}.
        <a routerLink="/primeros-pasos" class="text-e3 underline">Primeros pasos</a>
      </p>
    }
  `,
})
export class AvisoPrimerosPasosComponent implements OnInit {
  private api = inject(Api);
  private estado = signal<PrimerosPasos | null>(null);
  protected faltan = computed(() =>
    (this.estado()?.pasos ?? []).filter((p) => p.esencial && !p.hecho).map((p) => p.titulo.charAt(0).toLowerCase() + p.titulo.slice(1)),
  );

  async ngOnInit() {
    try {
      this.estado.set(await this.api.invoke(verPrimerosPasos));
    } catch {
      // es solo una pista: si no se puede comprobar, no se enseña (la página de Ofertas tiene su propio error)
    }
  }
}

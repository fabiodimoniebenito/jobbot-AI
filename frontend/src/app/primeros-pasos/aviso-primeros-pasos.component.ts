import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Api } from '../api/api';
import { verPrimerosPasos } from '../api/functions';
import { PrimerosPasos } from '../api/models';
import { textoPaso } from './textos';

/** Aviso en Ofertas mientras falte algo esencial (modelo o CV), con enlace a Primeros pasos. Sin redirigir. */
@Component({
  selector: 'app-aviso-primeros-pasos',
  imports: [RouterLink],
  template: `
    @if (faltan().length) {
      <p class="rounded-md bg-ocre-claro px-3 py-2 text-xs text-tinta">
        <ng-container i18n>Antes de analizar ofertas te falta: {{ faltan().join(y) }}.</ng-container>&ngsp;
        <a routerLink="/primeros-pasos" class="text-e3 underline" i18n>Primeros pasos</a>
      </p>
    }
  `,
})
export class AvisoPrimerosPasosComponent implements OnInit {
  private api = inject(Api);
  private estado = signal<PrimerosPasos | null>(null);
  protected readonly y = $localize` y `;
  protected faltan = computed(() =>
    (this.estado()?.pasos ?? []).filter((p) => p.esencial && !p.hecho).map((p) => {
        const titulo = textoPaso(p).titulo;
        return titulo.charAt(0).toLocaleLowerCase() + titulo.slice(1);
      }),
  );

  async ngOnInit() {
    try {
      this.estado.set(await this.api.invoke(verPrimerosPasos));
    } catch {
      // es solo una pista: si no se puede comprobar, no se enseña (la página de Ofertas tiene su propio error)
    }
  }
}

import { Component } from '@angular/core';
import { RouterLink } from '@angular/router';

/** Herramientas (D53): lo que no es repasar ofertas. */
@Component({
  selector: 'app-herramientas',
  imports: [RouterLink],
  template: `
    <div class="mx-auto max-w-4xl p-6">
      <h1 class="text-2xl font-semibold tracking-tight" i18n>Herramientas</h1>
      <ul class="mt-6 grid gap-4 sm:grid-cols-2">
        @for (h of herramientas; track h.ruta) {
          <li>
            <a [routerLink]="h.ruta" class="block h-full rounded-lg border border-linea bg-superficie p-5 hover:border-grafito">
              <h2 class="font-semibold">{{ h.nombre }}</h2>
              <p class="mt-1 text-sm text-grafito">{{ h.texto }}</p>
            </a>
          </li>
        }
      </ul>
    </div>
  `,
  host: { class: 'block h-full overflow-y-auto' },
})
export class HerramientasPage {
  protected readonly herramientas = [
    {
      ruta: '/guia',
      nombre: $localize`Cómo se usa`,
      texto: $localize`El recorrido de una oferta: la lista y su encaje, analizar, preparar el CV y la carta, y enviar.`,
    },
    {
      ruta: '/primeros-pasos',
      nombre: $localize`Primeros pasos`,
      texto: $localize`Qué falta para empezar (modelo, CV, fuentes, búsquedas) y dónde se arregla cada cosa.`,
    },
    {
      ruta: '/herramientas/busquedas',
      nombre: $localize`Búsquedas`,
      texto: $localize`Qué ofertas trae el radar: palabras, lugar, radio y CV de cada búsqueda.`,
    },
    {
      ruta: '/herramientas/empresas',
      nombre: $localize`Empresas`,
      texto: $localize`Páginas de empleo de empresas concretas (Greenhouse, Lever, Ashby, Personio, Teamtailor), filtradas con tus búsquedas.`,
    },
    {
      ruta: '/herramientas/gmail',
      nombre: $localize`Gmail`,
      texto: $localize`Lee tus alertas de empleo de una etiqueta de Gmail y las puntúa (lo mismo que py jobbot.py scan).`,
    },
    {
      ruta: '/herramientas/rapido',
      nombre: $localize`Adaptación rápida`,
      texto: $localize`Un CV y una oferta suelta: carta, CV en PDF y lo que te falta, sin guardar nada.`,
    },
    {
      ruta: '/herramientas/ajustes',
      nombre: $localize`Ajustes`,
      texto: $localize`Modelo y su clave, claves de Adzuna, Jooble y Gmail, puntuación mínima y mapa, sin tocar el .env.`,
    },
  ];
}

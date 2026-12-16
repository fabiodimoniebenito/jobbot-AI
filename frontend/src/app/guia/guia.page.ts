import { Component, computed, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { ConfigService } from '../nucleo/config.service';
import { colorEncaje } from '../nucleo/encaje';

/** Cómo se usa (D80): el recorrido de una oferta, de la lista al envío. En la demo, además, qué se puede probar. */
@Component({
  selector: 'app-guia',
  imports: [RouterLink],
  template: `
    <article class="mx-auto max-w-3xl p-6">
      <h1 class="text-2xl font-semibold tracking-tight" i18n>Cómo se usa jobbot</h1>
      <p class="mt-1 max-w-prose text-sm text-grafito" i18n>
        jobbot reúne ofertas de empleo, las puntúa según tu CV y, en las que eliges, te prepara un CV en PDF y una carta
        adaptados. Tú revisas y decides qué se envía. Este es el recorrido de una oferta, de la lista al envío.
      </p>

      @if (demo()) {
        <section class="mt-5 rounded-lg border border-linea bg-acento-suave p-4 text-sm" aria-labelledby="guia-demo">
          <h2 id="guia-demo" class="font-semibold" i18n>En esta demo</h2>
          <p class="mt-1" i18n>
            Las ofertas y el CV son inventados y las respuestas salen de reglas fijas, sin IA. Puedes
            <strong>analizar</strong>, <strong>preparar</strong> y <strong>descartar</strong> ofertas y verlas en el mapa.
            Buscar ofertas nuevas, enviar, subir CVs y los ajustes están desactivados, y los cambios se borran al cabo de
            un rato.
          </p>
          <a routerLink="/ofertas" class="boton-principal mt-3 inline-block" i18n>Probar con las ofertas</a>
        </section>
      }

      <ol class="mt-6 space-y-4">
        <li class="flex gap-3 rounded-lg border border-linea bg-superficie p-4">
          <span class="numero" aria-hidden="true">1</span>
          <div class="min-w-0 flex-1">
            <h2 class="font-semibold" i18n>Mira la lista de ofertas</h2>
            <p class="mt-1 text-sm text-grafito" i18n>
              En <a routerLink="/ofertas" class="enlace">Ofertas</a> cada oferta lleva una nota de encaje de 0 a 100: cuánto
              se parece a tu CV. Cuanto más oscuro el color, mejor encaja:
            </p>
            <ul class="mt-2 flex flex-wrap gap-2 text-xs">
              <li class="flex items-center gap-1.5">
                <span class="size-3 rounded-full" [style.background]="colores.alto" aria-hidden="true"></span>
                <ng-container i18n>alto, 70 o más</ng-container>
              </li>
              <li class="flex items-center gap-1.5">
                <span class="size-3 rounded-full" [style.background]="colores.medio" aria-hidden="true"></span>
                <ng-container i18n>medio, de 40 a 69</ng-container>
              </li>
              <li class="flex items-center gap-1.5">
                <span class="size-3 rounded-full" [style.background]="colores.bajo" aria-hidden="true"></span>
                <ng-container i18n>bajo, menos de 40</ng-container>
              </li>
            </ul>
            <p class="mt-2 text-sm text-grafito" i18n>
              Al principio la nota es el <strong>encaje rápido</strong>: compara las competencias de tu CV con el texto de
              la oferta, sin IA. Cuando analizas una oferta, pasa a ser la nota del modelo.
            </p>
          </div>
        </li>

        <li class="flex gap-3 rounded-lg border border-linea bg-superficie p-4">
          <span class="numero" aria-hidden="true">2</span>
          <div class="min-w-0 flex-1">
            <h2 class="font-semibold" i18n>Filtra y ordena</h2>
            <p class="mt-1 text-sm text-grafito" i18n>
              Filtra por búsqueda guardada, nivel de encaje, ubicación o modalidad (remoto, híbrido), o escribe una palabra
              para buscar en el puesto, la empresa o la descripción. Ordena por mejor encaje o por las más recientes. Los
              filtros quedan en la dirección de la página: puedes guardarla o compartirla, y el mapa usa los mismos.
            </p>
          </div>
        </li>

        <li class="flex gap-3 rounded-lg border border-linea bg-superficie p-4">
          <span class="numero" aria-hidden="true">3</span>
          <div class="min-w-0 flex-1">
            <h2 class="font-semibold" i18n>Abre una oferta y analízala</h2>
            <p class="mt-1 text-sm text-grafito" i18n>
              Al pulsar una oferta se abre su ficha: por qué encaja, qué competencias tuyas pide y la descripción. Con
              <strong>Analizar con el modelo</strong>, el modelo lee la oferta entera y le pone una nota con su motivo. Si
              la nota no llega al mínimo, es un puesto senior o pide más experiencia de la que admite el filtro, la
              descarta (puedes recuperarla).
            </p>
          </div>
        </li>

        <li class="flex gap-3 rounded-lg border border-linea bg-superficie p-4">
          <span class="numero" aria-hidden="true">4</span>
          <div class="min-w-0 flex-1">
            <h2 class="font-semibold" i18n>Prepara el CV y la carta</h2>
            <p class="mt-1 text-sm text-grafito" i18n>
              <strong>Preparar CV y carta</strong> comprueba que la oferta sigue publicada y genera un CV en PDF adaptado a
              ella y una carta de presentación. El CV no inventa nada: solo cambia el orden de tus competencias y la última
              frase del perfil, siempre con datos de tu CV. Debajo verás lo que pide la oferta y no está en tu CV.
            </p>
          </div>
        </li>

        <li class="flex gap-3 rounded-lg border border-linea bg-superficie p-4">
          <span class="numero" aria-hidden="true">5</span>
          <div class="min-w-0 flex-1">
            <h2 class="font-semibold" i18n>Revisa y envía</h2>
            <p class="mt-1 text-sm text-grafito" i18n>
              Las ofertas preparadas esperan en <a routerLink="/enviar" class="enlace">Para enviar</a>. Abre el PDF, retoca
              la carta si quieres y pulsa <strong>Enviar ahora</strong>: jobbot te pide confirmación antes de mandar nada.
              Si la enviaste por tu cuenta, pulsa <strong>La envié yo</strong>.
            </p>
          </div>
        </li>

        <li class="flex gap-3 rounded-lg border border-linea bg-superficie p-4">
          <span class="numero" aria-hidden="true">6</span>
          <div class="min-w-0 flex-1">
            <h2 class="font-semibold" i18n>Descarta lo que no te interesa</h2>
            <p class="mt-1 text-sm text-grafito" i18n>
              <strong>Descartar</strong> quita la oferta de la lista, pero no la borra: en la pestaña «Descartadas»
              la encuentras y la devuelves a la lista con <strong>Recuperar la oferta</strong>.
            </p>
          </div>
        </li>

        <li class="flex gap-3 rounded-lg border border-linea bg-superficie p-4">
          <span class="numero" aria-hidden="true">7</span>
          <div class="min-w-0 flex-1">
            <h2 class="font-semibold" i18n>Míralas en el mapa</h2>
            <p class="mt-1 text-sm text-grafito" i18n>
              El <a routerLink="/mapa" class="enlace">Mapa</a> enseña las mismas ofertas, con los mismos filtros, según
              dónde están. Al acercarte, los grupos se separan; un grupo en un solo punto abre la lista de sus ofertas.
            </p>
          </div>
        </li>
      </ol>

      <section class="mt-8" aria-labelledby="guia-propio">
        <h2 id="guia-propio" class="text-lg font-semibold" i18n>Con tus propios datos</h2>
        <p class="mt-1 max-w-prose text-sm text-grafito" i18n>
          Instalado en tu equipo, <a routerLink="/primeros-pasos" class="enlace">Primeros pasos</a> te dice qué falta:
          elegir el modelo (Anthropic u Ollama, en tu equipo), subir tu CV en <a routerLink="/cvs" class="enlace">Mis
          CVs</a> y crear una búsqueda. En <a routerLink="/herramientas" class="enlace">Herramientas</a> están las
          búsquedas, las páginas de empleo de empresas, las alertas de Gmail, la adaptación rápida y los ajustes.
        </p>
        <p class="mt-2 max-w-prose text-sm text-grafito" i18n>
          En <a routerLink="/semilla" class="enlace">Semilla</a> están las empresas que acaban de cerrar una ronda Pre-Seed
          o Seed: «Actualizar» trae las nuevas, «Buscar su página de empleo» lee su web y «Vigilar todas sus ofertas» la
          añade a Empresas con su propio filtro, sin depender de tus búsquedas. Con «Elegir cuáles» lo acotas por
          palabras, país o remoto.
        </p>
      </section>
    </article>
  `,
  styles: `
    .numero {
      display: grid;
      place-items: center;
      flex-shrink: 0;
      width: 1.75rem;
      height: 1.75rem;
      border-radius: 9999px;
      background: var(--color-acento);
      color: white;
      font-size: 0.875rem;
      font-weight: 600;
    }
    .enlace {
      color: var(--color-e3);
      text-decoration: underline;
    }
  `,
  host: { class: 'block h-full overflow-y-auto' },
})
export class GuiaPage {
  private config = inject(ConfigService);
  protected readonly demo = computed(() => this.config.config()?.demo === true);
  protected readonly colores = { alto: colorEncaje(80), medio: colorEncaje(50), bajo: colorEncaje(20) };
}

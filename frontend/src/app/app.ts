import { Component, computed, inject } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { cambiarIdioma, idiomaActual } from './nucleo/idioma';
import { TareasService } from './nucleo/tareas.service';
import { cambiarTema, tema } from './nucleo/tema';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  templateUrl: './app.html',
})
export class App {
  protected tareas = inject(TareasService);
  /** El idioma al que cambia el botón de la cabecera; su rótulo, en ese idioma. */
  protected readonly otro = idiomaActual() === 'en' ? 'es' : 'en';
  protected readonly rotulo =
    this.otro === 'en'
      ? $localize`:Va en inglés en los dos idiomas:Switch to English`
      : $localize`:Va en español en los dos idiomas:Cambiar a español`;

  protected readonly oscuro = computed(() => tema() === 'oscuro');
  protected readonly rotuloTema = computed(() =>
    this.oscuro() ? $localize`Cambiar a modo claro` : $localize`Cambiar a modo oscuro`,
  );

  protected cambiar() {
    cambiarIdioma(this.otro);
  }

  protected alternarTema() {
    cambiarTema(this.oscuro() ? 'claro' : 'oscuro');
  }
}

import { Component, computed, inject } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { ConfigService } from './nucleo/config.service';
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
  private config = inject(ConfigService);
  /** La demo pública (D77): un aviso fijo bajo la cabecera. */
  protected readonly demo = computed(() => this.config.config()?.demo === true);

  constructor() {
    // si falla, cada página enseña su propio error al pedir la configuración
    this.config.cargar().catch(() => undefined);
  }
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

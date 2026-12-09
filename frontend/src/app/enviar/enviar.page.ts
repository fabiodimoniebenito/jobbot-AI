import { Component, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Api } from '../api/api';
import { listarOfertas } from '../api/functions';
import { OfertaResumen } from '../api/models';
import { colorEncaje, fechaCorta, lugarOferta, nota } from '../nucleo/encaje';
import { mensajeError } from '../nucleo/tareas.service';
import { FichaComponent } from '../radar/ficha.component';

/** Para enviar (D69): las ofertas con el CV preparado que aún no se han enviado ni descartado, sin los filtros de la
 * lista (encaje, ciudad...), para que no se pierda ninguna. */
@Component({
  selector: 'app-enviar',
  imports: [RouterLink, FichaComponent],
  templateUrl: './enviar.page.html',
  host: { class: 'block h-full' },
})
export class EnviarPage {
  private api = inject(Api);

  protected ofertas = signal<OfertaResumen[]>([]);
  protected total = signal(0);
  protected cargando = signal(true);
  protected error = signal<string | null>(null);
  protected abierta = signal<string | null>(null);
  /** Número de la última carga: la respuesta de una anterior se descarta. */
  private peticion = 0;

  protected readonly nota = nota;
  protected readonly color = colorEncaje;
  protected readonly fecha = fechaCorta;
  protected readonly lugar = lugarOferta;
  protected readonly sinEmpresa = $localize`Empresa sin indicar`;

  constructor() {
    this.cargar();
  }

  protected async cargar() {
    const mia = ++this.peticion;
    this.cargando.set(true);
    try {
      const pagina = await this.api.invoke(listarOfertas, { borrador: true, orden: 'fecha', limite: 1000 });
      if (mia !== this.peticion) return;
      this.ofertas.set(pagina.elementos);
      this.total.set(pagina.total);
      this.error.set(null);
    } catch (e) {
      if (mia !== this.peticion) return;
      this.error.set(mensajeError(e));
    } finally {
      if (mia === this.peticion) this.cargando.set(false);
    }
  }
}

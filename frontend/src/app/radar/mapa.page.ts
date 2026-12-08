import { Component, computed, effect, inject, signal, viewChild } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Api } from '../api/api';
import {
  contarEstados,
  contarUbicaciones,
  listarBusquedas,
  listarOfertas,
  puntosOfertas,
  ubicar,
  verOferta,
} from '../api/functions';
import { Busqueda, ConfigWeb, Punto, Ubicaciones } from '../api/models';
import { ConfigService } from '../nucleo/config.service';
import { TareasService, mensajeError } from '../nucleo/tareas.service';
import { BuscarNuevasComponent } from '../ofertas/buscar-nuevas.component';
import { Filtros, hayLugar, paraApi } from '../ofertas/filtros';
import { FiltrosComponent } from '../ofertas/filtros.component';
import { FiltrosService } from '../ofertas/filtros.service';
import { FichaComponent } from './ficha.component';
import { MapaComponent } from './mapa.component';

/** Mapa (vista secundaria, D53): las ofertas con posición de la zona visible, con los mismos filtros que la lista. */
@Component({
  selector: 'app-mapa-page',
  imports: [RouterLink, MapaComponent, FichaComponent, FiltrosComponent, BuscarNuevasComponent],
  templateUrl: './mapa.page.html',
  host: { class: 'block h-full' },
})
export class MapaPage {
  private api = inject(Api);
  protected url = inject(FiltrosService);
  private tareas = inject(TareasService);
  private configuracion = inject(ConfigService);

  private mapa = viewChild(MapaComponent);
  private buscador = viewChild(BuscarNuevasComponent);

  protected filtros = this.url.filtros;
  protected oferta = this.url.oferta;

  protected config = signal<ConfigWeb | null>(null);
  protected busquedas = signal<Busqueda[]>([]);
  protected estados = signal<Record<string, number>>({});
  protected ubicaciones = signal<Ubicaciones | null>(null);
  /** "oeste,sur,este,norte" de lo que se ve; null hasta que el mapa arranca. */
  protected zona = signal<string | null>(null);
  protected enMapa = signal<Punto[]>([]);
  protected totalEnZona = signal(0);
  /** Hay más puntos de los que se pintan (tope de la API): solo salen los de mejor encaje. */
  protected truncado = signal(false);
  protected remotas = signal(0);
  protected sinUbicar = signal(0);
  protected tituloUbicar = computed(() => $localize`${this.sinUbicar()}:n: ofertas tienen ciudad pero no posición en el mapa`);
  // dos errores distintos: una carga correcta no debe borrar el fallo de arranque
  private errorInicio = signal<string | null>(null);
  private errorCarga = signal<string | null>(null);
  protected error = computed(() => this.errorInicio() ?? this.errorCarga());

  private espera?: ReturnType<typeof setTimeout>;
  /** Número de la última consulta pedida: las respuestas de una anterior se descartan. */
  private peticion = 0;

  constructor() {
    // cualquier cambio de filtro o de zona recarga, con una pequeña espera para no llamar en cada tecla
    effect(() => {
      const f = this.filtros();
      const zona = this.zona();
      clearTimeout(this.espera);
      this.peticion++; // lo que esté en vuelo ya no vale para estos filtros
      this.espera = setTimeout(() => this.cargar(f, zona), 250);
    });
    this.iniciar();
  }

  private async iniciar() {
    // si se llega con una oferta abierta (botón "Mapa" de la lista), el mapa va a ella
    const abierta = this.oferta();
    try {
      this.config.set(await this.configuracion.cargar());
      this.busquedas.set(await this.api.invoke(listarBusquedas));
      if (abierta) {
        const o = await this.api.invoke(verOferta, { ident: abierta });
        if (this.oferta() === abierta) this.mapa()?.centrar(o); // se pudo elegir otra mientras llegaba
      }
    } catch (e) {
      this.errorInicio.set(`No llego a la API: ${mensajeError(e)}. ¿Está arrancado "py jobbot.py web"?`);
    }
  }

  private async cargar(f: Filtros, zona: string | null) {
    const filtros = paraApi(f);
    const mia = ++this.peticion;
    try {
      // las remotas que no salen en el mapa: si hay un filtro de ubicación sin "Remoto", ninguna entra en la vista
      const sinLugar = { ...filtros, ciudad: [], sin_ubicacion: false, hibrido: false };
      const [mapa, remotas, sinUbicar, ubicaciones, estados] = await Promise.all([
        zona
          ? this.api.invoke(puntosOfertas, { ...filtros, bbox: zona })
          : Promise.resolve({ total: 0, puntos: [], truncado: false }),
        hayLugar(f) && !f.remoto
          ? Promise.resolve({ total: 0, elementos: [] })
          : this.api.invoke(listarOfertas, { ...sinLugar, remoto: true, limite: 1 }),
        this.api.invoke(listarOfertas, { ...filtros, remoto: false, en_mapa: false, limite: 1 }),
        this.api.invoke(contarUbicaciones, filtros),
        this.api.invoke(contarEstados),
      ]);
      if (mia !== this.peticion) return;
      this.enMapa.set(mapa.puntos);
      this.totalEnZona.set(mapa.total);
      this.truncado.set(mapa.truncado);
      this.remotas.set(remotas.total);
      this.ubicaciones.set(ubicaciones);
      this.sinUbicar.set(sinUbicar.total);
      this.estados.set(estados);
      this.errorCarga.set(null);
    } catch (e) {
      if (mia !== this.peticion) return;
      this.errorCarga.set(mensajeError(e));
    }
  }

  protected recargar() {
    this.cargar(this.filtros(), this.zona());
  }

  protected async ubicar() {
    try {
      const t = await this.tareas.seguir($localize`Situando ofertas en el mapa`, this.api.invoke(ubicar));
      const r = t.resultado as { ubicadas: number; revisadas: number; en_curso?: boolean };
      this.buscador()?.avisar(
        r.en_curso
          ? $localize`Ya se estaban situando ofertas: se añaden en cuanto termine.`
          : $localize`${r.ubicadas}:ubicadas: de ${r.revisadas}:revisadas: ofertas situadas en el mapa.`,
      );
      this.recargar();
    } catch (e) {
      this.buscador()?.avisar(mensajeError(e));
    }
  }
}

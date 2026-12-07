import { Component, computed, effect, inject, signal, viewChild } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { Api } from '../api/api';
import { contarEstados, listarBusquedas, listarOfertas, ubicar, verOferta } from '../api/functions';
import { Busqueda, ConfigWeb, OfertaResumen } from '../api/models';
import { ConfigService } from '../nucleo/config.service';
import { TareasService, mensajeError } from '../nucleo/tareas.service';
import { BuscarNuevasComponent } from '../ofertas/buscar-nuevas.component';
import { Filtros, aParams, leerFiltros, mismosFiltros, paraApi } from '../ofertas/filtros';
import { FiltrosComponent } from '../ofertas/filtros.component';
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
  private router = inject(Router);
  private route = inject(ActivatedRoute);
  private tareas = inject(TareasService);
  private configuracion = inject(ConfigService);

  private mapa = viewChild(MapaComponent);
  private buscador = viewChild(BuscarNuevasComponent);

  private params = toSignal(this.route.queryParams, { initialValue: this.route.snapshot.queryParams });
  protected filtros = computed(() => leerFiltros(this.params()), { equal: mismosFiltros });
  protected oferta = computed(() => (this.params()['oferta'] as string | undefined) || null);

  protected config = signal<ConfigWeb | null>(null);
  protected busquedas = signal<Busqueda[]>([]);
  protected estados = signal<Record<string, number>>({});
  /** "oeste,sur,este,norte" de lo que se ve; null hasta que el mapa arranca. */
  protected zona = signal<string | null>(null);
  protected enMapa = signal<OfertaResumen[]>([]);
  protected totalEnZona = signal(0);
  protected remotas = signal(0);
  protected sinUbicar = signal(0);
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
        this.mapa()?.centrar(o);
      }
    } catch (e) {
      this.errorInicio.set(`No llego a la API: ${mensajeError(e)}. ¿Está arrancado "py jobbot.py web"?`);
    }
  }

  private async cargar(f: Filtros, zona: string | null) {
    const filtros = paraApi(f);
    const mia = ++this.peticion;
    try {
      const [mapa, remotas, sinUbicar, estados] = await Promise.all([
        zona
          ? this.api.invoke(listarOfertas, { ...filtros, bbox: zona, en_mapa: true, limite: 1000, orden: 'encaje' })
          : Promise.resolve({ total: 0, elementos: [] }),
        this.api.invoke(listarOfertas, { ...filtros, remoto: true, limite: 1 }),
        this.api.invoke(listarOfertas, { ...filtros, remoto: false, en_mapa: false, limite: 1 }),
        this.api.invoke(contarEstados),
      ]);
      if (mia !== this.peticion) return;
      this.enMapa.set(mapa.elementos);
      this.totalEnZona.set(mapa.total);
      this.remotas.set(remotas.total);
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

  protected cambiar(c: Partial<Filtros>) {
    this.router.navigate([], { queryParams: aParams(c), queryParamsHandling: 'merge', replaceUrl: true });
  }

  protected abrir(id: string) {
    this.router.navigate([], { queryParams: { oferta: id }, queryParamsHandling: 'merge' });
  }

  protected cerrarFicha() {
    this.router.navigate([], { queryParams: { oferta: null }, queryParamsHandling: 'merge' });
  }

  protected async ubicar() {
    try {
      const t = await this.tareas.seguir('Situando ofertas en el mapa', this.api.invoke(ubicar));
      const r = t.resultado as { ubicadas: number; revisadas: number };
      this.buscador()?.avisar(`${r.ubicadas} de ${r.revisadas} ofertas situadas en el mapa.`);
      this.recargar();
    } catch (e) {
      this.buscador()?.avisar(mensajeError(e));
    }
  }
}

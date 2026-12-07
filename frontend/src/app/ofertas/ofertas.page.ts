import { Component, computed, effect, inject, signal } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { Api } from '../api/api';
import { contarEstados, listarBusquedas, listarOfertas } from '../api/functions';
import { Busqueda, OfertaResumen } from '../api/models';
import { colorEncaje, nombreEstado, nota, salario } from '../nucleo/encaje';
import { mensajeError } from '../nucleo/tareas.service';
import { FichaComponent } from '../radar/ficha.component';
import { BuscarNuevasComponent } from './buscar-nuevas.component';
import { Filtros, aParams, leerFiltros, mismosFiltros, paraApi } from './filtros';
import { FiltrosComponent } from './filtros.component';

/** Cuántas ofertas trae la lista de una vez (la paginación llega en R2). */
const LIMITE = 100;

/** Ofertas (vista principal, D53): todas las que cumplen los filtros, con o sin posición en el mapa. */
@Component({
  selector: 'app-ofertas',
  imports: [RouterLink, FiltrosComponent, BuscarNuevasComponent, FichaComponent],
  templateUrl: './ofertas.page.html',
  host: { class: 'block h-full' },
})
export class OfertasPage {
  private api = inject(Api);
  private router = inject(Router);
  private route = inject(ActivatedRoute);

  private params = toSignal(this.route.queryParams, { initialValue: this.route.snapshot.queryParams });
  /** Solo cambia si cambia algún filtro (abrir una ficha no recarga la lista). */
  protected filtros = computed(() => leerFiltros(this.params()), { equal: mismosFiltros });
  /** ?oferta=<id>: la ficha abierta. */
  protected oferta = computed(() => (this.params()['oferta'] as string | undefined) || null);

  protected busquedas = signal<Busqueda[]>([]);
  protected estados = signal<Record<string, number>>({});
  protected ofertas = signal<OfertaResumen[]>([]);
  protected total = signal(0);
  protected cargando = signal(true);
  protected error = signal<string | null>(null);

  protected readonly nota = nota;
  protected readonly color = colorEncaje;
  protected readonly nombreEstado = nombreEstado;
  protected readonly salario = salario;

  private espera?: ReturnType<typeof setTimeout>;

  constructor() {
    // un cambio de filtro recarga, con una pequeña espera para no llamar en cada tecla
    effect(() => {
      const f = this.filtros();
      clearTimeout(this.espera);
      this.espera = setTimeout(() => this.cargar(f), 250);
    });
    this.api.invoke(listarBusquedas).then(
      (b) => this.busquedas.set(b),
      (e) => this.error.set(`No llego a la API: ${mensajeError(e)}. ¿Está arrancado "py jobbot.py web"?`),
    );
  }

  private async cargar(f: Filtros) {
    try {
      const [pagina, estados] = await Promise.all([
        this.api.invoke(listarOfertas, { ...paraApi(f), orden: 'encaje', limite: LIMITE }),
        this.api.invoke(contarEstados),
      ]);
      this.ofertas.set(pagina.elementos);
      this.total.set(pagina.total);
      this.estados.set(estados);
      this.error.set(null);
    } catch (e) {
      this.error.set(mensajeError(e));
    } finally {
      this.cargando.set(false);
    }
  }

  protected recargar() {
    this.cargar(this.filtros());
  }

  /** Los filtros se reemplazan en el historial; abrir una ficha sí deja entrada (el botón Atrás la cierra). */
  protected cambiar(c: Partial<Filtros>) {
    this.router.navigate([], { queryParams: aParams(c), queryParamsHandling: 'merge', replaceUrl: true });
  }

  protected abrir(id: string) {
    this.router.navigate([], { queryParams: { oferta: id }, queryParamsHandling: 'merge' });
  }

  protected cerrarFicha() {
    this.router.navigate([], { queryParams: { oferta: null }, queryParamsHandling: 'merge' });
  }

  protected lugar(o: OfertaResumen): string {
    if (o.remoto) return 'En remoto';
    return o.ciudad || o.ubicacion || 'Sin ubicación';
  }

  protected enMapa(o: OfertaResumen): boolean {
    return o.lat != null && o.lon != null;
  }
}

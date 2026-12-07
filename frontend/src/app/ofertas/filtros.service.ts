import { Injectable, computed, inject } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router } from '@angular/router';
import { Filtros, SIN_FILTROS, aParams, leerFiltros, mismosFiltros } from './filtros';

/** Único que lee y escribe los filtros en la URL; la lista y el mapa los leen de aquí (D53, D54). */
@Injectable({ providedIn: 'root' })
export class FiltrosService {
  private router = inject(Router);
  // los query params son de toda la URL: la ruta raíz los ve igual que la página
  private route = inject(ActivatedRoute);
  private params = toSignal(this.route.queryParams, { initialValue: this.route.snapshot.queryParams });

  /** Solo cambia si cambia algún filtro (abrir una ficha no recarga la lista). */
  readonly filtros = computed(() => leerFiltros(this.params()), { equal: mismosFiltros });
  /** ?oferta=<id>: la ficha abierta. */
  readonly oferta = computed(() => {
    const o = this.params()['oferta'];
    return typeof o === 'string' && o ? o : null;
  });

  /** Los filtros se reemplazan en el historial; abrir una ficha sí deja entrada (el botón Atrás la cierra). */
  cambiar(c: Partial<Filtros>) {
    this.router.navigate([], { queryParams: aParams(c), queryParamsHandling: 'merge', replaceUrl: true });
  }

  /** Vuelve a los filtros por defecto; la ficha abierta se queda. */
  limpiar() {
    this.cambiar(SIN_FILTROS);
  }

  abrir(id: string) {
    this.router.navigate([], { queryParams: { oferta: id }, queryParamsHandling: 'merge' });
  }

  cerrar() {
    this.router.navigate([], { queryParams: { oferta: null }, queryParamsHandling: 'merge' });
  }
}

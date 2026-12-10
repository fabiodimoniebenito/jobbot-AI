import { Component, DestroyRef, computed, effect, inject, input, output, signal, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Busqueda, CiudadContada, Ubicaciones } from '../api/models';
import { ORDEN_ESTADOS, nombreEstado, nombrePais } from '../nucleo/encaje';
import { idiomaActual } from '../nucleo/idioma';
import { Filtros, NIVELES, Nivel, Orden } from './filtros';

/** Cuántas ciudades se ven como botón; el resto va en "Más…". */
const VISIBLES = 8;

const NOMBRE_NIVEL: Record<Nivel, string> = { alto: $localize`Alto`, medio: $localize`Medio`, bajo: $localize`Bajo` };
const RANGO_NIVEL: Record<Nivel, string> = {
  alto: $localize`70 o más`,
  medio: $localize`de 40 a 69`,
  bajo: $localize`menos de 40`,
};

/** Panel de filtros, el mismo en la lista y en el mapa. No guarda estado: la página los lleva a la URL. */
@Component({
  selector: 'app-filtros',
  imports: [FormsModule],
  templateUrl: './filtros.component.html',
  host: { class: 'block' },
})
export class FiltrosComponent {
  readonly filtros = input.required<Filtros>();
  readonly busquedas = input<Busqueda[]>([]);
  /** Ofertas por estado (`contarEstados`). */
  readonly estados = input<Record<string, number>>({});
  /** Botones de ubicación con su número (`contarUbicaciones`); null mientras carga. */
  readonly ubicaciones = input<Ubicaciones | null>(null);
  /** El orden solo tiene sentido en la lista. */
  readonly conOrden = input(false);
  /** `columna`: panel lateral (mapa). `horizontal`: tarjeta encima de la lista, con botones en vez de desplegables (D74). */
  readonly disposicion = input<'columna' | 'horizontal'>('columna');
  readonly cambio = output<Partial<Filtros>>();
  readonly limpiar = output<void>();

  protected readonly niveles = NIVELES;
  protected readonly nombreNivel = NOMBRE_NIVEL;
  protected readonly rangoNivel = RANGO_NIVEL;
  protected readonly nombrePais = nombrePais;

  /** En pantallas estrechas los filtros (salvo el buscador) van plegados; en md y más, siempre a la vista. */
  protected abierto = signal(false);

  /** Cuántos filtros hay puestos, sin contar el texto (que se ve siempre): para el botón "Filtros". */
  protected activos = computed(() => {
    const f = this.filtros();
    const encajeDistinto = f.encaje.length !== 2 || !f.encaje.includes('alto') || !f.encaje.includes('medio');
    return (
      f.ciudades.length +
      f.paises.length +
      [f.remoto, f.hibrido, f.sinUbicacion, !!f.busqueda, !!f.estado, encajeDistinto, f.orden !== 'encaje'].filter(Boolean)
        .length
    );
  });

  /** Texto del buscador de "Más…" (solo filtra la lista de ciudades, no las ofertas). */
  protected buscarCiudad = signal('');
  private espera?: ReturnType<typeof setTimeout>;
  /** Último texto que emitió el buscador. */
  private enviado: string | null = null;

  constructor() {
    inject(DestroyRef).onDestroy(() => clearTimeout(this.espera));
    // si el texto cambia desde fuera (botón Atrás, otra pestaña de la app) mientras se teclea, manda la URL
    // (el texto que emitimos nosotros no cuenta: si no, se perdería lo tecleado justo después)
    effect(() => {
      const q = this.filtros().q;
      untracked(() => {
        if (q !== this.enviado) clearTimeout(this.espera);
      });
    });
  }

  protected pestanas = computed(() => {
    const c = this.estados();
    const activas = Object.entries(c)
      .filter(([e]) => !e.startsWith('descartada') && !e.startsWith('enviada'))
      .reduce((s, [, n]) => s + n, 0);
    return [
      { valor: '', nombre: $localize`Activas`, n: activas },
      ...ORDEN_ESTADOS.filter((e) => c[e]).map((e) => ({ valor: e, nombre: nombreEstado(e), n: c[e] })),
      { valor: 'descartada', nombre: $localize`Descartadas`, n: c['descartada'] ?? 0 },
    ];
  });

  /** Ciudades de los países elegidos (o de todos), de más a menos ofertas. */
  private ciudades = computed(() => {
    const paises = this.filtros().paises;
    const todas = this.ubicaciones()?.ciudades ?? [];
    return paises.length ? todas.filter((c) => c.pais && paises.includes(c.pais)) : todas;
  });

  /** Las 8 con más ofertas y, además, las elegidas aunque tengan menos (para que se vea qué filtra). */
  protected visibles = computed(() => {
    const elegidas = this.filtros().ciudades;
    const arriba = this.ciudades().slice(0, VISIBLES);
    const extra = elegidas
      .filter((n) => !arriba.some((c) => c.ciudad === n))
      .map((n) => this.ciudades().find((c) => c.ciudad === n) ?? { ciudad: n, pais: null, n: 0 });
    return [...arriba, ...extra];
  });

  /** El resto, por país, para "Más…". */
  protected resto = computed(() => {
    const visibles = new Set(this.visibles().map((c) => c.ciudad));
    const texto = this.buscarCiudad().trim().toLocaleLowerCase(idiomaActual());
    const grupos = new Map<string, CiudadContada[]>();
    for (const c of this.ciudades()) {
      if (visibles.has(c.ciudad) || (texto && !c.ciudad.toLocaleLowerCase(idiomaActual()).includes(texto))) continue;
      const pais = c.pais ?? '';
      grupos.set(pais, [...(grupos.get(pais) ?? []), c]);
    }
    return [...grupos.entries()].map(([pais, ciudades]) => ({ pais, ciudades }));
  });

  protected cuantasMas = computed(() => Math.max(0, this.ciudades().length - VISIBLES));

  /** Los países solo se enseñan si hay más de uno (o si ya hay uno elegido). */
  protected paises = computed(() => {
    const p = this.ubicaciones()?.paises ?? [];
    return p.length > 1 || this.filtros().paises.length ? p : [];
  });

  protected hayFiltros = computed(() => !!this.filtros().q.trim() || this.activos() > 0);

  /** El buscador espera 300 ms sin teclear antes de filtrar. */
  protected teclear(q: string) {
    clearTimeout(this.espera);
    this.espera = setTimeout(() => {
      this.enviado = q;
      this.cambio.emit({ q });
    }, 300);
  }

  /** Limpiar cancela lo que se estaba tecleando: si no, volvería a filtrar 300 ms después. */
  protected limpiarTodo(texto: HTMLInputElement) {
    clearTimeout(this.espera);
    texto.value = '';
    this.limpiar.emit();
  }

  protected alternarCiudad(ciudad: string) {
    const actuales = this.filtros().ciudades;
    this.cambio.emit({
      ciudades: actuales.includes(ciudad) ? actuales.filter((c) => c !== ciudad) : [...actuales, ciudad],
    });
  }

  protected alternarPais(pais: string) {
    const actuales = this.filtros().paises;
    this.cambio.emit({ paises: actuales.includes(pais) ? actuales.filter((p) => p !== pais) : [...actuales, pais] });
  }

  protected alternarNivel(n: Nivel) {
    const actuales = this.filtros().encaje;
    if (actuales.includes(n) && actuales.length === 1) return; // siempre queda al menos uno
    this.cambio.emit({ encaje: actuales.includes(n) ? actuales.filter((x) => x !== n) : [...actuales, n] });
  }

  /** "Todas" en el encaje: los tres niveles a la vez. */
  protected todosNiveles = computed(() => NIVELES.every((n) => this.filtros().encaje.includes(n)));

  protected verTodosNiveles() {
    this.cambio.emit({ encaje: [...NIVELES] });
  }

  /** En horizontal, con "Todos" marcado, pulsar un nivel deja solo ese; si no, lo suma o lo quita. */
  protected pulsarNivel(n: Nivel) {
    if (this.disposicion() === 'horizontal' && this.todosNiveles()) this.cambio.emit({ encaje: [n] });
    else this.alternarNivel(n);
  }

  protected ordenar(orden: Orden) {
    this.cambio.emit({ orden });
  }
}

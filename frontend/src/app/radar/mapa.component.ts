/// <reference types="leaflet.markercluster" />
import {
  AfterViewInit,
  Component,
  ElementRef,
  OnDestroy,
  ViewEncapsulation,
  computed,
  effect,
  signal,
  input,
  output,
  viewChild,
} from '@angular/core';
import type * as Leaflet from 'leaflet';
import { Punto } from '../api/models';
import { colorEncaje } from '../nucleo/encaje';

type MarcadorOferta = Leaflet.Marker & { options: Leaflet.MarkerOptions & { id: string; encaje: number } };

/** Los estilos de Leaflet van en `leaflet.css`, aparte (angular.json, `inject: false`): se piden al abrir el mapa. */
function cargarEstilos(): Promise<void> {
  const previo = document.querySelector<HTMLLinkElement>('link[data-leaflet]');
  if (previo) return Promise.resolve();
  const enlace = document.createElement('link');
  enlace.rel = 'stylesheet';
  enlace.href = 'leaflet.css';
  enlace.dataset['leaflet'] = '';
  // si no llega, el mapa se ve peor pero funciona: no se bloquea
  const listo = new Promise<void>((ok) => (enlace.onload = enlace.onerror = () => ok()));
  document.head.appendChild(enlace);
  return listo;
}

/** Lo que hace falta para centrar el mapa en una oferta. */
export type Posicion = { id: string; lat?: number | null; lon?: number | null };

/** Mapa del radar: un anillo por oferta, agrupados por zona; color y relleno dicen el nivel de encaje. Es lo único que
 * carga Leaflet y sus estilos (D57). */
@Component({
  selector: 'app-mapa',
  template: `
    <div #lienzo class="size-full" role="application" aria-label="Mapa de ofertas" i18n-aria-label></div>
    @if (filasGrupo().length) {
      <section class="absolute left-3 top-8 z-[1000] flex max-h-[calc(100%-9rem)] w-72 max-w-[calc(100%-1.5rem)] flex-col rounded-lg border border-linea bg-superficie shadow-sm"
               aria-label="Ofertas en este punto" i18n-aria-label (keydown.escape)="cerrarGrupo()">
        <header class="flex items-center justify-between gap-2 border-b border-linea px-3 py-2">
          <p class="text-sm font-medium" i18n>{filasGrupo().length, plural, =1 {1 oferta en este punto} other {{{ filasGrupo().length }} ofertas en este punto}}</p>
          <button type="button" class="rounded px-1 text-lg leading-none text-grafito hover:text-tinta" (click)="cerrarGrupo()"
                  aria-label="Cerrar la lista" i18n-aria-label>×</button>
        </header>
        <ul class="overflow-y-auto py-1">
          @for (p of filasGrupo(); track p.id) {
            <li>
              <button type="button" class="flex w-full items-center gap-2 px-3 py-1.5 text-left text-sm hover:bg-papel-2"
                      [class.bg-papel-2]="p.id === seleccion()" [attr.aria-current]="p.id === seleccion() ? 'true' : null"
                      (click)="elegir.emit(p.id)">
                <span class="punto mini {{ p.nivel }}" [style.color]="color(p.encaje)" aria-hidden="true"></span>
                <span class="min-w-0 flex-1 truncate">{{ p.titulo }}</span>
                <span class="tabular-nums text-xs text-grafito">{{ p.encaje }}</span>
              </button>
            </li>
          }
        </ul>
      </section>
    }
  `,
  styleUrl: './mapa.component.css',
  encapsulation: ViewEncapsulation.None,
  // la página lo pone `absolute`: la lista del punto se coloca respecto a él. `isolate`: los z-index de Leaflet (sus
  // controles llegan a 1000) quedan dentro del mapa y no tapan la ficha
  host: { class: 'isolate block size-full' },
})
export class MapaComponent implements AfterViewInit, OnDestroy {
  readonly puntos = input<Punto[]>([]);
  readonly seleccion = input<string | null>(null);
  readonly teselas = input('https://tile.openstreetmap.org/{z}/{x}/{y}.png');
  readonly atribucion = input('&copy; OpenStreetMap');
  /** Píxeles que tapa la ficha por la derecha (solo en pantallas anchas). */
  readonly margenDerecho = input(0);
  /** "oeste,sur,este,norte" de la zona visible, cada vez que el mapa se mueve. */
  readonly zona = output<string>();
  readonly elegir = output<string>();

  /** Ofertas del punto abierto (las de un grupo que el zoom ya no separa), de mejor a peor encaje. */
  private grupoAbierto = signal<string[]>([]);
  private porId = computed(() => new Map(this.puntos().map((p) => [p.id, p])));
  protected filasGrupo = computed(() =>
    this.grupoAbierto()
      .map((id) => this.porId().get(id))
      .filter((p): p is Punto => !!p)
      .sort((a, b) => b.encaje - a.encaje),
  );
  protected color = colorEncaje;
  private elegidoAntes: string | null = null;

  private lienzo = viewChild.required<ElementRef<HTMLDivElement>>('lienzo');
  private L?: typeof Leaflet;
  private mapa?: Leaflet.Map;
  private grupo?: Leaflet.MarkerClusterGroup;
  private marcadores = new Map<string, MarcadorOferta>();
  private datos = new Map<string, Punto>();
  private pendiente?: Posicion;
  /** Oferta que hay que sacar de su grupo en cuanto llegue su punto (se centró antes de tener los puntos). */
  private revelar?: string;
  private observador?: ResizeObserver;

  constructor() {
    effect(() => this.pintar(this.puntos()));
    effect(() => this.marcar(this.seleccion()));
  }

  async ngAfterViewInit() {
    // leaflet.markercluster se engancha al L global: hay que publicarlo antes de cargarlo
    const [{ default: L }] = await Promise.all([import('leaflet'), cargarEstilos()]);
    (window as unknown as { L: typeof Leaflet }).L = L;
    await import('leaflet.markercluster');
    this.L = L;

    this.mapa = L.map(this.lienzo().nativeElement, { zoomControl: false, attributionControl: false, worldCopyJump: true }).setView([40.2, -3.7], 6);
    L.control.zoom({ position: 'bottomleft' }).addTo(this.mapa);
    // La ficha tapa la esquina derecha: atribución y zoom van a la izquierda
    L.control.attribution({ position: 'topleft', prefix: false }).addTo(this.mapa);
    L.tileLayer(this.teselas(), { attribution: this.atribucion(), maxZoom: 18 }).addTo(this.mapa);
    this.grupo = L.markerClusterGroup({
      showCoverageOnHover: false,
      maxClusterRadius: 48,
      // Las ofertas se sitúan por ciudad (D56): muchas comparten punto y la espiral de Leaflet sale ilegible y se
      // cierra al repintar. Un grupo que el zoom no separa abre una lista (D67).
      spiderfyOnMaxZoom: false,
      zoomToBoundsOnClick: false,
      iconCreateFunction: (c) => this.iconoGrupo(c),
    });
    // también con Enter: al quitar sus opciones, markercluster deja de escuchar `clusterkeypress` por su cuenta
    this.grupo.on('clusterclick clusterkeypress', (e) => {
      const ev = e as unknown as { layer: Leaflet.MarkerCluster; originalEvent?: KeyboardEvent };
      if (e.type === 'clusterkeypress' && ev.originalEvent?.key !== 'Enter') return;
      this.abrirGrupo(ev.layer);
    });
    this.mapa.addLayer(this.grupo);
    this.mapa.on('moveend', () => this.emitirZona());
    this.mapa.on('zoomstart', () => this.cerrarGrupo()); // con otro zoom los grupos son otros
    // Leaflet solo mira el tamaño de la ventana: si el hueco cambia (se ocultan los filtros), hay que avisarle
    this.observador = new ResizeObserver(() => this.mapa?.invalidateSize());
    this.observador.observe(this.lienzo().nativeElement);
    this.pintar(this.puntos());
    this.emitirZona();
    if (this.pendiente) this.centrar(this.pendiente);
    this.pendiente = undefined;
  }

  ngOnDestroy() {
    this.observador?.disconnect();
    this.mapa?.remove();
  }

  /** Si el grupo aún se separa acercándose, acerca; si no (mismo punto o zoom máximo), lista sus ofertas. */
  private abrirGrupo(c: Leaflet.MarkerCluster) {
    if (!this.mismoPunto(c) && this.mapa!.getZoom() < this.mapa!.getMaxZoom()) {
      c.zoomToBounds({ padding: [24, 24] });
      return;
    }
    this.grupoAbierto.set((c.getAllChildMarkers() as MarcadorOferta[]).map((m) => m.options.id));
    // que la lista no tape el punto del que habla
    if (this.mapa!.latLngToContainerPoint(c.getLatLng()).x < 320) this.aLaVista(c.getLatLng());
  }

  protected cerrarGrupo() {
    if (this.grupoAbierto().length) this.grupoAbierto.set([]);
  }

  private emitirZona() {
    const b = this.mapa!.getBounds();
    const r = (n: number) => n.toFixed(4);
    this.zona.emit([b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].map(r).join(','));
  }

  private iconoPunto(p: Punto, elegido: boolean): Leaflet.DivIcon {
    return this.L!.divIcon({
      className: '',
      html: `<div class="punto ${p.nivel}${elegido ? ' elegido' : ''}" style="color:${colorEncaje(p.encaje)}"></div>`,
      iconSize: [18, 18],
      iconAnchor: [9, 9],
    });
  }

  private iconoGrupo(c: Leaflet.MarkerCluster): Leaflet.DivIcon {
    const hijos = c.getAllChildMarkers() as MarcadorOferta[];
    const color = colorEncaje(Math.max(...hijos.map((m) => m.options.encaje)));
    const n = c.getChildCount();
    const lado = n < 10 ? 32 : n < 50 ? 40 : 48;
    return this.L!.divIcon({
      className: '',
      html: `<div class="grupo" style="width:${lado}px;height:${lado}px;background:${color};color:${color}"><span style="color:#fff">${n}</span></div>`,
      iconSize: [lado, lado],
    });
  }

  /** Solo toca lo que cambia: cada consulta (mover el mapa, abrir la ficha) trae casi los mismos puntos, y repintarlos
   * todos y rehacer los grupos es lento y deshace lo que el usuario tenía abierto. */
  private pintar(puntos: Punto[]) {
    if (!this.L || !this.grupo) return;
    const antes = this.datos;
    this.datos = new Map(puntos.map((p) => [p.id, p]));
    const fuera = [...this.marcadores].filter(([id]) => !this.datos.has(id));
    if (fuera.length) this.grupo.removeLayers(fuera.map(([, m]) => m));
    for (const [id] of fuera) this.marcadores.delete(id);
    const nuevos: MarcadorOferta[] = [];
    const cambiados: MarcadorOferta[] = [];
    for (const p of puntos) {
      const existente = this.marcadores.get(p.id);
      if (existente) {
        // el encaje puede haber cambiado (analizada, preparada...)
        const previo = antes.get(p.id);
        if (previo?.encaje !== p.encaje || previo?.nivel !== p.nivel) {
          existente.options.encaje = p.encaje;
          existente.setIcon(this.iconoPunto(p, p.id === this.seleccion()));
          cambiados.push(existente);
        }
        continue;
      }
      const m = this.L.marker([p.lat, p.lon], {
        icon: this.iconoPunto(p, p.id === this.seleccion()),
        title: p.titulo,
        keyboard: true,
      }) as MarcadorOferta;
      m.options.id = p.id;
      m.options.encaje = p.encaje;
      m.on('click', () => this.elegir.emit(p.id));
      this.marcadores.set(p.id, m);
      nuevos.push(m);
    }
    if (nuevos.length) this.grupo.addLayers(nuevos);
    if (cambiados.length) this.grupo.refreshClusters(cambiados); // el color del grupo es el de su mejor oferta
    const m = this.revelar ? this.marcadores.get(this.revelar) : undefined;
    if (m) {
      this.revelar = undefined;
      this.mostrar(m);
    }
  }

  private marcar(id: string | null) {
    if (!this.L) return;
    for (const clave of new Set([this.elegidoAntes, id])) {
      const p = clave ? this.datos.get(clave) : undefined;
      if (p) this.marcadores.get(clave!)?.setIcon(this.iconoPunto(p, clave === id));
    }
    this.elegidoAntes = id;
  }

  private mismoPunto(c: Leaflet.MarkerCluster): boolean {
    const hijos = c.getAllChildMarkers();
    return hijos.every((m) => m.getLatLng().equals(hijos[0].getLatLng()));
  }

  /** El grupo más amplio de `m` que el zoom ya no separa (todas en su punto, o agrupadas aun con el zoom máximo), si
   * lo hay. `__parent` y `_zoom` son internos de markercluster: el grupo que contiene a `m` en cada nivel de zoom. */
  private grupoDelPunto(m: MarcadorOferta): (Leaflet.MarkerCluster & { _zoom: number }) | undefined {
    type Nodo = Leaflet.MarkerCluster & { __parent?: Nodo; _zoom: number };
    const tope = this.mapa!.getMaxZoom();
    let nodo = (m as unknown as { __parent?: Nodo }).__parent;
    let arriba: Nodo | undefined;
    while (nodo && (nodo._zoom >= tope || this.mismoPunto(nodo))) {
      arriba = nodo;
      nodo = nodo.__parent;
    }
    return arriba;
  }

  /** Lleva el mapa a una oferta: si comparte punto con otras, abre la lista de ese punto con ella marcada. Si no,
   * `zoomToShowLayer`, que solo abriría la espiral con un grupo inseparable, y esos ya van por la lista. */
  private mostrar(m: MarcadorOferta) {
    const grupo = this.mapa ? this.grupoDelPunto(m) : undefined;
    if (!grupo || !this.mapa) {
      this.grupo!.zoomToShowLayer(m, () => this.aLaVista(m.getLatLng()));
      return;
    }
    const ids = (grupo.getAllChildMarkers() as MarcadorOferta[]).map((h) => h.options.id);
    // sin animación: el `zoomstart` que cierra la lista ocurre aquí dentro, antes de abrirla
    this.mapa.setView(m.getLatLng(), Math.max(grupo._zoom, this.mapa.getZoom(), 11), { animate: false });
    this.grupoAbierto.set(ids);
    this.aLaVista(m.getLatLng());
  }

  /** Centra el mapa en una oferta (al llegar desde la lista). Si Leaflet aún carga, lo hace al terminar. */
  centrar(o: Posicion) {
    if (o.lat == null || o.lon == null) return;
    if (!this.mapa) {
      this.pendiente = o;
      return;
    }
    const m = this.marcadores.get(o.id);
    if (m && this.grupo) this.mostrar(m);
    else {
      this.revelar = o.id; // su punto llega con la consulta de esta zona
      this.mapa.setView([o.lat, o.lon], Math.max(this.mapa.getZoom(), 11));
      this.aLaVista([o.lat, o.lon]);
    }
  }

  /** Mueve el mapa para que el punto quede en el centro de la parte que no tapa la ficha. */
  private aLaVista(punto: Leaflet.LatLngExpression) {
    if (!this.mapa) return;
    const ancho = this.mapa.getSize().x;
    const margen = ancho > 768 ? this.margenDerecho() : 0;
    const izquierda = ancho > 768 && this.grupoAbierto().length ? 300 : 0; // la lista del punto (w-72 + margen)
    const x = this.mapa.latLngToContainerPoint(punto).x;
    this.mapa.panBy([x - (izquierda + (ancho - margen - izquierda) / 2), 0]);
  }
}

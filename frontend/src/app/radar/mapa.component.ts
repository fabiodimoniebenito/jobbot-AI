/// <reference types="leaflet.markercluster" />
import {
  AfterViewInit,
  Component,
  ElementRef,
  OnDestroy,
  ViewEncapsulation,
  effect,
  input,
  output,
  viewChild,
} from '@angular/core';
import type * as Leaflet from 'leaflet';
import { Punto } from '../api/models';
import { colorEncaje } from '../nucleo/encaje';

type MarcadorOferta = Leaflet.Marker & { options: Leaflet.MarkerOptions & { encaje: number } };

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
  template: `<div #lienzo class="size-full" role="application" aria-label="Mapa de ofertas" i18n-aria-label></div>`,
  styleUrl: './mapa.component.css',
  encapsulation: ViewEncapsulation.None,
  host: { class: 'block size-full' },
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
      iconCreateFunction: (c) => this.iconoGrupo(c),
    });
    this.mapa.addLayer(this.grupo);
    this.mapa.on('moveend', () => this.emitirZona());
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

  private pintar(puntos: Punto[]) {
    if (!this.L || !this.grupo) return;
    this.datos = new Map(puntos.map((p) => [p.id, p]));
    const fuera = [...this.marcadores].filter(([id]) => !this.datos.has(id));
    this.grupo.removeLayers(fuera.map(([, m]) => m));
    for (const [id] of fuera) this.marcadores.delete(id);
    const nuevos: MarcadorOferta[] = [];
    for (const p of puntos) {
      const existente = this.marcadores.get(p.id);
      if (existente) {
        // el encaje puede haber cambiado (analizada, preparada...)
        existente.options.encaje = p.encaje;
        existente.setIcon(this.iconoPunto(p, p.id === this.seleccion()));
        continue;
      }
      const m = this.L.marker([p.lat, p.lon], {
        icon: this.iconoPunto(p, p.id === this.seleccion()),
        title: p.titulo,
        keyboard: true,
      }) as MarcadorOferta;
      m.options.encaje = p.encaje;
      m.on('click', () => this.elegir.emit(p.id));
      this.marcadores.set(p.id, m);
      nuevos.push(m);
    }
    this.grupo.addLayers(nuevos);
    this.grupo.refreshClusters();
    const m = this.revelar ? this.marcadores.get(this.revelar) : undefined;
    if (m) {
      this.revelar = undefined;
      this.grupo.zoomToShowLayer(m, () => this.aLaVista(m.getLatLng()));
    }
  }

  private marcar(id: string | null) {
    if (!this.L) return;
    for (const [clave, m] of this.marcadores) {
      const p = this.datos.get(clave);
      if (p) m.setIcon(this.iconoPunto(p, clave === id));
    }
  }

  /** Centra el mapa en una oferta (al llegar desde la lista). Si Leaflet aún carga, lo hace al terminar. */
  centrar(o: Posicion) {
    if (o.lat == null || o.lon == null) return;
    if (!this.mapa) {
      this.pendiente = o;
      return;
    }
    const m = this.marcadores.get(o.id);
    if (m && this.grupo) this.grupo.zoomToShowLayer(m, () => this.aLaVista(m.getLatLng()));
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
    const x = this.mapa.latLngToContainerPoint(punto).x;
    this.mapa.panBy([x - (ancho - margen) / 2, 0]);
  }
}

/// <reference types="leaflet.markercluster" />
import {
  AfterViewInit,
  Component,
  ElementRef,
  OnDestroy,
  effect,
  input,
  output,
  viewChild,
} from '@angular/core';
import type * as Leaflet from 'leaflet';
import { OfertaResumen } from '../api/models';
import { colorEncaje, nota } from '../nucleo/encaje';

type MarcadorOferta = Leaflet.Marker & { options: Leaflet.MarkerOptions & { nota: number | null; id: string } };

/** Mapa del radar: un anillo por oferta, agrupados por zona; el color es el encaje (más oscuro, mejor). */
@Component({
  selector: 'app-mapa',
  template: `<div #lienzo class="size-full" role="application" aria-label="Mapa de ofertas"></div>`,
  host: { class: 'block size-full' },
})
export class MapaComponent implements AfterViewInit, OnDestroy {
  readonly ofertas = input<OfertaResumen[]>([]);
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
  private pendiente?: OfertaResumen;
  private observador?: ResizeObserver;

  constructor() {
    effect(() => this.pintar(this.ofertas()));
    effect(() => this.marcar(this.seleccion()));
  }

  async ngAfterViewInit() {
    // leaflet.markercluster se engancha al L global: hay que publicarlo antes de cargarlo
    const L = (await import('leaflet')).default;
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
    this.pintar(this.ofertas());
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

  private iconoPunto(o: OfertaResumen, elegido: boolean): Leaflet.DivIcon {
    return this.L!.divIcon({
      className: '',
      html: `<div class="punto${elegido ? ' elegido' : ''}" style="color:${colorEncaje(nota(o))}"></div>`,
      iconSize: [18, 18],
      iconAnchor: [9, 9],
    });
  }

  private iconoGrupo(c: Leaflet.MarkerCluster): Leaflet.DivIcon {
    const hijos = c.getAllChildMarkers() as MarcadorOferta[];
    const mejor = Math.max(...hijos.map((m) => m.options.nota ?? -1));
    const n = c.getChildCount();
    const lado = n < 10 ? 32 : n < 50 ? 40 : 48;
    return this.L!.divIcon({
      className: '',
      html: `<div class="grupo" style="width:${lado}px;height:${lado}px;background:${colorEncaje(mejor < 0 ? null : mejor)};color:${colorEncaje(mejor < 0 ? null : mejor)}"><span style="color:#fff">${n}</span></div>`,
      iconSize: [lado, lado],
    });
  }

  private pintar(ofertas: OfertaResumen[]) {
    if (!this.L || !this.grupo) return;
    const visibles = new Set(ofertas.filter((o) => o.lat != null && o.lon != null).map((o) => o.huella));
    for (const [id, m] of this.marcadores) {
      if (!visibles.has(id)) {
        this.grupo.removeLayer(m);
        this.marcadores.delete(id);
      }
    }
    const nuevos: MarcadorOferta[] = [];
    for (const o of ofertas) {
      if (o.lat == null || o.lon == null) continue;
      const existente = this.marcadores.get(o.huella);
      if (existente) {
        // la nota puede haber cambiado (analizada, preparada...)
        existente.options.nota = nota(o);
        existente.setIcon(this.iconoPunto(o, o.id === this.seleccion()));
        continue;
      }
      const m = this.L.marker([o.lat, o.lon], {
        icon: this.iconoPunto(o, o.id === this.seleccion()),
        title: `${o.puesto} · ${o.empresa}`,
        keyboard: true,
      }) as MarcadorOferta;
      m.options.nota = nota(o);
      m.options.id = o.id;
      m.on('click', () => this.elegir.emit(o.id));
      this.marcadores.set(o.huella, m);
      nuevos.push(m);
    }
    this.grupo.addLayers(nuevos);
    this.grupo.refreshClusters();
  }

  private marcar(id: string | null) {
    if (!this.L) return;
    for (const m of this.marcadores.values()) {
      const o = this.ofertas().find((x) => x.id === m.options.id);
      if (o) m.setIcon(this.iconoPunto(o, o.id === id));
    }
  }

  /** Centra el mapa en una oferta (al llegar desde la lista). Si Leaflet aún carga, lo hace al terminar. */
  centrar(o: OfertaResumen) {
    if (o.lat == null || o.lon == null) return;
    if (!this.mapa) {
      this.pendiente = o;
      return;
    }
    const m = [...this.marcadores.values()].find((x) => x.options.id === o.id);
    if (m && this.grupo) this.grupo.zoomToShowLayer(m, () => this.aLaVista(m.getLatLng()));
    else {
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

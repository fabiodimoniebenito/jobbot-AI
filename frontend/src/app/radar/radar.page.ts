import { Component, OnInit, computed, effect, inject, input, signal, viewChild } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { Api } from '../api/api';
import { contarEstados, ejecutarRadar, listarBusquedas, listarOfertas, ubicar } from '../api/functions';
import { Busqueda, ConfigWeb, OfertaResumen } from '../api/models';
import { ConfigService } from '../nucleo/config.service';
import { ORDEN_ESTADOS, colorEncaje, nombreEstado, nota } from '../nucleo/encaje';
import { TareasService, mensajeError } from '../nucleo/tareas.service';
import { FichaComponent } from './ficha.component';
import { MapaComponent } from './mapa.component';

@Component({
  selector: 'app-radar',
  imports: [FormsModule, RouterLink, MapaComponent, FichaComponent],
  templateUrl: './radar.page.html',
  host: { class: 'block h-full' },
})
export class RadarPage implements OnInit {
  private api = inject(Api);
  private router = inject(Router);
  private tareas = inject(TareasService);
  private configuracion = inject(ConfigService);

  /** ?oferta=<id> en la URL: la ficha abierta (se puede compartir o recargar). */
  readonly oferta = input<string | undefined>();
  private mapa = viewChild(MapaComponent);

  protected config = signal<ConfigWeb | null>(null);
  protected busquedas = signal<Busqueda[]>([]);
  protected estados = signal<Record<string, number>>({});

  // filtros
  protected estado = signal<string>(''); // '' = activas (sin descartadas ni enviadas)
  protected texto = signal('');
  protected minimo = signal(0);
  protected busquedaId = signal<number | null>(null);

  private zona = signal<string | null>(null);
  protected enMapa = signal<OfertaResumen[]>([]);
  protected totalEnZona = signal(0);
  protected remotas = signal<OfertaResumen[]>([]);
  protected sinUbicar = signal(0);
  protected aviso = signal<string | null>(null);
  protected error = signal<string | null>(null);
  protected buscando = signal(false);

  protected lista = computed(() =>
    [...this.enMapa()].sort((a, b) => (nota(b) ?? -1) - (nota(a) ?? -1)),
  );
  protected pestanas = computed(() => {
    const c = this.estados();
    const activas = Object.entries(c)
      .filter(([e]) => !e.startsWith('descartada') && !e.startsWith('enviada'))
      .reduce((s, [, n]) => s + n, 0);
    return [
      { valor: '', nombre: 'Activas', n: activas },
      ...ORDEN_ESTADOS.filter((e) => c[e]).map((e) => ({ valor: e, nombre: nombreEstado(e), n: c[e] })),
      { valor: 'descartada', nombre: 'Descartadas', n: c['descartada'] ?? 0 },
    ];
  });

  protected readonly nota = nota;
  protected readonly color = colorEncaje;
  protected readonly nombreEstado = nombreEstado;

  private espera?: ReturnType<typeof setTimeout>;

  constructor() {
    // cualquier cambio de filtro o de zona recarga, con una pequeña espera para no llamar en cada tecla
    effect(() => {
      const params = this.parametros();
      clearTimeout(this.espera);
      this.espera = setTimeout(() => this.cargar(params), 250);
    });
  }

  async ngOnInit() {
    try {
      this.config.set(await this.configuracion.cargar());
      this.busquedas.set(await this.api.invoke(listarBusquedas));
    } catch (e) {
      this.error.set(`No llego a la API: ${mensajeError(e)}. ¿Está arrancado "py jobbot.py web"?`);
    }
  }

  private parametros() {
    return {
      estado: this.estado() || null,
      activas: !this.estado(),
      q: this.texto().trim() || null,
      min_encaje: this.minimo() || null,
      busqueda_id: this.busquedaId(),
      zona: this.zona(),
    };
  }

  private async cargar(p: ReturnType<RadarPage['parametros']>) {
    const filtros = {
      estado: p.estado,
      activas: p.activas,
      q: p.q,
      min_encaje: p.min_encaje,
      busqueda_id: p.busqueda_id,
    };
    try {
      const [mapa, remotas, sinUbicar, estados] = await Promise.all([
        p.zona
          ? this.api.invoke(listarOfertas, { ...filtros, bbox: p.zona, en_mapa: true, limite: 1000, orden: 'encaje' })
          : Promise.resolve({ total: 0, elementos: [] }),
        this.api.invoke(listarOfertas, { ...filtros, remoto: true, limite: 30, orden: 'encaje' }),
        this.api.invoke(listarOfertas, { ...filtros, remoto: false, en_mapa: false, limite: 1 }),
        this.api.invoke(contarEstados),
      ]);
      this.enMapa.set(mapa.elementos);
      this.totalEnZona.set(mapa.total);
      this.remotas.set(remotas.elementos);
      this.sinUbicar.set(sinUbicar.total);
      this.estados.set(estados);
      this.error.set(null);
    } catch (e) {
      this.error.set(mensajeError(e));
    }
  }

  protected recargar() {
    this.cargar(this.parametros());
  }

  protected alMoverMapa(zona: string) {
    this.zona.set(zona);
  }

  protected abrir(o: OfertaResumen, centrar = false) {
    this.router.navigate([], { queryParams: { oferta: o.id }, queryParamsHandling: 'merge' });
    if (centrar) this.mapa()?.centrar(o);
  }

  protected abrirPorId(id: string) {
    this.router.navigate([], { queryParams: { oferta: id }, queryParamsHandling: 'merge' });
  }

  protected cerrarFicha() {
    this.router.navigate([], { queryParams: { oferta: null }, queryParamsHandling: 'merge' });
  }

  protected async buscarNuevas() {
    this.buscando.set(true);
    this.aviso.set(null);
    try {
      const t = await this.tareas.seguir('Buscando ofertas', this.api.invoke(ejecutarRadar));
      const res = (t.resultado as { busqueda: string; nuevas?: number; error?: string }[]) ?? [];
      const nuevas = res.reduce((s, r) => s + (r.nuevas ?? 0), 0);
      const fallos = res.filter((r) => r.error).map((r) => `${r.busqueda}: ${r.error}`);
      this.aviso.set(
        [nuevas === 1 ? '1 oferta nueva.' : `${nuevas} ofertas nuevas.`, ...fallos].join(' '),
      );
      this.recargar();
    } catch (e) {
      this.aviso.set(mensajeError(e));
    } finally {
      this.buscando.set(false);
    }
  }

  protected async ubicar() {
    try {
      const t = await this.tareas.seguir('Situando ofertas en el mapa', this.api.invoke(ubicar));
      const r = t.resultado as { ubicadas: number; revisadas: number };
      this.aviso.set(`${r.ubicadas} de ${r.revisadas} ofertas situadas en el mapa.`);
      this.recargar();
    } catch (e) {
      this.aviso.set(mensajeError(e));
    }
  }
}

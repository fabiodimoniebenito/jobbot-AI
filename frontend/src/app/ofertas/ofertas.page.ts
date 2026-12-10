import { Component, computed, effect, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Api } from '../api/api';
import { contarEstados, contarUbicaciones, listarBusquedas, listarOfertas } from '../api/functions';
import { Busqueda, OfertaResumen, Ubicaciones } from '../api/models';
import { fechaCorta, lugarOferta, nivel, nombreEstado, nota, salario } from '../nucleo/encaje';
import { mensajeError } from '../nucleo/tareas.service';
import { FichaComponent } from '../radar/ficha.component';
import { AvisoPrimerosPasosComponent } from '../primeros-pasos/aviso-primeros-pasos.component';
import { BuscarNuevasComponent } from './buscar-nuevas.component';
import { Filtros, paraApi } from './filtros';
import { FiltrosComponent } from './filtros.component';
import { FiltrosService } from './filtros.service';

/** Ofertas por página ("Cargar más" pide las siguientes). */
export const POR_PAGINA = 50;

const NOMBRE_NIVEL = {
  alto: $localize`Encaje alto`,
  medio: $localize`Encaje medio`,
  bajo: $localize`Encaje bajo`,
};

/** Ofertas (vista principal, D53): todas las que cumplen los filtros, con o sin posición en el mapa. */
@Component({
  selector: 'app-ofertas',
  imports: [RouterLink, FiltrosComponent, BuscarNuevasComponent, FichaComponent, AvisoPrimerosPasosComponent],
  templateUrl: './ofertas.page.html',
  host: { class: 'block h-full' },
})
export class OfertasPage {
  private api = inject(Api);
  protected url = inject(FiltrosService);

  protected filtros = this.url.filtros;
  protected oferta = this.url.oferta;

  protected busquedas = signal<Busqueda[]>([]);
  protected estados = signal<Record<string, number>>({});
  protected ubicaciones = signal<Ubicaciones | null>(null);
  protected ofertas = signal<OfertaResumen[]>([]);
  protected total = signal(0);
  protected cargando = signal(true);
  protected cargandoMas = signal(false);
  protected hayMas = computed(() => this.ofertas().length < this.total());
  // un error por origen: una carga correcta no borra el fallo de otra
  private errorInicio = signal<string | null>(null);
  private errorCarga = signal<string | null>(null);
  private errorMas = signal<string | null>(null);
  protected error = computed(() => this.errorInicio() ?? this.errorCarga() ?? this.errorMas());

  /** Número de la última consulta: la respuesta de una anterior (otros filtros) se descarta. */
  private peticion = 0;

  protected readonly nota = nota;
  protected readonly nombreEstado = nombreEstado;
  protected readonly salario = salario;
  protected readonly fecha = fechaCorta;
  protected readonly lugar = lugarOferta;
  protected readonly tituloModelo = $localize`Puntuación del modelo`;
  protected readonly tituloRapido = $localize`Encaje rápido (sin modelo)`;
  protected readonly sinEmpresa = $localize`Empresa sin indicar`;

  /** Nivel de encaje en la lista (D74): verde, ámbar o gris. El mapa conserva su escala azul (`colorEncaje`). */
  protected nombreNivel(n: number): string {
    return NOMBRE_NIVEL[nivel(n)];
  }

  protected textoNivel(n: number): string {
    return { alto: 'text-verde', medio: 'text-ocre', bajo: 'text-grafito' }[nivel(n)];
  }

  protected puntoNivel(n: number): string {
    return { alto: 'bg-verde', medio: 'bg-ocre', bajo: 'border-[1.5px] border-grafito' }[nivel(n)];
  }

  constructor() {
    // el buscador ya espera a que se deje de teclear; aquí cada cambio de filtro recarga desde la primera página
    effect(() => this.cargar(this.filtros()));
    this.api.invoke(listarBusquedas).then(
      (b) => this.busquedas.set(b),
      (e) => this.errorInicio.set($localize`No llego a la API: ${mensajeError(e)}:error:. ¿Está arrancado "py jobbot.py web"?`),
    );
  }

  private async cargar(f: Filtros) {
    const mia = ++this.peticion;
    const filtros = paraApi(f);
    this.cargando.set(true);
    this.errorMas.set(null);
    try {
      const [pagina, ubicaciones, estados] = await Promise.all([
        this.api.invoke(listarOfertas, { ...filtros, orden: f.orden, limite: POR_PAGINA }),
        this.api.invoke(contarUbicaciones, filtros),
        this.api.invoke(contarEstados),
      ]);
      if (mia !== this.peticion) return;
      this.ofertas.set(pagina.elementos);
      this.total.set(pagina.total);
      this.ubicaciones.set(ubicaciones);
      this.estados.set(estados);
      this.errorCarga.set(null);
    } catch (e) {
      if (mia !== this.peticion) return;
      this.errorCarga.set(mensajeError(e));
    } finally {
      if (mia === this.peticion) this.cargando.set(false);
    }
  }

  protected async cargarMas() {
    // durante una recarga la lista es la de antes: el desplazamiento saldría mal
    if (this.cargando() || this.cargandoMas()) return;
    const mia = this.peticion; // si cambian los filtros mientras tanto, estas ofertas ya no valen
    const f = this.filtros();
    this.cargandoMas.set(true);
    try {
      const pagina = await this.api.invoke(listarOfertas, {
        ...paraApi(f),
        orden: f.orden,
        limite: POR_PAGINA,
        desplazamiento: this.ofertas().length,
      });
      if (mia !== this.peticion) return;
      const vistas = new Set(this.ofertas().map((o) => o.huella));
      this.ofertas.update((l) => [...l, ...pagina.elementos.filter((o) => !vistas.has(o.huella))]);
      this.total.set(pagina.total);
      this.errorMas.set(null);
    } catch (e) {
      if (mia !== this.peticion) return;
      this.errorMas.set($localize`No pude cargar más ofertas: ${mensajeError(e)}:error:`);
    } finally {
      this.cargandoMas.set(false);
    }
  }

  protected recargar() {
    this.cargar(this.filtros());
  }

  protected rotuloMapa(o: OfertaResumen) {
    return $localize`Ver ${o.puesto}:puesto: en el mapa`;
  }

  protected enMapa(o: OfertaResumen): boolean {
    return o.lat != null && o.lon != null;
  }
}

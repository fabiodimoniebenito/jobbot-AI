import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Api } from '../api/api';
import { borrarBusqueda, cambiarBusqueda, crearBusqueda, ejecutarBusqueda, listarBusquedas } from '../api/functions';
import { Busqueda, BusquedaEntrada, ConfigWeb } from '../api/models';
import { ConfigService } from '../nucleo/config.service';
import { fechaLarga, nombrePais } from '../nucleo/encaje';
import { idiomaActual } from '../nucleo/idioma';
import { TareasService, mensajeError } from '../nucleo/tareas.service';

type Fuente = 'adzuna' | 'jooble';
/** En este orden se consultan: si la misma oferta está en las dos, se queda la de la primera (D59). */
const FUENTES: { id: Fuente; nombre: string }[] = [
  { id: 'adzuna', nombre: 'Adzuna' },
  { id: 'jooble', nombre: 'Jooble' },
];

function vacia(): BusquedaEntrada {
  return { nombre: '', palabras: '', lugar: '', pais: 'es', radio_km: 30, remoto: false, activa: true, fuentes: ['adzuna'] };
}

@Component({
  selector: 'app-busquedas',
  imports: [FormsModule, RouterLink],
  templateUrl: './busquedas.page.html',
  host: { class: 'block h-full overflow-y-auto' },
})
export class BusquedasPage implements OnInit {
  private api = inject(Api);
  private tareas = inject(TareasService);
  protected configuracion = inject(ConfigService);

  protected lista = signal<Busqueda[]>([]);
  protected form = signal<BusquedaEntrada>(vacia());
  protected editando = signal<number | null>(null);
  protected error = signal<string | null>(null);
  protected aviso = signal<string | null>(null);
  protected ocupada = signal<number | null>(null);
  protected borrar = signal<number | null>(null);

  protected paises = signal<{ codigo: string; nombre: string }[]>([]);
  private config = signal<ConfigWeb | null>(null);
  protected readonly fuentes = FUENTES;

  /** Si una fuente da ofertas del país elegido (Adzuna no tiene Irlanda; Jooble, solo los países con clave). */
  protected cubre(fuente: Fuente, pais = this.form().pais): boolean {
    const c = this.config();
    if (!c || !pais) return false;
    return (fuente === 'adzuna' ? c.paises_adzuna : c.paises_jooble).includes(pais);
  }

  /** Lo que se guarda: las fuentes marcadas que cubren el país. */
  private utiles = computed(() => (this.form().fuentes ?? []).filter((f) => this.cubre(f)));
  protected sinFuente = computed(() => this.utiles().length === 0);

  protected marcarFuente(fuente: Fuente, marcada: boolean) {
    const actuales = this.form().fuentes ?? [];
    this.campo('fuentes', marcada ? FUENTES.map((f) => f.id).filter((f) => f === fuente || actuales.includes(f))
                                  : actuales.filter((f) => f !== fuente));
  }

  protected nombresFuentes(b: Busqueda) {
    return FUENTES.filter((f) => b.fuentes?.includes(f.id)).map((f) => f.nombre).join($localize` y `);
  }

  async ngOnInit() {
    try {
      const c = await this.configuracion.cargar();
      this.config.set(c);
      this.paises.set(
        [...new Set([...c.paises_adzuna, ...c.paises_jooble])]
          .map((codigo) => ({ codigo, nombre: nombrePais(codigo) }))
          .sort((a, b) => a.nombre.localeCompare(b.nombre, idiomaActual())),
      );
      await this.recargar();
    } catch (e) {
      this.error.set(mensajeError(e));
    }
  }

  private async recargar() {
    // las de una empresa (D89) se ven y se cambian en Empresas
    this.lista.set((await this.api.invoke(listarBusquedas)).filter((b) => !b.empresa_id));
  }

  protected campo<K extends keyof BusquedaEntrada>(clave: K, valor: BusquedaEntrada[K]) {
    this.form.update((f) => ({ ...f, [clave]: valor }));
  }

  protected editar(b: Busqueda) {
    this.editando.set(b.id);
    const { nombre, palabras, lugar, pais, radio_km, remoto, activa, fuentes } = b;
    this.form.set({ nombre, palabras, lugar, pais: pais ?? 'es', radio_km, remoto, activa, fuentes });
    this.error.set(null);
  }

  protected cancelar() {
    this.editando.set(null);
    this.form.set(vacia());
  }

  protected async guardar() {
    const f = { ...this.form(), lugar: this.form().lugar?.trim() || null, fuentes: this.utiles() };
    if (!f.lugar) f.radio_km = null;
    this.error.set(null);
    try {
      const id = this.editando();
      if (id) await this.api.invoke(cambiarBusqueda, { busqueda_id: id, body: f });
      else await this.api.invoke(crearBusqueda, { body: f });
      this.aviso.set(
        id ? $localize`Búsqueda guardada.` : $localize`Búsqueda «${f.nombre}:nombre:» creada. Pulsa «Buscar ahora» para traer ofertas.`,
      );
      this.cancelar();
      await this.recargar();
    } catch (e) {
      this.error.set(mensajeError(e));
    }
  }

  protected async alternar(b: Busqueda) {
    await this.api.invoke(cambiarBusqueda, { busqueda_id: b.id, body: { activa: !b.activa } });
    await this.recargar();
  }

  protected async ejecutar(b: Busqueda) {
    this.ocupada.set(b.id);
    this.error.set(null);
    try {
      const t = await this.tareas.seguir($localize`Buscando: ${b.nombre}:nombre:`, this.api.invoke(ejecutarBusqueda, { busqueda_id: b.id }));
      const r = t.resultado as { nuevas: number; repetidas: number; descartadas: number; errores?: string[] };
      const fallos = r.errores?.length ? ' ' + $localize`No respondió: ${r.errores.join('; ')}:fuentes:` : '';
      this.aviso.set(
        $localize`${b.nombre}:nombre:: ${r.nuevas}:nuevas: nuevas, ${r.repetidas}:repetidas: ya vistas, ${r.descartadas}:descartadas: descartadas.` + fallos,
      );
      await this.recargar();
    } catch (e) {
      this.error.set(mensajeError(e));
    } finally {
      this.ocupada.set(null);
    }
  }

  protected async confirmarBorrado(b: Busqueda) {
    await this.api.invoke(borrarBusqueda, { busqueda_id: b.id });
    this.borrar.set(null);
    this.aviso.set($localize`Búsqueda «${b.nombre}:nombre:» borrada. Sus ofertas siguen en el radar.`);
    await this.recargar();
  }

  protected readonly fechaLarga = fechaLarga;

  protected rotuloBorrar(b: Busqueda) {
    return $localize`Borrar la búsqueda ${b.nombre}:nombre:`;
  }

  protected nombrePais(codigo?: string | null) {
    return codigo ? nombrePais(codigo) : '';
  }
}

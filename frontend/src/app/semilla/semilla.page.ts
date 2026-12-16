import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Api } from '../api/api';
import { buscarEmpleoRonda, cambiarEstadoRonda, listarRondas, sincronizarSemilla, vigilarRonda } from '../api/functions';
import { FiltroEmpresa, Ronda } from '../api/models';
import { FiltroEmpresaComponent, resumenFiltro } from '../empresas/filtro-empresa.component';
import { ConfigService } from '../nucleo/config.service';
import { fechaLarga } from '../nucleo/encaje';
import { idiomaActual } from '../nucleo/idioma';
import { TareasService, mensajeError } from '../nucleo/tareas.service';

const POR_PAGINA = 50;
const PLATAFORMAS: Record<NonNullable<Ronda['ats']>, string> = {
  greenhouse: 'Greenhouse',
  lever: 'Lever',
  ashby: 'Ashby',
  personio: 'Personio',
  teamtailor: 'Teamtailor',
};

/** Empresas que acaban de cerrar una ronda Pre-Seed o Seed (fase Semilla, D87). Datos de Tech.eu Funding Explorer
 *  (CC BY 4.0): cada ronda enlaza su página. Si se encuentra su página de empleo, pasa a Empresas vigiladas. */
@Component({
  selector: 'app-semilla',
  imports: [FormsModule, RouterLink, FiltroEmpresaComponent],
  templateUrl: './semilla.page.html',
  host: { class: 'block h-full overflow-y-auto' },
})
export class SemillaPage implements OnInit {
  private api = inject(Api);
  private tareas = inject(TareasService);
  private configuracion = inject(ConfigService);

  protected lista = signal<Ronda[]>([]);
  protected total = signal(0);
  protected cargando = signal(false);
  protected etapa = signal<'' | 'Pre-Seed' | 'Seed'>('');
  protected pais = signal('');
  protected texto = signal('');
  protected descartadas = signal(false);
  protected aviso = signal<string | null>(null);
  protected actualizando = signal(false);
  /** La ronda con una acción en marcha (buscar empleo, vigilar, descartar). */
  protected ocupada = signal<string | null>(null);
  /** La ronda con el formulario «Elegir cuáles» abierto (D89). */
  protected eligiendo = signal<string | null>(null);

  protected demo = computed(() => this.configuracion.config()?.demo ?? false);
  protected paises = computed(() => this.configuracion.config()?.semilla_paises ?? []);
  protected readonly fechaLarga = fechaLarga;
  protected readonly plataforma = PLATAFORMAS;
  private importes = new Intl.NumberFormat(idiomaActual(), {
    style: 'currency',
    currency: 'EUR',
    notation: 'compact',
    maximumFractionDigits: 1,
  });

  // un error por origen: que una cosa salga bien no borra el fallo de otra
  /** Leer la lista. */
  protected errorCarga = signal<string | null>(null);
  /** Actualizar desde Tech.eu. */
  protected errorActualizar = signal<string | null>(null);
  /** Buscar empleo, vigilar, descartar o recuperar una ronda. */
  protected errorAccion = signal<string | null>(null);

  /** Número de la última lectura: la respuesta de una anterior (otros filtros) se descarta. */
  private peticion = 0;
  private espera?: ReturnType<typeof setTimeout>;

  ngOnInit() {
    this.configuracion.cargar().catch(() => undefined); // si falla, la página funciona igual (sin la lista de países)
    this.recargar();
  }

  protected importe(r: Ronda): string {
    return r.importe_eur == null ? $localize`Importe no publicado` : this.importes.format(r.importe_eur);
  }

  protected inversores(r: Ronda): string {
    const primeros = r.inversores.slice(0, 3).join(', ');
    const resto = r.inversores.length - 3;
    return resto > 0 ? $localize`${primeros}:inversores: y ${resto}:resto: más` : primeros;
  }

  protected lugar(r: Ronda): string {
    return [r.ciudad, r.pais].filter(Boolean).join(', ');
  }

  protected rotuloDescartar = (r: Ronda) => $localize`Descartar ${r.empresa}:empresa:`;

  /** Al teclear en la búsqueda: espera a que pare un momento. La respuesta vieja la descarta `recargar` igualmente. */
  protected buscar(valor: string) {
    this.texto.set(valor);
    clearTimeout(this.espera);
    this.espera = setTimeout(() => this.recargar(), 300);
  }

  protected filtrar<T>(campo: { set(v: T): void }, valor: T) {
    campo.set(valor);
    this.recargar();
  }

  /** Lee la primera página con los filtros actuales; `mas` añade la siguiente. No lanza: su fallo va a `errorCarga`. */
  protected async recargar(mas = false) {
    const mia = ++this.peticion;
    this.cargando.set(true);
    try {
      const pagina = await this.api.invoke(listarRondas, {
        etapa: this.etapa() || undefined,
        pais: this.pais() || undefined,
        q: this.texto().trim() || undefined,
        descartadas: this.descartadas(),
        limite: POR_PAGINA,
        desplazamiento: mas ? this.lista().length : 0,
      });
      if (mia !== this.peticion) return;
      this.lista.set(mas ? [...this.lista(), ...pagina.elementos] : pagina.elementos);
      this.total.set(pagina.total);
      this.errorCarga.set(null);
    } catch (e) {
      if (mia !== this.peticion) return;
      this.errorCarga.set($localize`No pude leer las rondas: ${mensajeError(e)}:error:`);
    } finally {
      if (mia === this.peticion) this.cargando.set(false);
    }
  }

  protected async actualizar() {
    this.actualizando.set(true);
    this.errorActualizar.set(null);
    try {
      const t = await this.tareas.seguir($localize`Actualizando rondas`, this.api.invoke(sincronizarSemilla));
      // el resultado de una tarea no tiene tipo en la API: si falta un dato, se cuenta como vacío
      const r = (t.resultado ?? {}) as { nuevas?: number; avisos?: string[] };
      this.aviso.set($localize`Rondas actualizadas: ${r.nuevas ?? 0}:nuevas: nuevas.`);
      if (r.avisos?.length) this.errorActualizar.set(r.avisos.join(' '));
    } catch (e) {
      this.errorActualizar.set(mensajeError(e));
    } finally {
      this.actualizando.set(false);
    }
    await this.recargar(); // también si falló: puede haber guardado algo
  }

  private cambiar(r: Ronda) {
    this.lista.update((lista) => lista.map((x) => (x.id === r.id ? r : x)));
  }

  protected async buscarEmpleo(r: Ronda) {
    this.ocupada.set(r.id);
    this.errorAccion.set(null);
    try {
      const t = await this.tareas.seguir(
        $localize`Buscando la página de empleo de ${r.empresa}:empresa:`,
        this.api.invoke(buscarEmpleoRonda, { ronda_id: r.id }),
      );
      // otras rondas de la misma empresa también cambian: se relee la lista
      if (t.resultado) this.cambiar(t.resultado as unknown as Ronda);
      await this.recargar();
    } catch (e) {
      this.errorAccion.set($localize`No pude buscar la página de empleo de ${r.empresa}:empresa:: ${mensajeError(e)}:error:`);
    } finally {
      this.ocupada.set(null);
    }
  }

  /** Sin filtro, todas sus ofertas; con él, las que lo cumplan. No depende de tus búsquedas generales (D89). */
  protected async vigilar(r: Ronda, filtro: FiltroEmpresa = { palabras: '' }) {
    this.ocupada.set(r.id);
    this.errorAccion.set(null);
    try {
      const e = await this.api.invoke(vigilarRonda, { ronda_id: r.id, body: filtro });
      const cuales = e.filtro ? resumenFiltro(e.filtro) : '';
      this.aviso.set(
        $localize`${r.empresa}:empresa: está en Empresas vigiladas con su propio filtro: ${cuales}:filtro:. Sus ofertas se consultan con «Buscar ofertas nuevas».`,
      );
      this.eligiendo.set(null);
      await this.recargar();
    } catch (e) {
      this.errorAccion.set($localize`No pude vigilar ${r.empresa}:empresa:: ${mensajeError(e)}:error:`);
    } finally {
      this.ocupada.set(null);
    }
  }

  protected async estado(r: Ronda, accion: 'descartar' | 'recuperar') {
    this.ocupada.set(r.id);
    this.errorAccion.set(null);
    try {
      await this.api.invoke(cambiarEstadoRonda, { ronda_id: r.id, body: { accion } });
      // sale de la vista actual (nuevas o descartadas)
      this.lista.update((lista) => lista.filter((x) => x.id !== r.id));
      this.total.update((n) => n - 1);
    } catch (e) {
      this.errorAccion.set(mensajeError(e));
    } finally {
      this.ocupada.set(null);
    }
  }
}

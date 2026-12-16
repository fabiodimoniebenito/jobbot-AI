import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Api } from '../api/api';
import {
  borrarEmpresa,
  cambiarEmpresa,
  crearEmpresa,
  ejecutarEmpresa,
  filtrarEmpresa,
  listarEmpresas,
  quitarFiltroEmpresa,
} from '../api/functions';
import { Empresa, FiltroEmpresa } from '../api/models';
import { FiltroEmpresaComponent, resumenFiltro } from './filtro-empresa.component';
import { fechaLarga } from '../nucleo/encaje';
import { TareasService, mensajeError } from '../nucleo/tareas.service';

const PLATAFORMAS: Record<Empresa['ats'], string> = {
  greenhouse: 'Greenhouse',
  lever: 'Lever',
  ashby: 'Ashby',
  personio: 'Personio',
  teamtailor: 'Teamtailor',
};

/** Empresas vigiladas (D61): sus páginas de empleo, filtradas con las búsquedas activas. */
@Component({
  selector: 'app-empresas',
  imports: [FormsModule, RouterLink, FiltroEmpresaComponent],
  templateUrl: './empresas.page.html',
  host: { class: 'block h-full overflow-y-auto' },
})
export class EmpresasPage implements OnInit {
  private api = inject(Api);
  private tareas = inject(TareasService);

  protected lista = signal<Empresa[]>([]);
  protected url = signal('');
  protected nombre = signal('');
  protected aviso = signal<string | null>(null);
  protected ocupada = signal<number | null>(null);
  protected borrar = signal<number | null>(null);
  /** La empresa con su formulario de filtro abierto (D89). */
  protected filtrando = signal<number | null>(null);
  protected readonly fechaLarga = fechaLarga;
  protected readonly resumenFiltro = resumenFiltro;
  protected rotuloQuitar = (e: Empresa) => $localize`Quitar ${e.nombre}:nombre:`;
  protected readonly plataforma = PLATAFORMAS;

  // un error por origen: que una cosa salga bien no borra el fallo de otra
  /** Leer la lista (al entrar y tras cada cambio). */
  protected errorCarga = signal<string | null>(null);
  /** Consultar, pausar o quitar una empresa de la lista. */
  protected errorAccion = signal<string | null>(null);
  /** El formulario de añadir. */
  protected errorForm = signal<string | null>(null);

  /** Número de la última lectura de la lista: la respuesta de una anterior se descarta. */
  private peticion = 0;

  ngOnInit() {
    this.recargar();
  }

  /** Lee la lista. No lanza: su fallo va a `errorCarga`, aparte del de la acción que la pidió. */
  private async recargar() {
    const mia = ++this.peticion;
    try {
      const lista = await this.api.invoke(listarEmpresas);
      if (mia !== this.peticion) return;
      this.lista.set(lista);
      this.errorCarga.set(null);
    } catch (e) {
      if (mia !== this.peticion) return;
      this.errorCarga.set($localize`No pude leer la lista de empresas: ${mensajeError(e)}:error:`);
    }
  }

  protected async anadir() {
    this.errorForm.set(null);
    try {
      const e = await this.api.invoke(crearEmpresa, {
        body: { url: this.url().trim(), nombre: this.nombre().trim() || null },
      });
      this.url.set('');
      this.nombre.set('');
      this.aviso.set(
        $localize`${e.nombre}:nombre: (${PLATAFORMAS[e.ats]}:plataforma:) añadida. Pulsa «Consultar ahora» o espera a la próxima búsqueda.`,
      );
    } catch (e) {
      this.errorForm.set(mensajeError(e));
      return;
    }
    await this.recargar();
  }

  protected async ejecutar(e: Empresa) {
    this.ocupada.set(e.id);
    this.errorAccion.set(null);
    try {
      const t = await this.tareas.seguir($localize`Consultando ${e.nombre}:nombre:`, this.api.invoke(ejecutarEmpresa, { empresa_id: e.id }));
      // el resultado de una tarea no tiene tipo en la API: si falta un número, se cuenta como 0
      const r = (t.resultado ?? {}) as Partial<Record<'encontradas' | 'de_tus_busquedas' | 'nuevas', number>>;
      this.aviso.set(
        $localize`${e.nombre}:nombre:: ${r.encontradas ?? 0}:encontradas: ofertas publicadas, ${r.de_tus_busquedas ?? 0}:encajan: encajan con tus búsquedas, ${r.nuevas ?? 0}:nuevas: nuevas.`,
      );
    } catch (err) {
      this.errorAccion.set(mensajeError(err));
    } finally {
      this.ocupada.set(null);
    }
    await this.recargar(); // también si falló: puede haber guardado algo
  }

  protected async alternar(e: Empresa) {
    this.errorAccion.set(null);
    try {
      await this.api.invoke(cambiarEmpresa, { empresa_id: e.id, body: { activa: !e.activa } });
    } catch (err) {
      this.errorAccion.set(
        e.activa
          ? $localize`No pude pausar ${e.nombre}:nombre:: ${mensajeError(err)}:error:`
          : $localize`No pude activar ${e.nombre}:nombre:: ${mensajeError(err)}:error:`,
      );
    }
    await this.recargar();
  }

  /** Su búsqueda propia (D89): con `null`, vuelve a filtrarse con tus búsquedas activas. */
  protected async filtrar(e: Empresa, filtro: FiltroEmpresa | null) {
    this.ocupada.set(e.id);
    this.errorAccion.set(null);
    try {
      await (filtro
        ? this.api.invoke(filtrarEmpresa, { empresa_id: e.id, body: filtro })
        : this.api.invoke(quitarFiltroEmpresa, { empresa_id: e.id }));
      this.filtrando.set(null);
    } catch (err) {
      this.errorAccion.set($localize`No pude cambiar el filtro de ${e.nombre}:nombre:: ${mensajeError(err)}:error:`);
    } finally {
      this.ocupada.set(null);
    }
    await this.recargar();
  }

  protected async confirmarBorrado(e: Empresa) {
    this.errorAccion.set(null);
    try {
      await this.api.invoke(borrarEmpresa, { empresa_id: e.id });
    } catch (err) {
      // la confirmación sigue abierta: se puede reintentar o cancelar
      this.errorAccion.set($localize`No pude quitar ${e.nombre}:nombre:: ${mensajeError(err)}:error:`);
      return;
    }
    this.borrar.set(null);
    this.aviso.set($localize`${e.nombre}:nombre: ya no se vigila. Sus ofertas siguen en la lista.`);
    await this.recargar();
  }
}

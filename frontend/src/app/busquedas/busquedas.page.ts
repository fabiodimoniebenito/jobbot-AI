import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Api } from '../api/api';
import { borrarBusqueda, cambiarBusqueda, crearBusqueda, ejecutarBusqueda, listarBusquedas } from '../api/functions';
import { Busqueda, BusquedaEntrada } from '../api/models';
import { ConfigService } from '../nucleo/config.service';
import { TareasService, mensajeError } from '../nucleo/tareas.service';

const NOMBRES_PAIS: Record<string, string> = {
  es: 'España', ch: 'Suiza', gb: 'Reino Unido', de: 'Alemania', nl: 'Países Bajos', fr: 'Francia', it: 'Italia',
  at: 'Austria', be: 'Bélgica', pl: 'Polonia', us: 'Estados Unidos', ca: 'Canadá', au: 'Australia',
  nz: 'Nueva Zelanda', sg: 'Singapur', in: 'India', br: 'Brasil', mx: 'México', za: 'Sudáfrica',
};

function vacia(): BusquedaEntrada {
  return { nombre: '', palabras: '', lugar: '', pais: 'es', radio_km: 30, remoto: false, activa: true };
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

  async ngOnInit() {
    try {
      const c = await this.configuracion.cargar();
      this.paises.set(
        c.paises_adzuna
          .map((codigo) => ({ codigo, nombre: NOMBRES_PAIS[codigo] ?? codigo.toUpperCase() }))
          .sort((a, b) => a.nombre.localeCompare(b.nombre, 'es')),
      );
      await this.recargar();
    } catch (e) {
      this.error.set(mensajeError(e));
    }
  }

  private async recargar() {
    this.lista.set(await this.api.invoke(listarBusquedas));
  }

  protected campo<K extends keyof BusquedaEntrada>(clave: K, valor: BusquedaEntrada[K]) {
    this.form.update((f) => ({ ...f, [clave]: valor }));
  }

  protected editar(b: Busqueda) {
    this.editando.set(b.id);
    const { nombre, palabras, lugar, pais, radio_km, remoto, activa } = b;
    this.form.set({ nombre, palabras, lugar, pais, radio_km, remoto, activa });
    this.error.set(null);
  }

  protected cancelar() {
    this.editando.set(null);
    this.form.set(vacia());
  }

  protected async guardar() {
    const f = { ...this.form(), lugar: this.form().lugar?.trim() || null };
    if (!f.lugar) f.radio_km = null;
    this.error.set(null);
    try {
      const id = this.editando();
      if (id) await this.api.invoke(cambiarBusqueda, { busqueda_id: id, body: f });
      else await this.api.invoke(crearBusqueda, { body: f });
      this.aviso.set(id ? 'Búsqueda guardada.' : `Búsqueda «${f.nombre}» creada. Pulsa «Buscar ahora» para traer ofertas.`);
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
      const t = await this.tareas.seguir(`Buscando: ${b.nombre}`, this.api.invoke(ejecutarBusqueda, { busqueda_id: b.id }));
      const r = t.resultado as { nuevas: number; repetidas: number; descartadas: number };
      this.aviso.set(`${b.nombre}: ${r.nuevas} nuevas, ${r.repetidas} ya vistas, ${r.descartadas} descartadas.`);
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
    this.aviso.set(`Búsqueda «${b.nombre}» borrada. Sus ofertas siguen en el radar.`);
    await this.recargar();
  }

  protected nombrePais(codigo?: string | null) {
    return codigo ? (NOMBRES_PAIS[codigo] ?? codigo.toUpperCase()) : '';
  }
}

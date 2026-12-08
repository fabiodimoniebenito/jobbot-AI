import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api } from '../api/api';
import {
  borrarCv,
  confirmarCv,
  cvPredeterminado,
  editarCv,
  importarCvTexto,
  listarCvs,
  verCv,
} from '../api/functions';
import { CvDetalle, CvResumen, TareaLanzada } from '../api/models';
import { TareasService, mensajeError } from '../nucleo/tareas.service';

const SECCIONES: [string, string][] = [
  ['backend', $localize`Backend`],
  ['bases_de_datos', $localize`Bases de datos`],
  ['testing', $localize`Testing`],
  ['herramientas', $localize`DevOps y herramientas`],
  ['frontend', $localize`Frontend`],
];

/** Mis CVs: subir uno (el modelo lo convierte), revisarlo y confirmarlo antes de poder usarlo (D29, D46, D47). */
@Component({
  selector: 'app-cvs',
  imports: [FormsModule],
  templateUrl: './cvs.page.html',
  host: { class: 'block h-full overflow-y-auto' },
})
export class CvsPage implements OnInit {
  private api = inject(Api);
  private tareas = inject(TareasService);

  protected lista = signal<CvResumen[]>([]);
  protected abierto = signal<CvDetalle | null>(null);
  protected avisos = signal<string[]>([]);
  protected error = signal<string | null>(null);
  protected aviso = signal<string | null>(null);
  protected ocupado = signal(false);
  protected borrar = signal<number | null>(null);

  // importar
  /** Fase de la importación en curso (OCR, modelo...): en local puede tardar minutos y no debe parecer colgada. */
  protected fase = computed(() => {
    const t = this.tareas.activas().find((x) => x.tarea?.tipo === 'importar_cv')?.tarea;
    return t ? `${t.mensajes.at(-1) ?? $localize`Empezando…`} (${t.progreso} %)` : null;
  });
  protected modoTexto = signal(false);
  protected nombreNuevo = signal('');
  protected textoNuevo = signal('');

  // formulario de revisión (copia editable del CV abierto)
  protected nombre = signal('');
  protected contacto = signal<Record<string, string>>({});
  protected perfil = signal('');
  protected competencias = signal<Record<string, string>>({});
  protected resto = signal('');
  protected readonly secciones = SECCIONES;
  protected readonly campos: [string, string][] = [
    ['nombre', $localize`Nombre completo`], ['ubicacion', $localize`Ubicación`], ['email', $localize`Email`],
    ['linkedin', 'LinkedIn'], ['github', 'GitHub'], ['carnet', $localize`Carnet`],
  ];
  protected sinGuardar = computed(() => {
    const cv = this.abierto();
    return !!cv && JSON.stringify(this.datosEditados(cv)) !== JSON.stringify(cv.datos);
  });

  async ngOnInit() {
    await this.recargar();
  }

  private async recargar() {
    try {
      this.lista.set(await this.api.invoke(listarCvs));
    } catch (e) {
      this.error.set(mensajeError(e));
    }
  }

  protected async abrir(id: number) {
    this.error.set(null);
    try {
      const cv = await this.api.invoke(verCv, { cv_id: id });
      this.abierto.set(cv);
      this.nombre.set(cv.nombre);
      const d = cv.datos as Record<string, any>;
      this.contacto.set({ ...(d['datos'] ?? {}) });
      this.perfil.set(d['perfil_base'] ?? '');
      this.competencias.set(
        Object.fromEntries(SECCIONES.map(([k]) => [k, ((d['competencias'] ?? {})[k] ?? []).join(', ')])),
      );
      this.resto.set('');
    } catch (e) {
      this.error.set(mensajeError(e));
    }
  }

  /** CV con lo editado en el formulario; experiencia, estudios e idiomas se conservan tal cual. */
  private datosEditados(cv: CvDetalle) {
    const comp: Record<string, string[]> = {};
    for (const [k] of SECCIONES) {
      const items = (this.competencias()[k] ?? '').split(',').map((s) => s.trim()).filter(Boolean);
      if (items.length) comp[k] = items;
    }
    return { ...cv.datos, datos: { ...this.contacto() }, perfil_base: this.perfil().trim(), competencias: comp };
  }

  protected esMaestro = computed(() => this.abierto()?.origen === 'maestro');

  protected experiencia = computed(() => (this.abierto()?.datos['experiencia'] ?? []) as Record<string, any>[]);
  protected educacion = computed(() => (this.abierto()?.datos['educacion'] ?? []) as Record<string, any>[]);

  protected setContacto(k: string, v: string) {
    this.contacto.update((c) => ({ ...c, [k]: v }));
  }

  protected setComp(k: string, v: string) {
    this.competencias.update((c) => ({ ...c, [k]: v }));
  }

  protected async hacer(accion: () => Promise<unknown>, ok?: string) {
    this.ocupado.set(true);
    this.error.set(null);
    try {
      await accion();
      if (ok) this.aviso.set(ok);
      await this.recargar();
    } catch (e) {
      this.error.set(mensajeError(e));
    } finally {
      this.ocupado.set(false);
    }
  }

  protected guardar() {
    const cv = this.abierto()!;
    return this.hacer(async () => {
      // los datos solo se mandan si cambiaron: guardarlos deja el CV sin confirmar
      const body = this.sinGuardar() && !this.esMaestro() ? { nombre: this.nombre(), datos: this.datosEditados(cv) } : { nombre: this.nombre() };
      await this.api.invoke(editarCv, { cv_id: cv.id, body });
      await this.abrir(cv.id);
    }, $localize`CV guardado. Si cambiaste su contenido, vuelve a confirmarlo.`);
  }

  protected confirmar() {
    const cv = this.abierto()!;
    return this.hacer(async () => {
      await this.api.invoke(confirmarCv, { cv_id: cv.id });
      await this.abrir(cv.id);
    }, $localize`CV confirmado: ya puedes elegirlo al preparar una oferta.`);
  }

  protected predeterminado(id: number) {
    return this.hacer(async () => {
      await this.api.invoke(cvPredeterminado, { cv_id: id });
      if (this.abierto()?.id === id) await this.abrir(id);
    }, $localize`Predeterminado cambiado.`);
  }

  protected confirmarBorrado(id: number) {
    return this.hacer(async () => {
      await this.api.invoke(borrarCv, { cv_id: id });
      this.borrar.set(null);
      if (this.abierto()?.id === id) this.abierto.set(null);
    }, $localize`CV borrado.`);
  }

  // --- importar ---------------------------------------------------------------------------------------------

  protected elegirArchivo(ev: Event) {
    const input = ev.target as HTMLInputElement;
    const archivo = input.files?.[0];
    input.value = '';
    if (!archivo) return;
    // el cuerpo son los bytes del archivo (la API no usa multipart, D47)
    const lanzar = fetch(`/api/cvs/importar-archivo?nombre=${encodeURIComponent(archivo.name)}`, {
      method: 'POST',
      body: archivo,
    }).then(async (r) => {
      if (!r.ok) throw { error: await r.json().catch(() => ({})) };
      return (await r.json()) as TareaLanzada;
    });
    return this.importar($localize`Leyendo ${archivo.name}:archivo:`, lanzar);
  }

  protected importarTexto() {
    const body = { nombre: this.nombreNuevo().trim() || $localize`CV subido`, texto: this.textoNuevo() };
    return this.importar($localize`Leyendo el CV`, this.api.invoke(importarCvTexto, { body }));
  }

  private async importar(titulo: string, lanzar: Promise<TareaLanzada>) {
    this.ocupado.set(true);
    this.error.set(null);
    this.avisos.set([]);
    try {
      const t = await this.tareas.seguir(titulo, lanzar, 1200);
      const r = t.resultado as { cv_id: number; avisos: string[] };
      this.modoTexto.set(false);
      this.textoNuevo.set('');
      this.nombreNuevo.set('');
      await this.recargar();
      await this.abrir(r.cv_id);
      this.avisos.set(r.avisos);
      this.aviso.set($localize`CV importado. Revísalo con cuidado: no se puede usar hasta que lo confirmes.`);
    } catch (e) {
      this.error.set(mensajeError(e));
    } finally {
      this.ocupado.set(false);
    }
  }
}

import { Component, computed, effect, inject, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api } from '../api/api';
import {
  analizarOferta,
  cambiarEstado,
  completarOferta,
  enviar,
  guardarCarta,
  listarCvs,
  prepararOferta,
  verOferta,
} from '../api/functions';
import { CvResumen, OfertaDetalle, TareaLanzada } from '../api/models';
import { colorEncaje, lugarOferta, nombreEstado, nota, salario } from '../nucleo/encaje';
import { TareasService, mensajeError } from '../nucleo/tareas.service';

/** Ficha de una oferta: por qué encaja, qué falta y qué se puede hacer con ella. */
@Component({
  selector: 'app-ficha',
  imports: [FormsModule],
  templateUrl: './ficha.component.html',
  host: { class: 'block' },
})
export class FichaComponent {
  private api = inject(Api);
  private tareas = inject(TareasService);

  readonly id = input.required<string>();
  readonly cerrar = output<void>();
  /** La oferta ha cambiado (estado, nota...): el radar debe recargar. */
  readonly cambio = output<void>();

  protected o = signal<OfertaDetalle | null>(null);
  protected error = signal<string | null>(null);
  protected ocupado = signal<string | null>(null); // nombre de la acción en curso
  protected carta = signal('');
  protected cartaCambiada = computed(() => !!this.o() && this.carta() !== (this.o()!.carta ?? ''));
  protected descripcion = signal('');
  protected confirmarEnvio = signal(false);
  protected verDescripcion = signal(false);
  /** CVs confirmados entre los que elegir al preparar (D29); `cvElegido` null = el predeterminado. */
  protected cvs = signal<CvResumen[]>([]);
  protected cvElegido = signal<number | null>(null);

  protected nota = computed(() => (this.o() ? nota(this.o()!) : null));
  protected color = computed(() => colorEncaje(this.nota()));
  protected salario = computed(() => (this.o() ? salario(this.o()!.salario_min, this.o()!.salario_max) : null));
  protected cerrada = computed(() => !!this.o()?.estado.match(/^(enviada|descartada)/));
  protected readonly nombreEstado = nombreEstado;
  protected readonly lugar = lugarOferta;

  constructor() {
    effect(() => this.cargar(this.id()));
    this.api.invoke(listarCvs).then(
      (l) => this.cvs.set(l.filter((c) => c.confirmado)),
      () => this.cvs.set([]),
    );
  }

  private async cargar(id: string) {
    this.error.set(null);
    this.confirmarEnvio.set(false);
    try {
      const o = await this.api.invoke(verOferta, { ident: id });
      this.o.set(o);
      this.carta.set(o.carta ?? '');
      this.descripcion.set('');
      this.cvElegido.set(o.cv_id ?? null); // al rehacer, por defecto el mismo CV de la vez anterior
    } catch (e) {
      this.o.set(null);
      this.error.set(mensajeError(e));
    }
  }

  /** Ejecuta una acción; si devuelve una tarea, la sigue hasta el final. Luego recarga la ficha y el radar. */
  private async hacer(nombre: string, accion: () => Promise<unknown>) {
    this.ocupado.set(nombre);
    this.error.set(null);
    try {
      const r = await accion();
      if (r && typeof r === 'object' && 'tarea_id' in r) {
        await this.tareas.seguir(nombre, Promise.resolve(r as TareaLanzada));
      }
      await this.cargar(this.id());
      this.cambio.emit();
    } catch (e) {
      this.error.set(mensajeError(e));
    } finally {
      this.ocupado.set(null);
    }
  }

  protected analizar() {
    this.hacer('Analizando', () => this.api.invoke(analizarOferta, { ident: this.id() }));
  }

  protected preparar() {
    this.hacer('Preparando CV y carta', () => this.api.invoke(prepararOferta, { ident: this.id(), body: { cv_id: this.cvElegido() } }),
    );
  }

  protected completar() {
    const texto = this.descripcion().trim();
    this.hacer('Preparando con la descripción', () =>
      this.api.invoke(completarOferta, { ident: this.id(), body: { texto } }),
    );
  }

  protected guardar() {
    this.hacer('Guardando carta', () =>
      this.api.invoke(guardarCarta, { ident: this.id(), body: { texto: this.carta() } }),
    );
  }

  protected descartar() {
    this.hacer('Descartando', () =>
      this.api.invoke(cambiarEstado, { ident: this.id(), body: { accion: 'descartar' } }),
    );
  }

  protected enviadaAMano() {
    this.hacer('Marcando como enviada', () =>
      this.api.invoke(cambiarEstado, { ident: this.id(), body: { accion: 'enviada_a_mano' } }),
    );
  }

  /** Solo llega aquí tras pulsar "Enviar ahora" en la confirmación, que enseña destinatario, CV y carta (D2). */
  protected enviarAhora() {
    this.confirmarEnvio.set(false);
    this.hacer('Enviando', () => this.api.invoke(enviar, { ident: this.id(), body: { confirmar: true } }));
  }
}

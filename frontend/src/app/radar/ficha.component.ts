import { Component, computed, effect, inject, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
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
import { CvResumen, OfertaDetalle, ResultadoPreparar, TareaLanzada } from '../api/models';
import { colorEncaje, fechaLarga, lugarOferta, nombreEstado, nota, salario } from '../nucleo/encaje';
import { TareasService, mensajeError } from '../nucleo/tareas.service';

/** Ficha de una oferta: por qué encaja, qué falta y qué se puede hacer con ella. */
type Accion = 'analizar' | 'preparar' | 'completar' | 'guardar' | 'descartar' | 'recuperar' | 'a_mano' | 'enviar';

/** Nombre de cada acción en la cabecera mientras dura (`TareasService`). */
const TITULOS: Record<Accion, string> = {
  analizar: $localize`Analizando`,
  preparar: $localize`Preparando CV y carta`,
  completar: $localize`Preparando con la descripción`,
  guardar: $localize`Guardando carta`,
  descartar: $localize`Descartando`,
  recuperar: $localize`Recuperando`,
  a_mano: $localize`Marcando como enviada`,
  enviar: $localize`Enviando`,
};

@Component({
  selector: 'app-ficha',
  imports: [FormsModule, RouterLink],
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
  protected ocupado = signal<Accion | null>(null); // la acción en curso
  private tareaId = signal<number | null>(null);
  /** Último aviso de la tarea en curso (p. ej. que espera turno del modelo local, D66); viene del servidor, en español. */
  protected avisoTarea = computed(() => {
    const id = this.tareaId();
    return id === null ? null : (this.tareas.activas().find((t) => t.id === id)?.tarea?.mensajes.at(-1) ?? null);
  });
  protected carta = signal('');
  /** El CV ya está adaptado y la carta se escribe en su propia tarea (D68). */
  protected escribiendo = signal(false);
  /** Al pegar la descripción: el filtro la habría descartado; no se prepara sola (D69). Viene del servidor. */
  protected avisoFiltro = signal<string | null>(null);
  /** La oferta parece cerrada y no se ha preparado (D71): el motivo, del servidor. */
  protected noDisponible = signal<string | null>(null);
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
  protected readonly fechaLarga = fechaLarga;
  protected readonly tituloModelo = $localize`Puntuación del modelo`;
  protected readonly tituloRapido = $localize`Encaje rápido, sin modelo`;
  protected readonly sinEmpresa = $localize`Empresa sin indicar`;

  constructor() {
    effect(() => this.cargar(this.id()));
    this.api.invoke(listarCvs).then(
      (l) => this.cvs.set(l.filter((c) => c.confirmado)),
      () => this.cvs.set([]),
    );
  }

  /** La oferta que enseña la ficha: los avisos de una acción son de su oferta y se borran al cambiar de oferta. */
  private cargada: string | null = null;

  private async cargar(id: string) {
    if (id !== this.cargada) {
      this.cargada = id;
      this.avisoFiltro.set(null);
      this.noDisponible.set(null);
    }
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
  private async hacer(cual: Accion, accion: () => Promise<unknown>) {
    const id = this.id();
    this.ocupado.set(cual);
    this.error.set(null);
    this.avisoFiltro.set(null);
    this.noDisponible.set(null);
    try {
      const r = await accion();
      if (r && typeof r === 'object' && 'tarea_id' in r) {
        this.tareaId.set((r as TareaLanzada).tarea_id);
        const t = await this.tareas.seguir(TITULOS[cual], Promise.resolve(r as TareaLanzada));
        const res = t.resultado as unknown as ResultadoPreparar | null;
        const carta = res?.tarea_carta;
        // si mientras tanto se abrió otra oferta, el aviso no es suyo
        if (res?.aviso && this.id() === id) this.avisoFiltro.set(res.aviso);
        if (res?.cerrada && this.id() === id) this.noDisponible.set(res.cerrada);
        if ((cual === 'preparar' || cual === 'completar') && carta != null) {
          // D68: el CV ya está; se enseña mientras se escribe la carta
          await this.cargar(this.id());
          this.cambio.emit();
          this.escribiendo.set(true);
          this.tareaId.set(carta);
          await this.tareas.seguir($localize`Escribiendo la carta`, Promise.resolve({ tarea_id: carta }));
        }
      }
      await this.cargar(this.id());
      this.cambio.emit();
    } catch (e) {
      this.error.set(mensajeError(e));
    } finally {
      this.ocupado.set(null);
      this.tareaId.set(null);
      this.escribiendo.set(false);
    }
  }

  protected analizar() {
    this.hacer('analizar', () => this.api.invoke(analizarOferta, { ident: this.id() }));
  }

  /** `forzar`: aunque la oferta parezca cerrada (D71). */
  protected preparar(forzar = false) {
    this.hacer('preparar', () =>
      this.api.invoke(prepararOferta, { ident: this.id(), body: { cv_id: this.cvElegido(), forzar } }),
    );
  }

  protected completar() {
    const texto = this.descripcion().trim();
    this.hacer('completar', () =>
      this.api.invoke(completarOferta, { ident: this.id(), body: { texto } }),
    );
  }

  protected guardar() {
    this.hacer('guardar', () =>
      this.api.invoke(guardarCarta, { ident: this.id(), body: { texto: this.carta() } }),
    );
  }

  protected descartar() {
    this.hacer('descartar', () =>
      this.api.invoke(cambiarEstado, { ident: this.id(), body: { accion: 'descartar' } }),
    );
  }

  protected recuperar() {
    this.hacer('recuperar', () =>
      this.api.invoke(cambiarEstado, { ident: this.id(), body: { accion: 'recuperar' } }),
    );
  }

  protected enviadaAMano() {
    this.hacer('a_mano', () =>
      this.api.invoke(cambiarEstado, { ident: this.id(), body: { accion: 'enviada_a_mano' } }),
    );
  }

  /** Solo llega aquí tras pulsar "Enviar ahora" en la confirmación, que enseña destinatario, CV y carta (D2). */
  protected enviarAhora() {
    this.confirmarEnvio.set(false);
    this.hacer('enviar', () => this.api.invoke(enviar, { ident: this.id(), body: { confirmar: true } }));
  }
}

import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Api } from '../api/api';
import { adaptarRapido, cancelarTarea, listarCvs } from '../api/functions';
import { AdaptacionRapida, CvResumen, ResultadoRapido } from '../api/models';
import { TareaCancelada, TareasService, mensajeError } from '../nucleo/tareas.service';

/** Adaptación rápida (D51): un CV y una oferta -> carta, CV en PDF y huecos, sin guardar nada en el radar. */
@Component({
  selector: 'app-rapido',
  imports: [FormsModule, RouterLink],
  templateUrl: './rapido.page.html',
  host: { class: 'block h-full overflow-y-auto' },
})
export class RapidoPage implements OnInit {
  private api = inject(Api);
  private tareas = inject(TareasService);

  protected cvs = signal<CvResumen[]>([]);
  /** id de un CV confirmado, o 'pegar' para usar un texto sin guardarlo. */
  protected origenCv = signal<number | 'pegar'>('pegar');
  protected textoCv = signal('');
  protected oferta = signal('');
  protected url = signal('');
  protected empresa = signal('');
  protected puesto = signal('');

  protected ocupado = signal(false);
  protected error = signal<string | null>(null);
  protected resultado = signal<ResultadoRapido | null>(null);
  protected copiada = signal(false);
  protected aviso = signal<string | null>(null);
  protected cancelando = signal(false);

  private enCurso = computed(() => this.tareas.activas().find((x) => x.tarea?.tipo === 'adaptar_rapido'));
  protected fase = computed(() => {
    const t = this.enCurso()?.tarea;
    return t ? `${t.mensajes.at(-1) ?? $localize`Empezando…`} (${t.progreso} %)` : null;
  });
  /** Se puede cancelar en cuanto se conoce el id de la tarea (tras el primer sondeo). */
  protected puedeCancelar = computed(() => this.ocupado() && !!this.enCurso() && !this.cancelando());
  protected listo = computed(
    () =>
      (this.origenCv() !== 'pegar' || this.textoCv().trim().length >= 80) &&
      (this.oferta().trim().length >= 50 || /^https?:\/\//.test(this.url().trim())),
  );

  async ngOnInit() {
    try {
      const confirmados = (await this.api.invoke(listarCvs)).filter((c) => c.confirmado);
      this.cvs.set(confirmados);
      const defecto = confirmados.find((c) => c.por_defecto) ?? confirmados[0];
      if (defecto) this.origenCv.set(defecto.id);
    } catch (e) {
      this.error.set(mensajeError(e));
    }
  }

  protected async adaptar() {
    const origen = this.origenCv();
    const url = this.url().trim();
    const body: AdaptacionRapida = {
      ...(origen === 'pegar' ? { texto_cv: this.textoCv() } : { cv_id: origen }),
      ...(url ? { url } : { oferta: this.oferta() }),
      empresa: this.empresa().trim() || null,
      puesto: this.puesto().trim() || null,
    };
    this.ocupado.set(true);
    this.error.set(null);
    this.resultado.set(null);
    this.copiada.set(false);
    this.aviso.set(null);
    try {
      const t = await this.tareas.seguir($localize`Adaptación rápida`, this.api.invoke(adaptarRapido, { body }), 1200);
      this.resultado.set(t.resultado as unknown as ResultadoRapido);
    } catch (e) {
      if (e instanceof TareaCancelada) this.aviso.set($localize`Adaptación cancelada.`);
      else this.error.set(mensajeError(e));
    } finally {
      this.ocupado.set(false);
      this.cancelando.set(false);
    }
  }

  /** El servidor la marca como cancelada al momento; el sondeo lo ve y libera el formulario (D52). */
  protected async cancelar() {
    const id = this.enCurso()?.id;
    if (!id) return;
    this.cancelando.set(true);
    try {
      await this.api.invoke(cancelarTarea, { tarea_id: id });
    } catch (e) {
      this.error.set(mensajeError(e));
      this.cancelando.set(false);
    }
  }

  protected async copiar(texto: string) {
    try {
      await navigator.clipboard.writeText(texto);
      this.copiada.set(true);
    } catch {
      this.copiada.set(false);
    }
  }
}

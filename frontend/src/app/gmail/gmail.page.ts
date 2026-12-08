import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Api } from '../api/api';
import { estadoGmail, leerAlertasGmail, probarGmail } from '../api/functions';
import { EstadoGmail, Prueba, ResultadoGmail } from '../api/models';
import { TareaCancelada, TareasService, mensajeError } from '../nucleo/tareas.service';

/** Gmail como fuente (D24, W4.2): probar la cuenta y leer las alertas de empleo (el `scan` de la CLI). */
@Component({
  selector: 'app-gmail',
  imports: [FormsModule, RouterLink],
  templateUrl: './gmail.page.html',
  host: { class: 'block h-full overflow-y-auto' },
})
export class GmailPage implements OnInit {
  private api = inject(Api);
  private tareas = inject(TareasService);

  protected estado = signal<EstadoGmail | null>(null);
  protected todos = signal(false);
  protected probando = signal(false);
  protected leyendo = signal(false);
  protected prueba = signal<Prueba | null>(null);
  protected resultado = signal<ResultadoGmail | null>(null);

  // un error por origen: que una cosa salga bien no borra el fallo de otra
  protected errorCarga = signal<string | null>(null);
  protected errorLeer = signal<string | null>(null);

  async ngOnInit() {
    try {
      this.estado.set(await this.api.invoke(estadoGmail));
    } catch (e) {
      this.errorCarga.set($localize`No pude saber si Gmail está configurado: ${mensajeError(e)}:error:`);
    }
  }

  protected async probar() {
    this.probando.set(true);
    this.prueba.set(null);
    try {
      this.prueba.set(await this.api.invoke(probarGmail));
    } catch (e) {
      this.prueba.set({ ok: false, mensaje: mensajeError(e) });
    } finally {
      this.probando.set(false);
    }
  }

  protected async leer() {
    this.leyendo.set(true);
    this.errorLeer.set(null);
    this.resultado.set(null);
    try {
      const t = await this.tareas.seguir($localize`Leyendo alertas de Gmail`, this.api.invoke(leerAlertasGmail, { todos: this.todos() }));
      // el resultado de una tarea no tiene tipo en la API: lo que falte cuenta como 0
      const r = (t.resultado ?? {}) as Partial<ResultadoGmail>;
      this.resultado.set({
        correos: r.correos ?? 0,
        procesados: r.procesados ?? 0,
        fallidos: r.fallidos ?? 0,
        ofertas_nuevas: r.ofertas_nuevas ?? 0,
        aptas: r.aptas ?? 0,
      });
    } catch (e) {
      this.errorLeer.set(e instanceof TareaCancelada ? $localize`Cancelada. Los correos ya procesados quedan como leídos.` : mensajeError(e));
    } finally {
      this.leyendo.set(false);
    }
  }
}

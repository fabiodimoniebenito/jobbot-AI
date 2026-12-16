import { Component, OnInit, inject, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { FiltroEmpresa } from '../api/models';
import { ConfigService } from '../nucleo/config.service';
import { nombrePais } from '../nucleo/encaje';
import { idiomaActual } from '../nucleo/idioma';

/** «todas sus ofertas», «"java" · España · solo en remoto»… El filtro propio de una empresa vigilada (D89). */
export function resumenFiltro(f: FiltroEmpresa): string {
  const partes = [f.palabras?.trim() ? `«${f.palabras.trim()}»` : $localize`todas sus ofertas`];
  if (f.pais) partes.push(nombrePais(f.pais));
  if (f.remoto) partes.push($localize`solo en remoto`);
  return partes.join(' · ');
}

/** Formulario corto del filtro de una empresa: todo opcional. Sin palabras, entran todas sus ofertas (D89). */
@Component({
  selector: 'app-filtro-empresa',
  imports: [FormsModule],
  template: `
    <form class="grid gap-3 rounded-lg border border-linea bg-superficie p-3 sm:grid-cols-[1fr_11rem_auto] sm:items-end"
          (ngSubmit)="enviar()">
      <div>
        <label class="etiqueta" [attr.for]="id + '-palabras'" i18n>Palabras (opcional)</label>
        <input [id]="id + '-palabras'" name="palabras" class="campo" maxlength="200"
               placeholder="Vacío = todas sus ofertas" i18n-placeholder
               [ngModel]="palabras()" (ngModelChange)="palabras.set($event)" />
      </div>
      <div>
        <label class="etiqueta" [attr.for]="id + '-pais'" i18n>País</label>
        <select [id]="id + '-pais'" name="pais" class="campo" [ngModel]="pais()" (ngModelChange)="pais.set($event)">
          <option value="" i18n>Cualquiera</option>
          @for (p of paises(); track p.codigo) {
            <option [value]="p.codigo">{{ p.nombre }}</option>
          }
        </select>
      </div>
      <label class="flex items-center gap-2 pb-2 text-sm">
        <input type="checkbox" name="remoto" class="accent-e3" [ngModel]="remoto()" (ngModelChange)="remoto.set($event)" />
        <ng-container i18n>Solo en remoto</ng-container>
      </label>
      <div class="flex flex-wrap gap-2 sm:col-span-3">
        <button type="submit" class="boton-principal" [disabled]="ocupada()">{{ rotulo() }}</button>
        <button type="button" class="boton" (click)="cancelar.emit()" i18n>Cancelar</button>
      </div>
    </form>
  `,
})
export class FiltroEmpresaComponent implements OnInit {
  private configuracion = inject(ConfigService);
  private static siguiente = 0;
  protected readonly id = `filtro-${FiltroEmpresaComponent.siguiente++}`;

  readonly inicial = input<FiltroEmpresa | null | undefined>(null);
  readonly rotulo = input($localize`Guardar`);
  readonly ocupada = input(false);
  readonly guardar = output<FiltroEmpresa>();
  readonly cancelar = output<void>();

  protected palabras = signal('');
  protected pais = signal('');
  protected remoto = signal(false);
  protected paises = signal<{ codigo: string; nombre: string }[]>([]);

  async ngOnInit() {
    const f = this.inicial();
    this.palabras.set(f?.palabras ?? '');
    this.pais.set(f?.pais ?? '');
    this.remoto.set(f?.remoto ?? false);
    try {
      const c = await this.configuracion.cargar();
      // los países de las fuentes y, si el filtro ya tenía otro, también ese
      const codigos = new Set([...c.paises_adzuna, ...c.paises_jooble, ...(f?.pais ? [f.pais] : [])]);
      this.paises.set(
        [...codigos]
          .map((codigo) => ({ codigo, nombre: nombrePais(codigo) }))
          .sort((a, b) => a.nombre.localeCompare(b.nombre, idiomaActual())),
      );
    } catch {
      // sin la configuración solo se puede elegir «Cualquiera»: el resto del filtro funciona
    }
  }

  protected enviar() {
    this.guardar.emit({ palabras: this.palabras().trim(), pais: this.pais() || null, remoto: this.remoto() });
  }
}

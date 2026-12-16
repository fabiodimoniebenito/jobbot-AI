import { Component, Injector, OnInit, afterNextRender, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api } from '../api/api';
import { cambiarAjustes, listarAjustes, probarAjuste } from '../api/functions';
import { AjusteVista } from '../api/models';
import { ConfigService } from '../nucleo/config.service';
import { mensajeError } from '../nucleo/tareas.service';

type Grupo = AjusteVista['grupo'];
type Servicio = 'modelo' | 'adzuna' | 'jooble';

/** Nombre y ayuda de cada ajuste (la API solo da la clave, el tipo y su estado). */
const TEXTOS: Record<string, { nombre: string; ayuda?: string }> = {
  LLM_PROVIDER: { nombre: $localize`Proveedor`, ayuda: $localize`Anthropic (de pago, en la nube) u Ollama (gratis, en tu equipo y más lento).` },
  ANTHROPIC_API_KEY: { nombre: $localize`Clave de Anthropic`, ayuda: $localize`En console.anthropic.com, apartado API keys.` },
  CLAUDE_MODEL: { nombre: $localize`Modelo de redacción`, ayuda: $localize`Escribe la carta y adapta el CV.` },
  SCORE_MODEL: { nombre: $localize`Modelo de puntuación`, ayuda: $localize`Lee las ofertas y las puntúa: conviene uno barato.` },
  IMPORT_MODEL: { nombre: $localize`Modelo para importar CVs`, ayuda: $localize`Pasa a datos un CV subido; si no lo pones, el de puntuación.` },
  OLLAMA_URL: { nombre: $localize`Dirección de Ollama` },
  MIN_SCORE: { nombre: $localize`Puntuación mínima`, ayuda: $localize`De 0 a 100. Por debajo, una oferta analizada se descarta.` },
  EXCLUIR_TITULOS: {
    nombre: $localize`Puestos excluidos`,
    ayuda: $localize`Raíces separadas por comas: si el título contiene una, la oferta se descarta sin llamar al modelo.`,
  },
  ADZUNA_APP_ID: { nombre: $localize`Adzuna: App ID`, ayuda: $localize`Gratis en developer.adzuna.com (uso personal).` },
  ADZUNA_APP_KEY: { nombre: $localize`Adzuna: App Key` },
  JOOBLE_CLAVES: {
    nombre: $localize`Jooble: una clave por país`,
    ayuda: $localize`Con la forma es:CLAVE,ie:CLAVE. Gratis en es.jooble.org/api/about, ie.jooble.org/api/about…`,
  },
  SEMILLA_PAISES: {
    nombre: $localize`Semilla: países`,
    ayuda: $localize`Países de las rondas de Tech.eu, en inglés y separados por comas: Spain, Portugal, UK, Germany…`,
  },
  GMAIL_USER: { nombre: $localize`Cuenta de Gmail` },
  GMAIL_APP_PASSWORD: {
    nombre: $localize`Contraseña de aplicación`,
    ayuda: $localize`Las 16 letras de myaccount.google.com/apppasswords. No es la contraseña de tu cuenta.`,
  },
  ALERT_LABEL: { nombre: $localize`Etiqueta de las alertas`, ayuda: $localize`La etiqueta de Gmail en la que entran tus alertas de empleo.` },
  MAPA_TESELAS: { nombre: $localize`Teselas del mapa`, ayuda: $localize`Dirección con {z}, {x} e {y}.` },
  MAPA_ATRIBUCION: { nombre: $localize`Atribución del mapa`, ayuda: $localize`Lo que exigen las condiciones del proveedor de teselas.` },
};

const GRUPOS: { id: Grupo; nombre: string; texto: string; probar?: Servicio[] }[] = [
  { id: 'modelo', nombre: $localize`Modelo`, texto: $localize`Quién analiza las ofertas y redacta la carta y el CV.`, probar: ['modelo'] },
  { id: 'ofertas', nombre: $localize`Ofertas`, texto: $localize`Qué ofertas se descartan sin que las veas.` },
  { id: 'fuentes', nombre: $localize`Fuentes`, texto: $localize`Claves de los portales que consulta el radar.`, probar: ['adzuna', 'jooble'] },
  { id: 'gmail', nombre: $localize`Gmail`, texto: $localize`Para leer tus alertas de empleo y enviar candidaturas.` },
  { id: 'mapa', nombre: $localize`Mapa`, texto: $localize`El fondo del mapa de ofertas.` },
];

const SOLO_OLLAMA = new Set(['OLLAMA_URL']);
const SOLO_ANTHROPIC = new Set(['ANTHROPIC_API_KEY']);

/** Ajustes (D62): lo que antes solo se podía poner en el .env. Mandan sobre el .env; los secretos no vuelven nunca. */
@Component({
  selector: 'app-ajustes',
  imports: [FormsModule],
  templateUrl: './ajustes.page.html',
  host: { class: 'block h-full overflow-y-auto' },
})
export class AjustesPage implements OnInit {
  private api = inject(Api);
  private config = inject(ConfigService);
  private injector = inject(Injector);

  protected readonly grupos = GRUPOS;
  protected readonly textos = TEXTOS;
  protected lista = signal<AjusteVista[]>([]);
  /** Cambios sin guardar: clave -> valor nuevo, o null para quitar el ajuste. */
  protected borrador = signal<Record<string, string | null>>({});
  /** Secretos con el campo abierto para escribir uno nuevo. */
  protected editando = signal<ReadonlySet<string>>(new Set());
  protected guardando = signal(false);
  protected aviso = signal<string | null>(null);
  protected pruebas = signal<Partial<Record<Servicio, { ok: boolean; mensaje: string } | 'probando'>>>({});

  // un error por origen: que una cosa salga bien no borra el fallo de otra
  protected errorCarga = signal<string | null>(null);
  protected errorGuardar = signal<string | null>(null);

  private peticion = 0;
  /** Sube al guardar: el resultado de una prueba lanzada antes (con las claves de antes) se descarta. */
  private generacion = 0;

  protected hayCambios = computed(() => Object.keys(this.borrador()).length > 0);
  protected proveedor = computed(() => this.valorDe('LLM_PROVIDER') ?? 'anthropic');

  ngOnInit() {
    this.recargar();
  }

  private async recargar() {
    const mia = ++this.peticion;
    try {
      const lista = await this.api.invoke(listarAjustes);
      if (mia !== this.peticion) return;
      this.lista.set(lista);
      this.errorCarga.set(null);
    } catch (e) {
      if (mia !== this.peticion) return;
      this.errorCarga.set($localize`No pude leer los ajustes: ${mensajeError(e)}:error:`);
    }
  }

  protected del(grupo: Grupo): AjusteVista[] {
    const p = this.proveedor();
    return this.lista().filter(
      (a) =>
        a.grupo === grupo &&
        !(p !== 'ollama' && SOLO_OLLAMA.has(a.clave)) &&
        !(p === 'ollama' && SOLO_ANTHROPIC.has(a.clave)),
    );
  }

  /** Valor que se ve: el del borrador si se ha tocado, si no el actual. */
  protected valorDe(clave: string): string | null {
    const b = this.borrador();
    if (clave in b) return b[clave];
    return this.lista().find((a) => a.clave === clave)?.valor ?? null;
  }

  protected cambiado(clave: string): boolean {
    return clave in this.borrador();
  }

  protected poner(a: AjusteVista, valor: string) {
    this.aviso.set(null);
    this.borrador.update((b) => {
      const sigue = { ...b };
      // un secreto a medio escribir y borrado no es "quitarlo": para eso está el botón Quitar
      if (a.secreto ? valor === '' : valor === (a.valor ?? '')) delete sigue[a.clave];
      else sigue[a.clave] = valor;
      return sigue;
    });
  }

  /** Quitar el ajuste hecho aquí: vuelve el valor del .env o el de por defecto. */
  protected quitar(a: AjusteVista) {
    this.aviso.set(null);
    this.cerrar(a);
    this.borrador.update((b) => ({ ...b, [a.clave]: null }));
  }

  protected deshacer(a: AjusteVista) {
    this.cerrar(a);
    this.borrador.update((b) => {
      const { [a.clave]: _, ...resto } = b;
      return resto;
    });
  }

  protected descartar() {
    this.borrador.set({});
    this.editando.set(new Set());
  }

  protected abrir(a: AjusteVista) {
    this.editando.update((s) => new Set(s).add(a.clave));
    // el campo aparece al abrirlo: el foco va a él para escribir sin otro clic
    afterNextRender(() => document.getElementById(`aj-${a.clave}`)?.focus(), { injector: this.injector });
  }

  private cerrar(a: AjusteVista) {
    this.editando.update((s) => {
      const n = new Set(s);
      n.delete(a.clave);
      return n;
    });
  }

  protected async guardar() {
    this.errorGuardar.set(null);
    this.guardando.set(true);
    const enviados = { ...this.borrador() };
    try {
      const lista = await this.api.invoke(cambiarAjustes, { body: { cambios: enviados } });
      ++this.peticion; // una lectura anterior que llegue tarde no pisa esto
      ++this.generacion;
      this.lista.set(lista);
      this.errorCarga.set(null);
      // lo que se tocó mientras se guardaba no se envió: se queda en el borrador
      const pendientes = Object.entries(this.borrador()).filter(([c, v]) => !(c in enviados) || enviados[c] !== v);
      this.borrador.set(Object.fromEntries(pendientes));
      this.editando.update((s) => new Set([...s].filter((c) => pendientes.some(([p]) => p === c))));
      this.pruebas.set({});
      this.aviso.set($localize`Guardado. Vale ya para la web y para la línea de comandos.`);
    } catch (e) {
      this.errorGuardar.set(mensajeError(e));
      return;
    } finally {
      this.guardando.set(false);
    }
    try {
      await this.config.recargar(); // el mapa y el aviso de Adzuna lo leen de /api/config
    } catch {
      this.aviso.set($localize`Guardado, pero el mapa y las fuentes no se han enterado aún: recarga la página.`);
    }
  }

  protected async probar(s: Servicio) {
    const gen = this.generacion;
    this.pruebas.update((p) => ({ ...p, [s]: 'probando' }));
    let r: { ok: boolean; mensaje: string };
    try {
      r = await this.api.invoke(probarAjuste, { servicio: s });
    } catch (e) {
      r = { ok: false, mensaje: mensajeError(e) };
    }
    if (gen !== this.generacion) return; // se guardó entre medias: probó las claves de antes
    this.pruebas.update((p) => ({ ...p, [s]: r }));
  }

  protected resultado(s: Servicio) {
    const r = this.pruebas()[s];
    return r === 'probando' ? null : r;
  }

  protected origenTexto(a: AjusteVista): string {
    if (a.ilegible) return $localize`guardado, pero no se puede leer: vuelve a escribirlo`;
    return { ajustes: $localize`puesto aquí`, env: $localize`del archivo .env`, defecto: $localize`valor por defecto` }[a.origen];
  }

  protected readonly rotuloProbar: Record<Servicio, string> = {
    modelo: $localize`Probar el modelo`,
    adzuna: $localize`Probar Adzuna`,
    jooble: $localize`Probar Jooble`,
  };
  protected readonly nuevaClave = $localize`Escribe la nueva`;

  protected rotuloRestablecer(clave: string) {
    return $localize`Volver al valor del .env o por defecto: ${this.textos[clave]?.nombre ?? clave}:ajuste:`;
  }
}

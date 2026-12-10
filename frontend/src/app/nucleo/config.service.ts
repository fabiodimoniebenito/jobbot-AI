import { Injectable, inject, signal } from '@angular/core';
import { Api } from '../api/api';
import { configWeb } from '../api/functions';
import { ConfigWeb } from '../api/models';

@Injectable({ providedIn: 'root' })
export class ConfigService {
  private api = inject(Api);
  readonly config = signal<ConfigWeb | null>(null);
  /** Número de la última petición: una respuesta anterior a un `recargar()` no pisa la configuración nueva. */
  private peticion = 0;
  /** La primera carga en curso: la cabecera y las páginas la piden a la vez al arrancar y comparten una petición. */
  private enCurso: Promise<ConfigWeb> | null = null;

  async cargar(): Promise<ConfigWeb> {
    const guardada = this.config();
    if (guardada) return guardada;
    this.enCurso ??= this.pedir().finally(() => (this.enCurso = null));
    return this.enCurso;
  }

  /** Tras cambiar los Ajustes (D62): el mapa y la disponibilidad de las fuentes salen de aquí. Si falla, se olvida la
   * guardada para que el próximo `cargar()` vuelva a pedirla. */
  async recargar(): Promise<ConfigWeb> {
    try {
      return await this.pedir();
    } catch (e) {
      this.config.set(null);
      throw e;
    }
  }

  private async pedir(): Promise<ConfigWeb> {
    const mia = ++this.peticion;
    const c = await this.api.invoke(configWeb);
    if (mia === this.peticion) this.config.set(c);
    // una respuesta vieja no se publica: quien la pidió recibe la vigente si ya la hay
    return mia === this.peticion ? c : (this.config() ?? c);
  }
}

import { Injectable, inject, signal } from '@angular/core';
import { Api } from '../api/api';
import { configWeb } from '../api/functions';
import { ConfigWeb } from '../api/models';

@Injectable({ providedIn: 'root' })
export class ConfigService {
  private api = inject(Api);
  readonly config = signal<ConfigWeb | null>(null);

  async cargar(): Promise<ConfigWeb> {
    const c = this.config() ?? (await this.api.invoke(configWeb));
    this.config.set(c);
    return c;
  }
}

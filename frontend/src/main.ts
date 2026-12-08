import { LOCALE_ID } from '@angular/core';
import { registerLocaleData } from '@angular/common';
import { loadTranslations } from '@angular/localize';
import { idiomaInicial } from './app/nucleo/idioma';

/** El idioma se carga ANTES de importar la app (D64): sus módulos usan $localize al cargarse (rutas, textos). */
async function arrancar() {
  const idioma = idiomaInicial();
  if (idioma === 'en') {
    const { default: mensajes } = await import('./locale/messages.en.json');
    loadTranslations(mensajes.translations);
    registerLocaleData((await import('@angular/common/locales/en')).default);
  } else {
    registerLocaleData((await import('@angular/common/locales/es')).default);
  }
  $localize.locale = idioma;
  document.documentElement.lang = idioma;

  const [{ bootstrapApplication }, { appConfig }, { App }] = await Promise.all([
    import('@angular/platform-browser'),
    import('./app/app.config'),
    import('./app/app'),
  ]);
  await bootstrapApplication(App, {
    ...appConfig,
    providers: [...appConfig.providers, { provide: LOCALE_ID, useValue: idioma }],
  });
}

arrancar().catch((err) => console.error(err));

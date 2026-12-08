/** Idioma de la interfaz (D64): español (el del código) o inglés. Se elige antes de arrancar y cambiarlo recarga. */
export type Idioma = 'es' | 'en';

const CLAVE = 'jobbot.idioma';

/** El guardado en este navegador; si no hay, inglés solo si el navegador lo prefiere. */
export function idiomaInicial(): Idioma {
  let guardado: string | null = null;
  try {
    guardado = localStorage.getItem(CLAVE);
  } catch {
    // almacenamiento bloqueado: se decide por el navegador
  }
  if (guardado === 'es' || guardado === 'en') return guardado;
  return navigator.language?.toLowerCase().startsWith('en') ? 'en' : 'es';
}

export function idiomaActual(): Idioma {
  return $localize.locale === 'en' ? 'en' : 'es';
}

export function cambiarIdioma(idioma: Idioma) {
  try {
    localStorage.setItem(CLAVE, idioma);
  } catch {
    // sin almacenamiento no se recuerda, pero la recarga de abajo no lo aplicaría: se avisa en consola
    console.warn('No se puede guardar el idioma en este navegador.');
  }
  location.reload();
}

import { signal } from '@angular/core';

export type Tema = 'claro' | 'oscuro';

const CLAVE = 'jobbot.tema';
/** El fondo de la página en cada tema, para la barra del navegador en el móvil (`theme-color`). */
const COLOR_BARRA: Record<Tema, string> = { claro: '#f3f4f1', oscuro: '#0f1114' };

/** El tema guardado en el navegador o, si no hay (o no se puede leer), el del sistema. `index.html` hace lo mismo
 *  antes de cargar la app, para que no parpadee en claro al abrirla (D74). */
function inicial(): Tema {
  let guardado: string | null = null;
  try {
    guardado = localStorage.getItem(CLAVE);
  } catch {
    // almacenamiento bloqueado: se usa el del sistema
  }
  if (guardado === 'claro' || guardado === 'oscuro') return guardado;
  return globalThis.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'oscuro' : 'claro';
}

export const tema = signal<Tema>(inicial());

/** Cambia el tema aunque no se pueda guardar: guardarlo es una comodidad, no un requisito. */
export function cambiarTema(nuevo: Tema) {
  try {
    localStorage.setItem(CLAVE, nuevo);
  } catch {
    // sin almacenamiento (bloqueado o lleno): vale para esta visita
  }
  document.documentElement.dataset['tema'] = nuevo;
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', COLOR_BARRA[nuevo]);
  tema.set(nuevo);
}

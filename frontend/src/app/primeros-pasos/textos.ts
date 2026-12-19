import { Paso } from '../api/models';

/** Título y detalle de un paso en el idioma de la interfaz (D64). El servidor los manda en español; si llega una
 *  variante que la interfaz aún no conoce, se usan esos. */
export function textoPaso(p: Paso): { titulo: string; detalle: string } {
  const v = p.valores;
  const textos: Record<string, () => [string, string]> = {
    'modelo.ollama': () => [
      $localize`Elegir el modelo`,
      $localize`Ollama en ${v['url']}:url:. Pulsa «Probar el modelo» para ver que responde.`,
    ],
    'modelo.con_clave': () => [$localize`Poner la clave del modelo`, $localize`Clave de Anthropic puesta.`],
    'modelo.demo': () => [
      $localize`Elegir el modelo`,
      $localize`Demo: las respuestas salen de reglas fijas, sin modelo de IA.`,
    ],
    'modelo.sin_clave': () => [
      $localize`Poner la clave del modelo`,
      $localize`Falta la clave de Anthropic (o elige Ollama, gratis y en tu equipo).`,
    ],
    'cv.sin_cv': () => [
      $localize`Tener tu CV`,
      $localize`No hay un CV confirmado y predeterminado: sube el tuyo (o dáselo a tu agente), revísalo y confírmalo.`,
    ],
    'cv.ejemplo': () => [
      $localize`Tener tu CV`,
      $localize`«${v['nombre']}:nombre:» es el CV de ejemplo: pon el tuyo en cv_base.json o sube uno en Mis CVs.`,
    ],
    'cv.propio': () => [$localize`Tener tu CV`, $localize`Se usa «${v['nombre']}:nombre:» al preparar.`],
    'navegador.hay': () => [
      $localize`Navegador para el PDF`,
      $localize`Chromium instalado: jobbot puede hacer el PDF del CV.`,
    ],
    'navegador.falta': () => [
      $localize`Navegador para el PDF`,
      $localize`Falta Chromium (unos 150 MB): ejecuta «jobbot instalar» (o «py -m playwright install chromium»).`,
    ],
    'fuente.hay': () => [
      $localize`Conectar una fuente de ofertas`,
      $localize`Hay al menos una: Adzuna, Jooble, Gmail o empresas vigiladas.`,
    ],
    'fuente.falta': () => [
      $localize`Conectar una fuente de ofertas`,
      $localize`Pon la clave de Adzuna o de Jooble (gratis), tu Gmail o una empresa que vigilar.`,
    ],
    'busqueda.hay': () => [$localize`Crear una búsqueda`, $localize`Búsquedas activas: ${v['n']}:n:.`],
    'busqueda.falta': () => [
      $localize`Crear una búsqueda`,
      $localize`Di qué buscas (palabras, país y ciudad): la usan el radar y las empresas vigiladas.`,
    ],
    'ofertas.hay': () => [$localize`Traer ofertas`, $localize`Ofertas en la lista: ${v['n']}:n:.`],
    'ofertas.falta': () => [
      $localize`Traer ofertas`,
      $localize`Pulsa «Buscar ofertas nuevas», lee tus alertas de Gmail o pega una oferta.`,
    ],
  };
  const texto = textos[`${p.id}.${p.variante}`];
  if (!texto) return { titulo: p.titulo, detalle: p.detalle };
  const [titulo, detalle] = texto();
  return { titulo, detalle };
}

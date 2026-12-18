"""Primeros pasos (W4.3): qué falta para usar jobbot y dónde se arregla. Solo mira la configuración y la base: no
llama al modelo ni a ninguna fuente (para eso están los botones "Probar" de Ajustes y Gmail)."""
import json

from jobbot import config
from jobbot.infra import busquedas, cvs, empresas, pdf, storage
from jobbot.infra.fuentes import adzuna, jooble

EJEMPLO = config.BASE / "cv_base.example.json"


def _nombre_de_ejemplo() -> str | None:
    try:
        return json.loads(EJEMPLO.read_text(encoding="utf-8"))["datos"]["nombre"]
    except (OSError, ValueError, KeyError):
        return None


def _paso(id_: str, variante: str, titulo: str, hecho: bool, detalle: str, enlace: str, esencial: bool = False,
          **valores) -> dict:
    """`titulo` y `detalle` van en español; la interfaz los escribe en su idioma con `variante` y `valores` (D64)."""
    return {"id": id_, "variante": variante, "valores": {k: str(v) for k, v in valores.items()}, "titulo": titulo,
            "hecho": hecho, "detalle": detalle, "enlace": enlace, "esencial": esencial}


def comprobar() -> dict:
    """Pasos en orden. `listo`: están hechos los esenciales (sin ellos no se puede analizar ni preparar)."""
    pasos = []

    if config.ajuste("LLM_PROVIDER") == "demo":
        pasos.append(_paso("modelo", "demo", "Elegir el modelo", True,
                           "Demo: las respuestas salen de reglas fijas, sin modelo de IA.", "/herramientas/ajustes",
                           esencial=True))
    elif config.ajuste("LLM_PROVIDER") == "ollama":
        url = config.ajuste("OLLAMA_URL")
        pasos.append(_paso("modelo", "ollama", "Elegir el modelo", True,
                           f"Ollama en {url}. Pulsa «Probar el modelo» para ver que responde.",
                           "/herramientas/ajustes", esencial=True, url=url))
    else:
        clave = bool(config.ajuste("ANTHROPIC_API_KEY"))
        pasos.append(_paso("modelo", "con_clave" if clave else "sin_clave", "Poner la clave del modelo", clave,
                           "Clave de Anthropic puesta." if clave else
                           "Falta la clave de Anthropic (o elige Ollama, gratis y en tu equipo).",
                           "/herramientas/ajustes", esencial=True))

    lista = cvs.listar()
    defecto = next((c for c in lista if c["por_defecto"] and c["confirmado"]), None)
    de_ejemplo = defecto is not None and defecto["datos"].get("datos", {}).get("nombre") == _nombre_de_ejemplo()
    nombre = defecto["nombre"] if defecto else ""
    if defecto is None:
        variante, detalle = "sin_cv", ("No hay un CV confirmado y predeterminado: sube el tuyo (o dáselo a tu agente), "
                                     "revísalo y confírmalo.")
    elif de_ejemplo:
        variante = "ejemplo"
        detalle = f"«{nombre}» es el CV de ejemplo: pon el tuyo en cv_base.json o sube uno en Mis CVs."
    else:
        variante, detalle = "propio", f"Se usa «{nombre}» al preparar."
    pasos.append(_paso("cv", variante, "Tener tu CV", variante == "propio", detalle, "/cvs", esencial=True,
                       nombre=nombre))

    chromium = pdf.chromium_disponible()  # sin él no sale el PDF del CV (D91)
    pasos.append(_paso("navegador", "hay" if chromium else "falta", "Navegador para el PDF", chromium,
                       "Chromium instalado: jobbot puede hacer el PDF del CV." if chromium else
                       "Falta Chromium (unos 150 MB): ejecuta `jobbot instalar` (o `py -m playwright install chromium`).",
                       "/guia", esencial=True))

    hay_fuente = adzuna.configurada() or jooble.configurada() or bool(
        config.ajuste("GMAIL_USER") and config.ajuste("GMAIL_APP_PASSWORD")) or bool(empresas.listar(solo_activas=True))
    pasos.append(_paso("fuente", "hay" if hay_fuente else "falta", "Conectar una fuente de ofertas", hay_fuente,
                       "Hay al menos una: Adzuna, Jooble, Gmail o empresas vigiladas." if hay_fuente else
                       "Pon la clave de Adzuna o de Jooble (gratis), tu Gmail o una empresa que vigilar.",
                       "/herramientas/ajustes"))

    activas = len(busquedas.listar(solo_activas=True))
    pasos.append(_paso("busqueda", "hay" if activas else "falta", "Crear una búsqueda", activas > 0,
                       f"{activas} búsqueda(s) activa(s)." if activas else
                       "Di qué buscas (palabras, país y ciudad): la usan el radar y las empresas vigiladas.",
                       "/herramientas/busquedas", n=activas))

    total = sum(storage.contar_por_estado().values())
    pasos.append(_paso("ofertas", "hay" if total else "falta", "Traer ofertas", total > 0,
                       f"{total} oferta(s) en la lista." if total else
                       "Pulsa «Buscar ofertas nuevas», lee tus alertas de Gmail o pega una oferta.", "/ofertas", n=total))

    return {"pasos": pasos, "listo": all(p["hecho"] for p in pasos if p["esencial"])}

"""Primeros pasos (W4.3): qué falta para usar jobbot y dónde se arregla. Solo mira la configuración y la base: no
llama al modelo ni a ninguna fuente (para eso están los botones "Probar" de Ajustes y Gmail)."""
import json

from jobbot import config
from jobbot.infra import busquedas, cvs, empresas, storage
from jobbot.infra.fuentes import adzuna, jooble

EJEMPLO = config.BASE / "cv_base.example.json"


def _nombre_de_ejemplo() -> str | None:
    try:
        return json.loads(EJEMPLO.read_text(encoding="utf-8"))["datos"]["nombre"]
    except (OSError, ValueError, KeyError):
        return None


def _paso(id_: str, titulo: str, hecho: bool, detalle: str, enlace: str, esencial: bool = False) -> dict:
    return {"id": id_, "titulo": titulo, "hecho": hecho, "detalle": detalle, "enlace": enlace, "esencial": esencial}


def comprobar() -> dict:
    """Pasos en orden. `listo`: están hechos los esenciales (sin ellos no se puede analizar ni preparar)."""
    pasos = []

    if config.ajuste("LLM_PROVIDER") == "ollama":
        pasos.append(_paso("modelo", "Elegir el modelo", True,
                           f"Ollama en {config.ajuste('OLLAMA_URL')}. Pulsa «Probar el modelo» para ver que responde.",
                           "/herramientas/ajustes", esencial=True))
    else:
        clave = bool(config.ajuste("ANTHROPIC_API_KEY"))
        pasos.append(_paso("modelo", "Poner la clave del modelo", clave,
                           "Clave de Anthropic puesta." if clave else
                           "Falta la clave de Anthropic (o elige Ollama, gratis y en tu equipo).",
                           "/herramientas/ajustes", esencial=True))

    lista = cvs.listar()
    defecto = next((c for c in lista if c["por_defecto"] and c["confirmado"]), None)
    de_ejemplo = defecto is not None and defecto["datos"].get("datos", {}).get("nombre") == _nombre_de_ejemplo()
    if defecto is None:
        detalle = "No hay un CV confirmado y predeterminado: sube el tuyo, revísalo y confírmalo."
    elif de_ejemplo:
        detalle = f"«{defecto['nombre']}» es el CV de ejemplo: pon el tuyo en cv_base.json o sube uno en Mis CVs."
    else:
        detalle = f"Se usa «{defecto['nombre']}» al preparar."
    pasos.append(_paso("cv", "Tener tu CV", defecto is not None and not de_ejemplo, detalle, "/cvs", esencial=True))

    hay_fuente = adzuna.configurada() or jooble.configurada() or bool(
        config.ajuste("GMAIL_USER") and config.ajuste("GMAIL_APP_PASSWORD")) or bool(empresas.listar(solo_activas=True))
    pasos.append(_paso("fuente", "Conectar una fuente de ofertas", hay_fuente,
                       "Hay al menos una: Adzuna, Jooble, Gmail o empresas vigiladas." if hay_fuente else
                       "Pon la clave de Adzuna o de Jooble (gratis), tu Gmail o una empresa que vigilar.",
                       "/herramientas/ajustes"))

    activas = len(busquedas.listar(solo_activas=True))
    pasos.append(_paso("busqueda", "Crear una búsqueda", activas > 0,
                       f"{activas} búsqueda(s) activa(s)." if activas else
                       "Di qué buscas (palabras, país y ciudad): la usan el radar y las empresas vigiladas.",
                       "/herramientas/busquedas"))

    total = sum(storage.contar_por_estado().values())
    pasos.append(_paso("ofertas", "Traer ofertas", total > 0,
                       f"{total} oferta(s) en la lista." if total else
                       "Pulsa «Buscar ofertas nuevas», lee tus alertas de Gmail o pega una oferta.", "/ofertas"))

    return {"pasos": pasos, "listo": all(p["hecho"] for p in pasos if p["esencial"])}

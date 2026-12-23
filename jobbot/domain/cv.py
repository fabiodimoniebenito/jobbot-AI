"""CV base (cv_base.json) y reglas anti-invención sobre las competencias.

Las funciones aceptan `cv` (cualquier CV con el formato de cv_base.json, D29); sin él usan el maestro (`CV`)."""
import json
import re

from jobbot.config import CV_FILE

# El CV maestro (cv_base.json) es opcional (D91): instalado como paquete, el CV llega por la web o por el agente y
# vive en la tabla `cvs`. Sin él, CV es None y las funciones necesitan que se les pase uno.
CV = json.loads(CV_FILE.read_text(encoding="utf-8")) if CV_FILE.is_file() else None


def _cv(cv: dict | None) -> dict:
    if cv is not None:
        return cv
    if CV is None:
        raise ValueError("No hay CV: da de alta el tuyo (en la web, Mis CVs, o desde tu agente) y confírmalo.")
    return CV

# -- competencias: principales (reales) y adyacentes (básicas / en aprendizaje, ya verificadas por el usuario)
_PLACEHOLDER = ("COMPLETAR", "VERIFICAR")


def adjacent_skills(cv: dict | None = None) -> dict[str, tuple[str, str]]:
    """{nombre_en_minusculas: (nombre, nivel)}; ignora entradas sin verificar."""
    out = {}
    for s in _cv(cv).get("competencias_adyacentes", []):
        if any(p in f'{s.get("nombre", "")} {s.get("nivel", "")}' for p in _PLACEHOLDER):
            continue
        out[s["nombre"].lower()] = (s["nombre"], s["nivel"])
    return out


def main_skills(cv: dict | None = None) -> list[str]:
    return [s for items in _cv(cv)["competencias"].values() for s in items]


def valid_skills(destacadas: list[str], cv: dict | None = None) -> list[str]:
    """Anti-invención: solo se aceptan competencias que existan en el CV."""
    allowed = {s.lower(): s for s in main_skills(cv)}
    return [allowed[x.lower()] for x in destacadas if x.lower() in allowed][:8]


def _real(texto) -> str:
    texto = str(texto or "").strip()
    return "" if any(p in texto for p in _PLACEHOLDER) else texto


def perfil_para_puntuar(cv: dict | None = None) -> str:
    """Quién es el candidato, para el prompt de puntuar: ubicación, idiomas, formación y experiencia del CV (D91).
    Antes iba escrito a mano en el prompt (el perfil del autor), y puntuaba mal a cualquier otro usuario."""
    base = _cv(cv)
    partes = []
    if ubicacion := _real(base.get("datos", {}).get("ubicacion")):
        partes.append(f"Based in: {ubicacion}.")
    idiomas = [f'{_real(i.get("idioma"))} ({_real(i.get("nivel"))})'.replace(" ()", "")
               for i in base.get("idiomas", []) if isinstance(i, dict) and _real(i.get("idioma"))]
    if idiomas:
        partes.append(f"Languages: {', '.join(idiomas)}.")
    estudios = [f'{_real(e.get("titulo"))} (until {_real(e.get("fin"))})'.replace(" (until )", "")
                for e in base.get("educacion", []) if isinstance(e, dict) and _real(e.get("titulo"))]
    if estudios:
        partes.append(f"Education: {'; '.join(estudios[:3])}.")
    experiencia = [e for e in base.get("experiencia", []) if isinstance(e, dict) and _real(e.get("puesto"))]
    relevante = [e for e in experiencia if e.get("relevancia") == "alta"] or experiencia
    if relevante:
        trabajos = [f'{_real(e["puesto"])} ({_real(e.get("inicio"))} - {_real(e.get("fin"))})'.replace(" ( - )", "")
                    for e in relevante[:3]]
        partes.append(f"Experience: {'; '.join(trabajos)}.")
    return " ".join(partes) or "No details in the CV."


def cv_for_tailor(cv: dict | None = None) -> dict:
    """CV para el LLM: solo adyacentes verificadas y sin lo que la carta no usa (contacto, perfil duplicado):
    menos texto de entrada = respuesta más rápida con modelos locales. La ubicación sí va: sin ella, quien redacta avisa
    de que el CV no dice la ciudad en una oferta presencial."""
    base = _cv(cv)
    out = {k: v for k, v in base.items() if k not in ("perfil_base", "datos")}
    out["nombre"] = base.get("datos", {}).get("nombre", "")
    if ubicacion := _real(base.get("datos", {}).get("ubicacion")):
        out["ubicacion"] = ubicacion
    out["competencias_adyacentes"] = [{"nombre": n, "nivel": lvl} for n, lvl in adjacent_skills(base).values()]
    return out


def valid_adjacent(destacadas: list[str], cv: dict | None = None) -> list[str]:
    """Solo adyacentes verificadas; devuelve 'Nombre (nivel)'."""
    adj = adjacent_skills(cv)
    return [f"{adj[x.lower()][0]} ({adj[x.lower()][1]})" for x in destacadas if x.lower() in adj][:4]


MAX_CIERRE = 220  # caracteres; la frase final del maestro mide ~190


def _vocabulario(cv: dict) -> set[str]:
    """Palabras que ya aparecen en el CV: base para detectar tecnologías inventadas en el cierre del perfil."""
    textos = [cv.get("perfil_base", ""), *main_skills(cv)]
    for e in cv.get("experiencia", []):
        textos += [e.get("puesto", ""), e.get("empresa", ""), *e.get("logros", [])]
    textos += [e.get("titulo", "") + " " + e.get("centro", "") for e in cv.get("educacion", [])]
    return {w.lower() for t in textos for w in re.findall(r"[\wÁÉÍÓÚÑáéíóúñ.+#]+", t)}


def compose_perfil(cierre: str | None, cv: dict | None = None) -> str:
    """Perfil = cuerpo del CV + cierre. El cierre propuesto por el modelo solo vale si es una frase corta
    y no nombra nada (tecnología, empresa) que no esté ya en el CV; si no, se usa el cierre del CV."""
    cv = _cv(cv)
    cuerpo = cv.get("perfil_cuerpo")
    base = cv.get("perfil_cierre", "")
    if not cuerpo:
        return cv["perfil_base"]
    c = " ".join((cierre or "").split())
    palabras = re.findall(r"[\wÁÉÍÓÚÑáéíóúñ.+#]+", c)
    vocab = _vocabulario(cv)
    inventa = any(w[:1].isupper() and i > 0 and w.lower().strip(".") not in vocab and w.lower() not in vocab
                  for i, w in enumerate(palabras))
    if not c or len(c) > MAX_CIERRE or c.count(". ") or not c.endswith(".") or inventa:
        c = base
    return f"{cuerpo} {c}".strip()

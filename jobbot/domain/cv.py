"""CV base (cv_base.json) y reglas anti-invención sobre las competencias.

Las funciones aceptan `cv` (cualquier CV con el formato de cv_base.json, D29); sin él usan el maestro (`CV`)."""
import json
import re

from jobbot.config import CV_FILE

CV = json.loads(CV_FILE.read_text(encoding="utf-8"))

# -- competencias: principales (reales) y adyacentes (básicas / en aprendizaje, ya verificadas por el usuario)
_PLACEHOLDER = ("COMPLETAR", "VERIFICAR")


def adjacent_skills(cv: dict | None = None) -> dict[str, tuple[str, str]]:
    """{nombre_en_minusculas: (nombre, nivel)}; ignora entradas sin verificar."""
    out = {}
    for s in (CV if cv is None else cv).get("competencias_adyacentes", []):
        if any(p in f'{s.get("nombre", "")} {s.get("nivel", "")}' for p in _PLACEHOLDER):
            continue
        out[s["nombre"].lower()] = (s["nombre"], s["nivel"])
    return out


def main_skills(cv: dict | None = None) -> list[str]:
    return [s for items in (CV if cv is None else cv)["competencias"].values() for s in items]


def valid_skills(destacadas: list[str], cv: dict | None = None) -> list[str]:
    """Anti-invención: solo se aceptan competencias que existan en el CV."""
    allowed = {s.lower(): s for s in main_skills(cv)}
    return [allowed[x.lower()] for x in destacadas if x.lower() in allowed][:8]


def cv_for_tailor(cv: dict | None = None) -> dict:
    """CV para el LLM: solo adyacentes verificadas y sin lo que la carta no usa (contacto, perfil duplicado):
    menos texto de entrada = respuesta más rápida con modelos locales."""
    base = CV if cv is None else cv
    out = {k: v for k, v in base.items() if k not in ("perfil_base", "datos")}
    out["nombre"] = base.get("datos", {}).get("nombre", "")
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
    cv = CV if cv is None else cv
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

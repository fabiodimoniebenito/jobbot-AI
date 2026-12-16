import re
import unicodedata

from jobbot.config import EXCLUIR_TITULOS_DEFECTO
from jobbot.domain import lugares

_SENIOR_RE = re.compile(r"\b(senior|sr\.?|lead|principal|staff|team lead|tech lead)\b", re.I)
MAX_YEARS = 2  # 3 o más años pedidos = descarte duro
INFO_MIN_PALABRAS = 120  # por debajo, la oferta no trae requisitos: carta genérica (fallo nº 2)


def _sin_tildes(s: str) -> str:
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()


def titulo_excluido(titulo: str | None, patrones: list[str] = EXCLUIR_TITULOS_DEFECTO) -> str | None:
    """Puestos ajenos (camarero, dependienta...) por el título: se descartan antes de pagar al modelo.
    `patrones`: los de Ajustes (`config.excluir_titulos()`); los pasa `services`, el dominio no lee la base."""
    t = _sin_tildes(titulo)
    for p in patrones:
        if re.search(rf"\b{re.escape(_sin_tildes(p))}", t):
            return f"puesto excluido ({p})"
    return None


def hard_reject(o: dict, excluir: list[str] = EXCLUIR_TITULOS_DEFECTO) -> str | None:
    """Exclusiones obvias. Devuelve el motivo o None. Senior por el título, no por la `seniority` que diga el modelo:
    se equivocaba ("Mid Level" -> senior) y con solo el título adivina (D70). Los años sí son del modelo: salen de
    la descripción."""
    if motivo := titulo_excluido(o.get("puesto"), excluir):
        return motivo
    if _SENIOR_RE.search(o.get("puesto") or ""):
        return "senior/lead"
    years = o.get("anios_requeridos")
    try:
        years = int(years) if years is not None else None
    except (TypeError, ValueError):
        years = None
    if years is not None and years > MAX_YEARS:
        return f"{years}+ años de experiencia"
    return None


def nivel_info(descripcion: str | None) -> str:
    """'alta' si hay texto suficiente para adaptar la carta; 'baja' si es solo título, empresa y ubicación."""
    return "alta" if len(re.findall(r"\w+", descripcion or "")) >= INFO_MIN_PALABRAS else "baja"


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def empresa_en_texto(empresa: str | None, texto: str) -> bool:
    """La empresa que devuelve el modelo tiene que aparecer en la tarjeta (basta una palabra de 3+ letras)."""
    t = f" {_norm(texto)} "
    palabras = [w for w in _norm(empresa).split() if len(w) >= 3 and w not in {"the", "and", "sl", "sa", "inc", "ltd"}]
    return bool(palabras) and any(f" {w} " in t for w in palabras)


def _palabras(texto: str | None) -> list[str]:
    # también las de una letra: "c" o "r" son lenguajes; las sueltas del texto no estorban (se pide inclusión)
    return [w for w in re.split(r"[^a-z0-9+#]+", _sin_tildes(texto or "")) if w]


def cumple_busqueda(o: dict, b: dict) -> bool:
    """Si una oferta de la página de empleo de una empresa (que trae todas las suyas, de todo el mundo) entra en una
    búsqueda (D61). Palabras: todas en el puesto o la descripción y al menos una en el puesto. Lugar: con ciudad, la
    misma ciudad o remota en ese país (sin radio: no hay coordenadas); sin ciudad, el país; "solo remoto", remotas.
    La búsqueda propia de una empresa (D89) puede no llevar palabras (todas sus ofertas) ni país (cualquiera)."""
    buscadas = _palabras(b.get("palabras"))
    titulo, todo = set(_palabras(o.get("puesto"))), set(_palabras(f'{o.get("puesto")} {o.get("descripcion")}'))
    if not buscadas and not b.get("empresa_id"):  # una búsqueda general sin palabras no deja pasar nada
        return False
    if buscadas and (not set(buscadas) <= todo or not titulo & set(buscadas)):
        return False
    remota = o.get("modalidad") == lugares.REMOTO
    if not b.get("pais"):
        return remota if b.get("remoto") else True
    pais_ok = o.get("pais") in (None, b.get("pais"))
    if b.get("remoto"):
        return remota and pais_ok
    if b.get("lugar"):
        ciudad = lugares.normalizar_ciudad(b["lugar"]) or b["lugar"]
        misma = lugares.clave(o.get("ciudad")) == lugares.clave(ciudad)
        return (misma or remota) and pais_ok
    return o.get("pais") == b.get("pais") or (remota and o.get("pais") is None)

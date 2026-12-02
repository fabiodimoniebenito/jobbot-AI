import re
import unicodedata

from jobbot.config import EXCLUIR_TITULOS

_SENIOR_RE = re.compile(r"\b(senior|sr\.?|lead|principal|staff|team lead|tech lead)\b", re.I)
MAX_YEARS = 2  # 3 o más años pedidos = descarte duro
INFO_MIN_PALABRAS = 120  # por debajo, la oferta no trae requisitos: carta genérica (fallo nº 2)


def _sin_tildes(s: str) -> str:
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()


def titulo_excluido(titulo: str | None, patrones: list[str] = EXCLUIR_TITULOS) -> str | None:
    """Puestos ajenos (camarero, dependienta...) por el título: se descartan antes de pagar al modelo."""
    t = _sin_tildes(titulo)
    for p in patrones:
        if re.search(rf"\b{re.escape(_sin_tildes(p))}", t):
            return f"puesto excluido ({p})"
    return None


def hard_reject(o: dict) -> str | None:
    """Exclusiones obvias, independientes del LLM. Devuelve el motivo o None."""
    if motivo := titulo_excluido(o.get("puesto")):
        return motivo
    if str(o.get("seniority", "")).lower() in {"senior", "lead"} or _SENIOR_RE.search(o.get("puesto") or ""):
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

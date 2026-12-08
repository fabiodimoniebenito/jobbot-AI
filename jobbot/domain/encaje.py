"""Encaje rápido (D25): cuánto encaja una oferta con un CV sin llamar al modelo. Colorea el radar; no sustituye
al análisis con el modelo. Lógica pura: sin red ni disco."""
import re
import unicodedata

from jobbot.config import EXCLUIR_TITULOS_DEFECTO
from jobbot.domain.filters import hard_reject

_JUNIOR = re.compile(r"\b(junior|jr|trainee|becari[oa]|practicas|internship|intern|graduate|entry[ -]level|sin experiencia)\b")


def _norm(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s)


def _clave(skill: str) -> str:
    """'Kotlin (KMP)' -> 'kotlin'; 'Spring Web (APIs REST)' -> 'spring web'."""
    return _norm(re.sub(r"\(.*?\)", "", skill)).strip()


def competencias(cv: dict) -> list[str]:
    principales = [s for items in cv.get("competencias", {}).values() for s in items]
    adyacentes = [a["nombre"] for a in cv.get("competencias_adyacentes", [])
                  if "VERIFICAR" not in f'{a.get("nombre")} {a.get("nivel")}' and "COMPLETAR" not in str(a)]
    return principales + adyacentes


def _aparece(clave: str, texto: str) -> bool:
    # límites "de palabra" a mano: \b falla con "c#" o ".net"; y "java" no debe casar con "javascript"
    return bool(clave) and re.search(rf"(?<![\w+#.]){re.escape(clave)}(?![\w+#])", texto) is not None


def _coincidencias(o: dict, cv: dict) -> tuple[list[str], list[str]]:
    titulo, desc = _norm(o.get("puesto")), _norm(o.get("descripcion"))
    claves = {}
    for s in competencias(cv):
        claves.setdefault(_clave(s), s)
    en_titulo = [s for k, s in claves.items() if _aparece(k, titulo)]
    return en_titulo, [s for k, s in claves.items() if s not in en_titulo and _aparece(k, desc)]


def coincidencias(o: dict, cv: dict) -> list[str]:
    """Competencias del CV que aparecen en la oferta (título primero): las que la lista enseña en cada tarjeta."""
    en_titulo, en_desc = _coincidencias(o, cv)
    return en_titulo + en_desc


def encaje_rapido(o: dict, cv: dict, excluir: list[str] = EXCLUIR_TITULOS_DEFECTO) -> tuple[int, list[str]]:
    """Puntuación 0-100 y razones legibles. 0 si la oferta cae en un descarte duro (senior, puesto excluido...)."""
    if motivo := hard_reject(o, excluir):
        return 0, [motivo]
    titulo, desc = _norm(o.get("puesto")), _norm(o.get("descripcion"))
    en_titulo, en_desc = _coincidencias(o, cv)

    puntos = 30 + min(30, 15 * len(en_titulo)) + min(25, 5 * len(en_desc))
    razones = []
    if en_titulo:
        razones.append(f"en el título: {', '.join(en_titulo)}")
    if en_desc:
        razones.append(f"en la descripción: {', '.join(en_desc[:6])}")
    if _JUNIOR.search(titulo) or _JUNIOR.search(desc):
        puntos += 15
        razones.append("nivel junior")
    if not (en_titulo or en_desc):
        puntos -= 20
        razones.append("ninguna competencia del CV a la vista")
    return max(0, min(100, puntos)), razones

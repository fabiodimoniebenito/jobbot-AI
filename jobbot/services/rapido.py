"""Adaptación rápida (estilo CVBoost, D51): un CV y una oferta -> CV en PDF, huecos y carta, sin guardar la oferta en
el radar ni el CV en la tabla `cvs`. El resultado queda en data/salidas/rapido/<id>/ para descargarlo."""
import datetime as dt
import re
import secrets

from jobbot.config import OUT_DIR
from jobbot.domain.cv_import import validar_estructura
from jobbot.domain.text import slug
from jobbot.infra import cvs
from jobbot.infra.web import fetch_page
from jobbot.services import cvs as servicio_cvs
from jobbot.services import tareas
from jobbot.services.pipeline import adaptar_cv, escribir_carta

CARPETA = OUT_DIR / "rapido"
_ID = re.compile(r"^\d{8}-\d{6}_[a-z0-9-]{1,40}_[0-9a-f]{8}$")  # lo que se acepta en la URL del PDF


def _nada(mensaje=None, progreso=None):
    pass


def adaptar(oferta: str | None = None, url: str | None = None, cv_id: int | None = None, texto_cv: str | None = None,
            idioma_cv: str = "es", empresa: str | None = None, puesto: str | None = None, informar=_nada) -> dict:
    """Con `cv_id` usa un CV confirmado; con `texto_cv` lo convierte al momento sin guardarlo (sus avisos van al
    resultado, porque nadie lo ha revisado). Devuelve id, huecos, avisos, competencias, si el CV se revisó y
    `tarea_carta`: la carta se escribe en esa otra tarea (D68)."""
    if cv_id is not None:
        fila = cvs.para_preparar(cv_id)
        cv, idioma_cv, avisos, revisado = fila["datos"], fila["idioma"], [], True
    elif texto_cv:
        cv, avisos = servicio_cvs.convertir(texto_cv, informar)
        validar_estructura(cv)
        revisado = False
    else:
        raise ValueError("Elige uno de tus CVs o pega el texto de tu CV.")

    if url:
        informar("Leyendo la oferta…", progreso=65)
        oferta = fetch_page(url)
        if not oferta:
            raise ValueError("No pude leer esa web (suelen bloquearlo): pega el texto de la oferta.")
    if not oferta or len(oferta.strip()) < 50:
        raise ValueError("Pega el texto de la oferta (al menos unas líneas con funciones y requisitos).")

    informar("Adaptando el CV…", progreso=70)
    ident = f"{dt.datetime.now():%Y%m%d-%H%M%S}_{slug(empresa or puesto or 'oferta')}_{secrets.token_hex(4)}"
    oferta = oferta[:12000]
    r = adaptar_cv(cv, idioma_cv, empresa, puesto, oferta, CARPETA / ident)
    # la carta, en otra tarea (D68): el CV ya se puede descargar mientras se escribe
    tarea_carta = tareas.lanzar("carta_rapida", carta, ident, cv, idioma_cv, empresa, puesto, oferta)
    return {"id": ident, "carta": "", "idioma": idioma_cv, "huecos": r["huecos"],
            "avisos": list(dict.fromkeys(avisos + r["avisos"])), "competencias": r["competencias"],
            "adyacentes": r["adyacentes"], "cv_revisado": revisado, "tarea_carta": tarea_carta}


def carta(ident: str, cv: dict, idioma_cv: str, empresa: str | None, puesto: str | None, oferta: str,
          informar=_nada) -> dict:
    """La carta de una adaptación rápida, junto a su CV. Devuelve carta, idioma y avisos."""
    informar("Escribiendo la carta…")
    return escribir_carta(cv, idioma_cv, empresa, puesto, oferta, CARPETA / ident)


def pdf(ident: str):
    """Ruta del PDF de una adaptación rápida; NoEncontrado si el id no es válido o no existe."""
    from jobbot.infra.db import NoEncontrado

    if not _ID.fullmatch(ident):  # match con "$" aceptaría un salto de línea final
        raise NoEncontrado("No existe esa adaptación.")
    encontrados = sorted((CARPETA / ident).glob("CV_*.pdf"))
    if not encontrados:
        raise NoEncontrado("No existe esa adaptación.")
    return encontrados[0]

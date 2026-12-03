"""Adaptación rápida (estilo CVBoost, D51): un CV y una oferta -> carta, CV en PDF y huecos, sin guardar la oferta en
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
from jobbot.services.pipeline import generar

CARPETA = OUT_DIR / "rapido"
_ID = re.compile(r"^\d{8}-\d{6}_[a-z0-9-]{1,40}_[0-9a-f]{8}$")  # lo que se acepta en la URL del PDF


def _nada(mensaje=None, progreso=None):
    pass


def adaptar(oferta: str | None = None, url: str | None = None, cv_id: int | None = None, texto_cv: str | None = None,
            idioma_cv: str = "es", empresa: str | None = None, puesto: str | None = None, informar=_nada) -> dict:
    """Con `cv_id` usa un CV confirmado; con `texto_cv` lo convierte al momento sin guardarlo (sus avisos van al
    resultado, porque nadie lo ha revisado). Devuelve id, carta, huecos, avisos, competencias y si el CV se revisó."""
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

    informar("Escribiendo la carta y adaptando el CV…", progreso=70)
    ident = f"{dt.datetime.now():%Y%m%d-%H%M%S}_{slug(empresa or puesto or 'oferta')}_{secrets.token_hex(4)}"
    r = generar(cv, idioma_cv, empresa, puesto, oferta[:12000], CARPETA / ident)
    return {"id": ident, "carta": r["carta"], "idioma": r["idioma"], "huecos": r["huecos"],
            "avisos": list(dict.fromkeys(avisos + r["avisos"])), "competencias": r["competencias"],
            "adyacentes": r["adyacentes"], "cv_revisado": revisado}


def pdf(ident: str):
    """Ruta del PDF de una adaptación rápida; NoEncontrado si el id no es válido o no existe."""
    from jobbot.infra.db import NoEncontrado

    if not _ID.match(ident):
        raise NoEncontrado("No existe esa adaptación.")
    encontrados = sorted((CARPETA / ident).glob("CV_*.pdf"))
    if not encontrados:
        raise NoEncontrado("No existe esa adaptación.")
    return encontrados[0]

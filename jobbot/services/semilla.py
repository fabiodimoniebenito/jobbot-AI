"""Fase Semilla (D87): empresas que acaban de cerrar una ronda Pre-Seed o Seed, según Tech.eu Funding Explorer. Suelen
contratar sus primeros perfiles: si se encuentra su página de empleo (Greenhouse, Lever, Ashby, Personio o Teamtailor),
pasa a Empresas vigiladas (D61) y el radar trae sus ofertas. La usan la web y, más adelante, el MCP."""
import datetime as dt
import re
from html import unescape
from urllib.parse import urljoin, urlsplit

import requests

from jobbot import config
from jobbot.infra import empresas, rondas
from jobbot.infra.fuentes import ats, techeu
from jobbot.services import radar

MESES_INICIALES = 12  # la primera vez: el último año
MARGEN_DIAS = 30  # Tech.eu añade rondas con retraso: se vuelve a mirar el último mes
MAX_PAGINAS_EMPLEO = 6  # portada incluida: cada empresa cuesta como mucho esto
RUTAS_EMPLEO = ("/careers", "/jobs", "/empleo", "/trabaja-con-nosotros")
_ENLACE = re.compile(r"""(?is)<a\b[^>]*?href=["']([^"'#]+)["'][^>]*>(.*?)</a>""")
_DE_EMPLEO = re.compile(r"(?i)career|jobs?\b|empleo|trabaja|join|work-with-us|vacantes|hiring|talent")


def _nada(mensaje=None, progreso=None):
    pass


def _sin_demo():
    if config.MODO_DEMO:  # la demo no sale a la red (D77): sus rondas son de ejemplo
        raise ValueError("En la demo las rondas son de ejemplo: no se actualizan ni se buscan en Internet.")


def _desde(ultima: str | None, hoy: dt.date | None = None) -> str:
    hoy = hoy or dt.date.today()
    if not ultima:
        return (hoy - dt.timedelta(days=MESES_INICIALES * 30)).isoformat()
    return (dt.date.fromisoformat(ultima[:10]) - dt.timedelta(days=MARGEN_DIAS)).isoformat()


def sincronizar(informar=_nada, sesion=requests) -> dict:
    """Trae las rondas nuevas de los países de SEMILLA_PAISES. Un país que falla no para los demás."""
    _sin_demo()
    paises = config.semilla_paises()
    if not paises:
        raise ValueError("Pon al menos un país en Ajustes (SEMILLA_PAISES), en inglés: Spain, Portugal, UK…")
    nuevas = leidas = 0
    avisos = []
    for i, pais in enumerate(paises):
        desde = _desde(rondas.ultima_fecha(pais))
        for etapa in techeu.ETAPAS:
            informar(f"Tech.eu: rondas {etapa} de {pais} desde {desde}…", progreso=int(100 * i / len(paises)))
            try:
                lote = techeu.rondas(pais, etapa, desde, sesion=sesion)
            except techeu.TecheuError as ex:
                avisos.append(f"{pais}: {ex}")
                break
            leidas += len(lote)
            nuevas += rondas.guardar_lote(lote)
    if len(avisos) == len(paises):  # no ha ido ninguno: es un error, no un aviso
        raise techeu.TecheuError(" ".join(avisos))
    return {"nuevas": nuevas, "leidas": leidas, "avisos": avisos}


def _mismo_sitio(url: str, web: str) -> bool:
    """La propia web o un subdominio suyo (careers.acme.com para acme.com)."""
    a = (urlsplit(url).hostname or "").removeprefix("www.")
    b = (urlsplit(web).hostname or "").removeprefix("www.")
    return bool(a and b) and (a == b or a.endswith("." + b))


def pagina_empleo(web: str, leer=None) -> tuple[str, str] | None:
    """(plataforma, token) de la página de empleo de la empresa, buscando en su web, o None. La portada y, si no está
    ahí, sus enlaces de empleo y unas rutas típicas: como mucho MAX_PAGINAS_EMPLEO páginas. Una web de empleo de
    Teamtailor con dominio propio (careers.acme.com) se reconoce al leerla (D88)."""
    leer = leer or ats._leer  # con red.get (D83): solo IP públicas y con tope de tamaño
    portada = leer(web)
    if encontrado := ats.en_html(portada):
        return encontrado
    candidatas = [urljoin(web, unescape(href)) for href, texto in _ENLACE.findall(portada)
                  if _DE_EMPLEO.search(href) or _DE_EMPLEO.search(re.sub(r"<[^>]+>", " ", texto))]
    candidatas = [u for u in candidatas if _mismo_sitio(u, web)] + [urljoin(web, r) for r in RUTAS_EMPLEO]
    for url in list(dict.fromkeys(u for u in candidatas if u.rstrip("/") != web.rstrip("/")))[:MAX_PAGINAS_EMPLEO - 1]:
        if encontrado := ats.en_html(leer(url)):
            return encontrado
    return None


def buscar_empleo(ronda_id: str, informar=_nada) -> dict:
    """Busca la web de la empresa en Tech.eu y, en ella, su página de empleo. Guarda lo encontrado (también que no lo
    hay) en todas las rondas de esa empresa."""
    _sin_demo()
    r = rondas.obtener(ronda_id)
    informar(f"Buscando la web de {r['empresa']}…", progreso=10)
    web = r["web"] or techeu.web_de_empresa(r["empresa_id"])
    encontrado = None
    if web:
        informar(f"Buscando su página de empleo en {web}…", progreso=40)
        encontrado = pagina_empleo(web)
    plataforma, token = encontrado or (None, None)
    rondas.guardar_empleo(r["empresa_id"], web, plataforma, token)
    return _con_vigilada(rondas.obtener(ronda_id))


def _vigiladas() -> set[tuple[str, str]]:
    return {(e["ats"], e["token"]) for e in empresas.listar()}


def _con_vigilada(r: dict, vigiladas: set | None = None) -> dict:
    vigiladas = _vigiladas() if vigiladas is None else vigiladas
    return {**r, "vigilada": bool(r.get("ats")) and (r["ats"], r["ats_token"]) in vigiladas}


def listar(**filtros) -> tuple[list[dict], int]:
    filas, total = rondas.listar(**filtros)
    vigiladas = _vigiladas()
    return [_con_vigilada(r, vigiladas) for r in filas], total


def vigilar(ronda_id: str, filtro: dict | None = None) -> dict:
    """Pasa la empresa a Empresas vigiladas (D61) con su propia búsqueda (D89): sus ofertas entran sin depender de
    tus búsquedas generales. Sin `filtro`, todas las que publique; con él, las que cumplan sus palabras, país o
    remoto. Si ya se vigilaba, se le pone ese filtro."""
    r = rondas.obtener(ronda_id)
    if not r["ats"]:
        raise ValueError(f"Aún no conozco la página de empleo de {r['empresa']}: búscala primero.")
    e = next((e for e in empresas.listar() if (e["ats"], e["token"]) == (r["ats"], r["ats_token"])), None)
    empresa_id = e["id"] if e else empresas.crear({"nombre": r["empresa"], "ats": r["ats"], "token": r["ats_token"]})
    return radar.filtrar_empresa(empresa_id, filtro or {"palabras": ""})


def descartar(ronda_id: str) -> dict:
    return _con_vigilada(rondas.cambiar_estado(ronda_id, "descartada"))


def recuperar(ronda_id: str) -> dict:
    return _con_vigilada(rondas.cambiar_estado(ronda_id, "nueva"))

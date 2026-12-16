"""Páginas de empleo de empresas en Greenhouse, Lever, Ashby, Personio (D61) y Teamtailor (D88). Son APIs o feeds
públicos sin clave, hechos para que cada empresa enseñe sus ofertas en su web: se lee la lista entera de una vez (una
petición por empresa)."""
import datetime as dt
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import parse_qs, urlsplit

import requests

from jobbot.domain import lugares
from jobbot.domain.text import html_to_text
from jobbot.infra import red
from jobbot.infra.fuentes import FuenteError

PLATAFORMAS = ("greenhouse", "lever", "ashby", "personio", "teamtailor")
_NOMBRES = {"greenhouse": "Greenhouse", "lever": "Lever", "ashby": "Ashby", "personio": "Personio",
            "teamtailor": "Teamtailor"}
# subdominios de teamtailor.com que son de Teamtailor y no la página de empleo de una empresa
_TT_PROPIOS = {"www", "app", "api", "assets", "support", "partner", "partners", "docs", "status", "blog", "help",
               "career", "careers"}
_HOST = re.compile(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+")
MAX_RSS = 5 * 1024 * 1024  # el feed lleva la descripción entera de cada oferta: unos 7 KB por oferta


class AtsError(FuenteError):
    pass


def detectar(url: str) -> tuple[str, str]:
    """(plataforma, token) a partir de la URL de la página de empleo que pega el usuario.
    Lever en la UE lleva el token como "eu:<sitio>"; Personio, el host entero (puede ser .de o .com)."""
    texto = (url or "").strip()
    p = urlsplit(texto if "://" in texto else f"https://{texto}")
    host, partes = p.netloc.lower(), [x for x in p.path.split("/") if x]
    if host in ("boards.greenhouse.io", "job-boards.greenhouse.io", "job-boards.eu.greenhouse.io") and partes:
        return "greenhouse", partes[0].lower()
    if host == "boards-api.greenhouse.io" and len(partes) >= 3 and partes[1] == "boards":
        return "greenhouse", partes[2].lower()
    if host in ("jobs.lever.co", "jobs.eu.lever.co") and partes:
        return "lever", ("eu:" if ".eu." in host else "") + partes[0].lower()
    if host == "jobs.ashbyhq.com" and partes:
        return "ashby", partes[0]  # el nombre de Ashby puede distinguir mayúsculas
    if re.fullmatch(r"[a-z0-9-]+\.jobs\.personio\.(de|com)", host):
        return "personio", host
    if (m := re.fullmatch(r"([a-z0-9-]+)\.(?:na\.)?teamtailor\.com", host)) and m.group(1) not in _TT_PROPIOS:
        return "teamtailor", host
    raise ValueError("No reconozco esa página de empleo. Pega la URL de Greenhouse (boards.greenhouse.io/…), "
                     "Lever (jobs.lever.co/…), Ashby (jobs.ashbyhq.com/…), Personio (empresa.jobs.personio.de) "
                     "o Teamtailor (empresa.teamtailor.com o la web de empleo de la empresa hecha con Teamtailor).")


def _leer(url: str) -> str:
    try:
        r = red.get(url, headers={"User-Agent": "Mozilla/5.0"}, max_bytes=1024 * 1024)
    except (requests.RequestException, red.UrlNoPermitida):
        return ""
    return r.text if r.status_code == 200 else ""


def identificar(url: str, leer=None) -> tuple[str, str]:
    """Como `detectar`, pero si la URL no se reconoce lee la página una vez: una web de empleo de Teamtailor con
    dominio propio (careers.acme.com) solo se reconoce por dentro (D88)."""
    try:
        return detectar(url)
    except ValueError:
        texto = (url or "").strip()
        if encontrado := en_html((leer or _leer)(texto if "://" in texto else f"https://{texto}")):
            return encontrado
        raise


# Enlaces a una página de empleo dentro del HTML de la web de una empresa (fase Semilla, D87)
_ENLACE_ATS = re.compile(
    r"""https?://(?:(?:boards|job-boards(?:\.eu)?|boards-api)\.greenhouse\.io|jobs(?:\.eu)?\.lever\.co"""
    r"""|jobs\.ashbyhq\.com|[a-z0-9-]+\.jobs\.personio\.(?:de|com)|[a-z0-9-]+\.(?:na\.)?teamtailor\.com)"""
    r"""[^\s"'<>\\)]*""", re.I)
# una web de empleo de Teamtailor con dominio propio: sus recursos vienen de teamtailor-cdn.com y anuncia su feed
_RSS_TEAMTAILOR = re.compile(r"""<link\b[^>]*\bhref=["']https?://([^"'/\s:?#]+)/jobs\.rss["']""", re.I)


def en_html(html: str) -> tuple[str, str] | None:
    """(plataforma, token) del primer enlace a una plataforma de empleo que haya en el HTML; si no hay ninguno y la
    propia página es una web de empleo de Teamtailor, esa (D88). None si no hay nada."""
    texto = unescape(html or "")
    for m in _ENLACE_ATS.finditer(texto):
        p = urlsplit(m.group(0))
        if p.netloc.lower().endswith("greenhouse.io") and p.path.startswith("/embed"):
            # el widget de Greenhouse: boards.greenhouse.io/embed/job_board?for=acme
            if token := (parse_qs(p.query).get("for") or [""])[0].strip().lower():
                return "greenhouse", token
            continue
        try:
            return detectar(m.group(0))
        except ValueError:  # p. ej. el dominio de la plataforma sin empresa
            continue
    if "teamtailor-cdn.com" in texto and (m := _RSS_TEAMTAILOR.search(texto)):
        host = m.group(1).lower()
        if _HOST.fullmatch(host):
            return "teamtailor", host
    return None


def nombre_sugerido(ats: str, token: str) -> str:
    partes = token.split(":")[-1].split(".")
    if ats == "teamtailor" and not token.endswith("teamtailor.com"):
        # careers.acme.com -> Acme
        partes = [p for p in partes if p not in ("www", "careers", "career", "jobs", "join", "work", "empleo")]
    base = partes[0]
    return base.replace("-", " ").replace("_", " ").title()


def _texto(html: str | None) -> str:
    # Greenhouse escapa el HTML dos veces ("&amp;lt;p&amp;gt;"): se desescapa, se quitan etiquetas y otra vez
    return unescape(html_to_text(unescape(unescape(html or "")))).strip()


def _oferta(ats: str, empresa: str, id_externo, puesto: str, ubicacion: str, url: str, descripcion: str,
            publicada=None, pais: str | None = None, modalidad: str | None = None) -> dict:
    mod = modalidad or lugares.modalidad(ubicacion, puesto, descripcion=descripcion)
    ciudad = lugares.normalizar_ciudad(ubicacion) or ""
    return {
        "fuente": ats, "id_externo": str(id_externo or url), "empresa": empresa, "puesto": puesto.strip(),
        "ubicacion": ubicacion or "", "ciudad": ciudad,
        "pais": (pais or lugares.pais_de(ubicacion, ciudad) or None),
        "lat": None, "lon": None, "url": url or "", "descripcion": descripcion, "publicada": publicada,
        "modalidad": mod, "remoto": 1 if mod == lugares.REMOTO else 0 if mod else None,
    }


_MODALIDAD = {"remote": lugares.REMOTO, "hybrid": lugares.HIBRIDO, "on-site": lugares.PRESENCIAL,
              "onsite": lugares.PRESENCIAL}


def _greenhouse(datos: dict, empresa: str) -> list[dict]:
    return [_oferta("greenhouse", empresa, j.get("id"), j.get("title") or "", (j.get("location") or {}).get("name", ""),
                    j.get("absolute_url", ""), _texto(j.get("content")), j.get("first_published") or j.get("updated_at"))
            for j in datos.get("jobs") or []]


def _lever(datos: list, empresa: str) -> list[dict]:
    ofertas = []
    for j in datos or []:
        cat = j.get("categories") or {}
        desc = "\n\n".join(x for x in [j.get("descriptionPlain") or _texto(j.get("description"))] +
                           [f'{x.get("text", "")}\n{_texto(x.get("content"))}' for x in j.get("lists") or []] +
                           [j.get("additionalPlain") or ""] if x)
        creada = j.get("createdAt")  # no está en la documentación: si viene, en milisegundos
        ofertas.append(_oferta(
            "lever", empresa, j.get("id"), j.get("text") or "", cat.get("location") or "", j.get("hostedUrl", ""), desc,
            _iso_ms(creada) if isinstance(creada, int) else None, (j.get("country") or "").lower() or None,
            _MODALIDAD.get((j.get("workplaceType") or "").lower())))
    return ofertas


def _iso_ms(ms: int) -> str:
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ashby(datos: dict, empresa: str) -> list[dict]:
    ofertas = []
    for j in datos.get("jobs") or []:
        if j.get("isListed") is False:  # solo por enlace directo: la empresa no la anuncia
            continue
        dir_ = ((j.get("address") or {}).get("postalAddress") or {})
        ubicacion = ", ".join(x for x in (dir_.get("addressLocality"), dir_.get("addressCountry")) if x) or (
            j.get("location") or "")
        url = j.get("jobUrl") or ""
        ofertas.append(_oferta(
            "ashby", empresa, j.get("id") or url.rstrip("/").rsplit("/", 1)[-1], j.get("title") or "", ubicacion, url,
            j.get("descriptionPlain") or _texto(j.get("descriptionHtml")), j.get("publishedAt"),
            lugares.pais_de(dir_.get("addressCountry")) if dir_.get("addressCountry") else None,
            {"remote": lugares.REMOTO, "hybrid": lugares.HIBRIDO, "onsite": lugares.PRESENCIAL}.get(
                (j.get("workplaceType") or "").lower())))
    return ofertas


def _personio(xml: str, empresa: str, host: str) -> list[dict]:
    try:
        raiz = ET.fromstring(xml)
    except ET.ParseError as ex:
        raise AtsError(f"Personio devolvió un XML que no se puede leer: {ex}") from ex
    ofertas = []
    for pos in raiz.iter("position"):
        def t(etiqueta):
            return (pos.findtext(etiqueta) or "").strip()
        partes = [f'{d.findtext("name") or ""}\n{_texto(d.findtext("value"))}'.strip()
                  for d in pos.iter("jobDescription")]
        ofertas.append(_oferta("personio", empresa, t("id"), t("name"), t("office"), f"https://{host}/job/{t('id')}",
                               "\n\n".join(x for x in partes if x), t("createdAt") or None))
    return ofertas


_MODALIDAD_TT = {"fully": lugares.REMOTO, "hybrid": lugares.HIBRIDO, "none": lugares.PRESENCIAL}
_TT = "{https://teamtailor.com/locations}"


def _fecha_rss(texto: str) -> str | None:
    """"Thu, 26 Nov 2026 12:08:10 +0100" -> "2026-11-26T11:08:10Z"."""
    try:
        return parsedate_to_datetime(texto).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        return None


def _teamtailor(xml: str, empresa: str) -> list[dict]:
    try:
        raiz = ET.fromstring(xml)
    except ET.ParseError as ex:
        raise AtsError(f"Teamtailor devolvió un feed que no se puede leer: {ex}") from ex
    ofertas = []
    for it in raiz.iter("item"):
        def t(etiqueta, nodo=it):
            return (nodo.findtext(etiqueta) or "").strip()
        enlace = t("link")
        if not enlace.startswith(("https://", "http://")):
            continue
        lugar = it.find(f"{_TT}locations/{_TT}location")
        ciudad, pais = (t(f"{_TT}city", lugar), t(f"{_TT}country", lugar)) if lugar is not None else ("", "")
        ubicacion = ", ".join(x for x in (ciudad, pais) if x)
        ofertas.append(_oferta(
            "teamtailor", empresa, t("guid") or enlace, t("title"), ubicacion, enlace,
            _texto(it.findtext("description")), _fecha_rss(t("pubDate")), lugares.pais_de(pais) if pais else None,
            _MODALIDAD_TT.get(t("remoteStatus").lower())))
    return ofertas


def buscar(ats: str, token: str, empresa: str, sesion=requests) -> list[dict]:
    """Todas las ofertas publicadas de la página de empleo de esa empresa, normalizadas."""
    if ats == "greenhouse":
        url, params = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs", {"content": "true"}
    elif ats == "lever":
        eu, sitio = token.startswith("eu:"), token.removeprefix("eu:")
        url, params = f"https://api.{'eu.' if eu else ''}lever.co/v0/postings/{sitio}", {"mode": "json"}
    elif ats == "ashby":
        url, params = f"https://api.ashbyhq.com/posting-api/job-board/{token}", {"includeCompensation": "true"}
    elif ats == "personio":
        url, params = f"https://{token}/xml", {}
    elif ats == "teamtailor":
        if not _HOST.fullmatch(token or ""):
            raise AtsError(f"La página de Teamtailor '{token}' no es válida.")
        url, params = f"https://{token}/jobs.rss", {}
    else:
        raise AtsError(f"Plataforma desconocida: {ats}.")
    nombre = _NOMBRES[ats]
    try:
        if ats == "teamtailor":
            # el host puede ser el dominio propio de la empresa, sacado de su web: solo IP públicas (D83)
            r = red.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=30, max_bytes=MAX_RSS, sesion=sesion)
        else:
            r = sesion.get(url, params=params, timeout=30)
    except (requests.RequestException, red.UrlNoPermitida) as ex:
        raise AtsError(f"No pude conectar con {nombre}: {ex}") from ex
    if r.status_code == 404:
        raise AtsError(f"{nombre} no tiene la página de empleo '{token}' (¿la URL es correcta?).")
    if r.status_code == 429:
        raise AtsError(f"{nombre} pide que esperemos (demasiadas peticiones); prueba más tarde.")
    if r.status_code != 200:
        raise AtsError(f"{nombre} respondió {r.status_code}.")
    try:
        if ats == "personio":
            return _personio(r.text, empresa, token)
        if ats == "teamtailor":
            return _teamtailor(r.text, empresa)
        return {"greenhouse": _greenhouse, "lever": _lever, "ashby": _ashby}[ats](r.json(), empresa)
    except (ValueError, TypeError, AttributeError, KeyError) as ex:  # la plataforma cambió su formato
        raise AtsError(f"{nombre} devolvió una respuesta que no entiendo ({type(ex).__name__}).") from ex

"""Páginas de empleo de empresas en Greenhouse, Lever, Ashby y Personio (D61). Son APIs públicas sin clave, hechas
para que cada empresa enseñe sus ofertas en su web: se lee la lista entera de una vez (una petición por empresa)."""
import datetime as dt
import re
import xml.etree.ElementTree as ET
from html import unescape
from urllib.parse import urlsplit

import requests

from jobbot.domain import lugares
from jobbot.domain.text import html_to_text
from jobbot.infra.fuentes import FuenteError

PLATAFORMAS = ("greenhouse", "lever", "ashby", "personio")
_NOMBRES = {"greenhouse": "Greenhouse", "lever": "Lever", "ashby": "Ashby", "personio": "Personio"}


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
    raise ValueError("No reconozco esa página de empleo. Pega la URL de Greenhouse (boards.greenhouse.io/…), "
                     "Lever (jobs.lever.co/…), Ashby (jobs.ashbyhq.com/…) o Personio (empresa.jobs.personio.de).")


def nombre_sugerido(ats: str, token: str) -> str:
    base = token.split(":")[-1].split(".")[0]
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
    else:
        raise AtsError(f"Plataforma desconocida: {ats}.")
    nombre = _NOMBRES[ats]
    try:
        r = sesion.get(url, params=params, timeout=30)
    except requests.RequestException as ex:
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
        return {"greenhouse": _greenhouse, "lever": _lever, "ashby": _ashby}[ats](r.json(), empresa)
    except (ValueError, TypeError, AttributeError, KeyError) as ex:  # la plataforma cambió su formato
        raise AtsError(f"{nombre} devolvió una respuesta que no entiendo ({type(ex).__name__}).") from ex

"""Conector de la API REST de Jooble (D59, D60). Una clave por país, que solo vale en la web de ese país
(`https://ie.jooble.org/api/<clave>`; en jooble.org da 403), gratis,
100 peticiones al día cada una. Solo trae un fragmento de la descripción y ninguna coordenada: las ofertas entran con
información baja (hay que completarlas para preparar la carta) y las sitúa en el mapa la geocodificación (D56).
No hay condiciones de la API publicadas: uso personal, sin volver a publicar los anuncios, enlazando a Jooble."""
from html import unescape

import requests

from jobbot import config
from jobbot.config import JOOBLE_URL
from jobbot.domain import lugares
from jobbot.domain.text import html_to_text
from jobbot.infra.fuentes import FuenteError, sin_query

# radios que acepta la API (km)
RADIOS = (0, 4, 8, 16, 26, 40, 80)
# la API pide siempre un lugar: sin ciudad, el país en su lengua
_NOMBRE_PAIS = {"es": "España", "ie": "Ireland", "ch": "Schweiz", "gb": "United Kingdom", "de": "Deutschland",
                "fr": "France", "it": "Italia", "pt": "Portugal", "nl": "Nederland", "be": "Belgique", "at": "Österreich",
                "pl": "Polska", "us": "USA"}


class JoobleError(FuenteError):
    pass


def paises() -> list[str]:
    """Países con clave puesta en JOOBLE_CLAVES."""
    return sorted(config.jooble_claves())


def configurada(pais: str | None = None) -> bool:
    claves = config.jooble_claves()
    return bool(claves) if pais is None else (pais or "").lower() in claves


def _radio(km: int | None) -> int:
    """El radio permitido más cercano por arriba (o el mayor)."""
    return next((r for r in RADIOS if r >= (km or 0)), RADIOS[-1])


def _texto(html: str | None) -> str:
    return unescape(html_to_text(html or "")).strip()


def normalizar(r: dict, pais: str) -> dict:
    puesto, fragmento = _texto(r.get("title")), _texto(r.get("snippet"))
    ubicacion = (r.get("location") or "").strip()
    salario = (r.get("salary") or "").strip()
    # el salario llega como texto ("30k - 40k EUR", a veces por mes u hora): se deja en la descripción, no en números
    descripcion = f"{fragmento}\n\nSalario: {salario}" if salario else fragmento
    modalidad = lugares.modalidad(ubicacion, puesto, descripcion=fragmento)
    return {
        "fuente": "jooble",
        "id_externo": str(r.get("id", "")),
        "puesto": puesto,
        "empresa": _texto(r.get("company")),
        "ubicacion": ubicacion,
        "ciudad": lugares.normalizar_ciudad(ubicacion) or "",
        "pais": pais,
        "lat": None,
        "lon": None,
        "url": sin_query(r.get("link", "")),
        "descripcion": descripcion,
        "publicada": r.get("updated"),
        "modalidad": modalidad,
        "remoto": 1 if modalidad == lugares.REMOTO else 0 if modalidad else None,
    }


def buscar(palabras: str, pais: str, lugar: str | None = None, radio_km: int | None = None, por_pagina: int = 50,
           sesion=requests) -> list[dict]:
    """Una sola petición por búsqueda (el plan gratuito da 100 al día por país)."""
    pais = (pais or "").lower()
    clave = config.jooble_claves().get(pais)  # una sola lectura: comprobar y usar la misma
    if not clave:
        raise JoobleError(f"No hay clave de Jooble para '{pais}': ponla en Herramientas > Ajustes "
                          f"(gratis en {pais}.jooble.org/api/about).")
    cuerpo = {"keywords": palabras, "location": lugar or _NOMBRE_PAIS.get(pais, ""), "page": 1,
              "ResultOnPage": por_pagina}
    if lugar and radio_km is not None:
        cuerpo["radius"] = str(_radio(radio_km))
    try:
        r = sesion.post(JOOBLE_URL.format(pais=pais, clave=clave), json=cuerpo, timeout=30)
    except requests.RequestException as ex:
        raise JoobleError(f"No pude conectar con Jooble: {ex}") from ex
    if r.status_code == 403:
        raise JoobleError(f"Jooble rechaza la clave de '{pais}' (revisa JOOBLE_CLAVES en Ajustes).")
    if r.status_code == 429:
        raise JoobleError("Límite diario de Jooble alcanzado (100 peticiones por país); prueba mañana.")
    if r.status_code != 200:
        raise JoobleError(f"Jooble respondió {r.status_code}.")
    return [normalizar(x, pais) for x in r.json().get("jobs") or []]

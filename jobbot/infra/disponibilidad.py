"""Abre la página de una oferta para saber si sigue abierta (D71). Una petición, sin reintentos: se usa justo antes
de gastar el modelo en preparar el CV y la carta."""
from urllib.parse import urlsplit

import requests

from jobbot import config
from jobbot.domain.disponibilidad import ABIERTA, DESCONOCIDO, veredicto
from jobbot.domain.text import html_to_text
from jobbot.infra import red

_CABECERAS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                            "Chrome/124 Safari/537.36",
              "Accept-Language": "es-ES,es;q=0.9,en;q=0.8"}


def comprobar(url: str | None) -> tuple[str, str]:
    """(estado, motivo): `abierta`, `cerrada` o `desconocido` (sin enlace, sin red o el portal no deja mirar)."""
    if config.MODO_DEMO:  # ofertas inventadas y sin llamar a otras webs (D77)
        return ABIERTA, "Oferta de la demo."
    if not url or not url.startswith(("http://", "https://")):
        return DESCONOCIDO, "La oferta no tiene enlace para comprobarla."
    try:
        sitio = urlsplit(url).hostname or "la web"
    except ValueError:  # enlace mal formado (p. ej. "https://[x"): no se puede comprobar
        return DESCONOCIDO, "El enlace de la oferta está mal formado."
    try:
        r = red.get(url, headers=_CABECERAS)
    except red.UrlNoPermitida as ex:  # el enlace viene de la oferta: una dirección interna no se abre (D83)
        return DESCONOCIDO, str(ex)
    except (requests.RequestException, ValueError):
        return veredicto(None, "", sitio)
    return veredicto(r.status_code, html_to_text(r.text)[:20000], sitio)

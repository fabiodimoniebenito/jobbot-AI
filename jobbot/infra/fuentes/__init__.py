"""Conectores de fuentes de ofertas. Cada uno devuelve ofertas normalizadas (mismas claves que la tabla `ofertas`)."""
from urllib.parse import urlsplit, urlunsplit


class FuenteError(RuntimeError):
    """Una fuente no responde, rechaza la clave o no cubre lo pedido. La API lo devuelve como 502."""


def sin_query(url: str) -> str:
    """Los enlaces de los agregadores llevan parámetros de seguimiento que cambian en cada llamada: fuera, para que la
    huella de la oferta sea estable (D37)."""
    p = urlsplit(url or "")
    return urlunsplit((p.scheme, p.netloc, p.path, "", "")) if p.netloc else ""

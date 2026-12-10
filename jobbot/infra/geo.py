"""Geocodificación por ciudad con caché en la tabla `geocache` (D28). Con Nominatim se respeta su política de uso:
como mucho 1 petición por segundo, User-Agent propio, sin consultas masivas ni autocompletar."""
import re
import threading
import time
import unicodedata

import requests

from jobbot import config
from jobbot.config import GEOCODER_URL, GEOCODER_USER_AGENT
from jobbot.infra import db

_INTERVALO = 1.1  # segundos entre peticiones (política: máx. 1/s)
_cerrojo = threading.Lock()
_ultima = 0.0


def normalizar(lugar: str | None) -> str:
    s = unicodedata.normalize("NFKD", lugar or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\((hibrido|hybrid|remoto|remote|presencial|on-site)\)", "", s)
    s = re.sub(r"\s+", " ", re.sub(r"[^\w, -]", " ", s))
    return re.sub(r"\s*,\s*", ", ", s).strip(" ,-")


def en_cache(lugar: str) -> tuple[bool, tuple[float, float] | None]:
    with db.lectura() as con:
        fila = con.execute("SELECT lat, lon FROM geocache WHERE lugar = ?", (lugar,)).fetchone()
    if fila is None:
        return False, None
    return True, (fila["lat"], fila["lon"]) if fila["lat"] is not None else None


def geocodificar(lugar: str | None, pais: str | None = None, sesion=requests) -> tuple[float, float] | None:
    """(lat, lon) de una ciudad o región; None si no se encuentra. Se cachean también los "no encontrado"; un fallo de
    red no se cachea (se reintenta otro día)."""
    global _ultima
    clave = normalizar(f"{lugar}, {pais}" if pais else lugar)
    if not clave:
        return None
    hay, coords = en_cache(clave)
    if config.MODO_DEMO and not hay:  # la demo no consulta Nominatim: sus ofertas traen coordenadas (D77)
        return None
    if hay:
        return coords
    params = {"q": normalizar(lugar), "format": "jsonv2", "limit": 1}
    if pais:
        params["countrycodes"] = pais.lower()
    with _cerrojo:
        espera = _INTERVALO - (time.monotonic() - _ultima)
        if espera > 0:
            time.sleep(espera)
        try:
            r = sesion.get(GEOCODER_URL, params=params, headers={"User-Agent": GEOCODER_USER_AGENT}, timeout=20)
        except requests.RequestException:
            return None
        finally:
            _ultima = time.monotonic()
    if r.status_code != 200:
        return None
    datos = r.json()
    coords = (float(datos[0]["lat"]), float(datos[0]["lon"])) if datos else None
    with db.transaccion() as con:
        con.execute("INSERT OR REPLACE INTO geocache (lugar, lat, lon, fuente) VALUES (?, ?, ?, 'nominatim')",
                    (clave, *(coords or (None, None))))
    return coords

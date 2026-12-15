"""Peticiones a webs de fuera con URLs que no controlamos (D83): solo a direcciones públicas y con tope de tamaño.

Los enlaces de las ofertas son datos no confiables: sin esto, una oferta con http://192.168.1.1/ o
http://127.0.0.1:11434/ haría que este equipo abriera páginas de su propia red (SSRF), y una que devolviera gigas
llenaría la memoria. Límite conocido: entre comprobar la IP y conectar, el DNS podría cambiar de respuesta
(rebinding); para una app de escritorio basta con comprobarla.
"""
import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import requests

MAX_BYTES = 2 * 1024 * 1024  # una página de oferta pesa decenas de KB; con esto sobra
MAX_REDIRECCIONES = 3


class UrlNoPermitida(ValueError):
    """La URL no es http(s) o apunta a una dirección que no es pública."""


@dataclass
class Respuesta:
    status_code: int
    text: str
    url: str  # la final, tras las redirecciones


def _publica(ip: str) -> bool:
    direccion = ipaddress.ip_address(ip.split("%", 1)[0])  # "fe80::1%eth0": sin la zona
    if direccion.version == 6 and direccion.ipv4_mapped:  # "::ffff:127.0.0.1" es 127.0.0.1
        direccion = direccion.ipv4_mapped
    return direccion.is_global


def comprobar_url(url: str, resolver=socket.getaddrinfo):
    """UrlNoPermitida si no es http(s) o si alguna de las IP de su host no es pública (loopback, red local,
    link-local, reservada…). Un host que no se resuelve es un fallo de red (requests.ConnectionError)."""
    try:
        partes = urlsplit(url)
        puerto = partes.port
    except ValueError:  # "https://[x" o un puerto que no es número
        raise UrlNoPermitida("El enlace está mal formado.") from None
    if partes.scheme not in ("http", "https") or not partes.hostname:
        raise UrlNoPermitida("Solo se abren enlaces http:// o https://.")
    try:
        direcciones = resolver(partes.hostname, puerto or (443 if partes.scheme == "https" else 80),
                               proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError) as ex:
        raise requests.ConnectionError(f"No encuentro {partes.hostname}.") from ex
    if not direcciones or not all(_publica(d[4][0]) for d in direcciones):
        raise UrlNoPermitida(f"{partes.hostname} es una dirección interna: no se abre.")


def _leer(r, max_bytes: int) -> bytes:
    """Hasta `max_bytes`: lo que pase de ahí se descarta sin descargarlo."""
    trozos, total = [], 0
    for trozo in r.iter_content(64 * 1024):
        trozos.append(trozo)
        total += len(trozo)
        if total >= max_bytes:
            break
    return b"".join(trozos)[:max_bytes]


def get(url: str, *, headers: dict | None = None, timeout: float = 15, max_bytes: int = MAX_BYTES,
        sesion=requests, resolver=socket.getaddrinfo) -> Respuesta:
    """GET a una URL pública, siguiendo como mucho MAX_REDIRECCIONES y comprobando cada destino.
    Errores: UrlNoPermitida (un ValueError) y los de requests."""
    for _ in range(MAX_REDIRECCIONES + 1):
        comprobar_url(url, resolver)
        with sesion.get(url, headers=headers, timeout=timeout, allow_redirects=False, stream=True) as r:
            destino = r.headers.get("location")
            if r.is_redirect and destino:
                url = urljoin(url, destino)
                continue
            cuerpo = _leer(r, max_bytes)
            try:
                texto = cuerpo.decode(r.encoding or "utf-8", errors="replace")
            except LookupError:  # la web declara un charset que Python no conoce
                texto = cuerpo.decode("utf-8", errors="replace")
            return Respuesta(r.status_code, texto, url)
    raise requests.TooManyRedirects(f"Más de {MAX_REDIRECCIONES} redirecciones.")

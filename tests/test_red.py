"""Peticiones a URLs que vienen de las ofertas (D83): solo direcciones públicas, redirecciones comprobadas y tope de
tamaño. Sin red: DNS y sesión simulados."""
import importlib

import pytest
import requests

from jobbot.infra import red

DNS = {"empleo.example": "93.184.216.34", "otra.example": "151.101.1.69", "localhost": "127.0.0.1",
       "router.example": "192.168.1.1", "mezcla.example": ["93.184.216.34", "10.0.0.5"]}


def _resolver(host, puerto, proto=None):
    if host.startswith("["):
        host = host[1:-1]
    ips = DNS.get(host, host)  # una IP literal se resuelve a sí misma
    if ips == host and not any(c.isdigit() for c in host):
        import socket
        raise socket.gaierror("no existe")
    return [(None, None, None, "", (ip, puerto)) for ip in (ips if isinstance(ips, list) else [ips])]


class _Resp:
    def __init__(self, status=200, cuerpo=b"", location=None, encoding="utf-8"):
        self.status_code, self._cuerpo, self.encoding = status, cuerpo, encoding
        self.headers = {"location": location} if location else {}
        self.is_redirect = location is not None and status in (301, 302, 303, 307, 308)

    def iter_content(self, tamano):
        for i in range(0, len(self._cuerpo), tamano):
            yield self._cuerpo[i:i + tamano]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


class _Sesion:
    def __init__(self, respuestas: dict):
        self.respuestas, self.pedidas = respuestas, []

    def get(self, url, **kw):
        assert kw["allow_redirects"] is False and kw["stream"] is True
        self.pedidas.append(url)
        return self.respuestas[url]


@pytest.mark.parametrize("url", [
    "http://localhost:8000/api/ajustes", "http://127.0.0.1:11434/api/tags", "http://192.168.1.1/admin",
    "http://router.example/", "http://10.0.0.1/", "http://169.254.169.254/latest/meta-data/", "http://[::1]/",
    "http://[::ffff:127.0.0.1]/", "http://0.0.0.0/", "http://mezcla.example/",  # una IP interna basta
    "ftp://empleo.example/oferta", "file:///C:/Windows/win.ini", "javascript:alert(1)", "https://[empleo",
    "https://empleo.example:abc/",
])
def test_no_abre_direcciones_internas_ni_otros_esquemas(url):
    with pytest.raises(red.UrlNoPermitida):
        red.comprobar_url(url, _resolver)


def test_abre_las_publicas_y_un_host_que_no_existe_es_fallo_de_red():
    red.comprobar_url("https://empleo.example/oferta/1", _resolver)
    red.comprobar_url("http://93.184.216.34/", _resolver)
    with pytest.raises(requests.ConnectionError):
        red.comprobar_url("https://no-existe.example/", _resolver)


def test_sigue_redirecciones_comprobando_cada_destino():
    sesion = _Sesion({"https://empleo.example/a": _Resp(301, location="/b"),
                      "https://empleo.example/b": _Resp(302, location="https://otra.example/c"),
                      "https://otra.example/c": _Resp(200, "Oferta abierta ñ".encode())})
    r = red.get("https://empleo.example/a", sesion=sesion, resolver=_resolver)
    assert (r.status_code, r.text, r.url) == (200, "Oferta abierta ñ", "https://otra.example/c")

    sesion = _Sesion({"https://empleo.example/a": _Resp(302, location="http://192.168.1.1/admin")})
    with pytest.raises(red.UrlNoPermitida):
        red.get("https://empleo.example/a", sesion=sesion, resolver=_resolver)
    assert sesion.pedidas == ["https://empleo.example/a"]  # la interna no se llega a pedir


def test_demasiadas_redirecciones():
    sesion = _Sesion({"https://empleo.example/a": _Resp(302, location="/a")})
    with pytest.raises(requests.TooManyRedirects):
        red.get("https://empleo.example/a", sesion=sesion, resolver=_resolver)
    assert len(sesion.pedidas) == red.MAX_REDIRECCIONES + 1


def test_tope_de_tamano_y_charset_desconocido():
    sesion = _Sesion({"https://empleo.example/grande": _Resp(200, b"x" * 500_000),
                      "https://empleo.example/raro": _Resp(200, "hola".encode(), encoding="no-existe")})
    r = red.get("https://empleo.example/grande", max_bytes=100_000, sesion=sesion, resolver=_resolver)
    assert len(r.text) == 100_000
    assert red.get("https://empleo.example/raro", sesion=sesion, resolver=_resolver).text == "hola"


def test_fetch_page_y_disponibilidad_no_abren_internas(monkeypatch):
    from jobbot.infra import disponibilidad, web

    pedidas = []
    monkeypatch.setattr(red.requests, "get", lambda *a, **k: pedidas.append(a) or pytest.fail("no debía pedirla"))
    assert web.fetch_page("http://127.0.0.1:11434/api/tags") == ""
    real = importlib.reload(disponibilidad)  # conftest la simula: aquí, la de verdad
    estado, motivo = real.comprobar("http://127.0.0.1:8000/api/ajustes")
    assert estado == "desconocido" and "interna" in motivo
    assert pedidas == []

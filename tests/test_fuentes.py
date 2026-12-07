"""Adzuna y geocodificación con HTTP simulado: sin red."""
import pytest

from jobbot.infra import db, geo
from jobbot.infra.fuentes import adzuna


class Resp:
    def __init__(self, status=200, datos=None):
        self.status_code, self._datos = status, datos

    def json(self):
        return self._datos


class Sesion:
    def __init__(self, *respuestas):
        self.respuestas, self.llamadas = list(respuestas), []

    def get(self, url, params=None, headers=None, timeout=None):
        self.llamadas.append({"url": url, "params": params, "headers": headers})
        return self.respuestas.pop(0)


RESULTADO = {
    "id": 4321, "title": "<strong>Junior</strong> Java Developer",
    "company": {"display_name": "Acme"},
    "location": {"display_name": "Madrid, Comunidad de Madrid", "area": ["España", "Comunidad de Madrid", "Madrid"]},
    "latitude": 40.41, "longitude": -3.70,
    "redirect_url": "https://www.adzuna.es/land/ad/4321?se=abc&utm_medium=api",
    "description": "Buscamos perfil junior <b>Java</b>. Teletrabajo parcial.",
    "salary_min": 24000, "salary_max": 28000, "salary_is_predicted": "1", "created": "2026-12-01T10:00:00Z",
}


@pytest.fixture
def claves(monkeypatch):
    monkeypatch.setattr(adzuna, "ADZUNA_APP_ID", "id")
    monkeypatch.setattr(adzuna, "ADZUNA_APP_KEY", "key")


def test_normaliza_oferta(claves):
    s = Sesion(Resp(datos={"results": [RESULTADO]}))
    [o] = adzuna.buscar("java junior", "es", lugar="Madrid", radio_km=30, sesion=s)
    assert o["puesto"] == "Junior Java Developer" and o["empresa"] == "Acme"
    assert (o["lat"], o["lon"], o["ciudad"], o["pais"]) == (40.41, -3.70, "Madrid", "es")
    assert o["url"] == "https://www.adzuna.es/land/ad/4321"  # sin parámetros de seguimiento
    assert o["salario_min"] is None  # estimado por Adzuna: no es dato de la oferta
    # "Teletrabajo parcial" es híbrido, no remoto (D54)
    assert o["modalidad"] == "hibrido" and o["remoto"] == 0
    assert o["fuente"] == "adzuna" and o["id_externo"] == "4321"
    p = s.llamadas[0]["params"]
    assert (p["what"], p["where"], p["distance"]) == ("java junior", "Madrid", 30)
    assert s.llamadas[0]["url"].endswith("/jobs/es/search/1")


def test_pagina_solo_si_viene_llena(claves):
    s = Sesion(Resp(datos={"results": [RESULTADO] * 2}), Resp(datos={"results": [RESULTADO]}))
    assert len(adzuna.buscar("java", "es", paginas=5, por_pagina=2, sesion=s)) == 3
    assert len(s.llamadas) == 2


def test_errores_claros(claves, monkeypatch):
    with pytest.raises(adzuna.AdzunaError, match="no cubre"):
        adzuna.buscar("java", "ie")
    with pytest.raises(adzuna.AdzunaError, match="rechaza la clave"):
        adzuna.buscar("java", "es", sesion=Sesion(Resp(401)))
    monkeypatch.setattr(adzuna, "ADZUNA_APP_KEY", "")
    with pytest.raises(adzuna.AdzunaError, match="Falta la clave"):
        adzuna.buscar("java", "es")


@pytest.fixture
def base(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "jobbot.db")
    monkeypatch.setattr(geo, "_INTERVALO", 0)


def test_geocodifica_y_cachea(base):
    s = Sesion(Resp(datos=[{"lat": "40.4", "lon": "-3.7"}]))
    assert geo.geocodificar("Madrid (Híbrido)", "es", sesion=s) == (40.4, -3.7)
    assert geo.geocodificar("madrid", "ES", sesion=s) == (40.4, -3.7)  # de la caché: sin segunda petición
    assert len(s.llamadas) == 1
    llamada = s.llamadas[0]
    assert llamada["params"]["q"] == "madrid" and llamada["params"]["countrycodes"] == "es"
    assert "jobbot" in llamada["headers"]["User-Agent"]


def test_no_encontrado_se_cachea_y_el_error_de_red_no(base):
    s = Sesion(Resp(datos=[]), Resp(500), Resp(datos=[{"lat": "47.37", "lon": "8.54"}]))
    assert geo.geocodificar("Ningunsitio", sesion=s) is None
    assert geo.geocodificar("Ningunsitio", sesion=s) is None and len(s.llamadas) == 1
    assert geo.geocodificar("Zurich", sesion=s) is None  # 500: no se cachea
    assert geo.geocodificar("Zurich", sesion=s) == (47.37, 8.54)

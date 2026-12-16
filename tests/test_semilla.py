"""Fase Semilla (D87): rondas de Tech.eu, su tabla, la página de empleo y el paso a Empresas vigiladas. Sin red."""
import datetime as dt

import pytest

from jobbot import config
from jobbot.infra import busquedas, empresas, rondas
from jobbot.infra.fuentes import ats, techeu
from jobbot.services import semilla
from tests.test_api import _esperar, cliente  # noqa: F401  (fixture)


def _ronda_api(i: int, fecha: str = "2026-12-01", pais: str = "Spain", etapa: str = "Seed") -> dict:
    return {"id": f"R{i}", "pageUrl": f"https://funding.tech.eu/deals/R{i}", "date": fecha, "stage": etapa,
            "amountEur": 1_000_000 * i, "amountNative": 1_000_000 * i, "currency": "EUR",
            "investors": ["Fondo Uno", "", None, "Business Angel"],
            "company": {"id": f"E{i}", "name": f" Empresa {i} ", "country": pais, "city": "Madrid" if i % 2 else "",
                        "sectors": ["Software"], "pageUrl": f"https://funding.tech.eu/companies/e{i}"}}


class _Resp:
    def __init__(self, status=200, datos=None):
        self.status_code, self._datos, self.text = status, datos, str(datos)

    def json(self):
        if self._datos is None:
            raise ValueError("no es JSON")
        return self._datos


class _Sesion:
    def __init__(self, *respuestas):
        self.respuestas, self.llamadas = list(respuestas), []

    def get(self, url, params=None, **kw):
        self.llamadas.append((url, dict(params or {})))
        return self.respuestas.pop(0)


# --- cliente de Tech.eu -------------------------------------------------------------------------------------------

def test_techeu_pagina_con_el_cursor_y_normaliza():
    sesion = _Sesion(_Resp(200, {"data": [_ronda_api(1), _ronda_api(2)], "nextCursor": "2026-11-01__R2"}),
                     _Resp(200, {"data": [_ronda_api(3)], "nextCursor": None}))
    lote = techeu.rondas("Spain", "Seed", "2026-01-01", sesion=sesion)
    assert [r["id"] for r in lote] == ["R1", "R2", "R3"]
    assert sesion.llamadas[0][1] == {"country": "Spain", "stage": "Seed", "limit": 100, "from": "2026-01-01"}
    assert sesion.llamadas[1][1]["after"] == "2026-11-01__R2"
    r = lote[0]
    assert (r["empresa"], r["importe_eur"], r["inversores"], r["ciudad"]) == ("Empresa 1", 1_000_000,
                                                                              ["Fondo Uno", "Business Angel"], "Madrid")
    assert lote[1]["ciudad"] is None and r["url"] == "https://funding.tech.eu/deals/R1"


def test_techeu_errores_legibles():
    with pytest.raises(techeu.TecheuError, match="valid countries: Spain"):
        techeu.rondas("Espana", "Seed", sesion=_Sesion(_Resp(400, {"error": "unknown country: Espana",
                                                                    "hint": "valid countries: Spain, UK"})))
    with pytest.raises(techeu.TecheuError, match="esperemos"):
        techeu.rondas("Spain", "Seed", sesion=_Sesion(_Resp(429, {})))
    with pytest.raises(techeu.TecheuError, match="Etapa no admitida"):
        techeu.rondas("Spain", "Series A")


def test_techeu_web_de_empresa():
    sesion = _Sesion(_Resp(200, {"website": " https://acme.example/ "}), _Resp(200, {"website": "acme.example"}))
    assert techeu.web_de_empresa("E1/../x", sesion=sesion) == "https://acme.example/"
    assert sesion.llamadas[0][0].endswith("/companies/E1%2F..%2Fx")  # el id no cambia la ruta
    assert techeu.web_de_empresa("E1", sesion=sesion) is None  # sin esquema no es una web que se pueda abrir


# --- tabla ----------------------------------------------------------------------------------------------------------

def test_guardar_lote_conserva_lo_del_usuario():
    lote = [techeu.normalizar(_ronda_api(i)) for i in (1, 2)]
    assert rondas.guardar_lote(lote) == 2
    rondas.guardar_empleo("E1", "https://e1.example", "greenhouse", "e1")
    rondas.cambiar_estado("R2", "descartada")
    lote[0]["importe_eur"] = 5  # Tech.eu corrige el importe
    assert rondas.guardar_lote(lote) == 0
    r1, r2 = rondas.obtener("R1"), rondas.obtener("R2")
    assert r1["importe_eur"] == 5 and (r1["ats"], r1["ats_token"]) == ("greenhouse", "e1") and r1["empleo_buscado"]
    assert r2["estado"] == "descartada"
    assert [r["id"] for r in rondas.listar()[0]] == ["R1"]
    assert [r["id"] for r in rondas.listar(descartadas=True)[0]] == ["R2"]
    assert rondas.listar(q="fondo uno")[1] == 1 and rondas.listar(pais="spain")[1] == 1
    with pytest.raises(ValueError):
        rondas.cambiar_estado("R1", "enviada")


def test_desde_la_primera_vez_un_ano_y_luego_con_margen():
    hoy = dt.date(2026, 12, 15)
    assert semilla._desde(None, hoy) == "2025-12-20"
    assert semilla._desde("2026-12-10", hoy) == "2026-11-10"


# --- sincronizar ----------------------------------------------------------------------------------------------------

def test_sincronizar_cada_pais_y_etapa_y_un_pais_malo_no_para_los_demas(monkeypatch):
    monkeypatch.setenv("SEMILLA_PAISES", "Spain, Espana")
    pedidas = []

    def rondas_falsas(pais, etapa, desde, sesion=None):
        pedidas.append((pais, etapa))
        if pais == "Espana":
            raise techeu.TecheuError("unknown country: Espana")
        return [techeu.normalizar(_ronda_api(1 if etapa == "Seed" else 2, etapa=etapa))]

    monkeypatch.setattr(techeu, "rondas", rondas_falsas)
    resumen = semilla.sincronizar()
    assert pedidas == [("Spain", "Pre-Seed"), ("Spain", "Seed"), ("Espana", "Pre-Seed")]
    assert resumen["nuevas"] == 2 and resumen["leidas"] == 2 and "Espana" in resumen["avisos"][0]
    assert semilla.sincronizar()["nuevas"] == 0  # la segunda vez no hay nada nuevo

    monkeypatch.setenv("SEMILLA_PAISES", "Espana")
    with pytest.raises(techeu.TecheuError):  # si no va ninguno, es un error
        semilla.sincronizar()


def test_sincronizar_sin_paises_y_en_la_demo(monkeypatch):
    monkeypatch.setenv("SEMILLA_PAISES", " , ")
    with pytest.raises(ValueError, match="SEMILLA_PAISES"):
        semilla.sincronizar()
    monkeypatch.setattr(config, "MODO_DEMO", True)
    with pytest.raises(ValueError, match="demo"):
        semilla.sincronizar()


# --- página de empleo -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("html, esperado", [
    ('<a href="https://boards.greenhouse.io/acme/jobs/1">Jobs</a>', ("greenhouse", "acme")),
    ('<script src="https://boards.greenhouse.io/embed/job_board/js?for=Acme"></script>', ("greenhouse", "acme")),
    ('<a href="https://job-boards.eu.greenhouse.io/acme">', ("greenhouse", "acme")),
    ('<a href="https://jobs.lever.co/acme?team=eng">', ("lever", "acme")),
    ('<a href="https://jobs.eu.lever.co/acme/123">', ("lever", "eu:acme")),
    ('<iframe src="https://jobs.ashbyhq.com/Acme/embed"></iframe>', ("ashby", "Acme")),
    ("<a href='https://acme.jobs.personio.de/?language=es'>", ("personio", "acme.jobs.personio.de")),
    ('<a href="https://jobs.lever.co/">Lever</a> <a href="https://jobs.lever.co/acme">', ("lever", "acme")),
    ('<a href="https://acme.example/careers">', None),
    ("", None),
    # Teamtailor (D88): un enlace a su subdominio, o la propia página de empleo con dominio propio
    ('<a href="https://acme.teamtailor.com/jobs">Jobs</a>', ("teamtailor", "acme.teamtailor.com")),
    ('<a href="https://app.teamtailor.com/x">Hecho con Teamtailor</a>', None),
    ('<link rel="alternate" type="application/rss+xml" href="https://careers.acme.example/jobs.rss">'
     '<img src="https://images.teamtailor-cdn.com/logo.png">', ("teamtailor", "careers.acme.example")),
    ('<link rel="alternate" href="https://careers.acme.example/jobs.rss">', None),  # sin marcas de Teamtailor
])
def test_en_html_encuentra_la_plataforma(html, esperado):
    assert ats.en_html(html) == esperado


def test_pagina_empleo_sigue_los_enlaces_de_empleo_de_su_web():
    paginas = {
        "https://acme.example/": '<a href="/about">Sobre</a> <a href="/trabaja-con-nosotros/">'
                                 '<span>Trabaja con nosotros</span></a> <a href="https://otra.example/careers">x</a>',
        "https://acme.example/trabaja-con-nosotros/": '<a href="https://jobs.ashbyhq.com/acme">Ofertas</a>',
    }
    leidas = []

    def leer(url):
        leidas.append(url)
        return paginas.get(url, "")

    assert semilla.pagina_empleo("https://acme.example/", leer) == ("ashby", "acme")
    assert leidas == ["https://acme.example/", "https://acme.example/trabaja-con-nosotros/"]  # nada de otra.example


def test_pagina_empleo_reconoce_teamtailor_con_dominio_propio():
    """El caso real que faltaba: la web enlaza a careers.<su dominio>, que es una web de Teamtailor (D88)."""
    paginas = {
        "https://acme.example/": '<a href="https://careers.acme.example/">Careers</a>',
        "https://careers.acme.example/": '<link rel="alternate" type="application/rss+xml" title="Jobs" '
                                         'href="https://careers.acme.example/jobs.rss" />'
                                         '<script src="https://assets-aws.teamtailor-cdn.com/app.js"></script>',
    }
    assert semilla.pagina_empleo("https://acme.example/", lambda u: paginas.get(u, "")) == (
        "teamtailor", "careers.acme.example")


def test_pagina_empleo_no_lee_mas_de_la_cuenta():
    leidas = []
    assert semilla.pagina_empleo("https://acme.example", lambda u: leidas.append(u) or "") is None
    assert len(leidas) <= semilla.MAX_PAGINAS_EMPLEO and leidas[0] == "https://acme.example"


def test_buscar_empleo_y_vigilar(monkeypatch):
    rondas.guardar_lote([techeu.normalizar(_ronda_api(1)), techeu.normalizar(_ronda_api(3, fecha="2025-06-01")) | {
        "empresa_id": "E1"}])  # dos rondas de la misma empresa
    monkeypatch.setattr(techeu, "web_de_empresa", lambda empresa_id, sesion=None: "https://e1.example")
    monkeypatch.setattr(semilla, "pagina_empleo", lambda web: ("lever", "e1"))
    with pytest.raises(ValueError, match="búscala primero"):
        semilla.vigilar("R1")
    r = semilla.buscar_empleo("R1")
    assert (r["web"], r["ats"], r["ats_token"], r["vigilada"]) == ("https://e1.example", "lever", "e1", False)
    assert rondas.obtener("R3")["ats"] == "lever"  # la otra ronda de la empresa también
    e = semilla.vigilar("R1")
    assert (e["nombre"], e["ats"], e["token"]) == ("Empresa 1", "lever", "e1")
    # con su búsqueda propia, sin palabras: todas sus ofertas, sin depender de tus búsquedas (D89)
    assert (e["filtro"]["palabras"], e["filtro"]["pais"], e["filtro"]["remoto"]) == ("", None, False)
    e3 = semilla.vigilar("R3", {"palabras": "java", "pais": "es", "remoto": True})
    assert e3["id"] == e["id"] and len(empresas.listar()) == 1  # no la duplica: le cambia el filtro
    assert (e3["filtro"]["palabras"], e3["filtro"]["pais"], e3["filtro"]["remoto"]) == ("java", "es", True)
    assert len(busquedas.de_empresa(e["id"])) == 1
    assert all(r["vigilada"] for r in semilla.listar()[0])


def test_buscar_empleo_sin_web_lo_apunta_igual(monkeypatch):
    rondas.guardar_lote([techeu.normalizar(_ronda_api(1))])
    monkeypatch.setattr(techeu, "web_de_empresa", lambda empresa_id, sesion=None: None)
    r = semilla.buscar_empleo("R1")
    assert r["web"] is None and r["ats"] is None and r["empleo_buscado"]


def test_descartar_y_recuperar():
    rondas.guardar_lote([techeu.normalizar(_ronda_api(1))])
    assert semilla.descartar("R1")["estado"] == "descartada"
    assert semilla.recuperar("R1")["estado"] == "nueva"


# --- API ------------------------------------------------------------------------------------------------------------

def test_api_semilla(cliente, monkeypatch):
    monkeypatch.setattr(techeu, "rondas", lambda pais, etapa, desde, sesion=None: [
        techeu.normalizar(_ronda_api(1 if etapa == "Seed" else 2, etapa=etapa))])
    assert cliente.get("/api/config").json()["semilla_paises"] == ["Spain"]
    t = _esperar(cliente, cliente.post("/api/semilla/sincronizar").json()["tarea_id"])
    assert t["estado"] == "hecha" and t["resultado"]["nuevas"] == 2

    pagina = cliente.get("/api/semilla/rondas", params={"etapa": "Seed"}).json()
    assert pagina["total"] == 1 and pagina["elementos"][0]["empresa"] == "Empresa 1"
    assert cliente.get("/api/semilla/rondas", params={"etapa": "Series A"}).status_code == 422

    assert cliente.post("/api/semilla/rondas/R1/vigilar").status_code == 400  # aún sin página de empleo
    monkeypatch.setattr(techeu, "web_de_empresa", lambda empresa_id, sesion=None: "https://e1.example")
    monkeypatch.setattr(semilla, "pagina_empleo", lambda web: ("greenhouse", "e1"))
    t = _esperar(cliente, cliente.post("/api/semilla/rondas/R1/empleo").json()["tarea_id"])
    assert t["estado"] == "hecha" and t["resultado"]["ats"] == "greenhouse"
    e = cliente.post("/api/semilla/rondas/R1/vigilar", json={"palabras": "python"}).json()
    assert (e["ats"], e["token"], e["filtro"]["palabras"]) == ("greenhouse", "e1", "python")
    assert cliente.post("/api/semilla/rondas/R1/vigilar").json()["filtro"]["palabras"] == ""  # sin cuerpo: todas
    assert cliente.get("/api/empresas").json()[0]["nombre"] == "Empresa 1"

    r = cliente.post("/api/semilla/rondas/R1/estado", json={"accion": "descartar"}).json()
    assert r["estado"] == "descartada" and r["vigilada"] is True
    assert cliente.get("/api/semilla/rondas", params={"descartadas": True}).json()["total"] == 1
    assert cliente.post("/api/semilla/rondas/NO/empleo").status_code == 404

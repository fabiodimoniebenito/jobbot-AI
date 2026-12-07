"""Páginas de empleo de empresas (D61): Greenhouse, Lever, Ashby y Personio con HTTP simulado, sin red."""
import pytest
from fastapi.testclient import TestClient

from jobbot.domain.filters import cumple_busqueda
from jobbot.infra import busquedas, db, empresas, storage
from jobbot.infra.fuentes import FuenteError, ats
from jobbot.services import radar
from jobbot.web import app as web


class Resp:
    def __init__(self, status=200, datos=None, texto=""):
        self.status_code, self._datos, self.text = status, datos, texto

    def json(self):
        return self._datos


class Sesion:
    def __init__(self, resp):
        self.resp, self.llamadas = resp, []

    def get(self, url, params=None, timeout=None):
        self.llamadas.append((url, params))
        return self.resp


GREENHOUSE = {"jobs": [
    {"id": 101, "title": "Junior Backend Engineer (Java)", "location": {"name": "Madrid, Spain"},
     "absolute_url": "https://boards.greenhouse.io/acme/jobs/101", "updated_at": "2026-12-03T10:00:00-05:00",
     "content": "&amp;lt;p&amp;gt;Java &amp;amp;amp; Spring&amp;lt;/p&amp;gt;"},
    {"id": 102, "title": "Senior Java Engineer", "location": {"name": "Madrid, Spain"},
     "absolute_url": "https://boards.greenhouse.io/acme/jobs/102", "content": "Java"},
    {"id": 103, "title": "Junior Java Developer", "location": {"name": "Berlin, Germany"},
     "absolute_url": "https://boards.greenhouse.io/acme/jobs/103", "content": "Java"},
    {"id": 104, "title": "Account Executive", "location": {"name": "Madrid, Spain"},
     "absolute_url": "https://boards.greenhouse.io/acme/jobs/104", "content": "Ventas"},
]}

LEVER = [{"id": "a-1", "text": "Java Developer", "hostedUrl": "https://jobs.lever.co/beta/a-1",
          "categories": {"location": "Barcelona"}, "country": "ES", "workplaceType": "hybrid",
          "descriptionPlain": "Equipo pequeño.", "lists": [{"text": "Requisitos", "content": "<li>Java</li>"}],
          "createdAt": 1764950400000}]

ASHBY = {"apiVersion": "1", "jobs": [
    {"title": "Java Engineer", "location": "Remote", "workplaceType": "Remote", "isListed": True,
     "address": {"postalAddress": {"addressCountry": "Spain"}}, "jobUrl": "https://jobs.ashbyhq.com/Gamma/uuid-1",
     "descriptionPlain": "Java", "publishedAt": "2026-12-04T09:00:00Z"},
    {"title": "Hidden Java", "isListed": False, "jobUrl": "https://jobs.ashbyhq.com/Gamma/uuid-2"}]}

PERSONIO = """<?xml version="1.0" encoding="UTF-8"?>
<workzag-jobs><position><id>555</id><office>Madrid</office><name>Desarrollador/a Java Junior</name>
<jobDescriptions><jobDescription><name>Tareas</name><value><![CDATA[<p>Java y SQL</p>]]></value></jobDescription>
</jobDescriptions><createdAt>2026-12-01T12:14:07+0100</createdAt></position></workzag-jobs>"""


@pytest.mark.parametrize("url, esperado", [
    ("https://boards.greenhouse.io/Acme", ("greenhouse", "acme")),
    ("job-boards.greenhouse.io/acme/jobs/123", ("greenhouse", "acme")),
    ("https://jobs.lever.co/beta/abc-123", ("lever", "beta")),
    ("https://jobs.eu.lever.co/beta", ("lever", "eu:beta")),
    ("https://jobs.ashbyhq.com/Gamma", ("ashby", "Gamma")),
    ("https://delta.jobs.personio.de/job/555?language=es", ("personio", "delta.jobs.personio.de")),
    ("https://delta.jobs.personio.com", ("personio", "delta.jobs.personio.com")),
])
def test_detectar_plataforma(url, esperado):
    assert ats.detectar(url) == esperado


def test_url_desconocida():
    with pytest.raises(ValueError, match="No reconozco"):
        ats.detectar("https://www.acme.com/careers")


def test_greenhouse():
    s = Sesion(Resp(datos=GREENHOUSE))
    ofertas = ats.buscar("greenhouse", "acme", "Acme", sesion=s)
    assert s.llamadas[0] == ("https://boards-api.greenhouse.io/v1/boards/acme/jobs", {"content": "true"})
    o = ofertas[0]
    assert (o["fuente"], o["id_externo"], o["empresa"], o["ciudad"], o["pais"]) == ("greenhouse", "101", "Acme",
                                                                                   "Madrid", "es")
    assert o["descripcion"] == "Java & Spring"  # HTML escapado dos veces
    assert o["url"] == "https://boards.greenhouse.io/acme/jobs/101"


def test_lever_ashby_y_personio():
    [lv] = ats.buscar("lever", "eu:beta", "Beta", sesion=(s := Sesion(Resp(datos=LEVER))))
    assert s.llamadas[0] == ("https://api.eu.lever.co/v0/postings/beta", {"mode": "json"})
    assert (lv["ciudad"], lv["pais"], lv["modalidad"], lv["publicada"]) == ("Barcelona", "es", "hibrido",
                                                                            "2025-12-05T16:00:00Z")
    assert "Requisitos" in lv["descripcion"] and "Java" in lv["descripcion"]

    [ab] = ats.buscar("ashby", "Gamma", "Gamma", sesion=Sesion(Resp(datos=ASHBY)))  # la no anunciada no entra
    assert (ab["id_externo"], ab["pais"], ab["modalidad"], ab["remoto"]) == ("uuid-1", "es", "remoto", 1)

    [pe] = ats.buscar("personio", "delta.jobs.personio.de", "Delta",
                      sesion=(s := Sesion(Resp(texto=PERSONIO))))
    assert s.llamadas[0][0] == "https://delta.jobs.personio.de/xml"
    assert (pe["puesto"], pe["ciudad"], pe["pais"], pe["url"]) == (
        "Desarrollador/a Java Junior", "Madrid", "es", "https://delta.jobs.personio.de/job/555")
    assert "Java y SQL" in pe["descripcion"]


@pytest.mark.parametrize("resp, error", [(Resp(404), "no tiene la página"), (Resp(429), "esperemos"),
                                         (Resp(500), "respondió 500")])
def test_errores(resp, error):
    with pytest.raises(FuenteError, match=error):
        ats.buscar("lever", "beta", "Beta", sesion=Sesion(resp))


B_MADRID = {"palabras": "java junior", "pais": "es", "lugar": "Madrid", "remoto": False}


@pytest.mark.parametrize("oferta, busqueda, cumple", [
    ({"puesto": "Junior Java Developer", "ciudad": "Madrid", "pais": "es"}, B_MADRID, True),
    ({"puesto": "Junior Developer", "descripcion": "Usamos Java", "ciudad": "Madrid", "pais": "es"}, B_MADRID, True),
    ({"puesto": "Account Executive", "descripcion": "java junior", "ciudad": "Madrid", "pais": "es"}, B_MADRID, False),
    ({"puesto": "Junior Java Developer", "ciudad": "Barcelona", "pais": "es"}, B_MADRID, False),
    ({"puesto": "Junior Java Developer", "pais": "es", "modalidad": "remoto"}, B_MADRID, True),  # remota en el país
    ({"puesto": "Junior Java Developer", "ciudad": "Berlin", "pais": "de"}, {**B_MADRID, "lugar": None}, False),
    ({"puesto": "Júnior Java Developer", "ciudad": "Bilbao", "pais": "es"}, {**B_MADRID, "lugar": None}, True),
    ({"puesto": "Junior Java Developer", "ciudad": "Madrid", "pais": "es"}, {**B_MADRID, "remoto": True}, False),
    # búsquedas de una letra (lenguajes C y R)
    ({"puesto": "Junior C Developer", "pais": "es"}, {**B_MADRID, "palabras": "c", "lugar": None}, True),
    ({"puesto": "Data Analyst (R)", "pais": "es"}, {**B_MADRID, "palabras": "r", "lugar": None}, True),
    ({"puesto": "Junior C++ Developer", "pais": "es"}, {**B_MADRID, "palabras": "c", "lugar": None}, False),
])
def test_cumple_busqueda(oferta, busqueda, cumple):
    assert cumple_busqueda(oferta, busqueda) is cumple


@pytest.fixture
def base(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "jobbot.db")
    monkeypatch.setattr(storage, "OFFERS_HTML", tmp_path / "ofertas.html")
    monkeypatch.setattr(storage, "LOG_FILE", tmp_path / "registro.csv")
    return tmp_path


def test_empresa_en_el_radar(base):
    b = busquedas.crear({"nombre": "Java Madrid", "palabras": "java junior", "pais": "es", "lugar": "Madrid"})
    i = empresas.crear({"nombre": "Acme", "ats": "greenhouse", "token": "acme"})
    res = radar.ejecutar_empresa(i, sesion=Sesion(Resp(datos=GREENHOUSE)))
    # 101 encaja; 102 (senior) no tiene "junior" en el título; 103 está en Berlín; 104 no es de Java
    assert (res["encontradas"], res["de_tus_busquedas"], res["nuevas"]) == (4, 1, 1)
    [o], _ = storage.consultar()
    assert (o["puesto"], o["fuente"], o["busqueda_id"], o["empresa"]) == ("Junior Backend Engineer (Java)",
                                                                           "greenhouse", b, "Acme")
    assert empresas.obtener(i)["ultima_ejecucion"]
    assert radar.ejecutar_empresa(i, sesion=Sesion(Resp(datos=GREENHOUSE)))["nuevas"] == 0  # ya vista


def test_sin_busquedas_activas_no_trae_nada(base):
    i = empresas.crear({"nombre": "Acme", "ats": "greenhouse", "token": "acme"})
    with pytest.raises(FuenteError, match="No hay búsquedas activas"):
        radar.ejecutar_empresa(i, sesion=Sesion(Resp(datos=GREENHOUSE)))


def test_buscar_nuevas_incluye_empresas_y_un_fallo_no_para(base):
    busquedas.crear({"nombre": "Java", "palabras": "java junior", "pais": "es", "fuentes": ["jooble"]})
    empresas.crear({"nombre": "Acme", "ats": "greenhouse", "token": "acme"})
    empresas.crear({"nombre": "Rota", "ats": "lever", "token": "rota"})
    por = {r["busqueda"]: r for r in radar.ejecutar_activas(sesion=Sesion(Resp(datos=GREENHOUSE)))}
    assert "No hay clave de Jooble" in por["Java"]["error"]  # conftest deja Jooble sin claves
    assert por["Empresa Acme"]["nuevas"] == 1
    assert "error" in por["Empresa Rota"]  # Lever no entiende la respuesta de Greenhouse


def test_api_empresas(base):
    with TestClient(web.app) as c:
        r = c.post("/api/empresas", json={"url": "https://jobs.lever.co/beta-labs"})
        assert r.status_code == 201, r.text
        e = r.json()
        assert (e["nombre"], e["ats"], e["token"], e["activa"]) == ("Beta Labs", "lever", "beta-labs", True)
        assert c.post("/api/empresas", json={"url": "https://jobs.lever.co/beta-labs"}).status_code == 400  # repetida
        assert c.post("/api/empresas", json={"url": "https://www.acme.com/jobs"}).status_code == 400
        assert c.patch(f"/api/empresas/{e['id']}", json={"activa": False}).json()["activa"] is False
        r = c.patch(f"/api/empresas/{e['id']}", json={"nombre": None, "activa": None})  # null = no cambiar
        assert r.status_code == 200 and (r.json()["nombre"], r.json()["activa"]) == ("Beta Labs", False)
        assert [x["nombre"] for x in c.get("/api/empresas").json()] == ["Beta Labs"]
        assert c.delete(f"/api/empresas/{e['id']}").status_code == 204
        assert c.post(f"/api/empresas/{e['id']}/ejecutar").status_code == 404

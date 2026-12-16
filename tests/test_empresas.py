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
    ("https://epsilon.teamtailor.com/jobs/123-java", ("teamtailor", "epsilon.teamtailor.com")),
    ("epsilon.na.teamtailor.com", ("teamtailor", "epsilon.na.teamtailor.com")),
])
def test_detectar_plataforma(url, esperado):
    assert ats.detectar(url) == esperado


@pytest.mark.parametrize("url", ["https://www.acme.com/careers", "https://app.teamtailor.com/login",
                                 "https://www.teamtailor.com/es"])
def test_url_desconocida(url):
    with pytest.raises(ValueError, match="No reconozco"):
        ats.detectar(url)


# la web de empleo de una empresa en Teamtailor con su propio dominio (D88)
PAGINA_TEAMTAILOR = """<html><head><link rel="alternate" type="application/rss+xml" title="Jobs"
href="https://careers.epsilon.example/jobs.rss" /><link rel="stylesheet"
href="https://assets-aws.teamtailor-cdn.com/assets/app.css"></head><body>Trabaja con nosotros</body></html>"""


def test_identificar_lee_la_pagina_si_la_url_no_dice_nada():
    leidas = []
    assert ats.identificar("careers.epsilon.example", lambda u: leidas.append(u) or PAGINA_TEAMTAILOR) == (
        "teamtailor", "careers.epsilon.example")
    assert leidas == ["https://careers.epsilon.example"]
    assert ats.identificar("https://jobs.lever.co/beta", lambda u: pytest.fail("no hacía falta leer")) == (
        "lever", "beta")
    with pytest.raises(ValueError, match="No reconozco"):  # una web cualquiera: el error de siempre
        ats.identificar("https://www.acme.com/careers", lambda u: "<html>Únete</html>")
    # un RSS sin las marcas de Teamtailor no basta
    assert ats.en_html(PAGINA_TEAMTAILOR.replace("teamtailor-cdn", "otro-cdn")) is None


def test_nombre_sugerido_de_teamtailor():
    assert ats.nombre_sugerido("teamtailor", "careers.epsilon-labs.example") == "Epsilon Labs"
    assert ats.nombre_sugerido("teamtailor", "epsilon.teamtailor.com") == "Epsilon"


TEAMTAILOR = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:tt="https://teamtailor.com/locations"><channel><title>Epsilon</title>
<item><title>Junior Backend Developer (Java)</title>
<description>&lt;p&gt;Java &amp;amp; Spring&lt;/p&gt;</description>
<pubDate>Thu, 26 Nov 2026 12:08:10 +0100</pubDate>
<link>https://careers.epsilon.example/jobs/88-junior-backend</link><remoteStatus>hybrid</remoteStatus>
<guid>uuid-88</guid><tt:locations><tt:location><tt:name>Madrid HQ</tt:name><tt:city>Madrid</tt:city>
<tt:country>Spain</tt:country></tt:location></tt:locations></item>
<item><title>Remote QA</title><description></description><link>https://careers.epsilon.example/jobs/89-qa</link>
<remoteStatus>fully</remoteStatus><guid>uuid-89</guid></item>
<item><title>Sin enlace</title><link>javascript:alert(1)</link></item>
</channel></rss>"""


class RespStream:
    """Respuesta para `red.get`: se usa como contexto y se lee por trozos."""

    def __init__(self, status=200, texto=""):
        self.status_code, self._cuerpo = status, texto.encode()
        self.headers, self.is_redirect, self.encoding = {}, False, "utf-8"

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def iter_content(self, n):
        yield self._cuerpo


class SesionStream:
    def __init__(self, resp):
        self.resp, self.llamadas = resp, []

    def get(self, url, **kw):
        self.llamadas.append(url)
        return self.resp


@pytest.fixture
def ip_publica(monkeypatch):
    from jobbot.infra import red
    monkeypatch.setattr(red, "comprobar_url", lambda url, resolver=None: None)  # sin DNS


def test_teamtailor(ip_publica):
    s = SesionStream(RespStream(texto=TEAMTAILOR))
    mad, qa = ats.buscar("teamtailor", "careers.epsilon.example", "Epsilon", sesion=s)
    assert s.llamadas == ["https://careers.epsilon.example/jobs.rss"]
    assert (mad["fuente"], mad["id_externo"], mad["ciudad"], mad["pais"], mad["modalidad"], mad["publicada"]) == (
        "teamtailor", "uuid-88", "Madrid", "es", "hibrido", "2026-11-26T11:08:10Z")
    assert mad["descripcion"] == "Java & Spring" and mad["url"].endswith("/jobs/88-junior-backend")
    assert (qa["modalidad"], qa["remoto"], qa["publicada"]) == ("remoto", 1, None)  # el enlace raro no entra


def test_teamtailor_errores(ip_publica):
    with pytest.raises(FuenteError, match="no tiene la página"):
        ats.buscar("teamtailor", "careers.epsilon.example", "E", sesion=SesionStream(RespStream(404)))
    with pytest.raises(FuenteError, match="no se puede leer"):  # una web que no es de Teamtailor
        ats.buscar("teamtailor", "www.acme.example", "E", sesion=SesionStream(RespStream(texto="<html>hola")))
    with pytest.raises(FuenteError, match="no es válida"):
        ats.buscar("teamtailor", "acme.example/x?y", "E", sesion=SesionStream(RespStream()))


def test_teamtailor_solo_abre_direcciones_publicas():
    """El host sale de la web de una empresa (no confiable): uno interno no se abre (D83)."""
    s = SesionStream(RespStream(texto=TEAMTAILOR))
    for host in ("127.0.0.1", "192.168.1.1"):
        with pytest.raises(FuenteError, match="dirección interna"):
            ats.buscar("teamtailor", host, "E", sesion=s)
    with pytest.raises(FuenteError, match="no es válida"):  # sin dominio: ni se intenta
        ats.buscar("teamtailor", "localhost", "E", sesion=s)
    assert s.llamadas == []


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
    # la búsqueda propia de una empresa (D89): sin palabras = todas sus ofertas; sin país = de cualquiera
    ({"puesto": "Account Executive", "ciudad": "Berlin", "pais": "de"}, {"empresa_id": 1, "palabras": ""}, True),
    ({"puesto": "Account Executive", "pais": "de"}, {"empresa_id": 1, "palabras": "", "remoto": True}, False),
    ({"puesto": "QA", "pais": "de", "modalidad": "remoto"}, {"empresa_id": 1, "palabras": "", "remoto": True}, True),
    ({"puesto": "Java Developer", "pais": "de"}, {"empresa_id": 1, "palabras": "java", "pais": "es"}, False),
    ({"puesto": "Account Executive", "pais": "es"}, {"palabras": "", "pais": "es"}, False),  # general sin palabras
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


def test_filtro_propio_de_la_empresa_manda(base):
    """D89: con su búsqueda propia, sus ofertas no dependen de las búsquedas generales (ni entran por ellas)."""
    busquedas.crear({"nombre": "Java Madrid", "palabras": "java junior", "pais": "es", "lugar": "Madrid"})
    i = empresas.crear({"nombre": "Acme", "ats": "greenhouse", "token": "acme"})
    e = radar.filtrar_empresa(i, {"palabras": ""})  # todas sus ofertas
    assert e["filtro"]["palabras"] == "" and e["filtro"]["pais"] is None and e["filtro"]["activa"]
    res = radar.ejecutar_empresa(i, sesion=Sesion(Resp(datos=GREENHOUSE)))
    # las 4 pasan su filtro; la de senior la descarta el filtro duro, como siempre
    assert (res["de_tus_busquedas"], res["nuevas"], res["descartadas"]) == (4, 3, 1)
    assert {o["busqueda_id"] for o in storage.consultar()[0]} == {e["filtro"]["busqueda_id"]}
    # la búsqueda propia no aparece entre las generales ni se lanza contra Adzuna
    assert [b["nombre"] for b in busquedas.listar(generales=True)] == ["Java Madrid"]


def test_filtro_propio_con_palabras_y_pais(base):
    i = empresas.crear({"nombre": "Acme", "ats": "greenhouse", "token": "acme"})
    radar.filtrar_empresa(i, {"palabras": "java", "pais": "ES"})
    res = radar.ejecutar_empresa(i, sesion=Sesion(Resp(datos=GREENHOUSE)))
    assert (res["de_tus_busquedas"], res["nuevas"]) == (2, 1)  # 101 y la senior (descartada); Berlín y ventas, no
    # cambiarlo no crea otra búsqueda, y quitarlo vuelve a las generales (aquí no hay: error de siempre)
    radar.filtrar_empresa(i, {"palabras": "python"})
    assert len(busquedas.de_empresa(i)) == 1 and empresas.obtener(i)["filtro"]["palabras"] == "python"
    assert radar.filtrar_empresa(i, None)["filtro"] is None and busquedas.de_empresa(i) == []
    with pytest.raises(FuenteError, match="No hay búsquedas activas"):
        radar.ejecutar_empresa(i, sesion=Sesion(Resp(datos=GREENHOUSE)))


def test_filtro_propio_en_pausa_y_en_buscar_nuevas(base):
    i = empresas.crear({"nombre": "Acme", "ats": "greenhouse", "token": "acme"})
    b = radar.filtrar_empresa(i, {"palabras": ""})["filtro"]["busqueda_id"]
    # sin búsquedas generales, «Buscar ofertas nuevas» también consulta la empresa con su filtro
    [r] = radar.ejecutar_activas(sesion=Sesion(Resp(datos=GREENHOUSE)))
    assert (r["busqueda"], r["nuevas"]) == ("Empresa Acme", 3)
    assert radar.ejecutar_busqueda(b, sesion=Sesion(Resp(datos=GREENHOUSE)))["repetidas"] == 4  # su «Buscar ahora»
    busquedas.actualizar(b, {"activa": False})
    assert radar.ejecutar_activas(sesion=Sesion(Resp(datos=GREENHOUSE))) == []
    with pytest.raises(FuenteError, match="en pausa"):
        radar.ejecutar_empresa(i, sesion=Sesion(Resp(datos=GREENHOUSE)))


def test_dejar_de_vigilar_borra_su_busqueda(base):
    i = empresas.crear({"nombre": "Acme", "ats": "greenhouse", "token": "acme"})
    radar.filtrar_empresa(i, {"palabras": ""})
    radar.ejecutar_empresa(i, sesion=Sesion(Resp(datos=GREENHOUSE)))
    empresas.borrar(i)
    assert busquedas.listar() == []
    ofertas = storage.consultar()[0]
    assert len(ofertas) == 4 and all(o["busqueda_id"] is None for o in ofertas)  # las ofertas se quedan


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


def test_api_empresas(base, monkeypatch):
    # una URL que no se reconoce se lee una vez (D88): aquí, sin red
    paginas = {"https://www.acme.com/jobs": "<html>Únete</html>", "https://careers.epsilon.example": PAGINA_TEAMTAILOR}
    monkeypatch.setattr(ats, "_leer", lambda url: paginas[url])
    with TestClient(web.app) as c:
        r = c.post("/api/empresas", json={"url": "https://careers.epsilon.example"})
        assert r.status_code == 201, r.text
        assert (r.json()["nombre"], r.json()["ats"], r.json()["token"]) == ("Epsilon", "teamtailor",
                                                                           "careers.epsilon.example")
        assert c.delete(f"/api/empresas/{r.json()['id']}").status_code == 204
        # su búsqueda propia (D89)
        i = c.post("/api/empresas", json={"url": "https://jobs.lever.co/zeta"}).json()["id"]
        r = c.put(f"/api/empresas/{i}/filtro", json={"palabras": "java", "pais": "es", "remoto": True})
        assert r.status_code == 200, r.text
        assert {k: r.json()["filtro"][k] for k in ("palabras", "pais", "remoto")} == {
            "palabras": "java", "pais": "es", "remoto": True}
        assert c.put(f"/api/empresas/{i}/filtro", json={"pais": "España"}).status_code == 422
        [b] = c.get("/api/busquedas").json()
        assert (b["empresa_id"], b["nombre"], b["fuentes"]) == (i, "Zeta", [])
        assert c.delete(f"/api/empresas/{i}/filtro").json()["filtro"] is None
        assert c.get("/api/busquedas").json() == []
        assert c.put("/api/empresas/999/filtro", json={}).status_code == 404
        assert c.delete(f"/api/empresas/{i}").status_code == 204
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

"""Jooble (D59) y búsquedas con varias fuentes: HTTP simulado, sin red."""
import pytest

from jobbot.domain.text import identidad
from jobbot.infra import busquedas, db, storage
from jobbot.infra.fuentes import FuenteError, adzuna, jooble
from jobbot.services import radar


class Resp:
    def __init__(self, status=200, datos=None):
        self.status_code, self._datos = status, datos

    def json(self):
        return self._datos


class Sesion:
    """Adzuna responde a GET y Jooble a POST; apunta cada petición."""

    def __init__(self, adzuna=None, jooble=None):
        self.adzuna, self.jooble, self.posts = adzuna, jooble, []

    def get(self, url, params=None, headers=None, timeout=None):
        return self.adzuna if isinstance(self.adzuna, Resp) else Resp(datos={"results": self.adzuna or []})

    def post(self, url, json=None, timeout=None):
        self.posts.append({"url": url, "json": json})
        return self.jooble if isinstance(self.jooble, Resp) else Resp(datos={"totalCount": 1, "jobs": self.jooble or []})


def _jooble(i, titulo="Junior Java Developer", empresa="Acme", lugar="Madrid", **extra):
    return {"id": i, "title": f"<b>{titulo}</b>", "company": empresa, "location": lugar,
            "snippet": "Proyecto con&nbsp;<b>Java</b> y Spring Boot. Teletrabajo parcial.",
            "link": f"https://es.jooble.org/desc/{i}?ckey=java&pos=1", "updated": "2026-12-05T08:00:00.000",
            "salary": "", "source": "infojobs.net", "type": "Full-time", **extra}


def _adzuna(i, titulo="Junior Java Developer", empresa="Acme S.L."):
    return {"id": i, "title": titulo, "company": {"display_name": empresa},
            "location": {"display_name": "Madrid", "area": ["España", "Madrid", "Madrid"]},
            "latitude": 40.4, "longitude": -3.7, "redirect_url": f"https://www.adzuna.es/land/ad/{i}",
            "description": "Proyecto con Java y Spring Boot.", "created": "2026-12-01T10:00:00Z"}


@pytest.fixture
def base(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "jobbot.db")
    monkeypatch.setattr(storage, "OFFERS_HTML", tmp_path / "ofertas.html")
    monkeypatch.setattr(storage, "LOG_FILE", tmp_path / "registro.csv")
    monkeypatch.setattr(adzuna, "ADZUNA_APP_ID", "id")
    monkeypatch.setattr(adzuna, "ADZUNA_APP_KEY", "key")
    monkeypatch.setattr(jooble, "JOOBLE_CLAVES", {"es": "clave-es", "ie": "clave-ie"})
    return tmp_path


def test_normaliza_una_oferta_de_jooble():
    o = jooble.normalizar(_jooble(77, salary="30k - 40k EUR"), "es")
    assert (o["fuente"], o["id_externo"], o["puesto"], o["empresa"]) == ("jooble", "77", "Junior Java Developer", "Acme")
    assert o["url"] == "https://es.jooble.org/desc/77"  # sin parámetros de seguimiento: huella estable
    assert (o["ciudad"], o["pais"], o["lat"], o["modalidad"], o["remoto"]) == ("Madrid", "es", None, "hibrido", 0)
    assert o["descripcion"].startswith("Proyecto con Java") and o["descripcion"].endswith("Salario: 30k - 40k EUR")
    assert "salario_min" not in o  # el salario de Jooble es texto libre: no se inventan números


def test_buscar_en_jooble(base):
    s = Sesion(jooble=[_jooble(1)])
    [o] = jooble.buscar("java", "ES", "Madrid", 30, sesion=s)
    assert o["puesto"] == "Junior Java Developer"
    [post] = s.posts
    assert post["url"] == "https://es.jooble.org/api/clave-es"  # cada clave, en la web de su país (D60)
    assert post["json"] == {"keywords": "java", "location": "Madrid", "page": 1, "ResultOnPage": 50, "radius": "40"}
    jooble.buscar("java", "ie", sesion=s)
    assert s.posts[-1]["json"]["location"] == "Ireland" and "radius" not in s.posts[-1]["json"]  # sin ciudad, el país
    assert s.posts[-1]["url"] == "https://ie.jooble.org/api/clave-ie"


@pytest.mark.parametrize("resp, error", [(Resp(403), "rechaza la clave"), (Resp(429), "Límite diario"),
                                         (Resp(500), "respondió 500")])
def test_errores_de_jooble(base, resp, error):
    with pytest.raises(jooble.JoobleError, match=error):
        jooble.buscar("java", "es", sesion=Sesion(jooble=resp))


def test_sin_clave_para_el_pais(base):
    with pytest.raises(FuenteError, match="No hay clave de Jooble para 'ch'"):
        jooble.buscar("java", "ch", sesion=Sesion())
    assert jooble.paises() == ["es", "ie"] and jooble.configurada("ES") and not jooble.configurada("ch")


def test_identidad_entre_fuentes():
    a = identidad({"empresa": "Acme Software S.L.", "puesto": "Desarrollador/a Java", "ciudad": "Madrid"})
    b = identidad({"empresa": "ACME software", "puesto": "Desarrollador/a  Java", "ubicacion": "Madrid"})
    assert a == b
    assert a != identidad({"empresa": "Acme Software", "puesto": "Desarrollador/a Java", "ciudad": "Getafe"})
    assert identidad({"empresa": "", "puesto": "Dev"}) is None  # sin empresa no se compara


def test_dos_fuentes_sin_repetir_la_misma_oferta(base):
    i = busquedas.crear({"nombre": "Java", "palabras": "java", "pais": "es", "fuentes": ["jooble", "adzuna"]})
    s = Sesion(adzuna=[_adzuna(1)], jooble=[_jooble(9), _jooble(10, "Backend Python", empresa="Beta")])
    res = radar.ejecutar_busqueda(i, sesion=s)
    assert (res["encontradas"], res["nuevas"], res["repetidas"]) == (3, 2, 1)
    filas, _ = storage.consultar()
    # Adzuna se consulta primero (descripción entera y coordenadas): la de Jooble repetida se descarta
    assert {(o["puesto"], o["fuente"]) for o in filas} == {("Junior Java Developer", "adzuna"),
                                                            ("Backend Python", "jooble")}
    # otra ejecución: lo de las dos fuentes ya está visto
    assert radar.ejecutar_busqueda(i, sesion=s)["nuevas"] == 0


def test_una_fuente_que_falla_no_para_la_otra(base):
    # Irlanda: Adzuna no la cubre, Jooble sí
    i = busquedas.crear({"nombre": "Dublín", "palabras": "java", "pais": "ie", "fuentes": ["adzuna", "jooble"]})
    res = radar.ejecutar_busqueda(i, sesion=Sesion(jooble=[_jooble(1, lugar="Dublin")]))
    assert res["nuevas"] == 1 and "Adzuna" in res["errores"][0] and "no cubre" in res["errores"][0]
    [o], _ = storage.consultar()
    assert (o["ciudad"], o["pais"], o["fuente"]) == ("Dublin", "ie", "jooble")


def test_si_fallan_todas_es_un_error(base):
    i = busquedas.crear({"nombre": "Java", "palabras": "java", "pais": "es", "fuentes": ["adzuna", "jooble"]})
    with pytest.raises(FuenteError, match="Adzuna.*Jooble"):
        radar.ejecutar_busqueda(i, sesion=Sesion(adzuna=Resp(500), jooble=Resp(500)))


def test_api_busqueda_con_jooble(base):
    from fastapi.testclient import TestClient

    from jobbot.web import app as web

    with TestClient(web.app) as c:
        assert c.get("/api/config").json()["paises_jooble"] == ["es", "ie"]
        r = c.post("/api/busquedas", json={"nombre": "Dublín", "palabras": "java", "pais": "ie", "fuentes": ["jooble"]})
        assert r.status_code == 201, r.text
        assert r.json()["fuentes"] == ["jooble"]
        assert c.post("/api/busquedas", json={"nombre": "x", "palabras": "java", "pais": "jp"}).status_code == 422
        assert c.post("/api/busquedas", json={"nombre": "x", "palabras": "java", "fuentes": []}).status_code == 422

"""Lista de ofertas con filtros (D54): ubicación, encaje, texto, orden, paginación y contadores de ubicación."""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from jobbot.infra import db, storage
from jobbot.web import app as web


@pytest.fixture
def cliente(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "jobbot.db")
    monkeypatch.setattr(storage, "OFFERS_HTML", tmp_path / "ofertas.html")
    monkeypatch.setattr(storage, "LOG_FILE", tmp_path / "registro.csv")
    with TestClient(web.app) as c:
        yield c


def _oferta(puesto, ubicacion="", encaje=None, puntuacion=None, estado="nueva", **extra):
    storage.record_offer(estado, {"empresa": f"Empresa {puesto}", "puesto": puesto, "url": "", "ubicacion": ubicacion,
                                  "encaje_rapido": encaje, "puntuacion": puntuacion, **extra})


@pytest.fixture
def ofertas(cliente):
    _oferta("Java Madrid", "Madrid, Comunidad de Madrid", encaje=80, publicada="2026-12-05T10:00:00Z")
    _oferta("Python Madrid", "Madrid (Híbrido)", encaje=55, publicada="2026-12-06T10:00:00Z")
    _oferta("Go Getafe", "Getafe, España", encaje=30)
    _oferta("Kotlin Remoto", "Remoto", encaje=75, descripcion="Equipo distribuido")
    _oferta("Sin sitio", "", encaje=45, descripcion="Usamos Spring Boot")
    _oferta("Zurich", "Zürich, Switzerland", encaje=10, puntuacion=90)  # el modelo manda sobre el encaje rápido
    _oferta("Descartada", "Madrid", encaje=99, estado="descartada")
    return cliente


def _puestos(cliente, **params):
    r = cliente.get("/api/ofertas", params={"activas": True, **params})
    assert r.status_code == 200, r.text
    return {o["puesto"] for o in r.json()["elementos"]}


def test_ubicacion_normalizada_al_guardar(ofertas):
    [o] = ofertas.get("/api/ofertas", params={"q": "Python"}).json()["elementos"]
    assert (o["ciudad"], o["pais"], o["modalidad"], o["remoto"]) == ("Madrid", "es", "hibrido", False)
    [z] = ofertas.get("/api/ofertas", params={"q": "Zurich"}).json()["elementos"]
    assert (z["ciudad"], z["pais"]) == ("Zürich", "ch")


def test_varias_ciudades_y_remoto(ofertas):
    assert _puestos(ofertas, ciudad=["Madrid", "Getafe"]) == {"Java Madrid", "Python Madrid", "Go Getafe"}
    assert _puestos(ofertas, ciudad="madrid") == {"Java Madrid", "Python Madrid"}  # sin distinguir mayúsculas
    assert _puestos(ofertas, ciudad="Madrid", remoto=True) == {"Java Madrid", "Python Madrid", "Kotlin Remoto"}
    assert _puestos(ofertas, remoto=True) == {"Kotlin Remoto"}
    assert "Kotlin Remoto" not in _puestos(ofertas, remoto=False)
    assert _puestos(ofertas, sin_ubicacion=True) == {"Sin sitio"}
    assert _puestos(ofertas, hibrido=True) == {"Python Madrid"}
    assert _puestos(ofertas, ciudad="Madrid", hibrido=True, remoto=True) == {"Python Madrid", "Kotlin Remoto"}
    assert _puestos(ofertas, pais="ch") == {"Zurich"}


def test_encaje_por_niveles_con_la_puntuacion_del_modelo_primero(ofertas):
    assert _puestos(ofertas, encaje=["alto"]) == {"Java Madrid", "Kotlin Remoto", "Zurich"}
    assert _puestos(ofertas, encaje=["alto", "medio"]) == {"Java Madrid", "Kotlin Remoto", "Zurich", "Python Madrid",
                                                         "Sin sitio"}
    assert _puestos(ofertas, encaje="bajo") == {"Go Getafe"}
    assert ofertas.get("/api/ofertas", params={"encaje": "altisimo"}).status_code == 422


def test_texto_busca_tambien_en_la_descripcion(ofertas):
    assert _puestos(ofertas, q="spring") == {"Sin sitio"}
    assert _puestos(ofertas, q="spring", ciudad="Madrid") == set()


def test_filtros_combinados(ofertas):
    assert _puestos(ofertas, ciudad=["Madrid", "Getafe"], encaje="alto", q="java") == {"Java Madrid"}


def test_orden_y_paginacion(ofertas):
    por_encaje = ofertas.get("/api/ofertas", params={"activas": True, "orden": "encaje"}).json()
    assert [o["puesto"] for o in por_encaje["elementos"]][:3] == ["Zurich", "Java Madrid", "Kotlin Remoto"]
    recientes = ofertas.get("/api/ofertas", params={"q": "Madrid", "activas": True, "orden": "fecha"}).json()
    assert [o["puesto"] for o in recientes["elementos"]] == ["Python Madrid", "Java Madrid"]  # por `publicada`
    p1 = ofertas.get("/api/ofertas", params={"activas": True, "orden": "encaje", "limite": 2}).json()
    p2 = ofertas.get("/api/ofertas", params={"activas": True, "orden": "encaje", "limite": 2,
                                             "desplazamiento": 2}).json()
    assert p1["total"] == p2["total"] == 6
    assert not {o["id"] for o in p1["elementos"]} & {o["id"] for o in p2["elementos"]}


def test_ubicaciones_cuentan_lo_mismo_que_la_lista(ofertas):
    u = ofertas.get("/api/ofertas/ubicaciones", params={"activas": True, "ciudad": "Getafe"}).json()
    assert u["total"] == 6  # los filtros de ubicación no cuentan para los botones
    assert u["ciudades"][0] == {"ciudad": "Madrid", "pais": "es", "n": 2}
    for c in u["ciudades"]:
        assert len(_puestos(ofertas, ciudad=c["ciudad"])) == c["n"], c
    for p in u["paises"]:
        assert len(_puestos(ofertas, pais=p["pais"])) == p["n"], p
    assert (u["remoto"], u["hibrido"], u["sin_ubicacion"]) == (1, 1, 1)
    assert len(_puestos(ofertas, remoto=True)) == u["remoto"]
    assert len(_puestos(ofertas, sin_ubicacion=True)) == u["sin_ubicacion"]
    # con otros filtros, los números cambian igual que la lista
    alto = ofertas.get("/api/ofertas/ubicaciones", params={"activas": True, "encaje": "alto"}).json()
    assert {c["ciudad"]: c["n"] for c in alto["ciudades"]} == {"Madrid": 1, "Zürich": 1}


def test_migracion_rellena_la_ubicacion_de_las_ofertas_anteriores(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "jobbot.db")
    con = sqlite3.connect(tmp_path / "jobbot.db", isolation_level=None)
    for n, paso in enumerate(db.MIGRACIONES[:3], start=1):
        for s in filter(str.strip, paso.split(";")):
            con.execute(s)
        con.execute(f"PRAGMA user_version={n}")
    con.execute("INSERT INTO ofertas (huella, fecha, estado, ubicacion, puesto) VALUES "
                "('a', '2026-12-01', 'apta', 'Madrid (Híbrido)', 'Backend'), "
                "('b', '2026-12-01', 'apta', 'Remote', 'Java'), "
                "('c', '2026-12-01', 'apta', '', 'Sin datos')")
    con.execute("INSERT INTO ofertas (huella, fecha, estado, ubicacion, ciudad, pais, remoto) VALUES "
                "('d', '2026-12-01', 'nueva', 'Chamartín, Madrid', 'Madrid', 'es', 1)")
    con.close()

    filas = {o["huella"]: o for o in storage.ofertas()}
    assert (filas["a"]["ciudad"], filas["a"]["pais"], filas["a"]["modalidad"]) == ("Madrid", "es", "hibrido")
    assert (filas["b"]["ciudad"], filas["b"]["modalidad"], filas["b"]["remoto"]) == (None, "remoto", 1)
    assert (filas["c"]["ciudad"], filas["c"]["modalidad"], filas["c"]["remoto"]) == (None, None, None)
    assert (filas["d"]["ciudad"], filas["d"]["modalidad"]) == ("Madrid", "remoto")  # lo de la fuente se respeta
    assert list((tmp_path / "copias").glob("jobbot_v3_*.db"))  # copia antes de cambiar el esquema


def test_puntos_del_mapa_con_filtros_y_bbox(cliente):
    _oferta("Java Madrid", "Madrid", encaje=80, lat=40.42, lon=-3.70)
    _oferta("Go Getafe", "Getafe", encaje=30, lat=40.30, lon=-3.73)
    _oferta("Java Zurich", "Zürich", encaje=55, lat=47.37, lon=8.54)
    _oferta("Sin posición", "Toledo", encaje=90)
    r = cliente.get("/api/ofertas/puntos", params={"activas": True})
    assert r.status_code == 200, r.text
    datos = r.json()
    assert (datos["total"], datos["truncado"]) == (3, False)
    assert [(p["titulo"], p["nivel"]) for p in datos["puntos"]] == [
        ("Java Madrid · Empresa Java Madrid", "alto"), ("Java Zurich · Empresa Java Zurich", "medio"),
        ("Go Getafe · Empresa Go Getafe", "bajo")]  # de mejor a peor encaje
    assert set(datos["puntos"][0]) == {"id", "lat", "lon", "encaje", "nivel", "titulo"}  # nada más que lo justo
    espana = cliente.get("/api/ofertas/puntos", params={"bbox": "-10,35,5,44", "q": "Java"}).json()
    assert [p["titulo"].split(" ·")[0] for p in espana["puntos"]] == ["Java Madrid"]
    assert cliente.get("/api/ofertas/puntos", params={"bbox": "1,2,3"}).status_code == 400


def test_puntos_con_tope(cliente, monkeypatch):
    monkeypatch.setattr(web, "TOPE_PUNTOS", 2)
    for i in range(3):
        _oferta(f"Dev {i}", "Madrid", encaje=50 + i, lat=40.4, lon=-3.7)
    datos = cliente.get("/api/ofertas/puntos").json()
    assert (datos["total"], datos["truncado"], len(datos["puntos"])) == (3, True, 2)
    assert [p["encaje"] for p in datos["puntos"]] == [52, 51]  # se quedan las de mejor encaje

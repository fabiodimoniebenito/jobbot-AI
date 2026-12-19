"""Radar: búsquedas, Adzuna simulado, encaje rápido, mapa y análisis con el modelo simulado."""
import pytest

from jobbot.infra import busquedas, db, geo, storage
from jobbot.infra.fuentes import adzuna
from jobbot.services import pipeline, radar


def _r(i, titulo, empresa="Acme", lat=40.4, lon=-3.7, desc="Proyecto con Java y Spring Boot."):
    return {"id": i, "title": titulo, "company": {"display_name": empresa},
            "location": {"display_name": "Madrid", "area": ["España", "Madrid", "Madrid"]},
            "latitude": lat, "longitude": lon, "redirect_url": f"https://www.adzuna.es/land/ad/{i}?x={i}",
            "description": desc, "created": "2026-12-01T10:00:00Z"}


class Sesion:
    def __init__(self, resultados):
        self.resultados = resultados

    def get(self, url, params=None, headers=None, timeout=None):
        datos = {"results": self.resultados}
        return type("R", (), {"status_code": 200, "json": lambda s: datos})()


@pytest.fixture
def base(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "jobbot.db")
    monkeypatch.setattr(storage, "OFFERS_HTML", tmp_path / "ofertas.html")
    monkeypatch.setattr(storage, "LOG_FILE", tmp_path / "registro.csv")
    monkeypatch.setenv("ADZUNA_APP_ID", "id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key")
    monkeypatch.setattr(geo, "_INTERVALO", 0)
    return tmp_path


def test_crud_busquedas(base):
    i = busquedas.crear({"nombre": "Java Madrid", "palabras": "java junior", "pais": "es", "lugar": "Madrid",
                         "radio_km": 30})
    b = busquedas.obtener(i)
    assert b["fuentes"] == ["adzuna"] and b["activa"] and not b["remoto"]
    assert busquedas.actualizar(i, {"activa": False})["activa"] is False
    assert busquedas.listar(solo_activas=True) == []
    busquedas.borrar(i)
    with pytest.raises(db.NoEncontrado):
        busquedas.obtener(i)


def test_ejecutar_busqueda_guarda_nuevas_y_no_repite(base):
    i = busquedas.crear({"nombre": "Java", "palabras": "java", "pais": "es"})
    sesion = Sesion([_r(1, "Junior Java Developer"), _r(2, "Senior Java Engineer"), _r(3, "Camarero/a"),
                     _r(1, "Junior Java Developer")])
    res = radar.ejecutar_busqueda(i, sesion=sesion)
    assert (res["nuevas"], res["descartadas"], res["repetidas"]) == (1, 2, 1)
    [nueva], total = storage.consultar(estado=radar.NUEVA)
    assert total == 1 and nueva["fuente"] == "adzuna" and nueva["busqueda_id"] == i
    assert nueva["encaje_rapido"] > 50 and nueva["motivo"].startswith("Encaje rápido") and nueva["analizada"] == 0
    assert "Java" in nueva["encaje_competencias"]  # lo que la tarjeta enseña como "competencias que tienes" (D54)
    assert (nueva["ciudad"], nueva["pais"]) == ("Madrid", "es")
    assert busquedas.obtener(i)["ultima_ejecucion"]

    otra = radar.ejecutar_busqueda(i, sesion=sesion)  # la misma respuesta otra vez: nada nuevo
    assert otra["nuevas"] == 0 and otra["repetidas"] == 4
    assert not (base / "registro.csv").exists()  # el radar no llena el historial de eventos


def test_busqueda_solo_remoto(base):
    i = busquedas.crear({"nombre": "Remoto", "palabras": "java", "pais": "es", "remoto": True})
    radar.ejecutar_busqueda(i, sesion=Sesion([_r(1, "Java Dev", desc="100% remote"), _r(2, "Java Dev 2")]))
    filas, total = storage.consultar()
    assert total == 1 and filas[0]["remoto"] == 1


def test_consultar_filtra_por_mapa_y_texto(base):
    i = busquedas.crear({"nombre": "Java", "palabras": "java", "pais": "es"})
    radar.ejecutar_busqueda(i, sesion=Sesion([_r(1, "Java Madrid"), _r(2, "Java Zurich", "Beta", 47.37, 8.54)]))
    madrid = (-4.0, 40.0, -3.0, 41.0)
    filas, total = storage.consultar(bbox=madrid)
    assert total == 1 and filas[0]["puesto"] == "Java Madrid"
    assert storage.consultar(q="beta")[1] == 1
    zonas = storage.resumen_por_ciudad()
    assert {z["zona"] for z in zonas} == {"Madrid"} and zonas[0]["ofertas"] == 2  # mismas coordenadas de ciudad


def test_ubicar_ofertas_sin_coordenadas(base):
    storage.record_offer("apta", {"empresa": "Gamma", "puesto": "Dev", "url": "", "ubicacion": "Zúrich, Suiza",
                                  "pais": "ch"})
    storage.record_offer("apta", {"empresa": "Delta", "puesto": "Dev", "url": "", "ubicacion": "Remoto", "remoto": 1})
    sesion = type("S", (), {"get": lambda s, *a, **k: type("R", (), {"status_code": 200,
                                                                         "json": lambda r: [{"lat": "47.37", "lon": "8.54"}]})()})()
    assert radar.ubicar(sesion=sesion) == {"revisadas": 1, "ubicadas": 1}
    filas, _ = storage.consultar(q="Gamma")
    assert (filas[0]["lat"], filas[0]["lon"]) == (47.37, 8.54)


def test_error_de_una_busqueda_no_para_las_demas(base, monkeypatch):
    busquedas.crear({"nombre": "Irlanda", "palabras": "java", "pais": "ie"})
    busquedas.crear({"nombre": "Madrid", "palabras": "java", "pais": "es"})
    res = radar.ejecutar_activas(sesion=Sesion([_r(1, "Java Developer")]))
    assert "no cubre" in res[0]["error"] and res[1]["nuevas"] == 1


def test_analizar_conserva_la_oferta_y_clasifica(base, monkeypatch):
    i = busquedas.crear({"nombre": "Java", "palabras": "java", "pais": "es"})
    radar.ejecutar_busqueda(i, sesion=Sesion([_r(1, "Junior Java Developer")]))
    [x], _ = storage.consultar(estado=radar.NUEVA)
    monkeypatch.setattr(pipeline, "fetch_page", lambda url: "")
    monkeypatch.setenv("MIN_SCORE", "50")
    monkeypatch.setattr(pipeline, "claude_json", lambda *a, **k: {"ofertas": [
        {"empresa": "Otra", "puesto": "Dev", "url": "https://mal", "puntuacion": 72, "motivo": "encaja"}]})
    o = pipeline.analizar(x["huella"][:8])
    assert o["estado"] == pipeline.SIN_DESCRIPCION  # el resumen de Adzuna es corto
    assert (o["empresa"], o["url"], o["lat"], o["fuente"]) == ("Acme", x["url"], 40.4, "adzuna")
    assert o["puntuacion"] == 72 and o["analizada"] == 1 and o["encaje_rapido"] == x["encaje_rapido"]
    assert len(storage.ofertas()) == 1


def test_activas_continua_si_falta_el_cv_de_una_busqueda(monkeypatch):
    monkeypatch.setattr(radar.busquedas, "listar", lambda **kw: [{"id": 1, "nombre": "Sin CV"},
                                                               {"id": 2, "nombre": "Con CV"}])

    def ejecutar(id_, sesion=None):
        if id_ == 1:
            raise ValueError("No hay CV predeterminado")
        return {"busqueda": "Con CV", "nuevas": 1}

    monkeypatch.setattr(radar, "ejecutar_busqueda", ejecutar)
    mensajes = []
    assert radar.ejecutar_activas(lambda mensaje, **kw: mensajes.append(mensaje)) == [
        {"busqueda": "Sin CV", "error": "No hay CV predeterminado"}, {"busqueda": "Con CV", "nuevas": 1}]
    assert "Sin CV: No hay CV predeterminado" in mensajes

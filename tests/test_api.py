"""API con TestClient: base temporal, modelo y Adzuna simulados."""
import threading
import time

import pytest
from fastapi.testclient import TestClient

from jobbot.infra import db, geo, storage
from jobbot.infra.fuentes import adzuna
from jobbot.llm.prompts import es_puntuar
from jobbot.services import acciones, pipeline
from jobbot.web import app as web


@pytest.fixture
def cliente(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "jobbot.db")
    monkeypatch.setattr(storage, "OFFERS_HTML", tmp_path / "ofertas.html")
    monkeypatch.setattr(storage, "LOG_FILE", tmp_path / "registro.csv")
    monkeypatch.setattr(storage, "OUT_DIR", tmp_path / "salidas")
    monkeypatch.setattr(web, "OUT_DIR", tmp_path / "salidas")
    monkeypatch.setattr(pipeline, "OUT_DIR", tmp_path / "salidas")
    monkeypatch.setattr(pipeline, "render_cv", lambda pdf, *a, **k: pdf.write_bytes(b"%PDF-1.4 prueba"))
    monkeypatch.setattr(pipeline, "fetch_page", lambda url: "")
    monkeypatch.setenv("MIN_SCORE", "50")
    monkeypatch.setenv("ADZUNA_APP_ID", "id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key")
    monkeypatch.setattr(geo, "_INTERVALO", 0)
    with TestClient(web.app) as c:
        yield c


def _esperar(cliente, tarea_id):
    for _ in range(200):
        t = cliente.get(f"/api/tareas/{tarea_id}").json()
        if t["estado"] in ("hecha", "error"):
            return t
        time.sleep(0.02)
    raise AssertionError("la tarea no termina")


DESC = "Buscamos backend junior con Java y Spring Boot. " + "Requisito. " * 130


def test_salud_y_cvs(cliente):
    s = cliente.get("/api/salud").json()
    assert s["ofertas"] == 0 and s["adzuna_configurada"] is True
    [cv] = cliente.get("/api/cvs").json()
    assert cv["origen"] == "maestro" and cv["por_defecto"]


def test_busquedas_crud_y_validacion(cliente):
    r = cliente.post("/api/busquedas", json={"nombre": "Java Madrid", "palabras": "java junior", "lugar": "Madrid",
                                             "radio_km": 30})
    assert r.status_code == 201 and r.json()["pais"] == "es" and r.json()["fuentes"] == ["adzuna"]
    i = r.json()["id"]
    assert cliente.patch(f"/api/busquedas/{i}", json={"activa": False}).json()["activa"] is False
    assert cliente.post("/api/busquedas", json={"nombre": "X", "palabras": "y", "pais": "ie"}).status_code == 422
    assert cliente.post("/api/busquedas", json={"nombre": "X", "palabras": "y", "radio_km": 999}).status_code == 422
    assert cliente.delete(f"/api/busquedas/{i}").status_code == 204
    assert cliente.get(f"/api/busquedas/{i}").status_code == 404


def test_radar_de_punta_a_punta(cliente, monkeypatch):
    resultados = [{"id": 1, "title": "Junior Java Developer", "company": {"display_name": "Acme"},
                   "location": {"display_name": "Madrid", "area": ["España", "Madrid"]}, "latitude": 40.4,
                   "longitude": -3.7, "redirect_url": "https://www.adzuna.es/land/ad/1", "description": "Java."}]
    monkeypatch.setattr(adzuna.requests, "get",
                        lambda *a, **k: type("R", (), {"status_code": 200, "json": lambda s: {"results": resultados}})())
    i = cliente.post("/api/busquedas", json={"nombre": "Java", "palabras": "java"}).json()["id"]
    t = _esperar(cliente, cliente.post(f"/api/busquedas/{i}/ejecutar").json()["tarea_id"])
    assert t["estado"] == "hecha" and t["resultado"]["nuevas"] == 1 and t["progreso"] == 100

    pagina = cliente.get("/api/ofertas", params={"estado": "nueva", "bbox": "-4,40,-3,41"}).json()
    assert pagina["total"] == 1
    o = pagina["elementos"][0]
    assert o["fuente"] == "adzuna" and o["lat"] == 40.4 and o["tiene_borrador"] is False and len(o["id"]) == 8
    assert cliente.get("/api/ofertas", params={"bbox": "1,2,3"}).status_code == 400
    zonas = cliente.get("/api/radar/resumen").json()
    assert zonas["zonas"][0]["ofertas"] == 1 and zonas["remotas"] == 0


def test_anadir_preparar_editar_y_enviar(cliente, monkeypatch):
    enviados = []
    monkeypatch.setattr(acciones, "send_mail", lambda o: enviados.append(o))

    carta_puede = threading.Event()  # la carta espera a que el test vea el CV solo

    def modelo(system, user, **kw):
        if es_puntuar(system):
            return {"ofertas": [{"empresa": "Acme", "puesto": "Backend Junior", "url": "", "puntuacion": 80,
                                 "email_contacto": "rrhh@acme.test"}]}
        if system is pipeline.SYSTEM_CARTA:
            carta_puede.wait(5)
            return {"carta": "Carta del modelo", "idioma": "es"}
        return {"perfil_cierre": "Cierre.", "competencias_destacadas": [], "huecos": []}
    monkeypatch.setattr(pipeline, "claude_json", modelo)

    assert cliente.post("/api/ofertas", json={}).status_code == 422
    t = _esperar(cliente, cliente.post("/api/ofertas", json={"texto": DESC + " rrhh@acme.test"}).json()["tarea_id"])
    assert t["estado"] == "hecha", t
    [o] = cliente.get("/api/ofertas", params={"estado": "apta"}).json()["elementos"]
    assert o["fuente"] == "manual"

    # D68: la tarea de Preparar deja el CV listo (aún sin carta) y lanza la de la carta, que deja el borrador
    t = _esperar(cliente, cliente.post(f"/api/ofertas/{o['id']}/preparar").json()["tarea_id"])
    assert t["estado"] == "hecha", t
    d = cliente.get(f"/api/ofertas/{o['id']}").json()
    assert d["estado"] == "apta" and d["tiene_borrador"]
    assert cliente.get(f"/api/ofertas/{o['id']}/cv.pdf").status_code == 200  # el CV ya se puede ver
    carta_puede.set()
    assert _esperar(cliente, t["resultado"]["tarea_carta"])["estado"] == "hecha"
    d = cliente.get(f"/api/ofertas/{o['id']}").json()
    assert d["estado"] == "pendiente" and d["tiene_borrador"] and d["carta"] == "Carta del modelo"
    pdf = cliente.get(f"/api/ofertas/{o['id']}/cv.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    assert cliente.put(f"/api/ofertas/{o['id']}/carta", json={"texto": "Carta mía"}).json()["carta"] == "Carta mía"
    for cuerpo in ({}, {"confirmar": "true"}, {"confirmar": 1}, {"confirmar": False}):
        r = cliente.post(f"/api/ofertas/{o['id']}/enviar", json=cuerpo)
        assert r.status_code in (400, 422), cuerpo
    assert enviados == []
    r = cliente.post(f"/api/ofertas/{o['id']}/enviar", json={"confirmar": True})
    assert r.status_code == 200 and r.json()["estado"] == "enviada"
    assert [x["carta"] for x in enviados] == ["Carta mía"]


def test_errores(cliente):
    assert cliente.get("/api/ofertas/abcd1234").status_code == 404
    assert cliente.get("/api/ofertas/x").status_code == 400
    assert cliente.get("/api/tareas/999").status_code == 404
    storage.record_offer("apta", {"empresa": "A", "puesto": "B", "url": "", "pdf": "/etc/passwd"})
    o = cliente.get("/api/ofertas").json()["elementos"][0]
    assert cliente.get(f"/api/ofertas/{o['id']}/cv.pdf").status_code == 404  # fuera de data/salidas
    larga = "https://empleo.example/" + "x" * 2000  # D86: las URLs de entrada tienen tope
    assert cliente.post("/api/ofertas", json={"url": larga}).status_code == 422
    assert cliente.post("/api/adaptar-rapido", json={"texto_cv": "x" * 80, "url": larga}).status_code == 422


def test_tarea_gmail_sin_conexion_falla_sin_tumbar_el_servidor(cliente, monkeypatch):
    from jobbot.infra import gmail

    monkeypatch.setenv("GMAIL_USER", "x@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "abcdabcdabcdabcd")

    def sin_red(*a, **k):
        raise OSError("sin red")
    monkeypatch.setattr(gmail.imaplib, "IMAP4_SSL", sin_red)
    t = _esperar(cliente, cliente.post("/api/fuentes/gmail/scan").json()["tarea_id"])
    assert t["estado"] == "error" and "No pude conectar con Gmail" in t["error"]
    assert cliente.get("/api/salud").status_code == 200


def test_config_estados_y_filtros_de_mapa(cliente):
    assert cliente.get("/api/config").json()["mapa_teselas"].startswith("https://")
    storage.record_offer("nueva", {"empresa": "A", "puesto": "Java", "url": "", "lat": 40.4, "lon": -3.7})
    storage.record_offer("nueva", {"empresa": "B", "puesto": "Java", "url": "", "remoto": 1})
    storage.record_offer("apta", {"empresa": "C", "puesto": "Java", "url": ""})
    assert cliente.get("/api/ofertas/estados").json() == {"nueva": 2, "apta": 1}
    assert cliente.get("/api/ofertas", params={"remoto": True}).json()["total"] == 1
    assert cliente.get("/api/ofertas", params={"en_mapa": True}).json()["total"] == 1


def test_interfaz_sin_compilar_y_rutas_api_inexistentes(cliente, monkeypatch, tmp_path):
    monkeypatch.setattr(web, "ESTATICOS", tmp_path / "vacio")  # aunque se haya compilado la interfaz
    assert "npm run build" in cliente.get("/").json()["jobbot"]
    assert cliente.get("/api/no-existe").status_code == 404


def test_sirve_la_interfaz_compilada(cliente, monkeypatch, tmp_path):
    estaticos = tmp_path / "static"
    estaticos.mkdir()
    (estaticos / "index.html").write_text("<app-root></app-root>", encoding="utf-8")
    (estaticos / "main.js").write_text("console.log(1)", encoding="utf-8")
    monkeypatch.setattr(web, "ESTATICOS", estaticos)
    assert "app-root" in cliente.get("/").text
    assert "app-root" in cliente.get("/busquedas").text  # ruta de Angular
    assert cliente.get("/main.js").text == "console.log(1)"
    assert "app-root" in cliente.get("/../../etc/passwd").text  # nunca sale de static


def test_vista_activas_y_operation_ids(cliente):
    storage.record_offer("nueva", {"empresa": "A", "puesto": "Java", "url": ""})
    storage.record_offer("descartada", {"empresa": "B", "puesto": "Java", "url": ""})
    storage.record_offer("enviada a mano", {"empresa": "C", "puesto": "Java", "url": ""})
    assert cliente.get("/api/ofertas", params={"activas": True}).json()["total"] == 1
    ids = {op["operationId"] for ruta in cliente.get("/openapi.json").json()["paths"].values() for op in ruta.values()}
    assert {"listar_ofertas", "ver_oferta", "enviar"} <= ids


def test_para_enviar_y_completar_con_aviso(cliente, monkeypatch):
    """D69: `borrador=true` da las ofertas con CV preparado sin enviar ni descartar, sean del encaje que sean; completar
    una oferta que el modelo puntúa bajo deja el aviso en el resultado y no la descarta."""
    storage.record_offer("pendiente", {"empresa": "A", "puesto": "Lista", "url": "https://x.test/a",
                                       "pdf": "x.pdf", "puntuacion": 10})
    storage.record_offer("apta", {"empresa": "B", "puesto": "Sin carta aún", "url": "https://x.test/b", "pdf": "y.pdf"})
    storage.record_offer("enviada", {"empresa": "C", "puesto": "Enviada", "url": "https://x.test/c", "pdf": "z.pdf"})
    storage.record_offer("apta", {"empresa": "D", "puesto": "Sin CV", "url": "https://x.test/d"})
    storage.record_offer("falta descripción", {"empresa": "E", "puesto": "Backend", "url": "https://x.test/e"})
    r = cliente.get("/api/ofertas", params={"borrador": True}).json()
    assert sorted(o["puesto"] for o in r["elementos"]) == ["Lista", "Sin carta aún"]

    monkeypatch.setattr(pipeline, "claude_json", lambda system, user, **kw: {"ofertas": [
        {"empresa": "E", "puesto": "Backend", "url": "", "puntuacion": 25}]})
    [e] = [o for o in cliente.get("/api/ofertas").json()["elementos"] if o["empresa"] == "E"]
    t = _esperar(cliente, cliente.post(f"/api/ofertas/{e['id']}/descripcion", json={"texto": DESC}).json()["tarea_id"])
    assert t["estado"] == "hecha" and t["resultado"]["tarea_carta"] is None and "habría descartado" in t["resultado"]["aviso"]
    d = cliente.get(f"/api/ofertas/{e['id']}").json()
    assert d["estado"] == "apta"

    assert cliente.post(f"/api/ofertas/{e['id']}/estado", json={"accion": "descartar"}).json()["estado"] == "descartada por mí"
    assert cliente.post(f"/api/ofertas/{e['id']}/estado", json={"accion": "recuperar"}).json()["estado"] == "apta"


def test_no_se_prepara_dos_veces_a_la_vez(cliente, monkeypatch):
    """Dos preparaciones de la misma oferta a la vez mezclarían el CV de una con la carta de la otra: la segunda, 400
    hasta que acaba la carta de la primera."""
    seguir = threading.Event()

    def modelo(system, user, **kw):
        seguir.wait(5)
        return {"carta": "Carta", "idioma": "es"} if system is pipeline.SYSTEM_CARTA else {"perfil_cierre": "Cierre."}

    monkeypatch.setattr(pipeline, "claude_json", modelo)
    monkeypatch.setattr(pipeline, "render_cv", lambda pdf, *a, **k: pdf.write_bytes(b"%PDF"))
    storage.record_offer("apta", {"empresa": "Acme", "puesto": "Backend", "url": "https://x.test/a", "info": "alta",
                                  "descripcion": DESC})
    [o] = cliente.get("/api/ofertas").json()["elementos"]
    t1 = cliente.post(f"/api/ofertas/{o['id']}/preparar").json()["tarea_id"]
    for _ in range(100):  # hasta que la primera ha reservado la oferta
        if pipeline.preparando(o["huella"]):
            break
        time.sleep(0.01)
    assert cliente.post(f"/api/ofertas/{o['id']}/preparar").status_code == 400
    seguir.set()
    t = _esperar(cliente, t1)
    assert _esperar(cliente, t["resultado"]["tarea_carta"])["estado"] == "hecha"
    assert not pipeline.preparando(o["huella"])
    r = cliente.post(f"/api/ofertas/{o['id']}/preparar")
    assert r.status_code == 202
    # se espera hasta la carta: si no, la tarea seguiría tras el test con la oferta reservada
    assert _esperar(cliente, _esperar(cliente, r.json()["tarea_id"])["resultado"]["tarea_carta"])["estado"] == "hecha"


def test_preparar_una_oferta_cerrada(cliente, monkeypatch):
    """D71: la tarea termina sin preparar nada y dice por qué; con `forzar` sí prepara."""
    from jobbot.infra import disponibilidad

    llamadas = []
    monkeypatch.setattr(disponibilidad, "comprobar", lambda url: ("cerrada", "La página de la oferta ya no existe (código 410)."))
    monkeypatch.setattr(pipeline, "claude_json", lambda system, user, **kw: llamadas.append(system) or (
        {"carta": "Carta", "idioma": "es"} if system is pipeline.SYSTEM_CARTA else {"perfil_cierre": "Cierre."}))
    monkeypatch.setattr(pipeline, "render_cv", lambda pdf, *a, **k: pdf.write_bytes(b"%PDF"))
    storage.record_offer("apta", {"empresa": "Acme", "puesto": "Backend", "url": "https://x.test/a", "info": "alta",
                                  "descripcion": DESC})
    [o] = cliente.get("/api/ofertas").json()["elementos"]

    t = _esperar(cliente, cliente.post(f"/api/ofertas/{o['id']}/preparar").json()["tarea_id"])
    assert t["estado"] == "hecha" and "410" in t["resultado"]["cerrada"] and t["resultado"]["tarea_carta"] is None
    d = cliente.get(f"/api/ofertas/{o['id']}").json()
    assert d["estado"] == "apta" and not d["tiene_borrador"] and llamadas == []
    assert not pipeline.preparando(o["huella"])  # no queda reservada

    t = _esperar(cliente, cliente.post(f"/api/ofertas/{o['id']}/preparar", json={"forzar": True}).json()["tarea_id"])
    assert t["resultado"]["cerrada"] is None
    assert _esperar(cliente, t["resultado"]["tarea_carta"])["estado"] == "hecha"
    assert cliente.get(f"/api/ofertas/{o['id']}").json()["estado"] == "pendiente"

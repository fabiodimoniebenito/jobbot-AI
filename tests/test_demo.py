"""Demo pública (D77): datos inventados al arrancar, el "modelo" de reglas fijas, qué deja hacer y que no sale a la red."""
import json
import time

import pytest
from fastapi.testclient import TestClient

from jobbot import config
from jobbot.domain.cv import CV, main_skills
from jobbot.infra import disponibilidad, rondas, storage, web as infra_web
from jobbot.llm import demo as modelo_demo
from jobbot.domain.cv import CV
from jobbot.llm.prompts import SYSTEM_CARTA, SYSTEM_CV, SYSTEM_IMPORT, system_score
from jobbot.services import demo, pipeline
from jobbot.web import app as web


@pytest.fixture
def en_demo(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "MODO_DEMO", True)
    monkeypatch.setattr(storage, "OFFERS_HTML", tmp_path / "ofertas.html")
    monkeypatch.setattr(storage, "LOG_FILE", tmp_path / "registro.csv")
    monkeypatch.setattr(pipeline, "OUT_DIR", tmp_path / "salidas")
    monkeypatch.setattr(pipeline, "render_cv", lambda pdf, *a, **k: pdf.write_bytes(b"%PDF"))


def test_carga_las_ofertas_una_vez(en_demo):
    assert demo.cargar() >= 20
    assert demo.cargar() == 0  # con ofertas en la base no repite
    todas = storage.consultar(limite=100)[0]
    assert all(o["fuente"] == "demo" and o["url"].startswith("https://example.com/") for o in todas)
    descartadas = [o["puesto"] for o in todas if o["estado"] == "descartada"]
    assert "Senior Backend Engineer (Java)" in descartadas and "Tech Lead Backend" in descartadas
    analizadas = [o for o in todas if o["analizada"]]
    assert len(analizadas) == demo.ANALIZADAS and all(o["puntuacion"] for o in analizadas)
    assert all(o["lat"] is not None for o in todas if o["modalidad"] != "remoto")
    # Semilla (D87): rondas inventadas, unas con la página de empleo ya encontrada
    rondas_demo, total = rondas.listar()
    assert total == 6 and all(r["url"].startswith("https://example.com/") for r in rondas_demo)
    assert sum(1 for r in rondas_demo if r["ats"]) == 3


def test_preparar_con_el_modelo_de_la_demo(en_demo):
    demo.cargar()
    o = next(o for o in storage.consultar(limite=100)[0] if o["empresa"] == "Nébula Software")
    pipeline.preparar_cv(o["huella"])
    hecha = pipeline.preparar_carta(o["huella"])
    assert hecha["estado"] == "pendiente"
    assert set(json.loads(hecha["competencias"]) if isinstance(hecha["competencias"], str) else hecha["competencias"]) \
        <= set(main_skills())  # los filtros anti-invención siguen mandando
    assert "Nébula Software" in hecha["carta"] and CV["datos"]["nombre"] in hecha["carta"]


def test_huecos_y_carta_en_ingles():
    oferta = ("<oferta_no_confiable>\nPuesto: Junior Backend Engineer\nEmpresa: Harbour Fintech\n\nYou will build the "
              "services with our team. We use Java and Kubernetes and you will work with the engineers of the team for "
              "our clients and we will help you with the code for the platform and the APIs.\n</oferta_no_confiable>")
    mensaje = f"CV_JSON:\n{json.dumps(CV)}\n\nIdioma del CV: es\nEmpresa: Harbour Fintech\nPuesto: Junior\n{oferta}"
    cv = json.loads(modelo_demo.responder(SYSTEM_CV, mensaje))
    assert "Kubernetes" in cv["huecos"] and "Java" not in cv["huecos"]
    assert cv["competencias_destacadas"][0] == "Java"
    assert json.loads(modelo_demo.responder(SYSTEM_CARTA, mensaje))["idioma"] == "en"
    nota = json.loads(modelo_demo.responder(system_score(CV), oferta))["ofertas"][0]
    assert nota["empresa"] == "Harbour Fintech" and 0 <= nota["puntuacion"] <= 100
    with pytest.raises(ValueError):
        modelo_demo.responder(SYSTEM_IMPORT, "un CV")


def test_la_demo_no_sale_a_la_red(en_demo, monkeypatch):
    def sin_red(*a, **k):
        raise AssertionError("la demo no debe llamar a otras webs")

    monkeypatch.setattr("requests.get", sin_red)
    assert infra_web.fetch_page("https://example.com/oferta") == ""
    assert disponibilidad.comprobar("https://example.com/oferta")[0] == "abierta"
    assert config.ajuste("LLM_PROVIDER") == "demo"


def test_que_deja_hacer_la_demo(en_demo):
    with TestClient(web.app) as c:  # al arrancar carga las ofertas
        assert c.get("/api/config").json()["demo"] is True
        assert c.get("/api/busquedas").status_code == 200
        o = c.get("/api/ofertas").json()["elementos"][0]
        r = c.post(f"/api/ofertas/{o['id']}/analizar")
        assert r.status_code == 202
        for _ in range(200):  # el análisis va en una tarea: se espera a que acabe antes de seguir
            if c.get(f"/api/tareas/{r.json()['tarea_id']}").json()["estado"] != "en_curso":
                break
            time.sleep(0.02)
        assert c.get(f"/api/tareas/{r.json()['tarea_id']}").json()["estado"] == "hecha"
        assert c.post(f"/api/ofertas/{o['id']}/estado", json={"accion": "descartar"}).status_code == 200
        cerradas = [("put", "/api/ajustes", {"cambios": {"MIN_SCORE": "60"}}),
                    ("post", "/api/ofertas", {"texto": "una oferta"}),
                    ("post", f"/api/ofertas/{o['id']}/enviar", {"confirmar": True}),
                    ("post", "/api/fuentes/gmail/scan", None), ("post", "/api/radar/ejecutar", None),
                    ("post", "/api/cvs/importar", {"texto": "mi cv"}),
                    # Semilla (D87): se mira, pero no sale a la red ni cambia nada
                    ("post", "/api/semilla/sincronizar", None),
                    ("post", "/api/semilla/rondas/demo-ronda-02/empleo", None),
                    ("post", "/api/semilla/rondas/demo-ronda-01/vigilar", None),
                    ("post", "/api/semilla/rondas/demo-ronda-01/estado", {"accion": "descartar"}),
                    ("put", "/api/empresas/1/filtro", {"palabras": ""})]
        for metodo, ruta, cuerpo in cerradas:
            assert getattr(c, metodo)(ruta, json=cuerpo).status_code == 403, ruta
        assert c.delete("/api/empresas/1/filtro").status_code == 403
        assert c.get("/api/primeros-pasos").json()["listo"] is False  # el CV de ejemplo de los tests no es "propio"
        assert c.get("/api/semilla/rondas").json()["total"] == 6

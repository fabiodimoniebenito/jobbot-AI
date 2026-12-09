"""Adaptación rápida (D51): CV + oferta -> carta y PDF sin guardar la oferta ni el CV. Modelo simulado."""
import copy
import json

import pytest

from jobbot.infra import cvs, storage
from jobbot.services import cvs as servicio_cvs
from jobbot.services import pipeline, rapido
from tests.test_api import DESC, _esperar, cliente  # noqa: F401  (fixture)
from tests.test_cvs import BRUTO, TEXTO_CV


@pytest.fixture
def modelo(monkeypatch, tmp_path):
    monkeypatch.setattr(rapido, "CARPETA", tmp_path / "salidas" / "rapido")
    monkeypatch.setattr(servicio_cvs, "claude_json", lambda *a, **k: copy.deepcopy(BRUTO))
    prompts = []
    monkeypatch.setattr(pipeline, "claude_json", lambda system, user, **k: (prompts.append(user), {
        "carta": "Carta de prueba.", "idioma": "es", "competencias_destacadas": ["Python", "Java"],
        "huecos": ["Kubernetes"], "avisos": ["aviso del modelo"]})[1])
    return prompts


def _resultado(cliente, cuerpo):
    r = cliente.post("/api/adaptar-rapido", json=cuerpo)
    assert r.status_code == 202, r.json()
    t = _esperar(cliente, r.json()["tarea_id"])
    assert t["estado"] == "hecha", t
    r = t["resultado"] if isinstance(t["resultado"], dict) else json.loads(t["resultado"])
    assert r["carta"] == ""  # D68: primero el CV; la carta, en su propia tarea
    c = _esperar(cliente, r["tarea_carta"])
    assert c["estado"] == "hecha", c
    return {**r, "carta": c["resultado"]["carta"]}


def test_con_cv_pegado_no_guarda_nada(cliente, modelo):
    antes = cliente.get("/api/cvs").json()
    r = _resultado(cliente, {"texto_cv": TEXTO_CV, "oferta": DESC, "empresa": "Acme", "puesto": "Backend"})
    assert r["carta"] == "Carta de prueba." and r["huecos"] == ["Kubernetes"]
    assert r["cv_revisado"] is False
    assert r["competencias"] == ["Python"]  # "Java" no está en el CV pegado
    assert any("COBOL" in a for a in r["avisos"]) and "aviso del modelo" in r["avisos"]
    assert "Ana Pérez" in modelo[0] and "Idioma del CV: es" in modelo[0]
    # ni la oferta ni el CV entran en la base
    assert cliente.get("/api/cvs").json() == antes and storage.consultar(limite=1)[1] == 0
    pdf = cliente.get(f"/api/adaptar-rapido/{r['id']}/cv.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


def test_con_cv_confirmado_usa_su_idioma(cliente, modelo):
    cv_id = cvs.crear("CV inglés", copy.deepcopy(servicio_cvs.normalizar(BRUTO, TEXTO_CV)[0]), "en")
    assert cliente.post("/api/adaptar-rapido", json={"cv_id": cv_id, "oferta": DESC}).status_code == 400  # sin confirmar
    cvs.confirmar(cv_id)
    r = _resultado(cliente, {"cv_id": cv_id, "oferta": DESC})
    assert r["cv_revisado"] is True and not any("COBOL" in a for a in r["avisos"])
    assert "Idioma del CV: en" in modelo[0] and "Empresa: (ver la oferta)" in modelo[0]


@pytest.mark.parametrize("cuerpo", [
    {"oferta": DESC},  # sin CV
    {"cv_id": 1, "texto_cv": TEXTO_CV, "oferta": DESC},  # los dos CV
    {"cv_id": 1},  # sin oferta
    {"cv_id": 1, "oferta": DESC, "url": "https://x.test"},  # oferta y URL
    {"cv_id": 1, "url": "ftp://x.test"},
])
def test_validacion(cliente, cuerpo):
    assert cliente.post("/api/adaptar-rapido", json=cuerpo).status_code == 422


def test_oferta_demasiado_corta_falla_la_tarea(cliente, modelo):
    r = cliente.post("/api/adaptar-rapido", json={"cv_id": cvs.maestro_id(), "oferta": "corta"})
    t = _esperar(cliente, r.json()["tarea_id"])
    assert t["estado"] == "error" and "oferta" in t["error"] and modelo == []


@pytest.mark.parametrize("ident", ["..%2F..%2Fjobbot", "..%5C..%5Cjobbot", "x", "20261203-101010_acme_zzzzzzzz", "20261203-101010_acme_0123abcd"])
def test_pdf_solo_ids_validos_y_existentes(cliente, modelo, ident):
    assert cliente.get(f"/api/adaptar-rapido/{ident}/cv.pdf").status_code == 404


def test_cancelar_detiene_la_adaptacion_y_descarta_el_resultado(cliente, monkeypatch, tmp_path):
    import threading

    monkeypatch.setattr(rapido, "CARPETA", tmp_path / "salidas" / "rapido")
    en_modelo, seguir = threading.Event(), threading.Event()

    def modelo_lento(*a, **k):  # simula la conversión del CV pegado con un modelo local
        en_modelo.set()
        seguir.wait(5)
        return copy.deepcopy(BRUTO)

    monkeypatch.setattr(servicio_cvs, "claude_json", modelo_lento)
    redactar = []
    monkeypatch.setattr(pipeline, "claude_json", lambda *a, **k: redactar.append(1) or {"carta": "x"})
    tarea_id = cliente.post("/api/adaptar-rapido", json={"texto_cv": TEXTO_CV, "oferta": DESC}).json()["tarea_id"]
    assert en_modelo.wait(5)
    t = cliente.post(f"/api/tareas/{tarea_id}/cancelar").json()
    assert t["estado"] == "cancelada"
    seguir.set()
    t = _esperar_fin_del_hilo(tarea_id)
    assert t["estado"] == "cancelada" and t["resultado"] is None
    assert redactar == []  # no llegó a pedir la carta
    assert not (tmp_path / "salidas" / "rapido").exists()


def _esperar_fin_del_hilo(tarea_id):
    from jobbot.services import tareas as servicio_tareas

    return servicio_tareas.esperar(tarea_id, timeout=10)


def test_solo_se_cancelan_tareas_sin_escrituras_a_medias(cliente):
    from jobbot.infra import tareas

    radar = tareas.crear("radar")
    assert cliente.post(f"/api/tareas/{radar}/cancelar").status_code == 400
    assert cliente.post("/api/tareas/999/cancelar").status_code == 404
    assert tareas.obtener(radar)["estado"] == "en_curso"

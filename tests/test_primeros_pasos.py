"""Primeros pasos (W4.3): qué falta por configurar, solo mirando configuración y base."""
import copy
import json

from fastapi.testclient import TestClient

from jobbot.config import CV_FILE
from jobbot.infra import ajustes, busquedas, cvs, empresas, pdf, storage
from jobbot.services import primeros_pasos
from jobbot.web import app as web

EJEMPLO = json.loads(CV_FILE.read_text(encoding="utf-8"))  # los tests usan el CV de ejemplo


def _estado():
    r = primeros_pasos.comprobar()
    return {p["id"]: p["hecho"] for p in r["pasos"]}, r["listo"]


def _cv_propio():
    datos = copy.deepcopy(EJEMPLO)
    datos["datos"]["nombre"] = "Ana Prueba"
    i = cvs.crear("Mío", datos)
    cvs.confirmar(i)
    cvs.marcar_por_defecto(i)


def test_de_cero_no_esta_listo(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "OFFERS_HTML", tmp_path / "o.html")
    monkeypatch.setattr(pdf, "chromium_disponible", lambda: False)
    cvs.sincronizar_maestro(EJEMPLO)  # el maestro es el CV de ejemplo: no cuenta como tuyo
    hechos, listo = _estado()
    assert hechos == {"modelo": False, "cv": False, "navegador": False, "fuente": False, "busqueda": False,
                      "ofertas": False}
    assert listo is False
    detalle_cv = next(p for p in primeros_pasos.comprobar()["pasos"] if p["id"] == "cv")["detalle"]
    assert "CV de ejemplo" in detalle_cv
    variantes = {p["id"]: p["variante"] for p in primeros_pasos.comprobar()["pasos"]}
    assert variantes == {"modelo": "sin_clave", "cv": "ejemplo", "navegador": "falta", "fuente": "falta",
                         "busqueda": "falta", "ofertas": "falta"}


def test_todo_hecho(monkeypatch, tmp_path):
    monkeypatch.setattr(pdf, "chromium_disponible", lambda: True)
    monkeypatch.setattr(storage, "OFFERS_HTML", tmp_path / "o.html")
    monkeypatch.setattr(storage, "LOG_FILE", tmp_path / "r.csv")
    ajustes.guardar({"ANTHROPIC_API_KEY": "sk-ant-de-prueba-1234"})
    _cv_propio()
    empresas.crear({"nombre": "Acme", "ats": "lever", "token": "acme"})
    busquedas.crear({"nombre": "Java", "palabras": "java", "pais": "es"})
    storage.record_offer("nueva", {"empresa": "A", "puesto": "Java", "url": "https://x.test/1"})
    hechos, listo = _estado()
    assert all(hechos.values()) and listo


def test_con_ollama_basta_elegirlo(monkeypatch):
    monkeypatch.setattr(pdf, "chromium_disponible", lambda: True)
    ajustes.guardar({"LLM_PROVIDER": "ollama"})
    _cv_propio()
    hechos, listo = _estado()
    assert hechos["modelo"] and hechos["cv"] and listo  # lo esencial; las fuentes no lo son


def test_api():
    with TestClient(web.app) as c:
        r = c.get("/api/primeros-pasos").json()
        assert [p["id"] for p in r["pasos"]] == ["modelo", "cv", "navegador", "fuente", "busqueda", "ofertas"]
        assert r["listo"] is False

"""Límites de recursos (D84): PDF a la vez y tareas a la vez en la demo."""
import threading
import time

from fastapi.testclient import TestClient

from jobbot import config
from jobbot.domain.cv import CV
from jobbot.infra import pdf
from jobbot.services import tareas
from jobbot.web import app as web


def test_en_marcha_cuenta_y_olvida_las_terminadas():
    seguir = threading.Event()
    larga = tareas.lanzar("prueba", lambda informar: seguir.wait(5))
    corta = tareas.lanzar("prueba", lambda informar: None)
    tareas.esperar(corta, 5)
    tareas.en_marcha()
    assert larga in tareas._hilos and corta not in tareas._hilos  # la terminada se olvida
    seguir.set()
    tareas.esperar(larga, 5)
    tareas.en_marcha()
    assert larga not in tareas._hilos


def test_la_demo_rechaza_tareas_si_esta_llena(monkeypatch):
    monkeypatch.setattr(config, "MODO_DEMO", True)
    monkeypatch.setattr(web, "en_marcha", lambda: web.MAX_TAREAS_DEMO)
    with TestClient(web.app) as c:
        r = c.post("/api/ofertas/abcd1234/preparar")
        assert r.status_code == 429 and "ocupada" in r.json()["detail"]
        assert c.post("/api/ofertas/abcd1234/estado", json={"accion": "descartar"}).status_code != 429
    monkeypatch.setattr(config, "MODO_DEMO", False)  # fuera de la demo no hay tope
    with TestClient(web.app) as c:
        assert c.post("/api/ofertas/abcd1234/preparar").status_code == 404


def test_como_mucho_dos_pdf_a_la_vez(monkeypatch, tmp_path):
    """Cada PDF arranca un Chromium: con muchos a la vez, la máquina se queda sin memoria."""
    import playwright.sync_api

    dentro, maximo, cerrojo = 0, 0, threading.Lock()

    class _Pagina:
        def set_content(self, html):
            pass

        def pdf(self, path, **kw):
            nonlocal dentro, maximo
            with cerrojo:
                dentro += 1
                maximo = max(maximo, dentro)
            time.sleep(0.05)
            with cerrojo:
                dentro -= 1

    class _Navegador:
        def new_page(self):
            return _Pagina()

        def close(self):
            pass

    class _Playwright:
        chromium = type("C", (), {"launch": staticmethod(lambda: _Navegador())})

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

    monkeypatch.setattr(playwright.sync_api, "sync_playwright", lambda: _Playwright())
    monkeypatch.setattr(pdf, "chromium_disponible", lambda: True)
    hilos = [threading.Thread(target=pdf.render_cv, args=(tmp_path / f"{i}.pdf", "Perfil.", [], [], CV))
             for i in range(6)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(10)
    assert maximo == pdf.MAX_A_LA_VEZ

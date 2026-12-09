import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# los tests usan los datos ficticios, nunca el cv_base.json real
os.environ["CV_FILE"] = str(ROOT / "cv_base.example.json")


@pytest.fixture(autouse=True)
def _aislado(monkeypatch, tmp_path):
    """Cada test con su base y su clave de cifrado temporales (nunca data/ real) y sin los ajustes del .env de quien
    los ejecuta: valen los valores por defecto y cada test pone los suyos con setenv o ajustes.guardar (D62)."""
    from jobbot import config
    from jobbot.infra import cifrado, db
    from jobbot.llm import cola

    monkeypatch.setattr(db, "DB_FILE", tmp_path / "jobbot.db")
    monkeypatch.setattr(cifrado, "CLAVE_FILE", tmp_path / "clave_ajustes")
    monkeypatch.setattr(cola, "COLA_FILE", tmp_path / "ollama.lock")  # el turno del modelo, tampoco en data/
    for clave in [*config.AJUSTES, "JOBBOT_SECRET"]:
        monkeypatch.delenv(clave, raising=False)


class _SinRed:
    """Sesión que falla como si no hubiera red: un test que olvide simular el geocodificador no sale a Internet."""

    def get(self, *a, **k):
        import requests
        raise requests.ConnectionError("los tests no usan red")


@pytest.fixture(autouse=True)
def _geocodificador_sin_red(monkeypatch):
    from jobbot.infra import geo

    monkeypatch.setattr(geo.geocodificar, "__defaults__", (None, _SinRed()))
    monkeypatch.setattr(geo, "_INTERVALO", 0)


@pytest.fixture(autouse=True)
def _ofertas_abiertas_sin_red(monkeypatch):
    """Antes de preparar se mira si la oferta sigue publicada (D71): sin red, todas abiertas salvo que el test diga."""
    from jobbot.infra import disponibilidad

    monkeypatch.setattr(disponibilidad, "comprobar", lambda url: ("abierta", "simulada en los tests"))


@pytest.fixture(autouse=True)
def _jooble_url_por_defecto(monkeypatch):
    """Ni la JOOBLE_URL del .env de quien ejecuta los tests (las claves ya las quita `_aislado`)."""
    from jobbot.infra.fuentes import jooble

    monkeypatch.setattr(jooble, "JOOBLE_URL", "https://{pais}.jooble.org/api/{clave}")


@pytest.fixture(autouse=True)
def _cliente_de_pruebas_local(monkeypatch):
    """TestClient llama con Host "testserver": se admite solo en los tests (D63)."""
    from jobbot.web import app as web

    monkeypatch.setattr(web, "HOSTS_LOCALES", web.HOSTS_LOCALES | {"testserver"})

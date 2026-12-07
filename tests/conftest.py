import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# los tests usan los datos ficticios, nunca el cv_base.json real
os.environ["CV_FILE"] = str(ROOT / "cv_base.example.json")


@pytest.fixture(autouse=True)
def _exclusiones_por_defecto(monkeypatch):
    """Los tests usan la lista de exclusiones por defecto, no la del .env de quien los ejecute."""
    from jobbot.config import EXCLUIR_TITULOS_DEFECTO
    from jobbot.domain import filters

    monkeypatch.setattr(filters, "EXCLUIR_TITULOS", EXCLUIR_TITULOS_DEFECTO)
    monkeypatch.setattr(filters.titulo_excluido, "__defaults__", (EXCLUIR_TITULOS_DEFECTO,))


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
def _jooble_sin_claves(monkeypatch):
    """Ni las claves de Jooble del .env de quien ejecuta los tests ni su JOOBLE_URL: cada test pone las suyas."""
    from jobbot.infra.fuentes import jooble

    monkeypatch.setattr(jooble, "JOOBLE_CLAVES", {})
    monkeypatch.setattr(jooble, "JOOBLE_URL", "https://{pais}.jooble.org/api/{clave}")

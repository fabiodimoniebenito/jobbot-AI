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

"""Exporta el esquema OpenAPI de la API para generar el cliente de Angular (D19).

    py -m jobbot.web.openapi frontend/openapi.json
"""
import json
import sys
from pathlib import Path

from jobbot.web.app import app

if __name__ == "__main__":
    destino = Path(sys.argv[1] if len(sys.argv) > 1 else "frontend/openapi.json")
    destino.write_text(json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"OpenAPI escrito en {destino}")

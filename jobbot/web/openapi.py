"""Exporta el esquema OpenAPI de la API para generar el cliente de Angular (D19).

    py -m jobbot.web.openapi frontend/openapi.json
"""
import json
import sys
from pathlib import Path

from jobbot.web import esquemas as e
from jobbot.web.app import app

# Resultados de tareas: ninguna ruta los devuelve directamente (van en Tarea.resultado), pero la interfaz necesita su tipo
RESULTADOS_DE_TAREAS = [e.ResultadoRapido, e.ResultadoCarta, e.ResultadoPreparar, e.ResultadoGmail]


def esquema() -> dict:
    datos = app.openapi()
    for modelo in RESULTADOS_DE_TAREAS:
        datos["components"]["schemas"][modelo.__name__] = modelo.model_json_schema(
            ref_template="#/components/schemas/{model}")
    return datos


if __name__ == "__main__":
    destino = Path(sys.argv[1] if len(sys.argv) > 1 else "frontend/openapi.json")
    destino.write_text(json.dumps(esquema(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"OpenAPI escrito en {destino}")

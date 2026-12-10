"""Demo pública (D77): con la base vacía, carga ofertas inventadas al arrancar. Como el disco del contenedor es
efímero, cada arranque empieza con los mismos datos."""
import json
from pathlib import Path

from jobbot.infra import busquedas, storage
from jobbot.services import pipeline, radar

DATOS = Path(__file__).resolve().parent.parent / "datos_demo"
ANALIZADAS = 6  # las mejores, ya analizadas: así la lista enseña los dos tipos de nota (encaje rápido y del modelo)


def cargar() -> int:
    """Carga las ofertas de la demo si la base no tiene ninguna. Devuelve cuántas guardó (0 si ya había)."""
    if storage.consultar(limite=1)[1]:
        return 0
    b = busquedas.obtener(busquedas.crear({"nombre": "Backend junior", "palabras": "java spring junior", "pais": "es",
                                           "activa": 1}))
    ofertas = json.loads((DATOS / "ofertas.json").read_text(encoding="utf-8"))
    nuevas, _, _ = radar.guardar(ofertas, b)
    for o in storage.consultar(estado=radar.NUEVA, orden="encaje", limite=ANALIZADAS)[0]:
        pipeline.analizar(o["huella"])
    return nuevas

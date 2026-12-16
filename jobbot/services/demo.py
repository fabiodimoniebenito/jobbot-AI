"""Demo pública (D77): con la base vacía, carga ofertas inventadas al arrancar. Como el disco del contenedor es
efímero, cada arranque empieza con los mismos datos."""
import json
from pathlib import Path

from jobbot.infra import busquedas, rondas, storage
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
    _cargar_rondas()
    return nuevas


def _cargar_rondas():
    """Rondas inventadas para la página Semilla (D87): unas con la página de empleo ya encontrada y otras sin buscar."""
    lista = json.loads((DATOS / "rondas.json").read_text(encoding="utf-8"))
    rondas.guardar_lote(lista)
    for r in lista:
        if r.get("web"):
            rondas.guardar_empleo(r["empresa_id"], r["web"], r.get("ats"), r.get("ats_token"))

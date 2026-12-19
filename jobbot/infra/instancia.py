"""Quién es cada proceso de jobbot (la web, la CLI, el MCP) y si sigue vivo (D91).

Varios procesos pueden usar la misma base: las tareas y las reservas de ofertas guardan la instancia que las lanzó.
Cada proceso, mientras vive, tiene cogido el cerrojo de `procesos/<id>.lock`; si otro consigue cogerlo, el dueño
murió. Sin PID: un PID que el sistema reutiliza no hace pasar por viva una instancia muerta."""
import atexit
import re
import secrets
import threading

from jobbot.config import DATA_DIR
from jobbot.infra.cerrojo import bloquear, soltar

CARPETA = DATA_DIR / "procesos"
_FORMA = re.compile(r"^[0-9a-f]{16}$")  # lo que se lee de la base nunca sale de esta carpeta

_id: str | None = None
_archivo = None
_cerrojo = threading.Lock()


def actual() -> str:
    """El id de este proceso; la primera vez crea su archivo y coge el cerrojo, que se suelta al salir."""
    global _id, _archivo
    with _cerrojo:
        if _id is None:
            CARPETA.mkdir(parents=True, exist_ok=True)
            nuevo = secrets.token_hex(8)
            archivo = open(CARPETA / f"{nuevo}.lock", "a+b")
            if not bloquear(archivo):  # recién creado con un nombre aleatorio: no debería tenerlo nadie
                archivo.close()
                raise RuntimeError("No se pudo registrar este proceso de jobbot.")
            _id, _archivo = nuevo, archivo
            atexit.register(_salir)
        return _id


def viva(instancia: str | None) -> bool:
    """Si el proceso `instancia` sigue en marcha. Sin instancia (lo de antes de D91) o con una rara: no."""
    if not instancia or not _FORMA.match(instancia):
        return False
    if instancia == _id:
        return True
    ruta = CARPETA / f"{instancia}.lock"
    if not ruta.is_file():
        return False
    with open(ruta, "a+b") as archivo:
        if not bloquear(archivo):
            return True  # lo tiene su dueño
        soltar(archivo)
    ruta.unlink(missing_ok=True)  # murió sin limpiar: se borra su rastro
    return False


def _salir():
    global _id, _archivo
    with _cerrojo:
        if _archivo is not None:
            ruta = CARPETA / f"{_id}.lock"
            try:
                soltar(_archivo)
            finally:
                _archivo.close()
            ruta.unlink(missing_ok=True)
        _id, _archivo = None, None


def reiniciar():
    """Solo para los tests: olvida la instancia de este proceso (cada test usa su propia carpeta)."""
    _salir()

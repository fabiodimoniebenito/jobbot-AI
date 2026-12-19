"""Turno para Ollama (D66): una llamada al modelo local a la vez, también entre procesos (la web y la CLI).

En CPU, dos llamadas a la vez no acaban antes: se reparten los núcleos, cada una tarda el doble y Ollama carga los dos
modelos a la vez en memoria (un `scan` puntúa con uno y "Preparar" redacta con otro). El turno es por llamada, no por
tarea: un "Preparar" lanzado durante un `scan` espera solo a que acabe la oferta que se está puntuando.

Cerrojo de archivo en `data/`: el sistema lo suelta si el proceso muere, así que un cierre a medias no deja el turno
cogido. Dentro de un proceso, además, un `threading.Lock` (las tareas de la web son hilos)."""
import contextlib
import contextvars
import threading
import time

from jobbot.config import DATA_DIR
from jobbot.infra.cerrojo import bloquear, soltar

COLA_FILE = DATA_DIR / "ollama.lock"
ESPERA = 0.5  # segundos entre intentos
AVISO_CADA = 5.0  # segundos entre llamadas a `aviso` mientras se espera (comprueba si la tarea se canceló)

MENSAJE_ESPERA = "Esperando turno: el modelo local está con otra tarea (hace una cosa a la vez)."
MENSAJE_TURNO = "Turno conseguido: el modelo está con esta tarea."

# quién se entera de la espera: en una tarea de la web, su `informar` (lo pone `services.tareas`); si no, la consola.
# Si lanza (p. ej. la tarea se canceló), se deja de esperar.
aviso: contextvars.ContextVar = contextvars.ContextVar("aviso_cola", default=None)

_hilos = threading.Lock()


def _avisar(mensaje: str | None = None):
    destino = aviso.get()
    if destino:
        destino(mensaje)
    elif mensaje:
        print(f"  … {mensaje}")


@contextlib.contextmanager
def turno():
    """Espera a que el modelo local esté libre y lo ocupa mientras dura el bloque."""
    esperando = False
    ultimo_aviso = 0.0

    def esperar():
        nonlocal esperando, ultimo_aviso
        ahora = time.monotonic()
        if not esperando:
            esperando, ultimo_aviso = True, ahora
            _avisar(MENSAJE_ESPERA)
        elif ahora - ultimo_aviso >= AVISO_CADA:
            ultimo_aviso = ahora
            _avisar()  # sin mensaje: solo da ocasión a cancelar
        time.sleep(ESPERA)

    while not _hilos.acquire(blocking=False):
        esperar()
    try:
        COLA_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(COLA_FILE, "a+b") as archivo:
            while not bloquear(archivo):
                esperar()
            try:
                if esperando:
                    _avisar(MENSAJE_TURNO)
                yield
            finally:
                soltar(archivo)
    finally:
        _hilos.release()

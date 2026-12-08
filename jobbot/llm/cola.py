"""Turno para Ollama (D66): una llamada al modelo local a la vez, también entre procesos (la web y la CLI).

En CPU, dos llamadas a la vez no acaban antes: se reparten los núcleos, cada una tarda el doble y Ollama carga los dos
modelos a la vez en memoria (un `scan` puntúa con uno y "Preparar" redacta con otro). El turno es por llamada, no por
tarea: un "Preparar" lanzado durante un `scan` espera solo a que acabe la oferta que se está puntuando.

Cerrojo de archivo en `data/`: el sistema lo suelta si el proceso muere, así que un cierre a medias no deja el turno
cogido. Dentro de un proceso, además, un `threading.Lock` (las tareas de la web son hilos)."""
import contextlib
import contextvars
import errno
import os
import threading
import time

from jobbot.config import DATA_DIR

COLA_FILE = DATA_DIR / "ollama.lock"
ESPERA = 0.5  # segundos entre intentos
AVISO_CADA = 5.0  # segundos entre llamadas a `aviso` mientras se espera (comprueba si la tarea se canceló)

MENSAJE_ESPERA = "Esperando turno: el modelo local está con otra tarea (hace una cosa a la vez)."
MENSAJE_TURNO = "Turno conseguido: el modelo está con esta tarea."

# quién se entera de la espera: en una tarea de la web, su `informar` (lo pone `services.tareas`); si no, la consola.
# Si lanza (p. ej. la tarea se canceló), se deja de esperar.
aviso: contextvars.ContextVar = contextvars.ContextVar("aviso_cola", default=None)

_hilos = threading.Lock()
# errores que significan "lo tiene otro": EACCES en Windows (y en algunos POSIX), EWOULDBLOCK/EAGAIN con flock
_OCUPADO = {errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK, errno.EDEADLK}


def _avisar(mensaje: str | None = None):
    destino = aviso.get()
    if destino:
        destino(mensaje)
    elif mensaje:
        print(f"  … {mensaje}")


def _bloquear(archivo) -> bool:
    """Cerrojo exclusivo sin esperar sobre el primer byte. Es por archivo abierto: otro proceso (u otra apertura)
    no lo consigue hasta que se suelte."""
    archivo.seek(0)
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(archivo.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(archivo.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError as e:
        if e.errno in _OCUPADO:
            return False
        raise  # otro fallo (p. ej. un disco sin cerrojos): esperar no lo arregla y dejaría el turno colgado


def _soltar(archivo):
    archivo.seek(0)
    if os.name == "nt":
        import msvcrt

        msvcrt.locking(archivo.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(archivo.fileno(), fcntl.LOCK_UN)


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
            while not _bloquear(archivo):
                esperar()
            try:
                if esperando:
                    _avisar(MENSAJE_TURNO)
                yield
            finally:
                _soltar(archivo)
    finally:
        _hilos.release()

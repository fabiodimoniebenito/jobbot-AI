"""Ejecuta una función larga en un hilo y deja su progreso en la tabla `tareas` (D20: sin colas externas)."""
import threading
import traceback

from jobbot.infra import tareas
from jobbot.llm import cola

_hilos: dict[int, threading.Thread] = {}


def lanzar(tipo: str, funcion, *args, **kwargs) -> int:
    """`funcion` recibe `informar(mensaje=None, progreso=None)` como argumento con nombre. Devuelve el id de la tarea."""
    tarea_id = tareas.crear(tipo)

    def informar(mensaje: str | None = None, progreso: int | None = None):
        tareas.informar(tarea_id, mensaje, progreso)

    def correr():
        cola.aviso.set(lambda mensaje=None: informar(mensaje))  # la espera del turno del modelo, en la tarea (D66)
        try:
            tareas.terminar(tarea_id, funcion(*args, informar=informar, **kwargs))
        except tareas.Cancelada:  # ya está cerrada como cancelada: solo se deja de trabajar
            pass
        except SystemExit as ex:  # p. ej. faltan credenciales de Gmail: la CLI sale, aquí solo falla la tarea
            tareas.fallar(tarea_id, str(ex.code))
        except Exception as ex:  # la tarea falla, el servidor sigue
            tareas.fallar(tarea_id, f"{type(ex).__name__}: {ex}")
            traceback.print_exc()

    hilo = threading.Thread(target=correr, name=f"tarea-{tarea_id}-{tipo}", daemon=True)
    _hilos[tarea_id] = hilo
    hilo.start()
    return tarea_id


def en_marcha() -> int:
    """Cuántas tareas de este proceso siguen corriendo. Olvida las terminadas (si no, `_hilos` crecería sin fin)."""
    for tarea_id in [t for t, h in list(_hilos.items()) if not h.is_alive()]:
        _hilos.pop(tarea_id, None)
    return len(_hilos)


def esperar(tarea_id: int, timeout: float | None = None) -> dict:
    if hilo := _hilos.get(tarea_id):
        hilo.join(timeout)
    return tareas.obtener(tarea_id)

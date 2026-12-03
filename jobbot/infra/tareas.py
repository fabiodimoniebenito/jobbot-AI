"""Tareas largas (scan, preparar, radar...) y su progreso, para que la web pueda consultarlas (D20)."""
import json

from jobbot.infra import db

EN_CURSO, HECHA, ERROR = "en_curso", "hecha", "error"


def crear(tipo: str) -> int:
    with db.transaccion() as con:
        return con.execute("INSERT INTO tareas (tipo, estado) VALUES (?, ?)", (tipo, EN_CURSO)).lastrowid


def informar(tarea_id: int, mensaje: str | None = None, progreso: int | None = None):
    with db.transaccion() as con:
        fila = con.execute("SELECT mensajes, progreso FROM tareas WHERE id = ?", (tarea_id,)).fetchone()
        mensajes = json.loads(fila["mensajes"]) + ([mensaje] if mensaje else [])
        con.execute("UPDATE tareas SET mensajes = ?, progreso = ?, actualizada = datetime('now', 'localtime') "
                    "WHERE id = ?", (json.dumps(mensajes[-200:], ensure_ascii=False),
                                     fila["progreso"] if progreso is None else max(0, min(100, progreso)), tarea_id))


def terminar(tarea_id: int, resultado=None):
    _cerrar(tarea_id, HECHA, resultado=json.dumps(resultado, ensure_ascii=False), progreso=100)


def fallar(tarea_id: int, error: str):
    _cerrar(tarea_id, ERROR, error=error)


def _cerrar(tarea_id: int, estado: str, resultado: str | None = None, error: str | None = None,
            progreso: int | None = None):
    with db.transaccion() as con:
        con.execute("UPDATE tareas SET estado = ?, resultado = ?, error = ?, progreso = COALESCE(?, progreso), "
                    "actualizada = datetime('now', 'localtime') WHERE id = ?",
                    (estado, resultado, error, progreso, tarea_id))


def obtener(tarea_id: int) -> dict:
    with db.lectura() as con:
        fila = con.execute("SELECT * FROM tareas WHERE id = ?", (tarea_id,)).fetchone()
    if fila is None:
        raise db.NoEncontrado(f"No existe la tarea {tarea_id}.")
    d = dict(fila)
    d["mensajes"] = json.loads(d["mensajes"])
    d["resultado"] = json.loads(d["resultado"]) if d["resultado"] else None
    return d


def cerrar_interrumpidas() -> int:
    """Al arrancar el servidor: las que quedaron "en curso" murieron con el proceso anterior."""
    with db.transaccion() as con:
        return con.execute("UPDATE tareas SET estado = ?, error = 'interrumpida al cerrar jobbot', "
                           "actualizada = datetime('now', 'localtime') WHERE estado = ?", (ERROR, EN_CURSO)).rowcount

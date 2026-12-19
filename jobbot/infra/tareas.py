"""Tareas largas (scan, preparar, radar...) y su progreso, para que la web pueda consultarlas (D20)."""
import json

from jobbot.infra import db, instancia

EN_CURSO, HECHA, ERROR, CANCELADA = "en_curso", "hecha", "error", "cancelada"
# Solo las que no escriben datos a medias: cortar el radar o el scan de Gmail podría dejar un lote a medio guardar
CANCELABLES = {"adaptar_rapido", "carta_rapida", "importar_cv"}


class Cancelada(Exception):
    """El usuario canceló la tarea: la lanza `informar()` para que el hilo se detenga en el siguiente paso (D52)."""


def crear(tipo: str) -> int:
    """La tarea queda a nombre de este proceso (D91): otro proceso que arranque no la dará por muerta."""
    with db.transaccion() as con:
        return con.execute("INSERT INTO tareas (tipo, estado, instancia) VALUES (?, ?, ?)",
                           (tipo, EN_CURSO, instancia.actual())).lastrowid


def cancelar(tarea_id: int) -> dict:
    """Marca la tarea como cancelada. El hilo no se puede matar: se detiene en su siguiente `informar()`."""
    t = obtener(tarea_id)
    if t["tipo"] not in CANCELABLES:
        raise ValueError("Esta tarea no se puede cancelar.")
    _cerrar(tarea_id, CANCELADA, error="cancelada por el usuario")
    return obtener(tarea_id)


def informar(tarea_id: int, mensaje: str | None = None, progreso: int | None = None):
    with db.transaccion() as con:
        fila = con.execute("SELECT mensajes, progreso, estado FROM tareas WHERE id = ?", (tarea_id,)).fetchone()
        if fila["estado"] == CANCELADA:
            raise Cancelada()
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
    # solo se cierra una vez: si el usuario la canceló, el resultado que llegue después se ignora
    with db.transaccion() as con:
        con.execute("UPDATE tareas SET estado = ?, resultado = ?, error = ?, progreso = COALESCE(?, progreso), "
                    "actualizada = datetime('now', 'localtime') WHERE id = ? AND estado = ?",
                    (estado, resultado, error, progreso, tarea_id, EN_CURSO))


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
    """Al arrancar: las que quedaron "en curso" de un proceso que ya no existe murieron con él. Las de otro proceso
    vivo (la web mientras arranca el MCP, o al revés) siguen (D91)."""
    with db.transaccion() as con:
        filas = con.execute("SELECT id, instancia FROM tareas WHERE estado = ?", (EN_CURSO,)).fetchall()
        muertas = [f["id"] for f in filas if not instancia.viva(f["instancia"])]
        for tarea_id in muertas:
            con.execute("UPDATE tareas SET estado = ?, error = 'interrumpida al cerrar jobbot', "
                        "actualizada = datetime('now', 'localtime') WHERE id = ? AND estado = ?",
                        (ERROR, tarea_id, EN_CURSO))
        return len(muertas)

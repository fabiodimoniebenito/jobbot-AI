"""CVs guardados en la base (D29). El maestro (cv_base.json) es uno más y se mantiene sincronizado con el archivo."""
import json

from jobbot.infra import db


def _dict(r) -> dict:
    d = dict(r)
    d["datos"] = json.loads(d["datos"])
    return d


def sincronizar_maestro(datos: dict) -> int:
    """Crea o actualiza la fila del CV maestro con el contenido de cv_base.json. Devuelve su id."""
    texto = json.dumps(datos, ensure_ascii=False, sort_keys=True)
    with db.transaccion() as con:
        fila = con.execute("SELECT id, datos FROM cvs WHERE origen = 'maestro'").fetchone()
        if fila is None:
            hay_defecto = con.execute("SELECT 1 FROM cvs WHERE por_defecto = 1").fetchone()
            cur = con.execute(
                "INSERT INTO cvs (nombre, idioma, datos, origen, confirmado, por_defecto) "
                "VALUES ('CV maestro', 'es', ?, 'maestro', 1, ?)", (texto, 0 if hay_defecto else 1))
            return cur.lastrowid
        if fila["datos"] != texto:
            con.execute("UPDATE cvs SET datos = ?, actualizado = datetime('now', 'localtime') WHERE id = ?",
                        (texto, fila["id"]))
        return fila["id"]


def maestro_id() -> int | None:
    with db.lectura() as con:
        fila = con.execute("SELECT id FROM cvs WHERE origen = 'maestro'").fetchone()
    return fila["id"] if fila else None


def obtener(cv_id: int) -> dict:
    with db.lectura() as con:
        fila = con.execute("SELECT * FROM cvs WHERE id = ?", (cv_id,)).fetchone()
    if fila is None:
        raise db.NoEncontrado(f"No existe el CV {cv_id}.")
    return _dict(fila)


def listar() -> list[dict]:
    with db.lectura() as con:
        filas = con.execute("SELECT * FROM cvs ORDER BY por_defecto DESC, nombre").fetchall()
    return [_dict(f) for f in filas]

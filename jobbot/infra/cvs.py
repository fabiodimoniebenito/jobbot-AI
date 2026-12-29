"""CVs guardados en la base (D29). El maestro (cv_base.json) es uno más y se mantiene sincronizado con el archivo."""
import hashlib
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


def crear(nombre: str, datos: dict, idioma: str = "es", origen: str = "subido",
          max_sin_confirmar: int | None = None) -> int:
    """Un CV nuevo entra sin confirmar (D29): no se puede usar hasta que el usuario lo revise. `max_sin_confirmar`:
    cuántos de ese `origen` puede haber; se cuenta en la transacción que inserta, para que dos procesos no lo pasen."""
    with db.transaccion() as con:
        if max_sin_confirmar is not None and con.execute(
                "SELECT COUNT(*) FROM cvs WHERE origen = ? AND confirmado = 0", (origen,)
        ).fetchone()[0] >= max_sin_confirmar:
            raise ValueError(f"Ya hay {max_sin_confirmar} CVs tuyos sin confirmar: el usuario tiene que confirmarlos o "
                             "borrarlos (`jobbot-mcp cvs borrar <id>`, o en la web, Mis CVs) antes de importar otro.")
        cur = con.execute("INSERT INTO cvs (nombre, idioma, datos, origen, confirmado, por_defecto) "
                          "VALUES (?, ?, ?, ?, 0, 0)",
                          (nombre, idioma, json.dumps(datos, ensure_ascii=False), origen))
        return cur.lastrowid


def actualizar(cv_id: int, nombre: str | None = None, idioma: str | None = None, datos: dict | None = None) -> dict:
    """Editar el contenido de un CV lo deja sin confirmar: lo revisado ya no es lo guardado. El maestro solo se
    cambia desde el PDF maestro (sync-cv), no desde aquí."""
    actual = obtener(cv_id)
    if actual["origen"] == "maestro" and datos is not None:
        raise ValueError("El CV maestro se actualiza con sync-cv desde el PDF maestro, no desde aquí.")
    sets, vals = [], []
    if nombre is not None:
        sets.append("nombre = ?")
        vals.append(nombre)
    if idioma is not None:
        sets.append("idioma = ?")
        vals.append(idioma)
    if datos is not None:
        sets += ["datos = ?", "confirmado = 0"]
        vals.append(json.dumps(datos, ensure_ascii=False))
    if sets:
        with db.transaccion() as con:
            con.execute(f"UPDATE cvs SET {', '.join(sets)}, actualizado = datetime('now', 'localtime') WHERE id = ?",
                        (*vals, cv_id))
    return obtener(cv_id)


def huella_datos(datos: dict) -> str:
    """Huella del contenido de un CV: quien confirma dice qué versión revisó (D91)."""
    return hashlib.sha256(json.dumps(datos, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def confirmar(cv_id: int, huella: str | None = None) -> dict:
    """Con `huella` (el agente, D91), solo si el CV sigue siendo el que el usuario revisó. Si no hay ningún CV
    predeterminado, el confirmado pasa a serlo: si no, nada se podría preparar."""
    with db.transaccion() as con:
        fila = con.execute("SELECT datos FROM cvs WHERE id = ?", (cv_id,)).fetchone()
        if fila is None:
            raise db.NoEncontrado(f"No existe el CV {cv_id}.")
        if huella is not None and huella != huella_datos(json.loads(fila["datos"])):
            raise ValueError("El CV ha cambiado desde que lo revisaste: vuelve a revisarlo antes de confirmarlo.")
        con.execute("UPDATE cvs SET confirmado = 1, actualizado = datetime('now', 'localtime') WHERE id = ?", (cv_id,))
        if con.execute("SELECT 1 FROM cvs WHERE por_defecto = 1 AND confirmado = 1").fetchone() is None:
            con.execute("UPDATE cvs SET por_defecto = (id = ?)", (cv_id,))
    return obtener(cv_id)


def marcar_por_defecto(cv_id: int) -> dict:
    if not obtener(cv_id)["confirmado"]:
        raise ValueError("Confirma el CV antes de marcarlo como predeterminado.")
    with db.transaccion() as con:
        con.execute("UPDATE cvs SET por_defecto = (id = ?)", (cv_id,))
    return obtener(cv_id)


def borrar(cv_id: int):
    """No se borra el maestro ni un CV con el que ya hay borradores o búsquedas: dejarían de poder rehacerse."""
    cv = obtener(cv_id)
    if cv["origen"] == "maestro":
        raise ValueError("El CV maestro no se puede borrar.")
    with db.transaccion() as con:
        usos = con.execute("SELECT (SELECT COUNT(*) FROM ofertas WHERE cv_id = ?) + "
                           "(SELECT COUNT(*) FROM busquedas WHERE cv_id = ?)", (cv_id, cv_id)).fetchone()[0]
        if usos:
            raise ValueError(f"Este CV se usa en {usos} oferta(s) o búsqueda(s): no se puede borrar.")
        con.execute("DELETE FROM cvs WHERE id = ?", (cv_id,))
        if cv["por_defecto"]:  # el predeterminado vuelve a ser el maestro
            con.execute("UPDATE cvs SET por_defecto = 1 WHERE origen = 'maestro'")


def para_preparar(cv_id: int | None) -> dict:
    """Fila del CV (id, datos, idioma...) con el que preparar una oferta: el elegido, o el predeterminado.
    Solo confirmados."""
    if cv_id is None:
        with db.lectura() as con:
            fila = con.execute("SELECT id FROM cvs WHERE por_defecto = 1 AND confirmado = 1").fetchone()
        if fila is None:  # base sin maestro todavía (p. ej. un comando que no pasó por el arranque): se crea
            from jobbot.domain.cv import CV
            if CV is not None:  # sin cv_base.json (instalado, D91) el CV llega por la web o el agente
                sincronizar_maestro(CV)
            with db.lectura() as con:
                fila = con.execute("SELECT id FROM cvs WHERE por_defecto = 1 AND confirmado = 1").fetchone()
            if fila is None:
                raise ValueError("No hay un CV predeterminado confirmado: da de alta el tuyo (en la web, Mis CVs, "
                                 "o desde tu agente) y confírmalo.")
        cv_id = fila["id"]
    cv = obtener(cv_id)
    if not cv["confirmado"]:
        raise ValueError(f'El CV "{cv["nombre"]}" no está confirmado: revísalo y confírmalo antes de usarlo.')
    return cv


def predeterminado() -> dict | None:
    """Los datos del CV predeterminado y confirmado, o None si todavía no hay ninguno (D91)."""
    try:
        return para_preparar(None)["datos"]
    except ValueError:
        return None

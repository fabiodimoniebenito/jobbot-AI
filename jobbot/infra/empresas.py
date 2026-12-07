"""Empresas vigiladas (tabla `empresas`, D61): páginas de empleo de Greenhouse, Lever, Ashby o Personio."""
import sqlite3

from jobbot.infra import db

CAMPOS = ("nombre", "ats", "token", "activa")


def _dict(r) -> dict:
    d = dict(r)
    d["activa"] = bool(d["activa"])
    return d


def crear(datos: dict) -> int:
    v = {c: datos[c] for c in CAMPOS if c in datos}
    try:
        with db.transaccion() as con:
            return con.execute(f"INSERT INTO empresas ({', '.join(v)}) VALUES ({', '.join('?' * len(v))})",
                               list(v.values())).lastrowid
    except sqlite3.IntegrityError:
        raise ValueError("Esa página de empleo ya está en la lista.") from None


def obtener(empresa_id: int) -> dict:
    with db.lectura() as con:
        fila = con.execute("SELECT * FROM empresas WHERE id = ?", (empresa_id,)).fetchone()
    if fila is None:
        raise db.NoEncontrado(f"No existe la empresa {empresa_id}.")
    return _dict(fila)


def listar(solo_activas: bool = False) -> list[dict]:
    with db.lectura() as con:
        filas = con.execute("SELECT * FROM empresas" + (" WHERE activa = 1" if solo_activas else "") +
                            " ORDER BY nombre COLLATE NOCASE").fetchall()
    return [_dict(f) for f in filas]


def actualizar(empresa_id: int, datos: dict) -> dict:
    obtener(empresa_id)
    v = {c: datos[c] for c in ("nombre", "activa") if c in datos}
    if v:
        with db.transaccion() as con:
            con.execute(f"UPDATE empresas SET {', '.join(f'{c} = ?' for c in v)} WHERE id = ?", [*v.values(), empresa_id])
    return obtener(empresa_id)


def borrar(empresa_id: int):
    """Deja de vigilarla; sus ofertas se quedan."""
    obtener(empresa_id)
    with db.transaccion() as con:
        con.execute("DELETE FROM empresas WHERE id = ?", (empresa_id,))


def marcar_ejecutada(empresa_id: int):
    with db.transaccion() as con:
        con.execute("UPDATE empresas SET ultima_ejecucion = datetime('now', 'localtime') WHERE id = ?", (empresa_id,))

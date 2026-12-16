"""Empresas vigiladas (tabla `empresas`, D61): páginas de empleo de Greenhouse, Lever, Ashby, Personio o Teamtailor
(D88)."""
import sqlite3

from jobbot.infra import db

CAMPOS = ("nombre", "ats", "token", "activa")


def _dict(r, filtros: dict | None = None) -> dict:
    d = dict(r)
    d["activa"] = bool(d["activa"])
    d["filtro"] = (filtros or {}).get(d["id"])  # su búsqueda propia (D89); None = la filtran tus búsquedas activas
    return d


def _filtros(con) -> dict:
    """La búsqueda propia de cada empresa: palabras ("" = todas sus ofertas), país (None = cualquiera) y remoto."""
    filas = con.execute("SELECT empresa_id, id, palabras, pais, remoto, activa FROM busquedas "
                        "WHERE empresa_id IS NOT NULL ORDER BY id DESC").fetchall()
    return {f["empresa_id"]: {"busqueda_id": f["id"], "palabras": f["palabras"], "pais": f["pais"],
                              "remoto": bool(f["remoto"]), "activa": bool(f["activa"])} for f in filas}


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
        filtros = _filtros(con) if fila else {}
    if fila is None:
        raise db.NoEncontrado(f"No existe la empresa {empresa_id}.")
    return _dict(fila, filtros)


def listar(solo_activas: bool = False) -> list[dict]:
    with db.lectura() as con:
        filas = con.execute("SELECT * FROM empresas" + (" WHERE activa = 1" if solo_activas else "") +
                            " ORDER BY nombre COLLATE NOCASE").fetchall()
        filtros = _filtros(con)
    return [_dict(f, filtros) for f in filas]


def actualizar(empresa_id: int, datos: dict) -> dict:
    obtener(empresa_id)
    v = {c: datos[c] for c in ("nombre", "activa") if c in datos}
    if v:
        with db.transaccion() as con:
            con.execute(f"UPDATE empresas SET {', '.join(f'{c} = ?' for c in v)} WHERE id = ?", [*v.values(), empresa_id])
    return obtener(empresa_id)


def borrar(empresa_id: int):
    """Deja de vigilarla, con su búsqueda propia (D89); sus ofertas se quedan."""
    obtener(empresa_id)
    with db.transaccion() as con:
        propias = "SELECT id FROM busquedas WHERE empresa_id = ?"
        con.execute(f"UPDATE ofertas SET busqueda_id = NULL WHERE busqueda_id IN ({propias})", (empresa_id,))
        con.execute("DELETE FROM busquedas WHERE empresa_id = ?", (empresa_id,))
        con.execute("DELETE FROM empresas WHERE id = ?", (empresa_id,))


def marcar_ejecutada(empresa_id: int):
    with db.transaccion() as con:
        con.execute("UPDATE empresas SET ultima_ejecucion = datetime('now', 'localtime') WHERE id = ?", (empresa_id,))

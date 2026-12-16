"""Búsquedas del radar (tabla `busquedas`): qué buscar, dónde y en qué fuentes. Una búsqueda con `empresa_id` es el
filtro propio de una empresa vigilada (D89): no va a Adzuna ni Jooble, sino que filtra lo que publica esa empresa."""
import json

from jobbot.infra import db

CAMPOS = ("nombre", "palabras", "lugar", "pais", "radio_km", "remoto", "fuentes", "cv_id", "activa", "empresa_id")


def _dict(r) -> dict:
    d = dict(r)
    d["fuentes"] = json.loads(d["fuentes"]) if d["fuentes"] else []
    d["remoto"], d["activa"] = bool(d["remoto"]), bool(d["activa"])
    return d


def _valores(datos: dict) -> dict:
    v = {c: datos[c] for c in CAMPOS if c in datos}
    if "fuentes" in v:
        v["fuentes"] = json.dumps(v["fuentes"] or [])
    return v


def crear(datos: dict) -> int:
    v = _valores({"fuentes": ["adzuna"], **datos})
    with db.transaccion() as con:
        return con.execute(f"INSERT INTO busquedas ({', '.join(v)}) VALUES ({', '.join('?' * len(v))})",
                           list(v.values())).lastrowid


def obtener(busqueda_id: int) -> dict:
    with db.lectura() as con:
        fila = con.execute("SELECT * FROM busquedas WHERE id = ?", (busqueda_id,)).fetchone()
    if fila is None:
        raise db.NoEncontrado(f"No existe la búsqueda {busqueda_id}.")
    return _dict(fila)


def listar(solo_activas: bool = False, generales: bool = False) -> list[dict]:
    """`generales`: solo las de Adzuna y Jooble, sin las de empresa (D89)."""
    donde = [c for c, si in (("activa = 1", solo_activas), ("empresa_id IS NULL", generales)) if si]
    with db.lectura() as con:
        filas = con.execute("SELECT * FROM busquedas" + (" WHERE " + " AND ".join(donde) if donde else "") +
                            " ORDER BY id").fetchall()
    return [_dict(f) for f in filas]


def de_empresa(empresa_id: int) -> list[dict]:
    """Las búsquedas propias de una empresa vigilada (D89)."""
    with db.lectura() as con:
        filas = con.execute("SELECT * FROM busquedas WHERE empresa_id = ? ORDER BY id", (empresa_id,)).fetchall()
    return [_dict(f) for f in filas]


def actualizar(busqueda_id: int, datos: dict) -> dict:
    obtener(busqueda_id)
    v = _valores(datos)
    if v:
        with db.transaccion() as con:
            con.execute(f"UPDATE busquedas SET {', '.join(f'{c} = ?' for c in v)} WHERE id = ?",
                        [*v.values(), busqueda_id])
    return obtener(busqueda_id)


def borrar(busqueda_id: int):
    """Borra la búsqueda; sus ofertas se quedan (sin búsqueda asociada)."""
    obtener(busqueda_id)
    with db.transaccion() as con:
        con.execute("UPDATE ofertas SET busqueda_id = NULL WHERE busqueda_id = ?", (busqueda_id,))
        con.execute("DELETE FROM busquedas WHERE id = ?", (busqueda_id,))


def marcar_ejecutada(busqueda_id: int):
    with db.transaccion() as con:
        con.execute("UPDATE busquedas SET ultima_ejecucion = datetime('now', 'localtime') WHERE id = ?",
                    (busqueda_id,))

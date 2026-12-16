"""Rondas Pre-Seed y Seed (tabla `rondas`, fase Semilla, D87). Los datos son de Tech.eu Funding Explorer (CC BY 4.0):
cada ronda guarda la URL de su página para citarla."""
import json

from jobbot.infra import db

# lo que trae la fuente; al volver a guardar una ronda se actualiza esto y se conserva lo del usuario (estado, empleo)
_DE_LA_FUENTE = ("fecha", "etapa", "importe_eur", "importe", "moneda", "inversores", "empresa_id", "empresa", "pais",
                 "ciudad", "sectores", "url", "empresa_url")
_JSON = ("inversores", "sectores")
ESTADOS = ("nueva", "descartada")


def _dict(r) -> dict:
    d = dict(r)
    for c in _JSON:
        d[c] = json.loads(d[c]) if d[c] else []
    return d


def guardar_lote(rondas: list[dict]) -> int:
    """Guarda o actualiza rondas por su id. Devuelve cuántas eran nuevas."""
    columnas = ("id", *_DE_LA_FUENTE)
    nuevas = 0
    with db.transaccion() as con:
        for r in rondas:
            valores = [json.dumps(r.get(c) or [], ensure_ascii=False) if c in _JSON else r.get(c) for c in columnas]
            existe = con.execute("SELECT 1 FROM rondas WHERE id = ?", (r["id"],)).fetchone()
            con.execute(
                f"INSERT INTO rondas ({', '.join(columnas)}) VALUES ({', '.join('?' * len(columnas))}) "
                f"ON CONFLICT(id) DO UPDATE SET {', '.join(f'{c} = excluded.{c}' for c in _DE_LA_FUENTE)}", valores)
            nuevas += not existe
    return nuevas


def ultima_fecha(pais: str) -> str | None:
    """La ronda más reciente guardada de ese país: la siguiente sincronización empieza un poco antes."""
    with db.lectura() as con:
        return con.execute("SELECT MAX(fecha) FROM rondas WHERE pais = ? COLLATE NOCASE", (pais,)).fetchone()[0]


def listar(etapa: str | None = None, pais: str | None = None, q: str | None = None, descartadas: bool = False,
           limite: int = 50, desplazamiento: int = 0) -> tuple[list[dict], int]:
    where, params = ["estado = ?"], ["descartada" if descartadas else "nueva"]
    if etapa:
        where.append("etapa = ?")
        params.append(etapa)
    if pais:
        where.append("pais = ? COLLATE NOCASE")
        params.append(pais)
    if q and q.strip():
        where.append("(empresa LIKE ? OR sectores LIKE ? OR inversores LIKE ? OR ciudad LIKE ?)")
        params += [f"%{q.strip()}%"] * 4
    sql_where = "WHERE " + " AND ".join(where)
    with db.lectura() as con:
        total = con.execute(f"SELECT COUNT(*) FROM rondas {sql_where}", params).fetchone()[0]
        filas = con.execute(f"SELECT * FROM rondas {sql_where} ORDER BY fecha DESC, id LIMIT ? OFFSET ?",
                            params + [limite, desplazamiento]).fetchall()
    return [_dict(f) for f in filas], total


def obtener(ronda_id: str) -> dict:
    with db.lectura() as con:
        fila = con.execute("SELECT * FROM rondas WHERE id = ?", (ronda_id,)).fetchone()
    if fila is None:
        raise db.NoEncontrado(f"No existe la ronda {ronda_id}.")
    return _dict(fila)


def guardar_empleo(empresa_id: str, web: str | None, ats: str | None, token: str | None):
    """Lo encontrado al buscar la página de empleo, en todas las rondas de esa empresa."""
    with db.transaccion() as con:
        con.execute("UPDATE rondas SET web = ?, ats = ?, ats_token = ?, empleo_buscado = datetime('now', 'localtime') "
                    "WHERE empresa_id = ?", (web, ats, token, empresa_id))


def cambiar_estado(ronda_id: str, estado: str) -> dict:
    if estado not in ESTADOS:
        raise ValueError(f"Estado desconocido: {estado}.")
    obtener(ronda_id)
    with db.transaccion() as con:
        con.execute("UPDATE rondas SET estado = ? WHERE id = ?", (estado, ronda_id))
    return obtener(ronda_id)

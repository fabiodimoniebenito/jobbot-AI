"""Persistencia: ofertas y huellas en SQLite (infra/db.py), historial en registro.csv y ofertas.html."""
import csv
import datetime as dt
import json
from pathlib import Path
from urllib.parse import quote, quote_plus
from xml.sax.saxutils import escape

from jobbot.config import LOG_FILE, OFFERS_HTML, OUT_DIR
from jobbot.domain.links import job_id
from jobbot.domain.text import huella
from jobbot.infra import db

_TEXTO = ("empresa", "puesto", "ubicacion", "url", "motivo", "detalle", "carpeta")
_BORRADOR = ("seniority", "anios_requeridos", "info", "descripcion", "pdf", "carta", "email_contacto", "idioma", "huecos", "avisos",
             "perfil_cierre", "competencias", "adyacentes")
_LISTAS = ("huecos", "avisos", "competencias", "adyacentes")
# esquema v3: se copian tal cual si vienen en la oferta
_EXTRA = ("fuente", "id_externo", "lat", "lon", "ciudad", "pais", "remoto", "salario_min", "salario_max", "publicada",
          "encaje_rapido", "analizada", "cv_id", "busqueda_id")


def load_json(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def log(estado: str, o: dict, detalle: str = ""):
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    new = not LOG_FILE.exists()
    with LOG_FILE.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["fecha", "empresa", "puesto", "puntuacion", "url", "estado"])
        w.writerow([dt.date.today().isoformat(), o.get("empresa"), o.get("puesto"),
                    o.get("puntuacion"), o.get("url"), estado])
    record_offer(estado, o, detalle)


def fila_oferta(estado: str, o: dict, detalle: str) -> dict:
    """Oferta del pipeline/review -> columnas de la tabla. Lo que no venga queda en None y no pisa lo guardado."""
    f = {c: (o.get(c) or "") for c in _TEXTO}
    f["detalle"] = detalle
    f["carpeta"] = Path(o["pdf"]).parent.name if o.get("pdf") else ""
    f.update(huella=o.get("huella") or huella(o), fecha=o.get("fecha") or dt.date.today().isoformat(),
             estado=estado, job_id=job_id(o.get("url")),
             puntuacion=int(o["puntuacion"]) if o.get("puntuacion") not in (None, "") else None)
    alias = {"competencias": "competencias_destacadas", "adyacentes": "competencias_adyacentes_destacadas"}
    for c in _BORRADOR:
        v = o.get(c, o.get(alias.get(c, c)))
        f[c] = json.dumps(v, ensure_ascii=False) if c in _LISTAS and v is not None else v
    for c in _EXTRA:
        f[c] = o.get(c)
    return f


def upsert_oferta(con, f: dict):
    """Inserta o actualiza. Fecha de alta se conserva; un campo vacío no borra lo que ya había."""
    cols = list(f)
    keep = [c for c in cols if c not in ("huella", "fecha", "estado")]
    sets = ", ".join(f"{c} = COALESCE(NULLIF(excluded.{c}, ''), ofertas.{c})" for c in keep)
    con.execute(
        f"INSERT INTO ofertas ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))}) "
        f"ON CONFLICT(huella) DO UPDATE SET estado = excluded.estado, {sets}, "
        f"actualizada = datetime('now', 'localtime')",
        [f[c] for c in cols])
    con.execute("INSERT OR IGNORE INTO vistas (huella) VALUES (?)", (f["huella"],))


def record_offer(estado: str, o: dict, detalle: str = ""):
    """Guarda TODAS las ofertas vistas (también las descartadas) y regenera ofertas.html."""
    with db.transaccion() as con:
        upsert_oferta(con, fila_oferta(estado, o, detalle))
    render_offers_html()


def ya_vista(o: dict) -> bool:
    """Por huella o, si es de LinkedIn, por número de oferta (la misma oferta llega con empresas distintas)."""
    jid = job_id(o.get("url"))
    with db.lectura() as con:
        return bool(con.execute("SELECT 1 FROM vistas WHERE huella = ?", (huella(o),)).fetchone()
                    or (jid and con.execute("SELECT 1 FROM ofertas WHERE job_id = ?", (jid,)).fetchone()))


def _dict(r) -> dict:
    d = dict(r)
    for c in _LISTAS:
        d[c] = json.loads(d[c]) if d.get(c) else []
    for c in _TEXTO:
        d[c] = d.get(c) or ""
    return d


def buscar(prefijo: str) -> dict:
    """Oferta por el principio de su huella (lo que enseñan `list` y ofertas.html)."""
    prefijo = (prefijo or "").strip().lower()
    if len(prefijo) < 4 or not prefijo.isalnum():
        raise ValueError("El identificador son los 8 caracteres que enseñan list y ofertas.html.")
    with db.lectura() as con:
        rows = con.execute("SELECT * FROM ofertas WHERE huella LIKE ?", (prefijo + "%",)).fetchall()
    if not rows:
        raise db.NoEncontrado(f"Ninguna oferta empieza por {prefijo}.")
    if len(rows) > 1:
        raise ValueError(f"Más de una oferta empieza por {prefijo}: usa más caracteres.")
    return _dict(rows[0])


_ORDEN = {"fecha": "fecha DESC, rowid DESC", "puntuacion": "COALESCE(puntuacion, -1) DESC, fecha DESC",
          "encaje": "COALESCE(encaje_rapido, puntuacion, -1) DESC, fecha DESC"}


def consultar(estado: str | None = None, q: str | None = None, min_encaje: int | None = None,
              fuente: str | None = None, busqueda_id: int | None = None,
              bbox: tuple[float, float, float, float] | None = None, orden: str = "fecha",
              limite: int = 200, desplazamiento: int = 0, remoto: bool | None = None,
              en_mapa: bool | None = None, activas: bool = False) -> tuple[list[dict], int]:
    """Ofertas filtradas en SQL (lista y mapa de la web). `bbox` = (oeste, sur, este, norte). Devuelve (filas, total)."""
    where, params = [], []
    if estado:
        where.append("estado = ?")
        params.append(estado)
    if q:
        where.append("(puesto LIKE ? OR empresa LIKE ? OR ubicacion LIKE ?)")
        params += [f"%{q}%"] * 3
    if min_encaje is not None:
        where.append("COALESCE(puntuacion, encaje_rapido, 0) >= ?")
        params.append(min_encaje)
    if fuente:
        where.append("fuente = ?")
        params.append(fuente)
    if busqueda_id is not None:
        where.append("busqueda_id = ?")
        params.append(busqueda_id)
    if bbox:
        oeste, sur, este, norte = bbox
        where.append("lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?")
        params += [sur, norte, oeste, este]
    if remoto is not None:
        where.append("COALESCE(remoto, 0) = ?")
        params.append(1 if remoto else 0)
    if en_mapa is not None:
        where.append("lat IS NOT NULL" if en_mapa else "lat IS NULL")
    if activas:
        where.append("estado NOT LIKE 'descartada%' AND estado NOT LIKE 'enviada%'")
    sql_where = f"WHERE {' AND '.join(where)}" if where else ""
    with db.lectura() as con:
        total = con.execute(f"SELECT COUNT(*) FROM ofertas {sql_where}", params).fetchone()[0]
        rows = con.execute(f"SELECT * FROM ofertas {sql_where} ORDER BY {_ORDEN.get(orden, _ORDEN['fecha'])} "
                           "LIMIT ? OFFSET ?", params + [limite, desplazamiento]).fetchall()
    return [_dict(r) for r in rows], total


def huella_externa(fuente: str, id_externo: str) -> str | None:
    """Huella de una oferta ya guardada de esa fuente (p. ej. Adzuna), para no repetirla."""
    with db.lectura() as con:
        fila = con.execute("SELECT huella FROM ofertas WHERE fuente = ? AND id_externo = ?",
                           (fuente, id_externo)).fetchone()
    return fila["huella"] if fila else None


def guardar_lote(filas: list[tuple[str, dict, str]]):
    """Muchas ofertas (radar) en una sola transacción y un solo ofertas.html. Sin registro.csv: no son eventos."""
    if not filas:
        return
    with db.transaccion() as con:
        for estado, o, detalle in filas:
            upsert_oferta(con, fila_oferta(estado, o, detalle))
    render_offers_html()


def poner_coordenadas(huella_: str, lat: float, lon: float):
    with db.transaccion() as con:
        con.execute("UPDATE ofertas SET lat = ?, lon = ? WHERE huella = ?", (lat, lon, huella_))


def sin_coordenadas(limite: int = 50) -> list[dict]:
    """Ofertas con ubicación de texto pero sin lat/lon (Gmail, pegadas), que no sean remotas."""
    with db.lectura() as con:
        rows = con.execute("SELECT * FROM ofertas WHERE lat IS NULL AND ubicacion != '' AND COALESCE(remoto, 0) = 0 "
                           "AND estado NOT LIKE 'descartada%' ORDER BY fecha DESC LIMIT ?", (limite,)).fetchall()
    return [_dict(r) for r in rows]


def resumen_por_ciudad(bbox: tuple[float, float, float, float] | None = None) -> list[dict]:
    """Contadores por zona para el mapa: una fila por ciudad (o ubicación) con su posición media."""
    where, params = ["lat IS NOT NULL", "estado NOT LIKE 'descartada%'"], []
    if bbox:
        oeste, sur, este, norte = bbox
        where.append("lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?")
        params += [sur, norte, oeste, este]
    with db.lectura() as con:
        rows = con.execute(
            "SELECT COALESCE(NULLIF(ciudad, ''), ubicacion) AS zona, COUNT(*) AS ofertas, AVG(lat) AS lat, "
            "AVG(lon) AS lon, MAX(COALESCE(puntuacion, encaje_rapido, 0)) AS mejor "
            f"FROM ofertas WHERE {' AND '.join(where)} GROUP BY zona ORDER BY ofertas DESC", params).fetchall()
    return [dict(r) for r in rows]


def contar_por_estado() -> dict[str, int]:
    with db.lectura() as con:
        return {r["estado"]: r["n"] for r in con.execute("SELECT estado, COUNT(*) AS n FROM ofertas GROUP BY estado")}


def contar_remotas() -> int:
    with db.lectura() as con:
        return con.execute("SELECT COUNT(*) FROM ofertas WHERE remoto = 1 AND estado NOT LIKE 'descartada%'"
                           ).fetchone()[0]


def ofertas() -> list[dict]:
    with db.lectura() as con:
        rows = con.execute("SELECT * FROM ofertas ORDER BY fecha DESC, puntuacion DESC").fetchall()
    return [_dict(r) for r in rows]


def por_estado(estado: str) -> list[dict]:
    with db.lectura() as con:
        rows = con.execute("SELECT * FROM ofertas WHERE estado = ? ORDER BY puntuacion DESC", (estado,)).fetchall()
    return [_dict(r) for r in rows]


def pendientes() -> list[dict]:
    """Borradores esperando review: estado pendiente y con PDF generado."""
    with db.lectura() as con:
        rows = con.execute("SELECT * FROM ofertas WHERE estado = 'pendiente' AND pdf IS NOT NULL "
                           "ORDER BY fecha, rowid").fetchall()
    return [_dict(r) for r in rows]


def _borrador(carpeta: str) -> tuple[str, str]:
    """Enlaces y bloque desplegable (carta + CV) del borrador de una oferta; vacío si no hay carpeta."""
    d = OUT_DIR / carpeta if carpeta else None
    if not d or not d.is_dir():
        return "", ""
    base = f"salidas/{quote(carpeta)}"
    links, bloques = "", ""
    cv = next(iter(sorted(d.glob("CV_*.pdf"))), d / "CV.pdf")  # el nombre depende de la persona del CV
    if cv.exists():
        links += f'<br><a href="{base}/{cv.name}" target="_blank">CV (PDF)</a>'
        bloques += (f'<details><summary>Ver CV adaptado</summary>'
                    f'<embed src="{base}/{cv.name}" type="application/pdf" width="100%" height="700"></details>')
    carta = d / "carta.txt"
    if carta.exists():
        links += f'<br><a href="{base}/{carta.name}" target="_blank">Carta (.txt)</a>'
        bloques = (f'<details><summary>Ver carta de presentación</summary>'
                   f'<pre>{escape(carta.read_text(encoding="utf-8"))}</pre></details>') + bloques
    return links, (f'<tr class="det"><td></td><td colspan="5">{bloques}</td></tr>' if bloques else "")


def render_offers_html(data: list[dict] | None = None):
    rows = []
    for x in ofertas() if data is None else data:
        url = x["url"] if x["url"].startswith(("http://", "https://")) else ""
        if url:
            link = f'<a href="{escape(url, {chr(34): "&quot;"})}" target="_blank" rel="noopener noreferrer">Abrir oferta</a>'
        else:
            q = quote_plus(f'{x["puesto"]} {x["empresa"]} oferta empleo')
            link = f'<a href="https://www.google.com/search?q={q}" target="_blank" rel="noopener noreferrer">Buscar oferta</a> <small>(sin enlace)</small>'
        descartada = x["estado"].startswith("descartada")
        extra = f' <small>({escape(x["detalle"])})</small>' if x["detalle"] else ""
        if x.get("info") == "baja":
            extra += ' <small class="baja">info baja</small>'
        ident = escape((x.get("huella") or "")[:8])
        docs, detalle_row = _borrador(x.get("carpeta", ""))
        rows.append(
            f'<tr class="{"off" if descartada else ""}"><td>{escape(x["fecha"])}</td>'
            f'<td class="sc">{x["puntuacion"] or 0}</td><td><b>{escape(x["puesto"])}</b><br>{escape(x["empresa"])}'
            f'<br><small>{escape(x["ubicacion"])}</small></td><td>{escape(x["estado"])}{extra}<br><small class="id">{ident}</small></td>'
            f'<td>{link}{docs}</td><td><small>{escape(x["motivo"])}</small></td></tr>{detalle_row}')
    OFFERS_HTML.write_text(
        '<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Ofertas</title><style>'
        'body{font:14px system-ui,sans-serif;margin:20px;color:#222}table{border-collapse:collapse;width:100%}'
        'th,td{border-bottom:1px solid #ddd;padding:6px 8px;text-align:left;vertical-align:top}'
        'th{background:#1f3a5f;color:#fff}tr.off{color:#888}td.sc{font-weight:bold;font-size:16px}'
        'tr.det td{border-bottom:2px solid #ccc;padding-top:0}details{margin:4px 0}summary{cursor:pointer;color:#1f3a5f}'
        '.baja{color:#a15c00}.id{color:#999;font-family:monospace}'
        'pre{white-space:pre-wrap;font:14px system-ui,sans-serif;background:#f6f8fa;padding:10px;max-width:800px}'
        '</style></head><body><h1>Ofertas vistas</h1><table><tr><th>Fecha</th><th>Punt.</th><th>Oferta</th>'
        '<th>Estado</th><th>Enlace</th><th>Motivo de la puntuación</th></tr>' + "".join(rows) +
        '</table></body></html>', encoding="utf-8")

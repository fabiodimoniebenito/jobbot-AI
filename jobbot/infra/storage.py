"""Persistencia: ofertas y huellas en SQLite (infra/db.py), historial en registro.csv y ofertas.html."""
import csv
import datetime as dt
import json
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, quote_plus
from xml.sax.saxutils import escape

from jobbot.config import LOG_FILE, OFFERS_HTML, OUT_DIR
from jobbot.domain import lugares
from jobbot.domain.links import job_id
from jobbot.domain.text import huella, identidad
from jobbot.infra import db

_TEXTO = ("empresa", "puesto", "ubicacion", "url", "motivo", "detalle", "carpeta")
_BORRADOR = ("seniority", "anios_requeridos", "info", "descripcion", "pdf", "carta", "email_contacto", "idioma", "huecos", "avisos",
             "perfil_cierre", "competencias", "adyacentes")
_LISTAS = ("huecos", "avisos", "competencias", "adyacentes", "encaje_competencias")
# esquema v3: se copian tal cual si vienen en la oferta
_EXTRA = ("fuente", "id_externo", "lat", "lon", "ciudad", "pais", "remoto", "salario_min", "salario_max", "publicada",
          "encaje_rapido", "analizada", "cv_id", "busqueda_id", "modalidad", "encaje_competencias")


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
        v = o.get(c)
        f[c] = json.dumps(v, ensure_ascii=False) if c in _LISTAS and v is not None else v
    f.update(lugares.ubicar(o))  # ciudad normalizada, país y modalidad, vengan de donde vengan (D54)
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


# "El encaje" en filtro, orden, colores y contadores: la puntuación del modelo si la hay, si no el encaje rápido (D54)
ENCAJE = "COALESCE(puntuacion, encaje_rapido, 0)"
NIVELES = {"alto": (70, 101), "medio": (40, 70), "bajo": (0, 40)}  # [desde, hasta)
_SIN_UBICACION = "(COALESCE(ciudad, '') = '' AND COALESCE(modalidad, '') != 'remoto')"
_ORDEN = {"fecha": "COALESCE(substr(publicada, 1, 10), fecha) DESC, rowid DESC",  # publicada; si falta, alta
          "puntuacion": "COALESCE(puntuacion, -1) DESC, fecha DESC",
          "encaje": f"{ENCAJE} DESC, fecha DESC, rowid DESC"}


@dataclass
class Filtros:
    """Filtros de la lista, los contadores de ubicación y el mapa: los tres usan `construir_filtro` y no se contradicen.
    Ubicación: las ciudades, "sin ubicación" y `remoto=True` se suman (Madrid + Remoto = las de Madrid y las remotas);
    `hibrido` se queda solo con las híbridas de lo demás; `paises` acota todo. `remoto=False` quita las remotas."""
    estado: str | None = None
    activas: bool = False
    borrador: bool = False  # con CV preparado y sin enviar ni descartar: «Para enviar» (D69)
    q: str | None = None
    encaje: tuple[str, ...] = ()
    min_encaje: int | None = None
    fuente: str | None = None
    busqueda_id: int | None = None
    bbox: tuple[float, float, float, float] | None = None
    en_mapa: bool | None = None
    ciudades: tuple[str, ...] = ()
    paises: tuple[str, ...] = ()
    sin_ubicacion: bool = False
    remoto: bool | None = None
    hibrido: bool = False


def _en(columna: str, valores, params: list) -> str:
    params += list(valores)
    return f"{columna} IN ({', '.join('?' * len(valores))})"


def construir_filtro(f: Filtros, sin_lugar: bool = False) -> tuple[str, list]:
    """WHERE y parámetros. `sin_lugar`: sin los filtros de ubicación (para contar cuántas hay en cada una)."""
    where, params = [], []
    if f.estado:
        where.append("estado = ?")
        params.append(f.estado)
    if f.activas or f.borrador:
        where.append("estado NOT LIKE 'descartada%' AND estado NOT LIKE 'enviada%'")
    if f.borrador:
        where.append("pdf IS NOT NULL")
    if f.q and f.q.strip():
        where.append("(puesto LIKE ? OR empresa LIKE ? OR ubicacion LIKE ? OR ciudad LIKE ? OR descripcion LIKE ?)")
        params += [f"%{f.q.strip()}%"] * 5
    if niveles := [NIVELES[n] for n in dict.fromkeys(f.encaje) if n in NIVELES]:
        where.append("(" + " OR ".join(f"({ENCAJE} >= ? AND {ENCAJE} < ?)" for _ in niveles) + ")")
        params += [x for rango in niveles for x in rango]
    if f.min_encaje is not None:
        where.append(f"{ENCAJE} >= ?")
        params.append(f.min_encaje)
    if f.fuente:
        where.append("fuente = ?")
        params.append(f.fuente)
    if f.busqueda_id is not None:
        where.append("busqueda_id = ?")
        params.append(f.busqueda_id)
    if f.bbox:
        oeste, sur, este, norte = f.bbox
        where.append("lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?")
        params += [sur, norte, oeste, este]
    if f.en_mapa is not None:
        where.append("lat IS NOT NULL" if f.en_mapa else "lat IS NULL")
    if not sin_lugar:
        _filtro_lugar(f, where, params)
    return (f"WHERE {' AND '.join(where)}" if where else ""), params


def _filtro_lugar(f: Filtros, where: list, params: list):
    if f.paises:
        where.append(_en("pais", [p.lower() for p in f.paises], params))
    sitios, resto = [], []
    if ciudades := list(dict.fromkeys(lugares.normalizar_ciudad(c) or c for c in f.ciudades)):
        sitios.append(_en("ciudad", ciudades, params))
    if f.sin_ubicacion:
        sitios.append(_SIN_UBICACION)
    if sitios:
        resto.append("(" + " OR ".join(sitios) + ")")
    if f.hibrido:
        resto.append("modalidad = 'hibrido'")
    if f.remoto is True:
        where.append(f"(({' AND '.join(resto)}) OR modalidad = 'remoto')" if resto else "modalidad = 'remoto'")
        return
    where += resto
    if f.remoto is False:
        where.append("COALESCE(modalidad, '') != 'remoto'")


def listar(f: Filtros, orden: str = "fecha", limite: int = 200, desplazamiento: int = 0) -> tuple[list[dict], int]:
    sql_where, params = construir_filtro(f)
    with db.lectura() as con:
        total = con.execute(f"SELECT COUNT(*) FROM ofertas {sql_where}", params).fetchone()[0]
        rows = con.execute(f"SELECT * FROM ofertas {sql_where} ORDER BY {_ORDEN.get(orden, _ORDEN['fecha'])} "
                           "LIMIT ? OFFSET ?", params + [limite, desplazamiento]).fetchall()
    return [_dict(r) for r in rows], total


def nivel(encaje: float | None) -> str:
    e = encaje or 0
    return next(n for n, (desde, hasta) in NIVELES.items() if desde <= e < hasta)


def puntos(f: Filtros, tope: int = 2000) -> tuple[list[dict], int]:
    """Lo justo para pintar el mapa (D57): las ofertas con posición que cumplen los filtros, las de mejor encaje
    primero si hay más que `tope`. Devuelve (puntos, total)."""
    sql_where, params = construir_filtro(f)
    y = "AND" if sql_where else "WHERE"
    with db.lectura() as con:
        total = con.execute(f"SELECT COUNT(*) FROM ofertas {sql_where} {y} lat IS NOT NULL AND lon IS NOT NULL",
                            params).fetchone()[0]
        rows = con.execute(
            f"SELECT huella, lat, lon, {ENCAJE} AS encaje, puesto, empresa FROM ofertas {sql_where} {y} "
            f"lat IS NOT NULL AND lon IS NOT NULL ORDER BY {_ORDEN['encaje']} LIMIT ?", params + [tope]).fetchall()
    return [{"id": r["huella"][:8], "lat": r["lat"], "lon": r["lon"], "encaje": round(r["encaje"]),
             "nivel": nivel(r["encaje"]), "titulo": f'{r["puesto"]} · {r["empresa"]}'.strip(" ·")} for r in rows], total


def ubicaciones(f: Filtros) -> dict:
    """Botones de ubicación con su número: con los demás filtros, pero sin los de ubicación. Cada número es lo que
    sale en la lista al pulsar solo ese botón."""
    sql_where, params = construir_filtro(f, sin_lugar=True)
    y = "AND" if sql_where else "WHERE"
    with db.lectura() as con:
        ciudades = con.execute(
            f"SELECT ciudad, MAX(pais) AS pais, COUNT(*) AS n FROM ofertas {sql_where} {y} COALESCE(ciudad, '') != '' "
            "GROUP BY ciudad ORDER BY n DESC, ciudad", params).fetchall()
        paises = con.execute(
            f"SELECT pais, COUNT(*) AS n FROM ofertas {sql_where} {y} COALESCE(pais, '') != '' "
            "GROUP BY pais ORDER BY n DESC, pais", params).fetchall()
        n = con.execute(
            "SELECT COUNT(*) AS total, "
            "COALESCE(SUM(modalidad = 'remoto'), 0) AS remoto, COALESCE(SUM(modalidad = 'hibrido'), 0) AS hibrido, "
            f"COALESCE(SUM({_SIN_UBICACION}), 0) AS sin_ubicacion FROM ofertas {sql_where}", params).fetchone()
    return {"ciudades": [dict(r) for r in ciudades], "paises": [dict(r) for r in paises], **dict(n)}


def consultar(estado: str | None = None, q: str | None = None, min_encaje: int | None = None,
              fuente: str | None = None, busqueda_id: int | None = None,
              bbox: tuple[float, float, float, float] | None = None, orden: str = "fecha",
              limite: int = 200, desplazamiento: int = 0, remoto: bool | None = None,
              en_mapa: bool | None = None, activas: bool = False) -> tuple[list[dict], int]:
    """Atajo de `listar` con los filtros de antes de D54. `bbox` = (oeste, sur, este, norte). Devuelve (filas, total)."""
    return listar(Filtros(estado=estado, q=q, min_encaje=min_encaje, fuente=fuente, busqueda_id=busqueda_id, bbox=bbox,
                          remoto=remoto, en_mapa=en_mapa, activas=activas), orden, limite, desplazamiento)


def huella_externa(fuente: str, id_externo: str) -> str | None:
    """Huella de una oferta ya guardada de esa fuente (p. ej. Adzuna), para no repetirla."""
    with db.lectura() as con:
        fila = con.execute("SELECT huella FROM ofertas WHERE fuente = ? AND id_externo = ?",
                           (fuente, id_externo)).fetchone()
    return fila["huella"] if fila else None


def identidades() -> set[str]:
    """`text.identidad` de todas las ofertas guardadas: el radar no guarda dos veces la misma oferta de dos fuentes."""
    with db.lectura() as con:
        rows = con.execute("SELECT empresa, puesto, ciudad, ubicacion FROM ofertas").fetchall()
    return {i for r in rows if (i := identidad(dict(r)))}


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


# lugar y país con que se geocodifica una oferta: la ciudad normalizada (o el texto si no la hay) y su país (o el de
# la búsqueda que la trajo)
_LUGAR = "COALESCE(NULLIF(o.ciudad, ''), NULLIF(o.ubicacion, ''))"
_PAIS = "COALESCE(NULLIF(o.pais, ''), (SELECT NULLIF(b.pais, '') FROM busquedas b WHERE b.id = o.busqueda_id))"
_SIN_COORDENADAS = (f"o.lat IS NULL AND {_LUGAR} IS NOT NULL AND COALESCE(o.remoto, 0) = 0 "
                    "AND COALESCE(o.modalidad, '') != 'remoto' AND o.estado NOT LIKE 'descartada%'")


def lugares_sin_coordenadas() -> list[dict]:
    """Ofertas con ubicación de texto pero sin lat/lon (Gmail, pegadas…), no remotas, agrupadas por (lugar, país):
    una sola consulta al geocodificador por grupo. De más a menos ofertas."""
    with db.lectura() as con:
        rows = con.execute(f"SELECT {_LUGAR} AS lugar, {_PAIS} AS pais, COUNT(*) AS n FROM ofertas o "
                           f"WHERE {_SIN_COORDENADAS} GROUP BY lugar, pais ORDER BY n DESC, lugar").fetchall()
    return [dict(r) for r in rows]


def poner_coordenadas_lugar(lugar: str, pais: str | None, lat: float, lon: float) -> int:
    """Pone la posición a todas las ofertas sin coordenadas de ese (lugar, país). Devuelve cuántas."""
    with db.transaccion() as con:
        return con.execute(f"UPDATE ofertas AS o SET lat = ?, lon = ? WHERE {_SIN_COORDENADAS} "
                           f"AND {_LUGAR} = ? AND {_PAIS} IS ?", (lat, lon, lugar, pais)).rowcount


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

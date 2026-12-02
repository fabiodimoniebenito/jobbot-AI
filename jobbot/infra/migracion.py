"""Paso único de los JSON antiguos a SQLite. Solo lee los JSON: no los borra ni los cambia."""
import datetime as dt
import hashlib
import re
import shutil
from pathlib import Path

from jobbot.config import DATA_DIR, LOG_FILE, OFFERS_FILE, PENDING_FILE, SEEN_FILE
from jobbot.domain.links import job_id
from jobbot.domain.text import huella
from jobbot.infra import db
from jobbot.infra.storage import fila_oferta, load_json, upsert_oferta


class MigracionError(Exception):
    pass


def hay_datos_antiguos() -> bool:
    return any(p.exists() for p in (OFFERS_FILE, PENDING_FILE, SEEN_FILE))


def falta_migrar() -> bool:
    """JSON antiguos y base vacía: usar jobbot sin migrar volvería a procesar (y pagar) todas las ofertas."""
    return hay_datos_antiguos() and db.vacia()


def _copia(forzar: bool) -> Path:
    base = DATA_DIR / f"copia_json_{dt.datetime.now():%Y%m%d_%H%M%S}"
    destino, n = base, 1
    while destino.exists():  # nunca sobrescribir una copia anterior
        destino, n = base.with_name(f"{base.name}_{n}"), n + 1
    destino.mkdir(parents=True)
    for p in (OFFERS_FILE, PENDING_FILE, SEEN_FILE, LOG_FILE):
        if p.exists():
            shutil.copy2(p, destino / p.name)
    if forzar and db.DB_FILE.exists():
        with db.lectura() as con:  # copia coherente aunque haya WAL
            con.execute("VACUUM INTO ?", (str(destino / db.DB_FILE.name),))
    return destino


def _fecha_carpeta(pdf: str) -> str | None:
    m = re.match(r"(\d{4})(\d{2})(\d{2})_", Path(pdf).parent.name) if pdf else None
    return "-".join(m.groups()) if m else None


def _huella_antigua(x: dict) -> str:
    # ofertas.json guarda la clave en claro ("none" si faltaba la empresa); su sha1 es la huella de vistas.json
    return hashlib.sha1(x["key"].encode()).hexdigest() if x.get("key") else huella(x)


def migrar(forzar: bool = False) -> str:
    if not hay_datos_antiguos():
        raise MigracionError("No hay datos JSON que migrar en data/.")
    if not db.vacia() and not forzar:
        raise MigracionError(f"{db.DB_FILE.name} ya tiene datos; no se toca. Con --forzar se vacía y se vuelve "
                             "a migrar desde los JSON (antes se copia la base actual).")

    ofertas = load_json(OFFERS_FILE, [])
    pendientes = load_json(PENDING_FILE, [])
    vistas = load_json(SEEN_FILE, [])
    copia = _copia(forzar)

    with db.transaccion() as con:  # todo o nada
        if forzar:
            con.execute("DELETE FROM ofertas")
            con.execute("DELETE FROM vistas")
        for x in ofertas:
            f = fila_oferta(x.get("estado") or "desconocido", x, x.get("detalle") or "")
            f.update(huella=_huella_antigua(x), fecha=x.get("fecha") or dt.date.today().isoformat(),
                     carpeta=x.get("carpeta") or "")
            upsert_oferta(con, f)
        for p in pendientes:  # pendientes.json manda: es lo que review enseñaría
            f = fila_oferta("pendiente", p, "")
            f["fecha"] = _fecha_carpeta(p.get("pdf")) or f["fecha"]
            upsert_oferta(con, f)
        con.executemany("INSERT OR IGNORE INTO vistas (huella) VALUES (?)", [(h,) for h in vistas])

        n_of = con.execute("SELECT COUNT(*) FROM ofertas").fetchone()[0]
        n_pend = con.execute("SELECT COUNT(*) FROM ofertas WHERE estado = 'pendiente' AND pdf IS NOT NULL").fetchone()[0]
        n_vis = con.execute("SELECT COUNT(*) FROM vistas").fetchone()[0]
        sin_borrador = [dict(r) for r in con.execute(
            "SELECT empresa, puesto FROM ofertas WHERE estado = 'pendiente' AND pdf IS NULL")]

    claves = {_huella_antigua(x) for x in ofertas}
    nuevas_de_pend = sum(1 for p in pendientes if huella(p) not in claves)
    lineas = [
        f"Copia de seguridad: {copia}",
        f"{'':18}{'JSON':>6}  {'base':>6}",
        f"{'Ofertas':18}{len(ofertas):>6}  {n_of:>6}" + (f"  (+{nuevas_de_pend} que solo estaban en pendientes.json)"
                                                         if nuevas_de_pend else ""),
        f"{'Borradores':18}{len(pendientes):>6}  {n_pend:>6}",
        f"{'Huellas (vistas)':18}{len(vistas):>6}  {n_vis:>6}  (incluye las de las ofertas)",
    ]
    if sin_borrador:
        lineas.append(f"\n{len(sin_borrador)} oferta(s) en estado 'pendiente' sin borrador en pendientes.json "
                      "(p. ej. duplicados que quitaste a mano). Siguen en la base, pero review no las enseña:")
        lineas += [f"  - {x['puesto']} @ {x['empresa']}" for x in sin_borrador]
    ids = [job_id(x.get("url")) for x in ofertas]
    lineas.append(f"\nOfertas con número de LinkedIn: {sum(1 for i in ids if i)}")
    lineas.append("Los JSON siguen en data/ sin cambios. jobbot ya no los usa; bórralos cuando lo compruebes.")
    return "\n".join(lineas)

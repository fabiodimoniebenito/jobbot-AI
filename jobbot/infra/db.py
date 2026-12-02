"""SQLite (data/jobbot.db). Transacciones cortas: si dos procesos coinciden, el segundo espera en vez de pisar al primero."""
import sqlite3
from contextlib import contextmanager

from jobbot.config import DB_FILE


ESQUEMA = """
CREATE TABLE IF NOT EXISTS ofertas (
    huella            TEXT PRIMARY KEY,  -- sha1 de empresa|puesto|url (domain.text.huella)
    fecha             TEXT NOT NULL,
    empresa           TEXT NOT NULL DEFAULT '',
    puesto            TEXT NOT NULL DEFAULT '',
    ubicacion         TEXT NOT NULL DEFAULT '',
    url               TEXT NOT NULL DEFAULT '',
    job_id            TEXT,              -- número de oferta de LinkedIn, para no repetirla
    puntuacion        INTEGER,
    motivo            TEXT NOT NULL DEFAULT '',
    estado            TEXT NOT NULL,
    detalle           TEXT NOT NULL DEFAULT '',
    seniority         TEXT,
    anios_requeridos  INTEGER,
    -- borrador (solo si pasó el filtro)
    carpeta           TEXT NOT NULL DEFAULT '',
    pdf               TEXT,
    carta             TEXT,
    email_contacto    TEXT,
    idioma            TEXT,
    huecos            TEXT,              -- listas en JSON
    avisos            TEXT,
    perfil_cierre     TEXT,              -- adaptación del CV: permite rehacer el PDF sin llamar al modelo
    competencias      TEXT,
    adyacentes        TEXT,
    actualizada       TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS ofertas_job_id ON ofertas(job_id);
CREATE INDEX IF NOT EXISTS ofertas_estado ON ofertas(estado);

CREATE TABLE IF NOT EXISTS vistas (
    huella TEXT PRIMARY KEY,
    fecha  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
"""


# Cada cambio de esquema es un paso nuevo al final; nunca se edita uno ya publicado
MIGRACIONES = [
    ESQUEMA,
    # 2: nivel de información (fallo nº 2) y descripción usada para la carta
    "ALTER TABLE ofertas ADD COLUMN info TEXT; ALTER TABLE ofertas ADD COLUMN descripcion TEXT;",
]
VERSION = len(MIGRACIONES)


def conectar() -> sqlite3.Connection:
    DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_FILE, timeout=60, isolation_level=None)  # transacciones explícitas
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")  # lectores y escritor a la vez
    con.execute("PRAGMA foreign_keys=ON")
    if con.execute("PRAGMA user_version").fetchone()[0] < VERSION:
        _actualizar(con)
    return con


def _actualizar(con: sqlite3.Connection):
    con.execute("BEGIN IMMEDIATE")
    try:
        # se vuelve a leer dentro del bloqueo: otro proceso puede haber actualizado mientras esperábamos
        version = con.execute("PRAGMA user_version").fetchone()[0]
        for n, paso in enumerate(MIGRACIONES[version:], start=version + 1):
            for sentencia in filter(str.strip, paso.split(";")):
                con.execute(sentencia)
            con.execute(f"PRAGMA user_version={n}")
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise


@contextmanager
def transaccion():
    """BEGIN IMMEDIATE toma el bloqueo de escritura al empezar: o se hace todo o nada."""
    con = conectar()
    try:
        con.execute("BEGIN IMMEDIATE")
        yield con
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise
    finally:
        con.close()


@contextmanager
def lectura():
    con = conectar()
    try:
        yield con
    finally:
        con.close()


def vacia() -> bool:
    if not DB_FILE.exists():
        return True
    with lectura() as con:
        return not (con.execute("SELECT 1 FROM ofertas LIMIT 1").fetchone()
                    or con.execute("SELECT 1 FROM vistas LIMIT 1").fetchone())

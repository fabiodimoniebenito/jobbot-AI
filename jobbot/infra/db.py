"""SQLite (data/jobbot.db). Transacciones cortas: si dos procesos coinciden, el segundo espera en vez de pisar al primero."""
import datetime as dt
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from jobbot.config import DB_FILE
from jobbot.domain import lugares
from jobbot.infra.cerrojo import bloquear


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
    # 3: base de la web (docs/PLAN_WEB.md): fuente y ubicación de cada oferta, CVs, búsquedas del radar, tareas
    """
    ALTER TABLE ofertas ADD COLUMN fuente TEXT;            -- gmail, manual, adzuna... (NULL = anterior a v3)
    ALTER TABLE ofertas ADD COLUMN id_externo TEXT;        -- id de la oferta en su fuente
    ALTER TABLE ofertas ADD COLUMN lat REAL;
    ALTER TABLE ofertas ADD COLUMN lon REAL;
    ALTER TABLE ofertas ADD COLUMN ciudad TEXT;
    ALTER TABLE ofertas ADD COLUMN pais TEXT;
    ALTER TABLE ofertas ADD COLUMN remoto INTEGER;         -- 1 remoto, 0 presencial/híbrido, NULL desconocido
    ALTER TABLE ofertas ADD COLUMN salario_min REAL;
    ALTER TABLE ofertas ADD COLUMN salario_max REAL;
    ALTER TABLE ofertas ADD COLUMN publicada TEXT;
    ALTER TABLE ofertas ADD COLUMN encaje_rapido INTEGER;  -- 0-100, calculado en Python (D25)
    ALTER TABLE ofertas ADD COLUMN analizada INTEGER;      -- 1 si la puntuó el modelo
    ALTER TABLE ofertas ADD COLUMN cv_id INTEGER;          -- CV con el que se preparó el borrador
    ALTER TABLE ofertas ADD COLUMN busqueda_id INTEGER;
    CREATE INDEX IF NOT EXISTS ofertas_fuente ON ofertas(fuente, id_externo);
    CREATE INDEX IF NOT EXISTS ofertas_geo ON ofertas(lat, lon);

    CREATE TABLE IF NOT EXISTS cvs (
        id          INTEGER PRIMARY KEY,
        nombre      TEXT NOT NULL,
        idioma      TEXT NOT NULL DEFAULT 'es',
        datos       TEXT NOT NULL,                         -- JSON con el formato de cv_base.json
        origen      TEXT NOT NULL,                         -- maestro | subido | formulario
        confirmado  INTEGER NOT NULL DEFAULT 0,            -- D29: no se usa hasta que el usuario lo confirma
        por_defecto INTEGER NOT NULL DEFAULT 0,
        creado      TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        actualizado TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    CREATE TABLE IF NOT EXISTS busquedas (
        id               INTEGER PRIMARY KEY,
        nombre           TEXT NOT NULL,
        palabras         TEXT NOT NULL,
        lugar            TEXT,
        pais             TEXT,
        radio_km         INTEGER,
        remoto           INTEGER NOT NULL DEFAULT 0,
        fuentes          TEXT,                             -- JSON: ["adzuna", ...]
        cv_id            INTEGER REFERENCES cvs(id),
        activa           INTEGER NOT NULL DEFAULT 1,
        ultima_ejecucion TEXT,
        creada           TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    CREATE TABLE IF NOT EXISTS geocache (
        lugar  TEXT PRIMARY KEY,                           -- texto normalizado (lat NULL = no encontrado, D28)
        lat    REAL,
        lon    REAL,
        fuente TEXT,
        creado TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    CREATE TABLE IF NOT EXISTS tareas (
        id          INTEGER PRIMARY KEY,
        tipo        TEXT NOT NULL,
        estado      TEXT NOT NULL DEFAULT 'pendiente',     -- pendiente | en_curso | hecha | error
        progreso    INTEGER NOT NULL DEFAULT 0,
        mensajes    TEXT NOT NULL DEFAULT '[]',
        resultado   TEXT,
        error       TEXT,
        creada      TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        actualizada TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    """,
    # 4: filtros de la lista por ubicación y encaje (D54)
    """
    ALTER TABLE ofertas ADD COLUMN modalidad TEXT;            -- presencial | hibrido | remoto (NULL = no se sabe)
    ALTER TABLE ofertas ADD COLUMN encaje_competencias TEXT;  -- JSON: competencias del CV que vio el encaje rápido
    CREATE INDEX IF NOT EXISTS ofertas_ciudad ON ofertas(ciudad);
    CREATE INDEX IF NOT EXISTS ofertas_encaje ON ofertas(COALESCE(puntuacion, encaje_rapido));
    CREATE INDEX IF NOT EXISTS ofertas_publicada ON ofertas(publicada);
    """,
    # 5: ciudad, país y modalidad de las ofertas anteriores (es Python: hay que normalizar el texto)
    lambda con: _rellenar_ubicacion(con),
    # 6: páginas de empleo de empresas elegidas (Greenhouse, Lever, Ashby, Personio, D61)
    """
    CREATE TABLE IF NOT EXISTS empresas (
        id               INTEGER PRIMARY KEY,
        nombre           TEXT NOT NULL,
        ats              TEXT NOT NULL,            -- greenhouse | lever | ashby | personio
        token            TEXT NOT NULL,            -- lo que identifica la página en esa plataforma
        activa           INTEGER NOT NULL DEFAULT 1,
        ultima_ejecucion TEXT,
        creada           TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        UNIQUE (ats, token)
    );
    """,
    # 7: ajustes hechos desde la web; mandan sobre el .env. Los secretos van cifrados (D62)
    """
    CREATE TABLE IF NOT EXISTS ajustes (
        clave       TEXT PRIMARY KEY,
        valor       TEXT NOT NULL,
        secreto     INTEGER NOT NULL DEFAULT 0,   -- 1 = valor cifrado con infra.cifrado
        actualizado TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    """,
    # 8: rondas Pre-Seed y Seed de Tech.eu Funding Explorer (fase Semilla, D87)
    """
    CREATE TABLE IF NOT EXISTS rondas (
        id              TEXT PRIMARY KEY,         -- id de la ronda en Tech.eu
        fecha           TEXT NOT NULL,            -- AAAA-MM-DD
        etapa           TEXT NOT NULL,            -- Pre-Seed | Seed
        importe_eur     INTEGER,                  -- NULL = no publicado
        importe         INTEGER,                  -- en la moneda original
        moneda          TEXT,
        inversores      TEXT,                     -- JSON: lista de nombres
        empresa_id      TEXT NOT NULL,            -- id de la empresa en Tech.eu
        empresa         TEXT NOT NULL,
        pais            TEXT,                     -- como lo escribe Tech.eu (Spain, UK…)
        ciudad          TEXT,
        sectores        TEXT,                     -- JSON
        url             TEXT NOT NULL,            -- página de la ronda en Tech.eu (atribución CC BY)
        empresa_url     TEXT,                     -- página de la empresa en Tech.eu
        web             TEXT,                     -- web de la empresa, al buscar su página de empleo
        ats             TEXT,                     -- greenhouse | lever | ashby | personio | teamtailor, si se encontró
        ats_token       TEXT,
        empleo_buscado  TEXT,                     -- cuándo se buscó su página de empleo (NULL = nunca)
        estado          TEXT NOT NULL DEFAULT 'nueva',  -- nueva | descartada
        alta            TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    CREATE INDEX IF NOT EXISTS rondas_fecha ON rondas(fecha);
    CREATE INDEX IF NOT EXISTS rondas_empresa ON rondas(empresa_id);
    """,
    # 9: la búsqueda propia de una empresa vigilada (D89): con ella, sus ofertas ya no dependen de las búsquedas
    # generales. NULL en las búsquedas de Adzuna y Jooble
    """
    ALTER TABLE busquedas ADD COLUMN empresa_id INTEGER REFERENCES empresas(id);
    CREATE INDEX IF NOT EXISTS busquedas_empresa ON busquedas(empresa_id);
    """,
    # 10: varios procesos sobre la misma base (D91): la web, la CLI y el MCP. Cada tarea guarda la instancia que la
    # lanzó (al arrancar, un proceso solo cierra las de instancias muertas) y una oferta en preparación se reserva
    # aquí y no en la memoria de un proceso
    """
    ALTER TABLE tareas ADD COLUMN instancia TEXT;
    CREATE TABLE IF NOT EXISTS reservas (
        huella     TEXT PRIMARY KEY,                       -- la oferta que se está preparando
        instancia  TEXT NOT NULL,                          -- el proceso que la prepara
        desde      TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    """,
]
VERSION = len(MIGRACIONES)


def _rellenar_ubicacion(con: sqlite3.Connection):
    """Deduce ciudad, país y modalidad de lo guardado. Solo escribe lo que se sabe: un dato desconocido no borra nada."""
    filas = con.execute("SELECT huella, ubicacion, puesto, descripcion, ciudad, pais, remoto, modalidad "
                        "FROM ofertas").fetchall()
    for f in filas:
        u = lugares.ubicar(dict(f))
        con.execute("UPDATE ofertas SET ciudad = COALESCE(?, ciudad), pais = COALESCE(?, pais), "
                    "modalidad = COALESCE(?, modalidad), remoto = COALESCE(?, remoto) WHERE huella = ?",
                    (u["ciudad"], u["pais"], u["modalidad"], u["remoto"], f["huella"]))


class NoEncontrado(ValueError):
    """Lo buscado no existe (la API lo traduce a 404)."""


def conectar() -> sqlite3.Connection:
    DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_FILE, timeout=60, isolation_level=None)  # transacciones explícitas
    try:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        if con.execute("PRAGMA user_version").fetchone()[0] < VERSION:
            # VACUUM INTO no admite una transacción SQLite. El SO suelta este cerrojo al cerrar el archivo.
            with DB_FILE.with_suffix(DB_FILE.suffix + ".lock").open("a+b") as archivo:
                while not bloquear(archivo):
                    time.sleep(0.05)
                version = con.execute("PRAGMA user_version").fetchone()[0]
                if version < VERSION:
                    con.execute("PRAGMA journal_mode=WAL")
                    if version > 0:  # base con datos: copia antes de tocar el esquema (D32)
                        _copia(con, version)
                    _actualizar(con)
        else:
            con.execute("PRAGMA journal_mode=WAL")  # lectores y escritor a la vez
        return con
    except BaseException:
        con.close()
        raise


def _copia(con: sqlite3.Connection, version: int):
    destino = DB_FILE.parent / "copias" / f"{DB_FILE.stem}_v{version}_{dt.datetime.now():%Y%m%d_%H%M%S_%f}.db"
    destino.parent.mkdir(parents=True, exist_ok=True)
    # Solo se publica la copia completa. Si falla el VACUUM, el próximo arranque puede volver a hacerlo.
    with TemporaryDirectory(dir=destino.parent) as temporal:
        copia = Path(temporal) / destino.name
        con.execute("VACUUM INTO ?", (str(copia),))
        copia.replace(destino)


def _actualizar(con: sqlite3.Connection):
    con.execute("BEGIN IMMEDIATE")
    try:
        # se vuelve a leer dentro del bloqueo: otro proceso puede haber actualizado mientras esperábamos
        version = con.execute("PRAGMA user_version").fetchone()[0]
        for n, paso in enumerate(MIGRACIONES[version:], start=version + 1):
            if callable(paso):  # paso de datos en Python, dentro de la misma transacción
                paso(con)
            else:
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

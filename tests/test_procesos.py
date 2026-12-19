"""Varios procesos sobre la misma base (D91): la web, la CLI y el MCP no se cierran las tareas ni se pisan las
reservas. El otro proceso es un subproceso real que coge su cerrojo como lo haría jobbot."""
import os
import sqlite3
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from jobbot import config
from jobbot.infra import db, instancia, reservas, tareas
from jobbot.services import agente, pipeline

ROOT = Path(__file__).resolve().parent.parent
OTRO = """
import sys
from pathlib import Path
from jobbot.infra import instancia
instancia.CARPETA = Path(sys.argv[1])
print(instancia.actual(), flush=True)
sys.stdin.read()
"""


@pytest.fixture
def otro_proceso(tmp_path):
    """Lanza otro proceso de jobbot con su instancia en la misma carpeta; devuelve (id, proceso)."""
    lanzados = []

    def lanzar():
        entorno = {**os.environ, "JOBBOT_DATA": str(tmp_path / "datos_otro")}
        p = subprocess.Popen([sys.executable, "-c", OTRO, str(instancia.CARPETA)], cwd=ROOT, env=entorno,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        lanzados.append(p)
        return p.stdout.readline().strip(), p

    yield lanzar
    for p in lanzados:
        p.kill()
        p.wait(timeout=10)


def _tarea_de(id_instancia: str) -> int:
    with db.transaccion() as con:
        return con.execute("INSERT INTO tareas (tipo, estado, instancia) VALUES ('radar', 'en_curso', ?)",
                           (id_instancia,)).lastrowid


def test_la_tarea_de_otro_proceso_vivo_sigue_y_la_de_uno_muerto_se_cierra(otro_proceso):
    vivo, _ = otro_proceso()
    muerto, p = otro_proceso()
    t_viva, t_muerta = _tarea_de(vivo), _tarea_de(muerto)
    p.kill()  # muere sin limpiar: su .lock se queda, pero ya nadie lo tiene
    p.wait(timeout=10)

    assert instancia.viva(vivo) and not instancia.viva(muerto)
    assert tareas.cerrar_interrumpidas() == 1
    assert tareas.obtener(t_viva)["estado"] == "en_curso"
    assert tareas.obtener(t_muerta)["estado"] == "error"
    assert not (instancia.CARPETA / f"{muerto}.lock").exists()  # su rastro se borra


def test_el_proceso_que_sale_bien_borra_su_cerrojo(otro_proceso):
    id_, p = otro_proceso()
    p.stdin.close()
    p.wait(timeout=10)
    assert not (instancia.CARPETA / f"{id_}.lock").exists() and not instancia.viva(id_)


def test_instancia_rara_no_se_busca_fuera_de_la_carpeta():
    assert not instancia.viva("../../jobbot")
    assert not instancia.viva(None)


def test_reserva_de_otro_proceso_vivo_impide_preparar_y_la_de_uno_muerto_no(otro_proceso):
    vivo, _ = otro_proceso()
    muerto, p = otro_proceso()
    with db.transaccion() as con:
        con.execute("INSERT INTO reservas (huella, instancia) VALUES ('a', ?), ('b', ?)", (vivo, muerto))
    p.kill()
    p.wait(timeout=10)

    assert reservas.reservada("a") and pipeline.preparando("a")
    with pytest.raises(ValueError, match="ya se está preparando"):
        reservas.reservar("a")
    assert not reservas.reservada("b")
    reservas.reservar("b")  # la del muerto se puede tomar
    assert reservas.reservada("b")
    reservas.liberar("a")  # la de otro proceso no se suelta desde aquí
    assert reservas.reservada("a")


def test_arrancar_el_agente_no_cierra_las_tareas_de_la_web(otro_proceso):
    web, _ = otro_proceso()
    t = _tarea_de(web)
    assert agente.arrancar()["cerradas"] == 0
    assert tareas.obtener(t)["estado"] == "en_curso"


def test_migracion_10_sobre_una_base_v9(monkeypatch, tmp_path):
    ruta = tmp_path / "v9.db"
    monkeypatch.setattr(db, "DB_FILE", ruta)
    con = sqlite3.connect(ruta, isolation_level=None)
    for n, paso in enumerate(db.MIGRACIONES[:9], start=1):
        if callable(paso):
            paso(con)
        else:
            for s in filter(str.strip, paso.split(";")):
                con.execute(s)
        con.execute(f"PRAGMA user_version={n}")
    con.execute("INSERT INTO tareas (tipo, estado) VALUES ('radar', 'en_curso'), ('scan', 'hecha')")
    con.close()

    assert tareas.cerrar_interrumpidas() == 1  # la de antes de v10 no tiene dueño: murió con su proceso
    with db.lectura() as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == db.VERSION >= 10
        assert [f["estado"] for f in c.execute("SELECT estado FROM tareas ORDER BY id")] == ["error", "hecha"]
        assert c.execute("SELECT COUNT(*) FROM reservas").fetchone()[0] == 0
    assert list((tmp_path / "copias").glob("v9_v9_*.db"))  # copia antes de cambiar el esquema


def test_arranques_concurrentes_solo_hacen_una_copia(monkeypatch, tmp_path):
    with sqlite3.connect(db.DB_FILE, autocommit=True) as con:
        con.executescript(db.ESQUEMA + "PRAGMA user_version=1;")
    copiando, ocupado, seguir = threading.Event(), threading.Event(), threading.Event()
    copiar, bloquear = db._copia, db.bloquear

    def copia(con, version):
        assert not con.in_transaction
        copiando.set()
        assert seguir.wait(5)
        copiar(con, version)

    def intentar_bloquear(archivo):
        obtenido = bloquear(archivo)
        if not obtenido:
            ocupado.set()
        return obtenido

    def version():
        with db.lectura() as con:
            return con.execute("PRAGMA user_version").fetchone()[0]

    monkeypatch.setattr(db, "_copia", copia)
    monkeypatch.setattr(db, "bloquear", intentar_bloquear)
    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        primero = ejecutor.submit(version)
        try:
            assert copiando.wait(5)
            segundo = ejecutor.submit(version)
            assert ocupado.wait(5)
        finally:
            seguir.set()
        assert primero.result(5) == segundo.result(5) == db.VERSION
    [copia_previa] = (tmp_path / "copias").glob("*.db")
    with sqlite3.connect(copia_previa) as con:
        assert con.execute("PRAGMA user_version").fetchone()[0] == 1


def test_se_puede_reintentar_una_migracion_tras_fallar_la_copia(monkeypatch, tmp_path):
    with sqlite3.connect(db.DB_FILE, autocommit=True) as con:
        con.executescript(db.ESQUEMA + "PRAGMA user_version=1;")
    copiar = db._copia

    def fallar_copia(con, version):
        raise OSError("falló la copia")

    monkeypatch.setattr(db, "_copia", fallar_copia)
    with pytest.raises(OSError, match="falló la copia"):
        db.conectar()
    monkeypatch.setattr(db, "_copia", copiar)
    with db.lectura() as con:
        assert con.execute("PRAGMA user_version").fetchone()[0] == db.VERSION
    assert len(list((tmp_path / "copias").glob("*.db"))) == 1


# --- rutas de los datos (D91) ---------------------------------------------------------------------------------------

def test_carpeta_de_datos():
    casa = Path("/casa")
    assert config.carpeta_datos(True, {}) == config.BASE / "data"
    assert config.carpeta_datos(False, {"JOBBOT_DATA": "/otra"}) == Path("/otra")
    assert config.carpeta_datos(True, {"JOBBOT_DATA": "/otra"}) == Path("/otra")
    assert config.carpeta_datos(False, {"LOCALAPPDATA": r"C:\U\AppData\Local"}, "win32", casa) == \
        Path(r"C:\U\AppData\Local") / "jobbot"
    assert config.carpeta_datos(False, {}, "linux", casa) == casa / ".local" / "share" / "jobbot"
    assert config.carpeta_datos(False, {"XDG_DATA_HOME": "/x"}, "linux", casa) == Path("/x") / "jobbot"


def test_jobbot_arranca_sin_cv_base(tmp_path):
    """Instalado no hay cv_base.json: se importa todo y lo que necesita CV lo pide con un error claro."""
    codigo = """
from jobbot.domain import cv
from jobbot.infra import cvs
from jobbot.services import agente, radar, primeros_pasos
assert cv.CV is None
try:
    cvs.para_preparar(None)
except ValueError as ex:
    print("ERROR:", ex)
print([p["hecho"] for p in primeros_pasos.comprobar()["pasos"] if p["id"] == "cv"])
"""
    entorno = {**os.environ, "CV_FILE": str(tmp_path / "no_existe.json"), "JOBBOT_DATA": str(tmp_path / "datos")}
    r = subprocess.run([sys.executable, "-c", codigo], cwd=ROOT, env=entorno, capture_output=True, text=True,
                       timeout=60)
    assert r.returncode == 0, r.stderr
    assert "ERROR:" in r.stdout and "[False]" in r.stdout

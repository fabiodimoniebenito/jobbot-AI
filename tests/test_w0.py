"""W0: esquema v3 con copia previa, CVs en la base, tareas en segundo plano y acciones sobre borradores."""
import sqlite3

import pytest

from jobbot.domain.cv import CV
from jobbot.infra import cvs, db, storage, tareas
from jobbot.services import acciones
from jobbot.services import tareas as servicio_tareas


@pytest.fixture
def base(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "jobbot.db")
    monkeypatch.setattr(storage, "OFFERS_HTML", tmp_path / "ofertas.html")
    monkeypatch.setattr(storage, "OUT_DIR", tmp_path / "salidas")
    monkeypatch.setattr(storage, "LOG_FILE", tmp_path / "registro.csv")
    return tmp_path


# --- esquema -----------------------------------------------------------------------------------------------------

def test_sin_punto_y_coma_en_comentarios_sql():
    # _actualizar separa sentencias por ";": uno dentro de un comentario partiría una sentencia
    for paso in filter(lambda p: isinstance(p, str), db.MIGRACIONES):
        for linea in paso.splitlines():
            assert ";" not in linea.partition("--")[2], linea


def test_base_v2_se_copia_y_se_actualiza_sin_perder_filas(base):
    con = sqlite3.connect(base / "jobbot.db")
    con.executescript(db.MIGRACIONES[0])
    for s in db.MIGRACIONES[1].split(";"):
        if s.strip():
            con.execute(s)
    con.execute("PRAGMA user_version=2")
    con.execute("INSERT INTO ofertas (huella, fecha, estado, info) VALUES ('abc', '2026-12-01', 'apta', 'alta')")
    con.commit()
    con.close()

    [x] = storage.ofertas()
    assert x["huella"] == "abc" and x["info"] == "alta" and x["fuente"] is None
    [copia] = (base / "copias").glob("jobbot_v2_*.db")
    viejo = sqlite3.connect(copia)
    assert viejo.execute("PRAGMA user_version").fetchone()[0] == 2  # la copia es la base de antes
    assert viejo.execute("SELECT COUNT(*) FROM ofertas").fetchone()[0] == 1
    viejo.close()
    with db.lectura() as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == db.VERSION
        tablas = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"cvs", "busquedas", "geocache", "tareas"} <= tablas


def test_base_nueva_no_hace_copia(base):
    storage.ofertas()
    assert not (base / "copias").exists()


def test_columnas_nuevas_se_guardan(base):
    storage.record_offer("apta", {"empresa": "Acme", "puesto": "Backend", "url": "https://x.test/1", "fuente": "adzuna",
                                  "id_externo": "42", "lat": 40.4, "lon": -3.7, "remoto": 0, "encaje_rapido": 70})
    storage.record_offer("descartada por mí", {"empresa": "Acme", "puesto": "Backend", "url": "https://x.test/1"})
    [x] = storage.ofertas()
    assert (x["fuente"], x["id_externo"], x["lat"], x["remoto"], x["encaje_rapido"]) == ("adzuna", "42", 40.4, 0, 70)


# --- CVs ---------------------------------------------------------------------------------------------------------

def test_maestro_se_sincroniza(base):
    i = cvs.sincronizar_maestro(CV)
    assert cvs.sincronizar_maestro(CV) == i and cvs.maestro_id() == i
    [m] = cvs.listar()
    assert m["origen"] == "maestro" and m["confirmado"] == 1 and m["por_defecto"] == 1 and m["datos"] == CV
    cambiado = {**CV, "perfil_cierre": "Otra frase."}
    cvs.sincronizar_maestro(cambiado)
    assert cvs.obtener(i)["datos"]["perfil_cierre"] == "Otra frase."
    with pytest.raises(ValueError):
        cvs.obtener(999)


# --- tareas ------------------------------------------------------------------------------------------------------

def test_tarea_correcta_guarda_progreso_y_resultado(base):
    def trabajo(n, informar):
        for i in range(n):
            informar(f"paso {i}", progreso=(i + 1) * 100 // n)
        return {"hechos": n}

    t = servicio_tareas.esperar(servicio_tareas.lanzar("prueba", trabajo, 3), timeout=10)
    assert t["estado"] == "hecha" and t["progreso"] == 100
    assert t["mensajes"] == ["paso 0", "paso 1", "paso 2"] and t["resultado"] == {"hechos": 3}


def test_tarea_que_falla_queda_en_error(base):
    def trabajo(informar):
        raise RuntimeError("se rompió")

    t = servicio_tareas.esperar(servicio_tareas.lanzar("prueba", trabajo), timeout=10)
    assert t["estado"] == "error" and "se rompió" in t["error"]


def test_cerrar_interrumpidas(base):
    """Solo se cierran las de procesos que ya no existen (D91): las de este proceso siguen en curso."""
    mia, vieja, muerta = tareas.crear("scan"), tareas.crear("radar"), tareas.crear("carta")
    with db.transaccion() as con:
        con.execute("UPDATE tareas SET instancia = NULL WHERE id = ?", (vieja,))  # de antes de la v10
        con.execute("UPDATE tareas SET instancia = '0123456789abcdef' WHERE id = ?", (muerta,))  # sin cerrojo
    assert tareas.cerrar_interrumpidas() == 2
    assert tareas.obtener(mia)["estado"] == "en_curso"
    assert tareas.obtener(vieja)["estado"] == tareas.obtener(muerta)["estado"] == "error"


# --- acciones sobre borradores -----------------------------------------------------------------------------------

@pytest.fixture
def borrador(base, monkeypatch):
    enviados = []
    monkeypatch.setattr(acciones, "send_mail", lambda o: enviados.append(o))
    carpeta = base / "salidas" / "20261202_acme_backend"
    carpeta.mkdir(parents=True)
    (carpeta / "carta.txt").write_text("Carta original", encoding="utf-8")
    storage.record_offer("pendiente", {"empresa": "Acme", "puesto": "Backend", "url": "https://x.test/1",
                                       "pdf": str(carpeta / "CV.pdf"), "carta": "Carta original",
                                       "email_contacto": "rrhh@acme.test"})
    return storage.ofertas()[0]["huella"][:8], carpeta, enviados


def test_guardar_carta_escribe_archivo_y_base(borrador):
    ident, carpeta, _ = borrador
    acciones.guardar_carta(ident, "  Carta nueva  ")
    assert (carpeta / "carta.txt").read_text(encoding="utf-8") == "Carta nueva"
    [x] = storage.ofertas()
    assert x["carta"] == "Carta nueva" and x["estado"] == "pendiente"
    with pytest.raises(ValueError):
        acciones.guardar_carta(ident, "   ")


def test_enviar_exige_confirmacion_y_usa_carta_txt(borrador):
    ident, carpeta, enviados = borrador
    with pytest.raises(ValueError, match="confirmación"):
        acciones.enviar(ident)
    with pytest.raises(ValueError):
        acciones.enviar(ident, confirmar="si")  # solo True vale
    assert enviados == []
    (carpeta / "carta.txt").write_text("Retocada a mano", encoding="utf-8")
    acciones.enviar(ident, confirmar=True)
    assert [e["carta"] for e in enviados] == ["Retocada a mano"]
    assert storage.ofertas()[0]["estado"] == "enviada"
    with pytest.raises(ValueError, match="ya está"):
        acciones.descartar(ident)


def test_enviar_sin_email_o_sin_borrador(base, monkeypatch):
    monkeypatch.setattr(acciones, "send_mail", lambda o: pytest.fail("no debe enviar"))
    storage.record_offer("apta", {"empresa": "Beta", "puesto": "Dev", "url": "", "email_contacto": "a@b.test"})
    storage.record_offer("pendiente", {"empresa": "Gamma", "puesto": "Dev", "url": "", "pdf": str(base / "x" / "CV.pdf")})
    ids = {x["empresa"]: x["huella"][:8] for x in storage.ofertas()}
    with pytest.raises(ValueError, match="borradores preparados"):
        acciones.enviar(ids["Beta"], confirmar=True)
    with pytest.raises(ValueError, match="email"):
        acciones.enviar(ids["Gamma"], confirmar=True)


def test_descartar_y_enviada_a_mano(borrador):
    ident, _, enviados = borrador
    acciones.enviada_a_mano(ident)
    assert storage.ofertas()[0]["estado"] == "enviada a mano" and enviados == []


def test_no_envia_a_un_contacto_con_varias_direcciones(base, monkeypatch):
    """D84: una oferta guardada antes de validar el contacto no se envía, ni por acciones ni por send_mail."""
    from jobbot.infra import gmail

    monkeypatch.setattr(acciones, "send_mail", lambda o: pytest.fail("no debe enviar"))
    carpeta = base / "salidas" / "20261202_acme_backend"
    carpeta.mkdir(parents=True)
    (carpeta / "carta.txt").write_text("Carta", encoding="utf-8")
    storage.record_offer("pendiente", {"empresa": "Acme", "puesto": "Backend", "url": "https://x.test/1",
                                       "pdf": str(carpeta / "CV.pdf"), "carta": "Carta",
                                       "email_contacto": "rrhh@acme.test, otro@malo.test"})
    with pytest.raises(ValueError, match="una sola dirección"):
        acciones.enviar(storage.ofertas()[0]["huella"][:8], confirmar=True)
    with pytest.raises(gmail.GmailError):
        gmail.send_mail({"email_contacto": "rrhh@acme.test\nBcc: otro@malo.test"})

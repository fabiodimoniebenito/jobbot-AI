"""Gmail en la web (W4.2): estado, prueba de conexión, errores con mensaje y leer alertas con progreso."""
import imaplib

import pytest
from fastapi.testclient import TestClient

from jobbot.infra import gmail, storage
from jobbot.services import gmail as servicio_gmail
from jobbot.services import pipeline, tareas
from jobbot.web import app as web
from test_gmail import FakeIMAP


@pytest.fixture
def cuenta(monkeypatch, tmp_path):
    FakeIMAP.conexiones = []
    monkeypatch.setenv("GMAIL_USER", "x@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "abcdabcdabcdabcd")
    monkeypatch.setattr(gmail.imaplib, "IMAP4_SSL", FakeIMAP)
    monkeypatch.setattr(storage, "OFFERS_HTML", tmp_path / "ofertas.html")
    monkeypatch.setattr(storage, "LOG_FILE", tmp_path / "registro.csv")


def test_sin_cuenta_es_un_error_con_mensaje():
    with pytest.raises(gmail.GmailError, match="Faltan GMAIL_USER"):
        gmail.probar()
    assert servicio_gmail.estado() == {"configurado": False, "cuenta": None, "etiqueta": "ofertas"}


def test_cuenta_rechazada(cuenta, monkeypatch):
    def login(self, *a):
        raise imaplib.IMAP4.error("[AUTHENTICATIONFAILED] Invalid credentials")
    monkeypatch.setattr(FakeIMAP, "login", login)
    r = servicio_gmail.probar()
    assert not r["ok"] and "contraseña de aplicación" in r["mensaje"]


def test_etiqueta_que_no_existe(cuenta, monkeypatch):
    monkeypatch.setattr(FakeIMAP, "select", lambda self, *a, **k: ("NO", [b"no existe"]))
    assert "No existe la etiqueta" in servicio_gmail.probar()["mensaje"]


def test_probar_no_marca_nada_y_abre_en_solo_lectura(cuenta, monkeypatch):
    abiertas = []
    monkeypatch.setattr(FakeIMAP, "select", lambda self, buzon, readonly=False: (abiertas.append(readonly), ("OK", []))[1])
    r = servicio_gmail.probar()
    assert r == {"ok": True, "mensaje": "Conectado. En «ofertas» hay 2 correo(s) sin leer."}
    assert abiertas == [True] and FakeIMAP.conexiones[0].marcados == []


def test_leer_alertas_informa_y_resume(cuenta, monkeypatch):
    monkeypatch.setattr(pipeline, "process_text", lambda *a, **k: None)
    avisos = []
    r = servicio_gmail.leer_alertas(informar=lambda mensaje=None, progreso=None: avisos.append((mensaje, progreso)))
    assert r == {"correos": 2, "procesados": 2, "fallidos": 0, "ofertas_nuevas": 0, "aptas": 0}
    assert avisos[0] == ("2 correo(s) sin leer en 'ofertas'", 0) and avisos[1][0].startswith("Correo 1 de 2")
    assert FakeIMAP.conexiones[-1].marcados == [b"1", b"2"]


def test_cancelar_marca_lo_ya_hecho(cuenta, monkeypatch):
    monkeypatch.setattr(pipeline, "process_text", lambda *a, **k: None)

    def informar(mensaje=None, progreso=None):
        if mensaje and mensaje.startswith("Correo 2"):
            raise tareas.tareas.Cancelada()
    with pytest.raises(tareas.tareas.Cancelada):
        servicio_gmail.leer_alertas(informar=informar)
    assert FakeIMAP.conexiones[-1].marcados == [b"1"]


def test_api_gmail(cuenta, monkeypatch):
    monkeypatch.setattr(pipeline, "process_text", lambda *a, **k: None)
    with TestClient(web.app) as c:
        assert c.get("/api/fuentes/gmail").json() == {"configurado": True, "cuenta": "x@example.com",
                                                       "etiqueta": "ofertas"}
        assert c.post("/api/fuentes/gmail/probar").json()["ok"] is True
        t = c.post("/api/fuentes/gmail/scan").json()["tarea_id"]
        hecha = tareas.esperar(t, timeout=10)
        assert hecha["estado"] == "hecha", hecha
        assert hecha["resultado"]["procesados"] == 2


def test_api_gmail_sin_cuenta():
    with TestClient(web.app) as c:
        r = c.post("/api/fuentes/gmail/scan")
        assert r.status_code == 400 and "Ajustes" in r.json()["detail"]


def test_busqueda_rechazada_no_es_conexion_correcta(cuenta, monkeypatch):
    monkeypatch.setattr(FakeIMAP, "uid", lambda self, cmd, *a: ("NO", [b"Temporary failure"]))
    r = servicio_gmail.probar()
    assert not r["ok"] and "no deja buscar" in r["mensaje"]


def test_si_falla_el_marcado_el_scan_termina_y_avisa(cuenta, monkeypatch):
    monkeypatch.setattr(pipeline, "process_text", lambda *a, **k: None)
    reales = gmail._conectar

    def conectar(cuenta_, escribir=False):
        if escribir:
            raise gmail.GmailError("Se cortó la conexión con Gmail")
        return reales(cuenta_, escribir)
    monkeypatch.setattr(gmail, "_conectar", conectar)
    avisos = []
    r = servicio_gmail.leer_alertas(informar=lambda mensaje=None, progreso=None: avisos.append(mensaje))
    assert r["procesados"] == 2 and any("No pude marcar 2" in (a or "") for a in avisos)

"""scan_gmail con un IMAP falso: descarga todo, cierra y marca leídos con una conexión nueva."""
import pytest

from jobbot.infra import gmail

CORREO = (b"Subject: Alerta\r\nContent-Type: text/html; charset=utf-8\r\n\r\n"
          b'<a href="https://www.linkedin.com/comm/jobs/view/111/">Backend</a><p>Acme</p>')


class FakeIMAP:
    conexiones: list["FakeIMAP"] = []

    def __init__(self, *a, **k):
        self.vivo, self.marcados = True, []
        FakeIMAP.conexiones.append(self)

    def login(self, *a): pass
    def select(self, *a, **k): return "OK", []
    def logout(self): self.vivo = False

    def uid(self, cmd, *args):
        assert self.vivo, "conexión cerrada"
        if cmd == "SEARCH":
            return "OK", [b"1 2"]
        if cmd == "FETCH":
            return "OK", [(b"", CORREO)]
        if cmd == "STORE":
            self.marcados.append(args[0])
        return "OK", []


@pytest.fixture(autouse=True)
def imap(monkeypatch):
    FakeIMAP.conexiones = []
    monkeypatch.setenv("GMAIL_USER", "x@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "x")
    monkeypatch.setattr(gmail.imaplib, "IMAP4_SSL", FakeIMAP)


def test_procesa_sin_conexion_y_marca_solo_los_buenos():
    vistos = []

    def procesar(texto, fuente, tarjetas):
        assert not FakeIMAP.conexiones[0].vivo  # la primera conexión ya está cerrada mientras piensa el modelo
        vistos.append(tarjetas[0]["url"])
        if len(vistos) == 2:
            raise RuntimeError("falla el modelo")

    gmail.scan_gmail(procesar)
    assert vistos == ["https://www.linkedin.com/jobs/view/111/"] * 2
    assert FakeIMAP.conexiones[1].marcados == [b"1"]  # el que falló queda sin leer

import pytest

from jobbot.infra import db, storage


@pytest.fixture
def out(monkeypatch, tmp_path):
    """Base, salidas y ofertas.html temporales: nunca los datos reales."""
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "jobbot.db")
    monkeypatch.setattr(storage, "OUT_DIR", tmp_path / "salidas")
    monkeypatch.setattr(storage, "OFFERS_HTML", tmp_path / "ofertas.html")
    monkeypatch.setattr(storage, "LOG_FILE", tmp_path / "registro.csv")
    return tmp_path / "salidas"


def _oferta(**kw):
    return {"empresa": "Acme", "puesto": "Backend", "url": "https://x.test/1", "puntuacion": 80, **kw}


def test_html_incluye_cv_y_carta(out, tmp_path):
    d = out / "20260101_acme_backend"
    d.mkdir(parents=True)
    (d / "CV_Nombre_Apellido.pdf").write_bytes(b"%PDF-1.4")
    (d / "carta.txt").write_text("Hola <script>alert(1)</script>", encoding="utf-8")
    storage.record_offer("pendiente", _oferta(pdf=str(d / "CV_Nombre_Apellido.pdf")))
    html = (tmp_path / "ofertas.html").read_text(encoding="utf-8")
    assert "salidas/20260101_acme_backend/CV_Nombre_Apellido.pdf" in html
    assert "salidas/20260101_acme_backend/carta.txt" in html
    assert "&lt;script&gt;" in html and "<script>" not in html


def test_sin_borrador_no_hay_enlaces(out, tmp_path):
    storage.record_offer("descartada", _oferta())
    html = (tmp_path / "ofertas.html").read_text(encoding="utf-8")
    assert "CV (PDF)" not in html and "Ver carta" not in html


def test_cambiar_estado_no_borra_lo_guardado(out):
    storage.record_offer("pendiente", _oferta(pdf=str(out / "20260101_acme_backend" / "CV.pdf"),
                                              ubicacion="Madrid", motivo="encaja", huecos=["Kafka"]))
    storage.record_offer("enviada", _oferta(ubicacion="", motivo=""))
    [x] = storage.ofertas()
    assert x["estado"] == "enviada"
    assert x["carpeta"] == "20260101_acme_backend"
    assert x["ubicacion"] == "Madrid" and x["motivo"] == "encaja" and x["huecos"] == ["Kafka"]


def test_una_fila_por_oferta(out):
    storage.record_offer("pendiente", _oferta())
    storage.record_offer("descartada por mí", _oferta())
    assert len(storage.ofertas()) == 1


def test_ya_vista_por_huella_y_por_numero_de_linkedin(out):
    li = "https://www.linkedin.com/jobs/view/4492162702/"
    assert not storage.ya_vista(_oferta(url=li))
    storage.record_offer("descartada", _oferta(url=li))
    assert storage.ya_vista(_oferta(url=li))
    # misma oferta de LinkedIn con otra empresa (fallo nº 1): no se vuelve a procesar
    assert storage.ya_vista(_oferta(url=li, empresa="Otra"))
    assert not storage.ya_vista(_oferta(url="https://x.test/2"))


def test_pendientes_solo_con_borrador(out):
    storage.record_offer("pendiente", _oferta(pdf=str(out / "a" / "CV.pdf"), carta="Hola",
                                              competencias=["Java", "Spring Boot"]))
    storage.record_offer("pendiente", _oferta(url="https://x.test/2"))  # sin PDF
    [p] = storage.pendientes()
    assert p["carta"] == "Hola" and p["competencias"] == ["Java", "Spring Boot"]
    storage.log("enviada a mano", p)
    assert storage.pendientes() == []


def test_log_escribe_registro(out, tmp_path):
    storage.log("descartada", _oferta(), "senior")
    assert "descartada" in (tmp_path / "registro.csv").read_text(encoding="utf-8")


def test_transaccion_deshace_si_falla(out):
    with pytest.raises(RuntimeError):
        with db.transaccion() as con:
            storage.upsert_oferta(con, storage.fila_oferta("pendiente", _oferta(), ""))
            raise RuntimeError
    assert storage.ofertas() == []


def test_base_de_la_version_anterior_se_actualiza_sin_perder_datos(out, tmp_path):
    import sqlite3
    con = sqlite3.connect(tmp_path / "jobbot.db")
    con.executescript(db.MIGRACIONES[0] + "PRAGMA user_version=1;")
    con.execute("INSERT INTO ofertas (huella, fecha, estado) VALUES ('abc', '2026-12-01', 'pendiente')")
    con.commit()
    con.close()
    [x] = storage.ofertas()  # al conectar se añaden las columnas nuevas
    assert x["huella"] == "abc" and x["info"] is None
    with db.lectura() as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == db.VERSION


def test_html_muestra_id_e_info_baja(out, tmp_path):
    storage.record_offer("falta descripción", _oferta(info="baja"))
    html = (tmp_path / "ofertas.html").read_text(encoding="utf-8")
    assert "info baja" in html and storage.ofertas()[0]["huella"][:8] in html

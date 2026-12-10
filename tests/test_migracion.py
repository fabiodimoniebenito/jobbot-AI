import hashlib
import json

import pytest

from jobbot.infra import db, migracion, storage


def _clave(empresa, puesto, url):
    return f"{empresa}|{puesto}|{url}".lower()


def _sha(s):
    return hashlib.sha1(s.encode()).hexdigest()


@pytest.fixture
def datos(monkeypatch, tmp_path):
    """JSON con el formato antiguo, en una carpeta temporal."""
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "jobbot.db")
    monkeypatch.setattr(storage, "OFFERS_HTML", tmp_path / "ofertas.html")
    rutas = {n: tmp_path / f"{n}.json" for n in ("ofertas", "pendientes", "vistas")}
    for attr, n in (("OFFERS_FILE", "ofertas"), ("PENDING_FILE", "pendientes"), ("SEEN_FILE", "vistas")):
        monkeypatch.setattr(migracion, attr, rutas[n])
    monkeypatch.setattr(migracion, "LOG_FILE", tmp_path / "registro.csv")
    monkeypatch.setattr(migracion, "DATA_DIR", tmp_path)

    k1 = _clave("Acme", "Backend", "https://www.linkedin.com/jobs/view/111/")
    k2 = _clave("Beta", "Java Dev", "https://x.test/2")
    k3 = _clave(None, "Senior", "")  # empresa vacía: la clave antigua lleva "none"
    k4 = _clave("Gamma", "Junior", "https://x.test/4")  # pendiente sin borrador (duplicado quitado a mano)
    ofertas = [
        {"key": k1, "fecha": "2026-11-20", "empresa": "Acme", "puesto": "Backend",
         "ubicacion": "Madrid", "url": "https://www.linkedin.com/jobs/view/111/", "puntuacion": 70,
         "motivo": "encaja", "estado": "pendiente", "detalle": "", "carpeta": "20261120_acme_backend"},
        {"key": k2, "fecha": "2026-11-19", "empresa": "Beta", "puesto": "Java Dev", "ubicacion": "",
         "url": "https://x.test/2", "puntuacion": 60, "motivo": "", "estado": "enviada a mano",
         "detalle": "", "carpeta": "20261119_beta_java-dev"},
        {"key": k3, "fecha": "2026-11-18", "empresa": "", "puesto": "Senior", "ubicacion": "", "url": "",
         "puntuacion": 30, "motivo": "", "estado": "descartada", "detalle": "senior", "carpeta": ""},
        {"key": k4, "fecha": "2026-11-18", "empresa": "Gamma", "puesto": "Junior", "ubicacion": "",
         "url": "https://x.test/4", "puntuacion": 55, "motivo": "", "estado": "pendiente", "detalle": "",
         "carpeta": ""},
    ]
    pendientes = [{"id": _sha(k1)[:8], "empresa": "Acme", "puesto": "Backend",
                   "url": "https://www.linkedin.com/jobs/view/111/", "email_contacto": None, "puntuacion": 70,
                   "motivo": "encaja", "idioma": "es", "carta": "Hola",
                   "pdf": str(tmp_path / "salidas" / "20261120_acme_backend" / "CV_Nombre_Apellido.pdf"),
                   "huecos": ["Kafka"], "avisos": []}]
    vistas = sorted({_sha(k) for k in (k1, k2, k3, k4)} | {_sha("antigua|sin|oferta")})
    for n, d in (("ofertas", ofertas), ("pendientes", pendientes), ("vistas", vistas)):
        rutas[n].write_text(json.dumps(d), encoding="utf-8")
    return rutas


def test_falta_migrar(datos):
    assert migracion.falta_migrar()
    migracion.migrar()
    assert not migracion.falta_migrar()


def test_migra_todo_y_no_toca_los_json(datos, tmp_path):
    antes = {n: p.read_bytes() for n, p in datos.items()}
    informe = migracion.migrar()
    assert {n: p.read_bytes() for n, p in datos.items()} == antes
    copias = list(tmp_path.glob("copia_json_*"))
    assert len(copias) == 1 and (copias[0] / "ofertas.json").read_bytes() == antes["ofertas"]

    ofertas = {x["puesto"]: x for x in storage.ofertas()}
    assert len(ofertas) == 4
    assert ofertas["Java Dev"]["estado"] == "enviada a mano"
    [p] = storage.pendientes()
    assert p["carta"] == "Hola" and p["huecos"] == ["Kafka"] and p["ubicacion"] == "Madrid"
    assert p["carpeta"] == "20261120_acme_backend" and p["fecha"] == "2026-11-20"
    assert "Junior @ Gamma" in informe  # pendiente sin borrador: se avisa

    # todo lo ya visto se reconoce: por huella (también la clave con "none") y por número de LinkedIn
    assert storage.ya_vista({"empresa": None, "puesto": "Senior", "url": ""})
    assert storage.ya_vista({"empresa": "Otra", "puesto": "X", "url": "https://www.linkedin.com/jobs/view/111/"})
    with db.lectura() as con:
        assert con.execute("SELECT COUNT(*) FROM vistas").fetchone()[0] == 5


def test_no_migra_dos_veces_sin_forzar(datos):
    migracion.migrar()
    storage.record_offer("descartada", {"empresa": "Nueva", "puesto": "X", "url": ""})
    with pytest.raises(migracion.MigracionError):
        migracion.migrar()
    assert len(storage.ofertas()) == 5


def test_forzar_rehace_y_copia_la_base(datos, tmp_path):
    migracion.migrar()
    storage.record_offer("descartada", {"empresa": "Nueva", "puesto": "X", "url": ""})
    migracion.migrar(forzar=True)
    assert len(storage.ofertas()) == 4
    assert any((c / "jobbot.db").exists() for c in tmp_path.glob("copia_json_*"))


def test_sin_json_no_hay_nada_que_migrar(datos):
    for p in datos.values():
        p.unlink()
    assert not migracion.falta_migrar()
    with pytest.raises(migracion.MigracionError):
        migracion.migrar()

"""Ajustes desde la web (D62) y peticiones solo de la propia web (D63). Base y clave de cifrado temporales (conftest)."""
import pytest
from fastapi.testclient import TestClient

from jobbot import config
from jobbot.infra import ajustes, cifrado, db
from jobbot.infra.fuentes import adzuna
from jobbot.llm import client
from jobbot.services import ajustes as servicio_ajustes
from jobbot.web import app as web

SECRETO = "sk-ant-api-secreto-de-prueba-1234abcd"


def _fila(clave):
    return next(a for a in ajustes.listar() if a["clave"] == clave)


def test_orden_ajustes_env_defecto(monkeypatch):
    assert config.ajuste("MIN_SCORE") == "65" and config.origen("MIN_SCORE") == "defecto"
    monkeypatch.setenv("MIN_SCORE", "55")
    assert config.min_score() == 55 and config.origen("MIN_SCORE") == "env"
    ajustes.guardar({"MIN_SCORE": "80"})
    assert config.min_score() == 80 and config.origen("MIN_SCORE") == "ajustes"
    ajustes.guardar({"MIN_SCORE": None})  # quitarlo vuelve al .env
    assert config.min_score() == 55


def test_vacio_en_env_es_sin_poner(monkeypatch):
    monkeypatch.setenv("ALERT_LABEL", "  ")
    assert config.ajuste("ALERT_LABEL") == "ofertas"


def test_modelos_por_defecto_segun_proveedor():
    assert config.ajuste("CLAUDE_MODEL") == "claude-sonnet-5-5"
    ajustes.guardar({"LLM_PROVIDER": "ollama"})
    assert (config.ajuste("CLAUDE_MODEL"), config.ajuste("IMPORT_MODEL")) == ("qwen2.5:14b", "qwen2.5:7b")


def test_secreto_cifrado_en_la_base_y_nunca_en_la_lista():
    ajustes.guardar({"ANTHROPIC_API_KEY": SECRETO})
    with db.lectura() as con:
        guardado = con.execute("SELECT valor, secreto FROM ajustes WHERE clave = 'ANTHROPIC_API_KEY'").fetchone()
    assert guardado["secreto"] == 1 and SECRETO not in guardado["valor"]
    assert config.ajuste("ANTHROPIC_API_KEY") == SECRETO  # quien lo usa sí lo recibe
    f = _fila("ANTHROPIC_API_KEY")
    assert (f["valor"], f["puesto"], f["final"], f["origen"]) == (None, True, "abcd", "ajustes")
    assert SECRETO not in str(ajustes.listar())


def test_secreto_corto_no_ensena_el_final():
    ajustes.guardar({"GMAIL_APP_PASSWORD": "abcdefgh"})
    assert _fila("GMAIL_APP_PASSWORD")["final"] is None


def test_clave_de_cifrado_perdida(monkeypatch):
    monkeypatch.setenv("ADZUNA_APP_KEY", "la-del-env")
    ajustes.guardar({"ADZUNA_APP_KEY": "la-de-ajustes-0000"})
    cifrado.CLAVE_FILE.unlink()
    cifrado._fernet.cache_clear()
    assert config.ajuste("ADZUNA_APP_KEY") == "la-del-env"  # no se puede leer: vale el .env, sin error
    assert _fila("ADZUNA_APP_KEY")["ilegible"] is True


def test_jobbot_secret(monkeypatch):
    monkeypatch.setenv("JOBBOT_SECRET", "una frase larga al azar")
    ajustes.guardar({"GMAIL_APP_PASSWORD": "contraseña-de-aplicacion"})
    assert not cifrado.CLAVE_FILE.exists()  # con JOBBOT_SECRET no se genera clave en data/
    monkeypatch.setenv("JOBBOT_SECRET", "otra frase")
    assert config.ajuste("GMAIL_APP_PASSWORD") == ""


@pytest.mark.parametrize("clave, valor, error", [
    ("MIN_SCORE", "200", "entre 0 y 100"),
    ("MIN_SCORE", "alto", "número entero"),
    ("LLM_PROVIDER", "openai", "anthropic o ollama"),
    ("OLLAMA_URL", "ftp://x", "http"),
    ("GMAIL_USER", "yo", "correo"),
    ("JOOBLE_CLAVES", "irlanda=abc", "es:CLAVE"),
    ("NO_EXISTE", "x", "No existe"),
])
def test_validacion(clave, valor, error):
    with pytest.raises(ValueError, match=error):
        ajustes.guardar({clave: valor})


def test_todo_o_nada():
    with pytest.raises(ValueError):
        ajustes.guardar({"MIN_SCORE": "70", "LLM_PROVIDER": "otro"})
    assert config.origen("MIN_SCORE") == "defecto"


def test_normaliza_listas_y_jooble():
    ajustes.guardar({"EXCLUIR_TITULOS": " Camarer ,, Chef ", "JOOBLE_CLAVES": " ES:k1 , ie : k2"})
    assert config.excluir_titulos() == ["camarer", "chef"]
    assert config.jooble_claves() == {"es": "k1", "ie": "k2"}


def test_los_modulos_leen_al_usar():
    assert not adzuna.configurada()
    ajustes.guardar({"ADZUNA_APP_ID": "id", "ADZUNA_APP_KEY": "clave-de-adzuna"})
    assert adzuna.configurada()


def test_api_ajustes():
    with TestClient(web.app) as c:
        r = c.put("/api/ajustes", json={"cambios": {"ANTHROPIC_API_KEY": SECRETO, "MIN_SCORE": "70"}})
        assert r.status_code == 200, r.text
        assert SECRETO not in r.text and SECRETO not in c.get("/api/ajustes").text
        assert c.put("/api/ajustes", json={"cambios": {"MIN_SCORE": "500"}}).status_code == 400
        r = c.put("/api/ajustes", json={"cambios": {"MIN_SCORE": None}})
        assert next(a for a in r.json() if a["clave"] == "MIN_SCORE")["origen"] == "defecto"
        assert c.get("/api/config").json()["proveedor_modelo"] == "anthropic"


def test_solo_peticiones_de_esta_web():
    with TestClient(web.app) as c:
        assert c.get("/api/salud", headers={"host": "malo.example.com"}).status_code == 403  # DNS rebinding
        assert c.get("/api/salud", headers={"host": "127.0.0.1:8000"}).status_code == 200
        cambio = {"cambios": {"OLLAMA_URL": "http://malo.example.com"}}
        assert c.put("/api/ajustes", json=cambio, headers={"origin": "https://malo.example.com"}).status_code == 403
        assert config.origen("OLLAMA_URL") == "defecto"
        assert c.put("/api/ajustes", json={"cambios": {"MIN_SCORE": "60"}},
                     headers={"origin": "http://localhost:4200"}).status_code == 200  # npm start
        assert c.get("/api/salud", headers={"origin": "https://otra.example.com"}).status_code == 200  # leer, sí


def test_cabeceras_contra_clickjacking(monkeypatch, tmp_path):
    """D82: ninguna respuesta se deja enmarcar, tampoco los 403 del middleware ni los estáticos."""
    (tmp_path / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr(web, "ESTATICOS", tmp_path)
    with TestClient(web.app) as c:
        respuestas = [c.get("/api/salud"), c.get("/ofertas"), c.get("/api/ofertas/zzzz9999"),
                      c.get("/api/salud", headers={"host": "malo.example.com"})]
    assert [r.status_code for r in respuestas] == [200, 200, 404, 403]
    for r in respuestas:
        assert r.headers["x-frame-options"] == "DENY"
        assert r.headers["content-security-policy"] == "frame-ancestors 'none'"
        assert r.headers["x-content-type-options"] == "nosniff"

def test_dominio_publico_solo_en_la_demo(monkeypatch):
    """D75: JOBBOT_HOSTS no abre la web a ese dominio si no es la demo (sin login, con datos reales)."""
    monkeypatch.setattr(config, "HOSTS_PUBLICOS", frozenset({"jobbot-demo.onrender.com"}))
    demo = {"host": "jobbot-demo.onrender.com"}
    with TestClient(web.app) as c:
        monkeypatch.setattr(config, "MODO_DEMO", False)
        assert c.get("/api/salud", headers=demo).status_code == 403
        monkeypatch.setattr(config, "MODO_DEMO", True)
        assert c.get("/api/salud", headers=demo).status_code == 200
        assert c.get("/api/salud", headers={"host": "malo.example.com"}).status_code == 403


def test_demo_de_solo_lectura(monkeypatch):
    """D75: la demo es anónima; nada que cambie algo o llame a otras webs, ni siquiera desde su propio dominio."""
    monkeypatch.setattr(config, "MODO_DEMO", True)
    with TestClient(web.app) as c:
        assert c.get("/api/ajustes").status_code == 200
        cambio = {"cambios": {"OLLAMA_URL": "http://malo.example.com"}}
        assert c.put("/api/ajustes", json=cambio).status_code == 403
        assert config.origen("OLLAMA_URL") == "defecto"
        assert c.post("/api/adaptar-rapido", json={}).status_code == 403


def test_demo_sin_secretos_en_el_entorno(monkeypatch):
    assert config.secretos_en_entorno() == []
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-prueba")
    monkeypatch.setenv("GMAIL_USER", "alguien@example.com")  # no es secreto
    assert config.secretos_en_entorno() == ["ANTHROPIC_API_KEY"]


class _Resp:
    def __init__(self, datos, status=200):
        self.datos, self.status_code = datos, status

    def json(self):
        return self.datos

    def raise_for_status(self):
        pass


def test_probar_ollama(monkeypatch):
    ajustes.guardar({"LLM_PROVIDER": "ollama"})
    monkeypatch.setattr(client.requests, "get", lambda url, timeout: _Resp({"models": [{"name": "qwen2.5:7b"}]}))
    r = servicio_ajustes.probar("modelo")
    assert not r["ok"] and "qwen2.5:14b" in r["mensaje"]
    monkeypatch.setattr(client.requests, "get", lambda url, timeout: _Resp(
        {"models": [{"name": "qwen2.5:7b"}, {"name": "qwen2.5:14b"}]}))
    assert servicio_ajustes.probar("modelo")["ok"]


def test_probar_fuentes_sin_clave():
    assert servicio_ajustes.probar("adzuna") == {"ok": False, "mensaje": "Falta ADZUNA_APP_ID o ADZUNA_APP_KEY."}
    assert not servicio_ajustes.probar("jooble")["ok"]


def test_clave_de_cifrado_entera_y_sin_restos():
    ajustes.guardar({"GMAIL_APP_PASSWORD": "contraseña-de-aplicacion"})
    assert len(cifrado.CLAVE_FILE.read_bytes().strip()) == 44  # clave Fernet completa
    assert list(cifrado.CLAVE_FILE.parent.glob("clave_ajustes.*.tmp")) == []
    cifrado._crear_clave(cifrado.CLAVE_FILE)  # otro proceso que llega tarde no la pisa
    cifrado._fernet.cache_clear()
    assert config.ajuste("GMAIL_APP_PASSWORD") == "contraseña-de-aplicacion"

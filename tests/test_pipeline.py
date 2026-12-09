"""process_text y completar con el modelo y el PDF simulados: sin red ni API."""
import pytest

from jobbot.domain.links import extract_job_cards
from jobbot.infra import db, storage
from jobbot.services import pipeline

LI = "https://www.linkedin.com/jobs/view/{}/"
DESCRIPCION = "Buscamos backend junior con Java y Spring Boot. " + "Requisito de la oferta. " * 60


@pytest.fixture
def modelo(monkeypatch, tmp_path):
    """Base y salidas temporales; el modelo devuelve lo que diga `modelo.ofertas` y cuenta las llamadas."""
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "jobbot.db")
    monkeypatch.setattr(storage, "OFFERS_HTML", tmp_path / "ofertas.html")
    monkeypatch.setattr(storage, "OUT_DIR", tmp_path / "salidas")
    monkeypatch.setattr(storage, "LOG_FILE", tmp_path / "registro.csv")
    monkeypatch.setattr(pipeline, "OUT_DIR", tmp_path / "salidas")
    monkeypatch.setenv("MIN_SCORE", "50")
    monkeypatch.setattr(pipeline, "render_cv", lambda pdf, *a, **k: pdf.write_bytes(b"%PDF"))
    monkeypatch.setattr(pipeline, "fetch_page", lambda url: "")

    class Modelo:
        ofertas: list[dict] = []
        puntuar = 0
        cartas = 0
        cvs = 0
        textos: list[str] = []

    def fake(system, user, **kw):
        if system is pipeline.SYSTEM_SCORE:
            Modelo.puntuar += 1
            Modelo.textos.append(user)
            return {"ofertas": [dict(o) for o in Modelo.ofertas]}
        Modelo.textos.append(user)
        if system is pipeline.SYSTEM_CV:  # el CV y la carta van en dos llamadas (D68)
            Modelo.cvs += 1
            return {"perfil_cierre": "Cierre.", "competencias_destacadas": ["NoExiste"], "huecos": ["Kafka"],
                    "avisos": ["aviso del modelo"]}
        assert system is pipeline.SYSTEM_CARTA
        Modelo.cartas += 1
        return {"carta": "Carta", "avisos": ["aviso de la carta"], "idioma": "es"}

    monkeypatch.setattr(pipeline, "claude_json", fake)
    return Modelo


def _estados():
    return {x["empresa"]: x["estado"] for x in storage.ofertas()}


def test_texto_con_varias_ofertas_sin_descripcion_no_genera_carta(modelo):
    modelo.ofertas = [
        {"empresa": "Acme", "puesto": "Backend Junior", "url": LI.format(1), "puntuacion": 80},
        {"empresa": "Beta", "puesto": "Senior Java", "url": LI.format(2), "puntuacion": 90, "seniority": "senior"},
        {"empresa": "Gamma", "puesto": "Dev", "url": LI.format(3), "puntuacion": 20},
    ]
    pipeline.process_text("correo", "test")
    assert _estados() == {"Acme": "falta descripción", "Beta": "descartada", "Gamma": "descartada"}
    assert modelo.cartas == 0 and storage.pendientes() == []
    [x] = storage.por_estado(pipeline.SIN_DESCRIPCION)
    assert x["info"] == "baja"

    pipeline.process_text("correo", "test")  # mismo correo otra vez: nada nuevo
    assert len(storage.ofertas()) == 3


def test_add_con_descripcion_completa_prepara_borrador(modelo):
    modelo.ofertas = [{"empresa": "Acme", "puesto": "Backend Junior", "url": "", "puntuacion": 80,
                       "seniority": "junior", "anios_requeridos": 1, "descripcion_resumen": "corto"}]
    pipeline.process_text(DESCRIPCION, "add", preparar=True)
    [p] = storage.pendientes()
    assert modelo.cvs == modelo.cartas == 1 and p["info"] == "alta"
    assert p["carta"] == "Carta" and p["avisos"] == ["aviso del modelo", "aviso de la carta"]
    assert p["descripcion"].startswith("Buscamos backend")  # el texto pegado, no el resumen del modelo
    assert p["perfil_cierre"] == "Cierre." and p["huecos"] == ["Kafka"]
    assert p["competencias"] == []  # valid_skills quita lo que no está en el CV
    assert p["anios_requeridos"] == 1 and p["seniority"] == "junior"


def test_tarjetas_una_llamada_por_oferta_y_enlace_de_python(modelo):
    alerta = ('<a href="https://www.linkedin.com/comm/jobs/view/111/">Backend Developer</a><p>Santander · Madrid</p>'
              '<a href="https://www.linkedin.com/comm/jobs/view/222/">Backend Developer</a><p>PrimeIT · Remoto</p>')
    tarjetas = extract_job_cards(alerta)
    modelo.ofertas = [{"empresa": "PrimeIT", "puesto": "Backend Developer", "url": LI.format(999), "puntuacion": 70}]
    pipeline.process_text("correo", "alerta", tarjetas)

    assert modelo.puntuar == 2  # una llamada por tarjeta
    assert "Santander" in modelo.textos[0] and "PrimeIT" not in modelo.textos[0]
    of = {x["url"]: x for x in storage.ofertas()}
    assert set(of) == {LI.format(111), LI.format(222)}  # el enlace de la tarjeta, nunca el del modelo
    # en la primera tarjeta el modelo dijo PrimeIT, pero la tarjeta es de Santander: queda avisado
    assert of[LI.format(111)]["avisos"] and not of[LI.format(222)]["avisos"]

    pipeline.process_text("correo", "alerta", tarjetas)  # ya vistas por número: ni se llama al modelo
    assert modelo.puntuar == 2


def test_completar_usa_la_descripcion_y_conserva_la_oferta(modelo):
    modelo.ofertas = [{"empresa": "Acme", "puesto": "Backend Junior", "url": LI.format(1), "puntuacion": 80}]
    pipeline.process_text("correo", "test")
    [x] = storage.por_estado(pipeline.SIN_DESCRIPCION)

    # el modelo devuelve otro nombre de empresa: manda el de la oferta guardada
    modelo.ofertas = [{"empresa": "ACME Corp", "puesto": "Dev", "url": "", "puntuacion": 75}]
    pipeline.completar(x["huella"][:8], DESCRIPCION)
    [p] = storage.pendientes()
    assert p["huella"] == x["huella"] and p["empresa"] == "Acme" and p["url"] == LI.format(1)
    assert p["puntuacion"] == 75 and p["info"] == "alta" and len(storage.ofertas()) == 1

    storage.log("enviada a mano", p)
    with pytest.raises(ValueError):
        pipeline.completar(x["huella"][:8], DESCRIPCION)


def test_completar_con_id_que_no_existe(modelo):
    with pytest.raises(ValueError):
        pipeline.completar("abcd1234", DESCRIPCION)
    with pytest.raises(ValueError):
        pipeline.completar("x", DESCRIPCION)


def test_sin_empresa_no_genera_carta_y_completar_la_rellena(modelo):
    modelo.ofertas = [{"empresa": "", "puesto": "Back End Engineer", "url": LI.format(7), "puntuacion": 65}]
    pipeline.process_text(DESCRIPCION, "add")
    assert modelo.cartas == 0
    [x] = storage.por_estado(pipeline.SIN_DESCRIPCION)
    assert x["detalle"] == "falta la empresa"

    modelo.ofertas = [{"empresa": "Estée Lauder", "puesto": "Back End Engineer", "url": "", "puntuacion": 65}]
    pipeline.completar(x["huella"][:8], DESCRIPCION)
    [p] = storage.pendientes()
    assert p["empresa"] == "Estée Lauder" and p["huella"] == x["huella"]


def test_scan_solo_puntua_y_preparar_hace_la_carta(modelo, monkeypatch):
    monkeypatch.setattr(pipeline, "MAX_DESC_CARTA", 100)
    modelo.ofertas = [{"empresa": "Acme", "puesto": "Backend Junior", "url": "", "puntuacion": 80}]
    pipeline.process_text(DESCRIPCION, "scan")  # por defecto no prepara
    assert modelo.cartas == 0 and storage.pendientes() == []
    [x] = storage.por_estado(pipeline.APTA)
    assert x["descripcion"].startswith("Buscamos")

    pipeline.preparar(x["huella"][:8])
    [p] = storage.pendientes()
    assert modelo.cartas == 1 and p["huella"] == x["huella"]
    prompt = modelo.textos[-1]
    assert DESCRIPCION[:100] in prompt and DESCRIPCION[:101] not in prompt  # descripción recortada
    assert '"email"' not in prompt and '"perfil_base"' not in prompt  # el CV va sin datos de contacto

    pipeline.preparar(x["huella"][:8])  # rehacer no duplica avisos
    [p] = storage.pendientes()
    assert p["avisos"] == ["aviso del modelo", "aviso de la carta"]


def test_preparar_exige_descripcion(modelo):
    modelo.ofertas = [{"empresa": "Acme", "puesto": "Backend", "url": LI.format(1), "puntuacion": 80}]
    pipeline.process_text("correo", "test")
    [x] = storage.por_estado(pipeline.SIN_DESCRIPCION)
    with pytest.raises(ValueError, match="completar"):
        pipeline.preparar(x["huella"][:8])


def test_titulo_excluido_no_llama_al_modelo(modelo):
    alerta = ('<a href="https://www.linkedin.com/comm/jobs/view/1/">Camarero/a 20H</a><p>Grupo La Fábrica</p>'
              '<a href="https://www.linkedin.com/comm/jobs/view/2/">Java Developer</a><p>PrimeIT</p>')
    modelo.ofertas = [{"empresa": "PrimeIT", "puesto": "Java Developer", "url": "", "puntuacion": 40}]
    pipeline.process_text("correo", "alerta", extract_job_cards(alerta))
    assert modelo.puntuar == 1  # solo la de Java
    camarero = next(x for x in storage.ofertas() if x["puesto"].startswith("Camarero"))
    assert camarero["estado"] == "descartada" and "camarer" in camarero["detalle"]


def test_guarda_fuente_y_cv(modelo):
    from jobbot.domain.cv import CV
    from jobbot.infra import cvs

    cv_id = cvs.sincronizar_maestro(CV)
    alerta = '<a href="https://www.linkedin.com/comm/jobs/view/5/">Backend Developer</a><p>Acme · Madrid</p>'
    modelo.ofertas = [{"empresa": "Acme", "puesto": "Backend Developer", "url": "", "puntuacion": 80}]
    pipeline.process_text("correo", "alerta", extract_job_cards(alerta), origen="gmail")
    [x] = storage.ofertas()
    assert (x["fuente"], x["id_externo"], x["analizada"]) == ("gmail", "5", 1)

    modelo.ofertas = [{"empresa": "Beta", "puesto": "Java", "url": "", "puntuacion": 80}]
    pipeline.process_text(DESCRIPCION, "add", preparar=True)
    [p] = storage.pendientes()
    assert p["fuente"] == "manual" and p["cv_id"] == cv_id


def test_cv_con_el_modelo_rapido_y_carta_con_el_de_redaccion(monkeypatch, tmp_path):
    """D68: el CV pide poca respuesta y va con SCORE_MODEL; la carta, con CLAUDE_MODEL. Mismo principio de mensaje
    (CV y luego la oferta) para que Ollama lo reaproveche."""
    from jobbot.domain.cv import CV

    monkeypatch.setenv("SCORE_MODEL", "rapido")
    monkeypatch.setenv("CLAUDE_MODEL", "redactor")
    monkeypatch.setattr(pipeline, "render_cv", lambda pdf, *a, **k: pdf.write_bytes(b"%PDF"))
    llamadas = []

    def fake(system, user, **kw):
        llamadas.append((system, user, kw.get("model")))
        return {"carta": "Carta", "idioma": "es"} if system is pipeline.SYSTEM_CARTA else {"perfil_cierre": "Cierre."}

    monkeypatch.setattr(pipeline, "claude_json", fake)
    r = pipeline.generar(CV, "es", "Acme", "Backend", DESCRIPCION, tmp_path / "borrador")
    (s_cv, u_cv, m_cv), (s_carta, u_carta, m_carta) = llamadas
    assert (s_cv, s_carta) == (pipeline.SYSTEM_CV, pipeline.SYSTEM_CARTA)
    assert m_cv == "rapido" and m_carta in (None, "redactor")  # sin model, claude_json usa CLAUDE_MODEL
    assert u_cv == u_carta and u_cv.startswith("CV_JSON:")
    assert r["carta"] == "Carta" and (tmp_path / "borrador" / "carta.txt").read_text(encoding="utf-8") == "Carta"


def test_rehacer_el_cv_no_deja_enviar_la_carta_vieja(modelo):
    """D68: al rehacer, el CV nuevo llega antes que su carta. Mientras tanto (o si la carta falla) no hay borrador
    enviable con la carta de la preparación anterior."""
    from jobbot.services import acciones

    modelo.ofertas = [{"empresa": "Acme", "puesto": "Backend Junior", "url": "", "puntuacion": 80,
                       "email_contacto": "rrhh@acme.test"}]
    pipeline.process_text(DESCRIPCION, "add", preparar=True)
    [p] = storage.pendientes()
    assert acciones.carta_actual(p) == "Carta"

    o = pipeline.preparar_cv(p["huella"][:8])
    assert o["estado"] == pipeline.APTA and acciones.carta_actual(o) == ""
    with pytest.raises(ValueError):
        acciones.enviar(o["huella"][:8], confirmar=True)
    o = pipeline.preparar_carta(o["huella"][:8])
    assert o["estado"] == "pendiente" and acciones.carta_actual(o) == "Carta"


def test_completar_lo_que_el_modelo_puntua_bajo_no_la_descarta(modelo):
    """D69: el usuario pega la descripción de una oferta que eligió; si el modelo la puntúa por debajo del mínimo (o
    el filtro duro la rechaza), queda apta con el aviso y su descripción, sin preparar. Antes se descartaba y
    desaparecía de la lista y del mapa."""
    modelo.ofertas = [{"empresa": "Acme", "puesto": "Backend Junior", "url": LI.format(1), "puntuacion": 80}]
    pipeline.process_text("correo", "test")
    [x] = storage.por_estado(pipeline.SIN_DESCRIPCION)

    modelo.ofertas = [{"empresa": "Acme", "puesto": "Backend Junior", "url": "", "puntuacion": 25,
                       "seniority": "senior"}]
    o = pipeline.completar(x["huella"][:8], DESCRIPCION)
    assert o["estado"] == pipeline.APTA and o["puntuacion"] == 25 and o["descripcion"].startswith("Buscamos")
    assert "habría descartado" in o["aviso"] and o["aviso"] in o["avisos"]
    assert modelo.cvs == modelo.cartas == 0 and storage.pendientes() == []

    pipeline.preparar(o["huella"][:8])  # si el usuario decide prepararla, se prepara
    assert [p["huella"] for p in storage.pendientes()] == [x["huella"]]


def test_preparar_sin_puntuacion_no_la_deja_a_cero(modelo):
    """Una oferta del radar sin analizar no tiene puntuación: prepararla no debe ponerle un 0 (la escondería tras el
    filtro de encaje)."""
    storage.record_offer(pipeline.APTA, {"empresa": "Acme", "puesto": "Backend", "url": "https://x.test/1",
                                         "info": "alta", "descripcion": DESCRIPCION, "encaje_rapido": 80,
                                         "fuente": "adzuna"})
    [x] = storage.por_estado(pipeline.APTA)
    pipeline.preparar(x["huella"][:8])
    [p] = storage.pendientes()
    assert p["puntuacion"] is None and p["encaje_rapido"] == 80


def test_recuperar_una_descartada(modelo):
    from jobbot.services import acciones

    storage.record_offer("descartada", {"empresa": "Acme", "puesto": "Backend", "url": "https://x.test/1",
                                        "info": "alta", "descripcion": DESCRIPCION})
    storage.record_offer("descartada", {"empresa": "Beta", "puesto": "Backend", "url": "https://x.test/2",
                                        "fuente": "adzuna"})
    storage.record_offer("descartada", {"empresa": "Gamma", "puesto": "Backend", "url": "https://x.test/3",
                                        "fuente": "gmail"})
    estados = {o["empresa"]: acciones.recuperar(o["huella"][:8])["estado"] for o in storage.ofertas()}
    assert estados == {"Acme": "apta", "Beta": "nueva", "Gamma": pipeline.SIN_DESCRIPCION}
    with pytest.raises(ValueError):  # ya no está descartada
        acciones.recuperar(storage.ofertas()[0]["huella"][:8])

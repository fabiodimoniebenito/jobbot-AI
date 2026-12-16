"""e2e (M5): de la lista al mapa y vuelta sin perder los filtros, con la interfaz compilada en un navegador de verdad.

Necesita la interfaz compilada (`npm run build`) y Chromium de Playwright (`py -m playwright install chromium`); si
falta algo, se omite. Base temporal y sin red: el navegador solo puede hablar con el servidor de la prueba (las teselas
del mapa se cortan)."""
import re
import socket
import threading
import time

import pytest
import uvicorn

from jobbot.infra import db, storage
from jobbot.web import app as web

sync_api = pytest.importorskip("playwright.sync_api")

pytestmark = pytest.mark.skipif(not (web.ESTATICOS / "index.html").exists(),
                                reason="interfaz sin compilar (npm run build en frontend/)")

OFERTAS = [  # (puesto, ubicación, encaje, lat, lon)
    ("Backend Java", "Madrid", 82, 40.42, -3.70),
    ("Desarrollador Python", "Madrid (Híbrido)", 64, 40.45, -3.68),
    ("Junior Fullstack", "Barcelona", 58, 41.39, 2.17),
    ("Java Engineer", "Zürich, Switzerland", 71, 47.37, 8.54),
    ("Kotlin Developer", "Remoto", 75, None, None),
]


def _puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def servidor(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "jobbot.db")
    monkeypatch.setattr(storage, "OFFERS_HTML", tmp_path / "ofertas.html")
    monkeypatch.setattr(storage, "LOG_FILE", tmp_path / "registro.csv")
    storage.guardar_lote([("nueva", {"empresa": f"Empresa {i}", "puesto": puesto, "url": f"https://x.test/{i}",
                                     "ubicacion": ubicacion, "encaje_rapido": encaje, "lat": lat, "lon": lon,
                                     "fuente": "adzuna", "id_externo": str(i)}, "")
                          for i, (puesto, ubicacion, encaje, lat, lon) in enumerate(OFERTAS)])
    puerto = _puerto_libre()
    server = uvicorn.Server(uvicorn.Config(web.app, host="127.0.0.1", port=puerto, log_level="warning",
                                           ws="none"))
    hilo = threading.Thread(target=server.run, daemon=True)
    hilo.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{puerto}"
    server.should_exit = True
    hilo.join(5)


@pytest.fixture
def pagina(servidor):
    with sync_api.sync_playwright() as p:
        try:
            navegador = p.chromium.launch()
        except Exception as ex:  # Chromium de Playwright sin instalar
            pytest.skip(f"sin Chromium de Playwright: {ex}")
        # sin idioma guardado, la interfaz sale en inglés si el navegador lo prefiere (D64): aquí, en español
        page = navegador.new_page(viewport={"width": 1280, "height": 800}, locale="es-ES")
        # sin red: solo el servidor de la prueba
        page.route("**/*", lambda ruta: ruta.continue_() if ruta.request.url.startswith(servidor)
                   else ruta.abort())
        yield page
        navegador.close()


def test_de_la_lista_al_mapa_y_vuelta(servidor, pagina):
    expect = sync_api.expect
    pagina.goto(f"{servidor}/ofertas")
    lista = pagina.get_by_role("region", name="Ofertas")
    expect(lista.get_by_text("Backend Java")).to_be_visible()

    # filtrar Madrid: en la lista solo quedan las de Madrid
    pagina.get_by_role("button", name=re.compile(r"^Madrid")).click()
    expect(pagina).to_have_url(re.compile(r"ciudad=Madrid"))
    expect(lista.get_by_text("Junior Fullstack")).to_have_count(0)
    expect(lista.get_by_text("Desarrollador Python")).to_be_visible()

    # pestaña Mapa: mismos filtros y los mismos puntos
    pagina.get_by_role("link", name="Mapa", exact=True).click()
    expect(pagina).to_have_url(re.compile(r"/mapa\?.*ciudad=Madrid"))
    expect(pagina.get_by_text("2 en esta zona del mapa")).to_be_visible()
    expect(pagina.get_by_text("1 oferta en remoto")).to_have_count(0)  # con un filtro de ciudad no cuentan

    # de vuelta a la lista con los filtros; "Mapa" de una tarjeta lleva a su punto y abre la ficha
    pagina.get_by_role("link", name="Ver todas en la lista").click()
    expect(pagina).to_have_url(re.compile(r"/ofertas\?.*ciudad=Madrid"))
    pagina.get_by_role("link", name="Ver Backend Java en el mapa").click()
    expect(pagina).to_have_url(re.compile(r"/mapa\?.*ciudad=Madrid.*oferta=|/mapa\?.*oferta=.*ciudad=Madrid"))
    expect(pagina.locator("#ficha-titulo")).to_have_text("Backend Java")
    expect(pagina.locator(".punto.elegido")).to_be_visible()  # fuera de su grupo, marcado

    # pulsar el otro punto abre su ficha
    pagina.locator(".punto:not(.elegido)").click()
    expect(pagina.locator("#ficha-titulo")).to_have_text("Desarrollador Python")


def test_interfaz_en_ingles_y_vuelta(servidor, pagina):
    """Inglés (D64): traducción cargada al arrancar, también fechas y países; el botón de la cabecera lo cambia."""
    expect = sync_api.expect
    pagina.goto(f"{servidor}/ofertas")
    pagina.evaluate("localStorage.setItem('jobbot.idioma', 'en')")
    pagina.reload()
    expect(pagina).to_have_title("Offers · jobbot")
    expect(pagina.get_by_role("link", name="Tools")).to_be_visible()
    expect(pagina.get_by_role("button", name=re.compile(r"^Switzerland"))).to_be_visible()  # Intl en inglés
    expect(pagina.get_by_text("5 offers")).to_be_visible()  # plural ICU

    pagina.get_by_role("button", name="Cambiar a español").click()
    expect(pagina).to_have_title("Ofertas · jobbot")
    expect(pagina.get_by_role("button", name=re.compile(r"^Suiza"))).to_be_visible()
    assert pagina.evaluate("localStorage.getItem('jobbot.idioma')") == "es"


def test_ofertas_en_un_mismo_punto_salen_en_lista(servidor, pagina):
    """D67: las ofertas se sitúan por ciudad y muchas comparten punto. El grupo abre una lista (no la espiral de
    Leaflet), ordenada por encaje, que sigue abierta al elegir una y al recargar el mapa con la ficha abierta."""
    expect = sync_api.expect
    storage.guardar_lote([("nueva", {"empresa": f"Valencia {i}", "puesto": puesto, "url": f"https://x.test/v{i}",
                                     "ubicacion": "Valencia", "encaje_rapido": encaje, "lat": 39.47, "lon": -0.376,
                                     "fuente": "adzuna", "id_externo": f"v{i}"}, "")
                          for i, (puesto, encaje) in enumerate([("Tester QA", 45), ("Backend Go", 91),
                                                                ("Data Junior", 52)])])
    pagina.goto(f"{servidor}/mapa?ciudad=Valencia")
    grupo = pagina.locator(".grupo", has_text="3")
    expect(grupo).to_be_visible()
    grupo.click()

    lista = pagina.get_by_role("region", name="Ofertas en este punto")
    expect(lista.get_by_text("3 ofertas en este punto")).to_be_visible()
    filas = lista.get_by_role("button", name=re.compile("Backend Go|Data Junior|Tester QA"))
    expect(filas).to_have_text([re.compile("Backend Go"), re.compile("Data Junior"), re.compile("Tester QA")])
    expect(pagina.locator(".punto:not(.mini)")).to_have_count(0)  # sin espiral

    filas.nth(1).click()
    expect(pagina.locator("#ficha-titulo")).to_have_text("Data Junior")
    expect(filas.nth(1)).to_have_attribute("aria-current", "true")
    filas.nth(0).click()  # la lista sigue ahí: se recorre sin volver a abrir el grupo
    expect(pagina.locator("#ficha-titulo")).to_have_text("Backend Go")

    lista.get_by_role("button", name="Cerrar la lista").click()
    expect(lista).to_have_count(0)

    # también con el teclado: Enter sobre el grupo abre la lista
    pagina.locator(".leaflet-marker-icon", has=pagina.locator(".grupo")).focus()
    pagina.keyboard.press("Enter")
    expect(lista.get_by_text("3 ofertas en este punto")).to_be_visible()


def test_preparar_ensena_el_cv_y_luego_la_carta(servidor, pagina, monkeypatch, tmp_path):
    """D68: Preparar deja ver el CV en cuanto está; la carta llega después, en su propia tarea."""
    from jobbot.services import pipeline

    expect = sync_api.expect
    carta_puede = threading.Event()

    def modelo(system, user, **kw):
        if system is pipeline.SYSTEM_CARTA:
            carta_puede.wait(10)
            return {"carta": "Carta escrita por el modelo.", "idioma": "es"}
        return {"perfil_cierre": "Cierre.", "competencias_destacadas": [], "huecos": []}

    monkeypatch.setattr(pipeline, "claude_json", modelo)
    monkeypatch.setattr(pipeline, "render_cv", lambda pdf, *a, **k: pdf.write_bytes(b"%PDF"))
    monkeypatch.setattr(pipeline, "OUT_DIR", tmp_path / "salidas")
    storage.record_offer("apta", {"empresa": "Acme", "puesto": "Backend Junior", "url": "https://x.test/acme",
                                  "info": "alta", "puntuacion": 80, "descripcion": "Buscamos backend junior. " * 20})
    [o] = [x for x in storage.ofertas() if x["empresa"] == "Acme"]
    pagina.goto(f"{servidor}/ofertas?oferta={o['huella'][:8]}")
    expect(pagina.locator("#ficha-titulo")).to_have_text("Backend Junior")
    pagina.get_by_role("button", name="Preparar CV y carta").click()

    expect(pagina.get_by_text("Escribiendo la carta… el CV ya se puede ver.")).to_be_visible()
    expect(pagina.get_by_role("link", name="Ver el CV en PDF")).to_be_visible()
    carta_puede.set()
    expect(pagina.locator("#carta")).to_have_value("Carta escrita por el modelo.")
    expect(pagina.get_by_text("Escribiendo la carta… el CV ya se puede ver.")).to_have_count(0)


def test_una_oferta_preparada_o_completada_no_se_pierde(servidor, pagina, monkeypatch, tmp_path):
    """D69: pegar la descripción de una oferta que el modelo puntúa bajo ya no la descarta (antes desaparecía de la
    lista y del mapa); una descartada se recupera; y lo preparado sale en «Para enviar», sea cual sea su encaje."""
    from jobbot.services import pipeline

    expect = sync_api.expect
    monkeypatch.setattr(pipeline, "claude_json", lambda system, user, **kw: {"ofertas": [
        {"empresa": "Acme", "puesto": "Backend Junior", "url": "", "puntuacion": 25}]})
    storage.record_offer("falta descripción", {"empresa": "Acme", "puesto": "Backend Junior",
                                               "url": "https://x.test/acme", "puntuacion": 70})
    storage.record_offer("pendiente", {"empresa": "Lenta", "puesto": "Java Trainee", "url": "https://x.test/lenta",
                                       "pdf": str(tmp_path / "cv.pdf"), "puntuacion": 20})
    [o] = [x for x in storage.ofertas() if x["empresa"] == "Acme"]

    pagina.goto(f"{servidor}/ofertas?oferta={o['huella'][:8]}")
    pagina.get_by_label("Descripción de la oferta").fill(
        "Buscamos backend junior con Java y Spring Boot. " + "Requisito de la oferta. " * 60)
    pagina.get_by_role("button", name="Guardar y preparar").click()
    expect(pagina.get_by_role("status").filter(has_text="El filtro la habría descartado")).to_be_visible()
    expect(pagina.get_by_role("listitem").filter(has_text="puntuación <")).to_be_visible()  # el motivo, en los avisos
    expect(pagina.get_by_role("button", name="Preparar CV y carta")).to_be_visible()  # sigue abierta, a elegir

    pagina.get_by_role("button", name="Descartar").click()
    pagina.get_by_role("button", name="Recuperar la oferta").click()
    expect(pagina.get_by_role("button", name="Preparar CV y carta")).to_be_visible()

    # Para enviar: la preparada con encaje bajo (que el filtro por defecto de Ofertas esconde) está ahí
    pagina.get_by_role("link", name="Para enviar", exact=True).first.click()
    expect(pagina).to_have_url(re.compile(r"/enviar$"))
    lista = pagina.get_by_role("region", name="Para enviar")
    expect(lista.get_by_text("Java Trainee")).to_be_visible()
    expect(lista.get_by_text("Backend Junior")).to_have_count(0)  # sin CV preparado
    lista.get_by_role("button", name=re.compile("Java Trainee")).click()
    expect(pagina.locator("#ficha-titulo")).to_have_text("Java Trainee")


def test_preparar_una_oferta_que_ya_no_esta_disponible(servidor, pagina, monkeypatch, tmp_path):
    """D71: antes de gastar el modelo se mira si la oferta sigue publicada; si no, la ficha lo dice y deja elegir."""
    from jobbot.infra import disponibilidad
    from jobbot.services import pipeline

    expect = sync_api.expect
    monkeypatch.setattr(disponibilidad, "comprobar",
                        lambda url: ("cerrada", "www.adzuna.es dice: «este empleo ya no está disponible»."))
    llamadas = []
    monkeypatch.setattr(pipeline, "claude_json", lambda system, user, **kw: llamadas.append(system) or (
        {"carta": "Carta.", "idioma": "es"} if system is pipeline.SYSTEM_CARTA else {"perfil_cierre": "Cierre."}))
    monkeypatch.setattr(pipeline, "render_cv", lambda pdf, *a, **k: pdf.write_bytes(b"%PDF"))
    monkeypatch.setattr(pipeline, "OUT_DIR", tmp_path / "salidas")
    storage.record_offer("apta", {"empresa": "Acme", "puesto": "Backend Junior", "url": "https://x.test/acme",
                                  "info": "alta", "puntuacion": 80, "descripcion": "Buscamos backend junior. " * 20})
    [o] = [x for x in storage.ofertas() if x["empresa"] == "Acme"]

    pagina.goto(f"{servidor}/ofertas?oferta={o['huella'][:8]}")
    pagina.get_by_role("button", name="Preparar CV y carta").click()
    aviso = pagina.get_by_role("alert").filter(has_text="parece que la oferta ya no está disponible")
    expect(aviso).to_be_visible()
    expect(aviso.get_by_text("este empleo ya no está disponible", exact=False)).to_be_visible()
    assert llamadas == []

    aviso.get_by_role("button", name="Preparar igualmente").click()
    expect(pagina.locator("#carta")).to_have_value("Carta.")
    expect(aviso).to_have_count(0)


def test_semilla_de_la_ronda_a_empresas_vigiladas(servidor, pagina, monkeypatch):
    """D87: una ronda recién cerrada -> buscar su página de empleo -> vigilarla -> sale en Empresas."""
    from jobbot.infra import rondas
    from jobbot.infra.fuentes import techeu
    from jobbot.services import semilla

    expect = sync_api.expect
    rondas.guardar_lote([{"id": "R1", "fecha": "2026-12-04", "etapa": "Seed", "importe_eur": 2_500_000,
                          "inversores": ["Fondo Uno"], "empresa_id": "E1", "empresa": "Lumen Rutas", "pais": "Spain",
                          "ciudad": "Madrid", "sectores": ["Software"], "url": "https://funding.tech.eu/deals/R1"}])
    monkeypatch.setattr(techeu, "web_de_empresa", lambda empresa_id, sesion=None: "https://lumen.example")
    monkeypatch.setattr(semilla, "pagina_empleo", lambda web: ("lever", "lumen"))

    pagina.goto(f"{servidor}/ofertas")
    pagina.get_by_role("link", name="Semilla", exact=True).click()
    expect(pagina.get_by_text("Lumen Rutas")).to_be_visible()
    expect(pagina.get_by_text("Inversores: Fondo Uno")).to_be_visible()
    expect(pagina.get_by_role("link", name="Ver la ronda en Tech.eu")).to_have_attribute(
        "href", "https://funding.tech.eu/deals/R1")
    pagina.get_by_role("button", name="Buscar su página de empleo").click()
    expect(pagina.get_by_text("Página de empleo en Lever.")).to_be_visible()
    expect(pagina.get_by_role("button", name="Vigilar todas sus ofertas")).to_be_visible()
    # D89: su propia búsqueda, aquí acotada a «java», sin depender de las búsquedas generales (no hay ninguna)
    pagina.get_by_role("button", name="Elegir cuáles").click()
    pagina.get_by_label("Palabras (opcional)").fill("java")
    pagina.get_by_role("button", name="Vigilar estas ofertas").click()
    expect(pagina.get_by_role("status")).to_contain_text("Lumen Rutas está en Empresas vigiladas")
    expect(pagina.get_by_role("status")).to_contain_text("«java»")
    pagina.get_by_role("link", name="Ya la vigilas").click()
    expect(pagina.get_by_text("Lever · lumen.")).to_be_visible()
    expect(pagina.get_by_text("Filtro propio: «java»")).to_be_visible()
    # cambiarlo desde Empresas: sin palabras, todas
    pagina.get_by_role("button", name="Filtro").click()
    pagina.get_by_label("Palabras (opcional)").fill("")
    pagina.get_by_role("button", name="Guardar").click()
    expect(pagina.get_by_text("Filtro propio: todas sus ofertas")).to_be_visible()

"""CV en PDF a partir de jobbot/plantilla/cv.html.j2 (formato fijo)."""
import json
import os
import sys
import threading
from pathlib import Path

from jobbot.config import TEMPLATE_DIR

FALTA_CHROMIUM = ("Falta el navegador con el que jobbot hace el PDF del CV (Chromium, unos 150 MB): "
                  "ejecuta `jobbot instalar` (o `py -m playwright install chromium`) y vuelve a intentarlo.")

MAX_PERFIL = 650  # caracteres; el CV modelo ocupa una página y el perfil mide ~560
SECCIONES_COMP = [("backend", "Backend"), ("bases_de_datos", "Bases de datos"), ("testing", "Testing"),
                  ("herramientas", "DevOps y herramientas"), ("frontend", "Frontend")]
# Cada PDF arranca un Chromium (~150 MB): como mucho dos a la vez, el resto espera su turno (D84). Sin esto, muchos
# «Preparar» seguidos (en la demo, de cualquiera) se quedaban sin memoria.
MAX_A_LA_VEZ = 2
_turnos = threading.BoundedSemaphore(MAX_A_LA_VEZ)


def render_cv(path: Path, perfil: str, destacadas: list[str], adyacentes: list[str] | None,
              cv: dict):
    """PDF a partir de plantilla/cv.html.j2 (formato fijo); el modelo solo aporta perfil y orden de competencias.
    `cv`: el CV con el que se prepara (D29), siempre explícito (el maestro puede no existir, D91)."""
    from jinja2 import Environment, FileSystemLoader, select_autoescape
    from playwright.sync_api import sync_playwright

    if not chromium_disponible():  # antes de nada: un error claro en vez del de Playwright
        raise ValueError(FALTA_CHROMIUM)

    perfil = " ".join((perfil or "").split())
    if not perfil or len(perfil) > MAX_PERFIL:
        perfil = cv["perfil_base"]
    dest = {x.lower() for x in destacadas}
    comp = [(nombre, sorted(cv["competencias"][k], key=lambda x: 0 if x.lower() in dest else 1))  # sort estable
            for k, nombre in SECCIONES_COMP if cv["competencias"].get(k)]
    ok = lambda t: "COMPLETAR" not in t and "VERIFICAR" not in t
    exp = [{**e, "logros": [lg for lg in e.get("logros", []) if ok(lg)]} for e in cv["experiencia"]]

    tdir = TEMPLATE_DIR
    env = Environment(loader=FileSystemLoader(tdir), autoescape=select_autoescape(["j2"], default_for_string=True))
    html = env.get_template("cv.html.j2").render(
        css=(tdir / "cv.css").read_text(encoding="utf-8"), d=cv["datos"], perfil=perfil, educacion=cv["educacion"],
        experiencia=exp, competencias=comp, adyacentes=adyacentes or [], idiomas=cv.get("idiomas", []),
        habilidades=cv.get("habilidades_blandas", []))
    with _turnos, sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.set_content(html)
        page.pdf(path=str(path), prefer_css_page_size=True, print_background=True)
        browser.close()


def _carpeta_navegadores() -> Path:
    """Dónde instala Playwright sus navegadores (la misma regla que Playwright)."""
    import playwright

    propia = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "")
    if propia == "0":  # dentro del propio paquete
        return Path(playwright.__file__).parent / "driver" / "package" / ".local-browsers"
    if propia:
        ruta = Path(propia)
        if ruta.is_absolute():
            return ruta
        return Path(os.path.abspath(Path(os.environ.get("INIT_CWD") or Path.cwd()) / ruta))
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "ms-playwright"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "ms-playwright"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "ms-playwright"


def chromium_disponible() -> bool:
    """Si está el Chromium sin ventana que usa el PDF, en la versión que pide el Playwright instalado. Sin abrirlo:
    se mira la carpeta (D91). Si no se puede saber, se da por bueno: el PDF dirá el error de verdad."""
    try:
        import playwright

        navegadores = json.loads((Path(playwright.__file__).parent / "driver" / "package" / "browsers.json")
                                 .read_text(encoding="utf-8"))["browsers"]
        revision = next(b["revision"] for b in navegadores if b["name"] == "chromium-headless-shell")
    except (ImportError, OSError, ValueError, KeyError, StopIteration):
        return True
    return (_carpeta_navegadores() / f"chromium_headless_shell-{revision}").is_dir()

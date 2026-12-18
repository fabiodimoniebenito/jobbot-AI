"""Configuración: rutas y variables de entorno. Desde el repositorio los datos viven en data/; instalado como paquete,
en la carpeta del usuario (D91)."""
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping

from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent.parent
# Desde el repositorio (también con `pip install -e .`) está el wrapper jobbot.py de la raíz, que no va en el paquete
# instalado: así se distingue una copia del repo de un `pip install jobbot` (cuyo BASE es site-packages).
EN_REPO = (BASE / "jobbot.py").is_file()


def carpeta_datos(en_repo: bool, entorno: Mapping[str, str], sistema: str = sys.platform,
                  inicio: Path | None = None) -> Path:
    """Dónde guarda jobbot sus datos: JOBBOT_DATA si está; si no, data/ del repo o, instalado, la carpeta de datos
    del usuario (la misma que usará el escritorio, W6)."""
    if entorno.get("JOBBOT_DATA", "").strip():
        return Path(entorno["JOBBOT_DATA"].strip())
    if en_repo:
        return BASE / "data"
    inicio = inicio or Path.home()
    if sistema == "win32":
        return Path(entorno.get("LOCALAPPDATA") or inicio / "AppData" / "Local") / "jobbot"
    return Path(entorno.get("XDG_DATA_HOME") or inicio / ".local" / "share") / "jobbot"


# .env: el del repo antes de nada (puede poner JOBBOT_DATA); instalado, uno opcional en la carpeta de datos. Lo
# normal fuera del repo es configurar jobbot desde Ajustes, que va en la base.
if EN_REPO:
    load_dotenv(BASE / ".env")
DATA_DIR = carpeta_datos(EN_REPO, os.environ)
if not EN_REPO:
    load_dotenv(DATA_DIR / ".env")

_CASA_CV = BASE if EN_REPO else DATA_DIR  # dónde se busca por defecto el CV (puede no existir: D91)
CV_FILE = Path(os.getenv("CV_FILE", _CASA_CV / "cv_base.json"))
TEMPLATE_DIR = Path(__file__).resolve().parent / "plantilla"
MASTER_CV = Path(os.getenv("MASTER_CV", _CASA_CV / "cv_maestro.pdf"))  # CV maestro: manda sobre cv_base.json

# Demo pública (D72, D75): sin login, así que solo en este modo la web admite nombres de host que no son de este
# equipo (JOBBOT_HOSTS, separados por comas: el dominio donde se publica).
MODO_DEMO = os.getenv("JOBBOT_DEMO", "") == "1"
HOSTS_PUBLICOS = frozenset(h.strip().lower() for h in os.getenv("JOBBOT_HOSTS", "").split(",") if h.strip())

# OCR de CVs escaneados (D49): ruta de tesseract.exe si no está en el PATH; idiomas de tessdata
TESSERACT_CMD = os.getenv("TESSERACT_CMD", "")
OCR_IDIOMAS = os.getenv("OCR_IDIOMAS", "spa+eng")
OLLAMA_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "6144"))  # cabe la carta con la descripción recortada; menos = más rápido
# cuánto sigue Ollama con el modelo en memoria tras usarlo (D68): evita recargarlo y reaprovecha la parte fija del
# prompt (instrucciones + CV) entre una oferta y otra. Ocupa la RAM del modelo mientras tanto.
OLLAMA_KEEP_ALIVE = os.getenv("OLLAMA_KEEP_ALIVE", "30m")
MAX_DESC_CARTA = int(os.getenv("MAX_DESC_CARTA", "3500"))  # caracteres de la oferta que ve el modelo de redacción
# Puestos que se descartan por el título sin llamar al modelo (raíces; coma para separar). Ver DECISIONES.md
_EXCLUIR = ("camarer, cociner, ayudante de cocina, dependient, cajer, reponedor, mozo, limpieza, repartidor, conductor, "
            "teleoperador, recepcionista, socorrista, monitor de , monitora, preparador, agente de ventas, vendedor, beauty advisor, "
            "sales associate, waiter")
EXCLUIR_TITULOS_DEFECTO = [x.strip() for x in _EXCLUIR.split(",") if x.strip()]
# Jooble: cada clave solo vale en la web de su país (la de Irlanda, en ie.jooble.org): {pais} y {clave} se rellenan (D60)
JOOBLE_URL = os.getenv("JOOBLE_URL", "https://{pais}.jooble.org/api/{clave}")


# Ajustes (D62): lo que el usuario puede cambiar desde la web. Orden: Ajustes (la base) > .env > valor por defecto.
# Se leen al usarlos con ajuste(clave), nunca al importar, para que un cambio en la web se note sin reiniciar.
@dataclass(frozen=True)
class Ajuste:
    grupo: str  # modelo | ofertas | fuentes | gmail | mapa
    defecto: str | Callable[[], str] = ""
    secreto: bool = False
    tipo: str = "texto"  # texto | entero | opcion | url | lista | correo | jooble
    opciones: tuple[str, ...] = ()
    minimo: int | None = None
    maximo: int | None = None


def _segun_proveedor(ollama: str, anthropic: str) -> Callable[[], str]:
    return lambda: ollama if ajuste("LLM_PROVIDER") == "ollama" else anthropic


AJUSTES: dict[str, Ajuste] = {
    "LLM_PROVIDER": Ajuste("modelo", "anthropic", tipo="opcion", opciones=("anthropic", "ollama")),
    "ANTHROPIC_API_KEY": Ajuste("modelo", secreto=True),
    "CLAUDE_MODEL": Ajuste("modelo", _segun_proveedor("qwen2.5:14b", "claude-sonnet-5-5")),  # carta y CV
    "SCORE_MODEL": Ajuste("modelo", _segun_proveedor("qwen2.5:7b", "claude-haiku-5-5")),  # extraer y puntuar
    "IMPORT_MODEL": Ajuste("modelo", lambda: ajuste("SCORE_MODEL")),  # pasar un CV subido a JSON (D50)
    "OLLAMA_URL": Ajuste("modelo", "http://localhost:11434", tipo="url"),
    "MIN_SCORE": Ajuste("ofertas", "65", tipo="entero", minimo=0, maximo=100),
    "EXCLUIR_TITULOS": Ajuste("ofertas", _EXCLUIR, tipo="lista"),
    # Radar: clave gratuita de developer.adzuna.com, de cada usuario (D26)
    "ADZUNA_APP_ID": Ajuste("fuentes"),
    "ADZUNA_APP_KEY": Ajuste("fuentes", secreto=True),
    # Jooble (D59): una clave por país, gratis en <país>.jooble.org/api/about. Formato "es:CLAVE,ie:CLAVE"
    "JOOBLE_CLAVES": Ajuste("fuentes", secreto=True, tipo="jooble"),
    # Semilla (D87): países de las rondas de Tech.eu, en inglés como los escribe Tech.eu ("Spain, Portugal, UK")
    "SEMILLA_PAISES": Ajuste("fuentes", "Spain", tipo="lista"),
    "GMAIL_USER": Ajuste("gmail", tipo="correo"),
    "GMAIL_APP_PASSWORD": Ajuste("gmail", secreto=True),  # contraseña de aplicación, no la de la cuenta
    "ALERT_LABEL": Ajuste("gmail", "ofertas"),
    # Teselas del mapa (D28): con el servidor de OpenStreetMap, solo uso personal y ligero
    "MAPA_TESELAS": Ajuste("mapa", "https://tile.openstreetmap.org/{z}/{x}/{y}.png", tipo="url"),
    "MAPA_ATRIBUCION": Ajuste("mapa", '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'),
}

_fuente: Callable[[str], str | None] | None = None


def registrar_fuente(fuente: Callable[[str], str | None]):
    """infra.ajustes registra aquí la lectura de la base: config no depende de infra (las capas van hacia dentro)."""
    global _fuente
    _fuente = fuente


def origen(clave: str) -> str:
    """De dónde sale el valor: "ajustes" (la web), "env" (.env o el entorno) o "defecto"."""
    if _fuente is not None and _fuente(clave) is not None:
        return "ajustes"
    return "env" if os.getenv(clave, "").strip() else "defecto"


def ajuste(clave: str) -> str:
    a = AJUSTES[clave]
    if clave == "LLM_PROVIDER" and MODO_DEMO:  # la demo no llama a ningún modelo (D77)
        return "demo"
    if _fuente is not None and (v := _fuente(clave)) is not None:
        return v
    if v := os.getenv(clave, "").strip():  # vacío en .env = sin poner (la plantilla trae "GMAIL_USER=")
        return v
    return a.defecto() if callable(a.defecto) else a.defecto


def secretos_en_entorno() -> list[str]:
    """Los ajustes secretos con valor en el entorno: la demo pública no arranca con ninguno (D75)."""
    return [clave for clave, a in AJUSTES.items() if a.secreto and os.getenv(clave, "").strip()]


def min_score() -> int:
    return int(ajuste("MIN_SCORE"))


def excluir_titulos() -> list[str]:
    return [x.strip().lower() for x in ajuste("EXCLUIR_TITULOS").split(",") if x.strip()]


def semilla_paises() -> list[str]:
    return [x.strip() for x in ajuste("SEMILLA_PAISES").split(",") if x.strip()]


def jooble_claves() -> dict[str, str]:
    return {p.strip().lower(): c.strip() for p, _, c in (x.partition(":") for x in ajuste("JOOBLE_CLAVES").split(","))
            if p.strip() and c.strip()}


# Geocodificación por ciudad con caché (D28). Política de uso de Nominatim: máx. 1 petición/s, sin consultas masivas,
# User-Agent propio: https://operations.osmfoundation.org/policies/nominatim/
GEOCODER_URL = os.getenv("GEOCODER_URL", "https://nominatim.openstreetmap.org/search")
GEOCODER_USER_AGENT = os.getenv("GEOCODER_USER_AGENT", "jobbot/0.1 (+https://github.com/fabiodimoniebenito/jobbot-AI)")

# Datos generados, en DATA_DIR (arriba: data/ del repo, la carpeta del usuario o JOBBOT_DATA; en la demo, /data, D75)
OUT_DIR = DATA_DIR / "salidas"
DB_FILE = DATA_DIR / "jobbot.db"  # ofertas, borradores y huellas
LOG_FILE = DATA_DIR / "registro.csv"
OFFERS_HTML = DATA_DIR / "ofertas.html"
# Formato antiguo: solo los lee `migrar`, ya no se escriben
PENDING_FILE = DATA_DIR / "pendientes.json"
SEEN_FILE = DATA_DIR / "vistas.json"
OFFERS_FILE = DATA_DIR / "ofertas.json"

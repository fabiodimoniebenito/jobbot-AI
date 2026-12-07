"""Configuración: rutas y variables de entorno. Los datos generados viven en data/."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent.parent
load_dotenv(BASE / ".env")

CV_FILE = Path(os.getenv("CV_FILE", BASE / "cv_base.json"))
TEMPLATE_DIR = BASE / "plantilla"
MASTER_CV = Path(os.getenv("MASTER_CV", BASE / "CV_Fabio_Dimonie_Junior_Backend.pdf"))  # CV maestro: manda sobre cv_base.json

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "anthropic").lower()  # "anthropic" | "ollama"
# OCR de CVs escaneados (D49): ruta de tesseract.exe si no está en el PATH; idiomas de tessdata
TESSERACT_CMD = os.getenv("TESSERACT_CMD", "")
OCR_IDIOMAS = os.getenv("OCR_IDIOMAS", "spa+eng")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
OLLAMA_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "6144"))  # cabe la carta con la descripción recortada; menos = más rápido
_DEF_MODEL, _DEF_SCORE = (("qwen2.5:14b", "qwen2.5:7b") if LLM_PROVIDER == "ollama"
                          else ("claude-sonnet-5-5", "claude-haiku-5-5"))
MODEL = os.getenv("CLAUDE_MODEL", _DEF_MODEL)  # carta y CV (calidad de redacción)
SCORE_MODEL = os.getenv("SCORE_MODEL", _DEF_SCORE)  # extracción y puntuación (barato)
IMPORT_MODEL = os.getenv("IMPORT_MODEL", SCORE_MODEL)  # pasar un CV subido a JSON: copiar, no redactar (D50)
MIN_SCORE = int(os.getenv("MIN_SCORE", "65"))
MAX_DESC_CARTA = int(os.getenv("MAX_DESC_CARTA", "3500"))  # caracteres de la oferta que ve el modelo de redacción
# Puestos que se descartan por el título sin llamar al modelo (raíces; coma para separar). Ver DECISIONES.md
_EXCLUIR = ("camarer, cociner, ayudante de cocina, dependient, cajer, reponedor, mozo, limpieza, repartidor, conductor, "
            "teleoperador, recepcionista, socorrista, monitor de , monitora, preparador, agente de ventas, vendedor, beauty advisor, "
            "sales associate, waiter")
EXCLUIR_TITULOS_DEFECTO = [x.strip() for x in _EXCLUIR.split(",") if x.strip()]
EXCLUIR_TITULOS = [x.strip().lower() for x in os.getenv("EXCLUIR_TITULOS", _EXCLUIR).split(",") if x.strip()]

# Radar (docs/PLAN_WEB.md): clave gratuita de developer.adzuna.com, de cada usuario (D26)
ADZUNA_APP_ID = os.getenv("ADZUNA_APP_ID", "")
ADZUNA_APP_KEY = os.getenv("ADZUNA_APP_KEY", "")
# Jooble (D59): una clave por país, gratis en <país>.jooble.org/api/about. Formato "es:CLAVE,ie:CLAVE"
JOOBLE_CLAVES = {p.strip().lower(): c.strip() for p, _, c in
                 (x.partition(":") for x in os.getenv("JOOBLE_CLAVES", "").split(",")) if p.strip() and c.strip()}
# cada clave solo vale en la web de su país (la de Irlanda, en ie.jooble.org): {pais} y {clave} se rellenan (D60)
JOOBLE_URL = os.getenv("JOOBLE_URL", "https://{pais}.jooble.org/api/{clave}")
# Geocodificación por ciudad con caché (D28). Política de uso de Nominatim: máx. 1 petición/s, sin consultas masivas,
# User-Agent propio: https://operations.osmfoundation.org/policies/nominatim/
GEOCODER_URL = os.getenv("GEOCODER_URL", "https://nominatim.openstreetmap.org/search")
# Teselas del mapa de la web (D28): configurable; con el servidor de OpenStreetMap, solo uso personal y ligero
MAPA_TESELAS = os.getenv("MAPA_TESELAS", "https://tile.openstreetmap.org/{z}/{x}/{y}.png")
MAPA_ATRIBUCION = os.getenv("MAPA_ATRIBUCION", '&copy; <a href="https://www.openstreetmap.org/copyright">'
                            "OpenStreetMap</a>")
GEOCODER_USER_AGENT = os.getenv("GEOCODER_USER_AGENT", "jobbot/0.1 (+https://github.com/fabiodimoniebenito/jobbot-AI)")

DATA_DIR = BASE / "data"
OUT_DIR = DATA_DIR / "salidas"
DB_FILE = DATA_DIR / "jobbot.db"  # ofertas, borradores y huellas
LOG_FILE = DATA_DIR / "registro.csv"
OFFERS_HTML = DATA_DIR / "ofertas.html"
# Formato antiguo: solo los lee `migrar`, ya no se escriben
PENDING_FILE = DATA_DIR / "pendientes.json"
SEEN_FILE = DATA_DIR / "vistas.json"
OFFERS_FILE = DATA_DIR / "ofertas.json"

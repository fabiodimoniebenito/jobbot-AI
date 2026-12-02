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
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
OLLAMA_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "6144"))  # cabe la carta con la descripción recortada; menos = más rápido
_DEF_MODEL, _DEF_SCORE = (("qwen2.5:14b", "qwen2.5:7b") if LLM_PROVIDER == "ollama"
                          else ("claude-sonnet-5-5", "claude-haiku-5-5"))
MODEL = os.getenv("CLAUDE_MODEL", _DEF_MODEL)  # carta y CV (calidad de redacción)
SCORE_MODEL = os.getenv("SCORE_MODEL", _DEF_SCORE)  # extracción y puntuación (barato)
MIN_SCORE = int(os.getenv("MIN_SCORE", "65"))
MAX_DESC_CARTA = int(os.getenv("MAX_DESC_CARTA", "3500"))  # caracteres de la oferta que ve el modelo de redacción
# Puestos que se descartan por el título sin llamar al modelo (raíces; coma para separar). Ver DECISIONES.md
_EXCLUIR = ("camarer, cociner, ayudante de cocina, dependient, cajer, reponedor, mozo, limpieza, repartidor, conductor, "
            "teleoperador, recepcionista, socorrista, monitor de , monitora, preparador, agente de ventas, vendedor, beauty advisor, "
            "sales associate, waiter")
EXCLUIR_TITULOS_DEFECTO = [x.strip() for x in _EXCLUIR.split(",") if x.strip()]
EXCLUIR_TITULOS = [x.strip().lower() for x in os.getenv("EXCLUIR_TITULOS", _EXCLUIR).split(",") if x.strip()]

DATA_DIR = BASE / "data"
OUT_DIR = DATA_DIR / "salidas"
DB_FILE = DATA_DIR / "jobbot.db"  # ofertas, borradores y huellas
LOG_FILE = DATA_DIR / "registro.csv"
OFFERS_HTML = DATA_DIR / "ofertas.html"
# Formato antiguo: solo los lee `migrar`, ya no se escriben
PENDING_FILE = DATA_DIR / "pendientes.json"
SEEN_FILE = DATA_DIR / "vistas.json"
OFFERS_FILE = DATA_DIR / "ofertas.json"

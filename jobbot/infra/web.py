import requests

from jobbot import config
from jobbot.domain.text import html_to_text
from jobbot.infra import red


def fetch_page(url: str) -> str:
    """Intenta leer la página de la oferta. LinkedIn y otros suelen bloquear: entonces devuelve ''. Tampoco abre
    direcciones internas (D83): el enlace puede venir del texto de una oferta."""
    if config.MODO_DEMO:  # la demo pública no llama a otras webs (D77)
        return ""
    try:
        r = red.get(url, headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code == 200:
            t = html_to_text(r.text)
            if len(t) > 500:
                return t[:8000]
    except (requests.RequestException, red.UrlNoPermitida):
        pass
    return ""

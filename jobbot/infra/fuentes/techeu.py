"""Tech.eu Funding Explorer (fase Semilla, D87): rondas de startups europeas. API pública sin clave, con licencia
CC BY 4.0: se puede guardar y mostrar citando «Tech.eu Funding Explorer» y enlazando la página de cada ronda.
Límites por IP: 120 peticiones/minuto, 600/hora, 2000/día. Documentación: https://funding.tech.eu/api-docs"""
from urllib.parse import quote

import requests

from jobbot import config
from jobbot.infra.fuentes import FuenteError

API = "https://funding.tech.eu/api/v1"
ATRIBUCION = "Tech.eu Funding Explorer"
ETAPAS = ("Pre-Seed", "Seed")
POR_PAGINA = 100  # el máximo de la API
MAX_PAGINAS = 20  # 2000 rondas por país y etapa: de sobra (España tiene unas 60 al año)


class TecheuError(FuenteError):
    pass


def _get(ruta: str, params: dict | None, sesion) -> dict:
    try:
        r = sesion.get(f"{API}{ruta}", params=params, timeout=30,
                       headers={"User-Agent": config.GEOCODER_USER_AGENT, "Accept": "application/json"})
    except requests.RequestException as ex:
        raise TecheuError(f"No pude conectar con Tech.eu: {ex}") from ex
    if r.status_code == 400:  # p. ej. un país que no conoce: su "hint" dice cuáles valen
        try:
            datos = r.json()
            detalle = f'{datos.get("error", "")}. {datos.get("hint", "")}'.strip(". ")
        except ValueError:
            detalle = r.text[:200]
        raise TecheuError(f"Tech.eu no acepta la consulta: {detalle}")
    if r.status_code == 404:
        raise TecheuError("Tech.eu no tiene ese registro.")
    if r.status_code == 429:
        raise TecheuError("Tech.eu pide que esperemos (demasiadas peticiones); prueba más tarde.")
    if r.status_code != 200:
        raise TecheuError(f"Tech.eu respondió {r.status_code}.")
    try:
        return r.json()
    except ValueError as ex:
        raise TecheuError("Tech.eu devolvió una respuesta que no entiendo.") from ex


def normalizar(x: dict) -> dict:
    """Una ronda de la API con las claves de la tabla `rondas`."""
    empresa = x.get("company") or {}
    return {
        "id": x["id"], "fecha": x.get("date") or "", "etapa": x.get("stage") or "",
        "importe_eur": x.get("amountEur"), "importe": x.get("amountNative"), "moneda": x.get("currency"),
        "inversores": [i for i in x.get("investors") or [] if isinstance(i, str) and i.strip()],
        "empresa_id": empresa.get("id") or "", "empresa": (empresa.get("name") or "").strip(),
        "pais": empresa.get("country") or None, "ciudad": empresa.get("city") or None,
        "sectores": list(empresa.get("sectors") or []),
        "url": x.get("pageUrl") or f"https://funding.tech.eu/deals/{x['id']}", "empresa_url": empresa.get("pageUrl"),
    }


def rondas(pais: str, etapa: str, desde: str | None = None, sesion=requests) -> list[dict]:
    """Las rondas de ese país y etapa (desde `desde`, AAAA-MM-DD, incluida), de la más reciente a la más antigua.
    `pais` va como lo escribe Tech.eu: Spain, Portugal, UK, Germany…"""
    if etapa not in ETAPAS:
        raise TecheuError(f"Etapa no admitida: {etapa}. Valen: {', '.join(ETAPAS)}.")
    params = {"country": pais, "stage": etapa, "limit": POR_PAGINA}
    if desde:
        params["from"] = desde
    encontradas = []
    for _ in range(MAX_PAGINAS):
        datos = _get("/rounds", params, sesion)
        encontradas += [normalizar(x) for x in datos.get("data") or [] if x.get("id")]
        if not (cursor := datos.get("nextCursor")):
            break
        params["after"] = cursor
    return [r for r in encontradas if r["empresa_id"] and r["empresa"]]


def web_de_empresa(empresa_id: str, sesion=requests) -> str | None:
    """La web de la empresa (no viene en la ronda: hace falta su ficha)."""
    web = (_get(f"/companies/{quote(empresa_id, safe='')}", None, sesion).get("website") or "").strip()
    return web if web.startswith(("http://", "https://")) else None

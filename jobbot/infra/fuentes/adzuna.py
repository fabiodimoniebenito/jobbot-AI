"""Conector de la API oficial de Adzuna (D26). Uso personal con la clave del propio usuario; cada anuncio que se
muestre debe llevar la marca "Adzuna" enlazada (condiciones de la API)."""
import requests

from jobbot import config
from jobbot.domain import lugares
from jobbot.domain.text import html_to_text
from jobbot.infra.fuentes import FuenteError, sin_query

API = "https://api.adzuna.com/v1/api/jobs/{pais}/search/{pagina}"
# países de Adzuna (no incluye Irlanda)
PAISES = {"at", "au", "be", "br", "ca", "ch", "de", "es", "fr", "gb", "in", "it", "mx", "nl", "nz", "pl", "sg", "us", "za"}


class AdzunaError(FuenteError):
    pass


def configurada() -> bool:
    return bool(config.ajuste("ADZUNA_APP_ID") and config.ajuste("ADZUNA_APP_KEY"))


def _limpio(html: str | None) -> str:
    return html_to_text(html or "").strip()


def normalizar(r: dict, pais: str) -> dict:
    puesto, desc = _limpio(r.get("title")), _limpio(r.get("description"))
    loc = r.get("location") or {}
    areas = loc.get("area") or []
    predicho = str(r.get("salary_is_predicted", "0")) == "1"
    modalidad = lugares.modalidad(loc.get("display_name"), puesto, descripcion=desc)
    return {
        "fuente": "adzuna",
        "id_externo": str(r.get("id", "")),
        "puesto": puesto,
        "empresa": _limpio((r.get("company") or {}).get("display_name")),
        "ubicacion": loc.get("display_name") or "",
        "ciudad": lugares.ciudad_de_areas(areas) or "",
        "pais": pais,
        "lat": r.get("latitude"),
        "lon": r.get("longitude"),
        "url": sin_query(r.get("redirect_url", "")),
        "descripcion": desc,
        # un salario estimado por Adzuna no es dato de la oferta: no se guarda como si lo fuera
        "salario_min": None if predicho else r.get("salary_min"),
        "salario_max": None if predicho else r.get("salary_max"),
        "publicada": r.get("created"),
        "modalidad": modalidad,
        "remoto": 1 if modalidad == lugares.REMOTO else 0 if modalidad else None,
    }


def buscar(palabras: str, pais: str, lugar: str | None = None, radio_km: int | None = None, paginas: int = 1,
           por_pagina: int = 50, max_dias: int = 30, sesion=requests) -> list[dict]:
    if not configurada():
        raise AdzunaError("Falta la clave de Adzuna: ponla en Herramientas > Ajustes "
                          "(gratis en developer.adzuna.com).")
    pais = (pais or "").lower()
    if pais not in PAISES:
        raise AdzunaError(f"Adzuna no cubre el país '{pais}'. Países: {', '.join(sorted(PAISES))}.")
    params = {"app_id": config.ajuste("ADZUNA_APP_ID"), "app_key": config.ajuste("ADZUNA_APP_KEY"), "what": palabras, "results_per_page": por_pagina,
              "max_days_old": max_dias, "sort_by": "date", "content-type": "application/json"}
    if lugar:
        params["where"] = lugar
        if radio_km:
            params["distance"] = radio_km
    ofertas = []
    for pagina in range(1, paginas + 1):
        try:
            r = sesion.get(API.format(pais=pais, pagina=pagina), params=params, timeout=30)
        except requests.RequestException as ex:
            raise AdzunaError(f"No pude conectar con Adzuna: {ex}") from ex
        if r.status_code in (401, 403):
            raise AdzunaError("Adzuna rechaza la clave (revísala en Ajustes: ADZUNA_APP_ID y ADZUNA_APP_KEY).")
        if r.status_code == 429:
            raise AdzunaError("Límite de peticiones de Adzuna alcanzado; prueba más tarde.")
        if r.status_code != 200:
            raise AdzunaError(f"Adzuna respondió {r.status_code}.")
        resultados = r.json().get("results", [])
        ofertas += [normalizar(x, pais) for x in resultados]
        if len(resultados) < por_pagina:
            break
    return ofertas

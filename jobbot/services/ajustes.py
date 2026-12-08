"""Ajustes de la web (D62): leer, cambiar y probar que una clave funciona. Las pruebas no gastan modelo; Adzuna y Jooble
gastan una petición de su cupo diario por país."""
from jobbot.infra import ajustes
from jobbot.infra.fuentes import FuenteError, adzuna, jooble
from jobbot.llm import client

SERVICIOS = ("modelo", "adzuna", "jooble")


def listar() -> list[dict]:
    return ajustes.listar()


def cambiar(cambios: dict[str, str | None]) -> list[dict]:
    """Guarda todo o nada (ValueError si un valor no vale) y devuelve la lista nueva."""
    ajustes.guardar(cambios)
    return ajustes.listar()


def probar(servicio: str) -> dict:
    try:
        if servicio == "modelo":
            return {"ok": True, "mensaje": client.probar()}
        if servicio == "adzuna":
            if not adzuna.configurada():
                return {"ok": False, "mensaje": "Falta ADZUNA_APP_ID o ADZUNA_APP_KEY."}
            n = len(adzuna.buscar("developer", "es", por_pagina=1))
            return {"ok": True, "mensaje": f"Adzuna acepta la clave ({n} oferta de prueba en España)."}
        if servicio == "jooble":
            paises = jooble.paises()
            if not paises:
                return {"ok": False, "mensaje": "No hay ninguna clave de Jooble."}
            for p in paises:
                jooble.buscar("developer", p, por_pagina=1)
            return {"ok": True, "mensaje": f"Jooble acepta las claves de {', '.join(paises)}."}
    except (ValueError, FuenteError) as ex:
        return {"ok": False, "mensaje": str(ex)}
    raise ValueError(f"No sé probar {servicio}.")

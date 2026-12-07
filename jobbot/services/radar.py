"""Radar: ejecuta las búsquedas en las fuentes, puntúa con el encaje rápido (sin modelo, D25) y guarda lo nuevo."""
import threading

from jobbot.domain.cv import CV
from jobbot.domain.encaje import coincidencias, encaje_rapido
from jobbot.domain.filters import hard_reject, nivel_info
from jobbot.infra import busquedas, cvs, geo, storage
from jobbot.domain.text import identidad
from jobbot.infra.fuentes import FuenteError, adzuna, jooble

NUEVA = "nueva"  # vista en el radar, sin analizar con el modelo


def _nada(mensaje=None, progreso=None):
    pass


def _cv(b: dict) -> dict:
    return cvs.obtener(b["cv_id"])["datos"] if b.get("cv_id") else CV


# orden en que se consultan: la primera que trae una oferta se queda con ella (Adzuna trae descripción entera y
# coordenadas; Jooble, un fragmento)
FUENTES = {"adzuna": adzuna, "jooble": jooble}


def _de_fuentes(b: dict, informar, sesion) -> tuple[list[dict], list[str]]:
    """Ofertas de las fuentes de la búsqueda y errores. Una fuente que falla no para las demás; si fallan todas, error."""
    encontradas, errores = [], []
    pais = b["pais"] or "es"
    elegidas = [f for f in FUENTES if f in b["fuentes"]]
    for n, nombre in enumerate(elegidas):
        informar(f'{nombre.capitalize()}: "{b["palabras"]}" en {b["lugar"] or pais}',
                 progreso=10 + 60 * n // max(1, len(elegidas)))
        kw = {"sesion": sesion} if sesion else {}
        try:
            encontradas += FUENTES[nombre].buscar(b["palabras"], pais, b["lugar"], b["radio_km"], **kw)
        except FuenteError as ex:
            if len(elegidas) == 1:
                raise
            errores.append(f"{nombre.capitalize()}: {ex}")
            informar(errores[-1])
    if elegidas and len(errores) == len(elegidas):
        raise FuenteError("; ".join(errores))
    return encontradas, errores


def ejecutar_busqueda(busqueda_id: int, informar=_nada, sesion=None) -> dict:
    b = busquedas.obtener(busqueda_id)
    cv = _cv(b)
    encontradas, errores = _de_fuentes(b, informar, sesion)
    if b["remoto"]:
        encontradas = [o for o in encontradas if o.get("remoto") == 1]
    filas, vistas, repetidas, descartadas = [], set(), 0, 0
    guardadas = storage.identidades()
    for o in encontradas:
        clave = (o["fuente"], o["id_externo"])
        ident = identidad(o)
        if (clave in vistas or (ident and ident in guardadas) or storage.huella_externa(*clave)
                or storage.ya_vista(o)):
            repetidas += 1
            continue
        vistas.add(clave)
        if ident:
            guardadas.add(ident)  # la misma oferta de otra fuente en esta misma búsqueda
        o.update(busqueda_id=b["id"], analizada=0, info=nivel_info(o.get("descripcion")))
        o["encaje_rapido"], razones = encaje_rapido(o, cv)
        o["encaje_competencias"] = coincidencias(o, cv)
        if motivo := hard_reject(o):
            descartadas += 1
            filas.append(("descartada", o, motivo))
        else:
            o["motivo"] = "Encaje rápido: " + "; ".join(razones)
            filas.append((NUEVA, o, ""))
    storage.guardar_lote(filas)
    busquedas.marcar_ejecutada(b["id"])
    resumen = {"busqueda": b["nombre"], "encontradas": len(encontradas), "nuevas": len(filas) - descartadas,
               "repetidas": repetidas, "descartadas": descartadas}
    if errores:
        resumen["errores"] = errores
    informar(f'{b["nombre"]}: {resumen["nuevas"]} nuevas, {repetidas} ya vistas, {descartadas} descartadas',
             progreso=100)
    return resumen


def ejecutar_activas(informar=_nada, sesion=None) -> list[dict]:
    activas = busquedas.listar(solo_activas=True)
    resultados = []
    for i, b in enumerate(activas):
        informar(f'[{i + 1}/{len(activas)}] {b["nombre"]}', progreso=int(100 * i / max(1, len(activas))))
        try:
            resultados.append(ejecutar_busqueda(b["id"], sesion=sesion))
        except FuenteError as ex:  # una búsqueda mala no para las demás
            informar(f'{b["nombre"]}: {ex}')
            resultados.append({"busqueda": b["nombre"], "error": str(ex)})
    return resultados


# una sola pasada de `ubicar` a la vez; si piden otra mientras tanto, la que corre da otra vuelta al terminar
_ubicando = threading.Lock()
_otra_vuelta = threading.Event()


def ubicar(informar=_nada, sesion=None) -> dict:
    """Pone en el mapa las ofertas que solo traen la ubicación en texto (Gmail, pegadas, radar sin coordenadas).
    Una consulta por (ciudad, país), con caché: lo ya buscado (también lo no encontrado) no vuelve a la red."""
    kw = {"sesion": sesion} if sesion else {}
    revisadas = ubicadas = 0
    probados: set[tuple] = set()  # lo que no se encontró sigue sin coordenadas: no se repite en esta pasada
    _otra_vuelta.set()
    while _otra_vuelta.is_set():
        if not _ubicando.acquire(blocking=False):
            return {"revisadas": 0, "ubicadas": 0, "en_curso": True}  # la que ya corre se encarga
        try:
            while _otra_vuelta.is_set():
                _otra_vuelta.clear()
                grupos = [g for g in storage.lugares_sin_coordenadas() if (g["lugar"], g["pais"]) not in probados]
                for i, g in enumerate(grupos):
                    probados.add((g["lugar"], g["pais"]))
                    revisadas += g["n"]
                    if coords := geo.geocodificar(g["lugar"], g["pais"], **kw):
                        ubicadas += storage.poner_coordenadas_lugar(g["lugar"], g["pais"], *coords)
                    informar(f'{g["lugar"]}: {"situada" if coords else "no encontrada"} ({g["n"]})',
                             progreso=int(100 * (i + 1) / len(grupos)))
        finally:
            _ubicando.release()
    return {"revisadas": revisadas, "ubicadas": ubicadas}

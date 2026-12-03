"""Radar: ejecuta las búsquedas en las fuentes, puntúa con el encaje rápido (sin modelo, D25) y guarda lo nuevo."""
from jobbot.domain.cv import CV
from jobbot.domain.encaje import encaje_rapido
from jobbot.domain.filters import hard_reject, nivel_info
from jobbot.infra import busquedas, cvs, geo, storage
from jobbot.infra.fuentes import adzuna

NUEVA = "nueva"  # vista en el radar, sin analizar con el modelo


def _nada(mensaje=None, progreso=None):
    pass


def _cv(b: dict) -> dict:
    return cvs.obtener(b["cv_id"])["datos"] if b.get("cv_id") else CV


def _de_fuentes(b: dict, informar, sesion) -> list[dict]:
    encontradas = []
    if "adzuna" in b["fuentes"]:
        informar(f'Adzuna: "{b["palabras"]}" en {b["lugar"] or b["pais"]}', progreso=10)
        kw = {"sesion": sesion} if sesion else {}
        encontradas += adzuna.buscar(b["palabras"], b["pais"] or "es", b["lugar"], b["radio_km"], **kw)
    return encontradas


def ejecutar_busqueda(busqueda_id: int, informar=_nada, sesion=None) -> dict:
    b = busquedas.obtener(busqueda_id)
    cv = _cv(b)
    encontradas = _de_fuentes(b, informar, sesion)
    if b["remoto"]:
        encontradas = [o for o in encontradas if o.get("remoto") == 1]
    filas, vistas, repetidas, descartadas = [], set(), 0, 0
    for o in encontradas:
        clave = (o["fuente"], o["id_externo"])
        if clave in vistas or storage.huella_externa(*clave) or storage.ya_vista(o):
            repetidas += 1
            continue
        vistas.add(clave)
        o.update(busqueda_id=b["id"], analizada=0, info=nivel_info(o.get("descripcion")))
        o["encaje_rapido"], razones = encaje_rapido(o, cv)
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
        except adzuna.AdzunaError as ex:  # una búsqueda mala no para las demás
            informar(f'{b["nombre"]}: {ex}')
            resultados.append({"busqueda": b["nombre"], "error": str(ex)})
    return resultados


def ubicar(limite: int = 50, informar=_nada, sesion=None) -> dict:
    """Pone en el mapa las ofertas que solo traen la ubicación en texto (Gmail, pegadas), con caché por ciudad."""
    pendientes = storage.sin_coordenadas(limite)
    ubicadas = 0
    for i, o in enumerate(pendientes):
        kw = {"sesion": sesion} if sesion else {}
        if coords := geo.geocodificar(o["ciudad"] or o["ubicacion"], o["pais"], **kw):
            storage.poner_coordenadas(o["huella"], *coords)
            ubicadas += 1
        informar(progreso=int(100 * (i + 1) / len(pendientes)))
    return {"revisadas": len(pendientes), "ubicadas": ubicadas}

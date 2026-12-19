"""Radar: ejecuta las búsquedas en las fuentes, puntúa con el encaje rápido (sin modelo, D25) y guarda lo nuevo."""
import threading

from jobbot import config

from jobbot.domain.encaje import coincidencias, encaje_rapido
from jobbot.domain.filters import cumple_busqueda, hard_reject, nivel_info
from jobbot.domain.text import identidad
from jobbot.infra import busquedas, cvs, empresas, geo, storage
from jobbot.infra.fuentes import FuenteError, adzuna, ats, jooble

NUEVA = "nueva"  # vista en el radar, sin analizar con el modelo


def _nada(mensaje=None, progreso=None):
    pass


def _cv(b: dict) -> dict:
    """El CV de la búsqueda o, si no tiene, el predeterminado (D91): sin ningún CV no hay encaje que calcular."""
    if b.get("cv_id"):
        return cvs.obtener(b["cv_id"])["datos"]
    return cvs.para_preparar(None)["datos"]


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


def _guardar(pares: list[tuple[dict, dict]]) -> tuple[int, int, int]:
    """Guarda las ofertas nuevas, cada una con la búsqueda que la trae (su CV puntúa el encaje). Repetidas: mismo número
    en la misma fuente, la misma oferta de otra fuente (`text.identidad`, D59) o ya vista. Devuelve (nuevas,
    repetidas, descartadas)."""
    filas, vistas, repetidas, descartadas = [], set(), 0, 0
    guardadas = storage.identidades()
    cvs_: dict = {}
    excluir = config.excluir_titulos()
    for o, b in pares:
        clave = (o["fuente"], o["id_externo"])
        ident = identidad(o)
        if (clave in vistas or (ident and ident in guardadas) or storage.huella_externa(*clave)
                or storage.ya_vista(o)):
            repetidas += 1
            continue
        vistas.add(clave)
        if ident:
            guardadas.add(ident)  # la misma oferta de otra fuente en esta misma pasada
        if b["id"] not in cvs_:  # un CV por búsqueda y pasada (setdefault lo leería en cada oferta)
            cvs_[b["id"]] = _cv(b)
        cv = cvs_[b["id"]]
        o.update(busqueda_id=b["id"], analizada=0, info=nivel_info(o.get("descripcion")))
        o["encaje_rapido"], razones = encaje_rapido(o, cv, excluir)
        o["encaje_competencias"] = coincidencias(o, cv)
        if motivo := hard_reject(o, excluir):
            descartadas += 1
            filas.append(("descartada", o, motivo))
        else:
            o["motivo"] = "Encaje rápido: " + "; ".join(razones)
            filas.append((NUEVA, o, ""))
    storage.guardar_lote(filas)
    return len(filas) - descartadas, repetidas, descartadas


def guardar(ofertas: list[dict], b: dict) -> tuple[int, int, int]:
    """Ofertas que no traen las fuentes (las de la demo, D77), como si las hubiera traído la búsqueda `b`."""
    return _guardar([(o, b) for o in ofertas])


def ejecutar_busqueda(busqueda_id: int, informar=_nada, sesion=None) -> dict:
    b = busquedas.obtener(busqueda_id)
    if b["empresa_id"]:  # la búsqueda propia de una empresa (D89): se lee su página de empleo
        return ejecutar_empresa(b["empresa_id"], informar, sesion)
    encontradas, errores = _de_fuentes(b, informar, sesion)
    if b["remoto"]:
        encontradas = [o for o in encontradas if o.get("remoto") == 1]
    nuevas, repetidas, descartadas = _guardar([(o, b) for o in encontradas])
    busquedas.marcar_ejecutada(b["id"])
    resumen = {"busqueda": b["nombre"], "encontradas": len(encontradas), "nuevas": nuevas,
               "repetidas": repetidas, "descartadas": descartadas}
    if errores:
        resumen["errores"] = errores
    informar(f'{b["nombre"]}: {nuevas} nuevas, {repetidas} ya vistas, {descartadas} descartadas', progreso=100)
    return resumen


def _filtros_de(e: dict) -> list[dict]:
    """Con qué se filtran las ofertas de una empresa: su búsqueda propia si la tiene (D89), aunque esté en pausa
    (entonces no entra nada); si no, las búsquedas activas generales (D61)."""
    propias = busquedas.de_empresa(e["id"])
    if propias:
        return [b for b in propias if b["activa"]]
    return busquedas.listar(solo_activas=True, generales=True)


def filtrar_empresa(empresa_id: int, filtro: dict | None) -> dict:
    """Pone a la empresa su búsqueda propia (D89): `palabras` ("" = todas sus ofertas), `pais` (None = cualquiera) y
    `remoto`. Con `None` se la quita y vuelve a filtrarse con las búsquedas activas generales. Devuelve la empresa."""
    e = empresas.obtener(empresa_id)
    propias = busquedas.de_empresa(empresa_id)
    if filtro is None:
        for b in propias:
            busquedas.borrar(b["id"])
        return empresas.obtener(empresa_id)
    datos = {"palabras": (filtro.get("palabras") or "").strip(), "pais": (filtro.get("pais") or "").lower() or None,
             "remoto": bool(filtro.get("remoto")), "activa": True}
    if propias:
        busquedas.actualizar(propias[0]["id"], datos)
    else:
        busquedas.crear({**datos, "nombre": e["nombre"], "fuentes": [], "empresa_id": empresa_id})
    return empresas.obtener(empresa_id)


def ejecutar_empresa(empresa_id: int, informar=_nada, sesion=None) -> dict:
    """Lee la página de empleo de una empresa y guarda las ofertas que cumplen su búsqueda propia (D89) o, si no
    tiene, alguna búsqueda activa (D61): la página trae todas las suyas, de todo el mundo, y sin filtro la lista se
    llenaría de ruido."""
    e = empresas.obtener(empresa_id)
    activas = _filtros_de(e)
    nombre = f'Empresa {e["nombre"]}'
    if not activas:
        if e["filtro"]:
            raise FuenteError(f'La búsqueda de {e["nombre"]} está en pausa.')
        raise FuenteError("No hay búsquedas activas: las ofertas de las empresas se filtran con ellas. Crea una en "
                          "Búsquedas, o dale a la empresa su propio filtro en Empresas.")
    informar(f'{e["nombre"]}: leyendo su página de empleo')
    kw = {"sesion": sesion} if sesion else {}
    todas = ats.buscar(e["ats"], e["token"], e["nombre"], **kw)
    pares = [(o, b) for o in todas if (b := next((b for b in activas if cumple_busqueda(o, b)), None))]
    nuevas, repetidas, descartadas = _guardar(pares)
    empresas.marcar_ejecutada(e["id"])
    informar(f'{e["nombre"]}: {len(todas)} ofertas, {len(pares)} de tus búsquedas, {nuevas} nuevas')
    return {"busqueda": nombre, "encontradas": len(todas), "de_tus_busquedas": len(pares), "nuevas": nuevas,
            "repetidas": repetidas, "descartadas": descartadas}


def ejecutar_activas(informar=_nada, sesion=None) -> list[dict]:
    """Todas las búsquedas activas y, después, las empresas activas que tengan con qué filtrarse (su búsqueda propia
    activa, D89, o alguna búsqueda general). Una que falla no para las demás."""
    generales = busquedas.listar(solo_activas=True, generales=True)
    pasos = [("busqueda", b) for b in generales]
    pasos += [("empresa", e) for e in empresas.listar(solo_activas=True)
              if (e["filtro"]["activa"] if e["filtro"] else generales)]
    resultados = []
    for i, (tipo, x) in enumerate(pasos):
        nombre = x["nombre"] if tipo == "busqueda" else f'Empresa {x["nombre"]}'
        informar(f"[{i + 1}/{len(pasos)}] {nombre}", progreso=int(100 * i / max(1, len(pasos))))
        try:
            ejecutar = ejecutar_busqueda if tipo == "busqueda" else ejecutar_empresa
            resultados.append(ejecutar(x["id"], sesion=sesion))
        except (FuenteError, ValueError) as ex:
            informar(f"{nombre}: {ex}")
            resultados.append({"busqueda": nombre, "error": str(ex)})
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

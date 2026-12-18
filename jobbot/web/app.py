"""API REST de jobbot (FastAPI). Sin login: escucha en 127.0.0.1, salvo la demo pública (D72, D75).

Arranque: `py jobbot.py web` y documentación interactiva en http://127.0.0.1:8000/docs
"""
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, FastAPI, Query, Request
from fastapi.responses import FileResponse, JSONResponse

from jobbot import config
from jobbot.config import OUT_DIR
from jobbot.domain.cv import CV
from jobbot.infra import busquedas, cv_archivo, cvs, db, empresas, rondas, storage, tareas
from jobbot.infra.fuentes import FuenteError, adzuna, ats, jooble
from jobbot.services import acciones, demo, pipeline, radar, rapido, semilla
from jobbot.services import ajustes as servicio_ajustes
from jobbot.services import gmail as servicio_gmail
from jobbot.services import primeros_pasos
from jobbot.services import cvs as servicio_cvs
from jobbot.services.tareas import en_marcha, lanzar
from jobbot.web import esquemas as e


@asynccontextmanager
async def _vida(app: FastAPI):
    tareas.cerrar_interrumpidas()
    if CV is not None:  # sin cv_base.json (instalado, D91) el CV llega por Mis CVs o el agente
        cvs.sincronizar_maestro(CV)
    if config.MODO_DEMO:
        demo.cargar()
    yield


app = FastAPI(title="jobbot", version="0.1", lifespan=_vida,
              generate_unique_id_function=lambda ruta: ruta.name,  # operationId legible en el cliente (D19)
              description="Radar de ofertas, análisis y candidaturas. Nada se envía sin confirmación explícita.")
api = APIRouter(prefix="/api")

# D63: sin login hasta W5, cualquier web abierta en el navegador puede hablar con 127.0.0.1. Se rechaza otro nombre de
# host (DNS rebinding) y, en lo que cambia algo, un Origin de otra web (CSRF): podría, p. ej., poner su OLLAMA_URL.
HOSTS_LOCALES = {"127.0.0.1", "localhost", "::1"}
_SEGUROS = {"GET", "HEAD", "OPTIONS"}
# Lo que la demo pública deja hacer (D77): con el modelo de la demo no cuesta nada ni llama a otras webs, y sus datos
# se rehacen en cada arranque. Lo demás (ajustes, fuentes, Gmail, enviar, CVs, texto libre…) sigue cerrado.
_DEMO_PERMITIDAS = re.compile(r"^/api/(ofertas/[^/]+/(analizar|preparar|estado)|tareas/\d+/cancelar)$")
_DEMO_LANZA_TAREA = re.compile(r"^/api/ofertas/[^/]+/(analizar|preparar)$")
# La demo es de cualquiera (D84): como mucho estas tareas a la vez en la instancia; las demás reciben 429
MAX_TAREAS_DEMO = 6


def _admitidos() -> set[str]:
    """En la demo (D75), también el dominio donde se publica: sin datos reales ni secretos, no hay nada que proteger."""
    return HOSTS_LOCALES | (config.HOSTS_PUBLICOS if config.MODO_DEMO else set())


def _host(valor: str | None) -> str | None:
    return urlsplit(f"//{valor}").hostname if valor else None


# D82: nadie puede meter la interfaz en un marco de otra web (clickjacking: botones propios encima de "Enviar" para
# que los clics del usuario caigan en los nuestros). D63 no lo para: esas peticiones salen de la propia interfaz.
CABECERAS_SEGURIDAD = {
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    # no "no-referrer": las teselas de OpenStreetMap exigen el Referer (con este, solo el origen, nunca la ruta)
    "Referrer-Policy": "strict-origin-when-cross-origin",
}


@app.middleware("http")
async def _solo_esta_web(request: Request, call_next):
    admitidos = _admitidos()
    if _host(request.headers.get("host")) not in admitidos:
        return JSONResponse(status_code=403, content={"detail": "Solo se admiten peticiones a 127.0.0.1 o localhost."})
    origen = request.headers.get("origin")
    if request.method not in _SEGUROS and origen is not None and urlsplit(origen).hostname not in admitidos:
        return JSONResponse(status_code=403, content={"detail": "Petición de otra web rechazada."})
    # La demo es pública y anónima (D75): mientras no haya respuestas de ejemplo, solo se puede mirar. Así nadie
    # cambia los ajustes (p. ej. su OLLAMA_URL) ni hace que el servidor llame a otras webs o al modelo.
    if (config.MODO_DEMO and request.method not in _SEGUROS and request.url.path.startswith("/api")
            and not (request.method == "POST" and _DEMO_PERMITIDAS.match(request.url.path))):
        return JSONResponse(status_code=403, content={"detail": "No disponible en la demo: aquí solo se puede analizar, "
                                                                "preparar y descartar ofertas."})
    if (config.MODO_DEMO and request.method == "POST" and _DEMO_LANZA_TAREA.match(request.url.path)
            and en_marcha() >= MAX_TAREAS_DEMO):
        return JSONResponse(status_code=429, content={"detail": "La demo está muy ocupada ahora mismo: "
                                                                "prueba otra vez en unos segundos."})
    return await call_next(request)


# Starlette: el último middleware registrado es el más externo. Va después de `_solo_esta_web` para envolver sus 403.
@app.middleware("http")
async def _cabeceras_seguridad(request: Request, call_next):
    respuesta = await call_next(request)
    respuesta.headers.update(CABECERAS_SEGURIDAD)
    return respuesta


@app.exception_handler(db.NoEncontrado)
async def _no_encontrado(request: Request, ex: db.NoEncontrado):
    return JSONResponse(status_code=404, content={"detail": str(ex)})


@app.exception_handler(ValueError)
async def _invalido(request: Request, ex: ValueError):
    return JSONResponse(status_code=400, content={"detail": str(ex)})


@app.exception_handler(FuenteError)
async def _fuente(request: Request, ex: FuenteError):
    return JSONResponse(status_code=502, content={"detail": str(ex)})


# --- conversiones -------------------------------------------------------------------------------------------------

def _resumen(o: dict) -> dict:
    remoto = o.get("remoto")
    return {**o, "id": o["huella"][:8], "tiene_borrador": bool(o.get("pdf")),
            "remoto": None if remoto is None else bool(remoto),
            "analizada": None if o.get("analizada") is None else bool(o["analizada"])}


def _detalle(o: dict) -> dict:
    return {**_resumen(o), "carta": acciones.carta_actual(o) if o.get("pdf") else o.get("carta")}


def _bbox(texto: str | None) -> tuple[float, float, float, float] | None:
    if not texto:
        return None
    try:
        oeste, sur, este, norte = (float(x) for x in texto.split(","))
    except ValueError:
        raise ValueError("bbox debe ser 'oeste,sur,este,norte' en grados.") from None
    return oeste, sur, este, norte


def _tarea(tipo: str, funcion, *args) -> dict:
    return {"tarea_id": lanzar(tipo, lambda *a, informar: funcion(*a), *args)}


def _y_ubicar(funcion):
    """Tras traer ofertas, sitúa en el mapa las que llegaron sin coordenadas, en la misma tarea (D56). Un fallo al
    ubicar no estropea lo ya hecho: se avisa y se reintenta en la siguiente."""
    def envuelta(*args, informar):
        resultado = funcion(*args, informar=informar)
        try:
            radar.ubicar(informar=lambda mensaje=None, progreso=None: mensaje and informar(mensaje))
        except tareas.Cancelada:
            raise
        except Exception as ex:
            informar(f"No pude situarlas en el mapa: {ex}")
        return resultado
    return envuelta


# --- general ------------------------------------------------------------------------------------------------------

@api.get("/config", response_model=e.ConfigWeb)
def config_web():
    return {"mapa_teselas": config.ajuste("MAPA_TESELAS"), "mapa_atribucion": config.ajuste("MAPA_ATRIBUCION"),
            "adzuna_configurada": adzuna.configurada(), "proveedor_modelo": config.ajuste("LLM_PROVIDER"),
            "demo": config.MODO_DEMO, "paises_adzuna": sorted(adzuna.PAISES), "paises_jooble": jooble.paises(),
            "semilla_paises": config.semilla_paises()}


@api.get("/primeros-pasos", response_model=e.PrimerosPasos)
def ver_primeros_pasos():
    """Qué falta por configurar y dónde se arregla (no llama al modelo ni a las fuentes)."""
    return primeros_pasos.comprobar()


@api.get("/salud", response_model=e.Salud)
def salud():
    return {"ofertas": storage.consultar(limite=1)[1], "proveedor_modelo": config.ajuste("LLM_PROVIDER"),
            "adzuna_configurada": adzuna.configurada()}


# --- ofertas ------------------------------------------------------------------------------------------------------

def _filtros(estado: str | None = None, activas: bool = False,
             borrador: bool = Query(False, description="solo las que tienen CV preparado y siguen abiertas"),
             q: str | None = Query(None, max_length=200),
             encaje: list[Literal["alto", "medio", "bajo"]] = Query([], description="alto ≥ 70, medio 40-69, bajo < 40"),
             min_encaje: int | None = Query(None, ge=0, le=100), fuente: str | None = None,
             busqueda_id: int | None = None, ciudad: list[str] = Query([]),
             pais: list[str] = Query([]), sin_ubicacion: bool = False,
             remoto: bool | None = Query(None, description="true: suma las remotas a las ciudades; false: las quita"),
             hibrido: bool = False, en_mapa: bool | None = None) -> storage.Filtros:
    """Los filtros de la lista, comunes a las rutas de ofertas (D54)."""
    return storage.Filtros(estado=estado, activas=activas, borrador=borrador, q=q, encaje=tuple(encaje), min_encaje=min_encaje,
                           fuente=fuente, busqueda_id=busqueda_id, ciudades=tuple(ciudad), paises=tuple(pais),
                           sin_ubicacion=sin_ubicacion, remoto=remoto, hibrido=hibrido, en_mapa=en_mapa)


@api.get("/ofertas", response_model=e.PaginaOfertas)
def listar_ofertas(filtros: storage.Filtros = Depends(_filtros),
                   bbox: str | None = Query(None, description="oeste,sur,este,norte"),
                   orden: str = Query("fecha", pattern="^(fecha|puntuacion|encaje)$"),
                   limite: int = Query(100, ge=1, le=1000), desplazamiento: int = Query(0, ge=0)):
    """`activas=true`: sin descartadas ni enviadas (la vista por defecto). `ciudad` y `pais` se pueden repetir.
    `orden=fecha`: por fecha de publicación (si falta, la de alta)."""
    filtros.bbox = _bbox(bbox)
    filas, total = storage.listar(filtros, orden, limite, desplazamiento)
    return {"total": total, "elementos": [_resumen(o) for o in filas]}


TOPE_PUNTOS = 2000


@api.get("/ofertas/puntos", response_model=e.Puntos)
def puntos_ofertas(filtros: storage.Filtros = Depends(_filtros),
                   bbox: str | None = Query(None, description="oeste,sur,este,norte")):
    """Solo para el mapa: las ofertas con posición de la zona visible, con los mismos filtros que la lista. Como mucho
    2000 (las de mejor encaje); `truncado` avisa de que hay más."""
    filtros.bbox = _bbox(bbox)
    lista, total = storage.puntos(filtros, TOPE_PUNTOS)
    return {"puntos": lista, "total": total, "truncado": total > len(lista)}


@api.get("/ofertas/ubicaciones", response_model=e.Ubicaciones)
def contar_ubicaciones(filtros: storage.Filtros = Depends(_filtros)):
    """Botones de ubicación con su número, con los mismos filtros que la lista salvo los de ubicación (que se
    ignoran: ciudad, pais, sin_ubicacion, remoto e hibrido)."""
    return storage.ubicaciones(filtros)


@api.get("/ofertas/estados", response_model=dict[str, int])
def contar_estados():
    """Cuántas ofertas hay en cada estado (pestañas de la interfaz)."""
    return storage.contar_por_estado()


@api.get("/ofertas/{ident}", response_model=e.OfertaDetalle)
def ver_oferta(ident: str):
    return _detalle(storage.buscar(ident))


@api.post("/ofertas", response_model=e.TareaLanzada, status_code=202)
def anadir_oferta(datos: e.OfertaNueva):
    """Analiza una oferta suelta (como `add`, pero sin preparar la carta: eso es /preparar)."""
    if datos.url:
        from jobbot.infra.web import fetch_page

        def leer_y_procesar(url):
            texto = fetch_page(url)
            if not texto:
                raise ValueError("No pude leer esa web (suelen bloquearlo): pega el texto de la oferta.")
            pipeline.process_text(f"URL: {url}\n\n{texto}", "web", origen="manual")
        return {"tarea_id": lanzar("anadir", _y_ubicar(lambda u, informar: leer_y_procesar(u)), datos.url)}
    return {"tarea_id": lanzar("anadir", _y_ubicar(lambda t, informar: pipeline.process_text(t, "web", origen="manual")),
                               datos.texto)}


@api.post("/ofertas/{ident}/analizar", response_model=e.TareaLanzada, status_code=202)
def analizar_oferta(ident: str):
    o = storage.buscar(ident)  # 404 antes de lanzar la tarea
    return _tarea("analizar", lambda h: {"estado": pipeline.analizar(h)["estado"]}, o["huella"])


@api.post("/ofertas/{ident}/descripcion", response_model=e.TareaLanzada, status_code=202)
def completar_oferta(ident: str, datos: e.OfertaNueva):
    o = storage.buscar(ident)
    texto = datos.texto
    if datos.url:
        from jobbot.infra.web import fetch_page
        texto = fetch_page(datos.url) or ""
        if not texto:
            raise ValueError("No pude leer esa web: pega el texto de la oferta.")
    # como Preparar: termina con `ResultadoPreparar` (la carta en otra tarea, o el aviso si el filtro la descartaría)
    return {"tarea_id": lanzar("completar", _y_ubicar(pipeline.completar_en_segundo_plano), o["huella"], texto)}


@api.post("/ofertas/{ident}/preparar", response_model=e.TareaLanzada, status_code=202)
def preparar_oferta(ident: str, datos: e.Preparacion | None = None):
    """CV y carta con el CV elegido (`cv_id`, confirmado) o el predeterminado. La tarea adapta el CV y termina con
    `ResultadoPreparar`: la carta sigue en otra tarea (D68)."""
    o = storage.buscar(ident)
    cv_id = datos.cv_id if datos else None
    forzar = datos.forzar if datos else False
    cvs.para_preparar(cv_id)  # 404/400 antes de lanzar la tarea
    if pipeline.preparando(o["huella"]):
        raise ValueError("Esta oferta ya se está preparando: espera a que termine.")
    return {"tarea_id": lanzar("preparar", pipeline.preparar_en_segundo_plano, o["huella"], cv_id, forzar=forzar)}


@api.put("/ofertas/{ident}/carta", response_model=e.OfertaDetalle)
def guardar_carta(ident: str, datos: e.Carta):
    return _detalle(storage.buscar(acciones.guardar_carta(ident, datos.texto)["huella"]))


@api.post("/ofertas/{ident}/estado", response_model=e.OfertaDetalle)
def cambiar_estado(ident: str, datos: e.CambioEstado):
    accion = {"descartar": acciones.descartar, "recuperar": acciones.recuperar,
              "enviada_a_mano": acciones.enviada_a_mano}[datos.accion]
    o = accion(ident)
    return _detalle(storage.buscar(o["huella"]))


@api.post("/ofertas/{ident}/enviar", response_model=e.OfertaDetalle)
def enviar(ident: str, datos: e.Envio):
    """Envía la candidatura por email. Solo con `{"confirmar": true}` (D2, D34)."""
    o = acciones.enviar(ident, confirmar=datos.confirmar)
    return _detalle(storage.buscar(o["huella"]))


@api.get("/ofertas/{ident}/cv.pdf")
def cv_pdf(ident: str):
    o = storage.buscar(ident)
    if not o.get("pdf"):
        raise db.NoEncontrado("Esta oferta no tiene CV preparado.")
    ruta = Path(o["pdf"]).resolve()
    if not ruta.is_relative_to(OUT_DIR.resolve()) or not ruta.exists():  # solo PDFs de data/salidas
        raise db.NoEncontrado("No encuentro el PDF de esta oferta.")
    return FileResponse(ruta, media_type="application/pdf", filename=ruta.name)


# --- radar --------------------------------------------------------------------------------------------------------

@api.get("/busquedas", response_model=list[e.Busqueda])
def listar_busquedas():
    return busquedas.listar()


@api.post("/busquedas", response_model=e.Busqueda, status_code=201)
def crear_busqueda(datos: e.BusquedaEntrada):
    if datos.cv_id is not None:
        cvs.para_preparar(datos.cv_id)  # solo CVs confirmados (D29)
    return busquedas.obtener(busquedas.crear(datos.model_dump()))


@api.get("/busquedas/{busqueda_id}", response_model=e.Busqueda)
def ver_busqueda(busqueda_id: int):
    return busquedas.obtener(busqueda_id)


@api.patch("/busquedas/{busqueda_id}", response_model=e.Busqueda)
def cambiar_busqueda(busqueda_id: int, datos: e.BusquedaCambio):
    if datos.cv_id is not None:
        cvs.para_preparar(datos.cv_id)
    return busquedas.actualizar(busqueda_id, datos.model_dump(exclude_unset=True))


@api.delete("/busquedas/{busqueda_id}", status_code=204)
def borrar_busqueda(busqueda_id: int):
    busquedas.borrar(busqueda_id)


@api.post("/busquedas/{busqueda_id}/ejecutar", response_model=e.TareaLanzada, status_code=202)
def ejecutar_busqueda(busqueda_id: int):
    busquedas.obtener(busqueda_id)
    return {"tarea_id": lanzar("radar", _y_ubicar(lambda i, informar: radar.ejecutar_busqueda(i, informar)),
                               busqueda_id)}


@api.get("/empresas", response_model=list[e.Empresa])
def listar_empresas():
    return empresas.listar()


@api.post("/empresas", response_model=e.Empresa, status_code=201)
def crear_empresa(datos: e.EmpresaEntrada):
    """La plataforma y el identificador salen de la URL (o de la página, si es de Teamtailor con dominio propio, D88);
    el nombre, si no se da, del identificador."""
    plataforma, token = ats.identificar(datos.url)  # ValueError -> 400
    nombre = (datos.nombre or "").strip() or ats.nombre_sugerido(plataforma, token)
    return empresas.obtener(empresas.crear({"nombre": nombre, "ats": plataforma, "token": token}))


@api.patch("/empresas/{empresa_id}", response_model=e.Empresa)
def cambiar_empresa(empresa_id: int, datos: e.EmpresaCambio):
    return empresas.actualizar(empresa_id, datos.model_dump(exclude_unset=True, exclude_none=True))  # null = no cambiar


@api.delete("/empresas/{empresa_id}", status_code=204)
def borrar_empresa(empresa_id: int):
    empresas.borrar(empresa_id)


@api.put("/empresas/{empresa_id}/filtro", response_model=e.Empresa)
def filtrar_empresa(empresa_id: int, filtro: e.FiltroEmpresa):
    """Su búsqueda propia (D89): sus ofertas ya no dependen de tus búsquedas generales."""
    return radar.filtrar_empresa(empresa_id, filtro.model_dump())


@api.delete("/empresas/{empresa_id}/filtro", response_model=e.Empresa)
def quitar_filtro_empresa(empresa_id: int):
    """Sin búsqueda propia: vuelve a filtrarse con tus búsquedas activas (D61)."""
    return radar.filtrar_empresa(empresa_id, None)


@api.post("/empresas/{empresa_id}/ejecutar", response_model=e.TareaLanzada, status_code=202)
def ejecutar_empresa(empresa_id: int):
    empresas.obtener(empresa_id)
    return {"tarea_id": lanzar("radar", _y_ubicar(lambda i, informar: radar.ejecutar_empresa(i, informar)),
                               empresa_id)}


@api.post("/radar/ejecutar", response_model=e.TareaLanzada, status_code=202)
def ejecutar_radar():
    return {"tarea_id": lanzar("radar", _y_ubicar(lambda informar: radar.ejecutar_activas(informar)))}


@api.post("/radar/ubicar", response_model=e.TareaLanzada, status_code=202)
def ubicar():
    return {"tarea_id": lanzar("ubicar", lambda informar: radar.ubicar(informar=informar))}


@api.get("/radar/resumen", response_model=e.ResumenRadar)
def resumen_radar(bbox: str | None = Query(None, description="oeste,sur,este,norte")):
    return {"zonas": storage.resumen_por_ciudad(_bbox(bbox)), "remotas": storage.contar_remotas()}


# --- semilla (D87) ------------------------------------------------------------------------------------------------

@api.get("/semilla/rondas", response_model=e.PaginaRondas)
def listar_rondas(etapa: Literal["Pre-Seed", "Seed"] | None = None, pais: str | None = Query(None, max_length=60),
                  q: str | None = Query(None, max_length=200), descartadas: bool = False,
                  limite: int = Query(50, ge=1, le=500), desplazamiento: int = Query(0, ge=0)):
    """Rondas Pre-Seed y Seed guardadas, de la más reciente a la más antigua. Datos de Tech.eu Funding Explorer
    (CC BY 4.0): al mostrarlas, enlazar la `url` de cada ronda."""
    filas, total = semilla.listar(etapa=etapa, pais=pais, q=q, descartadas=descartadas, limite=limite,
                                  desplazamiento=desplazamiento)
    return {"total": total, "elementos": filas}


@api.post("/semilla/sincronizar", response_model=e.TareaLanzada, status_code=202)
def sincronizar_semilla():
    """Trae de Tech.eu las rondas nuevas de los países de SEMILLA_PAISES. Resultado: {nuevas, leidas, avisos}."""
    return {"tarea_id": lanzar("semilla", lambda informar: semilla.sincronizar(informar=informar))}


@api.post("/semilla/rondas/{ronda_id}/empleo", response_model=e.TareaLanzada, status_code=202)
def buscar_empleo_ronda(ronda_id: str):
    """Busca la web de la empresa y, en ella, su página de empleo. Resultado de la tarea: la `Ronda` actualizada."""
    rondas.obtener(ronda_id)  # 404 antes de lanzar la tarea
    return {"tarea_id": lanzar("empleo", semilla.buscar_empleo, ronda_id)}


@api.post("/semilla/rondas/{ronda_id}/vigilar", response_model=e.Empresa)
def vigilar_ronda(ronda_id: str, filtro: e.FiltroEmpresa | None = None):
    """Pasa su página de empleo a Empresas vigiladas (D61) con su propia búsqueda (D89): sin cuerpo, todas sus
    ofertas; con él, las que cumplan esas palabras, país o remoto."""
    return semilla.vigilar(ronda_id, filtro.model_dump() if filtro else None)


@api.post("/semilla/rondas/{ronda_id}/estado", response_model=e.Ronda)
def cambiar_estado_ronda(ronda_id: str, datos: e.CambioEstadoRonda):
    return {"descartar": semilla.descartar, "recuperar": semilla.recuperar}[datos.accion](ronda_id)


# --- otras herramientas -------------------------------------------------------------------------------------------

@api.get("/fuentes/gmail", response_model=e.EstadoGmail)
def estado_gmail():
    return servicio_gmail.estado()


@api.post("/fuentes/gmail/probar", response_model=e.Prueba)
def probar_gmail():
    """Inicia sesión y abre la etiqueta, sin leer ni marcar ningún correo."""
    return servicio_gmail.probar()


@api.post("/fuentes/gmail/scan", response_model=e.TareaLanzada, status_code=202)
def leer_alertas_gmail(todos: bool = False):
    """El `scan` de siempre (alertas de Gmail, D24): puntúa con el modelo y marca como leídos los correos procesados.
    `todos`: también los ya leídos. El resultado de la tarea tiene la forma de `ResultadoGmail`."""
    servicio_gmail.comprobar_cuenta()
    return {"tarea_id": lanzar("gmail", _y_ubicar(
        lambda informar: servicio_gmail.leer_alertas(todos, informar=informar)))}


@api.get("/tareas/{tarea_id}", response_model=e.Tarea)
def ver_tarea(tarea_id: int):
    return tareas.obtener(tarea_id)


@api.post("/tareas/{tarea_id}/cancelar", response_model=e.Tarea)
def cancelar_tarea(tarea_id: int):
    """Cancela una adaptación rápida o una importación de CV. Se detiene antes del siguiente paso; una llamada al modelo
    que ya esté en marcha termina igualmente, pero su resultado se descarta (D52)."""
    return tareas.cancelar(tarea_id)


@api.get("/cvs", response_model=list[e.CvResumen])
def listar_cvs():
    return cvs.listar()


@api.post("/cvs", response_model=e.CvDetalle, status_code=201)
def crear_cv(datos: e.CvEntrada):
    """CV rellenado a mano (sin confirmar hasta que lo apruebes)."""
    return cvs.obtener(servicio_cvs.crear(datos.nombre, datos.datos, datos.idioma))


@api.post("/cvs/importar", response_model=e.TareaLanzada, status_code=202)
def importar_cv_texto(datos: e.CvTexto):
    """El modelo convierte el texto de un CV al formato de jobbot. Queda sin confirmar. Resultado de la tarea: {cv_id, avisos}."""
    return {"tarea_id": lanzar("importar_cv", servicio_cvs.importar, datos.nombre, datos.texto, datos.idioma)}


@api.post("/cvs/importar-archivo", response_model=e.TareaLanzada, status_code=202)
async def importar_cv_archivo(request: Request, nombre: str = Query(..., min_length=1, max_length=120)):
    """Cuerpo = bytes del archivo (PDF, DOCX, imagen o TXT, máx. 5 MB); `nombre` es el nombre del archivo."""
    if int(request.headers.get("content-length") or 0) > cv_archivo.MAX_BYTES:  # sin leer nada si ya lo dice
        raise ValueError("El archivo pesa más de 5 MB.")
    if cv_archivo.extension(nombre) not in cv_archivo.EXTENSIONES:
        raise ValueError("Formato no admitido: usa PDF, DOCX, imagen (PNG/JPG), TXT o pega el texto.")
    # por trozos y con tope (D83): sin Content-Length (envío por trozos) request.body() lo leería entero a memoria
    trozos, total = [], 0
    async for trozo in request.stream():
        total += len(trozo)
        if total > cv_archivo.MAX_BYTES:
            raise ValueError("El archivo pesa más de 5 MB.")
        trozos.append(trozo)
    contenido = b"".join(trozos)  # el texto (y el OCR, lento) se saca dentro de la tarea, no aquí
    return {"tarea_id": lanzar("importar_cv", servicio_cvs.importar_archivo, nombre, contenido)}


@api.get("/cvs/{cv_id}", response_model=e.CvDetalle)
def ver_cv(cv_id: int):
    return cvs.obtener(cv_id)


@api.put("/cvs/{cv_id}", response_model=e.CvDetalle)
def editar_cv(cv_id: int, datos: e.CvCambio):
    """Editar el contenido lo deja sin confirmar."""
    return servicio_cvs.editar(cv_id, datos.nombre, datos.idioma, datos.datos)


@api.post("/cvs/{cv_id}/confirmar", response_model=e.CvDetalle)
def confirmar_cv(cv_id: int):
    """El usuario ha revisado el CV: desde ahora se puede usar para preparar ofertas."""
    return cvs.confirmar(cv_id)


@api.post("/cvs/{cv_id}/predeterminado", response_model=e.CvDetalle)
def cv_predeterminado(cv_id: int):
    return cvs.marcar_por_defecto(cv_id)


@api.delete("/cvs/{cv_id}", status_code=204)
def borrar_cv(cv_id: int):
    cvs.borrar(cv_id)


# --- ajustes (D62) ------------------------------------------------------------------------------------------------

@api.get("/ajustes", response_model=list[e.AjusteVista])
def listar_ajustes():
    """Lo configurable desde la web y de dónde sale cada valor. Los secretos no se devuelven nunca."""
    return servicio_ajustes.listar()


@api.put("/ajustes", response_model=list[e.AjusteVista])
def cambiar_ajustes(datos: e.CambioAjustes):
    return servicio_ajustes.cambiar(datos.cambios)


@api.post("/ajustes/probar/{servicio}", response_model=e.Prueba)
def probar_ajuste(servicio: Literal["modelo", "adzuna", "jooble"]):
    """Prueba la clave con lo que hay ahora en Ajustes o en .env (no gasta modelo; Adzuna y Jooble, una petición)."""
    return servicio_ajustes.probar(servicio)


# --- adaptación rápida (D51) --------------------------------------------------------------------------------------

@api.post("/adaptar-rapido", response_model=e.TareaLanzada, status_code=202)
def adaptar_rapido(datos: e.AdaptacionRapida):
    """CV + oferta -> CV en PDF y huecos, y luego la carta, sin guardar la oferta ni el CV. El resultado de la tarea tiene
    la forma de `ResultadoRapido`, con la carta en otra tarea (`tarea_carta`); el PDF se descarga en
    /api/adaptar-rapido/{id}/cv.pdf."""
    if datos.cv_id is not None:
        cvs.para_preparar(datos.cv_id)  # 404/400 antes de lanzar la tarea
    return {"tarea_id": lanzar("adaptar_rapido", rapido.adaptar, **datos.model_dump())}


@api.get("/adaptar-rapido/{ident}/cv.pdf")
def cv_rapido_pdf(ident: str):
    ruta = rapido.pdf(ident)
    return FileResponse(ruta, media_type="application/pdf", filename=ruta.name)


app.include_router(api)

# Interfaz (Angular compilado con `npm run build` en frontend/): un solo origen, sin CORS (D18)
ESTATICOS = Path(__file__).parent / "static"


@app.get("/{ruta:path}", include_in_schema=False)
def interfaz(ruta: str):
    if ruta.startswith("api/"):
        raise db.NoEncontrado(f"No existe /{ruta}.")
    indice = ESTATICOS / "index.html"
    if not indice.exists():
        return JSONResponse({"jobbot": "API en /api y documentación en /docs. Falta compilar la interfaz: "
                                       "cd frontend && npm install && npm run build"})
    archivo = (ESTATICOS / ruta).resolve()
    if ruta and archivo.is_file() and archivo.is_relative_to(ESTATICOS.resolve()):
        return FileResponse(archivo)
    return FileResponse(indice)  # rutas de Angular (/busquedas...): las resuelve el navegador

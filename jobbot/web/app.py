"""API REST de jobbot (FastAPI). Solo escucha en 127.0.0.1 hasta que haya login (W5, D36).

Arranque: `py jobbot.py web` y documentación interactiva en http://127.0.0.1:8000/docs
"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, Query, Request
from fastapi.responses import FileResponse, JSONResponse

from jobbot.config import LLM_PROVIDER, MAPA_ATRIBUCION, MAPA_TESELAS, OUT_DIR
from jobbot.domain.cv import CV
from jobbot.infra import busquedas, cv_archivo, cvs, db, storage, tareas
from jobbot.infra.fuentes import adzuna
from jobbot.infra.gmail import scan_gmail
from jobbot.services import acciones, pipeline, radar, rapido
from jobbot.services import cvs as servicio_cvs
from jobbot.services.tareas import lanzar
from jobbot.web import esquemas as e


@asynccontextmanager
async def _vida(app: FastAPI):
    tareas.cerrar_interrumpidas()
    cvs.sincronizar_maestro(CV)
    yield


app = FastAPI(title="jobbot", version="0.1", lifespan=_vida,
              generate_unique_id_function=lambda ruta: ruta.name,  # operationId legible en el cliente (D19)
              description="Radar de ofertas, análisis y candidaturas. Nada se envía sin confirmación explícita.")
api = APIRouter(prefix="/api")


@app.exception_handler(db.NoEncontrado)
async def _no_encontrado(request: Request, ex: db.NoEncontrado):
    return JSONResponse(status_code=404, content={"detail": str(ex)})


@app.exception_handler(ValueError)
async def _invalido(request: Request, ex: ValueError):
    return JSONResponse(status_code=400, content={"detail": str(ex)})


@app.exception_handler(adzuna.AdzunaError)
async def _adzuna(request: Request, ex: adzuna.AdzunaError):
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


# --- general ------------------------------------------------------------------------------------------------------

@api.get("/config", response_model=e.ConfigWeb)
def config_web():
    return {"mapa_teselas": MAPA_TESELAS, "mapa_atribucion": MAPA_ATRIBUCION,
            "adzuna_configurada": adzuna.configurada(), "proveedor_modelo": LLM_PROVIDER,
            "paises_adzuna": sorted(adzuna.PAISES)}


@api.get("/salud", response_model=e.Salud)
def salud():
    return {"ofertas": storage.consultar(limite=1)[1], "proveedor_modelo": LLM_PROVIDER,
            "adzuna_configurada": adzuna.configurada()}


# --- ofertas ------------------------------------------------------------------------------------------------------

@api.get("/ofertas", response_model=e.PaginaOfertas)
def listar_ofertas(estado: str | None = None, q: str | None = None, min_encaje: int | None = Query(None, ge=0, le=100),
                   fuente: str | None = None, busqueda_id: int | None = None,
                   bbox: str | None = Query(None, description="oeste,sur,este,norte"),
                   orden: str = Query("fecha", pattern="^(fecha|puntuacion|encaje)$"),
                   limite: int = Query(100, ge=1, le=1000), desplazamiento: int = Query(0, ge=0),
                   remoto: bool | None = None, en_mapa: bool | None = None, activas: bool = False):
    """`activas=true`: sin descartadas ni enviadas (la vista por defecto del radar)."""
    filas, total = storage.consultar(estado, q, min_encaje, fuente, busqueda_id, _bbox(bbox), orden, limite,
                                     desplazamiento, remoto, en_mapa, activas)
    return {"total": total, "elementos": [_resumen(o) for o in filas]}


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
        return _tarea("anadir", leer_y_procesar, datos.url)
    return _tarea("anadir", lambda t: pipeline.process_text(t, "web", origen="manual"), datos.texto)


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
    return _tarea("completar", pipeline.completar, o["huella"], texto)


@api.post("/ofertas/{ident}/preparar", response_model=e.TareaLanzada, status_code=202)
def preparar_oferta(ident: str, datos: e.Preparacion | None = None):
    """Carta y CV con el CV elegido (`cv_id`, confirmado) o el predeterminado."""
    o = storage.buscar(ident)
    cv_id = datos.cv_id if datos else None
    cvs.para_preparar(cv_id)  # 404/400 antes de lanzar la tarea
    return _tarea("preparar", pipeline.preparar, o["huella"], cv_id)


@api.put("/ofertas/{ident}/carta", response_model=e.OfertaDetalle)
def guardar_carta(ident: str, datos: e.Carta):
    return _detalle(storage.buscar(acciones.guardar_carta(ident, datos.texto)["huella"]))


@api.post("/ofertas/{ident}/estado", response_model=e.OfertaDetalle)
def cambiar_estado(ident: str, datos: e.CambioEstado):
    o = acciones.descartar(ident) if datos.accion == "descartar" else acciones.enviada_a_mano(ident)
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
    return {"tarea_id": lanzar("radar", lambda i, informar: radar.ejecutar_busqueda(i, informar), busqueda_id)}


@api.post("/radar/ejecutar", response_model=e.TareaLanzada, status_code=202)
def ejecutar_radar():
    return {"tarea_id": lanzar("radar", lambda informar: radar.ejecutar_activas(informar))}


@api.post("/radar/ubicar", response_model=e.TareaLanzada, status_code=202)
def ubicar():
    return {"tarea_id": lanzar("ubicar", lambda informar: radar.ubicar(informar=informar))}


@api.get("/radar/resumen", response_model=e.ResumenRadar)
def resumen_radar(bbox: str | None = Query(None, description="oeste,sur,este,norte")):
    return {"zonas": storage.resumen_por_ciudad(_bbox(bbox)), "remotas": storage.contar_remotas()}


# --- otras herramientas -------------------------------------------------------------------------------------------

@api.post("/fuentes/gmail/scan", response_model=e.TareaLanzada, status_code=202)
def scan():
    """El `scan` de siempre (alertas de Gmail), como herramienta opcional (D24)."""
    procesar = lambda texto, asunto, tarjetas: pipeline.process_text(texto, asunto, tarjetas, origen="gmail")  # noqa: E731
    return _tarea("gmail", scan_gmail, procesar)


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
    if int(request.headers.get("content-length") or 0) > cv_archivo.MAX_BYTES:
        raise ValueError("El archivo pesa más de 5 MB.")
    if cv_archivo.extension(nombre) not in cv_archivo.EXTENSIONES:
        raise ValueError("Formato no admitido: usa PDF, DOCX, imagen (PNG/JPG), TXT o pega el texto.")
    contenido = await request.body()  # el texto (y el OCR, lento) se saca dentro de la tarea, no aquí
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


# --- adaptación rápida (D51) --------------------------------------------------------------------------------------

@api.post("/adaptar-rapido", response_model=e.TareaLanzada, status_code=202)
def adaptar_rapido(datos: e.AdaptacionRapida):
    """CV + oferta -> carta, CV en PDF y huecos, sin guardar la oferta ni el CV. El resultado de la tarea tiene la forma
    de `ResultadoRapido`; el PDF se descarga en /api/adaptar-rapido/{id}/cv.pdf."""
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

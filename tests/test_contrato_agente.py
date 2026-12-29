"""El contrato de jobbot con `jobbot-mcp` (D91): `services/agente.py` es lo único que usa el MCP. Si cambia una firma,
una clave de un resultado o la lista de funciones, este test falla: actualiza las instantáneas de aquí y, si el cambio
rompe al MCP (quitar o renombrar algo, un parámetro obligatorio nuevo, una clave menos), sube `VERSION_CONTRATO`."""
import inspect
import re
import typing
from pathlib import Path

from jobbot.services import agente

VERSION = 2

FIRMAS = {
    "analizar_oferta": "(id: str) -> TareaLanzada",
    "arrancar": "() -> dict",
    "buscar_empleo_ronda": "(ronda_id: str) -> TareaLanzada",
    "confirmar_cv": "(cv_id: int, huella: str) -> CvResumen",
    "contexto_puntuacion": "(id: str) -> ContextoPuntuacion",
    "contexto_adaptacion": "(id: str, cv_id: int | None = None, forzar: bool = False) -> Contexto",
    "crear_busqueda": "(nombre: str, palabras: str, pais: str = 'es', lugar: str | None = None, radio_km: int | None = None, remoto: bool = False, fuentes: list[str] | None = None) -> dict",
    "descartar_oferta": "(id: str) -> Oferta",
    "descartar_ronda": "(ronda_id: str) -> dict",
    "editar_busqueda": "(busqueda_id: int, nombre: str | None = None, palabras: str | None = None, pais: str | None = None, lugar: str | None = None, radio_km: int | None = None, remoto: bool | None = None, fuentes: list[str] | None = None) -> dict",
    "ejecutar_busqueda": "(busqueda_id: int) -> TareaLanzada",
    "ejecutar_empresa": "(empresa_id: int) -> TareaLanzada",
    "ejecutar_radar": "() -> TareaLanzada",
    "estado": "() -> dict",
    "filtrar_empresa": "(empresa_id: int, palabras: str = '', pais: str | None = None, remoto: bool = False) -> dict",
    "guardar_puntuacion": "(id: str, puntuacion: int, motivo: str, anios_requeridos: int | None = None, seniority: str = 'unknown') -> Oferta",
    "guardar_adaptacion": "(id: str, cv_id: int, perfil_cierre: str, competencias: list[str], adyacentes: list[str], carta: str, huecos: list[str] | None = None, avisos: list[str] | None = None, forzar: bool = False) -> Adaptacion",
    "importar_cv": "(nombre: str, datos: dict, lectura: str, idioma: str = 'es') -> CvImportado",
    "listar_busquedas": "() -> list[dict]",
    "listar_cvs": "() -> list[CvResumen]",
    "listar_empresas": "() -> list[dict]",
    "listar_ofertas": "(estado: str | None = None, q: str | None = None, encaje: list[Literal['alto', 'medio', 'bajo']] | None = None, activas: bool = True, orden: Literal['encaje', 'fecha', 'puntuacion'] = 'encaje', limite: int = 20, desplazamiento: int = 0) -> PaginaOfertas",
    "listar_rondas": "(etapa: Optional[Literal['Pre-Seed', 'Seed']] = None, pais: str | None = None, q: str | None = None, descartadas: bool = False, limite: int = 20, desplazamiento: int = 0) -> dict",
    "para_enviar": "(limite: int = 50, desplazamiento: int = 0) -> PaginaOfertas",
    "pausar_busqueda": "(busqueda_id: int, activa: bool) -> dict",
    "pausar_empresa": "(empresa_id: int, activa: bool) -> dict",
    "preparar_oferta": "(id: str, cv_id: int | None = None, forzar: bool = False) -> TareaLanzada",
    "quitar_filtro_empresa": "(empresa_id: int) -> dict",
    "recuperar_oferta": "(id: str) -> Oferta",
    "recuperar_ronda": "(ronda_id: str) -> dict",
    "revisar_cv": "(cv_id: int) -> CvRevision",
    "sincronizar_semilla": "() -> TareaLanzada",
    "texto_de_archivo": "(ruta: str) -> LecturaCv",
    "ver_oferta": "(id: str) -> Oferta",
    "ver_tarea": "(tarea_id: int) -> Tarea",
    "vigilar_empresa": "(url: str, nombre: str | None = None) -> dict",
    "vigilar_ronda": "(ronda_id: str, palabras: str | None = None, pais: str | None = None, remoto: bool = False) -> dict",
}

RESULTADOS = {
    "Adaptacion": ['adyacentes', 'cierre_aceptado', 'competencias', 'descartadas', 'oferta'],
    "Contexto": ['avisos', 'cv', 'cv_id', 'formato', 'idioma_cv', 'mensaje', 'oferta', 'reglas_carta', 'reglas_cv'],
    "ContextoPuntuacion": ['cv_id', 'formato', 'mensaje', 'oferta', 'reglas'],
    "CvImportado": ['avisos', 'cv_id', 'huella'],
    "CvResumen": ['confirmado', 'cv_id', 'idioma', 'nombre', 'origen', 'por_defecto'],
    "LecturaCv": ['lectura', 'reglas', 'texto'],
    "CvRevision": ['confirmado', 'cv_id', 'datos', 'huella', 'idioma', 'nombre', 'por_defecto'],
    "Oferta": ['avisos', 'carta', 'ciudad', 'competencias', 'descripcion_no_confiable', 'empresa', 'encaje', 'estado', 'fuente', 'huecos', 'id', 'modalidad', 'motivo', 'pais', 'pdf', 'puesto', 'puntuacion', 'tiene_borrador', 'url'],
    "OfertaResumen": ['ciudad', 'empresa', 'encaje', 'estado', 'fuente', 'id', 'modalidad', 'pais', 'puesto', 'puntuacion', 'tiene_borrador', 'url'],
    "PaginaOfertas": ['ofertas', 'total'],
    "Tarea": ['error', 'estado', 'id', 'mensajes', 'progreso', 'resultado', 'tipo'],
    "TareaLanzada": ['tarea_id'],
}

# Lo que el agente nunca hace (D73, D90): enviar, marcar como enviada, borrar, Gmail, Ajustes, los hechos del maestro
PROHIBIDO = re.compile(r"enviar|enviada|borrar|gmail|ajuste|send|scan|sync|maestro|cancelar")
PERMITIDAS = {"para_enviar"}  # solo lista lo que el usuario tiene listo para enviar él


def _publicas() -> dict:
    return {n: f for n, f in vars(agente).items()
            if not n.startswith("_") and inspect.isfunction(f) and f.__module__ == agente.__name__}


def test_version_del_contrato():
    assert agente.VERSION_CONTRATO == VERSION, "Cambió VERSION_CONTRATO: actualiza también VERSION aquí."


def test_firmas_del_contrato():
    firmas = {n: str(inspect.signature(f)).replace("typing.", "").replace("jobbot.services.agente.", "")
              for n, f in _publicas().items()}
    assert firmas == FIRMAS


def test_claves_de_los_resultados():
    tipos = {n: sorted(typing.get_type_hints(t)) for n, t in vars(agente).items()
             if isinstance(t, type) and typing.is_typeddict(t)}
    assert tipos == RESULTADOS


def test_nada_de_enviar_borrar_gmail_ni_ajustes():
    for nombre in set(_publicas()) - PERMITIDAS:
        assert not PROHIBIDO.search(nombre), nombre
    codigo = Path(agente.__file__).read_text(encoding="utf-8")
    for llamada in ("acciones.enviar", "enviada_a_mano", "send_mail", "gmail", "ajustes", ".borrar(",
                    "acciones.guardar_carta", "sincronizar_maestro", "sync_cv", "cvs.actualizar", "cvs.borrar",
                    "marcar_por_defecto"):
        assert llamada not in codigo, llamada

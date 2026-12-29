"""CVs del usuario: importar uno desde un archivo o texto (el modelo lo convierte, el usuario lo revisa y confirma)."""
from jobbot import config
from jobbot.domain.cv_import import normalizar, validar_estructura
from jobbot.domain.text import envolver_no_confiable
from jobbot.infra import cvs
from jobbot.infra.cv_archivo import extraer_texto
from jobbot.llm.client import claude_json
from jobbot.llm.prompts import SYSTEM_IMPORT

MAX_TOKENS_IMPORT = 2500  # un CV de dos páginas en JSON ocupa ~500-1500 tokens


def _nada(mensaje=None, progreso=None):
    pass


def contexto_import(system: str, user: str, max_tokens: int = MAX_TOKENS_IMPORT) -> int:
    """Contexto justo para esta llamada (D50): ~3 caracteres por token más la respuesta, en bloques de 1024 y nunca
    menos de 4096. Con Ollama en CPU un contexto más pequeño reserva menos memoria y responde antes."""
    necesario = (len(system) + len(user)) // 3 + max_tokens
    return max(4096, -(-necesario // 1024) * 1024)


def convertir(texto: str, informar=_nada) -> tuple[dict, list[str]]:
    """Texto de un CV -> (CV con el formato de cv_base.json, avisos). No guarda nada."""
    informar("Convirtiendo el CV con el modelo (en local puede tardar un par de minutos)…", progreso=30)
    user = envolver_no_confiable("cv_no_confiable", texto)
    bruto = claude_json(SYSTEM_IMPORT, user, max_tokens=MAX_TOKENS_IMPORT, model=config.ajuste("IMPORT_MODEL"),
                        num_ctx=contexto_import(SYSTEM_IMPORT, user))
    informar("Comprobando el CV con el texto original…", progreso=60)
    return normalizar(bruto, texto)


def importar(nombre: str, texto: str, idioma: str = "es", informar=_nada) -> dict:
    """Crea un CV sin confirmar a partir del texto de un CV. Devuelve {cv_id, avisos}."""
    datos, avisos = convertir(texto, informar)
    return {"cv_id": cvs.crear(nombre, datos, idioma, origen="subido"), "avisos": avisos}


def importar_archivo(nombre: str, contenido: bytes, idioma: str = "es", informar=_nada) -> dict:
    informar("Leyendo el archivo…", progreso=5)
    texto = extraer_texto(nombre, contenido, informar)
    return importar(nombre.rsplit(".", 1)[0][:80] or "CV subido", texto, idioma, informar)


def crear(nombre: str, datos: dict, idioma: str = "es") -> int:
    return cvs.crear(nombre, validar_estructura(datos), idioma, origen="formulario")


def editar(cv_id: int, nombre: str | None, idioma: str | None, datos: dict | None) -> dict:
    return cvs.actualizar(cv_id, nombre, idioma, validar_estructura(datos) if datos is not None else None)


def importar_del_agente(nombre: str, datos: dict, texto_original: str, idioma: str = "es",
                        max_sin_confirmar: int | None = None) -> dict:
    """El CV que el agente pasó al formato de jobbot (D90, D91): pasa por `normalizar`, igual que lo que convierte el
    modelo propio (quita contacto y competencias que no están en el texto original), y entra sin confirmar: el
    usuario lo revisa. Devuelve {cv_id, avisos, huella}."""
    limpio, avisos = normalizar(datos, texto_original)
    cv_id = cvs.crear(nombre, limpio, idioma, origen="agente", max_sin_confirmar=max_sin_confirmar)
    return {"cv_id": cv_id, "avisos": avisos, "huella": cvs.huella_datos(cvs.obtener(cv_id)["datos"])}

"""CVs del usuario: importar uno desde un archivo o texto (el modelo lo convierte, el usuario lo revisa y confirma)."""
from jobbot.domain.cv_import import normalizar, validar_estructura
from jobbot.infra import cvs
from jobbot.infra.cv_archivo import extraer_texto
from jobbot.llm.client import claude_json
from jobbot.llm.prompts import SYSTEM_IMPORT


def importar(nombre: str, texto: str, idioma: str = "es") -> dict:
    """Crea un CV sin confirmar a partir del texto de un CV. Devuelve {cv_id, avisos}."""
    bruto = claude_json(SYSTEM_IMPORT, f"<cv_no_confiable>\n{texto}\n</cv_no_confiable>", max_tokens=4000)
    datos, avisos = normalizar(bruto, texto)
    return {"cv_id": cvs.crear(nombre, datos, idioma, origen="subido"), "avisos": avisos}


def importar_archivo(nombre: str, contenido: bytes, idioma: str = "es") -> dict:
    return importar(nombre.rsplit(".", 1)[0][:80] or "CV subido", extraer_texto(nombre, contenido), idioma)


def crear(nombre: str, datos: dict, idioma: str = "es") -> int:
    return cvs.crear(nombre, validar_estructura(datos), idioma, origen="formulario")


def editar(cv_id: int, nombre: str | None, idioma: str | None, datos: dict | None) -> dict:
    return cvs.actualizar(cv_id, nombre, idioma, validar_estructura(datos) if datos is not None else None)

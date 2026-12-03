"""Texto de un CV subido (txt, md, PDF con texto o DOCX). Sin dependencias nuevas: pypdf ya se usa y DOCX es un zip."""
import io
import re
import zipfile
from xml.etree import ElementTree

MAX_BYTES = 5 * 1024 * 1024
MAX_TEXTO = 30000  # ~8k tokens: un CV razonable cabe de sobra
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _docx(datos: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            if sum(i.file_size for i in z.infolist()) > 50 * 1024 * 1024:  # zip bomba
                raise ValueError("El DOCX es demasiado grande.")
            raiz = ElementTree.fromstring(z.read("word/document.xml"))
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError):
        raise ValueError("No pude leer ese DOCX.") from None
    parrafos = ["".join(t.text or "" for t in p.iter(f"{_W}t")) for p in raiz.iter(f"{_W}p")]
    return "\n".join(parrafos)


def _pdf(datos: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(datos)).pages)
    except PyPdfError:
        raise ValueError("No pude leer ese PDF.") from None


def extraer_texto(nombre: str, datos: bytes) -> str:
    if len(datos) > MAX_BYTES:
        raise ValueError("El archivo pesa más de 5 MB.")
    ext = nombre.lower().rsplit(".", 1)[-1] if "." in nombre else ""
    if ext == "pdf":
        texto = _pdf(datos)
    elif ext == "docx":
        texto = _docx(datos)
    elif ext in ("txt", "md", ""):
        texto = datos.decode("utf-8", errors="replace")
    else:
        raise ValueError("Formato no admitido: usa PDF, DOCX, TXT o pega el texto.")
    texto = re.sub(r"[ \t]+", " ", texto).strip()
    if len(texto) < 80:  # PDF escaneado o "impreso a PDF" como imagen: no hay texto que leer (el OCR queda para después)
        raise ValueError("No encuentro texto en el archivo (¿es una imagen?). Pega el texto del CV a mano.")
    return texto[:MAX_TEXTO]

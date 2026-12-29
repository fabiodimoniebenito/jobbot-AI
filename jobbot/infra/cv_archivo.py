"""Texto de un CV subido (txt, md, PDF con texto o DOCX). Sin dependencias nuevas: pypdf ya se usa y DOCX es un zip."""
import io
import re
import shutil
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.etree import ElementTree

from jobbot.config import OCR_IDIOMAS, TESSERACT_CMD

MAX_BYTES = 5 * 1024 * 1024
MAX_PAGINAS_OCR = 4  # un CV tiene 1-2; limita el tiempo si suben otra cosa
DPI_OCR = 200  # mitad de tiempo que a 300 dpi y el mismo texto en letra de CV (medido, D50)
TIEMPO_OCR = 60  # segundos por página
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


def _ruta_tesseract() -> str:
    return TESSERACT_CMD or shutil.which("tesseract") or r"C:\Program Files\Tesseract-OCR\tesseract.exe"


def disponible_ocr() -> bool:
    exe = _ruta_tesseract()
    return Path(exe).is_file() or bool(shutil.which(exe))


def _tesseract() -> str:
    exe = _ruta_tesseract()
    if not disponible_ocr():
        raise ValueError("El archivo no tiene texto y Tesseract no está instalado (o define TESSERACT_CMD en .env): "
                         "pega el texto del CV a mano.")
    return exe


def _ocr_png(exe: str, png: bytes) -> str:
    try:
        r = subprocess.run([exe, "stdin", "stdout", "-l", OCR_IDIOMAS], input=png, capture_output=True,
                           timeout=TIEMPO_OCR)
    except subprocess.TimeoutExpired:
        raise ValueError("El OCR tardó demasiado: pega el texto del CV a mano.") from None
    if r.returncode != 0:  # lo más común: falta el idioma en tessdata
        raise ValueError(f"Tesseract falló: {r.stderr.decode(errors='replace').strip()[:200]}")
    return r.stdout.decode("utf-8", errors="replace")


def _ocr_pdf(datos: bytes, informar=None) -> str:
    """OCR local (D49): cada página se renderiza a 200 dpi y las páginas se leen con Tesseract en paralelo (D50)."""
    import pypdfium2 as pdfium

    exe = _tesseract()
    try:
        pdf = pdfium.PdfDocument(datos)
    except pdfium.PdfiumError:
        raise ValueError("No pude abrir ese PDF.") from None
    n = min(len(pdf), MAX_PAGINAS_OCR)
    pngs = []
    for i in range(n):  # pdfium no admite hilos: se renderiza en serie (rápido) y solo el OCR va en paralelo
        buf = io.BytesIO()
        pdf[i].render(scale=DPI_OCR / 72).to_pil().convert("L").save(buf, format="PNG")
        pngs.append(buf.getvalue())
    pdf.close()
    if informar:
        informar(f"Leyendo {n} página(s) escaneada(s) con OCR…", progreso=15)
    with ThreadPoolExecutor(max_workers=n) as ex:  # cada página es otro proceso de Tesseract
        return "\n".join(ex.map(lambda png: _ocr_png(exe, png), pngs))


def _ocr_imagen(datos: bytes) -> str:
    return _ocr_png(_tesseract(), datos)


EXTENSIONES = {"pdf", "docx", "png", "jpg", "jpeg", "txt", "md", ""}


def unidad_local(unidad: str) -> bool:
    """Si la letra (`Z:`) es de un disco de este equipo. Una unidad de red tiene la misma pinta y abrirla se conecta a su
    servidor; `GetDriveTypeW` lo sabe sin abrirla. Fuera de Windows no hay letras."""
    if sys.platform != "win32" or not unidad:
        return True
    import ctypes

    ctypes.windll.kernel32.GetDriveTypeW.argtypes = [ctypes.c_wchar_p]
    return ctypes.windll.kernel32.GetDriveTypeW(unidad + "\\") in (2, 3, 5, 6)  # extraíble, fijo, CD y disco en memoria


def extension(nombre: str) -> str:
    return nombre.lower().rsplit(".", 1)[-1] if "." in nombre else ""


def extraer_texto(nombre: str, datos: bytes, informar=None, *, max_bytes: int = MAX_BYTES) -> str:
    """`informar(mensaje, progreso)`: opcional, para el progreso de la tarea (el OCR es la parte lenta)."""
    if len(datos) > max_bytes:
        raise ValueError(f"El archivo pesa más de {max_bytes / (1024 * 1024):g} MB.")
    ext = extension(nombre)
    if ext == "pdf":
        texto = _pdf(datos)
        if len(texto.strip()) < 80:  # PDF de imagen (p. ej. "impreso a PDF"): no hay capa de texto
            texto = _ocr_pdf(datos, informar)
    elif ext in ("png", "jpg", "jpeg"):
        texto = _ocr_imagen(datos)
    elif ext == "docx":
        texto = _docx(datos)
    elif ext in ("txt", "md", ""):
        texto = datos.decode("utf-8", errors="replace")
    else:
        raise ValueError("Formato no admitido: usa PDF, DOCX, imagen (PNG/JPG), TXT o pega el texto.")
    texto = re.sub(r"[ \t]+", " ", texto).strip()
    if len(texto) < 80:
        raise ValueError("No encuentro texto en el archivo. Pega el texto del CV a mano.")
    return texto[:MAX_TEXTO]

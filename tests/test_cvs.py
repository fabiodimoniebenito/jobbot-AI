"""W3: varios CVs. Importar (modelo simulado), confirmar, elegir CV al preparar. Sin red ni API."""
import copy
import io
import json
import zipfile

import pytest

from jobbot.domain.cv import CV
from jobbot.domain.cv_import import normalizar, validar_estructura
from jobbot.infra import cv_archivo, cvs, storage
from jobbot.services import cvs as servicio_cvs
from jobbot.services import pipeline
from tests.test_api import DESC, _esperar, cliente  # noqa: F401  (fixture)

TEXTO_CV = ("Ana Pérez. ana@example.com. Desarrolladora backend con Python y FastAPI. Experiencia en Acme S.L. "
            "como desarrolladora. Conocimientos de PostgreSQL y Docker. " * 3)

BRUTO = {"datos": {"nombre": "Ana Pérez", "email": "ana@example.com", "github": "github.com/inventado"},
         "perfil_base": "Desarrolladora backend.",
         "experiencia": [{"puesto": "Dev", "empresa": "Acme S.L.", "logros": ["Hizo cosas."]},
                         {"puesto": "CEO", "empresa": "Google", "logros": []}],
         "competencias": {"backend": ["Python", "FastAPI", "COBOL"], "bases_de_datos": ["PostgreSQL"],
                          "herramientas": ["Docker"]},
         "idiomas": [{"idioma": "Español", "nivel": "Nativo"}], "educacion": []}


def test_normalizar_quita_lo_que_no_esta_en_el_texto():
    cv, avisos = normalizar(BRUTO, TEXTO_CV)
    assert cv["competencias"]["backend"] == ["Python", "FastAPI"]  # COBOL no aparece en el texto
    assert cv["datos"]["github"] == "" and cv["datos"]["email"] == "ana@example.com"
    assert any("COBOL" in a for a in avisos) and any("Google" in a for a in avisos)
    validar_estructura(cv)


def test_normalizar_no_revienta_con_basura():
    cv, avisos = normalizar({"datos": "x", "competencias": [], "experiencia": ["a", 3]}, TEXTO_CV)
    assert cv["experiencia"] == [] and avisos
    with pytest.raises(ValueError, match="Faltan datos"):
        validar_estructura(cv)


def _docx(texto: str) -> bytes:
    xml = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
           + "".join(f"<w:p><w:r><w:t>{l}</w:t></w:r></w:p>" for l in texto.split("\n")) + "</w:body></w:document>")
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("word/document.xml", xml)
    return b.getvalue()


def test_extraer_texto_formatos():
    assert "Desarrolladora" in cv_archivo.extraer_texto("cv.txt", TEXTO_CV.encode())
    assert "Desarrolladora" in cv_archivo.extraer_texto("cv.docx", _docx(TEXTO_CV))
    for nombre, datos in [("cv.exe", b"x" * 200), ("cv.txt", b"corto"), ("cv.docx", b"no es zip"),
                          ("cv.pdf", b"no es pdf"), ("cv.txt", b"x" * (cv_archivo.MAX_BYTES + 1))]:
        with pytest.raises(ValueError):
            cv_archivo.extraer_texto(nombre, datos)


@pytest.fixture
def modelo(monkeypatch):
    monkeypatch.setattr(servicio_cvs, "claude_json", lambda *a, **k: copy.deepcopy(BRUTO))
    llamadas = []
    monkeypatch.setattr(pipeline, "claude_json", lambda system, user, **k: (llamadas.append(user), {
        "carta": "Hola.", "idioma": "es", "competencias_destacadas": ["Python", "Java"], "huecos": []})[1])
    return llamadas


def _importar(cliente, texto=TEXTO_CV):
    t = _esperar(cliente, cliente.post("/api/cvs/importar", json={"nombre": "Ana", "texto": texto}).json()["tarea_id"])
    assert t["estado"] == "hecha", t
    return json.loads(t["resultado"]) if isinstance(t["resultado"], str) else t["resultado"]


def test_importar_deja_el_cv_sin_confirmar(cliente, modelo):
    res = _importar(cliente)
    assert res["avisos"]
    cv = cliente.get(f"/api/cvs/{res['cv_id']}").json()
    assert cv["origen"] == "subido" and cv["confirmado"] is False and not cv["por_defecto"]
    assert cliente.post(f"/api/cvs/{res['cv_id']}/predeterminado").status_code == 400
    assert cliente.post(f"/api/cvs/{res['cv_id']}/confirmar").json()["confirmado"] is True
    assert cliente.post("/api/cvs/9999/confirmar").status_code == 404


def test_importar_archivo_por_cuerpo_crudo(cliente, modelo):
    r = cliente.post("/api/cvs/importar-archivo?nombre=ana.docx", content=_docx(TEXTO_CV))
    assert r.status_code == 202 and _esperar(cliente, r.json()["tarea_id"])["estado"] == "hecha"
    assert cliente.post("/api/cvs/importar-archivo?nombre=ana.exe", content=b"x" * 300).status_code == 400
    t = _esperar(cliente, cliente.post("/api/cvs/importar-archivo?nombre=a.txt", content=b"corto").json()["tarea_id"])
    assert t["estado"] == "error" and "No encuentro texto" in t["error"]


def test_editar_deja_sin_confirmar_y_el_maestro_no_se_edita(cliente, modelo):
    [maestro] = cliente.get("/api/cvs").json()
    assert cliente.put(f"/api/cvs/{maestro['id']}", json={"datos": CV}).status_code == 400
    assert cliente.delete(f"/api/cvs/{maestro['id']}").status_code == 400
    cv_id = _importar(cliente)["cv_id"]
    cliente.post(f"/api/cvs/{cv_id}/confirmar")
    nuevo = copy.deepcopy(CV)
    r = cliente.put(f"/api/cvs/{cv_id}", json={"nombre": "Ana v2", "datos": nuevo})
    assert r.json()["confirmado"] is False and r.json()["nombre"] == "Ana v2"
    assert cliente.put(f"/api/cvs/{cv_id}", json={"datos": {"datos": {}}}).status_code == 400
    assert cliente.delete(f"/api/cvs/{cv_id}").status_code == 204


def _oferta_apta():
    storage.log(pipeline.APTA, {"empresa": "Acme", "puesto": "Backend Junior", "url": "https://x.test/1",
                                "puntuacion": 80, "info": "alta", "descripcion": DESC, "fuente": "manual"})
    return storage.por_estado(pipeline.APTA)[0]["huella"][:8]


def test_preparar_con_cv_elegido(cliente, modelo, tmp_path):
    cv_id = _importar(cliente)["cv_id"]
    ident = _oferta_apta()
    # sin confirmar: 400 antes de lanzar la tarea (y sin gastar el modelo)
    assert cliente.post(f"/api/ofertas/{ident}/preparar", json={"cv_id": cv_id}).status_code == 400
    assert cliente.post(f"/api/ofertas/{ident}/preparar", json={"cv_id": 9999}).status_code == 404
    assert modelo == []

    cliente.post(f"/api/cvs/{cv_id}/confirmar")
    r = cliente.post(f"/api/ofertas/{ident}/preparar", json={"cv_id": cv_id})
    assert _esperar(cliente, r.json()["tarea_id"])["estado"] == "hecha"
    assert "Ana Pérez" in modelo[0] and "Java" not in json.dumps(cvs.obtener(cv_id)["datos"])
    o = cliente.get(f"/api/ofertas/{ident}").json()
    assert o["estado"] == "pendiente" and o["cv_id"] == cv_id
    assert o["competencias"] == ["Python"]  # "Java" no está en ese CV: valid_skills lo quita
    assert cliente.delete(f"/api/cvs/{cv_id}").status_code == 400  # ya hay un borrador con él


def test_preparar_sin_cv_usa_el_predeterminado(cliente, modelo):
    ident = _oferta_apta()
    r = cliente.post(f"/api/ofertas/{ident}/preparar")  # sin cuerpo
    assert _esperar(cliente, r.json()["tarea_id"])["estado"] == "hecha"
    assert cliente.get(f"/api/ofertas/{ident}").json()["cv_id"] == cvs.maestro_id()


def test_busqueda_solo_con_cv_confirmado(cliente, modelo):
    cv_id = _importar(cliente)["cv_id"]
    b = {"nombre": "Py", "palabras": "python junior", "cv_id": cv_id}
    assert cliente.post("/api/busquedas", json=b).status_code == 400
    cliente.post(f"/api/cvs/{cv_id}/confirmar")
    assert cliente.post("/api/busquedas", json=b).json()["cv_id"] == cv_id


def _pdf_imagen(texto: str) -> bytes:
    """PDF sin capa de texto: el texto va dibujado en una imagen, como un CV 'impreso a PDF'."""
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (1240, 700), "white")
    d = ImageDraw.Draw(img)
    try:
        fuente = ImageFont.truetype("arial.ttf", 34)
    except OSError:
        fuente = ImageFont.load_default(size=34)
    for i, linea in enumerate(texto.split("\n")):
        d.text((40, 40 + i * 60), linea, fill="black", font=fuente)
    b = io.BytesIO()
    img.save(b, format="PDF", resolution=150)
    return b.getvalue()


@pytest.mark.skipif(not cv_archivo.disponible_ocr(), reason="Tesseract no instalado")
def test_ocr_de_pdf_escaneado():
    pdf = _pdf_imagen("Ana Perez desarrolladora backend\nExperiencia con Python y FastAPI en Acme\n"
                      "Conocimientos de PostgreSQL y Docker")
    texto = cv_archivo.extraer_texto("cv.pdf", pdf)
    assert "Python" in texto and "PostgreSQL" in texto


def test_pdf_de_imagen_sin_tesseract_pide_pegar_el_texto(monkeypatch):
    monkeypatch.setattr(cv_archivo, "TESSERACT_CMD", r"C:\no\existe\tesseract.exe")
    monkeypatch.setattr(cv_archivo.shutil, "which", lambda _: None)
    monkeypatch.setattr(cv_archivo.Path, "is_file", lambda self: False)
    with pytest.raises(ValueError, match="pega el texto"):
        cv_archivo.extraer_texto("cv.pdf", _pdf_imagen("x" * 5))

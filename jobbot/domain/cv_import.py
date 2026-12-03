"""Un CV extraído por el modelo del texto de un archivo subido -> CV con el formato de cv_base.json (D29).
Lógica pura. Regla anti-invención: lo que el modelo devuelve solo vale si aparece en el texto original."""
import re
import unicodedata

SECCIONES = ("backend", "bases_de_datos", "testing", "herramientas", "frontend")


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s)


def _en_texto(valor: str, texto_norm: str) -> bool:
    """El valor (competencia, empresa, título...) aparece tal cual en el texto original."""
    v = _norm(valor).strip()
    return bool(v) and re.search(rf"(?<![\w+#.]){re.escape(v)}(?![\w+#])", texto_norm) is not None


def _lista(x) -> list:
    return x if isinstance(x, list) else []


def _cadena(x) -> str:
    return " ".join(str(x).split()) if isinstance(x, (str, int, float)) else ""


def normalizar(bruto: dict, texto: str) -> tuple[dict, list[str]]:
    """Devuelve (cv, avisos). Descarta competencias y logros que no estén en el texto y rellena la estructura
    que necesita la plantilla del PDF. El usuario lo revisa antes de confirmarlo."""
    t = _norm(texto)
    avisos = []
    d = bruto.get("datos") if isinstance(bruto.get("datos"), dict) else {}
    datos = {k: _cadena(d.get(k)) for k in ("nombre", "ubicacion", "email", "linkedin", "github", "carnet")}
    for campo in ("email", "linkedin", "github"):  # contacto: solo si está literalmente en el texto
        if datos[campo] and _norm(datos[campo]) not in t:
            avisos.append(f'"{datos[campo]}" ({campo}) no aparece en el texto del CV: se ha quitado.')
            datos[campo] = ""
    if not datos["nombre"]:
        avisos.append("No se encontró el nombre: complétalo antes de confirmar.")

    competencias = {}
    c = bruto.get("competencias") if isinstance(bruto.get("competencias"), dict) else {}
    for seccion in SECCIONES:
        ok = []
        for s in map(_cadena, _lista(c.get(seccion))):
            if _en_texto(re.sub(r"\(.*?\)", "", s), t):
                ok.append(s)
            elif s:
                avisos.append(f'Competencia "{s}" no aparece en el texto: quitada.')
        if ok:
            competencias[seccion] = ok

    experiencia = []
    for e in _lista(bruto.get("experiencia")):
        if not isinstance(e, dict):
            continue
        logros = [lg for lg in map(_cadena, _lista(e.get("logros"))) if lg]
        experiencia.append({"puesto": _cadena(e.get("puesto")), "empresa": _cadena(e.get("empresa")),
                            "inicio": _cadena(e.get("inicio")), "fin": _cadena(e.get("fin")),
                            "relevancia": "alta" if e.get("relevancia") == "alta" else "baja", "logros": logros})
        if e.get("empresa") and not _en_texto(_cadena(e["empresa"]), t):
            avisos.append(f'La empresa "{_cadena(e["empresa"])}" no aparece en el texto: revísala.')

    educacion = [{k: _cadena(x.get(k)) for k in ("titulo", "centro", "inicio", "fin")}
                 for x in _lista(bruto.get("educacion")) if isinstance(x, dict)]
    perfil = _cadena(bruto.get("perfil_base"))
    if not perfil:
        avisos.append("El CV no trae perfil: añade uno antes de confirmar.")
    cv = {"datos": datos, "perfil_base": perfil, "educacion": educacion, "experiencia": experiencia,
          "competencias": competencias, "competencias_adyacentes": [],
          "idiomas": [{"idioma": _cadena(x.get("idioma")), "nivel": _cadena(x.get("nivel"))}
                for x in _lista(bruto.get("idiomas")) if isinstance(x, dict) and _cadena(x.get("idioma"))],
          "habilidades_blandas": [_cadena(x) for x in _lista(bruto.get("habilidades_blandas")) if _cadena(x)]}
    if not competencias:
        avisos.append("No se encontró ninguna competencia técnica en el texto.")
    return cv, avisos


def validar_estructura(cv: dict) -> dict:
    """Lo mínimo que necesitan el PDF y el pipeline; ValueError con lo que falte (la API lo devuelve como 400)."""
    if not isinstance(cv, dict):
        raise ValueError("El CV debe ser un objeto JSON.")
    falta = []
    if not isinstance(cv.get("datos"), dict) or not _cadena(cv["datos"].get("nombre")):
        falta.append("datos.nombre")
    if not _cadena(cv.get("perfil_base")):
        falta.append("perfil_base")
    for lista in ("educacion", "experiencia"):
        if not isinstance(cv.get(lista), list):
            falta.append(lista)
    if not isinstance(cv.get("competencias"), dict) or not any(_lista(v) for v in cv["competencias"].values()):
        falta.append("competencias")
    if falta:
        raise ValueError(f"Faltan datos en el CV: {', '.join(falta)}.")
    return cv

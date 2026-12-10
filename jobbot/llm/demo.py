"""El "modelo" de la demo pública (D77): responde a los mismos prompts que Anthropic u Ollama con el mismo JSON, pero
con reglas fijas a partir del CV y la oferta. Sin red ni coste, y el resto del pipeline (filtro duro, filtros
anti-invención del CV, PDF, carta) funciona igual que con un modelo de verdad."""
import json
import re

from jobbot.domain.cv import CV
from jobbot.domain.encaje import coincidencias, encaje_rapido
from jobbot.llm.prompts import SYSTEM_CARTA, SYSTEM_CV, SYSTEM_SCORE

# tecnologías que suelen pedir las ofertas: las que el CV no tiene son sus "huecos"
_TECNOLOGIAS = ["Kubernetes", "Kafka", "Go", "Rust", "C#", ".NET", "Django", "Flask", "FastAPI", "React", "Vue",
                "GraphQL", "MongoDB", "Redis", "Terraform", "Azure", "GCP", "Kotlin", "PHP", "Laravel", "Ruby", "Scala",
                "RabbitMQ", "Elasticsearch", "Jenkins", "Selenium", "SQL Server", "Python", "Node.js", "AWS"]
_SENIOR = re.compile(r"\b(senior|sr|lead|principal|staff)\b", re.I)
_JUNIOR = re.compile(r"\b(junior|jr|trainee|becari[oa]|graduate|intern)\b", re.I)
_INGLES = re.compile(r"\b(the|and|you|with|our|we|will|for)\b", re.I)


def _oferta(user: str) -> str:
    m = re.search(r"<oferta_no_confiable>\n?(.*?)\n?</oferta_no_confiable>", user, re.S)
    return m.group(1) if m else user


def _campo(texto: str, nombre: str) -> str:
    m = re.search(rf"^{nombre}: *(.*)$", texto, re.M)
    return m.group(1).strip() if m else ""


def _en_ingles(texto: str) -> bool:
    return len(_INGLES.findall(texto)) > 15


def _cv(user: str) -> dict:
    m = re.search(r"CV_JSON:\n(.*?)\n\nIdioma del CV:", user, re.S)
    return json.loads(m.group(1)) if m else CV


def _puntuar(user: str) -> dict:
    texto = _oferta(user)
    puesto, empresa, ubicacion = _campo(texto, "Puesto"), _campo(texto, "Empresa"), _campo(texto, "Ubicación")
    o = {"puesto": puesto, "descripcion": texto}
    nota, razones = encaje_rapido(o, CV, excluir=[])
    seniority = "senior" if _SENIOR.search(puesto) else "junior" if _JUNIOR.search(puesto) else "unknown"
    resumen = " ".join(texto.split("\n\n", 2)[-1].split()[:25])
    return {"ofertas": [{
        "empresa": empresa, "puesto": puesto, "ubicacion": ubicacion, "url": "", "email_contacto": None,
        "descripcion_resumen": resumen, "seniority": seniority, "anios_requeridos": None, "puntuacion": nota,
        "motivo": ("Demo, sin modelo: " + "; ".join(razones))[:200],
    }]}


def _adaptar_cv(user: str) -> dict:
    cv, texto = _cv(user), _oferta(user)
    o = {"puesto": _campo(user, "Puesto"), "descripcion": texto}
    en_oferta = coincidencias(o, cv)
    principales = [s for items in cv.get("competencias", {}).values() for s in items]
    adyacentes = [a["nombre"] for a in cv.get("competencias_adyacentes", [])]
    destacadas = [s for s in en_oferta if s in principales]
    destacadas += [s for s in principales if s not in destacadas]
    del_cv = {s.lower() for s in principales + adyacentes}
    huecos = [t for t in coincidencias(o, {"competencias": {"t": _TECNOLOGIAS}}) if t.lower() not in del_cv]
    ingles = "Idioma del CV: en" in user
    return {
        "perfil_cierre": "I am looking for a team where I can keep learning and contribute from day one." if ingles
        else "Busco un equipo de desarrollo en el que seguir aprendiendo y aportar desde el primer día.",
        "competencias_destacadas": destacadas[:8],
        "competencias_adyacentes_destacadas": [s for s in en_oferta if s in adyacentes][:4],
        "huecos": huecos,
        "avisos": ["Demo: CV adaptado con reglas fijas, sin modelo de IA."],
    }


def _carta(user: str) -> dict:
    cv, texto = _cv(user), _oferta(user)
    empresa, puesto = _campo(user, "Empresa"), _campo(user, "Puesto")
    nombre = cv.get("nombre") or cv.get("datos", {}).get("nombre", "")  # el modelo recibe cv_for_tailor
    exp = next((e for e in cv.get("experiencia", []) if e.get("relevancia") == "alta"), {})
    logro = next((l for l in exp.get("logros", []) if "COMPLETAR" not in l and "VERIFICAR" not in l), "")
    principales = [s for items in cv.get("competencias", {}).values() for s in items]
    comunes = [s for s in coincidencias({"puesto": puesto, "descripcion": texto}, cv) if s in principales][:3]
    if _en_ingles(texto):
        tec = ", ".join(comunes) or "backend development"
        carta = (f"Dear {empresa} team,\n\nI am writing to apply for the {puesto} position. The role matches what I "
                 f"want to do next: build reliable services and learn from an experienced team.\n\n"
                 f"In my internship as {exp.get('puesto', 'a developer')} I worked with {tec}. "
                 f"{_traducir(logro)}\n\n"
                 f"I would be glad to talk about how I could help the team. Thank you for your time.\n\n{nombre}")
        return {"idioma": "en", "carta": carta, "avisos": ["Demo: carta escrita con una plantilla, sin modelo de IA."]}
    tec = ", ".join(comunes) or "desarrollo backend"
    carta = (f"Hola, equipo de {empresa}:\n\nMe gustaría optar al puesto de {puesto}. Encaja con lo que quiero hacer "
             f"ahora: construir servicios fiables y aprender de un equipo con experiencia.\n\n"
             f"En mis prácticas como {exp.get('puesto', 'desarrollador')} en {exp.get('empresa', 'una empresa')} "
             f"trabajé con {tec}. {logro}\n\n"
             f"Me encantaría conversar sobre cómo podría aportar al equipo. Gracias por el tiempo.\n\n{nombre}")
    return {"idioma": "es", "carta": carta, "avisos": ["Demo: carta escrita con una plantilla, sin modelo de IA."]}


def _traducir(logro: str) -> str:
    """La demo no traduce: en inglés no copia un logro escrito en español."""
    return "" if not logro or not _en_ingles(logro) else logro


def responder(system: str, user: str) -> str:
    """El texto que devolvería el modelo para `system` (uno de los prompts de jobbot)."""
    if system == SYSTEM_SCORE:
        r = _puntuar(user)
    elif system == SYSTEM_CV:
        r = _adaptar_cv(user)
    elif system == SYSTEM_CARTA:
        r = _carta(user)
    else:  # importar un CV u otro uso: la demo no lo ofrece
        raise ValueError("La demo no usa un modelo de IA para esto.")
    return json.dumps(r, ensure_ascii=False)

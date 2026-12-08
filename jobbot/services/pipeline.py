"""Pipeline: puntuar -> filtro duro -> ¿hay descripción? -> apta. La carta y el PDF se preparan bajo demanda."""
import datetime as dt
import json

from jobbot import config
from jobbot.config import MAX_DESC_CARTA, OUT_DIR
from jobbot.domain.cv import compose_perfil, cv_for_tailor, valid_adjacent, valid_skills
from jobbot.domain.filters import empresa_en_texto, hard_reject, nivel_info, titulo_excluido
from jobbot.domain.links import job_id
from jobbot.domain.text import huella, slug
from jobbot.infra import cvs
from jobbot.infra.pdf import render_cv
from jobbot.infra.storage import buscar, log, ya_vista
from jobbot.infra.web import fetch_page
from jobbot.llm.client import claude_json
from jobbot.llm.prompts import SYSTEM_SCORE, SYSTEM_TAILOR

SIN_DESCRIPCION = "falta descripción"
APTA = "apta"  # pasa los filtros y tiene descripción: lista para `preparar`


def _puntuar(texto: str, max_tokens: int = 8000) -> list[dict]:
    return claude_json(SYSTEM_SCORE, f"<oferta_no_confiable>\n{texto}\n</oferta_no_confiable>",
                       max_tokens=max_tokens, model=config.ajuste("SCORE_MODEL")).get("ofertas", [])


def process_text(text: str, fuente: str, tarjetas: list[dict] | None = None, preparar: bool = False,
                 origen: str = "manual"):
    """`tarjetas` (alertas de LinkedIn): una llamada al modelo por oferta. Sin tarjetas: el texto entero.
    `preparar=False` (scan): solo puntúa; la carta se hace con `preparar`. `add` pasa True.
    `origen` es la fuente que se guarda en la oferta (gmail, manual...); `fuente` es solo la etiqueta que se imprime."""
    if tarjetas:
        print(f"[{fuente}] {len(tarjetas)} oferta(s) en el correo")
        for t in tarjetas:
            if ya_vista({"url": t["url"]}):  # por número de oferta, antes de pagar al modelo
                continue
            if motivo := titulo_excluido(t.get("titulo"), config.excluir_titulos()):
                print(f"  - {t['titulo']}: descartada sin modelo ({motivo})")
                log("descartada", {"empresa": "", "puesto": t["titulo"], "url": t["url"], "fuente": origen,
                                   "id_externo": t["id"], "analizada": 0}, motivo)
                continue
            ofertas = _puntuar(t["texto"], max_tokens=1500)  # una oferta: respuesta corta
            if not ofertas:  # p. ej. la última "tarjeta" es solo el pie del correo
                continue
            # el enlace lo decide Python, no el modelo
            o = {**ofertas[0], "url": t["url"], "fuente": origen, "id_externo": t["id"], "analizada": 1}
            if not empresa_en_texto(o.get("empresa"), t["texto"]):
                o["avisos"] = [f'La empresa "{o.get("empresa")}" no aparece en la tarjeta del correo: compruébala.']
            procesar_oferta(o, origen=t["texto"], preparar=preparar)
        return

    text = text[:12000]
    ofertas = _puntuar(text)
    print(f"[{fuente}] {len(ofertas)} oferta(s) detectada(s)")
    for o in ofertas:
        if ya_vista(o):
            continue
        o.update(fuente=origen, id_externo=job_id(o.get("url")), analizada=1)
        # si el texto es una sola oferta (add), el propio texto es su descripción
        procesar_oferta(o, origen=text, descripcion=text if len(ofertas) == 1 else None, preparar=preparar)


def completar(prefijo: str, texto: str):
    """Vuelve a puntuar una oferta ya guardada con su descripción completa y, si pasa, prepara el borrador."""
    previa = buscar(prefijo)
    if previa["estado"].startswith("enviada"):
        raise ValueError(f'"{previa["puesto"]} @ {previa["empresa"]}" ya está {previa["estado"]}.')
    nuevas = _puntuar(texto[:12000])
    nueva = nuevas[0] if nuevas else {}
    # identidad de la oferta: la guardada, no la que devuelva el modelo (salvo la empresa si faltaba)
    o = {**nueva, "huella": previa["huella"], "empresa": previa["empresa"] or nueva.get("empresa") or "",
         "puesto": previa["puesto"], "url": previa["url"]}
    o["ubicacion"] = o.get("ubicacion") or previa["ubicacion"]
    procesar_oferta(o, origen=texto, descripcion=texto[:12000], buscar_web=False)


def preparar(prefijo: str, cv_id: int | None = None):
    """CV y carta de una oferta apta (o ya preparada, para rehacerla) con la descripción guardada.
    `cv_id`: el CV con el que preparar (solo confirmados, D29); sin él, el predeterminado."""
    o = buscar(prefijo)
    cv_usado = cvs.para_preparar(cv_id)  # falla antes de gastar el modelo si el CV no existe o no está confirmado
    if o["estado"].startswith("enviada"):
        raise ValueError(f'"{o["puesto"]} @ {o["empresa"]}" ya está {o["estado"]}.')
    if o.get("info") != "alta" or not o.get("descripcion") or not o["empresa"]:
        raise ValueError(f'"{o["puesto"]} @ {o["empresa"]}" no tiene descripción o empresa: '
                         f'usa py jobbot.py completar {o["huella"][:8]} <descripción>')
    _adaptar(o, o["descripcion"], int(o.get("puntuacion") or 0), cv_usado)


# lo que se sabe de la oferta por su fuente y el modelo no debe cambiar al analizarla
_IDENTIDAD = ("huella", "empresa", "puesto", "url", "ubicacion", "fuente", "id_externo", "lat", "lon", "ciudad", "pais",
              "remoto", "modalidad", "salario_min", "salario_max", "publicada", "busqueda_id", "encaje_rapido",
              "encaje_competencias")


def analizar(prefijo: str) -> dict:
    """Puntúa con el modelo una oferta guardada (p. ej. del radar) y la clasifica como scan: apta, falta descripción o
    descartada. No prepara la carta (D14)."""
    previa = buscar(prefijo)
    if previa["estado"].startswith("enviada"):
        raise ValueError(f'"{previa["puesto"]} @ {previa["empresa"]}" ya está {previa["estado"]}.')
    texto = (f'Puesto: {previa["puesto"]}\nEmpresa: {previa["empresa"]}\nUbicación: {previa["ubicacion"]}\n\n'
             f'{previa.get("descripcion") or ""}')
    nuevas = _puntuar(texto, max_tokens=1500)
    if not nuevas:
        raise ValueError("El modelo no encontró ninguna oferta en el texto guardado.")
    o = {**nuevas[0], **{k: previa[k] for k in _IDENTIDAD if previa.get(k) not in (None, "")}, "analizada": 1}
    procesar_oferta(o, origen=texto, descripcion=previa.get("descripcion"), preparar=False)
    return buscar(previa["huella"])


def procesar_oferta(o: dict, origen: str, descripcion: str | None = None, buscar_web: bool = True,
                    preparar: bool = True):
    """Una oferta ya extraída: se guarda siempre (también si se descarta) y queda como vista."""
    score = int(o.get("puntuacion") or 0)
    motivo_rechazo = hard_reject(o, config.excluir_titulos())
    minimo = config.min_score()
    if motivo_rechazo:
        print(f"  - {o.get('puesto')} @ {o.get('empresa')}: descartada ({motivo_rechazo})")
        log("descartada", o, motivo_rechazo)
        return
    if score < minimo:
        print(f"  - {o.get('puesto')} @ {o.get('empresa')}: {score} (descartada)")
        log("descartada", o, f"puntuación < {minimo}")
        return

    # el email de contacto solo vale si aparece literalmente en el texto de origen
    if o.get("email_contacto") and o["email_contacto"] not in origen:
        o["email_contacto"] = None

    desc = (fetch_page(o["url"]) if buscar_web and o.get("url") else "") or descripcion or ""
    o["info"], o["descripcion"] = nivel_info(desc), desc[:12000] or None
    sin_empresa = not (o.get("empresa") or "").strip()
    if o["info"] == "baja" or sin_empresa:  # carta genérica o sin destinatario: no se gasta el modelo bueno
        log(SIN_DESCRIPCION, o, "falta la empresa" if sin_empresa else "pega la descripción con completar")
        print(f"  ? {o.get('puesto')} @ {o.get('empresa')}: {score}, sin descripción -> "
              f"py jobbot.py completar {(o.get('huella') or huella(o))[:8]} <descripción>")
        return
    if not preparar:  # bajo demanda: la mayoría de ofertas nunca necesitan carta
        log(APTA, o)
        print(f"  * {o.get('puesto')} @ {o.get('empresa')}: {score} -> py jobbot.py preparar "
              f"{(o.get('huella') or huella(o))[:8]}")
        return
    _adaptar(o, desc, score, cvs.para_preparar(None))


def generar(cv: dict, idioma_cv: str, empresa: str | None, puesto: str | None, desc: str, carpeta) -> dict:
    """Carta y CV en PDF para una oferta con un CV dado, en `carpeta`. Lo comparten preparar y la adaptación rápida.
    Lo que destaca el modelo pasa por los filtros anti-invención del CV (valid_skills, compose_perfil...)."""
    t = claude_json(
        SYSTEM_TAILOR,
        f"CV_JSON:\n{json.dumps(cv_for_tailor(cv), ensure_ascii=False)}\n\nIdioma del CV: {idioma_cv}\n"
        f"Empresa: {empresa or '(ver la oferta)'}\nPuesto: {puesto or '(ver la oferta)'}\n"
        f"<oferta_no_confiable>\n{desc[:MAX_DESC_CARTA]}\n</oferta_no_confiable>",
        max_tokens=1500,  # ~600 tokens de JSON con la carta; el resto es margen
    )
    carpeta.mkdir(parents=True, exist_ok=True)
    pdf = carpeta / f"CV_{slug(cv.get('datos', {}).get('nombre'))}.pdf"
    skills = valid_skills(t.get("competencias_destacadas", []), cv)
    adyacentes = valid_adjacent(t.get("competencias_adyacentes_destacadas", []), cv)
    render_cv(pdf, compose_perfil(t.get("perfil_cierre"), cv), skills, adyacentes, cv)
    (carpeta / "carta.txt").write_text(t["carta"], encoding="utf-8")
    return {"pdf": str(pdf), "carta": t["carta"], "idioma": t.get("idioma", "es"), "huecos": t.get("huecos", []),
            "avisos": t.get("avisos", []), "perfil_cierre": t.get("perfil_cierre"), "competencias": skills,
            "adyacentes": adyacentes}


def _adaptar(o: dict, desc: str, score: int, cv_usado: dict):
    folder = OUT_DIR / f"{dt.date.today():%Y%m%d}_{slug(o.get('empresa'))}_{slug(o.get('puesto'))}"
    r = generar(cv_usado["datos"], cv_usado["idioma"], o.get("empresa"), o.get("puesto"), desc, folder)
    log("pendiente", {
        **o, **r, "puntuacion": score, "avisos": list(dict.fromkeys(o.get("avisos", []) + r["avisos"])),
        "cv_id": cv_usado["id"],
    })
    print(f"  + {o.get('puesto')} @ {o.get('empresa')}: {score} -> borrador en {folder.name}")

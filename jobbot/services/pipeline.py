"""Pipeline: puntuar -> filtro duro -> ¿hay descripción? -> apta. La carta y el PDF se preparan bajo demanda."""
import datetime as dt
import json
from contextlib import ExitStack
from pathlib import Path

from jobbot import config
from jobbot.config import MAX_DESC_CARTA, OUT_DIR
from jobbot.domain.cv import compose_perfil, cv_for_tailor, valid_adjacent, valid_skills
from jobbot.domain.filters import empresa_en_texto, hard_reject, nivel_info, titulo_excluido
from jobbot.domain.links import job_id
from jobbot.domain.text import email_unico, envolver_no_confiable, huella, slug
from jobbot.domain.disponibilidad import CERRADA, DESCONOCIDO
from jobbot.infra import cvs, db, disponibilidad, reservas
from jobbot.infra.pdf import render_cv
from jobbot.infra.storage import buscar, log, ya_vista
from jobbot.infra.web import fetch_page
from jobbot.llm.client import claude_json
from jobbot.llm.prompts import SYSTEM_CARTA, SYSTEM_CV, system_score

SIN_DESCRIPCION = "falta descripción"
APTA = "apta"  # pasa los filtros y tiene descripción: lista para `preparar`


def _puntuar(texto: str, max_tokens: int = 8000) -> list[dict]:
    """Puntúa con el CV predeterminado (el que se usa al preparar), no siempre el maestro (D91)."""
    cv = cvs.para_preparar(None)["datos"]
    return claude_json(system_score(cv), envolver_no_confiable("oferta_no_confiable", texto),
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


def completar(prefijo: str, texto: str, preparar: bool = True) -> dict:
    """Vuelve a puntuar una oferta ya guardada con su descripción completa y, si pasa, prepara el borrador. La eligió
    el usuario: si el modelo la habría descartado no se descarta (D69), queda `apta` con el aviso y sin preparar.
    Devuelve la oferta guardada y `aviso` (o None)."""
    previa = buscar(prefijo)
    if previa["estado"].startswith("enviada"):
        raise ValueError(f'"{previa["puesto"]} @ {previa["empresa"]}" ya está {previa["estado"]}.')
    nuevas = _puntuar(texto[:12000])
    nueva = nuevas[0] if nuevas else {}
    # identidad de la oferta: la guardada, no la que devuelva el modelo (salvo la empresa si faltaba)
    o = {**nueva, "huella": previa["huella"], "empresa": previa["empresa"] or nueva.get("empresa") or "",
         "puesto": previa["puesto"], "url": previa["url"]}
    o["ubicacion"] = o.get("ubicacion") or previa["ubicacion"]
    aviso = procesar_oferta(o, origen=texto, descripcion=texto[:12000], buscar_web=False, preparar=preparar,
                            elegida=True)
    return {**buscar(previa["huella"]), "aviso": aviso}


def completar_en_segundo_plano(prefijo: str, texto: str, informar=None) -> dict:
    """La web: completa y, si queda apta sin avisos del filtro, prepara como "Preparar" (CV y luego la carta, D68)."""
    o = completar(prefijo, texto, preparar=False)
    if o["estado"] != APTA or o["aviso"]:
        return {"tarea_carta": None, "aviso": o["aviso"], "cerrada": None}
    return preparar_en_segundo_plano(o["huella"], informar=informar)


def _preparable(prefijo: str) -> dict:
    o = buscar(prefijo)
    if o["estado"].startswith("enviada"):
        raise ValueError(f'"{o["puesto"]} @ {o["empresa"]}" ya está {o["estado"]}.')
    if o.get("info") != "alta" or not o.get("descripcion") or not o["empresa"]:
        raise ValueError(f'"{o["puesto"]} @ {o["empresa"]}" no tiene descripción o empresa: '
                         f'usa py jobbot.py completar {o["huella"][:8]} <descripción>')
    return o


class OfertaCerrada(ValueError):
    """La página de la oferta dice que ya no está disponible: no se gasta el modelo en ella (D71)."""


def _comprobar_abierta(o: dict, informar=None) -> list[str]:
    """Antes de preparar, mira si la oferta sigue publicada (D71). Cerrada: `OfertaCerrada`. Si no se puede saber
    (Jooble bloquea, LinkedIn a ratos, sin enlace), se prepara igual y devuelve el aviso para la oferta."""
    if informar:
        informar("Comprobando que la oferta sigue abierta…")
    estado, motivo = disponibilidad.comprobar(o.get("url"))
    if estado == CERRADA:
        raise OfertaCerrada(f"Parece que la oferta ya no está disponible: {motivo}")
    if estado == DESCONOCIDO:
        return [f"No se pudo comprobar si la oferta sigue abierta ({motivo}): míralo antes de enviar."]
    return []


def preparar(prefijo: str, cv_id: int | None = None, forzar: bool = False):
    """CV y carta de una oferta apta (o ya preparada, para rehacerla) con la descripción guardada, uno tras otro.
    `cv_id`: el CV con el que preparar (solo confirmados, D29); sin él, el predeterminado. Antes comprueba que la
    oferta siga abierta, salvo con `forzar` (D71)."""
    cv_usado = cvs.para_preparar(cv_id)  # falla antes de gastar el modelo si el CV no existe o no está confirmado
    h = buscar(prefijo)["huella"]
    with reservas.tomar(h):
        o = _preparable(h)
        avisos = [] if forzar else _comprobar_abierta(o)
        o = {**o, "avisos": list(dict.fromkeys((o.get("avisos") or []) + avisos))}
        # sin puntuación (radar sin analizar), sigue sin ella
        _adaptar(o, o["descripcion"], o.get("puntuacion"), cv_usado)


def preparar_cv(prefijo: str, cv_id: int | None = None, informar=None, avisos: list[str] | None = None) -> dict:
    """Solo el CV (D68): lo deja listo en su carpeta (un borrador `pendiente` vuelve a `apta`); la carta la añade
    `preparar_carta`. `avisos`: los que añadir a la oferta (p. ej. que no se pudo comprobar si sigue abierta)."""
    h = buscar(prefijo)["huella"]
    with reservas.tomar(h):
        return _preparar_cv(h, cv_id, informar, avisos)


def _preparar_cv(h: str, cv_id: int | None, informar, avisos: list[str] | None) -> dict:
    cv_usado = cvs.para_preparar(cv_id)
    o = _preparable(h)
    if informar:
        informar("Adaptando el CV…")
    r = adaptar_cv(cv_usado["datos"], cv_usado["idioma"], o.get("empresa"), o.get("puesto"), o["descripcion"],
                   _carpeta(o))
    # un borrador que se rehace deja de ser enviable hasta tener la carta nueva (`preparar_carta` lo devuelve a pendiente)
    estado = APTA if o["estado"] == "pendiente" else o["estado"]
    todos = list(dict.fromkeys((o.get("avisos") or []) + (avisos or []) + r["avisos"]))
    log(estado, {**o, **r, "avisos": todos, "cv_id": cv_usado["id"]})
    return buscar(o["huella"])


def preparar_carta(prefijo: str, informar=None) -> dict:
    """La carta de una oferta cuyo CV ya está adaptado (`preparar_cv`): con ella queda como borrador (`pendiente`)."""
    h = buscar(prefijo)["huella"]
    with reservas.tomar(h):
        return _preparar_carta(h, informar)


def _preparar_carta(h: str, informar) -> dict:
    o = _preparable(h)
    if not o.get("pdf"):
        raise ValueError(f'"{o["puesto"]} @ {o["empresa"]}" aún no tiene el CV adaptado: prepáralo primero.')
    cv_usado = cvs.para_preparar(o.get("cv_id"))
    if informar:
        informar("Escribiendo la carta…")
    r = escribir_carta(cv_usado["datos"], cv_usado["idioma"], o.get("empresa"), o.get("puesto"), o["descripcion"],
                       Path(o["pdf"]).parent)
    log("pendiente", {**o, **r, "avisos": list(dict.fromkeys(o.get("avisos", []) + r["avisos"]))})
    return buscar(o["huella"])


def preparando(huella_oferta: str) -> bool:
    """Si algún proceso (esta web, la CLI o el MCP) la está preparando: la reserva va en la base (D91)."""
    return reservas.reservada(huella_oferta)


def preparar_en_segundo_plano(prefijo: str, cv_id: int | None = None, informar=None, forzar: bool = False) -> dict:
    """La web (D68): el CV en esta tarea, en cuanto está se puede ver; la carta en otra que sigue sola. Devuelve el
    id de esa segunda tarea. La oferta queda reservada hasta que acaba la carta (o falla algo antes). Si la oferta ya
    no está publicada no prepara nada y devuelve `cerrada` con el motivo, salvo con `forzar` (D71)."""
    from jobbot.services import tareas  # aquí: tareas no es parte del pipeline de la CLI

    h = buscar(prefijo)["huella"]
    with ExitStack() as reserva:
        reserva.enter_context(reservas.tomar(h))
        o = _preparable(h)
        try:
            avisos = [] if forzar else _comprobar_abierta(o, informar)
        except OfertaCerrada as ex:
            return {"tarea_carta": None, "aviso": None, "cerrada": str(ex)}
        _preparar_cv(h, cv_id, informar, avisos)
        reserva_carta = reserva.pop_all()

        def carta(informar):
            with reserva_carta:
                return _preparar_carta(h, informar)

        try:
            tarea_carta = tareas.lanzar("carta", carta)
        except BaseException:
            reserva_carta.close()
            raise
        return {"tarea_carta": tarea_carta, "aviso": None, "cerrada": None}


# lo que se sabe de la oferta por su fuente y el modelo no debe cambiar al analizarla
_IDENTIDAD = ("huella", "empresa", "puesto", "url", "ubicacion", "fuente", "id_externo", "lat", "lon", "ciudad", "pais",
              "remoto", "modalidad", "salario_min", "salario_max", "publicada", "busqueda_id", "encaje_rapido",
              "encaje_competencias")


def analizable(prefijo: str) -> dict:
    """La oferta guardada que se va a puntuar: una ya enviada no se toca."""
    previa = buscar(prefijo)
    if previa["estado"].startswith("enviada"):
        raise ValueError(f'"{previa["puesto"]} @ {previa["empresa"]}" ya está {previa["estado"]}.')
    return previa


def texto_para_puntuar(previa: dict) -> str:
    return (f'Puesto: {previa["puesto"]}\nEmpresa: {previa["empresa"]}\nUbicación: {previa["ubicacion"]}\n\n'
            f'{previa.get("descripcion") or ""}')


def _clasificar(previa: dict, nota: dict, texto: str, buscar_web: bool) -> dict:
    o = {**nota, **{k: previa[k] for k in _IDENTIDAD if previa.get(k) not in (None, "")}, "analizada": 1}
    procesar_oferta(o, origen=texto, descripcion=previa.get("descripcion"), buscar_web=buscar_web, preparar=False)
    return buscar(previa["huella"])


def analizar(prefijo: str) -> dict:
    """Puntúa con el modelo una oferta guardada (p. ej. del radar) y la clasifica como scan: apta, falta descripción o
    descartada. No prepara la carta (D14)."""
    previa = analizable(prefijo)
    texto = texto_para_puntuar(previa)
    nuevas = _puntuar(texto, max_tokens=1500)
    if not nuevas:
        raise ValueError("El modelo no encontró ninguna oferta en el texto guardado.")
    return _clasificar(previa, nuevas[0], texto, buscar_web=True)


def aplicar_puntuacion(prefijo: str, nota: dict) -> dict:
    """La nota que puso otro (el agente, D93) pasa por lo mismo que la del modelo: filtro duro, umbral y nivel de la
    descripción. Sin leer la web: con ella, una nota baja se repuntuaría con el modelo de jobbot (D70), que es lo que
    se quiere evitar."""
    previa = analizable(prefijo)
    return _clasificar(previa, nota, texto_para_puntuar(previa), buscar_web=False)


def procesar_oferta(o: dict, origen: str, descripcion: str | None = None, buscar_web: bool = True,
                    preparar: bool = True, elegida: bool = False) -> str | None:
    """Una oferta ya extraída: se guarda siempre (también si se descarta) y queda como vista. `elegida`: la eligió el
    usuario (completar); el filtro duro y el umbral no la descartan, solo avisan (D69). La puntuación solo descarta
    si el modelo leyó la oferta entera: con solo el título (alertas truncadas) es una suposición (D70). `descripcion`
    es el texto que puntuó el modelo, si era solo esta oferta. Devuelve el aviso de `elegida` o None."""
    score = int(o.get("puntuacion") or 0)
    minimo = config.min_score()
    leida = nivel_info(descripcion) == "alta"  # la nota viene de la oferta completa, no del título
    rechazo = hard_reject(o, config.excluir_titulos())
    if rechazo and not elegida:
        print(f"  - {o.get('puesto')} @ {o.get('empresa')}: {score}, descartada ({rechazo})")
        log("descartada", o, rechazo)
        return None

    # el email de contacto solo vale si es una sola dirección (D84) y aparece literalmente en el texto de origen
    email = email_unico(o.get("email_contacto"))
    o["email_contacto"] = email if email and email in origen else None

    desc = (fetch_page(o["url"]) if buscar_web and o.get("url") else "") or descripcion or ""
    o["info"], o["descripcion"] = nivel_info(desc), desc[:12000] or None
    bajo = score < minimo
    if bajo and o["info"] == "alta" and not leida and not elegida:
        # la nota salió del título y la web trae la oferta entera: se vuelve a puntuar con ella antes de decidir
        nuevas = _puntuar(desc[:12000], max_tokens=1500)
        # solo vale si trae una nota: si no, la del título sigue sin poder descartar
        if nuevas and isinstance(nuevas[0].get("puntuacion"), (int, float)):
            o.update({k: nuevas[0][k] for k in ("puntuacion", "motivo", "seniority", "anios_requeridos")
                      if k in nuevas[0]})
            score, leida = int(o["puntuacion"]), True
            bajo = score < minimo
            if rechazo := hard_reject(o, config.excluir_titulos()):
                print(f"  - {o.get('puesto')} @ {o.get('empresa')}: {score}, descartada ({rechazo})")
                log("descartada", o, rechazo)
                return None
    if bajo and leida and not elegida:
        print(f"  - {o.get('puesto')} @ {o.get('empresa')}: {score}, descartada (puntuación < {minimo})")
        log("descartada", o, f"puntuación < {minimo}")
        return None

    motivo = rechazo or (f"puntuación < {minimo}" if bajo else None)
    aviso = None
    if motivo and elegida:
        aviso = f"El filtro la habría descartado ({motivo}). Revísala antes de preparar el CV."
        o["avisos"] = list(dict.fromkeys(o.get("avisos", []) + [aviso]))
        preparar = False

    sin_empresa = not (o.get("empresa") or "").strip()
    if o["info"] == "baja" or sin_empresa:  # carta genérica o sin destinatario: no se gasta el modelo bueno
        if sin_empresa:
            detalle = "falta la empresa"
        elif bajo:  # nota sacada casi solo del título: orientativa, no descarta
            detalle = f"puntuación {score} solo con el título: pega la descripción con completar"
        else:
            detalle = "pega la descripción con completar"
        log(SIN_DESCRIPCION, o, detalle)
        print(f"  ? {o.get('puesto')} @ {o.get('empresa')}: {score}, sin descripción -> "
              f"py jobbot.py completar {(o.get('huella') or huella(o))[:8]} <descripción>")
        return aviso
    if not preparar:  # bajo demanda: la mayoría de ofertas nunca necesitan carta
        log(APTA, o, motivo or "")
        print(f"  * {o.get('puesto')} @ {o.get('empresa')}: {score} -> py jobbot.py preparar "
              f"{(o.get('huella') or huella(o))[:8]}" + (f"  (aviso: {aviso})" if aviso else ""))
        return aviso
    h = o.get("huella") or huella(o)
    with reservas.tomar(h):
        try:
            previa = buscar(h)
        except db.NoEncontrado:  # add todavía puede no haber guardado la oferta
            previa = None
        if previa and previa["estado"].startswith("enviada"):
            raise ValueError(f'"{previa["puesto"]} @ {previa["empresa"]}" ya está {previa["estado"]}.')
        _adaptar(o, desc, score, cvs.para_preparar(None))
    return None


def _mensaje(cv: dict, idioma_cv: str, empresa: str | None, puesto: str | None, desc: str) -> str:
    """Lo mismo para el CV y la carta, y en este orden (CV antes que la oferta): Ollama reaprovecha el principio que
    se repite entre ofertas si el modelo sigue cargado (D68). Empresa y puesto salen de la oferta: van dentro del
    bloque no confiable (D82)."""
    oferta = f"Empresa: {empresa or '(ver la oferta)'}\nPuesto: {puesto or '(ver la oferta)'}\n\n{desc[:MAX_DESC_CARTA]}"
    return (f"CV_JSON:\n{json.dumps(cv_for_tailor(cv), ensure_ascii=False)}\n\nIdioma del CV: {idioma_cv}\n"
            + envolver_no_confiable("oferta_no_confiable", oferta))


def adaptar_cv(cv: dict, idioma_cv: str, empresa: str | None, puesto: str | None, desc: str, carpeta: Path) -> dict:
    """El CV en PDF adaptado a una oferta, en `carpeta`. Respuesta corta: va con el modelo rápido (SCORE_MODEL, D68).
    Lo que destaca el modelo pasa por los filtros anti-invención del CV (valid_skills, compose_perfil...)."""
    t = claude_json(SYSTEM_CV, _mensaje(cv, idioma_cv, empresa, puesto, desc), max_tokens=600,
                    model=config.ajuste("SCORE_MODEL"))
    return aplicar_adaptacion(cv, t, carpeta)


def aplicar_adaptacion(cv: dict, t: dict, carpeta: Path) -> dict:
    """Lo que propone quien adapta (el modelo o el agente, D91) pasa por los filtros anti-invención y se hace el PDF.
    `t`: perfil_cierre, competencias_destacadas, competencias_adyacentes_destacadas, huecos, avisos."""
    carpeta.mkdir(parents=True, exist_ok=True)
    pdf = carpeta / f"CV_{slug(cv.get('datos', {}).get('nombre'))}.pdf"
    skills = valid_skills(t.get("competencias_destacadas", []), cv)
    adyacentes = valid_adjacent(t.get("competencias_adyacentes_destacadas", []), cv)
    render_cv(pdf, compose_perfil(t.get("perfil_cierre"), cv), skills, adyacentes, cv)
    # la carta de una preparación anterior no va con este CV: fuera (ya con el PDF nuevo hecho; si fallaba, se queda)
    (carpeta / "carta.txt").unlink(missing_ok=True)
    return {"pdf": str(pdf), "huecos": t.get("huecos", []), "avisos": t.get("avisos", []),
            "perfil_cierre": t.get("perfil_cierre"), "competencias": skills, "adyacentes": adyacentes}


def escribir_carta(cv: dict, idioma_cv: str, empresa: str | None, puesto: str | None, desc: str,
                   carpeta: Path) -> dict:
    """La carta, en `carpeta`/carta.txt, con el modelo de redacción (CLAUDE_MODEL)."""
    t = claude_json(SYSTEM_CARTA, _mensaje(cv, idioma_cv, empresa, puesto, desc), max_tokens=1000)
    guardar_carta_en(carpeta, t["carta"])
    return {"carta": t["carta"], "idioma": t.get("idioma", "es"), "avisos": t.get("avisos", [])}


def guardar_carta_en(carpeta: Path, carta: str):
    """La carta junto a su CV (`carpeta`/carta.txt): lo que ves en «Para enviar» es lo que se envía."""
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "carta.txt").write_text(carta, encoding="utf-8")


def generar(cv: dict, idioma_cv: str, empresa: str | None, puesto: str | None, desc: str, carpeta: Path) -> dict:
    """CV y carta de una oferta, uno tras otro (la CLI: `add`, `completar`, `preparar`)."""
    r = adaptar_cv(cv, idioma_cv, empresa, puesto, desc, carpeta)
    c = escribir_carta(cv, idioma_cv, empresa, puesto, desc, carpeta)
    return {**r, **c, "avisos": list(dict.fromkeys(r["avisos"] + c["avisos"]))}


def _carpeta(o: dict) -> Path:
    h = slug(o.get("huella") or huella(o))
    return OUT_DIR / f"{dt.date.today():%Y%m%d}_{slug(o.get('empresa'))}_{slug(o.get('puesto'))}_{h}"


def _adaptar(o: dict, desc: str, score: int | None, cv_usado: dict):
    folder = _carpeta(o)
    r = generar(cv_usado["datos"], cv_usado["idioma"], o.get("empresa"), o.get("puesto"), desc, folder)
    log("pendiente", {
        **o, **r, "puntuacion": score, "avisos": list(dict.fromkeys(o.get("avisos", []) + r["avisos"])),
        "cv_id": cv_usado["id"],
    })
    print(f"  + {o.get('puesto')} @ {o.get('empresa')}: {score} -> borrador en {folder.name}")

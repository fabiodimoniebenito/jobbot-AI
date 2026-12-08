"""Gmail como fuente (D24, W4.2): leer las alertas de empleo, probar la conexión y saber si está configurado."""
from jobbot import config
from jobbot.infra import gmail, storage
from jobbot.services import pipeline


def estado() -> dict:
    """Lo que enseña la página de Gmail (la contraseña nunca: solo si está puesta)."""
    return {"configurado": bool(config.ajuste("GMAIL_USER") and config.ajuste("GMAIL_APP_PASSWORD")),
            "cuenta": config.ajuste("GMAIL_USER") or None, "etiqueta": config.ajuste("ALERT_LABEL")}


def comprobar_cuenta():
    """Antes de lanzar la tarea: sin cuenta, un error inmediato (400) en vez de una tarea que falla."""
    if not estado()["configurado"]:
        raise gmail.GmailError("Faltan la cuenta o la contraseña de aplicación de Gmail: ponlas en Ajustes.")


def probar() -> dict:
    try:
        return {"ok": True, "mensaje": gmail.probar()}
    except gmail.GmailError as ex:
        return {"ok": False, "mensaje": str(ex)}


def leer_alertas(todos: bool = False, informar=None) -> dict:
    """El `scan` de siempre: puntúa cada alerta y marca como leídos los correos procesados. Devuelve cuántos correos
    y cuántas ofertas nuevas (y, de ellas, aptas) han entrado en la lista."""
    antes = storage.contar_por_estado()
    r = gmail.scan_gmail(lambda texto, asunto, tarjetas: pipeline.process_text(texto, asunto, tarjetas, origen="gmail"),
                         todos, informar)
    despues = storage.contar_por_estado()
    return {**r, "ofertas_nuevas": sum(despues.values()) - sum(antes.values()),
            "aptas": despues.get(pipeline.APTA, 0) - antes.get(pipeline.APTA, 0)}

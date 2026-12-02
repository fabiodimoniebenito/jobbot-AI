"""Acciones sobre una oferta guardada. Las usan `review` (CLI) y la web. Nada se envía sin `confirmar=True` (D2)."""
from pathlib import Path

from jobbot.infra.gmail import send_mail
from jobbot.infra.storage import buscar, log, record_offer


def ruta_carta(o: dict) -> Path | None:
    return Path(o["pdf"]).parent / "carta.txt" if o.get("pdf") else None


def carta_actual(o: dict) -> str:
    """carta.txt manda: si el usuario la retocó a mano, esa es la que se envía."""
    f = ruta_carta(o)
    return f.read_text(encoding="utf-8").strip() if f and f.exists() else (o.get("carta") or "")


def _abierta(prefijo: str) -> dict:
    o = buscar(prefijo)
    if o["estado"].startswith("enviada"):
        raise ValueError(f'"{o["puesto"]} @ {o["empresa"]}" ya está {o["estado"]}.')
    return o


def guardar_carta(prefijo: str, texto: str) -> dict:
    o = _abierta(prefijo)
    texto = texto.strip()
    if not texto:
        raise ValueError("La carta no puede quedar vacía.")
    if f := ruta_carta(o):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(texto, encoding="utf-8")
    record_offer(o["estado"], {**o, "carta": texto})  # mismo estado: no es un evento del registro
    return {**o, "carta": texto}


def descartar(prefijo: str) -> dict:
    o = _abierta(prefijo)
    log("descartada por mí", o)
    return o


def enviada_a_mano(prefijo: str) -> dict:
    o = _abierta(prefijo)
    log("enviada a mano", o)
    return o


def enviar(prefijo: str, confirmar: bool = False) -> dict:
    """Envía la candidatura por email. Exige confirmar=True en la propia llamada: no hay envío por defecto."""
    o = _abierta(prefijo)
    if o["estado"] != "pendiente" or not o.get("pdf"):
        raise ValueError("Solo se pueden enviar borradores preparados (estado pendiente con CV en PDF).")
    if not o.get("email_contacto"):
        raise ValueError("Esta oferta no tiene email de contacto: aplica con el enlace y márcala como enviada a mano.")
    if confirmar is not True:
        raise ValueError(f'Falta la confirmación explícita para enviar a {o["email_contacto"]}.')
    o["carta"] = carta_actual(o)
    send_mail(o)
    log("enviada", o)
    return o

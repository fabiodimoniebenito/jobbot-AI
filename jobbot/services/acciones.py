"""Acciones sobre una oferta guardada. Las usan `review` (CLI) y la web. Nada se envía sin `confirmar=True` (D2)."""
from pathlib import Path

from jobbot.domain.text import email_unico
from jobbot.infra import reservas
from jobbot.infra.gmail import send_mail
from jobbot.infra.storage import buscar, log, record_offer


def ruta_carta(o: dict) -> Path | None:
    return Path(o["pdf"]).parent / "carta.txt" if o.get("pdf") else None


def carta_actual(o: dict) -> str:
    """carta.txt manda: si el usuario la retocó a mano, esa es la que se envía. Con PDF, solo vale la de su carpeta:
    al rehacer el CV se borra la anterior y hasta que se escribe la nueva no hay carta (D68)."""
    f = ruta_carta(o)
    if f:
        return f.read_text(encoding="utf-8").strip() if f.exists() else ""
    return o.get("carta") or ""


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
    """Con la reserva (D91): si se está preparando, ValueError; al acabar, la carta la devolvería a `pendiente`."""
    h = buscar(prefijo)["huella"]
    with reservas.tomar(h):
        o = _abierta(h)
        log("descartada por mí", o)
        return o


def recuperar(prefijo: str) -> dict:
    """Devuelve una oferta descartada a la lista (D69): `apta` si ya tiene descripción, `nueva` si es del radar y no
    se ha analizado, y si no `falta descripción`. No llama al modelo. Con la reserva, como `descartar`."""
    h = buscar(prefijo)["huella"]
    with reservas.tomar(h):
        return _recuperar(h)


def _recuperar(h: str) -> dict:
    o = buscar(h)
    if not o["estado"].startswith("descartada"):
        raise ValueError(f'"{o["puesto"]} @ {o["empresa"]}" no está descartada.')
    if o.get("info") == "alta" and o.get("descripcion") and o.get("empresa"):
        estado = "apta"
    elif o.get("fuente") not in (None, "gmail", "manual") and not o.get("analizada"):
        estado = "nueva"
    else:
        estado = "falta descripción"
    log(estado, o, "recuperada")
    return {**o, "estado": estado}


def enviada_a_mano(prefijo: str) -> dict:
    h = buscar(prefijo)["huella"]
    with reservas.tomar(h):
        o = _abierta(h)
        log("enviada a mano", o)
        return o


def enviar(prefijo: str, confirmar: bool = False) -> dict:
    """Envía la candidatura por email. Exige confirmar=True en la propia llamada: no hay envío por defecto."""
    h = buscar(prefijo)["huella"]
    with reservas.tomar(h):
        return _enviar(h, confirmar)


def _enviar(h: str, confirmar: bool) -> dict:
    o = _abierta(h)
    if o["estado"] != "pendiente" or not o.get("pdf"):
        raise ValueError("Solo se pueden enviar borradores preparados (estado pendiente con CV en PDF).")
    if not o.get("email_contacto"):
        raise ValueError("Esta oferta no tiene email de contacto: aplica con el enlace y márcala como enviada a mano.")
    if not email_unico(o["email_contacto"]):  # guardada antes de D84: puede traer varias direcciones
        raise ValueError(f'El contacto "{o["email_contacto"]}" no es una sola dirección de correo: aplica con el '
                         "enlace y márcala como enviada a mano.")
    if confirmar is not True:
        raise ValueError(f'Falta la confirmación explícita para enviar a {o["email_contacto"]}.')
    o["carta"] = carta_actual(o)
    if not o["carta"]:
        raise ValueError("Este borrador aún no tiene carta: espera a que se escriba o vuelve a prepararlo.")
    send_mail(o)
    log("enviada", o)
    return o

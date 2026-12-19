import email
import imaplib
import smtplib
from email.header import decode_header
from email.message import EmailMessage
from pathlib import Path

from jobbot import config
from jobbot.domain.cv import CV
from jobbot.domain.links import extract_job_cards
from jobbot.domain.text import email_unico, html_to_text
from jobbot.infra import cvs


TIMEOUT = 30  # segundos: sin él, una red caída deja la tarea colgada


class GmailError(ValueError):
    """Falta la cuenta, Gmail la rechaza o no existe la etiqueta: un mensaje para el usuario (la CLI sale con él, la
    web lo enseña). Es ValueError para que la API responda 400 y no 500."""


def decode(s):
    parts = decode_header(s or "")
    return "".join(p.decode(c or "utf-8", "ignore") if isinstance(p, bytes) else p for p, c in parts)


def _credenciales() -> tuple[str, str]:
    user, pw = config.ajuste("GMAIL_USER"), config.ajuste("GMAIL_APP_PASSWORD")
    if not (user and pw):
        raise GmailError("Faltan GMAIL_USER o GMAIL_APP_PASSWORD: ponlos en Herramientas > Ajustes de la web o en "
                         ".env (ver MANUAL.md, sección 3).")
    return user, pw


def _cuenta() -> tuple[str, str, str]:
    """(usuario, contraseña, etiqueta), leídos una vez: un scan entero usa el mismo buzón aunque cambien los Ajustes."""
    return *_credenciales(), config.ajuste("ALERT_LABEL")


def _conectar(cuenta: tuple[str, str, str], escribir: bool = False) -> tuple[imaplib.IMAP4_SSL, str]:
    """`escribir=False` abre la etiqueta en solo lectura (EXAMINE): leer con BODY.PEEK no marca nada. Para marcar
    como leído hace falta `escribir=True`."""
    user, pw, label = cuenta
    try:
        imap = imaplib.IMAP4_SSL("imap.gmail.com", timeout=TIMEOUT)
    except OSError as ex:
        raise GmailError(f"No pude conectar con Gmail: {ex}") from ex
    try:
        imap.login(user, pw)
    except (imaplib.IMAP4.error, OSError) as ex:
        if isinstance(ex, OSError):
            raise GmailError(f"Se cortó la conexión con Gmail: {ex}") from ex
        raise GmailError("Gmail rechaza la cuenta o la contraseña de aplicación (¿IMAP activado y una contraseña de "
                         "aplicación, no la de la cuenta?).") from ex
    nombre = label.replace("\\", "\\\\").replace('"', '\\"')  # cadena entre comillas de IMAP
    typ, _ = imap.select(f'"{nombre}"', readonly=not escribir)
    if typ != "OK":
        imap.logout()
        raise GmailError(f'No existe la etiqueta de Gmail "{label}". Créala y haz que tus alertas entren en ella.')
    return imap, label


def _buscar(imap: imaplib.IMAP4_SSL, criterio: str) -> list[bytes]:
    """UIDs que cumplen el criterio. imaplib no lanza con un "NO": se comprueba aquí."""
    typ, data = imap.uid("SEARCH", None, criterio)  # UID: estable entre conexiones
    if typ != "OK":
        raise GmailError(f"Gmail no deja buscar en la etiqueta: {data[0]!r}")
    return data[0].split() if data and data[0] else []


def probar() -> str:
    """Inicia sesión y abre la etiqueta sin leer ni marcar ningún correo."""
    imap, label = _conectar(_cuenta())
    try:
        return f"Conectado. En «{label}» hay {len(_buscar(imap, 'UNSEEN'))} correo(s) sin leer."
    finally:
        imap.logout()


def _leer(raw: bytes) -> tuple[str, str, list[dict]]:
    """Correo -> (texto, asunto, tarjetas de LinkedIn)."""
    msg = email.message_from_bytes(raw)
    body = ""
    tarjetas: list[dict] = []
    for part in msg.walk():
        ct = part.get_content_type()
        if ct in ("text/plain", "text/html") and not part.get_filename():
            data = part.get_payload(decode=True) or b""
            txt = data.decode(part.get_content_charset() or "utf-8", "ignore")
            if ct == "text/html":
                tarjetas += extract_job_cards(txt)
                txt = html_to_text(txt)
            if ct == "text/html" or not body:
                body = txt
    asunto = decode(msg["Subject"])
    return f"Asunto: {asunto}\n\n{body}", asunto, tarjetas


def _marcar_leidos(uids: list[bytes], cuenta: tuple[str, str, str], informar):
    """Conexión nueva al mismo buzón (un UID solo vale en el suyo): Gmail corta la anterior si el modelo tarda
    (WinError 10054/10060)."""
    try:
        imap, _ = _conectar(cuenta, escribir=True)
        for uid in uids:
            imap.uid("STORE", uid, "+FLAGS", "\\Seen")
        imap.logout()
    except (imaplib.IMAP4.error, OSError, GmailError) as ex:  # lo procesado ya está guardado: solo se avisa
        aviso = (f"No pude marcar {len(uids)} correo(s) como leídos ({ex}). En el próximo scan se saltan las ofertas "
                 "ya vistas sin llamar al modelo.")
        print(f"  ! {aviso}")
        informar(aviso)


def scan_gmail(procesar, todos: bool = False, informar=None) -> dict:
    """`procesar(texto, fuente, tarjetas)` se llama por correo; solo se marca leído si no falla.
    Primero descarga todo y cierra la conexión: procesar con un modelo local puede tardar minutos por correo.
    `informar(mensaje, progreso)` (tareas de la web) recibe el avance; si la tarea se cancela, lanza y se para ahí,
    marcando como leídos los ya procesados."""
    informar = informar or (lambda mensaje=None, progreso=None: None)
    cuenta = _cuenta()
    imap, label = _conectar(cuenta)
    uids = _buscar(imap, "ALL" if todos else "UNSEEN")
    aviso = f"{len(uids)} correo(s) {'en' if todos else 'sin leer en'} '{label}'"
    print(aviso)
    informar(aviso, 0)
    correos = []
    for uid in uids:
        _, md = imap.uid("FETCH", uid, "(BODY.PEEK[])")  # PEEK: no lo marca como leído hasta que salga bien
        correos.append((uid, *_leer(md[0][1])))
    imap.logout()

    ok: list[bytes] = []
    try:
        for n, (uid, texto, asunto, tarjetas) in enumerate(correos, start=1):
            informar(f"Correo {n} de {len(correos)}: {asunto[:60]}", round(100 * (n - 1) / len(correos)))
            try:
                procesar(texto, asunto[:50], tarjetas)
                ok.append(uid)
            except Exception as ex:  # un correo malo no debe parar el resto
                print(f"  ! error procesando un correo: {ex}")
                informar(f"  No pude procesar «{asunto[:60]}»: {ex}")
    finally:  # también si se corta con Ctrl+C o se cancela la tarea: lo ya procesado queda leído
        if ok:
            _marcar_leidos(ok, cuenta, informar)
    return {"correos": len(correos), "procesados": len(ok), "fallidos": len(correos) - len(ok)}


def send_mail(p: dict):
    if not email_unico(p.get("email_contacto")):  # última barrera (D84): un solo destinatario
        raise GmailError("El contacto no es una sola dirección de correo: no se envía.")
    cv_id = p.get("cv_id")
    if cv_id is None:  # antes de guardar cv_id los borradores se hacían con el maestro
        cv_id = cvs.maestro_id()
    cv = cvs.obtener(cv_id)["datos"] if cv_id is not None else CV
    if cv is None:
        raise GmailError("El CV maestro de este borrador ya no está disponible: vuelve a prepararlo antes de enviar.")
    datos = cv["datos"]
    user, pw = _credenciales()
    en = p.get("idioma") == "en"
    subject = (f'Application – {p["puesto"]} – ' if en else f'Candidatura {p["puesto"]} – ') + datos["nombre"]
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = user, p["email_contacto"], subject
    msg.set_content(p["carta"] + f'\n\n{datos["nombre"]}\n{datos["email"]}\n{datos.get("github", "")}'.rstrip())
    msg.add_attachment(Path(p["pdf"]).read_bytes(), maintype="application", subtype="pdf",
                       filename=Path(p["pdf"]).name)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
        s.login(user, pw)
        s.send_message(msg)

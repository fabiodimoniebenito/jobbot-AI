import email
import imaplib
import smtplib
import sys
from email.header import decode_header
from email.message import EmailMessage
from pathlib import Path

from jobbot import config
from jobbot.domain.cv import CV
from jobbot.infra import cvs
from jobbot.domain.links import extract_job_cards
from jobbot.domain.text import html_to_text


def decode(s):
    parts = decode_header(s or "")
    return "".join(p.decode(c or "utf-8", "ignore") if isinstance(p, bytes) else p for p, c in parts)


def _credenciales() -> tuple[str, str]:
    user, pw = config.ajuste("GMAIL_USER"), config.ajuste("GMAIL_APP_PASSWORD")
    if not (user and pw):
        sys.exit("Faltan GMAIL_USER o GMAIL_APP_PASSWORD: ponlos en Herramientas > Ajustes de la web o en .env "
                 "(ver MANUAL.md, sección 3).")
    return user, pw


def _cuenta() -> tuple[str, str, str]:
    """(usuario, contraseña, etiqueta), leídos una vez: un scan entero usa el mismo buzón aunque cambien los Ajustes."""
    return *_credenciales(), config.ajuste("ALERT_LABEL")


def _conectar(cuenta: tuple[str, str, str]) -> tuple[imaplib.IMAP4_SSL, str]:
    user, pw, label = cuenta
    imap = imaplib.IMAP4_SSL("imap.gmail.com")
    imap.login(user, pw)
    typ, _ = imap.select(f'"{label}"')
    if typ != "OK":
        sys.exit(f'No existe la etiqueta de Gmail "{label}". Créala y haz que tus alertas entren en ella.')
    return imap, label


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


def _marcar_leidos(uids: list[bytes], cuenta: tuple[str, str, str]):
    """Conexión nueva al mismo buzón (un UID solo vale en el suyo): Gmail corta la anterior si el modelo tarda
    (WinError 10054/10060)."""
    try:
        imap, _ = _conectar(cuenta)
        for uid in uids:
            imap.uid("STORE", uid, "+FLAGS", "\\Seen")
        imap.logout()
    except (imaplib.IMAP4.error, OSError) as ex:
        print(f"  ! no pude marcar {len(uids)} correo(s) como leídos ({ex}). En el próximo scan se saltan "
              "las ofertas ya vistas sin llamar al modelo.")


def scan_gmail(procesar, todos: bool = False):
    """`procesar(texto, fuente, tarjetas)` se llama por correo; solo se marca leído si no falla.
    Primero descarga todo y cierra la conexión: procesar con un modelo local puede tardar minutos por correo."""
    cuenta = _cuenta()
    imap, label = _conectar(cuenta)
    _, data = imap.uid("SEARCH", None, "ALL" if todos else "UNSEEN")  # UID: estable entre conexiones
    uids = data[0].split()
    print(f"{len(uids)} correo(s) {'en' if todos else 'sin leer en'} '{label}'")
    correos = []
    for uid in uids:
        _, md = imap.uid("FETCH", uid, "(BODY.PEEK[])")  # PEEK: no lo marca como leído hasta que salga bien
        correos.append((uid, *_leer(md[0][1])))
    imap.logout()

    ok: list[bytes] = []
    try:
        for uid, texto, asunto, tarjetas in correos:
            try:
                procesar(texto, asunto[:50], tarjetas)
                ok.append(uid)
            except Exception as ex:  # un correo malo no debe parar el resto
                print(f"  ! error procesando un correo: {ex}")
    finally:  # también si se corta con Ctrl+C: lo ya procesado queda leído
        if ok:
            _marcar_leidos(ok, cuenta)


def send_mail(p: dict):
    user, pw = _credenciales()
    en = p.get("idioma") == "en"
    # los datos de contacto son los del CV con el que se preparó el borrador, no siempre los del maestro
    datos = (cvs.obtener(p["cv_id"])["datos"] if p.get("cv_id") else CV)["datos"]
    subject = (f'Application – {p["puesto"]} – ' if en else f'Candidatura {p["puesto"]} – ') + datos["nombre"]
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = user, p["email_contacto"], subject
    msg.set_content(p["carta"] + f'\n\n{datos["nombre"]}\n{datos["email"]}\n{datos.get("github", "")}'.rstrip())
    msg.add_attachment(Path(p["pdf"]).read_bytes(), maintype="application", subtype="pdf",
                       filename=Path(p["pdf"]).name)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
        s.login(user, pw)
        s.send_message(msg)

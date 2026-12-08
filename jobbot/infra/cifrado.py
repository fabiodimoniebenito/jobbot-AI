"""Cifrado de los secretos guardados en Ajustes (D62): Fernet (AES con autenticación). La clave es JOBBOT_SECRET o,
si no existe, una generada la primera vez en data/clave_ajustes. Sin la clave, lo cifrado no se puede leer."""
import base64
import hashlib
import os
import secrets
from functools import lru_cache
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from jobbot.config import DATA_DIR

CLAVE_FILE = DATA_DIR / "clave_ajustes"


@lru_cache(maxsize=4)
def _fernet(secreto: str, archivo: str) -> Fernet:
    if secreto:  # una frase larga al azar: se deriva una clave de 32 bytes
        return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secreto.encode()).digest()))
    ruta = Path(archivo)
    if not ruta.exists():
        _crear_clave(ruta)
    return Fernet(ruta.read_bytes().strip())


def _crear_clave(ruta: Path):
    """Se escribe entera en un archivo temporal privado (0600) y luego se enlaza con su nombre, lo que falla si ya
    existe: si dos procesos la crean a la vez, gana uno, el otro lee esa, y nadie lee una clave a medio escribir."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_name(f"{ruta.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(Fernet.generate_key())
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(tmp, ruta)
        except FileExistsError:
            pass
        except OSError:  # disco sin enlaces (FAT, exFAT): rename tampoco pisa una clave existente en Windows
            try:
                os.rename(tmp, ruta)
            except FileExistsError:
                pass
    finally:
        tmp.unlink(missing_ok=True)


def _actual() -> Fernet:
    return _fernet(os.getenv("JOBBOT_SECRET", "").strip(), str(CLAVE_FILE))


def cifrar(texto: str) -> str:
    return _actual().encrypt(texto.encode()).decode()


def descifrar(token: str) -> str | None:
    """None si no se puede: la clave cambió o se perdió (el secreto hay que volver a escribirlo)."""
    try:
        return _actual().decrypt(token.encode()).decode()
    except (InvalidToken, ValueError):
        return None

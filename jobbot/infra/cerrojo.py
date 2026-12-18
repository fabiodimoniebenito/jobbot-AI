"""Cerrojo de archivo entre procesos (D66, D91): lo usan el turno de Ollama y las instancias de jobbot. El sistema lo
suelta si el proceso muere, así que un cierre a medias no deja nada cogido."""
import errno
import os

# errores que significan "lo tiene otro": EACCES en Windows (y en algunos POSIX), EWOULDBLOCK/EAGAIN con flock
_OCUPADO = {errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK, errno.EDEADLK}


def bloquear(archivo) -> bool:
    """Cerrojo exclusivo sin esperar sobre el primer byte. Es por archivo abierto: otro proceso (u otra apertura)
    no lo consigue hasta que se suelte."""
    archivo.seek(0)
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(archivo.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(archivo.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError as e:
        if e.errno in _OCUPADO:
            return False
        raise  # otro fallo (p. ej. un disco sin cerrojos): esperar no lo arregla


def soltar(archivo):
    archivo.seek(0)
    if os.name == "nt":
        import msvcrt

        msvcrt.locking(archivo.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(archivo.fileno(), fcntl.LOCK_UN)

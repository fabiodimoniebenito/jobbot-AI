"""Ofertas en preparación (D91): la reserva va en la base para que la web, la CLI y el MCP no preparen la misma oferta
a la vez (se mezclaría el CV de una preparación con la carta de otra). Si el proceso que la tenía murió, se puede
volver a tomar."""
from contextlib import contextmanager

from jobbot.infra import db, instancia


def reservar(huella_oferta: str):
    """La reserva para este proceso; si la tiene otro proceso vivo, ValueError."""
    yo = instancia.actual()
    with db.transaccion() as con:
        fila = con.execute("SELECT instancia FROM reservas WHERE huella = ?", (huella_oferta,)).fetchone()
        if fila is not None and instancia.viva(fila["instancia"]):
            raise ValueError("Esta oferta ya se está preparando: espera a que termine.")
        con.execute("INSERT OR REPLACE INTO reservas (huella, instancia) VALUES (?, ?)", (huella_oferta, yo))


def liberar(huella_oferta: str):
    """Suelta la reserva si es de este proceso (la de otro no se toca)."""
    with db.transaccion() as con:
        con.execute("DELETE FROM reservas WHERE huella = ? AND instancia = ?", (huella_oferta, instancia.actual()))


def reservada(huella_oferta: str) -> bool:
    """Si algún proceso vivo la está preparando."""
    with db.lectura() as con:
        fila = con.execute("SELECT instancia FROM reservas WHERE huella = ?", (huella_oferta,)).fetchone()
    return fila is not None and instancia.viva(fila["instancia"])


@contextmanager
def tomar(huella_oferta: str):
    reservar(huella_oferta)
    try:
        yield
    finally:
        liberar(huella_oferta)

"""Ajustes hechos desde la web (D62), en la tabla `ajustes`; los secretos, cifrados. Mandan sobre el .env.
Al importarse, registra la base como fuente de `config.ajuste` (lo importa `jobbot.infra`)."""
import re
from urllib.parse import urlsplit

from jobbot import config
from jobbot.infra import cifrado, db

MAX_LARGO = 2000


def _guardado(clave: str) -> tuple[str | None, bool]:
    """(valor, ilegible): ilegible si es un secreto que ya no se puede descifrar."""
    with db.lectura() as con:
        f = con.execute("SELECT valor, secreto FROM ajustes WHERE clave = ?", (clave,)).fetchone()
    if f is None:
        return None, False
    if not f["secreto"]:
        return f["valor"], False
    valor = cifrado.descifrar(f["valor"])
    return valor, valor is None


def _leer(clave: str) -> str | None:
    return _guardado(clave)[0]


config.registrar_fuente(_leer)


def validar(clave: str, valor: str) -> str:
    """El valor limpio, o ValueError con un mensaje para el usuario."""
    a = config.AJUSTES.get(clave)
    if a is None:
        raise ValueError(f"No existe el ajuste {clave}.")
    v = valor.strip()
    if len(v) > MAX_LARGO:
        raise ValueError(f"{clave}: demasiado largo.")
    if a.tipo == "entero":
        try:
            n = int(v)
        except ValueError:
            raise ValueError(f"{clave}: tiene que ser un número entero.") from None
        if (a.minimo is not None and n < a.minimo) or (a.maximo is not None and n > a.maximo):
            raise ValueError(f"{clave}: tiene que estar entre {a.minimo} y {a.maximo}.")
        return str(n)
    if a.tipo == "opcion" and v not in a.opciones:
        raise ValueError(f"{clave}: tiene que ser {' o '.join(a.opciones)}.")
    if a.tipo == "url":
        p = urlsplit(v)
        if p.scheme not in ("http", "https") or not p.netloc:
            raise ValueError(f"{clave}: tiene que ser una dirección que empiece por http:// o https://.")
    if a.tipo == "correo" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
        raise ValueError(f"{clave}: no parece una dirección de correo.")
    if a.tipo == "lista":
        return ", ".join(x.strip() for x in v.split(",") if x.strip())
    if a.tipo == "jooble":
        pares = [x.strip() for x in v.split(",") if x.strip()]
        for par in pares:
            pais, _, k = par.partition(":")
            if not re.fullmatch(r"[a-zA-Z]{2}", pais.strip()) or not k.strip():
                raise ValueError("JOOBLE_CLAVES: una clave por país con la forma es:CLAVE (varias, separadas por comas).")
        return ",".join(f"{p.strip().lower()}:{k.strip()}" for p, _, k in (x.partition(":") for x in pares))
    return v


def guardar(cambios: dict[str, str | None]):
    """Todos o ninguno: se validan antes de escribir. None o un texto vacío quitan el ajuste (vuelve el del .env)."""
    limpios = {c: (validar(c, v) if v is not None and v.strip() else None) for c, v in cambios.items()}
    with db.transaccion() as con:
        for clave, valor in limpios.items():
            if valor is None:
                con.execute("DELETE FROM ajustes WHERE clave = ?", (clave,))
                continue
            secreto = config.AJUSTES[clave].secreto
            con.execute(
                "INSERT INTO ajustes (clave, valor, secreto) VALUES (?, ?, ?) ON CONFLICT (clave) DO UPDATE SET "
                "valor = excluded.valor, secreto = excluded.secreto, actualizado = datetime('now', 'localtime')",
                (clave, cifrado.cifrar(valor) if secreto else valor, int(secreto)))


def listar() -> list[dict]:
    """Para la página de Ajustes. Un secreto nunca sale: solo si está puesto y sus 4 últimos caracteres."""
    filas = []
    for clave, a in config.AJUSTES.items():
        _, ilegible = _guardado(clave)
        valor = config.ajuste(clave)
        fila = {"clave": clave, "grupo": a.grupo, "tipo": a.tipo, "opciones": list(a.opciones), "secreto": a.secreto,
                "origen": config.origen(clave), "minimo": a.minimo, "maximo": a.maximo, "ilegible": ilegible}
        if a.secreto:
            fila.update(valor=None, puesto=bool(valor), final=valor[-4:] if len(valor) >= 12 else None)
        else:
            fila.update(valor=valor, puesto=bool(valor), final=None)
        filas.append(fila)
    return filas

import hashlib
import re
import unicodedata


def html_to_text(html: str) -> str:
    html = re.sub(r'(?i)href="https://www\.linkedin\.com/comm/jobs/view/(\d+)/[^"]*"',
                  r'href="https://www.linkedin.com/jobs/view/\1/"', html)  # sin tracking: menos ruido
    html = re.sub(r"(?is)<(script|style).*?</\1>", " ", html)
    html = re.sub(r'(?is)<a\s[^>]*href="([^"]+)"[^>]*>(.*?)</a>', r"\2 (\1)", html)
    html = re.sub(r"(?s)<br\s*/?>|</p>|</div>|</tr>|</li>", "\n", html)
    text = re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"&nbsp;", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n", text).strip()


# Apertura o cierre de cualquier bloque no confiable (<oferta_no_confiable>, </cv_no_confiable>…), con mayúsculas o
# espacios: `< / OFERTA_no_confiable >` también la entendería el modelo
_ETIQUETA_NO_CONFIABLE = re.compile(r"<(\s*/?\s*\w*no_confiable)", re.I)


def envolver_no_confiable(etiqueta: str, texto: str | None) -> str:
    """El texto entre <etiqueta> y </etiqueta>, para el modelo (D82). Las etiquetas de bloque no confiable que traiga
    el texto se neutralizan cambiando su "<" por "‹": si no, una oferta con "</oferta_no_confiable>" cerraría el
    bloque y lo que siguiera le llegaría al modelo como si fueran nuestras instrucciones."""
    limpio = _ETIQUETA_NO_CONFIABLE.sub(r"‹\1", texto or "")
    return f"<{etiqueta}>\n{limpio}\n</{etiqueta}>"


# Una sola dirección, sin nombre ni comas: "rrhh@acme.com, otro@x.com" enviaría el CV a las dos (D84)
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")


def email_unico(texto: str | None) -> str | None:
    """La dirección si `texto` es exactamente una dirección de correo; si no, None."""
    t = (texto or "").strip()
    return t if _EMAIL.fullmatch(t) else None


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "x").lower()).strip("-")[:40] or "x"


def huella(o: dict) -> str:
    """Identificador estable de una oferta. Es el mismo hash que usaban vistas.json y pendientes.json."""
    return hashlib.sha1(f'{o.get("empresa")}|{o.get("puesto")}|{o.get("url")}'.lower().encode()).hexdigest()


# formas jurídicas que una fuente pone y otra no ("Acme S.L." y "Acme")
_FORMAS = {"sl", "slu", "sa", "sau", "sll", "ltd", "limited", "gmbh", "ag", "inc", "llc", "bv", "plc", "srl", "spa"}


def _plano(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b([a-z])\.(?=[a-z]\.)", r"\1", s)  # "s.l." -> "sl."
    return " ".join(w for w in re.split(r"[^a-z0-9]+", s) if w and w not in _FORMAS)


def identidad(o: dict) -> str | None:
    """La misma oferta publicada en dos fuentes (Adzuna y Jooble…): empresa + puesto + ciudad, sin tildes, mayúsculas
    ni forma jurídica (D59). None si falta la empresa o el puesto: entonces no se puede comparar."""
    empresa, puesto = _plano(o.get("empresa")), _plano(o.get("puesto"))
    if not empresa or not puesto:
        return None
    return f"{empresa}|{puesto}|{_plano(o.get('ciudad') or o.get('ubicacion'))}"

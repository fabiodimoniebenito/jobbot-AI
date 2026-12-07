"""Ubicación de las ofertas (D54): ciudad normalizada, país y modalidad (presencial / híbrido / remoto).
Lógica pura: sin red ni disco. Se guarda el nombre "bonito" ("Madrid", "Zürich") y se compara por su clave
(sin acentos ni mayúsculas), así la misma ciudad escrita de dos formas cuenta como una."""
import re
import unicodedata

PRESENCIAL, HIBRIDO, REMOTO = "presencial", "hibrido", "remoto"
MODALIDADES = (PRESENCIAL, HIBRIDO, REMOTO)


def clave(texto: str | None) -> str:
    s = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^\w ]", " ", s)).strip()


# nombre en otra lengua o forma larga -> nombre que se guarda. Se edita aquí (D54); en W4, desde Ajustes.
ALIAS = {
    "pozuelo de alarcon": "Pozuelo", "las rozas de madrid": "Las Rozas", "san sebastian de los reyes": "San Sebastián de los Reyes",
    "donostia": "San Sebastián", "donostia san sebastian": "San Sebastián", "san sebastian": "San Sebastián",
    "a coruna": "A Coruña", "la coruna": "A Coruña", "coruna": "A Coruña",
    "londres": "London", "city of london": "London", "central london": "London", "greater london": "London",
    "zurich": "Zürich", "ginebra": "Genève", "geneva": "Genève", "geneve": "Genève", "basilea": "Basel",
    "lisbon": "Lisboa",
    "munich": "München", "muenchen": "München", "bruselas": "Bruxelles", "brussels": "Bruxelles",
}

# distritos que una fuente puede dar como "ciudad" (Adzuna los da en `location.area`). Solo se agrupan cuando la
# fuente dice de qué ciudad son: "Centro" o "Salamanca" también son otros sitios.
DISTRITOS = {
    "Madrid": {"centro", "arganzuela", "retiro", "salamanca", "chamartin", "tetuan", "chamberi", "fuencarral el pardo",
               "moncloa aravaca", "latina", "carabanchel", "usera", "puente de vallecas", "moratalaz", "ciudad lineal",
               "hortaleza", "villaverde", "villa de vallecas", "vicalvaro", "san blas canillejas", "barajas"},
    "Barcelona": {"ciutat vella", "eixample", "sants montjuic", "les corts", "sarria sant gervasi", "gracia",
                  "horta guinardo", "nou barris", "sant andreu", "sant marti"},
    "London": {"city of london", "westminster", "camden", "islington", "hackney", "tower hamlets", "southwark",
               "lambeth", "holborn", "shoreditch", "canary wharf", "kensington", "chelsea", "soho", "mayfair",
               "central london", "east london", "west london", "north london", "south london"},
}

# país en el texto -> código ISO (el de Adzuna)
PAISES = {
    "espana": "es", "spain": "es", "suiza": "ch", "switzerland": "ch", "schweiz": "ch", "suisse": "ch",
    "reino unido": "gb", "united kingdom": "gb", "uk": "gb", "england": "gb", "inglaterra": "gb",
    "irlanda": "ie", "ireland": "ie", "alemania": "de", "germany": "de", "deutschland": "de",
    "francia": "fr", "france": "fr", "portugal": "pt", "italia": "it", "italy": "it",
    "paises bajos": "nl", "netherlands": "nl", "holanda": "nl", "belgica": "be", "belgium": "be",
    "austria": "at", "osterreich": "at", "polonia": "pl", "poland": "pl",
}

# ciudades frecuentes -> país, para las ofertas de Gmail que solo dicen "Madrid"
_PAIS_CIUDAD = {
    "madrid": "es", "barcelona": "es", "valencia": "es", "sevilla": "es", "malaga": "es", "bilbao": "es",
    "zaragoza": "es", "getafe": "es", "alcobendas": "es", "pozuelo": "es", "las rozas": "es", "a coruna": "es",
    "san sebastian": "es", "london": "gb", "manchester": "gb", "edinburgh": "gb", "dublin": "ie", "cork": "ie",
    "zurich": "ch", "geneve": "ch", "basel": "ch", "bern": "ch", "lausanne": "ch", "lisboa": "pt", "porto": "pt",
    "berlin": "de", "munchen": "de", "paris": "fr", "amsterdam": "nl", "bruxelles": "be",
}

# regiones y palabras que acompañan a la ciudad pero no lo son
_REGIONES = {
    "comunidad de madrid", "community of madrid", "madrid region", "cataluna", "catalunya", "catalonia",
    "comunidad valenciana", "comunitat valenciana", "andalucia", "pais vasco", "euskadi", "galicia", "aragon",
    "castilla y leon", "castilla la mancha", "region de murcia", "principado de asturias", "asturias", "cantabria",
    "navarra", "la rioja", "islas baleares", "illes balears", "canarias", "extremadura", "greater manchester",
    "scotland", "escocia", "wales", "gales", "europe", "europa", "emea", "eu", "kanton zurich", "zh",
}

_FUERTE = re.compile(r"100 ?% ?(remot[oa]|remote|teletrabajo)\b|full(y)? remote|totalmente (en )?remoto|remote first", re.I)
_HIBRIDO = re.compile(r"\b(h[ií]brid[oa]|hybrid|semi ?presencial|teletrabajo parcial|parcialmente (en )?remoto|"
                      r"partially remote|\d d[ií]as? (de )?teletrabajo)\b", re.I)
_REMOTO = re.compile(r"\b(remot[oa]|remote|teletrabajo|home ?office|work from home|wfh|en remoto)\b", re.I)
_REMOTO_ES = re.compile(r"\b(remot[oa]|teletrabajo|en remoto)\b", re.I)  # en la descripción, "remote" es ambiguo
_PRESENCIAL = re.compile(r"\b(presencial|on-?site|in-?office|en oficina)\b", re.I)


def _bonito(texto: str) -> str:
    s = re.sub(r"\s+", " ", texto).strip(" .-·|")
    return s.title() if s.islower() or s.isupper() else s


def _partes(texto: str) -> list[str]:
    s = re.sub(r"\(.*?\)", " ", texto or "")
    return [p.strip() for p in re.split(r"[,;|/·•]| - ", s) if p.strip()]


def normalizar_ciudad(texto: str | None) -> str | None:
    """"Madrid, Comunidad de Madrid" -> "Madrid"; "Remoto" o "España" -> None. Toma la primera parte que sea ciudad."""
    for p in _partes(texto or ""):
        p = _FUERTE.sub(" ", p)
        for patron in (_HIBRIDO, _REMOTO, _PRESENCIAL):
            p = patron.sub(" ", p)
        p = re.sub(r"^\d{4,5}\s+|\s+\d{4,5}$", "", p.strip())  # código postal
        k = clave(p)
        if len(k) < 2 or k in PAISES or k in _REGIONES or k.isdigit():
            continue
        return ALIAS.get(k) or _bonito(p)
    return None


def ciudad_de_areas(areas: list[str] | None) -> str | None:
    """Ciudad a partir de la jerarquía de una fuente (["España", "Madrid", "Chamartín"]): un distrito cuenta como su
    ciudad si la fuente dice de cuál es; un municipio del área (Getafe) queda como está."""
    areas = [a for a in (areas or []) if a]
    if len(areas) < 2:
        return None
    ultimo = clave(areas[-1])
    for padre in areas[1:-1]:
        ciudad = normalizar_ciudad(padre)
        if ciudad in DISTRITOS and ultimo in DISTRITOS[ciudad]:
            return ciudad
    return normalizar_ciudad(areas[-1])


def pais_de(texto: str | None, ciudad: str | None = None) -> str | None:
    """Código de país si el texto lo nombra; si no, el de la ciudad si es una de las frecuentes."""
    for p in reversed(_partes(texto or "")):
        if (k := clave(p)) in PAISES:
            return PAISES[k]
    return _PAIS_CIUDAD.get(clave(ciudad or normalizar_ciudad(texto)))


def modalidad(*textos: str | None, descripcion: str | None = None) -> str | None:
    """presencial / hibrido / remoto, o None si no se sabe. Primero la ubicación y el título; la descripción solo
    con palabras claras (un "remote team" en inglés no hace remota la oferta)."""
    t = " ".join(x for x in textos if x)
    if _FUERTE.search(t):
        return REMOTO
    if _HIBRIDO.search(t):
        return HIBRIDO
    if _REMOTO.search(t):
        return REMOTO
    if _PRESENCIAL.search(t):
        return PRESENCIAL
    d = descripcion or ""
    if _FUERTE.search(d):
        return REMOTO
    if _HIBRIDO.search(d):
        return HIBRIDO
    if _REMOTO_ES.search(d):
        return REMOTO
    return None


def ubicar(o: dict) -> dict:
    """ciudad, pais, modalidad y remoto de una oferta, con lo que traiga (la fuente manda sobre lo deducido).
    Lo que no se sabe queda en None: al guardar no pisa lo que ya hubiera."""
    ubicacion = o.get("ubicacion") or ""
    ciudad = normalizar_ciudad(o.get("ciudad")) or normalizar_ciudad(ubicacion)
    mod = o.get("modalidad") if o.get("modalidad") in MODALIDADES else None
    if not mod:
        mod = modalidad(ubicacion, o.get("puesto"), descripcion=o.get("descripcion"))
    if not mod and o.get("remoto") in (1, True):
        mod = REMOTO
    remoto = 1 if mod == REMOTO else 0 if mod in (PRESENCIAL, HIBRIDO) else o.get("remoto")
    return {"ciudad": ciudad, "pais": (o.get("pais") or pais_de(ubicacion, ciudad) or None),
            "modalidad": mod, "remoto": remoto}

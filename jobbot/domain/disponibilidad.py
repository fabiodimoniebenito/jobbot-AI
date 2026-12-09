"""¿Sigue abierta una oferta? Se decide con lo que devuelve su página: el código HTTP y frases de "ya no disponible"
(D71). Lógica pura: la petición la hace `infra.disponibilidad`."""
import re

ABIERTA, CERRADA, DESCONOCIDO = "abierta", "cerrada", "desconocido"

# Frases que ponen los portales en una oferta cerrada (Adzuna: "Lo sentimos, este empleo ya no está disponible";
# LinkedIn: "No longer accepting applications"). Concretas a propósito: "closed" o "expired" sueltas salen en
# cualquier página.
_CERRADA = re.compile("|".join([
    # español
    r"(empleo|oferta|puesto|vacante)s? ya no (est[aá] disponible|est[aá] activa|existe)",
    r"ya no (se aceptan|acepta) (solicitudes|candidaturas|inscripciones)",
    r"(la )?oferta (ha )?(caducado|expirado)", r"oferta (caducada|expirada|cerrada|finalizada)",
    r"proceso de selecci[oó]n (est[aá] )?(cerrado|finalizado)",
    # inglés
    r"no longer accepting applications", r"(job|position|posting|vacancy|role) is no longer (available|open|active)",
    r"this (job|position|posting|vacancy|role) (has )?(expired|been filled|been closed|closed)",
    r"(job|position|vacancy) (has been|is) filled", r"no longer (available|open) for applications",
    # alemán, francés, italiano, portugués
    r"(stelle|anzeige|inserat|job) ist (leider )?nicht mehr (verf[uü]gbar|aktiv|online|ausgeschrieben)",
    r"bereits besetzt",
    r"(offre|annonce|poste) (n'est plus|n’est plus) (disponible|active|en ligne)", r"offre (a )?expir[ée]e",
    r"(offerta|annuncio|posizione) non [eè] pi[uù] (disponibile|attiva)", r"annuncio scaduto",
    r"(vaga|oferta) (j[aá] )?n[aã]o (est[aá] mais|se encontra) dispon[ií]vel",
]), re.I)


def veredicto(codigo: int | None, texto: str, sitio: str = "la web") -> tuple[str, str]:
    """(estado, motivo) a partir del código HTTP y el texto de la página. `codigo` None: no hubo respuesta."""
    if codigo is None:
        return DESCONOCIDO, f"No pude abrir la página de la oferta en {sitio}."
    if codigo in (404, 410):
        return CERRADA, f"La página de la oferta ya no existe en {sitio} (código {codigo})."
    # las frases pueden venir partidas en varias líneas (un <br> en el HTML)
    if m := _CERRADA.search(re.sub(r"\s+", " ", texto or "")):
        return CERRADA, f"{sitio} dice: «{m.group(0)}»."
    if codigo == 200:
        return ABIERTA, f"La oferta sigue publicada en {sitio}."
    # 403, 429, 999, 5xx...: el portal no deja mirar (Jooble bloquea siempre; LinkedIn, a ratos)
    return DESCONOCIDO, f"{sitio} no deja comprobarlo ahora (código {codigo})."

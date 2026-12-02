"""Enlaces y tarjetas de ofertas de LinkedIn."""
import re

from jobbot.domain.text import html_to_text

_LI_JOB_RE = re.compile(r"linkedin\.com/(?:comm/)?jobs/view/(\d+)")


def job_id(url: str | None) -> str | None:
    m = _LI_JOB_RE.search(url or "")
    return m.group(1) if m else None


def extract_job_links(html: str) -> list[dict]:
    """Enlaces de ofertas de LinkedIn de un correo, en orden: {id, title, url} (sin tracking)."""
    from html import unescape
    found: dict[str, dict] = {}
    for href, inner in re.findall(r'(?is)<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html):
        jid = job_id(href)
        if not jid:
            continue
        title = unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", inner))).strip()
        e = found.setdefault(jid, {"id": jid, "title": "", "url": f"https://www.linkedin.com/jobs/view/{jid}/"})
        e["title"] = e["title"] or title
    return list(found.values())


def extract_job_cards(html: str, max_chars: int = 800) -> list[dict]:
    """Una tarjeta por oferta de LinkedIn: el texto desde su primer enlace hasta el de la siguiente oferta.
    El modelo ve una sola oferta por llamada y no puede mezclar empresas y enlaces (fallo nº 1)."""
    inicios: list[tuple[int, str]] = []
    for m in re.finditer(r'(?is)<a\b[^>]*href="([^"]+)"', html):
        jid = job_id(m.group(1))
        if jid and jid not in {j for _, j in inicios}:
            inicios.append((m.start(), jid))
    enlaces = {l["id"]: l for l in extract_job_links(html)}
    tarjetas = []
    for i, (pos, jid) in enumerate(inicios):
        fin = inicios[i + 1][0] if i + 1 < len(inicios) else len(html)
        trozo = html[pos:fin]
        texto = re.sub(r"\s*\(https?://[^)\s]*\)", "", html_to_text(trozo))  # URLs: solo ruido
        # título = texto del primer enlace a la oferta que no sea solo el logo
        anclas = re.findall(r'(?is)<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', trozo)
        titulo = next((t for h, a in anclas if job_id(h) == jid and (t := " ".join(re.sub(r"<[^>]+>", " ", a).split()))), "")
        tarjetas.append({**enlaces[jid], "titulo": titulo, "texto": texto[:max_chars].strip()})
    return tarjetas

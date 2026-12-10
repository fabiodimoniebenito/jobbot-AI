import json
import re

import requests

from jobbot import config
from jobbot.config import OLLAMA_KEEP_ALIVE, OLLAMA_NUM_CTX
from jobbot.llm import cola


def _llm_text(system: str, user: str, max_tokens: int, model: str, num_ctx: int | None = None,
              proveedor: str = "anthropic") -> str:
    if proveedor == "demo":  # la demo pública (D77): respuestas con reglas fijas, sin red ni coste
        from jobbot.llm import demo
        return demo.responder(system, user)
    if proveedor == "ollama":
        with cola.turno():  # una llamada a la vez: en CPU, dos a la vez tardan más que una tras otra (D66)
            r = requests.post(f"{config.ajuste('OLLAMA_URL').rstrip('/')}/api/chat", timeout=600, json={
                "model": model, "stream": False, "format": "json", "keep_alive": OLLAMA_KEEP_ALIVE,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "options": {"num_ctx": num_ctx or OLLAMA_NUM_CTX, "num_predict": max_tokens, "temperature": 0.3},
            })
        if r.status_code == 404:  # Ollama responde 404 si el modelo no está descargado
            raise ValueError(f"Ollama no tiene el modelo '{model}' ({r.text.strip()[:200]}). "
                             f"Descárgalo con: ollama pull {model}  (o revisa SCORE_MODEL/CLAUDE_MODEL en Ajustes)")
        r.raise_for_status()
        d = r.json()
        if d.get("done_reason") == "length":
            raise ValueError(f"respuesta cortada por num_predict ({max_tokens}); sube el límite")
        return d["message"]["content"]

    from anthropic import Anthropic

    client = Anthropic(api_key=config.ajuste("ANTHROPIC_API_KEY") or None)  # None: la busca el SDK en el entorno
    r = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    if r.stop_reason == "max_tokens":
        raise ValueError(f"respuesta cortada por max_tokens ({max_tokens}); sube el límite")
    return "".join(b.text for b in r.content if getattr(b, "type", "") == "text")


def claude_json(system: str, user: str, max_tokens: int = 2000, model: str | None = None,
                num_ctx: int | None = None) -> dict:
    """`num_ctx` (solo Ollama): contexto de esta llamada; sin él, OLLAMA_NUM_CTX."""
    # los modelos locales fallan más el JSON: un reintento
    # proveedor y modelo, una vez por operación: un reintento no cambia de proveedor si cambian los Ajustes
    proveedor, modelo = config.ajuste("LLM_PROVIDER"), model or config.ajuste("CLAUDE_MODEL")
    for intento in range(2 if proveedor == "ollama" else 1):
        txt = _llm_text(system, user, max_tokens, modelo, num_ctx, proveedor)
        m = re.search(r"\{.*\}", txt, re.S)
        try:
            if m:
                return json.loads(m.group(0))
        except json.JSONDecodeError:
            pass
    raise ValueError("el modelo no devolvió JSON válido")


def probar() -> str:
    """Comprueba la conexión con el modelo y que existen los modelos elegidos, sin gastar (no genera texto)."""
    modelos = sorted({config.ajuste("CLAUDE_MODEL"), config.ajuste("SCORE_MODEL"), config.ajuste("IMPORT_MODEL")})
    if config.ajuste("LLM_PROVIDER") == "ollama":
        url = config.ajuste("OLLAMA_URL").rstrip("/")
        try:
            r = requests.get(f"{url}/api/tags", timeout=10)
            r.raise_for_status()
        except requests.RequestException as ex:
            raise ValueError(f"No llego a Ollama en {url}: {ex}") from ex
        hay = {m.get("name") for m in r.json().get("models", [])}
        faltan = [m for m in modelos if m not in hay and f"{m}:latest" not in hay]
        if faltan:
            raise ValueError(f"Ollama responde, pero le faltan modelos: {', '.join(faltan)} (ollama pull <modelo>).")
        return f"Ollama responde y tiene {', '.join(modelos)}."

    from anthropic import Anthropic, APIError

    try:
        client = Anthropic(api_key=config.ajuste("ANTHROPIC_API_KEY") or None)
        for m in modelos:
            client.models.retrieve(m)
    except APIError as ex:
        raise ValueError(f"Anthropic no acepta la clave o el modelo: {getattr(ex, 'message', ex)}") from ex
    except Exception as ex:  # sin clave, el SDK falla al crear el cliente
        raise ValueError(f"No pude usar Anthropic: {ex}") from ex
    return f"La clave funciona y existen {', '.join(modelos)}."

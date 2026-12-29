# Plan M3 del MCP: publicar `jobbot-mcp` en PyPI

Estado: **ensayo publicado en TestPyPI** (`0.1.0rc1`, 29-dic-2026); falta la versión definitiva en PyPI. Decisión: D96. Fase anterior: M2 (`PLAN-M2.md`); siguiente:
M4, la extensión `.mcpb`.

## Contexto
Con M2 el servidor está completo, pero solo se instala clonando dos repos. M3 lo deja en `uvx jobbot-mcp`.

**Decidido por el usuario (29-dic-2026):** se publica **solo `jobbot-mcp`**; `jobbot` no. PyPI no admite dependencias por
git, así que el paquete lleva dentro el código de jobbot, **sin la interfaz web**. Los repos siguen separados.

## Fase 1. jobbot-AI (rama `feat/m3-pypi`)
- [x] `playwright==1.66.1`, exacta: cada versión pide su propio Chromium (1.66.0 el 1259, 1.66.1 el 1260).
- [x] `jobbot cvs` y `jobbot cvs borrar <id>`: sin la web no había forma de borrar los CVs que deja el agente.
- [x] El aviso de que falta Chromium sale de un solo sitio y nombra `uvx jobbot-mcp instalar`.

## Fase 2. jobbot-mcp (rama `feat/m3-pypi`)
- [x] `jobbot-mcp instalar` y `jobbot-mcp cvs`: órdenes fijas, para la persona. No son herramientas del agente.
- [x] `.github/paquete.py`: copia jobbot desde el commit fijo, construye y comprueba el contenido con una lista cerrada.
- [x] `.github/workflows/publicar.yml`: al subir una etiqueta; Trusted Publishing, sin claves; acciones fijadas por SHA.
- [x] README con `uvx` para Claude Code y Claude Desktop, y `JOBBOT_DATA` fuera de `AppData`.
- [x] Commit fijo movido a `2de4efc`, el de jobbot-AI con la fase 1 (PR #27). En `main` de jobbot-mcp, PR #6.

## Fase 3. Publicar
| Paso | Quién |
|---|---|
| Cuentas en PyPI y TestPyPI con 2FA | Usuario |
| «Pending publisher» en cada una: proyecto `jobbot-mcp`, propietario `fabiodimoniebenito`, repo `jobbot-mcp`, workflow `publicar.yml`, entorno `pypi` (o `testpypi`) | Usuario |
| Entornos `testpypi` y `pypi` en GitHub; `pypi` con aprobación obligatoria | Usuario |
| Ensayo: etiqueta `v0.1.0rc1`, a TestPyPI, e instalar ese wheel en limpio | Agente, con permiso |
| Versión `0.1.0` en `pyproject.toml`, fusionar y etiqueta `v0.1.0`, a PyPI | Agente, con permiso; el usuario aprueba |

El «pending publisher» no reserva el nombre (`jobbot-mcp` estaba libre el 29-dic-2026). Una versión subida no se puede
reemplazar: si sale mal, se retira (*yank*) y se sube la siguiente.

## Verificación
- [x] Tests en verde en los dos repos y `pip-audit` limpio (salvo la excepción de Pillow).
- [x] El wheel, con `uvx`, sin los repos y con datos temporales: descargó Chromium, 36 herramientas por stdio, CV dado de
  alta y confirmado, y un PDF real.
- [x] No se publica con un archivo no previsto, otra etiqueta, otro commit de jobbot o dependencias distintas.
- [x] Ensayo en TestPyPI con la etiqueta `v0.1.0rc1`: el workflow pasó entero y se saltó PyPI. El wheel descargado, con su
  hash comprobado, lleva lo mismo que el construido en local y repite el recorrido de arriba.
- [x] Claude Desktop y Claude Code con `uvx` y el paquete de TestPyPI (29-dic-2026), con la base de prueba: en Desktop, el
  agente preparó una oferta con CV en PDF y carta, solo con hechos del CV; en Claude Code se consultó «Para enviar». Los
  datos quedaron en `JOBBOT_DATA` y nada en `AppData`. No se repitió ahí el alta de un CV (sí por stdio).
- [ ] `uvx jobbot-mcp` desde PyPI, tras publicar la `0.1.0`.

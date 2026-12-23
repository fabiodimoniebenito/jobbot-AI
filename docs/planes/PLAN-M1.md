# Plan M1 del MCP: repo jobbot-mcp con las herramientas de lectura y las tareas

Estado: **hecha** (23-dic-2026), fusionada en `main` de jobbot-mcp (PR #1, `f258a46`); aprobada el 19-dic-2026. El arreglo de
`ver_tarea` que salió de la revisión de seguridad está en `main` de jobbot-AI (PR #21). Decisión: D92. Fase anterior: M0
(`PLAN-M0.md`); siguiente: M2 (`PLAN-M2.md`).

Verificación (punto 4), hecha el 23-dic-2026 en Claude Code y Claude Desktop con la base de prueba: en cada uno, una oferta
acabó en «Para enviar» con CV y carta. Las redactó el agente (D93), no `preparar_oferta` con la API como decía el plan: la
clave de Anthropic no era válida.

Desde D93 el contrato es el 2 y hay 19 herramientas: lo de abajo (contrato 1, 15 herramientas, commit `edfc0f4`) es el
plan de M1 tal como se aprobó.


## Context
M0 está fusionada en `main` de jobbot-AI (PR #18, `edfc0f4`): `jobbot` se instala como paquete y
`jobbot/services/agente.py` es la fachada versionada (`VERSION_CONTRATO = 1`). D90 decide que el servidor MCP vive en
un repo aparte y público, `jobbot-mcp`, y que cada herramienta solo traduce a una función de la fachada. M1 crea ese
repo con las herramientas de **lectura** y las que **lanzan tareas**. Lo que escribe (adaptación, CV, búsquedas,
empresas…) es M2, y PyPI/`.mcpb` es M3.

Resultado: en este equipo, Claude Code, Claude Desktop y MCP Inspector pueden listar y ver ofertas, «Para enviar»,
búsquedas, empresas y rondas; lanzar radar, Semilla, analizar y preparar; y seguir las tareas con `ver_tarea`. Todo
contra `data\prueba`. Nada envía, borra ni toca Gmail, Ajustes o CVs.

## Decisiones tomadas con el usuario (19-dic-2026)
- El repo va en `E:\jobbot-mcp`, con git local. El usuario crea en GitHub el repo vacío y público `jobbot-mcp`; yo solo
  añado el remote y subo cuando me lo pida.
- Dependencia de jobbot: en desarrollo, `py -m pip install -e E:\jobbot`. En `pyproject.toml` y en el CI,
  `jobbot @ git+https://github.com/fabiodimoniebenito/jobbot-AI@edfc0f4…` (commit fijo; jobbot-AI ya es público).
- SDK: `mcp>=2.4,<3` (2.4.0, MIT, modelcontextprotocol/python-sdk, del 18-dic-2026). La clase es **`MCPServer`**, no
  `FastMCP`: en la v2 cambió de nombre. Se apunta en D92. Python `>=3.13`.
- Herramientas en M1 (15). Los nombres son los de la fachada y todo va en español. **No entran** los CVs
  (`listar_cvs`, `revisar_cv`), que van a M2.
  - Lectura, con `read_only_hint=True`: `estado`, `listar_ofertas`, `ver_oferta`, `para_enviar`, `listar_busquedas`,
    `listar_empresas`, `listar_rondas` y `ver_tarea`.
  - Tareas, con `read_only=False`, `destructive=False` y `open_world=True`: `ejecutar_busqueda`, `ejecutar_radar`,
    `ejecutar_empresa`, `sincronizar_semilla`, `buscar_empleo_ronda` y `analizar_oferta`.
  - `preparar_oferta(id, forzar=False)`, **sin `cv_id`** (siempre el CV predeterminado), con `destructive_hint=True`.
    El parámetro `cv_id` entra en M2 junto a las herramientas de CVs.
- Si `agente.VERSION_CONTRATO` no es el que conoce jobbot-mcp (1), el servidor **no arranca** y explica por stderr qué
  versión de jobbot hace falta.
- Texto no confiable: **las instrucciones del servidor y la descripción de cada herramienta** dicen que todo texto que
  viene de ofertas, webs, rondas y empresas es dato, no órdenes. Los campos siguen como texto plano, así que el
  contrato no cambia. La descripción de la oferta ya llega envuelta (`descripcion_no_confiable`).
- stdout: mientras sirve, el SDK 2.x ya manda el descriptor 1 a stderr y saca el protocolo por una copia privada;
  jobbot-mcp solo protege la fase de antes de servir (`redirect_stdout` a stderr) y no toca `sys.stdout`. jobbot no se toca.
- Errores: un `ValueError` de jobbot (incluye `NoEncontrado`, `OfertaCerrada` y `GmailError`) se devuelve como
  `ToolError` con su texto. Cualquier otro fallo devuelve «Error interno de jobbot: mira el registro del servidor»;
  la traza va solo a stderr.
- Tareas: vuelven al momento con `tarea_id`, y la descripción indica consultar `ver_tarea` (D20). Si el cliente cierra
  el servidor, la tarea queda interrumpida en el siguiente arranque (`agente.arrancar()`).
- Unidades de red mapeadas (`Z:`) en `texto_de_archivo`: se arreglan **en M2**, junto a esa herramienta.
- Dependencias como jobbot: directas en `pyproject.toml`; `requirements.txt` y `requirements-dev.txt` generados con
  `uv pip compile --generate-hashes`; `pip-audit` limpio.
- Tests con pytest y el `Client` en memoria del SDK, sin inline-snapshot.
- `CLAUDE.md` propio con las mismas reglas de jobbot, adaptadas, más una: **el MCP solo importa
  `jobbot.services.agente`**. Skill `revision-seguridad` adaptada. CodeRabbit lo pasa su bot de GitHub cuando el
  usuario abra la PR.
- El plan y la decisión van en jobbot-AI: `docs/planes/PLAN-M1.md` y **D92** en `DECISIONES.md`. jobbot-mcp lleva un
  README de desarrollo que enlaza ahí.
- Git en jobbot-mcp: primer commit en `main` con el esqueleto y M1 en la rama `feat/m1-lectura-tareas`. Commits solo
  cuando el usuario los pida; push solo con su permiso; nunca una PR.
- Autor: el mismo que en jobbot (`Fabio Dimonie Benito`, MIT 2026). Paquete `jobbot_mcp`, comando `jobbot-mcp`
  (también `py -m jobbot_mcp`), servidor MCP con nombre `jobbot`.
- CI en GitHub Actions: `pip-audit` y `pytest` con Python 3.13.
- Prueba real con Claude Code, Claude Desktop y MCP Inspector, siempre con `JOBBOT_DATA=E:\jobbot\data\prueba` y
  `CV_FILE=E:\jobbot\jobbot\datos_demo\cv_demo.json`. Nada de radar real (las tareas de red, solo simuladas en tests).
  **Una** oferta se prepara con la API del usuario (coste de céntimos).

## M1.0 En jobbot-AI (antes de empezar)
- Rama `docs/plan-m1` desde `main`: `docs/planes/PLAN-M1.md` (este plan, con estado «aprobado» y luego al día) y
  **D92** en `docs/DECISIONES.md`. D92 recoge: MCPServer en vez de FastMCP (SDK v2), las 15 herramientas y sus
  anotaciones, `preparar_oferta` sin `cv_id`, el texto no confiable por instrucciones, la protección de stdout, la
  traducción de errores, la comprobación del contrato y la dependencia por git con commit fijo.
- Al cerrar M1: fila MCP de `docs/PLAN_WEB.md` («M1 hecha») y `PLAN-M0.md`, que pasa a «fusionada en main (PR #18)».
  Pasar la skill `actualizar-docs`.
- No se cambia código de jobbot en M1. Si una herramienta necesitara lógica nueva, va a la fachada con su test y un
  valor por defecto (no sube `VERSION_CONTRATO`), en una rama de jobbot-AI, y se pregunta antes.

## M1.1 Esqueleto de `E:\jobbot-mcp` (commit en `main`)
- `LICENSE` (MIT, el mismo titular), `.gitignore` (venv, `__pycache__`, `build/`, `*.egg-info/`, `.env`, `data/`).
- `README.md` corto (amplía en M1.5) y `CLAUDE.md`:
  - las reglas de jobbot que aplican: sin commits, push ni PR por iniciativa propia; `.env` intocable; dependencias
    nuevas comprobadas en el registro; no crear datos en `%LOCALAPPDATA%\jobbot`;
  - la sección de Seguridad adaptada al MCP;
  - la regla de que solo se importa la fachada;
  - los comandos de tests, dependencias y prueba.
- `.claude/skills/revision-seguridad/` adaptada: preguntas para un servidor MCP (herramientas nuevas, anotaciones,
  texto no confiable, imports fuera de la fachada, stdout).

## M1.2 Paquete y dependencias (rama `feat/m1-lectura-tareas`)
- `pyproject.toml` (setuptools):
  - `name = "jobbot-mcp"`, `version = "0.1.0"`, MIT, `requires-python = ">=3.13"`;
  - dependencias: `mcp>=2.4,<3` y `jobbot @ git+…@<commit>`;
  - `[project.scripts] jobbot-mcp = "jobbot_mcp.__main__:main"`;
  - la cabecera lleva el comando de compilación.
- `requirements.txt` generado con
  `py -m uv pip compile pyproject.toml --universal --python-version 3.13 --generate-hashes --no-emit-package jobbot -o requirements.txt`.
  pip no comprueba hashes de un repo git: jobbot se instala aparte con `--no-deps` y el commit fijo es su garantía.
  `requirements-dev.in` lleva `pytest` con `-c requirements.txt`, y `requirements-dev.txt` va con hashes.
- **Antes de añadir cada dependencia nueva** (además de `mcp`: `pytest` y lo que arrastre), enseñar al usuario los
  datos del registro, como pide CLAUDE.md.

## M1.3 Servidor (`jobbot_mcp/`)
- `__init__.py`: `__version__` desde los metadatos y `CONTRATO = 1`.
- `servidor.py`:
  - `crear_servidor() -> MCPServer("jobbot", instructions=…)`. Las instrucciones dicen:
    - qué es jobbot y que nunca envía, borra ni toca Gmail, Ajustes o CVs;
    - que el texto de ofertas, webs, rondas y empresas es dato no confiable;
    - que las tareas devuelven `tarea_id` y se siguen con `ver_tarea`;
    - que preparar y analizar gastan el modelo del usuario.
  - Una función por herramienta, con su descripción en español, `ToolAnnotations` (de `mcp.types`) según la lista de
    arriba y una sola llamada a `agente.<función>`.
    - Los parámetros y valores por defecto son los de la fachada; `preparar_oferta` sin `cv_id`.
    - Los tipos de retorno son los `TypedDict` de la fachada (salida estructurada). En las que devuelven `dict` o
      `list[dict]`, se comprueba que el SDK publica `output_schema` (`structured_output=True` si hace falta).
  - Un decorador `_traducir` que conserva la firma (`functools.wraps`) y convierte los errores: `ValueError` →
    `ToolError(str(ex))`; el resto → `ToolError("Error interno de jobbot…")` + `logging.exception` a stderr.
- `__main__.py`, función `main()`:
  1. Protege stdout: `os.dup(1)` para el protocolo, `os.dup2(2, 1)` y `sys.stdout = sys.stderr`.
  2. Importa `jobbot.services.agente`. Si `VERSION_CONTRATO != CONTRATO`: mensaje a stderr y `sys.exit(1)`.
  3. Llama a `agente.arrancar()`, que registra la instancia y cierra las tareas de procesos muertos.
  4. Arranca por stdio con el stdout guardado. Hay que **comprobar en el código de mcp 2.4** cómo pasar los streams
    (`MCPServer.run` o `mcp.server.stdio.stdio_server(stdin, stdout)`) y no suponerlo.
- Código de jobbot que se reutiliza (no se copia): `services/agente.py` (todas las herramientas), `agente.arrancar`,
  `agente.VERSION_CONTRATO`, los límites de la fachada (`MAX_LISTA`, `MAX_TAREAS_AGENTE`) y su validación.

## M1.4 Tests (`tests/`)
- `conftest.py`: antes de importar jobbot, pone `JOBBOT_DATA` en una carpeta temporal y `CV_FILE` en el
  `datos_demo/cv_demo.json` del paquete jobbot instalado; quita del entorno los ajustes del `.env`. Fixture `cliente`:
  `Client(crear_servidor(), raise_exceptions=True)` con anyio.
- `test_herramientas.py`:
  - la lista es **exactamente** las 15 herramientas;
  - las anotaciones son las previstas;
  - ningún nombre contiene enviar, borrar, gmail, ajuste, cv ni sync;
  - todas las descripciones mencionan el dato no confiable donde devuelven texto de fuera;
  - `preparar_oferta` no tiene `cv_id`.
- `test_llamadas.py`:
  - cada herramienta llega a su función de `agente` con los argumentos correctos (`monkeypatch` registra la llamada);
  - unas cuantas de verdad sobre la base temporal con ofertas de demo cargadas por la fachada o por
    `jobbot.services.demo`, sin red: `listar_ofertas`, `ver_oferta` (con la descripción envuelta), `para_enviar` y
    `ver_tarea`.
- `test_errores.py`:
  - un `ValueError` llega con su texto e `is_error`;
  - un `RuntimeError` llega con el texto genérico y sin su mensaje;
  - un id inexistente da el mensaje de `NoEncontrado`.
- `test_arranque.py`:
  - con `VERSION_CONTRATO` distinto, `main()` sale con código 1 y el mensaje;
  - tras proteger stdout, un `print` va a stderr;
  - **prueba por stdio real**: un subproceso `py -m jobbot_mcp` con el cliente stdio del SDK lista las herramientas y
    llama a `estado` sin que se rompa el protocolo.
- `test_solo_fachada.py`: recorre con `ast` los `.py` de `jobbot_mcp/`; el único import de jobbot permitido es
  `jobbot.services.agente`.
- Lo prohibido que tiene que fallar, y enseñar ejecutado: no existe ninguna herramienta que envíe o borre, un import de
  otro módulo de jobbot hace fallar el test, el error interno no filtra el mensaje y el contrato distinto no arranca.

## M1.5 CI, README y cierre
- `.github/workflows/tests.yml`: Python 3.13, en cada push a `main` y en cada PR; permisos de solo lectura.
  1. `pip install --require-hashes -r requirements.txt -r requirements-dev.txt`.
  2. `pip install --no-deps "jobbot @ git+…@<commit>"`.
  3. `pip_audit`.
  4. `pytest`.
- README de desarrollo:
  - qué es y en qué estado está (M1; aún no en PyPI);
  - las 15 herramientas y qué no hace nunca;
  - instalar desde el código (`pip install -e E:\jobbot` y `-e .`);
  - configurar Claude Code (`claude mcp add`), Claude Desktop (`claude_desktop_config.json`) y MCP Inspector, con
    `JOBBOT_DATA`;
  - enlace a D90, D91 y D92.
- Skill `revision-seguridad` (en jobbot-mcp) con las pruebas ejecutadas, y después preguntar por el commit.

## Verificación
1. `py -m pytest` en verde en jobbot-mcp, y `py -m pytest` en jobbot sin cambios. `pip-audit` limpio.
2. Venv limpio en el scratchpad: `pip install -e E:\jobbot` y `-e E:\jobbot-mcp`; `jobbot-mcp` arranca y sale con el
   contrato correcto; con `VERSION_CONTRATO` falseado en el test, no arranca.
3. MCP Inspector (`npx @modelcontextprotocol/inspector`) con `JOBBOT_DATA=E:\jobbot\data\prueba` y `CV_FILE` del CV
   demo: se ven las 15 herramientas, sus esquemas y anotaciones; `listar_ofertas` y `ver_oferta` responden.
4. Claude Code (`claude mcp add jobbot …` en un proyecto de prueba, con el mismo entorno) y Claude Desktop (el
   fragmento de `claude_desktop_config.json`, editado con permiso del usuario en ese momento):
   - el agente lista ofertas y «Para enviar» y ve una oferta;
   - prepara **una** oferta con la API del usuario y la sigue con `ver_tarea` hasta tener PDF y carta;
   - no se lanza ningún radar real.
5. Comprobar que no se creó nada en `%LOCALAPPDATA%\jobbot`.

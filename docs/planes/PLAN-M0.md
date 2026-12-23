# Plan M0 del MCP: jobbot instalable y listo para el agente

Estado: hecho el 18-dic-2026 en la rama `feat/m0-paquete-mcp` (commit `8dc24ba`), fusionada en `main` (PR #18). `docker build` y la
demo en Docker, comprobados. La revisión de CodeRabbit no se pasó (la CLI no está en este equipo; decisión del usuario). Sobre el plan: `pillow` pasa a dependencia directa (el OCR la usa y solo
llegaba con `reportlab`). Decisiones: D90 (rumbo del MCP) y D91 (las de esta fase). Siguiente fase: M1, ya
en el repo `jobbot-mcp`. Explicación de la fase y de cómo seguir: `docs/planes/M0-EXPLICADO.md`.

## Contexto
D90 decide que el MCP va en un repo aparte (`jobbot-mcp`), que solo traduce herramientas a `jobbot/services/`.
Antes, este repo tiene que poder **instalarse como paquete y funcionar sin el repo alrededor** (M0). Hoy no puede:
- No hay `pyproject.toml`. `config.BASE` es la carpeta padre del paquete, y de ahí salen `.env`, `cv_base.json`,
  `data/` y `plantilla/`. Una vez instalado, eso sería `site-packages`.
- `domain/cv.py` lee `cv_base.json` al importarse y `llm/prompts.py` construye `SYSTEM_SCORE` con él: sin ese
  archivo, `import jobbot…` falla. Un usuario del MCP no tiene `cv_base.json`: su CV entra por el agente.
- No existen los servicios que el MCP necesita: dar al agente lo que necesita para redactar, guardar lo que redacta
  (validado aquí) y dar de alta un CV que viene del agente.

Decidido con el usuario: el MCP **puede confirmar un CV** (con una herramienta en M2, que el cliente pide aprobar);
**`pyproject.toml` es la fuente única de dependencias** (cambia D85); el paquete se llamará **`jobbot`** en PyPI
(libre a 18-dic-2026, igual que `jobbot-mcp`).

Resultado: `pip install .` (o `.[web]`) da un `jobbot` que guarda sus datos en la carpeta del usuario, arranca sin
`.env` ni `cv_base.json`, y ofrece los servicios de M1/M2. La CLI y la web desde el repo siguen igual (`data/`).

Rama nueva con la skill `rama-por-cambio`. Sin commits hasta que el usuario lo pida.

## M0.1 Paquete instalable
- `pyproject.toml` (setuptools): `name = "jobbot"`, `version = "0.1.0"`, `requires-python = ">=3.13"`, licencia MIT,
  `[project.scripts] jobbot = "jobbot.cli:main"`.
  - Dependencias del núcleo: las de `requirements.in` menos `fastapi` y `uvicorn`, con rangos `>=versión fijada
    hoy,<siguiente mayor`. **Se quita `reportlab`**: no se importa en ningún `.py` (comprobado con grep).
  - Extra `[web]`: `fastapi`, `uvicorn`. El núcleo ya importa sin ellos: `cli.py` importa uvicorn solo en `web`, y
    pydantic solo se usa en `web/esquemas.py`.
  - Datos del paquete: `jobbot/datos_demo/*.json`, `jobbot/plantilla/*`, `jobbot/web/static/**` (si está compilada).
- Mover `plantilla/` → `jobbot/plantilla/`. `config.TEMPLATE_DIR = Path(__file__).parent / "plantilla"`. En el
  `Dockerfile`, quitar `COPY plantilla/ plantilla/`.
- Dependencias (D85 pasa a pyproject): borrar `requirements.in` y generar `requirements.txt` con
  `py -m uv pip compile pyproject.toml --extra web --universal --python-version 3.13 --generate-hashes -o requirements.txt`.
  El diff de `requirements.txt` solo puede quitar `reportlab` (y lo que solo traía él). `requirements-dev.in` sigue con
  `-c requirements.txt`. Actualizar la cabecera de los `.in` y el CI si menciona `requirements.in`.

## M0.2 Rutas de usuario y `.env` opcional (`jobbot/config.py`)
- `EN_REPO = (BASE / "jobbot.py").is_file()`: el wrapper de la raíz no va en el paquete. En el repo, y con
  `pip install -e .`, todo sigue como hoy.
- Función pura `carpeta_datos(en_repo, entorno, sistema)`: `JOBBOT_DATA` si está puesta; si no, en el repo
  `BASE/data`; instalado, `%LOCALAPPDATA%\jobbot` en Windows y `$XDG_DATA_HOME/jobbot` o `~/.local/share/jobbot` en
  el resto. Sin `platformdirs`: no se añade ninguna dependencia.
- `.env`: en el repo, `BASE/.env`, cargado antes de calcular `DATA_DIR` (como ahora). Instalado: `DATA_DIR/.env` si
  existe, si no nada (Ajustes en la base es la vía normal).
- `CV_FILE` y `MASTER_CV`: por defecto en `BASE` (repo) o en `DATA_DIR` (instalado). Pueden no existir.

## M0.3 jobbot sin `cv_base.json`
- `domain/cv.py`: `CV = …` solo si `CV_FILE` existe; si no, `None`. Las funciones que usan el maestro por defecto
  (`main_skills`, `adjacent_skills`, `cv_for_tailor`…) dan `ValueError("No hay CV…")` si no reciben uno y no hay maestro.
- `infra/cvs.py`:
  - `predeterminado()`: los datos del CV predeterminado y confirmado, o `None`.
  - `para_preparar`: solo sincroniza el maestro si `CV` existe. Si no, un error que explica cómo dar de alta el CV
    (web, CLI o agente).
  - `confirmar(cv_id, huella=None)`: si se da `huella` y no coincide con el contenido actual, falla («el CV ha
    cambiado desde que lo revisaste»). Así el agente solo confirma lo que el usuario vio. Si no hay ningún CV
    predeterminado, el confirmado pasa a serlo.
- `llm/prompts.py`: `SYSTEM_SCORE` pasa a `system_score(cv)`, construido al usarlo. `pipeline._puntuar` usa el CV
  predeterminado (hoy usa el maestro aunque el predeterminado sea otro). `llm/demo.py` reconoce la llamada de
  puntuar por una marca del texto, no comparando con la constante.
- Mismo cambio de «el maestro» a «el predeterminado» en `services/radar.py` (`_cv_de`: sin ningún CV, la búsqueda
  falla pidiendo el CV) y en `infra/gmail.py` (datos de contacto). `infra/pdf.render_cv` exige `cv`.
- `web/app.py` (arranque) y `cli.py`: `sincronizar_maestro(CV)` solo si `CV` no es `None`.
- `services/primeros_pasos.py`: el texto de «sin CV» también menciona el agente.

## M0.4 Servicios para el agente (`jobbot/services/agente.py`, nuevo)
Reutilizan lo que ya hay. El agente redacta y **jobbot valida** antes de guardar nada.
- `contexto_adaptacion(prefijo, cv_id=None, forzar=False)`:
  - Comprueba lo mismo que `preparar`: `_preparable`, `cvs.para_preparar`, `_comprobar_abierta` (D71) salvo con `forzar`.
  - Devuelve: datos de la oferta (id, empresa, puesto, url); el CV sin contacto (`cv_for_tailor`) y su idioma; la
    oferta envuelta con `envolver_no_confiable` (mismo texto que `pipeline._mensaje`, que se reutiliza); las reglas
    (`SYSTEM_CV`, `SYSTEM_CARTA`) y el formato que espera `guardar_adaptacion`.
- `guardar_adaptacion(prefijo, cv_id, perfil_cierre, competencias, adyacentes, carta, huecos=[], avisos=[])`:
  - Refactor de `pipeline.adaptar_cv` para separar la llamada al modelo de `_aplicar_adaptacion(cv, t, carpeta)`
    (`valid_skills`, `valid_adjacent`, `compose_perfil`, `render_cv`). Lo mismo con `escribir_carta` y
    `_guardar_carta(carpeta, texto)`. El pipeline y el agente usan ese mismo código.
  - Límites: carta con texto y como mucho 6000 caracteres; `huecos` y `avisos` hasta 20 de 300 caracteres. Reserva
    la oferta con `_reservar` (no se cruza con un «Preparar»).
  - Guarda con `log("pendiente", …)` con `cv_id` y un aviso «Redactado por tu agente»: la oferta sale en «Para enviar».
  - Devuelve la oferta y lo que se descartó (competencias que no están en el CV, cierre del perfil rechazado).
  - La carta no se puede comprobar hecho a hecho. Es el mismo caso que con el modelo propio: la revisa el usuario,
    y enviar nunca es del MCP (D73, D90).
- CV del agente (en `services/cvs.py`):
  - `texto_de_archivo(ruta)`: solo `.pdf`, `.docx`, `.txt` y `.md`, tamaño acotado y `cv_archivo.extraer_texto`
    (que ya limita a `MAX_TEXTO`).
  - `importar_del_agente(nombre, datos, texto_original, idioma)`: pasa `cv_import.normalizar(datos, texto_original)`
    (quita lo que no aparece en el texto) y `cvs.crear(…, origen="agente")` sin confirmar. Devuelve `cv_id`, avisos
    y `huella` del contenido. La columna `origen` no tiene CHECK: **no hace falta migración**.
  - `resumen_cv(cv_id)`: datos y huella, para que el agente se los enseñe al usuario antes de confirmar.

## M0.6 Varios procesos sobre la misma base (web, CLI y MCP)
Hoy un proceso que arranca da por muertas las tareas de los demás (`infra/tareas.cerrar_interrumpidas`), y la
reserva de una oferta en preparación (`pipeline._preparando`) solo vale dentro del proceso.
- **Instancia por proceso** (`infra/instancia.py`, nuevo):
  - Cada proceso crea un id aleatorio al arrancar y mantiene, mientras vive, un cerrojo exclusivo sobre
    `DATA_DIR/procesos/<id>.lock`. Reutiliza `_bloquear` de `llm/cola.py`, que pasa a `infra/cerrojo.py` y lo usan los
    dos.
  - `viva(id)`: intenta tomar ese cerrojo; si lo consigue, el proceso murió. Sin PID, así que no hay problema si el
    sistema reutiliza un PID, y sin dependencias nuevas.
  - Limpieza de los `.lock` de procesos muertos.
- **Migración v10** (paso nuevo al final de `db.MIGRACIONES`, con la copia previa de siempre; **toca el esquema**):
  - `ALTER TABLE tareas ADD COLUMN instancia TEXT`.
  - Tabla `reservas (huella TEXT PRIMARY KEY, instancia TEXT NOT NULL, desde TEXT NOT NULL)`.
  - Comentarios sin `;`.
- `infra/tareas.crear` guarda la instancia. `cerrar_interrumpidas()` solo cierra las tareas en curso cuya instancia
  no está viva (o es `NULL`, las de antes de v10).
- `pipeline._reservar` y `_preparando`/`preparando` pasan a la tabla `reservas`, dentro de una transacción:
  - Una reserva de una instancia muerta se puede tomar.
  - La liberación está en los mismos `finally` que hoy.
  - `guardar_adaptacion` del agente usa la misma reserva.
- El tope de 2 PDF a la vez sigue siendo por proceso (es para no agotar la memoria de cada proceso). Se apunta en D91.

## M0.7 Contrato de jobbot para el MCP
- `jobbot/services/agente.py` es la **fachada** que usará `jobbot-mcp`: el MCP no llama a otros módulos de jobbot.
  - Expone lo de M0.4 y lo que necesitan M1 y M2: listar y ver ofertas, búsquedas, empresas, rondas y tareas;
    ejecutar una búsqueda o Semilla; crear, editar y pausar búsquedas; vigilar una empresa o ronda y su filtro;
    descartar y recuperar; «Para enviar»; CV del agente y confirmarlo con huella.
  - Cada una delega en el servicio que ya existe, sin lógica nueva.
  - Resultados tipados con `TypedDict` (sin dependencias nuevas). Los tipos que ya describe `web/esquemas.py` no se
    importan de la web: se definen en la fachada, y la web puede reutilizarlos más adelante.
  - Validación de entrada en la fachada (longitudes, valores cerrados, prefijos de id). El MCP no tiene Pydantic de
    la API delante.
  - **Nada de enviar, marcar como enviada, borrar, Gmail ni Ajustes**: un test lo comprueba recorriendo todas las
    funciones públicas.
- `jobbot.__version__` desde los metadatos del paquete, y `agente.VERSION_CONTRATO` (entero), que sube con cada
  cambio incompatible. `jobbot-mcp` comprobará ese número al arrancar.
- `tests/test_contrato_agente.py`: firma de cada función pública (nombres y tipos de parámetros), claves de cada
  resultado y la lista cerrada de funciones. Si cambia sin subir `VERSION_CONTRATO`, el test falla en este CI.

## M0.8 Chromium para el PDF
- `infra/pdf.chromium_disponible() -> bool`: comprueba que el ejecutable de Chromium de Playwright existe, sin
  abrirlo.
- Comando nuevo `jobbot instalar`: ejecuta `python -m playwright install chromium` (`sys.executable` con
  `subprocess`, lista de argumentos fija), después de avisar de que descarga unos 150 MB. Lo lanza el usuario. El
  MCP no tendrá una herramienta para esto: le dirá al usuario que lo ejecute.
- `primeros_pasos`: paso nuevo «Navegador para el PDF», esencial, que dice cómo instalarlo.
- `render_cv`, `agente.contexto_adaptacion` y `guardar_adaptacion` fallan al principio con un mensaje claro
  («Falta Chromium: ejecuta `jobbot instalar`») si no está, antes de que el agente redacte nada.
- La web enseña el paso en Primeros pasos. Hay que traducirlo: `npm run i18n` y `messages.en.json`, igual que los
  demás pasos (`textos.ts`).

## M0.5 Documentación
- `docs/DECISIONES.md`, **D91**: rutas de usuario y `EN_REPO`; CV opcional y puntuar con el predeterminado;
  `pyproject.toml` como fuente única (cambia D85) y fuera `reportlab`; servicios del agente; confirmar con huella
  desde el MCP; nombre `jobbot` en PyPI; instancias por proceso, migración v10 y reservas en la base; la fachada
  `agente` como contrato versionado; `jobbot instalar` y el paso de Chromium.
- `docs/PLAN_WEB.md`: fila MCP con M0 hecho.
- `CLAUDE.md`: comandos de dependencias, `config` (rutas, `EN_REPO`), `services/agente.py`, `jobbot/plantilla/`,
  CV opcional. `README.md`: instalar con `pip install .` / `.[web]`.
- Pasar la skill `actualizar-docs`.

## Archivos críticos
- Nuevos: `pyproject.toml`, `jobbot/services/agente.py`, `jobbot/infra/instancia.py`, `jobbot/infra/cerrojo.py`,
  `tests/test_contrato_agente.py`.
- Movido: `plantilla/` → `jobbot/plantilla/`.
- Borrado: `requirements.in`.
- Modificados: `jobbot/config.py`, `domain/cv.py`, `llm/prompts.py`, `llm/demo.py`, `llm/cola.py`, `infra/db.py`
  (migración v10), `infra/tareas.py`, `infra/cvs.py`, `infra/pdf.py`, `infra/gmail.py`, `services/pipeline.py`,
  `services/radar.py`, `services/cvs.py`, `services/primeros_pasos.py`, `web/app.py`, `cli.py`,
  `frontend/src/app/primeros-pasos/textos.ts` y `src/locale/`, `Dockerfile`, `requirements*.txt`, docs.

**Antes de la migración v10:** comprobar que los tests no tocan la base real (`conftest._aislado`) y no ejecutarla
sobre ninguna base de este equipo salvo `data\prueba`.

## Verificación
1. `py -m pytest` y `npm test` en verde. Tests nuevos:
   - `carpeta_datos` en el repo, instalado en Windows y en Linux (función pura).
   - Importar `jobbot` con `CV_FILE` apuntando a un archivo inexistente, en un subproceso. Sin CV: `para_preparar`
     y el radar dan el error claro.
   - `guardar_adaptacion`: una competencia inventada («Kubernetes») no llega al PDF ni a la base y vuelve como
     descartada; un cierre con una tecnología inventada se rechaza; una carta demasiado larga da `ValueError`; la
     oferta queda `pendiente` y sale en `GET /api/ofertas?borrador=true`.
   - `contexto_adaptacion`: sin datos de contacto, y una oferta que intenta cerrar `<oferta_no_confiable>` no lo
     consigue.
   - CV del agente: un hecho que no está en el texto original se quita; confirmar con una huella vieja falla; no se
     puede tocar el maestro; `texto_de_archivo` rechaza otras extensiones y archivos grandes.
   - `system_score` usa el CV predeterminado.
   - Varios procesos:
     - Una tarea creada en un subproceso que sigue vivo no se cierra al «arrancar» otro proceso.
     - La de un subproceso que ya terminó sí se cierra.
     - Una oferta reservada por otro proceso vivo no se puede preparar.
     - Si ese proceso murió, sí se puede.
   - Migración v10: se aplica sobre una base v9 de prueba, conserva las tareas y crea `reservas`.
   - Contrato: la lista cerrada de funciones de `agente`, sus firmas y claves; ninguna envía, borra ni toca Gmail o
     Ajustes.
   - Chromium: sin el ejecutable, `contexto_adaptacion` falla con el mensaje y Primeros pasos lo marca pendiente
     (simulado, sin desinstalar nada).
2. Paquete, a mano y en el scratchpad:
   - `py -m pip wheel . --no-deps -w <scratch>` y revisar que el wheel lleva `plantilla`, `datos_demo` y nada de
     `data/`, `.env`, `cv_base.json` ni PDF.
   - En un venv del scratchpad, instalar el wheel sin `[web]`: `jobbot --help` y `jobbot list` con `JOBBOT_DATA` en
     el scratchpad. No se crea nada en `%LOCALAPPDATA%\jobbot`, que se reserva para el uso real.
   - Con `[web]`, `jobbot web` arranca.
3. Con la base de prueba: arrancar la web y lanzar a la vez `jobbot list` desde la CLI. La tarea en curso de la web
   no se marca como interrumpida. Así se comprueba la migración v10 sobre `data\prueba` (con su copia en `copias/`).
4. Desde el repo, la web con la base de prueba (`JOBBOT_DATA=E:\jobbot\data\prueba`, `CV_FILE=…\cv_demo.json`)
   funciona igual que antes.
5. `docker build` y la demo arrancan con `plantilla` dentro del paquete.
6. Skills `revision-seguridad` (con pruebas ejecutadas) y `revision-coderabbit` antes de proponer el commit.

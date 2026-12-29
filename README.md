# jobbot: candidaturas semiautomáticas

[![Tests](https://github.com/fabiodimoniebenito/jobbot-AI/actions/workflows/tests.yml/badge.svg)](https://github.com/fabiodimoniebenito/jobbot-AI/actions/workflows/tests.yml)

## Demo

**Pruébala: https://jobbot-demo.web.app**

[![jobbot: lista de ofertas con su encaje y la ficha de una oferta](docs/demo.png)](https://jobbot-demo.web.app)

La demo usa **ofertas y un CV inventados** y no necesita cuenta ni clave. Puedes filtrar la lista, ver las ofertas en
el mapa, **analizar** una oferta y **preparar** su CV en PDF y su carta, o descartarla. Las respuestas salen de reglas
fijas en lugar de un modelo de IA (no cuesta nada a nadie), no se envía nada y los cambios se borran al cabo de un
rato. Si nadie la ha abierto en un tiempo, la primera carga tarda unos segundos: el servidor se enciende al recibir la
visita. La página **Cómo se usa** (el icono **?** de la cabecera) explica el recorrido de una oferta paso a paso.

Cómo está hecha: FastAPI y Angular en un contenedor Docker, desplegado en Google Cloud Run; los tests se pasan en
GitHub Actions en cada cambio.

> **In English.** jobbot is a semi-automatic job application assistant: it gathers job offers (Gmail alerts, Adzuna,
> Jooble, company career pages), scores how well each one fits your CV, filters out senior roles, and prepares a
> tailored CV (PDF) and cover letter **using only facts from your CV**, for you to review before anything is sent.
> Python (FastAPI, SQLite, Playwright) and Angular, with Claude or a local Ollama model. The demo above runs with
> made-up offers and a made-up CV, and replaces the AI model with fixed rules, so it is free to try.

Guía paso a paso y comandos: [`docs/MANUAL.md`](docs/MANUAL.md). Decisiones de diseño y su porqué: [`DECISIONES.md`](docs/DECISIONES.md). Plan de la web: [`docs/PLAN_WEB.md`](docs/PLAN_WEB.md) ; para la lista y el mapa, [`docs/PLAN-LISTA-RADAR.md`](docs/PLAN-LISTA-RADAR.md), y para Ajustes, Gmail e inglés, [`docs/PLAN-W4.md`](docs/PLAN-W4.md).

Lee alertas de empleo de Gmail, puntúa cada oferta, descarta las que no encajan por nivel, prepara un CV (PDF) y
una carta adaptados **sin inventar nada**, y te deja revisarlo todo antes de enviar.
**Nunca envía nada sin que pulses `s` y escribas "si" en `review`.**

![Flujo de datos de jobbot: fuentes, filtro y puntuación, base, interfaz, preparar, revisión y envío](docs/flujo.svg)

Detalle del camino de Gmail y `add` (los pasos con modelo):

```
Gmail (etiqueta "ofertas")        scan / add (URL, .txt o texto)
        │                                   │
        └───────────────┬───────────────────┘
                        ▼
     Modelo de puntuación (SCORE_MODEL) extrae y puntúa cada oferta
                        ▼
     Filtro duro en Python (senior/lead, 3+ años) ──► puntuación ≥ MIN_SCORE
                        │                                   │
                        ▼                                   ▼
     data/ofertas.html (enlace + CV + carta)    Modelo de redacción (CLAUDE_MODEL) escribe la carta
                                                  + orden de competencias y cierre del perfil
                                                            │      (el resto del CV sale del PDF maestro)
                                                            ▼
                                       data/salidas/<fecha>_<empresa>_<puesto>/
                                           CV_<Nombre>.pdf       (plantilla = CV maestro)
                                           carta.txt             (editable)
                                                            ▼
                                       review: editar / enviar / descartar / enviada a mano

   Proveedor de modelos: Anthropic u Ollama (LLM_PROVIDER)
   CV: sync-cv vuelca el PDF maestro en cv_base.json
```

## Instalación (Windows)
1. Python 3.13 o superior. En Windows se usa el lanzador `py` (o `python` si está en el PATH).
2. `py -m pip install -r requirements.txt`
3. Copia `.env.example` a `.env` y rellénalo (o, con la web, ponlo en **Herramientas > Ajustes**, que manda sobre
   `.env` y guarda las claves cifradas):
   - `ANTHROPIC_API_KEY`: clave de console.anthropic.com.
   - `GMAIL_USER` y `GMAIL_APP_PASSWORD`: activa la verificación en 2 pasos de Google y crea una "contraseña de
     aplicación" (myaccount.google.com/apppasswords). IMAP debe estar activado en Gmail.
   - `ALERT_LABEL` (por defecto `ofertas`), `MIN_SCORE` (puntuación mínima), `CLAUDE_MODEL` y `SCORE_MODEL`.
4. En Gmail crea la etiqueta `ofertas` y un filtro que etiquete ahí las alertas (LinkedIn, InfoJobs, Indeed…):
   Filtrar mensajes como estos → aplicar etiqueta `ofertas`.
5. Copia `cv_base.example.json` a `cv_base.json` y rellénalo con tus datos reales: es la única fuente de datos del
   CV. `cv_base.json` está en `.gitignore` y no debe subirse.

6. **Web (opcional):** instala Node.js 20 o superior y compila la interfaz una vez (y tras cada cambio en `frontend/`):
   `cd frontend`, `npm install` y `npm run build`. Deja el resultado en `jobbot/web/static/`, que sirve `py jobbot.py web`.

### Como paquete (sin el repositorio, D91)
`py -m pip install .` instala el comando `jobbot` (con la web: `py -m pip install ".[web]"`, tras compilar la
interfaz). Después, `jobbot instalar` descarga el Chromium del PDF (unos 150 MB). Instalado, jobbot guarda sus datos en
`%LOCALAPPDATA%\jobbot` (Windows) o `~/.local/share/jobbot`, o donde diga `JOBBOT_DATA`; el `.env` es opcional y se
busca en esa carpeta, y no hace falta `cv_base.json`: el CV se da de alta en la web (Mis CVs) o desde tu agente. Desde
el repositorio todo sigue como arriba (`data/`, `.env`, `cv_base.json`).

## Uso

| Comando | Qué hace |
|---|---|
| `py jobbot.py scan` | Procesa los correos **sin leer** de la etiqueta: puntúa y clasifica. Las que encajan quedan **aptas** (sin carta todavía). |
| `py jobbot.py preparar <id> [<id>…]` / `--todas` | Genera CV (PDF) y carta de las ofertas aptas que elijas. Antes mira si la oferta sigue publicada y salta las cerradas (`--forzar` para prepararlas igual). |
| `py jobbot.py scan --todos` | Procesa también los ya leídos. Las ofertas ya vistas se saltan. |
| `py jobbot.py add "<url \| .txt \| texto>"` | Procesa una oferta suelta y, si encaja, prepara CV y carta. Con el texto completo la carta sale mejor. |
| `py jobbot.py completar <id> "<url \| .txt \| texto>"` | Para una oferta en "falta descripción": la vuelve a puntuar con la descripción completa y, si pasa, prepara CV y carta. `<id>`: los 8 caracteres que enseñan `list` y `ofertas.html`. |
| `py jobbot.py review` | Revisa borradores: `[e]` editar carta, `[s]` enviar, `[n]` descartar, `[m]` enviada a mano, Enter para luego. |
| `py jobbot.py list` | Pendientes y ruta de `ofertas.html`. |
| `py jobbot.py radar --nueva "Java Madrid" --palabras "java junior" --lugar Madrid --radio 30` | Crea una búsqueda del radar (`--fuentes adzuna jooble`, `--pais es/ie/ch…`, `--remoto`). |
| `py jobbot.py radar --empresa https://jobs.lever.co/empresa` | Vigila la página de empleo de una empresa (Greenhouse, Lever, Ashby, Personio o Teamtailor); sus ofertas entran si cumplen alguna búsqueda activa o su propio filtro (en Empresas). |
| `py jobbot.py radar` | Ejecuta las búsquedas activas: trae ofertas con ubicación y las puntúa sin modelo (encaje rápido). `--lista` las enseña; `--ubicar` sitúa en el mapa las de otras fuentes. |
| `py jobbot.py cvs` / `cvs borrar <id>` | Lista los CVs guardados o borra uno (pregunta antes). No borra el maestro ni uno que ya se use en una oferta o búsqueda. |
| `py jobbot.py web` | Arranca la web en http://127.0.0.1:8000: lista y mapa de ofertas, ficha de cada una, Para enviar (las que tienen el CV preparado), Semilla (empresas que acaban de cerrar una ronda Pre-Seed o Seed, de Tech.eu Funding Explorer, con su página de empleo para vigilarla), Mis CVs y Herramientas (Primeros pasos, búsquedas, empresas, Gmail, Ajustes), en español o en inglés. La API está en `/api` y su documentación en `/docs`. |
| `py jobbot.py migrar [--forzar]` | Una sola vez: pasa los JSON antiguos a `data/jobbot.db` (ver abajo). |

`scan` marca un correo como leído **solo si se procesó bien**; si falla, se reintenta en el siguiente `scan`.

## Cómo decide

0. **Tarjetas** (alertas de LinkedIn): Python corta el correo en una "tarjeta" por oferta (`extract_job_cards`: el texto
   desde el primer enlace de una oferta hasta el de la siguiente) y le pasa al modelo **una tarjeta por llamada**. Las
   ofertas ya vistas (por número de LinkedIn) se saltan antes de llamar al modelo. Correos sin enlaces de LinkedIn
   (InfoJobs, Indeed…) y `add` se puntúan con el texto entero, como antes.
1. **Extracción y puntuación** (`SCORE_MODEL`, por defecto Haiku, barato). Devuelve por oferta: empresa, puesto,
   ubicación, enlace, `seniority`, `anios_requeridos`, puntuación 0-100 y motivo. Pesos: nivel 45 %, stack 25 %,
   ubicación/remoto 15 %, idioma 15 %.
2. **Filtro duro en Python** (`hard_reject` en `jobbot/domain/filters.py`): se descarta si el título contiene
   senior/lead/principal/staff, o si `anios_requeridos` > `MAX_YEARS` (2, es decir 3+ años). 1-2 años no descarta. La
   `seniority` que devuelve el modelo no descarta (se equivocaba; D70).
3. **Stack flexible**: una tecnología distinta pero afín solo penaliza un poco. Solo un stack totalmente ajeno
   (SAP, iOS nativo…) puntúa bajo. Se aceptan ofertas de la UE y remotas.
4. **Umbral**: puntuación < `MIN_SCORE` → descartada (pero queda registrada con su enlace y motivo), **solo si el
   modelo leyó la oferta completa**. Si solo vio el título (alertas de LinkedIn truncadas), la nota es orientativa y la
   oferta queda en "falta descripción" (D70).
4b. **¿Hay descripción?** (`nivel_info`): si el texto disponible de la oferta (su web, o el texto pegado con `add`) tiene
   menos de `INFO_MIN_PALABRAS` (120) palabras, la información es **baja**: la oferta queda en "falta descripción" y
   **no se gasta el modelo de redacción** en una carta genérica. Pega la descripción con `completar`.
4c. **Prefiltro sin modelo**: antes de puntuar, los títulos de puestos ajenos (camarero, dependienta, cajero…) se
   descartan en Python (`titulo_excluido`, lista en `EXCLUIR_TITULOS`, sustituible desde Ajustes o `.env`).
4d. **Bajo demanda**: `scan` deja las que pasan todo en estado **apta**; la carta se hace con `preparar`. Así el modelo
   caro solo trabaja en las ofertas que eliges (ver `DECISIONES.md`, D14 y D15).
5. **Adaptación** (con `preparar`, `add` o `completar`), en dos llamadas (D68). Las dos reciben la descripción recortada
   a `MAX_DESC_CARTA` (3.500) caracteres. La del CV (`SCORE_MODEL`, rápida) propone la última frase del perfil (el resto
   es fijo, del CV maestro) y elige hasta 8 competencias del CV para ponerlas primero (y hasta 4 adyacentes); la de la
   carta (`CLAUDE_MODEL`, por defecto Sonnet con Anthropic) la redacta (130-170 palabras, trato neutro en español: "la
   empresa/el equipo", sin "ustedes/vosotros"). La frase del perfil se valida en Python y, si no cumple, se usa la del
   maestro.

### Sin mentir
- El modelo solo puede usar hechos de `cv_base.json`. Lo que falta va a `huecos`, nunca a la carta.
- `valid_skills()` rechaza cualquier competencia destacada que no exista literalmente en el CV.
- `competencias_adyacentes` en `cv_base.json`: tecnologías afines que **sí** conoces a nivel básico. Pon el nivel
  (`"básico"`, `"en aprendizaje"`) solo en las que sean ciertas; las que estén en `"VERIFICAR"` se ignoran por
  completo. Salen en el PDF como "Conocimientos básicos / en aprendizaje", nunca como experiencia.
- Los logros con `COMPLETAR` o `VERIFICAR` se omiten del CV.

### Enlaces y empresas de LinkedIn
El enlace de cada oferta es el de su tarjeta, nunca el que devuelve el modelo. Si la empresa que devuelve el modelo no
aparece en la tarjeta (`empresa_en_texto`), la oferta lleva un aviso para que la compruebes en `review`. Las ofertas ya
vistas se reconocen por su número de oferta de LinkedIn.

## Dónde queda cada cosa

| Archivo | Contenido |
|---|---|
| `data/jobbot.db` | Base SQLite: todas las ofertas (con su borrador y la adaptación del CV) y las huellas de las ya vistas. |
| `data/ofertas.html` | **Todas** las ofertas vistas: puntuación, estado, enlace, motivo. Incluye descartadas. Para las que tienen borrador, enlaces al CV y la carta y desplegables para leerlos ahí mismo. Se regenera sola (y con `list`). |
| `data/salidas/<fecha>_<empresa>_<puesto>/` | `CV_<Nombre>.pdf` y `carta.txt`. Retoca `carta.txt`: `review` lee siempre ese archivo. |
| `data/registro.csv` | Historial: fecha, empresa, puesto, puntuación, enlace, estado. |
| `cv_base.json` | Perfil y CV maestro. |

Todos los archivos generados están en `.gitignore`.

## Límites conocidos
- LinkedIn bloquea la lectura de sus páginas y sus alertas llegan truncadas: casi todas sus ofertas quedan en
  "falta descripción" y su puntuación sale solo del título. Para las que te interesen, copia la descripción en un `.txt`
  y usa `completar <id> oferta.txt`.
- Solo se envía por email si la oferta trae email de contacto; con LinkedIn casi nunca. Entonces aplicas tú con el
  enlace y el PDF, y pulsas `[m]`.
- Revisa SIEMPRE la carta antes de enviar.
- Automatizar el envío en LinkedIn o InfoJobs va contra sus normas; por eso no se hace.

La lista de fallos conocidos y propuestas está en [`docs/FALLOS_Y_MEJORAS.md`](docs/FALLOS_Y_MEJORAS.md).

## Paso a SQLite (`migrar`)
Hasta dic-2026 los datos vivían en `ofertas.json`, `pendientes.json` y `vistas.json`. Ahora están en `data/jobbot.db`.
Cada oferta se guarda en su propia transacción, así que `scan` y `review` a la vez ya no se pisan (el segundo espera).
- Si tienes datos antiguos, `scan`, `add`, `review` y `list` se niegan a arrancar hasta que ejecutes `py jobbot.py migrar`.
- `migrar` copia antes los JSON y `registro.csv` a `data/copia_json_<fecha>/`, **solo lee** los JSON (no los borra ni
  los cambia) y muestra cuántas ofertas, borradores y huellas había en los JSON y cuántas hay en la base.
- Si la base ya tiene datos no hace nada; `--forzar` la copia, la vacía y vuelve a migrar desde los JSON.
- Si algo no cuadra: borra `data/jobbot.db` (y `-wal`/`-shm`) y todo queda como antes.
- Cuando lo compruebes, puedes borrar los JSON: jobbot ya no los lee ni los escribe.

## Licencia
MIT. Ver [`LICENSE`](LICENSE). Los datos personales (`cv_base.json`, `.env`, `data/`…) no forman parte
del repositorio y están en `.gitignore`.

## Automatizar el `scan`
Programador de tareas de Windows: tarea diaria que ejecute `py jobbot.py scan` en esta carpeta. Luego solo haces
`review` cuando quieras.

## CV maestro y formato
El **PDF maestro** (`cv_maestro.pdf` en la raíz, u otra ruta en `MASTER_CV`) manda. `py jobbot.py sync-cv` muestra
qué cambiaría en `cv_base.json`; con `--aplicar` lo escribe (antes copia `cv_base.json.bak`). Los logros de
`cv_base.json` que el PDF ya no tiene pasan a `logros_extra`: no salen en el CV, pero la carta puede usarlos.
El PDF se genera desde `jobbot/plantilla/cv.html.j2` + `jobbot/plantilla/cv.css` (Jinja2 + Playwright/Chromium). Por oferta solo varía:
1. el **orden de las competencias** dentro de cada línea, y
2. la **última frase del perfil** (`perfil_cierre`): una frase en español, sin nombrar empresa ni tecnologías ajenas al
   CV. Si no cumple, se usa la del maestro. El resto del perfil (`perfil_cuerpo`) es fijo.
Primera vez: `py -m pip install -r requirements.txt` y `py -m playwright install chromium`.

## Ollama (modelo local)
`ollama pull qwen2.5:14b` y `ollama pull qwen2.5:7b`; en `.env`: `LLM_PROVIDER=ollama` (y, si quieres otros modelos,
`SCORE_MODEL`/`CLAUDE_MODEL` con su nombre en Ollama). `OLLAMA_URL`, `OLLAMA_NUM_CTX` y `OLLAMA_KEEP_ALIVE` (cuánto
sigue el modelo en memoria, 30 min por defecto) son opcionales. Las llamadas a Ollama van de una en una, también entre la
web y la CLI (D66). Preparar adapta el CV con el modelo de puntuación y luego escribe la carta con el de redacción: en la
web, el CV se ve en cuanto está (D68).

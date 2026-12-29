# Manual de usuario de jobbot

Guía práctica para instalar, configurar y usar jobbot día a día. Para el detalle técnico, ver `README.md` (en la raíz del proyecto).

## 1. Qué hace (en una frase)
Lee tus alertas de empleo de Gmail, puntúa cada oferta, descarta las que no encajan, prepara un **CV en PDF** y una
**carta** para las buenas, y te las deja revisar. **Nunca envía nada sin que tú lo confirmes** en `review`.

Flujo diario típico:

```
scan  →  (abrir data/ofertas.html y revisar)  →  review  →  enviar / aplicar a mano
```

## 2. Instalación (una sola vez)
Todos los comandos se ejecutan en PowerShell, dentro de la carpeta del proyecto. Se usa `py` (no `python`).

| Paso | Comando / acción | Para qué |
|---|---|---|
| 1 | `py -m pip install -r requirements.txt` | Instala las librerías del programa. |
| 2 | `py -m playwright install chromium` | Descarga el navegador que convierte la plantilla del CV a PDF. |
| 3 | Copiar `.env.example` a `.env` y rellenarlo, o ponerlo en la web (Herramientas > Ajustes) | Claves y ajustes (ver sección 3). |
| 4 | Copiar `cv_base.example.json` a `cv_base.json` | Datos del CV (se rellena en el paso 5 de la sección 4). |
| 5 | En Gmail, crear la etiqueta `ofertas` y un filtro que etiquete ahí tus alertas | Es de donde lee `scan`. |
| 6 (opcional) | `py -m pip install -r requirements-dev.txt` | Solo si vas a ejecutar los tests. |

## 3. Configuración (Ajustes o `.env`)
Hay dos sitios, y si una opción está en los dos **manda Ajustes**:
- **Ajustes de la web** (`py jobbot.py web` → Herramientas > Ajustes): todo lo de la tabla salvo `MASTER_CV` y
  `OLLAMA_NUM_CTX`. Las claves y contraseñas se guardan cifradas en `data/jobbot.db` y no vuelven a mostrarse (solo sus
  4 últimas letras). Cada valor dice de dónde sale (Ajustes, `.env` o por defecto); "Quitar" o "Restablecer" vuelve al
  del `.env`. Los botones "Probar" comprueban la clave del modelo (sin gastar), la de Adzuna y las de Jooble (una
  búsqueda de su cupo diario). Vale también para la línea de comandos.
- **`.env`**: no compartas nunca este archivo (lleva tus claves). La clave con la que se cifran las de Ajustes es
  `JOBBOT_SECRET` o, si no la pones, `data/clave_ajustes`: si la borras o la cambias, vuelve a escribir las claves en
  Ajustes.
- **Qué protege ese cifrado (y qué no):** si se filtra **solo** la base (`data/jobbot.db` o una copia de
  `data/copias/`), las claves no se pueden leer. Si se filtra la carpeta `data/` **entera**, sí, porque
  `data/clave_ajustes` está dentro. Para que una copia de `data/` no baste, pon `JOBBOT_SECRET` en el `.env` (o en las
  variables del sistema) y guárdalo fuera de esa carpeta. `JOBBOT_SECRET` tiene que ser una cadena larga y aleatoria,
  no una contraseña que recuerdes: se usa tal cual, sin el proceso lento que protege a las contraseñas de los ataques
  de fuerza bruta. Para generar una: `py -c "import secrets; print(secrets.token_urlsafe(32))"`. En Windows, quien
  pueda entrar en tu usuario puede leer `data/` igualmente: el cifrado no sustituye a proteger la cuenta.

| Variable | Qué es |
|---|---|
| `GMAIL_USER` | Tu dirección de Gmail. |
| `GMAIL_APP_PASSWORD` | Contraseña de aplicación de Google (16 letras; requiere verificación en 2 pasos; IMAP activado en Gmail). No es tu contraseña normal. |
| `ALERT_LABEL` | Etiqueta de Gmail con las alertas (por defecto `ofertas`). |
| `MIN_SCORE` | Puntuación mínima (0-100) para preparar borrador. Por defecto 65. |
| `LLM_PROVIDER` | `anthropic` (por defecto, de pago) u `ollama` (local, gratis). |
| `ANTHROPIC_API_KEY` | Clave de Anthropic (solo si usas `anthropic`). |
| `SCORE_MODEL` / `CLAUDE_MODEL` | Modelo que puntúa ofertas / modelo que redacta la carta. Con Ollama son nombres de modelo de Ollama. |
| `OLLAMA_URL`, `OLLAMA_NUM_CTX` | Opcionales: dirección de Ollama (por defecto `http://localhost:11434`) y contexto (6144). |
| `MASTER_CV` | Opcional: ruta del PDF del CV maestro. |
| `SEMILLA_PAISES` | Países de la página Semilla, en inglés y separados por comas, como los escribe Tech.eu (`Spain, Portugal, UK`). Por defecto `Spain`. |

### Usar Ollama en lugar de Anthropic
1. Instala Ollama y descarga un modelo: `ollama pull qwen2.5:7b` (ligero) y, si tu equipo aguanta, `ollama pull qwen2.5:14b`
   (mejor redacción).
2. En Ajustes (Modelo > Proveedor: Ollama) o en `.env`: `LLM_PROVIDER=ollama` y, si quieres, `SCORE_MODEL=qwen2.5:7b` y `CLAUDE_MODEL=qwen2.5:14b`.
3. Para probar solo una vez, sin tocar `.env`:
   ```powershell
   $env:LLM_PROVIDER="ollama"; $env:SCORE_MODEL="qwen2.5:7b"; $env:CLAUDE_MODEL="qwen2.5:7b"; py jobbot.py scan
   ```
   Solo funciona si el proveedor y los modelos **no** están puestos en Ajustes (allí mandan sobre el entorno): si lo
   están, cámbialos en Ajustes antes del `scan`.
   Los modelos pequeños redactan peor y se equivocan más en los años de experiencia: revisa siempre la carta.
4. Ollama hace **una cosa a la vez** (D66): si "Preparar" coincide con un `scan` o con "Leer alertas", espera a que acabe
   la oferta que se está puntuando (la ficha lo dice: "Esperando turno…") y luego sigue. Sin GPU, el modelo de 14B tarda
   minutos en una carta; con `qwen2.5:7b` como modelo de redacción tarda menos y la carta sale algo más sencilla.
5. "Preparar" va en dos pasos (D68): primero el CV, con el modelo de puntuación (rápido), y en cuanto está ya puedes
   verlo en la ficha; después la carta, con el de redacción ("Escribiendo la carta…"). Igual en la Adaptación rápida.
   Ollama deja el modelo en memoria 30 minutos tras usarlo (`OLLAMA_KEEP_ALIVE`): la segunda oferta va más rápida que
   la primera. Si te falta RAM para otras cosas, bájalo en `.env` (p. ej. `OLLAMA_KEEP_ALIVE=5m`; `0` lo libera al momento).

## 4. Preparar tu CV (una vez, y cada vez que cambie)
jobbot usa tu **PDF maestro** como fuente de verdad: lo que ves en el PDF es lo que sale en cada CV generado.

1. Mantén el PDF maestro en la raíz del proyecto: `cv_maestro.pdf` (o apunta a otro con `MASTER_CV`).
2. Ejecuta `py jobbot.py sync-cv` para ver qué cambiaría en `cv_base.json` (no escribe nada).
3. Si te cuadra, ejecuta `py jobbot.py sync-cv --aplicar`. Guarda antes una copia en `cv_base.json.bak`.
4. Para cambiar el CV en el futuro: edita el PDF maestro y repite los pasos 2 y 3. **No edites a mano el texto del CV
   en `cv_base.json`**: se sobrescribiría en la siguiente sincronización.
5. **Competencias adyacentes** (tecnologías que conoces a nivel básico, por ejemplo Python): se confirman a mano en
   `cv_base.json`, bloque `competencias_adyacentes`. Cambia `"nivel": "VERIFICAR"` por tu nivel real
   (`"básico"`, `"en aprendizaje"`). Las que sigan en `VERIFICAR` se ignoran. Confirma solo las que sean ciertas.

El PDF maestro debe conservar las secciones `PERFIL`, `EDUCACIÓN`, `EXPERIENCIA LABORAL`, `COMPETENCIAS TÉCNICAS`,
`IDIOMAS` e `INFORMACIÓN ADICIONAL`, y cada línea de competencias su etiqueta (`Backend:`, `Bases de datos:`, `Testing:`,
`DevOps y herramientas:`, `Frontend:`).

**Qué cambia el programa en cada CV:** solo (1) el orden de las competencias dentro de cada línea y (2) la última frase
del perfil. Todo lo demás es idéntico al maestro. Si la frase propuesta no cumple las reglas (larga, con empresa o
tecnologías que no tienes), se usa la del maestro.

## 5. Comandos

| Comando | Qué hace | Cuándo usarlo |
|---|---|---|
| `py jobbot.py scan` | Lee los correos **sin leer** de la etiqueta y puntúa las ofertas. Las que encajan quedan **aptas** (todavía sin carta). Marca el correo como leído solo si se procesó bien. | Cada día, o automatizado. |
| `py jobbot.py radar --nueva "Java Madrid" --palabras "java junior" --lugar Madrid --radio 30` | Crea una búsqueda del radar. Necesita tu clave gratuita de Adzuna en `.env` (`ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, de developer.adzuna.com) o, con `--fuentes jooble`, la de Jooble de ese país (`JOOBLE_CLAVES=es:clave`, de es.jooble.org/api/about; 100 búsquedas al día). | Una vez por cada búsqueda que quieras vigilar. |
| `py jobbot.py radar --empresa https://jobs.lever.co/empresa` | Vigila la página de empleo de una empresa (Greenhouse, Lever, Ashby, Personio o Teamtailor, también con su propio dominio, como `careers.empresa.com`; sin clave). De lo que publica, entran las ofertas que cumplen alguna búsqueda activa, o las de su propio filtro si se lo pones en Herramientas › Empresas › «Filtro» (sin palabras, todas). | Una vez por empresa. |
| `py jobbot.py radar` | Trae ofertas nuevas de tus búsquedas y les da una puntuación rápida, sin gastar modelo. Quedan como **nuevas**. | Cuando quieras ver ofertas frescas. |
| `py jobbot.py preparar <id>` | Genera el CV (PDF) y la carta de una oferta apta. Puedes poner varios ids, o `--todas`. Antes abre la página de la oferta: si dice que ya no está disponible (o ya no existe), la salta sin gastar el modelo; `--forzar` la prepara igual. En la web, la ficha lo avisa con «Descartarla» o «Preparar igualmente». Jooble no deja comprobarlo y LinkedIn a veces tampoco: entonces se prepara con un aviso. | Cuando decides a qué ofertas aplicar. |
| `py jobbot.py scan --todos` | Igual, pero incluye correos ya leídos. Las ofertas ya vistas se saltan. | Primera vez, o si quieres reprocesar. |
| Web: Semilla | Empresas que acaban de cerrar una ronda **Pre-Seed o Seed** (datos de Tech.eu Funding Explorer, gratis y sin clave): fecha, importe, inversores, sector y ciudad. «Actualizar» trae las rondas nuevas de los países de `SEMILLA_PAISES` (la primera vez, el último año). «Buscar su página de empleo» lee la web de la empresa; si usa Greenhouse, Lever, Ashby, Personio o Teamtailor, «Vigilar todas sus ofertas» la pasa a Empresas con su propio filtro (sin depender de tus búsquedas) y «Elegir cuáles» lo acota por palabras, país o remoto. En Empresas, «Filtro» lo cambia o lo quita (entonces vuelve a filtrarse con tus búsquedas activas). Muchas empresas tan jóvenes aún no tienen página de empleo, o usan otra plataforma (p. ej. Factorial o Workable): entonces dice «No encontré su página de empleo» y enlaza su web. | Para descubrir empresas que van a contratar antes de que publiquen en los portales. |
| Web: Herramientas > Gmail | Lo mismo que `scan` (con la casilla de los ya leídos), con progreso por correo y el resumen de ofertas nuevas y aptas. "Probar conexión" comprueba la cuenta y la etiqueta sin leer ni marcar nada. | Para no usar la consola. |
| `py jobbot.py add "<url>"` | Procesa una oferta desde una web. LinkedIn suele bloquear la lectura. | Ofertas de webs que sí se dejan leer. |
| `py jobbot.py add ruta\oferta.txt` | Procesa una oferta desde un archivo de texto. | Cuando copias la descripción completa (mejor resultado). |
| `py jobbot.py add "texto de la oferta"` | Procesa el texto pegado entre comillas. | Ofertas sueltas rápidas. |
| `py jobbot.py completar <id> ruta\oferta.txt` | Para una oferta que quedó en "falta descripción": la vuelve a puntuar con la descripción completa y, si pasa, prepara CV y carta. Si no pasa, ya no se descarta (la elegiste tú): queda "apta" con un aviso y decides si prepararla (D69). El `<id>` son los 8 caracteres que salen en `list` y en `ofertas.html`. | Ofertas de LinkedIn que te interesen. |
| `py jobbot.py cvs` / `cvs borrar <id>` | Lista los CVs guardados o borra uno (pregunta antes). No borra el maestro ni uno que se use en una oferta o búsqueda. | Para quitar un CV que dio de alta tu agente. |
| `py jobbot.py web` | Abre la web en http://127.0.0.1:8000: la **lista de ofertas** (filtros por ciudad, país, remoto, híbrido, nivel de encaje y texto; ordenada por encaje o por fecha), el **mapa** con los mismos filtros (las ofertas de una misma ciudad comparten punto: al pulsar su grupo salen en una lista), la **ficha** de cada oferta (Analizar, Preparar, pegar la descripción, editar la carta, ver el CV, enviar con confirmación, recuperar una descartada), **Para enviar** (todas las que tienen el CV preparado y siguen sin enviar, sin filtros: ahí no se pierde ninguna) y **Herramientas** (Primeros pasos, que dice qué falta por configurar; Búsquedas, Empresas, Gmail, Ajustes y Adaptación rápida). En español o en inglés: el botón ES/EN de la cabecera cambia el idioma (la carta y el CV salen en el idioma de tu CV). Antes, compila la interfaz una vez: `cd frontend`, `npm install`, `npm run build`. | Para usar jobbot sin la consola. |
| `py jobbot.py list` | Muestra los borradores pendientes y las rutas de registro y de `ofertas.html`. | Ver qué tienes pendiente. |
| `py jobbot.py migrar` | Pasa tus datos antiguos (`ofertas.json`, `pendientes.json`, `vistas.json`) a `data/jobbot.db`. Hace antes una copia y no borra los JSON. | **Una vez**, al actualizar a la versión con SQLite. |
| `py jobbot.py review` | **Interactivo.** Te enseña cada borrador y tú decides (ver sección 6). Es el único comando que puede enviar correos. | Cuando quieras aplicar. |
| `py jobbot.py sync-cv` | Muestra qué cambiaría en `cv_base.json` al leer el PDF maestro. No escribe. | Tras editar el PDF maestro. |
| `py jobbot.py sync-cv --aplicar` | Escribe `cv_base.json` desde el PDF maestro (copia antes `cv_base.json.bak`). | Tras revisar el diff. |
| `py jobbot.py --help` | Lista los comandos. | Ayuda. |
| `py -m jobbot <comando>` | Equivale a `py jobbot.py <comando>`. | Alternativa. |
| `py -m pytest` | Ejecuta los tests (sin red ni API; usan datos ficticios). La prueba de la web usa la interfaz compilada (`npm run build`). | Tras tocar el código. |

`scan` y `add` llaman al modelo: con Anthropic cuestan dinero, con Ollama no. `scan` además marca correos como leídos.

## 6. Revisar y enviar (`review`)
`review` recorre los borradores uno a uno y muestra puesto, empresa, puntuación, motivo, enlace, contacto, los
**huecos** (lo que la oferta pide y tú no tienes), los **avisos** y la carta. Opciones:

| Tecla | Acción |
|---|---|
| `e` | Edita la carta: abre `carta.txt` en el Bloc de notas; guarda, vuelve y pulsa Enter para recargarla. |
| `s` | Enviar por email (solo si la oferta trae email de contacto). Pide escribir `si` para confirmar. |
| `n` | Descartar el borrador (queda registrado). |
| `m` | Márcalo como "enviada a mano" (cuando aplicas tú desde LinkedIn u otra web). |
| Enter | Dejarlo para más tarde. |

Lo que ves es lo que se envía: `review` siempre relee `carta.txt`. Revisa la carta antes de enviar.

## 7. Dónde queda cada cosa
Todo lo generado está en `data/` (ignorado por git):

| Archivo | Contenido |
|---|---|
| `data/ofertas.html` | **Todas** las ofertas vistas, con puntuación, estado, enlace y motivo. Ábrelo en el navegador. En las que tienen borrador verás también "CV (PDF)" y "Carta (.txt)", y los desplegables "Ver carta de presentación" y "Ver CV adaptado" para leerlos sin salir de la página. Si editas `carta.txt`, ejecuta `py jobbot.py list` para refrescarla. |
| `data/salidas/<fecha>_<empresa>_<puesto>/` | `CV_<Nombre>.pdf` y `carta.txt` de cada borrador. |
| `data/jobbot.db` | Base de datos: todas las ofertas, sus borradores y las ya procesadas (para no repetirlas). |
| `data/registro.csv` | Historial (fecha, empresa, puesto, puntuación, enlace, estado). |

## 8. Cómo decide jobbot
1. El modelo extrae cada oferta y le da una puntuación 0-100 (nivel 45 %, stack 25 %, ubicación 15 %, idioma 15 %).
2. Un filtro en Python descarta las que dicen senior/lead en el título y las que piden 3 o más años de experiencia.
3. Si la puntuación es menor que `MIN_SCORE` y el modelo leyó la oferta completa, se descarta (queda registrada con su
   motivo). Si solo vio el título, no se descarta: la nota es una suposición y queda en "falta descripción" (D70).
3a. Los puestos que no son de lo tuyo (camarero, dependiente, cajero…) se descartan por el título sin gastar modelo.
3b. Si la oferta no trae descripción (solo título, empresa y ubicación, lo normal en LinkedIn), queda en **"falta
   descripción"** y no se escribe carta: sería genérica y costaría dinero. Copia la descripción en un `.txt` y usa
   `completar`.
4. Si pasa, queda **apta**. Con `py jobbot.py preparar <id>` se genera el CV (formato del PDF maestro) y la carta con **solo hechos de tu CV**; lo que no tienes va a
   "huecos" y nunca aparece en la carta.

## 9. Buenas prácticas
- Las alertas de LinkedIn llegan truncadas: sus ofertas quedan en "falta descripción" con una puntuación que sale solo
  del título. Para las que te interesen, copia la descripción en un `.txt` y usa `py jobbot.py completar <id> oferta.txt`.
- Si en `review` ves el aviso "La empresa … no aparece en la tarjeta del correo", comprueba la empresa en el enlace
  antes de enviar.
- Revisa siempre la carta y los avisos antes de enviar, sobre todo con modelos locales.
- Automatizar el `scan`: Programador de tareas de Windows, tarea diaria con `py jobbot.py scan` en la carpeta del proyecto.
  `review` hazlo tú cuando quieras.

## 10. Problemas frecuentes

| Síntoma | Causa y solución |
|---|---|
| `No existe la etiqueta de Gmail "ofertas"` | Crea la etiqueta en Gmail o cambia `ALERT_LABEL`. |
| Error de login en Gmail | Revisa `GMAIL_APP_PASSWORD` (contraseña de aplicación, no la normal) y que IMAP esté activado. |
| `No pude leer esa web` | La web bloquea la lectura. Pega el texto de la oferta en un `.txt` y usa `add`. |
| Error al conectar con Ollama | Comprueba que Ollama está abierto (`http://localhost:11434`) y que descargaste el modelo con `ollama pull`. |
| `al PDF maestro le faltan secciones` | El PDF no conserva las secciones o el formato esperado (ver sección 4). |
| El PDF no se genera | Ejecuta `py -m playwright install chromium`. |
| Una oferta no sale como esperabas | Mira `data/ofertas.html`: ahí está su puntuación, estado y motivo, incluso si se descartó. |

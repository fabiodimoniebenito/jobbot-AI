# Plan W4: Ajustes, Gmail, Primeros pasos e inglés

Estado: 8-dic-2026, rama `feat/w4-ajustes` (sale de `feat/rediseno-lista`). **W4 hecha** (W4.1 a W4.4). Detalla la fase **W4** de
[`PLAN_WEB.md`](PLAN_WEB.md): *alguien sin tocar `.env` configura jobbot desde el navegador*. Decisiones: D62-D65.

## 0. Decisiones tomadas (8-dic-2026)

| Tema | Decisión | Descartado |
|---|---|---|
| Dónde van las claves (D62) | Tabla `ajustes` en `jobbot.db`; los secretos, **cifrados** (Fernet) | Base sin cifrar (las copias de `data/copias/` llevarían las claves en claro); que la web escriba `.env` |
| Qué manda (D62) | **Ajustes > `.env` > valor por defecto**. Quitar un ajuste vuelve al del `.env` | `.env` manda y la web solo rellena huecos |
| Quién puede cambiarlos (D63) | Solo peticiones de la propia web: `Host` local y, si cambian algo, `Origin` de la misma web | Nada (sin login hasta W5, cualquier página abierta en el navegador podría escribir en la API) |
| Idiomas (D64) | i18n oficial de Angular (`@angular/localize`), una sola compilación, idioma cargado al arrancar | Transloco; diccionario propio |
| Orden | W4.1 Ajustes → W4.2 Gmail → W4.3 Primeros pasos → W4.4 inglés, un commit por parte | Inglés primero |

## 1. W4.1 Ajustes

**Qué se puede ajustar** (catálogo único en `config.AJUSTES`: grupo, tipo, si es secreto, valor por defecto y límites;
la clave es el nombre de la variable de entorno):

| Grupo | Ajustes | Secreto |
|---|---|---|
| Modelo | proveedor (`anthropic`/`ollama`), `ANTHROPIC_API_KEY`, modelo de redacción, de puntuación y de importar CVs, `OLLAMA_URL` | la clave |
| Ofertas | `MIN_SCORE`, `EXCLUIR_TITULOS` | — |
| Fuentes | `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, `JOOBLE_CLAVES` (una por país) | las claves |
| Gmail | `GMAIL_USER`, `GMAIL_APP_PASSWORD`, `ALERT_LABEL` | la contraseña |
| Mapa | `MAPA_TESELAS`, `MAPA_ATRIBUCION` | — |

Siguen solo en `.env` (son del equipo, no del usuario, o protegen lo demás): `JOBBOT_SECRET`, `CV_FILE`, `MASTER_CV`,
`TESSERACT_CMD`, `OCR_IDIOMAS`, `GEOCODER_URL`, `GEOCODER_USER_AGENT`, `OLLAMA_NUM_CTX`, `MAX_DESC_CARTA`,
`JOOBLE_URL`.

**Backend**
- Migración 7: tabla `ajustes` (`clave` PK, `valor`, `secreto`, `actualizado`). Copia de la base antes, como todas.
- `infra/cifrado.py`: Fernet (`cryptography`, se añade a `requirements.txt`). Clave: `JOBBOT_SECRET` si existe; si no,
  se genera una vez en `data/clave_ajustes` (fuera de git, como todo `data/`). Si la clave se pierde o cambia, el
  secreto no se descifra: se trata como "no puesto" y la página pide volver a escribirlo (nunca un 500).
- `config.ajuste(clave)`: base > entorno > defecto, leído en cada uso (sin caché: una fila de SQLite; así un cambio
  hecho desde la CLI o la web se nota en el otro proceso). `config` no importa `infra`: `infra/ajustes.py` se registra
  como fuente (`config.registrar_fuente`) al importarse, y lo importa `jobbot/infra/__init__.py`.
- `infra/ajustes.py`: `validar`, `guardar` (todo o nada; `None` o "" quitan) y `listar` (para la API: nunca devuelve
  un secreto, solo si está puesto, sus 4 últimos caracteres si es largo, si ya no se puede descifrar y su origen:
  `ajustes`, `env` o `defecto`).
- Quien usa la configuración la lee **al usarla**, no al importar: `adzuna`, `jooble`, `gmail`, `llm/client`
  (`Anthropic(api_key=…)`, proveedor y modelos), `pipeline` (`MIN_SCORE`), `services/cvs` (modelo de importar) y la
  configuración del mapa. `domain` sigue puro: `titulo_excluido` recibe la lista de exclusiones como parámetro y son
  `services` quienes la leen. La CLI usa lo mismo, así que un ajuste hecho en la web vale también para `scan`.
- API: `GET /api/ajustes` y `PUT /api/ajustes` (`{"cambios": {clave: valor}}`; `null` quita el ajuste), con 400 si un
  valor no es válido (como el resto de la API). `POST /api/ajustes/probar/{servicio}` (`services/ajustes.py`) para el modelo
  (Anthropic: consulta los modelos elegidos, no gasta; Ollama: `/api/tags`), Adzuna y Jooble (una búsqueda mínima).
- D63: middleware que rechaza (403) una petición cuyo `Host` no sea `127.0.0.1`/`localhost`, y una que cambie algo
  (`POST`/`PUT`/`PATCH`/`DELETE`) con un `Origin` de otra web. Protege de una página maliciosa abierta en el mismo
  navegador (CSRF y DNS rebinding): sin esto podría, por ejemplo, poner su servidor como `OLLAMA_URL` y recibir el CV.

**Frontend**: `/herramientas/ajustes`, un bloque por grupo. Los secretos son campos de solo escritura ("puesta,
termina en …4f2a", con Cambiar y Quitar). Cada valor dice de dónde sale (`.env`, Ajustes o por defecto). Botón
"Probar" en Modelo y Fuentes.

**Tests**: cifrado de ida y vuelta y clave perdida; precedencia; la API no devuelve nunca un secreto (se busca el valor
en la respuesta); validación; Host/Origin; que un ajuste cambie de verdad lo que usa `adzuna`/`pipeline`.

## 2. W4.2 Gmail en Herramientas

- `infra/gmail.py` deja de usar `sys.exit` (en una ruta de la API, como enviar, tumbaba la petición): lanza
  `GmailError` (un `ValueError`: 400) y la CLI lo convierte en el mensaje de siempre. Conexión con `timeout`, cuenta
  rechazada y etiqueta inexistente con mensaje propio. La etiqueta se abre en solo lectura salvo para marcar leídos.
- `services/gmail.py`: `estado`, `probar` y `leer_alertas` (cuenta las ofertas nuevas y aptas); la CLI usa el mismo.
- `GET /api/fuentes/gmail` (estado), `POST /api/fuentes/gmail/probar` (inicia sesión y abre la etiqueta, sin leer
  correos) y `POST /api/fuentes/gmail/scan?todos=` (400 si falta la cuenta; resultado `ResultadoGmail`).
- Página `/herramientas/gmail`: estado (cuenta, etiqueta; enlace a Ajustes si falta algo), "Probar conexión" y "Leer
  alertas" (la tarea `scan` de siempre, con progreso por correo y lo que añadió). Aviso visible: marca como leídos los
  correos que procesa y cada oferta llama al modelo (cuesta).

## 3. W4.3 Primeros pasos

- `GET /api/primeros-pasos` (`services/primeros_pasos.py`): lista de comprobaciones con su estado y a dónde ir para
  resolverla: modelo listo (clave de Anthropic, o Ollama elegido), CV predeterminado confirmado que no sea el de ejemplo
  (`cv_base.example.json`), alguna fuente (Adzuna, Jooble, Gmail o empresas), alguna búsqueda activa y ofertas en la
  lista. Esenciales: modelo y CV. No llama al modelo ni a las fuentes.
- Página `/primeros-pasos` con esa lista. Ofertas muestra un aviso con enlace mientras falte algo esencial (modelo o
  CV); sin redirigir a la fuerza.

## 4. W4.4 Inglés

- `@angular/localize`: `i18n` en las plantillas y `$localize` en el código; idioma de origen `es`, traducción en
  `src/locale/messages.en.json` (`ng extract-i18n`). Una sola compilación: `main.ts` carga el idioma (guardado en el
  navegador; por defecto, el del navegador si es inglés) con `loadTranslations` antes de arrancar. Selector ES/EN en la
  cabecera (recarga la página). Fechas y números con `registerLocaleData`.
- Un test comprueba que no queda ningún texto sin traducir en `messages.en.json` (ni sobra ninguno, y que conserva
  marcadores y espacios de los extremos); otro, en el e2e, que la interfaz sale en inglés y vuelve al español.
- Primeros pasos manda `variante` y `valores` en cada paso y la interfaz escribe el texto en su idioma (D65).
- **Fuera de W4:** los mensajes de error que vienen del servidor siguen en español; la carta y el CV salen en el idioma
  del CV (D48), como hasta ahora.

## 5. Riesgos

- **Clave de cifrado perdida** (`data/clave_ajustes` borrada o `JOBBOT_SECRET` cambiado): hay que volver a escribir los
  secretos. Se dice en la página y en el manual; no se pierde nada más.
- **Leer al usar en vez de al importar:** hay muchos `from jobbot.config import X`; los tests que parchean constantes
  (`conftest.py`) pasan a parchear el ajuste. Se cambia por módulos y con los tests en verde en cada paso.
- **Ajustes en la base y `.env` a la vez:** la página enseña el origen de cada valor para que no confunda.

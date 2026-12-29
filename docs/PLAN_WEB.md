# Plan de la web de jobbot

Estado: 2-dic-2026 (v2). Decisiones tomadas: frontend **Angular (SPA)**, backend **FastAPI**, primera versión para uso
propio pero preparada para otros usuarios, despliegue en **PaaS**. La v2 añade tres ideas:

1. **Radar con mapa:** las ofertas aparecen solas en un mapa, por zonas, como en Jobzen; no hace falta pasar por el correo.
2. **Cualquier CV:** se puede adaptar un CV que suba el usuario, no solo el maestro.
3. **Gmail es una herramienta más:** una de varias fuentes de ofertas, opcional.

El porqué de cada decisión está en [`DECISIONES.md`](../DECISIONES.md) (D18 en adelante).

---

## 1. Estudio de Jobzen (2-dic-2026)

Revisado desde fuera: landing `jobzen.com/es` y onboarding de `app.jobzen.com`, sin crear cuenta.
Lo técnico sale de los scripts, las peticiones de red y las cookies de la página; no es documentación oficial.

### Producto
- **Tres herramientas + buscador:** CVBoost (CV con plantilla y puntuación ATS "antes/después", 38 % → 96 % en su
  ejemplo), Candiboost (candidaturas espontáneas a quien decide, enviadas por la plataforma), Mock Interview
  (7 preguntas de la oferta, nota /100 y respuesta ideal) y un buscador de ofertas gratuito.
- **Precios (landing):** CVBoost 2,95 € 3 días y luego 19,90 €/mes; Candiboost desde 20 €/mes; entrevistas desde
  10 €/mes; buscador gratis.
- **Mercado:** 8 idiomas; testimonios casi todos franceses. El dominio de analítica (`meilleursjobs.com`) apunta a que es
  un producto de un grupo francés de portales de empleo.

### Recorrido (UX)
1. **"¿Por dónde quieres empezar?"**: el usuario elige su atasco (CV, mercado oculto, entrevistas). Cada camino tiene su
   onboarding (`/onboarding/cvboost`, `/onboarding/candiboost`, `/onboarding/interview`).
2. **Cuenta anónima al entrar** (`/api/auth/anonymous-signup`): se puede probar sin registrarse; la cuenta real y la
   tarjeta llegan "en el último paso". Menos fricción = más conversión.
3. **Candiboost:** puesto + ciudad sobre un mapa → "Buscar empresas" → crea una *campaña* (`/api/campaigns`,
   `campaignId` en la URL) → planes y enlace de pago.
4. Muy visual: mapa con contadores (329 en portales frente a 1.317 "mercado oculto"), CV de ejemplo, puntuación ATS.

### Tecnología observada
| Capa | Qué usan | Pista |
|---|---|---|
| Landing | HTML a medida, sin framework | sin rastro de Next/Nuxt/Astro/Webflow; recursos en `/landing/` |
| App | **Nuxt (Vue 3)** con SSR | `/_nuxt/`, `__NUXT__`, `__VUE__` |
| Estilos y UI | **Tailwind** + componentes headless tipo shadcn-vue, iconos Lucide (Iconify), fuente Satoshi | clases `bg-sidebar`, `primary-foreground`, `data-state` |
| i18n | `@nuxtjs/i18n` (Intlify) | `__INTLIFY__`, cookie `i18n_redirected` |
| Backend del front | Rutas `/api/*` del propio Nuxt (BFF): auth, campañas, planes, *feature flags*, analítica; hasta las teselas del mapa pasan por `/api/map-tile` | peticiones de red |
| Autenticación y datos | **Supabase** (auth con PKCE; muy probablemente su Postgres) | cookies `sb-…-auth-token` |
| Mapa | Leaflet + teselas OpenMapTiles/OpenStreetMap | `.leaflet-container` |
| Alojamiento | **Vercel** | `/_vercel/image` |
| Errores | Sentry | `__SENTRY__`, `SENTRY_RELEASE` |
| Producto y experimentos | PostHog (UE), *feature flags* propios, encuestas | `posthog`, `/api/feature-flags/assignment` |
| Marketing | Google Tag Manager con dominio propio, Google Ads | `xyz.meilleursjobs.com` |
| Soporte | Chatwoot autoalojado | `chatwoot.meilleursjobs.com` |
| Pagos | enlaces de pago (por el nombre, probablemente Stripe Payment Links; no verificado) | `/api/subscriptions/payment-links` |

### Qué copiamos y qué no
- **Sí:** el **mapa como pantalla principal** (radar), elegir camino al empezar; probar sin registrarse (en local, ni siquiera hay cuenta); BFF (el navegador solo
  habla con nuestra `/api`, nunca con el modelo ni con Gmail); puntuación visible y explicada; i18n desde el principio
  (ES + EN, porque el objetivo es Irlanda y Suiza); Tailwind + componentes headless; Sentry cuando haya usuarios.
- **No:** envío automático de candidaturas (D2), emails de terceros (D4), analítica de marketing y seguimiento en la
  versión local (los datos del usuario no salen de su equipo), SSR (no hay SEO que ganar en un panel privado).

---

## 2. Producto: cómo se usa

```
            ┌──────────── Fuentes de ofertas ────────────┐
            │ Radar (Adzuna)  · Gmail (alertas, opcional) │
            │ Pegar URL/texto · más fuentes después       │
            └──────────────────────┬──────────────────────┘
                                   ▼
        Ofertas (una sola tabla): ubicación, fuente, encaje rápido, estado
                                   ▼
   Radar (mapa)  ·  Lista  ·  Ficha de oferta  ─►  Analizar (modelo)  ─►  Preparar con [CV elegido]
                                                                                ▼
                                                     Carta + CV en PDF ─► Enviar / enviada a mano
```

### 2.1 Radar
- El usuario crea **búsquedas** ("Backend junior · Madrid · 30 km", "Java · Zúrich", "Remoto · España"). Cada búsqueda
  trae ofertas de las fuentes activas y las pinta en el mapa.
- **Ofertas (vista principal, D53):** lista de **todas** las ofertas que cumplen los filtros (también las remotas y las
  que no tienen coordenadas, como las de Gmail), ordenada por encaje o por fecha. Un clic abre la ficha en un panel
  lateral.
- **Mapa (vista secundaria):** los mismos filtros (van en la URL y se comparten entre las dos vistas). Marcadores
  agrupados por zona (al acercar se separan), color según el encaje (verde/ámbar/gris) y la misma ficha lateral.
- **Remoto:** las ofertas sin lugar fijo no van al mapa; salen en la lista y el mapa avisa de cuántas hay.
- **Contadores** por zona y por búsqueda (como el "329 / 1.317" de Jobzen, pero con ofertas reales nuestras).
- **Actualizar:** botón "Buscar nuevas" y, si el usuario quiere, una vez al día.

### 2.2 Encaje en dos niveles (para que el radar sea gratis y rápido)
1. **Encaje rápido, en Python, para todas:** competencias del CV que aparecen en el título y el resumen, nivel
   (`senior`, años), exclusiones por título y distancia. Instantáneo y sin coste: es lo que colorea el mapa.
2. **Análisis con el modelo, solo cuando lo pides** (botón "Analizar" en la ficha, o "Analizar las 10 mejores"): la
   puntuación y el motivo de hoy. Después, "Preparar" genera carta y PDF como el comando `preparar`.

Así un radar con cientos de ofertas no supone cientos de llamadas al modelo (D25).

### 2.3 Fuentes
| Fuente | Qué aporta | Condiciones |
|---|---|---|
| **Adzuna API** (primera) | Ofertas con **coordenadas**, empresa, salario y enlace; España, Suiza, Reino Unido y más países | Clave gratuita del propio usuario; uso de búsqueda personal permitido; cada anuncio mostrado lleva la marca "Adzuna" enlazada |
| **Gmail** (alertas) | Lo que ya hace `scan`: alertas de LinkedIn, InfoJobs, Indeed… | Opcional; contraseña de aplicación |
| **Pegar URL o texto** | Cualquier oferta suelta | — |
| Más adelante | Jooble (cubriría Irlanda), páginas de empleo de empresas | Por estudiar |

- **Sin scraping** de LinkedIn, InfoJobs o Indeed: va contra sus condiciones (D27).
- **Irlanda:** Adzuna no la cubre; queda como hueco conocido hasta añadir otra fuente.
- Cada fuente es un "conector" con la misma forma (`buscar(busqueda) -> ofertas`), para añadir más sin tocar el resto.

### 2.4 Ubicación de las ofertas
- Adzuna ya trae latitud y longitud.
- Para el resto (Gmail, pegadas): se geocodifica **la ciudad**, no la dirección, y se guarda en una tabla `geocache`.
  Como las ciudades se repiten, se hacen muy pocas consultas. Servicio: Nominatim, respetando su política (máximo
  1 petición por segundo, sin consultas masivas ni autocompletar); cambiable por otro proveedor desde la configuración.
- **Capas del mapa:** proveedor de teselas configurable. Los servidores de teselas de OpenStreetMap no admiten uso
  intensivo de aplicaciones; para la instancia alojada se usará un proveedor con plan gratuito (por elegir y verificar sus
  condiciones al implementarlo), y siempre con la atribución de OpenStreetMap.

### 2.5 CVs
- **Varios CVs:** el usuario puede tener varios (el maestro, uno en inglés para Irlanda/Suiza, uno orientado a
  frontend…). En cada oferta elige cuál adaptar; cada búsqueda del radar puede tener su CV por defecto, que es el que se
  usa para el encaje rápido.
- **Subir un CV:**
  1. Se extrae el texto (PDF con texto, DOCX o texto pegado). Si el PDF es una imagen, como el CV maestro impreso con
     "Microsoft Print to PDF", se usa OCR o un modelo con visión.
  2. El modelo lo convierte al formato de `cv_base.json`.
  3. **El usuario lo revisa en un formulario y lo confirma** antes de guardarlo. Nada entra en un CV sin su visto bueno.
- **Adaptación rápida (estilo CVBoost):** "pega tu CV y una oferta" → CV adaptado, carta y huecos, sin guardar nada en el
  radar. Sirve para probar jobbot sin configurar nada.
- **Mismas reglas anti-invención** para cualquier CV: los hechos salen solo del CV elegido; el modelo solo reordena, elige
  y redacta la carta; lo que falta va a "huecos".
- **Formato del PDF:** las plantillas de jobbot (ATS), no el diseño original del CV subido. Más plantillas, después.

---

## 3. Arquitectura

```
Navegador (Angular SPA, Leaflet)
        │  HTTPS, mismo origen
        ▼
FastAPI  ──  /api/*  (JSON, OpenAPI)        ──►  services/  (radar, análisis, preparar, cvs, review…)
         ──  /       (build de Angular)                │
         ──  tareas en segundo plano                   ├─► infra/ fuentes/ (adzuna, gmail), geocodificación,
                                                       │          SQLite, PDF, OCR
                                                       └─► llm/   (Ollama / Anthropic / …)
```

- **Una sola app y un solo contenedor:** FastAPI sirve la API y los archivos compilados de Angular (D18).
- **La web es otra puerta**, como la CLI: `web/` → `services/` → `infra`/`llm` → `domain`.
- **Cliente Angular generado desde OpenAPI** (D19).
- **Tareas largas** (radar, scan de Gmail, análisis, preparar, leer un CV) en un hilo del servidor con tabla `tareas` (D20).

### Datos (pasos nuevos de `db.MIGRACIONES`)
| Tabla | Cambio |
|---|---|
| `ofertas` | + `fuente`, `id_externo`, `lat`, `lon`, `ciudad`, `pais`, `remoto`, `salario_min`, `salario_max`, `publicada`, `encaje_rapido`, `analizada` (bool), `cv_id` (con qué CV se preparó), `busqueda_id` |
| `busquedas` | nueva: nombre, palabras clave, lugar, radio, país, fuentes, `cv_id` por defecto, activa, última ejecución |
| `cvs` | nueva: nombre, idioma, JSON (mismo formato que `cv_base.json`), origen (maestro / subido / formulario), confirmado |
| `geocache` | nueva: texto de lugar normalizado → lat, lon |
| `tareas` | nueva: tipo, estado, progreso, mensajes, resultado |
| `ajustes` | nueva: configuración; secretos cifrados (`JOBBOT_SECRET`) |

`cv_base.json` pasa a ser **un CV más** (el maestro), importado a la tabla `cvs`; la CLI lo sigue usando como hasta ahora.

### API
| Método y ruta | Hace |
|---|---|
| `GET /api/ofertas?bbox=&estado=&q=&min=&busqueda=&fuente=` | Lista o mapa (con `bbox`, solo las de la zona visible) |
| `GET /api/ofertas/{id}` | Ficha |
| `POST /api/ofertas` | Añadir oferta (URL o texto) |
| `POST /api/ofertas/{id}/analizar` | Puntuación con el modelo (tarea) |
| `POST /api/ofertas/{id}/descripcion` | `completar` |
| `POST /api/ofertas/{id}/preparar` `{cv_id}` | Carta y PDF con el CV elegido (tarea) |
| `PUT /api/ofertas/{id}/carta` · `POST …/estado` · `POST …/enviar` (con confirmación) · `GET …/cv.pdf` | Como `review` |
| `GET/POST/PUT/DELETE /api/busquedas` · `POST /api/busquedas/{id}/ejecutar` | Radar |
| `GET /api/radar/resumen?bbox=` | Contadores por zona para el mapa |
| `GET/POST /api/cvs` · `POST /api/cvs/importar` (archivo) · `PUT /api/cvs/{id}` · `POST /api/cvs/{id}/confirmar` | CVs |
| `POST /api/adaptar-rapido` `{cv (texto o archivo), oferta}` | Adaptación rápida sin guardar |
| `POST /api/fuentes/gmail/scan` | El `scan` de siempre, como herramienta |
| `GET /api/tareas/{id}` | Progreso |
| `GET/PUT /api/ajustes` | Modelo, umbral, exclusiones, claves (Adzuna, modelo), Gmail, proveedor del mapa |

### Pantallas (Angular)
1. **Radar** (pantalla principal): mapa + franja de remotas + lista sincronizada con el mapa; selector de búsqueda;
   panel lateral con la ficha.
2. **Ficha de oferta:** encaje rápido y, si se ha analizado, puntuación y motivo; requisitos cubiertos y huecos;
   descripción; elegir CV; carta editable; vista del PDF; Analizar / Preparar / Enviar / Enviada a mano / Descartar.
3. **Mis CVs:** lista, subir, revisar y confirmar, editar, marcar el CV por defecto.
4. **Adaptación rápida:** pegar CV + oferta → resultado.
5. **Herramientas:** Gmail (scan), pegar oferta, importar ofertas antiguas.
6. **Primeros pasos** y **Ajustes**.

---

## 4. Despliegue (PaaS)

Datos de noviembre-diciembre 2026; los planes gratuitos cambian, comprobar antes de contratar.

| Opción | Para qué | Por qué |
|---|---|---|
| Railway, plan Hobby | Descartado (D72) | Era tu instancia real; el uso real pasa a escritorio (W6) |
| Render, gratis | Descartado (D76) | Se duerme tras 15 min y tarda en despertar casi un minuto: mala primera impresión para quien llega desde el portfolio |
| **Google Cloud Run** | Demo pública del portfolio (D76) | La misma imagen Docker; capa gratuita, se apaga sin visitas y arranca en segundos; `--max-instances=1` limita el gasto. Disco efímero: datos ficticios que se recargan al arrancar |
| Fly.io | Descartado por ahora | Sin plan gratuito para cuentas nuevas |
| **Firebase Hosting** | URL corta de la demo: https://jobbot-demo.web.app (D81) | Gratis y con HTTPS; reenvía todas las rutas al servicio de Cloud Run. Un dominio propio se puede añadir después sin cambiar nada más |

- **Contenedor:** Dockerfile en dos fases (Node compila Angular → imagen de Python con Chromium para el PDF). Datos en
  `/data`, efímeros (D75).
- **Modelo:** la demo desplegada no usa ninguno ni necesita clave: `llm/demo.py` responde con reglas fijas, sin red
  (D77). En el uso real (escritorio, W6) cada usuario pone su clave de Anthropic u Ollama en su equipo.
- **Sin login (D72):** solo se despliega la demo, con datos ficticios y sin Gmail ni envío. Si algún día hubiera una
  instancia con datos reales, necesitaría login, HTTPS, límite de intentos y copia diaria de `jobbot.db`.
- **Modo demo** (`JOBBOT_DEMO=1`): CV de ejemplo, ofertas inventadas repartidas por un mapa, sin Gmail ni envío,
  respuestas del modelo pregrabadas.
- **Licencias de datos:** en la instancia de cada usuario, la clave de Adzuna es suya (uso personal). Un servicio
  alojado para terceros con una clave compartida es uso comercial y necesita acuerdo con Adzuna (D26).

---

## 5. Fases

| Fase | Contenido | Listo cuando |
|---|---|---|
| **W0** | Refactor de `review` en servicios; tablas `tareas`, `cvs` (importa `cv_base.json`), columnas de ubicación y fuente | La CLI funciona igual y los servicios se llaman sin consola **Hecho** (rama `feat/w0-base-web`, D32-D35) |
| **W1** | API FastAPI base (ofertas, ficha, acciones, tareas) + **conector Adzuna**, `busquedas`, encaje rápido y `geocache` | Una búsqueda trae ofertas con coordenadas a la base **Hecho** (rama `feat/w1-api-radar`, D36-D40) |
| **W2** | Angular: **Radar** (mapa, agrupación, remotas, lista) y **Ficha** con Analizar/Preparar | Usas el radar en vez de `scan` + `review` **Hecho** (rama `feat/w2-interfaz-radar`, D41-D45) |
| **W3** | **CVs:** subir (texto, PDF, OCR/visión), revisar y confirmar, varios CVs, elegir CV al preparar, adaptación rápida | Preparas una oferta con un CV que no es el maestro **Hecho** (rama `feat/w3-cvs`, D46-D51) |
| **R** | **Rediseño funcional** (D53). R1 hecha; R2-R5 los sustituyen M1-M5 de [`PLAN-LISTA-RADAR.md`](PLAN-LISTA-RADAR.md) (D54): Ofertas (lista) como vista principal y Mapa como secundaria, filtros en la URL compartidos, ficha lateral en las dos; Búsquedas y Adaptación rápida dentro de Herramientas. Fases R1 (estructura y navegación), R2 (lista: todas las ofertas, filtros por ubicación y nivel de encaje, paginación), R3 (mapa sin lista lateral), R4 (ficha y Herramientas), R5 (tests y docs). Se mantiene el estilo visual actual | Encuentras y abres cualquier oferta desde la lista sin mover el mapa (rama `feat/rediseno-lista`) |
| **M** | Plan [`PLAN-LISTA-RADAR.md`](PLAN-LISTA-RADAR.md): M1 ubicación normalizada y filtros en la API y M2 lista en Angular (**hechos**, D54), M3 geocodificación (**hecha**, D56), M4 mapa con `/puntos` (**hecha**, D57), M5 enlaces lista↔mapa y e2e (**hecha**, D58) | Usas jobbot desde la lista; el mapa es un extra |
| **F** | **Más fuentes** (D55): F1 repetidas entre fuentes y varias fuentes por búsqueda y F2 **Jooble** (cubre Irlanda) (**hechas**, D59), F3 páginas de empleo de empresas: Greenhouse, Lever, Ashby y Personio (**hecha**, D61) | Una búsqueda trae ofertas de Adzuna y Jooble sin repetirlas |
| **W4** | Plan [`PLAN-W4.md`](PLAN-W4.md) (D62-D65): W4.1 Ajustes (en la base, secretos cifrados; **hecha**), W4.2 Gmail en Herramientas (**hecha**), W4.3 Primeros pasos (**hecha**), W4.4 inglés (**hecha**; rama `feat/w4-ajustes`) | Alguien sin tocar `.env` lo configura desde el navegador |
| **W5** | Docker y modo demo, sin login; demo en Google Cloud Run (D72, D75, D76). Imagen, despliegue y modo demo **hechos** (rama `feat/w5-demo`, D77); falta automatizar el despliegue y enlazarla en el README | Enlace de demo en el README y en tu CV |
| **S** | **Seguridad: pendiente** (D79). Auditoría de seguridad para buscar vulnerabilidades: API y middleware (Host, Origin, rutas permitidas de la demo), XSS con el texto de las ofertas, SSRF en `fetch_page` y en las páginas de empleo, rutas de archivos (carpetas de borradores, PDF), CVs subidos (PDF, DOCX), filtros a SQL, inyección de prompts, secretos (`.env`, cifrado de Ajustes), dependencias (`pip-audit`, `npm audit`), imagen Docker y Cloud Run, e historial de git antes de hacer público el repositorio. Cada hallazgo se arregla o se apunta con su motivo | Informe de la auditoría con los hallazgos arreglados o justificados |
| **Semilla** | **Hecha (D87):** Tech.eu Funding Explorer, rondas Pre-Seed y Seed de `SEMILLA_PAISES`, tabla `rondas` (v8), página `/semilla`; sin el tamaño de la empresa (Tech.eu no lo da). Plan original: recoger las empresas que han cerrado una ronda semilla y sus datos de interés: importe y fecha de la ronda, inversores, sector, ciudad y país, tamaño, web y página de empleo. Una empresa con su página de empleo detectada (Greenhouse, Lever, Ashby, Personio) puede pasar a Empresas vigiladas (D61) con un clic. Por decidir: de qué fuentes salen las rondas (APIs de pago como Crunchbase o Dealroom, noticias y RSS del sector, registros mercantiles), qué permiten sus condiciones de uso (como Adzuna, D26) y si se guarda en una tabla nueva (paso nuevo de `db.MIGRACIONES`). Va antes del MCP (D79) para que el MCP la incluya; la lógica, en `services/`, para que la usen la web y el MCP | Ves una lista de empresas recién financiadas con sus datos y vigilas sus ofertas desde jobbot |
| **MCP** | **M0 hecha (D91):** `jobbot` instalable (`pyproject.toml`, datos en la carpeta del usuario, CV opcional), varios procesos sobre la misma base (migración v10) y la fachada `services/agente.py`. **M1 hecha (D92):** 15 herramientas de lectura y tareas, probada en Claude Code y Claude Desktop. **M2 hecha** ([`PLAN-M2.md`](planes/PLAN-M2.md)): el agente puntúa y redacta con la suscripción del usuario (D93), gestiona búsquedas, empresas, rondas y descartes (D94) y da de alta CVs (D95); 36 herramientas. **M3 en marcha** ([`PLAN-M3.md`](planes/PLAN-M3.md)): en PyPI solo `jobbot-mcp`, con jobbot dentro (D96); preparado, sin publicar. Repositorio aparte y público `jobbot-mcp` (D90), servidor por stdio que usa el paquete `jobbot`: buscar y ver ofertas, búsquedas y empresas (crear, editar, pausar), Semilla, descartar y recuperar, «Para enviar». El agente redacta CV y carta y `jobbot` los valida antes del PDF (sin clave ni Ollama; si hay modelo, analizar y preparar siguen como tareas); el CV se puede dar de alta desde el agente. **Ninguna herramienta envía** (D73), ni borra, ni toca Gmail ni Ajustes. Datos en la carpeta del usuario (`JOBBOT_DATA` la cambia). Fases: M0 `jobbot` instalable, M1 lectura y tareas, M2 escritura, M3 PyPI (`uvx jobbot-mcp`), M4 `.mcpb`. Va antes que el escritorio (D79) | Un agente prepara ofertas, te enseña empresas recién financiadas y te deja la lista para revisar y enviar tú |
| **W6** | **Escritorio** (D72): `pywebview` sobre la misma web, PyInstaller o Nuitka, datos en `%LOCALAPPDATA%\jobbot`, PDF con el Edge del sistema, una sola instancia; el `.exe` se publica como descarga en GitHub Releases (sin firmar: el README explica el aviso de SmartScreen). Va después del MCP (D79) | Alguien descarga jobbot del repo y lo usa en Windows sin Python ni terminal |

Orden: W5 → S → Semilla → MCP → W6. Cada fase deja algo usable y se apunta en `DECISIONES.md` lo que se decida por el camino.

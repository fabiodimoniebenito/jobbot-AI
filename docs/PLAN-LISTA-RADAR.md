# Plan: lista de ofertas como vista principal y mapa aparte

Estado: 7-dic-2026. Sustituye a la parte del **Radar** de [`PLAN_WEB.md`](PLAN_WEB.md) (§2.1, pantalla 1) y a las
fases R2-R5 (R1 ya está hecha: lista en `/`, mapa en `/mapa`, filtros en la URL, D53). **M1-M5 hechos** (D54, D56-D58).
El resto de ese plan sigue igual.

## 0. La decisión (registrada como D53 y D54 en `DECISIONES.md`)

> **D54 · La lista es la vista principal; el mapa es una vista aparte que se carga solo al abrirla.**
> Para decidir a qué oferta aplicar, una lista ordenada por encaje es más rápida que un mapa, funciona igual en el móvil,
> con teclado y con lector de pantalla, y entran las ofertas en remoto. El mapa sigue siendo útil para ver *dónde* hay
> ofertas (comparar ciudades o países), pero es lo que más cuesta: Leaflet, teselas de un proveedor externo con límites
> de uso, geocodificar lo que no trae coordenadas y más piezas que probar y mantener. Por eso es opcional: si no se
> abre, no se descarga Leaflet ni se pide ninguna tesela. Las dos vistas comparten filtros, datos y ficha, así que tener
> las dos cuesta poco más que tener una.
> Descartado: el mapa como pantalla principal (D-anterior del plan v2, inspirado en Jobzen).

Diseño de referencia: el lienzo "jobbot · Radar de ofertas" (vista Ofertas y vista Mapa).

---

## 1. Qué cambia respecto a `plan-web.md`

| Antes (v2) | Ahora |
|---|---|
| Radar con mapa como pantalla principal | `/ofertas` (lista) es la principal; `/mapa` es otra pestaña |
| Lista "sincronizada con el mapa" | Lista y mapa leen **los mismos filtros** (en la URL); no hace falta sincronizar dos vistas abiertas a la vez |
| Filtros: búsqueda, estado, puntuación, fecha | + **ubicación** (varias ciudades a la vez, y Remoto), texto libre y orden (encaje / más recientes) |
| `GET /api/radar/resumen?bbox=` para contadores por zona | Se aplaza. La agrupación se hace en el navegador (Leaflet.markercluster) mientras haya pocos miles de puntos |
| Geocodificar al importar cada oferta | Geocodificar en una **tarea aparte** y solo para el mapa; una oferta sin coordenadas sale igual en la lista |

---

## 2. Principios

1. **Un solo origen de filtros: la URL.** `?ciudad=Madrid&ciudad=Getafe&encaje=alto&q=java&orden=encaje&oferta=12`.
   Cambiar de pestaña conserva los filtros, el botón Atrás funciona y un enlace abre exactamente la misma vista.
2. **El mapa no puede encarecer la lista.** Nada del mapa (Leaflet, CSS, teselas, geocodificación) se carga ni se
   ejecuta si el usuario no abre `/mapa`.
3. **El mapa pide menos datos que la lista.** Para pintar puntos basta con `id, lat, lon, encaje, titulo`. La ficha
   completa se pide al hacer clic.
4. **El mapa es un extra.** Si falla el proveedor de teselas o la geocodificación, la app sigue siendo usable entera desde la lista.

---

## 3. Backend (FastAPI)

### 3.1 Ubicación normalizada
- Nuevo `domain/lugares.py`, puro y con tests: `normalizar_ciudad(texto) -> str | None`. Quita espacios y región
  ("Madrid, Comunidad de Madrid" → "Madrid") y unifica acentos y mayúsculas para comparar, pero guarda el nombre bonito.
  También tiene un mapa de alias editable ("Pozuelo de Alarcón" → "Pozuelo"? decidir) y detecta remoto ("remote",
  "teletrabajo", "100% remoto").
- Columnas que ya están en el plan: `ciudad`, `pais`, `remoto`, `lat`, `lon`. Se rellenan al importar:
  - **Adzuna:** `location.area` → ciudad/país; `latitude`/`longitude` directos.
  - **Gmail y ofertas pegadas:** la ciudad sale del texto; las coordenadas quedan vacías hasta la tarea de geocodificar.
- Índices nuevos en la migración: `ofertas(ciudad)`, `ofertas(encaje_rapido)`, `ofertas(publicada)`, `ofertas(lat, lon)`.
  Con SQLite y unos miles de filas no hace falta R*Tree.

### 3.2 API
| Método y ruta | Hace |
|---|---|
| `GET /api/ofertas?ciudad=&ciudad=&remoto=&encaje=&q=&busqueda=&estado=&orden=encaje\|fecha&limit=&offset=` | La lista. `ciudad` se puede repetir. Devuelve `{items, total}` |
| `GET /api/ofertas/ubicaciones?<mismos filtros salvo ciudad>` | Los botones de ubicación con su número: `[{ciudad, pais, n}]` y `{remoto: n}` |
| `GET /api/ofertas/puntos?bbox=oeste,sur,este,norte&<mismos filtros>` | Solo para el mapa: `[{id, lat, lon, encaje, nivel, titulo}]` de lo que cae en la zona visible, con tope (p. ej. 2.000) y `truncado: true` si se pasa |
| `POST /api/tareas/geocodificar` | Tarea que sitúa en el mapa las ofertas sin coordenadas |

- Los filtros se convierten en SQL en **un solo sitio** (`services/ofertas.py: construir_filtro(filtros)`), y lo usan los
  tres `GET`. Así la lista, los contadores y el mapa nunca se contradicen.
- `bbox` se valida (cuatro números y rangos correctos) y se ignora en `/api/ofertas`.

### 3.3 Geocodificación (solo para el mapa)
- Tarea en segundo plano con la tabla `tareas` ya prevista: busca `lat IS NULL AND remoto = 0 AND ciudad IS NOT NULL`,
  agrupa por `(ciudad, pais)` y consulta primero `geocache`.
- Nominatim: **como mucho 1 petición por segundo**, `User-Agent` propio que identifique jobbot, sin autocompletar y sin
  lanzarlo masivamente. Se lanza al terminar una búsqueda o desde Herramientas.
- Si una ciudad no se encuentra o sale ambigua, se guarda en `geocache` como "no encontrada" para no repetir la consulta,
  y la oferta sigue sin punto (solo aparece en la lista).

---

## 4. Frontend (Angular)

### 4.1 Rutas
| Ruta | Qué |
|---|---|
| `/` → redirige a `/ofertas` | |
| `/ofertas` | Filtros + lista + ficha lateral |
| `/mapa` | Filtros + mapa + ficha lateral. **`loadComponent` (carga diferida)** |
| `?oferta=<id>` en las dos | Abre la ficha de esa oferta |

### 4.2 Piezas
- `FiltrosService`: lee y escribe los parámetros de la URL y expone los filtros como *signals* (`ciudades`, `encaje`,
  `q`, `orden`, `ofertaSeleccionada`). Es el único que toca la URL.
- `filtros-ofertas` (compartido): buscador con *debounce* de 300 ms, botones de ubicación con número, encaje, orden
  (este solo en la lista) y "Limpiar filtros".
- `lista-ofertas`: tarjetas con encaje, ubicación, salario, fecha, competencias que tienes y huecos; botón "Mapa" en las
  que tienen coordenadas → `/mapa?oferta=<id>&<filtros>`. Paginación o *scroll* infinito con `limit/offset`.
- `ficha-oferta` (compartido): la misma en las dos vistas.
- `mapa-ofertas` (diferido): lo único que importa Leaflet.

### 4.3 Leaflet sin que pese
- `import('leaflet')` y `import('leaflet.markercluster')` **dentro** del componente diferido, para que vayan en un
  *chunk* aparte. El CSS de Leaflet también en un *bundle* aparte (`angular.json` → `styles` con `inject: false`) o
  importado en los estilos del componente.
- Crear el mapa en `afterNextRender` y sus eventos con `NgZone.runOutsideAngular` (si no, cada movimiento del ratón
  dispara detección de cambios). En `ngOnDestroy`, `map.remove()` (sin eso se pierde memoria al cambiar de pestaña).
- `preferCanvas: true` y `circleMarker` en lugar de iconos: dibuja cientos de puntos sin crear cientos de elementos en el DOM.
- `moveend` con *debounce* → nueva petición a `/puntos` con el `bbox` visible. Un `effect` sobre los filtros hace lo mismo.
- Puntos: verde relleno = alto, ámbar relleno = medio, círculo hueco gris = bajo (se distinguen también por la forma, no
  solo por el color), y un aro del color de acento en el seleccionado.
- `?oferta=<id>` al entrar: `zoomToShowLayer` del *cluster* para abrir el grupo y centrar el punto.
- Franja inferior: "N ofertas en remoto no salen en el mapa · Verlas en la lista" → `/ofertas?ciudad=Remoto`.
- Si `/puntos` devuelve `truncado: true`, aviso "Acerca el mapa para ver todas".

### 4.4 Teselas (mapa base)
- Configurables en Ajustes: URL de plantilla + texto de atribución, que **siempre** se muestra.
- **Uso local (tu equipo):** el mapa estándar de OpenStreetMap con atribución vale para un uso ligero como este.
- **Instancia desplegada:** proveedor con plan gratuito para aplicaciones (candidatos: MapTiler, Stadia Maps, CARTO).
  **Hay que comprobar sus condiciones y límites actuales antes de elegir;** no lo he verificado. La clave va en
  `ajustes`, cifrada.
- Sin *proxy* ni caché propia de teselas por ahora: es más código que mantener y algunas condiciones lo prohíben.

### 4.5 Accesibilidad
La lista es la vista accesible de referencia. El mapa lleva título, la franja de remotas y un enlace visible a "Ver como
lista". Los `circleMarker` no reciben foco con el teclado; se acepta porque todo lo que hay en el mapa está también en
la lista.

---

## 5. Pruebas

| Dónde | Qué |
|---|---|
| `tests/test_lugares.py` | `normalizar_ciudad`: región, acentos, alias, remoto, vacío |
| `tests/test_api_ofertas.py` | Filtros combinados (varias ciudades + encaje + texto), orden, paginación; `ubicaciones` cuenta lo mismo que la lista; `puntos` respeta el `bbox`, el tope y el `bbox` inválido |
| `tests/test_geocodificar.py` | Usa la caché, no repite las "no encontradas", respeta el ritmo (con reloj falso) |
| Angular, unitarias | `FiltrosService`: URL → filtros → URL sin perder nada; lista con datos falsos |
| Angular, mapa | Prueba de humo con Leaflet simulado: crea el mapa y lo destruye al salir |
| e2e (Playwright), una sola | Filtrar Madrid → solo Madrid en la lista → pestaña Mapa → mismos puntos → clic → ficha |
| Tamaño | `ng build --stats-json`: Leaflet **no** está en el *chunk* principal. Si aparece, la build falla (presupuesto en `angular.json`) |

---

## 6. Pasos

Cada paso en su propia rama, y lo que se decida va a `DECISIONES.md`.

| Paso | Contenido | Listo cuando |
|---|---|---|
| **M1** | `domain/lugares.py`; rellenar `ciudad`/`remoto` al importar (Adzuna y Gmail); índices; `construir_filtro`; `GET /api/ofertas` con filtros y `GET /api/ofertas/ubicaciones` | Por la API filtras por varias ciudades y los números cuadran |
| **M2** | Angular: rutas, `FiltrosService`, filtros, lista y ficha | **Usas jobbot desde la lista sin que exista el mapa** |
| **M3** | Tarea de geocodificación con `geocache` y Nominatim (**hecha**, D56) | Las ofertas de Gmail con ciudad tienen coordenadas |
| **M4** | `GET /api/ofertas/puntos`; componente `mapa-ofertas` diferido con agrupación, colores y franja de remotas; teselas configurables (**hecha**, D57) | La pestaña Mapa muestra lo mismo que la lista con esos filtros |
| **M5** | "Ver en el mapa" desde la lista, `?oferta=` en el mapa, aviso de truncado, presupuesto de tamaño, e2e (**hecha**, D58) | Vas de una tarjeta a su punto y vuelves sin perder filtros |

M1 y M2 ya dejan la herramienta completa. M3–M5 se pueden aplazar sin bloquear nada.

---

## 6 bis. Decisiones tomadas al revisar el plan (7-dic-2026)

| Tema | Decisión |
|---|---|
| Rama | Todo en `feat/rediseno-lista` |
| Ruta | `/ofertas`, y `/` redirige ahí (M2) |
| Ciudad de Gmail y pegadas | Sale de `ubicacion` en Python (`lugares.normalizar_ciudad`), sin llamar al modelo |
| Ofertas anteriores | Paso de migración automático (5) con copia previa |
| Distritos | Cuentan como su ciudad si la fuente lo dice (Chamartín → Madrid); los municipios van aparte (Getafe) |
| Alias | Diccionario en `domain/lugares.py`; desde la web cuando haya Ajustes (W4) |
| Modalidad | Columna `modalidad`: presencial / híbrido / remoto |
| Ubicación en la URL | `ciudad` (repetible), `pais` (repetible), `sin_ubicacion=1`, `remoto=1` (suma las remotas a las ciudades), `hibrido=1` (se queda con las híbridas) |
| Botones de ubicación | Los 8 con más ofertas + "Más…", agrupados por país, y "Sin ubicación" |
| Encaje | Niveles alto ≥ 70, medio 40-69, bajo < 40; **por defecto alto + medio**; las bajas no se descartan, salen al marcar "bajo". Valor: la puntuación del modelo si existe, si no el encaje rápido |
| Texto | Busca también en la descripción |
| "Más recientes" | Por `publicada`; si falta, fecha de alta |
| Paginación | 50 + "Cargar más" |
| Tarjetas | Competencias que vio el encaje rápido (`encaje_competencias`); huecos solo si está preparada |
| Estado y búsqueda | Se mantienen en la URL (`estado`, `busqueda`; activas por defecto) |
| Geocodificación (M3) | Se amplía `POST /api/radar/ubicar` (sin el tope de 50, agrupando por ciudad y país) y se lanza sola tras una búsqueda, un scan de Gmail o una oferta pegada |
| `/api/radar/resumen` | Se queda |
| Tope de `/puntos` | 2000 con aviso "Acerca el mapa" |
| Teselas | Siguen en `.env` (D44) hasta W4 |
| e2e | En M5 |
| Diseño | Estilo actual (D41); el boceto de `preview/` solo da la estructura |
| Fuentes | Fase F después de M1: Jooble la primera (D55; hecha, D59) |

Desviación del plan: `construir_filtro` está en `infra/storage.py` (no en `services/ofertas.py`), porque es SQL.

## 7. Riesgos y pendientes

- **Irlanda:** Adzuna no la cubre; el mapa de Irlanda saldrá casi vacío hasta añadir Jooble (fase F2, D55; hecha con D59: hace falta la clave de ie).
- **Ciudades ambiguas** ("Madrid" en EE. UU., "Santiago"): geocodificar siempre con `pais` y, si falta, con el país de la
  búsqueda.
- **Condiciones de las teselas:** elegir el proveedor y leer sus condiciones en M4, no antes.
- **Muchos puntos:** si se pasa de unos pocos miles en una zona, toca agrupar en el servidor (el `/api/radar/resumen` que
  se aplazó).
- **Alias de ciudades:** "Pozuelo de Alarcón" y "Pozuelo" son lo mismo (decidido, `lugares.ALIAS`).

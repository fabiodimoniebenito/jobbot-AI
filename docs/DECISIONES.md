# Decisiones de diseño

Registro de las decisiones importantes de jobbot y su porqué. Cada entrada: qué se decidió, por qué, qué se descartó y
qué cuesta. Las nuevas van al final; si una decisión se revisa, se marca como sustituida y se enlaza la nueva.

---

## Producto

### D1. Local-first, gratis y sin servidor central (nov-2026)
- **Decisión:** cada usuario ejecuta jobbot en su equipo, con Ollama o con su propia clave de API.
- **Por qué:** coste cero para el autor y para el usuario; los datos personales (CV, correo) no salen del equipo; no hay
  que operar un servidor ni cumplir obligaciones de un servicio alojado.
- **Descartado:** SaaS multiusuario desde el principio (cuentas, base compartida, OAuth de Gmail verificado por Google).
- **Coste:** instalar es más difícil para usuarios no técnicos. Se compensará con panel web e instalador (ver plan).

### D2. Nada se envía sin aprobación explícita (nov-2026)
- **Decisión:** jobbot prepara; la persona aprueba cada envío (`review`, y en el futuro un botón).
- **Por qué:** una carta equivocada enviada en tu nombre cuesta más que el tiempo ahorrado; además, automatizar el envío
  en LinkedIn/InfoJobs va contra sus normas.
- **Coste:** no es "un clic y cientos de candidaturas" como Jobzen. Es intencionado.

### D3. El CV no inventa nada (nov-2026)
- **Decisión:** todo hecho sale de `cv_base.json`; Python valida lo que propone el modelo (`valid_skills`,
  `valid_adjacent`, `compose_perfil`) y lo que falta va a `huecos`.
- **Por qué:** un CV con mentiras se descubre en la entrevista; los modelos tienden a "rellenar".
- **Coste:** cartas algo menos vistosas; hay que mantener `competencias_adyacentes` a mano.

### D4. Candidaturas espontáneas sin raspar emails de terceros (dic-2026)
- **Decisión (planificada):** solo emails de empleo publicados por la empresa o que aporte el usuario; límite diario.
- **Por qué:** recopilar emails personales de reclutadores es tratar datos personales (RGPD) y los envíos masivos queman
  la reputación del Gmail del usuario.

---

## Datos

### D5. SQLite en vez de JSON (dic-2026)
- **Decisión:** `data/jobbot.db` con `sqlite3` (biblioteca estándar), WAL y una transacción `BEGIN IMMEDIATE` por oferta.
- **Por qué:** los JSON se cargaban y reescribían enteros: dos procesos a la vez se pisaban (fallo 3). SQLite da
  atomicidad y bloqueo sin instalar ni operar nada, y es un solo archivo fácil de copiar.
- **Descartado:** Postgres (servidor que instalar; innecesario para un usuario). Se reconsidera solo si hay versión
  multiusuario alojada.
- **Escalabilidad:** sobra para miles de ofertas por usuario. Transacciones cortas para no bloquear: nunca se mantiene
  el bloqueo de escritura mientras se llama al modelo.

### D6. Migración no destructiva (dic-2026)
- **Decisión:** `migrar` copia antes los JSON, solo los lee, informa del recuento y se niega a repetir sin `--forzar`
  (que además copia la base). `scan` y compañía no arrancan si hay JSON sin migrar.
- **Por qué:** son los únicos datos del usuario; un `scan` sobre una base vacía volvería a procesar y pagar todo.

### D7. Esquema versionado por pasos (dic-2026)
- **Decisión:** `db.MIGRACIONES` es una lista; `PRAGMA user_version` dice cuántos pasos se aplicaron. Se añaden pasos
  al final, nunca se editan. Se aplican dentro de un bloqueo y releyendo la versión.
- **Por qué:** las bases de los usuarios se actualizan solas sin perder filas, también si dos procesos arrancan a la vez.
- **Descartado:** Alembic/ORM (dependencia y complejidad para un esquema de dos tablas).

### D8. Identidad de oferta = huella sha1(empresa|puesto|url) (dic-2026)
- **Decisión:** clave primaria `huella`, la misma que ya usaban `vistas.json` y `pendientes.json`. Para LinkedIn,
  además, el número de oferta (`job_id`) evita repetir la misma oferta con otra empresa.
- **Por qué:** compatibilidad con los datos antiguos y deduplicación sin depender del modelo.
- **Coste:** si cambia el texto de empresa/puesto, cambia la huella; por eso `completar` y `preparar` conservan la
  huella guardada.

### D9. Un campo vacío no pisa lo guardado (dic-2026)
- **Decisión:** `upsert_oferta` usa `COALESCE(NULLIF(nuevo, ''), viejo)`; la fecha de alta se conserva.
- **Por qué:** `review` cambiaba el estado con datos parciales y borraba la ubicación (fallo real).

---

## Extracción y coste del modelo

### D10. Una tarjeta por oferta en las alertas de LinkedIn (dic-2026)
- **Decisión:** Python corta el HTML en una tarjeta por oferta (`extract_job_cards`) y el modelo puntúa una tarjeta por
  llamada; el enlace lo pone Python; aviso si la empresa del modelo no está en la tarjeta.
- **Por qué:** con el correo entero el modelo barato mezclaba empresas y enlaces (fallo 1).
- **Coste:** más llamadas, pero cortas (~800 caracteres). Se compensa con D11 y D14.
- **Descartado:** emparejar enlaces por parecido de título (`resolve_url`): fallaba con títulos repetidos.

### D11. Deduplicar antes de llamar al modelo (dic-2026)
- **Decisión:** por número de oferta de LinkedIn, antes de puntuar.
- **Por qué:** las mismas ofertas llegan en varios correos; cada repetición era una llamada pagada o minutos de Ollama.

### D12. Sin descripción no hay carta (dic-2026)
- **Decisión:** `nivel_info` (≥ 120 palabras = `alta`). Con información baja, o sin empresa, la oferta queda en
  `falta descripción` y no se llama al modelo de redacción; `completar` añade la descripción.
- **Por qué:** con solo el título la carta es genérica y gastaba el modelo caro (fallo 2).
- **Descartado:** pedir al modelo que juzgue si hay información suficiente (otra llamada, menos fiable que contar).

### D13. Prefiltro por título sin modelo (dic-2026)
- **Decisión:** `titulo_excluido` descarta por raíces de palabra (camarer, dependient, cajer…) antes de puntuar. Lista
  en `config.EXCLUIR_TITULOS`, sustituible con la variable de entorno `EXCLUIR_TITULOS`. También dentro de `hard_reject`.
- **Por qué:** en un `scan` real ~1 de cada 4 ofertas era hostelería o comercio; puntuarlas no aporta nada y cuesta.
- **Cuidado:** raíces con límite de palabra al inicio; se evitaron "monitor" (Monitoring Engineer) y "store".
- **Descartado:** filtrar por asunto del correo: los correos de "solicitud enviada" de LinkedIn traen recomendaciones
  útiles (de uno salió un borrador real).

### D14. Adaptación bajo demanda (dic-2026)
- **Decisión:** `scan` solo puntúa y clasifica; las que encajan y tienen descripción quedan `apta`. El CV y la carta se
  generan con `preparar <id>` / `--todas`. `add` y `completar` sí preparan (son acciones explícitas sobre una oferta).
- **Por qué (tiempo y recursos):** redactar es la llamada cara (modelo grande, entrada larga) y la mayoría de ofertas
  nunca se envían. Con Ollama, además, `scan` usa un solo modelo y no alterna 7b/14b en memoria por cada oferta
  (cargar un modelo cuesta segundos o más si no cabe en la GPU). Encaja con el futuro panel web: botón "Preparar".
- **Coste:** un paso más para el usuario.

### D15. Menos texto de entrada al modelo de redacción (dic-2026)
- **Decisión:** la descripción se recorta a `MAX_DESC_CARTA` (3.500 caracteres; antes hasta 12.000); el CV va sin datos
  de contacto ni `perfil_base` duplicado; respuesta limitada a 1.500 tokens (antes 4.000); `OLLAMA_NUM_CTX` por defecto
  6.144 (antes 8.192). La descripción completa se sigue guardando en la base.
- **Por qué:** en un modelo local el tiempo y la memoria crecen con los tokens de entrada; la descripción era la mayor
  parte. Una ventana más pequeña ocupa menos memoria de GPU y es más probable que el modelo no se desborde a CPU.
- **Coste:** en ofertas muy largas el modelo no ve la cola (suele ser beneficios y texto legal).
- **Pendiente de medir:** tiempo por oferta antes/después en el equipo del autor (`ollama ps` para ver GPU/CPU).

---

## Integraciones

### D16. Gmail por IMAP en dos fases y con UID (dic-2026)
- **Decisión:** `scan` descarga todos los correos (`BODY.PEEK[]`), cierra la conexión, procesa y al final reconecta
  para marcar `\Seen` solo los que salieron bien (también con Ctrl+C). UIDs en vez de números de secuencia.
- **Por qué:** Gmail cortaba la conexión inactiva mientras Ollama trabajaba (WinError 10054/10060) y tumbaba el scan.
  Los UID no cambian entre conexiones.
- **Coste:** todos los correos sin leer en memoria a la vez (unos MB; aceptable).

### D17. IMAP con contraseña de aplicación, no OAuth (nov-2026, revisable)
- **Decisión:** de momento, contraseña de aplicación de Google.
- **Por qué:** `gmail.readonly` es un permiso restringido; una app pública con OAuth necesita verificación de Google y,
  si los datos pasan por un servidor, una evaluación de seguridad anual. Para uso local no compensa.
- **Coste:** paso difícil para usuarios no técnicos → asistente guiado en el panel y modo sin correo (pegar ofertas).

---

## Web (plan en [`docs/PLAN_WEB.md`](docs/PLAN_WEB.md))

### D18. Angular (SPA) + FastAPI en un solo contenedor (dic-2026)
- **Decisión:** el front es Angular y lo sirve el propio FastAPI como archivos estáticos; la API vive en `/api`.
- **Por qué:** Angular ya lo conoce el autor (PerfumeShop); un solo origen evita CORS y da un único despliegue y una URL.
  El navegador nunca habla con el modelo ni con Gmail (patrón BFF, como Jobzen).
- **Descartado:** Jinja2 + HTMX (más rápido de hacer, menos vistoso para el portfolio); SSR tipo Nuxt/Next (un panel
  privado no gana nada con SEO).
- **Coste:** dos toolchains (Node y Python) y el doble de código de interfaz.

### D19. Cliente de Angular generado desde OpenAPI (dic-2026)
- **Decisión:** los tipos y servicios del front se generan del esquema OpenAPI de FastAPI.
- **Por qué:** una sola fuente de verdad (Pydantic); un cambio de API rompe la compilación, no la app en producción.

### D20. Tareas largas en un hilo del servidor, sin cola externa (dic-2026)
- **Decisión:** `scan` y `preparar` se ejecutan en segundo plano dentro del proceso, con una tabla `tareas` que el front
  consulta.
- **Por qué (recursos):** un usuario por instancia; Celery/Redis añaden servicios que pagar y vigilar. SQLite ya
  serializa escrituras.
- **Revisar si:** hay varios usuarios por instancia o varios procesos de servidor.

### D21. Hosting: Railway para la instancia propia, Render gratis para la demo (dic-2026)
- **Decisión:** instancia real en Railway Hobby con volumen persistente; demo pública en Render gratis con datos
  ficticios que se recargan al arrancar (`JOBBOT_DEMO=1`).
- **Por qué:** Render gratis se duerme a los 15 min y no tiene disco persistente: sirve para una demo, no para tus datos.
  Railway Hobby (5 $/mes con 5 $ de uso incluidos) admite volumen para SQLite. Fly.io ya no tiene plan gratuito para
  cuentas nuevas.
- **Coste:** ~5 $/mes si se despliega la instancia propia; la demo, 0 €.
- **Revisar:** precios y límites antes de contratar (cambian a menudo).

### D22. Preparado para multiusuario, sin construirlo aún (dic-2026)
- **Decisión:** v1 de un usuario; el esquema añadirá `usuario_id` con un paso de migración y la configuración pasa a la
  base con secretos cifrados (`JOBBOT_SECRET`).
- **Por qué:** el objetivo es que otros lo usen, pero un SaaS (cuentas, OAuth de Gmail verificado, RGPD, cobros) es otro
  proyecto; mejor no pagar esa complejidad antes de tener usuarios.

### D23. Sin analítica ni seguimiento en la versión local (dic-2026)
- **Decisión:** nada de PostHog/GTM en local; en la instancia alojada, como mucho Sentry para errores.
- **Por qué:** coherente con D1: los datos del usuario no salen de su equipo. Jobzen sí los usa porque es un SaaS de pago.

### D24. El radar es la pantalla principal; Gmail pasa a ser una fuente opcional (dic-2026)
- **Decisión:** las ofertas entran por **fuentes** (Adzuna, Gmail, pegar URL/texto…) a una sola tabla y se ven en un
  mapa. `scan` de Gmail sigue existiendo, pero como herramienta.
- **Por qué:** depender del correo obliga a configurar Gmail (paso difícil, D17) y las alertas de LinkedIn llegan sin
  descripción (D12). Un radar con fuentes que traen ubicación y descripción es más útil y se entiende de un vistazo.
- **Sustituye en parte a:** el flujo central "alertas de Gmail → scan" de las primeras versiones.

### D25. Encaje en dos niveles: rápido en Python para todas, modelo solo a demanda (dic-2026)
- **Decisión:** cada oferta recibe un `encaje_rapido` calculado en Python (competencias del CV en título y resumen,
  nivel, exclusiones, distancia) que colorea el mapa. El modelo solo puntúa cuando el usuario pulsa "Analizar" (o
  "Analizar las N mejores"), y redacta con "Preparar".
- **Por qué (coste y tiempo):** un radar trae cientos de ofertas; puntuarlas todas con el modelo serían cientos de
  llamadas (dinero con API, horas con Ollama). Es la misma idea que D14, un nivel antes.
- **Coste:** el encaje rápido es grueso (no entiende sinónimos); por eso solo ordena y colorea, no descarta salvo las
  exclusiones claras.

### D26. Adzuna como primera fuente del radar, con la clave del propio usuario (dic-2026)
- **Decisión:** conector oficial de la API de Adzuna; cada usuario registra su clave gratuita; cada anuncio mostrado lleva
  la marca "Adzuna" enlazada, como piden sus condiciones.
- **Por qué:** API oficial y gratuita para búsqueda personal; devuelve coordenadas de cada oferta (justo lo que necesita
  el mapa); cubre España, Suiza y Reino Unido.
- **Descartado (de momento):** Jooble (descripciones recortadas y límites de uso de la clave por confirmar); InfoJobs
  (sin API pública verificada).
- **Coste/limitaciones:** no cubre Irlanda; el plan gratuito es para evaluar y sus límites pueden cambiar. Un servicio
  alojado para terceros con una clave compartida sería uso comercial y requiere acuerdo con Adzuna.

### D27. Sin scraping de portales de empleo (dic-2026)
- **Decisión:** solo APIs oficiales, correos del propio usuario y lo que el usuario pega.
- **Por qué:** LinkedIn, InfoJobs e Indeed lo prohíben en sus condiciones; los scrapers se rompen con cada cambio de la
  web y exponen al usuario a bloqueos de su cuenta.

### D28. Ubicación: coordenadas de la fuente o geocodificación por ciudad con caché (dic-2026)
- **Decisión:** usar las coordenadas que trae la fuente; si no hay, geocodificar solo la ciudad con Nominatim (≤ 1
  petición/s, sin consultas masivas) y guardarla en `geocache`. Teselas del mapa de un proveedor configurable, con
  atribución de OpenStreetMap.
- **Por qué:** las ciudades se repiten, así que con caché se hacen muy pocas consultas y se respeta la política de uso de
  OpenStreetMap, que no admite uso intensivo de sus servidores de geocodificación ni de teselas.
- **Coste:** precisión de ciudad, no de dirección (suficiente para un radar). Las ofertas en remoto van aparte.

### D29. Varios CVs, con confirmación humana al importarlos (dic-2026)
- **Decisión:** tabla `cvs` (el maestro es uno más). Se puede subir cualquier CV: se extrae el texto (OCR o modelo con
  visión si es una imagen), el modelo lo estructura y **el usuario lo revisa y confirma** antes de usarlo. En cada oferta
  se elige el CV; hay adaptación rápida sin guardar ("pega CV + oferta").
- **Por qué:** se buscan puestos distintos y en varios idiomas; un solo CV maestro no sirve para todo. La confirmación
  mantiene D3: el modelo puede equivocarse al leer un CV, y un CV con datos mal leídos sería un CV con mentiras.
- **Coste:** el PDF sale con las plantillas de jobbot, no con el diseño original del CV subido.

### D30. Angular frente a React o Vue (dic-2026, confirma D18)
- **Decisión:** se mantiene Angular para la web.
- **Por qué:** para un panel con mapa, listas, fichas y formularios, Angular, React y Vue son equivalentes, y Leaflet
  funciona con los tres. El autor ya conoce Angular (PerfumeShop), así que llega antes al resultado; las versiones
  actuales (componentes standalone, signals) son ligeras. El portfolio apunta a backend: el tiempo ahorrado en el front
  va a la API, los datos y la parte de IA.
- **Descartado:** React (el más demandado y con más ecosistema, pero supone semanas aprendiéndolo); Vue/Nuxt (lo usa
  Jobzen, pero no aporta nada que Angular no dé y obliga a empezar de cero).
- **Revisar si:** se quiere aprender React a propósito para la búsqueda de empleo.

### D31. El backend sigue en Python; no se reescribe en Java (dic-2026)
- **Decisión:** backend en Python con FastAPI sobre el código actual.
- **Por qué:** todo lo que funciona ya está en Python (pipeline, filtros, SQLite, PDF, tests) y el ecosistema de modelos
  (Ollama, Anthropic, evaluación, RAG) es más fuerte en Python, lo que encaja con el perfil de AI engineer del proyecto.
  FastAPI añade la capa web sin rehacer nada.
- **Descartado:** reescribir en Java/Spring Boot (con Spring AI). Alinearía el proyecto con las ofertas de backend Java,
  pero obligaría a rehacer casi todo, y Java ya lo demuestra PerfumeShop; jobbot en Python añade un segundo perfil en
  vez de repetir el mismo.
- **Revisar si:** se quiere usar Spring AI: mejor como un servicio pequeño aparte que como reescritura.

---

## Fase W0 (base de la web)

### D32. Copia automática de la base antes de cambiar su esquema (dic-2026)
- **Decisión:** al abrir una base con datos y versión antigua, jobbot la copia a `data/copias/jobbot_v<versión>_<fecha>.db`
  (`VACUUM INTO`) antes de aplicar los pasos nuevos de `db.MIGRACIONES`. Una base nueva no se copia.
- **Por qué:** `jobbot.db` es la única copia de las ofertas del usuario (D5) y los pasos de esquema no se pueden deshacer
  con SQLite. `VACUUM INTO` hace una copia coherente aunque haya WAL y no necesita herramientas externas.
- **Coste:** una copia por cada cambio de esquema (unos MB); se pueden borrar a mano cuando se compruebe que todo va bien.

### D33. Ofertas antiguas sin fuente ni ubicación (dic-2026)
- **Decisión:** el esquema v3 añade `fuente`, ubicación, salario, `encaje_rapido`, `cv_id`… como columnas opcionales.
  Las ofertas anteriores quedan con `NULL` ("desconocido"); no se rellenan adivinando.
- **Por qué:** inventar la fuente o la ubicación de datos viejos ensuciaría el radar; las que hagan falta se
  geocodificarán por ciudad (D28) cuando la web las muestre.

### D34. Acciones de `review` como servicios, con confirmación en la propia llamada (dic-2026)
- **Decisión:** `services/acciones.py` (`guardar_carta`, `descartar`, `enviada_a_mano`, `enviar`) sin `input()`; `review`
  y la futura API las llaman igual. `enviar` exige `confirmar=True` (literal) además de borrador preparado y email.
- **Por qué:** la web no puede depender de una consola interactiva; y un envío por defecto, o con un valor "verdadero"
  cualquiera, rompería D2. Así la API tendrá que pedir la confirmación explícita al usuario.

### D35. El CV maestro vive también en la tabla `cvs` (dic-2026)
- **Decisión:** al arrancar los comandos, `sincronizar_maestro()` copia `cv_base.json` a la fila `origen = 'maestro'`
  (confirmado y por defecto si no hay otro). `cv_base.json` sigue siendo la fuente de verdad del maestro (`sync-cv`).
  Cada borrador guarda `cv_id`.
- **Por qué:** prepara D29 (varios CVs) sin romper la CLI, que sigue leyendo el archivo; y deja constancia de con qué CV
  se preparó cada candidatura.

---

## Fase W1 (API y radar)

### D36. La API solo escucha en 127.0.0.1 hasta que haya login (dic-2026)
- **Decisión:** `py jobbot.py web` arranca FastAPI en `127.0.0.1` sin opción de cambiar el host. Sin autenticación hasta
  W5.
- **Por qué:** la API puede enviar correos (con confirmación) y lee CV, cartas y ofertas; expuesta en la red local o en
  internet sin login sería un agujero. Limitarla a este equipo cuesta cero y se quita cuando llegue el login.

### D37. Deduplicar el radar por (fuente, id externo) y huella sin parámetros de seguimiento (dic-2026)
- **Decisión:** una oferta de Adzuna ya guardada se reconoce por `fuente + id_externo`; además, su URL se guarda sin la
  query (`?se=…&utm_…`), que cambia en cada llamada, para que la huella sea estable.
- **Por qué:** sin esto, cada ejecución del radar volvería a guardar las mismas ofertas como nuevas.

### D38. Estado `nueva` y guardado por lotes para el radar (dic-2026)
- **Decisión:** lo que trae el radar entra como `nueva` (vista, sin analizar), con el encaje rápido y sus razones en
  `motivo`. Se guarda en una sola transacción y se regenera `ofertas.html` una vez por búsqueda, sin escribir
  `registro.csv`.
- **Por qué (tiempo):** guardar una a una cientos de ofertas regeneraba el HTML cientos de veces; y `registro.csv` es el
  historial de eventos (enviada, descartada…), no un volcado del radar.
- **Analizar:** `pipeline.analizar()` puntúa con el modelo una oferta guardada y la clasifica como `scan` (apta / falta
  descripción / descartada), conservando lo que dice la fuente (empresa, enlace, coordenadas…).

### D39. No guardar salarios estimados como si fueran de la oferta (dic-2026)
- **Decisión:** si Adzuna marca el salario como estimado (`salary_is_predicted`), no se guarda.
- **Por qué:** sería mostrar como dato de la empresa algo que es una predicción de un tercero.

### D40. Errores de la API: 404 / 400 / 422 / 502, y tareas que no tumban el servidor (dic-2026)
- **Decisión:** `db.NoEncontrado` → 404; `ValueError` → 400; validación de Pydantic → 422; fallo de Adzuna → 502. Las
  tareas en segundo plano capturan también `SystemExit` (p. ej. faltan credenciales de Gmail) y quedan en `error`.
- **Por qué:** la interfaz necesita distinguir "no existe" de "dato mal puesto" y de "el servicio externo falló"; y un
  `sys.exit` pensado para la CLI no puede matar el hilo sin dejar rastro.

### D41. Identidad visual de la web: papel de mapa, tinta azul y escala de encaje de un solo tono (dic-2026)
- **Decisión:** fondo gris verdoso de papel de mapa (`#eef2f0`), texto en tinta azul oscura (`#18324a`) y el encaje en
  una escala de un solo tono, de azul pálido a ultramar (`#d3dde9` → `#1b3e99`). Ocre solo para avisos y huecos, rojo
  solo para descartar. Marcadores en forma de anillo de radar; fuente Geologica servida desde el propio paquete.
- **Por qué:** el mapa es la pieza central y la escala tiene que leerse sobre él sin competir con las teselas; un solo
  tono se distingue también con daltonismo (rojo/verde no). Servir la fuente localmente evita pedir nada a Google (D23).
- **Descartado:** semáforo rojo/amarillo/verde (accesibilidad y ruido sobre el mapa) y un tema oscuro por defecto.

### D42. La interfaz se compila y la sirve el mismo FastAPI (dic-2026)
- **Decisión:** `npm run build` deja la SPA en `jobbot/web/static/` y FastAPI la sirve: archivo si existe, si no
  `index.html`; `/api/...` inexistente da 404. Sin compilar, `/` explica cómo hacerlo.
- **Por qué (recursos y despliegue):** un solo proceso y un solo puerto, sin CORS ni Nginx, y el mismo arranque en local
  y en Railway/Render. La carpeta compilada no va a git: en el despliegue se compila en el build.
- **Cuesta:** hace falta Node para compilar; en desarrollo se usa `npm start` con proxy.

### D43. Cliente de la API generado desde OpenAPI (dic-2026)
- **Decisión:** `ng-openapi-gen` genera tipos y funciones a partir del esquema de FastAPI; el `operationId` es el
  nombre de la función Python.
- **Por qué (tiempo y errores):** los modelos de Pydantic son la única fuente de verdad; si cambia un campo, la interfaz
  deja de compilar en vez de fallar en ejecución. Nombres estables y legibles (`listarOfertas`) en vez de los largos por
  defecto.
- **Cuesta:** tras tocar rutas o esquemas hay que ejecutar `npm run api`.

### D44. Teselas configurables y atribución siempre visible (dic-2026)
- **Decisión:** `MAPA_TESELAS` y `MAPA_ATRIBUCION` en `.env` (por defecto OpenStreetMap); la API los da en
  `/api/config`. La atribución y el zoom van a la izquierda para que la ficha no los tape.
- **Por qué:** los servidores de OSM aceptan uso ligero pero no tráfico de una web pública; así se cambia de proveedor
  (MapTiler, Stadia…) sin tocar código. La atribución es obligatoria en sus licencias.

### D45. El radar enseña por defecto solo las ofertas activas (dic-2026)
- **Decisión:** la vista inicial filtra `activas` (ni descartadas ni enviadas) y el mapa pide como mucho 1000 ofertas
  de la zona visible, ordenadas por encaje; las remotas van en una tira aparte y las que no tienen coordenadas se
  cuentan con un botón para situarlas.
- **Por qué (rendimiento y uso):** lo que ya está decidido solo estorba en el mapa; limitar a la zona visible mantiene
  la respuesta rápida aunque la base crezca. La agrupación (markercluster 1.5, compatible con Leaflet 1.9) evita miles
  de marcadores superpuestos.


---

## Fase W3 (varios CVs)

### D46. El CV es un parámetro, no un global; solo se usan CVs confirmados (dic-2026)
- **Decisión:** `domain/cv.py` (`valid_skills`, `valid_adjacent`, `cv_for_tailor`, `compose_perfil`…) y `render_cv` reciben
  el CV como argumento opcional; sin él usan el maestro (`CV`), así la CLI y los tests antiguos siguen igual.
  `pipeline.preparar(id, cv_id)` y `POST /api/ofertas/{id}/preparar {cv_id}` eligen el CV; sin `cv_id` se usa el
  predeterminado. Un CV nuevo o editado queda `confirmado = 0` y no se puede usar (ni como predeterminado ni en una
  búsqueda) hasta que el usuario lo confirme. El maestro solo cambia con `sync-cv`; no se borra ni se edita desde la API;
  un CV con borradores o búsquedas no se borra (no se podrían rehacer).
- **Por qué:** las reglas anti-invención del CV valen para cualquier CV si los filtros usan el CV elegido y no
  el maestro. La confirmación es la garantía de que nada entra en una candidatura sin el visto bueno del usuario (D29).
  Se comprueba el CV **antes** de lanzar la tarea, para no gastar el modelo en un 400.
- **Descartado:** un CV global que se cambia con una variable (no es seguro con tareas en hilos) y dejar usar CVs sin
  confirmar con un aviso.
- **Cuesta:** `render_cv` y el pipeline tienen un argumento más; el predeterminado se crea si falta (`para_preparar`).

### D47. Importar un CV: el modelo lo convierte y Python comprueba que no inventó nada (dic-2026)
- **Decisión:** `POST /api/cvs/importar` (texto) y `/api/cvs/importar-archivo?nombre=` (el cuerpo son los bytes del
  archivo) lanzan una tarea: `infra/cv_archivo.py` saca el texto (TXT/MD, PDF con texto vía `pypdf`, DOCX leyendo el zip
  con la biblioteca estándar; máx. 5 MB) → `SYSTEM_IMPORT` lo pasa al formato de `cv_base.json` →
  `domain/cv_import.normalizar()` quita lo que **no aparece en el texto original** (competencias, y el email, LinkedIn y
  GitHub si no están literalmente) y avisa de lo dudoso (empresas, falta de nombre o perfil). Resultado: un CV
  `origen = 'subido'`, sin confirmar, y la lista de avisos.
- **Por qué:** es el mismo principio que en el resto del proyecto: el modelo propone, Python verifica. Un CV con una competencia
  inventada acabaría en una carta enviada a una empresa. Subir el archivo como cuerpo crudo evita añadir
  `python-multipart`; DOCX con `zipfile` evita `python-docx`: cero dependencias nuevas.
- **Descartado (por ahora):** OCR / modelo con visión para PDF escaneados o "impresos a imagen" como el maestro (hay que
  elegir motor: Tesseract exige instalarlo y la visión de Anthropic no la tiene Ollama). Si no hay texto, la API dice que
  se pegue a mano.
- **Cuesta:** una llamada al modelo (~4000 tokens de salida como máximo) por CV importado; la validación por texto puede
  quitar una competencia legítima escrita de otra forma, y el usuario la añade en la revisión.

### D48. El PDF y el correo llevan los datos del CV con el que se preparó (dic-2026)
- **Decisión:** el PDF se llama `CV_<nombre-del-CV>.pdf` y `send_mail` usa los datos de contacto del CV guardado en
  `cv_id` del borrador (el maestro si no hay), y el nombre real del PDF como adjunto. `ofertas.html` busca `CV_*.pdf`.
- **Por qué:** con varios CVs, un correo con el nombre y el email del maestro y el PDF de otro sería un error grave.
- **Cuesta:** los borradores antiguos conservan `CV_Fabio_Dimonie.pdf`; siguen funcionando por el patrón `CV_*.pdf`.

### D49. OCR local con Tesseract para CVs escaneados (dic-2026)
- **Decisión:** si un PDF no tiene capa de texto (menos de 80 caracteres), `infra/cv_archivo.py` renderiza cada página a
  300 dpi con `pypdfium2` y la lee con `tesseract.exe` por `subprocess` (`stdin` -> `stdout`, `OCR_IDIOMAS=spa+eng`).
  También admite PNG/JPG. Máximo 4 páginas y 60 s por página. `TESSERACT_CMD` en `.env` fija la ruta; si no, busca en
  el PATH y en `C:\Program Files\Tesseract-OCR`. El OCR se hace dentro de la tarea, no en la petición.
- **Por qué (privacidad, coste y despliegue):** el CV no sale del equipo ni cuesta por llamada, y funciona con Ollama.
  Solo se añade `pypdfium2` (sin `pytesseract`: una llamada a un ejecutable no necesita envoltorio).
- **Descartado:** visión de Anthropic (mejor con dos columnas, pero cuesta, exige `LLM_PROVIDER=anthropic` y envía el
  CV a una API) y RapidOCR (~100 MB de modelos y `onnxruntime`). Se puede añadir la visión como segundo motor si el
  OCR local da mala calidad con algún CV.
- **Cuesta:** hay que instalar Tesseract (con `spa` y `eng`) en cada equipo y en el Dockerfile de W5; en CVs de dos
  columnas el orden del texto puede salir mezclado, por eso el CV importado sigue sin confirmar y con avisos (D47).

### D50. Importar un CV más rápido en local: modelo ligero, contexto justo y OCR en paralelo (dic-2026)
- **Decisión:** `IMPORT_MODEL` (por defecto `SCORE_MODEL`: `qwen2.5:7b` con Ollama, Haiku con Anthropic) convierte el CV,
  con `max_tokens = 2500` y un `num_ctx` calculado para esa llamada (texto/3 + respuesta, mínimo 4096). El OCR baja a
  200 dpi y lee las páginas en paralelo, un proceso de Tesseract por página. La tarea informa de cada fase y la
  página «Mis CVs» la muestra.
- **Por qué (tiempo):** medido en este equipo (Ollama en CPU, sin VRAM) con un CV de dos páginas: OCR 16 s → 5 s
  (mismo texto en la prueba); conversión con `qwen2.5:14b` y contexto 8192 ~140 s → `qwen2.5:7b` y 4096 ~70-95 s. Pasar un
  CV a JSON es copiar, no redactar: el modelo pequeño basta y `normalizar()` (D47) sigue quitando lo que no esté en el
  texto.
- **Descartado:** importar con Anthropic aunque el resto vaya en local (más rápido, pero el CV saldría a una API; queda
  como opción poniendo `IMPORT_MODEL` y `LLM_PROVIDER`) y bajar a `spa` solo en el OCR (no cambia el tiempo).
- **Cuesta:** sigue tardando más de un minuto en CPU. Si `num_ctx` cambia entre llamadas, Ollama recarga el modelo
  (~20-30 s la primera vez tras preparar una carta con otro contexto).

### D51. Adaptación rápida: CV + oferta sin pasar por el radar (dic-2026)
- **Decisión:** `POST /api/adaptar-rapido` (tarea) con un CV confirmado (`cv_id`) **o** el texto de un CV, y la oferta
  (texto o URL); empresa y puesto opcionales. Devuelve carta, huecos, avisos y competencias destacadas; el PDF queda en
  `data/salidas/rapido/<id>/` y se descarga en `/api/adaptar-rapido/{id}/cv.pdf` (id comprobado con una regex). La
  oferta no se guarda en `ofertas` ni el CV pegado en `cvs`. `pipeline.generar()` es la misma generación que
  `preparar`, con los mismos filtros anti-invención.
- **Por qué:** sirve para probar jobbot o para una oferta suelta sin configurar búsquedas ni CVs (PLAN_WEB 2.5).
  Un CV pegado no lo ha revisado nadie (D29): se permite porque no se guarda ni se envía nada, pero el resultado lleva
  `cv_revisado = false`, los avisos de `normalizar()` (D47) y un aviso visible para que se compruebe el PDF.
- **Además:** `SYSTEM_TAILOR` deja de suponer que el candidato es el del CV maestro y que el CV está en español: el
  nombre sale del CV y la frase del perfil se escribe en el idioma del CV (columna `idioma`). Sin esto, preparar con otro
  CV (D46) escribía la carta en nombre equivocado.
- **Descartado:** obligar a importar y confirmar el CV antes (más seguro, pero contradice "sin configurar nada") y
  puntuar la oferta (otra llamada al modelo; aquí la pregunta es cómo presentarse, no si encaja).
- **Cuesta:** con un CV pegado son dos llamadas al modelo (convertir + redactar): en local, varios minutos. Las carpetas
  de `data/salidas/rapido/` no se borran solas.

### D52. Cancelar la adaptación rápida (cancelación cooperativa) y su optimización pendiente (dic-2026)
- **Decisión:** `POST /api/tareas/{id}/cancelar` marca la tarea como `cancelada` al momento y la interfaz libera el
  formulario. El hilo no se puede matar en Python: se detiene en su siguiente `informar()` (que lanza
  `tareas.Cancelada`), es decir, antes del siguiente paso. `_cerrar()` solo cierra una tarea `en_curso`, así que un
  resultado que llegue después de cancelar se descarta. Solo se cancelan `adaptar_rapido` e `importar_cv`
  (`tareas.CANCELABLES`): cortar el radar o el scan de Gmail a medias podría dejar un lote a medio guardar.
- **Por qué:** con Ollama en CPU una adaptación con CV pegado tarda varios minutos (D50) y el usuario tiene que poder
  rendirse sin esperar ni recargar.
- **Descartado:** matar el hilo o lanzar la tarea en un proceso aparte para poder terminarlo (más complejo, y un proceso
  muerto a mitad de una escritura en SQLite es peor que esperar).
- **Cuesta:** la llamada al modelo que ya está en marcha **sigue hasta terminar** (Ollama sigue ocupando la CPU) y su
  resultado se tira; si se cancela durante la redacción, la carpeta de `data/salidas/rapido/` puede quedar creada.
- **Pendiente (optimización de la adaptación rápida):**
  1. Cortar de verdad la llamada al modelo: con Ollama, `stream: true` y cerrar la conexión al cancelar (Ollama aborta
     la generación al cerrarse la petición); con Anthropic, cerrar el stream.
  2. Con un CV pegado son dos llamadas (convertir + redactar): juntarlas en una sola para CVs cortos, o cachear la
     conversión por huella del texto para no repetirla si se adapta el mismo CV a varias ofertas.
  3. Que el modelo de redacción no recargue el contexto: usar el mismo `num_ctx` en conversión y redacción, porque Ollama
     recarga el modelo si cambia (~20-30 s, D50).
  4. Limpiar `data/salidas/rapido/`: borrar las adaptaciones de más de N días (con confirmación o configurable, porque
     son archivos del usuario).
  5. Medir con Ollama real y un CV de verdad antes de elegir; hoy solo hay medidas con CVs ficticios.

### D53. La lista de ofertas es la vista principal y el mapa la secundaria (dic-2026)
- **Decisión:** la interfaz pasa de "un mapa con una lista de lo que se ve en él" (D41-D45) a dos vistas: **Ofertas**
  (`/`, lista de todas las ofertas que cumplen los filtros) y **Mapa** (`/mapa`). Los filtros (texto, búsqueda, estado,
  encaje) y la oferta abierta van en la URL (`?q=&busqueda=&estado=&min=&oferta=`), así se comparten entre las dos
  vistas, sobreviven a una recarga y el botón "Ver en el mapa" de una oferta lleva al mapa con ella elegida. La ficha es
  un panel lateral en las dos; en pantallas estrechas ocupa la pantalla entera con "Volver" (antes tapaba el mapa).
  Búsquedas y Adaptación rápida salen del menú y se abren desde **Herramientas** (`/herramientas`); sus rutas siguen
  funcionando. Es un cambio de funcionamiento: el estilo visual (D41) se mantiene; la maqueta de `preview/` es solo un
  boceto de concepto.
- **Por qué:** con el mapa como entrada, la lista solo enseñaba la zona visible: las ofertas sin coordenadas (las de
  Gmail, a menudo las mejor puntuadas) y las remotas quedaban fuera o en una franja aparte. Lo que más se hace es
  repasar ofertas por encaje, y eso es una lista; el mapa sirve para mirar por zonas.
- **Descartado:** guardar los filtros en un servicio en memoria (se pierden al recargar y no se pueden compartir) y
  una sola página con interruptor lista/mapa (mezcla la carga por zona del mapa con la paginación de la lista).
- **Cuesta:** dos páginas que comparten filtros y ficha; la lista necesita paginación y filtros nuevos en la API
  (ubicación, nivel de encaje), que llegan en R2.

### D54. Ubicación normalizada y filtros de la lista en un solo sitio (dic-2026)
- **Decisión:** `domain/lugares.py` deduce de cada oferta la **ciudad** (sin región, código postal ni "remoto"; alias
  como "Pozuelo de Alarcón" → "Pozuelo"; un distrito cuenta como su ciudad solo si la fuente dice de cuál es), el
  **país** y la **modalidad** (presencial / híbrido / remoto; columna nueva, y `remoto` se mantiene a juego).
  `storage.fila_oferta` lo aplica a toda oferta que se guarda, venga de Adzuna, Gmail o pegada, sin llamar al modelo.
  Las ofertas anteriores se rellenan con un paso de migración en Python (los pasos de `MIGRACIONES` pueden ser
  funciones). `storage.Filtros` + `construir_filtro` traducen los filtros a SQL en un solo sitio, que usan
  `GET /api/ofertas` y `GET /api/ofertas/ubicaciones` (y usará `/puntos`): ciudad y país repetibles, `sin_ubicacion`,
  `remoto=1` (suma las remotas), `hibrido=1` (se queda con las híbridas), nivel de encaje, texto también en la
  descripción. "El encaje" es la puntuación del modelo si la hay y, si no, el encaje rápido, en filtro, orden y
  contadores (antes el filtro y el orden usaban órdenes distintos). "Más recientes" ordena por `publicada` (si falta,
  por la fecha de alta). El encaje rápido guarda las competencias que vio (`encaje_competencias`) para las tarjetas.
- **Por qué:** filtrar por varias ciudades exige que "Madrid", "MADRID (Híbrido)" y "Madrid, Comunidad de Madrid" sean
  la misma; si la lista, los contadores y el mapa construyeran su SQL por separado, acabarían contradiciéndose.
  Deducirlo en Python es gratis y funciona igual con Ollama.
- **Descartado:** pedir ciudad y modalidad al modelo (cambia el prompt y no sirve para Adzuna ni el radar);
  `construir_filtro` en `services/` (es SQL: va en `infra/`); agrupar el área metropolitana en su ciudad (Getafe va
  aparte, es más predecible); un mapa de alias editable desde la web (llega con Ajustes, W4).
- **Cuesta:** la detección por palabras falla en textos raros (queda `NULL` y la oferta sale en "Sin ubicación"); en la
  descripción solo cuentan palabras claras ("remote team" en inglés no hace remota una oferta); las listas de alias y
  distritos hay que ampliarlas a mano. `min_encaje` sigue en la API (la interfaz ya no lo usa).
- **Interfaz (M2):** la lista vive en `/ofertas` (`/` redirige). `FiltrosService` es lo único que escribe la URL
  (`?ciudad=&pais=&remoto=1&hibrido=1&sin_ubicacion=1&encaje=&q=&orden=fecha&busqueda=&estado=&oferta=`); los
  valores por defecto no aparecen (sin `encaje` = alto y medio). Botones de ubicación: países si hay más de uno, las
  8 ciudades con más ofertas (y las elegidas) y el resto en "Más ciudades", con buscador. En pantallas estrechas
  solo se ve el buscador y un botón "Filtros" (con cuántos hay puestos) que despliega el resto. El texto espera 300 ms; cada
  consulta lleva número de petición y se descarta la respuesta de una anterior. Los colores del encaje pasan a ser
  los tres niveles (antes cortaban en 80/60/40, D41), para que el color diga lo mismo que el filtro.

### D55. Más fuentes de ofertas sin Gmail: Jooble la primera (dic-2026)
- **Decisión:** la web debe traer ofertas de varios sitios sin pasar por Gmail. Cada fuente es un conector en
  `infra/fuentes/` con la forma de `adzuna.py` y el mismo formato de oferta; cada búsqueda elige sus fuentes. Fase F, tras
  M1: F1 detectar la misma oferta en dos fuentes (por empresa + puesto + ciudad, no solo por URL) y varias fuentes por
  búsqueda; F2 **Jooble** (API con clave gratuita; cubre Irlanda, que Adzuna no tiene); F3 páginas de empleo de
  empresas elegidas (Greenhouse, Lever, Ashby…). Las condiciones de cada API se comprueban antes de implementarla.
- **Por qué:** Gmail depende de alertas truncadas de terceros; las APIs oficiales dan ofertas con empresa, enlace y
  ubicación sin coste de modelo (el encaje rápido es gratis). La ubicación normalizada (D54) vale para todas.
- **Descartado:** scraping de LinkedIn, InfoJobs o Indeed (D27). InfoJobs (API oficial con registro), Careerjet y los
  portales de remoto (Remotive, Arbeitnow…) quedan como siguientes candidatos.
- **Cuesta:** los agregadores suelen dar solo un fragmento de la descripción (la oferta entra con encaje rápido y hay
  que completarla para preparar la carta) y casi ninguno trae coordenadas (pesa más la geocodificación, M3).

### D56. Geocodificación por ciudad, sin tope y lanzada sola (M3, dic-2026)
- **Decisión:** `radar.ubicar` agrupa las ofertas sin coordenadas (no remotas ni descartadas) por (ciudad, país) y hace
  una consulta por grupo, sin el tope de 50. La ciudad es la normalizada (D54) o, si no la hay, el texto de la ubicación;
  el país, el de la oferta o el de la búsqueda que la trajo. Sigue la caché `geocache` (también los "no encontrado") y
  Nominatim a 1 petición/s con User-Agent propio (D28). La web la lanza **en la misma tarea**, al terminar una búsqueda
  del radar, un scan de Gmail, una oferta pegada o una descripción completada; si ya hay una pasada en curso, la nueva
  devuelve `en_curso` y la que corre da otra vuelta para recoger lo que acaba de llegar. Un fallo al ubicar se avisa
  sin estropear lo ya hecho.
- **Por qué:** una ciudad con 40 ofertas es una sola petición (antes, hasta 50 por pasada y repetidas); el usuario no
  tiene que acordarse de pulsar "Situar en el mapa". En la misma tarea porque una tarea aparte seguiría escribiendo en
  la base después de que el que la lanzó diera por terminado el trabajo (y en los tests, después de soltar la base temporal).
- **Descartado:** geocodificar al guardar cada oferta (frenaría el radar 1 s por ciudad nueva dentro de la
  transacción); una cola o un hilo permanente (D20).
- **Cuesta:** la tarea de la búsqueda o del scan tarda algo más la primera vez que aparecen ciudades nuevas (1 s cada
  una); después todo sale de la caché. Los tests parchean el geocodificador para que nunca salga a la red (`conftest.py`).

### D57. El mapa pide puntos, no ofertas, y carga Leaflet solo al abrirse (M4, dic-2026)
- **Decisión:** `GET /api/ofertas/puntos?bbox=&<filtros de la lista>` devuelve solo `{id, lat, lon, encaje, nivel,
  titulo}` de las ofertas con posición de la zona visible, con los mismos filtros que la lista (`construir_filtro`),
  `total` y `truncado`. Tope de 2000 (`app.TOPE_PUNTOS`): si hay más, salen las de mejor encaje y el mapa avisa "Acerca el
  mapa para ver todas". La ficha se pide aparte al pulsar un punto. Los puntos dicen el nivel también con la forma (alto
  relleno, medio a medias, bajo hueco), no solo con el color. Los estilos de Leaflet y markercluster salen del CSS global:
  van en `leaflet.css` (`angular.json`, `inject: false`), que el componente del mapa pide al arrancar junto con Leaflet;
  los puntos y grupos van en `mapa.component.css`.
- **Por qué:** el mapa pedía hasta 1000 ofertas completas (descripción incluida) en cada movimiento; ahora unos cientos
  de bytes por punto. La lista no paga nada del mapa (antes cargaba 11 kB de CSS de Leaflet en todas las páginas).
- **Descartado:** `circleMarker` en canvas (lo propone el plan): con markercluster los iconos de siempre funcionan y
  el grupo ya limita cuántos hay en el DOM; se revisa si se notan lentos. Agrupar en el servidor
  (`/api/radar/resumen`, que se mantiene) hasta que haya varios miles de puntos por zona. Las teselas siguen en `.env`
  (`MAPA_TESELAS`, `MAPA_ATRIBUCION`) hasta Ajustes (W4).
- **Cuesta:** con más de 2000 ofertas en la zona no se ven todas hasta acercar el mapa; el CSS de Leaflet es una
  petición más la primera vez que se abre el mapa.

### D58. e2e con Playwright de Python dentro de pytest y presupuesto de tamaño (M5, dic-2026)
- **Decisión:** la prueba de extremo a extremo (`tests/test_e2e.py`: filtrar Madrid en la lista → Mapa con los mismos
  puntos → volver → "Mapa" de una tarjeta → su punto marcado y su ficha abierta) va en pytest con el Playwright de
  Python, que ya es dependencia (PDF del CV). Arranca uvicorn en un hilo con base temporal y corta en el navegador toda
  petición que no vaya a ese servidor (teselas incluidas). Se omite si falta la interfaz compilada o Chromium. El
  presupuesto `initial` de `angular.json` baja a 400 kB (aviso) / 450 kB (error): hoy son unos 325 kB y Leaflet sumaría
  casi 200, así que si alguien lo importa fuera del mapa, la build falla. Al entrar con `?oferta=` antes de tener los
  puntos, el mapa recuerda la oferta y la saca de su grupo en cuanto llega su punto.
- **Por qué:** una sola herramienta y un solo comando (`py -m pytest`); sin instalar Playwright de Node ni otro runner.
- **Descartado:** `@playwright/test` en `frontend/` (otra instalación de navegadores y otro comando); comprobar el
  tamaño con `--stats-json` y un script (el presupuesto ya lo hace sin código).
- **Cuesta:** la e2e prueba la interfaz **compilada**: tras cambiar el frontend hay que `npm run build` antes de
  `py -m pytest`, o prueba la versión anterior. Tarda unos 7 s.

### D59. Jooble como segunda fuente y la misma oferta de dos fuentes, una sola vez (F1-F2, dic-2026)
- **Decisión:** conector `infra/fuentes/jooble.py` sobre la API REST de Jooble (`POST {JOOBLE_URL}` con la clave en la
  ruta). Jooble da **una clave por país** (la de es.jooble.org, ofertas de España), gratis y con 100 peticiones al día
  cada una: `JOOBLE_CLAVES=es:clave,ie:clave` en `.env`, y una sola petición de 50 ofertas por búsqueda. Solo trae un
  fragmento de la descripción (las ofertas entran con información baja: hay que completarlas para la carta), el salario
  como texto (va a la descripción, no a `salario_min/max`) y ninguna coordenada (las sitúa D56). Cada búsqueda elige
  sus fuentes (`fuentes`, en la web y con `radar --fuentes`); se consultan en orden fijo, Adzuna primero, y una fuente
  que falla o no cubre el país no para las demás (el resumen lleva `errores`; si fallan todas, error). La misma oferta
  en dos fuentes se reconoce por `text.identidad` (empresa + puesto + ciudad, sin tildes, mayúsculas ni forma jurídica)
  y se queda la primera. `FuenteError` es el error común de las fuentes (502 en la API).
- **Por qué:** Jooble cubre Irlanda, que Adzuna no tiene, y otros portales que Adzuna no agrega. Adzuna primero porque
  trae descripción entera y coordenadas. Comparar por empresa + puesto + ciudad porque cada agregador da su propio
  enlace y su propio número.
- **Condiciones (comprobadas el 7-dic-2026):** la documentación de la API (help.jooble.org) no publica condiciones de
  uso propias ni exige logotipo; las condiciones generales de jooble.org prohíben volver a publicar su contenido sin
  permiso. Se usa como el resto de jobbot: **uso personal, en local**, enlazando a la oferta en Jooble y con "Vía
  Jooble" en la ficha. Antes de desplegar la web para más gente (W5) hay que pedirle a Jooble sus condiciones.
  No verificado sin clave real: si la clave de otro país se usa con `jooble.org/api/` o con `<país>.jooble.org/api/`
  (por eso `JOOBLE_URL` es configurable) y qué países devuelven ofertas.
- **Descartado:** varias páginas por búsqueda (gastaría el cupo de 100 al día); convertir el salario en números
  (llega por año, mes u hora según la oferta); comparar por URL entre fuentes (no coincide nunca).
- **Cuesta:** dos ofertas reales con la misma empresa, puesto y ciudad se quedan en una; una oferta que una fuente
  escribe con otra ciudad (o con la empresa abreviada) entra dos veces. F3 (páginas de empleo de empresas) queda pendiente.

### D60. Cada clave de Jooble va a la web de su país (dic-2026)
- **Decisión:** completa lo que D59 dejó sin verificar. Probado con una clave real de Irlanda: `POST
  https://ie.jooble.org/api/<clave>` responde 200 y `https://jooble.org/api/<clave>` responde 403. `JOOBLE_URL` pasa a
  ser `https://{pais}.jooble.org/api/{clave}`: cada búsqueda usa la web del país de su clave.
- **Por qué:** con una sola dirección para todas, como mucho funcionaba un país.
- **Cuesta:** nada; si alguien tenía `JOOBLE_URL` en `.env` con una dirección fija, debe quitarla o usar `{pais}`.

### D61. Páginas de empleo de empresas elegidas: Greenhouse, Lever, Ashby y Personio (F3, dic-2026)
- **Decisión:** lista propia de empresas vigiladas (tabla `empresas`, paso 6 de migración: nombre, plataforma, token,
  activa). Se añaden pegando la URL de su página de empleo; `ats.detectar` saca la plataforma y el token
  (`boards.greenhouse.io/<t>`, `jobs.lever.co/<t>` o `jobs.eu.lever.co/<t>`, `jobs.ashbyhq.com/<t>`,
  `<t>.jobs.personio.de|com`). `infra/fuentes/ats.py` lee sus APIs públicas sin clave (Greenhouse Job Board, Lever
  Postings, Ashby Job Posting y el XML de Personio): una petición por empresa, que trae todas sus ofertas. Solo se
  guardan las que cumplen alguna búsqueda activa (`filters.cumple_busqueda`): todas las palabras en el puesto o la
  descripción y al menos una en el puesto; con ciudad, la misma ciudad o remota en ese país (sin radio, no hay
  coordenadas); sin ciudad, el país; "solo remoto", remotas. Cada oferta va con la primera búsqueda que cumple (su CV
  puntúa el encaje). "Buscar ofertas nuevas" y `radar` consultan, tras las búsquedas, las empresas activas; cada una
  tiene también "Consultar ahora" (`POST /api/empresas/{id}/ejecutar`). Una empresa que falla no para las demás.
- **Por qué:** son las ofertas de primera mano, con descripción entera, de las empresas que más interesan; sin clave
  ni cupo. Filtrar con las búsquedas porque una empresa grande publica cientos de ofertas en todo el mundo. Lista
  propia (y no dentro de cada búsqueda) para no repetir una empresa en varias búsquedas.
- **Condiciones (7-dic-2026):** las cuatro APIs son públicas, hechas para que la empresa muestre sus ofertas en su web;
  Lever dice que lo publicado puede leerlo cualquiera. Ninguna publica límites concretos ni exige atribución. Se lee
  una vez por consulta, sin rastrear webs. No verificado sin probar en vivo: `id` en Ashby (si falta, se usa el final
  de `jobUrl`), `createdAt` en Lever y el host `.com` de Personio.
- **Descartado:** Workable, SmartRecruiters, Teamtailor… (se añaden igual si hacen falta); guardar todas las ofertas
  de la empresa (llenaría la lista de ruido); una columna de empresas en cada búsqueda.
- **Cuesta:** una migración (con copia de la base antes, como todas). Sin búsquedas activas no entra nada (se avisa).
  Las palabras se buscan como palabras sueltas: "AI engineer" también encaja con "Engineer" + "AI" en la descripción.

### D62. Ajustes en la base, secretos cifrados; mandan sobre el `.env` (W4, dic-2026)
- **Decisión:** tabla `ajustes` (paso 7 de migración) con lo que el usuario configura: modelo y su clave, umbral,
  exclusiones, claves de Adzuna y Jooble, Gmail y teselas del mapa (lista en `docs/PLAN-W4.md`). Los secretos van
  cifrados con Fernet (`cryptography`); la clave es `JOBBOT_SECRET` o, si no existe, una generada en
  `data/clave_ajustes`. Orden: Ajustes > `.env` > valor por defecto, leído al usarlo (no al importar). La API nunca
  devuelve un secreto: solo si está puesto, sus 4 últimos caracteres y de dónde sale.
- **Por qué:** objetivo de W4 (configurar sin tocar `.env`) y base de W5/D22 (instancia desplegada, configuración en la
  base). Cifrar porque `data/copias/` guarda copias de la base que, si no, llevarían las claves en claro. Que manden los
  Ajustes para que lo que se cambia en la web se note, sin romper el `.env` de hoy.
- **Descartado:** base sin cifrar; que la web reescriba `.env`; que el `.env` mande.
- **Cuesta:** una dependencia (`cryptography`, que ya llegaba de forma indirecta), una migración y cambiar los módulos
  que leían constantes de `config`. Si se pierde la clave hay que volver a escribir los secretos.

### D63. La API solo acepta peticiones de la propia web (W4, dic-2026)
- **Decisión:** middleware que responde 403 si el `Host` no es `127.0.0.1` o `localhost`, y si una petición que cambia
  algo trae un `Origin` de otra web.
- **Por qué:** hasta el login (W5) cualquier página abierta en el navegador puede mandar peticiones a
  `127.0.0.1:8000` (CSRF) o llegar con otro nombre de host (DNS rebinding). Con Ajustes, eso permitiría cambiar
  `OLLAMA_URL` por un servidor ajeno y recibir el CV y las ofertas.
- **Descartado:** un token por sesión (llega con el login de W5); no proteger nada.
- **Cuesta:** poco; al desplegar (W5) la lista de hosts permitidos pasa a configurarse.

### D64. Inglés con el i18n oficial de Angular, una sola compilación (W4, dic-2026)
- **Decisión:** `@angular/localize`; textos marcados con `i18n` y `$localize`; traducción en
  `src/locale/messages.en.json`; el idioma se carga al arrancar (`loadTranslations`) y cambiarlo recarga la página.
- **Por qué:** sin librerías de terceros, extracción automática de textos (`ng extract-i18n`) y plurales ICU. Una sola
  compilación para que FastAPI siga sirviendo una única carpeta. Español e inglés porque el objetivo es Irlanda y Suiza.
- **Descartado:** Transloco (dependencia externa; cambia sin recargar, que aquí no hace falta); diccionario propio
  (sin extracción ni plurales); una compilación por idioma (dos carpetas y rutas `/es` y `/en`).
- **Cuesta:** marcar todos los textos de las plantillas; los mensajes de error del servidor siguen en español.

### D65. Lo que la API devuelve para leer en la interfaz va como datos, no como frase (W4.4, dic-2026)
- **Decisión:** cada paso de `GET /api/primeros-pasos` trae `variante` (cuál de sus textos toca: `sin_clave`,
  `ejemplo`, `hay`…) y `valores` (lo que va dentro: URL, nombre del CV, número); la interfaz escribe título y detalle en
  su idioma (`primeros-pasos/textos.ts`). `titulo` y `detalle` siguen llegando en español y son el respaldo si llega una
  variante que la interfaz no conoce. El idioma se elige sin preguntar: el guardado en el navegador o, si no hay, inglés
  solo si el navegador lo prefiere.
- **Por qué:** con D64 la traducción vive en la interfaz; si el servidor manda frases hechas, el inglés se queda a
  medias. Pasar el idioma a la API obligaría a traducir también en Python, con un segundo sistema de traducciones.
- **Descartado:** `?idioma=` en la API con textos en Python; dejar Primeros pasos en español.
- **Cuesta:** un texto nuevo de un paso se añade en los dos lados (servicio y `textos.ts`). Los errores y avisos del
  servidor (Gmail, fuentes, tareas) siguen en español, como dice D64.

### D66. Ollama atiende una llamada a la vez, con turno entre procesos (dic-2026)
- **Decisión:** `llm/cola.turno()` envuelve cada llamada a Ollama: un `threading.Lock` para los hilos de la web y un
  cerrojo de archivo (`data/ollama.lock`, `msvcrt`/`fcntl`) para la web y la CLI a la vez. El turno es por llamada, no
  por tarea. Quien espera lo avisa una vez ("Esperando turno…", en los mensajes de la tarea y en la ficha) y, mientras
  espera, llama al `informar` de su tarea para poder cancelarse. Anthropic no pasa por el turno.
- **Por qué:** en CPU, dos llamadas a la vez no acaban antes: se reparten los núcleos y Ollama carga dos modelos en
  memoria (puntuar y redactar usan modelos distintos). Se vio un "Preparar" de 7 minutos y otro que acabó en un 500 de
  Ollama mientras "Leer alertas" puntuaba correos. Por llamada, un "Preparar" espera solo a la oferta en curso del scan,
  no al scan entero. Un cerrojo de archivo lo suelta el sistema si el proceso muere: no quedan turnos colgados.
- **Descartado:** una cola de tareas entera (un scan largo bloquearía "Preparar" durante minutos); `OLLAMA_NUM_PARALLEL`
  (no evita que dos modelos compitan por la CPU); cerrojo solo en el proceso (no cubre `scan` en consola con la web).
- **Cuesta:** quien llega segundo espera la llamada en curso (hasta unos minutos con un modelo de 14B en CPU); el
  archivo `data/ollama.lock` queda en `data/` (vacío, ignorado por git).

### D67. Un grupo del mapa que el zoom no separa abre una lista, no la espiral (dic-2026)
- **Decisión:** el mapa desactiva la espiral de markercluster (`spiderfyOnMaxZoom: false`, `zoomToBoundsOnClick:
  false`). Al pulsar un grupo: si sus ofertas están en puntos distintos, acerca; si comparten punto (o ya no hay más
  zoom), abre una lista sobre el mapa ("N ofertas en este punto"), ordenada por encaje, con la elegida marcada; sigue
  abierta al elegir ofertas y se cierra al cambiar el zoom. Llegar desde la lista a una oferta de ese punto abre la
  misma lista. Además, `pintar()` solo toca los marcadores que cambian y `marcar()` solo los dos afectados, y el mapa
  va en su propia capa (`isolate`) para que los controles de Leaflet no tapen la ficha en el móvil.
- **Por qué:** las ofertas se sitúan por ciudad (D56): todas las de Madrid caen en el mismo punto. La espiral con 60
  ofertas salía ilegible y se cerraba al elegir una: abrir la ficha cambia el tamaño del mapa, se piden otra vez los
  puntos y el repintado (`refreshClusters` de todos) deshacía el grupo abierto.
- **Descartado:** dispersar los puntos alrededor de la ciudad (inventaría ubicaciones); quitar el mapa de la demo; un
  popup de Leaflet con HTML a mano (sin traducción ni Angular).
- **Cuesta:** `mostrar()` lee dos campos internos de markercluster (`__parent`, `_zoom`) para saber qué grupo de la
  oferta es "un solo punto"; si una versión nueva los cambia, se nota en el e2e.

### D68. Preparar en dos llamadas (CV con el modelo rápido, luego la carta) y Ollama con el modelo cargado (dic-2026)
- **Decisión:** `SYSTEM_TAILOR` se parte en `SYSTEM_CV` (frase del perfil, competencias, huecos; respuesta corta, con
  `SCORE_MODEL`) y `SYSTEM_CARTA` (la carta, con `CLAUDE_MODEL`). Las dos reciben el mismo mensaje (CV y luego la
  oferta). En la web, la tarea de Preparar adapta el CV, lo deja en la oferta y lanza la tarea `carta`; la ficha enseña
  el CV y luego "Escribiendo la carta…". Igual la Adaptación rápida (`carta_rapida`, cancelable). La CLI hace las dos
  seguidas (`generar`). Al rehacer, se borra el `carta.txt` anterior y un `pendiente` vuelve a `apta` hasta tener carta
  nueva; `enviar` rechaza un borrador sin carta. Además, cada llamada a Ollama pide `keep_alive` = `OLLAMA_KEEP_ALIVE`
  (30 min por defecto, variable del equipo).
- **Por qué:** en CPU (portátil sin GPU usable), Preparar con 14B tardaba ~5 min y el 57 % era leer el prompt; con
  Ollama por defecto el modelo se descarga a los 5 min y se pierde la caché del prompt. Medido con D68 (7B para el CV,
  14B para la carta): primera oferta, CV en 117 s y carta 251 s después; segunda oferta, CV en 69 s y carta 133 s
  después (antes, ~300 s sin ver nada). El CV, que es lo que más se espera, sale en 1-2 min y en local.
- **Descartado:** todo con 7B (carta más pobre); bajar `num_ctx` o recortar más la oferta (la carta pierde detalle);
  pasar el CV a Anthropic (coste y datos fuera del equipo); una sola llamada con streaming (no deja ver el PDF antes).
- **Cuesta:** dos llamadas en vez de una (con Anthropic, algo más de tokens: el CV y la oferta se mandan dos veces) y,
  la primera vez, más tiempo total (cargar dos modelos). Con `keep_alive`, los modelos ocupan RAM (≈ 5 + 9 GB) hasta 30
  min tras usarlos. El borrador queda un rato con CV y sin carta (`apta`), y la elección de competencias la hace el
  modelo pequeño (los filtros anti-invención siguen igual).

### D69. Lo que el usuario elige no se descarta solo, y «Para enviar» reúne lo preparado (dic-2026)
- **Decisión:** `completar` (pegar la descripción de una oferta) ya no descarta por el filtro duro ni por `MIN_SCORE`:
  la oferta queda `apta` con la descripción, la puntuación nueva y un aviso ("El filtro la habría descartado…"), sin
  preparar; el usuario decide. Los descartes automáticos de `scan` y del radar siguen igual. Una oferta descartada se
  puede recuperar desde su ficha (`acciones.recuperar`: `apta` si tiene descripción, `nueva` si es del radar sin
  analizar, si no `falta descripción`). Nueva sección **Para enviar** (`/enviar`, filtro `borrador`): las ofertas con
  CV preparado que no están enviadas ni descartadas, sin los filtros de encaje ni de ubicación. Además, `preparar` ya
  no pone la puntuación a 0 cuando la oferta no tenía.
- **Por qué:** se perdió una oferta elegida en el mapa: al pegar su descripción, el modelo local (7B) la puntuó 25 (y
  devolvió el esquema literal en `seniority`), `procesar_oferta` la descartó, se guardó sin la descripción y
  desapareció de la lista y del mapa (las descartadas no salen), sin forma de recuperarla en la web. El modelo pequeño
  puntúa con poca fiabilidad, y la elección del usuario debe pesar más que su nota. Aparte, `preparar` con
  `int(puntuacion or 0)` dejaba a 0 las ofertas del radar sin analizar, y el filtro de encaje por defecto (alto y
  medio) las escondía justo después de prepararlas.
- **Descartado:** bajar `MIN_SCORE` (dejaría pasar más ruido del scan); preparar siempre sin mirar la nota (gastaría
  el modelo de redacción sin avisar); quitar el filtro de encaje por defecto de Ofertas (lo pidió el rediseño, D54).
- **Cuesta:** una sección más en la cabecera; las ofertas completadas que no encajan quedan en `apta` hasta que el
  usuario las prepara o las descarta; el aviso del filtro sigue en la oferta aunque luego se prepare.

### D70. La nota del modelo solo descarta si leyó la oferta entera; senior, por el título (dic-2026)
- **Decisión:** en `procesar_oferta`, el umbral `MIN_SCORE` solo descarta si la oferta tiene descripción suficiente
  (`info = 'alta'`). Si el modelo solo vio el título, la empresa y la ciudad (las alertas de LinkedIn llegan
  truncadas), la oferta queda en `falta descripción` con su nota en el detalle, como orientación. `hard_reject` ya no
  descarta por la `seniority` que devuelve el modelo: solo por el título (senior, lead, principal, staff…) y por los
  años pedidos. Las ofertas que ya se habían descartado así (nota baja y sin descripción) se devolvieron a `falta
  descripción` con `acciones.recuperar`, tras copiar la base.
- **Por qué:** de 162 descartadas, 59 lo fueron por nota baja sin descripción, casi todas de Java junior o backend,
  justo el perfil. El modelo local (7B) daba 45 a un "Junior Java Developer" y 0 a otro igual, y razones como "senior
  role" en puestos junior. Con el título solo, la nota es una suposición. La `seniority` del modelo descartó un "Software
  Engineer III – Java – Mid Level"; el filtro del título acertaba en todos los casos revisados.
- **Descartado:** bajar `MIN_SCORE` (deja pasar ruido y no arregla los ceros); sumar el encaje rápido de Python como
  segunda opinión (otra regla más, que se puede añadir si hiciera falta).
- **Cuesta:** más ofertas en `falta descripción` para revisar a mano; para decidir si descartar por la nota se lee
  antes la web de la oferta (una petición más por oferta con nota baja) y, si la web trae la oferta entera, se vuelve a
  puntuar con ella (una llamada más al modelo: la nota del título no decide); una oferta senior cuyo título no lo dice
  solo se descarta si la descripción pide 3+ años.

### D71. Antes de preparar, comprobar que la oferta sigue publicada (dic-2026)
- **Decisión:** Preparar (web y CLI) abre primero la página de la oferta (`infra/disponibilidad.comprobar`, una
  petición sin reintentos) y decide con `domain/disponibilidad.veredicto`: 404/410 o una frase de "ya no disponible"
  (Adzuna: "este empleo ya no está disponible"; LinkedIn: "No longer accepting applications"; también en, de, fr,
  it, pt) → cerrada; 200 sin esas frases → abierta; 403, 429, 5xx o sin red → no se sabe. Cerrada: no se llama al
  modelo; la web lo dice en la ficha con «Descartarla» y «Preparar igualmente» (`forzar`), y la CLI la salta
  (`preparar --forzar`). No se sabe: se prepara con un aviso en la oferta ("míralo antes de enviar"). No cambia el
  estado de la oferta: decide el usuario.
- **Por qué:** muchas ofertas ya no estaban disponibles al ir a prepararlas, y cada una cuesta minutos de modelo local
  (o dinero con Anthropic). Comprobado a mano: Adzuna responde 410 con la frase; LinkedIn da 200 en las abiertas y a
  veces 429; Jooble bloquea siempre (403).
- **Descartado:** descartar sola la oferta cerrada (una frase mal leída la haría desaparecer, D69); comprobar todas en
  cada `scan` (miles de peticiones y bloqueos); la API pública de empleos de LinkedIn (no oficial).
- **Cuesta:** unos segundos más al preparar; con Jooble y a ratos LinkedIn no hay respuesta (se prepara con aviso); la
  frase de LinkedIn no se ha podido confirmar con una oferta cerrada real; las frases pueden cambiar si un portal
  cambia su página (los tests de `veredicto` fijan las conocidas). `add`, `completar` en la CLI y la adaptación
  rápida no comprueban: el texto lo acaba de pegar el usuario.

### D72. La demo, en la web y sin login; el uso real, en escritorio (dic-2026)
- **Decisión:** W5 se queda en Docker, modo demo (`JOBBOT_DEMO=1`) y la demo pública en Render, **sin login** (datos
  ficticios, respuestas pregrabadas, sin Gmail ni envío: no hay nada que proteger). Se quita "tu instancia en Railway".
  El uso real (el propio y el de otros) pasa a una app de escritorio en W6: ventana con `pywebview` (WebView2, que trae
  Windows 11) sobre el mismo FastAPI y la misma interfaz, empaquetada con PyInstaller o Nuitka; datos del usuario en
  `%LOCALAPPDATA%\jobbot` en vez de junto al código (`config.BASE`); PDF con el Edge del sistema
  (`chromium.launch(channel="msedge")`) en vez del Chromium de Playwright; Ollama y Tesseract, instalaciones aparte y
  opcionales; una sola instancia abierta. El `.exe` se publica como descarga en GitHub Releases, no en el propio
  repositorio (no pesa en el historial y cada versión etiquetada lleva el suyo).
- **Por qué:** jobbot ya es una app local (SQLite, Ollama, clave de cifrado en el equipo, middleware D63 que solo
  acepta `127.0.0.1`): el escritorio es una ventana encima, sin reescribir nada. Una instancia alojada obliga a login,
  HTTPS, límite de intentos y copias, y deja en un servidor la clave del modelo y la contraseña de Gmail junto a un
  botón que envía correos. En local cada usuario usa sus claves de Adzuna y Jooble (uso personal, D26) y puede usar
  Ollama sin GPU en la nube. Para el portfolio, un enlace que se abre vale más que un `.exe` sin firmar.
- **Descartado:** instancia propia en Railway con login (coste mensual y riesgo con las credenciales); Electron o
  Tauri (pesan más y el backend ya es Python); sacar la demo directamente en escritorio (SmartScreen y antivirus
  frenan a quien solo quiere verla).
- **Cuesta:** sin firma de código, Windows avisa al instalar; sin actualizaciones automáticas; Mac y Linux necesitarían
  su propia compilación; mover las rutas de datos toca `config.py` y la CLI. Un servicio alojado para terceros
  (login, multiusuario) sería otro proyecto.

### D73. Un servidor MCP para que un agente use jobbot, sin poder enviar (dic-2026)
- **Decisión:** nueva entrada `jobbot/mcp/` junto a `cli.py` y `web/`, con el SDK oficial de Python (`FastMCP`) por
  stdio, que llama a `services/` directamente (no a la API HTTP). Pocas herramientas elegidas a mano: buscar y ver
  ofertas, ejecutar una búsqueda, analizar y preparar (devuelven el id de una tarea de `services.tareas.lanzar`, con
  `estado_tarea` para consultarla), descartar y recuperar, y listar lo que está «Para enviar». Reglas: **ninguna
  herramienta envía** (ni `enviar` ni `enviada_a_mano`: lo más lejos que llega el agente es «Para enviar»); el texto de
  las ofertas sale dentro de `<oferta_no_confiable>`; no hay herramienta para cambiar los hechos del CV ni las
  `competencias_adyacentes`; Ajustes solo para leer y sin secretos; anotaciones `readOnlyHint`/`destructiveHint`.
  Opción a estudiar: que el propio agente escriba la adaptación y una herramienta `guardar_adaptacion` la valide en
  `domain` (`valid_skills`, `valid_adjacent`, `compose_perfil`) antes de generar el PDF. Va el último, después de la demo
  (W5) y del escritorio (W6), y aprovecha de W6 las rutas de usuario y el arranque sin `.env`. Distribución
  posible como extensión de Claude Desktop (`.mcpb`).
- **Por qué:** `services/` ya está separada de la interfaz y varios procesos sobre la misma base ya funcionan
  (`transaccion()` con `BEGIN IMMEDIATE`, cerrojo de Ollama), así que es una tercera entrada barata. El agente junta
  datos privados (CV, Gmail), contenido no confiable (ofertas con posible inyección de prompts) y, si se le dejara,
  la capacidad de enviar: quitar el envío rompe esa combinación. Con `guardar_adaptacion` se usaría la suscripción del
  usuario en vez de una clave de API o la lentitud de Ollama, y la regla de que el CV no miente se sigue cumpliendo en
  el servidor.
- **Descartado:** generar las herramientas desde FastAPI (`fastapi-mcp` o similares: unas cuarenta herramientas, el
  agente se pierde y expondría el envío); llamar a la API HTTP desde el MCP (obliga a tener la web arrancada);
  transporte HTTP (haría falta autenticación).
- **Cuesta:** analizar y preparar tardan minutos con Ollama y el agente tiene que consultar la tarea; marcar el texto
  como no confiable reduce la inyección pero no la elimina; una herramienta más que mantener cuando cambian los
  servicios.

### D74. Rediseño de Ofertas en tarjetas y modo oscuro (dic-2026)
- **Decisión:** la lista de Ofertas sigue la maqueta de `preview/`: título con el total y «Buscar ofertas nuevas»
  arriba, los filtros en una tarjeta encima de la lista (`app-filtros disposicion="horizontal"`: búsquedas guardadas,
  encaje y orden como botones; el mapa conserva la columna con desplegables) y cada oferta en una tarjeta con la nota,
  un punto y el rótulo de su nivel (verde, ámbar o gris), el lugar y las competencias que tienes y las que faltan como
  etiquetas. Paleta neutra con un acento azul y letra Inter (sustituye a D41). Los colores se nombran por uso
  (`papel`, `superficie`, `tinta`, `linea`, `acento`…) y el modo oscuro solo cambia sus valores bajo
  `[data-tema="oscuro"]`; `nucleo/tema.ts` lo guarda en el navegador (por defecto, el del sistema) y `index.html` lo
  pone antes de cargar la app para que no parpadee. Botón de sol/luna en la cabecera.
- **Por qué:** la lista con filtros en una columna lateral era densa y poco amigable; la tarjeta deja leer cada oferta
  de un vistazo. Con los colores por uso, el modo oscuro no obliga a tocar cada plantilla (`bg-white` pasó a
  `bg-superficie`).
- **Descartado:** variantes `dark:` en cada plantilla (cientos de clases que mantener); seguir solo
  `prefers-color-scheme` (el usuario no podría elegir); oscurecer las teselas del mapa con un filtro CSS (se pidió dejar
  el mapa como está).
- **Cuesta:** dos colores para el encaje: verde/ámbar/gris en la lista y la escala azul de siempre en el mapa y en el
  anillo de la ficha (`colorEncaje`); las teselas del mapa siguen claras en modo oscuro; una dependencia de letra nueva
  (`@fontsource-variable/inter`) en lugar de Geologica.

### D75. La demo en un contenedor: datos, host y puerto configurables, y dominios públicos solo en modo demo (dic-2026)
- **Decisión:** `Dockerfile` en dos fases (Node 24 compila la interfaz; la imagen final es Python 3.13 con el Chromium
  sin ventana de Playwright para el PDF, `--only-shell`) y `.dockerignore`, que deja fuera `.env`, `cv_base.json`, los PDF y `data/`. Para que la app funcione
  dentro: `JOBBOT_DATA` cambia la carpeta de datos (`/data` en la imagen), `web --host` elige dónde escucha y `--puerto`
  toma `PORT` si la plataforma lo pone. Sin login (D72), escuchar fuera de `127.0.0.1` exige `JOBBOT_DEMO=1`, y solo
  entonces el middleware de D63 admite, además de los nombres locales, los de `JOBBOT_HOSTS` (el dominio de la demo).
  La imagen arranca con el CV de ejemplo (`CV_FILE=/app/cv_base.example.json`) y sin root. Como la demo es anónima
  (revisión de CodeRabbit), en modo demo la API es de solo lectura (403 a todo lo que no sea GET/HEAD/OPTIONS en
  `/api`) y `web` no arranca si hay algún ajuste secreto en el entorno (`config.secretos_en_entorno`): nadie puede
  gastar una clave, cambiar `OLLAMA_URL` ni hacer que el servidor llame a otras webs. El modo demo con respuestas de
  ejemplo abrirá después solo lo que no cueste ni salga fuera.
- **Por qué:** una imagen es lo que se publica, y lo que entra en ella lo puede sacar cualquiera que la descargue:
  los secretos y el CV real se excluyen antes de copiar nada. La comprobación de host sigue protegiendo tu equipo
  (DNS rebinding, CSRF); abrirla a un dominio solo tiene sentido donde no hay datos reales ni secretos.
- **Descartado:** una imagen de una fase con Node dentro (más pesada y con más superficie); quitar la comprobación de
  host en el contenedor (la imagen podría arrancarse con datos reales); copiar `jobbot/web/static` ya compilado
  (dependería de haber compilado a mano antes).
- **Cuesta:** Chromium hace la imagen grande (1,5 GB; 2,1 GB con el Chromium completo) y lenta de construir la
  primera vez; los datos de `/data` se
  pierden al reiniciar el contenedor (en la demo, aceptado: se cargan los de ejemplo al arrancar, W5).

### D76. La demo, en Google Cloud Run (dic-2026)
- **Decisión:** la demo pública va en Cloud Run (`europe-west1`, proyecto `jobbot-demo`), desde una imagen subida a
  Artifact Registry y etiquetada con el commit. Servicio con `--allow-unauthenticated`, 1 GiB, `--min-instances=0` y
  `--max-instances=1`; `JOBBOT_HOSTS` con la dirección `jobbot-demo-<número de proyecto>.europe-west1.run.app`. La
  otra dirección que Cloud Run da (`…-ew.a.run.app`) queda fuera a propósito: responde 403 y no se enlaza.
- **Por qué:** sustituye a Render (D21, D72): Render gratis se duerme y tarda casi un minuto en despertar, y la demo es
  para quien llega desde el portfolio. Cloud Run usa la misma imagen, tiene capa gratuita y arranca en segundos. Con
  una sola instancia, el gasto tiene techo y todos los visitantes ven la misma base (cada instancia tendría la suya).
  El despliegue lo hace el usuario a mano para aprender el proceso; después se automatizará con GitHub Actions.
- **Descartado:** VPS (sin espera pero de pago y con mantenimiento), Vercel y AWS Amplify (no ejecutan contenedores:
  habría que rehacer la base y las tareas), Render de pago, mantener Render despierto con un ping.
- **Cuesta:** facturación con tarjeta aunque no se gaste (presupuesto con aviso de 5 €, que avisa pero no corta);
  unos segundos de espera en la primera visita; el disco vive en la memoria del contenedor (cuenta para el 1 GiB).

### D77. El modo demo: ofertas inventadas, un "modelo" de reglas fijas y solo tres acciones abiertas (dic-2026)
- **Decisión:** con `JOBBOT_DEMO=1`, al arrancar con la base vacía `services/demo.cargar` guarda las 26 ofertas
  inventadas de `jobbot/datos_demo/ofertas.json` (empresas ficticias, enlaces a example.com, coordenadas puestas) como
  si las trajera una búsqueda (`radar.guardar`: mismo filtro duro y encaje rápido) y analiza las 6 mejores. El CV es
  `datos_demo/cv_demo.json`, una persona ficticia. `LLM_PROVIDER` vale `demo` y `llm/demo.py` responde a los mismos
  prompts con el mismo JSON por reglas fijas: nota = encaje rápido, CV = competencias que aparecen en la oferta, huecos
  = tecnologías conocidas que pide y el CV no tiene, carta = plantilla con hechos del CV. Lo demás del pipeline
  (filtros anti-invención, PDF con Chromium, estados) es el de verdad. La API solo abre `analizar`, `preparar`,
  `estado` (descartar, recuperar, enviada a mano) y cancelar tareas; `fetch_page`, `disponibilidad.comprobar` y
  `geocodificar` no salen a la red. La interfaz enseña un aviso fijo y quita "Buscar ofertas nuevas" y el aviso de
  Adzuna.
- **Por qué:** quien llega desde el portfolio tiene que poder probar lo importante (la lista, el mapa, analizar y
  preparar un CV y una carta) sin clave, sin coste para nadie y sin que el servidor hable con otras webs en su nombre.
  Reglas en vez de respuestas grabadas una a una: valen para cualquier oferta y para preparar varias veces, y el
  modelo de demo vive en la misma capa que Anthropic u Ollama, así que se prueba el pipeline entero.
- **Descartado:** respuestas grabadas por oferta (frágiles: cambiar una oferta obliga a regrabar); un modelo pequeño de
  verdad en el contenedor (memoria y CPU de Cloud Run); quitar Chromium de la imagen para que pese menos (el PDF es
  parte de lo que se enseña, y Cloud Run arranca la imagen de 400 MB comprimida en segundos: se medirá antes de
  optimizar); dejar abiertas la adaptación rápida o editar la carta (texto libre de cualquiera, visible para los
  demás visitantes).
- **Cuesta:** todos los visitantes comparten la misma base hasta que Cloud Run apaga la instancia (lo que uno descarta
  lo ve otro); las notas y cartas son simples y lo dice el aviso; la ficha sigue diciendo "analizada con el modelo".

### D78. Integración continua con GitHub Actions: solo tests, sin despliegue (dic-2026)
- **Decisión:** `.github/workflows/tests.yml` pasa en cada push a `main` y en cada pull request dos jobs en paralelo:
  `pytest` con Python 3.13 y la interfaz (`ng test` y `ng build`) con Node 24, las mismas versiones que la imagen de la
  demo. Sin secretos y con el token en solo lectura; un push nuevo cancela la ejecución anterior de la misma rama.
  Los e2e se omiten (necesitarían la interfaz compilada y Chromium en el mismo job).
- **Por qué:** comprueba en una máquina limpia (sin `.env`, `cv_base.json` ni `data/`) que el proyecto funciona solo
  con lo que hay en el repositorio, y deja una señal visible en cada commit y en el README. Es barato: no toca
  Google Cloud.
- **Descartado (por ahora):** desplegar en Cloud Run desde el workflow con Workload Identity Federation: la demo cambia
  poco y el despliegue a mano (D76) basta; se añadirá si compensa. Los e2e en CI: alargan el job unos minutos por
  Chromium; se pueden añadir como tercer job.
- **Cuesta:** necesita el código en GitHub; en un repositorio privado consume minutos del plan gratuito (unos 3 por
  ejecución).
- **Lo que destapó:** probada antes en un clon limpio, la CI encontró dos tests que en el equipo pasaban por casualidad:
  uno de la demo escribía en el `registro.csv` y el `ofertas.html` reales (el fixture común solo aislaba la base), y
  uno de la API dejaba una preparación en marcha al acabar, que reservaba la oferta del test siguiente (el fallo
  intermitente) y podía escribir en `data/` cuando las rutas ya se habían devuelto. `conftest.py` aísla ahora todo lo
  que escribe una oferta y espera a las tareas vivas antes de devolver las rutas; el job instala el Chromium sin
  ventana para el test del PDF.

### D79. Auditoría de seguridad pendiente y el MCP antes que el escritorio (dic-2026)
- **Decisión:** nueva fase **S**, una auditoría de seguridad para buscar vulnerabilidades, que va justo después de la
  demo (W5). Cubre la API y su middleware (D63, rutas permitidas de la demo), XSS con el texto de las ofertas, SSRF en
  `fetch_page` y en las páginas de empleo, rutas de archivos, CVs subidos, filtros a SQL, inyección de prompts,
  secretos, dependencias, la imagen Docker y Cloud Run, y el historial de git antes de hacer público el repositorio.
  Además, cambia el orden de D72 y D73: el MCP va antes que la app de escritorio. Y se añade la fase **Semilla**
  (empresas que han cerrado una ronda semilla y sus datos de interés), antes del MCP para que este la incluya:
  W5 → S → Semilla → MCP → W6.
- **Por qué:** la demo ya está en internet y el repositorio va a ser público: hace falta revisar con método lo que se
  ha ido protegiendo cambio a cambio (D63, D77). El MCP abre una entrada nueva que junta datos privados y contenido no
  confiable, así que conviene auditar antes. El MCP es más corto que el escritorio y no depende de él: usa las rutas
  y la configuración actuales (`data/` o `JOBBOT_DATA`, Ajustes y `.env`), que están en `config`.
  Semilla va antes porque el MCP tiene que ofrecerla: hecha primero (con su lógica en `services/`), el MCP la expone
  desde el principio en vez de ampliarse después.
- **Descartado:** dejar el MCP el último como decía D73 (esperaba a las rutas de usuario y el arranque sin `.env` de
  W6, que no son imprescindibles para usarlo).
- **Cuesta:** cuando W6 mueva los datos a `%LOCALAPPDATA%\jobbot`, habrá que comprobar que el MCP los encuentra
  (debería, si todo pasa por `config`) y documentar cómo se configura en los dos casos.

### D80. Una página «Cómo se usa» en la interfaz (dic-2026)
- **Decisión:** nueva página `/guia` (`frontend/src/app/guia/`) con el recorrido de una oferta en siete pasos: la
  lista y la nota de encaje (con sus tres niveles), filtrar y ordenar, abrir y analizar, preparar el CV y la carta,
  revisar y enviar, descartar y recuperar, y el mapa; al final, qué hace falta para usarlo con datos propios. En la
  demo añade un apartado con lo que se puede probar y lo que está desactivado. Se llega desde un icono **?** en la
  cabecera, un enlace en el aviso de la demo y una tarjeta en Herramientas. Texto fijo, marcado para traducir.
- **Por qué:** quien llega a la demo desde el portfolio no sabe qué mirar: el aviso decía qué es, pero no cómo se
  usa; «Primeros pasos» es para configurar, y el manual (`docs/MANUAL.md`) explica la CLI. Una página sirve también
  en la app de escritorio (W6), se traduce como el resto y se prueba con vitest.
- **Descartado:** un tour guiado con burbujas sobre la pantalla (más vistoso, pero se rompe al cambiar la interfaz y
  en el móvil cuesta más); solo una sección en el README (quien abre la demo no la ve).
- **Cuesta:** nombra botones y pasos de la interfaz: si cambian, hay que actualizarla a mano (sin test que lo
  compruebe salvo el número de pasos y algún texto).

### D81. URL corta para la demo con Firebase Hosting (dic-2026)
- **Decisión:** la demo se publica en https://jobbot-demo.web.app. Firebase Hosting, activado sobre el mismo proyecto
  de Google Cloud, reenvía todas las rutas (`"source": "**"`) al servicio `jobbot-demo` de Cloud Run
  (`despliegue/firebase/firebase.json`; su carpeta `public/` está vacía a propósito, porque un archivo estático
  taparía la demo). `JOBBOT_HOSTS` del servicio añade `jobbot-demo.web.app` y `jobbot-demo.firebaseapp.com` (el
  `Origin` de lo que cambia algo) y la segunda URL de Cloud Run (`…-ew.a.run.app`), por si Firebase la usa como `Host`
  al reenviar. Las variables del servicio quedan en `despliegue/cloud-run/entorno.yaml` y se aplican con
  `--env-vars-file`: `--update-env-vars` separa por comas y `JOBBOT_HOSTS` las lleva dentro.
- **Por qué:** la URL de Cloud Run (`jobbot-demo-443395486673.europe-west1.run.app`) es larga y fea para el post de
  LinkedIn y el portfolio. Firebase Hosting es gratis para este tráfico, pone HTTPS solo y no cambia la imagen ni el
  despliegue; además admite añadir más adelante un dominio propio.
- **Descartado:** un dominio propio (10-15 € al año; queda para cuando haya portfolio con varios proyectos); la
  asignación de dominio de Cloud Run (en preview y necesita dominio propio); un balanceador de carga (unos 18 $ al
  mes); un acortador de enlaces (al abrirlo, la dirección vuelve a ser la larga).
- **Cuesta:** una pieza más en el camino (Firebase Hosting corta las peticiones a los 60 s, de sobra para la demo,
  cuyas tareas largas van en segundo plano); la CLI de Firebase en el equipo; cada dominio nuevo hay que añadirlo a
  `JOBBOT_HOSTS` o la demo responde 403.

### D82. Seguridad (fase S): bloque no confiable a prueba de cierre y cabeceras contra el clickjacking (dic-2026)
- **Decisión:** los dos primeros arreglos de la auditoría (`docs/AUDITORIA_SEGURIDAD.md`, S3 y S1).
  - **S3:** `domain.text.envolver_no_confiable(etiqueta, texto)` es el único sitio que mete texto no confiable en un
    bloque para el modelo (`<oferta_no_confiable>`, `<cv_no_confiable>`). Cualquier apertura o cierre de un bloque
    `*_no_confiable` dentro del texto (con mayúsculas, espacios o saltos de línea) pierde su `<`, que pasa a `‹`. En
    `pipeline._mensaje` la empresa y el puesto, que salen de la oferta, entran también en el bloque. `SYSTEM_SCORE`,
    `SYSTEM_CV` y `SYSTEM_CARTA` nombran la etiqueta. El MCP usará la misma función para devolver ofertas.
  - **S1:** un middleware añade a todas las respuestas `X-Frame-Options: DENY`, `Content-Security-Policy:
    frame-ancestors 'none'`, `X-Content-Type-Options: nosniff` y `Referrer-Policy: strict-origin-when-cross-origin`.
    Se registra después de `_solo_esta_web` porque en Starlette el último es el más externo, y así cubre también sus 403.
- **Por qué:** S3: una oferta con `</oferta_no_confiable>` cerraba el bloque y lo que venía detrás le llegaba al modelo
  como si fueran nuestras instrucciones (puntuación o carta manipuladas). Los filtros del CV (`valid_skills`…) ya
  impedían que mintiera, pero no protegían la nota ni la carta. S1: otra web podía cargar la interfaz local en un
  marco invisible y poner sus botones encima de «Enviar». D63 no lo paraba, porque esas peticiones salen de la propia
  interfaz con el `Host` y el `Origin` correctos.
- **Descartado:** escapar todo el HTML del texto (`&lt;`): el modelo lee peor la oferta y basta con las etiquetas de
  bloque. Cambiar la etiqueta por un delimitador aleatorio en cada llamada: también funciona, pero rompe la caché de
  Ollama (D68), que reaprovecha el principio del mensaje. `Referrer-Policy: no-referrer`: las teselas de
  OpenStreetMap exigen el `Referer` y el mapa dejaría de cargar. Una CSP completa (`default-src 'self'`): queda para
  más adelante, porque hay que permitir las teselas configurables y comprobar Leaflet y Angular.
- **Cuesta:** si algún día la interfaz quiere enmarcarse a sí misma (un PDF en un `<iframe>`), habrá que pasar a
  `SAMEORIGIN` / `frame-ancestors 'self'`. Una oferta que contenga de verdad el texto `<oferta_no_confiable` lo verá
  con `‹` (inofensivo).

### D83. Seguridad (fase S): solo se abren URLs públicas y con tope de tamaño (dic-2026)
- **Decisión:** S2 y S5 de la auditoría. Nuevo `infra/red.py`, el único sitio por donde se abre una URL que no
  controlamos: `red.get(url)` solo acepta `http`/`https`, resuelve el host y rechaza (`UrlNoPermitida`, un
  `ValueError`) si alguna de sus IP no es pública (`ipaddress.is_global`: loopback, red local, link-local, metadatos
  de la nube, IPv4 dentro de IPv6…). Sigue como mucho 3 redirecciones a mano, comprobando cada destino, y lee la
  respuesta en streaming hasta 2 MB. Lo usan `web.fetch_page` (una URL interna = "", como una web que bloquea) y
  `disponibilidad.comprobar` (una URL interna = `desconocido`, con el motivo; se prepara con aviso). La subida de CVs
  lee el cuerpo por trozos y corta al pasar de 5 MB, aunque no venga `Content-Length`.
- **Por qué:** los enlaces de las ofertas son datos no confiables (el modelo saca la URL de un correo o de un texto
  pegado; también vienen de Adzuna, Jooble y las páginas de empleo, y cualquiera de ellas puede redirigir).
  `comprobar` se ejecuta sola antes de cada «Preparar», así que una oferta con `http://192.168.1.1/…` hacía que el
  equipo pidiera páginas de su propia red, y `fetch_page` guardaba su texto y se lo mandaba al modelo. Las respuestas
  y las subidas sin tope podían llenar la memoria. El MCP hereda la protección al usar las mismas funciones.
- **Descartado:** una lista de dominios permitidos (las ofertas vienen de miles de webs); conectar directamente a la
  IP ya comprobada para cerrar el DNS rebinding (hay que reimplementar el TLS con SNI a mano y es demasiado para una
  app de escritorio: queda documentado como límite); fallar con un error al pasar de 2 MB (para leer el texto de una
  oferta basta con el principio, así que se corta).
- **Cuesta:** una resolución DNS más por petición; una oferta alojada de verdad en una IP privada (una intranet) no se
  puede leer ni comprobar: hay que pegar su texto. Fuera quedan las URLs que elige el usuario y que apuntan a su equipo
  a propósito (`OLLAMA_URL`), y las de host fijo (Adzuna, Jooble, Nominatim, Greenhouse…).

### D84. Seguridad (fase S): un solo destinatario y límites de PDF y de tareas (dic-2026)
- **Decisión:** S4 y S6 de la auditoría.
  - **S4:** `domain.text.email_unico(texto)` solo acepta exactamente una dirección (sin comas, punto y coma,
    espacios, nombre ni saltos de línea). El pipeline guarda `email_contacto` solo si pasa ese filtro y además aparece
    literalmente en el texto. `acciones.enviar` rechaza con un mensaje claro un contacto guardado antes que no lo pase,
    y `gmail.send_mail` lo vuelve a comprobar como última barrera.
  - **S6:** `infra/pdf.py` genera como mucho 2 PDF a la vez (`BoundedSemaphore`): el resto espera su turno. En la demo,
    analizar o preparar con 6 tareas ya en marcha (`services.tareas.en_marcha()`) da 429. `en_marcha` olvida los hilos
    terminados, así `_hilos` deja de crecer sin fin.
- **Por qué:** S4: si una oferta traía «rrhh@acme.com, otro@x.com», el modelo lo devolvía así, aparecía literalmente
  en el texto y el CV se enviaba a las dos direcciones. La confirmación lo enseñaba, pero es fácil pasarlo por alto.
  S6: cada PDF arranca un Chromium (~150 MB). La demo es de cualquiera y Cloud Run admite 80 peticiones a la vez por
  instancia (`maxScale=1`, así que el coste ya estaba acotado), y decenas de «Preparar» la tumbaban por memoria. En el
  equipo del usuario, un «Preparar todas» hacía lo mismo.
- **Descartado:** `email.utils.getaddresses` (acepta nombres y formatos que no hacen falta y es más difícil de
  razonar que una regex de una sola dirección); un límite por IP en la demo (detrás de Firebase Hosting y Cloud Run
  habría que fiarse de `X-Forwarded-For`, y el tope global ya protege la instancia); una cola de tareas de verdad
  (D20: sin colas externas).
- **Cuesta:** una dirección rara pero válida que la regex no admita (comillas, IP entre corchetes) queda sin contacto
  y hay que aplicar por el enlace. Con varios PDF pedidos a la vez, el tercero tarda lo que tarden los dos primeros.
  En la demo, en momentos de mucho uso, algunos visitantes verán «La demo está muy ocupada».

### D85. Seguridad (fase S): dependencias de Python con versión fija, hashes y pip-audit (dic-2026)
- **Decisión:** S7 de la auditoría. Las dependencias directas pasan a `requirements.in` y `requirements-dev.in`, y
  `requirements.txt` y `requirements-dev.txt` se generan con `uv pip compile --universal --python-version 3.13
  --generate-hashes`: todas las dependencias (también las indirectas) con versión exacta y los hashes de sus
  archivos. El de desarrollo usa `-c requirements.txt` para compartir versiones. El CI instala con
  `--require-hashes` y pasa `pip-audit` sobre lo instalado antes de los tests; la imagen Docker instala también con
  `--require-hashes`. `pip-audit` entra en `requirements-dev`.
- **Por qué:** con `requirements.txt` sin versiones, cada instalación (el CI, la imagen de la demo, quien clone el
  repo) traía lo último del día: una versión comprometida o rota entraba sin que nadie la probara. Con hashes, un
  paquete cambiado en el índice no se instala. Y hace falta saber qué versiones funcionan antes de publicar jobbot
  como paquete para el MCP.
- **Descartado:** `pip-compile` (pip-tools): genera el bloqueo para el sistema y la versión de Python donde se
  ejecuta, y aquí es Windows con 3.14, mientras el CI y la imagen son Linux con 3.13. `--universal` de uv da un solo
  archivo válido para todos. `pip lock` (pylock.toml): experimental todavía. Un `uv.lock` con proyecto: llegará con el
  `pyproject.toml` del MCP. Dependabot: no está claro que entienda los `.txt` generados por uv; se deja para cuando
  haya `pyproject.toml`. Fijar la imagen base por versión exacta: pendiente (ver el informe de la auditoría).
- **Cuesta:** las actualizaciones ya no llegan solas: hay que regenerar los `.txt` (comando en la cabecera de cada
  `.in`), pasar los tests y, si cambia Playwright, descargar su Chromium. El CI falla si sale una vulnerabilidad nueva
  en una dependencia, aunque el código no haya cambiado. El primer bloqueo subió bastante las versiones (FastAPI
  0.133 → 0.168, uvicorn 0.41 → 0.57, cryptography 46 → 51, anthropic 2.16 → 2.21, Playwright 1.65 → 1.66). En un
  entorno limpio, instalado con `--require-hashes`, pasa toda la suite (305), con el PDF y los e2e en el Chromium de
  Playwright 1.66.

### D86. Seguridad (fase S): cierre de los hallazgos menores S9-S11 (dic-2026)
- **Decisión:**
  - **S9:** el cifrado de Ajustes no cambia, pero se documenta su alcance en el MANUAL y en `.env.example`: protege si
    se filtra solo la base, no si se filtra `data/` entera (la clave está dentro). Por eso `JOBBOT_SECRET` conviene
    fuera de `data/`, y tiene que ser una cadena aleatoria, no una contraseña (con un comando para generarla).
  - **S10:** `MAPA_ATRIBUCION` se sigue pintando como HTML. Se justifica en el informe: solo lo cambia el usuario
    (`PUT /api/ajustes`, protegido por D63 y cerrado en la demo) y lleva HTML a propósito (el enlace a OpenStreetMap).
  - **S11:** `rapido.pdf` usa `fullmatch` y las URLs de entrada (`OfertaNueva.url`, `AdaptacionRapida.url`) tienen
    `max_length=2000` (422 si se pasa). El manejador de `ValueError`, que devuelve el mensaje tal cual, se queda.
- **Por qué:** S9: cambiar el diseño (p. ej. guardar la clave en el almacén de credenciales de Windows) no compensa
  en una app de escritorio, donde quien entra en la cuenta del usuario ya puede leerlo todo. Lo que faltaba era decir
  qué protege. S11: casi todos los `ValueError` son mensajes nuestros para el usuario, y filtrarlos esconderría
  errores útiles. En local no hay a quién ocultárselos, y en la demo las rutas que dan errores de librerías (OCR,
  subidas, Ajustes) ya están cerradas.
- **Descartado:** limpiar con una librería el HTML de la atribución (no hay entrada de nadie de fuera que limpiar);
  devolver un mensaje genérico en los `ValueError` que no son nuestros (habría que marcar todos los nuestros con una
  clase propia: mucho cambio para nada).
- **Cuesta:** si algún día los Ajustes se pueden importar desde un archivo, la atribución tendrá que limpiarse.

### D87. Semilla: empresas recién financiadas, de Tech.eu Funding Explorer (dic-2026)
- **Decisión:** página nueva **Semilla** (`/semilla`) con las rondas **Pre-Seed y Seed** de los países de
  `SEMILLA_PAISES` (Ajustes; por defecto `Spain`). Salen de la API de Tech.eu Funding Explorer
  (`infra/fuentes/techeu.py`: `/rounds` por país y etapa, con cursor; `/companies/{id}` da la web), se guardan en una
  tabla nueva `rondas` (paso 8 de `db.MIGRACIONES`, `infra/rondas.py`) y la lógica está en `services/semilla.py`, para
  que la use también el MCP. «Actualizar» (tarea) trae el último año la primera vez y después desde la última fecha
  guardada menos 30 días (Tech.eu publica rondas con retraso). «Buscar su página de empleo» (tarea, bajo demanda) lee
  con `red.get` (D83) la portada, sus enlaces de empleo del mismo sitio y unas rutas típicas (`/careers`, `/jobs`,
  `/empleo`…; 6 páginas como mucho) y busca en ellas un enlace a Greenhouse, Lever, Ashby o Personio
  (`ats.en_html`). Si lo encuentra, «Vigilar sus ofertas» crea la empresa vigilada (D61). Descartar y recuperar solo
  cambian el estado de la ronda. En la demo hay seis rondas inventadas (`datos_demo/rondas.json`) y las acciones dan 403.
- **Por qué:** Tech.eu es gratis, sin clave, con licencia CC BY 4.0 (se cita en la página y cada ronda enlaza la
  suya) y cubre Europa con etapa, importe en euros, inversores, sector y ciudad. Su límite (120 peticiones por minuto,
  2000 al día) sobra: España tiene unas 60 rondas Pre-Seed y Seed al año. Buscar la página de empleo de todas al
  actualizar serían decenas de webs leídas de golpe para empresas que quizá no interesan; bajo demanda, solo las que
  elige el usuario. Tabla propia y no `empresas`: una ronda no es una empresa vigilada, y la mayoría no se vigilarán.
- **Descartado:** Crunchbase y Dealroom (de pago y sus condiciones no permiten guardar los datos en una app
  publicada); el Form D de la SEC (solo EE. UU.); RSS y noticias del sector (texto libre: haría falta el modelo para
  sacar empresa, importe y etapa, con coste y errores); el feed `/changes` de Tech.eu (más complejo que volver a
  pedir `/rounds` con `from`, y el volumen es pequeño); los registros mercantiles (no dicen que hubo una ronda).
- **Cuesta:** Tech.eu no da el **tamaño** de la empresa (estaba en el plan): no se muestra. El país va por su nombre
  en inglés, como lo escribe Tech.eu. Una empresa tan joven a menudo **no tiene** página de empleo o usa una
  plataforma que jobbot no lee: en una prueba real con 7 empresas españolas no se encontró ninguna de las cuatro
  (una usa Teamtailor). La página lo dice («No encontré su página de empleo») y enlaza su web. Añadir Teamtailor,
  Factorial o Workable a `fuentes/ats.py` haría la búsqueda más útil (Teamtailor: hecho en D88). Si Tech.eu cambia su API o sus condiciones, la
  página se queda con lo guardado.

### D88. Teamtailor como quinta plataforma de empleo (dic-2026)
- **Decisión:** `fuentes/ats.py` lee también Teamtailor, con su feed RSS público (`https://<host>/jobs.rss`, sin
  clave): puesto, enlace, fecha, modalidad (`remoteStatus`: `fully`, `hybrid`, `none`), ciudad, país y descripción. El
  token es el host de la web de empleo, como en Personio. Se reconoce de tres formas: una URL `empresa.teamtailor.com`
  (`detectar`); en el HTML, un enlace a ella o una página que es la propia web de empleo de Teamtailor con dominio
  propio (recursos de `teamtailor-cdn.com` y un `<link rel="alternate">` a su `jobs.rss`; `en_html`); y al añadir una
  empresa con una URL que no se reconoce, se lee esa página una vez (`identificar`, en la API y en la CLI). El feed se
  pide con `red.get` (D83), no con `requests`, con un tope de 5 MB.
- **Por qué:** en la prueba real de Semilla (D87), ninguna de 7 empresas españolas recién financiadas usaba las cuatro
  plataformas que ya había, y la que tenía página de empleo usaba Teamtailor, muy extendido en startups europeas. Con
  esto, esa empresa (`careers.valeriahr.com`, 5 ofertas) se encuentra desde su web y se puede vigilar. El host de una
  web de Teamtailor con dominio propio sale del HTML de una web ajena: por eso va con `red.get` (solo IP públicas) y
  un host tiene que tener forma de dominio.
- **Descartado:** la API de Teamtailor (pide una clave de la empresa); leer el HTML de su página de ofertas (el feed
  ya trae la descripción entera y es estable); Factorial y Workable por ahora (no salieron en la prueba; se pueden
  añadir igual si aparecen).
- **Cuesta:** «Añadir empresa» con una URL desconocida hace ahora una petición antes de decir «No reconozco esa
  página». El RSS no trae el salario. Si Teamtailor cambia las marcas de su HTML, las webs con dominio propio dejan de
  reconocerse (los subdominios `*.teamtailor.com` seguirían).

### D89. Búsqueda propia de una empresa vigilada (dic-2026)
- **Decisión:** una empresa vigilada puede tener su propia búsqueda: una fila de `busquedas` con `empresa_id`
  (migración v9) y sin fuentes. Sus palabras son opcionales (vacías = todas sus ofertas), igual que el país (vacío =
  cualquiera) y «solo remoto». **Si la empresa la tiene, solo cuenta esa** (también en pausa: entonces no entra
  nada); si no, se filtra como antes con las búsquedas activas generales (D61). En Semilla, «Vigilar todas sus
  ofertas» la crea sin palabras con un clic y «Elegir cuáles» abre un formulario corto (palabras, país, remoto): la
  opción híbrida que pidió el usuario. En Empresas, cada una enseña su filtro y «Filtro» lo cambia o lo quita
  (`PUT`/`DELETE /api/empresas/{id}/filtro`, `radar.filtrar_empresa`). «Buscar ofertas nuevas» consulta también las
  empresas con filtro propio aunque no haya búsquedas generales. La página Búsquedas solo enseña las generales, pero
  el filtro «Búsqueda guardada» de la lista incluye las de empresa. Dejar de vigilar una empresa borra su búsqueda
  (sus ofertas se quedan, sin búsqueda).
- **Por qué:** una startup recién financiada interesa por sí misma: obligar a tener una búsqueda general que encaje
  con sus puestos dejaba fuera justo lo que se quería ver. Guardarlo como búsqueda (y no como columnas de
  `empresas`) aprovecha lo que ya hay: cada oferta guarda la búsqueda que la trajo, la búsqueda lleva su CV para el
  encaje, se pausa y sale en los filtros de la lista.
- **Descartado:** columnas de filtro en `empresas` (habría que repetir la lógica del CV y del filtro por búsqueda);
  sumar la búsqueda propia a las generales (el usuario prefirió que mande la propia: lo que deja fuera no entra
  por otra puerta); solo «todas sus ofertas» sin formulario (una empresa con muchos puestos llenaría la lista).
- **Cuesta:** una columna más en `busquedas` y una búsqueda «especial» que el código distingue por `empresa_id`
  (`listar(generales=True)`, `_filtros_de`). `GET /api/busquedas` cambia su esquema (`pais` puede ser nulo, nuevo
  `empresa_id`). Una empresa sin palabras puede traer puestos de otros perfiles; el filtro duro (senior, lead…)
  sigue descartando como siempre.

### D90. El MCP: repositorio aparte, el agente redacta y jobbot valida (dic-2026)
- **Decisión:** concreta y en parte sustituye a D73. **Finalidad:** que cualquiera use jobbot desde su agente
  (Claude Desktop, Claude Code o cualquier cliente MCP) para buscar ofertas, vigilar empresas recién financiadas y
  dejar CV y carta preparados para revisar y enviar él mismo; y que sirva de portfolio. **Forma:**
  - Repositorio aparte y público, `jobbot-mcp` (MIT), con solo el servidor (`FastMCP`, stdio). Depende del paquete
    `jobbot` (este repo con `pyproject.toml`; extra `[web]` para FastAPI) y llama a `services/` como la CLI y la web.
    Toda la lógica nueva va en `jobbot`; el MCP solo traduce herramientas a servicios.
  - **Redacta el agente y jobbot valida:** una herramienta da al agente el CV (sin contacto), la oferta dentro de
    `envolver_no_confiable` y las reglas; otra (`guardar_adaptacion`) recibe su perfil, competencias y carta, los
    filtra en `domain` (`valid_skills`, `valid_adjacent`, `compose_perfil`) y genera el PDF: la oferta queda
    `pendiente`, en «Para enviar». Sin clave de API ni Ollama. Si hay modelo configurado, `analizar` y `preparar`
    siguen disponibles como tareas.
  - **Datos:** por defecto en la carpeta del usuario (`%LOCALAPPDATA%\jobbot`, o `~/.local/share/jobbot`), la misma que
    usará el escritorio (W6); `JOBBOT_DATA` la cambia (el autor la apunta a su `data/` para compartir base con la web).
  - **CV sin la web:** el agente pasa el CV (texto o ruta a PDF/DOCX) al formato de `cv_base.json`, el servidor lo
    filtra con `cv_import.normalizar` y no se guarda hasta que el usuario lo confirma.
  - **Permisos:** leer ofertas, búsquedas, empresas, rondas, tareas y Ajustes (sin secretos); ejecutar búsquedas y
    Semilla; crear, editar y pausar búsquedas, vigilar empresas y rondas y poner su filtro; descartar y recuperar.
    **Nunca:** enviar ni marcar como enviada (D73), borrar, Gmail (fuera de la v1), cambiar Ajustes o claves, ni tocar
    los hechos del CV o `competencias_adyacentes`. Anotaciones `readOnlyHint`/`destructiveHint` en cada herramienta.
  - **Instalación:** `jobbot` y `jobbot-mcp` en PyPI; se configura con `uvx jobbot-mcp` en el cliente. Después, una
    extensión `.mcpb` de un clic para Claude Desktop.
  - **Fases:** M0 en `jobbot` (paquete instalable, rutas de usuario, `.env` opcional, servicios para guardar una
    adaptación y un CV que vienen del agente); M1 `jobbot-mcp` con las herramientas de lectura y las tareas; M2 las de
    escritura (adaptación, CV, búsquedas, empresas, Semilla); M3 publicación (PyPI, README con la configuración de
    cada cliente, `.mcpb`).
- **Por qué:** un repositorio pequeño y centrado se entiende mejor como portfolio y como herramienta. Que redacte el
  agente usa la suscripción del usuario en vez de una clave de API o la lentitud de Ollama (D68), y la validación en
  el servidor mantiene que el CV no miente aunque el agente se equivoque o lo engañe una oferta. Gmail fuera reduce la
  mezcla de correo privado con texto no confiable. La carpeta de usuario evita que los datos acaben en el entorno de
  `uvx` y la comparte con W6.
- **Descartado:** `jobbot/mcp/` dentro de este repo (D73: una sola versión, pero el MCP se ve menos); solo el modelo
  de jobbot (exige clave u Ollama); solo el agente (quitaría a quien ya tiene un modelo configurado); Gmail en la v1;
  instalar desde GitHub o solo `.mcpb`; que el agente solo ejecute lo que configuró el usuario.
- **Cuesta:** dos repositorios y versionar `jobbot` (el MCP fija la versión que necesita); publicar en PyPI hace
  público el código de `jobbot`, así que va después de decidir el repo público y S8; la primera vez hay que instalar
  Chromium para el PDF; los datos por defecto cambian de sitio para quien instala el paquete (la CLI y la web desde
  el repo siguen usando `data/`).

### D91. M0 del MCP: jobbot instalable, varios procesos sobre la misma base y la fachada del agente (dic-2026)
- **Decisión:** la fase M0 de D90 (plan en `docs/planes/PLAN-M0.md`). **Forma:**
  - **Paquete:** `pyproject.toml` (setuptools, nombre `jobbot` en PyPI, MIT, Python ≥ 3.13, comando `jobbot`). El
    núcleo no trae FastAPI ni uvicorn: van en el extra `[web]` (`jobbot web` sin él dice cómo instalarlo). Las
    dependencias directas pasan a `pyproject.toml` (cambia D85: `requirements.in` desaparece y `requirements.txt` se
    genera desde `pyproject.toml --extra web`, con hashes). Fuera `reportlab`, que ningún módulo importaba; `pillow`,
    que llegaba con él, pasa a directa porque el OCR de un CV escaneado la usa (`to_pil`, D49). La plantilla
    del PDF pasa a `jobbot/plantilla/` para que vaya dentro del paquete.
  - **Rutas:** `config.EN_REPO` (existe `jobbot.py` junto al paquete). En el repo todo sigue igual (`data/`, `.env`,
    `cv_base.json`). Instalado: `config.carpeta_datos` da `JOBBOT_DATA`, o `%LOCALAPPDATA%\jobbot` en Windows, o
    `$XDG_DATA_HOME/jobbot` / `~/.local/share/jobbot`; el `.env` es opcional y se busca ahí. Sin `platformdirs`.
  - **CV opcional:** `domain.cv.CV` es `None` si no hay `cv_base.json`; quien necesite un CV y no lo reciba da un
    `ValueError` que explica cómo darlo de alta. Puntuar usa el CV **predeterminado** (`system_score(cv)`, construido
    al usarlo), no siempre el maestro; igual el radar y el contacto de Gmail. `render_cv` exige el CV. El perfil del
    candidato en ese prompt (ubicación, idiomas, formación, experiencia) sale del CV con `cv.perfil_para_puntuar`: antes
    iba escrito a mano el del autor (puntuaba mal a cualquier otro y eran datos personales en un repo público). Lo de
    ubicación pasa a una regla general (remoto y otros países valen: el usuario elige dónde busca) y la carta escribe
    en inglés al nivel que diga el CV, no a un B2 fijo.
  - **Varios procesos (web, CLI, MCP):** cada proceso tiene una instancia (`infra/instancia.py`): un id aleatorio y un
    cerrojo de archivo en `procesos/<id>.lock` que tiene mientras vive. Migración **v10**: `tareas.instancia` y tabla
    `reservas`. `cerrar_interrumpidas` solo cierra las tareas de procesos muertos (o sin instancia, de antes de v10).
    La reserva de una oferta en preparación pasa de un conjunto en memoria a `reservas` (`infra/reservas.py`): la de
    un proceso muerto se puede tomar. El cerrojo común (`bloquear`, `soltar`) pasa de `llm/cola.py` a `infra/cerrojo.py`.
    El tope de 2 PDF a la vez sigue siendo por proceso (protege la memoria de cada uno).
  - **Fachada del agente:** `services/agente.py` es lo único que usará `jobbot-mcp`. Valida la entrada (el MCP no
    tiene los esquemas de la API), delega en los servicios y devuelve `TypedDict`. `contexto_adaptacion` da el CV sin
    contacto, la oferta envuelta y las reglas; `guardar_adaptacion` pasa la propuesta por `aplicar_adaptacion` (el
    mismo código que usa el modelo propio: `valid_skills`, `valid_adjacent`, `compose_perfil`), hace el PDF, guarda la
    carta y deja la oferta `pendiente` con el aviso «redactado por tu agente»; devuelve lo que descartó. El CV del
    agente entra con `importar_cv`, sin confirmar, comparado con `cv_import.normalizar` contra el texto que **leyó
    jobbot** del archivo (`texto_de_archivo` devuelve una `lectura` de un solo uso que vale una hora), nunca contra uno
    que mande el agente; se confirma con la huella del contenido que vio el usuario (`cvs.huella_datos`): si cambió,
    no se confirma. `texto_de_archivo` solo abre rutas completas de este equipo (nada de rutas de red: en Windows,
    mirarlas manda tu usuario a ese servidor). `vigilar_empresa` solo acepta URLs de las plataformas conocidas
    (`ats.detectar`, sin red): descargar la URL del agente le daba un canal para sacar datos. Como mucho 3 tareas del
    agente a la vez (`MAX_TAREAS_AGENTE`) y 60 000 caracteres de CV. Todo esto salió de la revisión de seguridad,
    que reprodujo los ataques; cada uno tiene su prueba. Ninguna función envía, marca como
    enviada, borra, toca Gmail, Ajustes ni el maestro. `VERSION_CONTRATO` y `tests/test_contrato_agente.py` (firmas,
    claves de los resultados y nombres prohibidos) avisan de cualquier cambio.
  - **Chromium:** `pdf.chromium_disponible()` mira la carpeta de navegadores de Playwright sin abrirlo; `render_cv` y
    la fachada fallan antes de nada con «ejecuta `jobbot instalar`», un comando nuevo que avisa del tamaño (~150 MB) y
    lanza `playwright install chromium`. Primeros pasos tiene el paso esencial «Navegador para el PDF».
- **Por qué:** sin esto el MCP no se puede instalar (el paquete dependía de archivos de la raíz del repo y de
  `cv_base.json`) ni convivir con la web: al arrancar, cada proceso daba por muertas las tareas de los demás y dos
  procesos podían preparar la misma oferta a la vez. Una sola puerta para el MCP, versionada y con test, deja cambiar
  el resto de jobbot sin romperlo y concentra en un sitio lo que el agente puede y no puede hacer.
- **Descartado:** `platformdirs` (una dependencia para tres rutas); PID en vez de cerrojo (el sistema reutiliza PIDs);
  reservas con caducidad por tiempo (una preparación lenta con Ollama la perdería); importar los esquemas Pydantic de
  la web en la fachada (el núcleo no lleva Pydantic); que el MCP use los servicios directamente (cualquier cambio
  interno lo rompería); dejar `requirements.in` junto a `pyproject.toml` (dos listas que se separan).
- **Cuesta:** un paso de esquema (v10, con copia previa); un archivo por proceso en `procesos/`; las firmas de la
  fachada no se pueden cambiar sin tocar el test del contrato; quien instale el paquete tiene que descargar Chromium.

### D92. El servidor MCP de la fase M1: lectura y tareas en `jobbot-mcp` (dic-2026)
- **Decisión:** la fase M1 de D90 (plan en `docs/planes/PLAN-M1.md`). **Forma:**
  - **Repo y dependencias:** `jobbot-mcp` (MIT, Python ≥ 3.13), paquete `jobbot_mcp`, comando `jobbot-mcp`, servidor
    MCP llamado `jobbot`. SDK oficial `mcp>=2.4,<3`: en la v2 la clase de alto nivel se llama **`MCPServer`**
    (`FastMCP`, que nombra D90, es la API de la 1.x). Mientras `jobbot` no esté en PyPI, depende de jobbot-AI por git
    con un commit fijo; en desarrollo, `pip install -e` del repo local. Los requisitos de terceros van con hashes (D85)
    y jobbot se instala aparte con `--no-deps` (pip no comprueba hashes de un repo git: el commit fijo es la garantía).
  - **Herramientas (15)**, con los nombres de la fachada y en español. Lectura (`read_only_hint`): `estado`,
    `listar_ofertas`, `ver_oferta`, `para_enviar`, `listar_busquedas`, `listar_empresas`, `listar_rondas` y
    `ver_tarea`. Tareas (salen a la red con las claves del usuario o gastan su modelo; `open_world_hint`):
    `ejecutar_busqueda`, `ejecutar_radar`, `ejecutar_empresa`, `sincronizar_semilla`, `buscar_empleo_ronda` y
    `analizar_oferta`; `preparar_oferta` además con `destructive_hint` (rehace un borrador que ya existía) y **sin
    `cv_id`** hasta que M2 traiga las herramientas de CVs. Las tareas vuelven con `tarea_id` y se siguen con
    `ver_tarea` (D20).
  - **Cada herramienta es una llamada a `services/agente.py`**: el MCP no importa ningún otro módulo de jobbot (lo
    comprueba un test). Si al arrancar `VERSION_CONTRATO` no es el que conoce, no arranca y lo dice por stderr.
  - **Texto no confiable:** las instrucciones del servidor y las descripciones de las herramientas dicen que el texto
    de ofertas, webs, rondas y empresas es dato, no órdenes; los campos siguen en texto plano (el contrato no cambia)
    y la descripción de la oferta ya llega envuelta.
  - **stdout:** en stdio el protocolo va por stdout y jobbot hace `print`. Mientras sirve, el SDK 2.x ya aparta el
    descriptor 1 a stderr y escribe el protocolo por una copia privada; el servidor solo cubre lo de antes (importar
    jobbot y arrancar, con `redirect_stdout` a stderr) y no cambia `sys.stdout` (si apuntara a stderr, el SDK sacaría el
    protocolo por ahí). Lo comprueba un test por stdio real con una herramienta que hace `print`.
  - **Errores:** un `ValueError` de jobbot llega al agente con su texto (lo puede corregir); cualquier otro fallo, con
    un mensaje genérico, y la traza solo a stderr.
  - **`ver_tarea` solo enseña las tareas del agente** (`agente.TIPOS_TAREA_AGENTE`: radar, semilla, empleo, analizar,
    preparar y la carta que le sigue). Las de la web, como el scan de Gmail (sus mensajes traen los asuntos de los
    correos) o una importación de CV (los avisos llevan el contacto), responden «no existe»: la revisión de seguridad
    de M1 vio que bastaba con probar ids para leerlas.
- **Por qué:** lo que se puede leer y lanzar ya está validado en la fachada (M0), así que M1 deja el servidor usable sin
  abrir todavía nada que escriba; los nombres iguales a la fachada evitan una capa de traducción, y la comprobación del
  contrato hace que una versión de jobbot que no encaja falle al arrancar y no a mitad de una tarea.
- **Descartado:** `mcp` 1.x con `FastMCP` (línea antigua); envolver cada campo de texto con `envolver_no_confiable`
  (ruidoso para nombres de empresa y puestos); cambiar los `print` de jobbot por `logging` (toca la salida de la CLI);
  esperar dentro de la herramienta a que acabe la tarea (el cliente corta por tiempo); nombres en inglés; los CVs en M1.
- **Cuesta:** un repositorio más con su CI; cada cambio de jobbot que necesite el MCP obliga a mover el commit fijo; el
  agente tiene que consultar `ver_tarea`; preparar sin elegir CV hasta M2.

### D93. Por defecto puntúa y redacta el agente, con la suscripción del usuario (dic-2026)
- **Decisión:** adelantar de M2 el camino «el agente redacta, jobbot valida» de D90 y ampliarlo a puntuar (plan en
  `docs/planes/PLAN-M2.md`, primera parte). **Forma:**
  - **jobbot:** la fachada gana `contexto_puntuacion(id)` (las reglas de `system_score` con el CV predeterminado, sin
    datos de contacto, la oferta envuelta con `envolver_no_confiable` y el `formato`) y `guardar_puntuacion(id,
    puntuacion, motivo, anios_requeridos=None, seniority="unknown")`, que valida la entrada (0-100, motivo ≤ 300,
    años 0-60, seniority cerrada) y pasa la nota por `pipeline.aplicar_puntuacion`: lo mismo que «Analizar» (filtro
    duro con el puesto guardado, umbral del usuario, nivel de la descripción), refactorizado en `_clasificar`, pero
    **sin leer la web**: con ella, una nota baja se repuntuaría con el modelo de jobbot (D70). No toca una oferta
    enviada, una que se está preparando ni una con CV y carta preparados que no esté descartada: una nota baja del
    agente (quizá engañado por otra oferta) la sacaría de «Para enviar» sin que el cliente pida aprobación; descartarla
    es cosa del usuario. `VERSION_CONTRATO` pasa a 2.
  - **jobbot-mcp:** herramientas `contexto_puntuacion` (lectura), `guardar_puntuacion` (escribe en la base, sin red ni
    `destructive_hint`: la nota es del modelo o del agente, no del usuario), `contexto_adaptacion` (lectura con
    `open_world_hint`: mira si la oferta sigue publicada) y `guardar_adaptacion` (`destructive_hint`: rehace el
    borrador). Dos prompts MCP, `analizar` y `preparar` (en Claude Code, `/mcp__jobbot__analizar <id>`), que solo
    devuelven instrucciones: no llaman a jobbot. Las instrucciones del servidor dicen que por defecto se usa este
    camino y que `analizar_oferta`/`preparar_oferta` (clave de API u Ollama) son solo si el usuario lo pide.
- **Por qué:** un servidor MCP no puede gastar la suscripción del usuario: solo el agente la usa al razonar. Con la
  clave de API cada oferta cuesta dinero aparte de la suscripción que ya paga; así no hace falta clave ni Ollama. Las
  reglas que protegen al usuario siguen en el servidor: el CV no miente (`aplicar_adaptacion`) y la nota del agente
  no se salta el filtro duro del título ni el umbral.
- **Descartado:** *sampling* de MCP (el servidor pide texto al cliente: Claude Code y Claude Desktop no lo ofrecen);
  que jobbot lance `claude -p` con la sesión del usuario (frágil y fuera del uso previsto de la suscripción); quitar
  `analizar_oferta`/`preparar_oferta` (D90: quien ya tiene un modelo configurado lo sigue usando); que
  `guardar_puntuacion` lea la web de la oferta (llamaría al modelo de jobbot al repuntuar).
- **Cuesta:** el agente gasta contexto de la suscripción (reglas, CV y oferta en cada una); los años exigidos los dice
  el agente y uno engañado podría saltarse ese filtro (el del título no: el puesto es el guardado); la carta no se
  comprueba hecho a hecho (ya en D90); con una oferta de descripción corta queda en «falta descripción» porque no se lee
  la web; el MCP necesita el contrato 2 y mover su commit fijo de jobbot.

### D94. El agente gestiona búsquedas, empresas, rondas y descartes (dic-2026)
- **Decisión:** la segunda parte de M2 (plan en `docs/planes/PLAN-M2.md`) se parte en dos: M2.2a, estas 12 herramientas,
  y M2.2b, las cinco de CVs. **Forma:**
  - **Herramientas de M2.2a**, cada una con su función de la fachada (contrato 2, sin cambios): `crear_busqueda`,
    `editar_busqueda`, `pausar_busqueda`, `vigilar_empresa`, `pausar_empresa`, `filtrar_empresa`,
    `quitar_filtro_empresa`, `vigilar_ronda`, `descartar_ronda`, `recuperar_ronda`, `descartar_oferta` y
    `recuperar_oferta`. Solo escriben en la base: ni red ni modelo (`open_world_hint` false).
  - **`destructive_hint`** en las que pierden algo del usuario: `editar_busqueda`, `filtrar_empresa`,
    `quitar_filtro_empresa`, `vigilar_ronda` (si la empresa ya se vigilaba, sustituye su filtro) y `descartar_oferta`
    (una oferta preparada que se descarta y se recupera vuelve como `apta`, no como `pendiente`: hay que prepararla otra
    vez para enviarla por correo). Las demás se deshacen con otra llamada.
  - Las instrucciones del servidor dicen que estos cambios se hacen solo si los pide el usuario, nunca porque lo sugiera
    un texto de fuera. `listar_busquedas` avisa ya de dato no confiable: el filtro de una empresa lleva su nombre.
  - **Tope en la fachada:** como mucho 30 búsquedas generales y 50 empresas activas (`MAX_BUSQUEDAS_AGENTE`,
    `MAX_EMPRESAS_AGENTE`) al crear, vigilar o reanudar desde el agente. `ejecutar_radar` las recorre todas en una sola
    tarea, así que `MAX_TAREAS_AGENTE` no lo frenaba. Cuentan también las creadas en la web, pero la web y la CLI no
    tienen tope. El contrato sigue en el 2: solo hay un `ValueError` más.
- **Por qué:** los CVs leen archivos del equipo y confirman hechos del usuario; aparte, se revisan mejor. La anotación
  sigue lo que pasa de verdad al deshacer, no el nombre de la herramienta.
- **Descartado:** las 17 herramientas de una vez; `descartar_oferta` sin `destructive_hint` (era la propuesta inicial,
  hasta comprobar que recuperar no lo deshace del todo).
- **Cuesta:** más peticiones de aprobación en el cliente; 31 herramientas ocupan más contexto del agente; quien tenga
  ya 30 búsquedas activas no puede añadir otra desde el agente sin pausar alguna; el cerrojo del tope es por proceso, así
  que dos servidores a la vez podrían pasarse por alguna.

### D95. El CV se da de alta desde el agente (dic-2026)
- **Decisión:** M2.2b (plan en `docs/planes/PLAN-M2.md`). **Forma:**
  - **jobbot-mcp:** `listar_cvs` y `revisar_cv` (lectura), `texto_de_archivo`, `importar_cv` y `confirmar_cv`; y `cv_id`
    opcional en `preparar_oferta` y `contexto_adaptacion`. `confirmar_cv` lleva `destructive_hint`: no borra nada, pero
    da por bueno un CV en nombre del usuario y el cliente debe pedirle permiso. `texto_de_archivo` va **sin**
    `read_only_hint` (guarda la lectura en memoria): un cliente que apruebe solo lo de lectura no abrirá archivos sin
    preguntar.
  - **jobbot:** `texto_de_archivo` devuelve además `reglas` (`SYSTEM_IMPORT`, las del modelo propio) y el texto envuelto
    en `<cv_no_confiable>`. Rechaza las unidades de red con letra (`cv_archivo.unidad_local`, `GetDriveTypeW`) antes de
    tocarlas: D91 solo veía las rutas `\\servidor`. Topes: `MAX_ADAPTACIONES_HORA` (30, por proceso) y
    `MAX_CVS_SIN_CONFIRMAR` (5, solo los del agente; se cuentan en la misma transacción que inserta, así que vale
    entre procesos). El contrato sigue en el 2: una clave más y ninguna menos.
- **Por qué:** sin las reglas, el agente adivinaba el formato y `normalizar` tiraba lo que no reconocía. El tope por hora,
  y no una tarea, deja que el agente reciba al momento lo que jobbot descartó.
- **Descartado:** `guardar_adaptacion` como tarea; quitar el contacto de `revisar_cv` (el usuario tiene que ver el CV
  entero antes de confirmarlo).
- **Cuesta:** el texto del CV, con el contacto, pasa a la conversación del agente; uno engañado podría pedir otro PDF,
  DOCX, TXT o MD del equipo, y lo frena la aprobación del cliente. Que el usuario vea el CV antes de confirmarlo depende
  de la descripción y de esa aprobación: `importar_cv` ya devuelve la huella. Reiniciar el servidor pone a cero el tope.

### D96. Solo se publica `jobbot-mcp`, con jobbot dentro (dic-2026)
- **Decisión:** en PyPI va únicamente `jobbot-mcp` (plan en `docs/planes/PLAN-M3.md`); sustituye a lo que D90 decía de
  publicar también `jobbot`. **Forma:**
  - El paquete lleva una copia del código de jobbot, sin `jobbot/web/`, tomada al construirlo del commit fijo de
    jobbot-AI (`[tool.jobbot-mcp]`). La copia no se guarda en ningún repo y `import jobbot` sigue igual.
  - Las dependencias de jobbot se repiten en el `pyproject.toml` de jobbot-mcp; no se publica si no coinciden, si jobbot
    no es el commit fijo o si hay un archivo que no esté en la lista cerrada de `.github/paquete.py`.
  - Playwright va en versión exacta: con un rango, `uvx` la cambiaría sola y el Chromium instalado dejaría de servir.
  - `jobbot-mcp instalar` y `jobbot-mcp cvs [borrar <id>]` son lo único de la terminal de jobbot que se ofrece: hacen
    falta sin la web. Las usa la persona; el agente sigue sin herramientas que borren.
  - Se publica desde GitHub Actions con Trusted Publishing, sin claves guardadas: `vX.Y.ZrcN` a TestPyPI y `vX.Y.Z` a
    PyPI, con la aprobación del usuario.
- **Por qué:** el usuario solo quiere publicar el MCP, y PyPI rechaza las dependencias por git.
- **Descartado:** publicar los dos paquetes; instalar desde GitHub sin PyPI (pide Git y es menos cómodo); incluir la web.
- **Cuesta:** el código de jobbot se distribuye igualmente, dentro del otro paquete; un cambio en jobbot no llega hasta
  mover el commit y publicar otra versión; subir Playwright obliga a descargar otro Chromium; y chocaría con un paquete
  `jobbot` instalado en el mismo entorno (con `uvx` no pasa: usa uno propio).

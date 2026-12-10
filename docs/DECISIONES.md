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

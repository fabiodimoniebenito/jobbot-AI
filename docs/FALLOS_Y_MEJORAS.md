# Fallos conocidos y propuestas

Estado a 21-nov-2026, tras el primer `scan` completo de la etiqueta `ofertas` (68 correos, ~250 ofertas).
Orden: de mayor a menor impacto.

## 1. ~~Ofertas duplicadas con empresa errónea~~ (prevención hecha, dic-2026)
**Resuelto para ofertas nuevas.** `extract_job_cards()` corta el correo en una tarjeta por oferta y el modelo puntúa una
tarjeta por llamada; el enlace es siempre el de la tarjeta y, si la empresa del modelo no aparece en ella, la oferta
lleva un aviso. **Pendiente**: los duplicados que ya estaban guardados (una empresa, dos entradas). Comprobar con alertas reales que las
tarjetas cortan bien (si LinkedIn cambia el formato del correo, revisar `extract_job_cards`).

**Qué pasa.** El modelo barato mezcla empresas y enlaces cuando una alerta trae varias ofertas. Resultado: la misma
oferta aparece dos veces con empresas distintas y el mismo enlace. Con borrador generado hay 8 grupos
(empresa A/empresa B con el mismo enlace, o la misma empresa dos veces). Una de las dos empresas es falsa y **su carta menciona la empresa equivocada**.
**Causa.** Se le pide a Haiku extraer muchas ofertas de un HTML aplanado a texto; pierde la asociación empresa↔enlace.
**Propuesta.** Extraer en Python la "tarjeta" de cada oferta (texto entre un enlace de oferta y el siguiente: título,
empresa, ubicación) y pasarle al modelo una oferta por tarjeta, o validar su empresa contra el texto de la tarjeta.
Para lo ya guardado: conservar el borrador cuya empresa aparece en la tarjeta del enlace y marcar el otro como
duplicado erróneo (y borrar su carta).
**Limpieza hecha (21-nov).** Se quitaron 9 duplicados comparando la empresa con el texto de la tarjeta del correo
(quedan 49 borradores). Pendiente: una empresa con dos entradas casi iguales. **Sigue sin prevención**: el próximo `scan` puede
volver a generarlos hasta que se implemente la extracción por tarjeta.
**Hecho ya.** `resolve_url()` corrige el enlace por título para ofertas nuevas, pero con títulos idénticos no distingue
empresa. Los datos antiguos no se corrigieron.

## 2. Descripciones truncadas → puntuaciones y cartas poco fiables (alto; en parte resuelto, dic-2026)
**Hecho.** Campo `info` (`baja`/`alta`, `nivel_info()`, umbral `INFO_MIN_PALABRAS`). Con info baja la oferta queda en
`falta descripción` sin gastar el modelo de redacción, y `completar <id> <descripción>` la repuntúa y prepara el
borrador. **Pendiente**: leer InfoJobs/Indeed u otras fuentes con descripción completa.

**Qué pasa.** LinkedIn manda el correo con título, empresa y ubicación, sin requisitos. `fetch_page` no puede leer
LinkedIn. Casi todas las cartas se basan solo en el título ("la oferta no incluye requisitos", dicen los avisos) y son
genéricas. Puntuaciones como 85 no significan encaje real.
**Propuesta.**
- Marcar cada oferta con `info: baja|alta` según haya o no requisitos, y mostrarlo en `ofertas.html` y `review`.
- **No generar carta con Sonnet cuando la info es baja**: guardar solo la oferta y generar la carta cuando el usuario
  pegue la descripción con `add` (ahorra dinero y evita cartas vacías).
- Añadir `py jobbot.py add --id <pendiente>` que reutilice el borrador y reciba la descripción pegada.
- Valorar leer InfoJobs/Indeed (más abiertos) o recibir las alertas en otro formato.

## 3. ~~Sin bloqueo de archivos: los procesos se pisan~~ (resuelto, dic-2026)
**Resuelto.** Los datos están en SQLite (`data/jobbot.db`) y cada oferta se guarda en su propia transacción.

**Qué pasa.** `scan` carga `pendientes.json` al empezar cada correo y lo guarda al terminar. Una limpieza manual hecha
mientras corría el `scan` fue deshecha: los borradores borrados volvieron, con la carpeta ya eliminada (rutas rotas).
**Propuesta.** Archivo de bloqueo (`.lock`) al empezar `scan`/`review`/`add` y salir con aviso si ya existe; o mover los
datos a SQLite (`sqlite3` ya viene con Python), que además da consultas y transacciones.

## 4. Fragilidad del JSON del modelo (medio)
**Qué pasa.** `claude_json()` extrae el JSON con la regex `\{.*\}`. Con `max_tokens` bajo se cortaba a medias (el primer
`scan` falló en ~50 de 68 correos); aún quedan fallos puntuales (`Expecting ':' delimiter`). No hay reintentos.
**Propuesta.** Usar salida estructurada / tool use con esquema JSON, reintentar una vez ante error de parseo, y procesar
de una en una las ofertas de correos largos. Subir `max_tokens` según el nº de enlaces del correo.

## 5. El filtro de nivel depende del modelo (medio)
**Qué pasa.**
- `anios_requeridos` lo rellena el modelo; si lo deja vacío, una oferta de 3+ años solo se frena por la puntuación.
  Se quitó la regex de respaldo porque daba falsos positivos ("50+ años" de antigüedad de la empresa).
- La regex del título incluye `staff`, `lead`, `principal`: descartó "STAFF 40H TEMPORAL BAJA" (dependiente) por error.
  Sin importancia aquí, pero fallaría con "Staff" = personal o "Lead generation".
**Propuesta.** Regex de respaldo **acotada**: años solo junto a palabras de requisito ("mínimo", "al menos",
"requerimos", "experiencia de N años"). Cambiar `staff`/`principal` por `staff engineer|principal engineer|tech lead|
team lead`. Registrar `anios_requeridos` en `ofertas.json` para auditar.

## 6. La adaptación del CV no se guarda (medio; en parte resuelto, dic-2026)
**Hecho.** `perfil_cierre`, `competencias` y `adyacentes` se guardan en la base. **Falta** el comando `regenerar <id>`.

**Qué pasa.** `perfil_cierre` y las competencias destacadas no se persisten. Al regenerar un PDF (se hizo con 4
borradores restaurados) se pierde la adaptación y sale el perfil base.
**Propuesta.** Guardar en `pendientes.json` los campos `perfil_cierre`, `competencias_destacadas` y
`competencias_adyacentes_destacadas`, y un comando `regenerar <id>` que rehaga el PDF sin llamar al modelo.

## 7. Casi ningún borrador se puede enviar por correo (medio)
**Qué pasa.** Las ofertas de LinkedIn no traen email de contacto: solo se puede aplicar a mano con el enlace. El flujo
`review → [s]` casi no se usa.
**Propuesta.** Aceptarlo y optimizar el flujo manual: en `review`, abrir el enlace y la carpeta del PDF, copiar la
carta al portapapeles (`clip` en Windows) y pasar al siguiente. Quitar la opción de envío si no hay email.

## 8. Calibración de la puntuación (medio-bajo)
**Qué pasa.** Haiku concentra casi todo entre 50 y 60; hay 40+ borradores en 50-60 y varios descartados en 45. El
umbral (`MIN_SCORE`, 50 en el `.env` local, 65 en `.env.example`) separa casi al azar.
**Propuesta.** Puntuar por sub-criterios en el JSON (nivel, stack, ubicación, idioma) y calcular la nota en Python con
los pesos; así se puede ajustar sin tocar el prompt. Calibrar con 15-20 ofertas que el usuario puntúe a mano.

## 9. Ubicación sin criterio explícito (medio-bajo)
**Qué pasa.** Se aceptan ofertas de la UE (decisión del usuario), pero el modelo puntúa ubicación a ojo y a veces
la deja vacía. Hay ofertas en Lisboa, París o Países Bajos mezcladas con las de Madrid o remoto.
**Propuesta.** Campo `modalidad` (remoto/híbrido/presencial) y `pais` extraídos, y regla en Python: presencial/híbrido
fuera de Madrid penaliza; remoto España/UE no. Configurable en `.env`.
**En parte resuelto (7-dic-2026, D54):** `modalidad` y `pais` se deducen en Python (`domain/lugares.py`) y la lista
filtra por ciudad, país, remoto e híbrido. Falta la regla que penaliza la ubicación en la puntuación.

## 10. Coste sin visibilidad (bajo)
**Qué pasa.** No se registra cuánto gasta cada `scan`. Cada borrador usa Sonnet aunque la oferta sea de baja información.
**Propuesta.** Registrar tokens y coste estimado por ejecución (`usage` de la respuesta) y mostrarlos al final de
`scan`. Considerar Haiku también para la carta si el usuario la retoca siempre.

## 11. Ruido en los avisos (bajo)
**Qué pasa.** El modelo avisa "revisa las fechas" de empleos del CV porque cree que son futuras (son correctas).
**Propuesta.** Indicar en el prompt la fecha de hoy (`dt.date.today()`) o filtrar ese tipo de aviso.

## 12. Competencias adyacentes sin usar (bajo)
**Qué pasa.** Todas siguen en `VERIFICAR`, así que la función de destacar tecnologías afines no tiene efecto todavía.
**Propuesta.** El usuario confirma cuáles son ciertas y pone el nivel; probar con una oferta que pida esa tecnología.

## 13. Higiene del proyecto (bajo)
- `salidas/` conserva carpetas de borradores ya borrados o duplicados (hay más carpetas que pendientes). Añadir un
  comando de limpieza que borre las que no tengan oferta en la base.
- ~~`.env.example` contiene un correo real~~: resuelto. Además `cv_base.json` (datos reales) pasó a `.gitignore` y hay
  un `cv_base.example.json` ficticio para publicar.
- Las claves van en texto plano en `.env`: usar el Administrador de credenciales de Windows (`keyring`) si el proyecto
  se comparte.
- `requirements.txt` sin versiones fijadas: fijarlas.
- Dependencias de formato: la carta solo sale en español o inglés según la oferta; ofertas en otros idiomas (francés,
  portugués) generan carta en español.

## 14. Preparar con Ollama tarda minutos y falla si coincide con un scan (en parte resuelto, dic-2026)
**Qué pasa.** Sin GPU, `qwen2.5:14b` va al 100 % en CPU: un "Preparar" tardó 7 minutos y otro acabó en un 500 de Ollama
tras 8, los dos mientras "Leer alertas" puntuaba correos con el otro modelo.
**Resuelto en parte (D66).** Las llamadas a Ollama van de una en una, también entre la web y la CLI: ya no compiten por
la CPU ni cargan dos modelos a la vez. Una carta sola sigue tardando minutos en CPU.
**Propuesta.** Redactar con `qwen2.5:7b` (Ajustes > Modelo de redacción) o un proveedor aparte para la redacción
(Anthropic para la carta, Ollama para puntuar).

## 15. ~~`guardar_adaptacion` no cuenta para el tope de tareas del agente~~ (resuelto, 29-dic-2026)
**Qué pasaba.** Hace el PDF en la misma llamada (unos 10 s), no como tarea, así que no pasa por `MAX_TAREAS_AGENTE`. Un
agente engañado puede encadenar muchas: cada una hace un PDF y visita la web de la oferta. No gasta el modelo de jobbot,
solo se hacen 2 PDF a la vez por proceso (D84) y el cliente puede pedir aprobación (`destructive_hint`).
**Arreglo (D95).** Tope propio en la fachada: 30 por hora y proceso. `contexto_adaptacion` también visita la web de la
oferta y sigue sin tope (no hace PDF ni gasta el modelo).

## 16. ~~El agente puede crear búsquedas y empresas sin límite~~ (resuelto, 29-dic-2026)
**Qué pasaba.** `crear_busqueda`, `vigilar_empresa` y `vigilar_ronda` no tenían tope en la fachada, y `ejecutar_radar` las
recorre todas en una sola tarea, así que `MAX_TAREAS_AGENTE` no lo frena. Un agente engañado puede crear cientos y
agotar la cuota de Adzuna o Jooble del usuario (una petición por búsqueda y fuente). Comprobado por stdio: 150 seguidas.
El cliente puede pedir aprobación de cada llamada, pero no si el usuario las permitió siempre.
**Arreglo (D94).** En la fachada, como mucho 30 búsquedas y 50 empresas activas al crear y al reanudar, solo para el
agente. Repetido el abuso por stdio: se para en 30 y en 50.

## 17. ~~Descartar una oferta mientras se prepara se perdía~~ (resuelto, dic-2026)
**Qué pasaba.** `descartar` y `recuperar` no miraban la reserva de la oferta (D91): se aceptaban mientras se escribía la
carta y, al acabar, esta guardaba `pendiente` encima, sin avisar. Pasaba igual desde la web, la CLI y el MCP.
**Arreglo.** Toman la reserva, como `enviada_a_mano` y `enviar`: durante la preparación responden «ya se está
preparando» y no cambian nada. Un test para la carta a medias, descarta, la reanuda y comprueba el estado.

## 18. Recuperar una oferta sin puntuar la deja como `apta` (bajo, dic-2026)
**Qué pasa.** `acciones.recuperar` (D69) da `apta` a cualquier oferta con la descripción completa, aunque nunca se haya
puntuado: en la prueba de M2, una `nueva` con encaje 10 volvió como `apta`. No se pierde nada, pero parece que ha pasado
el filtro.
**Propuesta.** Si no tiene puntuación ni está analizada, devolverla a `nueva`, sea cual sea su descripción.

## Orden sugerido
1. Duplicados con empresa errónea (nº 1) y bloqueo de archivos (nº 3): afectan a la corrección de los datos.
2. Info baja → sin carta automática (nº 2) y persistencia de la adaptación (nº 6): ahorran coste y trabajo.
3. JSON estructurado con reintento (nº 4) y filtro de nivel acotado (nº 5): robustez.
4. El resto según el uso real.

# Plan M2 del MCP: las herramientas que escriben

Estado: **hecha** (29-dic-2026), en `main` de los dos repos y probada con un agente real: 36 herramientas.
Decisiones: D90 (rumbo), D93, D94 y D95. Fase anterior: M1 (`PLAN-M1.md`); siguiente: M3 (publicar), sin plan todavía.

## Contexto
M1 dejó un servidor que lee y lanza tareas, pero puntuar y preparar gastaban el modelo configurado en jobbot. M2 añade
lo que escribe. Se adelantó la parte que más se usa: que puntúe y redacte el agente, con la suscripción del usuario.

## M2.1 Puntúa y redacta el agente (D93) — hecha
- **jobbot:** `contexto_puntuacion` y `guardar_puntuacion` en la fachada; `VERSION_CONTRATO = 2`.
- **jobbot-mcp:** esas dos herramientas más `contexto_adaptacion` y `guardar_adaptacion` (19 en total), los prompts
  `analizar` y `preparar`, `CONTRATO = 2` y el commit fijo de jobbot en `4779af6`.
- **Comprobado:** 45 tests con jobbot instalado desde GitHub, como en el CI; por stdio real, con datos de la demo, hace el
  PDF y descarta una competencia inventada.
- **CI:** `pip-audit` ignora CVE-2026-137940 de Pillow (sin versión corregida; solo afecta a `ImageMath`, que no se usa).
  Quitar la excepción cuando salga el arreglo.
- **Probado** en Claude Code y Claude Desktop (23-dic-2026). Salió un aviso falso, «el CV no indica ciudad»: `cv_for_tailor`
  quitaba la ubicación junto con el contacto. Ahora la deja; correo, enlaces y carné siguen fuera.

## M2.2a Búsquedas, empresas, rondas y ofertas (D94) — hecha
Las funciones ya estaban en la fachada desde M0 (D91); en jobbot-mcp se exponen 12 (31 herramientas en total) y el
commit fijo de jobbot pasó a `06013bd`, con la ubicación del CV, el tope del agente y el arreglo de descartar. El
contrato sigue en el 2.
- **Búsquedas:** `crear_busqueda`, `editar_busqueda`, `pausar_busqueda`.
- **Empresas:** `vigilar_empresa`, `pausar_empresa`, `filtrar_empresa`, `quitar_filtro_empresa`.
- **Semilla:** `vigilar_ronda`, `descartar_ronda`, `recuperar_ronda`.
- **Ofertas:** `descartar_oferta`, `recuperar_oferta`.

**Comprobado (29-dic-2026):** 71 tests, también en un entorno limpio con jobbot instalado desde GitHub; por stdio real;
y con herramienta prohibida, import fuera de la fachada, anotación cambiada o contrato distinto, los tests fallan.
La revisión de seguridad encontró que el agente podía crear búsquedas y empresas sin límite: la fachada pone ahora un
tope (30 y 50 activas; `../FALLOS_Y_MEJORAS.md`, nº 16).
La revisión del PR vio que descartar una oferta mientras se prepara se perdía: arreglado en jobbot (nº 17).
**En `main`** (29-dic-2026): jobbot-AI, PR #24 y #25; jobbot-mcp, PR #3 y #4.

## M2.2b Los CVs (D95) — hecha
- **CVs:** `listar_cvs`, `texto_de_archivo`, `importar_cv`, `revisar_cv` y `confirmar_cv`. Con ellas entra `cv_id` en
  `preparar_oferta` y `contexto_adaptacion`. La descripción de `confirmar_cv` obliga a enseñar antes el CV al usuario.

Siguen fuera: enviar, marcar como enviada, borrar, Gmail, Ajustes y los hechos del CV (D73, D90).

### Cómo ha quedado
- **`texto_de_archivo`** devuelve también las `reglas` de importar (sin ellas el agente no sabía a qué formato pasar el
  CV) y el texto envuelto en `<cv_no_confiable>`; rechaza las unidades de red con letra antes de tocarlas.
- **Topes en la fachada:** 30 `guardar_adaptacion` por hora (`../FALLOS_Y_MEJORAS.md`, nº 15) y 5 CVs del agente sin
  confirmar, contados al insertar para que valgan entre procesos.
- **Anotaciones:** `destructive_hint` en `confirmar_cv`; `texto_de_archivo` sin `read_only_hint`.
- **Test de nombres prohibidos** de jobbot-mcp: las cuatro herramientas con `cv` en el nombre se permiten por su nombre
  exacto; cualquier otra sigue fallando.
- **Comprobado (29-dic-2026):** 87 tests en jobbot-mcp, también en un entorno limpio con jobbot instalado desde GitHub;
  por stdio real, con un CV ficticio, quita la competencia inventada, se para en 5 CVs y rechaza rutas de red.
- **Sin probar:** una unidad de red de verdad (en los tests, simulada).

**En `main`** (29-dic-2026): jobbot-AI, PR #26 (`e6aa17f`, el commit fijo); jobbot-mcp, PR #5.

### Verificación
- [x] Tests de cada herramienta contra la fachada y los de lo prohibido, en verde.
- [x] `revision-seguridad`: APTO. Riesgos asumidos en D95: dependen de que el cliente pida permiso.
- [x] Prueba con un agente de verdad (Claude Code, 29-dic-2026) y `JOBBOT_DATA` en `data\prueba`: creó y pausó una
  búsqueda, descartó y recuperó una oferta y dio de alta un CV ficticio, que enseñó entero y confirmó cuando el usuario
  dijo que sí; con él se puede pedir el contexto de una oferta. Solo cambió lo pedido. No se probó en Claude Desktop, ni
  las herramientas de empresas y rondas (solo en los tests).
- Visto en la prueba: una oferta `nueva` con la descripción completa, descartada y recuperada, vuelve como `apta` aunque
  no esté puntuada (`../FALLOS_Y_MEJORAS.md`, nº 18).

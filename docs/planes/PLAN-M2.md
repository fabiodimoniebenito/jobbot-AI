# Plan M2 del MCP: las herramientas que escriben

Estado: en curso. **Primera parte (D93), hecha:** en `main` de jobbot-AI (PR #20) y de jobbot-mcp
(23-dic-2026). **Segunda parte:** aprobada el 29-dic-2026 y
partida en dos; M2.2a, escrita y sin fusionar; M2.2b (CVs), pendiente. Decisiones: D90 (rumbo), D93 y D94.
Fase anterior: M1 (`PLAN-M1.md`).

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

## M2.2a Búsquedas, empresas, rondas y ofertas (D94) — escrita, sin fusionar
Las funciones ya estaban en la fachada desde M0 (D91); en jobbot-mcp se exponen 12 (31 herramientas en total) y el
commit fijo de jobbot pasa a `0eacc43`, que trae la ubicación del CV y el tope del agente. El contrato sigue en el 2.
- **Búsquedas:** `crear_busqueda`, `editar_busqueda`, `pausar_busqueda`.
- **Empresas:** `vigilar_empresa`, `pausar_empresa`, `filtrar_empresa`, `quitar_filtro_empresa`.
- **Semilla:** `vigilar_ronda`, `descartar_ronda`, `recuperar_ronda`.
- **Ofertas:** `descartar_oferta`, `recuperar_oferta`.

**Comprobado (29-dic-2026):** 71 tests, también en un entorno limpio con jobbot instalado desde GitHub; por stdio real;
y con herramienta prohibida, import fuera de la fachada, anotación cambiada o contrato distinto, los tests fallan.
La revisión de seguridad encontró que el agente podía crear búsquedas y empresas sin límite: la fachada pone ahora un
tope (30 y 50 activas; `../FALLOS_Y_MEJORAS.md`, nº 16).
La revisión del PR vio que descartar una oferta mientras se prepara se perdía: arreglado en jobbot (nº 17).
**Falta:** mover el commit fijo de jobbot-mcp al `main` que traiga ese arreglo, fusionar las herramientas en `main` de jobbot-mcp y una prueba con un agente de verdad sobre `data\prueba`.

## M2.2b Los CVs — pendiente
- **CVs:** `listar_cvs`, `texto_de_archivo`, `importar_cv`, `revisar_cv` y `confirmar_cv`. Con ellas entra `cv_id` en
  `preparar_oferta` y `contexto_adaptacion`. La descripción de `confirmar_cv` obliga a enseñar antes el CV al usuario.

Siguen fuera: enviar, marcar como enviada, borrar, Gmail, Ajustes y los hechos del CV (D73, D90).

### Enfoque aprobado
- **Tope de `guardar_adaptacion`:** un límite propio en la fachada, no una tarea: así el agente recibe al momento lo que
  jobbot descartó (`../FALLOS_Y_MEJORAS.md`, nº 15). Sin hacer.
- **Unidades de red con letra (`Z:`)** en `texto_de_archivo`: rechazarlas; hoy no se distinguen de un disco local (venía de
  M1). Sin hacer.
- **Anotaciones** `destructive_hint` en `confirmar_cv`.
- **Test de nombres prohibidos** de jobbot-mcp: hoy rechaza cualquier nombre con `cv`; se permiten por su
  nombre exacto esas cinco, sin quitar la comprobación.

### Verificación
Tests de cada herramienta contra la fachada, los de lo prohibido en verde, `revision-seguridad` y una prueba real con
`JOBBOT_DATA` en `data\prueba`.

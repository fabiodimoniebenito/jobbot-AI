# Plan M2 del MCP: las herramientas que escriben

Estado: en curso. **Primera parte (D93), hecha:** en `main` de jobbot-AI (PR #20) y de jobbot-mcp
(23-dic-2026). **Segunda parte:** aprobada el 29-dic-2026 y
partida en dos; M2.2a, en `main`; M2.2b (CVs), escrita y sin fusionar. Decisiones: D90 (rumbo), D93, D94 y D95.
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

## M2.2a Búsquedas, empresas, rondas y ofertas (D94) — en `main`, falta la prueba real
Las funciones ya estaban en la fachada desde M0 (D91); en jobbot-mcp se exponen 12 (31 herramientas en total) y el
commit fijo de jobbot pasa a `06013bd`, con la ubicación del CV, el tope del agente y el arreglo de descartar. El contrato sigue en el 2.
- **Búsquedas:** `crear_busqueda`, `editar_busqueda`, `pausar_busqueda`.
- **Empresas:** `vigilar_empresa`, `pausar_empresa`, `filtrar_empresa`, `quitar_filtro_empresa`.
- **Semilla:** `vigilar_ronda`, `descartar_ronda`, `recuperar_ronda`.
- **Ofertas:** `descartar_oferta`, `recuperar_oferta`.

**Comprobado (29-dic-2026):** 71 tests, también en un entorno limpio con jobbot instalado desde GitHub; por stdio real;
y con herramienta prohibida, import fuera de la fachada, anotación cambiada o contrato distinto, los tests fallan.
La revisión de seguridad encontró que el agente podía crear búsquedas y empresas sin límite: la fachada pone ahora un
tope (30 y 50 activas; `../FALLOS_Y_MEJORAS.md`, nº 16).
La revisión del PR vio que descartar una oferta mientras se prepara se perdía: arreglado en jobbot (nº 17).
**En `main` de jobbot-mcp** (PR #3 y #4, 29-dic-2026). **Falta:** una prueba con un agente de verdad sobre `data\prueba`.

## M2.2b Los CVs (D95) — escrita, sin fusionar
- **CVs:** `listar_cvs`, `texto_de_archivo`, `importar_cv`, `revisar_cv` y `confirmar_cv`. Con ellas entra `cv_id` en
  `preparar_oferta` y `contexto_adaptacion`. La descripción de `confirmar_cv` obliga a enseñar antes el CV al usuario.

Siguen fuera: enviar, marcar como enviada, borrar, Gmail, Ajustes y los hechos del CV (D73, D90).

### Cómo ha quedado
- **`texto_de_archivo`** devuelve también las `reglas` de importar (sin ellas el agente no sabía a qué formato pasar el
  CV) y el texto envuelto en `<cv_no_confiable>`; rechaza las unidades de red con letra antes de tocarlas.
- **Topes en la fachada:** 30 `guardar_adaptacion` por hora (`../FALLOS_Y_MEJORAS.md`, nº 15) y 5 CVs del agente sin
  confirmar.
- **Anotaciones:** `destructive_hint` en `confirmar_cv`; `texto_de_archivo` sin `read_only_hint`.
- **Test de nombres prohibidos** de jobbot-mcp: las cuatro herramientas con `cv` en el nombre se permiten por su nombre
  exacto; cualquier otra sigue fallando.
- **Falta:** fusionar la fachada en `main` de jobbot-AI, mover a ese commit el fijo de jobbot-mcp, fusionar las
  herramientas y probarlas con un agente de verdad. El rechazo de unidades de red no se ha probado con una de verdad.

### Verificación
Tests de cada herramienta contra la fachada, los de lo prohibido en verde, `revision-seguridad` y una prueba real con
`JOBBOT_DATA` en `data\prueba`.

# Plan M2 del MCP: las herramientas que escriben

Estado: en curso. **Primera parte (D93), hecha:** en `main` de jobbot-AI (PR #20) y de jobbot-mcp
(23-dic-2026). **Segunda parte: borrador, sin aprobar.** Decisiones: D90
(rumbo) y D93. Fase anterior: M1 (`PLAN-M1.md`).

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

## M2.2 El resto de las herramientas — borrador
Las funciones ya están en la fachada desde M0 (D91); falta exponerlas:
- **Búsquedas:** `crear_busqueda`, `editar_busqueda`, `pausar_busqueda`.
- **Empresas:** `vigilar_empresa`, `pausar_empresa`, `filtrar_empresa`, `quitar_filtro_empresa`.
- **Semilla:** `vigilar_ronda`, `descartar_ronda`, `recuperar_ronda`.
- **Ofertas:** `descartar_oferta`, `recuperar_oferta`.
- **CVs:** `listar_cvs`, `texto_de_archivo`, `importar_cv`, `revisar_cv` y `confirmar_cv`. Con ellas entra `cv_id` en
  `preparar_oferta` y `contexto_adaptacion`. La descripción de `confirmar_cv` obliga a enseñar antes el CV al usuario.

Siguen fuera: enviar, marcar como enviada, borrar, Gmail, Ajustes y los hechos del CV (D73, D90).

### Por decidir antes de aprobarla
- **Tope de `guardar_adaptacion`:** como tarea o con un límite propio en la fachada (`../FALLOS_Y_MEJORAS.md`, nº 15).
- **Unidades de red con letra (`Z:`)** en `texto_de_archivo`: hoy no se distinguen de un disco local (venía de M1).
- **Anotaciones** de cada herramienta, sobre todo `destructive_hint` en `confirmar_cv` y en las de descartar.
- **Test de nombres prohibidos** de jobbot-mcp: hoy rechaza cualquier nombre con `cv`; hay que permitir solo esas
  herramientas, sin quitar la comprobación.

### Verificación
Tests de cada herramienta contra la fachada, los de lo prohibido en verde, `revision-seguridad` y una prueba real con
`JOBBOT_DATA` en `data\prueba`.

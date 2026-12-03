name: actualizar-docs
description: Úsala al terminar cualquier cambio en jobbot (código, comandos, configuración, esquema, decisiones o fases): revisa qué documentos han quedado desactualizados y los corrige.
---

# Mantener la documentación al día

Al terminar un cambio, y **antes** de dar el trabajo por acabado o de proponer el mensaje de commit, revisa qué
documentos describen lo que acabas de cambiar y actualízalos en el mismo cambio. Un documento que contradice al código
es peor que no tener documento.

## 1. Qué ha cambiado

- `git status --short` y `git diff --stat` (y `git diff` de los archivos de código) para ver el alcance real.
- Anota en una lista corta qué cambia **para quien usa o mantiene jobbot**: comandos, opciones, variables de entorno,
  flujo del pipeline, esquema, módulos o funciones movidas, dependencias, decisiones, fase del plan, fallos resueltos.

## 2. Qué documento toca cada cambio

| Si cambia… | Actualiza |
|---|---|
| Un comando o una opción de la CLI | Tabla "Uso" de `README.md`, comandos de `docs/MANUAL.md`, sección "Comandos" de `CLAUDE.md` |
| El flujo (qué hace `scan`, `radar`, `preparar`…, estados de una oferta) | "Cómo decide" de `README.md`, `docs/MANUAL.md`, "Pipeline"/"Radar" de `CLAUDE.md` |
| Un módulo, función o capa (nuevo, movido, renombrado) | "Arquitectura" de `CLAUDE.md` |
| Una variable de entorno | `.env.example` (comentada y con una línea que explique para qué sirve) y, si es obligatoria, la instalación de `README.md`. **Nunca** `.env` |
| El esquema de la base | "Esquema" de `CLAUDE.md` y una decisión en `DECISIONES.md` |
| Una decisión de diseño (qué, por qué, qué se descartó, qué cuesta) | `DECISIONES.md`, al final y con el siguiente número |
| Una fase del plan terminada o un cambio de plan | Tabla de fases de `docs/PLAN_WEB.md` |
| Un fallo resuelto o uno nuevo conocido | `docs/FALLOS_Y_MEJORAS.md`: márcalo como resuelto con la fecha; no borres el historial |
| Dependencias | `requirements.txt` / `requirements-dev.txt` (o `package.json`) y la instalación de `README.md` |
| Cómo se prueba (tests, simulaciones, fixtures) | "Convenciones y trampas" de `CLAUDE.md` |
| Un documento nuevo | Enlázalo desde `README.md` |

Un refactor sin efecto visible para el usuario normalmente solo toca `CLAUDE.md` (si cambian nombres o capas).

## 3. Buscar lo que se ha quedado viejo

Además de añadir lo nuevo, busca menciones de lo que ya no existe o ha cambiado de nombre:
- `grep -rn "<nombre viejo>" README.md CLAUDE.md DECISIONES.md docs/ .env.example` para cada comando, función, ruta,
  variable o estado que hayas cambiado o quitado.
- Comprueba que los enlaces relativos de los `.md` que has tocado apuntan a archivos que existen.
- Comprueba que los ejemplos de comandos se pueden copiar y funcionan tal cual.

## 4. Cómo escribir

- En español, breve y en el estilo del documento que editas (mismas tablas, misma forma de las listas, líneas de unos
  120 caracteres como máximo).
- Cambia lo mínimo: corrige o añade; no reescribas secciones enteras ni reordenes sin motivo.
- `DECISIONES.md`: las decisiones antiguas no se editan; si una cambia, añade una nueva que diga a cuál sustituye.
- Nunca copies datos reales del usuario (CV, `.env`, correos, ofertas de `data/`) a la documentación ni a ejemplos.
- No toques `.env` ni `cv_base.json`.

## 5. Al terminar

- **No hagas commit** (regla del `CLAUDE.md`): deja los documentos modificados junto al resto del cambio.
- En tu respuesta, una lista corta de qué documento has actualizado y por qué (una línea cada uno). Si ninguno lo
  necesitaba, dilo en una frase.

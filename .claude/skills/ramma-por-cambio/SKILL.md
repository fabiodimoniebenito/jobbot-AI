---
name: rama-por-cambio
description: Úsala antes de hacer un cambio mediano o grande en un repositorio git (función nueva, refactor, esquema, varios archivos): crea una rama local nueva y nunca hace push.
---

# Una rama por cada cambio mediano o grande

Antes de tocar código, decide si el cambio merece rama propia. Si la merece, créala **antes** de editar el primer
archivo, trabaja en ella y deja `main` intacta hasta que el usuario decida fusionar.

## ¿Merece rama?

**Sí**, si se cumple cualquiera de estas condiciones:
- Función nueva o comando nuevo.
- Refactor que mueve o renombra cosas.
- Cambio de esquema de base de datos o de formato de datos.
- Dependencias nuevas o actualizadas (`requirements.txt`, `package.json`…).
- Toca más de unos 3 archivos de código o más de unas 100 líneas.
- Cambia el comportamiento de algo que el usuario ya usa.

**No** (se queda en la rama actual):
- Erratas, comentarios o retoques pequeños de documentación.
- Un arreglo de pocas líneas en un solo archivo.
- Cambios que el usuario pide explícitamente en la rama actual.

Si dudas, crea la rama: es barato y deshacer en `main` no lo es.

## Pasos

1. **Lee el `CLAUDE.md` del repositorio** y respeta sus reglas (por ejemplo: no subir nada sin preguntar, no crear pull
   requests, preguntar antes de tocar datos o archivos SQL).
2. **Mira el estado:** `git status --short` y `git branch --show-current`.
   - Si hay cambios sin commit que **no** son tuyos o no tienen que ver con la tarea, **pregunta** al usuario qué hacer
     (commit en su rama, guardarlos con `git stash`, o llevarlos a la rama nueva). No los mezcles sin preguntar.
   - Si los cambios sin commit son justo el trabajo de esta tarea, se pueden llevar a la rama nueva: `git switch -c` los
     conserva.
3. **Elige el nombre**: `tipo/descripcion-corta` en minúsculas, con guiones, sin tildes.
   - Tipos: `feat/` (función nueva), `fix/` (arreglo), `refactor/`, `docs/`, `chore/` (dependencias, configuración),
     `test/`.
   - Ejemplos: `feat/radar-mapa`, `fix/conexion-imap`, `refactor/review-servicios`.
   - Si ya existe una rama con ese nombre, añade un sufijo (`-2`) o pregunta si se continúa en ella.
4. **Crea la rama desde la rama base** (normalmente `main`, o la que diga el usuario): `git switch -c <rama>`. No hagas
   `git pull` ni `fetch` salvo que el usuario lo pida.
5. **Dilo en una línea** antes de seguir: "Trabajo en la rama `feat/...` (sale de `main`)".
6. **Trabaja y haz commits locales** pequeños y con sentido, con mensajes en el idioma del proyecto y la primera línea en
   imperativo y corta. Pasa los tests antes de cada commit si el proyecto los tiene.
7. **Nunca** hagas `git push` ni crees pull requests salvo que el usuario lo pida explícitamente en ese momento. Una
   autorización anterior no vale para pushes nuevos.
8. **Al terminar**, di:
   - el nombre de la rama y cuántos commits tiene (`git log --oneline main..<rama>`);
   - cómo verlo (`git diff main...<rama> --stat`);
   - cómo fusionarlo cuando el usuario quiera: `git switch main` y `git merge --no-ff <rama>`;
   - y que no se ha subido nada.
   No fusiones tú en `main` salvo que el usuario lo pida.

## Si git falla por permisos (carpeta del ordenador del usuario)

En algunas sesiones, el shell sobre la carpeta del usuario no puede borrar archivos, y git necesita borrar sus propios
archivos `.lock` al cambiar de rama o hacer commit. Si aparece `Operation not permitted` o un error de `.lock`:
- Pide permiso de borrado para esa carpeta (una sola vez) con la herramienta de permisos disponible, explicando que es
  para que git funcione.
- Si no se concede, **no insistas**: deja los archivos cambiados y dale al usuario los comandos exactos para crear la
  rama y hacer el commit él mismo (`git switch -c <rama>`, `git add -A`, `git commit -m "..."`).
- Si quedó algún `.lock` huérfano dentro de `.git`, avisa y no lo borres sin permiso.

## Si el proyecto lleva registro de decisiones

Si el repositorio tiene un archivo como `DECISIONES.md` y el cambio implica una decisión de diseño, regístrala en la
misma rama, en el mismo cambio que la implementa.

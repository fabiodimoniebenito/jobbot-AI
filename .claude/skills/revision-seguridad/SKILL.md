---
name: revision-seguridad
description: Revisa la seguridad de los cambios de jobbot antes de darlos por buenos. Úsala al terminar cualquier cambio que toque datos, rutas de la API, la demo, archivos, peticiones a otras webs, llamadas al modelo, el MCP o dependencias.
---

Revisa los cambios sin commit (o los de esta rama frente a `main`) como si quisieras colarte en jobbot. Lee también el
código al que llaman. No corrijas nada hasta que yo lo diga. Las reglas de referencia están en la sección «Seguridad»
del `CLAUDE.md`: jobbot no tiene cuentas ni login; la web es de un solo usuario en `127.0.0.1` y la demo es pública,
con datos inventados.

Los atacantes que cuentan: otra web abierta en el navegador del usuario, quien escribe el texto de una oferta, un correo
o una página de empleo, un visitante de la demo y el agente del MCP (que puede estar engañado).

Responde a cada pregunta con sí, no o no comprobado, y con archivo y línea:

1. ¿Puede otra web abierta en el navegador usar una ruta nueva o cambiada? ¿Pasa por el middleware de Host y `Origin`
   (D63) y lleva las cabeceras de D82?
2. ¿Puede un visitante de la demo cambiar algo fuera de `_DEMO_PERMITIDAS`, llamar a un modelo real, hacer que el
   servidor salga a la red o saltarse `MAX_TAREAS_DEMO`?
3. ¿Puede alguien hacer gastar al usuario (modelo, PDF, tareas, peticiones a otras webs) sin que él lo pida, o sin
   límite?
4. ¿Llega alguna clave, el contenido de `.env`, los Ajustes secretos o datos del `cv_base.json` real al navegador, a
   los logs, a un error, al repositorio o a la imagen Docker?
5. ¿Hay alguna entrada nueva (ruta, herramienta del MCP, comando) sin esquema que valide tipo, valores y tamaño?
6. ¿Acaba texto de fuera (ofertas, correos, páginas de empleo, CVs subidos, respuestas de las fuentes, salida del
   modelo o del agente) en un prompt sin `envolver_no_confiable`, en una URL sin `red.get`, en SQL sin parámetros, en
   HTML sin escapar, en una ruta de archivo o en un comando?
7. ¿Puede el modelo o el agente, si le engaña una oferta, meter en el CV algo que no está en el CV del usuario, cambiar
   el destinatario o enviar, borrar o tocar Gmail o Ajustes?
8. ¿Se ha añadido alguna dependencia? ¿Existe en el registro, es la correcta, hace falta y va con hashes (D85)?
9. ¿Se ha quitado o relajado alguna comprobación o test que ya existía?

Para cada "sí", escribe los pasos para aprovecharlo. Para cada protección que des por buena, enseña el test ejecutado y
su resultado (por ejemplo: otro Host u `Origin` → 403, ruta cerrada en la demo → 403 o 429, URL privada →
`UrlNoPermitida`). Lo que no hayas ejecutado es "no comprobado".

Termina con una línea: APTO o NO APTO. Si queda algún punto grave sin comprobar, es NO APTO.

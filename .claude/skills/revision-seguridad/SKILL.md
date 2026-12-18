---
name: revision-seguridad
description: Revisa la seguridad de los cambios antes de darlos por buenos. Úsala al terminar cualquier cambio que toque datos, login, pagos, endpoints, archivos o llamadas a IA.
---

Revisa los cambios pendientes de esta rama como si quisieras colarte en la app. Lee también el código al que llaman. No corrijas nada hasta que yo lo diga.

Responde a cada pregunta con sí, no o no comprobado, y con archivo y línea:

1. ¿Puede un usuario leer, cambiar o borrar datos de otro?
2. ¿Puede alguien sin sesión usar algo que debería exigirla?
3. ¿Puede un usuario cambiarse el plan, los créditos o el rol sin pagar?
4. ¿Llega alguna clave o dato interno al navegador, a los logs o a un error?
5. ¿Hay algún endpoint nuevo sin validación o sin límite de uso?
6. ¿Acaba texto de fuera dentro de una consulta, HTML, un comando o un prompt con permisos?
7. ¿Se ha añadido alguna dependencia? ¿Existe, es la correcta y hace falta?
8. ¿Se ha quitado o relajado alguna comprobación o test que ya existía?

Para cada "sí", escribe los pasos para aprovecharlo. Para cada protección que des por buena, enseña la prueba ejecutada y su resultado. Lo que no hayas ejecutado es "no comprobado".

Termina con una línea: APTO o NO APTO. Si queda algún punto grave sin comprobar, es NO APTO.
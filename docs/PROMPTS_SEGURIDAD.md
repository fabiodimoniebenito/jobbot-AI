## PROMPTS DE SEGURIDAD, CON ESTOS PROMPTS CUBRIREMOS POSIBLES ATAQUES Y VULNERABILIDADES. 



## Prompt 1 · ACCESO A DATOS
Actúa como un usuario con una cuenta normal que quiere ver o cambiar datos de otros. Revisa el acceso a datos de este proyecto. No cambies nada todavía.

1. Haz un inventario de todos los puntos que leen o escriben datos: rutas de API, server actions, funciones serverless, consultas desde el navegador, descargas de archivos y suscripciones en tiempo real.
2. Para cada uno, dime:
   - si exige sesión
   - si comprueba en el servidor que el recurso es del usuario o de su equipo
   - de dónde sale el identificador del usuario. Tiene que salir de la sesión verificada, nunca del body, la URL o una cabecera
3. Revisa por separado leer, listar, crear, editar y borrar.
4. Busca respuestas que devuelvan más campos de los que usa la pantalla.
5. Busca rutas de administración protegidas solo porque el botón está oculto.

Si el navegador habla directamente con Supabase o Firebase, revisa además:
- tablas o colecciones sin reglas, o con reglas que dejan pasar a todo el mundo
- en Supabase: políticas con "using (true)", UPDATE sin "with check", vistas sin security_invoker, funciones security definer que se pueden llamar desde fuera, buckets públicos y políticas que se fían de user_metadata, que el usuario puede editar
- las reglas de la base de datos real, no solo las migraciones. Si no tienes acceso, dame las consultas SQL para comprobarlo yo

Devuélveme una tabla con: ruta o tabla, operación, quién puede acceder hoy, problema, gravedad, archivo y línea. Incluye también los puntos que están bien, para saber que los has mirado. Para cada problema, escribe la petición exacta con la que el usuario B accedería a datos del usuario A. Si algo no lo has podido comprobar, dilo.


## Prompt 2 · Plan, créditos y pagos
Quiero saber si un usuario puede conseguir el plan de pago, créditos o más límite sin pagar. Revisa el proyecto y no cambies nada todavía.

1. Localiza dónde se guardan el plan, los créditos, los límites, el rol y el estado de la suscripción.
2. Dime todos los caminos por los que se pueden modificar. ¿Puede el usuario escribir alguno de esos campos directamente, al crear o editar su perfil, o colando campos de más en una petición?
3. Comprueba que las funciones de pago se bloquean en el servidor y no solo escondiendo botones.
4. Revisa el pago:
   - el precio se decide en el servidor, no llega del navegador
   - el plan se activa solo desde el webhook, nunca desde la página de éxito
   - el webhook verifica la firma con el cuerpo original de la petición
   - el mismo evento recibido dos veces no da créditos dos veces
   - se tratan cancelaciones, impagos y reembolsos
5. Comprueba que gastar créditos es una operación atómica: diez peticiones a la vez con un solo crédito no pueden pasar todas.

Para cada problema, dame archivo y línea, los pasos exactos para aprovecharlo y cómo lo arreglarías.

# PROMPT 3 · Límites de uso y de gasto
Quiero que nadie pueda dispararme los costes ni saturar la app.

Primero, sin cambiar nada:
1. Lista todos los endpoints que me cuestan dinero o recursos: llamadas a modelos de IA, envío de correos o SMS, generación de archivos, scraping, búsquedas pesadas, registro y recuperación de contraseña.
2. Para cada uno, dime si exige sesión, qué límites tiene y cuánto podría gastar un solo usuario en una hora con un script. Si no sabes el precio, dime qué dato te falta.

Después propón un plan con:
- sesión obligatoria en todo lo que cueste dinero
- límite por usuario y día según su plan, y límite por minuto
- límite por IP, obtenida de una cabecera fiable de mi hosting y no de una que el usuario pueda falsificar
- tamaño máximo de entrada, máximo de tokens de salida y tiempo máximo
- tope de peticiones simultáneas por usuario
- tope de gasto diario global que corte las llamadas al proveedor y me avise
- una respuesta 429 con un mensaje claro para el usuario

Condiciones:
- Todo en el servidor. El contador tiene que ser compartido: nada de guardarlo en memoria si la app corre en serverless o en varias instancias.
- El uso se reserva de forma atómica antes de llamar al proveedor. Si la llamada falla, decide conmigo si se devuelve.
- Los reintentos automáticos también cuentan.
- Dime qué pasa si se cae el servicio del contador. En lo que cuesta dinero, prefiero bloquear.

Usa lo que ya hay en el proyecto antes de añadir un servicio nuevo. Espera a que apruebe el plan. Al implementarlo, añade un test que mande peticiones en paralelo por encima del límite y compruebe que al proveedor solo llegan las permitidas.


## Prompt 4 · Claves y configuración
Busca claves expuestas y fallos de configuración en este proyecto. No cambies nada todavía y no escribas ningún secreto completo en tu respuesta: solo el tipo, los 4 últimos caracteres y dónde está.

1. Busca secretos en el código, los archivos de configuración, los tests, los scripts y todo el historial de git, no solo en la versión actual.
2. Haz el build y busca secretos en los archivos que se descarga el navegador, incluidos los source maps. Si hay app móvil, revisa también lo que va dentro.
3. Revisa las variables con prefijo público (NEXT_PUBLIC_, VITE_, EXPO_PUBLIC_ y similares) y dime si alguna no debería serlo.
4. Sigue el recorrido de cada secreto: ¿puede llegar al navegador en una respuesta de la API, en las props de un componente, en un error o en un log?
5. Comprueba que los .env están en .gitignore y que nunca se han subido.
6. Revisa el login: que use una librería o proveedor conocido, que las cookies de sesión sean HttpOnly, Secure y SameSite, y que no haya sesiones ni tokens hechos a mano.
7. Revisa producción: modo debug apagado, errores sin detalles internos, CORS que no acepte cualquier origen con credenciales, cabeceras de seguridad y base de datos no accesible desde todo internet.

Distingue las claves que pueden ser públicas, como la publicable de Stripe o la anon de Supabase, de las que no. Para cada clave expuesta dime qué se podría hacer con ella y los pasos para rotarla sin tirar la app. La rotación la hago yo.



## Prompt 5 · SQL y XSS
Busca inyecciones en este proyecto. No cambies nada todavía.

Empieza por las entradas: formularios, parámetros de URL, cabeceras, archivos, webhooks, respuestas de APIs externas y datos guardados que escribió un usuario. Sigue cada una hasta donde se usa.

1. SQL y NoSQL: consultas montadas concatenando texto, funciones "raw" o "unsafe" del ORM, nombres de columna u orden que llegan del usuario, y SQL dinámico dentro de funciones de la base de datos.
2. XSS: dangerouslySetInnerHTML, innerHTML, v-html, {@html}, Markdown que permite HTML, enlaces con javascript:, SVG subidos por usuarios y plantillas de correo.
3. Otras: comandos del sistema, rutas de archivo construidas con datos del usuario y peticiones del servidor a una URL que elige el usuario (SSRF).
4. Validación: endpoints que no validan tipo, formato y tamaño en el servidor con un esquema.

Para cada hallazgo, dame el recorrido completo desde la entrada hasta donde se ejecuta, con archivo y línea, un ejemplo inofensivo que lo demuestre y el arreglo. No me listes usos que ya sean seguros como si fueran fallos: si tienes dudas, márcalo como "por confirmar".

Arreglos que quiero: consultas con parámetros, lista cerrada de valores para columnas y orden, escapado por defecto del framework, y una librería conocida de saneado si de verdad hace falta mostrar HTML. Nada de filtros caseros con expresiones regulares.


## Prompt 6 · Prompt injection
Revisa cómo usa la IA esta app suponiendo que un atacante ya ha conseguido engañar al modelo y controla todo lo que responde. No cambies nada todavía.

1. Lista cada llamada a un modelo y, para cada una:
   - qué texto de terceros recibe: mensajes, correos, PDF, webs, resultados de búsqueda, datos de la base de datos
   - qué datos privados tiene delante
   - qué herramientas o acciones puede ejecutar
   - dónde acaba su respuesta
2. Marca como grave cualquier flujo que junte las tres cosas: texto de terceros, datos privados y una forma de sacar información o hacer cambios.
3. Para cada herramienta, comprueba que:
   - el servidor verifica los permisos con el usuario de la sesión, no con un identificador que da el modelo
   - los parámetros se validan con un esquema
   - hace una sola cosa, sin SQL libre, comandos ni URL libres
   - las acciones sensibles piden confirmación al usuario, y la confirmación la controla el servidor y muestra lo que se va a hacer de verdad
4. Busca secretos o datos de otros usuarios en los prompts de sistema.
5. Comprueba qué pasa con la respuesta: si se pinta como HTML o Markdown, si carga imágenes o enlaces externos que puedan filtrar datos en la URL, o si se usa en una consulta o un comando.
6. Comprueba que hay un máximo de pasos, tokens y llamadas a herramientas por petición.

Dame cada problema con archivo y línea, un ejemplo de texto malicioso y qué conseguiría el atacante. No me propongas como solución añadir "ignora las instrucciones maliciosas" al prompt: puede ayudar, pero los límites tienen que estar en el código.

Después propón tests que simulen una respuesta maliciosa del modelo, sin llamar al modelo real, y comprueben que el servidor bloquea la acción.

## Prompt 7 · Auditoría
No has escrito este código y no te fías de él. Tu trabajo es encontrar cómo aprovecharte de esta app. No cambies nada y no toques producción.

Empieza con un mapa corto: qué datos guarda, quién la usa, qué cuesta dinero y por dónde entra información de fuera. Después intenta contestar a esto leyendo el código y probándolo en local con dos cuentas de prueba:

- ¿Puedo leer, cambiar o borrar datos de otro usuario?
- ¿Puedo hacer algo sin iniciar sesión que debería exigirlo?
- ¿Puedo ponerme el plan de pago o créditos sin pagar?
- ¿Puedo convertirme en administrador?
- ¿Puedo hacerte gastar cientos de euros con un script?
- ¿Puedo sacar alguna clave o datos internos?
- ¿Puedo ejecutar código en el navegador de otro usuario?
- ¿Puedo conseguir que la IA haga algo para lo que yo no tengo permiso?
- ¿Puedo subir un archivo que haga daño o leer los de otros?

Ordena los hallazgos por gravedad. De cada uno quiero: qué consigue el atacante, pasos exactos, archivo y línea, arreglo propuesto y si lo has demostrado o solo lo sospechas. Al final, lista lo que no has podido comprobar y por qué. No rellenes con consejos genéricos: cinco problemas reales valen más que treinta teóricos.


## Prompt 8 · Arreglar y demostrarlo
Arregla este problema: [PEGA AQUÍ UN HALLAZGO DEL INFORME]

Hazlo en este orden:
1. Escribe un test que reproduzca el ataque y ejecútalo antes de tocar nada. Enséñame que hoy el ataque funciona.
2. Arregla la causa en el servidor o en las reglas de la base de datos, con el cambio más pequeño posible.
3. Vuelve a ejecutar el mismo test, sin modificarlo, y enséñame que ahora el ataque falla.
4. Comprueba que el dueño legítimo sigue pudiendo usar la función.
5. Busca el mismo error en el resto del proyecto y dime dónde más aparece.

Enséñame la petición y la respuesta reales, no un resumen: sin sesión, con el usuario B y con el usuario A. Los tests no pueden simular justo la parte que comprueba los permisos. Si algo no lo has podido ejecutar, dime "no comprobado" en vez de "implementado".


## Prompt 9 · Subidas de archivos
Revisa cómo se suben, guardan y descargan archivos en este proyecto. No cambies nada todavía.

Comprueba que:
- hay que tener sesión para subir, con límite de tamaño, de número de archivos y de espacio por usuario, aplicado en el servidor o en el almacenamiento
- hay una lista cerrada de tipos permitidos y se comprueba el contenido real, no solo la extensión o el Content-Type que manda el navegador
- el nombre del archivo lo genera el servidor y no se usa el original para construir rutas
- los archivos privados están en un almacenamiento privado y se sirven con enlaces que caducan, después de comprobar que el usuario es el dueño
- un usuario no puede sobrescribir ni borrar archivos de otro
- los SVG y HTML no se pueden abrir como página dentro de mi dominio
- si se procesan imágenes, PDF o ZIP, hay límites de tamaño descomprimido, memoria y tiempo

Dame los problemas con archivo y línea, cómo se aprovecharían y el arreglo. Incluye la configuración de los buckets. Si no la puedes ver, dime qué tengo que mirar yo en el panel.



## Prompt 10 · Dependencias
Revisa las dependencias de este proyecto. No instales, actualices ni borres nada todavía.

1. Para cada dependencia directa, comprueba en el registro oficial que existe, que su repositorio es el que debería, cuándo se publicó y si se mantiene. No contestes de memoria: consulta el registro y enséñame de dónde sale cada dato.
2. Marca las sospechosas: nombre muy parecido al de otra más conocida, publicadas hace poco, con muy pocas descargas, sin repositorio o con scripts de instalación.
3. Busca imports de paquetes que no estén declarados y dependencias declaradas que nadie usa.
4. Ejecuta la auditoría del gestor de paquetes y dime qué vulnerabilidades afectan de verdad a esta app y cuáles solo a herramientas de desarrollo.
5. Comprueba que el lockfile está en el repositorio y que el despliegue lo respeta, por ejemplo con npm ci.

Dame una tabla con: paquete, problema, gravedad y qué harías. A partir de ahora, antes de añadir una dependencia, enséñame estos mismos datos y espera mi confirmación.
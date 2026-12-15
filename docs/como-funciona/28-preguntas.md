*[English](../how-it-works/28-preguntas.md)*

# Preguntas y respuestas

*Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77». Se quitaron las preguntas que hablaban de Telegram o de cosas que ya no están en el código.*

Primero, las preguntas difíciles que haría alguien que sabe de redes, sistemas operativos, seguridad y embebidos. Cada respuesta sale del código actual y dice también lo que falta. Después vienen las preguntas de cómo funciona cada cosa.

> Regla para contestar en vivo: si no está en el código, no se dice. «No está hecho» o «es un plan» es una respuesta válida; inventar un mecanismo que no existe no lo es.

## ¿Qué tan seguro es el portal y cómo funcionan las sesiones?

Hay dos sesiones distintas y conviene separarlas: la del portal (cuentas) y la de cada Ónix (la app).

- **Autenticación en el portal.** Contraseña con scrypt (`n=2^17`, `r=8`, `p=1`, 32 bytes, sal propia por cuenta), revisión contra filtradas en Have I Been Pwned por k-anonymity (sale el prefijo de 5 caracteres del SHA-1), código de 6 dígitos al correo guardado como HMAC, y TOTP opcional (RFC 6238) con 10 códigos de respaldo. Con Google: OAuth 2.0 con código y `state` guardado en la base.

- **La sesión del portal.** Un token al azar de 32 bytes (`secrets.token_urlsafe(32)`) en la galleta `onix_portal` (`HttpOnly`, `Secure`, `SameSite=Lax`, `Path=/`). Vence a los 30 días sin uso y nunca pasa de 90 desde que se creó. Se guarda en la tabla `sesiones` de `cuentas.db` tal cual, no como hash: quien lea esa base (es `0600`, de root) podría usar las sesiones abiertas. Guardar el SHA-256 del token sería el cambio correcto.

- **De la cuenta a su Ónix (autorización).** El portal no pasa contraseñas: firma `correo|vence|azar` con HMAC-SHA256 y el secreto de ESE cliente, vence en 300 s, y la Ónix revisa firma, vencimiento y que no se haya usado (`sesion_del_portal_ok`). En tu Ónix, además, solo pasan tus correos (`dueno_correos`). Límite: la lista de firmas ya usadas vive en memoria; si el servidor se reinicia dentro de esos 5 minutos, un link copiado podría servir otra vez.

- **La sesión de la app (**`onix_panel`**).** Es un HMAC de la contraseña del panel: todas las sesiones tienen el mismo valor, dura 180 días (`Max-Age=15552000`) y la única forma de cerrarlas todas es cambiar esa contraseña. No hay cierre por dispositivo.

- **CSRF.** En la app, cada POST pide `X-Onix: 1` y que el `Origin` coincida con el `Host` (`_misma_pagina`). En el portal no hay token anti-CSRF: lo que frena un POST desde otra página es `SameSite=Lax` (el navegador no manda la galleta en un POST entre sitios).

- **Fuerza bruta.** 8 contraseñas malas por IP en 15 minutos responden 429; cada cuenta se frena 1, 5 y 15 minutos al 5.º, 8.º y 10.º error. Los dos contadores viven en memoria: un reinicio los borra.

- **Enumeración.** Registro y «Olvidé mi contraseña» contestan igual exista o no la cuenta, y con un correo que no existe se calcula un hash de mentira para que tarde lo mismo.

## ¿Por qué HTTP sin TLS entre el Pin y la PC?

Porque el Pin habla con una IP de tu red local, y ahí no hay un certificado que una autoridad pública firme para una IP privada. Las opciones eran un certificado propio con su llave grabada en el Pin, o dejar que mbedTLS no revise el certificado, que es lo mismo que no tenerlo. Además el TLS en el ESP32 pide unos 40 KB de RAM por conexión. Se dejó HTTP y se acotó el daño:

- Qué queda expuesto: cualquiera en el mismo Wi-Fi puede ver el token de la casa (`X-Onix-Token`) y el audio PCM de lo que le dices al Pin. WPA2 cifra el aire contra quien no tiene la clave del Wi-Fi, no contra los demás conectados.

- Qué se puede hacer con ese token: solo `/pin/*`. Las rutas que dan órdenes a la PC (`/cel/*`) piden además venir de la misma PC o de Tailscale (`_de_confianza`), justo porque el token viaja en claro.

- Fuerza bruta: el token se compara con `hmac.compare_digest`, cada intento malo tarda 1 s y 5 en 10 minutos bloquean esa IP 30 minutos.

- Fuera de casa el Pin no usa HTTP en claro hacia internet: va por WireGuard y adentro del túnel usa otra llave que solo sirve desde su IP 10.77.0.X.

- Lo que falta: no hay Secure Boot. Desde la 0.7.5 el firmware que el Pin baja de la PC va firmado con Ed25519 (`include/firma.h`), así que una PC falsa en tu red ya no le puede meter uno suyo, pero quien tenga el Pin en la mano y un cable USB le puede cargar lo que quiera.

## ¿Por qué Tailscale y no abrir puertos?

Abrir el 8780 o el 8766 a internet obligaría a tener TLS, autenticación fuerte y freno de fuerza bruta en cada servicio, y aun así cualquiera los podría escanear. Tailscale (WireGuard por dentro) hace una red privada solo con tus aparatos: cada uno se autentica con su llave, el tráfico va cifrado de punta a punta y en Oracle no se abre nada; la única regla es aceptar lo que llega por `tailscale0`. El costo: dependes del servicio de coordinación de Tailscale para que tus aparatos se encuentren, y un cliente sin Tailscale no puede entrar. Por eso lo de los clientes salió a Cloudflare Tunnel y Tailscale quedó para el dueño. El Pin no puede correr Tailscale y por eso tiene su propio WireGuard.

## ¿Cómo se evita el spam en onixpin.com?

Con frenos sencillos, sin captcha: un campo escondido (`sitio`) que si viene lleno se contesta «ok» sin guardar; un tope por IP en la última hora (5 invitaciones u 8 comentarios, cada formulario con su propia lista); el cuerpo se lee hasta 20,000 bytes y cada campo se recorta (comentario 2,000, nota 500, nombre 80); el correo se valida con una expresión regular y la invitación usa el correo como llave primaria (pedirla dos veces no duplica ni vuelve a avisar). La IP sale del último `X-Forwarded-For`, que pone `cloudflared`.

Lo honesto: el tope vive en memoria y se borra al reiniciar; alguien con muchas IPs puede llenar las tablas y el buzón de avisos (cada comentario manda un correo); no hay revisión del contenido ni tope global. Los comentarios guardan la IP de quien escribe. CORS no frena robots: solo decide qué páginas de otro dominio pueden leer la respuesta (onixpin.com y las de Webflow). Pedir invitación no da acceso a nada: crear una Ónix requiere que el dueño agregue el correo con `clientes.py invitar`.

## ¿Por qué la librería estándar y no Flask, FastAPI o Django?

Los tres servidores (puente, nube y portal) son `ThreadingHTTPServer` con `BaseHTTPRequestHandler`; la base es SQLite; el correo, `smtplib`. Así el servidor de la nube corre sin instalar dependencias y la PC no carga otro framework. El costo es que cosas que un framework da hechas aquí están a mano: el ruteo es una cadena de `if`, no hay middleware de autenticación (cada rama la revisa), no hay tope de hilos ni de tamaño de encabezados más allá de los de la librería, y los cuerpos se limitan uno por uno (`Content-Length` contra un máximo en cada ruta).

## ¿Qué pasa si te roban la base de datos del portal?

- Contraseñas: scrypt con sal; romperlas cuesta unos 128 MB y un buen tiempo por intento.

- Códigos por correo y de respaldo: HMAC con una «pimienta» que vive fuera de la base, en la carpeta de secretos.

- Sesiones: los tokens están tal cual; con la base se pueden usar hasta que venzan. Es lo más débil.

- Google: los refresh tokens de cada cliente están en la base sin cifrar; con el secreto del cliente OAuth (en la carpeta de secretos) servirían para leer lo que ese permiso deja.

- Formularios: nombres, correos e IPs de quien pidió invitación o comentó.

## ¿Cómo se evita que un cliente lea lo de otro?

Con el sistema operativo, no con el código de Ónix: cada cliente es su propio usuario de Linux (`onix-<slug>`) con su carpeta en 700 y sus dos servicios (`onix-servidor@slug`, `onix-asistente@slug`) corriendo como ese usuario. Sus puertos escuchan en 127.0.0.1 y solo Cloudflare Tunnel o `tailscale serve` llegan a ellos. Cada uno recibe su propia copia del código en su carpeta (`rsync` desde `/opt/onix/codigo`); lo compartido es el entorno de Python (`/opt/onix/venv`) y el portal. Lo que no aísla: CPU, memoria y disco son de todos (no hay cuotas en el código), y root ve todo.

## ¿Por qué una app de iPhone si la web ya funcionaba?

Porque desde Safari no hay Face ID, no se puede tapar la pantalla en el selector de apps, la vibración no existe (iOS ignora `navigator.vibrate`), la barra de estado no cambia de color y el ícono no sigue el modo oscuro. La app de `app_ios/` es una cáscara de Capacitor 8 que abre el mismo portal (`server.url`), así que la app web y la nativa son el mismo código: un cambio en `app_cel/` llega a las dos con SUBIR_A_NUBE, sin compilar en Xcode. Lo único nativo es lo que el web no puede: `SceneDelegate.swift` (la cortina con los ojos), los plugins (Face ID, vibración, teclado, barra de estado, pantalla de arranque, Preferences) y el `Info.plist` con los permisos.

## ¿Por qué Google se abre en Safari y cómo regreso a la app?

Google bloquea su inicio de sesión dentro de WebViews (el error disallowed_useragent), así que la app lo abre con el plugin Browser (SFSafariViewController). El problema: la cookie que se pone ahí no es la de la app. Por eso la vuelta va firmada, como PKCE: antes de salir, la app guarda un verificador al azar en localStorage y manda solo su SHA-256 en base64url; Google regresa al portal, el portal crea un token de 2 minutos amarrado a ese hash y abre `onix://`; la app lo recibe y llama `/continuar?t=...&v=...` con el verificador. Solo la app que empezó el inicio de sesión tiene el verificador, así que un token robado del enlace no sirve solo.

## ¿Por qué ya casi no vibra?

Antes vibraba con cada `pointerdown` sobre cualquier botón, incluso al deslizar el dedo por la lista. iOS solo vibra en interruptores, selectores y gestos largos, así que `nativa.js` ahora escucha `click` (que no se dispara si arrastras) y solo en interruptores, controles segmentados que cambian de opción y lo marcado con `data-vibra`. El menú de mantener el dedo da un toque ligero, y Face ID uno de éxito.

## ¿Qué falta para TestFlight y la App Store?

- La cuenta de Apple Developer ($99 USD al año): sin ella la app se firma gratis y deja de abrir a los 7 días.

- Sign in with Apple: la regla 4.8 lo pide si hay Google. El portal ya lo enseña en cuanto `/api/redes` dice que está configurado.

- Face ID amarrado al llavero y avisos por APNs, que también necesitan la cuenta.

- Ícono, capturas y política de privacidad para la ficha; `ITSAppUsesNonExemptEncryption` ya está en false para no pedir papeles de cifrado.

## ¿Cómo cierro una sesión de Claude Code en la gomita?

Las sesiones terminadas (en verde) traen una × a la derecha; al tocarla se desliza y la gomita le manda `sesion_quitar` a Ónix, que llama `Cerebro.quitar_sesion(sid)` y la saca de la lista que se repinta. Las que siguen trabajando no tienen ×, para no esconder algo que todavía puede pedirte permiso.

## ¿Por qué la PC de un cliente «pregunta» en vez de que la nube le hable?

Porque la nube no puede alcanzarla. En la instalación del dueño, nube y PC están en la misma red de Tailscale y la nube le habla a la IP que la PC manda en su latido. Un cliente comparte el servidor desde su propia cuenta de Tailscale (o entra por Cloudflare): eso solo funciona de su PC hacia el servidor. `tunel_pc.py` deja que la PC abra la conexión y la nube le entregue ahí lo que la app pidió; del lado de la nube, 127.0.0.2 se comporta como «la IP de la PC» para que nada más tenga que cambiar. Lo mismo para los ajustes (`traer_http`): la PC los jala.

## ¿Por qué Python y no PowerShell para actualizar?

Porque en la PC de un cliente con McAfee, PowerShell corriendo un script bajado de internet se bloqueaba y la actualización nunca empezaba. El Python de Ónix ya está instalado y es el mismo que la corre, así que no hay nada nuevo que un antivirus tenga que confiar. `aplicar_actualizacion.ps1` sigue ahí por compatibilidad, pero el camino de siempre es el .py.

## ¿Cómo funciona el Walkie de punta a punta?

En la nube corre un conmutador (`walkie_hub.py`) que no sabe quién es nadie: solo cuentas con nombre y color de ojos, invitaciones de 8 letras, amistades y mensajes. Cada Ónix se registra una vez desde su propio servidor y guarda su llave. Para agregar a alguien: Inicio › Walkie › Agregar te da un código (QR o link) que dura 24 h y sirve una vez; la otra persona lo pega y los dos quedan amigos. Mandar: en el cel mantienes el botón y al soltar va (`/app/walkie/mandar`); en el Pin escoges a quién en la carátula Walkie y mantienes la perilla. Recibir: `_bucle_walkie` del puente espera en `bandeja?espera=20`, y en cuanto hay algo la carátula lo dice y el Pin lo puede reproducir por su bocina. El MP3 se borra 10 minutos después de oírlo (o a las 24 h). Lo que falta es que el Pin lo haga solo, sin pasar por la carátula (`docs/walkie-pin-firmware.md`).

## ¿Cómo sabe el Pin si hablarle a mi PC o a la nube?

Primero busca a tu PC en la red (`/pin/hola`, UDP 8769); si contesta en menos de un segundo, habla con ella. Si no, busca de nuevo en la red (por si cambió de IP) y a la tercera falla sube el túnel WireGuard y se pasa a la nube con la misma API, usando la llave del túnel como token. Ya en la nube, cada minuto vuelve a preguntar por la PC y regresa con ella en cuanto late («Tu PC volvió: regreso con ella» en el serial). Un 403 de la nube significa que apagaste «Usar la nube si mi PC está apagada» y el Pin cierra el túnel. Nada de esto usa Funnel ni HTTPS: el túnel es el único camino, y solo deja pasar al puente del Pin.

## ¿Qué es la huella del Pin y para qué la comparo?

Son 16 letras y números en cuatro grupos (`A1B2 C3D4 E5F6 0718`): los primeros 8 bytes del SHA-256 de la llave pública del Pin. La calcula igual el Pin (`huella.h`), la app (`huella.js`) y Ónix (`pin_nube.huella_corta`). Si alguien hizo una red falsa con el nombre del Pin, o en tu Wi-Fi se hizo pasar por tu PC mientras lo conectabas, su huella no coincide con la de la pantalla: dices que no, tu PC suelta esa llave y tu nube la pone en revocados. Nadie puede fabricar otra llave con la misma huella.

## ¿Qué protege el túnel del Pin y qué no?

- **Alguien en internet** que busque puertos abiertos en tu nube no ve nada: no hay puertos TCP abiertos y WireGuard no contesta ni un paquete si no trae la llave de un Pin dado de alta.

- **Alguien en el mismo Wi-Fi que tu Pin** (un café, la escuela) solo ve paquetes cifrados yendo a la IP de tu nube.

- **Alguien con la llave de tu casa** (copiada de un Pin robado, o viendo el tráfico entre el Pin y tu PC, que va sin cifrar) no puede meter su propia llave en tu nube: tu PC solo da lo del túnel al par amarrado con el código, y la nube no da de alta nada sin código.

- **Alguien que copie la llave del túnel** no puede hacer nada con ella: solo sirve desde la IP de ese Pin adentro del túnel, y para eso necesita la llave privada del Pin, que nunca sale de él.

- **Si te roban el Pin**: su memoria no está cifrada, así que trae su llave privada, la del túnel, tus Wi-Fi y, si lo conectaste con tu PC prendida, la llave de tu casa. Con eso pueden hablarle a tu Ónix como si fueran el Pin hasta que lo quites (`QUITAR_PIN_NUBE.bat`). No pueden usar la app, ni entrar a otra cosa de tu nube, ni a tu Tailscale, ni meter otro Pin. Quítalo, corre `CAMBIAR_TOKEN.bat` y cambia tu Wi-Fi.

- **Lo que no cubre**: alguien con tu cel desbloqueado y la app abierta, o con acceso de root a tu nube. Y un detalle fino: si el túnel se cae a la mitad de una petición, esa petición podría salir sin cifrar hacia 10.77.0.1 (una dirección que no existe en internet); el Pin revisa que el túnel esté arriba antes de cada una, y aunque saliera, la llave del túnel no le sirve a nadie sin la del Pin.

## ¿Cómo se conecta el Pin en el Tec?

El Wi-Fi del Tec pide matrícula y contraseña (WPA2-Enterprise) y aísla a los aparatos. Desde la 0.9.6 el Pin sí entra a esa red (en su página escribes tu matrícula como usuario; no revisa el certificado del servidor), pero aun adentro no puede hablar con tu laptop, porque la red no deja que dos aparatos se vean. Ahí puede hablar con tu nube por el túnel, si esa red deja salir el UDP 51820 del WireGuard (no se ha probado en el Tec). Las otras dos salidas siguen. La de siempre: la laptop hace su propia red (Configuración › Red e Internet › Zona con cobertura inalámbrica móvil, en 2.4 GHz) y el Pin la tiene guardada como una de sus 5 redes (Configuración › Conectar a otro Wi-Fi para agregarla); al prender intenta sus redes en orden y en esa busca a Ónix con UDP 8769, sin que pongas la IP. La nueva: si la laptop no está, el Pin se conecta al hotspot del cel y se pasa solo a tu nube por el túnel, y Ónix contesta desde allá. El firewall de la PC ya deja pasar 8766 y 8769 en redes privadas (lo pone el instalador); en un Wi-Fi público ese puerto queda cerrado a propósito.

## ¿Por qué el iPhone no podía entrar a la red del Pin?

Decía «No se puede conectar a la red» con `Onix-XXXX`. El Pin tiene una sola antena para su red y para tu Wi-Fi, y con el modo conectar prendido seguía buscando tu Wi-Fi viejo: la tarea de red (hasta 20 s por red guardada) y el reintento automático del núcleo, que vuelve a empezar cada vez que no encuentra la red. Cada búsqueda movía la antena de canal y la red del Pin se movía con ella. Pasaba sobre todo cuando el Pin no encontraba tu Wi-Fi, que es justo cuando quieres conectarlo. En la 0.9.10 el reintento se apaga, la tarea de red se sale al entrar al modo conectar, la red del Pin queda en un canal del 1 al 11 y no se vuelve a escanear mientras el cel está entrando.

## ¿Cómo usa Ónix la compu y por qué ya funciona igual en la Mac?

Con el computer use de la API de Claude: le manda la tarea y una captura, Claude contesta una acción (un clic en tal pixel, escribir esto, apretar cmd+S) y Ónix la hace con el mouse y el teclado de verdad, toma otra foto y repite, hasta terminar o hasta 150 pasos. En Windows ya era rápido; en la Mac las teclas iban por AppleScript (unos 200 ms cada una, y «ctrl» se volvía «cmd») y la foto era siempre la pantalla principal. Desde la 5.70 las teclas van con CoreGraphics, igual que el mouse, y desde la 5.71 la foto es la pantalla donde está la app en la que trabajas, en JPEG reducido. Para que una tarea larga no salga cara, solo las últimas 3 capturas viajan completas y lo de atrás va en el caché de la API (5.72). Lo sensible (mandar, pagar, borrar, publicar) pide permiso en la isla y nunca escribe contraseñas.

## ¿Por qué ya no abre un navegador aparte?

Sin la extensión, Ónix abría su propia ventana de Chromium con Playwright: sin tus sesiones, lenta al abrir y confundía. Desde la 5.77, en tu PC y tu Mac esa ventana ya no existe: si la extensión no contesta, la tarea web la hace usar la compu en tu navegador de siempre y al final te dice que actives la extensión, que es mucho más rápida. La nube, que no tiene pantalla, sigue con su ventana propia.

## ¿Por qué Whisper confirma el nombre si Vosk ya lo oyó?

Vosk es chico y rápido, y por eso mismo se equivoca: la tele, una canción o alguien platicando le suenan a «Ónix» varias veces al día, y cada vez la isla se ponía azul y a veces mandaba ruido a Claude. Ahora, en cuanto Vosk cree oír el nombre, Ónix sigue grabando como siempre pero en otro hilo le pasa ese pedazo a Whisper (`_confirmar_en_paralelo`); como Whisper tarda unas décimas, casi siempre contesta antes de que acabes de hablar. Si Whisper no escribió el nombre, no se prende ni cambia la isla y en el log queda «Vosk creyó oír el nombre y Whisper no». Se apaga con `confirmar_nombre: false`.

## ¿Cómo le presto mi llave de Claude a un cliente?

Cada cliente piensa con su propio Claude: en la bienvenida pone el token de su Pro (`claude setup-token`) o su API key, y eso nunca regresa a la app. Si quieres que GAMZ pague por él (una beta, un amigo), `clientes.py llave ana --prestar` le deja en su `secretos.env` la `ANTHROPIC_API_KEY` de `/opt/onix/secretos/anthropic.key` y reinicia su asistente; `--quitar` se la quita. La llave de Groq (transcribir) sí la pone GAMZ a todos. `clientes.json` recuerda a quién se la prestaste (`llave_gamz`) para que `actualizar` no se la quite.

## ¿Cómo quedan mi PC y mi nube como una sola?

`nucleo/sincro.py` conecta las dos con Syncthing, directo de tu PC a tu nube por Tailscale: Escritorio, Documentos, C:\dev y lo de Ónix (Descargas e Imágenes si las prendes en la app) aparecen del otro lado en segundos. Las claves no se copian (.env, llaves, config.json): cada compu tiene las suyas. Si algo cambió en los dos lados a la vez se quedan las dos versiones (sync-conflict) y la app avisa; lo borrado se guarda 30 días en una papelera escondida. Los encargos: lo que le pides a Ónix con la PC apagada y solo se puede ahí (abrir una app, tu pantalla) se queda apuntado y al prenderla te pregunta si lo hace. Con eso, `nucleo/desde_nube.py` deja manejar tus proyectos desde la app (Inicio › PC y nube): ver qué tiene cambios, subir a GitHub, bajar lo nuevo y actualizar la Ónix de la nube sin tu PC, con el mismo candado que no sube archivos con claves. Se conecta una vez con `CONECTAR_PC_Y_NUBE.bat`.

## ¿Cómo se respaldan mis grabaciones en Google Drive?

Desde la nube, cada 6 horas, con rclone (`nube/respaldo_drive.py`, lo corre `RESPALDO_DRIVE.bat`). El permiso que pide es `drive.file`: solo ve y toca los archivos que él mismo subió, no el resto de tu Drive. El token se crea en una carpeta temporal de tu PC, viaja a la nube por SSH y se borra de tu PC; nunca sale en pantalla. rclone se baja de su sitio oficial y se revisa contra su lista de SHA-256 antes de usarlo. `estado` dice cuándo fue el último respaldo y cuánto pesa; `ahora` corre uno ya. Con eso, las grabaciones de la PC se pueden borrar para no acumular gigas.

## ¿Cómo se instala en la Mac?

`INSTALAR_MAC.command`: Python 3.12 de Homebrew (con portaudio y ffmpeg), el entorno, las librerías, el modelo de Vosk, Whisper en CPU (`preparar_mac.py`) y que arranque sola al entrar. Antes le pasas a la Mac tu config.json y contactos.json desde tu PC por Taildrop: caen en Descargas y el instalador los acomoda; sin config.json Ónix arranca pero sin tus claves. La primera vez macOS pide permisos de micrófono, accesibilidad, grabación de pantalla y automatización (`nucleo/mac.py`). Arranca como segunda compu; para que sea la principal, `segunda_compu: false` en su config.json. `REINICIAR_MAC.command` la reinicia y `SUBIR_A_NUBE.command` y `SUBIR_A_CLIENTES.command` suben desde ahí.

## ¿Por qué escogimos el ESP32-S3 N16R8?

Porque es el único chip barato que trae todo lo que el Pin necesita en una sola pieza:

| Lo que necesita el Pin | Lo que da el ESP32-S3 N16R8 |
| --- | --- |
| Hablar con la PC sin el celular | Wi-Fi y Bluetooth integrados. Un nRF52 solo trae Bluetooth y una Raspberry Pi Pico no trae radio |
| Que la animación no se trabe mientras graba | Dos núcleos a 240 MHz: uno para el micrófono y la red, otro para la pantalla y la perilla |
| La pantalla redonda a color del Pin final | 8 MB de PSRAM (la «R8»). La imagen completa de 390 × 390 a color pesa unos 300 KB y la RAM interna no alcanza; ahí van también el cifrado del túnel y el HTTPS |
| Actualizar por Wi-Fi sin cables | 16 MB de flash (la «N16»): caben dos copias del firmware, más fuentes e imágenes |
| Los cuatro micrófonos digitales | Entrada I2S/PDM directa, sin chips extra |
| Batería que dure | Modos de bajo consumo; dormido gasta muy poco |
| Hacerlo y conseguirlo fácil | Cuesta unos pocos dólares y tiene una comunidad enorme (PlatformIO, Arduino, ESP-IDF) |

Las otras opciones no daban: algo con Linux (Raspberry Pi Zero) se acaba la batería en nada y tarda en prender, y un chip más chico (ESP32-C3) tiene un solo núcleo y no tiene RAM para la pantalla.

## ¿Por qué Ónix iba tan lento?

Cada orden se grababa los 12 segundos completos. Cambiaste al micrófono DJI, que trae más ruido de fondo, y Ónix seguía con el piso de ruido del micro anterior: solo lo bajaba o lo subía poquito, así que todo le parecía voz. Ahora el piso se vuelve a medir solo cada pocos segundos y lo que baja mucho de tu voz cuenta como silencio. Las órdenes bajaron de 12 s a entre 2 y 4 s.

## ¿Cómo funciona el follow-up y por qué se pone amarillo?

- El micro se abre solo cuando Ónix te preguntó algo (su respuesta termina en «?») o te dijo «Dime». Después de una respuesta normal ya no se abre, porque se activaba sin que tocara y oía cualquier cosa. Espera medio segundo después de hablar para no oír el final de su propia voz.

- Si en el follow-up oye algo suelto que no es orden («gracias», «y», ruido), se queda callado y no lo manda a Claude. Respuestas cortas de verdad («sí», «no», «el segundo», «dale») sí pasan.

- Si te hace una pregunta, siempre la dice en voz alta, aunque esté en modo breve, y al terminar abre el micro. En modo callado abre el micro sin hablar.

- Mientras espera, el slime se pone amarillo (estado siguiendo), la isla dice «Te escucho» y el Pin pone los ojos de escuchando. El azul es para cuando dices «Ónix».

## ¿Cómo busca vuelos?

Antes Ónix entraba a Aeroméxico y le daba clics, pero su calendario no deja escribir la fecha y fallaba. Ahora la herramienta `buscar_vuelos`: convierte las ciudades en aeropuertos (`AEROPUERTOS`: Nayarit es PVR, el aeropuerto de la Riviera Nayarit; Tepic es TPQ), arma un link de Google Flights con la búsqueda ya hecha (origen, destino, ida y regreso), en pesos y en español, lo abre en tu navegador con la extensión, lee los resultados y te dice la opción más barata con hora y precio; si nombraste aerolínea, la mejor de esa aerolínea. Si no dices de dónde sales, usa tu ciudad de siempre, sin preguntarte.

## ¿Y si quiero el viaje completo, no solo el vuelo?

«Ármame un viaje» o «armámelo por Aeroméxico» es vuelo más hotel, y eso se hace en Aeroméxico Vacations (aeromexicovacations.com), que fue donde ya había funcionado: Claude llena Vuelo + Hotel con origen, destino, fechas y personas, busca, escoge un hotel y avanza paso a paso hasta antes de pagar. «Búscame vuelos» es solo el vuelo y va por Google Flights. Como un viaje es una reserva, va con Sonnet, igual que las compras y los formularios. Haiku se perdía en tantos pasos y acababa diciéndote que lo hicieras tú.

## ¿Por qué me pide permisos en el navegador?

Por seguridad, cualquier botón que pueda pagar, comprar, borrar, publicar o mandar algo a tu nombre pide Permitir / Negar (`_BOTON_SENSIBLE`). Los botones de enviar formulario también, porque no se sabe qué mandan. Buscar es inofensivo, así que «Buscar vuelo», «Buscar hoteles» o «Ver disponibilidad» ya pasan sin preguntar (`_BUSCAR`).

## ¿Por qué el micrófono del Pin capta zumbido y entiende mal?

La OLED jala corriente en pulsos unas 92 veces por segundo, y eso se mete al micrófono analógico por los cables de tierra. Lo que se hizo: filtro pasa-altas de 4.º orden a 250 Hz en el firmware, la pantalla casi se apaga mientras te escucha, y el umbral de voz es relativo al ruido del cuarto. Lo que ayuda en el armado: cables cortos y apretados, el tornillo de ganancia como a tres cuartos, la tierra del micro directo al pin GND de la placa y un capacitor de 100 µF en la alimentación. El arreglo de verdad es el INMP441, digital (I2S), que ya llegó y el firmware ya soporta; en el Pin final los micrófonos son digitales.

## ¿La pantalla del Pin final es mejor que la del prototipo?

Mucho. La del prototipo es una OLED monocromática de 128 × 64 (y ahora la redonda GC9A01 de 240 × 240 a color para probar las carátulas como se verán). La del final es AMOLED redonda de 390 × 390: negros de verdad (el pixel apagado no gasta), mucha más resolución y la forma redonda del Pin. Se conecta por QSPI, así que también se dibuja más rápido.

## ¿Por qué se congelaba la pantalla del Pin?

En protoboard, un cable de I2C un poco flojo o un pico de corriente deja a la OLED sin contestar. El firmware revisa cada 3 segundos si la pantalla contesta: si no, reinicia el bus I2C y escribe «La OLED dejó de contestar». Cada 10 segundos le reenvía la imagen aunque no haya cambiado. Si sigue pasando, son los cables (VCC, GND, SDA en GPIO 8, SCL en GPIO 9).

## ¿Cómo llegan mis grabaciones a la app y cómo sé en qué va?

Solas (`nucleo/nube_grabaciones.py`): al terminar cada resumen y cada 20 minutos tu PC compara sus grabaciones con las de la nube; las nuevas suben, las que se resumieron allá bajan, gana la más nueva y lo borrado va a la papelera del otro lado. Los nombres de las voces viajan como huellas (números), nunca el audio. Un audio que subes desde la app (o el Atajo Clase a Ónix) aparece en «Hoy» con una barra de verdad: subiendo 0–30 %, transcribiendo 30–75 %, separando voces 75–80 %, resumiendo 80–92 %, guardando 92–99 %. Lo procesa tu PC (pyannote en la tarjeta de video) o la nube si está apagada (`trabajos_cel.py` reporta la etapa, la app pregunta `/app/trabajos` cada 3 s). Si truena, la fila dice el porqué y trae Reintentar; el audio se guarda dos días.

## ¿Cómo hace para entender mejor las clases?

- Quita el ruido antes de transcribir (`quitar_ruido`): mide el ruido parejo de cada minuto en las partes calladas y lo resta suave, y quita lo que está abajo de 80 Hz. Solo es para Whisper: el audio que se guarda no se toca.

- Aprende las palabras de cada materia (`aprender_vocabulario`): junta los temas del mapa y los puntos clave en `~/.onix/vocabulario.json` y se los da a Whisper como pista en la siguiente clase de esa materia.

## ¿Cómo funcionan las plantillas de las notas y las fuentes?

Una plantilla dice cómo se hacen las notas de una grabación. Hay 16 de fábrica y las tuyas (`~/.onix/plantillas.json`); `NT.elegir` escoge en orden: la que pediste, una palabra que dijiste al grabar, la materia de tu calendario a esa hora, el nombre de la grabación, y si nada cuadra, Haiku lee los primeros 4 minutos. La IA de plantillas solo arma plantillas: no tiene herramientas y de lo que regresa solo se toman los campos de una plantilla. Cada párrafo del resumen, punto clave y pendiente trae el minuto de donde salió: la transcripción le llega a Claude en renglones numerados de 15 s y Ónix convierte los números en segundos (`_fuentes`); un número que no existe se descarta.

## ¿Cómo manda WhatsApp?

En tu PC, con WhatsApp de escritorio: trae la ventana al frente (`_traer_whatsapp`) antes de escribir y otra vez antes del Enter. En la nube, con WhatsApp Web en una pestaña propia del Chromium (`wa_web.py`); la sesión se inicia una vez escaneando el QR desde el escritorio de la nube. Si le pides algo con el nombre de un lugar de otra ciudad, lo usa tal cual sin preguntarte.

## ¿Cómo funciona el widget del iPhone?

Las apps agregadas desde el navegador no pueden tener widgets en iOS, así que el widget se hace con Scriptable: el código vive en `nube/widget_scriptable.js`, servidor.py lo entrega desde `/api/widget/script` (solo con la sesión de la app) con la dirección y la clave ya puestas, y el widget pide `/api/widget` con su propia clave (`clave_widget`, encabezado `X-Widget`) que solo sirve para leer lo que enseña. Chico: la carita del Pin (ojos lila si está cerca), si tu PC está prendida y los dos medidores de tu plan. Mediano: además la última grabación y un botón Hablarle (el Atajo para el dueño, la app para un cliente).

## ¿Cómo escojo las carátulas del Pin desde el cel y cómo lo encuentro?

En la pestaña del Pin, Carátulas: el interruptor pone o quita cada una, arrastras las tres rayitas para reordenar, escoges monedas y símbolos de acciones, y en «En las caritas» prendes la hora y el clima junto a los ojos. Cada cambio va a `/app/caratulas` y la nube se lo pasa al puente de la compu que esté prendida (o lo guarda hasta que la prendas); en la PC queda en config.json (`pin.tarjetas`, `pin.orden`, `pin.monedas`, `pin.acciones`). «Encontrar mi Pin» le prende la pantalla con «Aquí estoy» y los ojos felices por 45 segundos.

## ¿Cómo se esconde la isla?

En Ajustes, «Mostrar» tiene tres modos: Siempre (la barra a la vista y el panel se abre al pasar el mouse), Al pasar el mouse (la barra se esconde hacia arriba y baja si dejas el cursor quieto ahí unos 0.3 s) y Oculto (solo un puntito; la isla sale cuando Ónix hace algo, al darle clic o si dejas el cursor quieto encima). Desde la app, Ajustes › Tu PC cambia lo mismo, y el tamaño y el color.

## ¿Qué es Tailscale y puedo usar la nube como VPN?

Tailscale arma una red privada solo con tus aparatos (WireGuard por dentro, cada uno con una dirección fija que empieza con 100). Ónix lo usa para entrar a la nube sin dejar puertos abiertos y para que tu PC y la nube se hablen por un camino cifrado; Taildrop sirve para pasar archivos con llaves entre tus aparatos. El Pin no puede tener Tailscale, por eso tiene su propio túnel WireGuard. La nube está anunciada como exit node: en el cel eliges onix-nube y todo tu internet sale cifrado por el servidor, útil en Wi-Fis públicos. Los clientes ya no lo necesitan: entran por onixpin.com con Cloudflare Tunnel.

## ¿Por qué cambió la voz de Ónix?

Las voces gratis de Edge se rompieron el 10 de octubre y Ónix caía a la voz vieja de Windows. Ahora la voz de siempre (Jorge o Dalia) sale de Azure Speech con tu clave (`azure_voz`, con la guía en la app para sacarla), Edge si no hay clave, y Piper (local, sin internet) de respaldo. `tts.py` guarda las frases ya dichas para no pedirlas dos veces, y si una voz falla deja de intentarla 30 minutos. En la app, Voz y respuestas deja oír una muestra de cada voz antes de escoger.

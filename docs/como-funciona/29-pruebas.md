*[English](../how-it-works/29-pruebas.md)*

# Pruebas para hacer

*Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77». Se quitaron las pruebas de lo que ya no existe; las del Pin se ajustaron a la 0.9.0.*

Hazlas en este orden antes de enseñar el prototipo o de darle Ónix a alguien. Cada una dice qué tiene que pasar; si no pasa, la última tabla dice dónde buscar.

## Antes de empezar

| Prueba | Qué tiene que pasar |
| --- | --- |
| Reinicia Ónix con los cambios nuevos | La isla sale arriba con el color y tamaño que escogiste y onix.log no trae errores al arrancar |
| Deja el firmware nuevo compilado y no toques el Pin un minuto | El Pin enseña «Actualizando» con las marcas de la orilla, se reinicia y /pin/estado trae el compilado nuevo |
| Aprieta los cables del micrófono y deja el tornillo a tres cuartos | Al hablarle, el monitor serial sube el nivel bastante arriba del ruido |
| Pon el modo de voz en breve | Ónix contesta en una frase y lo demás queda escrito |
| Abre el navegador con la extensión de Ónix | Ónix abre pestañas en tu ventana, no en una aparte. Sin la extensión (desde la 5.77) hace la tarea con usar la compu en tu navegador y te dice que la actives: más lento, pero nunca abre una ventana aparte |
| Corre las pruebas (`pytest`) en la carpeta del proyecto | Tu config.json y tu onix.log no cambian: las pruebas guardan en una carpeta temporal (`ONIX_DATOS_PRUEBAS`, desde la 5.74) |
| Pon la tele con gente hablando 5 minutos | La isla no se pone azul sola |
| En Windows, la entrada de sonido es Wireless Mic Rx | No el DJI Hands-Free (ese suena mal y Ónix no oye) |
| Ten en el escritorio un PDF de 1 o 2 MB con nombre fácil | Llega al cel en segundos, no en un minuto |

## El Pin

| Prueba | Qué tiene que pasar |
| --- | --- |
| Mantén la perilla y di «checa mis pendientes de la tarea» | Deja de escuchar como 1.2 s después de callarte; contesta la PC y sale el texto en el Pin |
| Mira la pantalla de inicio | La hora arriba de los ojos y la temperatura con su dibujito abajo, con las letras suaves (en la redonda) |
| Configuración › Centrar pantalla | Girando se corre la imagen; se queda igual después de reiniciar |
| Pon un timer de 0:30 con la perilla | Dice Timer puesto, sale la cuenta alrededor de los ojos, suena en la PC y un clic lo apaga |
| Pon una alarma con la perilla y en Timers y alarmas, clic dos veces | Aparece y luego sale Cancelé... y ya no está en la lista |
| Entra a Entregas y elige una | Lista sin repetidas; el detalle trae título, fecha y un resumen corto; Ónix la dice |
| Gira hasta Walkie y dale clic | Salen tus amigos (o «Agrega a tus amigos en la app»); escoge uno, mantén la perilla y habla: a la otra persona le llega |
| Pídele a alguien que te mande una nota de voz | La carátula dice Walkie (1) con su nombre; clic y suena por la bocina |
| Apaga la PC (o desconéctala del Wi-Fi) y espera | En el serial sale «me paso a tu nube por el túnel cifrado» en menos de 10 s; una orden al Pin la contesta la nube |
| Vuelve a prender la PC | En menos de un minuto: «Tu PC volvió: regreso con ella» |
| Mira la carátula de Uso de Claude y dale clic | Sesión actual con sus marcas en la orilla y la semana; adentro, cuándo vuelve a 0 cada una |
| Con Spotify sonando, clic en Música | Portada en el círculo; Siguiente, Anterior y Pausa funcionan; Volumen de la PC sube y baja |
| Mantén la perilla y háblale | Mientras te escucha, toda la orilla se prende en ámbar |
| Gira la perilla mientras Ónix habla | Las marcas de la orilla siguen el volumen y el número sale abajo |
| Abre una lista larga y Configuración | El elegido va en medio, más grande y más claro; nada se corta con puntos suspensivos |
| Entra a Configuración | El brillo cambia al instante; Ojos y Color cambian la carita; Nube dice sí o conectada; Wi-Fi e IP se ven |
| Déjalo quieto el tiempo de Dormir | Brillo al mínimo, dos rayitas y la hora; un clic o un giro lo despierta sin moverte de lugar |
| Mantén la perilla y el botón de grabar 3 s | Sale el QR con la contraseña abajo. Escanéalo con la cámara del iPhone: entra a Onix-XXXX sin escribir nada y se abre la página del Pin (si entra sin contraseña por Ajustes, no es tu Pin) |
| En la página del Pin, cambia de Wi-Fi sin poner código | Si el Pin ya es tuyo, dice «Wi-Fi guardado» y se reinicia ya conectado; un Pin nuevo sí pide el código |
| En el iPhone, entra a la red del Pin con el Pin lejos de tu Wi-Fi guardado | Entra a la primera; ya no sale «No se puede conectar a la red» (0.9.10) |
| Mira la carátula Lo último y una lista con un renglón largo | Lo último trae lo que le preguntaste; en la lista el primero va grande y nada se corta ni se enciman las letras |

## La app, la nube y un cliente

| Prueba | Qué tiene que pasar |
| --- | --- |
| Cierra sesión y entra con correo y contraseña desde la app del cliente | La pantalla de entrada manda al portal (`/api/entrar`) y regresas adentro sin pasar por el portal a mano |
| Escribe mal la contraseña 8 veces | «Demasiados intentos, espera unos minutos» |
| Ajustes › Agregar tu PC, baja el instalador en una PC limpia | El archivo se llama OnixSetup_<6 números>_<hex>.exe; al terminar, Ónix abre sola ya conectada, sin pedir dirección ni código |
| Inicio › Tu PC | Ves tu pantalla; tocar da clic; Acercar la ve nítida; con dos compus prendidas te pregunta cuál |
| Apaga Tailscale en tu PC y mira onix.log | «se cerró antes de mandar nada» (SalidaInsegura): ninguna llave salió por tu Wi-Fi |

## La app de iPhone y tu cuenta

| Prueba | Qué tiene que pasar |
| --- | --- |
| Abre la app de Ónix en el iPhone | Sale la pantalla de arranque con los ojos y luego la de entrar o, si ya entraste, Face ID |
| Entra con Google desde la app | Se abre Safari, eliges tu cuenta, regresa sola a la app (onix://) y quedas adentro |
| Crea una cuenta con un correo nuevo | Llega un código de 6 números; con uno mal 5 veces ya no sirve y hay que pedir otro |
| Prende la verificación en dos pasos | El enlace abre Contraseñas del iPhone; al entrar otra vez pide el código de 6 números |
| Usa un código de respaldo | Entra una vez; el mismo código ya no sirve la segunda |
| Cierra la app (deslizar hacia arriba) y ábrela | Sigues adentro, pero antes pide Face ID |
| Sal a otra app unos segundos y regresa | Pide Face ID otra vez; en el selector de apps solo se ven los ojos |
| Desliza hacia abajo en Inicio | Se recarga sin ningún «Actualizado» ni palomita |
| Mueve un interruptor y toca un botón cualquiera | El interruptor vibra suave; el botón no vibra |
| Inicio › Tu PC, baja hasta Teclado | Tres filas de cuatro teclas, todas completas, ninguna cortada |
| Graba algo en la Mac y espera a que se procese | Aparece en Grabaciones del cel sin tocar la PC |
| Pon un timer de 2 minutos desde la app y bloquea el cel en silencio | Suena a pantalla completa como una alarma de Reloj, con Detener |
| Quita ese timer antes de que suene | Ya no suena en el iPhone |
| En la gomita, una sesión de Claude Code terminada o en pausa | Tiene su × a la derecha y al tocarla se va deslizando; la que sigue trabajando y la que dejó algo corriendo no tienen × |
| Abre en la app una grabación con un título de tres renglones y desliza la transcripción | La barra de arriba crece con el título, las pestañas quedan debajo y no se asoma texto entre las dos |
| Graba un par de minutos en inglés con Idioma de la transcripción en Automático | La transcripción sale en inglés y el resumen en español |

## onixpin.com y el portal público

Las de `curl` se corren desde cualquier compu con internet. Donde dice «la tabla», revísalo en el servidor con `sudo python3 /opt/onix/codigo/nube/clientes.py solicitudes` (o `comentarios`).

| Prueba | Qué tiene que pasar |
| --- | --- |
| Abre onixpin.com en una ventana privada | Sale la página de Ónix, no la pantalla de entrar |
| Ábrelo con tu sesión del portal abierta | Te manda directo a tu Ónix (303); `/inicio` enseña la página aunque tengas sesión |
| Ábrelo desde la app de iPhone | Sale la pantalla de entrar (el User-Agent trae «OnixApp») |
| `curl -sI https://onixpin.com/inicio` | Trae `Content-Security-Policy` con `default-src 'self'`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff` y `Cache-Control: no-cache` |
| Llena «Pedir invitación» con un correo tuyo | La página dice que llegó; aparece en la tabla y llega el aviso a `avisos_a` (o a hola@onixpin.com) |
| Pídela otra vez con el mismo correo y otra nota | Contesta ok, la fila se actualiza y NO llega un segundo aviso |
| Pídela con `correo=hola` | 400 «Revisa tu correo.»; sin nombre: «Escribe tu nombre.» |
| Seis invitaciones seguidas desde la misma red | La sexta: 429 «Ya enviaste varias solicitudes...». Ojo: el tope es por IP y se borra si reinicias el portal |
| `curl -s -X POST -d "sitio=x&nombre=Robot&correo=r@ejemplo.com" https://onixpin.com/api/invitacion` | `{"ok": true}`, pero NO aparece en la tabla (el campo escondido lo delató) |
| Un comentario de dos letras; luego uno normal sin correo | El primero: 400 «Escribe tu comentario.»; el segundo: ok, aparece en `comentarios` y llega el aviso |
| Lo mismo con `Origin: https://onixpin.com` | 204 con `Access-Control-Allow-Origin: https://onixpin.com`, `Access-Control-Allow-Methods: POST` y `Vary: Origin` |
| Regístrate con un correo que no está invitado | «Por ahora Ónix es solo con invitación...» y no se crea ninguna Ónix |
| Para `cloudflared` un momento (`systemctl stop cloudflared`) y vuelve a prenderlo | Mientras está parado, onixpin.com da error de Cloudflare; al prenderlo vuelve sin tocar nada más |

## La isla: tarjetas y color

| Prueba | Qué tiene que pasar |
| --- | --- |
| Toca anterior, pausa y siguiente en esa tarjeta | Spotify obedece; sin cuenta conectada, lo hacen las teclas de medios |
| Di «Ónix» otra vez | En cuanto se pone azul (escuchando), la tarjeta de antes desaparece |
| En el panel, toca el punto orquídea | La gomita cambia al instante, el punto queda marcado y config.json dice `"color_isla": "orquidea"` |
| Abre Ajustes › Apariencia y la app en Ajustes › Tu PC | Las dos enseñan orquídea |
| Reinicia Ónix | Sigue en orquídea |
| Di «pon una alarma a las 7, asegura que me despierte sí o sí» | Contesta que va a insistir en la compu, el Pin y tu cel, y la alarma se llama «Alarma de las 7:00 am», no la frase |
| Di «pon una alarma a las 7» otra vez | Sigue habiendo una sola alarma a las 7 |
| Con la gomita en chicle, di «Ónix» | Escuchando sigue en azul y al terminar regresa a chicle: ningún color de reposo se confunde con un estado |
| Cierra Ónix, pon a mano `"color_isla": "menta"` en config.json y ábrelo | Sale lila (`COLOR_VIEJO`); con `"rosa"` sale chicle |
| Mira onix.log a los 6 s de abrir | «Isla canal: ...» con `py` como `object`: la página tiene el QWebChannel |

## Spotify en la compu

| Prueba | Qué tiene que pasar |
| --- | --- |
| Lo mismo con Spotify abierto y otra canción en pausa | Cambia a la que pediste y le da play |
| En la Mac, la primera vez | macOS pide permiso para que Ónix controle Spotify (AppleScript); con permiso suena directo |
| Con cuenta conectada (Premium): «pon ...» | «Poniendo...» y suena en esta compu, no en otro aparato |
| Con cuenta conectada sin Premium | Te abre la canción y te pide darle play |
| En una compu sin Spotify ni cuenta: «reproduce ...» | Se va a YouTube |
| Mira onix.log después de pedir una canción | Ningún «Spotify /search 403» |

## La demo en la PC

| Prueba | Qué tiene que pasar |
| --- | --- |
| Antes: en la Mac, Ajustes del Sistema › Privacidad y seguridad › Accesibilidad y Grabación de pantalla con Ónix prendido, y la API key en Ajustes | Usar la compu dice qué permiso falta antes de empezar; sin la API key contesta que la necesita |
| «Ónix, hazme una PCB en KiCad de un parpadeador con un 555» | Abre KiCad si no está abierto y la isla va contando lo que hace: ve la pantalla donde está KiCad (también en el otro monitor), las teclas de una letra (A, W, M) funcionan y no se corta a la mitad (hasta 150 pasos) |
| «Ónix, ¿qué tengo que entregar esta semana?» | Contesta en voz y en el Pin; luego entras a Entregas con la perilla |
| Hazle una pregunta que lo haga preguntarte algo | Te dice la pregunta, el slime se pone amarillo y contestas sin decir Ónix |
| Cierra con el Pin: Walkie, un timer y Configuración | Se ve como un aparato completo |

## Lo que no harías en vivo

| Qué | Por qué |
| --- | --- |
| Comprar o reservar el vuelo | Ónix se queda en los resultados de Google Flights; dentro de la aerolínea sus calendarios fallan |
| Mandarle WhatsApp a otra persona | Si lo enseñas, mándate uno a ti |
| Cualquier cosa con pagos | Ónix se detiene antes de pagar, a propósito |
| Actualizar Ónix a media demo | Se cierra y tarda uno o dos minutos en volver |

## Si algo falla durante la demo

| Si pasa esto | Revisa |
| --- | --- |
| El Pin no te entiende | Escucha sus grabaciones en audios_pin; si es puro zumbido, aprieta los cables del micro |
| El Pin no se conecta | Misma red, Ónix abierto, puerto 8766 (y UDP 8769) permitidos en el firewall; en el serial, qué dice |
| El Pin se fue a la nube aunque la PC está prendida | La PC cambió de IP o el puente no contesta en menos de un segundo; en un minuto regresa solo |
| La pantalla se congela o parpadea | Cables SDA y SCK flojos |
| La perilla va al revés | Configuración › Invertir perilla (en el Pin chico ya no hace falta desde la 0.9.2) |
| El iPhone no entra a la red del Pin | Que el Pin traiga la 0.9.10; si no, súbela por cable con `SUBIR_AL_PIN.command`. Mientras, escanea el QR otra vez o pon la contraseña a mano |
| Usar la compu no ve o no teclea en la Mac | Accesibilidad y Grabación de pantalla para Ónix (o para Python) en Ajustes del Sistema; luego reinicia Ónix |
| La web va lenta o la hace con usar la compu | La extensión de Ónix no está conectada: actívala en `chrome://extensions` |
| Ónix se siente lento | onix.log trae cuánto tardó cada paso; si el audio dice 12 s, revisa el micro de entrada |
| Ónix no te oye en la PC | Que Windows tenga Wireless Mic Rx, no el DJI Hands-Free |
| La app no abre | Tailscale prendido en el cel (o el túnel de Cloudflare arriba); /salud contesta ok |
| Google Flights abre vacío | Escribe la búsqueda a mano en la página y sigue |
| Un archivo no llega al cel | Revisa el internet; Ónix reintenta 3 veces y te dice si no pudo |

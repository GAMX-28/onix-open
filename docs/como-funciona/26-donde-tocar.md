*[English](../how-it-works/26-donde-tocar.md)*

# Dónde tocar para cambiar algo

*Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77».*

Cambios en la PC se aplican reiniciando Ónix (REINICIAR.bat, o «reiníciate» desde el chat de la app); cambios en el firmware se compilan en la PC y el Pin los toma solo por Wi-Fi al dejarlo un minuto sin usar (o con la flecha de PlatformIO por cable); cambios en la nube se suben con SUBIR_A_NUBE y, para los clientes, con SUBIR_A_CLIENTES.

| Quieres... | Dónde | Archivo |
| --- | --- | --- |
| Que Ónix entienda una frase nueva sin Claude | Un patrón en `rapido()` | nucleo/cerebro.py |
| Una herramienta nueva para Jarvis | Una función con `@tool` en `_herramientas()` | nucleo/jarvis.py |
| Que algo pida o no permiso | Las listas de lo permitido | nucleo/permisos.py |
| Cambiar qué modelo usa cada cosa, o pagar con la API | `modelo`, `modelo_rapido`, `modelo_tareas`, `api_key`, `esfuerzo_tareas` | config.json o Ajustes |
| Una carátula nueva para el Pin | `TARJETAS`, `DEFECTO_TARJETAS`, `CADA` en pin.py y su dato en `_tarjeta_pin()` | nucleo/pin.py, app.py |
| Que una carátula nueva salga prendida a todos | `NUEVAS` | nucleo/pin.py |
| Lo que sale al darle clic a una carátula | `_lista_pin()` | app.py |
| Cómo se ve una pantalla en la OLED / en la redonda | `pintar()` / la función de ese tipo | nucleo/pin_oled.py, nucleo/pin_pantallas.py |
| Los ojos del Pin, sus estilos y colores | `dibujar_ojos()`, `OJOS_NOMBRE`, `COLOR_NOMBRE` | src/main.cpp |
| Los tiempos del botón (clic, escuchar, salir) | `CLIC_MS`, los 900 ms para salir, los 1200 ms de silencio, el tope de 15 s | src/main.cpp, en loop() |
| Una opción nueva en Configuración | `FilaConfig`, `cf_fila()` y `config_clic()` | include/configuracion.h |
| Las letras suaves de la pantalla | `herramientas/letras_pin.py` regenera letras.h; `letras_para()` decide cuál va | include/letras.h, src/main.cpp |
| Cambiar un pin o la pantalla | El bloque de tu placa y los interruptores PROTO_* | include/pines.h |
| La página de «Conectar un Pin» | `docs/pin-portal.html`; según el encabezado de portal.h, lo genera `herramientas/portal_h.py` | include/portal.h (generado) |
| Apagar el túnel del Pin en una compilación | `TUNEL_NUBE 0` | platformio.ini |
| Qué viaja por el latido | `_extras()` y `latido()` | nucleo/eventos.py, app.py |
| Qué puede pedir la app a tu PC por el túnel | Las rutas `/cel/*` del puente | nucleo/pin.py |
| Qué ajustes se pueden cambiar desde la app | La lista blanca | nucleo/ajustes_cel.py |
| Una guía nueva en la app | `G` y `DE_CLAVE` | app_cel/src/guias.jsx |
| Un paso nuevo en la bienvenida | `PASOS` | app_cel/src/bienvenida.jsx |
| Una pestaña o atajo nuevo en la app | `TABS` en main.jsx; `lista` en Hoy | app_cel/src/main.jsx, pantallas.jsx |
| Subir una versión nueva a las PC | `VERSION` y luego SUBIR_A_CLIENTES (o deja el zip en C:\dev) | app.py |
| Qué NO se toca al actualizar una PC | `NO_TOCAR_ARCHIVOS`, `NO_TOCAR_CARPETAS` | aplicar_actualizacion.py |
| Qué no se copia a un cliente nuevo | `NO_COPIAR` | nube/clientes.py |
| Cuánto dura un link de recuperar | `enlace(horas=)` | nube/portal.py |
| Los permisos de Google que pide el portal | `GOOGLE_SCOPES` | nube/portal.py |
| El texto del instalador y el firewall | Las secciones `Messages` y `Run` | instalador/onix.iss |
| Cómo se ve la app (colores, letra, barras, botones) | Los tokens de `:root` y las reglas que le ganan a app.css | app_cel/src/marca.css, que va encima de ios.css |
| Cuándo pide Face ID | `revisar()`: la bandera `onix_salio` y `LIM` (60 000 ms sin marcar `onix_visto`), en las dos copias | app_cel/src/bloqueo.js, nube/bloqueo.js |
| Dónde vibra la app | El selector del `click` en `arrancarNativa()` | app_cel/src/nativa.js |
| A qué dirección abre la app de iPhone | `direccion.txt` y luego PREPARAR.command | app_ios/ |
| Permisos, íconos y la cortina de privacidad del iPhone | `PREPARAR.command` y `recursos/SceneDelegate.swift` | app_ios/ |
| Duración de la sesión del portal | `SESION_DIAS` (30, se renueva al usarla) y `SESION_TOPE_DIAS` (90) | nube/portal.py |
| Qué tan caro es adivinar una contraseña | `SCRYPT_N` (2^17); los hashes viejos se rehacen al entrar | nube/portal.py |
| Cuántos intentos aguanta una cuenta o una IP | `fallo_cuenta()` y `_frenado()` | nube/portal.py |
| A quién reconoce el panel como su dueño | `vincular_dueno.py` (escribe `dueno_correos` en nube.json) | nube/ |
| Las teclas de Tu PC en la app | `TECLAS` | app_cel/src/pc.jsx |
| Ciudades y aeropuertos de los vuelos | `AEROPUERTOS` y `url_vuelos()` | nucleo/acciones.py |
| Botones del navegador que no piden permiso | `_BUSCAR` y `_A_CHECKOUT` | nucleo/navegador.py |
| Herramientas que Claude no puede usar | `disallowed_tools` en `_opciones()` | nucleo/jarvis.py |
| El color de cada estado del slime | `COLORES` (escuchando, siguiendo, pensando, feliz, alerta, triste, dormido) | ui/index.html |
| Agregar o cambiar un color de la gomita en reposo | En los cinco archivos a la vez: `COLOR_GOMITA`, `COLOR_VIEJO` y el CSS de `#colores`; `COLORES_GOMITA` y `COLOR_VIEJO` de `Cerebro`; el selector `color_isla` de Ajustes; `_uno_de()` y la migración de ajustes_cel.py; `COLORES_GOMITA` de la app. Que no se parezca a un color de estado | ui/index.html, app.py, nucleo/ajustes.py, nucleo/ajustes_cel.py, app_cel/src/ajustes.jsx |
| Qué respuestas sacan tarjeta en la isla | `_CON_TARJETA` (tipos de acción) y `_IslaPantalla.mostrar()` (lista, música, dato, clima) | app.py |
| Qué trae cada tarjeta (isla y Pin) | La rama de ese tipo en `_pin_resultado()`: es la misma para los dos | app.py |
| Cómo se dibuja una tarjeta en la isla y cuándo se borra | `tarjeta(m)`, `ICO_TJ` y las clases `.tj-*`; `tarjeta(null)` en el mensaje de estado | ui/index.html |
| Qué hacen los botones de la tarjeta de música | La rama `medios` de `Puente.desde_js()` | app.py |
| Cuándo avisa del uso de Claude y que no salga doble | `_avisos_uso()`: umbrales (80, 90 y 95 % de la semana; 90 % de la sesión) y la clave de `EV.compartido` | app.py, nucleo/eventos.py |
| Cómo escoge la canción entre los resultados | `_mejor_pista()` y `_plano()` | nucleo/spotify.py |
| Tocar en la app de Spotify sin la API | `spotify_instalado()` y `tocar_cancion()`; el orden de intentos en `Spotify.reproducir()` y `Cerebro.spotify_reproducir()` | nucleo/acciones.py, nucleo/spotify.py, app.py |
| Quién puede conectar su Spotify en el portal | `permitidos` en `secretos/spotify.json` (`spotify_permitido()`) | nube/portal.py y el servidor |
| La página de onixpin.com | Un solo archivo con su CSS y JavaScript; las imágenes en la misma carpeta | nube/web/index.html |
| Qué archivos puede servir la página y con qué encabezados | `WEB_TIPOS` y `_archivo_web()` (CSP, caché) | nube/portal.py |
| Cuándo «/» enseña la página y cuándo la entrada | La rama de `"/"` y `"/entrar"` en `do_GET` (sesión, query, «OnixApp») | nube/portal.py |
| Los formularios de onixpin.com (campos y topes) | `/api/invitacion` y `/api/comentario` en `do_POST`; `USOS`; los topes de 5 y 8 por hora | nube/portal.py |
| Qué otras páginas pueden leer la respuesta de esos formularios | `_origen_web()` y `do_OPTIONS()` | nube/portal.py |
| A qué correo llegan los avisos de la página | `avisos_a` en `secretos/correo.json` (si no, hola@onixpin.com) | el servidor |
| Quién puede crear su Ónix | `secretos/invitados.json` (`correos`, `abierto`, `prestar_llave`); `clientes.py invitar` | el servidor, nube/clientes.py |
| Qué nombres publica Cloudflare Tunnel | `escribir_tunel()` y `mudar()` | nube/clientes.py |
| Los números de la cuenta de los timers del Pin | `herramientas/digitos_pin.py` regenera digitos.h | include/digitos.h |
| Cuándo deja de grabar tu voz / la confirmación con Whisper | `_grabar_orden()`, el piso de ruido, `_confirmar_nombre` | nucleo/voz.py |

## Si algo falla

1. En la PC: onix.log dice qué pasó y cuánto tardó cada paso. Una actualización que no entró: actualizacion.log.

2. En el Pin: el monitor serial de PlatformIO (115200). Cada segundo imprime `mic: nivel X ruido Y`, y dice cuándo se pasa a la nube y por qué.

3. Si el Pin no te entiende: escucha sus grabaciones en C:\dev\onix-pin\audios_pin. Si solo se oye zumbido, un cable del micrófono está flojo.

4. En la nube: `LOG_NUBE.bat` trae el log; en el servidor de clientes, `journalctl -u onix-asistente@ana` y `-u onix-portal`.

5. La app de un cliente no abre: Tailscale prendido (o el túnel de Cloudflare arriba), y `clientes.py lista` para ver si sus dos servicios están activos.

6. onixpin.com no abre o un formulario no llega: en el servidor, `systemctl status cloudflared` y `journalctl -u onix-portal` (cada formulario deja «Nueva solicitud de invitación» o «Nuevo comentario en la página»); `clientes.py solicitudes` y `clientes.py comentarios` enseñan lo guardado aunque el correo de aviso no haya salido.

7. La isla no reacciona a los botones: en onix.log, «Isla canal: ...» a los 6 s dice si la página ve el QWebChannel.

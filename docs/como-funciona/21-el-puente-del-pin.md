# El puente del Pin

El Pin no piensa: graba, dibuja y manda clics. Todo lo demás lo hace Ónix en la PC (o en la nube) dentro de `nucleo/pin.py` (4,694 líneas en la 5.77), en la clase `PuentePin`: un `ThreadingHTTPServer` en el puerto **8766** (`pin.puerto` en config.json o `ONIX_PUENTE_PUERTO`). El mismo servidor atiende las rutas `/pin/*` del Pin y las `/cel/*` de la app y del Atajo, así el mismo cerebro, las mismas herramientas y el mismo Whisper sirven para la PC, el Pin y el cel. Ónix lo prefiere así porque el ESP32-S3 tiene dos núcleos y entre 2 y 8 MB de PSRAM según la placa: le alcanza para audio, red y pantalla, no para un modelo de voz ni para dibujar texto con fuentes de verdad.

[[figura pin_camino]]

^ El Pin solo abre un servidor propio (puerto 80 y DNS 53) mientras está en modo «Conectar», en su red Onix-XXXX con la IP 192.168.4.1. El resto del tiempo siempre es él quien pregunta: así no hay que abrir nada en el Pin ni en el router, y funciona igual detrás de cualquier Wi-Fi.

## Cómo el Pin encuentra a Ónix

El Pin guarda en NVS la IP y el puerto de la PC (`guardar_pc()` en main.cpp). Si esa IP deja de contestar (el router le dio otra a la PC, o cambiaste de red), `descubrir_pc()` de `conectar.h` la busca en este orden, del más barato al más caro:

|: 71 185 89 130
| Paso | Qué hace | Cuánto espera | Por qué |
| 1. UDP broadcast | `descubrir_udp()`: abre el puerto local 48769, manda el texto `ONIX?` (5 bytes, sin JSON) a la dirección de broadcast de la red, puerto **8769**. Lo hace dos veces | 1.5 s por intento (3 s en total) | Un solo paquete le pregunta a toda la red y contesta la PC que sea, sin saber su IP |
| 2. Puerta de enlace | `hola()` a la IP del router: `GET /pin/hola` en el puerto del puente | 800 ms para conectar + 400 ms | Con el hotspot de la laptop, Ónix vive justo en la puerta de enlace |
| 3. Barrido de la red | `descubrir_barrido()`: la /24 completa de 8 en 8, con sockets no bloqueantes de lwIP y `select()`; a las que abren el puerto 8766 les pregunta `/pin/hola` | 300 ms por grupo de 8 (32 grupos) | Por si Windows tapa el UDP. Ocho conexiones a la vez hacen que barrer 254 IPs tome segundos y no minutos |

**El paquete y la respuesta.** La PC escucha en `_bucle_descubrir()` (un hilo con un socket UDP en 0.0.0.0:8769, `SO_REUSEADDR`). Lee hasta 64 bytes y solo contesta si llega exactamente `ONIX?` y si quien pregunta es de tu red (`_de_la_red()`: IP privada o de la misma máquina, nunca del rango de Tailscale ni del túnel). La respuesta es un JSON chiquito, directo a la IP y puerto que preguntaron: `{"onix": 1, "puerto": 8766, "nombre": "Ónix"}`. El Pin acepta cualquier paquete que traiga `"onix": 1`, toma la IP de quien lo mandó y el puerto del JSON. `GET /pin/hola` es la única ruta del Pin que no pide token: contesta `{"onix": 1}` y nada más, para que nadie aprenda algo preguntando.

En la nube `_bucle_descubrir()` ni arranca (`ONIX_NUBE`): ahí no hay red de casa que buscar. La PC tampoco contesta si el que pregunta viene de fuera de tu Wi-Fi.

## Con quién habla: tu PC primero, la nube si no

La decisión vive en `tarea_red()` (main.cpp) y en `base()`, que arma la dirección de cada petición. Hay dos destinos y una regla: **tu PC primero**, porque está en tu Wi-Fi (milisegundos de latencia), tiene tu tarjeta de video para Whisper y tus archivos. La nube es el respaldo cuando la PC no contesta o cuando andas fuera de casa.

|: 122 211 142
| Situación | base() regresa | Token que manda (tok()) |
| Con tu PC | `http://<IP de tu PC>:8766`: desde la 0.9.8, siempre la dirección que encontró (`host_onix()`), también en el hotspot de respaldo. Antes, en una red con ese nombre se quedaba hablándole al router aunque Ónix estuviera en otra IP | Nada en claro desde la 0.7.7: cada petición va firmada con la llave del Pin (abajo, «Peticiones firmadas») |
| En la nube con el túnel arriba | `http://10.77.0.1:8766` | La llave del túnel de ese Pin (`tunel.token`) |
| En la nube con el túnel caído | Cadena vacía: no sale nada | - |
| En pausa (401 o 429) | Cadena vacía hasta que se acabe la pausa | - |

Que `base()` regrese vacío es a propósito: así ninguna tarea (la voz, una imagen, un trozo de grabación) puede mandar algo a 10.77.0.1 por el Wi-Fi sin cifrar mientras el túnel no está arriba.

### Conexión rápida, paso a paso

1. Antes de cada `/pin/estado`, si no está en la nube, `pc_responde()` abre una conexión TCP al puerto del puente con **800 ms** de tope y la cierra. Así sabe en menos de un segundo si hay alguien, en vez de esperar los 25 s del long polling.

2. Si nadie contesta y no ha buscado en los últimos 20 s, corre `descubrir_pc()`. Si encuentra la PC con otra IP, la guarda en NVS y en la siguiente vuelta ya pide el estado.

3. Si no la encuentra, cuenta un fallo (`fallos++`), espera 1.5 s y vuelve a empezar. **Al tercer fallo** sube el túnel (`tunel_subir(8000)`: hasta 8 s para el saludo de WireGuard) y entra a la nube.

4. Si tu PC sí contesta pero rechaza el token tres veces seguidas (`rechazos >= 3`, 401), también se va a la nube y no vuelve a intentar con la PC en **30 min** (`pc_no_antes`), para no brincar cada minuto entre las dos.

5. Ya en la nube, **cada 60 s** vuelve a probar `pc_responde()`; si la PC contesta, baja el túnel y regresa con ella (`salir_de_la_nube()`: el túnel gasta pila). Cada 5 min, además, pregunta por UDP por si la PC está en esa misma red con otra IP.

6. Si la nube deja de contestar tres veces y la PC sí contesta, regresa con la PC. Si el túnel se cayó, lo vuelve a subir con 5 s de espera.

Un Pin que conectaste con la PC apagada no tiene token de la casa (`con_pc = false`): solo habla con la nube. Cada 15 s intenta subir el túnel hasta que entra.

### Si la PC se apaga a media plática

- Si ya mandaste tu voz y la PC se apaga antes de contestar, el `POST /pin/voz` falla (tope de 30 s) y el Pin pone ojos tristes con «Sin conexión con Ónix». Esa frase no se reintenta: el audio vive en `buf_voz` y la siguiente vez que hables se sobrescribe.

- El long polling de `/pin/estado` se corta (conexión rechazada al instante o el tope de 25 s). A los tres fallos el Pin ya está en la nube, normalmente en segundos gracias a `pc_responde()`.

- Lo que tenía en cola no se pierde: los eventos de grabación (`eventos_cola`, hasta 40) se reintentan en orden hasta recibir un 200, y los trozos de una grabación larga se quedan en la memoria del Pin y se suben a quien esté contestando, la PC o la nube.

- Los ojos «ocupados» tienen tope del lado de Ónix (`OJOS_TOPE`: escuchando 25 s, pensando 240 s, hablando 180 s). Si algo se queda trabado a la mitad, `_ojos_vencidos()` regresa la cara a reposo y el Pin vuelve a dejar entrar a las carátulas.

- Las alarmas siguen sonando: el Pin las tiene en NVS con su hora en epoch y saca la hora de NTP (`pool.ntp.org`, `time.google.com`) o de la última que le dijo Ónix.

## Las rutas HTTP del Pin

Todo es HTTP/1.1 del lado del Pin (`HTTPClient` de Arduino) contra un `BaseHTTPRequestHandler` de Python, que contesta en HTTP/1.0 y cierra cada conexión: **no hay keep-alive**. El Pin también abre una conexión nueva en cada llamada (`h.end()` al terminar). Se queda así porque las peticiones son pocas (una larga cada 20 s) y una conexión que se reabre siempre llega a la IP correcta después de un cambio de PC a nube.

|: 125 144 143 63
| Ruta | Cuerpo / parámetros | Respuesta | Tope del Pin |
| GET /pin/hola | Nada. Sin token | `{"onix": 1}` | 800 ms + 400 |
| GET /pin/estado?v=N | N = la última versión que vio (-1 al arrancar) | JSON con todo el estado (tabla de abajo) | 25 s |
| POST /pin/voz | PCM crudo, `application/octet-stream`. Hasta 30 s (960,000 bytes); 15 s en la Zero | `{"texto": lo que oyó Whisper}` | 30 s |
| POST /pin/evento | JSON: `{"tipo": ...}` (tabla de eventos) | `{"ok": true}`; volumen_pc trae `pct`; timer trae la orden | 6 s (volumen 3 s) |
| GET /pin/app?id=X | La carátula en la que diste clic | `{"titulo", "items": [renglones]}` | 5 s |
| GET /pin/imagen/ID.jpg | Firma en encabezados (o en `?t=`) | JPEG baseline, hasta 400,000 bytes | 15 s |
| GET /pin/audio/ID.mp3?t=FIRMA | La firma va en la URL: el reproductor de MP3 no manda encabezados | audio/mpeg | lo que dure |
| GET /pin/walkie/audio/ID.mp3 | Igual que el audio | La nota de voz que bajó la PC de la nube | lo que dure |
| GET /pin/sonido/alarma.wav | Nada | El WAV del despertador, se guarda una vez en LittleFS | 15 s |
| POST /pin/grabacion/trozo?id=X&n=N | Un archivo PCM de 10 s (320,000 bytes); de 5 s en la Zero | `{"ok": true}` | 30 s |
| POST /pin/grabacion/fin?id=X&n=TOTAL&nombre=... | Nada (el nombre va en la URL, codificado con %XX) | `{"texto"}` | 30 s |
| POST /pin/vincular | `{codigo, id, modelo, version, wg_pub}`. Sin token, máx. 2 KB | `{ok, token, puerto, nombre, usuario, nube?, nube_pendiente?}` | 12 s |
| POST /pin/nube | `{id, wg_pub}` con el token de la casa, máx. 2 KB | `{ok, nube}` o pendiente / reintenta / quitado / sin_alta / apagado | 12 s |
| GET /pin/firmware.bin?id=X | El id que vino en `actualizar` | El .bin completo (404 si el id no es o pasaron 10 min) | 20 s + 15 s sin datos |

### Encabezados

|: 109 111 255
| Encabezado | Lo manda en | Para qué |
| `X-Onix-Pin`, `X-Onix-Ts`, `X-Onix-Nonce`, `X-Onix-Firma` | Todas las de tu Wi-Fi menos hola y vincular | La petición firmada con la llave del Pin (abajo). La respuesta de la PC trae `X-Onix-Firma-R` |
| `X-Onix-Token` | Por el túnel, y con una PC que todavía no firma | La llave del túnel o, por 10 min, el token de la casa. En el encabezado y no en la URL, para que no quede en logs |
| `X-Onix-Bat`, `X-Onix-Carga` | estado | El porcentaje de batería y si está cargando, cuando la placa lo mide |
| `X-Onix-Rssi` | estado, voz, evento, app, trozos | La señal de Wi-Fi en dBm. Sale en el latido como `pin_rssi` y en el dashboard |
| `X-Onix-Pantalla` | estado | El lado de la pantalla (240 o 390): Ónix dibuja los JPEG a esa medida |
| `X-Onix-Oled: 1` | estado (solo el prototipo con OLED) | Que dibuje con `pin_oled.py` a 116 × 56 en vez de la redonda |
| `X-Onix-Version: 6` | estado | Versión del protocolo. Con 4 o más llegan carátulas, esfera y cuenta; con menos, el timer va como pantalla |
| `X-Onix-Placa` | estado | El entorno de PlatformIO (`onix-proto`, `onix-proto-nuevo`, `onix-zero`, `onix-fase1`, `onix-m69`): qué .bin le toca |
| `X-Onix-Compilado` | estado | `__DATE__ __TIME__` del firmware: si el .bin de la PC es más nuevo (más de 120 s), hay actualización |
| `X-Onix-Viendo` | voz | La carátula o pantalla que tenías enfrente (`ojos`, `clima`, `pantalla:ID`...) para que «¿y mañana?» se entienda |
| `X-Onix-Despertar: 1` | voz (manos libres) | Que solo cuente si la frase empieza con «Ónix» |

### Tokens, errores y reintentos

`_ok_token()` compara el token con `hmac.compare_digest` (tiempo constante). Cada token malo cuesta 1 s de espera (`time.sleep(1)`) y **5 malos en 10 minutos bloquean esa IP 30 minutos** (`_bloqueados`, 429 con `Retry-After`). Del otro lado, el Pin no insiste a ciegas: con 401 o 429 entra en pausa y espera 20 s, 40 s, 80 s... hasta 15 min (`pausa_hasta`), porque cinco intentos seguidos con una llave vieja lo dejarían bloqueado media hora y lejos de casa no se arreglaría solo.

|: 64 213 198
| Código | Quién lo da | Qué hace el Pin |
| 200 | Todo bien | Pone fallos, rechazos y pausas en cero |
| 401 | Token o llave del túnel equivocados, código de vincular malo | Pausa creciente. Con la PC cuenta un rechazo; en la nube marca el túnel como malo para pedirlo otra vez al volver a casa |
| 403 | Por el túnel: la nube del Pin está apagada en Ajustes, o pidió algo que no es `/pin/*`. En la PC: `/cel/*` desde fuera de Tailscale | En la nube guarda `nube = false` y cierra el túnel |
| 404 | Ruta o id que no existe (un firmware vencido, una imagen borrada) | Cuenta como fallo |
| 413 | Un cuerpo de más de 4 horas de audio | - |
| 429 | IP bloqueada por tokens malos | Pausa creciente |
| Sin respuesta | PC apagada, IP cambiada | Fallo; al tercero busca la PC o se va a la nube |

### Peticiones firmadas (desde el firmware 0.7.7)

Hasta la 0.7.6 cada petición del Pin llevaba el token de la casa en claro (`X-Onix-Token`, HTTP en tu Wi-Fi): quien lo copiara podía mandarle órdenes de voz a Ónix, y alguien que se hiciera pasar por tu PC se lo quedaba. Desde la 0.7.7 el token ya no viaja. Del lado del Pin está en `include/firma_pc.h` y del lado de Ónix en `nucleo/pin_firma.py`.

- **Llave del Pin.** `HMAC-SHA256(token de la casa, "onix-pin:" + id del Pin)`. La calculan los dos lados y nunca viaja. Sirve solo para `/pin/*`: no abre `/cel/*` aunque alguien la sacara del Pin.

- **Cada petición firmada.** `autorizar()` manda `X-Onix-Pin`, `X-Onix-Ts` (hora unix), `X-Onix-Nonce` (8 bytes al azar) y `X-Onix-Firma`, que es el HMAC de método, ruta con su query, hora, nonce y el SHA-256 del cuerpo. La PC rechaza firmas malas, horas a más de 5 min (salvo el primer `/pin/estado`, cuando el Pin aún no sabe la hora) y nonces repetidos: una petición copiada no se puede reenviar.

- **Las respuestas también.** La PC contesta con `X-Onix-Firma-R`, el HMAC de «R», el nonce y el SHA-256 del cuerpo. El Pin la revisa en `/pin/estado`, que es de donde salen las órdenes (`respuesta_firmada()`), y en cuanto vio una buena (`pc_firma`) ya no acepta respuestas sin firma.

- **Audio e imágenes.** El reproductor no puede poner encabezados, así que la firma va en la dirección: `query_firmada()` arma `?t=s1.<pin>.<ts>.<nonce>.<firma>`, firmada como un GET de la ruta sin query.

- **Sin vuelta atrás.** Cuando la PC ve una firma buena deja la marca `~/.onix/pin_firma` y ya no acepta el token de la casa en `/pin/*` por tu Wi-Fi. Con una PC que todavía no firma, el Pin manda el token en claro solo 10 minutos (`legado_hasta`).

- **Por el túnel no cambia nada:** ahí ya va cifrado con WireGuard y con la llave del túnel de ese Pin (`usar_firma()` regresa falso con `en_nube` y `tunel_activo`).

## /pin/estado por dentro: long polling con versión

El Pin no recibe empujones: pregunta y Ónix le detiene la respuesta hasta que algo cambia. `PuentePin.estado` es un diccionario protegido por un `threading.Condition` (`self.cambio`) y un contador `self.v`. Cada `_poner(**cambios)` actualiza el diccionario, suma 1 a `v` y hace `notify_all()`.

1. El Pin pide `/pin/estado?v=N` con la última versión que vio.

2. Si `N == puente.v`, el hilo de esa petición se duerme en `cambio.wait()` hasta **20 s** (5 s si los ojos están en una cara con tope, para revisar que no se quede trabada).

3. En cuanto algo cambia (Ónix piensa, contesta, llega una carátula nueva, suena una alarma), despierta y contesta con todo el estado y la versión nueva. Si nada cambió en 20 s, contesta lo mismo.

4. El Pin espera hasta 25 s (`setTimeout(25000)`): 5 s de colchón sobre los 20 del servidor para que nunca se corte una respuesta que ya venía en camino.

5. Aplica todo y vuelve a preguntar de inmediato con la versión nueva. En reposo son 3 peticiones por minuto; cuando algo pasa, la latencia es la de la red, no la de un intervalo.

Se escogió long polling y no WebSocket ni MQTT porque es HTTP normal: pasa por el mismo puerto, el mismo token y la misma revisión del túnel que todo lo demás, el `ThreadingHTTPServer` ya lo atiende con un hilo por petición, y si la conexión se cae no hay sesión que reconstruir.

|: 121 354
| Campo | Qué trae |
| `v` | La versión del estado |
| `ojos`, `texto` | La cara (reposo, escuchando, pensando, hablando, feliz, triste, alerta, dormido) y una línea de texto |
| `audio` | Ruta de un MP3 que el Pin tiene que tocar (`/pin/audio/ID.mp3` o una nota del Walkie) |
| `pantalla` | `{id, tipo, titulo, texto, items, valor, etiqueta, paginas: [URLs JPEG], imagen?, segundos, cuenta?}`. `segundos` es lo que le queda: el Pin no sabe la hora de la PC |
| `tarjetas` | `[{id, url, dig}`] ya en orden, hasta 16. `dig` dice qué números pone el Pin encima: hora, cuenta o grab |
| `cuenta` | El timer que corre: `{id, total, quedan}` con dos decimales |
| `esfera` | `{volver, dormir, hora, noche, noche_desde, noche_hasta, noche_activa, clima: {t, i}, contesta}`. Si escogiste tu carátula en la app, además `arriba` y `abajo` (`{k, s?}`), `aro` (`{k, f?}`), `ojos` (0 a 4) y `color` (0 a 5). `volver` sale como `max(15, pin.volver)`, 20 s de fábrica |
| `alarmas` | Hasta 8: `{id, t (epoch), texto, fondo}`. El Pin las guarda en NVS y baja cada fondo una vez |
| `callar`, `buscar`, `conectar` | Ids de una sola vez: apagaste la alarma en otro lado (90 s), «¿dónde está mi Pin?» (60 s), prende tu red para conectar (se manda una vez) |
| `actualizar` | `{id, sha256, n, firma}`: hay firmware nuevo (se manda una vez, vale 120 s) |
| `grabar`, `grabando` | Orden de empezar o parar una grabación en el Pin (vale 10 min); segundos que lleva Ónix grabando |
| `nube`, `nube_ep`, `nube_srv` | Si el Pin puede usar el túnel; dónde está tu nube (IP:puerto) y los primeros 8 caracteres de su llave pública |
| `ahora`, `offset` | La hora de la PC en epoch y su diferencia con UTC, por si NTP no contesta |

## Cuando le hablas al Pin

1. El Pin manda el PCM a `POST /pin/voz`. `recibir_voz()` lo lee como `int16` little endian; menos de 0.4 s se tira.

2. Guarda las últimas 5 grabaciones como WAV en `audios_pin` (para revisar el micrófono) y mide el pico en dBFS (percentil 99) para el dashboard.

3. `_subir_volumen()` quita la parte fija y sube todo parejo hasta que el percentil 99.5 llegue a 12,000, con tope de ×10: el micrófono del prototipo llega bajito.

4. Si trae `X-Onix-Despertar: 1` va a `_voz_libre()` (manos libres, abajo). Si estabas oyendo una nota del Walkie, ese apretón solo la corta. Si escogiste a alguien en el Walkie hace menos de 60 s, se le manda a esa persona y no a Ónix.

5. Lo transcribe el mismo oído de la PC (`oido.transcribir()`, Whisper en tu tarjeta de video) o, en la nube, `transcribir_sin_oido()` (Groq). Una o dos letras sueltas se toman como ruido.

6. Entra a `a_la_orden(texto, "voz")` como cualquier orden y `ultimo_uso` marca que vino del Pin. Si tenías una carátula enfrente, se agrega a la plática «En la pantalla del Pin le estoy enseñando...».

7. Mientras el Pin está en uso (**90 s**, `en_uso()`), `_envolver()` desvía tres caminos: el estado «feliz» con el texto final de Jarvis y el `decir()` de la app se vuelven pantalla, y la voz se vuelve MP3 para el Pin (`_hablar()`: Edge TTS, la misma voz de la PC). En «poco» solo dice la primera frase; en silencio o de noche, solo se lee. Con `voz_en_pc` (prototipo sin bocina) habla la PC y el Pin mueve los ojos.

### Manos libres, del lado de Ónix

El Pin manda cualquier frase que suene a voz; Ónix decide en dos pasos.

1. **Filtro con Vosk** (`_quiza_nombre()`). Fuera de una plática abierta, antes de gastar Whisper, el PCM pasa por un `KaldiRecognizer` a 16 kHz con el modelo de Vosk que ya está cargado para el micrófono de la PC. Vosk no tiene la palabra «Ónix» y la aproxima, así que aquí se acepta el parecido (`_es_nombre()` no estricto). Si ni así aparece, la frase se tira sin transcribir. Ante cualquier error, o sin Vosk (la nube), o con `pin_filtro_vosk: false`, deja pasar. El motivo es costo: el Pin manda cualquier ruido con forma de voz y cada pasada de Whisper ocupaba la tarjeta de video para nada.

2. **Whisper y modo estricto.** `_voz_libre()` transcribe y busca el nombre tal cual: con el oído de la PC, `voz._es_nombre(estricto=True)` acepta los nombres que configuraste más `onix`, `onyx`, `onics` y `onis`; en la nube, una expresión regular con `onix`, `onyx`, `onics` y `oniks`. Solo cuenta si aparece **en las primeras 3 palabras** (a media frase es plática de otros) y si lo que sigue no parece inglés (un video de fondo).

Solo «Ónix» abre una ventana de 8 s para hablar sin repetir el nombre; después de una orden la ventana es de 10 s (`ventana_hasta`). Dentro de la ventana no se aplica el filtro de Vosk.

## Las pantallas se dibujan en la PC

- `pin_pantallas.py` (1,142 líneas en la rama `pin-joya`) dibuja con Pillow e IBM Plex Sans al triple de tamaño (`SS = 3`) y reduce: orillas suaves sin pedirle nada al ESP32. Cada renglón se mide contra el ancho del círculo a su altura. Las medidas van en «u»: 1 u = 1 px en la de 240; en la de 390 todo crece 1.625 veces.

- `_guardar_imagen()` guarda **JPEG baseline, calidad 90, sin submuestreo de color** (`subsampling=0`): el decodificador del Pin no lee JPEG progresivo y con 4:2:0 las letras de color se ensuciaban.

- Una pantalla larga sale en varias páginas (hasta 8) y la perilla las pasa. Una carátula puede traer hasta 4 imágenes seguidas («Lo último», hasta 2).

- `pin_oled.py` (290 líneas) hace la versión del prototipo con OLED: 116 × 56 pixeles a 1 bit, sin suavizado. Ya no usa Plex a 12 px (Plex no está hecha para pixeles y se veía chueca): carga las Helvetica de mapa de bits de X11 en formato .pil (`helvR08` a `helvR24`, de `marca/fuentes/pixel`), la misma familia que las fuentes u8g2 del firmware; si faltan, cae a Plex. Una sola retícula: barra de título en `helvB08` con «1/3» a la derecha y una raya en y = 13, y abajo 3 renglones de 13 px en `helvR10` o un número grande (prueba `helvR24`, `helvR18`, `helvB14`, `helvB12` hasta que quepa). Luego la agranda al doble con `Image.NEAREST` y la centra en 240 × 240, para que cuando el Pin la reduzca a la mitad cada pixel caiga exacto. `PuentePin._pintar()` escoge cuál según `X-Onix-Oled`.

- **El color ya solo cambia los ojos.** Antes `PP.acento(rgb)` pintaba títulos, anillos e íconos con el color de ojos de la app (`cara_color`). Con las carátulas de esfera `acento()` ya no cambia nada y `_poner_acento()` se conserva sin efecto: lo demás se queda en hueso y grises.


- **La isla de la PC reusa estas pantallas.** En app.py, `_IslaPantalla` se hace pasar por el Pin: `_pin_resultado(acc, r, _IslaPantalla(...))` arma los mismos datos (lista, música, dato, clima) y, en vez de un JPEG, manda `tipo="tarjeta"` a la isla, que la dibuja en HTML. Solo para las acciones de `_CON_TARJETA` (agenda, entregas, recordatorio, Spotify, correo, clima, dólar).

- Si cambia el tamaño de pantalla que reporta el Pin, `refrescar()` vuelve a dibujar todo lo que se ve.

- Lo que cambia cada segundo (la cuenta del timer, la hora, el tiempo de grabación) no viaja como imagen: lo dibuja el Pin encima con los números de Plex de `digitos.h`, así corre aunque se vaya el Wi-Fi.

## Las carátulas de Ónix, como la esfera de un reloj

Desde noviembre las carátulas que dibuja Ónix y lo que dibuja el Pin son la misma esfera: fondo negro (`NEGRO`, el negro del panel se pierde con el marco), letra hueso (`TINTA`, `#EDE8DF`), dos grises cálidos (`TENUE` y `LINEA`) y casi nada de color. `AMBAR` dice cuánto llevas, `ROJO` solo avisa (grabando, un error, ya casi al tope) y `VERDE` marca un estado que va bien. Las constantes son las mismas en `pin_pantallas.py` y en `main.cpp`.

- **Solo IBM Plex** (`_ARCHIVO`): Sans 400 y 600 para leer, Sans Condensed 600 para los números grandes (`display`) y Mono para el renglón de estado: «Grabando», la unidad, el cambio del día (`_estado()`).

- **La orilla.** `ORILLA_MARCAS = 120` marcas finas con margen de 7 u, largo de 6 u y ancho de 1.3 u (`ORILLA_MARGEN`, `ORILLA_LARGO`, `ORILLA_ANCHO`), las mismas medidas que usa `preparar_anillo()` en el firmware. Ónix pinta las de lo que no cambia cada segundo; las de un timer las prende el Pin encima.

- **Uso de Claude** (`progreso()`): una vuelta de marcas por dato, de afuera hacia adentro (la sesión, la semana y, si hay, el modelo), en ámbar hasta donde llevas y en rojo desde 90%. Cada vuelta de adentro va 11 u más adentro, una unidad más corta y con 24 marcas menos.

- **Clima** (`clima()`): el dibujo de línea arriba, la temperatura grande al centro y, por la orilla de abajo, un termómetro de 32 marcas que va de la mínima a la máxima del día, con la marca de ahorita más larga.

- **Hora** (`hora_fondo()` y `_marcas_reloj()`): Ónix deja los 12 puntos de las horas apagados; el Pin pone los números, prende en la orilla los minutos que lleva la hora y pone un punto donde iría la manecilla de las horas.

- **Sin color de acento.** `acento()` ya no cambia nada: el color que escoges solo cambia los ojos.

- **Nada encimado ni cortado** (27 de noviembre, rama `pin-joya`). En las listas (entregas, agenda, notificaciones, Walkie) el primero va al frente: grande, en Sans 600, con su detalle corto en Mono abajo, y los demás más chicos en renglones compactos. `lista()` revisa que cada renglón quepa completo (`entero()`) y lo que no cabe se va a la siguiente página, de a lo más 3 por página; si un solo renglón es muy largo, baja de tamaño en vez de cortarse. Los párrafos se parten en renglones parejos, sin una palabra sola al final (`_equilibrar()`, de 2 a 6 renglones, en `_ajustar_parrafo()`). En `tabla()` la letra se achica hasta que el nombre y el número ya no se tocan («Bitcoin1,712,300») y, si aun así no caben, se quita la columna del cambio. El clima usa el nombre corto de la ciudad si no cabe y lo de abajo ya no choca con la mínima y la máxima. En `musica()` la portada llena la carátula, con un velo que oscurece hacia abajo y el nombre y quién canta encima; sin portada, solo el texto. En un mensaje (`notificacion()`), quién te escribe va más grande.

[[esferas imagenes/onix | 5 | hora: Hora ; clima_noche: Clima ; uso_claude: Uso de Claude, dos vueltas ; uso_claude_tres: Uso de Claude, tres vueltas ; timer: Timer ; grabando: Grabación ; lista: Lista ; musica: Música ; tabla: Tabla ; texto: Lo que contesta Ónix]]

^ Renders de `nucleo/pin_pantallas.py` en un simulador de la pantalla de 240 × 240. Lista, Música, Tabla, Clima y Lo que contesta Ónix son del código del 27 de noviembre (rama `pin-joya`). Los números de la hora, del timer y de la grabación los pone el Pin encima.

## Las carátulas y su orden

`TARJETAS` en pin.py es la lista completa, en el orden sugerido: primero las del momento (`DEL_MOMENTO`: timer, grabación y música, que solo salen cuando aplican), luego hora, lo último, clima, agenda, entregas, notificaciones, walkie, uso de Claude y monedas, y al final correo, pendientes y acciones. `DEFECTO_TARJETAS` dice cuáles salen prendidas de fábrica: las del momento más hora, lo último, clima, agenda, entregas, notificaciones, walkie, claude y monedas. `orden_y_elegidas()` junta eso con lo que escogiste en la app (`pin.tarjetas`, `pin.orden`): una carátula nueva que nunca habías visto (`NUEVAS`: walkie y, desde la 5.34, lo último) sale prendida y en su lugar aunque ya tengas tu orden, y `conocidas` evita que regrese si la apagas.

`_tarjetero()` da una vuelta cada 3 s, solo mientras el Pin está cerca (habló en los últimos 75 s). Una respuesta nueva para «Lo último» la despierta al momento (5.36), y guardar carátulas en la app despierta al Pin, que antes se enteraba hasta su siguiente vuelta (5.32). Cada carátula se revisa a su ritmo (`CADA`: hora 30 s, lo último 60 s, música 20 s, notificaciones y pendientes 60 s, walkie 2 min, agenda, Claude, correo y acciones 5 min, clima y entregas 15 min, monedas 30 min). Los datos los da `Cerebro._tarjeta_pin()`. Solo se vuelve a dibujar si cambió su clave (tipo, datos, lado y OLED en JSON), y la URL lleva el SHA-1 de esa clave: el Pin baja solo las URLs que no tiene (`leer_tarjetas()` reusa las demás), así girar la perilla es instantáneo. Al darle clic, `app_de()` regresa la lista y `elegir()` hace lo del renglón. Después de las carátulas de Ónix vienen las cuatro carátulas propias del Pin.

### Tu carátula de los ojos

En la app (Pin › Tu carátula) se escoge qué rodea a los ojos. Se guarda en config como `cara_arriba`, `cara_abajo`, `cara_aro`, `cara_ojos` y `cara_color`, y `_cara()` lo agrega a `esfera` en cada estado. El Pin no sabe de agenda ni de Claude, así que lo que es texto le llega ya escrito.

|: 72 189 214
| Lugar | Opciones (`CARA_*` en pin.py) | Qué recibe el Pin |
| Arriba | hora, fecha, lo que sigue, nada | `{k: "hora"}` o `{k: "texto", s: "Sáb 25"}` |
| Abajo | clima, lo que sigue, fecha, uso de Claude, hora, nada | Igual; «hora» abajo se dibuja con `DIG_CHICO` |
| Aro | sin aro, uso de Claude (sesión), cuánto va del día | `{k: "claude", f: 0.37}` o `{k: "dia"}`: el Pin calcula la fracción del día con su hora local |
| Ojos / color | 5 formas, 6 colores (hueso de fábrica, menta, ámbar, cielo, rosa y lavanda) | Índices; el Pin los guarda en NVS como `srv_ojos` y `srv_color` |

`_texto_cara()` guarda cada texto 60 s (el Pin pregunta seguido). Sin nada escogido en la app, `_cara()` regresa vacío y el Pin hace lo de antes: la hora si la prendiste y el clima. **Quién gana:** lo que cambia en la app le gana a la Configuración del Pin, pero solo en el momento en que cambia: el Pin compara contra lo último que recibió (`cara_antes`, `srv_ojos`, `srv_color`) y solo entonces pisa `aj.hora`, `aj.clima`, `aj.ojos` o `aj.color`. Si después lo cambias en el Pin, se queda así. El aro de uso de Claude va en ámbar y sale en rojo con 90% o más; el del día, en gris claro, y si corre un timer el aro es el del timer. Al guardar carátulas desde la nube, `_compus_con_pin()` ahora se lo manda a todas las compus (la Mac y la PC), no solo a la primera.

## La carátula Walkie, del lado de Ónix

El Pin no sabe nada del Walkie: todo lo hace el puente. `_bucle_walkie()` hace long polling al conmutador de la nube (`bandeja?desde=T&espera=20`, tope de 40 s) y cada vez que llega una nota, `_carátula_walkie()` dice «Walkie (2)» con quién te mandó y cuánto dura. Al darle clic, `_lista_walkie()` enseña primero las que no has oído («Oír a Ana (12 s)»: clic, el puente pone su URL en `audio`, el Pin la toca con ojos de hablando y se marca oída) y luego «Hablarle a...». Al escogerlo, la pantalla dice «Mantén la perilla y habla» con ojos de alerta (no de escuchando: esa cara bloquea el menú) y lo siguiente que grabes en **60 s** (`_walkie_para`) se manda a esa persona (`walkie_mandar()`: el PCM se sube de volumen, se vuelve WAV con tope de 65 s y se manda a `mandar?para=`). Sin amigos, la carátula te manda a la app: Inicio › Walkie.

## Lo que solo vive en tu PC: en_la_pc()

Algunas cosas solo existen en tu PC: tus ajustes, tu firma, el firmware del Pin, tus carátulas. Cuando la app las pide a la nube, el puente de la nube no las inventa: `en_la_pc(metodo, ruta, datos)` se las pide a tu PC.

1. En la PC regresa `None` y la ruta se atiende ahí mismo.

2. En la nube, `_pc_por_tailscale()` le pregunta al servidor (`/api/pc`, con el token de la nube) si tu PC latió hace poco y cuál es su IP de Tailscale. Si esa IP no está en 100.64.0.0/10 no la usa: el token de la casa nunca sale fuera de Tailscale.

3. Prueba una conexión TCP a esa IP con 2 s de tope (si el firewall de Windows la tapa, la conexión se quedaría colgada y el iPhone se cansaría de esperar). Si no le llega pero la PC está preguntando por el túnel PC-nube (`tunel_pc`), usa ese relevo y se acuerda 5 min de que directo no se puede.

4. Si no hay IP ni relevo, contesta `{"pc": false, "error": "No le llego a tu compu. Revisa que esté prendida y con Tailscale."}`. La app lo enseña tal cual. Ese mensaje dice las dos causas reales: la PC apagada o Tailscale caído en ella.

5. Si sí le llega, `_a_la_pc()` manda la petición con el token de la casa y, para `/cel/*`, también la llave de la app (`Authorization: Bearer`), con 12 s de tope. Si la PC truena a la mitad: `{"pc": false, "error": "Tu PC no contestó (...)"}`.

Para lo del Pin (encontrarlo, conectarlo a otro Wi-Fi, actualizarlo), `_a_quien_tiene_el_pin()` prueba primero la compu que lo tiene cerca según su latido (`pin_cerca`), luego las demás. Así funciona igual con la Mac.

### La Mac como segunda compu

En la Mac `SEGUNDA_COMPU` sale en true (app.py) y `pin.segunda = True`. Atiende al Pin igual (contesta el UDP, da estado, transcribe), pero **no toca el túnel**: no arranca `_bucle_nube_pc()` y `vincular_pin()` no da de alta la llave del Pin en la nube. Así nunca hay dos compus peleándose el registro de WireGuard. La app la ve como «Tu otra compu» porque la nube la lista en `_compus()` con su propio latido.

### Cómo llega un Pin a la nube con tu PC apagada

Del lado de la nube no cambia nada para el Pin: es el mismo `pin.py` corriendo con `ONIX_NUBE`. `_tunel_en_la_nube()` abre un segundo oído en 10.77.0.1:8766 (si el puente principal escucha solo en 127.0.0.1) en cuanto existe la interfaz wg-pin, y lo reintenta cada minuto si todavía no. Todo lo que entra por ahí pasa por `_ok_tunel()` en vez de `_ok_token()`: solo `/pin/*` (revisado con una expresión regular, sin `..` ni `//`), solo con la nube del Pin prendida en Ajustes y solo con la llave del túnel de **ese** Pin desde **su** IP. `cerca()` en la nube solo cuenta lo que llegó por el túnel.

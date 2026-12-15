# El firmware del Pin

Es un proyecto de PlatformIO: Arduino sobre ESP-IDF para ESP32-S3, versión **0.9.10** (`VERSION_PIN`). La plataforma está fija en pioarduino 53.03.13, que trae el núcleo de Arduino **3.1.3** (con la versión «stable» ya no compila Arduino_GFX). Un mismo código compila para cinco entornos; cambian los pines, la pantalla, el micrófono y la tabla de particiones.

|: 76 107 110 99 83
| Entorno | Placa | Pantalla | Micrófono | Flash / particiones |
| onix-proto | Protoboard: ESP32-S3 N16R8, perilla KY-040 | OLED 1.3" SH1106 128 × 64 por I2C | MAX4466 analógico en GPIO 1 (ADC) | 16 MB, default_16MB.csv |
| onix-proto-nuevo | El mismo, con las piezas nuevas | Redonda GC9A01 240 × 240 (PROTO_REDONDA) | INMP441 por I2S (PROTO_INMP441) | 16 MB |
| onix-fase1 | DevKitC-1 N8R8 con módulos | Redonda GC9A01 240 × 240 | INMP441 por I2S | 8 MB, default_8MB.csv |
| onix-zero | El Pin armado a mano: Waveshare ESP32-S3-Zero (ESP32-S3FH4R2), encoder EC11, batería con TP4056, sin bocina | Redonda GC9A01 240 × 240 | INMP441 por I2S | 4 MB, particiones_zero.csv (una sola app: se actualiza por cable) |
| onix-m69 | La placa M6.9 del Pin final | AMOLED redonda 390 × 390 (AUO, driver W022) | 4 IM73D122 en PDM | 8 MB |

Todos llevan `-DBOARD_HAS_PSRAM`. La memoria va en `qio_opi`, menos en la Zero, que usa `qio_qspi` porque su flash y sus 2 MB de PSRAM son de 4 líneas. El túnel entra con `TUNEL_NUBE=1`, `CONFIG_WIREGUARD_MAX_PEERS=1` y `CONFIG_WIREGUARD_MAX_SRC_IPS=2` (un solo peer, tu nube). El prototipo saca el Serial por el UART (CH343) y no por USB-CDC (`ARDUINO_USB_CDC_ON_BOOT=0`) porque por ahí se sube y se ve el monitor. La Zero solo tiene el USB del chip, así que su Serial sí va por USB-CDC.

|: 97 65 313
| Librería | Versión | Para qué |
| Arduino_GFX | 1.6.0 | El lienzo en memoria y los drivers GC9A01, ST7789 y el W022 propio |
| ESP32-audioI2S | 3.1.0 | Bajar y decodificar MP3 por HTTP y WAV de LittleFS, salida I2S a la bocina |
| ArduinoJson | 7.4.2 | Leer el estado y armar los eventos |
| JPEGDEC | 1.8.4 | Decodificar las pantallas de Ónix a RGB565 |
| U8g2 | 2.35.30 | Letras de respaldo y la OLED |
| libsodium | 1.10021.9 | Curve25519 para las llaves del Pin (va antes que WireGuard, que la pide) |
| esp_wireguard | 0.4.8 | El túnel (Noise_IKpsk2_25519_ChaChaPoly_BLAKE2s) como interfaz de lwIP |

## Los archivos

|: 121 66 288
| Archivo | Líneas | Qué tiene |
| src/main.cpp | 3,815 | Todo el Pin: pantalla, ojos, micrófono, perilla, red, carátulas, menús, despertador, grabación larga, OTA y el cambio PC-nube |
| include/tunel.h | 294 | WireGuard: llaves X25519 del Pin en NVS «onix_wg», validación de lo que llega, subir y bajar el túnel |
| include/conectar.h | 662 | Encontrar la PC (UDP, puerta de enlace, barrido), el modo conectar: red propia, DNS, servidor web, CORS, el QR y las dos secuencias |
| include/portal.h | 151 | La página de «Conectar un Pin» en PROGMEM (sale de docs/pin-portal.html con herramientas/portal_h.py) |
| include/huella.h | 162 | SHA-256 propio, la huella corta, la contraseña de la red y «¿esta página es mi app?». Sin Arduino: se prueba en la PC |
| include/letras.h | 19,468 (generado) | IBM Plex Sans y Mono con orillas de 8 bits en ocho juegos, de `herramientas/letras_pin.py` |
| include/digitos.h | 2,578 (generado) | Los números 0-9 y «:» con alfa de 8 bits, en tres tamaños por pantalla (240 y 390), de `herramientas/digitos_pin.py` |
| include/firma.h | 45 | La firma Ed25519 del firmware que llega por Wi-Fi (`firma_valida()`) |
| include/firma_pc.h | 83 | Peticiones firmadas con HMAC entre el Pin y tu PC, y la revisión de lo que contesta |
| include/configuracion.h | 179 | La app de Configuración de la perilla |
| include/pines.h | 229 | Qué GPIO usa cada placa y sus interruptores |
| include/axp2101.h | 118 | El PMIC de la M6.9: rieles, carga, botón de encendido |
| include/panel_w022.h | 91 | El driver de la AMOLED AUO X120BLN02 |
| include/config_local.h | - | Wi-Fi, IP y token del prototipo de siempre. No se comparte; desde v0.5 el Pin se conecta desde la app |

## Qué cambió de 0.7.4 a 0.9.0

Del 25 de octubre al 20 de noviembre el firmware pasó por siete versiones. El protocolo con Ónix sigue en `X-Onix-Version: 6`; lo que cambió es cómo se autoriza cada petición, que ya hay batería, y toda la interfaz.

|: 16 84
| Versión | Qué cambió |
| 0.7.5 | Solo instala firmwares firmados: `include/firma.h` revisa con Ed25519 lo que firmó la PC que compila |
| 0.7.6 | No reinstala el firmware que ya trae. Configuración suma «Conectado a», que dice con qué compu habla |
| 0.7.7 | Firma sus peticiones y revisa las respuestas de tu PC (`include/firma_pc.h`). Mide la batería (`medir_bateria()`) |
| 0.7.8 | La pila con más margen, ojos cansados con poca batería, pila crítica y pantalla de carga |
| 0.7.9 y 0.8.0 | La perilla entra y recorre las listas de entregas, agenda y pendientes (`carat_con_lista()`); al leer una tarea regresas a la lista |
| 0.9.0 | La interfaz como la esfera de un reloj, sin juegos (se borró `include/juegos.h`), y el entorno `onix-zero` para el Pin armado a mano |

## Qué cambió de 0.9.0 a 0.9.10

Del 21 al 27 de noviembre, con el Pin armado a mano ya en la mano, salieron diez versiones. El protocolo sigue en `X-Onix-Version: 6`. Casi todo es de probar la placa de verdad y de conectarla a cualquier Wi-Fi.

|: 16 84
| Versión | Qué cambió |
| 0.9.1 | El micrófono INMP441 con el mismo pasa-altas de cuarto orden a 250 Hz que ya llevaba el analógico, y ganancia x4 en vez de x8. En la primera prueba le llegaba casi puro grave (el bajo de la música del cuarto, el aliento de cerca), saturaba hasta 32% del audio y el Pin creía que siempre había voz |
| 0.9.2 | La perilla del Pin chico: en la Zero las patas del giro van cruzadas en `pines.h` (sin resoldar), el EC11 es de medio paso (2 cambios por clic) y ya lo sabe al primer descanso, y girar siempre pasa a la siguiente carátula: una lista (tareas, agenda, pendientes, entregas) se abre con un clic |
| 0.9.3 | Fuera los puntitos de la orilla derecha al girar la perilla |
| 0.9.4 | Timer, Alarma y Configuración centradas en la pantalla |
| 0.9.5 | La grabación ya no se para sola a los 40 o 60 s. En la Zero la memoria para grabar es de 896 KB y cada pedazo de 5 s pesa 160 KB; solo los subía la tarea de red, que entre uno y otro espera a Ónix hasta 20 s. Ahora la tarea rápida sube cada pedazo en cuanto se guarda y, si de veras se llena (sin red), avisa «Memoria llena: guardé lo grabado» |
| 0.9.6 | Redes con usuario y contraseña (WPA2-Enterprise con PEAP), como la de la escuela: la página del Pin y `/nube` aceptan `cuenta`, que se guarda con la red (`wifi_entrar()`). No revisa el certificado del servidor |
| 0.9.7 | El color de ojos que escoges en la app ya es el que sale (la app numera Lavanda 0 a Blanco 5 y el firmware los tenía al revés) y la huella se quita de la pantalla en cuanto dices «Sí, dice lo mismo» |
| 0.9.8 | En una red llamada como el hotspot de respaldo ya no da por hecho que Ónix está en la puerta de enlace: `host_onix()` siempre regresa la dirección que encontró. El hotspot de la laptop sigue funcionando porque la búsqueda le pregunta a la puerta de enlace si de verdad es Ónix |
| 0.9.9 | El QR para entrar a la red del Pin, el código opcional si el Pin ya es tuyo y hasta 5 redes guardadas (`MAX_REDES`, antes 3) |
| 0.9.10 | El iPhone ya puede entrar a la red del Pin («No se puede conectar a la red»). Está abajo, en «Conectar desde la app» |

## Tareas y núcleos

El ESP32-S3 tiene dos núcleos. El Wi-Fi y lwIP de ESP-IDF viven en el núcleo 0, y `loop()` de Arduino corre en el núcleo 1. Ónix reparte así: **el núcleo 1 solo dibuja y lee botones**, todo lo que espera la red va al 0. Si una petición tarda 25 s, la pantalla sigue a 30 cuadros por segundo.

|: 92 41 52 45 245
| Tarea | Núcleo | Prioridad | Pila | Qué hace |
| loop() | 1 | 1 (Arduino) | - | Perilla, botón, decidir qué se ve, dibujar, `audio.loop()` (el decodificador MP3) y, con micrófono I2S o PDM, `leer_mic()` |
| tarea_mic | 0 | 3 | 4 KB | Solo con el MAX4466: lee el ADC por DMA, filtra y reparte. Es la más alta para no perder muestras |
| tarea_escribir | 0 | 2 | 6 KB | Escribe a LittleFS o eMMC los pedazos llenos de una grabación larga |
| tarea_red | 0 | 1 | 12 KB | Long polling de /pin/estado, cambio PC-nube, túnel, subir trozos, OTA. La pila grande es por el JSON del estado y WireGuard |
| tarea_volumen_pc | 0 | 1 | 6 KB | Lo rápido: eventos en cola, listas de apps, clics, mandar tu voz y el manos libres, volumen de la PC |
| tarea_conectar | 0 | 1 | 8 KB | Solo en modo conectar: DNS y servidor web de la red Onix-XXXX |
| intento / nube_intento | 0 | 1 | 8 / 10 KB | Un intento de vincular con la PC o por el túnel, aparte para que la página siga contestando |

La voz va por `tarea_volumen_pc` y no por `tarea_red` porque esa se queda hasta 20 s esperando el estado: antes tu pregunta esperaba a que acabara. `loop()` la despierta con `xTaskNotifyGive()` en cuanto hay algo que mandar, y ella duerme en `ulTaskNotifyTake()` con 1 s de tope. Lo compartido se protege con dos mutex: `candado` (ojos, pantalla, carátulas, eventos) y `tunel_mtx` (la configuración del túnel y la llave pública). Los pedazos de una grabación pasan por la cola `cola_trozos` (2 lugares de `Trozo`: puntero, largo, número e id).

|: 187 180 108
| Búfer | Tamaño | Dónde |
| `buf_voz`: tu voz al hablarle | 30 s × 16,000 × 2 = 960,000 bytes (15 s en la Zero, `VOZ_MAX_SEG`) | PSRAM |
| `buf_libre`: una frase de manos libres | 6 s = 192,000 bytes | PSRAM |
| `vad_previo`: el medio segundo de antes | 8,000 muestras = 16,000 bytes | RAM interna |
| `trozos[0`], `trozos[1`]: grabación larga | 10 s cada uno = 320,000 bytes (5 s en la Zero, `TROZO_SEG`) | PSRAM |
| `img_fb`: la imagen decodificada | 240 × 240 × 2 = 115,200 bytes (390: 304,200) | PSRAM |
| Cada JPEG bajado (páginas y carátulas) | Hasta 400,000 bytes | PSRAM |
| El canal I2S de micrófono y bocina | Lo que pide el driver | RAM interna, a la fuerza |

Lo del I2S tiene truco: en el S3 la PSRAM queda antes que la RAM interna en la lista de memoria y el driver I2S crea su canal ahí, pero el DMA exige RAM interna («user context not in internal RAM») y el Pin se reiniciaba en bucle. `i2s_en_ram_interna()` aparta un instante toda la PSRAM libre (hasta 64 bloques), crea micrófono y bocina, y la suelta.

## Audio: captura

Todo sale igual hacia Ónix, sin importar la placa: **PCM con signo de 16 bits, 16 kHz, mono, little endian, sin encabezado WAV** (`TASA = 16000`). Es lo que come Whisper sin convertir y pesa 32 KB por segundo, que en Wi-Fi no es nada.

|: 92 146 130 107
| Placa | Cómo lee | DMA y colchón | De crudo a 16 bits |
| Prototipo (MAX4466) | ADC1 continuo (`adc_continuous`) en GPIO 1, atenuación 12 dB, formato TYPE2 | Búfer de 65,536 bytes (unos 16,000 resultados, ~1 s), cuadros de 1,024 bytes; lee con 50 ms de tope | 12 bits, se le quita el promedio lento (24.8 en punto fijo), pasa-altas y ×16 |
| INMP441 (Fase 1, proto nuevo y Zero) | I2S estándar Philips en I2S1, slot izquierdo (L/R a GND), MCLK ×256 | 8 descriptores × 512 cuadros = 4,096 muestras (~256 ms) | 24 bits alineados a la izquierda en 32. Desde la 0.9.1 pasa por el mismo pasa-altas de cuarto orden a 250 Hz que el MAX4466 y queda en 16 bits con ganancia x4 (antes x8, que saturaba con la voz de cerca) |
| M6.9 (4 × IM73D122) | I2S PDM RX en I2S0 (en el S3 el PDM solo va ahí), CLK GPIO 6, datos GPIO 7 | 8 × 512, igual | El periférico ya entrega 16 bits |

Con micrófono I2S, `leer_mic()` vacía el DMA desde `loop()` sin esperar (hasta 8 lecturas de 1 KB por vuelta). Con el analógico hay una tarea propia porque el ADC continuo sí bloquea.

**El filtro del MAX4466.** En protoboard la OLED jala corriente a pulsos unas 92 veces por segundo y eso entra al micrófono como zumbido de 92 y 184 Hz. `tarea_mic` pasa cada muestra por un pasa-altas Butterworth de 4.º orden a 250 Hz (dos biquads en cascada con coeficientes fijos para 16 kHz): el zumbido baja unos 35 dB y la voz queda. Además, mientras te escucha, la OLED baja su contraste al mínimo (`0x02`): menos brillo, menos zumbido.

**Nivel y ruido de fondo.** `medir()` promedia el valor absoluto cada 320 muestras (20 ms). El nivel se suaviza (factor 0.3, unos 100 ms) y el ruido de fondo es el **promedio** del cuarto (sube 0.02, baja 0.05 por cuadro), congelado mientras te graba. Antes era el mínimo y con la ganancia alta el ruido normal ya parecía voz.

### Manos libres en el Pin: el VAD

Con `MANOS_LIBRES` (prendido en el prototipo, Configuración › Manos libres), cada muestra pasa por `vad()` mientras no estás hablándole con el botón, no hay mute, no hay grabación larga y no estás dentro de una app:

1. Guarda siempre el último medio segundo en un anillo (`vad_previo`), para no cortar la «Ó» de Ónix.

2. Cada 20 ms calcula el nivel. Su ruido de fondo baja rápido (0.05) y sube muy despacio (0.004): un ruido parejo deja de dispararlo.

3. Empieza a juntar cuando el nivel pasa **4 veces el ruido de fondo y al menos 2,000** durante 4 cuadros seguidos (80 ms). Copia el medio segundo de antes al inicio de `buf_libre`.

4. Sigue mientras haya voz (2.5 veces el ruido y al menos 1,200). Corta con **0.7 s callado** o a los **6 s**.

5. Solo la manda si hubo al menos 0.4 s de voz después del arranque (ni un golpe ni un ruido sin fin). Anota qué carátula tenías enfrente.

6. Descansa 0.5 s, o 3 s si fue un ruido de 6 s, y `tarea_volumen_pc` la manda a `/pin/voz` con `X-Onix-Despertar: 1`. Ónix decide si empezaba con «Ónix».

### Hablarle con la perilla (prototipo)

Al apretar, el Pin ya graba (por si es para hablar), pero calladito: hasta los **550 ms** (`CLIC_MS`) no sabe si es clic o mantener, porque un clic normal del KY-040 dura 300 a 450 ms. Pasado eso pone ojos de escuchar. Ya escuchando, soltar no corta (el botón rebota): para con **1.2 s callado** (contado después de los primeros 2 s), con otro apretón o a los **15 s**. «Voz» es un nivel arriba de 1.7 veces el ruido de fondo, del ruido más 12 y del 40% de lo más fuerte que hablaste: con la tele prendida, comparar solo contra el ruido de antes hacía que nunca cortara. Un clic en los ojos también abre la escucha sin mantener nada. Si grabó más de medio segundo, la manda; si no, regresa a reposo. El búfer aguanta 30 s (`MAX_SEG`; 15 s en la Zero).

## Audio: lo que suena

- La voz de Ónix llega como ruta en `audio`. `loop()` arma la dirección con `query_firmada()` y llama `audio.connecttohost()`: ESP32-audioI2S baja el MP3 por HTTP, lo decodifica y lo saca por I2S al MAX98357A (I2S0, o I2S1 en la M6.9 porque el PDM ocupa el 0). La firma va en la URL porque esa librería no manda encabezados.

- Las notas del Walkie son el mismo camino con `/pin/walkie/audio/ID.mp3`. En cuanto el Pin baja un audio, el puente lo quita del estado para que no lo vuelva a tocar en cada vuelta.

- Mientras suena, la perilla es volumen (0 a `VOL_MAX`: 21 en la M6.9, 13 en la bocina chica del prototipo).

- Los bips de empezar y parar (0.2 s, 660 y 990 Hz) y el sonido de «¿dónde está mi Pin?» (1.4 s, sol-si-re) los genera el mismo Pin como WAV de 16 kHz en LittleFS la primera vez. En silencio y de noche no suenan bips.

- El despertador toca `/alarma.wav` de LittleFS en bucle: arranca en 6 y sube 1 cada 4 s hasta 19. Buscando el Pin arranca en 10 y sube cada 1.5 s. Se calla sola a los 10 min (buscar: 90 s).

- Sin bocina (`TIENE_BOCINA 0`: la Zero y el prototipo sin amplificador), el Pin ni intenta bajar el MP3.

## Grabación larga en trozos de 10 s

Es el modo Plaud: el Pin graba solo, aunque se vaya el Wi-Fi, y sube cuando puede.

1. Empieza con el botón de grabar, con mantener la corona 2.5 s en la M6.9 o con «graba la clase» (`grabar` en el estado). El id es el epoch actual (o `m` + 6 hex al azar si no hay hora).

2. Cada muestra va también a `trozo`. Al llenar 160,000 muestras (10 s), `guardar_trozo()` lo manda a la cola y sigue en el otro búfer: el micrófono nunca espera a la memoria.

3. `tarea_escribir` lo guarda como `/grab/<id>_<n>.pcm.tmp` y lo renombra al terminar: un apagón nunca deja un pedazo a medias. Si ya no cabe otro pedazo (lo que pesa uno más 48 KB; desde la 0.9.5, antes el margen era de dos), marca `sin_espacio`, la grabación se cierra y el Pin avisa «Memoria llena: guardé lo grabado».

4. Al parar escribe `/grab/<id>.fin` con el total de pedazos y el nombre.

5. `subir_grabaciones()` sube **un archivo por vuelta**. Desde la 0.9.5 la corre sobre todo `tarea_volumen_pc`, la tarea rápida de la voz, en cuanto se guarda un pedazo; antes solo la corría `tarea_red`, que entre vuelta y vuelta espera a Ónix hasta 20 s, y en la Zero la memoria se llenaba a los 40 o 60 s. Sube el .pcm más viejo a `/pin/grabacion/trozo` (streaming desde el archivo), y solo con 200 lo borra. Cuando ya no quedan pedazos, manda `/pin/grabacion/fin`.

6. `recibir_trozo()` guarda cada pedazo en `~/.onix/pin/grab/<id>/NNNNN.pcm` (el id se revisa con una expresión regular). `terminar_grabacion()` los junta en orden en un WAV de 16 kHz, avisa en el log si faltan pedazos, agrega las marcas que hiciste y lo pasa a la grabadora: Whisper, resumen y Word.

Los pedazos van a LittleFS en la flash (en el prototipo cabe poco) o a la eMMC de 16 GB en la M6.9 (`SD_MMC` de 4 bits, se formatea sola la primera vez).

## El túnel a la nube (tunel.h): WireGuard

Cuando tu PC no contesta, el Pin habla con tu nube por un túnel WireGuard. Es la única forma: antes había un respaldo por HTTPS directo, pero el núcleo de Arduino y la librería de audio **no revisaban el certificado**, así que el token de la casa le llegaba a quien contestara en esa dirección. Meter las raíces de confianza y revisarlas en cada petición (incluido el reproductor de MP3) no era posible con esas librerías. WireGuard resuelve las dos puntas con llaves fijas: el Pin sabe la llave pública de tu nube y tu nube sabe la del Pin. No hay certificados, ni autoridad, ni nombre de dominio que suplantar.

|: 97 378
| Pieza | Cómo es |
| Llaves del Pin | X25519 (Curve25519). `tunel_llaves()`: 32 bytes de `esp_fill_random()` con el radio prendido (así el azar del hardware es bueno), «clamping» igual que `wg genkey`, la pública con `crypto_scalarmult_curve25519_base` de libsodium. Se hacen una vez y se quedan en NVS |
| Dónde viven | NVS «onix_wg»: `priv` y `pub` en base64 (44 caracteres). La privada **nunca sale**: no se manda ni se imprime, se borra de la RAM con `sodium_memzero` en cuanto la librería la tiene |
| Azar de libsodium | libsodium busca /dev/urandom, que el ESP32 no tiene: abortaba y el Pin se reiniciaba en bucle. `randombytes_set_implementation()` le da `esp_random()` |
| Endpoint | La IP pública de tu nube y UDP **51820**. Solo IPv4 numérica (sin DNS: `host_tunel_ok()` rechaza 0.x, 127.x, multicast y 10.77.x) |
| Direcciones | Red 10.77.0.0/24. La nube es 10.77.0.1; cada Pin recibe una de 10.77.0.2 a 10.77.0.254 |
| Rutas | La interfaz del Pin lleva máscara /24, y el único peer solo permite 10.77.0.1/32 (`esp_wireguard_add_allowed_ip`). El túnel **nunca es la ruta por defecto**: la hora, tu PC e internet siguen por el Wi-Fi |
| MTU | 1420 en la nube (`MTU = 1420` en instalar_wireguard.sh). En el Pin no se fija: queda el de la librería (`WIREGUARDIF_MTU`, 1420). 1420 = 1500 de Ethernet menos 80 de IPv6, UDP y WireGuard |
| Keepalive | **25 s** (`TUNEL_KEEPALIVE`): un paquete vacío cada 25 s para que el NAT del módem de donde estés no cierre el hueco UDP |
| Puerto local | Al azar (`listen_port = 0`): el Pin siempre inicia |
| Clave precompartida | Ninguna (`preshared_key = nullptr`) |

Lo único que entra a la interfaz WireGuard del Pin es lo que va a 10.77.0.1. Sale como UDP cifrado por el mismo Wi-Fi.

### El saludo (handshake)

1. `tunel_subir(espera_ms)` lee la privada de NVS, arma `wireguard_config_t` con la llave pública del servidor, la IP del Pin, el endpoint y el keepalive, y llama `esp_wireguard_init()` una vez y `esp_wireguard_connect()` (hasta 20 intentos de 100 ms si contesta `ESP_ERR_RETRY`). Todo con el candado de lwIP (`LOCK_TCPIP_CORE`): Arduino 3 revisa que nadie llame a lwIP a la mitad de otra cosa.

2. La librería manda el «handshake initiation» de Noise IK: el Pin ya conoce la llave estática del servidor, así que en un solo viaje de ida y vuelta los dos prueban quiénes son y sacan las llaves de sesión (ChaCha20-Poly1305, BLAKE2s).

3. La nube solo contesta si la llave pública del Pin está dada de alta como peer de wg-pin. A cualquier otra no le contesta nada: para un escáner, el puerto UDP 51820 parece cerrado.

4. El Pin espera hasta 8 s (5 s al reintentar) revisando cada 200 ms `esp_wireguard_peer_is_up()` y que la interfaz esté arriba.

5. Las llaves de sesión se renuevan solas cada 2 min (`REKEY_AFTER_TIME` = 120 s) y se tiran a los 3 min sin renovar.

### Cómo la nube sabe que es tu Pin

Hay dos candados encadenados. El primero es WireGuard: el ayudante de root `/usr/local/sbin/onix-wg-pin` escribe cada Pin como `[Peer] PublicKey = ... AllowedIPs = 10.77.0.X/32`, así un paquete con IP de origen 10.77.0.5 solo puede venir de quien tenga la privada de ese Pin. El segundo es HTTP: `Tunel.autorizar(ip, token)` busca el Pin por su IP del túnel y compara el SHA-256 de la llave del túnel (`token_sha` en `~/.onix/wg_pines.json`; la llave en sí no se guarda) con `hmac.compare_digest`. La llave de otro Pin, desde otra IP, no sirve.

El firewall de la nube (iptables en raw, mangle y filter, más ip6tables) deja entrar por wg-pin **solo TCP a 10.77.0.1:8766**, no reenvía nada desde ni hacia los Pines (ni a internet, ni a Tailscale, ni entre ellos), nadie de otra interfaz llega a 10.77.0.0/24 y no prende `ip_forward`. Si no puede guardar las reglas para los reinicios, el instalador se detiene.

### Qué protege y qué no

|: 236 239
| Protege | No protege |
| Lo que va entre el Pin y la nube: cifrado y autenticado de punta a punta | Lo que va entre el Pin y tu PC en tu Wi-Fi: es HTTP sin cifrar, con el token de la casa visible para alguien en tu misma red |
| Que alguien se haga pasar por tu nube: necesitaría su llave privada, que vive en /etc/wireguard y solo lee root | Un Pin robado: tiene su llave. Se quita con `instalar_wireguard.sh quitar Onix-XXXX` o QUITAR_PIN_NUBE.bat y su llave queda en «revocados» |
| Que un Pin entre a otra cosa de la nube: solo llega al puerto 8766 y solo a `/pin/*`, nunca a `/cel/*` ni a la app | La disponibilidad: si tu nube o su IP pública se caen, el Pin no tiene a dónde ir |
| Que otro Pin use tu llave del túnel: cada una solo sirve desde su IP | El MP3 por el túnel va con el token en la URL, pero dentro del túnel cifrado |

Por eso `_ok_token()` no deja que el token del Pin ordene nada por `/cel/*` si no viene de Tailscale o de la misma máquina: en un hotel alguien podría copiarlo del Wi-Fi, pero con él solo puede hacer lo que hace el Pin.

### Cuando cambia la nube

En cada estado la PC manda `nube_ep` (IP:puerto) y `nube_srv` (8 caracteres de la llave del servidor). Si no coinciden con lo guardado, el Pin marca el túnel como malo (`tunel_mal` en NVS) y se lo vuelve a pedir a tu PC con `POST /pin/nube`. La PC contesta según `EnLaPC.para_el_pin()`: `ok` con lo nuevo; `pendiente` o `reintenta` (la nube aún no lo tiene) y el Pin pregunta en 1, 2, 4... hasta 32 min sin olvidar nada; `quitado` (su llave está revocada) y solo entonces borra lo del túnel, conservando sus llaves; `sin_alta` si esa llave nunca se amarró con un código. Con el token de la casa no se puede meter otra llave: solo se contesta al par (nombre, llave) que se amarró al vincularse.

## Conectar desde la app (conectar.h, portal.h, huella.h)

El Pin entra a modo conectar si no tiene ningún Wi-Fi guardado, si mantienes la corona y el botón de grabar 3 s, si escoges Configuración › Conectar a otro Wi-Fi o si la app lo pide (`conectar` en el estado). `tarea_red` y `tarea_volumen_pc` se quedan quietas y `tarea_conectar` arma esto:

- Primero suelta tu Wi-Fi viejo (0.9.10): apaga el reintento automático del núcleo (`WiFi.setAutoReconnect(false)`), espera 800 ms a que la tarea de red se salga de `conectar_wifi()` (lo hace sola al ver `modo_conectar`) y se desconecta.

- Pasa a `WIFI_AP_STA` sin ahorro de energía (`WiFi.setSleep(false)`: con él la red del Pin perdía beacons), escanea las redes de 2.4 GHz (hasta 20, sin repetir, de la más fuerte a la más débil, marcando las que piden cuenta) y pone su red en el **canal de la más fuerte**, casi siempre la de tu casa: así el cel no se sale cuando el Pin brinca a ella. Si ese canal no está del 1 al 11, usa el 6: el 12 y el 13 no los usa un iPhone en México.

- Prende la red `Onix-XXXX` (los últimos 4 hex de la MAC del AP) con **WPA2 y una contraseña nueva cada vez**: 10 letras de `abcdefghjkmnpqrstuvwxyz` (sin i, l ni o, que se confunden), sacadas de 64 bytes del azar del radio usando solo los bytes menores a 230 para que las 23 letras salgan parejas (`clave_ap()`). Sale en la pantalla.

- **El QR** (0.9.9, `qr_red()` y `dibujar_qr()`): mientras espera, la pantalla enseña un QR con `WIFI:T:WPA;S:<red>;P:<contraseña>;;` y la contraseña abajo. La cámara del cel entra a la red sin escribir nada y el portal se abre solo. Lo arma el componente `qrcode` de ESP-IDF que ya trae el núcleo (`esp_qrcode_generate`); si no estuviera, el firmware compila igual, sin QR (`__has_include`).

- IP 192.168.4.1 /24, un DNS en el puerto 53 que contesta esa IP a cualquier nombre, y un `WebServer` en el 80. Las direcciones con que iOS, Android y Windows revisan si hay internet (`/hotspot-detect.html`, `/generate_204`, `/connecttest.txt`...) redirigen con 302 a la página: por eso el iPhone abre el portal cautivo solo.

- Sin conectar en 10 min (`CONECTAR_MAX_MS`) se reinicia como estaba. Un clic a la corona cancela; mantenerla 1.2 s sale y reinicia.

> **Por qué el iPhone decía «No se puede conectar a la red» (arreglado en la 0.9.10).** El Pin tiene una sola antena para su red y para tu Wi-Fi. Con el modo conectar prendido seguía buscando tu Wi-Fi viejo: `conectar_wifi()` de la tarea de red (hasta 20 s por red guardada) y el reintento automático del núcleo, que vuelve a empezar cada vez que no encuentra la red. Cada búsqueda movía la antena de canal y la red `Onix-XXXX` se movía con ella, así que el iPhone no alcanzaba a entrar. Pasaba sobre todo cuando el Pin no encontraba tu Wi-Fi, que es justo cuando lo quieres conectar. El reintento automático solo se prende mientras prueba la red que escogiste (`cx_entrar_wifi()`).

|: 130 345
| Ruta del Pin (192.168.4.1) | Qué hace |
| GET / | La página de `portal.h` (PROGMEM, unos 9 KB): escoges red, contraseña, el usuario si la red lo pide y el código |
| GET /hola | `{onix_pin: 1, id, version, nube, vinculado}`. `vinculado` dice si el Pin ya tiene su llave con tu PC: entonces la página no pide el código (0.9.9). A la app de tu nube (no a la página del Pin) también le da `wg_pub` y desde ahí la pantalla enseña la huella |
| GET /redes | Las redes del escaneo, en JSON, con `cuenta: true` en las de escuela u oficina. Desde la 0.9.10 solo reescanea si la lista está vacía o tiene más de 3 min: cada escaneo mueve la antena y el cel que está entrando se caía |
| POST /conectar | Con tu PC: `{ssid, clave, cuenta, codigo}`. El código es opcional si el Pin ya es tuyo (`sin_codigo`); un Pin nuevo siempre lo pide. Arranca `tarea_intento` |
| POST /nube | Con tu PC apagada: `{ssid, clave, cuenta, codigo, nube: {endpoint, server_pub, ip}}`. Contesta su `wg_pub` otra vez |
| POST /cerrar_red | La app ya tiene todo: el Pin apaga su red en 2.5 s y tu cel regresa a su Wi-Fi |
| GET /estado | `{estado, detalle}`: esperando, probando, buscando, vinculando, esperando_nube, listo, wifi_mal, sin_pc, codigo_mal, sin_nube |

**CORS.** La app del cel se abre por http en tu Tailscale y le habla al Pin desde el navegador, así que el Pin manda `Access-Control-Allow-Origin` solo a dos orígenes: su propia página (`http://192.168.4.1`) o una que sea `http://` + una IP de 100.64.0.0/10 o un nombre corto sin puntos (MagicDNS), con o sin puerto (`origen_de_tu_nube()`). Nada de https, dominios, usuarios ni IPv6. Contesta el preflight con `Access-Control-Allow-Private-Network: true` (Chrome lo pide para hablar con una IP privada) y, en cuanto una página le manda tu Wi-Fi, solo esa misma página puede seguir. Una página https no podría hablarle al Pin, que es http.

**La huella** (`huella_corta()`): los primeros 8 bytes del SHA-256 de los 32 bytes de la llave pública, en hex de 4 en 4, «A1B2 C3D4 E5F6 0718». Es el mismo cálculo en el firmware (SHA-256 propio en huella.h, para probarlo en la PC), en Python (`pin_nube.huella_corta()`) y en la app (`huella.js`). 64 bits alcanzan para que tú compares a ojo: nadie puede fabricar a propósito otra llave con la misma huella.

### Con tu PC prendida

1. App › Pin › Conectar un Pin. La PC genera un código de 6 números con `secrets.randbelow(10**6)`. Dura 15 min, sirve una vez y muere con 5 intentos malos. Pedir otro cancela el anterior.

2. Pones el Pin en modo conectar. Con la cámara del cel escaneas el QR de su pantalla (o entras a `Onix-XXXX` con la contraseña que sale abajo); iOS abre la página.

3. Escoges tu Wi-Fi, pones su contraseña (y tu usuario si es de escuela u oficina) y el código, y tocas Conectar (`POST /conectar`). Si el Pin ya es tuyo y nomás cambias de Wi-Fi, el código es opcional: el Pin entra, guarda la red, busca tu PC y guarda su dirección (`guardar_pc()`) y dice «Wi-Fi guardado»; si esa compu perdió la llave del Pin, con el código se vuelve a dar de alta. Desde ahí la pantalla enseña la huella del Pin.

4. `tarea_intento`: entra a tu Wi-Fi (15 s de tope) con su red todavía prendida, busca la PC (`descubrir_pc()`) y le manda `POST /pin/vincular` con `{codigo, id, modelo, version, wg_pub}` (solo la pública).

5. La PC solo acepta esto desde tu Wi-Fi (`_de_la_red()`) y revisa el código en tiempo constante; cada código malo cuesta 1 s. Si es bueno contesta el token del puente (si no había, lo crea con `secrets.token_urlsafe(24)`), el puerto, tu nombre y `nube_pendiente`: amarra el par (nombre, llave) en `~/.onix/pin/nube.json` y lo da de alta en tu nube en segundo plano (`POST /api/pin/wg` por Tailscale), sin hacer esperar al Pin.

6. El Pin guarda la red (hasta 5, la buena al frente), la IP, el puerto y el token en NVS. Apaga su red para que tu cel regrese a su Wi-Fi y deja la huella en pantalla 3 min o hasta un clic.

7. La app pregunta cada 2.5 s `/app/pin/vinculo`. Cuando dice «listo», enseña la huella de la llave que le llegó a tu PC. Si no es la de la pantalla, `/app/pin/rechazar`: tu PC suelta esa llave y la revoca en tu nube para siempre (alguien de tu Wi-Fi se hizo pasar por tu PC).

8. El Pin se reinicia ya conectado y más tarde recoge lo de su túnel con `POST /pin/nube`.

### Con tu PC apagada (la app de mensajera)

1. La app pide el código a tu nube (`/app/pin/codigo` con `modo: nube`, o sin modo si tu PC no contesta). `Tunel.nueva_sesion()` da el código, aparta una IP libre y regresa lo público: `{endpoint, server_pub, ip}`. La app lo guarda por si iOS la recarga.

2. En el cel entras a `Onix-XXXX` y regresas a la app sin cerrarla. Cada 2.5 s la app prueba `GET http://192.168.4.1/hola`: cuando contesta, guarda la `wg_pub` y el `id` del Pin y te enseña su huella.

3. Comparas con la pantalla del Pin. Si no coincide, esa red era falsa y la app no le pasa nada, ni tu Wi-Fi.

4. Ya confirmada, la app manda `POST /nube` con tu Wi-Fi, el código y lo público del túnel. El Pin revisa todo (`tunel_de_json()`: base64 de 32 bytes, IP de 10.77.0.2 a .254, endpoint numérico) y contesta su llave otra vez; si no es la misma, la app se detiene.

5. `tarea_nube_intento`: el Pin entra a tu Wi-Fi y pasa a «esperando_nube». La app ve eso en `/estado` y manda `/cerrar_red`: el Pin apaga su red (o sola a los 90 s) y tu cel regresa a internet.

6. La app manda `/app/pin/registrar` con `{codigo, wg_pub, id}`. La nube revisa el código y da de alta la llave como peer con la IP apartada, **pendiente y sin llave del túnel**.

7. Mientras, el Pin intenta subir el túnel cada 6 s. En cuanto la nube tiene su llave, el saludo pasa y manda `POST /pin/vincular` por el túnel a 10.77.0.1. `vincular_sesion()` revisa que venga de la IP apartada, con el mismo id y la misma llave, y el código. Le da **solo su llave del túnel** (`secrets.token_urlsafe(32)`, se guarda su SHA-256), nunca el token de la casa. El código muere.

8. El Pin guarda todo en «onix_wg» y se reinicia. Ese Pin solo habla con tu nube hasta que lo conectes una vez con tu PC prendida. Sin éxito en 12 min, regresa a lo que tenía antes (`tunel_cargar()`).

## Actualizar el firmware por Wi-Fi

La compu que tiene al Pin compila y sirve; el Pin baja, verifica y escribe en la otra mitad de la flash. En la nube no hay firmware: se lo pide a la compu que tiene al Pin.

1. Cada 20 s, `_bucle_auto_fw()` revisa si el código del Pin (`src/`, `include/`, platformio.ini) es más nuevo que su `.pio/build/<placa>/firmware.bin`. Si sí, corre `pio run -e <placa>` (tope de 20 min) una vez por cambio: si no compila, no se cicla. La placa sale de `X-Onix-Placa`.

2. Hay nueva si el .bin es más de 120 s más nuevo que `X-Onix-Compilado`. Con `pin.actualizar_solo` (prendido de fábrica) se manda sola cuando el Pin lleva **1 minuto sin usarse** y no está grabando; el mismo .bin, una sola vez. También desde la app: Pin › Actualizar.

3. `actualizar_pin()` revisa que el .bin pese más de 100 KB y empiece con **0xE9** (el byte mágico de una imagen del ESP32), lo guarda en memoria con un id al azar y pone lo firma con la llave Ed25519 de esa compu (`~/.onix/firma_pin.key`; su pública va dentro del firmware, en `include/llave_firma.h`) y pone `actualizar: {id, sha256, n, firma}` en el estado.

4. El Pin lo ve. Si ese SHA-256 es el de la partición que ya corre, no lo instala otra vez; si el pedido no trae firma, tampoco («Sin firma. Sigue el de antes»). Si pasa las dos, pasa a la pantalla «Actualizando» (la orilla con el porcentaje y «No lo apagues») y baja `/pin/firmware.bin?id=...` (vale 10 min). Solo sigue si el tamaño es exactamente `n` y `Update.begin(n)` acepta.

5. Lee en bloques de 4 KB, va calculando SHA-256 con mbedTLS y escribiendo con `Update.write()`. Si pasan 15 s sin datos, se rinde.

6. Al final compara el SHA-256 con el que dijo la PC y revisa la firma sobre el tamaño y ese SHA-256 (`firma_valida()`). Solo si las dos pasan, `Update.end(true)` marca la partición nueva para el siguiente arranque y el Pin se reinicia en 1.5 s. Si no, `Update.abort()`: «No se pudo. Sigue el de antes».

|: 113 180 182
| Partición | 8 MB (Fase 1, M6.9) | 16 MB (prototipo) |
| nvs | 0x9000, 20 KB | 0x9000, 20 KB |
| otadata | 0xE000, 8 KB (cuál app arranca) | igual |
| app0 (ota_0) | 0x10000, 3.2 MB | 0x10000, 6.25 MB |
| app1 (ota_1) | 0x340000, 3.2 MB | 0x650000, 6.25 MB |
| spiffs (LittleFS) | 0x670000, 1.5 MB | 0xC90000, 3.4 MB |
| coredump | 64 KB al final | 64 KB al final |

La Zero trae 4 MB y el firmware no cabe dos veces: `particiones_zero.csv` deja nvs de 20 KB, otadata de 8 KB, una sola app de 3 MB en 0x10000, spiffs de 896 KB para las grabaciones y coredump de 64 KB. El firmware 0.9.10 ocupa 2.23 MB (2,339,488 bytes) de esos 3 MB. Por eso esa placa se actualiza por cable, con `SUBIR_AL_PIN.command`, que reconoce cuál Pin es por el tamaño de su flash (4 MB: `onix-zero`; 16 MB: `onix-proto-nuevo`). Con `bash SUBIR_AL_PIN.command limpio` borra antes lo guardado en el Pin (el Wi-Fi viejo y lo escogido en Configuración).

**Rollback.** Con dos particiones de app, el firmware viejo sigue completo mientras el nuevo se escribe en la otra: un corte de luz a la mitad no rompe nada. El núcleo 3.1.3 trae `CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE`, pero `initArduino()` marca la app como buena en cuanto arranca (`verifyOta()` siempre dice que sí y el firmware no lo cambia). O sea: si la imagen nueva ni siquiera arranca, el bootloader regresa a la anterior; si arranca y truena después, se queda con la nueva y hay que subir otra por cable. El SHA-256 es lo que evita instalar un .bin cortado.

## La interfaz: la esfera de un reloj

En la 0.9.0 todo lo que dibuja el Pin se rehízo con una sola idea: es la esfera de un reloj. Fondo negro, letra hueso, dos grises cálidos y un solo color que señala algo. Es la paleta de noche de la app (Vitrina), y las constantes están juntas en `main.cpp`:

|: 18 22 60
| Constante | Color | Para qué |
| `NEGRO` | 0 (el negro del panel) | El fondo: se pierde con el marco, sin orilla |
| `TINTA` | `#EDE8DF`, hueso | Lo que se lee, los números y los ojos de fábrica |
| `TENUE` | `#A69E93` | Etiquetas, el renglón de estado, los vecinos del menú |
| `LINEA` | `#3A332E` | Las marcas apagadas de la orilla y las rayitas |
| `AMBAR` | `#D9A04A` | El único color: «te escucho», cuánto llevas de Claude, la barrita de un aviso, la pila abajo de 20% |
| `ROJO` | `#F2665E` | Solo avisa: grabando, uso de 90% o más, pila abajo de 10%, un error al actualizar |
| `GRIS` | `#5E5B56` | Dormido y mute |

### La orilla: 120 marcas

Lo que avanza ya no se dice con un anillo grueso sino con 120 marcas finas en la orilla (`ORILLA_MARCAS`), con margen de 7 u, largo de 6 u y ancho de 1.3 u, donde 1 u es 1 px en la pantalla de 240.

- `preparar_anillo()` corre una vez: recorre los pixeles de la pantalla y guarda en PSRAM, para cada pixel que cae en la banda, su posición, el número de marca que le toca y qué tanto lo cubre (`PixAnillo`). Así las marcas salen con orillas suaves sin calcular nada en cada cuadro.

- `dibujar_anillo(fraccion, color)` prende las marcas de la 0 a la que toca, desde arriba y con el reloj. Con 0.999 o más las prende todas.

- `orilla(fraccion, color, pista)` es lo de siempre: todas las marcas apagadas en `LINEA` y encima las que llevas.

|: 34 66
| Quién usa la orilla | Cómo |
| Escuchando | Toda la orilla en ámbar |
| Un timer | Lo que le queda, en hueso; los últimos 10 s parpadea |
| Tu carátula con aro | Uso de Claude en ámbar (rojo desde 90%) o cuánto va del día en gris claro |
| La carátula de la hora | Los minutos de esta hora y un punto donde iría la manecilla de las horas |
| Volumen, del Pin o de la PC | La fracción del volumen y el número abajo |
| Cargar | Los primeros 4.5 s después de conectar, cuánto lleva la pila |
| Mantener la corona, reiniciar | Cuánto falta de los 6 s para apagar (con una marca en los 2.5 s) o de los 5 s para reiniciar |
| Actualizar | El porcentaje bajado |
| La alarma que suena | Toda la orilla, latiendo |

En la OLED del prototipo la orilla no cabe en la franja que se ve: `dibujar_anillo()` pinta una barrita abajo.

### Las letras y los números

Solo IBM Plex, generado desde las TTF de la marca con dos scripts que escriben un `.h` con 8 bits de alfa por pixel:

- `herramientas/letras_pin.py` escribe `include/letras.h` con ocho juegos (`JUEGOS`): Plex Sans 400 y 600 de 12 y 15 px, Plex Sans 600 de 18 y 22 px, y Plex Mono 500 de 12 y 19 px. Trae ASCII, acentos, la ñ, «¿», «¡» y el signo de grados. Se genera para las dos pantallas: los tamaños son los de la de 240, y en la de 390 crecen en proporción.

- `herramientas/digitos_pin.py` escribe `include/digitos.h`: los números y «:» en tres tamaños por pantalla. `DIG_GRANDE` (56 u) y `DIG_MEDIO` (27 u) van en Plex Sans Condensed 600, y `DIG_CHICO` (13 u), que es renglón de estado, en Plex Mono. Cada juego guarda `abajo`, lo que bajan de la base las curvas del 0 o del 8, para centrar el número por lo que se ve.

- Plex Mono se usa solo para el renglón de estado (la pila, los avisos, «Marcado 12:34», el dato vivo de una carátula) y para lo que se copia letra por letra: la contraseña de la red del Pin y la huella.

- `letras_para()` cambia cada fuente de u8g2 que pide el código viejo por su juego de Plex; `linea()` solo cae a u8g2 si no hay equivalente.

### Nada se corta con puntos suspensivos

- `linea_suave()` centra un renglón en el ancho que tiene el círculo a esa altura (`cuerda_renglon()`). Si no cabe, baja al tamaño que sigue (`letra_menor()`); si ni así, `dibujar_desvanecido()` apaga el texto en los últimos 22 px hacia la orilla.

- `parrafo()` parte un texto largo en los renglones que haga falta (hasta 4), cada uno con el ancho del círculo a su altura, y regresa cuántos salieron para acomodar lo de abajo.

- Queda una excepción: sin letras suaves (la OLED), `linea()` sigue con u8g2 y ahí sí recorta con tres puntos.

### Los menús, sin pastilla

`dibujar_menu()` dibuja las listas de Ónix y Configuración. El elegido es el de en medio: se sabe por dónde está, por su tamaño (`LT_GRANDE_B`) y porque es lo más claro. Si es largo toma hasta tres renglones. Los vecinos van más chicos y se apagan hacia la orilla (`color_entre()` de `TENUE` a `LINEA`), la lista se desliza al girar y un arco de 44° en la orilla derecha dice en qué parte vas. En Configuración el valor va en un renglón chico abajo del nombre: `cf_fila()` regresa «nombre», salto de línea y «valor».

### Lo demás

- **Carátulas propias** (`dibujar_nativa()`): una palabra bien puesta y, si hay algo corriendo, su dato arriba en Plex Mono (lo que le queda al timer, la alarma que sigue, «2 puestos»). Sin dibujitos.

- **Avisos** (`dibujar_aviso()`): el renglón de estado abajo de los ojos, hasta dos renglones, sin cajita. La barrita de avance mide 72 px y va en ámbar.

- **El clima de los ojos** (`dibujar_icono_clima()`): sol, luna, nube, lluvia y gota de línea, en un color.

- **Los ojos:** cinco formas (`OJOS_NOMBRE`: clásicos, píldora, brillitos, robot, grandes) y seis colores (`COLOR_NOMBRE`: hueso de fábrica, menta, ámbar, cielo, rosa, lavanda). El color solo cambia los ojos (`color_ojos()`).

- **Textos sin primera persona:** «Tu Pin está aquí», «Sin acceso a tu Wi-Fi».

[[esferas imagenes/pin | 5 | ojos_hora_clima: Los ojos con hora y clima ; escuchando: Escuchando ; pensando: Pensando ; timer: Un timer corriendo ; aro_claude: Uso de Claude en la orilla ; cargando: Cargando ; pila_baja: Batería baja ; dormido: Dormido ; mute: Mute ; grabando: Grabando ; app_lista: Una lista ; config: Configuración ; aviso_largo: Un aviso ; volumen: Volumen ; ota: Actualizando]]

^ Renders del firmware 0.9.0 en un simulador de la pantalla redonda de 240 × 240.

## La pantalla

Todo se dibuja en un lienzo en memoria (`Arduino_Canvas`, RGB565) del tamaño de la pantalla y se manda completo con `flush()`: **30 cuadros por segundo** (cada 33 ms), 5 dormido. Sin lienzo, los ojos parpadeaban al borrarse y redibujarse directo en el panel.

- **Las pantallas de Ónix:** `bajar()` trae el JPEG a PSRAM (`h.getSize()` primero, nada sin Content-Length ni de más de 400 KB) y `JPEGDEC` lo decodifica a RGB565 little endian sobre `img_fb`, centrado. De una pantalla de varias páginas, la primera se pone en cuanto llega y las demás después.

- **Lo que el Pin dibuja encima** (`dibujar_encima()` y `dibujar_tarjeta()`): la hora y la cuenta con los dígitos de Plex, las marcas del timer, el punto rojo de grabación, el clima chiquito, los avisos y el volumen. Las marcas usan las mismas medidas que `pin_pantallas.py`, para que caigan exactas sobre las que dibujó la PC.

- **Letras suaves** (`letras.h`): `linea()` usa IBM Plex de 8 bits siempre que hay un juego equivalente a la fuente de u8g2 que le piden (arriba, «Las letras y los números»).

- **Redonda (GC9A01)**: SPI a 40 MHz; en el prototipo con cables de 20 cm, a 20 MHz porque la señal llegaba sucia. `LienzoCorrido` corre la imagen unos pixeles (Configuración › Centrar pantalla, NVS `aj_cx3`, `aj_cy3`, de fábrica 3 y 2) porque el vidrio no queda justo al centro de los pixeles; el corrimiento se hace en memoria y al panel siempre se le manda el cuadro completo desde (0,0), porque mandarlo recortado salía chueco en diagonal.

- **OLED (prototipo)**: `OledOut` reduce el lienzo de 240 a la mitad tomando la franja de en medio, prende un pixel si alguno de los de origen pasa de cierto brillo, lo voltea si va de cabeza y solo manda por I2C (200 kHz) si cambió algo. Cada 3 s pregunta si la OLED contesta; si no, reinicia el bus. Cada 10 s reenvía la imagen aunque no haya cambiado.

- **AMOLED (M6.9)**: `Panel_W022` por SPI de 4 hilos. Encendido en el orden de AUO: VDDIO 1.8 V (BLDO2) → VCI 3.3 V (ALDO4) → reset → `SLPOUT` → 120 ms → ELVDD/ELVSS (`AMOLED_EN`, GPIO 48) → `DISPON`. RGB565 (`COLMOD 0x55`), TE en V-blank, brillo por el comando DCS 0x51 y arranca en negro: primero se dibujan los ojos y luego se sube el brillo, sin destello. `INIT_PROVEEDOR` está vacío hasta que DisplayModule mande su código.

## La perilla y los botones

|: 80 213 182
| Gesto | Prototipo y Zero (KY-040 o EC11) | M6.9 (corona por el AXP2101) |
| Girar | Interrupción en CLK y DT con tabla de cuadratura de 16 estados. Se adapta solo a encoders de 4 o 2 cambios por clic: desde la 0.9.2 sabe que es de medio paso (como el EC11) al primer descanso y no pierde ese clic; antes tardaba tres. Un paso al revés a menos de 80 ms del anterior es rebote. Se revisa cada 30 ms | MT6701 por I2C (0x06), ángulo de 14 bits llevado a 4,096: un clic cada 15° (24 por vuelta). Fase 1: AS5600 (0x36), 12 bits |
| Soltar | Cuenta tras **120 ms** seguidos sin apretar: el botón rebota | Lo dice el AXP por IRQ (bordes de apretar y soltar) |
| Clic | Menos de **550 ms**: entrar, elegir o cerrar | Menos de **600 ms**: un toque escucha, otro manda |
| Mantener | Más de 550 ms: te escucha. Dentro de una app, 0.9 s sale | Soltar entre 2.5 y 6 s: grabar o parar la clase |
| Apagar | - | 6 s: apaga (`axp::apagar()`). 10 s: el AXP corta por hardware aunque el programa esté congelado |
| Reiniciar | Toque, toque (menos de 800 ms entre ellos) y mantener 5 s, solo desde los ojos | Toque, toque y mantener 5 s; la orilla se va llenando |
| Botón de grabar (GPIO 38; GPIO 3 en la Zero) | Toque de 30 a 700 ms: empieza o marca el momento. Grabando, mantener 2 s la para. Sin grabar, mantener no hace nada (para que no empiece sola en la bolsa) | - |
| Corona + grabar 3 s | Modo conectar | - |

Dormido, el primer giro o clic solo lo despierta. Dentro de una app, 30 s sin tocarla y se sale sola. Con Configuración › Invertir perilla se voltea el sentido.

## Energía (AXP2101, solo M6.9)

Lo primero que corre en `setup()` es `axp::iniciar()` por `Wire1` a 400 kHz (dirección 0x34), antes que nada, para dejar los rieles en un estado conocido. El AXP2101 genérico sale de fábrica con DCDC1 a 4, ALDO1, ALDO3, BLDO1 y CPUSLDO prendidos; la M6.9 solo usa algunos:

|: 113 139 223
| Registro / riel | Valor | Por qué |
| DCDC1 | 3.3 V, el único DCDC prendido | El sistema. A DCDC2 a 4 se les quita el UVP antes de apagarlos para que no tumben todo al arrancar |
| ALDO2 | 1.8 V | Micrófonos (pasa por el switch de mute) |
| ALDO3 | 3.3 V | La corona (MT6701) |
| ALDO4, BLDO2 | 3.3 V y 1.8 V, apagados hasta que el panel los pide | VCI y VDDIO de la AMOLED, en el orden de AUO |
| Límite de USB (0x16) | 500 mA | Lo que da cualquier puerto USB 2.0 |
| Carga (0x62, 0x64) | 300 mA, hasta 4.20 V | La celda es de alto voltaje (4.35 V) pero se queda en 4.20 hasta que Grepow lo confirme |
| NTC (0x50, 0x54, 0x55) | 10 kΩ del pack | Que no cargue fuera de temperatura |
| Botón (0x27) | Larga 2.5 s, apagar 10 s, prender 1 s | La larga es «grabar»; los 10 s son el apagado forzado |
| Interrupciones (0x41) | Corta, larga, apretar y soltar | Con los bordes el Pin mide él mismo cuánto lo mantienes |

`apagar_pin()` para la grabación (lo grabado se queda), apaga el amplificador, la pantalla y escribe el bit 0 del registro 0x10: todo se apaga y sigue cargando si está conectado. En la Fase 1, sin AXP, usa sueño profundo y despierta con el botón. En el prototipo y la Zero, además, manda el panel a dormir (`displayOff()`) y deja apagada su luz con el pin sostenido durante el sueño: antes el pin suelto la volvía a prender.

## La batería del prototipo y de la Zero

Sin AXP2101, la batería se mide con un divisor de dos resistencias iguales a un pin del ADC (`BAT_ADC_GPIO`, GPIO 1; `BAT_FACTOR` 2.0). Lo hace `medir_bateria()` desde la 0.7.7:

1. Cada 20 s toma 16 lecturas con `analogReadMilliVolts()` y las promedia. Si el resultado sale de 2.8 a 4.6 V o las lecturas bailan más de 250 mV, no hay batería que medir (`bat_pct = -1`) y Configuración dice «sin medidor».

2. Suaviza (70% de lo anterior, 30% de lo nuevo) y saca el porcentaje de una tabla de 11 puntos: 3.30 V es 0%, 3.70 V es 25%, 3.80 V es 50%, 4.00 V es 80% y 4.18 V es 100%.

3. El prototipo no tiene la señal del cargador, así que «cargando» sale de la tendencia: compara contra hace 2 minutos y lo prende si subió más de 25 mV (o más de 8 mV ya arriba de 4.17 V); lo apaga si bajó más de 15 mV.

4. Al bajar de 10% manda una vez el evento `bateria` y Ónix te avisa. El porcentaje viaja además en cada estado (`X-Onix-Bat`, `X-Onix-Carga`).

En la pantalla (`dibujar_pila()`), la pila no se queda siempre: sale 4 s al despertar, se queda fija abajo de 20% en ámbar y abajo de 10% parpadea en rojo. Con 20% o menos los ojos se ven cansados (el párpado no pasa de 0.62). Con 5% o menos, `pila_grande()` tapa los ojos 2 s de cada minuto con «Batería baja». Cargando no lleva dibujo: dice «Cargando 64%» en Plex Mono.

## Dormido, como always on display

Si los ojos están en reposo, no suena nada, no hay pantalla de Ónix, no estás en una carátula y no grabas, y pasó el tiempo de Configuración › Dormir (de fábrica 60 s; de noche, 15 s), el Pin se duerme: quedan dos rayitas grises y la hora, y el lienzo se dibuja a 5 cuadros por segundo. El brillo de la redonda y la AMOLED va así: despierto 0xC0 (de noche 0x60), dormido 0x40 (de noche 0x0C). La noche sale de la hora del propio Pin, así funciona con la PC apagada. Una carátula regresa a los ojos tras `volver` segundos sin tocarla. Ese valor lo manda Ónix como `max(15, pin.volver)` (20 s de fábrica; con menos de 15 s regresaba muy rápido), el firmware usa 8 s si nunca le llegó y Configuración › A los ojos (5, 10, 30, 60 o 300 s) le gana a los dos. Cuando suena un timer o alarma, la pantalla lo dice y un clic la apaga en la PC, en el cel y en el Pin.

## Lo que guarda el Pin (NVS)

Tres espacios de nombres en la partición nvs. Sobreviven a reinicios y a subir firmware nuevo por Wi-Fi (la OTA no toca nvs).

|: 64 213 198
| Espacio | Llaves | Qué es |
| onix_red | `n`, `s0..s4`, `p0..p4`, `u0..u4`, `host`, `puerto`, `token` | Hasta 5 redes Wi-Fi (la última que funcionó primero) con el usuario de las de escuela u oficina, la IP y puerto de tu PC y el token de la casa |
| onix_wg | `priv`, `pub`, `host`, `puerto`, `srv`, `ip`, `tok`, `on`, `onix`, `mal` | Las llaves del Pin, lo público de tu nube, su IP y llave del túnel, Configuración › Nube, lo que dijo Ónix y si hay que pedirlo otra vez |
| onix | `alarmas`, `offset` | Tus próximas alarmas en JSON y la diferencia con UTC |
| onix | `aj_brillo`, `aj_volver`, `aj_dormir`, `aj_hora`, `aj_clima`, `aj_noche`, `aj_resp`, `aj_invertir`, `aj_mute`, `aj_ojos`, `aj_color`, `aj_cx3`, `aj_cy3`, `aj_voltear`, `aj_manos` | Lo de Configuración. Le gana a lo que diga Ónix |
| onix | `srv_ojos`, `srv_color` | Lo último que mandó la app para forma y color de ojos, para saber cuándo cambió |

En LittleFS (la partición spiffs) viven el sonido del despertador, los fondos de cada alarma (`/al-<id>.jpg`, se borran los que ya no se usan), los bips y, en el prototipo, la carpeta `/grab` de las grabaciones largas.

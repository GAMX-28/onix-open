*[English](../guides/4-pin.md)*

# 4. El Ónix Pin

El Pin es un control remoto de Ónix que traes puesto: una pantalla redonda con los ojos de Ónix, una corona que giras y aprietas, un botón para grabar y un micrófono. No piensa solo. Manda tu voz y tus clics a tu compu por el Wi-Fi de tu casa; la compu entiende, hace lo que pediste y le regresa la pantalla ya dibujada. Si tu compu está apagada o estás fuera, se va a tu nube por un túnel WireGuard.

Qué hace:

- **Grabar clases.** Un toque al botón de grabar empieza una grabación larga y otro toque marca el momento. Se transcribe y se resume como cualquier grabación de Ónix.
- **Hablarle.** Mantienes la corona, hablas y la respuesta sale en la pantalla.
- **Carátulas.** Giras la corona para pasar entre la hora, el clima, tu siguiente entrega y lo demás que escojas en la app.
- **Ojos.** Parpadean, miran a los lados y cambian cuando te escucha, piensa o se duerme.

Esta versión (la armada a mano) no tiene bocina: contesta en la pantalla y la voz sale de tu compu. La batería dura unas 2 horas y media por carga (con la de 500 mAh).

## Piezas

| Pieza | Modelo | Cuántas |
| --- | --- | --- |
| Microcontrolador | Waveshare ESP32-S3-Zero (ESP32-S3FH4R2, 4 MB de flash, 2 MB de PSRAM) | 1 |
| Pantalla | GC9A01 redonda de 1.28", 240 × 240, SPI | 1 |
| Micrófono | INMP441, I2S | 1 |
| Corona | Encoder EC11 con botón | 1 |
| Botón de grabar | Push de 6 × 6 mm | 1 |
| Batería | LiPo 1S de 500 mAh, con su protección (la 752035 mide 35 × 20 × 7.5 mm) | 1 |
| Cargador | Módulo TP4056 con USB-C | 1 |
| Encendido | Switch deslizable de 3 patas | 1 |
| Medir la batería | Resistencias de 100 kΩ | 2 |
| Opcional | Capacitor de 100 nF (lectura de batería más firme) | 1 |
| Opcional | Otro switch deslizable para silenciar el micrófono | 1 |

Más cables delgados, estaño y un poco de silicón para acomodar todo en la caja.

Hay dos formas de armarlo: a mano, soldando cada módulo con cables (es como está hecho el Pin de las fotos), o con la placa base v1, que junta todo en una PCB.

## Opción A: armado a mano

![Cómo se conecta cada pieza a la ESP32-S3-Zero](../img/conexiones-pin.png)

Todo se suelda a las dos orillas de la Zero, a los pines GP1 a GP13, TX y RX. Los pads de abajo no se usan. El detalle está en [`pin/firmware/CONEXIONES-ZERO.md`](../../pin/firmware/CONEXIONES-ZERO.md); aquí va el resumen:

| En la Zero | Va a |
| --- | --- |
| 3V3 | VCC de la pantalla y VDD del micrófono |
| GND | GND de todo: pantalla, micrófono, encoder, botón, divisor y TP4056 |
| 5V | La pata de en medio del switch de encendido |
| GP1 | La unión de las dos resistencias de 100 kΩ (mide la batería) |
| GP2 | Libre; si quieres mute, un switch a GND |
| GP3 | Una pata del botón de grabar (la otra a GND) |
| GP4 | Pata A del encoder (lado de tres patas, una orilla) |
| GP5 | Pata B del encoder (la otra orilla) |
| GP6 | Una pata del botón del encoder (lado de dos patas; la otra a GND) |
| GP7 | SCK del micrófono |
| GP8 | WS del micrófono |
| GP9 | SD del micrófono |
| GP10 | CS de la pantalla |
| GP11 | SDA de la pantalla |
| GP12 | SCL de la pantalla |
| GP13 | DC de la pantalla |
| RX | RST de la pantalla |
| TX | BLK de la pantalla, si la tuya trae ese pin |

Detalles que importan:

- **Micrófono:** su L/R va a GND, y el agujerito va hacia afuera de la caja.
- **Encoder:** la pata de en medio del lado de tres patas va a GND. No lleva resistencias, el chip pone las suyas. Si al girar las carátulas pasan al revés, se cambia en el Pin: **Configuración › Invertir perilla**.
- **Pantalla:** con BLK conectado, el Pin baja el brillo de noche y apaga la luz al dormir. Métela agarrándola de la placa, sin empujar el vidrio ni doblar la tira.

La batería:

1. Batería al TP4056: rojo a B+ y negro a B−.
2. OUT− del TP4056 a GND de la Zero.
3. OUT+ del TP4056 a una orilla del switch, y la pata de en medio del switch al pin 5V de la Zero. Ese switch prende y apaga el Pin.
4. El divisor: de la pata de en medio del switch, una resistencia de 100 kΩ a GP1, y de GP1 otra de 100 kΩ a GND. Si tienes el capacitor de 100 nF, va entre GP1 y GND.

La batería se carga por el USB-C del TP4056, no por el de la Zero. **Antes de conectar el USB de la Zero a tu compu, apaga el switch**: así la batería queda separada y la compu no le mete corriente por donde no debe.

## Opción B: la placa base v1

`pin/placa-base-v1/` es una PCB de 2 capas, de 54 × 38 mm, que junta lo que el Pin armado a mano lleva con cables: la Zero va encima en dos tiras de pines, la pantalla y el micrófono en sus conectores, y la corona, el botón de grabar, el mute, el encendido y la carga por USB-C (con su TP4056 y sus LEDs) directo en la placa. Los pines son los mismos del firmware, así que no cambia el código.

**Esta placa todavía no se ha fabricado ni probado.** Pasa el DRC de KiCad sin errores de cobre, pero el ruteo es automático. Si la mandas a hacer, revisa antes:

1. **La Zero** va en dos tiras de 9 pines separadas 15.24 mm. Mide la tuya.
2. **La pantalla** se conecta con cables a J3, en el orden 3V3, GND, SCL, SDA, RST, DC, CS, BLK. El módulo común de 7 pines no trae BLK y viene en otro orden: sigue la serigrafía, no conectes derecho.
3. **La batería** tiene que traer su protección. El TP4056 de la placa carga a 400 mA (R3 = 3 kΩ).
4. Dale una revisada a mano al ruteo en KiCad (7 o más nuevo).

Para pedirla, sube `pin/placa-base-v1/fabricacion/Onix-Pin-base-v1-gerbers.zip` a tu fabricante de PCBs (PCBWay, JLCPCB o el que uses) como placa de 2 capas. Si la quieres ensamblada, también suben la lista de piezas (`Onix-Pin-BOM.csv`) y las posiciones (`Onix-Pin-centroid.csv`). El esquemático está en `Onix-Pin-base-v1-esquematico.pdf`.

## La caja

Los archivos están en `pin/caja/`. Se imprime en PETG, con el frente sobre la cama y sin soportes.

| Archivo | Qué es |
| --- | --- |
| `onix_zero_casco.stl` | El casco, con el frente y la ventana de la pantalla |
| `onix_zero_tapa.stl` | La tapa plana de atrás |
| `onix_zero_tapa_alta_12mm.stl`, `..._16mm.stl` | Tapas más altas, si lo de adentro rebasa el casco |
| `onix_zero_grapas_*.stl` | Grapas que tapan el hueco del USB-C y mantienen la tapa cerrada (una por tipo de tapa) |
| `onix_zero_perilla.stl`, `onix_zero_perilla_larga.stl` | La perilla de la corona |
| `onix_zero_tecla_grabar*.stl` | La tecla de grabar, en varios largos para que el clic se sienta bien |
| `onix_zero_prueba_frente.stl` | Solo el frente, para probar que tu pantalla entra antes de imprimir todo |
| `*.3mf` | Las mismas piezas ya acomodadas en placas de impresión |

Las medidas de cada pieza (pantalla, Zero, batería, cargador) están arriba de `caja_zero.py`. Si alguna no cuadra con las tuyas (las pantallas GC9A01 cambian según el fabricante), cámbiala ahí y vuelve a generar la caja:

```bash
cd ~/dev/onix/pin/caja
python3 -m pip install numpy trimesh manifold3d
python3 caja_zero.py salida
```

Al final el script revisa solo que cada pieza quepa sin tocar la caja ni a las demás.

## El firmware

El firmware está en `pin/firmware/` y se compila con PlatformIO. Para el Pin armado a mano (y la placa base v1) el entorno es `onix-zero`.

### 1. PlatformIO

La forma más fácil es VS Code con la extensión **PlatformIO IDE**. Si prefieres la terminal, en la Mac:

```bash
cd ~
brew install platformio
```

En Windows, con el Python 3.12 que ya instaló Ónix:

```powershell
cd $HOME
py -3.12 -m pip install --user platformio
```


### 2. `config_local.h`

El firmware necesita `include/config_local.h` para compilar. Copia el ejemplo. En la Mac:

```bash
cd ~/dev/onix/pin/firmware
cp include/config_local.ejemplo.h include/config_local.h
```

En Windows:

```powershell
cd C:\dev\onix\pin\firmware
Copy-Item include\config_local.ejemplo.h include\config_local.h
```

Si vas a conectar el Pin desde la app (lo normal, abajo), puedes dejarlo como viene: lo que conectas desde la app se guarda en la memoria del Pin y le gana a este archivo. Si lo quieres conectar a mano, llénalo:

| Valor | Qué va |
| --- | --- |
| `WIFI_SSID`, `WIFI_PASS` | Tu Wi-Fi. El chip solo ve redes de 2.4 GHz |
| `ONIX_HOST` | La IP de tu compu en tu red |
| `ONIX_PUERTO` | `8766` |
| `ONIX_TOKEN` | El token del Pin: en Ónix, **Ajustes › Extras › Ónix Pin › Token** |

**`config_local.h` nunca se sube a git**: trae tu Wi-Fi y tu token. Ya está en `.gitignore`; no lo saques de ahí.

### 3. La llave de firma (`llave_firma.h`)

El firmware puede aceptar actualizaciones por Wi-Fi solo si vienen firmadas por tu compu. La llave privada vive en tu compu (`~/.onix/firma_pin.key`, se crea sola) y su parte pública se escribe en `include/llave_firma.h`. Ónix lo hace solo cada vez que compila el firmware; para hacerlo a mano, desde tu carpeta de Ónix:

En la Mac:

```bash
cd ~/dev/onix
.venv/bin/python -c "from nucleo import firma as F; F.poner_encabezado_pin('pin/firmware')"
```

En Windows:

```powershell
cd C:\dev\onix
.venv\Scripts\python.exe -c "from nucleo import firma as F; F.poner_encabezado_pin('pin/firmware')"
```

Cada compu tiene su propia llave: **`llave_firma.h` no se sube a git** y la llave privada nunca sale de tu compu. La Zero tiene 4 MB y el firmware no cabe dos veces, así que se actualiza por cable y no por Wi-Fi; sin `llave_firma.h` compila igual, con un aviso.

### 4. Cargarlo

Con el switch de encendido **apagado**, conecta el USB-C de la Zero a tu compu:

En la Mac lo más fácil es el script, que reconoce la placa solo:

```bash
cd ~/dev/onix/pin
bash SUBIR_AL_PIN.command
```

Para ver lo que dice el Pin por el cable (sirve para revisar fallas):

```bash
cd ~/dev/onix/pin
bash VER_PIN.command
```

O a mano con PlatformIO:

```bash
cd ~/dev/onix/pin/firmware
pio run -e onix-zero -t upload
pio device monitor -b 115200
```

En Windows:

```powershell
cd C:\dev\onix\pin\firmware
py -3.12 -m platformio run -e onix-zero -t upload
py -3.12 -m platformio device monitor -b 115200
```

(En VS Code es lo mismo con los botones de PlatformIO: escoge el entorno `onix-zero` y dale **Upload**.)

La primera vez tarda porque baja las librerías. Si tu compu no ve la placa, mantén apretado el botón BOOT de la Zero, conecta el cable y suéltalo: así entra en modo de carga. En el monitor, al arrancar, el Pin dice su versión, su IP, a qué Ónix se conectó y si tiene túnel a tu nube.

Ónix ya busca el firmware en `pin/firmware` del repo. Si lo tienes en otra carpeta, ponla en `config.json`, dentro de `"pin"`: `"firmware_dir": "/ruta/a/tu/firmware"`. En la Zero igual se carga por cable.

## Conectarlo a tu Wi-Fi y a tu Ónix

### Antes

1. En Ónix, en tu compu: **Ajustes › Extras › Ónix Pin**, prende el puente y reinicia Ónix. Ahí mismo salen la dirección y el token del Pin.
2. En Windows, deja pasar al Pin en el firewall (en PowerShell como administrador):

```powershell
cd $HOME
New-NetFirewallRule -DisplayName "Onix Pin" -Direction Inbound -Protocol TCP -LocalPort 8766 -Action Allow -Profile Private
New-NetFirewallRule -DisplayName "Onix Pin descubrir" -Direction Inbound -Protocol UDP -LocalPort 8769 -Action Allow -Profile Private
```

   El 8766 es el puente del Pin y el 8769 es donde tu compu le contesta cuando el Pin pregunta en la red dónde está Ónix. Tu red de Wi-Fi tiene que estar marcada como privada en Windows.

3. Para que el Pin llegue a tu nube con la compu apagada, instala el túnel en tu nube y abre el UDP 51820 en Oracle ([guía 2, paso 3 y paso 10.3](2-nube-propia.md#103-opcionales-que-necesitan-administrador)).

### Conectar

1. En la app: pestaña **Pin › Conectar un Pin**. Sale un código de 6 números que dura 15 minutos.
2. En el Pin: mantén la corona y el botón de grabar 3 segundos. El Pin prende su propia red Wi-Fi, `Onix-XXXX`, con una contraseña nueva cada vez y un QR en la pantalla. (También entra solo a este modo si no tiene ningún Wi-Fi guardado, o desde **Configuración › Conectar a otro Wi-Fi**.)
3. En el cel: escanea el QR con la cámara, o entra a `Onix-XXXX` con la contraseña de la pantalla. Se abre sola la página del Pin. Si tu cel entra a esa red sin pedir contraseña, no es la de tu Pin.
4. En esa página: escoge tu Wi-Fi (solo salen las de 2.4 GHz), escribe la contraseña y el código, y toca **Conectar**.
5. El Pin se conecta a tu Wi-Fi, encuentra tu compu, le manda el código y recibe su token. Parpadea dos veces y apaga su red.
6. La pantalla del Pin enseña su **huella** (16 letras y números) unos minutos, y la app te pregunta si es la misma que le llegó a tu compu. Si no coincide, tu compu suelta esa llave: alguien en tu Wi-Fi se hizo pasar por tu compu.

Conéctalo con tu compu prendida y en el mismo Wi-Fi: así tu compu lo da de alta también en el túnel de tu nube, y desde ahí el Pin llega a tu nube aunque tu compu se apague. El firmware trae otro camino para conectarlo con la compu apagada (la app le habla directo al Pin y le pasa lo del túnel), pero ese camino solo acepta la app abierta por Tailscale con la IP de tu nube (`http://100.x.y.z:8780`), no por tu dominio; si no usas Tailscale, conéctalo con la compu prendida.

El Pin guarda hasta 5 redes. Para cambiar de Wi-Fi después, repite desde el paso 2; si el Pin ya es tuyo, el código es opcional.

### Ajustes del Pin

En Ónix, **Ajustes › Extras › Ónix Pin**: notificaciones en el Pin, cuándo regresa a los ojos, cuándo se duerme, la hora y el clima junto a los ojos y el modo noche. Las carátulas y su orden se escogen en la app, pestaña **Pin**.

Si pierdes un Pin, quítale el túnel en tu nube:

```bash
cd ~/onix
bash nube/instalar_wireguard.sh lista
bash nube/instalar_wireguard.sh quitar Onix-XXXX
```

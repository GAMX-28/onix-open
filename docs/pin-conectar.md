# Conectar un Pin desde la app

Hoy el Pin trae su Wi-Fi, la IP de la PC y el token escritos en `config_local.h`. Para venderlo, cualquiera tiene que
poder conectarlo con el cel. La app, el puente (`nucleo/pin.py`) y la nube ya están listos y probados; esto es lo que
le toca al firmware.

## Cómo lo vive la persona

1. En la app: **Pin › Conectar un Pin**. Sale un código de 6 números que dura 15 minutos.
2. En el Pin: **mantener la corona y el botón del puntito lila 3 segundos**. El Pin prende su propia red Wi-Fi,
   `Onix-XXXX` (los últimos 4 de su MAC), y lo enseña en la pantalla con un círculo que gira. Desde v0.6 esa red
   lleva **contraseña**: 10 letras al azar, nuevas cada vez, que salen abajo en la pantalla («Clave: abcde fghjk»).
3. En el iPhone: desde 0.9.9 el Pin enseña un **QR** con su red; con la cámara del cel lo escaneas y entra a
   `Onix-XXXX` sin escribir nada. Si no, Ajustes › Wi-Fi › `Onix-XXXX`, con la contraseña que sale abajo del QR. iOS
   abre solo la página del Pin (portal cautivo). Si el iPhone entra sin pedir contraseña, esa red no es la del Pin.
4. En esa página: escoge su Wi-Fi, escribe la contraseña y el código, y toca **Conectar**. Desde 0.9.9, si el Pin ya
   es tuyo (ya tiene su llave con tu PC) y nomás cambias de Wi-Fi, el código es opcional (`/hola` dice
   `"vinculado": true`; si esa compu perdió la llave del Pin, con el código se vuelve a dar de alta). Sin código el Pin entra, guarda la red (hasta 5) y se reinicia; si tu PC no está en esa red, se va a tu
   nube por el túnel.
5. El Pin se conecta a ese Wi-Fi, encuentra la PC, le manda el código y recibe su token. Parpadea dos veces y apaga su
   red. Desde v0.6 la pantalla del Pin enseña su **huella** (16 letras y números) unos minutos y la app te pregunta si
   es la misma que le llegó a tu PC; si no, tu PC suelta esa llave (alguien de tu Wi-Fi se hizo pasar por tu PC). Luego
   la app enseña **Listo**.

**Con tu PC apagada** (firmware 0.6) el código lo da tu nube y la app hace de mensajera: con tu cel en la red del
Pin, la app le habla directo, te enseña la huella de su llave para que la compares con la de su pantalla y, solo si
coinciden, le pasa tu Wi-Fi, el código y lo público del túnel; el Pin entra a tu nube por el túnel cifrado. Todo eso
está en [pin-nube-wireguard.md](pin-nube-wireguard.md). Si la PC está prendida, todo sigue igual que aquí; además el
Pin le manda su llave pública, tu PC la amarra a ese Pin y lo da de alta en el túnel de tu nube por detrás (si la nube
no contesta, se conecta igual, solo en tu Wi-Fi, y se reintenta después). Sin conectarlo así (con su código) un Pin no
tiene túnel: los que ya estaban conectados se conectan otra vez una vez.

## Lo que hace el firmware

### Modo conectar (AP + STA al mismo tiempo)

- Se entra manteniendo corona + botón de grabar 3 s desde cualquier pantalla, con Configuración › Conectar a otro
  Wi-Fi, o solo si no tiene ningún Wi-Fi guardado.
- `WiFi.mode(WIFI_AP_STA)`, AP `Onix-XXXX` en el canal de la red más fuerte que ve (casi siempre la de la casa: así,
  al entrar a ella, el AP no cambia de canal y el cel no se sale), IP `192.168.4.1`. Desde v0.6 con WPA2: la
  contraseña son 10 letras al azar (`esp_fill_random` con el radio prendido, sin i, l ni o) que salen en la pantalla,
  nuevas cada vez que entras a este modo (`clave_ap` en `include/huella.h`).
- Servidor DNS que contesta todo con `192.168.4.1` (`DNSServer`), así iOS y Android abren solos el portal.
- Contestar a las URLs con que los teléfonos revisan si hay internet, para que salga el portal:
  `/hotspot-detect.html` (Apple), `/generate_204` (Android), `/connecttest.txt` y `/ncsi.txt` (Windows):
  todas redirigen (302) a `http://192.168.4.1/`.
- Se sale solo a los 10 minutos sin conectar, o con un clic a la corona (si ya tenía un Wi-Fi guardado).
- Hecho en el firmware v0.5: `include/conectar.h` (la página va dentro, en `include/portal.h`, generada con
  `herramientas/portal_h.py` desde este `docs/pin-portal.html`).

### Las rutas del portal

| Ruta | Qué hace |
|---|---|
| `GET /` | La página: `docs/pin-portal.html` tal cual, guardada en el firmware (pesa ~6 KB; se puede meter como `PROGMEM` gzip) |
| `GET /redes` | `[{"ssid": "Casa", "rssi": -52, "segura": true}, ...]` de un `WiFi.scanNetworks()`, sin repetidas, de la más fuerte a la más débil. Solo 2.4 GHz (el ESP32 no ve 5 GHz) |
| `POST /conectar` | `{"ssid", "clave", "codigo"}`. Contesta `{"ok": true}` de inmediato y empieza a probar en otra tarea |
| `GET /estado` | `{"estado": "...", "detalle": "..."}`, la página lo pregunta cada segundo |
| `GET /hola` | (v0.6) `{"onix_pin": 1, "id": "Onix-7F3A", "version": "0.6.0", "nube": true, "wg_pub": "…"}`: la app revisa que ya está en la red del Pin. `wg_pub` (la llave pública) solo va para la app de tu nube; desde ahí la pantalla enseña su huella (`A1B2 C3D4 E5F6 0718`, en dos renglones) para compararla con la de la app |
| `POST /nube` | (v0.6, con tu PC apagada, ya que confirmaste la huella) `{"ssid", "clave", "codigo", "nube": {"endpoint", "server_pub", "ip"}}` desde la app. Contesta `{"ok": true, "id", "wg_pub"}` (solo la llave pública; la app revisa que sea la misma de la huella) y empieza en otra tarea |
| `POST /cerrar_red` | (v0.6) la app ya tiene todo: el Pin apaga su red en 2.5 s para que el cel regrese a su Wi-Fi |

Estados de `/estado`: `esperando` (todavía no le das Conectar), `probando` (conectando al Wi-Fi), `buscando` (ya tiene
Wi-Fi, buscando la PC), `vinculando`, `listo`, `wifi_mal` (no entró al Wi-Fi: contraseña mal o red de 5 GHz),
`sin_pc` (no encontró la PC en esa red), `codigo_mal` (con el texto de error que regresa la PC). Con tu PC apagada
también `esperando_nube` (ya entró a tu Wi-Fi y espera a que tu cel le avise a tu nube) y `sin_nube` (no llegó).

Desde v0.6 los POST piden `Content-Type: application/json`, y `/hola`, `/redes`, `/estado`, `/nube` y `/cerrar_red`
contestan con CORS (también la pregunta `OPTIONS` del navegador) solo a la página del Pin y a la de tu nube por
Tailscale: `http://` con su IP `100.64.0.0/10` o su nombre corto sin puntos (nada de `https`, ni dominios, ni
`*.ts.net`). En cuanto la app manda `POST /nube`, el Pin ya solo le contesta a esa misma página (y a la suya). Otra
página abierta en el cel no le puede mandar nada al Pin.

### Encontrar la PC en la red (en este orden)

1. **UDP**: manda `ONIX?` por broadcast al puerto **8769** y espera 1.5 s. La PC contesta
   `{"onix": 1, "puerto": 8766, "nombre": "Ónix"}`; la IP es la de quien contestó.
2. **mDNS**: `MDNS.queryService("onix", "tcp")` (por si después se anuncia así).
3. **La puerta de enlace** (el hotspot de la PC, como hoy con OnixPin).
4. **Barrido**: `GET http://IP:8766/pin/hola` a toda la /24 de la red, de 8 en 8 con 300 ms de espera. Contesta
   `{"onix": 1}` sin token.

Guarda la IP que funcionó; si un día no contesta, vuelve a buscar con el mismo orden.

### Vincular

`POST http://IP_PC:8766/pin/vincular` sin token, con:

```json
{"codigo": "482913", "id": "Onix-7F3A", "modelo": "M6.9L", "version": "1.4.0", "wg_pub": "…44 caracteres…"}
```

(`wg_pub` desde v0.6: la llave pública del túnel que hizo el Pin. La privada nunca sale de él.)

- `200` → `{"ok": true, "token": "...", "puerto": 8766, "nombre": "Ónix", "usuario": "Alex"}`.
  Guarda en NVS: el Wi-Fi (`ssid`, `clave`), la IP de la PC, el puerto y el token. A partir de ahí todo va con
  `X-Onix-Token` como siempre. Apaga el AP, parpadea dos veces y enseña «Hola, {usuario}».
  Si trajo `wg_pub` (y la nube del Pin está prendida en Ajustes), tu PC amarra ese par (nombre + llave pública),
  contesta luego luego con `"nube_pendiente": true` (no se espera a la nube) y lo da de alta en tu nube por detrás.
  El Pin pide lo de su túnel después con `POST /pin/nube` (`{"nube": {"endpoint", "server_pub", "ip", "token"}}`, se
  guarda en NVS `onix_wg`); para otra llave u otro nombre tu PC contesta `"sin_alta"`.
- `401` → `{"ok": false, "error": "Código equivocado"}` (u otro texto): enséñalo en el portal tal cual.
  El código muere a los 5 intentos malos o a los 15 minutos; la app deja pedir otro.
- `403` → la PC no está en una red privada (no debería pasar en casa).

La PC solo acepta `/pin/vincular` de IPs privadas, cada intento malo tarda 1 s, y el código solo sirve una vez. En la
nube, lo que llega por el túnel (10.77.0.0/24) no cuenta como «tu Wi-Fi»: va con el código de la nube y solo desde la
IP que se le apartó al Pin (pin-nube-wireguard.md).

### Varias redes

Guarda hasta 3 Wi-Fi en NVS. Al prender, prueba la última que funcionó y luego las demás. Conectar otra vez desde la
app agrega una red, no borra las otras. Configuración › Wi-Fi enseña las guardadas y deja borrar una.

## Los ojos dormidos

Cuando se duerme (Configuración › Dormir o modo noche): **dos rayitas grises** (`#5E5B56`), horizontales y un poco
curvas hacia abajo, a la altura de los ojos. Sin «z», sin boca y sin nada más en la pantalla; el brillo al mínimo.
La hora, si la tiene prendida, va arriba en gris también.

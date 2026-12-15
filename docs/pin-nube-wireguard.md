# El túnel del Pin a tu nube (WireGuard)

Con tu PC prendida y en tu Wi-Fi, el Pin habla con ella, como siempre (es lo más rápido). Si tu PC está apagada o
andas fuera de casa, el Pin habla con tu nube por un **túnel cifrado** (WireGuard). Hasta ahora la nube solo se
alcanzaba por Tailscale y el Pin no puede tener Tailscale; el túnel es la puerta que le faltaba, y solo abre con la
llave del Pin.

```
   tu Wi-Fi (o la de donde estés)                         internet                  tu nube (Oracle)
 ┌────────┐  1) ¿tu PC? http://IP-de-tu-PC:8766  ┌──────┐
 │  Pin   │ ───────────────────────────────────▶ │ PC   │
 │ 10.77. │                                      └──────┘
 │  0.X   │  2) si no contesta: UDP 51820 cifrado ─────────────────────────▶ wg-pin 10.77.0.1
 └────────┘     (adentro: http://10.77.0.1:8766, la misma API del puente)    └▶ puente del Pin (pin.py)
```

## Cómo funciona

- **La nube** tiene una interfaz `wg-pin` con la IP `10.77.0.1/24` que escucha UDP `51820` en su IP pública. La llave
  privada del servidor se hace ahí y nunca sale de `/etc/wireguard` (solo root la lee; no se imprime).
- **Cada Pin hace sus propias llaves** (X25519) la primera vez que prende su Wi-Fi y las guarda en su memoria. Solo
  manda la **pública**. En la nube, cada Pin es un peer aparte con su IP `10.77.0.X/32`.
- **El túnel es el único camino del Pin a tu nube.** Ya no hay respaldo por HTTPS: el Pin no podía revisar el
  certificado de la nube (cualquiera en medio se habría podido hacer pasar por ella), así que se quitó.
- **El Pin solo manda por el túnel lo que va a `10.77.0.1`**: todo lo demás (la hora, tu PC, internet) sigue por su
  Wi-Fi. Manda una señal cada 25 s para que el módem de donde estés no cierre el túnel. Mientras el túnel no está
  arriba, el Pin no le manda nada a `10.77.0.1`.
- **Por el túnel solo entra el puente del Pin** (TCP 8766 a 10.77.0.1). El firewall tira todo lo demás: ni SSH, ni el
  panel, ni el escritorio remoto, ni internet, ni tu Tailscale, ni otros Pines.
- **El puente de la nube** (`nucleo/pin.py` + `nucleo/pin_nube.py`) a lo que llega por el túnel solo le deja pedir
  `/pin/*` (nunca `/cel/*`, que es la app), y solo si trae **la llave del túnel de ese Pin** desde **su IP**. Esa
  llave es otra, no la de tu casa, y no sirve desde ningún otro lado: para salir desde la IP de un Pin hay que tener
  la llave privada de ese Pin (eso lo garantiza WireGuard).
- **El orden del Pin**: busca tu PC como siempre; si no contesta tres veces seguidas (y tampoco la encuentra en la red),
  abre el túnel y le habla a tu nube con la misma API. Cada minuto revisa si tu PC regresó y se regresa con ella. Un
  Pin que conectaste con tu PC apagada no tiene la llave de tu casa: ese solo habla con tu nube, por el túnel, hasta
  que lo conectes una vez con tu PC prendida.
- **Si no lo reconocen, no insiste**: si tu PC o tu nube le dicen que su llave no sirve (401) o que ya lo bloquearon
  (429), el Pin espera 20 s, luego 40 s, y así hasta 15 min antes de volver a intentar (así no se queda bloqueado
  para siempre por insistir).
- **Lo apagas** en la app (Ajustes › Pin › Conexión › «Usar la nube si mi PC está apagada») o en el Pin
  (Configuración › Nube). Con `TUNEL_NUBE=0` en `platformio.ini` el firmware ni lo trae (queda como v0.5).

## Quién puede dar de alta un Pin: solo con un código

Un Pin solo entra al túnel si se conectó **con un código de la app**. La llave de tu casa sola no alcanza (antes sí:
cualquiera que la tuviera, por ejemplo copiándola de un Pin robado, podía meter su propia llave en tu nube).

- **Con tu PC prendida** (lo normal): al conectarlo desde la app, el Pin le manda a tu PC el código y su llave
  pública. Tu PC **amarra** ese par exacto (nombre del Pin + llave pública), le contesta al Pin luego luego (no se
  espera a la nube) y lo da de alta en tu nube por detrás. El Pin recoge lo de su túnel después con `/pin/nube`
  (casi siempre en menos de un minuto). Si la nube no contestaba, tu PC lo reintenta cada 10 min (y lo olvida a la
  semana). Al final **comparas la huella** (abajo): si no es la de tu Pin, tu PC suelta esa llave.
- **Por tu nube, con código** (desde Ónix 5.33 y Pin 0.10.0, si tu nube tiene dirección de onixpin.com): la app
  enseña un código que trae el nombre de tu nube, como `alex-482917`. Lo pegas en la página del Pin junto con el
  Wi-Fi, y el Pin, ya con internet, le toca él solo a `https://alex.onixpin.com/pin/alta` con el código y su llave
  pública. Sirve desde cualquier Wi-Fi (la escuela, el hotspot del cel) y sin Tailscale. `/pin/alta` es lo único de
  esto que entra desde internet sin sesión: solo existe mientras hay un código vivo (15 min, una vez, 5 intentos),
  tiene freno de 8 intentos por IP cada 10 min, y solo contesta lo público (a dónde, la llave del servidor, la IP
  apartada); la llave del túnel se sigue dando por dentro del túnel. Al final **comparas la huella** en la app: si
  alguien más usó tu código antes que tu Pin, no coincide y tu nube le quita esa llave.
- **Con tu PC apagada y sin dirección de onixpin.com**: el código lo da tu nube y la app hace de mensajera (abajo).
- **Después**, `/pin/nube` (con la llave de tu casa) solo le da lo del túnel a ese par amarrado. Con otra llave u otro
  nombre contesta `sin_alta` y tu nube no cambia nada. Y lo que tu PC le pregunta sola a tu nube solo trae lo público
  (IP, dónde está, llave del servidor): tu nube nunca da de alta una llave nueva ni cambia la llave del túnel de un
  Pin sin código.
- **Los Pines que ya tenías conectados** (de antes de esto) hay que **conectarlos otra vez una vez** desde la app
  (con tu PC prendida basta) para que tengan túnel. Siguen funcionando con tu PC como siempre mientras tanto.

## La huella: comparar a ojo que es tu Pin

La huella son 16 letras y números en cuatro grupos, como `A1B2 C3D4 E5F6 0718`: los primeros 8 bytes del SHA-256 de
la llave pública del Pin. La pantalla del Pin la enseña en dos renglones (`A1B2 C3D4` / `E5F6 0718`) y la app igual.
Es la misma cuenta en el Pin (`include/huella.h`), en la app (`app_cel/src/huella.js`, con su propio SHA-256 porque la
app va por http y ahí el navegador no lo trae) y en Ónix (`pin_nube.huella_corta`). Nadie puede fabricar otra llave
con la misma huella (serían miles de millones de millones de intentos).

**Con tu PC prendida** (firmware 0.6): alguien en tu Wi-Fi podría contestar la pregunta «¿dónde está tu
PC?» del Pin (o engañar a tu módem), quedarse con el código que escribiste y conectar **su** llave con tu PC. Por eso:

1. En cuanto le das **Conectar** en la página del Pin, la pantalla del Pin enseña su huella.
2. Cuando el Pin dice «Listo», su huella se queda en la pantalla unos minutos (un clic a la corona la quita) y su
   red se apaga para que tu cel regrese a su Wi-Fi.
3. La app enseña la huella de la llave que **le llegó a tu PC** con tu código y te pregunta si es la misma.
4. Si dices que no, tu PC suelta ese par, le pide a tu nube que quite esa llave **para siempre** (queda en
   «revocados»; si tu nube no contesta, se reintenta cada 10 min) y la app te dice que corras `CAMBIAR_TOKEN` y
   cambies la contraseña de tu Wi-Fi (esa persona pudo quedarse con la llave de tu casa).

Si el Pin no mandó llave (firmware viejo o la nube apagada en el Pin), la app no tiene huella que enseñar: dice
«Listo» y deja un enlace por si la pantalla de tu Pin sí enseña una (entonces no fue él).

**Con tu PC apagada**: la huella se compara antes de pasarle tu Wi-Fi al Pin (abajo).

## Instalarlo (una vez)

En tu PC, en PowerShell, desde la carpeta de Ónix:

```powershell
cd C:\dev\onix
.\.venv\Scripts\python.exe -m unittest pruebas.test_pin_wireguard   # que todo pase antes de subirlo
.\nube\SUBIR_A_NUBE.bat                               # sube la versión nueva a tu nube y la reinicia
.\nube\INSTALAR_TUNEL_PIN.bat                         # corre nube/instalar_wireguard.sh en tu nube
.\REINICIAR.bat                                       # Ónix en tu PC con lo nuevo
```

`instalar_wireguard.sh` (lo corre el `.bat`; también se puede a mano con
`ssh ubuntu@100.64.0.10 "bash ~/onix/nube/instalar_wireguard.sh"`) se corre con tu usuario, sin `sudo` (él pide
sudo solo para lo que lo necesita). Instala WireGuard, hace la llave del servidor, copia el ayudante de root, crea
`wg-pin`, pone el firewall, guarda lo público en `~/.onix/wg.json` y al final te dice el paso de Oracle. Se puede
volver a correr sin problema (y hay que volver a correrlo si cambias `nube/onix-wg-pin`: root usa su propia copia).
Si la IP pública no sale bien: `ONIX_WG_IP=1.2.3.4 bash ~/onix/nube/instalar_wireguard.sh`.

Si no puede guardar el firewall para los reinicios, **se para y te avisa** (si no, al reiniciar la nube quedaría
abierto el túnel sin las reglas). Revisa `netfilter-persistent` y córrelo otra vez.

Después, el **firmware 0.6** al Pin (VS Code › PlatformIO › Upload, o `pio run -e onix-proto -t upload`) y conecta cada
Pin una vez desde la app.

## El único paso en la consola de Oracle

Oracle tiene su propio firewall afuera de la máquina. Hay que dejar pasar el túnel, una sola vez:

1. Entra a cloud.oracle.com › **Networking › Virtual cloud networks** › la red (VCN) de tu máquina.
2. **Security Lists** › la «Default Security List» › **Add Ingress Rules**.
3. **Source CIDR** `0.0.0.0/0` · **IP Protocol** `UDP` · **Destination Port Range** `51820` › **Add Ingress Rules**.

Nada más: no abras ningún otro puerto.

**Recomendado: que la IP pública no cambie.** La IP que Oracle te da de inicio puede cambiar (por ejemplo si detienes
la máquina). Si cambia, los Pines fuera de casa no llegan a tu nube hasta que vuelvan a tu Wi-Fi. Para dejarla fija:
**Networking › IP Management › Reserved public IPs › Reserve public IP address**, y luego en tu máquina › **Attached
VNICs** › la VNIC › **IPv4 Addresses** › los tres puntitos › **Edit** › «No public IP» › Update, y otra vez Edit ›
«Reserved public IP» › la que reservaste (entre un paso y otro tu nube se queda sin internet un momento; Tailscale
regresa solo). Después corre otra vez `INSTALAR_TUNEL_PIN.bat` (guarda la IP nueva).

Si de todos modos cambia: corre `INSTALAR_TUNEL_PIN.bat` otra vez. Tu PC le pregunta a tu nube dónde está cada 10 min
y se lo dice al Pin en `/pin/estado` (`nube_ep`); en cuanto el Pin hable con tu PC en tu Wi-Fi, ve que cambió y pide
lo nuevo (sin cambiar su llave del túnel).

## Conectar un Pin con tu PC apagada

En la app: **Pin › Conectar un Pin**. Si tu PC no contesta, el código lo da tu nube y la app te guía:

1. Pones el Pin a conectar (corona + botón del puntito lila 3 s): prende su red `Onix-XXXX` **con contraseña**: 10
   letras al azar, nuevas cada vez, que salen abajo en la pantalla del Pin («Clave: abcde fghjk»).
2. En el iPhone entras a esa red (Ajustes › Wi-Fi) con esa contraseña. **Si tu iPhone entra sin pedirte contraseña,
   esa red no es la de tu Pin**: sal de ella. Si se abre sola la página del Pin, la cierras con «Cancelar» y escoges
   «Usar sin internet». Regresas a la app **sin cerrarla**.
3. La app ve al Pin (le habla directo en `http://192.168.4.1`) y el Pin le dice su llave pública. La app te enseña
   su **huella** (16 letras y números, como `A1B2 C3D4 E5F6 0718`) y la pantalla del Pin enseña la suya: **si son
   iguales**, le das «Sí, dice lo mismo». Si no, alguien hizo una red con el mismo nombre: la app para y no le pasó
   nada (ni tu Wi-Fi).
4. Ya que confirmaste, la app te enseña las redes que alcanza el Pin y le pasas tu Wi-Fi. La app le manda tu Wi-Fi, el
   código y lo público del túnel (la llave pública del servidor, su IP pública y la IP que se le apartó al Pin). El Pin
   contesta otra vez su llave pública y la app revisa que sea la misma de la huella.
5. El Pin entra a tu Wi-Fi y apaga su red. Tu cel regresa solo a su Wi-Fi o a sus datos.
6. Con internet otra vez, la app le pasa a tu nube `{código, llave pública, nombre}` (solo si confirmaste la huella).
   La nube da de alta al Pin en el túnel (sin llave del túnel todavía).
7. El Pin abre el túnel y manda el código a `http://10.77.0.1:8766/pin/vincular`. La nube revisa que venga de la IP
   apartada y que el código sea el bueno, y le da **solo su llave del túnel** (nunca la de tu casa: así nada de tu
   casa pasa por ahí). La app dice **Listo**.

El código dura 15 minutos, sirve una sola vez y se muere a los 5 intentos malos (cuentan los de la app y los del
Pin). Si tu PC está prendida pero el Pin está en otra casa, la app tiene un enlace para hacerlo así a propósito. Para
que ese Pin también hable directo con tu PC en tu Wi-Fi (es más rápido), conéctalo una vez con tu PC prendida.

**Detalles del iPhone.** La app se abre por `http` en tu Tailscale (`http://100.x…`), y el Pin también va por `http`:
por eso el iPhone sí deja que la app le hable al Pin (una página `https` no podría). El Pin solo le contesta a la
página de tu nube: por `http` y con la IP de tu nube en Tailscale (`100.64.0.0/10`) o su nombre corto (sin puntos,
como `onix-nube`). Nada de dominios (ni `*.ts.net`, que puede ser de otra gente), y pide JSON, así que otra página que
tengas abierta no le puede mandar nada. En cuanto la app le manda tu Wi-Fi, el Pin ya solo le contesta a esa misma
página. Si abres la app con otra dirección, la app te avisa. Si tienes prendido «Exit Node» en Tailscale, apágalo
mientras lo conectas (si no, el cel manda todo, hasta lo del Pin, al otro aparato). Si el iPhone recarga la app
mientras estás en la red del Pin, la app no carga (no hay internet); en cuanto regreses a tu Wi-Fi y la abras, sigue
donde iba (si todavía no le habías pasado tu Wi-Fi, vuelve a buscar al Pin y a enseñarte la huella).

## Quitar un Pin (si lo pierdes o te lo roban)

Desde tu PC: `.\nube\QUITAR_PIN_NUBE.bat` (enseña la lista y te pregunta cuál). O en la nube:

```bash
python3 ~/onix/nube/pin_wg.py lista
python3 ~/onix/nube/pin_wg.py quitar Onix-7F3A      # o su IP del túnel, 10.77.0.X
```

Primero se borra del registro (su llave del túnel deja de servir **al instante**) y luego de WireGuard (ya ni saluda).
Su llave queda en «revocados». Tu PC no lo vuelve a dar de alta sola: la siguiente vez que el Pin le pida lo de su
túnel, tu nube dice «quitado» y tu PC también lo olvida.

**«Quitado» solo cuando lo quitaste tú.** Si tu nube no tiene a un Pin pero tampoco lo quitaste (la reinstalaste, o
se borró `~/.onix/wg_pines.json`), dice «no está», no «quitado»: tu PC no olvida nada y, como ese par se amarró con un
código, lo vuelve a dar de alta solo (con una llave del túnel nueva que el Pin recoge). Si el registro está dañado,
tu nube dice «reintenta» y no se toca nada. Mientras, el Pin se queda con su llave y vuelve a preguntar cada 1, 2,
4… hasta 32 min. Si en tu nube ese nombre ya es de otra llave, tu PC no la pisa. Para regresarlo hay que conectarlo otra vez desde la app. Si te lo robaron, después corre
`CAMBIAR_TOKEN.bat` (la llave de tu casa, que también trae el Pin si lo conectaste con tu PC prendida),
`SUBIR_A_NUBE.bat`, y cambia la contraseña de tu Wi-Fi.

## Qué protege y qué no (en palabras sencillas)

- **Alguien en internet** que busque puertos abiertos en tu nube no ve nada: no hay puertos TCP abiertos y WireGuard
  no contesta ni un paquete si no trae la llave de un Pin dado de alta (para un escáner se ve igual que cerrado).
- **Alguien en el mismo Wi-Fi que tu Pin** (un café, la escuela) solo ve paquetes cifrados yendo a la IP de tu nube.
  No los puede leer ni cambiar.
- **Alguien con la llave de tu casa** (copiada de un Pin robado, o viendo el tráfico de tu Wi-Fi entre el Pin y tu PC,
  que va sin cifrar como siempre) no puede meter su propia llave en tu nube: tu PC solo le da lo del túnel al par
  que se amarró con el código, y tu nube no da de alta nada sin código.
- **Alguien que copie la llave del túnel** no puede hacer nada con ella: solo sirve desde la IP de ese Pin adentro del
  túnel, y para eso necesita la llave privada del Pin, que nunca sale de él.
- **Una red falsa con el nombre del Pin** (alguien cerca mientras lo conectas): la red de tu Pin lleva una contraseña
  que solo sale en su pantalla, así que nadie se puede meter a ella ni hacer una igual. Si tu iPhone entrara a una red
  falsa (abierta), la huella no coincide y la app para antes de pasarle tu Wi-Fi. Y **la red de tu Pin siempre pide
  contraseña**: si tu iPhone entra sin pedirla, no es la de tu Pin.
- **Alguien en tu Wi-Fi haciéndose pasar por tu PC** mientras conectas el Pin con tu PC prendida: se puede quedar con
  el código y conectar su llave, pero la app te enseña esa huella y no es la de la pantalla de tu Pin. Dices que no y
  tu PC suelta esa llave y tu nube la quita para siempre. Lo que sí pudo llevarse es la llave de tu casa (va sin
  cifrar en tu Wi-Fi, como siempre): por eso la app te dice que corras `CAMBIAR_TOKEN`.
- **Tu PC habla con tu nube solo por Tailscale**: por `http` solo a una IP de Tailscale (`100.x`); si es un nombre,
  primero lo busca y solo sigue si todas las respuestas son IPs de Tailscale. Y **ya conectada, antes de mandar un
  solo byte**, revisa que la conexión salga desde la IP de Tailscale de tu PC: con Tailscale apagado, Windows manda lo
  de `100.x` por tu módem, sin cifrar, desde tu IP de siempre (`192.168.x`); ahí se corta y no sale la llave de tu
  nube. Igual con un nombre que alguien de tu Wi-Fi «contestó» con una IP `100.x`. Esto vale para todo lo que manda
  esa llave por http: el latido y los eventos, lo compartido, el túnel del Pin, el Walkie, el MCP de Claude,
  `vincular.py`, y lo que la nube le pasa a tu PC (que lleva la llave de tu casa). Lo hace `nucleo/nube_segura.py`.
- **Si te roban el Pin**: su memoria no está cifrada (eso se queda así por ahora), así que trae su llave privada, su
  llave del túnel, tus Wi-Fi y, si lo conectaste con tu PC prendida, la llave de tu casa. Con eso pueden hablarle a tu
  Ónix como si fueran el Pin (pedirle cosas con la voz, ver tus carátulas: agenda, notificaciones…) **hasta que lo
  quites**. No pueden usar la app (`/cel/*`), ni entrar a otra cosa de tu nube (SSH, panel, escritorio), ni a tu
  Tailscale, ni a otros Pines, ni salir a internet por tu nube, ni meter otro Pin. Quítalo y cambia la llave y tu
  Wi-Fi (arriba).
- **Lo que Ónix puede hacer como root en la nube**: solo correr el ayudante con dos órdenes, `onix-wg-pin
  sincronizar` y `onix-wg-pin estado` (lo dice `/etc/sudoers.d/onix-wg-pin`), y el ayudante revisa cada línea que le
  pasan. **Ojo**: en Oracle el usuario `ubuntu` ya puede usar sudo para todo sin contraseña, y Ónix corre como
  `ubuntu`, así que esa regla por sí sola no lo encierra. **El siguiente paso** (no está hecho todavía) es que Ónix
  corra en la nube con su propio usuario del sistema, sin sudo para nada más que esas dos órdenes.
- **Lo que esto no cubre**: alguien con tu cel desbloqueado y la app abierta, o con acceso de root a tu nube.
- **Un detalle fino**: si el túnel se cae justo a la mitad de una petición, esa petición puede salir por el Wi-Fi sin
  cifrar hacia `10.77.0.1` (una dirección que no existe en internet). El Pin revisa que el túnel esté arriba antes de
  cada petición y, si no, no manda nada; y aunque saliera, la llave del túnel no le sirve a nadie sin la del Pin.

## Para revisar (detalles técnicos)

| Dónde | Qué |
|---|---|
| `nube/instalar_wireguard.sh` | instala y pone al día: `wg-pin` (10.77.0.1/24, UDP 51820, MTU 1420) por `wg-quick@wg-pin`, llave en `/etc/wireguard/wg-pin.key` (600), Pines en `/etc/wireguard/wg-pin-pines.conf` (solo llaves públicas e IPs), copia de root del ayudante en `/usr/local/sbin/onix-wg-pin` (755, nunca un enlace), `/etc/sudoers.d/onix-wg-pin` (440, revisado con `visudo -cf`), firewall, `~/.onix/wg.json`. No prende `ip_forward`. No se corre como root. `lista` / `quitar` / `sincronizar` pasan a `pin_wg.py` |
| `nube/onix-wg-pin` | ayudante de root: `sincronizar` recibe «llave IP» por línea, revisa cada una (base64 de 32 bytes, IP 10.77.0.2–254, sin repetir) y deja WireGuard igual; `estado` da la hora del último saludo |
| `nube/pin_wg.py` | `lista`, `quitar`, `sincronizar` en la nube |
| `nucleo/pin_nube.py` | registro (`~/.onix/wg_pines.json`, 600, solo la huella sha256 de cada llave del túnel, y las llaves revocadas), `registrar(..., explicito)` (sin código solo contesta lo público de un par que ya existe; si no está: `NoEsta`, y «quitado» solo si la llave está revocada), `revocar`, `huella_corta`, sesiones del código, quién entra (`autorizar`), y el lado de tu PC (`EnLaPC`: `~/.onix/pin/nube.json`, el par amarrado, alta en segundo plano, reintento cada 10 min, volver a darlo de alta si la nube no lo tiene, `rechazar` y las llaves por revocar, lo público de la nube) |
| `nucleo/nube_segura.py` | por http solo a Tailscale (o a la misma máquina), con un nombre solo si todas sus IPs son de Tailscale, y ya conectado revisa que la salida sea por Tailscale antes de mandar nada (`abrir`, como `urlopen`). Lo usan `pin_nube`, `pin` (Walkie y lo que la nube le pasa a tu PC), `eventos` (latido), `ajustes_cel`, `onix_mcp.py`, `vincular.py` y `nube_onix.py` |
| `nucleo/pin.py` | `_ok_tunel` (solo `/pin/*`, llave del Pin desde su IP, nunca poderes de la app), `vincular_pin` con `wg_pub` (contesta al instante y guarda la huella), `vinculo_pin` (con la huella), `rechazar_vinculo`, `/pin/nube`, `/cel/pin/wg`, `/cel/pin/registrar` y `/cel/pin/rechazar` (solo con la llave de la app), por el túnel nunca el token de la casa, oído extra en 10.77.0.1 si el puente escucha solo en 127.0.0.1 |
| `nube/servidor.py` | `POST /api/pin/wg` (tu PC, con el token de la nube), `POST /app/pin/registrar` y `POST /app/pin/rechazar` (la app) pasan al puente; `/app/pin/codigo` pasa `{"modo": "nube"}` |
| `app_cel/src/conectar.jsx` | comparar la huella con tu PC prendida (y «no era mi Pin») y el flujo con tu PC apagada (huella antes de tu Wi-Fi), con `huella.js` (SHA-256 propio) y `conectar.css` |
| firmware `include/tunel.h` | llaves, NVS `onix_wg`, abrir/cerrar el túnel (librería `esphome-libs/wireguard` v0.4.8 + `libsodium`), con el candado de lwIP y uno propio para lo que leen varias tareas |
| firmware `include/huella.h` | huella (SHA-256 propio), contraseña de la red del Pin y qué páginas pueden hablarle (sin Arduino: las pruebas lo compilan) |
| firmware `include/conectar.h` | `wg_pub` al vincular, red del Pin con contraseña, la huella en la pantalla (y unos minutos después de «Listo» con tu PC), rutas `/hola` (con la llave pública), `/nube`, `/cerrar_red` con CORS |

Firewall de la nube (lo pone el script, y se para si no lo puede guardar):

- `raw PREROUTING` (antes que todo): a `10.77.0.0/24` solo se llega por `wg-pin` (o desde la misma máquina); lo de
  cualquier otra interfaz se tira.
- `mangle PREROUTING`: lo que entra por `wg-pin` que no sea TCP a 10.77.0.1:8766 se tira antes de decidir a dónde va
  (así Tailscale no lo puede reacomodar).
- `mangle FORWARD` y `filter FORWARD`: nada se reenvía desde ni hacia `wg-pin`.
- `filter INPUT`: lo mismo más las respuestas; nada de otra interfaz llega a 10.77.0.0/24 (salvo la misma máquina).
- IPv6 por `wg-pin` se tira. UDP 51820 solo en la interfaz pública.
- Se guarda con `netfilter-persistent save`; si falla, o si `/etc/iptables/rules.v4` no trae `ONIX-WG-PIN` y
  `ONIX-WG-RAW` (o `rules.v6` no trae `wg-pin`), el script se para con error.

API nueva del puente (además de la de siempre):

| Ruta | Quién | Qué |
|---|---|---|
| `POST /pin/vincular` + `"wg_pub"` | el Pin en tu Wi-Fi | contesta al instante `token` y, si la nube del Pin está prendida en Ajustes, `"nube_pendiente": true` (tu PC amarró el par y lo da de alta en tu nube por detrás) |
| `POST /pin/nube` `{id, wg_pub}` | el Pin en tu Wi-Fi, con su token | `{"ok": true, "nube": {endpoint, server_pub, ip, token}}` solo para el par amarrado (más `"viejo": true` si la nube no contestó y es lo guardado); si no: `"pendiente"` (la nube todavía no contesta; con `"reintenta"` si tu nube no lo tenía y tu PC lo está dando de alta otra vez), `"sin_alta"` (conéctalo otra vez desde la app), `"quitado"` (su llave se quitó a propósito; el Pin borra lo de su túnel) o `"apagado"` |
| `GET /pin/estado` | el Pin | trae `"nube"` (si puede usar el túnel) y, en tu PC, `"nube_ep"` y `"nube_srv"` (dónde está tu nube ahorita) |
| `POST /cel/pin/vinculo` | la app | `{estado, pin, quedan}`; con `"estado": "listo"` también `"huella"` de la llave que llegó con el código (`""` si no trajo); `"rechazado"` si dijiste que no era tu Pin |
| `POST /cel/pin/rechazar` `{huella}` | la app (en la nube pasa a tu PC) | «no era mi Pin»: tu PC suelta ese par y pide revocar su llave. `{"ok", "revocado", "pendiente"}`; `409` si ya no hay un Pin recién conectado (30 min) o si la huella es otra |
| `POST /cel/pin/codigo` `{"modo": "nube"}` | la app | con tu PC apagada (o pedido a propósito): `{"modo": "nube", "codigo", "dura", "nube": {endpoint, server_pub, ip}}` |
| `POST /cel/pin/registrar` `{codigo, wg_pub, id}` | la app | da de alta la llave pública que dio el Pin (después de que confirmaste la huella) |
| `POST /cel/pin/wg` `{id, wg_pub, vinculando}` | tu PC (por `/api/pin/wg`) | con `"vinculando": true` (hubo código) da de alta y contesta `{ip, endpoint, server_pub, token}`; sin eso solo contesta lo público de un par que ya existe. Si no existe: `403` con `"quitado": true` **solo si esa llave está revocada**; si no, `409` con `"no_esta"`, `"reintenta"` e `"id_ocupado"` (ese nombre ya es de otra llave); registro dañado: `503`. `{"accion": "info"}` contesta `{endpoint, server_pub}`; `{"accion": "revocar", id, wg_pub}` quita esa llave y la deja revocada. `403` con `"apagado"` si la nube del Pin está apagada en Ajustes |
| `POST /pin/vincular` por el túnel | el Pin | con el código de la nube: `{puerto, nombre, usuario, nube: {endpoint, server_pub, ip, token}}` (sin token de la casa) |

Con tu PC apagada la nube atiende al Pin igual que tu PC: le pone pantallas (le llegan en su `/pin/estado` de siempre,
y las páginas bajan por `/pin/imagen/…` por el túnel), «¿Dónde está mi Pin?» de la app lo hace la nube si el Pin le
está hablando por el túnel (si no y tu PC está prendida, se lo pasa a ella por `nube_segura`), y el latido de la nube
dice si el Pin está conectado a ella. `PuentePin.latido_pin()` arma lo del Pin en los dos latidos:

| Campo | En `latidos.pc` (tu PC) | En `latidos.nube` (la nube) |
|---|---|---|
| `pin_cerca` | el Pin le habló a tu PC en los últimos 75 s (en tu Wi-Fi) | el Pin le habló a la nube **por el túnel** en los últimos 75 s; `false` si el Pin solo está con tu PC |
| `pin_rssi` | la última señal de Wi-Fi que mandó el Pin (dBm, `X-Onix-Rssi`), o `null` | igual, la que mandó por el túnel (la del Wi-Fi donde esté) |
| `pin_visto` | epoch de la última vez que le habló a tu PC, o `null` | epoch de la última vez que habló por el túnel, o `null` |

La app enseña «Conectado a tu nube» con `latidos.nube.pin_cerca` (y conviene revisar que `latidos.nube.t` sea de hace
menos de un minuto: el latido sale cada 15 s). `pin_rssi` es la última conocida: úsala solo con `pin_cerca`.

Portal del Pin (modo conectar, `http://192.168.4.1`, red WPA2 con la contraseña de la pantalla): `GET /hola` →
`{"onix_pin": 1, "id", "version", "nube"}` y, para la app de tu nube, `"wg_pub"` (desde ahí la pantalla enseña la
huella); `POST /nube` (JSON) `{ssid, clave, codigo, nube: {endpoint, server_pub, ip}}` → `{"ok", "id", "wg_pub"}`;
`POST /cerrar_red` (JSON) apaga la red del Pin en 2.5 s; `/redes` y `/estado` como siempre. `/hola`, `/redes`,
`/estado`, `/nube` y `/cerrar_red` contestan la pregunta del navegador (`OPTIONS`) con CORS. Estados nuevos de
`/estado`: `esperando_nube` (ya está en tu Wi-Fi, esperando a tu nube) y `sin_nube`.

Pruebas: `python -m unittest pruebas.test_pin_wireguard -v`. Revisan el registro, que sin código no entra nada, las
llaves amarradas a su IP, `/cel/*` negado por el túnel, los códigos (15 min, una vez, 5 intentos), el puente de verdad
con IPs de mentira (vincular contesta sin esperar a la nube, `/pin/nube` solo para el par amarrado, nada de token de
la casa por el túnel, la huella en `/cel/pin/vinculo` y «no era mi Pin» que suelta y revoca la llave, también si pasa
a la mitad del alta), que «quitado» sea solo para llaves revocadas (registro perdido: se vuelve a dar de alta;
dañado: no se olvida nada), que tu PC solo le hable a tu nube por Tailscale y que con la salida fuera de Tailscale no
mande ni un byte (sockets de mentira; el latido, el túnel, el Walkie, el MCP y `vincular.py`), el instalador entero
con sudo, iptables y wg de mentira (ayudante copiado, regla de sudo, firewall, se para si no se guarda), el ayudante
de root con `wg` de mentira, y que el SHA-256, la huella, la contraseña de la red y las páginas permitidas den lo mismo
en el Pin (compilando `huella.h` con g++), en la app (con node) y en Ónix. No tocan la red ni tu nube.

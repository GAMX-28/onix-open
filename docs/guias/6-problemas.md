*[English](../guides/6-troubleshooting.md)*

# 6. Problemas comunes

Antes que nada, lee el log. Casi todo lo que falla deja una línea ahí.

## Dónde ver qué pasó

`onix.log` vive en tu carpeta de Ónix. Para ver solo los avisos y errores recientes, en la Mac:

```bash
cd ~/dev/onix
grep -a -E " (WARNING|ERROR) " onix.log | tail -50
```

En Windows:

```powershell
cd C:\dev\onix
Select-String -Path onix.log -Pattern " (WARNING|ERROR) " | Select-Object -Last 50
```

Otros lugares:

- **Windows:** `DIAGNOSTICO.bat` te dice si Ónix lee tu sesión de Claude Code y enseña las últimas líneas del log. Lo de la instalación queda en `instalacion.log` e `instalacion_error.txt`.
- **Mac:** lo que Ónix escribe antes de abrir su log queda en `~/.onix/onix-mac.out`.
- **Nube:** `~/onix/onix.log`, y `sudo /usr/local/sbin/onix-admin estado` para ver qué servicios están arriba. Desde Windows, `nube\LOG_NUBE.bat`.
- **Por voz:** si Ónix se cerró por un error, se vuelve a abrir sola y te avisa en la app (si truena 3 veces en 30 segundos, se queda cerrada). «¿Por qué te cerraste?» te dice qué pasó.

## Instalación

**«No se pudo instalar Python 3.12» (Windows).** Instálalo desde python.org (la versión 3.12, con «Add to PATH» palomeado) y vuelve a correr `INSTALAR.bat`.

**«No se pudieron instalar las librerías».** Casi siempre es el internet o un antivirus. Vuelve a correr el instalador: lo que ya quedó, lo deja.

**«Falta Homebrew» (Mac).** Instálalo desde https://brew.sh y vuelve a correr `bash INSTALAR_MAC.command`.

**No bajó el modelo de voz.** Ónix lo vuelve a intentar al abrir. Si sigue sin oírte decir «Ónix», revisa que exista la carpeta `modelos/vosk-es` y vuelve a correr el instalador.

**Falta un módulo (`No module named ...`).** Instálalo en el entorno de Ónix y reinicia. Por ejemplo, para `fitz` (lo usan los mapas mentales en Word):

```bash
cd ~/dev/onix
.venv/bin/pip install pymupdf
bash REINICIAR_MAC.command
```

## Claude

**«Todavía no conectas tu Claude».** Te lo dice la nube cuando no tiene con qué pensar. Inicia sesión con `claude` en el servidor o pega tu token o tu API key en la app, en **Ajustes › Tu cuenta de Claude** ([guía 2, paso 5](2-nube-propia.md#paso-5-claude-en-la-nube)).

**«No encontré Claude Code instalado».** Instala Claude Code ([guía 1](1-compu.md#1-conecta-tu-claude)) y abre una terminal nueva.

**El uso de Claude no se actualiza en la isla.** En el log sale `HTTP 401 ... token has expired` o `403 ... OAuth authentication is currently not allowed for this organization`. Venció tu sesión de Claude Code, o iniciaste con una cuenta de organización (la de tu escuela, por ejemplo) que no lo permite. Vuelve a entrar con tu cuenta personal:

```bash
cd ~
claude
```

Adentro escribe `/login`, entra con tu cuenta y luego `/exit`.

**Se acabaron los créditos de la API o la llave no sirve.** Ónix regresa sola a tu sesión de Claude Code por unas horas y te avisa una vez. Revisa en la Console que la llave exista y que tenga saldo.

## Voz y atajos

**El atajo abre Claude en vez de Ónix (Windows).** Ctrl + Alt + Espacio también es el atajo de la app de escritorio de Claude, y ella lo toma primero. Usa **F13** o **Ctrl + Alt + Shift + J**, que también escucha Ónix, o cambia `atajo` en `config.json`. Si tu teclado tiene una tecla de macro, prográmala para que mande una de esas dos.

**En la Mac no funciona ningún atajo.** Prende Ónix en **Privacidad y seguridad › Monitoreo de entrada** y en **Accesibilidad**, y reinicia Ónix. En el log debe salir `Atajo en la Mac: f13`.

**Te corta cuando hablas pausado.** Sube `silencio_fin` en `config.json` (por ejemplo a `1.0`).

**Le hace caso a la plática del cuarto o a la tele.** En **Ajustes › General**, **Registrar mi voz** (5 frases, en un lugar callado) y luego prende **Solo mi voz**. Deja `filtrar_ruido` en `true`: lo que no suena a orden no se manda a Claude y la isla dice «No te entendí».

**No habla.** Revisa `habla` (en `callado` no dice nada) y tu internet: las voces de Microsoft lo necesitan. Sin internet usa Piper, si se pudo instalar.

## Mac

**Ónix no ve tu pantalla.** El log dice `sin permiso de grabación de pantalla`. Prende Ónix en **Privacidad y seguridad › Grabación de pantalla y audio**. macOS la cierra al darle el permiso; ábrela otra vez con `bash REINICIAR_MAC.command`.

**Las teclas no llegan cuando usa tu compu.** Prende Ónix en **Accesibilidad**. Si solo fallan atajos con puntuación como `cmd+,`, prende también **Automatización › Ónix › System Events**.

**Después de darle un permiso, Ónix no vuelve a abrir.** Corre `bash REINICIAR_MAC.command` o dale doble clic a `Ónix.app` en `~/Applications`. Si `Ónix.app` dejó de servir (por ejemplo, después de actualizar Python con Homebrew), ese mismo script la rehace o regresa a arrancar con Python.

**Las alarmas no sonaron porque la Mac se durmió.** Mientras Ónix está abierta, la Mac no se duerme sola (la pantalla sí se apaga). Una MacBook con la tapa cerrada se duerme igual: para eso, deja otra compu o tu nube de relevo.

## Navegador

**Ónix usa tu compu en vez del navegador y la web va lenta.** En el log sale `Navegador: esperando la extensión en 127.0.0.1:8767` y nunca `Extensión de Ónix conectada`. La extensión está apagada, quitada o en otro perfil del navegador: en `chrome://extensions` revisa que «Ónix» esté prendida, o cárgala otra vez desde la carpeta `extension` ([guía 1](1-compu.md#7-la-extensión-del-navegador)).

**«Para navegar por ti necesito Chrome o Brave instalado».** No hay Chrome, Brave ni Edge en tu compu. Instala uno.

## Spotify

**No busca canciones.** El log dice `Spotify /search 403: Insufficient client scope`. En Ajustes, desconecta Spotify y vuelve a conectarlo para que pida los permisos nuevos.

## App del cel y nube

**La app no abre.** Revisa en este orden: que la dirección sea la tuya (`https://onix.tu-dominio.com`); que tu dominio diga **Active** en Cloudflare; y en la nube, que el panel y el túnel estén arriba:

```bash
cd ~/onix
sudo /usr/local/sbin/onix-admin estado
systemctl is-active cloudflared
curl -fsS http://127.0.0.1:8780/salud
```

Si `curl` contesta pero la dirección no abre, el problema es el túnel: vuelve a correr `bash ~/onix/nube/publicar_cloudflare.sh onix.tu-dominio.com` (lo que ya está no se repite). Si Cloudflare enseña su página de error 502 o 1033, el túnel está pero no llega al panel o `cloudflared` está apagado: `sudo systemctl restart cloudflared onix-nube`. Si ya hiciste el paso 10.4 de la guía 2, lo que lleva `sudo` (salvo `onix-admin`) córrelo entrando como `dueno`, o regresa los permisos un rato con `sudo /usr/local/sbin/onix-seguridad abrir 30` desde `dueno`.

**El túnel quedó puesto pero `https://onix.tu-dominio.com` todavía no abre.** El DNS tarda: espera unos minutos y vuelve a intentar. Si acabas de cambiar los *nameservers* de tu dominio, puede tardar unas horas hasta que Cloudflare lo marque como **Active**. Mientras, revisa que el subdominio no tenga otro registro DNS escrito a mano en Cloudflare: el script lo reemplaza, pero si lo pusiste después, bórralo y vuelve a correr el script.

**«Para entrar desde internet activa primero tu app autenticadora».** Desde internet tu nube pide contraseña y código, y todavía no activas el código. En la nube:

```bash
cd ~
sudo -u onix python3 /opt/onix-nube/totp.py activar && sudo systemctl restart onix-nube
```

Si ya le quitaste a Ónix el poder de administrador (guía 2, paso 10.4), corre eso entrando como `dueno`. Escanea el QR con tu app autenticadora y vuelve a entrar ([guía 2, paso 7](2-nube-propia.md#paso-7-activa-tu-app-autenticadora)).

**«Ese código no es o ya venció».** Escribe el código que sale en ese momento en tu app (cambia cada 30 segundos, y cada código sirve una sola vez). Si nunca pasa, revisa la hora de tu cel: tiene que estar en automático (en iPhone, **Configuración › General › Fecha y hora › Ajustar automáticamente**; en Android, en **Fecha y hora**). Si la hora del servidor también estuviera mal, en la nube `timedatectl` te dice si está sincronizada. Si perdiste tu app o cambiaste de cel, vuelve a correr `totp.py activar` y escanea el QR nuevo.

**La app da «Error 502» justo después de actualizar la nube.** Si `curl -fsS http://127.0.0.1:8780/salud` en la nube contesta bien, casi siempre el `onix-admin` de la nube es viejo y no copió los archivos nuevos del panel. Ponlo como dice la [guía 2](2-nube-propia.md#actualizar-tu-nube) y corre `sudo /usr/local/sbin/onix-admin panel`. Si una actualización del panel salió mal, `sudo /usr/local/sbin/onix-admin panel-regresar` regresa el de antes.

**La app dice que tu compu está apagada y sí está prendida.** Revisa que esa compu esté conectada (en Ónix, **Ajustes › General › Mi nube** dice «Conectada a» y tu dirección) y reiníciala. Una compu que despertó sola (el mantenimiento de Windows, Power Nap en la Mac) no cuenta como prendida hasta que alguien la usa o lleva 10 minutos despierta; en Windows, `powercfg /waketimers` dice qué la despierta.

**Tu compu no se conecta con el código.** El código sirve una vez y dura 15 minutos: pide otro en la app (**Ajustes › Tus compus › Agregar compu**). En Ajustes de Ónix la dirección va sin `https://` (`onix.tu-dominio.com`); en `VINCULAR_COMPU` puedes ponerla completa. Revisa que esa dirección abra en el navegador de tu compu.

**Te quedaste fuera de SSH después de poner el firewall.** Si no lo confirmaste, espera 10 minutos: se quita solo. Lo mismo con `onix-seguridad cerrar`: sin confirmar, a los 15 minutos regresa como estaba.

**Oracle borró tu máquina.** Pasa al acabarse la prueba gratis si la máquina no era Always Free, o si Oracle la vio sin uso varios días. El disco de arranque sí es Always Free y se queda, con todo. Crea una máquina `VM.Standard.A1.Flex` de 2 OCPU y 12 GB que arranque con ese disco: **Create instance › Change image › Boot volumes** y escoge el tuyo. Si Oracle dice **Out of capacity**, `bash nube/REVIVIR_EN_ORACLE.command` (desde la Mac, con `oci-cli` y tu llave de API de Oracle en `~/.oci/config`) la vuelve a pedir cada 90 segundos hasta que sale. Si la IP pública cambió, actualiza `~/.onix/nube_host` en tus compus y vuelve a correr `bash ~/onix/nube/instalar_wireguard.sh` para el Pin. El túnel de Cloudflare y el `.onion` regresan solos, porque sus llaves viven en el disco, y tu app sigue en la misma dirección.

**«Tor no está prendido en esta compu».** Solo aplica si tu nube va por `.onion`. Instala Tor (`brew install tor`) y revisa con `bash TOR_MAC.command estado`. Para regresar a la ruta normal: `bash TOR_MAC.command apagar`.

## Pin

**El Pin no encuentra tu compu.** Revisa que el puente esté prendido (**Ajustes › Extras › Ónix Pin**, y reiniciar Ónix), que tu compu y el Pin estén en la misma red de 2.4 GHz y, en Windows, que el firewall deje pasar el TCP 8766 y el UDP 8769 en redes privadas ([guía 4](4-pin.md#antes)).

**El iPhone dice «No se puede conectar a la red» con `Onix-XXXX`.** Con firmware viejo, el Pin seguía buscando tu Wi-Fi anterior mientras tenía prendida su propia red, y la red saltaba de canal. Cárgale el firmware 0.9.10 o más nuevo por cable.

**La pantalla tiene rayas de colores o una mancha blanca.** La GC9A01 se rompió por presión (el vidrio o su tira). Pruébala fuera de la caja; si sigue igual, cámbiala. Al meterla, agárrala de la placa, sin empujar el vidrio ni doblar la tira.

**Las carátulas pasan al revés al girar la corona.** En el Pin: **Configuración › Invertir perilla**.

**La corona no cambia el volumen de la Mac.** El log dice `macOS no me dijo el volumen`. Si el sonido sale por un monitor (HDMI o DisplayPort), macOS no tiene control de volumen para esa salida. Usa bocinas o audífonos conectados a la Mac, o sube el volumen en el monitor.

**«Ónix Pin: apagado aquí (en tu config.json no viene el Pin activo con su token)».** Tu `config.json` perdió el Pin. Prende otra vez el puente en Ajustes y vuelve a conectar el Pin desde la app con un código nuevo.

## Avisos que no son fallas

- `Isla: la ventana se trabó 150-500 ms` unos 30 segundos después de arrancar: es la ventana de Ajustes armándose. Pasa una vez por arranque.
- `Pin: el firmware no compiló` seguido de `firmware compilado` al minuto: Ónix compiló a media edición del código.
- `Puente: token equivocado ... sin X-Onix-Token`: algo en tu red tocó el puerto del Pin sin llave (un Pin con firmware viejo o un escáner). Se rechaza.
- `Pin: no pude abrir el puerto ... Address already in use`: había dos Ónix abriendo a la vez; la segunda se cierra sola.

Si encontraste una falla que no está aquí, abre un issue en GitHub con las líneas del log (sin tokens ni datos tuyos) y qué estabas haciendo.

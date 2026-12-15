*[English](../guides/1-computer.md)*

# 1. Ónix en tu compu

Esta guía instala Ónix en Windows o en una Mac. En Linux de escritorio no hay instalador: Linux es donde corre la nube ([guía 2](2-nube-propia.md)).

Lo que vas a tener al final: la isla arriba de tu pantalla, que arranca sola al iniciar sesión, te escucha cuando dices «Ónix» y piensa con tu cuenta de Claude.

## 1. Conecta tu Claude

El cerebro de Ónix corre sobre Claude con el Claude Agent SDK. Lo conectas de una de estas formas.

### Con tu cuenta de Claude (lo normal)

Ónix piensa con tu plan de Claude (Pro o Max) y no te cobra nada aparte. Primero instala Claude Code.

En la Mac, en la Terminal:

```bash
cd ~
curl -fsSL https://claude.ai/install.sh | bash
```

En Windows, en PowerShell:

```powershell
cd $HOME
irm https://claude.ai/install.ps1 | iex
```

Cierra la terminal, ábrela otra vez y corre `claude`. Escoge «Claude account with subscription», entra con tu cuenta en el navegador que se abre y autoriza. Para salir escribe `/exit`.

```bash
cd ~
claude
```

Con eso Ónix usa esa sesión para pensar y para enseñarte en la isla cuánto uso de tu plan te queda.

### Con tu propia API key

Si prefieres pagar por uso, crea una llave en https://console.anthropic.com/settings/keys (empieza con `sk-ant-api`) y pégala en Ónix: **Ajustes › Cuenta › Claude › API key**. También la puedes poner directo en `config.json` como `"api_key"` ([guía 5](5-configuracion.md)), o desde la app del cel en **Ajustes › Tu cuenta de Claude**.

Cómo se comporta con llave:

- Con la llave puesta, el chat, las tareas y los resúmenes van por la API. Si se acaban los créditos o la llave no sirve, Ónix regresa solo a tu sesión de Claude Code unas horas y te avisa.
- Con `"api_key_en_tareas": false` en `config.json`, los trabajos largos (documentos, tareas con Opus) se quedan con tu plan y solo lo demás va por la API.
- En ese mismo campo también acepta el token que da `claude setup-token` (empieza con `sk-ant-oat`): ahí Ónix lo toma como tu plan, no como API.

Aunque uses llave, si iniciaste sesión en Claude Code la isla sigue enseñando el uso de tu plan.

## 2. Baja el código

Pon Ónix en una carpeta que se llame `onix`. En Windows usa `C:\dev\onix`: en el Escritorio o en una carpeta de OneDrive se vuelve lenta. Los scripts de la nube empaquetan la carpeta por su nombre, así que no le cambies el nombre.

En Windows, si no tienes git:

```powershell
cd $HOME
winget install --id Git.Git -e
```

Luego, en una ventana nueva de PowerShell:

```powershell
cd $HOME
New-Item -ItemType Directory -Force C:\dev | Out-Null
git clone https://github.com/GAMX-28/onix-open.git C:\dev\onix
```

En la Mac:

```bash
cd ~
mkdir -p ~/dev
git clone https://github.com/GAMX-28/onix-open.git ~/dev/onix
```

Si prefieres bajar el ZIP desde GitHub, descomprímelo y renombra la carpeta (sale como `onix-main`) a `onix`.

## 3. Instala

### Windows

Doble clic en `INSTALAR.bat`, o desde PowerShell:

```powershell
cd C:\dev\onix
.\INSTALAR.bat
```

Lo que hace, en orden, y sin preguntarte nada:

1. Instala Python 3.12 con winget si no lo tienes.
2. Crea su entorno en `.venv` e instala las librerías con versión exacta (`requirements.lock`, con hash; si no aplica en tu compu, `requirements.txt`).
3. Baja el modelo de voz en español para oír «Ónix» (Vosk, unos 40 MB) a `modelos\vosk-es`.
4. Prepara Whisper (ver abajo).
5. Instala los avisos de Claude Code (hooks y barra de estado en `%USERPROFILE%\.claude\settings.json`; antes hace un respaldo con fecha).
6. Conecta Ónix como conector (MCP) de Claude de escritorio y de Claude Code.
7. Pone un acceso en Inicio para que arranque sola al iniciar sesión y la abre.

Lo que pasa queda en `instalacion.log`; si algo falla, el motivo queda en `instalacion_error.txt`. La primera vez tarda unos minutos por las descargas.

### Mac

Necesitas Homebrew (https://brew.sh). Luego:

```bash
cd ~/dev/onix
bash INSTALAR_MAC.command
```

También puedes darle doble clic en el Finder. Lo que hace:

1. Instala Python 3.12, `portaudio` y `ffmpeg` con Homebrew si faltan.
2. Crea `.venv` e instala las librerías (más `pyobjc` para la Mac). Intenta instalar Piper, la voz sin internet; si no se puede, usa la voz de la Mac.
3. Baja el modelo de voz en español (Vosk) y prepara Whisper.
4. Si en tu carpeta de Descargas hay un `config.json`, `contactos.json` o `nube_conexion.json` (por ejemplo, los que traes de otra compu tuya), los mueve a la carpeta de Ónix con permisos solo para tu usuario. Si no hay, no pasa nada.
5. Instala los avisos de Claude Code.
6. Deja a Ónix como servicio de tu sesión (`~/Library/LaunchAgents/mx.gamz.onix.plist`): arranca al iniciar sesión y se vuelve a levantar si se cierra por un error.
7. Arma `~/Applications/Ónix.app`, para que en el Dock y en los permisos salga «Ónix» y no «Python».

Se puede correr las veces que quieras: lo que ya está, lo deja.

**Si la Mac es tu única compu o la principal:** de fábrica una Mac arranca como «otra compu» (de respaldo de una PC). Apágalo en **Ajustes › General › Esta es mi otra compu**, o pon `"segunda_compu": false` en `config.json`, y reinicia Ónix.

## 4. Modelos de voz y Whisper

Todo esto se baja solo durante la instalación. Lo prepara `preparar.py`, que puedes volver a correr cuando quieras:

| Qué | Para qué | Tamaño |
| --- | --- | --- |
| Vosk `vosk-model-small-es-0.42` | Oír la palabra «Ónix» | unos 40 MB |
| Whisper `large-v3-turbo` | Transcribir lo que dices, si tienes tarjeta NVIDIA | lo baja Whisper la primera vez |
| Whisper `small` | Lo mismo, en el procesador (sin NVIDIA, y en la Mac) | lo baja Whisper la primera vez |
| Librerías de GPU de NVIDIA | Que Whisper use tu tarjeta | unos 1 GB, solo con NVIDIA |
| Modelo de hablante | «Solo mi voz» | 13 MB |

Para forzar otro modelo de Whisper, pon `"modelo_whisper"` en `config.json` (`base`, `small` o `medium`) y vuelve a prepararlo.

En Windows:

```powershell
cd C:\dev\onix
.venv\Scripts\python.exe preparar.py
```

En la Mac:

```bash
cd ~/dev/onix
.venv/bin/python preparar.py
```

La voz con que te contesta es de Microsoft (Dalia o Jorge) y necesita internet. Si pones una clave de Azure Speech, usa esa ([guía 5](5-configuracion.md)); sin internet, usa Piper.

## 5. Primer arranque

Al terminar, la isla aparece arriba al centro. Para hablarle:

- Di **«Ónix»** y tu orden, de corrido o con pausa: «Ónix, abre YouTube».
- O usa el atajo: en Windows **Ctrl + Alt + Espacio** (también **F13** y **Ctrl + Alt + Shift + J**, por si la app de Claude te gana el primero); en la Mac **Control + Option + Espacio** o **F13**.
- O pasa el mouse por la isla y escríbele.

Otros atajos: **Ctrl + Alt + O** (en la Mac, Control + Option + O) abre Ajustes, **Ctrl + Alt + M** marca un momento de la grabación y **Ctrl + Alt + I** trae la isla al frente. Ajustes también se abre desde el ícono de Ónix (junto al reloj en Windows, en la barra de menú en la Mac).

La gomita cambia de color: morada en reposo, azul cuando te escucha, verde cuando algo salió bien, amarilla cuando Claude Code te necesita y roja si algo falló. Lo sensible (instalar, borrar, archivos fuera de tus carpetas, llaves o dinero) te sale con **Permitir / Negar**; si no contestas en 5 minutos, cuenta como «no».

Para que Ónix le mande WhatsApp a alguien por su nombre, llena `contactos.json` ([guía 5](5-configuracion.md)).

## 6. Permisos de la Mac

La primera vez macOS te pide permisos. Dáselos a «Ónix» (o a «Python», si no se armó `Ónix.app`) en **Ajustes del Sistema › Privacidad y seguridad**:

| Permiso | Para qué |
| --- | --- |
| Micrófono | Oírte. macOS lo pide solo la primera vez |
| Accesibilidad | Teclear, dar clics y usar tu compu cuando se lo pides |
| Grabación de pantalla y audio | Ver tu pantalla («explícame esto», «copia el texto de aquí») |
| Monitoreo de entrada | Los atajos de teclado globales |
| Automatización › System Events | Algunas teclas con puntuación (`cmd+,`, `cmd++`) |

macOS cierra Ónix cuando le das Grabación de pantalla. Ábrela otra vez:

```bash
cd ~/dev/onix
bash REINICIAR_MAC.command
```

Si tu teclado no tiene F13, con Karabiner-Elements puedes mandar otra tecla (por ejemplo Impr Pant) como F13.

## 7. La extensión del navegador

Con la extensión, Ónix abre lo que le pidas en tu propia ventana, con tus sesiones, y da clics y teclea mientras lo ves. Sin ella, la tarea web se hace moviendo el mouse en tu navegador, que es más lento.

1. En Chrome abre `chrome://extensions` (en Brave `brave://extensions`, en Edge `edge://extensions`).
2. Prende **Modo de desarrollador** (arriba a la derecha).
3. **Cargar descomprimida** y escoge la carpeta `extension` dentro de tu carpeta de Ónix.

La extensión solo habla con Ónix en tu propia compu (`127.0.0.1`). Mientras da clics sale arriba el aviso de que «Ónix» está depurando el navegador; es normal y se quita solo. Antes de pagar, poner contraseñas, borrar o mandar algo, te pregunta.

## 8. Conéctala con tu nube (opcional)

Si montaste tu nube ([guía 2](2-nube-propia.md)), tu compu se conecta con ella por HTTPS, con tu dirección (`https://onix.tu-dominio.com`) y un código de la app. No hay que instalar nada más: ni VPN ni Tailscale. Los pasos están en la [guía 2, paso 9](2-nube-propia.md#paso-9-conecta-tu-compu-con-tu-nube).

## 9. Opcionales

- **`INSTALAR_VIDEO.bat` / `INSTALAR_VIDEO.command`:** las herramientas para editar video (ffmpeg, OpenCV y otras).
- **`CONSTRUIR_EXE.bat`:** arma `Onix.exe` con PyInstaller, para que en Windows salga con su nombre e ícono.
- **`INSTALAR_ENCIMA.bat`:** pone la isla encima de todo, incluso de lo que otras apps dejan siempre visible. Windows te pide permiso una vez.
- **Ónix Lite (`lite/`):** solo la isla con tu uso de Claude y tus sesiones de Claude Code, sin micrófono ni nube. Se instala con `lite/INSTALAR_LITE.bat` o `lite/INSTALAR_LITE.command`.

## 10. Actualizar

En Windows (`ACTUALIZAR.bat` instala lo que falte, vuelve a preparar Whisper y los avisos, y reinicia Ónix):

```powershell
cd C:\dev\onix
git pull
.\ACTUALIZAR.bat
```

En la Mac (el instalador se puede correr encima y al final reinicia Ónix):

```bash
cd ~/dev/onix
git pull
bash INSTALAR_MAC.command
```

Si solo cambiaste algo de `config.json`, basta con reiniciar: `REINICIAR.bat` en Windows o `bash REINICIAR_MAC.command` en la Mac.

## 11. Quitarla

En Windows, clic derecho en el ícono › **Cerrar Ónix**, y luego:

```powershell
cd C:\dev\onix
.venv\Scripts\python.exe instalar_mcp.py --quitar
.\QUITAR.bat
```

`QUITAR.bat` cierra Ónix, quita sus avisos de Claude Code (tus otros hooks se quedan), el arranque automático y sus accesos directos. Si usaste `INSTALAR_ENCIMA.bat`, corre también `QUITAR_ENCIMA.bat`. Después borra la carpeta.

En la Mac:

```bash
cd ~/dev/onix
launchctl bootout gui/$(id -u)/mx.gamz.onix
rm -f ~/Library/LaunchAgents/mx.gamz.onix.plist
.venv/bin/python instalar_hooks.py --quitar
.venv/bin/python instalar_mcp.py --quitar
rm -rf ~/Applications/Ónix.app
```

Después borra la carpeta `~/dev/onix`. Tu memoria, las frases aprendidas y otros datos viven en la carpeta `.onix` de tu usuario (`%USERPROFILE%\.onix` en Windows, `~/.onix` en la Mac); bórrala también si no quieres dejar nada.

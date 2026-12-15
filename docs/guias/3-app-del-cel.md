*[English](../guides/3-phone-app.md)*

# 3. La app del cel

La app del cel es una página web instalable (PWA) que sirve tu propia nube. No se baja de ninguna tienda y no hay que instalar nada más en el cel: la abres en el navegador, la agregas a tu pantalla de inicio y desde ahí se abre como cualquier app. El código está en `app_cel/` y ya compilado en `nube/app.html`.

Antes necesitas:

- Tu nube andando y abierta con tu dominio ([guía 2](2-nube-propia.md), pasos 6 y 7).
- Tu dirección: `https://onix.tu-dominio.com`.
- Tu contraseña: la `clave_panel` de `/opt/onix-nube/nube.json`.
- Tu app autenticadora con la cuenta de Ónix ya agregada (guía 2, paso 7). Cada vez que entras desde internet te pide el código de 6 dígitos que sale ahí.

## Abrirla e instalarla

### iPhone

1. Abre `https://onix.tu-dominio.com` en **Safari** (no en Chrome: en iPhone solo Safari la deja como app).
2. Entra con tu contraseña y el código de tu app autenticadora. La sesión dura 180 días en ese cel.
3. Toca **Compartir** (el cuadrito con la flecha) › **Agregar a pantalla de inicio** › **Agregar**.
4. Ciérrala y ábrela desde el ícono nuevo. Desde ahí ya se comporta como app y puede mandarte notificaciones.

### Android

1. Abre `https://onix.tu-dominio.com` en **Chrome** y entra con tu contraseña y el código de tu app autenticadora.
2. En el menú de los tres puntitos, toca **Agregar a la pantalla principal** (o **Instalar app**, según tu versión).
3. Ábrela desde el ícono.

### En tu compu

Abre la misma dirección en Chrome o Edge y entra igual. A la derecha de la barra de dirección sale el ícono de instalar (una pantallita con flecha). Te queda como app en el menú Inicio o en el Launchpad.

## La primera vez

La primera vez que entras sale una bienvenida de unas cuantas pantallas: cómo te llamas, tu ciudad (para el clima), el nombre de tu asistente, cómo te habla (respetuoso, casual o de compas) y con qué voz. Cada respuesta se guarda al seguir y todo se cambia después en **Ajustes**.

Si en algún paso te ofrece bajar el instalador para tu compu, sáltalo: en una instalación propia la compu se instala desde el repo ([guía 1](1-compu.md)) y se conecta con un código (abajo).

## Conectarla con tu Ónix

La app ya es tu Ónix: habla con tu nube, y tu nube le pasa lo que le pides a la compu que esté prendida. Lo que falta conectar:

- **Tu compu.** En **Ajustes › Tus compus › Agregar compu** pide un código de 6 números y ponlo en tu compu, en Ónix › **Ajustes › Cuenta** o **General › Mi nube**, junto con tu dirección sin `https://`. Tu compu habla con tu nube por HTTPS, sin instalar nada más. Los pasos completos están en la [guía 2, paso 9](2-nube-propia.md#paso-9-conecta-tu-compu-con-tu-nube).
- **Tu Claude para la nube.** Si no iniciaste sesión en Claude Code dentro del servidor, ve a **Ajustes › Tu cuenta de Claude** y pega el token de `claude setup-token` (empieza con `sk-ant-oat01-`) o una API key. Sin eso, cuando todas tus compus están apagadas la nube no tiene con qué pensar y te lo dice.
- **Los avisos.** En **Ajustes › Avisos**, prende **Avisos en este cel** y toca **Probar un aviso**. En iPhone solo funciona si abriste la app desde el ícono de inicio.

Las claves que pegas en la app (Pushover, Gmail, Calendar, Canvas, Spotify, Azure, tu Claude) van en un solo sentido: el cel las manda y Ónix las guarda; nunca regresan al cel, la app solo sabe si ya hay una puesta. Tus compus las reciben solas en unos minutos.

## Qué puedes hacer

Abajo hay seis pestañas:

| Pestaña | Qué hay |
| --- | --- |
| **Inicio** | Lo que te manda Ónix sin que se lo pidas: permisos con **Permitir** y **Negar**, alarmas sonando con **Ya** y **10 min más**, «Te mandé» (los archivos, capturas, PDFs y audios que le pides «al cel», se borran a los 7 días), avisos de Claude Code y de tus entregas, y tus Mensajes |
| **Grabaciones** | Tus clases y juntas grabadas (desde la compu, el Pin o el cel), con su transcripción, sus notas y para bajarlas en Word o PDF |
| **Pin** | Conectar un Pin, escoger sus carátulas y su orden, y el Walkie (notas de voz de Pin a Pin) |
| **Tu vida** | Gastos y presupuesto, comida, salud, hábitos, recordatorios y notas |
| **Ónix** | El chat: le escribes o le hablas igual que a la isla. Contesta la primera de tus compus que esté prendida o, si no hay ninguna, tu nube |
| **Ajustes** | Tu asistente y su voz, tus claves, avisos, **Tus compus** (orden, reiniciar, actualizar, quitar), el Pin y opciones de la app |

Algunas cosas que conviene prender:

- **Permisos de Claude Code al cel.** Si una sesión de Claude Code te pide permiso y llevas 2 minutos sin tocar la compu, te llega a la app con **Permitir** y **Negar**. Se cambia en Ónix, **Ajustes › General** (2 minutos, 5 o nunca). Para que funcione estando fuera, la compu tiene que estar prendida y sin suspenderse.
- **Resumen del día.** Cada mañana (7:30 de fábrica) te llega el clima, tus pendientes y cómo vas de Claude. La hora se cambia en Ónix, **Ajustes › Rutinas**.
- **Alarmas que suenan de verdad.** Las notificaciones de la app son normales. Para que una alarma suene aunque tengas el cel en silencio, usa Pushover en iPhone o ntfy en Android ([guía 5](5-configuracion.md#alarmas-en-tu-cel-pushover-o-ntfy)).

## Si cambias el código de la app

La app se arma con React y Vite en un solo archivo (`dist/index.html`). Para compilarla y probarla con datos de ejemplo, sin tocar nada real:

```bash
cd ~/dev/onix/app_cel
npm install
npm run build
python3 falso.py
```

Y abre http://127.0.0.1:8790. Cuando quede, ponla donde la sirve tu nube:

```bash
cd ~/dev/onix/app_cel
cp dist/index.html ../nube/app.html
```

Luego sube el cambio a tu nube y corre `sudo /usr/local/sbin/onix-admin panel` allá ([guía 2](2-nube-propia.md#actualizar-tu-nube)). Antes de tocar cualquier pantalla, lee [docs/DESIGN.md](../DESIGN.md).

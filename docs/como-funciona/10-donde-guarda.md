*[English](../how-it-works/10-donde-guarda.md)*

# Dónde guarda cada cosa

*Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77».*

Ónix solo abre servidores en la propia compu (127.0.0.1), salvo el puente del Pin, que escucha en tu red para que el Pin lo encuentre (en una PC de cliente sin Pin, también solo en 127.0.0.1). En la nube, todo lo que no es WireGuard escucha adentro del servidor y se llega por Tailscale o por el túnel de Cloudflare.

| Puerto | Quién escucha | Para qué |
| --- | --- | --- |
| 8765 | app.py (`ServidorHooks`), PC y Mac | Hooks, permisos y barra de estado de Claude Code; login de Spotify |
| 8766 | nucleo/pin.py | El Pin (`/pin/*`, `X-Onix-Token`) y la app (`/cel/*`, solo desde Tailscale o la misma compu) |
| 8767 | nucleo/navegador.py | La extensión de Ónix en tu Brave o Chrome |
| 8768 | nucleo/biblioteca_web.py | La página de Grabaciones |
| 8769 (UDP) | nucleo/pin.py | «ONIX?»: el Pin pregunta en la red y la compu contesta con su puerto |
| 8770 | nube/walkie_hub.py | El conmutador del Walkie, solo en 127.0.0.1 |
| 8780 (y 8443 por Tailscale) | nube/servidor.py | Tu app, tu panel, latidos, descargas, túnel PC y conector MCP |
| 8700 (9143 por Tailscale) | nube/portal.py | El portal de cuentas de GAMZ |
| 9000, 9010, 9020 y así | servidor.py de cada cliente | Cuatro seguidos por cliente: app, puente, grabaciones y navegador |
| 51820 (UDP) | WireGuard en la nube | El túnel del Pin; el único puerto que Oracle deja pasar desde internet |
| 127.0.0.2 y 127.0.0.3 | nucleo/tunel_pc.py (nube) | Los relevos «tu PC» y «tu otra compu» del túnel de los clientes |

| Archivo o carpeta | Qué tiene |
| --- | --- |
| config.json (carpeta de Ónix) | Tus ajustes y llaves: no se comparte. En la PC de un cliente la carpeta es `%LOCALAPPDATA%\Onix`; en la Mac, donde pusiste Ónix, con permisos 600. Las pruebas nunca lo tocan: desde la 5.74 guardan en la carpeta temporal de `ONIX_DATOS_PRUEBAS` (`nucleo/rutas.py`) |
| config.defaults.json | Los valores de fábrica |
| contactos.json | Nombre y número de WhatsApp |
| nube_conexion.json | La dirección de tu nube y su token. Solo tu usuario lo puede leer. En la Mac es lo que permite el relevo |
| onix.log | Todo lo que pasa, con tiempos; rota a 2 MB con 2 respaldos. Lo primero que hay que revisar |
| eventos.db | Las órdenes y quién las resolvió, hasta que suben a la nube |
| actualizacion.log, onix-actualizacion.zip | La última actualización y la versión nueva esperando |
| ~/.onix/ | Memoria, plática, frases aprendidas, recordatorios, voces (`voces.json`: huellas, no audio), vocabulario, pendientes de la app, `spotify.json` (el permiso de Spotify), `avisos_uso.json`, `latido_pc.json`, `congelado.txt` (dónde estaba cada hilo si se trabó), `vigilante.log` |
| ~/.onix/pin/ | Imágenes y audios que Ónix le prepara al Pin, portadas de álbum (se quedan las últimas 40) y MP3 del Walkie |
| ~/.onix/relevo.json (Mac) | Cuándo mandó la Mac su último latido como «pc» |
| ~/.onix/onix.lock (Mac) | El candado de una sola Ónix (con el PID adentro) |
| ~/.onix/onix-mac.out (Mac) | La salida cruda del proceso bajo launchd |
| ~/Library/LaunchAgents/mx.gamz.onix.plist (Mac) | El LaunchAgent |
| Escritorio/Ónix/ | Clases y juntas, Gastos.xlsx, Horas.xlsx, textos copiados |
| Administrador de credenciales de Windows | Contraseña de app de Gmail, token de Hugging Face, contraseñas de cuentas que crea Ónix. Nunca en config.json |
| Nube: nube/nube.json y ~/.onix/wg.json | Token de tu nube, claves del panel, del widget y del MCP; lo público del túnel del Pin. Solo los lee el usuario del servidor (600) |
| Nube: nube.db | Eventos, `latidos` (uno por dispositivo: pc, segunda, nube), lo compartido (por ejemplo, qué aviso de uso ya salió) y los trabajos de la app |
| Nube: /opt/onix/ | El servidor de clientes: código compartido, entorno de Python, instalador y descargas, secretos de GAMZ (solo root) y cuentas.db del portal |

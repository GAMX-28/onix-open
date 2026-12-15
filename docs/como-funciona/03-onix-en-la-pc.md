*[English](../how-it-works/03-onix-en-la-pc.md)*

# Ónix en la PC: el arranque

*Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77».*

Todo arranca en `app.py` (7,103 líneas, `VERSION = "5.77"`). Es una app de escritorio hecha con PySide6 (Qt para Python): una ventana sin bordes que flota arriba de todo, la «isla» o «gomita», y adentro una página web (`ui/index.html`, 2,446 líneas) que dibuja el slime, los textos, las tarjetas y los botones.

## Onix.exe, el lanzador (lanzador/onix.c)

En Windows no se abre `pythonw.exe` directo sino `Onix.exe`, 248 líneas de C compiladas con `lanzador/construir.sh`. Existe por dos razones: que la barra de tareas y el Administrador de tareas digan «Ónix» con su ícono y no «Python», y que el clic en el ícono responda al instante aunque Ónix ya esté abierto.

1. **¿Ya está abierto?** `OpenMutexW` busca el mutex con nombre que crea Ónix al abrir. Si existe y no es arranque con Windows (`--inicio`), hace `SetEvent("Onix_mostrar_menu")` para que el Ónix abierto enseñe sus ajustes, y sale. No carga Python, por eso es instantáneo.

2. **Se divide en dos procesos.** El primero pone `ONIX_T0` (la hora del clic, para medir el arranque), `ONIX_HIJO=1` y crea un hijo con las manijas de consola vacías (`STARTF_USESTDHANDLES`): un .bat que lo abría con la salida a un archivo dejaba ese archivo agarrado y la siguiente actualización ya no arrancaba.

3. **El hijo carga Python adentro de su propio proceso:** lee `.venv\pyvenv.cfg`, hace `LoadLibraryExW` de `python3XY.dll` y llama a `Py_Main` con `app.py`, poniendo `__PYVENV_LAUNCHER__` para que use las librerías del `.venv`. Si algo no está donde debe, cae al arranque de siempre con `pythonw.exe app.py`.

4. **El padre se queda de vigilante.** Espera al hijo con `WaitForSingleObject`. Código 0: lo cerraste o se reinició solo, se va. Otro código: espera 4 s y lo vuelve a abrir con `--reiniciar` y `ONIX_REVIVIDO=1`. Si se cae 3 veces seguidas en menos de 30 s cada una, se rinde para no entrar en un ciclo.

## Lo que hace app.py, en orden

1. **Antes de cargar Qt**, a nivel de módulo: `_tomar_candado()` crea el mutex (error 183 = ya existe). Con `--reiniciar` reintenta 24 veces cada 0.25 s (unos 6 s) a que el anterior suelte el candado. Si no lo consigue, `_pedir_menu_al_abierto()` manda el evento (o, a un Ónix viejito, un POST a 8765) y sale con 0. En la Mac el candado es `mac.tomar_candado()` con los mismos 24 × 0.25 s.

2. `_migrar_config()` sube config.json a `config_version` 10 quitando valores viejos de fábrica, y `CFG` queda como `config.defaults.json` encimado con `config.json`.

3. El log: `RotatingFileHandler` sobre `onix.log`, 2 MB por archivo y 2 respaldos, así nunca pasa de unos 6 MB.

4. `main()` crea la `QApplication` (sin cerrarse al cerrar la última ventana), el `Cerebro`, el hilo que espera el evento del menú (`_escuchar_menu`) y un `QTimer` de 10 s que escribe `~/.onix/latido_pc.json` (`vigilante.latido`). Ese latido corre en el hilo de Qt a propósito: si la isla se congela, el latido se para y el vigilante se da cuenta. En la Mac, antes de crear la `QApplication`, pide un búfer con canal alfa (`QQuickWindow.setDefaultAlphaBuffer(True)`, `setAlphaBufferSize(8)`): sin él, las orillas semitransparentes de la isla se mezclaban con negro.

5. `vigilante.lanzar()` abre un proceso aparte que revisa cada 15 s: latido parado 180 s, o el latido a la nube atorado 300 s con Ónix vivo, cierra y reabre Ónix con REINICIAR.bat; si Ónix desaparece y nadie lo reabre en 90 s, lo abre él. Da 120 s de gracia al despertar la PC y máximo 3 reinicios por hora.

6. **Abre el puerto de los hooks** (`ServidorHooks` en `127.0.0.1:8765`) con la espera de 60 × 0.5 s que se explica abajo.

7. Un hilo arregla los accesos directos y refresca la lista de apps; se crea `Escritorio\Ónix`; si lo abriste tú desde el ícono, la ventana de Ajustes sale antes que la isla (la isla tarda más en cargar Chromium).

8. Se muestra la `Isla`. En la Mac además: sin ícono en el Dock y en todos los escritorios (sección «Ónix en la Mac»).

9. `Cerebro.iniciar_servicios()` arranca en otro hilo, para que la ventana salga sin esperar: Jarvis (y 15 s después de que esté listo, el editor rápido de corregir y traducir), el oído y la voz, el puente del Pin, el latido a la nube y el atajo de teclado.

10. Cuando la página manda `{"tipo": "listo"}`, `al_arrancar()` manda la apariencia y prende los bucles de la tabla de abajo. Si la página no se conecta con Python en 25 s (`_arranque_de_respaldo`), arranca todo eso de todos modos: antes las alarmas y lo que llegaba de la app se quedaban esperando a una isla que nunca cargó.

11. A los 30 s arma escondida la ventana de Ajustes (solo con la isla cerrada; si está abierta, reintenta cada 8 s) y a los 40 s llama a `gc.freeze()`: los objetos cargados al arrancar salen de las pasadas del recolector de basura, que antes trababan la ventana unos 140 ms cada tanto.

## La espera del puerto: 60 × 0.5 s

`main()` intenta abrir `ThreadingHTTPServer(("127.0.0.1", 8765))` hasta 60 veces con 0.5 s entre una y otra: hasta 30 s. El comentario del código dice por qué: en un reinicio, el Ónix de antes puede tardar en cerrarse (Whisper soltando la memoria, hilos que terminan) y mientras tanto el puerto sigue ocupado. Antes no esperaba: un solo intento y, si fallaba, se daba por vencido.

En la Mac eso era grave. El LaunchAgent levanta a Ónix otra vez en cuanto sale con un código distinto de 0, y un reinicio pedido desde la app sale con 75. El Ónix nuevo arranca de inmediato, se encontraba el puerto ocupado, escribía «Puerto ocupado; otro Ónix debe estar abierto» y salía con 0. Con 0, launchd entiende que terminó bien y no lo vuelve a abrir (`KeepAlive` con `SuccessfulExit = false`): Ónix quedaba apagada hasta volver a iniciar sesión. Con la espera, el nuevo aguanta a que el viejo suelte el puerto.

En la Mac hay además una razón de TCP. `BaseHTTPRequestHandler` cierra cada conexión después de contestar, así que el que cierra primero es Ónix, y cada conexión que atendió (hooks y barra de estado de Claude Code) queda en TIME_WAIT del lado de Ónix unos 30 s después de cerrada. Sin `SO_REUSEADDR`, macOS y Linux no dejan hacer `bind` a ese puerto mientras quede alguna en TIME_WAIT, aunque el proceso viejo ya haya muerto: el Ónix nuevo agotaba los 30 s, se rendía y quedaba un «Python» en el Dock sin isla.

Por eso hoy `allow_reuse_address = sys.platform != "win32"`: la opción se prende en la Mac y en Linux y se apaga en Windows. En macOS y Linux `SO_REUSEADDR` solo deja reusar el puerto con conexiones viejas en TIME_WAIT; no deja que dos sockets escuchen a la vez en la misma dirección y puerto (eso sería `SO_REUSEPORT`, que no se usa), así que sigue sirviendo para saber si ya hay otro Ónix. En Windows la misma opción sí deja que un segundo proceso abra el puerto encima del primero, por eso allá va apagada. Si a los 60 intentos sigue ocupado, lo anota y sale con `os._exit(0)`: sin eso el proceso seguía vivo por sus hilos y en la Mac quedaba «Python» en el Dock.

**Un Ónix trabado al cerrar (solo Mac, arranque de launchd).** En el intento 13 (unos 6 s), si el arranque trae `--inicio`, `_quitar_onix_trabado(8765)` pregunta quién escucha con `lsof -nP -t -iTCP:8765 -sTCP:LISTEN`, revisa con `ps -o command=` que la línea de comandos tenga `app.py` u «onix» (si es otro programa, no lo toca), le manda `SIGTERM`, revisa 10 veces cada 0.3 s con `os.kill(pid, 0)` y, si sigue vivo a los 3 s, `SIGKILL`. El límite: identifica al proceso por su línea de comandos y no por el PID guardado en `~/.onix/onix.lock`; un programa ajeno con «onix» en la ruta que escuchara en 8765 también se cerraría.

## Hilos, temporizadores y colas

Ónix es un solo proceso con muchos hilos `daemon` (mueren con él) y una regla: lo que toca la ventana va en el hilo de Qt, y desde otros hilos se pide con señales (`Signal`) que Qt entrega en su propio hilo. Por eso cerrar Ónix desde otro hilo usa `puente.pedir_salir`: `QApplication.quit()` llamado desde fuera se quedaba atorado (el 16 de octubre, 3 minutos trabado), y si en 4 s no cerró, `os._exit`.

| Hilo o temporizador | Cada cuánto | Qué hace |
| --- | --- | --- |
| `Isla._cursor` (QTimer) | 30 ms | Le pasa a la página dónde está el mouse (solo si se movió), para que la mirada de la gomita lo siga |
| `Isla._mantener_arriba` (QTimer) | 1.5 s, solo Windows | `SetWindowPos(HWND_TOPMOST)` sin activar la isla; no lo hace si al frente hay un video o juego en pantalla completa |
| `Isla._revisar_latido` (QTimer) y el hilo `vigia-isla` | 100 ms y 50 ms | Si el hilo de Qt se atrasa más de 120 ms lo anota; si pasa de 220 ms, el vigía apunta la pila de ese hilo y qué hacían los demás (máximo 15 veces por arranque) |
| `vigilante.latido` (QTimer) | 10 s | Escribe `latido_pc.json` y deja el volcado de hilos por si se traba |
| `onix-nube` (`eventos.Subidor`) | Despierta cada 10 s; late cada 15 s | Latido, sube eventos de 200 en 200, relevo |
| Una orden = un hilo (`_procesar`) | Por orden | Se forman con el candado `Cerebro.ocupado` |
| `Oido` (`voz.py`) | Bloques de 30 ms | El micrófono a una `queue.Queue`; Vosk, VAD y Whisper |
| `_bucle_sesiones_claude` | 60 s | Lee el historial de Claude Code por si a los hooks se les pasó algo |
| `_vigilar_actualizaciones` | 60 s; la nube cada 30 min | ¿Hay `onix-actualizacion.zip` nuevo? ¿Tu nube tiene versión nueva? |
| `_vigilar_suspension` | 20 s | Si entre vueltas pasaron más de 90 s, la PC durmió: reconecta Jarvis |
| `_bucle_uso` | 5 min (15 si no estás) | Uso de tu plan; nunca más seguido que 3 min; con 429 espera de 4 a 10 min |
| `_bucle_canvas` | 15 min | Entregas del Tec que vencen mañana |
| `_bucle_rutinas`, `_bucle_extras` | 30 s y 60 s | Rutinas a su hora, plan de la semana, pedidos, precios, GAMZ |
| `grabaciones-nube`, `pendientes-cel` | 20 min y 5 min | Solo en la PC del dueño: grabaciones por SSH y cambios de la app |

## Las clases de app.py

| Clase | Qué hace |
| --- | --- |
| Isla | La ventana flotante (`FramelessWindowHint \| WindowStaysOnTopHint \| Tool \| NoDropShadowWindowHint`, fondo transparente, se muestra sin robar el foco; sin sombra porque en la Mac la sombra seguía a los anillos y dibujaba líneas negras). Adentro, un `QWebEngineView` con `ui/index.html`. Se acomoda en una de 8 posiciones (`colocar`) y se recorta a la forma del panel con `setMask` (`_enmascarar`) para que los clics pasen a lo que está abajo. Al cerrar, primero se encoge el panel (0.34 s) y a los 400 ms la máscara. |
| Puente | Une la página con Python por QWebChannel (el objeto se registra como `puente`). `enviar(**datos)` emite la señal `a_js` con un JSON; `desde_js(mensaje)` recibe lo que tocas, con un `tipo`: `orden`, `permiso`, `cancelar`, `alarma`, `sesion_quitar`, `color`, `medios`, `mover`, `link`, `walkie`, `actualizar`, `listo` y otros |
| _IslaPantalla | Hace las veces del Pin para la isla: tiene el mismo método `mostrar(tipo, **datos)` que el puente del Pin, pero solo deja pasar `lista`, `musica`, `dato` y `clima` y los manda a la página como `{"tipo": "tarjeta", "tipo_tj": ...}`. Los textos sueltos no, porque la respuesta ya los dice. |
| Cerebro | El centro: une el oído, las acciones, Jarvis, la agenda, el Pin, la grabadora y los avisos. Un método por cosa que sabe hacer. |
| ServidorHooks | `BaseHTTPRequestHandler` en 127.0.0.1:8765. `POST /` recibe hooks, `POST /permiso` se queda esperando tu respuesta, `GET /spotify` cierra el login de Spotify. `_de_claude_code()` exige Host 127.0.0.1 o localhost, `Content-Type: application/json`, sin `Origin` y desde 127.0.0.1: una página web no puede mandar JSON sin pedir permiso antes (CORS) ni hacerse pasar por 127.0.0.1 (DNS rebinding). Lo demás, 403. |

## Los métodos de Cerebro que más importan

- `a_la_orden(texto, origen)`: la puerta de entrada de TODA orden, venga de tu voz, del Pin, de la app o escrita en la isla. Antes de formar la orden revisa tres cosas: «reiníciate», un «sí/no» a un permiso pendiente, y «cancela» mientras trabaja (eso se atiende al instante, sin esperar el candado).

- `_procesar()` y `_procesar_real()`: deciden si la orden se resuelve sola o va a Jarvis, y dejan el evento para el panel. `_ejecutar()` corre las acciones.

- `_con_jarvis()`: le pasa la orden al cerebro con Claude y va mandando lo que contesta (isla, voz, Pin, app).

- `decir()` y `estado()`: cuándo hablar según el modo (callado, breve, platicador) y qué cara pone el slime (y los ojos del Pin).

- `_sono()`, `callar_alarma()`, `atender_aviso()`: un timer o alarma que suena, y apagarlo en todos lados.

- `hook()`, `_mandar_sesiones()`, `quitar_sesion()`: las sesiones de Claude Code en la gomita.

- `_tarjeta_pin()`, `_lista_pin()`, `_clima_ojos_pin()`: lo que le llega al Pin. `_pin_resultado(acc, r, pin)` dibuja el resultado de una orden en el Pin y, con `pin=_IslaPantalla`, el mismo resultado como tarjeta en la isla.

- `spotify_reproducir()`: primero la API con tu cuenta; sin cuenta, la canción exacta en la app de Spotify de esa compu (abajo, «Spotify sin la API»).

- `color_gomita()`, `cambiar_color()`, `aplicar_apariencia()`: tema, tamaño, cuándo se ve y el color de la gomita.

- `_bucle_uso()`, `uso_al_dia()`, `_avisos_uso()`: cuánto llevas de Claude y los avisos al 80, 90 y 95 % de la semana y al 90 % de la sesión de 5 horas.

- `actualizar_ahora()`, `_avisar_que_volvi()`, `reiniciar_app()`: actualizar y reiniciar (distinto en Windows y en la Mac).

- `_estado_nube()`: lo extra que va en el latido (versión, Pin cerca y su señal, uso del plan). `Subidor._extras` lo pide con un tope de 5 s en otro hilo: si se atora, el latido sale sin eso, porque sin latido la nube cree que la PC está apagada.

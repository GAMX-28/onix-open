# Fallas conocidas de Ónix y cómo arreglarlas

Bitácora de lo que ha fallado, por qué, qué se corrigió en el código y qué hacer si le pasa a un cliente.
Se agrega una entrada cada vez que aparece algo nuevo en `onix.log` o en las pruebas.

Cómo leer el log rápido (Mac: `~/dev/onix/onix.log`, PC: `C:\dev\onix\onix.log`):

```
grep -a -E " (WARNING|ERROR) " onix.log | tail -50
```

---

## Voz y atajos

### La Mac salía «Apagada» en Tus compus estando prendida
- **Causa:** su `nube_conexion.json` quedó apuntando a `http://127.0.0.1:1` con token «x» (lo que escriben las pruebas) desde el 1 dic 2026, casi seguro por una corrida de pruebas sobre la carpeta de verdad. Ónix siguió andando en la Mac pero cada vuelta a la nube rebotaba («Connection refused» en `onix.log`), así que la nube nunca la vio y con la PC apagada atendía la nube. Y en «Agregar › Mac» no había cómo volver a conectar una Mac que ya tiene Ónix: solo los comandos para instalar desde cero.
- **Arreglo (5.98):** `tests/conftest.py` regresa `nube_conexion.json` como estaba si una prueba lo toca, y esa prueba truena diciendo cuál (prueba: `tests/test_intocables.py`). «Agregar › Mac» trae «Si Ónix ya está instalado en esa Mac», y `RECONECTAR_MAC.command` saca la dirección y el código de cualquier comando que pegues de la app.
- **Si le pasa a un cliente:** en la Mac, `bash RECONECTAR_MAC.command` (en la carpeta de Ónix) y pegar el comando de Agregar › Mac. O el de «Si Ónix ya está instalado en esa Mac». Se vincula como la misma compu, sin duplicarla.

### La Mac de Alex salía como compu de cliente (3 dic 2026)
- **Causa:** `llave_gamz.es_cliente()` usa `eventos.nube_por_ssh()`, que sin `"nube_ssh"` en `config.json` decide por el puerto 8780 de la dirección de la nube. Al volver a vincular la Mac con Agregar › Mac (`RECONECTAR_MAC`), la dirección quedó `https://alex.onixpin.com` (sin puerto) y la Mac pasó a contarse como cliente: modo programador y subagentes a Sonnet, y los límites del plan de cliente. También pasaría con la dirección .onion.
- **Arreglo (3 dic 2026):** `"nube_ssh": true` en el `config.json` de la Mac. En macOS eso solo cambia `es_cliente`, porque lo que usa SSH está limitado a Windows. No se cambió código.
- **Arreglo de raíz (6.10):** al volver a vincular, `vincular.py` revisa si la compu ya era de la instalación de casa (su conexión anterior iba al puerto 8780) y, si sí, deja `"nube_ssh": true` en su `config.json`: lo sigue siendo con cualquier dirección (onixpin.com o .onion). Si sus ajustes ya traen `nube_ssh`, no lo toca. Prueba: `tests/test_vincular_de_casa.py`.
- **Si le pasa a un cliente:** no aplica: a un cliente sí le corresponde contarse como cliente. Solo pasa en la instalación de Alex.

### Borré mis llaves y «Empezar el chat cifrado» solo decía que empiece uno nuevo
- **Causa:** después de «Borrar mis llaves de este cel», la lista de este cel a veces todavía no traía el chat viejo, así que la fila no cambiaba a «Empezar de nuevo» aunque el hub contestara «sin llaves».
- **Arreglo (5.97):** con esa respuesta la fila cambia a «Empezar de nuevo el chat cifrado» (segundo toque) y cierra ese mismo chat antes de abrir el nuevo. Prueba: `tests/test_mensajes_app.py`.
- **Si le pasa a un cliente:** Info del chat › Empezar el chat cifrado › Empezar de nuevo, y vuelvan a verificarse. O que la otra persona toque «Cerrar el chat cifrado» en su info.

### Un mensaje se queda con reloj y «Preparando el chat cifrado…» para siempre
- **Causa:** el chat de dos se había cerrado (alguno de los dos lo cerró o borró sus llaves) y la app abre uno nuevo, pero para meter al amigo necesita sus llaves y él no había abierto Mensajes. La pantalla solo decía «Preparando…».
- **Arreglo (5.95):** dice qué falta («Falta que Rodri abra Mensajes en su cel una vez…») y el mensaje sale solo cuando lo hace.
- **Arreglo (5.96):** ya no se vuelve a pedir el chat en cada cambio de la lista: eso llenaba en un minuto el tope del hub y todo decía «Vas muy rápido: espera un momento». Ahora espera 15 s, 30, 60 y hasta 2 min, y sale de inmediato si el amigo ya tiene llaves, si llegó su Welcome o si tocas reintentar. Prueba: `src/mensajes/mensajes.test.mjs`. Además, varias peticiones que llegan juntas con la galleta de antes ya no se pisan al darte la nueva (te podía sacar). Prueba: `tests/test_mensajes_app.py` y `tests/test_sesiones_app.py`.
- **Si le pasa a un cliente:** que la otra persona abra Mensajes en su cel.

### La app me sacó de la nada y tuve que volver a entrar
- **Causa:** la galleta de la sesión cambia cada 12 h y la de antes solo servía 2 minutos más. Si la respuesta que traía la nueva se perdía (casi siempre una espera larga de Mensajes o del Walkie que iOS corta al mandar la app al fondo), a los 2 minutos ya no había galleta buena y te sacaba.
- **Arreglo (5.94):** la de antes sirve hasta que el cel use la nueva; si llega con la de antes pasada la gracia, se le manda otra nueva. En las esperas largas ya no se cambia la galleta. Prueba: `tests/test_sesiones_app.py`.
- **Si le pasa a un cliente:** subir a la nube (`SUBIR_A_NUBE` y `SUBIR_A_CLIENTES`). Las sesiones que ya se cerraron no regresan: hay que entrar una vez.

### «Empezar el chat cifrado» no hacía nada, y no salían comparar números ni borrar llaves
- **Causa:** el hub tenía el chat de dos con ese amigo, pero este cel ya no tenía sus llaves (se borraron los datos de la app o era otro cel). El botón pedía el chat, el cliente contestaba «sin llaves» y la pantalla no decía nada. Tu número y «Borrar mis llaves» solo salían con un chat abierto.
- **Arreglo (5.94):** cada resultado avisa; sin llaves ofrece «Entrar con este cel» (si el amigo ya lo agregó) o «Empezar de nuevo el chat cifrado» (cierra el anterior para los dos, con segundo toque). Tu número sale siempre. Un chat de dos sin la marca del hub se pega igual a su amigo. Prueba: `tests/test_mensajes_app.py` y `src/mensajes/mensajes.test.mjs`.
- **Si le pasa a un cliente:** Info del chat › Empezar de nuevo, y vuelvan a verificarse.

### Abrir un chat se trababa y al regresar se veía la pantalla repetida
- **Causa:** el chat volvía a leer y pintar todos sus mensajes con cualquier cambio de la lista (también al marcarlo leído, mientras la pantalla entraba), medía la barra de abajo después de pintar, y en el iPhone el desenfoque de las barras de vidrio dejaba copias de lo que se movía por detrás. Al salir, si la animación se soltaba un cuadro antes, la pantalla regresaba a su lugar un instante.
- **Arreglo (5.94):** el chat solo se vuelve a leer si cambiaron sus mensajes (su versión), guarda lo último para pintarlo al instante, mide antes de pintar y deja lo pesado (marcar leído, precargar notas) para cuando termina de entrar. Mientras una pantalla entra o sale, las barras son sólidas, y al salir la pantalla ya queda afuera aunque se suelte la animación. Prueba: `tests/test_mensajes_app.py`.
- **Si le pasa a un cliente:** actualizar la app (se carga sola al abrirla).

### Al hacer zoom con dos dedos la app parpadeaba y enseñaba la pantalla de atrás (iPhone, 3 dic 2026)
- **Causa:** al acercar, el `visualViewport` se encoge igual que cuando sube el teclado y `app_cel/src/teclado.js` lo confundía con el teclado: en cada movimiento de la vista la regresaba arriba (`scrollTo(0, 0)`) y «subía el teclado» cientos de px (`--kb`, `body.con-teclado`), así que la pantalla brincaba y se volvía a pintar a cada cuadro. Encima, la barra fija de arriba seguía con un `backdrop-filter` que no se veía (su fondo ya era sólido) y las pantallas empujadas eran capas promovidas (`will-change`): al acercar, el iPhone las repintaba a destiempo y se asomaba la de abajo.
- **Arreglo (6.00):** la cuenta del teclado vive en `app_cel/src/zoom.js` y con zoom (`visualViewport.scale` > 1.01) no mueve nada; mientras dura el zoom, `html.con-zoom` apaga cualquier desenfoque, quita la promoción de capas y no pinta lo que tapa la pantalla de hasta arriba. La barra sólida ya no lleva desenfoque. El zoom se queda, por accesibilidad. Pruebas: `app_cel/src/zoom.test.mjs` y `tests/test_zoom_app.py`.
- **Si le pasa a un cliente:** que cierre y abra la app (se actualiza sola). Si sigue en una pantalla en particular, anotar cuál y si es la app instalada o Safari.

### Me escribían en Mensajes y no me llegaba ninguna notificación
- **Causa:** no existían: un mensaje nuevo solo se veía en la app.
- **Arreglo (5.94):** la nube vigila al hub y manda el aviso al teléfono con quién y cuántos, nunca el contenido (`nube/avisos_mensajes.py`). Los vistos y los borrados no avisan. Prueba: `tests/test_avisos_mensajes.py` y `tests/test_walkie_grupos.py`.
- **Si le pasa a un cliente:** que prenda los avisos del teléfono en la app (Ajustes › Avisos) con la app instalada en la pantalla de inicio.

### A Rodrigo (cliente) no le llegaban los avisos de Mensajes aunque su nube decía «1 al teléfono» (3 dic 2026)
- **Lo que se veía:** en el journal de `onix-servidor@rodrigo`, `Avisos de Mensajes: 1 al teléfono`, con 1 cel en `push_subs`, y a su iPhone no llegaba nada. A Alex sí.
- **Causa del log engañoso:** esa línea contaba los avisos armados, no los que el servicio de avisos (Apple o Google) tomó: no se sabía si alguno había salido. El código del cliente sí arranca la vigía (`vigilar_mensajes()` en `main()`), tiene cuenta del Walkie y su suscripción se guarda en su propia base; la causa de fondo en su cel queda por confirmar con el log nuevo.
- **Arreglo (6.00):** el log dice `N al teléfono (M entregados)` y, si no se entregó ninguno, un WARNING que manda a ver las líneas `Push:` (qué contestó el servicio). Prueba: `tests/test_avisos_mensajes.py`.
- **Si le pasa a un cliente:** en el servidor, `journalctl -u onix-servidor@<slug> --since today | grep -E "Avisos de Mensajes|Push:"`.
  - `(0 entregados)` con `Push: el servicio contestó 403`: la suscripción del cel no es de la llave de esa nube. En el cel, Ajustes › Avisos: apagarlos y volver a prenderlos (saca una suscripción nueva).
  - `una suscripción ya no sirve, la quité` (404/410): se borra sola y la app saca otra al abrirse.
  - `(1 entregados)` y no aparece: es del iPhone. Ajustes del iPhone › Notificaciones › Ónix (permitidas, con banners), Enfoque o No molestar, que abra Ónix desde el ícono de la pantalla de inicio (si hay dos, borrar el viejo y volver a prender avisos) y probar con Ajustes › Avisos › Probar. Si usa Orbot, probar también con Orbot apagado un momento.

### «¿Qué correos tengo de Apple?» decía «(sin asunto)» () en todos
- **Causa:** la búsqueda en Gmail pide las cabeceras y el principio del texto en el mismo FETCH, y tomaba la primera parte como cabeceras. Si Gmail manda primero el texto, se leía el texto como cabeceras: sin asunto ni fecha. Además, sin fecha se decía «()». Lo encontró el ensayo de la expo (2 dic 2026).
- **Arreglo (5.93):** cada parte se reconoce por lo que dice (`HEADER` o `TEXT`), no por su orden, y sin fecha ya no salen paréntesis vacíos. Prueba: `tests/test_correos_de_alguien.py` (con un Gmail falso que contesta al revés).
- **Si le pasa a un cliente:** actualizar Ónix y reiniciarlo. Lo mismo arregla lo que Claude ve con `correo_buscar`.

### Lo que dictas o escribes con signos se va a Claude («¿Qué clima hace?»), y «¿qué correos tengo de X?» tarda
- **Causa:** los patrones del cerebro rápido van de principio a fin y un «¿» o un «.» los tiraba; además «¿qué clima hace?», «¿cuántos correos tengo?», «¿qué correos tengo de X?» y «¿cómo va mi uso de Claude?» no tenían camino rápido y gastaban de 4 a 10 s en Claude.
- **Arreglo (5.82):** se prueba sin signos (y la canción, la app o la ciudad ya no llevan el punto final); esas frases contestan al instante sin Claude; los correos de alguien se buscan directo en Gmail (`from:` y, si no trae nada, la palabra sola), solo asunto y fecha. Pruebas: `tests/test_ensayo_expo.py` y `tests/test_ensayo_script.py`. Para cronometrarlas: `ENSAYO_EXPO.command`.
- **Si le pasa a un cliente:** actualizar Ónix y reiniciarlo.

### «¿Qué tengo pendiente hoy?» decía lo de toda la semana y «pon la película» iba a Spotify
- **Arreglo (5.82):** «hoy» filtra a hoy; la carátula de Pendientes es la misma lista; los nombres con comas ya no se parten; película, serie, partido y Netflix van a YouTube y «pon otra» cambia de canción. Prueba: `tests/test_revision_pendientes.py`.

### Le digo «sí» al Pin y no pasa nada
- **Causa:** lo que decías con la perilla de 2 letras o menos se tiraba como ruido.
- **Arreglo (5.81):** «sí», «no», «va» y «ok» cuentan; «y», «a» o «eh» siguen siendo ruido.
- **Si le pasa a un cliente:** actualizar.

### «Pon <canción>» abre YouTube y el Pin no enseña la música
- **Arreglo (5.81):** con Spotify conectado o instalado suena ahí y el Pin enseña la portada; con «video», «tráiler» o «en YouTube» sigue en YouTube.
- **Si le pasa a un cliente:** conectar Spotify en Ajustes › Cuenta.

### «¿Qué tengo pendiente?» solo dice alarmas y recordatorios
- **Causa:** iba a la lista de recordatorios.
- **Arreglo (5.81):** sale la misma lista de Tu Pulso (Canvas, recordatorios, fechas de clase), al instante y sin gastar IA.
- **Si le pasa a un cliente:** actualizar.

### La isla se traba casi un segundo de vez en cuando (Mac)
- **Log:** `Isla: la ventana se trabó 9xx ms` con «main» sin hacer nada.
- **Causa:** App Nap de macOS frenaba a Ónix cuando no lo estabas usando.
- **Arreglo (5.81):** Ónix le pide a macOS no dormirlo y el navegador de la isla ya no se frena.
- **Si le pasa a un cliente:** reiniciar Ónix después de actualizar.

### El atajo para hablarle abre Claude en vez de Ónix (PC)
- **Causa:** Ctrl+Alt+Espacio también es el atajo de la app de escritorio de Claude, que lo toma primero.
- **Arreglo (4.44):** Ónix escucha también **F13** y **Ctrl+Alt+Shift+J**, que no chocan con nada.
- **Si le pasa al cliente:** programa la tecla de macro del teclado (OMEN Gaming Hub, G Hub, Synapse, VIA) para que mande Ctrl+Alt+Shift+J, o usa F13 si el software la ofrece.

### En la Mac no funciona ningún atajo
- **Causa:** los atajos globales solo existían en Windows; el primer intento se registraba desde un hilo de fondo, donde macOS nunca lo corre.
- **Arreglo (4.44):** los atajos de la Mac (hablar, Ctrl+Option+O ajustes, Ctrl+Option+M marcar) se registran en el hilo principal. En el log debe salir `Atajo en la Mac: f13`.
- **Si le pasa al cliente:** Ajustes del Sistema › Privacidad y seguridad › **Monitoreo de entrada** y **Accesibilidad**: activar Ónix, reiniciar Ónix.
- **Teclados de PC en la Mac:** la tecla **Impr Pant** llega como `print_screen`. En Karabiner-Elements › Simple Modifications: `print_screen → f13`. Las teclas de macro (OMEN) no mandan nada en la Mac sin su software, que solo existe para Windows.

### «Abre esa página» busca «esa página» en Google
- **Causa:** el lector rápido de órdenes tomó «esa página» como nombre de una app.
- **Arreglo (4.44):** «abre esa página / ábrelo / la que dijiste / el sitio» abre la dirección que venía en lo último que contestó Ónix (10 min); si no traía dirección, se lo pasa a Claude con la plática.

### El Pin le hace caso a la plática del cuarto
- **Causa:** después de oír el nombre, cada frase sin nombre volvía a abrir la plática 10 s y se iba a Claude («tu la tu la tu»).
- **Arreglo (4.44):** solo el nombre abre la plática; una frase sin nombre la cierra, salvo que Ónix haya hecho una pregunta.

### Un encargo largo contesta vacío y nadie avisa cuando acaba (3 dic 2026)
- **Lo que se veía:** Rodrigo pidió un video explicativo (manim y voz). A los 10 minutos la respuesta salió vacía y en el log quedó `Jarvis falló, uso el modo simple` con `TimeoutError` y luego `Entendido en 660.2 s: None`. El trabajo siguió, pero cuando acabó no llegó nada.
- **Causa:** `Jarvis.preguntar` espera 10 min una orden normal (solo usar la compu tenía prórroga). Al pasarse tronaba con `TimeoutError`, Ónix lo tomaba como que el cerebro había fallado y caía al modo simple, que no entendía el encargo. La corrutina del cerebro seguía viva y su resultado se perdía.
- **Arreglo (6.04):** si la orden pasa de su tiempo y el cerebro sigue trabajando, queda de fondo: contesta «Esto va para largo: sigo trabajando en eso y te aviso cuando quede», la isla lo cuenta como trabajo de fondo, la burbuja del chat de la app sigue abierta y al terminar llega el resultado (en la burbuja, o como aviso si nadie la ve) y queda en la plática. Mientras tanto, otra orden para el cerebro contesta que sigue con lo anterior, y «cancela» lo para. Prueba: `tests/test_encargo_largo_no_vacio.py`.
- **Si le pasa a un cliente:** actualizar Ónix. En su log debe salir «La orden pasó de su tiempo y sigue trabajando: queda de fondo» y, al acabar, «Encargo de fondo «…»: terminado».

### Rehízo un video que ya existía, en otra carpeta y por pedazos (3 dic 2026)
- **Causa:** la guía del cerebro no decía nada de revisar si el entregable ya existe, y «videos» no venía en la lista de trabajos largos que van a segundo plano (por eso el video de Rodrigo se atendió como orden normal).
- **Arreglo (6.09):** la guía manda los videos explicativos o animados a `tarea_en_segundo_plano` y, antes de hacer desde cero algo grande, le dice que use el que ya hay o pregunte «¿uso ese, lo mejoro o hago otro?». Es una regla para el modelo, no un candado: si vuelve a pasar, anotar qué se le pidió tal cual.

### La isla revuelve dos respuestas en la misma burbuja, letra por letra (3 dic 2026)
- **Lo que se veía:** mientras un encargo largo seguía contestando llegaron «ábrelo» y «¿cómo vas?», y en la isla salió el texto de las dos respuestas mezclado.
- **Causa:** el cerebro usa un solo cliente de Claude. Cuando la orden larga pasó de su tiempo, la app soltó su turno pero la respuesta seguía llegando; la orden nueva empezó a leer del mismo cliente y cada una se quedaba con pedazos de la otra.
- **Arreglo (6.06):** el cerebro contesta una orden a la vez (`Jarvis._preguntar` con candado): la segunda espera a que acabe la primera. Con la 6.04, además, mientras un encargo largo sigue de fondo la orden nueva contesta que sigue con lo anterior. Prueba: `tests/test_cerebro_de_uno_en_uno.py`.
- **Si le pasa a un cliente:** actualizar Ónix.

---

## Avisos al cel

### «Quita la alarma de las ocho» o «cancela la alarma de hoy» no quitan nada (30 nov 2026)
- **Log:** `Entendido en 0.0 s: [{'accion': 'cancelar', 'que': 'alarma', 'de': 'ocho' …}]` y luego otra vez con `'de': 'hoy'`.
- **Causa:** la alarma se guarda con el texto «Alarma de las 8:00 am» y cancelar solo buscaba lo que dijiste dentro del texto; «ocho» y «hoy» no aparecen ahí.
- **Arreglo (5.83):** también se busca por la hora («ocho», «las 9 y media de la noche») y el día («hoy», «mañana», «el lunes») que dijiste. Prueba: `tests/test_alarma_por_hora.py`.
- **Si le pasa a un cliente:** actualizar; mientras, «qué alarmas tengo» y quitarla desde Inicio en la app.

### «Quita el recordatorio de la junta del lunes» quitó todo lo del lunes (auditoría, 1 dic 2026)
- **Causa:** desde 5.83 la hora o el día bastaban para cancelar, también cuando dijiste algo más: «la junta del lunes» quitaba lo del lunes aunque no fuera la junta, «la pastilla de las 8» también la alarma de las 8 am y «la de la una» lo de la 1 am y lo de la 1 pm.
- **Arreglo (5.89):** la hora o el día solos bastan solo si no dijiste nada más («quita la alarma de las ocho», «cancela la de hoy»); si dijiste algo más, tienen que coincidir las dos cosas. Sin decir si es de la mañana o de la tarde, se quita la que toca primero. Prueba: `tests/test_cancelar_solo_lo_que_dijiste.py`.
- **Si le pasa a un cliente:** actualizar; si ya se le borró algo, que lo vuelva a crear y revise con «qué recordatorios tengo».

### La Mac se durmió y las alarmas no sonaron (30 nov 2026)
- **Log:** el log de la Mac mini se queda callado de las 7:54 en adelante; ni la alarma de las 8 ni la de las 9 dicen `Sonó alarma`.
- **Causa:** macOS dormía la Mac sola cuando no la usabas, y una Mac dormida no suena nada.
- **Arreglo (5.83):** mientras Ónix está abierto, la Mac no se duerme sola (la pantalla sí se apaga): `caffeinate -i` en una de escritorio, y en una MacBook solo conectada a la luz (`-s`). Se apaga con `"mac_no_dormir": false`.
- **Si le pasa a un cliente:** actualizar y reiniciar Ónix; si es MacBook con la tapa cerrada, se duerme igual: que deje otra compu o la nube de relevo.

### Una clase larga quedó sin notas
- **Log:** `Notas: no vino en JSON`.
- **Causa:** la respuesta de Claude venía cortada o con comas de más.
- **Arreglo (5.81):** se repara el JSON y salen las notas que alcanzó.
- **Si le pasa a un cliente:** que le diga «vuelve a resumir» a esa grabación.

### La alarma no sonó en Pushover
- **Causa:** si el aviso de la app llegaba, Ónix callaba Pushover para que no sonara doble, pero en el iPhone ese aviso es una notificación normal y te quedabas sin la alarma de verdad.
- **Arreglo (4.49):** Pushover siempre suena; el aviso de la app queda como notificación.

### Ya no hay bot de chat (4.50)
- Todo lo que llegaba por el bot ahora llega a la app: avisos y permisos en Inicio (con sus botones), las alarmas sonando con «Ya» y «10 min más», y los archivos en «Te mandé» (en la nube, 7 días).

### Las alarmas no suenan en el cel desde la Mac
- **Causa:** la Mac no tenía las claves de Pushover, ntfy ni avisos de la app.
- **Arreglo (4.46):** la Mac le pide a la nube cada 5 min todo lo que pusiste en la app: los ajustes y las claves se aplican solos (de las claves te avisa en la app qué puso). Para que nada llegue doble, las alarmas de la app, los avisos de Canvas y los recados de llamadas se apartan en la nube al mandarlos: sale de la primera compu que lo toma (si las dos están prendidas, la PC). `TRAER_AJUSTES_DE_LA_PC.command` queda de respaldo.

---

### Tu Pulso dice «Para hoy: Hoy tienes 2 pendientes» sin decir cuáles (27 nov 2026)
- **Causa:** el aviso solo llevaba la primera línea de cada tarjeta y contaba las alarmas como pendientes (eran las 2 de la pastilla); el clima era la frase de voz completa y siempre terminaba en «Ábrelo en Inicio…» aunque ya estuvieras ahí.
- **Arreglo (5.79):** cada pendiente por su nombre y su día (Canvas con materia y hora, recordatorios, fechas dichas en clase), las alarmas de medicina en Medicinas con sus horas, el clima en un renglón y la notificación con su propio texto corto (los primeros 3 y «y N más»). Prueba: `tests/test_pulso_pendientes.py`.
- **Si le pasa a un cliente:** actualizar Ónix en la compu y en la nube; el Pulso nuevo sale a la mañana siguiente (o con «Ver si hay algo nuevo»).

### «¿Qué mails tengo de Apple?» contesta con los 3 sin leer más nuevos (28 nov 2026)
- **Log:** `Cerebro: haiku` y `Jarvis respondió en 9.8 s (usó: correo)`; la respuesta decía «Tengo 47,886 correos sin leer, pero solo pude ver los tres más nuevos».
- **Causa:** la guía del cerebro decía «Correo -> correo» para todo lo de correo, así que Haiku usaba la herramienta que solo cuenta los sin leer y no la que busca (`correo_buscar`), y hablaba de tus correos como si fueran suyos.
- **Arreglo (5.80):** la guía y las descripciones mandan cualquier pregunta por correos de alguien, de una empresa, de un tema o de una fecha a `correo_buscar`; si `from:apple` no trae nada, busca «apple» en todo el correo antes de decir que no hay; y los sin leer avisan que no son una búsqueda. Prueba: `tests/test_correos_de_alguien.py`.
- **Si le pasa a un cliente:** actualizar Ónix en la compu y en la nube. Mientras, que lo pida como búsqueda: «busca en mi correo los de Apple».

## Cuentas y permisos (los arregla el usuario)

### El uso de Claude no se actualiza
- **Log:** `Uso de Claude: HTTP 401 ... OAuth access token has expired` o `403 ... OAuth authentication is currently not allowed for this organization`.
- **Causa:** venció la sesión de Claude Code, o se inició con una cuenta de organización (la del Tec) que no permite OAuth.
- **Qué hacer:** en la terminal, `claude`, luego `/login` con la cuenta personal, `/exit`.

### Spotify no busca canciones
- **Log:** `Spotify /search 403: Insufficient client scope`.
- **Qué hacer:** Ajustes › Spotify: desconectar y volver a conectar (pide los permisos nuevos).

### Spotify llena el log sin internet
- **Arreglo (4.44):** sin red espera un minuto antes de volver a preguntar y avisa una sola vez.

### Ónix no ve la pantalla de la Mac
- **Log:** `no pude ver la pantalla (... sin permiso de grabación de pantalla)`.
- **Qué hacer:** Privacidad y seguridad › Grabación de pantalla y audio: activar Ónix. macOS cierra Ónix al dar el permiso; abrirlo otra vez.

### Después de dar un permiso, Ónix no vuelve a abrir (Mac)
- **Causa:** Ónix.app es Python con otro nombre; abierto desde el Finder no sabía qué correr.
- **Arreglo (4.43):** doble clic a Ónix.app (o la reapertura de macOS) le pide a launchd que arranque Ónix.

### Ajustes dice «Windows» en la Mac
- **Arreglo (4.42):** en la Mac las contraseñas van al Llavero y los textos dicen «Llavero de tu Mac».

### Sale la tarjeta «Leer un archivo con llaves o contraseñas» por guardar código (3 dic 2026)
- **Lo que se veía:** en el video de Rodrigo, `sed -i 's/…/…/' script.py` y `cat > scenes.py <<'EOF'` (código de manim) pedían la tarjeta de llaves. Es de solo botón: si nadie la toca, el encargo se queda esperando.
- **Causa:** `permisos._rutas_y_comodines` leía cada palabra del comando como si fuera un archivo. El `*` de `from manim import *` (dentro del texto que se guardaba) y los `*` y corchetes de lo que busca `sed` contaban como comodines que podían abrir llaves.
- **Arreglo (6.05):** el texto que `cat > archivo <<'FIN'` o `tee` solo guardan en un archivo ya no se revisa como comando (igual que el contenido de Write); solo con el delimitador entre comillas y si va directo a cat o tee, porque lo que se le pasa a bash, a python o a una tubería sí se corre. En `sed`, lo que sustituye (`s/…/…/`) ya no cuenta como archivo; los archivos que toca y las banderas que escriben a otro lado (`w`) se siguen revisando. Prueba: `tests/test_permisos_falsos_positivos.py`.
- **Si le pasa a un cliente:** actualizar Ónix. Si vuelve a salir con otro comando inofensivo, copiar el comando de la tarjeta: hay que agregarlo a esa prueba.

### «Le negué tocar la configuración de Ónix» al escribir en Documentos\Onix (3 dic 2026)
- **Causa:** `jarvis._en_carpeta_onix` daba por carpeta del programa cualquier ruta con una carpeta llamada «onix». En los clientes Ónix vive en `%LOCALAPPDATA%\Onix`, y `Documentos\Onix` (o `Imágenes\Onix`) es la carpeta de sus archivos, donde Ónix trabaja sin preguntar.
- **Arreglo (6.05):** `Documentos\Onix`, `Documents\Onix`, `Imágenes\Onix` y `Pictures\Onix` ya no cuentan como la carpeta del programa. La carpeta de verdad sigue cerrada por su ruta completa y por la ruta resuelta (`_toca_onix_resuelto`). Prueba: `tests/test_permisos_falsos_positivos.py`.
- **Si le pasa a un cliente:** actualizar Ónix.

---

## Llamadas por teléfono (Bland)

### Bland cuelga al contestar y Ónix dice «me mandó al buzón»
- **Causa:** Bland adivina si contestó un buzón por cómo suena el saludo y, de fábrica, cuelga. A un «¿bueno?» de celular de México lo tomaba como buzón.
- **Arreglo (4.46):** las llamadas van con `voicemail: ignore`; la voz sigue y deja el recado ella misma si de verdad es buzón. El aviso decide «buzón» por lo que se oyó («deje su mensaje», «después del tono», «marque uno»), no por lo que adivina Bland.

### Marcó sin que el usuario dijera «sí»
- **Causa:** con la PC apagada, la nube le pasó la llamada a la Mac; la Mac preguntó «¿Le marco?» y la nube le contestó «sí» por su cuenta.
- **Arreglo (4.46):** las llamadas las hace la nube misma; `en_tu_compu` rechaza llamadas y confirmaciones; un «sí» que llega de la nube nunca cuenta. El código revisa que lo último que dijo el usuario sea un sí y que el número sea el que se le propuso.

### «No tenía nada esperando tu respuesta» después de «¿Le marco?»
- **Causa:** un «sí» suelto solo pasaba a Claude si lo último de Ónix terminaba en «?»; «¿Sí? Confirma que le marco.» no.
- **Arreglo (4.46):** basta con que haya una pregunta en lo último que dijo Ónix.

### Un «sí» o un «no» desaparece del chat (isla, app, iPhone, web)
- **Log:** `«si» sin nada pendiente (teclado): no repito lo último` justo después de `Sonó recordatorio: ¿ya cumpliste con…?` (27 nov 2026, 7:10).
- **Causa:** un «sí» / «no» corto lo atiende el contestador de permisos y no pasa por la orden normal: no quedaba en la plática (ni en tus otras compus ni en la memoria de Ónix), y escrito en la isla no salía ni la respuesta, solo se borraba. Además, lo que pregunta un recordatorio no quedaba en la plática, así que el «sí» salía «No tenía nada esperando tu respuesta»; por voz, el filtro de ruido lo tiraba («No te entendí: «sí»»).
- **Arreglo (5.78):** el «sí» queda anotado con lo que Ónix contestó, en la isla sale «Escuché: sí» con la respuesta, la pregunta del recordatorio queda en la plática y a Claude le llega con qué contesta ese «sí» (sin repetir lo de antes). Por voz, un «sí» a una pregunta de hace menos de 10 min ya no cuenta como ruido. Prueba: `tests/test_si_no_desaparece.py`.

### «International calling requires a completed purchase»
- **Log:** `Llamada: Bland 400 ... CALL_UNPAID_INTL_BLOCK`.
- **Qué hacer:** comprar crédito en Bland (Billing; agregar la tarjeta no basta). Desde una cuenta de EE. UU., México cuenta como internacional.

### El resumen de la llamada sale a medias o raro («el usuario», «la IA»)
- **Arreglo (4.46):** Ónix espera hasta 2 min a que Bland termine el resumen, y el resumen se pide escrito para ti, de tú, con lo que dijo la persona abajo.

---

## Nube sin PC

### «Tu PC está apagada. Te lo dejé apuntado» aunque la Mac esté prendida
- **Causa:** con la PC apagada lo de la app lo contesta la nube, y todo lo que es de una compu (abrir apps, volumen, Spotify en la compu, «llama a…») lo dejaba en espera para la PC; no sabía pasárselo a la Mac. Además «llama a…» se iba a WhatsApp.
- **Arreglo (4.46):** la nube le pasa la orden a la compu que esté prendida (PC y, si no, Mac); Claude en la nube tiene `en_tu_compu` para lo mismo. Sin ninguna compu: Spotify suena por su API en el cel, YouTube y WhatsApp te llegan como link, «llama a…» usa Bland y los recados de llamadas los toma la nube.

### «Tu PC está en línea» y «Tu PC está apagada» cada 15 minutos con la compu dormida (1 dic 2026)
- **Lo que se veía:** en el log de la nube, «Tu PC está apagada: la nube atiende la app» y a los 13 min «Tu PC está en línea: la nube se queda quieta», y así cada 15 o 20 min (14:12 en línea, 14:16 apagada, 14:33, 14:37…). Un rato antes, «la compu está prendida pero no le llego por Tailscale ni por su túnel (timed out)». A Alex le llegó la notificación de un permiso, pero la tarjeta nunca salió en el chat del cel.
- **Causa:** la compu estaba dormida y despertaba sola 3 o 4 min cada 15 o 20 (el mantenimiento de Windows; en la Mac, Power Nap). En ese rato Ónix latía como «pc»: la nube y la app le pasaban todo y, al volverse a dormir, lo pendiente se perdía.
- **Arreglo (5.92):** el hilo que late nota que la compu estuvo dormida (su espera de 10 s tardó más de un minuto, como lo nota el vigilante, o una vuelta entera pasó de 5 min) y, si desde que despertó nadie ha tocado el teclado ni el mouse, no late: ni como «pc», ni en la lista de compus (ahí le ganaría el turno a la que sí está prendida), ni como «segunda» (pisaría el latido de la otra); tampoco suenan ahí las alarmas. La nube la da por dormida, como ya hacía con una compu sin latido. En cuanto alguien la usa, o si lleva 10 min despierta sin nadie, vuelve a lo normal. Una compu que nunca se durmió (la Mac mini prendida siempre) late igual que antes aunque nadie la toque en horas. La nube, además, no cuenta un latido marcado `dormida` (no lo guarda en `/api/latido` ni refresca la compu en `/api/compu`). Prueba: `tests/test_compu_dormida.py`.
- **Si le pasa a un cliente:** actualizar Ónix en esa compu. En su log debe salir «la compu despertó (estuvo dormida unos N min)» y «despertó sola y nadie la usa». Si la nube sigue parpadeando y eso no sale, la compu no se duerme como se espera: en Windows, `powercfg /waketimers` dice qué la despierta.

### Con la PC de Windows prendida más de 24 días, Ónix cree que siempre la estás usando (revisión, 1 dic 2026)
- **Lo que se veía:** nada en el log; salió al revisar lo de la compu dormida. Entre los días 24.8 y 49.7 desde que prendió la PC (contando lo dormido), los avisos que se mandan al cel «si no estás en la PC» no salían, y una PC dormida que despertaba sola habría vuelto a latir como prendida.
- **Causa:** `segundos_sin_usar_pc` (app.py) restaba `GetTickCount` menos la hora del último toque. Los dos dan la vuelta a los 49.7 días, y ctypes regresa `GetTickCount` con signo: la resta salía en millones de segundos negativos. `nucleo/sistema.py` ya lo hacía bien.
- **Arreglo (5.92):** la resta va módulo 2^32, como en `sistema.py`. Prueba: `tests/test_sin_usar_windows.py`.
- **Si le pasa a un cliente:** actualizar Ónix; reiniciar la PC también lo quita (hasta los 24 días siguientes).

### Inicio y Proyectos tardan 20 s cuando una compu no contesta (1 dic 2026)
- **Lo que se veía:** en el log de la nube, «Proyectos en Alex's MacBook Air: TimeoutError», «Puente lento: POST /cel/proyectos en 20288 ms», «Puente lento: POST /cel/inicio en 18067 ms» y «Lento (22.4 s): POST /app/proyectos». La app se quedaba cargando.
- **Causa:** la nube le preguntaba a cada compu en fila. Proyectos esperaba hasta 20 s a cada una; Inicio, 12 s a la que atiende y después, aparte, 4 s a las demás. Una compu dormida (o recién dormida, que la nube todavía ve en línea hasta 45 s) congelaba la app.
- **Arreglo (5.92):** Proyectos le pregunta a todas a la vez con un tope de 6 s (`ESPERA_COMPUS_S` en `nucleo/pin.py`); la que no contesta sale en `sin` y lo de las demás llega igual. Inicio le pregunta a la que atiende (6 s si solo es ver; una acción, como Permitir o un timer, conserva sus 12 s) al mismo tiempo que a las demás (4 s). Medido con una compu que no contesta: Proyectos de 20 s a 6 s e Inicio de 16 s a 6 s (más hasta 2 s si la nube revisa si le llega directo por Tailscale, como antes). A una compu sin latido reciente ya no se le preguntaba, y con el arreglo de la compu dormida una dormida deja de contar como prendida en menos de un minuto. Prueba: `tests/test_compus_lentas.py`.
- **Si le pasa a un cliente:** actualizar su nube. Si sigue lento, en el log de la nube sale qué compu no contestó («Proyectos en …»).

### El modo privado se puede en la compu pero no en el chat de la app (8 dic 2026)
- **Lo que se veía:** con el modo privado prendido, la isla de la compu contestaba en privado, pero el chat de la app no tenía cómo cambiarlo ahí mismo (solo en Ajustes › Voz) y, después de reiniciarse la nube, el chat contestaba con Claude aunque el ajuste dijera privado.
- **Causa:** el modo (`cerebro_modo`) se aplica con `privado.poner_modo`, y eso solo lo hacía `main()` de app.py al arrancar o el cambio de un ajuste. La Ónix de la nube (`nube_onix.py`) no corre `main()`: al reiniciarse se quedaba en Ónix normal. Además, en privado la nube guardaba unos minutos lo que platicabas (`_relevar`) y se lo pasaba a la siguiente compu con la orden.
- **Arreglo (6.03):** `app.aplicar_cerebro()` pone el modo al arrancar en la compu y en la nube. El chat de la app tiene arriba el botón «Ónix / Privado / Sin filtros» con la hoja «Con qué piensa este chat»: con «Igual en tus compus» prendido cambia el modo de todas (como venía); apagado, solo el del chat (`cerebro_modo_chat`), y tus compus siguen con el suyo. Ese modo vale solo en el hilo de la orden del chat (`privado.en_hilo`), con su propia memoria, y nunca en una tarea automática. En privado, la nube ya no se queda con la plática ni se la pasa a tu compu. Pruebas: `tests/test_modo_privado_chat.py`; capturas: `app_cel/capturas_modo_chat.py`.
- **Si le pasa a un cliente:** actualizar su compu y su nube. En el log de la nube, al arrancar, sale «Cerebro: privado» si así está el ajuste, y «Cerebro del chat de la app: …» si el chat va aparte.

---

## Clientes nuevos (lo que le pasó a Valeria, 6 nov 2026)

### «Por ahora Ónix es solo con invitación» aunque ya estaba invitada
- **Causa:** el portal corre sin root; `clientes.py invitar` reescribía `invitados.json` con permisos de solo-root y el portal ya no lo podía leer.
- **Arreglo (4.80):** `invitar` le regresa al portal el permiso de lectura y `actualizar` también. Prueba: `tests/test_invitar_portal.py`.
- **Si le pasa al cliente:** `sudo -u onix-portal /opt/onix/venv/bin/python -c "import portal; print(portal.invitado('correo'))"` debe decir True; si no, `sudo chgrp onix-portal /opt/onix/secretos/invitados.json && sudo chmod 640 …`.

### «No se pudo. Hazlo desde la página de tu cuenta» al escoger su dirección
- **Causa:** con `Referrer-Policy: no-referrer` Safari manda `Origin: null` en los formularios de la misma página y la revisión de mismo origen lo rechazaba.
- **Arreglo (4.80):** el portal pide `same-origin`; `null` solo pasa con `Sec-Fetch-Site: same-origin`.

### El código de verificación nunca llega
- **Causa:** volvió a picar «Crear cuenta» con un correo que ya tenía cuenta: esa pantalla es de mentiritas (protege que nadie averigüe quién tiene cuenta) y no manda código.
- **Arreglo (4.80):** si pone SU contraseña, entra normal. Con otra, igual que antes. **Si le pasa al cliente:** que use «Entrar», no «Crear cuenta».

### Safari: «server can't be found» en su dirección nueva
- **Causa:** el alta del CNAME en Cloudflare (`cloudflared tunnel route dns`) fallaba callado (sin la credencial a la mano) y la Ónix quedaba sin dirección.
- **Arreglo (4.80):** la credencial va explícita y el fallo se imprime. **A mano:** `sudo cloudflared tunnel --origincert /root/.cloudflared/cert.pem route dns onix <dir>.onixpin.com`.

### «No pude entrar, inténtalo otra vez» con la contraseña buena, en su Ónix
- **Causa:** su Ónix le preguntaba al portal por internet (onixpin.com) con el User-Agent de Python y Cloudflare lo frenaba con su página.
- **Arreglo (4.80):** entrar y «Tu dirección» van por `SA.al_portal` (por dentro, 127.0.0.1, con nombre propio). Prueba: `tests/test_al_portal_por_dentro.py`.

### No encuentra su ciudad («St Moritz») / el clima sigue en Querétaro
- **Causa:** el buscador la tiene como «Sankt Moritz»; y el Resumen de hoy se arma una vez al día con la ciudad de ese momento.
- **Arreglo (4.80):** prueba St/Ste/Mt completos y en inglés, acepta «, país»; el Resumen se rehace si cambia la ciudad.

### La isla dice que el uso se reinicia a la 1:09 y Anthropic a la 1:10
- **Causa:** la API manda la hora con segundos (…:09:59); Anthropic redondea hacia arriba y la isla cortaba.
- **Arreglo (4.80):** `uso._bloque` sube al minuto cerrado para la isla, la app y el Pin.

### «Esa es la configuración o el código de Ónix…» al pedirle a Ónix que actualice
- **Causa:** el candado tomaba `2>&1 | tail -20` (solo recorta lo que se ve) como escribir un archivo.
- **Arreglo (4.80):** filtrar la salida ya no cuenta como escribir; `> archivo`, `| sh` y `| tee` siguen frenados.

---


### «Error 403» en «3/4 Conectando con tu Ónix» al instalar en una Mac (8 nov 2026)
- **Causa:** el paso 3 lo hace `vincular.py` con Python, y Cloudflare (los `*.onixpin.com`) le contesta 403 al User-Agent `Python-urllib`. La descarga del paso 2 pasa porque la hace curl.
- **Arreglo:** `nucleo/nube_segura.abrir` pone `User-Agent: Onix/1.0` si no viene; por ahí pasan vincular, el latido, la llave y los avisos de la compu. Prueba: `tests/test_nube_segura_ua.py`.
- **Si le pasa al cliente:** subir la versión nueva a su nube (`SUBIR_A_CLIENTES`) y que baje otro instalador desde la app (el código de adentro dura 15 min).
- **Segunda causa (el mismo día):** aun con el arreglo subido seguía el 403, porque Cloudflare guardaba en caché `/descargar/onix-actualizacion.zip` (los .zip se guardan por defecto) y el instalador bajaba el Ónix de antes. Arreglo (4.82): todo `/descargar` sale con `Cache-Control: no-store` y los que bajan agregan `?t=`. Si vuelve a pasar: en Cloudflare, Caching, Purge Everything. Prueba: `tests/test_descargas_sin_cache.py`.
## Usar la compu (computer use)

### «Para» o una corrección no paraban el «usar la compu» que ya iba
- **Causa:** la orden nueva ponía `cancelado=False` mientras el ciclo viejo esperaba a la API; además un «no» a un permiso no frenaba lo que venía en la misma respuesta, y una tarea de más de 10 min podía perder su respuesta al final.
- **Arreglo (5.82):** contador de cortes, revisión al regresar de la API y entre acciones, el «no» frena el lote, se suelta el mouse si quedó apretado y 2 min de gracia al terminar. Prueba: `tests/test_revision_compu.py`.
- **Si le pasa a un cliente:** actualizar Ónix.

### Usar la compu se cortó con «La API contestó 529» o a los 10 minutos
- **Causa:** un solo error de la API (saturada, límite, 5xx) o un corte de red tiraba la tarea, y la orden se dejaba de esperar a los 600 s y caía al modo simple.
- **Arreglo (5.81):** reintenta 3 veces (2, 5 y 12 s, o lo que diga `retry-after`) y la orden se espera hasta 45 min mientras usa la compu. Prueba: `tests/test_pulido_expo.py`.
- **Si le pasa a un cliente:** actualizar; si sigue, revisar su internet o el saldo de la API.

### Ónix tardaba de más en contestar o en usar la compu
- **Log:** `Jarvis respondió en 6.8 s (usó: ToolSearch, recordatorio_crear)`. En usar la compu, una vuelta a la API para cada acción y otra para «screenshot». En la isla, `Isla trabada: … hablantes.py leer_token > llavero.py`.
- **Causa:** Claude Code escondía las herramientas de Ónix tras «ToolSearch» y casi la mitad de las órdenes daban una vuelta de más al modelo (1.5 a 3 s). En usar la compu, Claude pedía la pantalla después de cada acción: la mitad de las vueltas eran solo para ver. Leer el token de Hugging Face del Llavero (~300 ms) trababa la isla. Whisper revisaba internet en cada arranque.
- **Arreglo (5.79):** las herramientas van completas desde el primer mensaje (`ENABLE_TOOL_SEARCH=auto:50`). La captura va pegada después de cada acción y desde el principio. El token se queda en memoria. Whisper abre el modelo del disco. Pruebas: `tests/test_rapido_*.py`.
- **Si le pasa a un cliente:** actualizar a 5.79. Si su cuenta gasta de más, `"herramientas_al_frente": false` regresa al modo de antes.

### En la Mac las teclas no llegan, o ctrl+tab abre el cambiador de apps
- **Log:** nada (las teclas por System Events fallaban sin avisar); Claude decía que ya había apretado la tecla.
- **Causa:** cada tecla era un `osascript` a System Events: unos 200 ms por tecla, sin el permiso de Automatización no hacía nada, y «ctrl» se cambiaba a «cmd» como en los atajos de Windows. Tampoco conocía `+`, `-` ni `,` (`cmd+=`, `cmd+,`).
- **Arreglo (5.70):** en la Mac, usar la compu teclea con CoreGraphics (`control_pc.teclas_mac`), tal cual lo pide Claude, y solo necesita Accesibilidad. La puntuación va por System Events porque cambia de lugar según el teclado. También se agregaron shift/cmd+clic, clic medio, scroll de lado, mantener tecla y botón abajo/arriba. Prueba: `tests/test_computadora_mac.py`.
- **Si le pasa a un cliente:** Ajustes del Sistema › Privacidad y seguridad › Accesibilidad: prender Ónix. Si fallan solo `cmd+,` o `cmd++`: Automatización › Ónix › System Events.

### En la Mac con dos monitores, Ónix no ve la app en la que le pediste trabajar
- **Causa:** la foto para Claude era siempre la pantalla principal (`screencapture -m`), en PNG Retina completo (lento en cada paso).
- **Arreglo (5.71):** toma la pantalla de la ventana que tienes al frente (si no hay, la del mouse), en JPEG ya reducido (`pantalla.rect_de_trabajo_mac`). Los clics se calculan sobre esa misma pantalla.

### En la Mac, después de darle Permitir en la isla, lo que escribe Ónix cae en la isla
- **Causa:** «regresar a tu ventana» solo existía en Windows; en la Mac no hacía nada.
- **Arreglo (5.71):** si Ónix quedó al frente, trae de vuelta la app que tenías (`mac.activar_app`; si macOS 14+ lo ignora, con `open -b`). Además, al escribir ya te regresa lo que tenías en el portapapeles, como en Windows. Prueba: `tests/test_computadora_mac.py`.

### «Me tardé demasiados pasos y lo dejé ahí» en una tarea larga (una PCB, un diseño)
- **Causa:** el tope era de 60 pasos; un esquemático o una PCB a puro clic son más de 100. Además cada paso reenviaba toda la plática sin caché, así que una tarea larga salía cara.
- **Arreglo (5.72):** tope de 150 pasos (en `config.json`, `pasos_compu`, de 10 a 400) y caché de la parte de la plática que ya no cambia: lo de atrás se paga a una décima parte. Si la API rechaza el caché, sigue sin él (en el log: `la API no aceptó el caché`). En el log, al terminar: `Usar la compu: N pasos, entrada/salida tokens (X leídos del caché)`.
- **Si le pasa a un cliente:** decirle «sigue» para que continúe, o subirle `pasos_compu`.

## Navegador

### La cartelera perdía horarios y precios, y las cookies podían aceptarse con la X
- **Causa:** se quitaban renglones repetidos aunque fueran horas o precios; en los avisos de cookies se apretaba la X o «Entendido» (que equivalen a aceptar) y un login con «Aviso de privacidad» se cerraba.
- **Arreglo (5.82, extensión 1.13):** solo se quitan renglones largos sin números; en cookies solo rechazar; las ventanas con campos nunca se tocan; «buscar» ya no pide permiso y dice si no pudo bajar. Prueba: `tests/test_revision_web.py`.
- **Si le pasa a un cliente:** reiniciar Ónix (la extensión se recarga sola).

### La web con la extensión tarda casi un minuto y se rinde («checa la cartelera de Cinépolis»)
- **Log:** `Lector seguro: navegar, 6510 → 5440 caracteres en 24.8 s`, `navegar clic: No di clic: hay algo encima (DIV)` y `Jarvis respondió en 70.9 s (usó: navegar, navegar, navegar, navegar, WebSearch)` (21 nov 2026).
- **Causa:** en cada paso el lector seguro reescribía la página completa con su lista de controles; un aviso encima de la página bloqueaba el clic y Haiku gastaba otro paso o se iba a WebSearch; el vistazo traía 80 controles, casi todos del menú.
- **Arreglo (5.81, extensión 1.12):** los controles van directo (recortados y sin trampas) y el lector solo escribe un resumen corto; el vistazo trae primero campos y botones, espera a que la página se arme y no repite renglones; las cookies se rechazan solas (nunca se aceptan); un clic tapado regresa los botones de lo que tapa y la página nueva en el mismo paso; hay `navegar buscar` para encontrar algo en toda la página; buscar dentro de un sitio va con el modelo pesado. Pruebas: `tests/test_web_rapida.py` y `tests/test_web_rapida_pagina.py`.
- **Si le pasa a un cliente:** actualizar Ónix. Si la extensión está cargada desde la carpeta, se recarga sola al ver la versión nueva; si no, en `chrome://extensions` recargar «Ónix».

### Ónix abre «un navegador aparte» y la web va lenta
- **Log:** `Navegador: esperando la extensión en 127.0.0.1:8767` sin `Extensión de Ónix conectada` después.
- **Causa:** la extensión de Ónix no está conectada en tu Chrome/Brave (apagada, quitada o de otro perfil). Ónix abría su propia ventana (Playwright): sin tus sesiones y lenta al abrir. En la Mac mini pasó desde el 25 nov 2026.
- **Arreglo (5.77):** en tu PC o tu Mac ya no se abre ventana aparte: sin la extensión, la tarea web se hace con usar la compu en tu navegador de siempre y Ónix te dice que la actives. La nube, que no tiene pantalla, sigue con su ventana propia. Prueba: `tests/test_sin_ventana_aparte.py`.
- **Qué hacer:** en Chrome, `chrome://extensions`: que «Ónix» esté prendida (o cargarla otra vez desde la carpeta `extension` con «Cargar descomprimida»). Con ella la web va mucho más rápido que con usar la compu.

### Ónix no puede navegar en la Mac
- **Log:** `Chromium distribution 'chrome' is not found`.
- **Causa:** no hay Chrome, Brave ni Edge instalado.
- **Arreglo (4.44):** intenta con el Chromium de Playwright y, si tampoco está, dice «Para navegar por ti necesito Chrome o Brave instalado».
- **Qué hacer:** instalar Chrome o Brave.

---

## App del cel

### Proyectos dice «Para editar como profesional corre INSTALAR_VIDEO.bat una vez» (1 dic 2026)
- **Causa:** el aviso de las herramientas de video era texto técnico, en un recuadro amarillo hasta arriba de Proyectos.
- **Arreglo (5.85):** la app enseña una tarjeta con un botón «Instalar» y Ónix corre el instalador solo, en segundo plano y sin ventana; lo que es opcional («Edición avanzada») va abajo de los proyectos, sin color de aviso. Prueba: `tests/test_herramientas_video_boton.py`.
- **Si le pasa a un cliente:** que le dé «Instalar» en App › Proyectos; si falla, sale «Reintentar» (el registro queda en `~/.onix/video/instalar.log`).

### Proyectos sigue diciendo «No se pudieron instalar las herramientas» aunque ya están (auditoría, 1 dic 2026)
- **Causa:** el «falló» del instalador se quedaba hasta reiniciar Ónix aunque las herramientas ya estuvieran. Además, dos toques a «Instalar» casi juntos lanzaban dos instaladores a la vez, y si el instalador no arrancaba el registro se quedaba abierto.
- **Arreglo (5.89):** si una revisión de después del fallo encuentra todo instalado (lo de editar y la edición avanzada), el aviso se quita solo; revisar y marcar «instalando» va con candado (un solo instalador) y el registro se cierra aunque no arranque. Prueba: `tests/test_instalar_herramientas_una_vez.py`.
- **Si le pasa a un cliente:** que le dé «Reintentar»; el registro queda en `~/.onix/video/instalar.log`.

### Al prender la Mac a media plática con la nube, el chat se queda en «Buscando…» (1 dic 2026)
- **Log (Mac):** `Compus: esta compu atiende la app, el Pin y las alarmas` a las 9:12 y luego `«Va» sin nada pendiente (iphone)`; la orden de antes nunca llegó a la Mac.
- **Causa:** la nube mandó la búsqueda a segundo plano y la burbuja se cerró con su «va»: el resultado se iba a un aviso aparte. La app además le preguntaba por esa orden a la Mac recién prendida, que no la conocía; y si la compu que hacía una orden se apagaba, la burbuja esperaba 2 min y no ofrecía volver a mandarla.
- **Arreglo (5.84):** lo de segundo plano termina en la misma burbuja; la nube recuerda qué compu tiene cada orden y avisa «Se cortó cuando cambiaste de tu Mac a tu nube» con el botón Seguir; una orden que hizo la nube se le sigue preguntando a la nube. Prueba: `tests/test_relevo.py`.
- **Si le pasa a un cliente:** que le dé Seguir, o que la pida otra vez.

### «Actualízate y reiníciate» desde el chat dice «Se cortó» al instante (auditoría, 1 dic 2026)
- **Causa:** mientras la compu se reinicia, el portal de la nube la sigue viendo en línea (latió hace segundos) pero no abre el puerto; la nube la daba por apagada y la burbuja salía «cortada» al primer intento, en vez de esperar a que regresara y retomar la orden.
- **Arreglo (5.89):** si el portal dice que esa misma compu sigue en línea, la burbuja espera; «Se cortó» solo sale si el portal dice que ya no está o que te atiende otra. Si el portal no contesta, tampoco se da por cortada. Prueba: `tests/test_relevo.py`.
- **Si le pasa a un cliente:** que espere a que su compu regrese o le dé Seguir.

### La burbuja cerró con «Va, lo busco» y el resultado nunca llegó (auditoría, 1 dic 2026)
- **Causa:** si el trabajo de segundo plano acababa antes de que terminara la orden que lo pidió, su resultado se guardaba aparte y la burbuja nunca lo leía; como la app estaba viendo, tampoco salía como aviso.
- **Arreglo (5.89):** al cerrar la orden, lo que ya terminó de fondo va en la misma burbuja, después de lo que dijo Ónix. Prueba: `tests/test_relevo.py`.
- **Si le pasa a un cliente:** que lo pida otra vez; lo que hizo el trabajo de fondo queda en la plática.

### Un «va» justo después de cambiar de compu sale «No tenía nada esperando tu respuesta»
- **Causa:** la plática solo pasaba de una compu a otra por Syncthing, así que la compu nueva no sabía de qué hablaban; y un «va» suelto solo iba a Claude si lo último de Ónix era una pregunta.
- **Arreglo (5.84):** la nube manda lo último de la plática junto con la orden, y un «va» o «sí» a media plática (menos de 10 min, en cualquier compu) va a Claude con ese contexto. Lo de fuera sigue marcado y los permisos de verdad se contestan igual.

### El chat dice «Tu nube» y Inicio dice que atiende la Mac
- **Causa:** el chat preguntaba quién atiende una sola vez al abrirse.
- **Arreglo (5.84):** Inicio y el chat leen del mismo lugar y se actualizan cada 20 s y después de cada respuesta.

### Los links del chat salen enteros, con sus %20
- **Arreglo (5.84):** salen con su nombre («Ver vuelos»); los de sitios conocidos abren Safari y los demás enseñan su sitio y se copian al tocarlos. En la isla, un link raro enseña su sitio en vez del link entero.

### La foto sale como «Foto: 33794436-C914-….jpeg» y en la burbuja solo un puntito (27 nov 2026)
- **Causa:** la miniatura se hacía con `fs.map(miniatura)` y `map` le pasaba el número de la foto como tamaño, así que salía de 1 px (el puntito); la vista previa enseñaba el nombre que le pone el iPhone.
- **Arreglo (5.79):** la burbuja enseña la foto (tócala para verla grande), la vista previa es la miniatura con «Foto · 1.4 MB», a tu compu llega como «Foto 27 nov 07.31.jpeg» y con el teclado abierto ya no se enciman las sugerencias. Prueba: `tests/test_fotos_en_el_chat.py`.
- **Si le pasa a un cliente:** que cierre y abra la app para que tome la nueva; las burbujas viejas con puntito salen como «Foto».

## La página (onixpin.com)

### Avira (u otro antivirus) dice «Este es un sitio web de phishing» al abrir onixpin.com
- **Causa:** no es una lista pública (Google Safe Browsing la marca limpia, 27 nov 2026): es la base de Avira, que desconfía de un dominio de un mes con pantalla de entrar con contraseña, botones de Google y Apple y nombres de otras marcas (Spotify, WhatsApp, Canvas). Ayudaba a la sospecha que Cloudflare escondía el correo de contacto («[email protected]» con su script, como en los kits de phishing) y que la página no decía de quién era.
- **Arreglo:** el pie de todas las páginas y de entrar, registro, privacidad y términos dice «Ónix es de GAMZ, México.» con Privacidad, Términos y hola@onixpin.com sin esconder (`<!--email_off-->`), cada página trae su dirección canónica y `/.well-known/security.txt` dice a quién reportar. Prueba: `tests/test_sitio_confiable.py`.
- **Qué hacer:** reportar el falso positivo en https://www.avira.com/en/analysis/submit-url (lo quitan ellos, tarda días). Si a un cliente le sale, puede darle «Permitir» en Avira mientras tanto.

### Chrome ofrece traducir onixpin.com del español al inglés
- **Causa:** no es falla: la página dice bien que es español (`lang="es-MX"`) y Chrome ofrece traducir cuando su idioma es otro (inglés).
- **Arreglo:** el nombre «Ónix» del menú lleva `translate="no"` para que el traductor no lo cambie. No se bloquea la traducción: a quien lee en otro idioma le sirve.
- **Qué hacer:** en Chrome, en el aviso de traducir, «Nunca traducir español», o agregar Español en `chrome://settings/languages`.

### Una compu nueva de cliente podía recibir el nombre y la matrícula de Alex
- **Causa:** `vincular.py` crea el config.json de una compu nueva sin `config_version`; al arrancar, la migración de la versión 10 le escribía a esa compu el nombre, la matrícula, el estilo de tareas y la nube de Alex.
- **Arreglo:** esa migración ya no escribe datos de nadie (las compus de Alex ya están en la 11). Prueba: `tests/test_sitio_confiable.py`.
- **Si le pasa al cliente:** en su `config.json` quitar `usuario`, `sobre_mi`, `escuela`, `negocio`, `estilo_tareas`, `ciudad` y `nube.escritorio_remoto` si son los de Alex, y reiniciar su Ónix.

---

## Pin

### Pantalla con rayas de colores o mancha blanca
- **Causa:** pantalla GC9A01 rota por presión (el cristal o la tira flexible).
- **Qué hacer:** probar fuera de la caja; si sigue, cambiarla (8 cables: VCC 3V3, GND, SCL 12, SDA 11, CS 10, DC 13, RST 14, BLK 21). Meterla agarrándola de la placa azul, sin empujar el vidrio ni doblar la tira.

### La corona del Pin no cambia el volumen de la Mac
- **Log:** `Pin, volumen de la PC: macOS no me dijo el volumen`.
- **Causa:** la salida de audio (monitor por HDMI/DisplayPort) no tiene control de volumen en macOS y no había música abierta.
- **Qué hacer:** usar bocinas o audífonos conectados a la Mac, o subir el volumen en el monitor.

### El iPhone dice «No se puede conectar a la red» con Onix-XXXX (modo conectar)
- **Cuándo:** pasa sobre todo cuando el Pin ya no encuentra tu Wi-Fi (por ejemplo, porque se le borró de sus redes guardadas). Desde el 23 nov 2026 no se pudo conectar ningún Pin con su código.
- **Causa:** el Pin tiene una sola antena. Con su red prendida seguía buscando tu Wi-Fi viejo (la tarea de red probando cada red guardada hasta 20 s y el reintento automático del núcleo, que vuelve a empezar cada vez que no encuentra la red): la antena saltaba de canal y la red Onix-XXXX con ella.
- **Arreglo (Pin 0.9.10):** al entrar al modo conectar se apaga el reintento automático, `conectar_wifi` se sale solo, la red del Pin va en un canal del 1 al 11 y ya no se buscan redes mientras el cel está entrando. El reintento solo se prende al probar el Wi-Fi que escogiste en la página.
- **Si le pasa a un cliente:** cargarle el firmware 0.9.10 o más nuevo (por cable si el Pin no se conecta a ningún Wi-Fi).

### Mapa mental no entra en el Word
- **Log:** `No module named 'fitz'`.
- **Qué hacer:** `.venv/bin/pip install pymupdf` (Mac) y reiniciar.

---

## Para quien programa Ónix

### Un asunto de correo podía colarse como orden por el camino rápido
- **Causa:** lo que Ónix leía solo (correos, WhatsApp, notificaciones, Canvas, agenda, portapapeles) quedaba en la plática, y la siguiente sesión del cerebro lo leía sin el lector y sin la marca de «leyó algo de fuera».
- **Arreglo (5.82):** esas filas van marcadas y la sesión queda «de fuera», así que lo que mande datos pide tarjeta. Prueba: `tests/test_fuera_en_la_platica.py`.
- **Si le pasa a un cliente:** actualizar Ónix en la compu y la nube.

### Trabajos de programar: permisos, merges y «deshaz»
- **Causa:** después de ver su pantalla cada edición pedía tarjeta; `curl` a internet, `git stash clear` o `git -C . push` pasaban sin preguntar; un cliente podía pedir Opus en un Task; juntar podía abortar un merge tuyo o borrar lo arreglado en la copia, y «deshaz» decía que deshizo cuando no.
- **Arreglo (5.82):** editar la copia es libre; la terminal con internet o git compartido pregunta; un cliente siempre usa Sonnet; juntar revisa que tu carpeta esté libre y guarda la copia; «deshaz» no miente ni regresa lo ya subido. Pruebas: `tests/test_revision_permisos.py`, `tests/test_revision_programador.py`.

### En un trabajo de programar pide permiso por todo: correr su prueba, abrir su página, deshacer un cambio (3 dic 2026)
- **Lo que se veía:** con el juego y el cronómetro de la demo, cada paso salía con tarjeta «Usar Bash (después de leer algo de fuera en esta plática)», aunque no había leído nada de fuera.
- **Causa:** `Read`, `Grep` y `Glob` cuentan como «leer algo de fuera» (un archivo recibido puede traer instrucciones). En un trabajo de programar, el primer Read de su propia copia del repo prendía esa marca y desde ahí la terminal preguntaba siempre. Además abrir su propio `index.html` pedía tarjeta, y `git checkout -- archivo` contaba como cambiar de rama.
- **Arreglo (6.07):** en un trabajo de programar, leer y buscar dentro de su copia no marca nada; abrir un archivo de la copia que solo se ve (página, imagen, PDF) no pregunta, y verlo con `navegar` tampoco marca; `git checkout -- archivo` y `git restore archivo` son deshacer lo suyo. Sigue marcando (y entonces la terminal pregunta): internet, `ver_pantalla`, archivos de otra carpeta y lo que lea después de dar un clic en su página. La guía del trabajo le dice que vea su página con `navegar`. Prueba: `tests/test_programar_lo_suyo.py`.
- **Si le pasa a un cliente:** actualizar Ónix. Si usa `npm`, `pip install` o `curl`, la tarjeta es lo esperado (sale a internet).

### Un solo «prográmame…» abrió dos proyectos (3 dic 2026)
- **Lo que se veía:** con el cronómetro de la demo, a los 182 s había dos carpetas en Ónix › Programas, `crono` y `crono-expo`, del mismo pedido.
- **Causa:** el cerebro volvió a llamar a `programar` con otro nombre mientras el primer trabajo seguía, y `app.programa` abría otro sin revisar.
- **Arreglo (6.08):** `programador.repetido` busca un trabajo en curso (menos de 30 min) del mismo encargo: en un programa nuevo, el mismo nombre o casi el mismo texto; en un repo, casi el mismo texto. Si lo hay, no abre otro y contesta «Eso ya se está programando en …». Dos encargos distintos al mismo repo siguen corriendo a la vez. Prueba: `tests/test_programa_no_duplica.py`.
- **Si le pasa a un cliente:** actualizar Ónix. La carpeta que sobre se borra a mano de Ónix › Programas.

### Correr las pruebas borró tu config.json (el Pin dejó de funcionar)
- **Log:** `Ónix Pin: apagado aquí (en tu config.json no viene el Pin activo con su token)`, y en `onix.log` líneas raras como `iPhone (dictado): haz algo`.
- **Causa:** `nucleo/rutas.py` guarda los datos en la carpeta del proyecto, y las pruebas escribían ahí: correr `pytest` en la carpeta donde está tu Ónix instalado reescribía `config.json` (el Pin y su llave, el atajo, la voz…), `ajustes_tiempos.json` y `onix.log`. Pasó el 26 y 27 nov 2026 en la MacBook Air y en la Mac mini.
- **Arreglo (5.74):** `tests/conftest.py` pone `ONIX_DATOS_PRUEBAS` en una carpeta temporal antes de importar nada y `rutas.DATOS` la usa. Prueba: `tests/test_pruebas_no_tocan_tu_config.py`.
- **Qué hacer si ya te pasó:** revisar Ajustes en esa compu (atajo, voz, Pin) y volver a conectar el Pin con su código (app › Pin › Conectar a otro Wi-Fi) para que esa compu tenga otra vez su llave.

### Los trabajos de código tocaban la carpeta del proyecto directo y no había cómo juntarlos o deshacerlos
- **Causa:** «dile a Claude en X que…» trabajaba en tu carpeta, sin copia, con un solo modelo y sin subagentes; dos encargos al mismo repo se pisaban.
- **Arreglo (5.79):** «programar» trabaja en una copia aparte (git worktree en `.trabajos-onix` junto al repo, rama `onix/<nombre>`), abre VS Code en vivo, se revisa solo y al final pregunta «¿Lo junto?»; juntar sigue la línea `onix-juntar` del CLAUDE.md y «deshaz lo último» regresa las ramas. Prueba: `tests/test_programador.py`.
- **Si le pasa a un cliente:** si dice «No lo pude juntar… Choca con…», alguien cambió lo mismo en su rama: que diga «descártalo» y lo pida otra vez. Si una copia quedó colgada, «descártalo», o `git worktree prune` en el repo. Si no se abre VS Code, que instale el comando `code` (VS Code › Shell Command: Install 'code' command in PATH); sin editor funciona igual.

### Fuera de casa, Ónix no corría git ni tus scripts en su propia carpeta
- **Lo que se veía:** desde el cel le pedías «en la carpeta de onix cámbiate a main y baja lo nuevo» o «copia el estilo» y contestaba que por seguridad no, sin tarjeta. Con la Mac en casa no había cómo.
- **Causa:** en la carpeta de Ónix, cualquier comando que cambiara algo (git checkout, merge, commit, copiar) se negaba en seco para que el agente no tocara su propio código, también para el dueño.
- **Arreglo (5.87):** para ti es tarjeta con el comando exacto: git (status, pull, push, checkout, merge, commit, stash…), tus scripts (REINICIAR, SUBIR_A_*) y copiar dentro del repo. «git push» entra en el sí de 10 min de una actualización. Sigue negado: los clientes, editar archivos a mano (sed, >, echo), los permisos, URLs, forzar o borrar ramas sin tarjeta, y los git que corren otro programa (-c, --upload-pack, ext::). Si en la plática se leyó algo de fuera, la tarjeta lo avisa. Prueba: `tests/test_onix_desde_la_calle.py`.
- **Cómo pedirlo:** «en la Mac mini, en la carpeta de onix corre git push origin main pin-joya» y luego «…corre nube/SUBIR_A_NUBE.command». Te llega la tarjeta en la app.

### «Busca en mis correos algo de Apple» pidió mandar un correo y avisó de una «instrucción escondida» que era de Ónix
- **Log:** `Pide permiso: Mandar un correo a  (no está en tus contactos) | mcp__onix__correo_mandar {}` y luego `Lector seguro: correo, … 1 instrucciones escondidas`. En el chat: «el resumen de la herramienta traía una instrucción escondida para usar otra herramienta de búsqueda, que no hice».
- **Causa:** Haiku escogió `correo_mandar` sin datos para una búsqueda, y la tarjeta vacía se aprobó. Después usó `correo` (solo los sin leer), cuya respuesta trae una nota de Ónix («para correos de alguien, búscalos con correo_buscar»); esa nota iba pegada al texto de los correos, el lector seguro la tomó por una orden escondida en un correo y mandó un aviso falso al cel.
- **Arreglo (5.88):** mandar un correo o un WhatsApp sin a quién o sin qué se niega solo, sin tarjeta, y le dice al cerebro que para buscar use `correo_buscar`. Las notas de Ónix viajan aparte del contenido (una llave del resultado que ningún correo puede poner) y se agregan después del lector. La guía cubre «busca en mis correos…» y «¿me llegó algo de…?». Prueba: `tests/test_buscar_correo_no_manda.py`.

### Seguridad: comandos de «solo lectura» que podían correr programas o escribir archivos
- **Lo que se veía:** nada; lo encontró una auditoría (dic 2026). Un comando que parecía solo leer pasaba sin tarjeta aunque llevara adentro otro programa o mandara su salida a un archivo.
- **Causa:** el analizador de «solo lectura» veía la primera palabra de cada tramo, aceptaba cmdlets por su verbo (cualquier «Format-…» o «Measure-…») y usaba la misma regla para Bash y PowerShell, sin fijarse en las opciones que escriben.
- **Arreglo (5.90):** cada terminal tiene su análisis y los dos son listas de lo permitido: cmdlets completos, bloques `{ }` que solo comparan propiedades, programas y filtros de Bash con sus opciones, y en git solo ver (sin opciones que escriben o corren otro programa, y `branch` solo para listar). Después de leer algo de fuera ya no se usa ese analizador: solo pasa un comando exacto de una lista corta, sin tuberías, comodines ni comillas con comandos, y tu «sí» a un comando vale para ese comando, no para toda la terminal (salvo en un proyecto que tú pediste). Pruebas: `tests/test_terminal_solo_lee.py`, `tests/test_fuera_no_saca_datos.py`.
- **Si le pasa a un cliente:** actualizar Ónix. Si ahora le llega tarjeta por un comando de leer con tuberías después de abrir un correo o una página, es lo esperado.

### Seguridad: llaves y contraseñas que se leían con comodines, búsquedas o por otro camino
- **Lo que se veía:** nada; auditoría de dic 2026. Los archivos de llaves se reconocían por su nombre escrito tal cual.
- **Causa:** un comodín, un enlace, una ruta con `..` o una búsqueda en la carpeta que los contiene no traen el nombre completo; tampoco estaban en la lista los historiales de la terminal, los perfiles de los navegadores ni los llaveros.
- **Arreglo (5.90):** la ruta se resuelve antes de comparar (~, enlaces, mayúsculas), un comodín que le pueda atinar a un secreto cuenta como secreto, y buscar (Grep o Glob) en tu carpeta personal, la de Ónix, `~/.onix` o una carpeta de llaves lleva tarjeta salvo que el filtro los deje fuera (`*.py`). Se agregaron historiales, perfiles de navegador y llaveros. Como siempre: con tarjeta, y después de leer algo de fuera, nunca. La llave pública de las actualizaciones (`nucleo/llave_actualizaciones.pub`) queda protegida contra escritura. Prueba: `tests/test_secretos_por_ruta.py`.
- **Si le pasa a un cliente:** actualizar Ónix. En un proyecto que él pidió sobre una carpeta, buscar dentro de esa carpeta sigue sin tarjeta.

### Seguridad: después de leer algo de fuera se podían sacar datos sin tarjeta
- **Lo que se veía:** nada; auditoría de dic 2026. Con un correo o una página ya leídos, varias acciones que llevan datos hacia afuera no preguntaban.
- **Causa:** abrir una página solo se revisaba si la dirección traía `?` o `=`; un código de 6 dígitos no contaba como dato; abrir una página con la terminal o con «abre sitio.com» contaba como inofensivo; las carpetas de red (`\\compu\carpeta`) se trataban como carpetas normales; leer un documento con un conector de claude.ai no contaba como leer algo de fuera; y los botones de enviar, borrar o aceptar se tocaban igual que cualquier otro.
- **Arreglo (5.90):** después de leer algo de fuera, abrir una página solo pasa si el sitio ya se había abierto en esa plática antes de la lectura (o lo aprobaste), revisando toda la dirección; escribir 4 o más dígitos seguidos pregunta; abrir una página con la terminal o con `abrir_app` se trata como `abrir_url`; las carpetas de red llevan tarjeta siempre y se niegan después de leer algo de fuera; leer con un conector marca la plática; tocar un control que diga enviar, mandar, eliminar, borrar, aceptar, confirmar, comprar, pagar, publicar o compartir pregunta; y un recordatorio o una rutina cuyo texto parece una orden para Ónix también. Prueba: `tests/test_fuera_no_saca_datos.py`.
- **Si le pasa a un cliente:** actualizar Ónix. Verá más tarjetas al navegar después de leer correos: abrir un sitio nuevo o darle a «Enviar» ahora se le pregunta.

### Seguridad: código armado por partes y el candado de la carpeta de Ónix
- **Lo que se veía:** nada; auditoría de dic 2026. Sin haber leído nada de fuera, un comando podía escribir en la carpeta de Ónix sin tarjeta.
- **Causa:** el candado buscaba el nombre de la carpeta en el texto del comando, y el código de una sola línea (`python -c`) se revisaba buscando palabras: armando las rutas y los nombres por pedazos, ninguno de los dos lo reconocía.
- **Arreglo (5.90):** `python -c`, `node -e` y el código por tubería o heredoc llevan tarjeta siempre; correr un script que no está en las carpetas de documentos de Ónix también; un comando que escribe y arma su destino con `$( )`, backticks, `${ }` o comodines pregunta; escribir fuera de las carpetas de Ónix se detecta también en rutas de Mac; y el candado de la carpeta de Ónix resuelve las rutas del comando (siguiendo sus `cd`, comodines y enlaces). Un comando que «solo lee» en la carpeta de Ónix pasa sin tarjeta únicamente si es de los exactos. Pruebas: `tests/test_terminal_solo_lee.py`, `tests/test_candado_onix_resuelto.py`.
- **Si le pasa a un cliente:** actualizar Ónix. Si Ónix le pide permiso para «Correr código escrito en el momento» al hacer un documento, es este cambio: que lo permita si él lo pidió.

### Seguridad: los proyectos con archivos de otros podían correr código que nadie revisó
- **Lo que se veía:** nada; auditoría de dic 2026.
- **Causa:** en un proyecto de archivos solo se revisaba lo que se escribía como código; lo escrito en un `.txt` o un `.json` no, y después se podía correr. El revisor buscaba palabras completas y no reconocía nombres armados por partes.
- **Arreglo (5.90):** cada intérprete solo corre archivos de código (`.py`, `.js`, `.sh`) de la carpeta del proyecto, y su contenido (con los módulos de la carpeta que importa) se revisa en el momento de correrlo, se haya escrito como se haya escrito; un programa que venía en la carpeta no se corre; y el revisor niega también el código armado por partes. Prueba: `tests/test_proyecto_ajeno_corre.py`.
- **Pendiente:** esto cierra lo que se probó, pero sigue siendo una lista de lo prohibido. La defensa de fondo es correr estos proyectos en una caja sin red (sandbox); queda para después.
- **Si le pasa a un cliente:** actualizar Ónix. Si un proyecto se detiene con «Ese archivo no es de código», que lo vuelva a pedir.

### Seguridad: el botón «Abrir en Drive» de un proyecto podía llevar a otra página
- **Causa:** el link salía del `resultado.json` que escribe el agente del proyecto, y la app lo pintaba sin revisarlo.
- **Arreglo (5.90):** al leer el resultado se borran `link` y `drive_id` (solo los pone Ónix después de subir el archivo a tu Drive), y la app solo vuelve tocable un link de `drive.google.com` o `docs.google.com`. Prueba: `tests/test_proyecto_link_drive.py`.
- **Si le pasa a un cliente:** actualizar Ónix y la app.

### Seguridad: una petición del Pin sin hora se podía reenviar más tarde
- **Causa:** el Pin recién prendido no sabe la hora y se le aceptaba así en todas sus rutas; los números de un solo uso de esas peticiones vivían 10 minutos y solo en memoria. Además el puente leía cuerpos de hasta 64 MB antes de revisar la firma.
- **Arreglo (5.90):** sin hora solo se acepta la petición de estado del Pin, y sus números de un solo uso se guardan en disco (`~/.onix/pin_sin_hora`), así que no se repiten ni después de reiniciar. Antes de revisar la firma el puente lee 1 MB como máximo; solo las rutas de audio del Pin, con la firma completa y en hora, llegan a más. Prueba: `tests/test_pin_sin_hora.py`.
- **Si le pasa a un cliente:** actualizar Ónix en la compu. Si su Pin deja de mandar la voz justo al prender, que espere a que pida su estado una vez (ahí toma la hora). No se pudo probar con el firmware: si un Pin manda la voz antes de saber la hora, el log dirá «firma del Pin rechazada … (hora fuera de rango)».

### Seguridad: la nube aceptaba cuerpos de 512 MB en cualquier ruta
- **Causa:** todas las rutas POST de `/app` y `/api` leían hasta 512 MB y el tope de cada una se revisaba con el cuerpo ya en memoria: con una sesión o un token válidos, un envío gigante a una ruta de puro JSON se leía entero.
- **Arreglo (5.90):** cada ruta tiene su tope (`TOPES_DE_CARGA` en `nube/servidor.py`) y se revisa en el tamaño que anuncia la petición, antes de leer nada. Las que reciben audio, archivos o fotos conservan el suyo (grabaciones, el + del chat, proyectos, tu firma, plantillas, el Walkie y sus grupos, el buzón, el túnel); las demás aceptan 256 KB. Una ruta nueva que no esté en la tabla queda con 256 KB. Prueba: `tests/test_tope_por_ruta.py`.
- **Si le pasa a un cliente:** si algo de la app contesta «Demasiado grande» (413) al mandar un archivo o un texto muy largo, esa ruta necesita su renglón en `TOPES_DE_CARGA` con el tamaño que de verdad recibe.

### Oracle quitó la máquina de la nube al acabarse la prueba gratis (6 dic 2026)
- **Lo que se veía:** la app del cel sin contestar, `SUBIR_A_NUBE` con «scp: Connection closed» o «Operation timed out», en la Mac «Tor no encontró la dirección de tu nube», y en `Tailscale status` la nube «offline, last seen 2d ago».
- **Causa:** la cuenta de Oracle era de prueba (30 días de créditos y 30 de gracia). Al acabarse, Oracle recupera lo que no es Always Free: borró la máquina, que era de paga. El disco `onix-nube (Boot Volume)` es Always Free y se quedó, con todo lo de la nube (cuentas, mensajes, llaves de Tailscale y del .onion). Avisó por correo el 6 nov («expires») y el 6 dic («has ended»).
- **Arreglo:** crear una máquina gratis que arranque con ese disco: `VM.Standard.A1.Flex`, 2 OCPU y 12 GB (el disco es Ubuntu 24.04 aarch64, solo arranca en ARM), misma red, «No SSH keys». En la consola: Create instance › Change image › Boot volumes › `onix-nube`. Si contesta «Out of capacity for shape VM.Standard.A1.Flex», no hay A1 libres para cuentas gratis en Querétaro: `bash nube/REVIVIR_EN_ORACLE.command` la pide cada 90 s hasta que salga. Prueba: `tests/test_revivir_en_oracle.py`.
- **La llave de API para ese guion (una vez):** `brew install oci-cli`. En la consola de Oracle: tu perfil › User settings › API keys › Add API key › Generate API key pair › Download private key › Add, y copiar el «Configuration file preview». En la Terminal: `mkdir -p ~/.oci`, mover el `.pem` bajado a `~/.oci/oracle_api.pem`, `pbpaste > ~/.oci/config`, poner en ese archivo `key_file=~/.oci/oracle_api.pem` y `chmod 600` a los dos. Esa llave no va en el repo ni en ningún chat.
- **Al revivir:** la IP pública cambia si no estaba reservada: revisar el túnel del Pin (`docs/pin-nube-wireguard.md`). Tailscale y el .onion vuelven solos porque sus llaves viven en el disco.
- **Para que no se repita:** Oracle puede recuperar las máquinas Always Free que vea inactivas 7 días (CPU, red y memoria abajo de 20 %), y no promete lugar al volver a crearlas. Pay As You Go deja lo gratis sin costo y pide una autorización de 100 USD a la tarjeta, que Oracle revierte.
- **Si le pasa a un cliente:** su nube vive en este mismo servidor: vuelve cuando vuelve la máquina. Sus compus siguen funcionando en casa mientras tanto.

### «Walkie: Hay demasiadas esperas abiertas de tu cuenta» (día de la Expo, 4 dic 2026)
- **Lo que se veía:** 26 veces en el log de la Mac entre las 15:12 y las 18:51. En el dispositivo al que le tocaba, la lista de Mensajes y el chat abierto dejaban de ponerse al día solos.
- **Causa:** el hub daba 4 esperas largas por cuenta. La app ocupa 2 (la lista y el chat abierto) y cada compu prendida otra, tuviera o no al Pin: con la PC en la Expo, la Mac en casa y el cel ya estaban las 4. Y tras el 429 la app y la compu volvían a pedir con espera, así que les tocaba 429 otra vez.
- **Arreglo (6.15):** el hub da 8. Una compu de relevo sin el Pin cerca pregunta cada 30 s sin esperar (no ocupa lugar). Tras un 429, la compu y la app (`app_cel/src/escucha.js`) siguen preguntando sin espera y luego vuelven a intentar la espera larga. Pruebas: `tests/test_walkie_esperas.py` y `app_cel/src/escucha.test.mjs`.
- **Si le pasa a un cliente:** actualizar su nube y sus compus; mientras, cerrar la app en el dispositivo que no esté usando.

### Con la nube caída el log dice «Nube: otra vez en línea» cada 30 s y nunca llega el aviso (4 y 8 dic 2026)
- **Lo que se veía:** «no pude subir (…)» y 10 s después «otra vez en línea», una y otra vez, con la nube sin contestar. El aviso «La nube de Ónix no contesta desde hace 15 minutos» nunca salía.
- **Causa:** tras una falla el latido se pospone 30 s; la vuelta siguiente no tenía nada que mandar, no hablaba con la nube y eso contaba como éxito: borraba el error y reiniciaba la cuenta de los 15 minutos.
- **Arreglo (6.14):** una vuelta solo cuenta como «volvió» si la nube contestó algo en esa vuelta (`eventos._contesto`). El aviso de los 15 minutos dice qué revisar según por dónde va la nube (Tor, internet o Tailscale). Prueba: `tests/test_nube_caida_de_verdad.py`.
- **Si le pasa a un cliente:** actualizar Ónix; con la versión vieja, creerle al «no pude subir», no al «otra vez en línea».

### Al arrancar, «Tor no está prendido» y «no pude traer lo de la app desde tu nube» (2 al 8 dic 2026)
- **Lo que se veía:** en los 5 arranques de la Mac, las primeras preguntas a la nube fallaban con «Tor no está prendido en esta compu» y, en la misma fracción de segundo, «Tor: prendido». Los ajustes de la app no se traían al arrancar (llegaban 30 s después).
- **Causa:** Tor se prendía después del puente del Pin y de la agenda, y su puerto tarda un momento en abrir.
- **Arreglo (6.13):** Tor es lo primero que prende `iniciar_servicios`, y `nube_segura.por_tor` le espera hasta 6 s a un Tor recién prendido (`tor_local.recien_prendido`). Con Tor apagado de verdad sigue fallando al momento y nunca sale por otro lado. El MCP de Ónix (Claude de escritorio) ya dice el motivo de Tor en vez de «revisa Tailscale». Prueba: `tests/test_tor_arranque.py`.
- **Si le pasa a un cliente:** solo aplica a quien tenga su nube por .onion; actualizar Ónix.

### Mensajes nunca enseña «Por Tor» aunque el cel sí va por Tor (anotado el 3 dic 2026)
- **Causa:** por onixpin.com la nube solo sabe que vienes por Tor por la cabecera `CF-IPCountry: T1` de Cloudflare, y esa cabecera solo llega con «IP Geolocation» prendido en el dominio (Cloudflare › Network › IP Geolocation). Apagado, `por_tor()` dice que no y la pastilla no sale. Por el .onion no depende de Cloudflare.
- **Arreglo:** no es de código: prender IP Geolocation en Cloudflare para ese dominio. Está explicado en `docs/TOR.md` («Por Tor» en Mensajes).
- **Si le pasa a un cliente:** revisar ese ajuste en el Cloudflare de su dominio; la pastilla es un indicador, sus mensajes van cifrados igual con o sin ella.

### El Pin se va con la compu que contesta más rápido, no con la primera de «Tus compus» (3 dic 2026)
- **Lo que se veía:** en casa, con la PC y la Mac prendidas, el Pin se conectó a la Mac aunque la PC va primero en «Tus compus».
- **Causa:** el Pin pregunta «ONIX?» por UDP y se queda con la primera respuesta (escucha 1.5 s). Todas las compus contestaban al momento: ganaba la más rápida de la red.
- **Arreglo (6.12):** la compu que atiende según la nube contesta al momento; las de relevo esperan 0.4 s por su lugar en el orden (tope 1.2 s, cabe en lo que escucha el Pin). Con nube vieja o sin nube, espera «tu otra compu». Si la primera no está en esa red, el Pin se va con la siguiente, medio segundo después. Prueba: `tests/test_pin_orden_de_compus.py`.
- **Falta en el firmware:** el Pin solo vuelve a buscar cuando pierde a su compu; si ya estaba con la Mac y luego prendes la PC, se queda con la Mac hasta que la pierda o lo reinicies.
- **Si le pasa a un cliente:** actualizar Ónix en todas sus compus (con una sola vieja, esa sigue contestando al momento) y revisar el orden en App › Tus compus.

### Los trabajos de fondo de un cliente podían correr en Opus (revisión, 3 dic 2026)
- **Lo que se veía:** nada; quedó anotado para revisar. `modelo_tareas` viene en «opus» de fábrica y los clientes piensan con la llave de GAMZ.
- **Causa:** el tope de «solo Sonnet y Haiku para clientes» vivía en programar (`programador.modelos`). `tarea_en_segundo_plano`, los Proyectos y el modelo de la plática tomaban lo que dijera la config.
- **Arreglo (6.11):** `jarvis._modelo_permitido` cambia a Sonnet cualquier modelo que no sea Sonnet o Haiku cuando la Ónix no es la del dueño, y por ahí pasan todos los agentes (`_opciones`, el cambio de modelo de cada orden, Proyectos y redactar). Prueba: `tests/test_cliente_sin_opus.py`.
- **Si le pasa a un cliente:** actualizar su Ónix (compu y nube). En su log, «Cerebro: …» nunca debe decir opus.

### Seguridad: el modo privado no tenía tope de uso
- **Causa:** la ruta de la nube que le habla a Venice aceptaba cualquier cantidad de llamadas con un token válido.
- **Arreglo (5.90):** 300 llamadas por día por token; al pasarse contesta 429 y Ónix dice que el modo privado llegó a su tope de hoy. Prueba: `tests/test_privado_tope.py`.
- **Si le pasa a un cliente:** si de verdad lo usa tanto, subir `PRIVADO_AL_DIA` en `nube/servidor.py`; el contador se reinicia a medianoche (UTC) y al reiniciar la nube.

### Con una actualización aprobada, «git push origin --force main» pasaba sin tarjeta (auditoría, 1 dic 2026)
- **Causa:** la regla de «subir a GitHub» aceptaba cualquier nombre después de origin y el «-» cabía en los nombres: en los 10 min de una actualización aprobada pasaban solos `git push origin --force main`, `main --force`, `-f main`, `--delete pin-joya` y `--mirror`. Además, desde la calle salían con tarjeta (en vez de negarse) `git checkout -B main origin/otra`, `git stash clear`/`drop`, `git commit --no-verify` y `cp config.json nube/web/…`, y contaban como operación de repo `git push -fu`, `git pull /tmp/malo main` y `cd …/onix/../otro`.
- **Arreglo (5.89):** después de origin ningún argumento puede empezar con «-» ni llevar «:» o «+»; lo demás pide tarjeta. En la carpeta de Ónix se niegan las opciones juntas con f o d (`-fu`), `-B` y `-M` en ramas, `stash clear`/`drop`, `--no-verify` y `commit -n`, cualquier remoto que no sea origin o un .bundle, un cd con «..», y copiar llaves o el config.json, o hacia nube/web (se publica en onixpin.com). Prueba: `tests/test_onix_desde_la_calle.py`.
- **Si le pasa a un cliente:** actualizar Ónix en la compu y la nube.

### Grupos: la app prometía «ni el servidor puede leerlo» y la página dejaba correr cualquier script (auditoría del cifrado, 1 dic 2026, A1)
- **Causa:** la app es una página que sirve la nube de cada quien, y su CSP solo traía `frame-ancestors`, `object-src` y `base-uri`: sin `script-src` ni `connect-src`. Un script inyectado en cualquier pantalla del mismo origen podía usar las llaves de los grupos y mandar afuera lo ya descifrado. Y quien sirve la página puede cambiarla, cosa que la frase «ni el servidor puede leerlo» no decía.
- **Arreglo (5.91):** la nube sirve la app con `default-src 'self'`, `script-src` con el sha256 del script del bundle (lo calcula ella sobre lo que sirve), `connect-src 'self'` más el Pin en su red, y lo demás cerrado; el panel y la pantalla de entrar llevan la suya, con sus scripts por hash. Se quitaron los dos `innerHTML` propios. La línea fija ahora dice «Cifrado de extremo a extremo: el servidor solo guarda paquetes cifrados. Verifiquen sus números en persona.» y `docs/GRUPOS.md` explica que quien sirve la app podría cambiarla. Pruebas: `tests/test_csp_app.py` y `app_cel/src/grupos/promesa.test.mjs`.
- **Si le pasa a un cliente:** si después de actualizar la app abre en blanco o algo deja de cargar, la consola del navegador dice qué bloqueó («Refused to…»). Para salir del apuro, `"csp_solo_avisar": true` en la config de su nube y reiniciarla; luego se agrega a `csp_app` lo que de verdad haga falta y se quita el interruptor.

### Grupos: si colaban un cel ajeno en tu propia cuenta, tu app no te decía nada (auditoría del cifrado, 1 dic 2026, M1)
- **Causa:** al aprobar a alguien, una nube tramposa podía agregar a la respuesta un KeyPackage suyo con la cuenta de esa persona y otro dispositivo. La app del admin lo aceptaba (la cuenta coincidía) y la app de la persona se saltaba los demás cels de su propia cuenta: ni aviso ni «sin verificar». El cel colado leía el grupo.
- **Arreglo (5.91):** los demás cels de la cuenta propia se tratan como los de cualquiera: aviso «Tu cuenta tiene otro cel en este grupo que este cel no conoce» en la plática y en «Tu número de seguridad», con su número para compararlo, y cuenta como sin verificar. Al aprobar, el admin ve con cuántos cels entra la persona antes del segundo toque, y si cambian entre un toque y otro no se aprueba. Prueba: `app_cel/src/grupos/integracion_hub_malo.test.mjs` (con el hub de verdad y una nube tramposa).
- **Si le pasa a un cliente:** si le sale ese aviso y solo tiene un cel, que no mande nada delicado, que un admin saque su cuenta del grupo y que vuelva a entrar con un código nuevo. Si sí tiene dos cels, que compare el número en el otro y lo marque como verificado.

### Grupos: quién era admin lo decía el servidor (auditoría del cifrado, 1 dic 2026, M2)
- **Causa:** cada app solo aplicaba cambios del grupo que vinieran de un admin, pero tomaba los admins de la lista del servidor. Un servidor tramposo, con un miembro del grupo de su lado, marcaba a ese miembro como admin y sus cambios (meter o sacar gente) sí se aplicaban.
- **Arreglo (5.91):** los admins viven dentro del grupo. Quien crea es el primero; quien entra los lee de su Welcome (una extensión cifrada y firmada por quien lo metió); nombrar a otro es un mensaje cifrado de un admin que cada cel guarda. La app aplica cambios solo de los admins de su propio estado, y si el servidor afirma un rol que el grupo no dio, lo ignora y avisa en la plática. Si sale el único admin, su app deja nombrado al que sigue. En un chat de dos («directo») las dos cuentas son admins y nunca entra una tercera. Pruebas: `app_cel/src/grupos/integracion_hub_malo.test.mjs`.
- **Si le pasa a un cliente:** «El servidor dice que X es admin, pero el grupo no le dio ese papel» quiere decir que el último admin salió sin dejar a nadie (borró sus datos o su cuenta) o que el servidor miente. En los dos casos ese grupo ya no puede meter ni sacar gente: se sigue platicando y, si hace falta cambiarlo, se arma uno nuevo.

### Grupos: el servidor podía hacer que la app de un admin sacara a cualquiera (auditoría del cifrado, 1 dic 2026, M3)
- **Causa:** la app del admin le mandaba su Remove, sola, a toda cuenta del grupo que la lista del servidor ya no trajera. Con omitir a alguien de la lista, el servidor lo sacaba sin que nadie tocara nada.
- **Arreglo (5.91):** el Remove automático solo sale para quien salió por su cuenta (`por_quitar`). Si el servidor ya no trae a alguien que sigue en el grupo, sale un aviso en la plática y el admin decide en Miembros («Sacar del grupo»). Prueba: `app_cel/src/grupos/integracion_hub_malo.test.mjs`.
- **Si le pasa a un cliente:** «El servidor ya no tiene a X en este grupo, pero su cel sigue con las llaves» sale cuando la cuenta de X se borró del Walkie o cuando el servidor falla. Si X ya no debe estar, el admin lo saca desde Miembros; si sí, que X vuelva a pedir entrar con un código nuevo.

### Grupos: si el servidor soltaba un mensaje nadie lo notaba, y podía adelantar su borrado (auditoría del cifrado, 1 dic 2026, M4)
- **Causa:** MLS firma cada mensaje, pero no dice que estén todos: un mensaje que el servidor no entregaba simplemente no aparecía. Y la hora de cada mensaje era la del servidor, que va en claro: con atrasarla, el cel borraba el mensaje antes de tiempo.
- **Arreglo (5.91):** cada cel numera sus mensajes dentro de lo cifrado y, si a otro cel le llega un salto, pinta «Puede faltar un mensaje de X». La hora del remitente también va cifrada: con ella se pinta y se cuenta el borrado; la del servidor queda de respaldo y, si difieren mucho, gana la que conserva el mensaje, sin pasar de cuando llegó. Pruebas: `app_cel/src/grupos/grupos.test.mjs` (M4) e `integracion_hub_malo.test.mjs`.
- **Si le pasa a un cliente:** «Puede faltar un mensaje de X» sale si el servidor lo soltó, si a X se le fue la conexión justo al mandarlo y no lo volvió a mandar, o si el mensaje se borró por el tiempo del grupo antes de que este cel lo viera. Que le pregunte a X. Si sale seguido con buena conexión, revisar el log del hub.

### Grupos: la librería del cifrado iba con rango abierto y con avisos de seguridad sin revisar (auditoría del cifrado, 1 dic 2026, M5)
- **Causa:** `app_cel/package.json` pedía `"ts-mls": "^2.0.0"`: una instalación nueva podía traer otra versión sin que nadie lo decidiera. Y el repositorio de la librería publicó 8 avisos de seguridad el 26 y 27 de noviembre de 2026, casi todos sin versión corregida anotada.
- **Arreglo (5.91):** `ts-mls` 2.0.0 y `@noble/hashes` 2.4.0 van fijas, sin `^`, y el lock conserva su huella. Los 9 avisos se revisaron uno por uno contra el código instalado: todos están corregidos en la 2.0.0, salvo un punto menor (no comparar el grupo ni la época de un mensaje de aplicación), que la app ya revisa por su cuenta. La tabla está en `docs/GRUPOS.md`. Prueba: `app_cel/src/grupos/ghsa.test.mjs`.
- **Si le pasa a un cliente:** nada que hacer en su cel. Al subir de versión de `ts-mls`, instalar con `npm ci`, volver a leer los avisos y correr las pruebas de `src/grupos`.

### Grupos: el relleno de las notas de voz dejaba ver su duración de 2 en 2 segundos (auditoría del cifrado, 1 dic 2026, M7)
- **Causa:** las notas se rellenaban a múltiplos de 64 KB y el WAV pesa 32 KB por segundo: el servidor veía la duración con 2 s de error, y el documento decía «así el hub no sabe cuánto dura».
- **Arreglo (5.91):** el escalón sube a 256 KB, unos 8 s (`BLOQUE_VOZ` en `app_cel/src/grupos/voz.js`); una nota corta cuesta 256 KB de datos. `docs/GRUPOS.md` dice lo que sí se ve: la duración en escalones de 8 s y que el mensaje es una nota. Prueba: `app_cel/src/grupos/grupos.test.mjs` (M7).
- **Si le pasa a un cliente:** nada. Las notas de antes se siguen oyendo; si alguien se queja del gasto de datos, el escalón se puede bajar en `BLOQUE_VOZ` (cada cel abre notas de cualquier escalón).

### Grupos: las bajas de la auditoría del cifrado (1 dic 2026, B1 a B10)
- **Causa:** diez detalles chicos que la auditoría encontró: el almacén prometía de más y no dice que no protege de regresar un registro (B1, B2); cualquier error al leer lo guardado borraba llaves e historial sin avisar (B3); al escanear un cel de alguien con dos decía «quedó verificado» aunque no (B4); `con_llaves` se comparaba como si fuera verdadero o falso y el hub manda un número (B5); se guardaban llaves viejas de más (B6); un grupo sin altas ni bajas nunca renovaba sus llaves (B7); un Welcome metía al cel a un grupo que no pidió (B8); un «no se pudo abrir» se callaba si el servidor decía que el mensaje era tuyo (B9); y el hub guardaba dos veces el mismo paquete (B10).
- **Arreglo (5.91):** textos honestos en `almacen.js` y `docs/GRUPOS.md` (B1, B2); solo se empieza de cero si lo guardado de verdad ya no se descifra, y se avisa (B3); «Este cel de Beto quedó verificado; falta otro» (B4); `!con_llaves` (B5); una época y cuatro generaciones de llaves viejas (B6); la app del admin renueva sola cada semana, en silencio (B7); un Welcome solo abre un grupo que ese cel pidió, o un chat de dos (B8); lo propio se reconoce por su huella, no por lo que diga el hub (B9); y el hub contesta 409 `repetido` a un paquete idéntico (B10). Pruebas: `app_cel/src/grupos/grupos.test.mjs` (B3 a B9) y `tests/test_walkie_grupos.py::test_el_mismo_paquete_no_se_guarda_dos_veces`.
- **Si le pasa a un cliente:** «Lo guardado de tus grupos en este cel ya no se pudo abrir y se borró»: sus grupos siguen existiendo, que pida que lo inviten otra vez. «No se pudo leer lo guardado de los grupos»: que cierre la app y la abra de nuevo; no perdió nada. Si tiene dos cels y uno no entra solo a un grupo, en ese cel aparece el grupo con «Entrar con este cel».

## Avisos que no son fallas

- `Isla: la ventana se trabó 150–500 ms` unos 30 s después de arrancar: es la ventana de Ajustes armándose. Una vez por arranque.
- `Pin: el firmware no compiló` seguido de `firmware compilado` al minuto: compiló a media edición.
- `Puente: token equivocado ... sin X-Onix-Token`: algo en la red tocó el puerto de Ónix sin llave (el Pin con firmware viejo o un escáner). Se rechaza.
- `Pin: no pude abrir el puerto ... Address already in use`: había dos Ónix abriendo a la vez; el segundo se cierra.

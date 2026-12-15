*[English](../how-it-works/04-la-gomita.md)*

# La gomita y las sesiones de Claude Code

*Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77».*

La gomita enseña hasta 4 sesiones de Claude Code (las más recientes) con su proyecto, su estado y cuánto llevan. Los estados vienen de los hooks: `UserPromptSubmit` y `PostToolUse` = trabajando (coral), `Notification` de permiso o pregunta = te necesita (amarillo), `Stop` = terminó (verde), `SessionEnd` = se quita. Una sesión que lleva más de 3 horas sin señales se borra sola. Del lado de la página, `estadoClaude()` apaga a «en pausa» una «trabajando» sin señales en 12 min y una «te necesita» de más de 30 min.

## La × para quitar una sesión

Hasta la 5.22 solo se podían quitar las sesiones que ya habían terminado, y una en pausa se quedaba en la lista. Desde la 5.23 se quitan todas menos dos: la que está trabajando y la que dejó algo corriendo.

1. `pintarClaude()` en `ui/index.html` dibuja el botón `.x` cuando la sesión trae `id` y su estado en la página no es «trabajando» ni «fondo» (contestó y dejó un comando o un subagente corriendo). Esas dos llevan un `span` vacío para que la fila no se mueva.

2. Al tocarla, la fila hace la animación de salida (`.sale`), a los 180 ms la página la quita de su lista y vuelve a pintar, y manda `{"tipo": "sesion_quitar", "id": ...}` por el canal.

3. `Puente.desde_js` llama a `Cerebro.quitar_sesion(sid)`. Python lo vuelve a revisar aunque la página ya lo filtre: no hace nada si el estado es «en segundo plano», ni si es «trabajando» y dio señales hace menos de 12 minutos (`SESION_SIN_ACTIVIDAD`, lo mismo que usa la isla para pintarla en pausa). Si pasa, con `_candado_sesiones` la saca de `sesiones` y la apunta en `_cerradas` con la hora.

4. Si la sesión te estaba esperando, `_soltar_permisos_claude(sid)` quita su tarjeta de permiso junto con ella. Luego `_mandar_sesiones()` le regresa la lista buena a la página.

5. Para que no regrese sola: `revisar_sesiones_claude()` (que lee el historial cada minuto) se salta una sesión cerrada si su última actividad no es más de 5 s más nueva que cuando la cerraste. Si esa sesión vuelve a trabajar, el siguiente hook la saca de `_cerradas` y aparece de nuevo.

**¿Por qué esas dos no?** Una sesión trabajando o con algo corriendo es información viva: si la quitas, el siguiente `PostToolUse` la regresa en segundos. Una en pausa, una terminada o una que te espera ya no cambia hasta que le escribas o le contestes, así que quitarla solo limpia. Una que dice trabajando pero lleva 12 minutos sin dar señales cuenta como en pausa. Prueba: `tests/test_quitar_sesion.py`.

## Tarjetas debajo de la respuesta

Cuando una orden trae datos con forma (tu agenda, la canción, el clima, el dólar), la isla los enseña como tarjeta en `#tarjeta`, debajo del texto de la respuesta. No hay código nuevo para dibujar el contenido: se reusa el que ya armaba las pantallas del Pin.

1. En `_procesar_real`, después de cada acción: si `acc.get("tipo")` está en `_CON_TARJETA` (`agenda`, `entregas`, `recordatorio`, `spotify`, `spotify_reproducir`, `correo`, `clima`, `dolar`), lanza `_pin_resultado(acc, r, _IslaPantalla(self.puente))` en otro hilo para no frenar la respuesta.

2. `_pin_resultado` arma los mismos datos que para el Pin (eventos de Google Calendar, entregas de Canvas, pendientes, correos sin leer, pronóstico de Open-Meteo, tipo de cambio) y llama a `pin.mostrar(...)`. Con `_IslaPantalla`, la portada del álbum va como la URL `https://` de Spotify; para el Pin se baja y se guarda en `~/.onix/pin/portadas`.

3. `_IslaPantalla.mostrar` tira lo que no sea `lista`, `musica`, `dato` o `clima`, quita `segundos` (eso es del Pin) y manda `{"tipo": "tarjeta", "tipo_tj": ..., ...}` por el canal.

4. En la página, `case "tarjeta"` llama a `tarjeta(m)`: la lista con la hora a la izquierda (si el renglón empieza con `HH:MM` o «Todo el día»), la música con carátula de 48 px y botones anterior, pausa y siguiente, y un dato grande con su etiqueta (en el clima: grados, ciudad, máxima y mínima). Todo el texto pasa por `esc()` antes de entrar al HTML, y la carátula solo se usa si empieza con `https://`.

5. Los botones de la música mandan `{"tipo": "medios", "que": "anterior" | "pausa" | "siguiente"}`. `Puente.desde_js` acepta solo esos tres valores e intenta primero la API de Spotify (`spotify.control`); si no hay cuenta o falla, `acciones.medios` (en Windows la tecla multimedia, `VK_MEDIA_*`; en la Mac, AppleScript a Spotify o Música).

6. La tarjeta se borra sola al empezar otra orden: cuando llega el estado `escuchando`, `siguiendo`, `oyendo` o `pensando`, la página llama a `tarjeta(null)`.

Después de «pon X», la tarjeta de música sale por dos caminos. Si la respuesta empieza con «Ya suena» o «Poniendo», `_pin_resultado` espera 1.5 s y le pregunta a `spotify.actual()` (la API) qué suena: con cuenta conectada trae nombre, artistas y carátula reales. Sin cuenta, `actual()` regresa None y la tarjeta se arma con lo que encontró la búsqueda (`«Ya suena <canción> de <artistas>»`), sin carátula. Este segundo camino se agregó el 25 de octubre: antes la tarjeta casi nunca salía después de «pon X».

## El color de la gomita

El panel de la isla trae cuatro puntos de color (`#colores`, un `radiogroup`): lila, orquídea, chicle y perla. Al tocar uno, `ponerColor(c)` cambia `COLORES.idle` y la variable CSS `--acento` en ese momento (sin esperar a Python) y manda `{"tipo": "color", "color": c}`. `Cerebro.cambiar_color` lo acepta solo si está en `COLORES_GOMITA`, lo guarda como `color_isla` en config.json y llama a `aplicar_apariencia()`, que se lo vuelve a mandar a la página. El mismo ajuste está en la ventana de Ajustes (`nucleo/ajustes.py`) y en la app (`ajustes_cel.py` lo valida con `_uno_de(...)`; `app_cel/src/ajustes.jsx` lo enseña).

| Color | Luz, medio y sombra | Nota |
| --- | --- | --- |
| lila (de fábrica) | `#efe9ff`, `#b39ffb`, `#6f56d9` | Igual a `COLORES.idle`, el reposo de siempre |
| orquídea | `#f8e8ff`, `#d493f3`, `#9a4fc4` | Nuevo |
| chicle | `#ffe8f5`, `#f491cc`, `#c9508f` | Reemplaza a «rosa» (`COLOR_VIEJO`) |
| perla | `#ffffff`, `#e7e2ef`, `#a29bb2` | Casi blanco; el gris de «dormida» es más oscuro (`#8b8a92`) |

**Por qué se cambió la paleta.** Los de antes (menta, rosa, durazno, grafito) se confundían con los colores de estado de la gomita: azul al escuchar, amarillo cuando pregunta, verde al terminar, rojo si falló, naranja de alerta y gris dormida. Si el reposo ya es verde menta, «listo» no se nota. Los cuatro nuevos son lilas, rosas o casi blancos. Para no romper configuraciones viejas, `COLOR_VIEJO` (en `app.py` y en `ui/index.html`) traduce rosa → chicle y menta, durazno y grafito → lila; `ajustes_cel.py` hace lo mismo al leer. La transición entre colores de estado se interpola en OKLab para que de lila a azul no pase por gris.

## El anillo de uso y el aviso que no se repite

En la barra de la isla, `#anilloMini` es un SVG de 19 px con dos anillos: afuera la sesión de 5 horas (`r=8.8`, trazo de 1.7) y adentro la semana (`r=4.7`, trazo de 1.5 al 75 % de opacidad). `pintarUso` pone `stroke-dasharray` al porcentaje sobre la circunferencia `2πr` y el color según el uso. En una esquina, la gomita cerrada lleva el anillo grande (`#anillo`, viewBox de 64, radios 28.5 y 22) y un tercer aro para Claude Code (`r=34.5`).

`_avisos_uso` avisa en la isla y en la app del cel al cruzar 80, 90 y 95 % de la semana o 90 % de la sesión, una vez por ventana. Cada compu apunta lo que ya avisó en `~/.onix/avisos_uso.json` (se borra lo de más de 14 días), pero la PC, la Mac y la nube leen el mismo uso del mismo plan, y el aviso del cel llegaba dos o tres veces. Ahora:

1. La clave es `uso:{k}:{max(nuevos)}:{reinicia // 3600}`: `k` es `semana` o `sesion`, el umbral más alto que se acaba de cruzar y la hora (en horas Unix) en que esa ventana se reinicia, que identifica la ventana.

2. Antes de mandar, `EV.compartido(clave, espera=4)` hace `GET /api/compartido?clave=...` a la nube con el Bearer. Si ya hay valor, otro dispositivo avisó: no manda.

3. Si no hay, `EV.compartido(clave, 1, espera=4)` lo apunta (`POST /api/compartido`, tabla `compartido` de `nube.db`, `INSERT OR REPLACE`) y manda el mensaje.

**Límites.** Es «leer y luego escribir» en dos peticiones, no una operación atómica: si dos dispositivos cruzan el umbral en el mismo par de segundos, los dos pueden leer vacío y avisar los dos. Y si la nube no contesta en 4 s, `compartido` regresa None y la compu avisa de todos modos: se prefirió un aviso doble a ninguno. El aviso en la isla no pasa por esto: cada compu lo enseña en su pantalla.

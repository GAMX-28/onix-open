*[English](../how-it-works/12-la-app-web.md)*

# La app del cel (web)

*Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77». En noviembre la app cambió de colores y de letra y ganó pantallas nuevas (Tu vida, Proyectos, Tus compus, Seguridad).*

La app es React 18 con Vite 5 y Motion 11, en `app_cel/src` (27 archivos, unas 9,200 líneas). Con `vite-plugin-singlefile` y `assetsInlineLimit` gigante se compila a **un solo archivo** (`dist/index.html`) con el JavaScript, el CSS, las fuentes y las imágenes adentro; ese archivo se copia a `nube/app.html` y lo sirve `servidor.py` en `/`.

Por qué un solo archivo: `servidor.py` no tiene rutas para estáticos ni quiere tenerlas, `onix-admin panel` actualiza la app copiando un archivo, y el ETag de un solo archivo resuelve la caché sin versiones en los nombres. Para probar en la PC está `falso.py`, un servidor con datos de ejemplo en el 8790; `vite.config.js` le manda `/api`, `/app` y `/panel`.

## Cómo habla con el servidor

Todo pasa por `api(ruta, cuerpo, tipo)` en `base.js`: `fetch` con `credentials: "same-origin"` (manda la galleta) y `cache: "no-store"`. Si hay cuerpo es POST con `X-Onix: 1` y JSON (o el tipo que se le diga, para audio y archivos). Un 401 recarga la página, que es la forma de caer en la pantalla de entrada; cualquier otro error sale como el texto de `error` del JSON.

| Familia | Quién contesta | Ejemplos |
| --- | --- | --- |
| `/app/*` | `servidor.py` y casi todo lo reenvía al puente de Ónix como `/cel/*`, con `Authorization: Bearer <token de la nube>` y un tiempo por ruta. | `/app/orden` → `/cel/texto` (70 s), `/app/ajustes` (30 s), `/app/pantalla` (25 s), `/app/sincro` (240 s), `/app/archivo` (180 s), `/app/pin/*`, `/app/walkie/*` |
| `/api/*` de grabaciones | La biblioteca de Ónix en 127.0.0.1:8768, con `X-Onix-Llave` (cada cliente tiene la suya). | `lista`, `grabacion/<id>`, `buscar`, `audio`, `exportar`, `preguntar`, `rehacer` (300 s), `papelera` |
| `/api/*` del panel | `servidor.py` mismo, de `nube.db`. | `/api/datos?dias=7` (1 a 90), `/app/latidos`, `/app/trabajos`, `/app/conector` |
| `/app/walkie/*` | El conmutador en 8770, con `X-Walkie-Cuenta` y `X-Walkie-Llave` de esta Ónix. | `amigos`, `bandeja` (espera hasta 40 s), `mandar`, `oido` |

**La sesión.** La galleta es `onix_panel` y vale `HMAC-SHA256(clave_panel, "onix-panel-v1")` (`galleta_valida`): no hay tabla de sesiones, y cambiar la clave del panel cierra todas de golpe. Va con `HttpOnly` (el JavaScript no la puede leer), `SameSite=Lax`, `Max-Age=15552000` (180 días) y `Secure` cuando llegó por https. También se acepta `Authorization: Basic` con la clave. Diez contraseñas malas en 10 minutos desde una IP frenan a esa IP (y cada error tarda 1 s): se frena por dirección para que otro no te pueda dejar fuera a ti.

**Los cambios solo desde la app.** Todo POST a `/app/*` pide además que el `Origin` sea el mismo host (`_misma_pagina`) y el encabezado `X-Onix: 1`. Una página ajena que intente usar tu galleta no puede poner un encabezado propio sin que el navegador pregunte antes (CORS) y `servidor.py` nunca contesta ese permiso. Las claves (`/app/clave`) van, nunca regresan; el campo `_reauth` solo lo puede poner el servidor.

| Límite | Valor | Por qué |
| --- | --- | --- |
| Cuerpo de `/app/*` | 600 MB | Una clase de dos horas en m4a cabe con margen. |
| `/app/archivo` | 50 MB | Fotos y documentos del + del chat. |
| `/app/pantalla` | 64 KB | «Pegar» puede traer un texto largo copiado en el cel. |
| `/app/inicio` | 4 KB | Solo son órdenes chiquitas. |
| `/app/pin/codigo` | 512 B | El código y el modo; lo demás se tira. |
| Walkie desde la PC | 6 MB | Un minuto de audio. |

## Las pantallas

Cinco pestañas abajo (Inicio, Grabaciones, Pin, Ónix, Ajustes) y las pantallas que se empujan encima. Siempre abre en Inicio.

| Pantalla | Qué tiene | De dónde saca los datos |
| --- | --- | --- |
| Inicio | Tarjeta de cómo está todo (PC, otra compu, Pin, nube: los ojos son el estado), atajos redondos que se deslizan de lado como el Centro de control, lo que viene (timers, alarmas, recordatorios), órdenes por día y el uso de tu plan. | `/app/latidos` (rápido, al abrir), `/api/datos?dias=7`, `/api/lista`, `/app/inicio`. Cada parte se pinta en cuanto llega; lo que viene se guarda en `localStorage` para salir al instante. |
| Grabaciones | Por día, el + para subir un audio, la búsqueda que también le pregunta a tus clases, las que se están procesando con su avance y Reintentar. | `/api/lista`, `/api/buscar`, `/api/preguntar`, `/app/trabajos` |
| Detalle de una grabación | Segmentos Resumen, Transcripción, Mapa, Repaso y Pendientes. Cada párrafo y punto clave trae sus **fuentes**: botones con el minuto donde se dijo que abren la cita (quién, de qué minuto a cuál, el texto) con Oír y Mandar. Reproductor flotante que resalta el renglón que suena, plantillas, versiones, Word, PDF, Markdown, SRT y Anki. | `/api/grabacion/<id>` y las demás de la biblioteca; los archivos se bajan al abrir el menú para que la hoja de compartir de iOS salga en el mismo toque. |
| Pin | Su señal, con quién habla, Conectar un Pin, Encontrar, Walkie, Carátulas, pantalla y modo noche, firmware. | `/api/datos`, `/app/pin/*`, `/app/caratulas` |
| Ónix | La plática: escribes, mandas una grabación o un archivo con el +. Los ojos piensan mientras contesta. | `/app/orden` con `desde: "app"`, `/app/archivo`, `/app/grabacion` |
| Ajustes | Tu tarjeta arriba y grupos: Ónix Pin, Alarmas, Avisos, Cuentas (Gmail y Calendar, Canvas, Spotify), Personal, Tus módulos, Conectar (Claude, Tu PC y tu nube, escritorios), Esta app. Cada fila abre una subpágina (`PaginaAjuste`). | `/app/ajustes` (de tu PC o la copia), `/app/clave`, `/app/push/*` |
| Tu PC remoto | Tu pantalla casi en vivo, tocar es clic, modo puntero, acercar, teclas rápidas en rejilla de cinco, pegar. | `/app/pantalla` con `compu pc` o `segunda` y `ancho: 1024` |
| Walkie | Contactos con su color, agregar con QR o código, la plática con botón de mantener apretado. | `/app/walkie/*`, long-poll de `bandeja` con `espera=20` |
| Análisis | Como Tiempo en pantalla: selector Hoy, 7 días, 30 días, cifra grande, columnas por día, canales, órdenes. | `/api/datos?dias=1\|7\|30` |

**El color de la gomita desde el cel.** Ajustes › La isla trae `ColorGomita` (`app_cel/src/ajustes.jsx`): un `radiogroup` con cuatro muestras, lila `#b39ffb`, orquídea `#d493f3`, chicle `#f491cc` y perla `#e7e2ef`. Tocar una manda `color_isla` por `/app/ajustes`; en la PC, `nucleo/ajustes_cel.py` lo valida con `_uno_de("lila", "orquidea", "chicle", "perla")` (cualquier otro valor levanta `ValueError` y no se guarda). La paleta anterior (menta, rosa, durazno, grafito) se cambió porque se confundía con los colores de estado de la gomita (azul escucha, amarillo pregunta, verde listo, rojo falló, naranja alerta, gris dormida). Un valor viejo guardado en `config.json` se lee como chicle si era rosa y como lila en cualquier otro caso.

## Navegación: pilas por pestaña

`main.jsx` tiene cinco pestañas y una **pila de pantallas por pestaña**, como `UINavigationController`. Cada pila se monta la primera vez que la visitas y después solo se esconde con `visibility: hidden`: al regresar a una pestaña sigue donde la dejaste, con su scroll.

- **Empujar una pantalla** (`Empujada`): una sola capa con un valor `prog` (1 fuera a la derecha, 0 en su lugar) y un velo que oscurece la de abajo hasta 28%. Entrar y salir con el botón van por **Web Animations** (`element.animate` sobre `transform` y `opacity`): 420 ms con `cubic-bezier(.32,.72,0,1)` al entrar y 300 ms al salir. Esas animaciones las corre el compositor del navegador, no el hilo de JavaScript; antes era un resorte de Motion calculado cuadro por cuadro en JS y, como la pantalla nueva carga sus datos al abrirse, en el iPhone se trababa a media entrada.

- **Deslizar para regresar**: aquí sí manda JS, porque manda el dedo. Solo si el dedo empieza a menos de 18 px de la orilla izquierda y no está en algo que se arrastra de lado (segmentos, chips, la firma); decide la dirección en los primeros 8 px. Si suelta pasado un tercio del ancho, termina de irse en 0.2 s; si no, vuelve con un resorte (damping 30, stiffness 400). Mientras deslizas se frena el scroll vertical con un `touchmove` no pasivo, porque iOS dejaba rebotar la página y se veía que «se bajaba tantito».

- **Tocar la pestaña activa**: si hay pantallas encima, regresa a la raíz; si ya estás en la raíz y abajo, sube hasta arriba; si ya estás arriba, recarga (como jalar). Un doble toque no abre dos veces la misma pantalla: se frena solo la misma llave en 600 ms.

- **Refrescar solo**: un `tick` que sube al volver a la app (si estuviste fuera más de 1.5 s), al volver la red, en `pageshow` y cada 60 s con la app a la vista. Al volver de otra app se fuerza un repintado con `translateZ(0)` porque iOS a veces dejaba la vista en blanco hasta tocar algo.

- **Escribiendo**: al enfocar una caja se pone `body.escribiendo` y la barra de pestañas se esconde (con el teclado abierto quedaba flotando, cortada). `teclado.js` mide cuánto tapa el teclado, deja `--kb` en `<html>` y recorre la lista para que la caja siempre se vea.

## Los componentes de ui.jsx

`ui.jsx` (527 líneas) tiene las piezas que usan todas las pantallas. Cada una copia un comportamiento de iOS con números concretos, porque «se siente nativo» depende de esos números.

| Componente | Cómo funciona |
| --- | --- |
| `Pantalla` | La barra de arriba tiene tres estados según el scroll: **0** transparente (hasta 6 px), **1** ya sólida porque el título grande pasa por debajo (6 a 44 px) y **2** con el título chiquito centrado (más de 44 px). Sin título grande pasa de 0 a 2 a los 4 px. Así se copia el título grande de iOS sin medir nada. Jalar para recargar: en el iPhone usa el rebote nativo (`scrollTop` negativo) y solo dibuja los ojos en el hueco; en otros navegadores mueve la lista con el dedo, los primeros 14 px no cuentan y después se pone dura como liga: `120 × (1 - e^(-(dy - 14) / 150))`. Recarga al pasar 64 px y se ve al menos 0.7 s, para que no parezca que no hizo nada. |
| `Hoja` | La hoja que sube desde abajo, con `createPortal` directo al `<body>` para que nunca quede atrapada en una lista con scroll. Resorte de 32/340. Se cierra jalando la rayita (más de 90 px o 600 px/s) o jalando cualquier parte si lo de adentro ya está hasta arriba (más de 110 px, o rápido: más de 40 px a 0.6 px/ms). Decide en los primeros 8 px si el dedo va vertical u horizontal, para no cerrar al deslizar una fila de chips. |
| `Fila` | Un `<button>` con ícono, título, subtítulo, valor a la derecha y chevrón. Las rayas entre filas son un `::after` de 0.5 px que empieza en 16 px (54 con ícono), como en Ajustes. |
| `Ojos` y `Cara` | Dos `rect` con radio completo. Parpadean cada 4.2 a 5.7 s (130 ms cerrados al 12% de alto); pensando parpadean cada 2.6 a 3.5 s y miran a los lados con CSS en bucle. Con «Reducir movimiento» no se mueven: solo laten de opacidad. `Cara` sin `real` es solo los ojos; con `real` dibuja el cuerpo del Pin. |
| `ProveedorAviso` | Un aviso flotante: dura `1800 + 50 × letras` ms, entre 3.8 y 7 s. Se quita tocándolo o jalándolo hacia arriba (24 px o 300 px/s), como una notificación. |
| `Interruptor` | La perilla como dos puntas con resortes distintos: la de adelante rápida (900/38) y la de atrás lenta con rebote (330/17), así se estira y llega con un «boing». Al presionar ya se asoma 7 px hacia su destino; se puede arrastrar; si sacas el dedo antes de soltar, regresa. |

## El sistema de diseño: marca.css

Desde noviembre `marca.css` (362 líneas) va al final de todo y le gana a `app.css`, `ios.css` y `vida.css`. Los colores y la letra de la app salen de ahí y no se escriben a mano; lo que manda es `docs/DESIGN.md`.

- **IBM Plex en tres papeles:** Sans para todo, Sans Condensed para los números grandes y Mono solo en el estado del Pin.

- **Casi sin color:** un solo acento, que sale en la marquita de la pestaña activa y cuando Ónix escucha. El botón principal no lleva color.

- **Listas en renglones con línea fina**, botones de 44 pt o más y nada cortado con puntos suspensivos.

- `ios.css` (511 líneas) sigue debajo, con las medidas y los movimientos copiados de iOS: la barra de pestañas flotante, la curva de las animaciones y los controles segmentados.

# Mensajes: chats cifrados con amigos y grupos, compatibles con el Walkie

Diseño y contrato (1 dic 2026). Lo siguen el hub (`nube/walkie_hub.py`), la nube de cada cliente (`nube/servidor.py`) y
la app (`app_cel/src/mensajes/`). El cifrado de los grupos (MLS, llaves, verificación, lo que el servidor sí sabe) está
en `docs/GRUPOS.md`: aquí solo va lo que Mensajes agrega.

## Qué es

- Una sección propia en **Inicio** (ya no vive escondida en el Pin): un círculo «Mensajes» con su globo de no leídos
  (abre la segunda fila), una tarjeta «Mensajes» debajo de «Lo que viene» con los 3 chats más recientes y «Ver todo», y
  la pantalla completa. La ve también quien solo tiene su iPhone.
- **Una sola lista** con amigos (1 a 1) y grupos, por última actividad, con filtros Todos, No leídos y Grupos, buscador
  y «Nuevo» (chat con un amigo, grupo, unirme con código, agregar amigo).
- **Un hilo por amigo** donde conviven, en orden de llegada, los mensajes cifrados del chat de dos y las notas del
  Walkie con esa persona.
- El **Walkie se queda en el Pin** como está (notas de voz de Pin a Pin). En su pantalla hay una fila «Tus grupos ahora
  están en Mensajes» y la línea «Las notas entre amigos pasan por el servidor sin cifrado de extremo a extremo. Para
  eso, usa Mensajes.»

## Qué va cifrado y qué no

| Qué | Cómo viaja | Cómo se ve |
|---|---|---|
| Texto y notas de voz que se escriben o graban en Mensajes (chat de dos o grupo) | Cifrado de extremo a extremo (MLS; el audio, además, con AES‑256‑GCM y su llave dentro del mensaje) | Sin marca: es lo normal |
| Notas del Walkie (del Pin de alguien, de la isla de la compu, o mandadas «al Pin» a propósito) | Pasan por el servidor, que las convierte a MP3 para el Pin: **sin cifrado de extremo a extremo** | Borde punteado y el chip «Walkie · Sin cifrado de extremo a extremo» en cada nota; la primera vez en el hilo, una línea que lo explica |

Reglas que cuida el código (y `tests/test_mensajes_app.py`):

- Lo que se escribe o se graba en Mensajes **siempre** sale cifrado. Nunca se degrada solo al Walkie.
- Mandar al Pin de un amigo es una acción aparte («Mandar al Pin de Ana»), explica que no va cifrada, vale para **una**
  nota y se apaga sola. Es la única llamada de Mensajes a `/app/walkie/mandar`.
- Si el amigo no tiene ningún dispositivo con cifrado (solo Pin, o nunca abrió la app nueva: `cifrado: false` en
  `amigos`), el campo de texto no aparece: sale «Ana solo tiene el Walkie. Lo que le mandes irá sin cifrado de extremo a
  extremo.» y hay que tocar «Mandar por Walkie».
- Se marca la excepción, no la norma: «Sin verificar» va en gris y sin alarma, «Verificado» con palomita, y lo único que
  pide atención es «El número de seguridad cambió» (si esa persona ya estaba verificada, se pregunta antes de enviar:
  «Verificar de nuevo» o «Enviar de todos modos»).
- La línea fija: «Cifrado de extremo a extremo: el servidor solo guarda paquetes cifrados. Verifiquen sus números en
  persona.» Y en la info de cada chat: «Ónix (el asistente) no lee estos chats: solo se abren en tus dispositivos.»

### «El asistente no lee estos chats»: por qué es cierto

- Las llaves y lo descifrado viven solo en el IndexedDB `onix-grupos` del navegador donde está la app; lo abren
  `grupos/almacen.js`, `grupos/mls.js` y `mensajes/tienda.js` (la cola), nadie más.
- Nada en `nucleo/` (el cerebro y sus herramientas) llama a las rutas de los grupos. Con el token de la compu
  (`/api/walkie/grupos/*`) la nube solo deja pasar `lista` y `avisos`: quién está en qué grupo y cuántos mensajes
  nuevos hay, sin contenido. Aunque pidiera la bandeja, solo vería paquetes cifrados.
- Mensajes no manda texto de un chat a ninguna otra ruta de la nube.
- Lo que **sí** queda fuera de esa frase: las notas del Walkie (el Pin y la isla las reproducen, y pasan por el
  servidor), y lo que esté a la vista en una pantalla: si alguien abre la app en un navegador de su compu y le pide a
  Ónix ver o leer la pantalla, Ónix ve lo que cualquiera vería ahí.

## El chat de dos («directo»)

Un 1 a 1 cifrado es un grupo MLS de dos cuentas que el hub marca `tipo: "directo"`.

### Ruta nueva del hub

`POST /grupos/directo {"dispositivo", "amigo"}` →
`{"grupo", "tipo": "directo", "amigo", "rol": "admin", "nuevo", "estado", "epoca", "ttl"}`

- `estado`: `activo` (quien lo pide ya es miembro) o `pendiente` (lo abrió el amigo y falta su Welcome). `epoca` solo
  viene si está activo. `nuevo` dice si se acaba de crear.
- Pasa por la nube en `/app/walkie/grupos/directo`, en la misma lista cerrada de POST, con las mismas protecciones
  (`X-Onix`, misma página, tope de 2 MB). Por `/api` (el token de la compu) no pasa.

### Reglas (hub; cada una con su prueba que dispara y la que no, en `tests/test_walkie_grupos.py`)

| Regla | Qué pasa si no |
|---|---|
| Solo entre cuentas que ya son amigas en el Walkie (en los dos sentidos) | 403 `motivo: "amigos"` |
| Único por pareja: pedirlo otra vez (cualquiera de los dos) regresa el mismo | — |
| Las dos cuentas son admin: las dos pueden mandar Commits (rotar sus llaves) | — |
| Nunca pasa de 2 cuentas: `invitar`, `unirse`, `rechazar`, `quitar`, y `paquetes`/`aprobar` con una tercera cuenta | 400 `motivo: "directo"` |
| El amigo queda pendiente **sin código** (la amistad ya existe): quien lo crea pide sus KeyPackages con `paquetes` y manda Commit y Welcome con `aprobar`, que lo deja activo y admin | — |
| Si sale uno (`salir`), o dejan de ser amigos (`/quitar`), el directo se cierra para los dos: los dos quedan `salio`, se borran Welcome y llaves apartadas, y la limpieza se lleva lo demás. El par puede abrir otro, que ya es otro grupo | `mandar` da 404 |
| `lista` trae `tipo` (`"grupo"` o `"directo"`) en todo grupo y, en un directo, `amigo` (la otra cuenta), también para quien está pendiente | — |
| `GET /amigos` trae `cifrado` por amigo: si tiene al menos un dispositivo dado de alta para Mensajes | — |

Columnas nuevas en `grupos`: `tipo`, `par` (las dos cuentas ordenadas, `wA|wB`) y `cerrado`.

### En la app

- `cliente.directo(amigo, pedir)` (`grupos/mls.js`): pide el directo al hub; si se acaba de crear (época 0) nace el grupo
  MLS con el id del hub y se guarda con `tipo: "directo"`. Meter al amigo es el `aprobar` de siempre; el tipo viaja en
  el Welcome (`EXT_GRUPO`), y el otro lado solo lo abre si `lista` y el Welcome dicen «directo» y el árbol trae
  exactamente dos cuentas.
- La app también valida las reglas: `mls.js` rechaza un Commit que meta una tercera cuenta, y Mensajes
  (`directoSano`) deja de mandar a un chat de dos cuyo árbol traiga otra cuenta («Este chat tiene a alguien más…») y
  ofrece cerrarlo y empezar uno nuevo.
- Agregar a una tercera persona es crear un grupo nuevo.
- Un directo cerrado conserva su historial en el hilo de ese amigo (hasta que se borra solo); al escribir se abre otro.

## Cómo se arma la lista unificada (`mensajes/logica.js`, `armarChats`)

Entran: los amigos del Walkie (`/app/walkie/amigos`: nombre, color, `pendientes`, `ultimo`, `cifrado`), la vista del
cliente de grupos (lo ya descifrado en este dispositivo) y `lista` del hub (qué grupo es un directo y con quién).

1. Cada amigo es una fila. Se le pegan sus directos (el activo y los cerrados que aún tengan historial). Su última
   actividad es lo más nuevo entre su último mensaje cifrado, su última nota del Walkie y lo que tenga en cola.
2. Cada grupo que no es un directo es otra fila.
3. No leídos de un amigo: los cifrados sin leer más las notas del Walkie sin oír que llegaron después de la última vez
   que se abrió su hilo.
4. Se ordena por última actividad; lo que nunca tuvo nada, al final por nombre.
5. Vista previa: «Ana: texto» en grupos, «Tú: …» en lo propio, «Nota de voz 0:12», «Walkie · Nota de voz» si lo último
   fue del Walkie (la marca también se ve desde la lista) y «Mensaje que no se pudo abrir en este dispositivo».
6. El globo de Inicio suma lo no leído de los chats que no están silenciados.

El hilo (`mezclarHilo`, `armarLineas`): junta lo cifrado, el Walkie y la cola por hora; pone separador por día, la raya
«N mensajes nuevos» (de lo que estaba sin leer al abrir), la explicación del Walkie una vez, y agrupa burbujas del mismo
autor a menos de 2 minutos.

## La cola de salida (`mensajes/tienda.js`)

Todo lo que se manda entra a una cola y de ahí sale cifrado:

- Si el chat de dos todavía se prepara (el amigo aún no publica llaves, o lo abrió él y falta el Welcome), el mensaje
  espera con reloj y «Preparando el chat cifrado…», y sale solo cuando queda listo. Nunca se manda a un grupo de uno.
- Sin conexión: banner, el mensaje queda con reloj y sale al reconectar. Lo que el cliente dejó «sin confirmar» se
  vuelve a mandar con su mismo id (quien ya lo tenía no lo ve dos veces).
- Un no del servidor (4xx): «No se envió · Toca para reintentar».
- La cola lleva texto y audio, así que se guarda en el almacén cifrado del dispositivo (`mj:cola`). En `localStorage`
  solo hay marcas: silenciados, lo ya visto, notas ya escuchadas, qué grupo es un directo.

## Notas de voz

- Grabar: mantener presionado (deslizar a la izquierda cancela, hacia arriba pone el candado) o un toque corto para
  manos libres. Con candado: Borrar, Pausar, Escuchar y Enviar. Onda en vivo y reloj.
- Sin permiso de micrófono: una hoja con los pasos según el teléfono.
- Reproductor: onda que se arrastra (y se mueve con flechas), velocidad 1x, 1.5x y 2x, punto de «sin escuchar», recuerda
  dónde iba y sigue con la siguiente nota sin escuchar de la misma persona.
- El WAV de 16 kHz, la forma, el relleno y el cifrado son los de `grupos/voz.js`, sin cambios.
- **Máximo 2 minutos**, no 5: quien recibe solo acepta notas de hasta 120 s (`mls.js`) y el hub guarda blobs de hasta
  6 MB (5 minutos de WAV son 9.6 MB). Subirlo a 5 min pide partir la nota en trozos o cambiar el formato (ver Pendientes).

## Chat

- Responder citando (deslizar la burbuja a la derecha o desde el menú), copiar y «Borrar en este dispositivo».
- La cita viaja dentro del texto cifrado, como `U+2063 <id> U+2063` antes del texto. Es así porque el contrato de los
  mensajes hoy solo deja pasar `texto`; cuando `leerContenido` acepte un campo `re`, se cambia por ese campo.
- «Borrar en este dispositivo» quita el mensaje de lo guardado aquí (con el mismo candado del cliente de grupos). No le
  pide nada a nadie más. Una nota del Walkie solo se deja de ver aquí: sigue en el servidor hasta que se borra sola.
- Los mensajes se borran solos con el tiempo del chat (7 días de fábrica), igual que en los grupos.

## Borrar, vistos, fotos y avisos (2 dic 2026)

- **Borrar para todos** (menú del mensaje, solo lo propio ya enviado): sale un mensaje cifrado `{"tipo": "borrar",
  "ids": [...]}` con `aviso: false`. Cada cel lo aplica solo a mensajes de esa misma cuenta y los cambia por «Se
  eliminó este mensaje» (o «Eliminaste…»), sin guardar nada de su contenido. Si el borrado llega antes que su mensaje,
  se anota y el mensaje se tira al llegar. El archivo de una foto o una nota sigue cifrado en el servidor hasta que se
  borra solo, pero ya nadie tiene su llave. Si alguien ya lo vio, eso no se deshace (lo dice el menú).
- **Borrar para mí** y **Borrar chat** (mantener presionado en la lista, o en la info del chat): solo en este cel. El
  chat sigue: si te vuelven a escribir, regresa. Con un amigo, las notas del Walkie de antes se dejan de ver (y el hub
  las esconde de tu lado con `/borrar`).
- **Vistos**: al leer, la app manda `{"tipo": "visto", "hasta": <hora>}` (callado). Quien lo recibe guarda hasta dónde
  leyó cada cuenta y pinta ✓✓ cuando la otra cuenta (o, en un grupo, todas) ya lo leyó; en un grupo el menú dice «Visto
  por…». La hora de la copia propia es la misma que va cifrada, así cuadra. Se apagan en la info de cualquier chat
  («Vistos», vale para todos): apagados no mandas los tuyos ni ves los de los demás.
- **Fotos**: se elige o se toma con el botón de foto, se vuelve a dibujar en JPEG (a lo más 1600 px, calidad 0.82: así
  pierde sus datos EXIF, como la ubicación) con una miniatura de 24 px, y se cifra igual que una nota (AES-256-GCM,
  llave e IV nuevos, relleno a 256 KB). El mensaje MLS lleva `blob`, `llave`, `iv`, `ancho`, `alto` y `mini`. Se ve en
  grande al tocarla.
- **Avisos al teléfono** (`nube/avisos_mensajes.py`): la nube de cada quien vigila `grupos/avisos` del hub y, sin
  apartar otra espera, la bandeja del Walkie. Manda «Rodri · Mensaje nuevo», «Mensajes · 3 mensajes nuevos en un grupo»
  o «Ana · Nota de voz del Walkie», nunca contenido, y al tocarlo abre ese chat (`/#mensajes=a:<amigo>` o
  `/#mensajes=g:<grupo>`). Sin teléfonos con avisos prendidos no le pregunta nada al hub. Los vistos y los borrados no
  avisan. Lo que no hace todavía: respetar «Silenciar» (es una marca del cel que la nube no conoce).
- **«Por Tor»** (6.00): si tu conexión con tu nube va por Tor (Orbot en el cel), la lista enseña la pastilla «Por Tor»
  bajo el título y el chat, a la derecha de la barra; al tocarla, una hoja explica qué significa. La primera vez de la
  sesión sale el aviso «Vas por Tor». La app pregunta `GET /app/red` (`{"tor": true|false}`, `no-store`) al abrir
  Mensajes, cada 60 s y al volver a la app; si falla, no enseña nada. Depende de que Cloudflare tenga «IP Geolocation»
  prendido (ver docs/TOR.md). Código: `mensajes/red.js`, `logica.js` (`siguienteTor`), `piezas.jsx` (`PastillaTor`).

## «Qué ve tu nube» (5.98, 2 dic 2026)

- En Info del chat › Privacidad, la fila «Qué ve tu nube» abre una hoja con tres grupos: **No puede leer** (textos,
  fotos y notas de los chats cifrados), **Olvida** (quién mandó cada mensaje: menos de 15 min; quién subió cada foto
  o nota: no lo guarda; los mensajes cifrados: con el tiempo del chat) y **Sí ve** (quién está en cada chat y quiénes
  son amigos, a qué hora hay movimiento, más o menos el tamaño, la IP y las notas del Walkie sin cifrar).
- Los textos viven en `mensajes/logica.js` (`QUE_VE_LA_NUBE`); los minutos salen de `RECUERDA_REMITENTE` y
  `BARRIDO_S` del hub, y `tests/test_walkie_grupos.py` revisa que cuadren. Nunca dice «anónimo» ni «inhackeable».
- Lo que sigue (después de la expo): remitente sellado (que el hub ni lo vea), buzones por contacto y la nube como
  servicio .onion para quien use Tor.

## Pantallas (`app_cel/src/mensajes/`)

`lista.jsx` (lista, tarjeta y globo de Inicio, primer uso, instalar en iOS, Nuevo), `hilo.jsx` (el chat),
`info.jsx` (verificación, miembros con «Admin», silenciar, buscar en el chat, salir), `voz.jsx` (grabadora y
reproductor), `piezas.jsx` (íconos y avatar), `gancho.js` (el gancho de React), `mensajes.css`. La verificación y el QR
son los de `grupos/hojas.jsx`, sin cambios.

Para verlo en el navegador: `app_cel/falso.py` trae cuentas amigas (`wyo000000001` Alex, `wbeto0000002`,
`wcaro0000003`, `wana00000004`, según la cookie `walkie_falso`), dos amigos que solo tienen Walkie, notas del Walkie de
ejemplo y `POST /falso/walkie` para que llegue una nota. Los chats cifrados no se pueden inventar en el servidor: se
arman abriendo cada cuenta en su pestaña.

Pruebas: `cd app_cel && node --test "src/grupos/*.test.mjs" "src/mensajes/*.test.mjs"`, y en Python
`tests/test_walkie_grupos.py` (el directo), `tests/test_mensajes_app.py` y `tests/test_buscador_app.py`.

## Pendientes

- **Notificaciones de chats silenciados.** Los avisos ya existen (arriba), pero todavía suenan aunque el chat esté silenciado en el cel.
- **Reacciones.** No caben limpias en el contrato actual (hace falta un tipo de mensaje nuevo).
- **Cita como campo.** Pasar la cita a un campo `re` en `leerContenido`, y «borrar mensaje» al cliente de grupos.
- **Notas de 5 minutos.** Ver Notas de voz.
- **Editar, escribiendo, fijar y archivar, mensajes temporales por chat**: no están. (Borrar para todos y vistos, desde el 2 dic.)
- **Segundo dispositivo.** Un directo solo incluye los dispositivos que el amigo tenía al abrirlo.
- **Vista previa del Walkie con duración** en la lista (`amigos` no trae la duración de la última nota).
- **Notas del Walkie sin conexión**: solo se ven las que ya se habían cargado en esa sesión.
- **Cerrar un directo** borra el historial de quien lo cierra; a la otra persona le queda hasta que se borra solo.
- **iOS de verdad.** Teclado, safe areas, grabación (mp4) y el aviso de instalar se probaron en Chromium con tamaño de
  iPhone, no en un iPhone. `pasosMicrofono` describe Ajustes de iOS sin haberlo confirmado en el aparato.
- Los riesgos R5, R6, R11 y R12 de la investigación (mismo origen, entrega del código, cifrado en reposo, borrado de
  Safari) siguen como están en `docs/GRUPOS.md`.

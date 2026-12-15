# Grupos del Walkie, cifrados de extremo a extremo

> **Mensajes (dic 2026):** el chat cifrado de dos («directo», `POST /grupos/directo`) y cómo se ven los grupos en la app están en `docs/MENSAJES.md`.

Diseño y contrato (1 dic 2026). Lo siguen el hub (`nube/walkie_hub.py`), la nube de cada cliente (`nube/servidor.py`)
y la app (`app_cel/src/grupos/`). Si algo de aquí cambia, se cambia aquí primero.

## Qué prometemos y qué no

- **Sí:** el servidor solo guarda paquetes cifrados. El hub y la nube de cada quien pasan paquetes que no pueden
  abrir, ni GAMZ. Sin verificar, un servidor malo podría meter un dispositivo suyo en el grupo: la app lo marca como
  «sin verificar» y por eso se verifica en persona.
- **Sí:** cada persona verifica a las demás en persona con un número de seguridad (o su QR).
- **No:** «ni el servidor puede leerlo», así, sin más (auditoría del cifrado, 1 dic 2026, A1). La app es una página
  que sirve la nube de cada quien: quien controle esa nube, o el camino por el que se actualiza, podría entregar una
  app cambiada que use las llaves del cel y mande afuera lo ya descifrado. Verificar números no lo detecta. La CSP
  (abajo, «La página que sirve la app») lo dificulta para un script inyectado, no para quien sirve la página. Eso
  solo se cierra con una app instalada y firmada, que hoy no existe.
- **No:** «inhackeable». Si alguien se mete a un cel desbloqueado, o si un miembro del grupo copia los mensajes, eso no
  lo arregla ningún cifrado. En la página y en la app nunca se dice «inhackeable» ni «nivel militar».
- **El servidor sí sabe** quién, con quién, cuándo y cuánto. La lista completa está abajo, en «Lo que el servidor
  sí sabe». No sabe el nombre del grupo, ni el texto, ni el audio.

### Lo que el servidor sí sabe (los metadatos)

El cifrado tapa el contenido, no el movimiento. Esto es lo que el hub guarda o ve pasar, completado con lo que listó
la auditoría del cifrado (1 dic 2026). La nube de cada quien, que reenvía todo lo de su cuenta, ve lo mismo de esa
cuenta.

- **Quién está con quién:** qué cuentas están en qué grupo (activas, pendientes o que ya salieron), con sus nombres
  y colores de cuenta (los del Walkie), y cuándo pidió entrar, entró o salió cada una.
- **Quién es admin** de cada grupo, según el hub (lo que las apps obedecen es lo que dice el grupo por dentro, M2).
- **Los cels de cada cuenta:** cuántos tiene, el identificador de cada uno, cuándo se asomó por última vez, y sus
  KeyPackages: ahí van su llave pública de firma y su identidad `cuenta:dispositivo`. Con eso el servidor puede
  calcular el número de seguridad de cualquiera (es público: sirve para comparar, no para leer).
- **Cuándo se manda algo y quién lo manda:** la cuenta que mandó cada paquete (no cuál de sus cels) y la hora en que
  llegó al hub. La hora y el consecutivo que cuentan para las apps van cifrados (M4), pero el hub tiene las suyas.
  **Desde 5.98 (2 dic 2026) el hub olvida quién lo mandó:** lo guarda `RECUERDA_REMITENTE` (10 min), solo para no
  avisarle a nadie de sus propios mensajes, y el barrido (`BARRIDO_S`, cada 5 min) lo borra; o sea, menos de 15 min.
  La bandeja ya no lo reparte (antes mandaba `de` con cada paquete). Las apps nunca lo usaron: quién escribió sale de
  la firma MLS (B9). Lo sigue **viendo pasar** en el momento, porque cada quien entra con su sesión: un remitente
  sellado de verdad (que ni lo vea) es trabajo de después.
- **De qué tamaño:** los mensajes, de 1 en 1 KB; las notas, de 256 en 256 KB, o sea su duración en escalones de 8 s.
- **Qué clase de cosa es:** distingue un cambio del grupo (un Commit: entra o sale alguien, o se renuevan las llaves)
  de un mensaje normal, y sabe que un mensaje es una nota de voz porque junto con él se subió un blob. No distingue
  un texto de un cambio de nombre o de un «ahora es admin».
- **Quién subió cada blob** y cuándo, y quién lo bajó en ese momento, en el momento: desde 5.98 no guarda ninguna de
  las dos. El blob se guarda sin dueño y la cuota de cada cuenta (500 MB vivos) se suma aparte, en `grupo_cuota`, por
  el día en que vence (sin la hora exacta, que lo volvería a ligar con su blob). Los blobs de antes pasaron a la cuota
  y se quedaron sin dueño al actualizar.
- **Si un mensaje es un visto o un «borrar para todos»** (2 dic 2026): la app los manda con `aviso: false` para que no
  suenen como mensaje nuevo en el teléfono de nadie. El hub no los abre, pero sabe que esa app pidió no avisar, y con
  eso **cuándo leyó alguien** (no qué leyó) o que se borró algo (no qué). Un blob puede ser una nota de voz o una foto:
  las dos van rellenas a 256 KB, así que por el tamaño no se distinguen bien.
- **La época del grupo** y cuántos paquetes lleva.
- **Cuándo abre la app cada quien:** las esperas largas de la bandeja y de los avisos dicen cuándo un cel está con
  los grupos abiertos.
- **Direcciones:** el hub ve la IP de la nube de cada cuenta; la nube de cada quien ve la IP de sus cels.
- La huella (sha256) de cada paquete ya cifrado, para no guardar dos veces el mismo. No dice nada que el paquete no
  diga.

Lo que **no** sabe: el nombre del grupo, los textos, el audio ni su forma, la duración exacta de una nota, quién fue
nombrado admin por dentro, cuál de los cels de una cuenta escribió, ni qué números de seguridad ya comparó cada quien.

Su log guarda todavía menos: conteos, tamaños y una huella del grupo que cambia cada día; ni cuentas, ni cels, ni ids
de blobs. Pero la base (`walkie.db`) sí tiene lo de arriba mientras no se borra con el tiempo del grupo.

**El Walkie de amigos no es de extremo a extremo** (M6 de la auditoría): esas notas pasan por el servidor y el hub
las guarda como audio hasta que se oyen. Falta decirlo en la pantalla del Walkie («Las notas entre amigos pasan por el
servidor sin cifrado de extremo a extremo. Para eso, usa un grupo»), que es parte de la sección Mensajes.

## Protocolo

- **MLS** (RFC 9420, el estándar de la IETF para chats en grupo) con la librería `ts-mls` (MIT) en la app.
  Ciphersuite `MLS_128_DHKEMX25519_AES128GCM_SHA256_Ed25519` (0x0001). Nunca cripto hecha a mano para el protocolo.
  - Versión: `ts-mls` 2.0.0 (dic 2026), con `@noble/hashes` 2.4.0 (la pide aunque la suite use WebCrypto). Las dos
    van **fijas, sin `^`**, en `app_cel/package.json` (auditoría del cifrado, M5), y el lock trae su `integrity`
    sha512: se instala siempre con `npm ci`. Subir de versión es una decisión, no algo que pase solo: antes se
    vuelven a revisar los avisos de abajo y se corre `src/grupos/ghsa.test.mjs`.
  - Su README dice que **no ha tenido una auditoría formal**. Cubre todo este contrato, pero antes de anunciarlo en
    grande la prueba de seguridad de fuera tiene que decidir entre auditar `ts-mls` o cambiar a OpenMLS (Rust,
    auditada por SRLabs según su nota pública; en el navegador iría como WASM, sin paquete de npm listo).
  - Usa WebCrypto (Ed25519, X25519, AES-GCM): los grupos solo funcionan si la app abre con https.
- **Cada dispositivo es un miembro.** Fase 1: solo la app del cel (en el navegador). La compu y el Pin no tienen
  llaves: avisan «Nuevo mensaje en tu grupo, ábrelo en la app» sin contenido (con `GET /grupos/avisos`).
- **Credencial:** básica, `identity = "<cuenta_walkie>:<dispositivo>"`, firmada con la llave Ed25519 del dispositivo.
  Una sola llave de firma por dispositivo para todos sus KeyPackages: su número de seguridad es el mismo en todos los
  grupos. La cuenta sale de `GET /app/walkie/amigos` (`yo.id`). Si la cuenta cambia, el cel empieza de cero.
- **Lo que revisa la app** (servicio de identidad de ts-mls): solo credenciales básicas con ese formato, llaves de
  firma de 32 bytes, y una hoja nunca cambia de identidad ni de llave de firma en un Update o un commit. Al aprobar, el
  KeyPackage tiene que decir la misma cuenta y el mismo dispositivo que el hub dice, y no estar vencido. Que una cuenta
  sea de verdad esa persona no se puede probar sin un servidor de identidad: eso lo cubre el número de seguridad.
- **Política de commits:** la app solo acepta un Commit si quien lo manda (la cuenta de su credencial) es admin
  **según el estado del grupo en ese cel**, y solo con Add, Remove o Update. Las propuestas sueltas se rechazan. Un
  Commit que no cumple o no se puede aplicar no truena nada: se avisa en el grupo y se sigue. Si después llega una
  época que este cel ya no puede seguir, el grupo dice «Este cel se quedó atrás» y la persona sale y pide que la
  vuelvan a invitar.
- **Los admins viven dentro del grupo** (auditoría del cifrado, 1 dic 2026, M2; antes salían de `lista` y un
  servidor tramposo, con un miembro de su lado, podía meter o sacar gente):
  - Quien crea el grupo es su primer admin.
  - Quien entra lee quiénes son admins en su Welcome: van en una extensión propia del GroupInfo (`0xF0A1`,
    `{"admins": [cuentas], "tipo": "grupo" | "directo"}`), cifrada y firmada por quien armó el Commit.
  - Nombrar a otro admin es un mensaje cifrado `{"tipo": "admins", "admins": [cuentas]}` de un admin; cada cel lo
    guarda en su estado (`admins` del grupo) y pinta «X ahora es admin del grupo». Si lo manda quien no es admin, se
    ignora y se avisa. Una cuenta que sale del árbol deja de ser admin. No hay forma de quitarle el rol a quien
    sigue en el grupo (se le saca y se le vuelve a invitar).
  - **El rol que diga el servidor no cuenta.** Si `lista` marca como admin a alguien que el estado no tiene, la app
    lo ignora y, a la segunda vuelta seguida, avisa en la plática («El servidor dice que X es admin, pero el grupo
    no le dio ese papel»), una vez por cuenta.
  - Para poder **mandar** cambios hacen falta las dos cosas: ser admin en el estado y que el hub te deje (el hub solo
    acepta Commits de quien él tiene como admin). `rol` en la vista de la app es `admin` solo con las dos; `admins`
    son los del estado. Sin ser admin en su estado, una app nunca manda un Commit (los demás lo ignorarían y el
    grupo se partiría).
  - **Si sale el único admin**, su app deja nombrado antes al que sigue (el primer miembro de `lista`, que es al que
    el hub le pasa el rol, y solo si ya está en el grupo). Si no alcanza a hacerlo (borró sus datos, o su cuenta ya
    no existe), el grupo se queda sin admin: se sigue platicando, pero nadie entra ni sale. Es el costo de no creerle
    los roles al servidor; se arma un grupo nuevo.
  - **Un «directo»** (el chat de dos de Mensajes) es un grupo cuyo tipo dice `directo` y tiene a lo más dos cuentas:
    las dos son admins, y la app rechaza cualquier Commit que meta a una tercera. El tipo lo fija cada cel una vez
    (quien lo crea, al crearlo; quien entra, de su Welcome) y ya no cambia.
  - Un grupo guardado antes de 5.91 no trae admins en su estado: la primera vez toma los que diga el hub, una sola
    vez, y de ahí en adelante manda el estado.
  - Lo que no cubre: un cel colado en la cuenta de un admin (M1) puede mandar cambios. Las apps los aplican
    (rechazarlos las dejaría fuera del grupo) y avisan «Un cel sin verificar de X cambió el grupo».
- **Número de seguridad** de una persona: SHA-256 de su llave pública de firma (la del LeafNode), mostrado como 12
  grupos de 5 dígitos y como QR. Al escanearlo en persona queda «Verificado». Si su llave cambia, sale aviso.
- **Sin verificar** (auditoría del 1 dic 2026): todo dispositivo nuevo, también los que entran después, sale «sin
  verificar». La app lo dice al aprobar a alguien (pide un segundo toque), junto al nombre de quien escribe y arriba de
  la plática. El nombre lo pone el hub: nunca sirve para decidir quién es alguien.
- **Los demás cels de la cuenta propia** (auditoría del cifrado, 1 dic 2026, M1) se tratan como los de cualquiera:
  solo la persona sabe cuántos cels tiene. Si su cuenta aparece en el grupo con un cel que este cel no ha verificado,
  la app lo dice en la plática y en «Tu número de seguridad» («Tu cuenta tiene otro cel en este grupo que este cel no
  conoce»), lo cuenta como sin verificar (`verificados[<mi cuenta>] = false`, `misOtrosCels` en la vista) y enseña su
  número para compararlo. Antes una nube tramposa podía colar un cel suyo en la cuenta de quien entraba y a esa
  persona no le salía nada.
- **Al aprobar** el admin ve con cuántos cels entra la persona (`porEntrar`, antes del segundo toque) y `aprobar`
  se niega si al armar el Commit ya son otros. A todos les sale «X entró al grupo con 2 cels, sin verificar».

### Los avisos de seguridad de ts-mls (revisados el 1 dic 2026)

El repositorio lista 9 avisos (github.com/LukaJCB/ts-mls/security), 8 publicados el 26 y 27 de noviembre de 2026.
Casi todos dicen «versión corregida: ninguna» porque se escribieron contra la 1.6.4 o una 2.0.0-rc, así que se revisó
uno por uno contra el código instalado (`app_cel/node_modules/ts-mls/dist/src`, versión 2.0.0):

| Aviso | Qué era | En la 2.0.0 instalada |
|---|---|---|
| GHSA-gwp3-968w-m7gv (alto) | Un Commit con un solo Remove salía sin UpdatePath y el removido seguía leyendo | Corregido desde 1.6.4. La ruta se exige (`clientState.js:375`, `processMessages.js:183`). Prueba: `integracion_hub_malo.test.mjs` |
| GHSA-27f2-8h9p-hrpr (alto) | Las generaciones saltadas guardaban el secreto del trinquete, no solo llave y nonce | Corregido: guarda `keyAndNonce` y gasta el secreto (`secretTree.js`, `ratchetUntil` y `updateUnusedGenerations`) |
| …sus puntos menores | Varints no mínimos; byte de presencia inválido; `maximumTotalLifetime` sin aplicar; un Update sin cambiar su llave; `selfRemoved` cuando un Add reusa la hoja | Corregidos: `codec/variableLength.js:69-81`, `codec/optional.js:29-32`, `lifetime.js:22`, `validationTreeContext.js:55`, `clientState.js:374` |
| …y uno más | `processPrivateMessage` no compara el `group_id` ni una época futura de un mensaje de aplicación | **Sigue igual en la librería** (cambiar el encabezado en el camino sí truena, porque va en el dato asociado; un miembro podría armarlo a propósito). **Lo cubre la app:** `_uno` en `mls.js` compara el grupo y la época del encabezado antes de pasarle nada a ts-mls |
| GHSA-hr67-mhgp-5mwr (bajo) | Las llaves públicas derivadas de un path secret no se comparaban con el árbol | Corregido: `privateKeyPath.js:25-34` (`toPrivateKeyPath` compara y truena) |
| GHSA-54c3-pxm4-rw3c (bajo) | `validateRatchetTree` rechazaba árboles válidos (1.x) y aceptaba una hoja vacía en `unmerged_leaves` | Corregido: `validation.js:90` usa `\|\|`, corta en el padre y revisa con `includes`. Prueba: `ghsa.test.mjs` |
| GHSA-x6x3-8486-59pm (medio) | Un índice enorme en `unmerged_leaves` congelaba segundos y tronaba: no se podía entrar al grupo | Corregido: `validation.js:85` revisa el rango antes de hacer cuentas. Prueba: `ghsa.test.mjs` (0 ms) |
| GHSA-36j9-xmwx-fgpm (bajo) | Un Commit podía traer cifrados de más en su ruta, para que un removido siguiera leyendo | Corregido: `updatePath.js:153-164` exige un cifrado por nodo de la resolución, ni uno más |
| GHSA-w5j2-8wph-8rgw (bajo) | Volver a armar un Commit en la misma época reusaba la llave del handshake; tras borrar `consumed`, un secreto en ceros | Corregido: `createCommit` regresa `newStateOnReject` y `consumedOnReject` (`createCommit.js:89-124`). La app usa justo eso al recibir un 409 y nunca borra lo gastado de un Commit sin confirmar (`_comprometer`). Prueba: `ghsa.test.mjs` y los 409 de `grupos.test.mjs` |
| GHSA-386x-2xph-xr38 (medio) | `retainKeysForEpochs: 0` no borraba las llaves de épocas pasadas | Corregido (`clientState.js:745`); la app usa 1 |
| GHSA-pc4r-xr77-xxp5 (bajo) | El resultado de `validateSenderData` se ignoraba | Corregido (`messageProtection.js:107`, con `throwIfDefined`) |

Lo que **no** se pudo confirmar: que el paquete de npm sea exactamente el código del repositorio en su etiqueta 2.0.0
(se revisó lo instalado, que es lo que corre), ni la fecha de publicación de la 2.0.0. Y esto es leer código y correr
pruebas chicas, no una auditoría: la decisión de auditar `ts-mls` o pasar a OpenMLS sigue en pie.

`validateLifetimeOnReceive` se queda en `false` a propósito: con `true`, quien entra revisa la vigencia de **todas**
las hojas del árbol, y un miembro normal conserva la hoja de su KeyPackage (30 días) mientras no mande un Commit, cosa
que solo hacen los admins. A los 30 días ya nadie podría entrar a ese grupo. La vigencia la revisa quien aprueba
(`_paquetesDe`) y ts-mls al armar el Commit.

## Cómo entra y sale la gente

1. Quien crea el grupo es admin (en el hub y, lo que cuenta para las apps, dentro del grupo). El hub genera el id del grupo (16 bytes al azar, base64url) y la app usa esos 16
   bytes como group_id de MLS (1 dic 2026; antes lo armaba la app y `crear` con un id ajeno decía si existía).
2. Un admin pide un código de invitación (8 letras, 24 h, un solo uso, igual que los amigos) y lo comparte con QR.
3. Quien lo usa queda **pendiente** y publica sus KeyPackages. Nadie entra solo.
4. Un admin lo aprueba: su app trae un KeyPackage por cada dispositivo del pendiente, arma el Commit (Add) y los
   Welcome, y lo manda todo junto en `aprobar` (el hub lo guarda de un golpe o nada).
5. Todos ven «X entró al grupo»: lo genera cada app al procesar el Commit, no el servidor.
6. Quitar a alguien: un admin manda el Commit (Remove) en `quitar`. Salir: `salir` marca la salida; la app de un admin
   manda el Remove la próxima vez que abre el grupo (le sale en `por_quitar`). La app que sale borra su estado.

## Mensajes

- Todo mensaje de aplicación lleva además `"id"` (12 bytes al azar en base64url: si la app vuelve a mandar uno que
  quizá sí llegó, los demás lo ven una sola vez) y `"relleno"` (espacios hasta que el JSON mida un múltiplo de 1 KB;
  quien lo recibe lo ignora). Más el relleno de MLS hasta 1 KB: el hub ve tamaños de 1 en 1 KB.
- Y, dentro de lo cifrado (auditoría del cifrado, 1 dic 2026, M4):
  - `"n"`: el consecutivo de ese cel en ese grupo (1, 2, 3...). MLS firma cada mensaje, pero no dice que estén
    todos: si a un cel le llega el 7 después del 5, pinta «Puede faltar un mensaje de X». El mismo mensaje conserva
    su `n` si se vuelve a cifrar por un 409 o si se reintenta; uno que el hub rechazó (4xx) lo devuelve. Un cel que
    acaba de entrar empieza en 1. No se nota si el servidor suelta lo **último** que mandó alguien, hasta que esa
    persona manda otra cosa; y también avisa (con razón) si un mensaje se borró por el tiempo del grupo antes de que
    este cel lo viera.
  - `"t"`: la hora del remitente, en segundos. Con ella se pinta el mensaje y se cuenta su borrado local. La hora del
    servidor (`t` de la bandeja, que va en claro y él puede cambiar) queda de respaldo. Si las dos difieren más de
    10 minutos, para el borrado gana la más tardía (la que conserva): un servidor que atrasa su hora ya no adelanta
    el borrado, y un remitente con el reloj atrasado tampoco. Ninguna cuenta desde después de cuando el mensaje
    llegó a este cel, así que nada vive ahí más que el tiempo del grupo. En el cel cada mensaje guarda `t` (pintar),
    `tb` (borrado) y `r` (cuándo llegó; con eso se cuentan los no leídos).
- **Texto:** mensaje de aplicación MLS con `{"tipo": "texto", "texto": "..."}` (hasta 4000 caracteres).
- **Voz:** la app graba, la convierte a WAV 16 kHz mono (con WebAudio, para que suene en iPhone y Android), saca la
  forma (64 niveles 0-100), la rellena hasta un múltiplo de 256 KB, cifra el audio con AES-256-GCM (llave e IV al azar), lo sube y manda por MLS
  `{"tipo": "voz", "blob": "<id>", "llave": "<b64>", "iv": "<b64>", "dur": <s>, "forma": [..], "mime": "audio/wav"}`.
  - Antes de cifrar se rellena hasta el siguiente múltiplo de 256 KB: 4 bytes con el largo real (big endian), el WAV y
    ceros, todo dentro de lo cifrado. Llave de 32 bytes e IV de 12, nuevos por nota, sin dato asociado.
  - **Lo que el servidor sí ve de una nota** (auditoría del cifrado, 1 dic 2026, M7): no el largo exacto, pero sí el
    escalón. WAV 16 kHz pesa 32 KB por segundo, así que **ve la duración en escalones de 8 s** (hasta 8 s, de 8 a
    16, y así). Antes el escalón era de 64 KB, o sea 2 s, y este documento decía «así el hub no sabe cuánto dura».
    Además, por la subida del blob sabe que ese mensaje es una nota de voz, y quién la subió (lo ve en el momento;
    desde 5.98 no lo guarda).
  - El costo: toda nota de hasta 8 s pesa 256 KB (antes 64 a 256 KB), de subida para quien la manda y de bajada para
    cada quien que la oye. Una de un minuto, 2 MB (antes 1.9). Las notas viejas, rellenas a 64 KB, se siguen abriendo.
  - Máximo 60 s (2 MB ya rellena; el tope del hub y de la nube es 6 MB). Quien la recibe revisa cada campo (id del
    blob, largos de llave e IV, duración).
- **Nombre del grupo:** `{"tipo": "nombre", "nombre": "..."}` (cifrado como todo lo demás).
- **Admins:** `{"tipo": "admins", "admins": ["<cuenta>", ...]}`: «estas cuentas son admins». Solo vale si lo manda un
  admin y solo para cuentas que están en el grupo.
- **Se borran solos:** cada grupo tiene un tiempo (1 h, 24 h o 7 días; de fábrica 7 días). El hub borra los paquetes,
  Welcome y blobs más viejos (ver Limpieza); la app borra lo suyo igual.
- **Lo guardado en el cel:** IndexedDB `onix-grupos`, cifrado en reposo con una llave AES-GCM no extraíble de WebCrypto.
  Si borras los datos del navegador pierdes las llaves y el historial: el dispositivo vuelve a entrar como nuevo. Por
  diseño no hay respaldo en la nube.
- **IA:** nada de un grupo va a la nube de Ónix ni a Claude. Si algún día el cerebro lee un grupo, cuenta como
  contenido de fuera (lector seguro).

## Hub (`nube/walkie_hub.py`)

Todas con `X-Walkie-Cuenta` y `X-Walkie-Llave` (las pone la nube de cada cliente). `dispositivo`: 16 a 64 caracteres
`[A-Za-z0-9_-]`. `grupo`: 22 caracteres base64url que son exactamente 16 bytes. `cuenta`: la del Walkie (`w` y 12
hexadecimales). Binarios en base64 estándar (con `=`) dentro del JSON, salvo el blob (cuerpo crudo).
Topes: 20 KeyPackages por dispositivo, 5 dispositivos por cuenta, 50 miembros por grupo (activos y pendientes),
64 KB por paquete MLS, 6 MB por blob, 30 mensajes por minuto por cuenta (`mandar`, `aprobar`, `quitar`, `paquetes` y
`blob`). Además (1 dic 2026): 2 MB por cuerpo JSON, 60 acciones por minuto por cuenta (lo demás que escribe),
100 grupos por cuenta, 20 códigos vivos por grupo, 500 MB de blobs vivos por cuenta y 64 MB de paquetes MLS por
cuenta al día (con 30 por minuto de 64 KB una sola cuenta podía guardar unos 19 GB en un grupo de 7 días). Y, por el
auditor: 4 esperas largas abiertas por cuenta (bandeja y avisos juntas; 429 `motivo: "esperas"` a las demás; el
`/bandeja` del walkie de siempre tiene sus propias 4) y 120 GET por minuto por cuenta (`lista`, `bandeja`, `avisos` y
`blob`; 429 `motivo: "tope"`). Antes una sola cuenta abría 200 esperas y dejaba sin hilos al hub de todos.

| Ruta | Quién | Cuerpo / respuesta |
|---|---|---|
| `POST /grupos/llaves` | cualquiera | `{"dispositivo", "paquetes": [b64 de MLSMessage KeyPackage]}` → `{"guardados": n, "total": n}` (se suman; cada uno sirve una vez; es la única ruta que da de alta un dispositivo; con `[]` solo lo da de alta y dice cuántas tiene) |
| `POST /grupos/olvidar` | cualquiera | `{"dispositivo"}` (uno propio) → `{"ok": true}`: borra sus llaves y sus Welcome y libera su lugar de los 5 |
| `POST /grupos/crear` | cualquiera | `{"dispositivo"}` → `{"grupo", "rol": "admin", "epoca": 0, "ttl"}` (el id lo arma el hub) |
| `GET /grupos/lista` | cualquiera | `{"grupos": [{"grupo", "rol", "estado", "ttl", "epoca", "ultimo_seq", "desde", "miembros": [{"cuenta", "nombre", "color", "rol"}], "pendientes": [{"cuenta", "nombre", "color", "con_llaves", "por_quitar"}] y "por_quitar": [{"cuenta", "nombre", "color"}] (solo admin)}]}` |
| `POST /grupos/invitar` | admin | `{"grupo"}` → `{"codigo", "expira"}` |
| `POST /grupos/unirse` | cualquiera | `{"codigo", "dispositivo"}` → `{"grupo", "estado": "pendiente"}` |
| `POST /grupos/paquetes` | admin | `{"grupo", "cuenta"}` (un pendiente) → `{"paquetes": [{"dispositivo", "paquete"}]}` (uno por dispositivo; si se vuelve a pedir, los mismos) |
| `POST /grupos/aprobar` | admin | `{"grupo", "cuenta", "commit", "welcome": [{"dispositivo", "datos"}]}` → `{"seq", "epoca"}`; 409 si la época del Commit no es la actual |
| `POST /grupos/rechazar` | admin | `{"grupo", "cuenta"}` → `{"ok": true}` |
| `POST /grupos/quitar` | admin | `{"grupo", "cuenta", "commit"}` → `{"seq", "epoca"}`; 409 si la época del Commit no es la actual |
| `POST /grupos/salir` | miembro | `{"grupo"}` → `{"ok": true}` |
| `POST /grupos/mandar` | miembro (un Commit: admin) | `{"grupo", "dispositivo", "datos"}` → `{"seq", "epoca"}`; el tipo y la época salen del mensaje; un Commit sube la época; 409 si no es la actual (`motivo: "epoca"`) o si ese mismo paquete ya está guardado en el grupo (`motivo: "repetido"`) |
| `GET /grupos/bandeja` | miembro o invitado con Welcome | `?dispositivo=&desde=<grupo>:<seq>,...&grupo=&ack=<id>,...&espera=<s>` → `{"ahora", "mensajes": [{"grupo", "seq", "tipo", "epoca", "datos", "de", "t"}], "welcomes": [{"id", "grupo", "datos", "seq", "epoca"}], "mas"}` (espera larga como `/bandeja`) |
| `GET /grupos/avisos` | miembro | `?desde=<t>&espera=<s>` → `{"ahora", "grupos": [{"grupo", "nuevos", "ultimo_t"}]}` (sin dispositivo; espera larga) |
| `POST /grupos/blob` | miembro | `?grupo=` cuerpo: bytes cifrados → `{"blob"}` |
| `GET /grupos/blob/<id>` | miembro | bytes cifrados (`application/octet-stream`) |
| `POST /grupos/ttl` | admin | `{"grupo", "segundos"}` (3600, 86400 o 604800) → `{"ttl"}` |

La nube de cada cliente reenvía `/app/walkie/grupos/<accion>` (la app, con su sesión) al hub con su cuenta, igual que
el walkie de hoy, con una lista cerrada de acciones (GET: `lista`, `bandeja`, `avisos` y `blob/<id>`; POST: las
demás de la tabla). Por `/api/walkie/grupos/<accion>` (el token de tu compu, que también usa el Pin) solo pasan
`GET avisos` y `GET lista`: la compu y el Pin no tienen llaves y solo necesitan saber si hay algo nuevo (1 dic 2026,
del auditor; antes con el token se podía hacer todo). El JSON de más de 2 MB y el blob de más de 6 MB se frenan con 413 antes de leerlos. El
hub nunca abre `datos`, los Commit, los Welcome, los KeyPackage ni los blobs: los guarda y los entrega. Su log no
lleva cuentas, ni quién invitó, aprobó o quitó a quién, ni ids de blobs o dispositivos: solo conteos, tamaños y una
huella de 8 caracteres del grupo, con una sal al azar que vive en memoria y cambia cada día (1 dic 2026, del
auditor). Los GET de `/app/walkie/grupos/*` piden lo mismo que los POST: la cabecera `X-Onix: 1` y
que vengan de la misma página (`Origin` igual al host, o `Sec-Fetch-Site` same-origin). `api()` de
`app_cel/src/base.js` ya manda `X-Onix` en todo, también en los GET.

Dispositivos: solo `llaves` da de alta uno en la cuenta (1 dic 2026; antes la bandeja daba de alta cualquier id y con
5 GET inventados se llenaban los lugares). `crear`, `unirse`, `mandar` y `bandeja` con un dispositivo que no está dado
de alta dan 404 (`motivo: "dispositivo"`), así que la app publica sus llaves (aunque sea `[]`) antes de todo.
`olvidar` no saca al dispositivo de los árboles MLS de sus grupos: eso lo hace un admin con `quitar`, o la cuenta al
salir.

### Miembros

- `estado`: `activo` (con `rol` `admin` o `miembro`), `pendiente` o `salio`. Aparte, el hub recuerda si los
  dispositivos de la cuenta siguen en el árbol MLS (entraron con un Commit y nadie los ha quitado).
- Solo un activo ve a los demás, la época y el seq en `lista`; un pendiente o quien salió solo ve su `estado`.
  `desde` es el seq del Commit que lo metió: nunca recibe nada de antes.
- `salir` deja de recibir al instante, pero su lugar sigue en el árbol: a los admin les sale en `por_quitar` y su
  app manda el Remove con `quitar` (que también sirve para alguien en `por_quitar`). Un grupo sin nadie activo se
  borra con todo lo suyo.
- Un código de invitación vale mientras quien lo sacó siga siendo admin activo del grupo: si sale o lo quitan, sus
  códigos se borran, y `unirse` lo vuelve a revisar (404 «Ese código ya no sirve»). Antes los de un admin que ya había
  salido seguían sirviendo (hallazgo del auditor).
- Si sale el último admin, el miembro activo más antiguo (el que entró primero) queda de admin en el hub, sin
  códigos: los del admin anterior ya no sirven y el nuevo saca los suyos. Las apps solo le hacen caso si el admin
  que salió lo dejó nombrado dentro del grupo (su app lo hace sola antes de `salir`; ver «Los admins viven dentro del
  grupo»). Si no queda nadie activo, el grupo se borra en la siguiente
  limpieza.
- Si alguien que salió vuelve a pedir entrar antes de que lo quiten, sale como pendiente con `por_quitar: true`:
  `paquetes` y `aprobar` dan 409 (`motivo: "por_quitar"`) hasta que un admin manda su Remove.
- `quitar` deja al quitado sin nada nuevo (ni bandeja, ni avisos, ni blobs) y borra sus Welcome sin entregar; su app
  se entera por `lista` (`estado: "salio"`) y borra su estado.
- Todavía no hay forma de meter un segundo dispositivo de una cuenta que ya está en el grupo: `aprobar` es solo para
  pendientes. Si al aprobar la cuenta tenía dos cels con llaves, el Welcome les llega a los dos, pero solo entra
  solo el cel que pidió entrar; al otro la app le ofrece «Entrar con este cel» (ver «Welcome» en la sección de la app).
- **El mismo paquete no se guarda dos veces** (auditoría del cifrado, 1 dic 2026, B10): el hub guarda el sha256 de
  cada paquete de un grupo (`huella` en `grupo_mensajes`) y contesta 409 `motivo: "repetido"` a uno idéntico. Antes
  un paquete reenviado tal cual se guardaba con otro seq y a los demás les salía «Un mensaje no se pudo abrir». El
  hub sigue sin abrir nada: compara bytes ya cifrados. Una app honesta nunca manda dos veces los mismos bytes.
- `paquetes` aparta un KeyPackage por dispositivo para ese (grupo, pendiente): la primera vez lo saca de la bolsa del
  dispositivo y lo borra de ahí; si lo vuelven a pedir regresa el mismo, y nunca más de uno por dispositivo por
  pendiente. Los apartados se van al aprobar (ya se usaron), al rechazar, si el pendiente sale u olvida el
  dispositivo, o a los 30 días. Antes cada llamada sacaba otro y un admin de cualquier grupo donde estuvieras
  pendiente te vaciaba todas tus llaves (hallazgo del auditor). `con_llaves` cuenta los dispositivos con una llave
  apartada o en la bolsa.

### Lo que el hub lee de MLS (1 dic 2026)

El hub no abre nada, pero sí lee los encabezados en claro de cada paquete (RFC 9420) para que nadie pueda romper un
grupo mandando basura. Antes le creía a la app el `tipo` y la `epoca` del JSON: un miembro cualquiera mandaba basura
como handshake, la época subía y el grupo quedaba inservible (hallazgo del auditor). Ahora:

- Todo es un `MLSMessage`: `version` uint16 = 1 (mls10) y `wire_format` uint16. Los vectores llevan su longitud en
  varint de MLS de 1, 2 o 4 bytes, la mínima (el prefijo 0b11 no vale). Lo que no se pueda leer: 400
  (`motivo: "mls"`).
- `mandar` (`datos`) y el `commit` de `aprobar` y `quitar`: solo `public_message` (1) o `private_message` (2).
  - De los dos se lee `group_id` (vector), `epoch` (uint64) y `content_type` (uint8: application 1, proposal 2,
    commit 3).
  - En el PrivateMessage el `content_type` va justo después de `epoch` y se lee el mensaje completo (los tres vectores
    que siguen, sin que sobre nada).
  - En el PublicMessage va después de `sender` (solo `member`: uint8 1 y `leaf_index` uint32) y de
    `authenticated_data`.
- `group_id` tiene que ser exactamente los 16 bytes del id del grupo (el base64url decodificado) y `epoch` la época del
  hub, que es la época MLS: empieza en 0 al crear y sube 1 por cada Commit aceptado. Si no es la de ahora: 409
  `{"error", "motivo": "epoca", "epoca": <la de ahora>}` y la app trae la bandeja, procesa y vuelve a armar.
- El tipo ya no se le cree a la app (el hub ya no lee `tipo` ni `epoca` del JSON):
  - application: solo cifrado (un PublicMessage de aplicación da 400) y lo manda cualquier miembro activo;
  - commit: solo una cuenta admin (403 a los demás) y sube la época;
  - proposal: 400 (las propuestas van dentro del Commit, nunca solas).
- Cada Welcome de `aprobar`: `wire_format` welcome (3), `cipher_suite` 0x0001, `secrets<V>` y
  `encrypted_group_info<V>`, sin que sobre nada.
- Cada llave de `llaves`: `wire_format` key_package (5), y el KeyPackage con `version` 1 y `cipher_suite` 0x0001.
- Tope: 6 Commits aceptados por minuto por grupo (429 `motivo: "tope_commits"`).
- En la bandeja, `tipo` sigue saliendo como `app` o `handshake` (Commit) y cada paquete guarda la época en la que se
  armó.
- Así todo lo que queda en la bitácora se lee en orden, nunca entran dos Commit en la misma época y solo un admin
  cambia el grupo. El hub igual no ve qué hace un Commit por dentro: cada app rechaza un Add o un Remove que no venga de
  un admin (lo sabe por la credencial `cuenta:dispositivo` y por los admins de su propio estado, no por `lista`).
- La app no puede abrir sus propios paquetes: se salta los de los seq que le regresaron `mandar`, `aprobar` y
  `quitar`.

### La bandeja y los avisos

- `desde` de la bandeja: pares `grupo:seq` separados por comas (`G1:12,G2:40`), el último seq que la app ya procesó
  de cada grupo. Un grupo que no viene empieza desde que la cuenta entró (todo lo que sigue vivo). `grupo=` pide uno
  solo.
- Sale en orden de grupo y seq, hasta 500 mensajes o 4 MB de datos por respuesta; si quedó algo, `"mas": true` y se
  vuelve a pedir con el último seq recibido de cada grupo.
- Los Welcome del dispositivo salen con su `id` en cada bandeja hasta que el dispositivo los confirma con
  `ack=<id>,<id>` (hasta 50) en una bandeja siguiente, aunque no los haya podido procesar; los que nunca confirma se
  borran a los 7 días. Uno ya entregado sigue saliendo, pero no despierta la espera. `seq` dice el Commit que lo
  metió (desde ahí sigue su bandeja) y `epoca` la época a la que entra. (1 dic 2026; antes se borraban al
  entregarse y una respuesta perdida dejaba a la persona fuera.)
- Con `grupo=` no se tocan los Welcome: ni salen ni se confirman (`ack` con `grupo` da 400). Antes esa bandeja
  entregaba, y borraba, los Welcome de otros grupos (hallazgo del auditor).
- Con `espera` (hasta 25 s; la nube corta a los 40) se queda hasta que hay algo para ese dispositivo. Si ya hay algo
  contesta al instante sin ocupar un lugar de espera, y cada escritura despierta solo a los miembros de su grupo.
- `avisos` es para la compu y el Pin, que no tienen llaves: por grupo donde la cuenta está activa, cuántos mensajes
  de tipo `app` llegaron después del momento `desde` (el `ahora` de la respuesta anterior), sin datos, sin seq y sin
  quién los mandó; no cuenta los handshake ni los que mandó la propia cuenta. Con `espera`, igual que la bandeja.

### Limpieza (cada 5 min)

- Mensajes (`app` y `handshake`) y blobs más viejos que el ttl de su grupo; Welcome sin `ack` de más de 7 días. Si un dispositivo no abre el grupo
  en más tiempo que el ttl y se borró un Commit que no procesó, ya no puede seguir: un admin lo quita y lo vuelve a
  aprobar.
- Códigos vencidos, KeyPackages de más de 30 días (la app publica nuevos) y dispositivos que no se asoman en 30 días
  (con sus llaves y sus Welcome: así se libera su lugar de los 5).
- La fila de quien salió, ya quitado del árbol, a los 7 días; archivos de blob sin su fila, a la hora.
- walkie.db y sus `-journal`, `-wal` y `-shm` quedan 0600 (al crearla y al arrancar, aunque ya existieran con
  0644) y el hub corre con umask 077 (hallazgo del auditor).
- Cada conexión a walkie.db prende `PRAGMA secure_delete`: lo borrado se sobrescribe con ceros y no queda en las
  páginas libres del archivo (el SQLite de Ubuntu ya lo trae prendido, otros no; hallazgo del auditor).
- Los blobs viven en `~/onix-walkie/grupos_blobs` (carpeta 0700, archivos 0600) con un id de
  `secrets.token_urlsafe(24)` y pasan de 64 KB en 64 KB, de ida y de vuelta, por el hub y por la nube (nada junta 6 MB
  en memoria). El hub revisa que seas miembro y que te quede espacio antes de leer el cuerpo, lo copia a un `.parcial`
  y vuelve a revisar al guardarlo; si llega incompleto, 400 y no queda nada; los baja cualquier miembro activo del grupo (aunque haya entrado después: sin la llave
  que va en el mensaje MLS no lo abre).

### Errores

Siempre `{"error": "..."}`, a veces con `motivo`, nunca una traza:

- 400: un campo que no es válido; `motivo: "mls"` si un paquete no es el mensaje MLS que tiene que ser.
- 401: la cuenta o la llave.
- 403: pendiente, o no es admin (también al mandar un Commit).
- 404: el grupo no existe o no estás en él (no se dice cuál); igual con un blob. `motivo: "dispositivo"` si el
  dispositivo no está dado de alta.
- 409 con `motivo`:
  - `epoca` (trae `epoca`), `por_quitar`, `lleno`, `ya_estas`;
  - `repetido`: ese mismo paquete (byte por byte) ya está guardado en ese grupo;
  - `dispositivos`, `llaves` (trae `total`), `grupos`.
- 413: tamaño (`motivo: "espacio"` si ya no caben más blobs tuyos).
- 429 con `motivo`: `tope` (por minuto), `tope_dia`, `tope_commits` o `invitaciones`.

## App (`app_cel/src/grupos/`)

- `mls.js`: el cliente MLS (ts-mls): dispositivo, KeyPackages, crear, aprobar (Add + Welcome), quitar, salir,
  renovar (commit vacío, solo admin), procesar la bandeja en orden, cifrar y descifrar mensajes de aplicación, número
  de seguridad y aviso si la llave de alguien cambia. Todo cambio pasa por un candado (Web Locks entre pestañas).
- `almacen.js`: IndexedDB cifrado en reposo (estado MLS por grupo e historial).
- `voz.js`: grabar, pasar a WAV 16 kHz, forma, relleno a 256 KB y AES-GCM del blob.
- `api.js`: las rutas de arriba vía `/app/walkie/grupos/...`, todas con `X-Onix` (también los GET: la nube la exige
  contra CSRF; `base.js` ya la manda en todo GET).
- `estado.js`, `seccion.jsx`, `hojas.jsx`, `pantallas.jsx`, `grupos.css`: las pantallas. `src/qr.jsx` (el QR del Walkie)
  lo comparten los amigos y los grupos. La línea fija del grupo (`LINEA_CIFRADO` en `hojas.jsx`): «Cifrado de extremo
  a extremo: el servidor solo guarda paquetes cifrados. Verifiquen sus números en persona.»

Cómo usa la app el hub (con los cambios de la auditoría del 1 dic 2026):
- **Registro:** antes de la primera bandeja, `llaves` con 10 KeyPackages de 30 días (un `MLSMessage` de wireformat
  `mls_key_package` cada uno). Cada 12 h, o al gastar uno, pregunta cuántos le quedan (`llaves` con `[]`, `total`) y
  repone hasta 10; al pedir entrar sube 3 frescos. Si la bandeja da 404, se vuelve a registrar sola.
- **Crear:** `crear {"dispositivo"}`; el `grupo` que regresa (16 bytes) es el `group_id` de MLS.
- **Binarios:** `commit` y `datos` de `mandar` son `MLSMessage` completos (los commits también van como
  `mls_private_message`, así el hub no ve a quién se agrega); el hub saca de sus encabezados el grupo, la época y el
  tipo. El Welcome va partido: uno por dispositivo, cada uno con solo su secreto.
- **409:** con `aprobar`, `quitar` y `mandar` (también los `app`) la app trae la bandeja, procesa y vuelve a armar o a
  cifrar en la época nueva (con los mismos KeyPackages si era un `aprobar`). Con `motivo: "por_quitar"` primero manda
  el Remove de esa persona. Un 4xx quiere decir «no se guardó»; ante un 5xx o sin respuesta lo resuelve al ver la
  bandeja (por eso los bytes de un commit o un mensaje llegan tal cual).
- **Welcome** (B8): un Welcome solo mete a este cel a un grupo que este cel pidió (quedó pendiente al usar un código,
  o al tocar «Entrar con este cel»: `entrarConEsteCel`). Uno de un grupo que no pidió no se abre ni se confirma: se
  queda en el hub sus 7 días y, si la cuenta ya está en ese grupo, la vista lo trae como `sin_llaves` con
  `porEntrar: true`. La otra puerta es un directo, que un amigo abre sin código: se acepta si el hub lo lista con
  `tipo: "directo"` **y** el Welcome dice lo mismo y trae exactamente dos cuentas.
- **Lo que no se pudo abrir** (B9): la app avisa «Un mensaje no se pudo abrir en este cel» salvo que el paquete sea
  uno que este mismo cel cifró (lo reconoce por su huella, guarda las últimas 200). Antes le creía al `de` del hub.
- **Renovar** (B7): la app de un admin manda sola, una vez por semana y sin que se vea nada en la plática, un Commit
  vacío con su ruta nueva (`renovado` en el estado; si falla, reintenta a la hora). Renueva los secretos del grupo y
  la llave de la hoja de ese admin. Las hojas de los demás miembros no cambian mientras no salgan y vuelvan a
  entrar: solo un admin puede mandar Commits.
- **Llaves viejas** (B6): `retainKeysForEpochs: 1` y `retainKeysForGenerations: 4` (de fábrica eran 4 y 10). El hub
  rechaza lo de una época vieja y la app procesa en orden, así que no hace falta más. El historial ya descifrado y
  las llaves de las notas sí se guardan (cifrados en reposo) hasta el tiempo del grupo.
- **Verificar** (B4): la cuenta queda «Verificada» solo si todos sus cels lo están. Al escanear uno de varios, el
  aviso dice «Este cel de Beto quedó verificado; falta otro» (`faltan` en la respuesta de `verificarCodigo`).
- **Bandeja:** `desde` con un `grupo:seq` por grupo (lo último que procesó; de los grupos que el hub tiene y este cel
  no, su `ultimo_seq`), y `ack` con los ids de los Welcome que ya procesó y guardó (en la siguiente bandeja). Si viene
  `mas`, pide otra vez sin esperar. Un Welcome trae su `seq`: desde ahí sigue la bandeja de ese grupo.
- **Admin:** a quien sale en `por_quitar` y sigue en el árbol, su app le manda el Remove sola. A quien el hub
  simplemente ya no trae en `lista` **no** (auditoría del cifrado, 1 dic 2026, M3: con omitir a alguien de la lista,
  el servidor hacía que la app del admin lo sacara sin un toque): sale un aviso en la plática, una vez, la vista lo
  trae en `faltanEnHub`, y el admin decide en Miembros («Sacar del grupo», con su segundo toque). Si el hub de verdad
  ya no tiene a esa cuenta, `quitar` da 404 y la app manda el mismo Commit por `mandar`. Lo que queda: `por_quitar`
  también lo dice el servidor; con eso puede hacer que saquen a alguien, igual que puede dejar de entregarle.
- **Salir y quitar:** `estado: "salio"` en la lista borra el estado de ese grupo en el cel.
- **Borrar mis llaves de este cel** (en «Tu número de seguridad»): `olvidar {"dispositivo"}` y se borra todo lo de los
  grupos en el cel; para volver a un grupo hay que entrar con un código nuevo.

Lo guardado en el cel (IndexedDB `onix-grupos`):
- La llave de firma del dispositivo, los privados de sus KeyPackages, el estado MLS de cada grupo, los mensajes (con las
  llaves de las notas de voz), las llaves ya vistas de cada persona y los Welcome por confirmar.
- Cada registro: AES-256-GCM con IV de 12 bytes al azar y su nombre como dato asociado (un registro copiado encima de
  otro no se abre). La llave maestra es un `CryptoKey` no extraíble guardado en la misma base: el código de la página
  la puede usar pero no leer.
- Lo que eso **no** protege (auditoría del cifrado, B1 y B2):
  - Un cel desbloqueado, ni código que corra dentro de la app.
  - A quien copie el perfil completo del navegador: hasta donde se sabe, Chrome y Android guardan esa llave sin
    envolver junto a los datos; solo WebKit (iPhone, Mac) la envuelve con el Llavero. No se probó en un cel.
  - Regresar un registro a una versión anterior: el dato asociado liga el nombre, no la versión. Un contador no lo
    arregla, porque viviría en la misma base y se regresaría con ella; haría falta un lugar que quien escribe en la
    base no pueda tocar, y una página web no lo tiene.
  - Los nombres de los registros van en claro (`grupo:<id>`, `msjs:<id>`, `kp:<ref>`): quien vea la base sabe en
    cuántos grupos está ese cel y sus ids.
- Si lo guardado ya no se puede descifrar (se borró una parte de los datos del navegador), el cel empieza de cero y
  la app lo avisa (B3). Un fallo pasajero al leer no borra nada: dice «No se pudo leer lo guardado» y se reintenta.
- El estado se guarda **antes** de mandar algo que gastó llaves (un mensaje o un commit). Un commit en vuelo queda
  pendiente con su estado de aceptado y su estado de rechazo (el que da ts-mls), y se resuelve al ver la bandeja.

Pruebas: `cd app_cel && node --test "src/grupos/*.test.mjs"` (con comillas: Node 22 truena si se le pasa la carpeta).
- `grupos.test.mjs`: cels contra un hub falso que sigue este documento (lee los encabezados MLS, solo deja Commits de
  admin, un seq por grupo, Welcome con ack).
- `integracion_hub.test.mjs` e `integracion_hub_malo.test.mjs`: contra el `walkie_hub.py` de verdad (se saltan sin
  python3), la segunda con una nube tramposa en medio: cel fantasma, roles falsos, soltar y repetir mensajes, cambiar
  la hora, omitir a alguien de la lista.
- `ghsa.test.mjs` (la librería) y `promesa.test.mjs` (los textos).
- `tests/test_csp_app.py` (la CSP) y `tests/test_walkie_grupos.py` (el hub).

Para verlo en el
navegador, `app_cel/falso.py` trae los grupos de mentiras con las mismas reglas; cada pestaña es una cuenta según la
cookie `walkie_falso` (`wyo000000001`, `wbeto0000002` o `wcaro0000003`).
- Pantallas en el Walkie: Grupos (lista), Nuevo grupo, Invitar (QR y código), Unirse, Pendientes (aprobar o
  rechazar), la plática (texto y voz, con la forma), Miembros y Verificar (número y QR). Sigue docs/DESIGN.md.

## La página que sirve la app (CSP)

Las llaves de los grupos viven en el navegador, en el mismo origen que toda la app. Un script ajeno que corra ahí (un
XSS en cualquier pantalla, algo inyectado en el camino) podría usarlas. Por eso la nube sirve cada página HTML con una
CSP cerrada (`csp_app`, `csp_panel` y `csp_html` en `nube/servidor.py`; prueba: `tests/test_csp_app.py`):

- **La app (`/`):** `default-src 'self'`; `script-src 'self'` más el sha256 del único `<script>` en línea del bundle
  (la nube lo calcula sobre los bytes que sirve, una vez por versión del archivo, y va también en el 304);
  `connect-src 'self' http://192.168.4.1`; `img-src 'self' data: blob:`; `media-src 'self' blob:`;
  `font-src 'self' data:`; `style-src 'self' 'unsafe-inline'`; `worker-src 'self'`; `manifest-src 'self'`;
  `frame-src 'self'`; `form-action 'self'`; `base-uri 'self'`; `object-src 'none'`; `frame-ancestors 'self'`.
- **El panel (`/panel`):** lo mismo con sus scripts por hash, más las fuentes de Google (`fonts.googleapis.com` y
  `fonts.gstatic.com`) y el marco del escritorio de la nube (`http(s)://<mismo nombre>:6080`).
- **Entrar y los avisos chicos (`_html`):** sus scripts en línea por hash, calculado en cada respuesta. Sin
  `form-action`, porque entrar puede terminar en una redirección al portal.
- **Lo demás (JSON, archivos, lo que se reenvía de la PC):** la mínima de antes (`frame-ancestors`, `object-src`,
  `base-uri`), y `sandbox` donde ya estaba.

Inventario de lo que la app carga o conecta (1 dic 2026, con grep sobre `app_cel/src` y sobre el bundle armado):

| Qué | A dónde | Cómo queda |
|---|---|---|
| Todas las rutas `/app/...`, `/api/...`, `/descargar/hay`, la espera larga de los grupos y del Walkie | esta nube | `connect-src 'self'` |
| Conectar un Pin (`conectar.jsx`): `fetch` a `http://192.168.4.1` | el Pin en su propia red, solo cuando la app abre por http desde tu red | permitido en `connect-src` (es lo único de fuera) |
| Fotos, capturas de pantalla, hojas, firma, QR, mapa | `data:` y `blob:` que arma la app o manda la nube | `img-src 'self' data: blob:` |
| Notas de voz (amigos: `/app/walkie/audio/...`; grupos: `blob:` ya descifrado), audio y video de grabaciones y proyectos | esta nube o `blob:` | `media-src 'self' blob:` |
| IBM Plex | dentro del bundle (`data:`) | `font-src 'self' data:` |
| Estilos: el `<style>` del bundle, el que arma `bloqueo.js`, los `style=""` de React | en línea | `style-src 'self' 'unsafe-inline'` (no se pudo cerrar más sin reescribirlos) |
| `/sw.js` (avisos) y el manifiesto | esta nube | `worker-src 'self'`, `manifest-src 'self'` |
| El Análisis dentro de la app (`<iframe src="/panel?en_app=1">`) | esta nube | `frame-src 'self'` |
| WebSocket | no hay ninguno en la app | nada que permitir |
| La dirección directa de la PC por Tailscale, el túnel, Pushover, Google, Spotify, Bland | la app nunca les habla: lo hace la nube por dentro, o son links que abren otra pestaña (`window.open`, `<a>`) | la CSP no limita abrir links; nada que permitir |
| El escritorio de la nube (`http://<IP>:6080`) | se abre en otra pestaña desde la app; en el panel va en un marco | solo en `frame-src` del panel |

Lo que **no** hace la CSP, dicho como es:
- No protege de quien sirve la página: el mismo servidor manda la app y el hash.
- No aísla los grupos del resto de la app: un script que ya sea de la app (o uno que logre entrar por el hash) puede
  usar la llave. Aislarlos de verdad pide otro dominio para los grupos o una app instalada.
- `style-src` lleva `'unsafe-inline'`: un CSS inyectado no corre código, pero puede leer atributos de la página.
- **Paso que sigue:** `require-trusted-types-for 'script'`. Ya se quitaron los dos `innerHTML` propios (`base.js` y
  `bloqueo.js`); falta revisar los de React (solo los usa con `dangerouslySetInnerHTML`, que la app no usa) y probarlo
  en Safari, que todavía no lo aplica igual.
- **Qué sí se probó y qué no.** El mecanismo, en Chrome 153 sin pantalla, con una página de prueba armada como el
  bundle (un `<script type="module">` en línea con textos `<script src=` adentro, eñes y saltos de Windows) y esta
  misma política: el script propio corre con su hash; un script inyectado y `eval` quedan bloqueados; un `fetch` y
  una imagen a otro origen no salen; el `<style>` armado al vuelo, una imagen `blob:`, el marco propio y el `fetch`
  al Pin pasan. **Falta** abrir la app de verdad con la política puesta, y probarla en el iPhone (Safari y la app
  instalada), que es donde más se usa. La primera vez que se despliegue: abrir la consola del navegador y revisar
  que no salga ningún «Refused to…» en Inicio, Walkie (grabar y oír), Proyectos, Análisis y Conectar un Pin.
- **Salida de emergencia:** si una página deja de abrir, `"csp_solo_avisar": true` en la config de la nube (y
  reiniciarla) manda la política nueva como `Content-Security-Policy-Report-Only`: el navegador solo avisa en su
  consola y rige la mínima de antes. Es para salir del apuro, no para dejarlo así.

## Fases que siguen

- Que el hub tenga una ruta para que un admin le dé el rol a otro (la app ya lo nombra dentro del grupo con
  `nombrarAdmin`; hoy el hub solo hace admin a quien crea, al que sigue cuando sale el último y a los dos de un
  directo), y la pantalla para hacerlo.
- Que un miembro que no es admin pueda renovar la llave de su hoja (hoy solo los admins mandan Commits).
- `require-trusted-types-for 'script'` en la CSP de la app.
- La compu como miembro (su propio cliente MLS) para oír los grupos en la isla.
- El Pin: oír y mandar notas de grupo desde el aparato (con su propio dispositivo MLS o vía la compu).
- Prueba de seguridad hecha por alguien de fuera antes de anunciarlo en grande.

## Riesgos que ningún código arregla

- Un cel desbloqueado, o un miembro que copia o reenvía lo que lee.
- Quien sirve la app puede cambiarla (A1). Se reduce con la CSP y, a futuro, con una app instalada o firmada; en una
  página web no se elimina.
- Sin verificar en persona, el servidor puede meter un cel suyo. La app lo marca, pero depende de que la gente haga
  caso del «sin verificar».
- Los metadatos: quién, con quién, cuándo y cuánto.
- `ts-mls` no tiene una auditoría formal.

## Cómo decirlo sin prometer de más

Para explicarlo a alguien que no es técnico (por ejemplo, a los profesores):

«Los mensajes y notas de un grupo se cifran en tu cel y solo los abren los cels del grupo; el servidor guarda
paquetes que no puede leer, pero sí sabe quién está en cada grupo y cuándo escriben, y la protección depende de que
verifiquen sus números en persona y de que nadie más use un cel desbloqueado.»

En la app, la línea fija: «Cifrado de extremo a extremo: el servidor solo guarda paquetes cifrados. Verifiquen sus
números en persona.» Nunca «inhackeable», «nivel militar» ni «ni el servidor puede leerlo».

*[English](../how-it-works/16-las-cuentas.md)*

# Las cuentas (portal)

*Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77». Desde noviembre el portal tiene además llaves de acceso, planes y cobros, y la página «Tu cuenta».*

`nube/portal.py` (3,294 líneas, solo librería estándar más PyJWT para Apple) es la puerta de entrada de los clientes y también la del dueño. Uno por servidor: servicio `onix-portal`, con el usuario `onix-portal`, sin privilegios (las altas y bajas de Ónix se las pide a `nube/portal_ayudante.py`, que corre como root y escucha en un socket UNIX), escuchando en 127.0.0.1:8700. `url_portal()` arma su dirección: en modo Cloudflare `https://onixpin.com` (el de hoy), en modo Tailscale el mismo nombre `.ts.net` en el 9143.

Todas las páginas comparten el mismo HTML (`ESTILO` y `FIN`): los dos ojos que parpadean una vez, blanco o negro según el modo, campos de 54 px, un solo botón sólido por pantalla. Cada respuesta HTML lleva `Cache-Control: no-store`, `X-Frame-Options: DENY` (nadie la puede meter en un iframe para engañarte) y `Referrer-Policy: no-referrer` (los tokens en la URL no se van a otra página). Los formularios se leen hasta 20,000 bytes.

## cuentas.db

| Tabla | Columnas | Para qué |
| --- | --- | --- |
| `cuentas` | `id` (16 hex), `correo` único, `nombre`, `hash`, `slug`, `google_sub`, `apple_sub`, `google_refresh`, `creada`, `verificada`, `totp`, `respaldo`, `totp_desde`, `totp_ultimo` | Una por persona. `slug` dice a qué Ónix entra. Las columnas de 2FA se agregan solas con `ALTER TABLE` si la base es vieja. |
| `sesiones` | `token`, `cuenta`, `expira`, `creada` (esta última con `ALTER TABLE` en bases viejas) | Las sesiones del portal (galleta `onix_portal`). |
| `codigos` | `cuenta`, `tipo`, `hash`, `expira`, `intentos`, `mandado` | Los códigos de 6 números por correo, solo su huella. |
| `pendientes` | `token`, `cuenta`, `motivo`, `datos`, `expira`, `intentos` | Pasos a medias: verificar, segundo paso, activar 2FA, el pase de regreso a la app. |
| `enlaces` | `token`, `cuenta`, `tipo`, `expira` | Links de un solo uso (restablecer contraseña). |
| `estados` | `estado`, `datos`, `expira` | El `state` de OAuth con Google o Apple (15 min). |
| `conexiones` | `slug`, `red`, `refresh`, `correo`, `t` | Google o Spotify conectados desde la app de un cliente: el refresh token se queda aquí. |
| `slugs_retirados` | `slug`, `t` | Nombres de Ónix borradas: no se le vuelven a dar a nadie. |
| `solicitudes` | `correo` (llave), `nombre`, `uso`, `nota`, `ip`, `t`, `invitado` | «Solicita tu invitación» de onixpin.com. |
| `comentarios` | `id`, `texto`, `nombre`, `correo`, `ip`, `t` | La caja de comentarios. |

La base queda en 600 al arrancar. Cada escritura va con un candado de hilo (`_candado`) y SQLite con 10 s de espera. Los tokens se hacen con `secrets.token_urlsafe` (de 18 a 32 bytes) y todo se compara con `hmac.compare_digest`, que tarda lo mismo aunque falle en la primera letra.

## Registro con código por correo

1. `POST /registro` con nombre (máximo 40, espacios normalizados), correo (regex `x@y.z`, en minúsculas) y contraseña.

2. Si esa IP ya está frenada, 429 y 2 s de espera. Si el correo no está invitado (`invitado`), 403 con el aviso de «solo con invitación» y el intento cuenta como fallo de esa IP. Luego `clave_debil` (abajo). El hash scrypt se hace **fuera** del candado porque tarda una fracción de segundo y no debe frenar a los demás.

3. Si el correo es nuevo, se crea la cuenta con `verificada = 0` y pasa a `_despues_de_clave`.

4. Si el correo **ya tenía cuenta**, la pantalla es idéntica a la de una cuenta nueva («Revisa tu correo»), con un pendiente falso (`x-<azar>`) que no corresponde a ninguna cuenta. Así nadie averigua quién usa Ónix probando correos. Al dueño de ese correo le llega un aviso «Ya tienes cuenta» (con su propio tope para no hacerle spam) y el intento cuenta como fallo de esa IP. Un código escrito en ese pendiente falso siempre «no es» y a los 6 se cierra.

5. `_despues_de_clave`: si la cuenta no está verificada, tiene contraseña y hay correo configurado, crea un pendiente `verificar` (15 min) y manda el código. Si tiene 2FA, pendiente `dos` (10 min). Si no, entra.

6. `nuevo_codigo`: 6 números con `secrets.randbelow(10^6)`, vence en 10 min (`CODIGO_MIN`). No se manda otro si el último fue hace menos de 60 s, y nunca más de 6 en una hora por cuenta. En la base solo queda `HMAC-SHA256(pimienta, "onix-codigo|" + código)`.

7. La página del código usa `autocomplete="one-time-code"` e `inputmode="numeric"`: en iPhone el teclado sugiere el código del correo solo. Acepta espacios (`re.sub(r"\D", "")`).

8. `revisar_codigo`: si es el bueno se borra (un solo uso); si no, suma un intento. Con 5 intentos el código muere y hay que pedir otro; el pendiente se cierra a los 6. Bien escrito: `verificada = 1`, correo de bienvenida y sigue a su Ónix.

**La pimienta.** Es una llave de 32 bytes que vive en la carpeta de secretos, no en la base (se crea sola la primera vez, en 600). Si alguien se llevara `cuentas.db`, tendría huellas de códigos y de códigos de respaldo pero no podría probar combinaciones sin ella: un código de 6 números se adivina en un millón de intentos si solo fuera SHA-256.

## Solo con invitación

Con el portal abierto a internet, cada cuenta nueva sería un usuario de Linux, dos servicios y, si se le presta, gasto de la llave de Claude de GAMZ. Por eso `invitado(correo)` lee `secretos/invitados.json` en cada llamada: `{"correos": [...], "abierto": false, "prestar_llave": true}`. Con `abierto: true` entra cualquiera; si no, solo los correos de la lista (comparados en minúsculas). Se revisa en tres lugares:

- `POST /registro`, antes de guardar nada (403).

- `cuenta_social`, cuando Google o Apple traen un correo que **no** tiene cuenta (una cuenta que ya existía no se revisa).

- `crear_onix`, justo antes de correr `clientes.py alta`: aunque alguien tuviera cuenta, sin invitación no se le crea su Ónix.

`prestar_llave` (por defecto verdadero) decide si `crear_onix` pasa `--con-mi-llave`. La lista la llena `clientes.py invitar <correo>`, que la reescribe con permisos 600. Límite conocido: como el 403 de «no invitado» es distinto de la pantalla de «Revisa tu correo», probando correos en `/registro` se puede saber cuáles están en la lista (el freno por IP acota cuántos).

## Contraseñas: scrypt

`hash_clave` usa `hashlib.scrypt` con **N = 2^17, r = 8, p = 1**, 32 bytes de salida, sal de 16 bytes (`secrets.token_bytes`) y `maxmem` de 256 MB. Son los parámetros que recomienda OWASP: cada intento gasta 128 × N × r = 128 MB de memoria, que es lo que hace caro adivinar con tarjetas de video. Se guarda como `s17$<sal base64>$<hash base64>`.

Los hashes de antes eran N = 2^14 en formato `sal$hash`. `clave_ok` acepta los dos, y cuando alguien entra bien con un hash viejo (`clave_vieja`: no empieza con `s17$`) se vuelve a guardar con el nuevo. Así se migraron todos sin pedirle a nadie que cambie su contraseña.

`clave_debil` sigue a NIST 800-63B: nada de reglas raras (mayúscula, símbolo), pero de 8 a 128 caracteres, que no esté en `COMUNES` (24 de las más usadas, incluidas `mexico123`, `teamo123` y `onix1234`) y que no haya salido en filtraciones. Para eso pregunta a Have I Been Pwned por **k-anonimato**: saca el SHA-1 de la contraseña, manda solo los primeros 5 caracteres a `api.pwnedpasswords.com/range/<5>` con `Add-Padding: true` (la respuesta trae relleno para que su tamaño no delate nada) y busca el resto en la lista que regresa. La contraseña ni su hash completo salen del servidor. Si HIBP no contesta en 4 s, se deja pasar: un servicio ajeno caído no debe impedir registrarse.

## Frenos contra quien adivina

Son cinco, y todos viven en memoria (`_fallos`, `_por_cuenta`, `_mandados`): si el portal se reinicia, se olvidan. Lo que sí queda en la base son los intentos de cada código y de cada paso a medias.

| Freno | Regla | Dónde |
| --- | --- | --- |
| Por IP | 8 fallos en 15 minutos frenan a esa IP: 429 y 2 s de espera. Cuentan contraseñas malas, códigos de 2FA malos, registros con correo repetido o no invitado y reautenticaciones fallidas. | `_frenado`, lista `_fallos` (máximo 5,000) |
| Por cuenta | Errores seguidos en un correo: 5 → 1 minuto, 8 → 5 minutos, 10 o más → 15 minutos. Un acierto lo borra. | `fallo_cuenta`, `cuenta_frenada` |
| Segundo paso | El mismo freno por cuenta con la llave `2p-<id>`, más 0.6 s por error. | `POST /dos-pasos` |
| Tiempo parejo | Si el correo no existe se hace igual un scrypt contra un hash de mentira (`gastar_tiempo`), y cada error duerme 0.5 s. Por lo que tarda no se sabe si una cuenta existe. | `POST /entrar` |
| Olvidé | Cada pedido cuenta como un fallo «viejo» (con 10 min de antigüedad) para que no se pueda usar para mandar mil correos, y siempre tarda 0.8 s haya cuenta o no. | `POST /olvide` |

Los dos frenos se complementan: el de IP para a quien prueba muchas cuentas desde un lugar, el de cuenta a quien prueba una cuenta desde muchos lugares. El de cuenta crece por escalones y se borra con un acierto para no dejar fuera mucho rato a quien solo se equivocó.

**De dónde sale la IP.** El portal solo escucha en 127.0.0.1, así que todo llega del proxy de la misma máquina. Si la conexión no viene de 127.0.0.1 o `::1`, `_ip()` usa la dirección del socket y no cree ningún encabezado. Si viene de ahí, toma el **último** valor de `X-Forwarded-For`, el que agrega el proxy (los anteriores los puede escribir quien pregunta). Solo si no hay `X-Forwarded-For` cree `CF-Connecting-IP`. Hasta el 24 de octubre se tomaba `CF-Connecting-IP` primero, y cambiándolo en cada intento uno se brincaba el freno por IP; `servidor.py` tenía el mismo hueco y se corrigió igual.

**Un límite de ese esquema.** La pantalla de entrar de una Ónix de cliente le pregunta al portal en `portal_url + "/api/entrar"` y le pone la IP de la persona en `CF-Connecting-IP`. Pero `portal_url` es la dirección pública (`https://onixpin.com`), así que esa petición sale del servidor y regresa por el proxy, que agrega `X-Forwarded-For`; el portal toma ese valor, que es el del servidor, y no el `CF-Connecting-IP`. En ese camino el freno por IP del portal cuenta a todos como una sola IP. Lo que sí distingue personas ahí es el freno de `servidor.py` (10 errores en 10 minutos por IP, con 3 s de espera) y el freno por cuenta del portal.

## Verificación en dos pasos (TOTP)

- **El algoritmo** es RFC 6238 hecho a mano en `totp()`: secreto de 20 bytes en base32 sin relleno, contador = segundos ÷ 30, HMAC-SHA1 del contador en 8 bytes big-endian, truncado dinámico (los 4 bytes que indica el último nibble, sin el bit de signo) y módulo 10^6.

- **Ventana**: se acepta el paso anterior, el actual y el siguiente (`totp_paso`, ±30 s) por relojes un poco desfasados.

- **Contra repetición**: se guarda el número de paso del último código usado (`totp_ultimo`) y un código de un paso igual o anterior ya no sirve. Así un código visto por encima del hombro no entra dos veces en su minuto de vida.

- **Activar**: `/cuenta/dos-pasos` genera el secreto y lo guarda en un pendiente `activar` de 20 min; solo pasa a la cuenta cuando escribes un código bueno. El botón «Agregar a Contraseñas» es un `otpauth://totp/Ónix:<correo>?secret=...&issuer=Ónix&algorithm=SHA1&digits=6&period=30`: en iPhone lo abre la app Contraseñas y guarda el código ahí, sin apps extra. La clave también sale en grupos de 4 para otras apps.

- **Códigos de respaldo**: 10 de la forma `xxxxx-xxxxx` con un alfabeto de 31 letras sin 0/o ni 1/l/i (que no se confundan al copiarlos). Se enseñan una vez; se guardan solo sus huellas con pimienta. Usar uno es un `UPDATE ... WHERE respaldo = <el de antes>`: si dos peticiones lo usan a la vez, solo una cambia la fila.

- **Apagar o sacar respaldos nuevos** pide un código válido. Activar, apagar y cambiar contraseña mandan un correo «si no fuiste tú».

## Olvidé mi contraseña

`POST /olvide` siempre contesta lo mismo («Si ese correo tiene cuenta, ya te mandé el link») y tarda lo mismo. Si la cuenta existe crea un enlace `restablecer` de 1 hora y lo manda. `POST /restablecer` revisa la contraseña nueva con `clave_debil` **antes** de gastar el link, lo toma (y se borra: un solo uso), guarda el hash, marca la cuenta como verificada (abrió el link de su correo), **borra todas sus sesiones** y avisa por correo. Después sigue el flujo normal: si tiene 2FA, lo pide.

## Sesiones del portal

La sesión es un token de 32 bytes en la tabla `sesiones` y la galleta `onix_portal` con `HttpOnly`, `SameSite=Lax`, `Secure` y `Max-Age` de 30 días. Es **deslizante con tope**: cada vez que se usa, `cuenta_de_sesion` mueve su vencimiento a `min(ahora + 30 días, creada + 90 días)`. Usándola seguido no te saca, como las apps; pero a los 90 días de creada hay que volver a entrar, para que una galleta robada no viva para siempre. Cambiar la contraseña cierra las demás sesiones; «Cerrar en todos tus otros dispositivos» también; `/salir` borra la suya y la galleta.

## La sesión firmada hacia cada Ónix

El portal no le pasa contraseñas a las Ónix ni comparte su base con ellas. Cuando una cuenta termina de entrar, `entrada_a_su_app` firma una entrada con el secreto de **esa** Ónix (`portal_secreto`, 32 bytes, que vive en su `nube.json` y en `clientes.json`) y la manda ahí con un 303:

El portal firma y cada Ónix revisa con su propio secreto: `sesion = base64url(correo|vence|azar|firma)`, firma = HMAC-SHA256 con el secreto de esa Ónix sobre `correo|vence|azar`, vence en 300 s, azar de 6 bytes.

`sesion_del_portal_ok` en `servidor.py` decodifica, separa por el **último** `|` (`rsplit`, por si el correo trajera uno), recalcula la firma y la compara en tiempo constante, revisa que no haya vencido y que esa firma no se haya usado antes (`_sesiones_usadas`, se limpia al vencer): **sirve una sola vez**. Si la Ónix tiene `dueno_correos`, además el correo tiene que estar en esa lista. Si todo cuadra pone la galleta `onix_panel` de siempre y manda a `/`.

**Entrar desde la pantalla de la Ónix de un cliente.** `pagina_entrar()` de `servidor.py` enseña correo y contraseña cuando su `nube.json` trae `portal_url`. Al enviar, `servidor.py` le pregunta al portal `POST /api/entrar` con JSON (correo, clave, `para` = su slug) y le pasa la IP real en `CF-Connecting-IP`, con la intención de que los frenos del portal cuenten a la persona (ver el límite de arriba). El portal contesta `{"url": ...}` con la entrada firmada, o la del paso de verificación o 2FA, o 403 si esa cuenta es de otra Ónix. Los botones de Google y Apple los decide el portal (`/api/redes`) y `servidor.py` lo recuerda 10 minutos.

**Crear su Ónix.** Si la cuenta todavía no tiene `slug`, `crear_en_segundo_plano` corre `clientes.py alta <slug> --portal` (con `--con-mi-llave` si `prestar_llave` lo dice; hasta 600 s) en un hilo y enseña «Preparando tu Ónix», que pregunta `/api/lista` cada 2 s hasta 90 veces y salta a la app cuando está. `slug_libre` lo saca del nombre (minúsculas, guiones, 16 letras) y le pone `-2`, `-3`... si ya está tomado. Cuentan como tomados: los clientes, el slug del dueño, los de `slugs_retirados` (una cuenta nueva con el nombre de una borrada heredaba lo de la anterior) y `RESERVADOS` (`www`, `api`, `admin`, `mail`, `status`... 35 nombres), porque con Cloudflare el slug es un subdominio de `onixpin.com`.

## Google y la vuelta a la app

`/google` manda a Google con `response_type=code`, `access_type=offline` y `prompt=consent` (para que siempre regrese un refresh token) y los permisos `openid email profile` más `gmail.readonly` y `calendar.readonly`: el mismo toque que te deja entrar le da a tu Ónix permiso de leer tu correo y tu agenda. El `state` es un token guardado 15 min en `estados` con a dónde ibas, si vienes de la app y el `cc`; se borra al usarlo. `google_vuelta` cambia el `code` por tokens en `oauth2.googleapis.com/token`, pide `openidconnect.googleapis.com/v1/userinfo` y `cuenta_social` busca la cuenta por `google_sub`, luego por correo (y le pega el sub), o crea una nueva ya verificada (solo si el correo está invitado). El refresh token se guarda en `google_refresh`. Dos reglas contra el secuestro de cuentas por correo:

- Si Google o Apple no dicen que el correo está verificado (`email_verified`), no se liga a una cuenta que ya existe con ese correo: «Entra con tu contraseña».

- Si la cuenta que ya existía **nunca confirmó su correo**, pudo haberla creado otra persona con una contraseña suya, esperando a que el dueño real entrara con Google. Al ligarla se borra esa contraseña (`hash = ''`) y sus sesiones, pendientes y códigos; el dueño puede ponerse una nueva con «Olvidé mi contraseña».

`google_vuelta` también atiende el regreso de «Conectar Google» desde la app de un cliente (ver abajo): lo distingue porque el `state` guardado trae `conectar`.

**Por qué se abre en Safari.** Google no deja iniciar sesión desde un WebView incrustado (lo bloquea con `disallowed_useragent`): la app de iPhone tiene que abrirlo en `SFSafariViewController` con el plugin Browser. El problema es que la galleta que se pone en Safari no le sirve al WebView de la app. La solución es un pase de regreso de un solo uso, atado a la app que lo pidió, como PKCE:

1. En la app (`/OnixApp/` en el agente y con el plugin Browser), tocar «Continuar con Google» no navega: genera `v` (32 bytes de `crypto.getRandomValues`, base64url), lo guarda en `localStorage.onix_pkce` y abre `/google?app=1&cc=<SHA-256(v) en base64url>` en Safari.

2. El portal guarda `cc` (máximo 64 caracteres) en el `state`. Después de Google y del segundo paso si lo tiene, `_terminar` crea un pendiente `continuar` de **2 minutos** con ese `cc` y contesta 303 a `onix://entrar?a=<url del portal>/continuar?t=<pase>`.

3. iOS abre la app por el esquema. `appUrlOpen` revisa que el protocolo sea `onix:`, que `a` sea https y que su host sea **el mismo de la página** (no se deja llevar a otro lado), le agrega `v` (y lo borra de localStorage), cierra Safari y navega ahí.

4. `/continuar` calcula `base64url(SHA-256(v))` y lo compara con el `cc` guardado. Si cuadra, cierra el pendiente, crea la sesión **dentro del WebView** y manda a su Ónix con la entrada firmada. Si no, cierra el pendiente igual.

Si otra app registrara `onix://` y se robara el link, no le sirve: le falta `v`, que nunca salió de la app. Y el pase dura 2 minutos y se gasta al primer intento.

**Apple** está preparado igual (`/apple`, `response_mode=form_post`, `scope=name email`, el mismo `app`/`cc`). El secreto de cliente es un JWT ES256 firmado con la llave .p8 que dura 10 minutos. El nombre solo llega la primera vez (en el campo `user`), y el `id_token` se lee sin verificar su firma porque llega directo del endpoint de tokens de Apple por TLS. Los botones solo salen cuando existe su configuración; `/api/redes` le dice a cada Ónix cuáles enseñar.

## Conectar Google y Spotify desde la app de un cliente

Un cliente no saca credenciales de Google Cloud ni de Spotify. Toca «Conectar» en su app y el permiso se da con la app de OAuth de GAMZ, que vive en el portal. El refresh token **se queda en el portal** (tabla `conexiones`); la Ónix del cliente solo recibe tokens de acceso cortos.

1. La Ónix del cliente arma el link con `claves_cel.conexion_url(red)`: `<portal>/conectar/<red>?slug=...&t=<segundos>&f=<firma>`, con `f` = los primeros 32 hex de `HMAC-SHA256(portal_secreto, "conectar|red|slug|t")`. Vale 30 minutos.

2. `/conectar/<red>` revisa la firma con el secreto de ese slug (`conectar_valido`, comparación en tiempo constante). Si el navegador ya tiene sesión del portal de **otra** cuenta, 403. Si no, enseña una pantalla que dice a qué Ónix se va a conectar (nombre y el correo a medias, `an••••@dominio`). Sin esa pantalla, alguien podía mandarte SU link y, si dabas Permitir, tu correo quedaba conectado a SU Ónix.

3. «Sí, es mi Ónix» lleva a `/conectar/<red>/ir`, que manda a Google (`gmail.readonly`, `calendar.readonly`, `access_type=offline`, `prompt=consent`) o a Spotify (lectura y control de reproducción, playlists y biblioteca, `show_dialog=true`) con un `state` de un solo uso que dice red y slug.

4. La vuelta (`/google/vuelta` o `/spotify/vuelta`) cambia el código por tokens y guarda el refresh en `conexiones` con el correo de la cuenta. Termina en una página «quedó conectado» con un botón a la app; no redirige directo porque en iPhone el permiso se dio en Safari, que no tiene la sesión de la app.

5. Cuando la Ónix necesita leer, pide `/api/conexion/token?red=...&token=<relay>` (el token `relay:` con el que esa Ónix se presenta, que el portal recalcula con HMAC). El portal refresca con el refresh token, guarda el token de acceso en memoria y lo reusa mientras le queden más de 120 s. Si Google o Spotify contestan 400 o 401 (le quitaron el permiso), borra la conexión.

Spotify en modo desarrollo solo deja 5 usuarios dados de alta a mano, así que conectar Spotify solo se permite a los slugs de `permitidos` en `secretos/spotify.json` (`spotify_permitido`); a los demás, `/conectar/spotify` contesta 403. Para **buscar** canciones existe la red `spotify_app`: un token de `client_credentials` de la app de GAMZ, sin cuenta de nadie, que sirve a cualquier cliente para mandar el link exacto de lo que pidió. `/api/conexion/estado` le dice a cada Ónix qué botones enseñar y `/api/conexion/quitar` desconecta (en Google además revoca el token en `oauth2.googleapis.com/revoke`).

## Eliminar la cuenta

Lo pide la App Store (regla 5.1.1(v)) y está en Tu cuenta › Eliminar cuenta. Aunque ya tengas sesión, `POST /cuenta/eliminar` **vuelve a comprobar que eres tú**: la contraseña si la tienes, un código de 2FA si está activado, y si no tienes ninguna de las dos (entraste solo con Google), que escribas tu correo. Un error cuenta como fallo de IP y de cuenta. Luego `eliminar_cuenta`:

1. Si hay refresh token de Google, lo revoca en `oauth2.googleapis.com/revoke` (si falla, solo lo anota): tu Ónix deja de poder leer tu correo aunque alguien tuviera una copia.

2. Si tiene Ónix, quita sus conexiones de Google y Spotify (`quitar_conexion`).

3. Borra sus filas de `sesiones`, `codigos`, `pendientes`, `enlaces` y la cuenta; con slug, también sus `conexiones` y sus chats de `tg_chats`, y anota el slug en `slugs_retirados`.

4. En un hilo: si tiene slug, **no es el dueño** y está en `clientes`, corre `clientes.py baja <slug> --borrar-datos` pasándole el slug por la entrada estándar (es la confirmación que pide `baja`), hasta 900 s. Eso apaga sus servicios, quita su publicación y hace `userdel --remove`: se va su casa completa.

5. Le manda un correo de que ya se borró (o de que su Ónix tarda un poco más, si la baja falló).

La Ónix del dueño nunca se borra desde aquí: si el slug es el de `dueno` en `clientes.json`, solo se borra la cuenta del portal y la Ónix queda intacta.

## La Ónix del dueño: vincular_dueno.py

El dueño entra a SU Ónix (el panel del 8443, no una de cliente) también con Google. `nube/vincular_dueno.py` lo deja así, como root, y se puede correr otra vez sin problema:

1. Busca la cuenta del portal por el correo que le pases, o la que entró con Google y quedó con el slug de prueba, y le pone el slug del dueño.

2. En `clientes.json` escribe la entrada `dueno` (no `clientes`: así no se publica, no se actualiza ni se da de baja con los demás) con su host y un `portal_secreto` nuevo si no tenía. El host es siempre el nombre de Tailscale con el 8443: en modo Cloudflare lo toma de `dominio_tailscale`, que `clientes.py mudar` guardó antes de cambiar el dominio.

3. En `/opt/onix-nube/nube.json` pone `portal_url` (la pública del portal), `portal_secreto`, `slug`, `entrar_con_clave: true` y agrega el correo a `dueno_correos`. Lo escribe a un `.tmp` con 600 y el dueño original, y lo cambia con `os.replace` (atómico: nunca queda un nube.json a medias).

4. Reinicia `onix-portal` y `onix-nube`.

Con `entrar_con_clave`, `pagina_entrar()` enseña la contraseña de siempre del panel más «Continuar con Google»: la clave sigue sirviendo por si el portal se cae. Con `dueno_correos`, `sesion_del_portal_ok` rechaza cualquier entrada firmada de un correo que no esté en la lista, aunque la firma sea buena: si alguien comprometiera el portal, no podría firmar entradas a tu Ónix para otra cuenta.

## El correo que sale

`mandar_correo` usa `smtplib.SMTP_SSL` (TLS desde el primer byte, timeout 20 s) contra el servidor y puerto de `correo.json`, por defecto Gmail en `smtp.gmail.com:465`, con una contraseña de aplicación de Google guardada en la carpeta de secretos del servidor (solo root). Contraseña de aplicación y no la de la cuenta: se puede revocar sola y no da acceso a nada más. Si no hay correo configurado, el registro deja entrar sin verificar (no se queda nadie atorado) y lo anota en el log. Los correos son texto plano:

| Cuándo | Asunto |
| --- | --- |
| Registro y «Mandarme otro código» | «<código> es tu código de Ónix» (el código en el asunto: se ve en la notificación) |
| Correo ya verificado | Bienvenido a Ónix |
| Registro con un correo que ya tenía cuenta | Ya tienes cuenta de Ónix (con los links de entrar y olvidé) |
| Olvidé mi contraseña | Tu contraseña de Ónix (link de 1 hora) |
| Cambio de contraseña | Cambiaste tu contraseña de Ónix |
| 2FA activado o apagado | Activaste / Apagaste la verificación en dos pasos de Ónix |
| Cuenta eliminada | Tu cuenta de Ónix se eliminó |
| `portal.py vincular <slug> <correo>` | Tu cuenta de Ónix (link de 48 horas para ponerse contraseña) |
| Solicitud nueva en onixpin.com (a `avisos_a()`) | Ónix: <nombre> pidió invitación (con el comando para invitarle) |
| Comentario en onixpin.com (a `avisos_a()`) | Ónix: comentario de <nombre> |
| `clientes.py invitar <correo>` (lo manda `clientes.py`, no el portal) | Ya tienes tu invitación a Ónix (link a `/registro`) |

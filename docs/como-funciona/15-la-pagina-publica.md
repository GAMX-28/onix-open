*[English](../how-it-works/15-la-pagina-publica.md)*

# La página pública (onixpin.com)

*Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77».*

`onixpin.com` es la cara pública de Ónix: qué es, el Pin, una demo de la isla, «Solicita tu invitación» y una caja de comentarios. No es un servicio aparte: la sirve el mismo `nube/portal.py` desde `nube/web/index.html` (113,214 bytes, 1,541 líneas). Es HTML y CSS con **un solo** `<script>` en línea, sin librerías ni nada de otros dominios: la letra (`.woff2`), los íconos y las imágenes del Pin (`.webp`, renders) salen de `/web/` del mismo servidor. Por eso la política de seguridad de contenido puede ser `default-src 'self'`.

## Qué ruta contesta qué

| Ruta (GET) | Qué contesta | Por qué así |
| --- | --- | --- |
| `/` | Sin sesión, sin query y con un `User-Agent` que no trae `OnixApp`: la página. Con sesión del portal: a tu Ónix (`_a_su_app`). Desde la app de iPhone o con `?para=`: la pantalla de entrar. | Una sola dirección para todo: la gente ve la página, la app abre directo en entrar. |
| `/inicio`, `/web` | La página aunque tengas sesión. | Para volver a verla ya con cuenta. |
| `/web/<archivo>` | Un archivo de `nube/web/`, si su nombre cumple `[a-z0-9][a-z0-9._-]{0,80}`, no trae `..` y su extensión está en `WEB_TIPOS` (html, ttf, woff2, svg, png, webp, jpg, ico, webmanifest). Si no, 404. | Lista blanca: no hay `/` posible en el nombre, así que no se sale de la carpeta ni se sirve un `.py` o un `.db`. |
| `/robots.txt` | `Allow` para `/$`, `/web/`, `/privacidad` y `/terminos`; `Disallow: /` para lo demás. | Que los buscadores no indexen entrar, registro ni las rutas de la API. |
| `/privacidad`, `/terminos` | El aviso de privacidad y las condiciones, HTML generado en el portal. | Google los pide para publicar la pantalla de permisos de OAuth. |

Encabezados de `/web/*`: `X-Content-Type-Options: nosniff` y `Referrer-Policy: no-referrer` en todo; el HTML va con `Cache-Control: no-cache` (el navegador lo guarda pero pregunta siempre) y lo demás con `public, max-age=604800` (7 días). Solo el HTML lleva además `X-Frame-Options: DENY` y esta CSP:

> `default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'`

## Una solicitud de invitación, de punta a punta

1. **DNS.** La zona de `onixpin.com` está en Cloudflare. `clientes.py` crea el registro con `cloudflared tunnel route dns onix onixpin.com`: el nombre apunta al túnel `onix`, no a una IP del servidor.

2. **TLS.** El navegador negocia https con el borde de Cloudflare, que presenta su certificado para `onixpin.com`. Ahí termina el cifrado del navegador: Cloudflare ve la petición en claro.

3. **Túnel.** El borde la manda por la conexión que `cloudflared` mantiene abierta desde el servidor. `cloudflared` la entrega por http a `127.0.0.1:8700` según la regla `ingress` de `/etc/cloudflared/config.yml`. El http plano solo existe en la interfaz de loopback.

4. **En el navegador.** El formulario `#onx-form-invitacion` tiene `novalidate`; el script revisa que haya nombre y que el correo cumpla `^[^\s@]+@[^\s@]+\.[^\s@]{2,}$`, y manda `fetch("/api/invitacion", {method: "POST"})` con `Content-Type: application/x-www-form-urlencoded`. Es la misma página, así que es del mismo origen. Los errores se escriben con `textContent`, nunca con `innerHTML`.

5. **Lectura.** `_formulario` lee como máximo 20,000 bytes del cuerpo y lo interpreta como formulario (o JSON si el `Content-Type` lo dice). Campos: `nombre`, `correo`, `uso`, `nota` o `mensaje`, y `sitio`.

6. **Trampa.** Si `sitio` trae algo, contesta `{"ok": true}` y no guarda nada (ver la tabla de amenazas).

7. **Límite por IP.** Toma la IP con `_ip()` (el último `X-Forwarded-For`, porque la conexión llega de 127.0.0.1) y cuenta cuántos envíos de esa IP hay en la última hora. Con 5 o más contesta 429.

8. **Validación.** `nombre` con los espacios normalizados (`\s+` → un espacio) y cortado a 80; `uso` solo si está en `USOS` (escuela, trabajo, negocio, personal, otro), si no queda vacío; la nota cortada a 500; el correo en minúsculas, con `CORREO_OK` (parte local de 1 a 64, dominio de 1 a 190, terminación de 2 a 24 letras) y máximo 254 caracteres. Si algo falla, 400 con el error en `error` y el envío no cuenta para el límite.

9. **Guardar.** `guardar_solicitud` en la tabla `solicitudes` de `cuentas.db` (llave primaria: el correo), con la IP y la hora. Si ese correo ya estaba, solo actualiza nombre, uso y nota y **no** vuelve a avisar.

10. **Aviso.** Si es nueva, un hilo aparte manda un correo a `avisos_a()` con los datos y el comando para invitarla. La respuesta no espera al correo.

11. **Respuesta.** `{"ok": true}`; el script esconde el formulario y enseña «Ya estás en la lista».

12. **Después, a mano.** En el servidor, `clientes.py solicitudes` lista quién pidió y `clientes.py invitar <correo>` lo agrega a la lista de invitados, marca la solicitud con la hora y le manda el link de registro (`--sin-correo` para no mandarlo). Desde ahí el portal lo deja registrarse (ver «Solo con invitación»).

La caja de comentarios (`POST /api/comentario`) sigue el mismo camino con tres diferencias: el texto viene en `texto` o `comentario` (mínimo 3 caracteres, cortado a 2,000), nombre y correo son opcionales (si viene correo se valida igual), y **cada** comentario genera un aviso. Se guarda en la tabla `comentarios` (id autoincremental, texto, nombre, correo, IP, hora) y se lee con `clientes.py comentarios` (los últimos 100).

| Límite | Valor | Dónde |
| --- | --- | --- |
| Cuerpo leído | 20,000 bytes | `_formulario` |
| Solicitudes por IP | se rechaza la sexta en una hora (429) | `/api/invitacion`: 5 o más en la lista |
| Comentarios por IP | se rechaza el noveno en una hora (429) | `/api/comentario`: 8 o más en la lista |
| Listas de envíos | una por formulario, en memoria; cada una guarda la última hora y como máximo 5,000 | `_solicitudes_ip`, `_comentarios_ip` |
| Nombre / nota / comentario | 80 / 500 / 2,000 caracteres | se corta, no se rechaza |

Cada formulario tiene su propia lista: hasta el 25 de octubre era una sola y 5 comentarios en una hora dejaban a esa IP sin poder pedir invitación. Como las listas viven en memoria, reiniciar `onix-portal` las vacía.

## Modelo de amenazas

| Amenaza | Qué la frena en el código | Qué no cubre |
| --- | --- | --- |
| Robots que llenan formularios | La trampa: un campo `sitio` fuera de la pantalla (`left: -9999px`), con `aria-hidden`, `tabindex=-1` y `autocomplete=off`. Una persona no lo ve ni lo llena; si llega con algo, el servidor contesta «ok» sin guardar, así el robot no aprende que lo detectaron. | Un robot que ignore campos ocultos o que maneje la página como un navegador. No hay CAPTCHA ni reglas de Cloudflare configuradas desde el código. |
| Muchos envíos desde una IP | 5 solicitudes u 8 comentarios por hora por IP (429). La IP sale del último `X-Forwarded-For`, el que agrega el proxy; los valores anteriores los puede escribir quien manda la petición. | Muchas IPs distintas. El contador se pierde al reiniciar el servicio. |
| Llenar el correo de avisos | Solo avisa una solicitud con correo nuevo, y el límite por IP acota cuántos avisos puede provocar una IP por hora. | Lo mismo que arriba: muchas IPs, muchos avisos. |
| Usar el formulario para mandarle correo a otro | El correo que se escribe en el formulario **no recibe nada automático**. Los avisos van solo a `avisos_a()`; la invitación la manda el dueño con `clientes.py invitar`. | Sin hueco conocido. |
| Inyección en encabezados de correo | El nombre entra al `Subject` del aviso ya sin saltos de línea (`\s+` → espacio); además `EmailMessage` de Python rechaza CR o LF en un encabezado. | Sin hueco conocido. |
| Inyección SQL | Todas las consultas van con parámetros (`?`). | Sin hueco conocido. |
| Que otra página lea las respuestas (CORS) | `Access-Control-Allow-Origin` solo para `https://onixpin.com`, `https://www.onixpin.com` y `https://onix-*.webflow.io` (una copia de la página en Webflow), y solo en estas dos rutas, con `Vary: Origin`. `OPTIONS` contesta 204 a esos orígenes y 403 a lo demás. No se manda `Allow-Credentials`. | CORS no impide que otra página **mande** un POST: un formulario urlencoded es una petición «simple» y sale sin preflight. Solo impide leer la respuesta. Lo que frena el abuso es el límite por IP; como estas rutas no usan galleta ni sesión, no hay CSRF que aprovechar. |
| Scripts o marcos ajenos (CSP) | `default-src 'self'`: nada de otros dominios. `frame-ancestors 'none'` y `X-Frame-Options: DENY` contra meter la página en un iframe; `base-uri 'none'` y `form-action 'self'`. | `script-src` y `style-src` permiten `unsafe-inline` porque el script y los estilos van dentro del HTML. Contra una inyección de script en línea la CSP no ayuda; lo que ayuda es que la página es estática y no pinta nada que escriba un visitante. |
| Salirse de la carpeta en `/web/` | Lista blanca de nombre y extensión, sin `/` ni `..`. | Sin hueco conocido. |

**Datos personales.** Cada solicitud y cada comentario guarda la IP de quien lo mandó, junto con el correo. Viven en `cuentas.db`, que es de root con permisos 600, y solo se leen con `clientes.py` como root.

**El correo de** `hola@onixpin.com`**.** El código lo usa como contacto en las páginas (`CONTACTO`) y como destino por defecto de los avisos si `secretos/correo.json` no trae `avisos_a`. Que ese buzón reciba correo es configuración de Cloudflare (Email Routing reenvía lo que llega a otra bandeja), no código. Email Routing solo maneja correo **entrante**: los correos que manda el portal salen por SMTP con la cuenta de `correo.json`, así que el remitente es esa cuenta.

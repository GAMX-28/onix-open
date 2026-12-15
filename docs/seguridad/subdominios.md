# Subdominios de clientes (`<nombre>.onixpin.com`): investigación y decisiones

Cada cliente escoge su dirección al crear su cuenta (`ana.onixpin.com`). La puede cambiar **una vez** desde Ajustes. La
de antes manda a la nueva 30 días y luego queda retirada para siempre. Este documento junta lo que se investigó, lo que
cambió decisiones y cómo quedó en el código (`nube/direcciones.py`, `nube/clientes.py direccion`, `nube/portal.py`,
`nube/servidor.py`, `app_cel/src/direccion.jsx`). Pruebas: `tests/test_direcciones.py`.

## Lo que cambió decisiones

1. **Todos los `*.onixpin.com` son «el mismo sitio» para el navegador.** `onixpin.com` no está en la Public Suffix
   List. Por eso:
   - `SameSite=Lax` no frena peticiones de `ana.onixpin.com` hacia `onixpin.com`.
   - Cualquier subdominio puede poner galletas con `Domain=onixpin.com` que le llegan al portal y a los demás clientes
     (cookie tossing).

   Esto pasa aunque las nuestras sean host-only: lo que importa son las que **otro** pone.
   - Todo lo que cambia algo en el portal exige `Origin` **exacto** (`https://onixpin.com` o `www`) y
     `Sec-Fetch-Site: same-origin|none`. Nunca «termina en `.onixpin.com`».
   - Las galletas pasan a `__Host-` (ver 2).
2. **`__Host-` sí resuelve el cookie tossing, pero solo si el servidor no «limpia» el nombre.** PortSwigger mostró que
   pasa con nombres que empiezan con espacio Unicode, como `U+00A0__Host-x`:
   - El navegador no la trata como `__Host-` y la deja poner desde un subdominio.
   - Un servidor que hace `.strip()` la lee como si fuera la de verdad. Django y ASP.NET caían.

   Nuestro parser usaba `parte.strip()` (Python quita `\xa0`, `\x85`, ` `…). **Arreglado:** solo se quita espacio
   ASCII, y hay una prueba con 4 espacios raros.
3. **Las galletas viejas sin prefijo ya no se leen en el portal.** Si se aceptaran como respaldo, un subdominio podría
   aventar `onix_portal=<su sesión>` con `Domain=onixpin.com`. La víctima sin galleta nueva quedaría metida en la cuenta
   del atacante (login CSRF / fijación). Costo: todos vuelven a entrar al portal una vez.

   En la app de cada Ónix (`onix_panel`) se acepta la vieja solo si no viene la nueva, y se cambia en esa misma
   respuesta. Una sesión de otra Ónix no sirve aquí: cada nube tiene su propia base de sesiones.
4. **Dominio aparte para clientes: preparado, NO activado.** Es lo que hacen GitHub (`github.io`) y Google
   (`appspot.com`): un dominio solo para contenido de usuarios, registrado en la sección privada de la PSL. Así cada
   `ana.<dominio>` es un sitio distinto y el aislamiento lo da el navegador, no nuestro código.

   - Ya existe `registro["dominio_clientes"]`: `clientes.py` y el portal lo usan para el host, el túnel, las
     redirecciones y las sugerencias.
   - Hoy vale lo mismo que `dominio`.
   - Para activarlo:
     1. Comprar el dominio (p. ej. `onixapp.net`).
     2. Ponerlo en `clientes.json`.
     3. Pedir el alta en la PSL, que tarda semanas y llega a los navegadores con sus versiones.
     4. Migrar a los clientes con la misma lógica de «la vieja redirige 30 días».

   Mientras tanto, los puntos 1–3 cubren lo que la PSL cubriría.
5. **HSTS `includeSubDomains` sí, `preload` no (todavía).**
   - `includeSubDomains` en `onixpin.com` hace que nadie en la red pueda meter galletas por un
     `http://algo.onixpin.com` inventado.
   - Preload es casi irreversible: quitarse de la lista tarda meses y obliga a HTTPS en todo subdominio para siempre.
   - El portal manda `max-age=31536000; includeSubDomains` solo cuando el host es el dominio (o `www`) en modo
     Cloudflare.
6. **Subdomain takeover: el riesgo es bajo con Cloudflare Tunnel, pero hay que cuidar al dar de baja.**
   - Cada `ana.onixpin.com` es un CNAME a `<id>.cfargotunnel.com` de **nuestro** túnel. Nadie más puede servir ese
     nombre: el takeover clásico (CNAME a un bucket o app ajena que se borró) no aplica.
   - Al dar de baja, la entrada sale del ingress y el túnel contesta 404 (`http_status:404`).
   - El nombre queda en `retiradas` para siempre, con su slug, su dirección y las que tuvo. Nadie hereda links, correos
     ni accesos guardados con esa dirección.
   - Si algún día se borra el túnel `onix`, hay que borrar también los CNAME. Si no, quedarían apuntando a un túnel que
     ya no existe (dangling).

## Reglas de una dirección (servidor, `direcciones.py`)

- **Forma.** Solo `a-z`, `0-9` y guion en medio. De 3 a 20 caracteres. Empieza con letra (es también el usuario de
  Linux `onix-<slug>`). Sin guion doble, solo ASCII y nunca `xn--`:
  - No se aceptan IDN. Un `аna` cirílico se ve igual que `ana` (homógrafo).
  - El punycode solo lo deja escribir de otra forma.
  - La caja de la app y del portal baja a minúsculas.
- **Parecidas (UTS #39).** Se compara el «esqueleto», no el texto:
  - Números que parecen letras: `0→o`, `1/i/j→l`, `3→e`, `4→a`, `5→s`, `7→t`, `8→b`.
  - Pares de letras que parecen otra: `rn→m`, `vv→w`, `cl→d`.
  - Se quitan los guiones y las letras dobles se juntan.

  Ejemplos: `aIex`, `a1ex`, `al3x` y `aleex` chocan con `alex`; `onlx`, `on1x` y `onyx` con `onix`; `rnarbella` con
  `marbella`; `paypa1` con `paypal`. El esqueleto se compara contra los apartados, las marcas y **todas** las
  direcciones ocupadas, viejas y retiradas.
- **Apartadas.**
  - Infraestructura: `www`, `api`, `mail`, `mta-sts`, `autodiscover`, `autoconfig`, `dmarc`, `well-known`…
    (`_domainkey` ni siquiera pasa la forma).
  - Cuenta y pagos: `login`, `auth`, `soporte`, `admin`, `pagos`, `billing`…
  - Gobierno y bancos: `sat`, `imss`…
  - Marcas.
  - Lo del dueño: `alex`, `gamz`, `onix`, `onixpin`, `marbella`, `oficial`…
  - Además, ninguna puede **empezar** con `onix`, `gamz`, `alex`, `soporte`, `oficial`, `login`, `verific`, `paypal`…
    Así no pasan `soporte-onix` ni `alex-oficial`.
- **Groserías** en español e inglés, enteras o dentro de la dirección. Se cuidaron falsos positivos como
  «computadora» o «disputa».
- **Sugerencias.**
  - Se sacan del nombre y del correo (sin sus números): `ana`, `analopez`, `ana-lopez`, `alopez`, `ana-mx`, `mi-ana`.
  - **Nunca un número corrido.** `ana-2` delata cuántos clientes hay y se presta a suplantación.
  - Si todo está ocupado, sílabas al azar.
  - No sale `ana-l`, porque se lee como `ana-1`.
- **«¿Está libre?».**
  - Necesita sesión. Tiene tope de 40 por minuto por IP y por cuenta (y por Ónix en la API firmada).
  - Contesta solo `{libre, motivo}`. «De otro», «retirada» y «vieja» dan el **mismo** texto: no se puede saber de quién
    es ni si existió.
  - Responde en tiempo parejo: el conjunto de ocupadas se arma igual para cualquier pregunta (caché de 10 s) y la
    búsqueda es en un set.

## Cambiar una vez

| Momento | Qué pide | Dónde |
|---|---|---|
| Registro del portal (paso «Tu dirección») | nada (es la primera) | portal `/direccion` (saltable: «Ahorita no» deja la sugerida) |
| Bienvenida de la app | nada si no la había escogido; si ya, solo la muestra | `bienvenida.jsx` → `/app/direccion` → portal `/api/direccion` firmado |
| Ajustes › Cuenta › Tu dirección, primera vez | nada | igual que la bienvenida |
| Ajustes, la única vez después | código de 2 pasos, o contraseña, o haber entrado hace <15 min | abre el portal `/cuenta/direccion` |
| El dueño (`alex`) | no se cambia | — |

Cuando se cambia:

- `clientes.py direccion` guarda la vieja con `hasta = ahora + 30 días`.
- El túnel manda la vieja al portal, que contesta 301 (308 en POST) a la nueva con la misma ruta.
- Pasados los 30 días, el host sale del túnel, el portal da 404 «Esta dirección ya no existe» y el nombre queda
  retirado.
- Se manda un correo de aviso.
- El slug interno (usuario de Linux, servicios y datos) **no cambia**: solo cambia el host.

La API firmada de la app usa HMAC con el `portal_secreto` de esa Ónix sobre `direccion|slug|ts|sha256(cuerpo)`.
La firma vale 5 minutos y no se acepta dos veces. Con ella solo se puede escoger la primera vez; la segunda se hace en
el portal, con re-autenticación.

## Otros puntos revisados

- **XSS entre subdominios.** Cada Ónix sirve solo su app (nuestro HTML), no HTML de usuarios, y ya manda
  `frame-ancestors 'self'`, `X-Frame-Options` y nosniff. Pero si algún día un cliente pudiera publicar HTML propio en su
  subdominio, entonces sí haría falta el dominio aparte (punto 4).
- **CORS y postMessage.** No se usa CORS con credenciales en ningún lado. Cualquier `postMessage` futuro debe comparar
  `event.origin` con un origen exacto, nunca con `endsWith(".onixpin.com")`. Hay una prueba que impide ese patrón en el
  portal y en el servidor.
- **Certificados y CAA.** Cloudflare (Universal SSL) cubre `onixpin.com` y `*.onixpin.com` con un comodín de un nivel,
  y no expone llaves por cliente. Recomendación: un registro CAA que permita solo a las CA que usa Cloudflare
  (hoy `letsencrypt.org`, `pki.goog` y `ssl.com`; confirmarlo en su documentación antes), con `iodef` a nuestro correo.
  No se hizo aquí porque es en el panel de DNS.
- **Modo Caddy (sin Cloudflare).** La vieja no se redirige (Caddy no tiene la entrada), pero sí queda retirada.
  Pendiente si algún día se usa ese modo con clientes.

## Fuentes

- Jeff Kaufman, *History of the Public Suffix List*: https://www.jefftk.com/p/history-of-the-public-suffix-list
- PortSwigger Research, *Cookie Chaos: How to bypass __Host and __Secure cookie prefixes*:
  https://portswigger.net/research/cookie-chaos-how-to-bypass-host-and-secure-cookie-prefixes
- Unicode, *UTS #39: Unicode Security Mechanisms* (confusables, skeleton): https://unicode.org/reports/tr39/
- Paul Tendo, *A threat model for Unicode identifier spoofing*:
  https://paultendo.github.io/posts/unicode-identifier-threat-model
- OWASP, *Subdomain Takeover Prevention Cheat Sheet*:
  https://cheatsheetseries.owasp.org/cheatsheets/Subdomain_Takeover_Prevention_Cheat_Sheet.html
- OWASP WSTG, *Test for Subdomain Takeover*:
  https://owasp.org/www-project-web-security-testing-guide/latest/4-Web_Application_Security_Testing/02-Configuration_and_Deployment_Management_Testing/10-Test_for_Subdomain_Takeover
- HSTS preload (requisitos y por qué tarda en quitarse): https://hstspreload.org/ y https://hstspreload.org/removal/
- Cloudflare, *Tunnel: DNS records*:
  https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/routing-to-tunnel/dns/
- MDN, *Set-Cookie* (prefijos `__Host-`/`__Secure-`): https://developer.mozilla.org/docs/Web/HTTP/Headers/Set-Cookie
  (no se pudo abrir desde aquí; se usó RFC 6265bis §4.1.3 y lo de arriba).

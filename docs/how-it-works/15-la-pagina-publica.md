*[Español](../como-funciona/15-la-pagina-publica.md)*

# The public page (onixpin.com)

*Text from version 4.16 (October 25, 2026), checked on November 20 against 5.20: without Telegram, with the counts up to date and with every file name and function name checked in the code. What changed after that, up to 5.77, is in "From 4.16 to 5.24" and "From 5.25 to 5.77".*

`onixpin.com` is the public face of Ónix: what it is, the Pin, a demo of the island, «Solicita tu invitación» ("Request your invitation") and a comments box. It is not a separate service: the same `nube/portal.py` serves it from `nube/web/index.html` (113,214 bytes, 1,541 lines). It is HTML and CSS with **a single** inline `<script>`, without libraries or anything from other domains: the font (`.woff2`), the icons and the Pin images (`.webp`, renders) come from `/web/` on the same server. That is why the content security policy can be `default-src 'self'`.

## Which route answers what

| Route (GET) | What it answers | Why this way |
| --- | --- | --- |
| `/` | With no session, no query and a `User-Agent` that does not carry `OnixApp`: the page. With a portal session: to your Ónix (`_a_su_app`). From the iPhone app or with `?para=`: the sign-in screen. | A single address for everything: people see the page, the app opens straight on sign-in. |
| `/inicio`, `/web` | The page even if you have a session. | To see it again once you have an account. |
| `/web/<archivo>` | A file from `nube/web/`, if its name matches `[a-z0-9][a-z0-9._-]{0,80}`, does not contain `..` and its extension is in `WEB_TIPOS` (html, ttf, woff2, svg, png, webp, jpg, ico, webmanifest). If not, 404. | Allowlist: there is no possible `/` in the name, so it cannot leave the folder or serve a `.py` or a `.db`. |
| `/robots.txt` | `Allow` for `/$`, `/web/`, `/privacidad` and `/terminos`; `Disallow: /` for the rest. | So search engines do not index sign-in, sign-up or the API routes. |
| `/privacidad`, `/terminos` | The privacy notice and the terms, HTML generated in the portal. | Google asks for them to publish the OAuth consent screen. |

Headers on `/web/*`: `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer` on everything; the HTML goes with `Cache-Control: no-cache` (the browser keeps it but always asks) and the rest with `public, max-age=604800` (7 days). Only the HTML also carries `X-Frame-Options: DENY` and this CSP:

> `default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'`

## An invitation request, end to end

1. **DNS.** The `onixpin.com` zone is on Cloudflare. `clientes.py` creates the record with `cloudflared tunnel route dns onix onixpin.com`: the name points to the `onix` tunnel, not to a server IP.

2. **TLS.** The browser negotiates https with Cloudflare's edge, which presents its certificate for `onixpin.com`. That is where the browser's encryption ends: Cloudflare sees the request in the clear.

3. **Tunnel.** The edge sends it through the connection that `cloudflared` keeps open from the server. `cloudflared` delivers it over http to `127.0.0.1:8700` according to the `ingress` rule in `/etc/cloudflared/config.yml`. Plain http only exists on the loopback interface.

4. **In the browser.** The `#onx-form-invitacion` form has `novalidate`; the script checks that there is a name and that the email matches `^[^\s@]+@[^\s@]+\.[^\s@]{2,}$`, and sends `fetch("/api/invitacion", {method: "POST"})` with `Content-Type: application/x-www-form-urlencoded`. It is the same page, so it is the same origin. Errors are written with `textContent`, never with `innerHTML`.

5. **Reading.** `_formulario` reads at most 20,000 bytes of the body and parses it as a form (or JSON if the `Content-Type` says so). Fields: `nombre`, `correo`, `uso`, `nota` or `mensaje`, and `sitio`.

6. **Trap.** If `sitio` has anything in it, it answers `{"ok": true}` and saves nothing (see the threats table).

7. **Per-IP limit.** It takes the IP with `_ip()` (the last `X-Forwarded-For`, because the connection comes from 127.0.0.1) and counts how many submissions from that IP there are in the last hour. With 5 or more it answers 429.

8. **Validation.** `nombre` with whitespace normalized (`\s+` → one space) and cut to 80; `uso` only if it is in `USOS` (escuela, trabajo, negocio, personal, otro: school, work, business, personal, other), otherwise it is left empty; the note cut to 500; the email in lowercase, with `CORREO_OK` (local part of 1 to 64, domain of 1 to 190, ending of 2 to 24 letters) and 254 characters max. If something fails, 400 with the error in `error`, and the submission does not count toward the limit.

9. **Saving.** `guardar_solicitud` into the `solicitudes` table of `cuentas.db` (primary key: the email), with the IP and the time. If that email was already there, it only updates name, use and note and does **not** send a notice again.

10. **Notice.** If it is new, a separate thread sends an email to `avisos_a()` with the details and the command to invite that person. The response does not wait for the email.

11. **Response.** `{"ok": true}`; the script hides the form and shows «Ya estás en la lista» ("You're on the list").

12. **After that, by hand.** On the server, `clientes.py solicitudes` lists who asked, and `clientes.py invitar <correo>` adds them to the guest list, marks the request with the time and sends them the sign-up link (`--sin-correo` to not send it). From there the portal lets them sign up (see "Invitation only").

The comments box (`POST /api/comentario`) follows the same path with three differences: the text comes in `texto` or `comentario` (3 characters minimum, cut to 2,000), name and email are optional (if an email comes, it is validated the same way), and **every** comment generates a notice. It is saved in the `comentarios` table (autoincrement id, text, name, email, IP, time) and read with `clientes.py comentarios` (the last 100).

| Limit | Value | Where |
| --- | --- | --- |
| Body read | 20,000 bytes | `_formulario` |
| Requests per IP | the sixth in one hour is rejected (429) | `/api/invitacion`: 5 or more in the list |
| Comments per IP | the ninth in one hour is rejected (429) | `/api/comentario`: 8 or more in the list |
| Submission lists | one per form, in memory; each one keeps the last hour and 5,000 max | `_solicitudes_ip`, `_comentarios_ip` |
| Name / note / comment | 80 / 500 / 2,000 characters | it is cut, not rejected |

Each form has its own list: until October 25 there was a single one, and 5 comments in one hour left that IP unable to request an invitation. Since the lists live in memory, restarting `onix-portal` empties them.

## Threat model

| Threat | What stops it in the code | What it does not cover |
| --- | --- | --- |
| Bots that fill in forms | The trap: a `sitio` field off screen (`left: -9999px`), with `aria-hidden`, `tabindex=-1` and `autocomplete=off`. A person does not see it or fill it in; if it comes with something, the server answers "ok" without saving, so the bot does not learn it was caught. | A bot that ignores hidden fields or that drives the page like a browser. There is no CAPTCHA and no Cloudflare rules set up from the code. |
| Many submissions from one IP | 5 requests or 8 comments per hour per IP (429). The IP comes from the last `X-Forwarded-For`, the one the proxy adds; the earlier values can be written by whoever sends the request. | Many different IPs. The counter is lost when the service restarts. |
| Flooding the notices inbox | Only a request with a new email sends a notice, and the per-IP limit caps how many notices one IP can cause per hour. | Same as above: many IPs, many notices. |
| Using the form to send email to someone else | The email typed into the form **does not receive anything automatically**. Notices only go to `avisos_a()`; the invitation is sent by the owner with `clientes.py invitar`. | No known gap. |
| Injection into email headers | The name goes into the notice `Subject` already without line breaks (`\s+` → space); on top of that, Python's `EmailMessage` rejects CR or LF in a header. | No known gap. |
| SQL injection | All queries use parameters (`?`). | No known gap. |
| Another page reading the responses (CORS) | `Access-Control-Allow-Origin` only for `https://onixpin.com`, `https://www.onixpin.com` and `https://onix-*.webflow.io` (a copy of the page on Webflow), and only on these two routes, with `Vary: Origin`. `OPTIONS` answers 204 to those origins and 403 to everything else. `Allow-Credentials` is not sent. | CORS does not stop another page from **sending** a POST: a urlencoded form is a "simple" request and goes out without a preflight. It only stops it from reading the response. What stops abuse is the per-IP limit; since these routes do not use a cookie or a session, there is no CSRF to exploit. |
| Foreign scripts or frames (CSP) | `default-src 'self'`: nothing from other domains. `frame-ancestors 'none'` and `X-Frame-Options: DENY` against putting the page in an iframe; `base-uri 'none'` and `form-action 'self'`. | `script-src` and `style-src` allow `unsafe-inline` because the script and the styles are inside the HTML. Against an inline script injection the CSP does not help; what helps is that the page is static and does not render anything a visitor writes. |
| Getting out of the folder in `/web/` | Allowlist of name and extension, with no `/` or `..`. | No known gap. |

**Personal data.** Each request and each comment stores the IP of whoever sent it, along with the email. They live in `cuentas.db`, which belongs to root with 600 permissions, and they are only read with `clientes.py` as root.

**The** `hola@onixpin.com` **address.** The code uses it as the contact on the pages (`CONTACTO`) and as the default destination for notices if `secretos/correo.json` does not have `avisos_a`. Whether that mailbox receives mail is Cloudflare configuration (Email Routing forwards what arrives to another inbox), not code. Email Routing only handles **incoming** mail: the emails the portal sends go out over SMTP with the account in `correo.json`, so the sender is that account.

*[Español](../como-funciona/16-las-cuentas.md)*

# The accounts (portal)

*Text from version 4.16 (October 25, 2026), checked on November 20 against 5.20: without Telegram, with the counts up to date and with every file name and function name checked in the code. What changed after that, up to 5.77, is in "From 4.16 to 5.24" and "From 5.25 to 5.77". Since November the portal also has passkeys, plans and billing, and the «Tu cuenta» (Your account) page.*

`nube/portal.py` (3,294 lines, standard library only plus PyJWT for Apple) is the front door for customers and also for the owner. One per server: the `onix-portal` service, with the `onix-portal` user, unprivileged (it asks `nube/portal_ayudante.py`, which runs as root and listens on a UNIX socket, to create and remove Ónix instances), listening on 127.0.0.1:8700. `url_portal()` builds its address: in Cloudflare mode `https://onixpin.com` (the current one), in Tailscale mode the same `.ts.net` name on 9143.

All pages share the same HTML (`ESTILO` and `FIN`): the two eyes that blink once, white or black depending on the mode, 54 px fields, a single solid button per screen. Every HTML response carries `Cache-Control: no-store`, `X-Frame-Options: DENY` (nobody can put it in an iframe to trick you) and `Referrer-Policy: no-referrer` (tokens in the URL do not leak to another page). Forms are read up to 20,000 bytes.

## cuentas.db

| Table | Columns | What for |
| --- | --- | --- |
| `cuentas` | `id` (16 hex), unique `correo`, `nombre`, `hash`, `slug`, `google_sub`, `apple_sub`, `google_refresh`, `creada`, `verificada`, `totp`, `respaldo`, `totp_desde`, `totp_ultimo` | One per person. `slug` says which Ónix it goes into. The 2FA columns are added on their own with `ALTER TABLE` if the database is old. |
| `sesiones` | `token`, `cuenta`, `expira`, `creada` (this last one with `ALTER TABLE` in old databases) | The portal sessions (`onix_portal` cookie). |
| `codigos` | `cuenta`, `tipo`, `hash`, `expira`, `intentos`, `mandado` | The 6-digit email codes, only their hash. |
| `pendientes` | `token`, `cuenta`, `motivo`, `datos`, `expira`, `intentos` | Half-done steps: verify, second step, turn on 2FA, the return pass back to the app. |
| `enlaces` | `token`, `cuenta`, `tipo`, `expira` | Single-use links (reset password). |
| `estados` | `estado`, `datos`, `expira` | The OAuth `state` for Google or Apple (15 min). |
| `conexiones` | `slug`, `red`, `refresh`, `correo`, `t` | Google or Spotify connected from a customer's app: the refresh token stays here. |
| `slugs_retirados` | `slug`, `t` | Names of deleted Ónix instances: they are never given to anyone again. |
| `solicitudes` | `correo` (key), `nombre`, `uso`, `nota`, `ip`, `t`, `invitado` | «Solicita tu invitación» ("Request your invitation") from onixpin.com. |
| `comentarios` | `id`, `texto`, `nombre`, `correo`, `ip`, `t` | The comments box. |

The database is set to 600 at startup. Every write goes with a thread lock (`_candado`) and SQLite with a 10 s wait. Tokens are made with `secrets.token_urlsafe` (18 to 32 bytes) and everything is compared with `hmac.compare_digest`, which takes the same time even if it fails on the first letter.

## Sign-up with a code by email

1. `POST /registro` with name (40 max, whitespace normalized), email (regex `x@y.z`, lowercase) and password.

2. If that IP is already blocked, 429 and a 2 s wait. If the email is not invited (`invitado`), 403 with the "invitation only" notice, and the attempt counts as a failure for that IP. Then `clave_debil` (below). The scrypt hash is done **outside** the lock because it takes a fraction of a second and must not hold up everyone else.

3. If the email is new, the account is created with `verificada = 0` and it goes on to `_despues_de_clave`.

4. If the email **already had an account**, the screen is identical to the one for a new account («Revisa tu correo», "Check your email"), with a fake pending step (`x-<azar>`) that does not match any account. That way nobody can find out who uses Ónix by trying emails. The owner of that email gets a «Ya tienes cuenta» ("You already have an account") notice (with its own cap so they do not get spammed) and the attempt counts as a failure for that IP. A code typed into that fake pending step is always «no es» ("that's not it"), and after 6 it closes.

5. `_despues_de_clave`: if the account is not verified, has a password and email is configured, it creates a `verificar` pending step (15 min) and sends the code. If it has 2FA, a `dos` pending step (10 min). If not, you are in.

6. `nuevo_codigo`: 6 digits with `secrets.randbelow(10^6)`, expires in 10 min (`CODIGO_MIN`). Another one is not sent if the last one was less than 60 s ago, and never more than 6 in one hour per account. The database only keeps `HMAC-SHA256(pimienta, "onix-codigo|" + código)`.

7. The code page uses `autocomplete="one-time-code"` and `inputmode="numeric"`: on iPhone the keyboard suggests the code from the email on its own. It accepts spaces (`re.sub(r"\D", "")`).

8. `revisar_codigo`: if it is the right one it is deleted (single use); if not, it adds an attempt. With 5 attempts the code dies and you have to ask for another one; the pending step closes at 6. Typed correctly: `verificada = 1`, a welcome email, and on to your Ónix.

**The pepper.** It is a 32-byte key that lives in the secrets folder, not in the database (it is created on its own the first time, with 600). If someone walked off with `cuentas.db`, they would have hashes of codes and backup codes but could not try combinations without it: a 6-digit code would be guessed in a million tries if it were only SHA-256.

## Invitation only

With the portal open to the internet, each new account would be a Linux user, two services and, if it is lent, spending on GAMZ's Claude key. That is why `invitado(correo)` reads `secretos/invitados.json` on every call: `{"correos": [...], "abierto": false, "prestar_llave": true}`. With `abierto: true` anyone gets in; otherwise, only the emails on the list (compared in lowercase). It is checked in three places:

- `POST /registro`, before saving anything (403).

- `cuenta_social`, when Google or Apple bring an email that does **not** have an account (an account that already existed is not checked).

- `crear_onix`, right before running `clientes.py alta`: even if someone had an account, without an invitation their Ónix is not created.

`prestar_llave` (true by default) decides whether `crear_onix` passes `--con-mi-llave`. The list is filled by `clientes.py invitar <correo>`, which rewrites it with 600 permissions. Known limit: since the "not invited" 403 is different from the «Revisa tu correo» screen, by trying emails on `/registro` you can find out which ones are on the list (the per-IP limit caps how many).

## Passwords: scrypt

`hash_clave` uses `hashlib.scrypt` with **N = 2^17, r = 8, p = 1**, 32 bytes of output, a 16-byte salt (`secrets.token_bytes`) and `maxmem` of 256 MB. These are the parameters OWASP recommends: each attempt uses 128 × N × r = 128 MB of memory, which is what makes guessing with graphics cards expensive. It is stored as `s17$<sal base64>$<hash base64>`.

The old hashes were N = 2^14 in the `sal$hash` format. `clave_ok` accepts both, and when someone signs in correctly with an old hash (`clave_vieja`: it does not start with `s17$`) it is saved again with the new one. That is how everyone was migrated without asking anyone to change their password.

`clave_debil` follows NIST 800-63B: no weird rules (uppercase, symbol), but 8 to 128 characters, not in `COMUNES` (24 of the most used ones, including `mexico123`, `teamo123` and `onix1234`) and not seen in leaks. For that it asks Have I Been Pwned using **k-anonymity**: it takes the SHA-1 of the password, sends only the first 5 characters to `api.pwnedpasswords.com/range/<5>` with `Add-Padding: true` (the response comes with padding so its size gives nothing away) and looks for the rest in the list that comes back. Neither the password nor its full hash leaves the server. If HIBP does not answer in 4 s, it lets it through: an outside service being down should not stop anyone from signing up.

## Limits against people who guess

There are five, and they all live in memory (`_fallos`, `_por_cuenta`, `_mandados`): if the portal restarts, they are forgotten. What does stay in the database are the attempts for each code and each half-done step.

| Limit | Rule | Where |
| --- | --- | --- |
| Per IP | 8 failures in 15 minutes block that IP: 429 and a 2 s wait. Wrong passwords count, wrong 2FA codes, sign-ups with a repeated or not invited email, and failed re-authentications. | `_frenado`, `_fallos` list (5,000 max) |
| Per account | Errors in a row on one email: 5 → 1 minute, 8 → 5 minutes, 10 or more → 15 minutes. One success clears it. | `fallo_cuenta`, `cuenta_frenada` |
| Second step | The same per-account limit with the key `2p-<id>`, plus 0.6 s per error. | `POST /dos-pasos` |
| Even timing | If the email does not exist, a scrypt is still run against a fake hash (`gastar_tiempo`), and each error sleeps 0.5 s. From how long it takes you cannot tell whether an account exists. | `POST /entrar` |
| Forgot | Each request counts as an "old" failure (10 min old) so it cannot be used to send a thousand emails, and it always takes 0.8 s whether there is an account or not. | `POST /olvide` |

The two limits complement each other: the IP one stops someone trying many accounts from one place, the account one stops someone trying one account from many places. The account one grows in steps and clears with one success, so it does not lock out for long someone who only made a mistake.

**Where the IP comes from.** The portal only listens on 127.0.0.1, so everything arrives from the proxy on the same machine. If the connection does not come from 127.0.0.1 or `::1`, `_ip()` uses the socket address and does not trust any header. If it comes from there, it takes the **last** value of `X-Forwarded-For`, the one the proxy adds (the earlier ones can be written by whoever is asking). Only if there is no `X-Forwarded-For` does it trust `CF-Connecting-IP`. Until October 24 it took `CF-Connecting-IP` first, and by changing it on every attempt you could get around the per-IP limit; `servidor.py` had the same hole and was fixed the same way.

**A limit of this scheme.** The sign-in screen of a customer's Ónix asks the portal at `portal_url + "/api/entrar"` and puts the person's IP in `CF-Connecting-IP`. But `portal_url` is the public address (`https://onixpin.com`), so that request leaves the server and comes back through the proxy, which adds `X-Forwarded-For`; the portal takes that value, which is the server's, and not the `CF-Connecting-IP`. On that path the portal's per-IP limit counts everyone as a single IP. What does tell people apart there is the `servidor.py` limit (10 errors in 10 minutes per IP, with a 3 s wait) and the portal's per-account limit.

## Two-step verification (TOTP)

- **The algorithm** is RFC 6238 written by hand in `totp()`: a 20-byte secret in base32 without padding, counter = seconds ÷ 30, HMAC-SHA1 of the counter as 8 big-endian bytes, dynamic truncation (the 4 bytes the last nibble points to, without the sign bit) and modulo 10^6.

- **Window**: the previous step, the current one and the next one are accepted (`totp_paso`, ±30 s) for clocks that are a little off.

- **Against replay**: the step number of the last code used is stored (`totp_ultimo`), and a code from an equal or earlier step no longer works. That way a code seen over your shoulder cannot get in twice during its minute of life.

- **Turning it on**: `/cuenta/dos-pasos` generates the secret and keeps it in an `activar` pending step for 20 min; it only moves to the account when you type a good code. The «Agregar a Contraseñas» ("Add to Passwords") button is an `otpauth://totp/Ónix:<correo>?secret=...&issuer=Ónix&algorithm=SHA1&digits=6&period=30`: on iPhone the Passwords app opens it and stores the code there, with no extra apps. The key is also shown in groups of 4 for other apps.

- **Backup codes**: 10 of them in the form `xxxxx-xxxxx` with a 31-letter alphabet without 0/o or 1/l/i (so they are not mixed up when copying them). They are shown once; only their peppered hashes are stored. Using one is an `UPDATE ... WHERE respaldo = <el de antes>`: if two requests use it at the same time, only one changes the row.

- **Turning it off or getting new backup codes** asks for a valid code. Turning it on, turning it off and changing the password send an «si no fuiste tú» ("if it wasn't you") email.

## Forgot my password

`POST /olvide` always answers the same thing («Si ese correo tiene cuenta, ya te mandé el link», "If that email has an account, I already sent you the link") and takes the same time. If the account exists it creates a 1-hour `restablecer` link and sends it. `POST /restablecer` checks the new password with `clave_debil` **before** using up the link, takes it (and it is deleted: single use), saves the hash, marks the account as verified (they opened the link from their email), **deletes all their sessions** and sends an email notice. After that the normal flow continues: if it has 2FA, it asks for it.

## Portal sessions

The session is a 32-byte token in the `sesiones` table and the `onix_portal` cookie with `HttpOnly`, `SameSite=Lax`, `Secure` and a 30-day `Max-Age`. It is **sliding with a cap**: every time it is used, `cuenta_de_sesion` moves its expiry to `min(ahora + 30 días, creada + 90 días)`. If you use it often it does not sign you out, like apps; but 90 days after it was created you have to sign in again, so a stolen cookie does not live forever. Changing the password closes the other sessions; «Cerrar en todos tus otros dispositivos» ("Sign out on all your other devices") does too; `/salir` deletes your own session and the cookie.

## The signed session into each Ónix

The portal does not pass passwords to the Ónix instances and does not share its database with them. When an account finishes signing in, `entrada_a_su_app` signs an entry with the secret of **that** Ónix (`portal_secreto`, 32 bytes, which lives in its `nube.json` and in `clientes.json`) and sends it there with a 303:

The portal signs and each Ónix checks with its own secret: `sesion = base64url(correo|vence|azar|firma)`, signature = HMAC-SHA256 with that Ónix's secret over `correo|vence|azar`, expires in 300 s, 6 random bytes.

`sesion_del_portal_ok` in `servidor.py` decodes it, splits on the **last** `|` (`rsplit`, in case the email had one), recomputes the signature and compares it in constant time, checks that it has not expired and that the signature has not been used before (`_sesiones_usadas`, cleaned when they expire): **it works only once**. If the Ónix has `dueno_correos`, the email also has to be on that list. If everything checks out, it sets the usual `onix_panel` cookie and sends you to `/`.

**Signing in from a customer's Ónix screen.** `pagina_entrar()` in `servidor.py` shows email and password when its `nube.json` has `portal_url`. On submit, `servidor.py` asks the portal `POST /api/entrar` with JSON (email, password, `para` = its slug) and passes the real IP in `CF-Connecting-IP`, with the intention that the portal's limits count the person (see the limit above). The portal answers `{"url": ...}` with the signed entry, or the one for the verification or 2FA step, or 403 if that account belongs to another Ónix. The portal decides the Google and Apple buttons (`/api/redes`) and `servidor.py` remembers that for 10 minutes.

**Creating their Ónix.** If the account does not have a `slug` yet, `crear_en_segundo_plano` runs `clientes.py alta <slug> --portal` (with `--con-mi-llave` if `prestar_llave` says so; up to 600 s) in a thread and shows «Preparando tu Ónix» ("Getting your Ónix ready"), which asks `/api/lista` every 2 s up to 90 times and jumps to the app when it is ready. `slug_libre` builds it from the name (lowercase, hyphens, 16 letters) and adds `-2`, `-3`... if it is already taken. These count as taken: the customers, the owner's slug, the ones in `slugs_retirados` (a new account with the name of a deleted one used to inherit the previous one's stuff) and `RESERVADOS` (`www`, `api`, `admin`, `mail`, `status`... 35 names), because with Cloudflare the slug is a subdomain of `onixpin.com`.

## Google and the way back to the app

`/google` sends you to Google with `response_type=code`, `access_type=offline` and `prompt=consent` (so a refresh token always comes back) and the scopes `openid email profile` plus `gmail.readonly` and `calendar.readonly`: the same tap that lets you in gives your Ónix permission to read your email and your calendar. The `state` is a token stored for 15 min in `estados` with where you were going, whether you come from the app, and the `cc`; it is deleted when used. `google_vuelta` exchanges the `code` for tokens at `oauth2.googleapis.com/token`, asks `openidconnect.googleapis.com/v1/userinfo`, and `cuenta_social` looks up the account by `google_sub`, then by email (and attaches the sub), or creates a new one already verified (only if the email is invited). The refresh token is stored in `google_refresh`. Two rules against account takeover by email:

- If Google or Apple do not say the email is verified (`email_verified`), it is not linked to an account that already exists with that email: «Entra con tu contraseña» ("Sign in with your password").

- If the account that already existed **never confirmed its email**, someone else could have created it with a password of their own, waiting for the real owner to sign in with Google. When linking it, that password is deleted (`hash = ''`) along with its sessions, pending steps and codes; the owner can set a new one with «Olvidé mi contraseña» ("I forgot my password").

`google_vuelta` also handles the return from «Conectar Google» ("Connect Google") from a customer's app (see below): it tells it apart because the stored `state` carries `conectar`.

**Why it opens in Safari.** Google does not allow signing in from an embedded WebView (it blocks it with `disallowed_useragent`): the iPhone app has to open it in `SFSafariViewController` with the Browser plugin. The problem is that the cookie set in Safari does not work for the app's WebView. The solution is a single-use return pass, tied to the app that asked for it, like PKCE:

1. In the app (`/OnixApp/` in the user agent and with the Browser plugin), tapping «Continuar con Google» ("Continue with Google") does not navigate: it generates `v` (32 bytes from `crypto.getRandomValues`, base64url), stores it in `localStorage.onix_pkce` and opens `/google?app=1&cc=<SHA-256(v) en base64url>` in Safari.

2. The portal stores `cc` (64 characters max) in the `state`. After Google, and after the second step if it has one, `_terminar` creates a `continuar` pending step of **2 minutes** with that `cc` and answers 303 to `onix://entrar?a=<url del portal>/continuar?t=<pase>`.

3. iOS opens the app through the scheme. `appUrlOpen` checks that the protocol is `onix:`, that `a` is https and that its host is **the same as the page's** (it does not let itself be taken somewhere else), adds `v` (and deletes it from localStorage), closes Safari and navigates there.

4. `/continuar` computes `base64url(SHA-256(v))` and compares it with the stored `cc`. If it matches, it closes the pending step, creates the session **inside the WebView** and sends you to your Ónix with the signed entry. If not, it closes the pending step anyway.

If another app registered `onix://` and stole the link, it would be useless to it: it is missing `v`, which never left the app. And the pass lasts 2 minutes and is used up on the first try.

**Apple** is set up the same way (`/apple`, `response_mode=form_post`, `scope=name email`, the same `app`/`cc`). The client secret is an ES256 JWT signed with the .p8 key that lasts 10 minutes. The name only arrives the first time (in the `user` field), and the `id_token` is read without verifying its signature because it comes straight from Apple's token endpoint over TLS. The buttons only show up when their config exists; `/api/redes` tells each Ónix which ones to show.

## Connecting Google and Spotify from a customer's app

A customer does not get Google Cloud or Spotify credentials. They tap «Conectar» ("Connect") in their app and the permission is given with GAMZ's OAuth app, which lives in the portal. The refresh token **stays in the portal** (`conexiones` table); the customer's Ónix only gets short access tokens.

1. The customer's Ónix builds the link with `claves_cel.conexion_url(red)`: `<portal>/conectar/<red>?slug=...&t=<segundos>&f=<firma>`, with `f` = the first 32 hex of `HMAC-SHA256(portal_secreto, "conectar|red|slug|t")`. It is valid for 30 minutes.

2. `/conectar/<red>` checks the signature with that slug's secret (`conectar_valido`, constant-time comparison). If the browser already has a portal session for **another** account, 403. If not, it shows a screen that says which Ónix it is going to connect to (name and the half-hidden email, `an••••@dominio`). Without that screen, someone could send you THEIR link and, if you tapped Permitir (Allow), your email ended up connected to THEIR Ónix.

3. «Sí, es mi Ónix» ("Yes, it's my Ónix") leads to `/conectar/<red>/ir`, which sends you to Google (`gmail.readonly`, `calendar.readonly`, `access_type=offline`, `prompt=consent`) or to Spotify (reading and controlling playback, playlists and library, `show_dialog=true`) with a single-use `state` that says network and slug.

4. The return (`/google/vuelta` or `/spotify/vuelta`) exchanges the code for tokens and stores the refresh token in `conexiones` with the account's email. It ends on a «quedó conectado» ("it's connected") page with a button to the app; it does not redirect directly because on iPhone the permission was given in Safari, which does not have the app's session.

5. When the Ónix needs to read, it asks for `/api/conexion/token?red=...&token=<relay>` (the `relay:` token that Ónix introduces itself with, which the portal recomputes with HMAC). The portal refreshes with the refresh token, keeps the access token in memory and reuses it while it has more than 120 s left. If Google or Spotify answer 400 or 401 (the permission was revoked), it deletes the connection.

Spotify in development mode only allows 5 users added by hand, so connecting Spotify is only allowed for the slugs in `permitidos` in `secretos/spotify.json` (`spotify_permitido`); for everyone else, `/conectar/spotify` answers 403. To **search** for songs there is the `spotify_app` network: a `client_credentials` token from GAMZ's app, with nobody's account, that any customer can use to send the exact link of what they asked for. `/api/conexion/estado` tells each Ónix which buttons to show and `/api/conexion/quitar` disconnects (for Google it also revokes the token at `oauth2.googleapis.com/revoke`).

## Deleting the account

The App Store requires it (rule 5.1.1(v)) and it is in Tu cuenta › Eliminar cuenta (Your account › Delete account). Even if you already have a session, `POST /cuenta/eliminar` **checks again that it is you**: the password if you have one, a 2FA code if it is on, and if you have neither (you only signed in with Google), that you type your email. An error counts as an IP failure and an account failure. Then `eliminar_cuenta`:

1. If there is a Google refresh token, it revokes it at `oauth2.googleapis.com/revoke` (if that fails, it just logs it): your Ónix can no longer read your email even if someone had a copy.

2. If it has an Ónix, it removes its Google and Spotify connections (`quitar_conexion`).

3. It deletes its rows from `sesiones`, `codigos`, `pendientes`, `enlaces` and the account; with a slug, also its `conexiones` and its chats in `tg_chats`, and writes the slug into `slugs_retirados`.

4. In a thread: if it has a slug, **is not the owner** and is in `clientes`, it runs `clientes.py baja <slug> --borrar-datos`, passing it the slug through standard input (that is the confirmation `baja` asks for), up to 900 s. That turns off its services, removes its publication and does `userdel --remove`: the whole home folder goes away.

5. It sends an email saying it has been deleted (or that their Ónix is taking a bit longer, if the removal failed).

The owner's Ónix is never deleted from here: if the slug is the `dueno` one in `clientes.json`, only the portal account is deleted and the Ónix stays untouched.

## The owner's Ónix: vincular_dueno.py

The owner gets into HIS Ónix (the panel on 8443, not a customer one) with Google too. `nube/vincular_dueno.py` sets it up that way, as root, and it can be run again without problems:

1. It looks up the portal account by the email you pass it, or the one that signed in with Google and was left with the test slug, and gives it the owner's slug.

2. In `clientes.json` it writes the `dueno` entry (not `clientes`: that way it is not published, updated or removed along with the others) with its host and a new `portal_secreto` if it did not have one. The host is always the Tailscale name with 8443: in Cloudflare mode it takes it from `dominio_tailscale`, which `clientes.py mudar` saved before changing the domain.

3. In `/opt/onix-nube/nube.json` it sets `portal_url` (the portal's public one), `portal_secreto`, `slug`, `entrar_con_clave: true` and adds the email to `dueno_correos`. It writes it to a `.tmp` with 600 and the original file owner, and swaps it in with `os.replace` (atomic: there is never a half-written nube.json).

4. It restarts `onix-portal` and `onix-nube`.

With `entrar_con_clave`, `pagina_entrar()` shows the usual panel password plus «Continuar con Google»: the password still works in case the portal goes down. With `dueno_correos`, `sesion_del_portal_ok` rejects any signed entry for an email that is not on the list, even if the signature is good: if someone compromised the portal, they could not sign entries into your Ónix for another account.

## The email that goes out

`mandar_correo` uses `smtplib.SMTP_SSL` (TLS from the first byte, 20 s timeout) against the server and port in `correo.json`, by default Gmail at `smtp.gmail.com:465`, with a Google app password stored in the server's secrets folder (root only). An app password and not the account password: it can be revoked on its own and gives access to nothing else. If no email is configured, sign-up lets you in without verifying (nobody gets stuck) and writes it in the log. The emails are plain text:

| When | Subject |
| --- | --- |
| Sign-up and «Mandarme otro código» ("Send me another code") | «<código> es tu código de Ónix» ("<code> is your Ónix code") (the code in the subject: you see it in the notification) |
| Email verified | Bienvenido a Ónix (Welcome to Ónix) |
| Sign-up with an email that already had an account | Ya tienes cuenta de Ónix (You already have an Ónix account) (with the sign-in and forgot links) |
| I forgot my password | Tu contraseña de Ónix (Your Ónix password) (1-hour link) |
| Password change | Cambiaste tu contraseña de Ónix (You changed your Ónix password) |
| 2FA turned on or off | Activaste / Apagaste la verificación en dos pasos de Ónix (You turned on / turned off two-step verification for Ónix) |
| Account deleted | Tu cuenta de Ónix se eliminó (Your Ónix account was deleted) |
| `portal.py vincular <slug> <correo>` | Tu cuenta de Ónix (Your Ónix account) (48-hour link to set a password) |
| New request on onixpin.com (to `avisos_a()`) | Ónix: <nombre> pidió invitación (Ónix: <name> asked for an invitation) (with the command to invite them) |
| Comment on onixpin.com (to `avisos_a()`) | Ónix: comentario de <nombre> (Ónix: comment from <name>) |
| `clientes.py invitar <correo>` (sent by `clientes.py`, not the portal) | Ya tienes tu invitación a Ónix (You have your invitation to Ónix) (link to `/registro`) |

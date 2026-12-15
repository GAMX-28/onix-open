*[Español](../como-funciona/18-tunel-pc-nube.md)*

# The customers' PC-cloud tunnel

*Text from version 4.16 (October 25, 2026), checked on November 20 against 5.20: without Telegram, with the counts up to date and with every file name and function name checked in the code. What changed after that, up to 5.77, is in "From 4.16 to 5.24" and "From 5.25 to 5.77".*

In the owner's setup the cloud talks directly to his PC over Tailscale (its IP travels in the heartbeat, `ts_ip`). A customer's PC cannot be reached that way: the server belongs to GAMZ, with shared Tailscale it only works from the PC to the server and not the other way around, and with Cloudflare there is not even Tailscale. `nucleo/tunel_pc.py` (336 lines) gets around it: **the PC asks, the cloud answers**.

The PC asks its cloud all the time; the cloud never opens a connection to the PC. There are two routes: `GET /api/tunel/esperar?compu=pc` (waits up to 25 s) and `POST /api/tunel/respuesta`, both with the PC's token. 127.0.0.2 is "the PC" and 127.0.0.3 is "the other computer" (`RELAYS`). The rest of the code does not know there is a tunnel.

- **On the cloud**, `arrancar_relevo(puerto)` opens two tiny HTTP servers on 127.0.0.2 and 127.0.0.3 with the bridge's port. Whatever arrives there gets in a queue, and `pedir_a_la_pc` waits up to 170 s for the answer. If nobody picked up the request in 30 s, the PC is not asking: it answers 504 «Tu PC no contestó» ("Your PC did not answer").

- **On the PC**, `arrancar_en_pc` only runs on Windows, never on the cloud and never on the owner's PC (`nube_por_ssh()`). It asks nonstop with a 40 s timeout and handles each request in a thread: it runs it against its own bridge on 127.0.0.1 with its local token (up to 170 s) and returns status, type and body in base64. If it fails, it waits 5 s.

- **What travels through it**: seeing and controlling the screen, settings, the signature, updating, restarting, Git, the errands. Nothing new is left open: the PC goes out to its cloud as it already did with the heartbeat, and the relay only listens inside the server.

- **A customer's other computer** is a second Windows PC with `segunda_compu` in its config: it sends heartbeats as `segunda` and asks with `compu=segunda`. The owner's Mac does not use this tunnel: it is his stand-in over Tailscale.

## Settings get pulled too

For the same reason, what you change in the app cannot be pushed to a customer's PC. `claves_cel.traer_http` makes the PC pull it: the first time it asks for `/api/foto_pc` (what you already set in the app: settings and accounts) and after that, every round, `/api/pendientes_pc`. That endpoint takes the queue with an `os.replace` to `pendientes_pc.tomados` before reading it, so a change that arrives at that very moment is not lost or delivered twice. Passwords go only once and never come back. The second computer does not consume those changes: they belong to the main PC.

# Tu nube por Tor (5.99, 2 dic 2026)

El estudio completo (arquitectura, velocidad medida, límites, México, fases) está en el reporte «Ónix sobre Tor y
servicios onion» que se armó para la expo. Aquí va lo que ya está en el código y cómo se usa.

## Qué hay (fase 1)

- **Tu nube como servicio .onion v3** (`nube/PRENDER_TOR.command`, desde la Mac por SSH): instala `tor` en la nube si
  falta, apunta el .onion a un **oído propio de tu panel** (`127.0.0.1:8781`) y lo deja **solo con llave**
  (autorización de cliente, «restricted discovery»): quien no tiene una llave de `authorized_clients/` ni siquiera
  encuentra el servicio. La carpeta y la llave se crean antes de prender el servicio, así nunca se publica sin llave.
  Si el Tor de la nube trae el módulo `pow` prende también la defensa de prueba de trabajo; siempre, la defensa del
  punto de introducción y el tope de flujos. `SocksPort 0`: la nube no hace de proxy. Tres saltos del lado del servidor
  (nada de «single onion»). La configuración se arma aparte, se revisa como la revisa el servicio de Ubuntu y solo
  entonces se instala; si no queda ninguna llave válida no se prende (Tor lo publicaría abierto).
- **El oído del .onion en tu panel** (`nube/servidor.py`, solo el del puerto 8780): lo que llega por ahí se trata
  como de internet, no como tu red privada. Su «IP» es `onion` (nadie escoge otra con `X-Forwarded-For`) y solo pasa
  con `Authorization: Bearer` (tus compus); nada de entrar con clave, vincular, dar de alta un Pin, atajos, MCP ni
  descargas.
- **La llave de cada compu:** x25519, se hace en la Mac; a la nube solo viaja la pública y la privada se queda en
  `~/.onix-tor/llaves/onix.auth_private` (0600, fuera de Time Machine). No pasa por la pantalla ni por git. Volver a correr el script
  le hace una llave nueva a esa compu (la vieja deja de servir). `nucleo/permisos.py` y `nucleo/jarvis.py` la tratan
  como secreto (el asistente no la lee).
- **Las compus son solo clientes de Tor** (`nucleo/tor_local.py`): si la dirección de tu nube en
  `nube_conexion.json` es un .onion, Ónix arranca el `tor` instalado (Mac: `brew install tor`) con su carpeta
  `~/.onix-tor`, SOCKS en `127.0.0.1:9057` solo para .onion (`OnionTrafficOnly`), sin publicar nada, apagándose con
  Ónix y volviéndose a prender solo si se cae. Ninguna compu publica un .onion:
  uno por persona delataría cuándo está en línea (así encontraron al usuario de Ricochet en Alemania).
- **`nucleo/nube_segura.py`** le habla a un `http://<56 letras>.onion` por SOCKS5 con el nombre (lo resuelve Tor,
  nunca la compu), solo por el Tor de Ónix (9057). Cualquier dirección que termine en .onion, con o sin punto final y
  con cualquier esquema, va por Tor o no va: nunca llega al DNS. Sin Tor no sale nada (`TorApagado`): **nunca se cae sola
  a la ruta normal**. Los errores de Tor se dicen claro (por ejemplo «a esta compu le falta su llave de Tor»).
- **`TOR_MAC.command prender | apagar | estado`**: cambia la dirección de esta Mac entre la normal y el .onion (la
  normal queda en `url_normal`) y reinicia Ónix.

- **«Por Tor» en Mensajes (6.00):** `por_tor()` en `nube/servidor.py` dice que sí si la petición llegó por el oído
  del .onion o si viene del proxy de la misma máquina (cloudflared o Caddy, desde 127.0.0.1/::1) con
  `CF-IPCountry: T1`, el código que Cloudflare les pone a las salidas de Tor. **Necesita «IP Geolocation» prendido en
  Cloudflare** (Network › IP Geolocation del dominio); apagado, la cabecera no llega y la app nunca enseña «Por Tor».
  Directo desde otra IP la cabecera no cuenta (la pudo escribir quien pregunta). Es un indicador, no una protección:
  quien entra por Tailscale Serve (también llega desde 127.0.0.1) podría fingirlo para sí mismo. No se guarda en la
  base ni en el log; la app lo pregunta en `GET /app/red` (docs/MENSAJES.md).

## Cómo se prende (Mac)

```
cd ~/dev/onix
bash nube/PRENDER_TOR.command
brew install tor
bash TOR_MAC.command prender
```

Para regresar: `bash TOR_MAC.command apagar`.

## Lo que todavía no cubre (honesto)

- **Solo el camino compu → nube.** Lo que la nube le pide directo a tu compu (el puente del Pin) y el SSH siguen por
  Tailscale. Lo que la compu le pide a otros servicios (el portal de onixpin.com, Claude,
  Azure, avisos) sigue por la ruta normal, igual que lo que la nube le manda a Claude o Azure.
- **El iPhone y el Pin siguen por la ruta normal.** El iPhone necesita Orbot y un certificado HTTPS para el .onion
  (HARICA o DigiCert) para tener service worker, avisos y micrófono; falta probarlo en un equipo real. El Pin no corre
  Tor: saldría por la compu.
- **La nube sigue sabiendo qué cuenta escribe** (sesiones): eso lo cambia la fase 3 (envío sin sesión, buzones).
- **Tor oculta la ruta, no a la persona:** contra quien vigila los dos extremos, o un cel hackeado, no protege.
- Vanguards completos (complemento de Tor), un SOCKS por socket unix, quitar una compu sin dejar cero llaves y la PC
  con Windows (Tor Expert Bundle) quedan para después. La revisión independiente del 2 dic (A1, A2, M1-M5) está
  atendida; los puntos bajos que faltan van en la lista de pendientes.

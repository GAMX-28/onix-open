*[English](../how-it-works/18-tunel-pc-nube.md)*

# El túnel PC-nube de los clientes

*Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77».*

En la instalación del dueño la nube le habla directo a su PC por Tailscale (su IP viaja en el latido, `ts_ip`). La PC de un cliente no se puede alcanzar así: el servidor es de GAMZ, con Tailscale compartido solo funciona de la PC hacia el servidor y no al revés, y con Cloudflare ni siquiera hay Tailscale. `nucleo/tunel_pc.py` (336 líneas) le da la vuelta: **la PC pregunta, la nube contesta**.

La PC le pregunta a su nube todo el tiempo; la nube nunca abre conexión hacia la PC. Son dos rutas: `GET /api/tunel/esperar?compu=pc` (espera hasta 25 s) y `POST /api/tunel/respuesta`, las dos con el token de la PC. 127.0.0.2 es «la PC» y 127.0.0.3 «la otra compu» (`RELAYS`). El resto del código no sabe que hay túnel.

- **En la nube**, `arrancar_relevo(puerto)` abre dos servidores HTTP chiquitos en 127.0.0.2 y 127.0.0.3 con el puerto del puente. Lo que llega ahí se forma en una cola y `pedir_a_la_pc` espera la respuesta hasta 170 s. Si nadie recogió el pedido en 30 s, la PC no está preguntando: contesta 504 «Tu PC no contestó».

- **En la PC**, `arrancar_en_pc` corre solo en Windows, nunca en la nube y nunca en la PC del dueño (`nube_por_ssh()`). Pregunta sin parar con timeout de 40 s y atiende cada pedido en un hilo: lo hace contra su propio puente en 127.0.0.1 con su token local (hasta 170 s) y devuelve estado, tipo y cuerpo en base64. Si falla, espera 5 s.

- **Qué viaja por ahí**: ver y manejar la pantalla, los ajustes, la firma, actualizar, reiniciar, Git, los encargos. Nada nuevo queda abierto: la PC sale hacia su nube como ya hacía con el latido, y el relevo solo escucha dentro del servidor.

- **La otra compu de un cliente** es una segunda PC con Windows y `segunda_compu` en su config: late como `segunda` y pregunta con `compu=segunda`. La Mac del dueño no usa este túnel: es su relevo por Tailscale.

## Los ajustes también van de jalón

Por lo mismo, lo que cambias en la app no se le puede empujar a la PC de un cliente. `claves_cel.traer_http` hace que la PC lo traiga: la primera vez pide `/api/foto_pc` (lo que ya pusiste en la app: ajustes y cuentas) y después, cada vuelta, `/api/pendientes_pc`. Ese endpoint toma la cola con un `os.replace` a `pendientes_pc.tomados` antes de leerla, para que un cambio que llegue en ese instante no se pierda ni se entregue dos veces. Las claves van una sola vez y nunca regresan. La segunda compu no se come esos cambios: son de la PC principal.

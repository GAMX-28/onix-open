*[English](../how-it-works/27-reglas.md)*

# Reglas que no se rompen

*Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77».*

Estas reglas están en el código, no solo en las instrucciones de Claude: aunque el modelo se equivoque, el código no lo deja pasar.

- **Permisos por lista de lo permitido** (`nucleo/permisos.py`). Pasa sin preguntar solo lo que se sabe inofensivo: abrir cosas, música, volumen, leer, buscar, mandar WhatsApp, escribir en sus carpetas. Lo sensible pide Permitir / Negar: borrar, escribir fuera de esas carpetas, cerrar procesos del sistema, cambiar el registro o el sistema, mandar datos fuera y dinero. Si la revisión falla, pregunta. Sin respuesta en 5 minutos es «no».

- **Secretos.** Archivos con llaves (.env, .pem...) solo con permiso. La contraseña de Gmail, el token de Hugging Face y las contraseñas de cuentas nuevas van al Administrador de credenciales de Windows, nunca a config.json. Los archivos con llaves se pasan entre aparatos solo por Taildrop (Tailscale), nunca por chat ni correo: ningún script los sube (SUBIR_A_NUBE, SUBIR_A_CLIENTES, SUBIR_A_GITHUB y `clientes.py` los excluyen y se detienen si se cuela uno) y el portal guarda los suyos en /opt/onix/secretos, solo root.

- **Ningún puerto TCP abierto a internet.** Lo único que recibe conexiones de afuera es UDP 51820 de WireGuard (no contesta ni un paquete sin la llave de un Pin dado de alta). Lo público (onixpin.com, el portal y las apps de los clientes) entra por Cloudflare Tunnel, que `cloudflared` abre desde el servidor. Tu app, tu panel, el escritorio, SSH, el Walkie y los relevos del túnel PC-nube solo se alcanzan adentro o por Tailscale. Ojo: en tu nube `servidor.py` y el puente escuchan en todas las interfaces; lo que los cierra es el firewall (Oracle e iptables), no la dirección en la que escuchan.

- **Solo con invitación.** Una cuenta nueva solo crea su Ónix si su correo está en `secretos/invitados.json` (`invitado()`): cada Ónix es un usuario de Linux, dos servicios y, si se presta, la llave de Claude de GAMZ. Pedir la invitación en onixpin.com no da acceso a nada: solo deja una fila y un aviso.

- **Ningún correo personal en el código ni en las páginas.** Las páginas enseñan hola@onixpin.com (`CONTACTO`); a dónde llegan los avisos se lee de `secretos/correo.json` (`avisos_a()`).

- **Tokens nunca en pantalla.** El token del Pin, el de la nube y la clave del MCP no se enseñan en ninguna página ni se mandan por chat: `vincular.py` lo guarda sin imprimirlo, la app escribe claves que nunca regresan (`claves_cel.py`), el instalador lo recibe en un archivo que solo tu usuario lee.

- **Ninguna llave sale sin cifrar.** Por http solo a una IP de Tailscale, y `nube_segura.py` revisa desde qué IP sale la conexión antes de mandar un byte; si Tailscale está apagado, se corta ahí. El Pin no manda nada a 10.77.0.1 si el túnel no está arriba.

- **Un Pin entra al túnel solo con un código** de la app, y la nube no da de alta ni cambia llaves sin código. La huella se compara a ojo; si no coincide, la llave se revoca para siempre.

- **Cada cliente en su propio usuario de Linux**, con su carpeta en 700 y sus servicios sin privilegios nuevos: uno no puede leer lo del otro, y el Walkie solo da las notas de quien las mandó o a quien van.

- **El portal nunca pasa contraseñas** a las Ónix de los clientes: firma una sesión de 5 minutos que sirve una vez. Las contraseñas se guardan con scrypt (N = 2^17, r = 8, p = 1), se revisan contra las filtradas de Have I Been Pwned sin mandar la contraseña (solo los primeros 5 caracteres de su SHA-1) y los códigos por correo se guardan como HMAC, nunca en claro. Ocho fallos en 15 minutos frenan a esa IP, y cada cuenta se frena sola al quinto error seguido (1, 5 y 15 minutos). Ni el registro ni «Olvidé mi contraseña» dicen si un correo ya tiene cuenta.

- **Face ID cada vez.** La app de iPhone guarda la sesión, pero cada vez que se va al fondo o se cierra pide Face ID al volver, sin minuto de gracia, y en el selector de apps solo enseña los ojos. Borrar la cuenta pide la contraseña (o Google) otra vez y nunca borra la Ónix del dueño.

- **Dinero.** Ónix arma una compra hasta la pantalla de pago y te avisa. Nunca guarda tarjetas, nunca las escribe y nunca le da clic a pagar.


- **Ónix no se edita a sí mismo**, ni tus ajustes de Claude Code, ni carpetas .git, sin tu permiso. Actualizarse es la excepción, y solo con tu botón: copia el zip encima sin tocar config.json, contactos.json ni nube_conexion.json.

- **Nada inventado.** Para registrarse usa solo tus datos de Ajustes › Compras › Tus datos; si falta uno, te lo pregunta.

- **Tu voz se queda en tu PC.** El nombre (Vosk), la confirmación y la transcripción (Whisper) corren local. Solo lo que no es un comando directo se manda a Claude. En la nube el audio va a Groq solo para transcribirlo.

- **El puente solo responde con token.** Cada llamada al puerto 8766 lleva X-Onix-Token y solo funciona dentro de tu red, o con la llave del túnel desde la IP de ese Pin. Las dos excepciones: `/pin/hola`, que solo contesta `{"onix":1}`, y `/pin/vincular`, que pide el código de 6 números de la app.

- **Atiende una sola compu a la vez.** Tu PC si late; si no, tu otra compu; si ninguna, la nube. Así nunca te contestan dos.

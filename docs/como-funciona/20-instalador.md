*[English](../how-it-works/20-instalador.md)*

# El instalador personalizado

*Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77».*

`instalador/onix.iss` (Inno Setup) arma `OnixSetup.exe` desde una copia limpia del código: se instala en `%LOCALAPPDATA%\Onix` con `PrivilegesRequired=lowest` (sin pedir administrador), corre `instalar.ps1` (Python 3.12 con winget si falta, el entorno, las librerías, el modelo de Vosk, Whisper, los hooks de Claude Code y el conector MCP), pide una sola vez abrir en el firewall el TCP 8766 (el puente, para el Pin) y el UDP 8769 («¿dónde está Ónix?») solo en perfiles privado y de dominio, y deja a Ónix arrancando con Windows. Si dices que no al firewall, el Pin igual la encuentra, pero tarda más.

La gracia está en el nombre del archivo. Un instalador firmado no se puede modificar por cliente sin romper la firma, pero su nombre sí se puede cambiar al descargarlo:

1. En la app, «Agregar tu PC» llama `POST /app/vincular` con `{"instalador": true}`. El servidor hace un código de 6 números (`secrets.randbelow`) que dura **una hora** con instalador (15 minutos si solo pides el código) y sirve una vez. Contesta el código como `482 913`, la dirección y `/descargar/OnixSetup_<código>_<dirección en hex>.exe`.

2. `GET` de esa ruta (regex `OnixSetup_\d{6}_[0-9a-f]{6,200}\.exe`) manda el mismo `OnixSetup.exe` de siempre con `Content-Disposition: attachment; filename="<ese nombre>"`.

3. Al instalar, `CurStepChanged` en `onix.iss` lee su propio nombre, decodifica el hex y deja `conectar_pendiente.json`.

4. `instalar.ps1` lo ve (si todavía no hay `nube_conexion.json`), corre `vincular.py <dirección> <código>` y lo borra.

5. La PC manda `POST /vincular` con el código. `_vincular` solo acepta 6 dígitos, lo saca del diccionario (un solo uso) y revisa que no haya vencido. Si es bueno contesta `{"ok": true, "url", "token"}` y eso queda en `nube_conexion.json`, legible solo por tu usuario. El token nunca sale en pantalla.

Contra quien adivina: 8 códigos malos en 10 minutos frenan a esa IP, cada error tarda 1 s, y si en esos 10 minutos se juntan 30 errores de cualquier IP se **tiran todos los códigos vivos**: con un millón de combinaciones y pocos intentos no se puede barrer el espacio. Un `OnixSetup.exe` a secas pregunta la dirección y el código como antes.

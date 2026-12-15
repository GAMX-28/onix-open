# El canal de actualizaciones

^ Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77».

Todo gira alrededor de un número: `VERSION = "5.77"` en `app.py` (la versión al 27 de noviembre de 2026). Las versiones nuevas viajan como `onix-actualizacion.zip` (solo código, nada de nadie) y se instalan con un botón.

[[pasos Una versión nueva, de la Mac del dueño a la PC de un cliente | SUBIR_A_CLIENTES: arma el zip con VERSION, sin claves, y lo firma | Su nube: `/descargar/hay` y el zip | La PC baja: cada media hora o al tocar Actualizar | Instala: `aplicar_actualizacion.py`, por fuera de Ónix | Vuelve: «Ya volví»]]

|: 66 123 286
| Paso | Dónde | Qué pasa |
| Armar | `SUBIR_A_CLIENTES.command` | De la misma lista de Git saca la de las PC: sin `nube/`, `app_cel/`, `pruebas/`, `instalador/`, `lanzador/`, `docs/`, logs, `SUBIR_A_GITHUB.bat`, `CONSTRUIR_*.bat` ni `marca/gamz-*`, todo bajo `onix/` en el zip. Lee VERSION de `app.py` y lo deja con 644 en `/opt/onix/descargas` (de donde lo sirve la nube de cada cliente) y, si existe, en `/opt/onix-nube/descargas` (la del dueño). |
| Avisar | `/descargar/hay` | Si hay instalador y la VERSION que trae el zip (`_version_zip`: abre el zip, busca `onix/app.py` y la saca con regex; se recuerda por `mtime`). |
| Bajar | `nucleo/actualizar.py bajar_de_la_nube` | Solo en Windows. Cada media hora (`_vigilar_actualizaciones` da una vuelta por minuto y en la 1, 31, 61...) y al tocar Actualizar. Compara versiones como números; baja a un `.bajando` en trozos de 1 MB (timeout 600 s) y lo renombra con `os.replace` solo si la versión de adentro cuadra. |
| Avisar en la PC | `app.py _vigilar_actualizaciones` | Cada minuto mira si el zip cambió. Si trae versión nueva, la isla enseña el botón y a la app llega el aviso «Hay una versión nueva de Ónix» (una vez por versión). |
| Instalar | `actualizar_ahora` → `aplicar_actualizacion.py` | Saca del zip nuevo su propio `aplicar_actualizacion.py` y lo corre por fuera de Ónix con el pythonw de Ónix (no PowerShell: McAfee y otros antivirus lo bloquean). Espera a que Ónix se cierre, copia encima sin tocar `config.json`, `contactos.json`, `nube_conexion.json`, `.venv` ni modelos, corre pip y vuelve a abrir. Todo en `actualizacion.log`. |
| «Ya volví» | `app.py _avisar_que_volvi` | Antes de cerrarse deja `actualizando.json`. Al abrir, si la marca tiene menos de 3 horas, dice «Ya volví, actualizada a la versión X» o, si sigue igual, que no se instaló. |

> **Límites del canal.** El zip no va firmado: la PC solo revisa que la VERSION de adentro sea la anunciada, lo que detecta una descarga cortada pero no un zip alterado. Su integridad depende del TLS hasta la nube y de que el servidor no esté comprometido. Además `/descargar/*` no pide token ni galleta: con los clientes en `<slug>.onixpin.com`, cualquiera que conozca esa dirección puede bajar el instalador y el zip. No traen claves ni datos de nadie (`SUBIR_A_CLIENTES` los filtra), pero sí todo el código de la PC.

Desde la app, Ajustes › Actualización de software enseña la versión de tu nube, la más nueva para tus compus, la de tu PC y la de tu otra compu (vienen en los latidos), con un botón cada una (`/app/actualizar_pc`, con `compu: segunda` para la otra) y el firmware del Pin. Si todo falla, la guía «Actualizar Ónix en tu PC» trae un comando de una línea: `/descargar/actualizar.py` es un script que el servidor arma con su propia dirección, baja el zip a `%LOCALAPPDATA%`, saca `aplicar_actualizacion.py` a una carpeta temporal y lo corre con `runpy` usando el Python de Ónix. `/descargar/actualizar.ps1` hace lo mismo para quien sí pueda usar PowerShell (con `$ProgressPreference='SilentlyContinue'`, porque con la barra de progreso PowerShell 5 baja lentísimo).

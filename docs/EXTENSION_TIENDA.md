# La extensión de Ónix en la Chrome Web Store

Con la extensión en la tienda, la gente la agrega con un clic («Agregar a Chrome») en vez de cargar la carpeta a
mano. Va como **no listada**: no sale en búsquedas, solo entra quien tenga el enlace. Sirve en Chrome, Brave y Edge.

## Qué hay aquí

- `docs/extension_tienda/onix-extension-<versión>.zip`: lo que se sube. Se rehace con `python3 nube/EMPAQUETAR_EXTENSION.py`.
- `docs/extension_tienda/icono-128.png`: ícono de la ficha.
- `docs/extension_tienda/promo-440x280.png`: imagen pequeña de promoción.
- Falta una captura de 1280×800 (la tienda pide al menos una): Chrome con una página abierta mientras Ónix la
  maneja, con la isla visible. Tómala en tu compu.

## Pasos (una sola vez)

1. Entra a https://chrome.google.com/webstore/devconsole con la cuenta de hola@onixpin.com y paga el registro
   (5 dólares, un solo pago).
2. «Nuevo elemento», sube el zip.
3. Llena la ficha con los textos de abajo, sube el ícono, la imagen de promoción y la captura.
4. En «Privacidad» pega las justificaciones de abajo y el enlace del aviso: https://onixpin.com/privacidad
5. En «Distribución» escoge **No listada** y todos los países.
6. «Enviar a revisión». Por el permiso de depuración puede tardar de unos días a un par de semanas.
7. Cuando la aprueben, copia el enlace de la ficha y ponlo en `TIENDA_EXTENSION` de `app_cel/src/guias.jsx`;
   se vuelve a armar la app y la guía queda en un solo botón.

Cada versión nueva: sube el número en `extension/manifest.json`, corre el empaquetador y sube el zip en la misma ficha.

## Ficha

**Nombre:** Ónix

**Resumen (hasta 132 caracteres):**
Ónix maneja tu navegador: abre páginas, lee, da clic y escribe mientras lo ves. Solo habla con Ónix en tu propia compu.

**Descripción:**
Ónix es un asistente personal que vive en tu computadora. Esta extensión le deja usar tu navegador por ti: cuando le
pides «busca la cartelera», «llena este formulario» o «compara estos precios», abre la página en tu ventana, la lee,
da clic y escribe mientras tú lo ves.

Cómo funciona:
- La extensión solo le manda información al programa Ónix instalado en tu misma computadora (127.0.0.1). No tiene
  servidores propios ni manda nada a terceros.
- No hace nada por su cuenta: solo actúa cuando tú le pides algo a Ónix.
- Antes de pagar, mandar o borrar algo, Ónix te pregunta.
- Sin el programa Ónix instalado, la extensión no hace nada. Ónix se consigue en onixpin.com.

**Categoría:** Productividad. **Idioma:** Español.

## Privacidad (pestaña «Prácticas de privacidad»)

**Propósito único:** dejar que el asistente Ónix, instalado en la computadora del usuario, maneje el navegador a
petición del usuario (abrir páginas, leerlas, dar clic y escribir).

**Justificación de cada permiso:**
- `debugger`: es la forma de dar clics y teclear como lo haría el usuario en la pestaña que Ónix está manejando (los
  sitios modernos ignoran los clics simulados con scripts). Solo se adjunta a la pestaña en la que el usuario pidió
  trabajar y Chrome muestra su aviso de depuración mientras dura.
- `scripting`: leer el contenido visible de la página (texto, botones, campos) para que Ónix sepa dónde dar clic y
  pueda contestarle al usuario lo que hay en ella.
- `tabs`: saber cuál es la pestaña activa, abrir la página que el usuario pidió y cambiar o cerrar pestañas cuando
  lo pide.
- `alarms`: mantener viva la conexión local con Ónix (un latido cada 30 segundos), porque el service worker se
  duerme.
- Permiso de host `<all_urls>`: el usuario puede pedirle a Ónix que trabaje en cualquier sitio; no se puede saber de
  antemano cuáles.

**Código remoto:** no usa. Todo el código va dentro del paquete.

**Uso de datos:** el contenido de la página que el usuario pide manejar se manda únicamente al programa Ónix en la
misma computadora (ws://127.0.0.1). Cuando el usuario pide el PDF de un Google Doc que tiene abierto, la extensión lo
descarga de docs.google.com con la sesión del usuario y se lo pasa a Ónix en la misma computadora. La extensión no recolecta ni transmite datos a servidores, no vende datos y no
los usa para nada distinto a su propósito único. Marca las tres casillas de cumplimiento.

**Aviso de privacidad:** https://onixpin.com/privacidad

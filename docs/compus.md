# Tus compus (4.58, sin Tailscale desde la 4.63)

Ónix ya no asume «una PC y una Mac de relevo». Puedes tener las compus que quieras (PC, Mac mini, MacBook…),
todas con el mismo Ónix y una sola nube.

## Cómo era antes

- La PC (Windows, `segunda_compu: false`) latía siempre como `pc` en la nube (`/api/latido`).
- La Mac (`segunda_compu: true`, el default en macOS) era relevo: preguntaba `/api/pc` y solo latía como `pc` si
  nadie más lo había hecho en 45 s; si no, latía como `segunda`. Sus alarmas sonaban solo mientras era relevo
  (`R.PUEDE_SONAR = _subidor._atiendo`).
- La nube (`nube_onix.py`) atiende cuando el latido `pc` tiene más de 60 s, y le pasa la app, el Pin y el Atajo a la
  IP de Tailscale del latido `pc` (`pin._pc_por_tailscale`). La «otra compu» salía del latido `segunda` (`pin._compus`).
- Solo cabían dos: dos Macs se pisaban el lugar `segunda`.

## Cómo es ahora

- **Registro.** Cada instalación tiene un id estable en `~/.onix/compu.json` (`nucleo/compus.py`). Cada 15 s le manda a
  la nube `POST /api/compu` con su nombre, sistema, versión, IP de Tailscale, si tiene el Pin cerca y qué puede hacer
  (ffmpeg, Whisper, GPU, WhatsApp). La nube las guarda en la tabla `compus` (máximo 20).
- **Quién atiende.** La nube decide: la primera prendida (latió hace menos de 45 s) en el orden que pongas en la app.
  Para las que no acomodaste: Windows primero y luego por antigüedad, o sea, igual que antes (PC y luego Mac). La
  respuesta de `/api/compu` le dice a cada una si atiende.
  - La que atiende late como `pc` (con `compu_id` y `nombre`), así la app, el Pin, el Atajo y la nube le llegan sin
    cambiar nada más. Es la única que suena alarmas y recordatorios (`Subidor.puede_sonar`).
  - Las demás latén como `segunda` (para el Pin y las versiones viejas) y quedan de relevo en orden.
  - Con todas apagadas, la nube, como siempre.
  - Una compu dormida que despierta sola (el mantenimiento de Windows, Power Nap) y que nadie toca no late ni suena
    hasta que alguien la usa o lleva 10 min despierta (5.92, `Subidor._dormida_sin_nadie`). La nube no cuenta un latido
    marcado `dormida`.
- **Compatibilidad.** Si una compu habla con una nube vieja (sin `/api/compu`, 404), sigue la regla de antes. Si tu PC
  trae Ónix viejo (late como `pc` sin `compu_id`), la nube la deja atender como antes hasta que se actualice. Los
  clientes (Rodrigo) siguen igual: su PC principal es la primera Windows que se registró.
- **Avisos de todas.** En la nube, Inicio junta los avisos, permisos y alarmas sonando de todas las compus prendidas y
  los de la nube misma. Su id lleva `<compu>~` y el toque de un botón (Permitir, Ya, 10 min más, un botón de un aviso)
  le llega a la compu que lo creó.
- **Lo pesado.** En la app escoges quién resume grabaciones (auto: la primera Mac prendida, si no la nube) y quién edita
  proyectos (auto: la que atiende y luego las demás; nunca la nube).
- **Órdenes a una compu.** Jarvis: `en_tu_compu` acepta `compu` («hazlo en la Mac mini»), desde la nube o desde otra
  compu (por Tailscale con la llave de la casa). La herramienta `compus` dice cuáles hay y quién atiende.
- **Reiniciar / Actualizar / Quitar** desde la app: la nube lo apunta y se lo entrega a esa compu en su siguiente
  latido (15 s), aunque no le llegue por Tailscale. Actualizar: Windows con su zip firmado de siempre; Mac con
  `git fetch` + `merge --ff-only` (si hay cambios tuyos a medio hacer, no los pisa) y reinicio.

## Clientes sin Tailscale (4.63)

Los clientes (portal en onixpin.com, `nube/clientes.py`) no tienen Tailscale. Todo lo de «Tus compus» les funciona igual
y con las compus que quieran:

- **Túnel por compu.** Cada compu (Windows o Mac) abre su propio túnel hacia su nube (`nucleo/tunel_pc.py`): pregunta
  todo el tiempo «¿hay algo para mí?» con su id y contesta. En la nube cada compu tiene su dirección de relevo
  (`127.77.x.y`, solo adentro del servidor). La app, Inicio, Proyectos, la pantalla, reiniciar y actualizar le llegan
  por ahí. Las compus con Ónix viejo siguen con «pc»/«segunda» (`127.0.0.2/3`).
- **El dueño.** Si su nube le llega directo por Tailscale, usa eso; si no le llega (o si algún día quita Tailscale), usa
  el túnel. En la nube del dueño el puente escucha en todas las direcciones, así que su relevo va en el puerto del
  puente + 13 (8779).
- **Token por compu.** Al vincularse, cada compu recibe su propio token (`c_…`, guardado en la nube solo como hash).
  Con él late, sube, y abre su túnel; no puede leer ni cambiar la lista de compus ni los ajustes compartidos, y solo
  habla por sí misma. «Quitar» lo borra al instante. Las compus vinculadas antes de la 4.63 siguen con el token de la
  nube (para cortarlas hay que cambiarlo con `CAMBIAR_TOKEN`).
- **Aislamiento.** Cada cliente tiene su servidor, su base y sus tokens: un código o un token de un cliente no sirve en
  la nube de otro, y cada nube solo alcanza los túneles que entraron con sus tokens.
- **Instalar sin nada técnico.**
  - Windows: el instalador que ya tenían los clientes (`OnixSetup_<código>_<dirección>.exe`, ya viene conectado y
    sirve una hora). La app lo da en Tus compus › Agregar › Windows.
  - Mac: `curl -fsSL https://<su dirección>/descargar/mac.sh | bash -s <código>`. Baja su propio Python (sin Homebrew),
    Ónix desde su nube (el mismo zip que reciben sus compus), la conecta con el código y la deja abriendo sola. Sin
    git, gh ni Tailscale. Se actualiza con ese mismo zip firmado (Tus compus › Actualizar).

### Para dársela a un cliente (la guía corta)

1. En tu cel abre tu Ónix y ve a **Ajustes › Tus compus › Agregar**.
2. Escoge **Mac** o **Windows**.
3. **Mac:** en la Mac abre la app **Terminal**, pega el comando que te da la app y dale Enter.
   **Windows:** abre tu Ónix en esa PC (la misma dirección del cel), toca **Bajar el instalador**, ábrelo y dale
   Siguiente hasta Terminar (si sale «Windows protegió su PC»: «Más información» › «Ejecutar de todas formas»).
4. Espera unos minutos. Cuando te pida permiso para el micrófono, dale **Permitir**.
5. Listo: tu compu aparece en **Tus compus**. Si tienes varias, ahí escoges cuál te contesta primero.

## Agregar una compu

1. App › Ajustes › Tus compus › Agregar. Da un código de 6 números (un solo uso, 10 min; el instalador de Windows,
   una hora) y el comando ya armado.
2. Tailscale ya no hace falta (si está, se usa).
3. Mac: en la Terminal, el comando que da la app (`curl … /descargar/mac.sh | bash -s <código>`: instala en
   `~/Onix` sin git ni Homebrew). Para programar en esa Mac, la app también da la versión con GitHub (clona
   `~/dev/onix`, corre `INSTALAR_MAC.command` y `VINCULAR_COMPU.command <dirección> <código>`; si el repo es privado,
   antes `gh auth login`). Windows: el instalador ya conectado de la app, o `VINCULAR_COMPU.bat <dirección> <código>`
   si ya está instalada.
4. `vincular.py` guarda la dirección y el token (`nube_conexion.json`, 600) y junta en `config.json` tus ajustes
   compartidos: avisos, Pushover, ntfy, push de la app, Canvas, llamadas, tu nombre, voz, módulos, la llave y el
   puerto del Pin y la conexión a tu nube. Ya no hace falta `TRAER_AJUSTES_DE_LA_PC` ni pasar el config por Taildrop.
5. Aparece sola en la lista. Muévela si quieres que atienda primero.

**De dónde salen los ajustes compartidos:** la compu principal (`segunda_compu: false`) los sube con su latido cuando
cambian (o cada 6 h) a la nube (`compartido.ajustes_compus`, solo con el token). Viajan por https o por Tailscale y no
pasan por el chat ni por ningún log. Lo de cada compu (posición de la isla, micrófono, Wi-Fi del Pin) no viaja.

**Quitar** saca la compu del orden (no atiende ni suena) y, si se vinculó con la 4.63 o más nueva, borra su token: ya
no entra a tu nube. Las vinculadas antes siguen con el token de la nube: si la vendiste o se perdió, cambia el token
(`nube/CAMBIAR_TOKEN.bat`) y vuelve a vincular las demás.

## Pendiente

- Ya no aplica lo de «una compu de cliente con `segunda_compu` primera en el orden no recibe la app»: desde la 4.63
  cada compu tiene su túnel y la nube va al de la que atiende.
- El zip de Mac de `mac.sh` se confía por https (es el mismo servidor que da el guion); las actualizaciones después sí
  revisan la firma Ed25519.

// El paso a paso de cada cosa que se saca en otra página (Pushover, Gmail, tu Claude…), justo donde la
// pegas: cada paso trae el botón que abre la página exacta, para que nadie tenga que adivinar a dónde ir.
import { useState } from "react";
import { useAviso, Ico } from "./ui.jsx";

const UA = typeof navigator !== "undefined" ? navigator.userAgent : "";
export const ES_IPHONE = /iPhone|iPad|iPod/.test(UA);
export const ES_ANDROID = /Android/.test(UA);
export const ES_WINDOWS = /Windows/.test(UA);
export const ES_MAC = /Macintosh/.test(UA) && !ES_IPHONE;
export const EN_COMPU = ES_WINDOWS || ES_MAC;
// la app de iPhone (Xcode/TestFlight): la misma app adentro de una nativa, se reconoce por su agente
export const EN_APP_NATIVA = /OnixApp/.test(UA);
export const COMO_APP = typeof window !== "undefined" && (EN_APP_NATIVA ||
  window.navigator.standalone === true || (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches));

// La página de la extensión en la Chrome Web Store. Vacía mientras Google la revisa: con ella la guía es un solo
// botón «Agregar a Chrome»; sin ella, los pasos a mano (docs/EXTENSION_TIENDA.md).
const TIENDA_EXTENSION = "";

// la tienda que le toca a este dispositivo
const tienda = (ios, android, nombre) => ES_ANDROID ? [`Bajar ${nombre} de Play Store`, android] : [`Bajar ${nombre} del App Store`, ios];

const G = {
  pushover: {
    titulo: "Cómo sacar las llaves de Pushover",
    intro: "Pushover hace que tus alarmas suenen aunque tengas el cel en silencio. Son 5 minutos. Es gratis 30 días y luego es un solo pago de unos 5 dólares (no es mensual).",
    pasos: [
      { t: "Baja la app de Pushover en tu iPhone.", ir: tienda("https://apps.apple.com/app/pushover-notifications/id506088175", "https://play.google.com/store/apps/details?id=net.superblock.pushover", "Pushover") },
      { t: "Ábrela y toca «Create Account». Pon tu correo y una contraseña, y confirma el correo que te llega.", ir: ["Crear cuenta en la página", "https://pushover.net/signup"] },
      { t: "Ya dentro de la app, permítele mandar notificaciones (toca «Permitir») y ponle un nombre a tu dispositivo, por ejemplo «iphone». Con eso queda registrado." },
      { t: "Abre pushover.net e inicia sesión. Arriba a la derecha dice «Your User Key» con 30 letras: cópialas y pégalas en «User Key».", ir: ["Abrir pushover.net", "https://pushover.net/login"] },
      { t: "Ahora abre «Create an Application». En «Name» pon Ónix, palomea que aceptas los términos y toca «Create Application». Te sale «API Token/Key»: cópialo y pégalo en «API Token».", ir: ["Abrir Create an Application", "https://pushover.net/apps/build"] },
    ],
    fin: "Con las dos puestas ya quedó. La próxima alarma te suena en el iPhone.",
  },
  gmail: {
    titulo: "Cómo sacar la contraseña de app de Gmail",
    intro: "No es tu contraseña normal: es una de 16 letras que solo sirve para leer tus correos. Google solo la deja crear si tienes la verificación en dos pasos.",
    pasos: [
      { t: "Prende la verificación en dos pasos de tu cuenta de Google (si ya la tienes, sáltate esto).", ir: ["Abrir verificación en dos pasos", "https://myaccount.google.com/signinoptions/twosv"] },
      { t: "Abre «Contraseñas de aplicaciones». Te pide tu contraseña de Google otra vez.", ir: ["Abrir contraseñas de aplicaciones", "https://myaccount.google.com/apppasswords"] },
      { t: "Donde dice «Nombre de la app» escribe Ónix y toca «Crear»." },
      { t: "Te enseña 16 letras en cuatro grupos. Cópialas y pégalas en «Contraseña de app» (con o sin espacios, da igual)." },
      { t: "En «Tu correo» pon tu Gmail completo." },
    ],
  },
  calendario: {
    titulo: "Cómo sacar el enlace de tu calendario",
    intro: "Es un enlace privado que deja leer tu Google Calendar. Se saca más fácil desde una compu.",
    pasos: [
      { t: "Abre la configuración de Google Calendar (en el cel ábrelo en Safari y pide «Versión de escritorio» en el botón aA).", ir: ["Abrir configuración de Calendar", "https://calendar.google.com/calendar/r/settings"] },
      { t: "A la izquierda, en «Configuración de mis calendarios», toca tu nombre." },
      { t: "Baja hasta «Integrar el calendario». En «Dirección secreta en formato iCal» toca copiar y pégala aquí." },
    ],
  },
  canvas: {
    titulo: "Cómo sacar el calendario de Canvas",
    pasos: [
      { t: "Entra a tu Canvas desde una compu y abre «Calendario» en la barra de la izquierda." },
      { t: "Abajo a la derecha toca «Feed del calendario» y copia el enlace que sale." },
      { t: "Pégalo aquí. Desde ese momento te avisa un día antes de cada entrega." },
    ],
  },
  spotify: {
    titulo: "Cómo sacar el Client ID de Spotify",
    intro: "Es para que tu asistente ponga música en tu cuenta. Se hace una vez.",
    pasos: [
      { t: "Abre el panel de desarrolladores de Spotify e inicia sesión con tu cuenta de siempre.", ir: ["Abrir Spotify for Developers", "https://developer.spotify.com/dashboard"] },
      { t: "Toca «Create app». Nombre: el de tu asistente. Descripción: cualquier texto." },
      { t: "En «Redirect URIs» pega esta dirección y toca «Add»:", copiar: "http://127.0.0.1:8765/spotify" },
      { t: "Palomea «Web API», acepta los términos y toca «Save»." },
      { t: "Entra a «Settings» de tu app, copia el «Client ID» y pégalo aquí. Luego dile a tu asistente «conecta Spotify» y te manda el enlace para entrar." },
    ],
  },
  claude: {
    titulo: "Cómo conectar tu Claude Pro",
    intro: "Así tu asistente piensa con tu plan de Claude Pro o Max, sin cobrarte nada aparte. Se hace una vez desde una compu (el token dura un año).",
    pasos: [
      ES_MAC
        ? { t: "En tu Mac abre «Terminal» (Cmd + Espacio, escribe Terminal y Enter), pega esto y dale Enter. Instala Claude Code:", copiar: "curl -fsSL https://claude.ai/install.sh | bash" }
        : { t: "En tu PC toca el botón de Windows, escribe PowerShell y dale Enter. Pega esto (clic derecho pega) y dale Enter. Instala Claude Code:", copiar: "irm https://claude.ai/install.ps1 | iex" },
      { t: `Cierra ${ES_MAC ? "la Terminal" : "PowerShell"} y ábrela otra vez. Escribe claude y dale Enter. Escoge «Claude account with subscription»: se abre el navegador, entra con tu cuenta del Pro y autoriza. Con esto Ónix en tu compu piensa con tu plan y te enseña tu uso. Para salir escribe /exit.`, copiar: "claude" },
      { t: "Ahora, para tu nube (la que te contesta con la compu apagada), pega esto y dale Enter:", copiar: "claude setup-token" },
      { t: "Se abre el navegador: entra con tu cuenta de Claude (la del Pro) y toca «Autorizar»." },
      { t: `Regresa a ${ES_MAC ? "la Terminal" : "PowerShell"}. Sale un texto largo que empieza con sk-ant-oat01-. Selecciónalo completo, cópialo y pégalo aquí en «Tu cuenta de Claude».` },
    ],
    fin: "Si en vez de tu plan quieres usar créditos de la API (se cobran aparte), pega una API key de console.anthropic.com/settings/keys.",
  },
  hf: {
    titulo: "Cómo sacar el token de Hugging Face",
    pasos: [
      { t: "Crea tu cuenta en Hugging Face (es gratis).", ir: ["Crear cuenta", "https://huggingface.co/join"] },
      { t: "Abre la página del modelo de voces y toca «Agree and access repository». Sin esto no deja bajarlo.", ir: ["Abrir el modelo", "https://huggingface.co/pyannote/speaker-diarization-community-1"] },
      { t: "Abre «Access Tokens», toca «Create new token», escoge «Read», ponle Ónix y toca «Create token».", ir: ["Abrir Access Tokens", "https://huggingface.co/settings/tokens"] },
      { t: "Copia el token (empieza con hf_) y pégalo aquí." },
    ],
  },
  bland: {
    titulo: "Cómo sacar la clave de llamadas",
    pasos: [
      { t: "Crea tu cuenta en Bland, la empresa que pone la voz de las llamadas.", ir: ["Abrir Bland", "https://v2.app.bland.ai"] },
      { t: "Para llamar a números de México, compra al menos 5 USD de crédito (abajo a la izquierda, en tu cuenta › Billing). Cada minuto de llamada cuesta unos centavos de dólar." },
      { t: "Abre tus claves, copia la API key y pégala en «Clave de Bland». No tienes que crear ningún agente: Ónix le dice a la voz qué decir en cada llamada.", ir: ["Abrir mis claves", "https://v2.app.bland.ai/settings/api-keys"] },
      { t: "Opcional, para que Ónix conteste por ti: en Phone Numbers compra un número (Bland lo cobra cada mes). Ónix lo encuentra solo; prende «Que Ónix conteste» y dale ese número a quien quieras." },
    ],
  },
  azure: {
    titulo: "Cómo sacar la clave de Azure",
    pasos: [
      { t: "Entra al portal de Azure con tu cuenta Microsoft (la cuenta es gratis; la tarjeta solo es para verificar que eres tú).", ir: ["Crear el recurso de Voz", "https://portal.azure.com/#create/Microsoft.CognitiveServicesSpeechServices"] },
      { t: "Crea el recurso de Voz con el plan gratis (F0), en la región East US." },
      { t: "Ya creado, entra a «Keys and Endpoint». Copia KEY 1 y pégala en «Clave de Azure Speech», y la Location (por ejemplo eastus) en «Región»." },
    ],
  },
};

// la dirección de TU Ónix (la que abres en el cel): los comandos ya la traen puesta, nada de «SU-DIRECCION»
export const DIRECCION = typeof location !== "undefined" ? location.origin : "";
// con «powershell -Command» funciona igual en PowerShell que en el Símbolo del sistema (cmd), donde irm no existe
// con el Python de Ónix y en el Símbolo del sistema: PowerShell lo bloquean algunos antivirus (McAfee)
export const CMD_ACTUALIZAR = `"%LOCALAPPDATA%\\Onix\\.venv\\Scripts\\python.exe" -c "import urllib.request as u;exec(u.urlopen('${DIRECCION}/descargar/actualizar.py').read())"`;

Object.assign(G, {
  tailscale: {
    titulo: "Tailscale: la red privada de tu Ónix",
    intro: "Tu Ónix no está abierto a internet: solo lo ven tus aparatos con Tailscale prendido. Va en el cel y en la PC, con la misma cuenta.",
    pasos: [
      { t: "En el cel baja Tailscale y entra con tu correo (Google, Microsoft o Apple). Te pide permiso de agregar una VPN: dale Permitir.", ir: tienda("https://apps.apple.com/app/tailscale/id1470499037", "https://play.google.com/store/apps/details?id=com.tailscale.ipn", "Tailscale") },
      { t: "Abre el correo de invitación que te llegó («shared a machine with you») y acéptala. En Tailscale te aparece onix-nube." },
      { t: "En tu PC baja Tailscale para Windows, instálalo y entra con la MISMA cuenta. En el ícono junto al reloj debe decir Connected.", ir: ["Bajar Tailscale para Windows", "https://tailscale.com/download/windows"] },
      { t: "Déjalo prendido siempre, en los dos. Si lo apagas, la app no abre y tu PC no ve a tu Ónix." },
    ],
  },
  app: {
    titulo: "La app en tu cel y en tu PC",
    pasos: [
      { t: "Tu dirección es esta. Guárdala, es la misma en el cel y en la PC:", copiar: DIRECCION },
      { t: "iPhone: ábrela en Safari (no en Chrome), toca Compartir (el cuadrito con la flecha) › «Agregar a pantalla de inicio» › Agregar. Desde ahí la abres." },
      { t: "PC: ábrela en Chrome o Edge y, a la derecha de la barra de dirección, toca el ícono de instalar (la pantallita con flecha). Te queda como app en el menú Inicio." },
      { t: "Entras con la clave que te dio Alex en persona. No se la pases a nadie." },
    ],
  },
  app_cliente: {
    titulo: "La app en tu iPhone",
    pasos: [
      { t: "Tu dirección es esta. Guárdala:", copiar: DIRECCION },
      { t: "Ábrela en Safari (no en Chrome), toca Compartir (el cuadrito con la flecha) › «Agregar a pantalla de inicio» › Agregar. Desde ahí la abres, como cualquier app." },
      { t: "Entras con tu cuenta (Google o tu correo y contraseña) y el código de 6 números que te llega a tu correo." },
    ],
  },
  walkie: {
    titulo: "Walkie: notas de voz con tus amigos",
    pasos: [
      { t: "Abajo toca la pestaña Pin y luego Walkie (o en Inicio, el cuadro de Walkie)." },
      { t: "Arriba a la derecha toca Agregar. Sale tu código: tócalo en «Compartir código» y mándaselo a tu amigo." },
      { t: "Si tu amigo te pasó el suyo, pégalo en «Agregar con su código» y toca Agregar." },
      { t: "Entra a la plática y mantén presionado el botón para hablar; al soltar se manda. La primera vez el cel te pide el micrófono: dale Permitir." },
    ],
  },
  pc: {
    titulo: "Ónix en tu PC (la gomita)",
    intro: "Opcional. En tu PC además abre apps, ve tu pantalla, controla la música y graba lo que suena en la compu.",
    pasos: [
      { t: "Antes: Tailscale prendido en tu PC con tu misma cuenta (arriba, en Tailscale)." },
      { t: "En Ajustes › Agregar tu PC baja el instalador desde tu PC y ábrelo. Si Windows dice «Windows protegió su PC»: «Más información» › «Ejecutar de todas formas»." },
      { t: "Al final te pide tu dirección y un código: los sacas en esa misma pantalla de Agregar tu PC (toca para copiarlos)." },
      { t: "Ya instalada, todo lo que pusiste en la app (Pushover, Gmail, tu Claude, el tamaño de la gomita) le llega sola en menos de un minuto y se reinicia una vez." },
      { t: "Arranca sola al prender la PC. El tamaño, si está siempre a la vista o solo al pasar el mouse: en la app, Ajustes › Tu PC." },
      { t: "¿Tienes más compus? Ajustes › Tus compus › Agregar te da un código y el comando para la compu nueva (Mac o Windows). Ahí mismo escoges en qué orden atienden: la primera prendida contesta la app, el Pin y suena las alarmas; si se apaga, sigue la siguiente." },
    ],
  },
  actualizar_pc: {
    titulo: "Actualizar Ónix en tu PC",
    intro: "Lo normal: en la app, Ajustes › Tu PC › «Actualizar tu PC», o en la gomita, clic derecho › Ajustes › «Actualizar Ónix». Si tu PC trae una versión vieja o algo se trabó, haz esto una vez:",
    pasos: [
      { t: "En tu PC toca el botón de Windows, escribe cmd y dale Enter (se abre el Símbolo del sistema, la ventana negra)." },
      { t: "Copia este comando completo (ya trae tu dirección), pégalo con clic derecho y dale Enter:", copiar: CMD_ACTUALIZAR },
      { t: "Ónix se cierra, se actualiza y se vuelve a abrir sola. Tarda uno o dos minutos." },
      { t: "Si sale un error en rojo, mándale una captura a Alex junto con el archivo actualizacion.log que está en la carpeta Onix (escribe %LOCALAPPDATA%\\Onix en la barra del Explorador de archivos)." },
    ],
  },
  extension: TIENDA_EXTENSION ? {
    titulo: "Que Ónix maneje tu Chrome (la extensión)",
    intro: "Con esto Ónix abre páginas en tu ventana, lee, da clic y escribe mientras lo ves. Solo habla con Ónix en tu misma compu. Sirve en Chrome, Brave y Edge. Se hace una vez.",
    pasos: [
      { t: "En tu compu abre esta página en Chrome (cópiala o ábrela desde ahí) y toca «Agregar a Chrome».", copiar: TIENDA_EXTENSION, ir: EN_COMPU ? ["Abrir la página de la extensión", TIENDA_EXTENSION] : undefined },
      { t: "Chrome te pregunta si la agregas: di que sí. Pide leer y cambiar las páginas porque así es como Ónix da clic y escribe por ti." },
      { t: "Para probar dile a Ónix «abre YouTube en Chrome». Si Chrome dice algo de depuración, es Ónix trabajando: no lo cierres." },
    ],
  } : {
    titulo: "Que Ónix maneje tu Chrome (la extensión)",
    intro: "Con esto Ónix abre páginas en tu ventana, lee, da clic y escribe mientras lo ves. Solo habla con Ónix en tu misma compu. Se hace una vez, en tu compu, con Ónix ya instalada. Sirve en Chrome, Brave y Edge.",
    pasos: [
      { t: "En tu compu abre Chrome, pega esto en la barra de dirección y dale Enter:", copiar: "chrome://extensions" },
      { t: "Arriba a la derecha prende «Modo de desarrollador»." },
      ES_MAC
        ? { t: "Arriba a la izquierda toca «Cargar descomprimida». En la ventana que se abre aprieta Cmd + Shift + G, pega esto, dale Enter y luego «Seleccionar»:", copiar: "~/Onix/extension" }
        : { t: "Arriba a la izquierda toca «Cargar descomprimida». Se abre una ventana para escoger carpeta: pega esto en la barra de arriba de esa ventana, dale Enter y luego «Seleccionar carpeta»:", copiar: "%LOCALAPPDATA%\\Onix\\extension" },
      { t: "Aparece «Ónix» en tus extensiones. Toca el ícono de rompecabezas de Chrome y fíjala para tenerla a la mano." },
      { t: "Para probar dile a Ónix «abre YouTube en Chrome». Si Chrome pregunta algo de depuración, es Ónix trabajando: no la cierres." },
    ],
  },
  problemas: {
    titulo: "Si algo no funciona",
    pasos: [
      { t: "La app no abre o dice que no hay conexión: enciende Tailscale en ese dispositivo (debe decir «Connected»)." },
      { t: "Te contesta «Todavía no conectas tu Claude»: Ajustes › Tu cuenta de Claude y sigue los pasos." },
      { t: "Las alarmas no suenan con el cel en silencio: Ajustes › Alarmas en tu cel y pon las dos llaves de Pushover." },
      { t: "La isla no aparece al encender la PC o se ve mal: actualízala (arriba, «Actualizar Ónix en tu PC»)." },
      { t: "No sale el uso de Claude en tu PC: en PowerShell escribe claude e inicia sesión con tu cuenta del Pro (paso 2 de «Tu cuenta de Claude»)." },
      { t: "Cualquier otra cosa: manda una captura de pantalla a Alex." },
    ],
  },
});

// qué guía va con cada clave
const DE_CLAVE = {
  pushover_usuario: "pushover", pushover_token: "pushover",
  gmail_correo: "gmail", gmail_clave: "gmail", calendario_ical: "calendario", canvas_ical: "canvas",
  spotify_client_id: "spotify", api_key: "claude", hf_token: "hf", azure_voz_clave: "azure", azure_voz_region: "azure", bland_clave: "bland",
};
export const guiaDeClave = (k) => DE_CLAVE[k] && G[DE_CLAVE[k]] ? DE_CLAVE[k] : null;

// copiar que sí jale en todos lados: el portapapeles moderno solo existe con https; por http (la app por la IP de
// Tailscale) se copia a la antigua con una caja escondida, que en iPhone también funciona si es dentro del toque
export async function copiar(texto) {
  try { if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(texto); return true; } } catch (e) { /* sigue */ }
  // como el Walkie: un texto invisible seleccionado y el evento «copy» pone lo que va (jala en iPhone por http)
  const nodo = document.createElement("span");
  nodo.textContent = texto;
  nodo.style.cssText = "position:fixed;top:0;left:0;z-index:99;font-size:16px;color:transparent;background:transparent;-webkit-user-select:text;user-select:text;white-space:pre;pointer-events:none";
  document.body.appendChild(nodo);
  const sel = window.getSelection(); const r = document.createRange();
  r.selectNodeContents(nodo); sel.removeAllRanges(); sel.addRange(r);
  let puesto = false;
  const alCopiar = (e) => { e.clipboardData.setData("text/plain", texto); e.preventDefault(); puesto = true; };
  document.addEventListener("copy", alCopiar);
  let ok = false; try { ok = document.execCommand("copy") && puesto; } catch (e) { ok = false; }
  document.removeEventListener("copy", alCopiar); nodo.remove(); sel.removeAllRanges();
  return ok;
}

// un texto para copiar: se toca y se copia (y también se puede seleccionar a mano)
export function Copiable({ texto, grande }) {
  const aviso = useAviso();
  const tocar = async () => aviso(await copiar(texto) ? "Copiado" : "Mantén presionado el texto para copiarlo");
  return <div className={"paso-copia" + (grande ? " grande" : "")} role="button" tabIndex={0} onClick={tocar}
    onKeyDown={(e) => e.key === "Enter" && tocar()}>
    <span className="codigo-mono">{texto}</span><span className="paso-copia-t">Copiar</span></div>;
}

// la lista numerada: cada paso con su botón a la página y lo que hay que copiar
export function Pasos({ id, sinIntro }) {
  const g = G[id]; if (!g) return null;
  return (
    <div className="gpasos">
      {!sinIntro && g.intro && <p className="gpasos-intro">{g.intro}</p>}
      <ol>
        {g.pasos.map((p, i) => (
          <li key={i}>
            <span className="paso-n mono">{i + 1}</span>
            <div className="paso-c">
              <div>{p.t}</div>
              {p.copiar && <Copiable texto={p.copiar} />}
              {p.ir && <a className="btn borde paso-ir" href={p.ir[1]} target="_blank" rel="noopener">{p.ir[0]}</a>}
            </div>
          </li>
        ))}
      </ol>
      {g.fin && <p className="gpasos-fin">{g.fin}</p>}
    </div>
  );
}

// en una página de Ajustes: abierta si todavía falta, plegada si ya quedó
export function PasoAPaso({ id, abierta }) {
  const [ver, setVer] = useState(!!abierta);
  const g = G[id]; if (!g) return null;
  return (
    <div className="grupo gpasos-grupo">
      <div className="lista">
        <button className="fila" onClick={() => setVer(!ver)} aria-expanded={ver}>
          <span className="cuerpo"><div className="t">{g.titulo}</div>{!ver && <div className="s">Paso a paso, con los botones a cada página</div>}</span>
          <span className="chev" style={{ transform: ver ? "rotate(90deg)" : "none", transition: "transform .15s" }}><Ico.chevD /></span>
        </button>
      </div>
      {ver && <Pasos id={id} />}
    </div>
  );
}

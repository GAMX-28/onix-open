// Ajustes de Ónix desde el cel: lo mismo que la ventana de Ajustes de la PC, ordenado como los del iPhone.
// Las claves, tokens y contraseñas NO viajan al cel: esas filas dicen "en tu PC".
import { useEffect, useRef, useState } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { api, guardar, leer, enTuRed, abrirEscritorioNube, dia, hora } from "./base.js";
import { useIr } from "./ir.js";
import { Pantalla, Fila, Ico, Hoja, Esqueleto, Plegable, useAviso, Interruptor, SOLO_TEXTO } from "./ui.jsx";
import { ENLACES } from "./enlaces.js";
import { Pasos, PasoAPaso, guiaDeClave, Copiable, copiar, EN_COMPU, CMD_ACTUALIZAR, COMO_APP, ES_IPHONE, EN_APP_NATIVA } from "./guias.jsx";
import { PUSH_POSIBLE, suscripcionActual, activarAvisos, apagarAvisos, probarAvisos } from "./push.js";
import { estadoAlarmas, pedirPermisoAlarmas } from "./alarmas_ios.js";
import { TuDireccion, useDireccion, completa } from "./direccion.jsx";

const DIAS = ["L", "M", "M", "J", "V", "S", "D"];
const DIAS_LARGO = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"];

// ---------------------------------------------------------------- piezas
export { Interruptor };
function Segmentos({ valor, opciones, cambiar }) {
  return (
    <div className="seg-ajuste">
      {opciones.map(([t, v]) => <button key={v} aria-pressed={valor === v} onClick={() => cambiar(v)}>{t}</button>)}
    </div>
  );
}
// dónde suena: el mismo selector que los demás, pero se pueden prender varios (al menos uno)
const LUGARES = [["Pin", "pin"], ["Cel", "cel"], ["PC", "pc"]];
function SelLugares({ valor, cambiar }) {
  const v = valor || [];
  return (
    <div className="seg-ajuste">
      {LUGARES.map(([t, k]) => <button key={k} aria-pressed={v.includes(k)}
        onClick={() => { const n = v.includes(k) ? v.filter((x) => x !== k) : [...v, k]; if (n.length) cambiar(LUGARES.map((x) => x[1]).filter((x) => n.includes(x))); }}>{t}</button>)}
    </div>
  );
}
function FilaLugares({ t, s, valor, cambiar }) {
  return (
    <div className="fila fila-seg"><span className="cuerpo"><div className="t">{t}</div>{s && <div className="s multi">{s}</div>}</span>
      <SelLugares valor={valor} cambiar={cambiar} /></div>
  );
}
function FilaToggle({ t, s, on, cambiar }) {
  return (
    <div className="fila"><span className="cuerpo"><div className="t">{t}</div>{s && <div className="s multi">{s}</div>}</span>
      <Interruptor on={on} etiqueta={t} cambiar={cambiar} /></div>
  );
}
// Avisos del teléfono: el interruptor que suscribe este cel (Ajustes › Avisos y la bienvenida)
export function AvisosCel({ pie = true }) {
  const aviso = useAviso();
  const [on, setOn] = useState(null);        // null: todavía viendo
  const [ocupado, setOcupado] = useState(false);
  useEffect(() => { suscripcionActual().then((s) => setOn(!!s)).catch(() => setOn(false)); }, []);
  const puede = !EN_APP_NATIVA && PUSH_POSIBLE && (!ES_IPHONE || COMO_APP);
  const cambiar = async (v) => {
    if (ocupado) return;
    setOcupado(true);
    try {
      const r = v ? await activarAvisos() : await apagarAvisos();
      if (r.ok) { setOn(v); aviso(v ? "Listo, los avisos llegan a este cel" : "Avisos apagados en este cel"); }
      else aviso(r.error || "No se pudo");
    } catch (e) { aviso(e.message); }
    setOcupado(false);
  };
  const probar = async () => {
    try { const r = await probarAvisos(); aviso(r.ok ? "Se mandó una prueba" : "No llegó a ningún cel"); }
    catch (e) { aviso(e.message); }
  };
  return (
    <Grupo titulo="Avisos en este cel" pie={pie ? (puede
      ? "Las alarmas y lo que termina tu asistente te llegan como notificación, con «Ya» y «10 min más». Sin instalar nada."
      : EN_APP_NATIVA ? "Las alarmas y timers suenan en este iPhone como los de Reloj (abajo). Los demás avisos llegan cuando quede lista la cuenta de Apple; mientras, por Pushover y en Inicio de la app."
      : ES_IPHONE ? "En iPhone primero agrega la app a la pantalla de inicio (Compartir › Agregar a inicio) y ábrela desde ahí."
      : "Este navegador no puede recibir avisos.") : undefined}>
      <div className="fila"><span className="cuerpo"><div className="t">Avisos en este cel</div>
        <div className="s multi">{on === null ? "Viendo…" : on ? "Activados" : "Apagados"}</div></span>
        <Interruptor on={!!on} etiqueta="Avisos en este cel" cambiar={cambiar} disabled={!puede || on === null || ocupado} /></div>
      {on && <Fila icono={<Ico.campana />} t="Probar un aviso" s="Te manda uno ahorita" onClick={probar} />}
      {EN_APP_NATIVA && <FilaAlarmasIphone />}
    </Grupo>
  );
}
// En la app de iPhone: las alarmas y timers de Ónix como alarmas del sistema (AlarmKit). Dice si ya hay permiso y lo pide.
function FilaAlarmasIphone() {
  const aviso = useAviso();
  const [e, setE] = useState(null);
  useEffect(() => { estadoAlarmas().then(setE); }, []);
  if (!e) return null;
  const s = !e.disponible ? "Necesita iOS 26 o más nuevo; mientras, suenan por Pushover"
    : e.permiso === "si" ? "Prendidas: tus alarmas y timers suenan como los de Reloj, aunque el cel esté en silencio"
    : e.permiso === "no" ? "Las negaste. Prende Ónix en Ajustes del iPhone › Ónix › Alarmas"
    : "Toca para dejar que Ónix ponga alarmas en este iPhone";
  const pedir = async () => {
    if (!e.disponible || e.permiso === "si") return;
    const r = await pedirPermisoAlarmas();
    setE({ ...e, permiso: r.permiso });
    aviso(r.permiso === "si" ? "Listo, tus alarmas van a sonar en este iPhone" : "Sin permiso no se pueden poner alarmas");
  };
  return <Fila icono={<Ico.alarma />} t="Alarmas en este iPhone" s={s} chev={false} onClick={pedir} />;
}
// Spotify regresa el login a 127.0.0.1 de la compu: por eso se abre allá y no en el cel
// «Conectar Google» / «Conectar Spotify» de un toque: se abre la página de permiso de Google o Spotify, le das
// Permitir y regresas. Nada que copiar ni pegar (el permiso lo guarda el portal de GAMZ, no esta app).
const REDES = {
  google: { nombre: "Google", que: "Para que lea tu correo y tu agenda, y baje y suba los archivos de tus Proyectos en Drive. No manda correos ni borra nada.", icono: <Ico.correo /> },
  spotify: { nombre: "Spotify", que: "Para que ponga tu música y sepa qué estás oyendo.", icono: <Ico.musica /> },
};
export function hayToque(a, red) { return !!(a && a.conexiones && a.conexiones[red] && a.conexiones[red].disponible); }
export function ConexionToque({ red, a, cargar, compacto }) {
  const aviso = useAviso();
  const [url, setUrl] = useState(null);
  const [quitando, setQuitando] = useState(false);
  const cx = (a && a.conexiones && a.conexiones[red]) || {};
  const r = REDES[red];
  useEffect(() => {                                   // el link firmado se pide antes: así el toque abre al instante
    if (!cx.disponible || cx.conectado) return;
    let vivo = true;
    const pedir = () => api("/app/ajustes", { conexion_url: red }).then((x) => vivo && x && x.url && setUrl(x.url)).catch(() => {});
    pedir();
    const t = setInterval(pedir, 20 * 60 * 1000);
    return () => { vivo = false; clearInterval(t); };
  }, [cx.disponible, cx.conectado, red]);
  useEffect(() => {                                   // al regresar de dar el permiso, se ve conectado sin recargar
    const ver = () => { if (document.visibilityState === "visible") cargar && cargar(); };
    document.addEventListener("visibilitychange", ver);
    return () => document.removeEventListener("visibilitychange", ver);
  }, [cargar]);
  if (!cx.disponible) return null;
  if (cx.conectado) return <Grupo pie={r.que}>
    <Fila chev={false} icono={r.icono} t={r.nombre} s={cx.cuenta || "Conectado"} valor={<span className="conectado-ok">Conectado</span>} />
    <Fila chev={false} peligro t={quitando ? "Desconectando" : "Desconectar"} onClick={async () => {
      if (quitando) return; setQuitando(true);
      try { const x = await api("/app/ajustes", { conexion_quitar: red }); aviso(x.aviso || x.error || "Listo"); cargar && cargar(); }
      catch (e) { aviso(e.message); } finally { setQuitando(false); }
    }} />
  </Grupo>;
  const boton = (clase) => <a className={clase + (url ? "" : " cargando")} href={url || undefined} target="_blank" rel="noopener"
    aria-disabled={!url} onClick={(e) => { if (!url) { e.preventDefault(); aviso("Un segundo, ya casi…"); } }}>Conectar {r.nombre}</a>;
  if (compacto) return <>{boton("btn bv-link")}<p className="bv-tenue">{r.que} Le das «Permitir» y regresas.</p></>;
  return <div className="gpasos conectar-toque">
    <p className="gpasos-intro">{r.que} Se abre {r.nombre}, le das «Permitir» y regresas aquí.</p>
    {boton("btn paso-ir")}
  </div>;
}

function ConectarSpotify({ cargar }) {
  const aviso = useAviso();
  const ir = async () => {
    try {
      const r = await api("/app/ajustes", { spotify_conectar: true });
      aviso(r.aviso || r.error || "Listo");
      if (r.ok) setTimeout(() => cargar && cargar(), 30000);
    } catch (e) { aviso(e.message); }
  };
  return <Fila icono={<Ico.musica />} t="Conectar Spotify en tu compu" s="Se abre en la pantalla de tu PC o tu Mac" onClick={ir} />;
}
const CONTESTA = {
  silencio: ["En silencio", "Todo sale en la pantalla y nada suena. Las alarmas sí."],
  poco: ["Poco", "Te dice una frase corta y lo demás queda escrito en la pantalla."],
  habla: ["Habla", "Te contesta todo con voz, además de la pantalla."],
};
function FilaSeg({ t, s, valor, opciones, cambiar }) {
  return (
    <div className="fila fila-seg"><span className="cuerpo"><div className="t">{t}</div>{s && <div className="s multi">{s}</div>}</span>
      <Segmentos valor={valor} opciones={opciones} cambiar={cambiar} /></div>
  );
}
function FilaEnPC({ t, s }) {
  return <Fila chev={false} t={t} s={s} valor={<span className="en-pc">En tu PC</span>} />;
}
// Una clave (token, contraseña de app, enlace privado): se manda, nunca regresa. Solo se ve si ya está puesta.
const PISTA = {
  pushover_usuario: "User Key (30 letras)",
  pushover_token: "API Token de tu app", spotify_client_id: "Client ID", calendario_ical: "https://calendar.google.com/…/basic.ics",
  canvas_ical: "https://experiencia21.tec.mx/feeds/calendars/…", api_key: "sk-ant-oat01-…", gmail_correo: "tu@gmail.com",
  gmail_clave: "16 letras, sin espacios", hf_token: "hf_…", azure_voz_clave: "KEY 1 de tu recurso de Voz", azure_voz_region: "eastus", bland_clave: "Tu API key de Bland",
};
export function FilaClave({ k, t, s, a, cargar, visible }) {
  const aviso = useAviso();
  const [abierta, setAbierta] = useState(false);
  const [v, setV] = useState("");
  const [yendo, setYendo] = useState(false);
  const [pideClave, setPideClave] = useState(false);     // cambiar algo delicado: vuelves a escribir la clave de tu app
  const [confirmar, setConfirmar] = useState("");
  const puesta = !!(a.claves || {})[k];
  const guia = guiaDeClave(k);
  const [verPasos, setVerPasos] = useState(false);
  const conPasos = guia && (!puesta || verPasos);         // falta: primero el paso a paso y abajo dónde pegarla
  const cerrar = () => { setAbierta(false); setV(""); setPideClave(false); setConfirmar(""); setVerPasos(false); };
  const mandar = async (valor) => {
    setYendo(true);
    try {
      const r = await api("/app/clave", { clave: k, valor, ...(pideClave ? { confirmar } : {}) });
      if (r.reauth) { setPideClave(true); throw new Error(r.error); }
      if (r.ok === false) throw new Error(r.error || "No se pudo");
      aviso(r.aviso || (valor ? "Guardada" : "Quitada")); cerrar(); cargar && cargar();
    } catch (e) { aviso(e.message); }
    setYendo(false);
  };
  const guardarla = () => mandar(v.trim());
  // un toque: lo que copiaste se pega y se guarda (el iPhone pregunta «Pegar» la primera vez)
  const sePuedePegar = typeof navigator !== "undefined" && navigator.clipboard && navigator.clipboard.readText;
  const pegar = async () => {
    try {
      const x = ((await navigator.clipboard.readText()) || "").trim();
      if (!x) { aviso("No hay nada copiado. Cópialo y vuelve a tocar Pegar."); return; }
      setV(x); mandar(x);
    } catch (e) { aviso("No me dejó leer lo que copiaste. Mantén el dedo en la caja y toca Pegar."); }
  };
  return (
    <>
      <Fila t={t} s={s} valor={visible ? (a.claves || {})[k + "_valor"] || "Sin poner" : <span className={"clave-estado" + (puesta ? " si" : "")}>{puesta ? "Puesta" : "Sin poner"}</span>}
        onClick={() => setAbierta(true)} />
      <Hoja abierta={abierta} cerrar={cerrar} titulo={t}>
        <div className="pad">
          {conPasos && <><Pasos id={guia} /><div className="etiq pega-aqui">Pega aquí {t.charAt(0).toLowerCase() + t.slice(1)}</div></>}
          <input className="campo" type={visible ? "text" : "password"} autoComplete="off" autoCapitalize="off" spellCheck={false}
            autoFocus={!conPasos} placeholder={puesta && !visible ? "Pega la nueva para cambiarla" : PISTA[k] || ""} value={v}
            onChange={(e) => setV(e.target.value)} onKeyDown={(e) => e.key === "Enter" && v.trim() && guardarla()} />
          {pideClave && <>
            <div className="etiq">La clave con la que entras a esta app</div>
            <input className="campo" type="password" autoComplete="current-password" value={confirmar}
              onChange={(e) => setConfirmar(e.target.value)} placeholder="Para confirmar que eres tú" />
          </>}
          <div className="pie" style={{ padding: "8px 0 0" }}>{visible ? "Se guarda en tu Ónix." : "Se guarda en tu Ónix y nunca regresa a este dispositivo: aquí solo vas a ver si ya está puesta."}</div>
          <div className="botones sin-lados">
            {sePuedePegar && !v.trim() && !pideClave
              ? <button className="btn" disabled={yendo} onClick={pegar}>{yendo ? "Guardando" : "Pegar lo que copié"}</button>
              : <button className="btn" disabled={!v.trim() || yendo || (pideClave && !confirmar)} onClick={guardarla}>{yendo ? "Guardando" : "Guardar"}</button>}
            {guia && puesta && !verPasos && <button className="btn borde" onClick={() => setVerPasos(true)}>¿Dónde la saco?</button>}
            {puesta && !visible && <button className="btn borde peligro-t" disabled={yendo || (pideClave && !confirmar)}
              onClick={() => mandar("")}>Quitarla</button>}
          </div>
        </div>
      </Hoja>
    </>
  );
}
// La explicación larga de cada pantalla: abajo, plegada, como «Cómo funcionan las plantillas».
function Titulo({ t }) {
  return <div className="grupo de-ajustes guia-titulo"><div className="cab"><span>{t}</span></div></div>;
}
export function Guia({ titulo = "Cómo funciona", children }) {
  return <div className="grupo guia-grupo guia-abajo"><Plegable titulo={titulo}><div className="guia-pl">{children}</div></Plegable></div>;
}
export function Grupo({ titulo, pie, children }) {
  return (
    <div className="grupo de-ajustes">
      {titulo && <div className="cab"><span>{titulo}</span></div>}
      <div className="lista">{children}</div>
      {pie && <div className="pie">{pie}</div>}
    </div>
  );
}

// los valores vienen de Ónix (/app/ajustes) y cada cambio se guarda solo
// Una sola copia de los ajustes para toda la app: la raíz y cada página ven lo mismo al momento (al regresar ya
// sale lo que cambiaste). Se guarda en el cel para que abra al instante y se refresca con tu PC en segundo plano.
// Lo que cambias se junta y se manda en un solo envío; si llegan los datos de la PC antes, lo tuyo gana.
const tienda = { a: leer("onix-ajustes", null), subs: new Set(), pend: {}, enviando: {}, t: null, cargando: null };
const publicar = (x) => { tienda.a = x; if (x) guardar("onix-ajustes", x); tienda.subs.forEach((f) => f(x)); };
// El Ónix de un cliente vive en el servidor (en hora de México): la app le dice sola la zona de su cel (Zúrich,
// Madrid…) para que sus alarmas, recordatorios y su Resumen de hoy salgan a SU hora. Solo si cambió.
let zonaMandada = "";
function zonaDelCel(x) {
  try {
    const z = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
    if (!x || !x.cliente || !z || z === x.zona_horaria || z === zonaMandada) return;
    zonaMandada = z;
    api("/app/ajustes", { zona_horaria: z }).then(() => { if (tienda.a) publicar({ ...tienda.a, zona_horaria: z }); }).catch(() => { zonaMandada = ""; });
  } catch (e) { /* sin Intl: se queda la de antes */ }
}
function traerAjustes() {
  if (tienda.cargando) return tienda.cargando;
  tienda.cargando = api("/app/ajustes").then((x) => {
    if (x.error) throw new Error(x.error);
    publicar({ ...x, ...tienda.enviando, ...tienda.pend });
    zonaDelCel(x);
  }).finally(() => { tienda.cargando = null; });
  return tienda.cargando;
}
async function mandarPendientes(aviso) {
  const cambio = tienda.pend; tienda.pend = {};
  if (!Object.keys(cambio).length) return;
  Object.assign(tienda.enviando, cambio);
  try { const r = await api("/app/ajustes", cambio); if (r.aviso) aviso(r.aviso); }
  catch (e) { aviso(e.message || "No se pudo guardar"); }
  finally { for (const k in cambio) if (tienda.enviando[k] === cambio[k]) delete tienda.enviando[k]; }
}

export function useAjustes() {
  const aviso = useAviso();
  const [a, setA] = useState(tienda.a);
  const [error, setError] = useState("");
  useEffect(() => { tienda.subs.add(setA); return () => tienda.subs.delete(setA); }, []);
  const cargar = async () => {
    try { await traerAjustes(); setError(""); }
    catch (e) { if (!tienda.a) setError(e.message || "No se pudieron leer los ajustes"); else aviso("No se pudo actualizar; esto es lo último que llegó"); }
  };
  useEffect(() => { cargar(); }, []);
  const poner = (clave, valor) => {
    tienda.pend[clave] = valor;
    publicar({ ...tienda.a, [clave]: valor });
    clearTimeout(tienda.t);
    tienda.t = setTimeout(() => mandarPendientes(aviso), 350);
  };
  return { a, poner, error, cargar };
}

export async function regresarPredeterminados(aviso) {
  clearTimeout(tienda.t); tienda.pend = {};
  const r = await api("/app/ajustes", { predeterminados: true });
  await traerAjustes().catch(() => {});
  aviso(r.aviso || "Listo, quedó como venía");
}

// ---------------------------------------------------------------- buscar en Ajustes
// Sin lista a mano: lee las mismas filas que se dibujan (las de la raíz y las de adentro de cada página), así lo que
// agregues a Ajustes sale solo en la búsqueda.
const sinAcentos = (x) => String(x || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
function textosDe(el, out = []) {
  if (el == null || typeof el === "boolean") return out;
  if (Array.isArray(el)) { el.forEach((x) => textosDe(x, out)); return out; }
  if (typeof el !== "object" || !el.props) return out;
  const p = el.props;
  for (const k of ["t", "titulo"]) if (typeof p[k] === "string" && p[k].trim()) out.push({ t: p[k], fila: true });
  for (const k of ["s", "pie"]) if (typeof p[k] === "string" && p[k].trim()) out.push({ t: p[k], fila: false });
  if (Array.isArray(p.opciones)) p.opciones.forEach((o) => Array.isArray(o) && typeof o[0] === "string" && out.push({ t: o[0], fila: false }));
  return textosDe(p.children, out);
}
// Lo de adentro de componentes (Tú y tu asistente, Tu PC, Alarmas) no se ve recorriendo el JSX: se dibuja la página
// en texto (sin efectos ni red, renderToStaticMarkup) y se leen sus filas. Una vez por página mientras no cambien tus
// ajustes.
const cacheTextos = new Map();
function textosDibujados(el) {
  try {
    SOLO_TEXTO.activo = true;
    let html;
    try { html = renderToStaticMarkup(el); } finally { SOLO_TEXTO.activo = false; }
    const doc = new DOMParser().parseFromString(`<div>${html}</div>`, "text/html");
    const out = [];
    doc.querySelectorAll(".fila .t, .cab span, h3, summary, .btn").forEach((x) => {
      const t = x.textContent.trim();
      if (t) out.push({ t, fila: t.length <= 70 && !x.querySelector(".t, .s") });   // una fila con otra adentro: solo para buscar
    });
    doc.querySelectorAll(".fila .s, .pie, .nota, p").forEach((x) => { const t = x.textContent.trim(); if (t) out.push({ t, fila: false }); });
    return out;
  } catch (e) { return []; }
}
function textosPagina(id, a) {
  if (!PAGINAS[id]) return [];
  const g = cacheTextos.get(id);
  if (g && g.a === a) return g.textos;
  let el = null;
  try { el = PAGINAS[id](a, () => {}, () => {}, () => {}); } catch (e) { return []; }
  const textos = [...textosDe(el), ...textosDibujados(el)];
  cacheTextos.set(id, { a, textos });
  return textos;
}
function filasRaiz(el, grupo = "", out = []) {
  if (el == null || typeof el === "boolean") return out;
  if (Array.isArray(el)) { el.forEach((x) => filasRaiz(x, grupo, out)); return out; }
  if (typeof el !== "object" || !el.props) return out;
  const p = el.props;
  if (el.type === Fila) {
    if (typeof p.onClick === "function" && typeof p.t === "string")
      out.push({ t: p.t, s: typeof p.s === "string" ? p.s : "", icono: p.icono, peligro: p.peligro, onClick: p.onClick, grupo });
    return out;
  }
  return filasRaiz(p.children, el.type === Grupo && typeof p.titulo === "string" ? p.titulo : grupo, out);
}
export function buscarAjustes(contenido, q, a) {
  const palabras = sinAcentos(q).split(/\s+/).filter(Boolean);
  if (!palabras.length) return [];
  const tiene = (txt) => { const n = sinAcentos(txt); return palabras.every((w) => n.includes(w)); };
  const vistos = new Set();
  const res = [];
  filasRaiz(contenido).forEach((f, orden) => {
    const id = f.onClick.pagina;
    const clave = id || f.t;
    if (vistos.has(clave)) return;                     // «Alarmas y timers» sale una vez aunque esté en dos grupos
    let puntos = tiene(f.t) ? 4 : tiene(`${f.grupo} ${f.t} ${f.s}`) ? 3 : 0;
    let dentro = [];
    if (id) {
      const ts = textosPagina(id, a);
      dentro = [...new Set(ts.filter((x) => x.fila && tiene(x.t)).map((x) => x.t))].filter((t) => t !== f.t).slice(0, 3);
      if (dentro.length) puntos = Math.max(puntos, 2);
      else if (!puntos && (ts.some((x) => tiene(x.t)) || tiene(`${f.t} ${ts.map((x) => x.t).join(" ")}`))) puntos = 1;
    }
    if (!puntos) return;
    vistos.add(clave);
    res.push({ ...f, id, dentro, puntos, orden });
  });
  return res.sort((x, y) => y.puntos - x.puntos || x.orden - y.orden);
}

// Para el buscador de toda la app (buscar.jsx): las filas de adentro de cada página de Ajustes que tienen lo que
// escribiste, con la misma lectura de arriba. Regresa { id de la página: [filas] }, hasta tres por página.
export function buscarEnPaginas(q, a, ids) {
  const palabras = sinAcentos(q).split(/\s+/).filter(Boolean);
  if (!palabras.length || !a) return {};
  const tiene = (txt) => { const n = sinAcentos(txt); return palabras.every((w) => n.includes(w)); };
  const out = {};
  ids.forEach((id) => {
    const dentro = [...new Set(textosPagina(id, a).filter((x) => x.fila && tiene(x.t)).map((x) => x.t))].slice(0, 3);
    if (dentro.length) out[id] = dentro;
  });
  return out;
}

// ---------------------------------------------------------------- raíz
// extras: lo de «Esta app» (Widget, el botón, cerrar sesión); deTi: lo que va con tu asistente (Tu vida y las Tareas
// automáticas, que antes estaban hasta abajo en «Esta app» y nadie las encontraba)
export function AjustesInicio({ abrir, extras, deTi, buscar }) {
  const { a, error, cargar } = useAjustes();
  const aviso = useAviso();
  const [reset, setReset] = useState(false);
  const [resetando, setResetando] = useState(false);
  const [reinicio, setReinicio] = useState(false);
  const [reiniciando, setReiniciando] = useState(false);
  const reiniciar = async () => {
    setReiniciando(true);
    try { const r = await api("/app/reiniciar", {}); aviso(r.texto || "Listo, Ónix se está reiniciando en tu PC."); setReinicio(false); }
    catch (e) { aviso(e.message || "No se pudo reiniciar"); }
    finally { setReiniciando(false); }
  };
  const hacerReset = async () => {
    setResetando(true);
    try { await regresarPredeterminados(aviso); setReset(false); }
    catch (e) { aviso(e.message || "No se pudieron regresar"); }
    finally { setResetando(false); }
  };
  const ir = (id, titulo) => Object.assign(() => abrir({ que: "ajuste", id, titulo }), { pagina: id, titulo });
  const [q, setQ] = useState("");
  // desde el buscador de toda la app, lo que solo vive en esta raíz (Cerrar sesión, Reiniciar, Borrar la memoria): se
  // busca aquí mismo y sale su fila
  useIr((d) => { if (d.tab !== "ajustes" || !d.buscar) return false; setQ(d.buscar); return true; });
  const [olvidar, setOlvidar] = useState("");
  // lo que se hace ahí mismo desde la búsqueda (sin ir a su página): pide confirmar en su hoja
  const acciones = [
    { t: "Borrar los últimos 10 mensajes", s: "Para que olvide algo que le dijiste por error", claves: "olvidar memoria platica chat",
      icono: <Ico.reiniciar />, hacer: () => setOlvidar("diez") },
    { t: "Borrar toda su memoria", s: "Lo que le pediste recordar y sus pláticas", claves: "olvidar memoria resetear reiniciar de cero",
      icono: <Ico.reiniciar />, peligro: true, hacer: () => setOlvidar("todo") },
  ];
  const mod = (k) => !a || !a.modulos || !a.modulos[k] || a.modulos[k].activo;     // sin datos aún: se ve todo
  const conPin = !a || a.pin_activo !== false;
  const misModulos = ["negocio", "programador", "pedidos"].filter(mod);
  const dir = useDireccion();
  const alFinal = <>
      <Grupo pie={(a && a.cliente && !a.tiene_pc ? "Regresa voz, avisos y lo demás a como venía." : "Regresa voz, avisos, Pin, isla y lo demás a como venía.") + " No toca tus datos, módulos, alarmas, contactos, claves, firma, plantillas, ciudad ni los topes de compras."}>
        <Fila peligro chev={false} icono={<Ico.reiniciar />} t="Regresar los ajustes a como venían" onClick={() => setReset(true)} />
      </Grupo>
      <Grupo pie={a && a.tiene_pc && a.pc ? "Si Ónix se trabó o no contesta en tu PC. Tarda unos 20 segundos en volver."
        : a && !a.tiene_pc ? "Si Ónix se trabó o no contesta. Tarda unos 20 segundos en volver."
        : "Si Ónix se trabó o no contesta. Con tu PC apagada se reinicia en tu nube; tarda unos 20 segundos."}>
        <Fila chev={false} icono={<Ico.reiniciar />} t="Reiniciar Ónix" valor={a && a.tiene_pc && !a.pc ? "En tu nube" : ""} onClick={() => setReinicio(true)} />
      </Grupo>
  </>;
  const contenido = <>
      {error && <Grupo><Fila chev={false} multi t="No se pudieron leer los ajustes" s={error} onClick={cargar} /></Grupo>}
      {dir.info && !dir.info.error && !dir.info.sin_portal && <Grupo titulo="Cuenta">
        <Fila icono={<Ico.nube />} t="Tu dirección" s={completa(dir.info)} onClick={ir("direccion", "Tu dirección")} />
      </Grupo>}

      <Grupo>
        <Fila icono={<Ico.check />} t="Instrucciones paso a paso" s={a && a.cliente ? (a.tiene_pc ? "Todo para dejar tu Ónix listo: la app, tus alarmas y tu compu" : "Todo para dejar tu Ónix listo: la app y tus alarmas") : "Todo para dejar tu Ónix listo: Tailscale, la app, tu Claude, alarmas, Spotify, Walkie y tu PC"} onClick={ir("guia", "Instrucciones")} />
        {!(a && a.cliente && !a.tiene_pc) && <Fila icono={<Ico.descarga />} t="Actualización de software" s="Tu nube, tu PC y tu Pin: qué versión tienen y actualizarlos" onClick={ir("actualizar", "Actualización de software")} />}
        <Fila icono={<Ico.check />} t="Seguridad" s={EN_APP_NATIVA ? "Face ID, tus sesiones, actividad y tus datos" : "Tus sesiones, actividad y tus datos"} onClick={() => abrir({ que: "seguridad" })} />
      </Grupo>
      <Grupo titulo={(a && a.asistente) || "Ónix"}>
        <Fila icono={<Ico.perfil />} t="Tú y tu asistente" s={a ? [a.usuario || "Sin nombre", a.ciudad].filter(Boolean).join(" · ") : ""} onClick={ir("tu", "Tú y tu asistente")} />
        <Fila icono={<Ico.widget />} t="Qué puede hacer" s={a && a.modulos ? Object.values(a.modulos).filter((m) => m.activo).map((m) => m.nombre).join(", ") || "Lo básico" : ""} onClick={ir("modulos", "Qué puede hacer")} />
        <Fila icono={<Ico.terminal />} t="Tu cuenta de Claude" s={a ? (a.llave_gamz ? "Incluida con tu Ónix" : (a.claves || {}).api_key ? "Conectada" : a.cliente && a.claude_listo ? "Lista" : "Conecta tu Claude Pro para que piense con tu plan") : ""} onClick={ir("cuenta_claude", "Tu cuenta de Claude")} />
        {mod("llamadas") && <Fila icono={<Ico.telefono />} t="Llamadas" s={a ? (!(a.claves || {}).bland_clave ? "Que llame por ti y conteste tu número · falta tu clave" : a.recepcion ? "Llama por ti y contesta tu número" : "Llama por ti · toca para que también conteste") : ""} onClick={ir("llamadas", "Llamadas")} />}
        <Fila icono={<Ico.onix />} t="Voz y respuestas" s="Qué tanto habla, su voz y qué cerebro usa" onClick={ir("voz", "Voz y respuestas")} />
        <Fila icono={<Ico.micro />} t="Cómo te escucha" s="Solo tu voz, interrumpirlo, seguir sin repetir su nombre" onClick={ir("escucha", "Cómo te escucha")} />
        <Fila icono={<Ico.rutinas />} t="Rutinas" s="«Buenos días», «modo estudio» y las tuyas" onClick={ir("rutinas", "Rutinas")} />
        {deTi}
      </Grupo>

      <Grupo titulo={mod("grabaciones") ? "Clases y grabaciones" : "Tu día"}>
        {mod("grabaciones") && <Fila icono={<Ico.plantilla />} t="Plantillas de notas" s="Cómo se hacen las notas de tus clases y juntas" onClick={() => abrir({ que: "plantillas" })} />}
        {mod("grabaciones") && <Fila icono={<Ico.grab />} t="Ajustes de grabaciones" s="Separar quién habla en tus clases" onClick={ir("grabaciones", "Ajustes de grabaciones")} />}
        <Fila icono={<Ico.hoy />} t="Resumen de la mañana y la noche" s={a ? [a.resumen_activo && `Mañana ${a.resumen_hora}`, a.noche_resumen && `noche ${a.noche_resumen_hora}`].filter(Boolean).join(" · ") || "Apagados" : ""} onClick={ir("manana", "Resumen de la mañana y la noche")} />
        {mod("escuela") && <Fila icono={<Ico.escuela />} t="Estudio y semana" s="Repasos antes de examen y tu semana del domingo" onClick={ir("estudio", "Estudio y semana")} />}
      </Grupo>

      {conPin && <Grupo titulo="Ónix Pin">
        <Fila icono={<Ico.alarma />} t="Alarmas y timers" s={a ? alarmasResumen(a.alarmas) : ""} onClick={ir("alarmas", "Alarmas y timers")} />
        <Fila icono={<Ico.caratulas />} t="Carátulas" s="Cuáles trae, en qué orden y qué se ve" onClick={() => abrir({ que: "caratulas" })} />
        <Fila icono={<Ico.boton />} t="Cómo te contesta" s={a ? CONTESTA[a.pin_contesta || "poco"][0] : ""} onClick={ir("contesta_pin", "Cómo te contesta")} />
        <Fila icono={<Ico.pin />} t="Pantalla y modo noche" s={a ? (a.noche_activa ? `Noche de ${a.noche_desde}:00 a ${a.noche_hasta}:00` : "Modo noche apagado") : ""} onClick={ir("pantalla_pin", "Pantalla y modo noche")} />
        <Fila icono={<Ico.nube />} t="Conexión" s={a ? (!a.tiene_pc ? "Con tu nube" : a.pin_nube ? "Con tu PC, y por la nube si está apagada" : "Solo con tu PC") : ""} onClick={ir("conexion", "Conexión del Pin")} />
      </Grupo>}
      {!conPin && <Grupo titulo="Alarmas">
        <Fila icono={<Ico.alarma />} t="Alarmas y timers" s={a ? alarmasResumen(a.alarmas) : ""} onClick={ir("alarmas", "Alarmas y timers")} />
      </Grupo>}

      <Grupo titulo="Avisos">
        <Fila icono={<Ico.campana />} t="Avisos y alarmas en tu cel" s="Notificaciones con «Ya» y «10 min más»" onClick={ir("avisos_cel", "Avisos en tu cel")} />
        <Fila icono={<Ico.timer />} t="Tiempo y enfoque" s={a ? [a.silencio_activo && `Silencio de ${a.silencio_desde}:00 a ${a.silencio_hasta}:00`, a.pausa_activa && `pausa a los ${a.pausa_minutos} min`].filter(Boolean).join(" · ") || "Horas de silencio y Recordatorio de pausa, apagados" : ""} onClick={ir("enfoque", "Tiempo y enfoque")} />
        <Fila icono={<Ico.onix />} t="Respuestas en audio" s={a ? ({ pedido: "Solo si se lo pides", siempre: "Siempre con audio", nunca: "Solo texto" }[a.audio_al_cel] || "") : ""} onClick={ir("respuestas_cel", "Respuestas en audio")} />
        {(!a || a.tiene_pc) && <Fila icono={<Ico.pc />} t="Notificaciones de Windows" s="Las de tu PC, en la isla y al cel" onClick={ir("notif", "Notificaciones de Windows")} />}
      </Grupo>

      <Grupo titulo="Cuentas">
        <Fila icono={<Ico.correo />} t="Gmail y Calendar" s={a ? (a.gmail ? a.gmail : "Sin conectar") : ""} onClick={ir("google", "Gmail y Calendar")} />
        {mod("escuela") && <Fila icono={<Ico.escuela />} t="Escuela (Canvas)" s={a ? (a.canvas ? "Conectado · avisa un día antes" : "Sin conectar") : ""} onClick={ir("canvas", "Escuela (Canvas)")} />}
        <Fila icono={<Ico.musica />} t="Spotify" s={a ? (a.spotify ? "Conectado" : a.cliente ? "Te abre tus canciones" : "Sin conectar") : ""} onClick={ir("spotify", "Spotify")} />
      </Grupo>

      <Grupo titulo="Personal">
        <Fila icono={<Ico.contactos />} t="Contactos" s={a ? `${a.contactos || 0} para WhatsApp` : ""} onClick={ir("contactos", "Contactos")} />
        <Fila icono={<Ico.firma />} t="Tu firma" s="Para que firme tus PDF y Word cuando le digas «fírmalo»" onClick={ir("firma", "Tu firma")} />
        {mod("compras") && <Fila icono={<Ico.carrito />} t="Compras" s={a && a.tope_compra != null ? `Hasta $${Number(a.tope_compra).toLocaleString("es-MX")} por compra${a.tope_mes != null ? ` · $${Number(a.tope_mes).toLocaleString("es-MX")} al mes` : ""}` : ""} onClick={ir("compras", "Compras")} />}
      </Grupo>

      {misModulos.length > 0 && (
        <Grupo titulo="Tus módulos">
          {mod("negocio") && <Fila icono={<Ico.gamz />} t={(a && a.negocio_nombre) || "Tu negocio"} s="Seguimientos de prospectos y cotizaciones" onClick={ir("gamz", (a && a.negocio_nombre) || "Tu negocio")} />}
          {mod("programador") && <Fila icono={<Ico.terminal />} t="Claude Code" s="Permisos al cel cuando no estás" onClick={ir("claude", "Claude Code")} />}
          {mod("pedidos") && <Fila icono={<Ico.etiqueta />} t="Pedidos y precios" s="Rastreo de paquetes y alertas de precio" onClick={ir("pedidos", "Pedidos y precios")} />}
        </Grupo>
      )}

      <Grupo titulo="Conectar">
        <Fila icono={<Ico.terminal />} t="Claude (escritorio y claude.ai)" s="Usa a tu asistente desde Claude" onClick={ir("conector", "Conectar con Claude")} />
        {(!a || a.tiene_pc) && !(a && a.cliente) && <Fila icono={<Ico.nube />} t="Tu PC y tu nube" s="Tus archivos y proyectos iguales en las dos" onClick={() => abrir({ que: "pc_nube", de: "Ajustes" })} />}
        {(!a || a.tiene_pc) && <Fila icono={<Ico.pc />} t="Escritorio de tu PC" s="Ves tu pantalla y la manejas desde aquí" onClick={() => abrir({ que: "pc", de: "Ajustes" })} />}
        {enTuRed && !(a && a.cliente) && <Fila icono={<Ico.nube />} t="Escritorio de la nube" s="Con Tailscale prendido: inicia sesión, resuelve un captcha o paga lo que Ónix dejó listo" onClick={abrirEscritorioNube} />}
        {!(a && a.cliente) && <Fila icono={<Ico.pcnube />} t="Tus compus" s="Cuál te atiende, en qué orden, agregar otra" onClick={() => abrir({ que: "compus", de: "Ajustes" })} />}
        {/* «Ónix en tu PC» (antes «Tu PC», igual que el escritorio de arriba y el botón de Inicio, y eran dos cosas distintas) */}
        <Fila icono={<Ico.pc />} t={a && a.tiene_pc ? "Ónix en tu PC" : "Agregar tu PC"} s={a && a.tiene_pc ? (a.pc ? "Prendida" : "Apagada") : "Opcional: abre apps, ve tu pantalla y graba en la compu"} onClick={ir("pc", a && a.tiene_pc ? "Ónix en tu PC" : "Agregar tu PC")} />
      </Grupo>

      <Grupo titulo="Esta app">
        <Fila icono={<Ico.onix />} t="Volver a ver la bienvenida" s="Para cambiar todo de una vez" onClick={() => document.dispatchEvent(new Event("onix-bienvenida"))} />
        {extras}
      </Grupo>

  </>;
  return (
    <Pantalla titulo="Ajustes" recargar={cargar}>
      <div className="buscador en-ajustes"><Ico.lupa />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Buscar en Ajustes" aria-label="Buscar en Ajustes"
          enterKeyHint="search" autoCorrect="off" autoCapitalize="off" spellCheck={false}
          onKeyDown={(e) => { if (e.key === "Enter") e.target.blur(); if (e.key === "Escape") setQ(""); }} />
        {q && <button className="borrar" aria-label="Borrar búsqueda" onClick={() => setQ("")}><Ico.x /></button>}
      </div>
      {q.trim() ? <ResultadosAjustes q={q} a={a} abrir={abrir} buscar={buscar} contenido={<>{contenido}{alFinal}</>} acciones={acciones} /> : <>
      <button className="perfil" onClick={ir("tu", "Tú y tu asistente")}>
        {/* como la tarjeta de tu cuenta en Ajustes del iPhone: tu inicial en un círculo, tu nombre y cómo está todo */}
        <span className="perfil-a" aria-hidden="true">{((a && a.usuario) || "").trim().charAt(0).toUpperCase() || <Ico.perfil />}</span>
        <span className="perfil-txt">
        <div className="perfil-n">{(a && a.usuario) || "Tú"}</div>
        <div className="perfil-s">{!a ? "Cargando" : !a.tiene_pc ? `${a.asistente || "Ónix"} vive en tu nube · funciona con puro celular`
          : a.pc ? "Tu PC está prendida · todo se guarda en ella y en tu nube" : "Tu PC está apagada · se aplica en tu nube y le llega al prenderla"}</div>
        </span>
        <span className="chev"><Ico.chevD /></span>
      </button>
      {contenido}
      {alFinal}
      </>}
      <HojaOlvidar abierta={!!olvidar} inicio={olvidar || "menu"} cerrar={() => setOlvidar("")} nombre={(a && a.asistente) || "Ónix"} />
      <Hoja abierta={reinicio} cerrar={() => !reiniciando && setReinicio(false)} titulo="¿Reinicio Ónix?">
        <div className="nota">{a && a.tiene_pc && !a.pc ? "Tu PC está apagada: se reinicia en tu nube." : a && !a.tiene_pc ? "Se apaga y se vuelve a prender solo." : "Se cierra en tu PC y se vuelve a abrir solo."} Si estaba haciendo algo, lo deja a la mitad.</div>
        <div className="pad" style={{ display: "grid", gap: 10, paddingBottom: 8 }}>
          <button className="btn" disabled={reiniciando} onClick={reiniciar}>{reiniciando ? "Reiniciando" : "Sí, reiniciar"}</button>
          <button className="btn borde" disabled={reiniciando} onClick={() => setReinicio(false)}>Cancelar</button>
        </div>
      </Hoja>
      <Hoja abierta={reset} cerrar={() => !resetando && setReset(false)} titulo="¿Regreso todo a como venía?">
        <div className="nota">Tus ajustes de voz, avisos, el Pin y la isla quedan como cuando instalaste Ónix. Tus datos se quedan igual.</div>
        <div className="pad" style={{ display: "grid", gap: 10, paddingBottom: 8 }}>
          <button className="btn peligro" disabled={resetando} onClick={hacerReset}>{resetando ? "Regresando" : "Sí, regresar a como venía"}</button>
          <button className="btn borde" disabled={resetando} onClick={() => setReset(false)}>Cancelar</button>
        </div>
      </Hoja>
    </Pantalla>
  );
}

function ResultadosAjustes({ q, a, abrir, contenido, acciones = [], buscar }) {
  const res = buscarAjustes(contenido, q, a);
  const palabras = sinAcentos(q).split(/\s+/).filter(Boolean);
  const hay = acciones.filter((x) => palabras.every((w) => sinAcentos(`${x.t} ${x.claves || ""}`).includes(w)));
  // al final: lo mismo en toda la app (pantallas, grabaciones, Tu vida), por si no era un ajuste
  const enTodo = buscar && <Grupo>
    <Fila icono={<Ico.lupa />} t="Buscar en toda la app" s={`«${q.trim()}» en pantallas, grabaciones y Tu vida`} onClick={() => buscar(q.trim())} />
  </Grupo>;
  if (!res.length && !hay.length) return <>
    <p className="ajustes-nada">Nada en Ajustes con «{q.trim()}». Prueba con otra palabra, como voz, alarma o Pin.</p>
    {enTodo}
  </>;
  return <>
    {hay.length > 0 && <Grupo>
      {hay.map((x) => <Fila key={x.t} chev={false} icono={x.icono} peligro={x.peligro} t={x.t} s={x.s} onClick={x.hacer} />)}
    </Grupo>}
    {res.length > 0 && <Grupo>
      {res.map((r) => (
        <Fila key={r.id || r.t} icono={r.icono} peligro={r.peligro} t={r.t} s={r.dentro.length ? r.dentro.join(", ") : r.s}
          onClick={r.dentro.length ? () => abrir({ que: "ajuste", id: r.id, titulo: r.onClick.titulo, resaltar: r.dentro[0] }) : r.onClick} />
      ))}
    </Grupo>}
    {enTodo}
  </>;
}

function alarmasResumen(ls) {
  const on = (ls || []).filter((x) => x.on);
  if (!on.length) return "Ninguna prendida";
  const sig = on[0];
  return `${on.length} prendida${on.length > 1 ? "s" : ""} · la siguiente ${sig.hora}`;
}

// ---------------------------------------------------------------- páginas
export function PaginaAjuste({ id, titulo, atras, de = "Ajustes", resaltar }) {
  const { a, poner, error, cargar } = useAjustes();
  const caja = useRef(null);
  const listo = !!a;
  useEffect(() => {                                    // vienes de la búsqueda: te lleva a esa fila y la marca un momento
    if (!resaltar || !listo || !caja.current) return;
    const fila = [...caja.current.querySelectorAll(".fila .t, .cab span, summary, .btn")].find((x) => x.textContent.trim() === resaltar);
    const plegada = fila && fila.closest("details");
    if (plegada) plegada.open = true;                 // «Si tu PC dejó de conectarse con tu nube»: se abre sola
    const el = fila && (fila.closest(".fila") || plegada || fila.closest(".grupo") || fila);
    if (!el) return;
    el.scrollIntoView({ block: "center" });
    el.classList.add("resaltada");
    const t = setTimeout(() => el.classList.remove("resaltada"), 1600);
    return () => clearTimeout(t);
  }, [resaltar, listo]);
  useEffect(() => callarVoz, []);                       // al salir de Voz, que no se quede sonando la muestra
  const aviso = useAviso();
  const cuerpo = !a ? <Esqueleto filas={5} /> : error ? <Grupo><Fila chev={false} t="No se pudieron leer los ajustes" s={error} /></Grupo> : PAGINAS[id] ? PAGINAS[id](a, poner, cargar, aviso) : null;
  return (
    <Pantalla titulo={titulo} recargar={cargar} izq={<button className="atras" onClick={atras}><Ico.chevI /><span>{de}</span></button>}>
      <div ref={caja}>{cuerpo}</div>
    </Pantalla>
  );
}

const VOCES = [["Dalia (México)", "es-MX-DaliaNeural"], ["Jorge (México)", "es-MX-JorgeNeural"], ["Álvaro (España)", "es-ES-AlvaroNeural"]];
// unos segundos de cómo suena cada voz (la hace tu Ónix una vez y la guarda)
let sonando = null;
export function callarVoz() {                     // al pasar de pantalla, que no se siga oyendo la muestra
  try { if (sonando) { sonando.pause(); sonando.src = ""; sonando = null; } } catch (e) { /* nada */ }
}
export function oirVoz(v, fallo) {
  try {
    if (sonando) sonando.pause();
    const a = new Audio("/app/voz_muestra?voz=" + encodeURIComponent(v)); sonando = a;
    a.onerror = () => sonando === a && fallo && fallo("No se pudo cargar cómo suena. Intenta otra vez en un momento.");
    a.play().catch(() => {});
  } catch (e) { /* sin audio */ }
}

// (dic 2026: se quitaron «modo» y «reiniciar»: ninguna fila, aviso ni ruta las abría; Reiniciar Ónix vive en la raíz
// de Ajustes con su hoja, y el ajuste «modo» sigue en la config de Ónix)
const PAGINAS = {
  voz: (a, p, c, aviso) => <>
    <ModoCerebro a={a} poner={p} />
    <Grupo titulo="Cómo habla">
      <FilaSeg t="Qué tanto habla" s="Breve: una frase y lo demás queda escrito." valor={a.habla} cambiar={(v) => p("habla", v)}
        opciones={[["Callado", "callado"], ["Breve", "breve"], ["Platicador", "platicador"]]} />
      <FilaSeg t="Cómo te habla" s={({ respetuoso: "De usted, formal y sin apodos.", compa: "Bien relajado, con sus «qué onda» y alguna grosería ligera.",
        casual: "Casual pero educado, con un «jefe» de vez en cuando." })[a.tono || "casual"]}
        valor={a.tono || "casual"} cambiar={(v) => p("tono", v)}
        opciones={[["Respetuoso", "respetuoso"], ["Casual", "casual"], ["De compas", "compa"]]} />
      <FilaSeg t="Velocidad" valor={a.velocidad} cambiar={(v) => p("velocidad", v)} opciones={[["Normal", "+0%"], ["Rápida", "+8%"], ["Muy rápida", "+16%"]]} />
    </Grupo>
    <Grupo titulo="Voz" pie={a.voz_motor === "piper"
      ? "Toca una para oírla. Las voces de Microsoft no contestan por ahora y suenan con Piper, que es más robótica. Con tu clave de Azure abajo suenan siempre las de siempre."
      : "Toca una para oírla."}>
      {VOCES.map(([t, v]) => <Fila key={v} chev={false} t={t} valor={a.voz === v ? <Ico.check /> : null} onClick={() => { p("voz", v); oirVoz(v, aviso); }} />)}
    </Grupo>
    <Grupo titulo="Voces de Microsoft (Azure)" pie="Opcional, de respaldo. Las voces de siempre salen gratis; si Microsoft las vuelve a cerrar, con tu clave siguen igual.">
      <FilaClave k="azure_voz_clave" t="Clave de Azure Speech" a={a} cargar={c} />
      <FilaClave k="azure_voz_region" t="Región" a={a} cargar={c} visible />
    </Grupo>
    <PasoAPaso id="azure" abierta={!(a.claves || {}).azure_voz_clave} />
    <Grupo titulo="Cerebro" pie="Automático: Haiku para lo corto (rápido y gasta poco) y Sonnet para compras, formularios y código. Las tareas del Tec van con Opus. Los Proyectos van con Sonnet: Normal alcanza para casi todo, Más cuidado piensa más y gasta más.">
      <FilaSeg t="Órdenes" valor={a.cerebro} cambiar={(v) => p("cerebro", v)} opciones={[["Automático", "auto"], ["Haiku", "haiku"], ["Sonnet", "sonnet"]]} />
      <FilaSeg t="Tareas y trabajos largos" valor={a.tareas} cambiar={(v) => p("tareas", v)} opciones={[["Opus", "opus"], ["Sonnet", "sonnet"]]} />
      <FilaSeg t="Proyectos" valor={a.proyectos_esfuerzo} cambiar={(v) => p("proyectos_esfuerzo", v)} opciones={[["Normal", "medium"], ["Más cuidado", "high"]]} />
      <FilaToggle t="Corrector de ortografía" s="Revisa lo que escribe en documentos y mensajes" on={a.corrector} cambiar={(v) => p("corrector", v)} />
    </Grupo>
  </>,
  escucha: (a, p) => <Grupo pie={a.tiene_pc ? "Para «Solo mi voz», frente a tu PC dile «registra mi voz» y lee las 5 frases que te pide en la isla." : ""}>
    {a.tiene_pc && <FilaToggle t="Solo mi voz" s="En tu PC, ignora a otras personas que hablen cerca" on={a.solo_mi_voz} cambiar={(v) => p("solo_mi_voz", v)} />}
    <FilaToggle t="Interrumpir hablando" s="Si le hablas mientras contesta, se calla y te escucha" on={a.interrumpir} cambiar={(v) => p("interrumpir", v)} />
    <FilaToggle t="Seguir sin repetir el nombre" s="Después de contestarte te escucha unos segundos más" on={a.followup} cambiar={(v) => p("followup", v)} />
    {a.tiene_pc && <FilaToggle t="Contar mis horas por proyecto" s="Anota cuánto trabajas en cada carpeta de tu PC" on={a.contar_horas} cambiar={(v) => p("contar_horas", v)} />}
  </Grupo>,
  manana: (a, p) => <>
    <Grupo titulo="En la mañana" pie="Te llega el clima, tus recordatorios del día, cómo vas con tus entregas y las fechas que se dijeron en tus clases (exámenes, entregas) de esta semana.">
      <FilaToggle t="Mandarlo a la app" on={a.resumen_activo} cambiar={(v) => p("resumen_activo", v)} />
      <div className="fila"><span className="cuerpo"><div className="t">Hora</div></span>
        <input className="hora-in" type="time" aria-label="Hora del resumen de la mañana" value={a.resumen_hora} onChange={(e) => p("resumen_hora", e.target.value)} /></div>
      <div className="fila"><span className="cuerpo"><div className="t">Tu ciudad</div><div className="s">Para el clima</div></span>
        <input className="texto-in" aria-label="Tu ciudad" value={a.ciudad} onChange={(e) => p("ciudad", e.target.value)} /></div>
    </Grupo>
    <Grupo titulo="En la noche" pie="Solo si grabaste algo ese día: de cada clase lo principal, lo que quedó pendiente, lo que marcaste y lo que viene mañana.">
      <FilaToggle t="Lo que se grabó hoy" on={a.noche_resumen} cambiar={(v) => p("noche_resumen", v)} />
      <div className="fila"><span className="cuerpo"><div className="t">Hora</div></span>
        <input className="hora-in" type="time" aria-label="Hora del resumen de la noche" value={a.noche_resumen_hora} onChange={(e) => p("noche_resumen_hora", e.target.value)} /></div>
    </Grupo>
  </>,
  rutinas: (a, p) => <Rutinas a={a} poner={p} />,
  alarmas: (a, p) => <Alarmas a={a} poner={p} />,
  contesta_pin: (a, p) => <>
    <Grupo titulo="Cuando le hablas al Pin" pie={CONTESTA[a.pin_contesta || "poco"][1]}>
      <FilaSeg t="Contesta" valor={a.pin_contesta || "poco"} cambiar={(v) => p("pin_contesta", v)} opciones={[["Silencio", "silencio"], ["Poco", "poco"], ["Habla", "habla"]]} />
    </Grupo>
    <Grupo titulo="El botón del puntito lila" pie="El switch de mute, el del otro lado, apaga el micrófono de verdad y no se configura.">
      <Fila chev={false} t="Un toque" s="Empieza a grabar la clase. El puntito se queda prendido mientras graba." />
      <Fila chev={false} t="Otro toque mientras graba" s="Marca ese momento, como «esto viene en el examen»." />
      <Fila chev={false} t="Mantenerlo 2 segundos" s="Termina la grabación y se va a resumir." />
    </Grupo>
  </>,
  pantalla_pin: (a, p) => <>
    <Grupo titulo="Pantalla">
      <FilaSeg t="Regresar a las caritas" valor={a.volver} cambiar={(v) => p("volver", v)} opciones={[["15 s", 15], ["20 s", 20], ["30 s", 30], ["1 min", 60]]} />
      <FilaSeg t="Dormirse" s="Apaga la pantalla si no lo usas" valor={a.dormir} cambiar={(v) => p("dormir", v)} opciones={[["1 min", 60], ["5 min", 300], ["Nunca", 0]]} />
      <FilaToggle t="Notificaciones en el Pin" s="Las de tus apps importantes, un momento en su pantalla" on={a.notif_pin} cambiar={(v) => p("notif_pin", v)} />
    </Grupo>
    <Grupo titulo="Modo noche" pie="Caritas dormidas, brillo bajito y solo suenan las alarmas.">
      <FilaToggle t="Modo noche" on={a.noche_activa} cambiar={(v) => p("noche_activa", v)} />
      <div className="fila"><span className="cuerpo"><div className="t">Empieza</div></span>
        <select className="sel-in" value={a.noche_desde} onChange={(e) => p("noche_desde", +e.target.value)}>{horas()}</select></div>
      <div className="fila"><span className="cuerpo"><div className="t">Se quita</div></span>
        <select className="sel-in" value={a.noche_hasta} onChange={(e) => p("noche_hasta", +e.target.value)}>{horas()}</select></div>
    </Grupo>
  </>,
  enfoque: (a, p) => <>
    <Grupo titulo="Horas de silencio" pie="En ese horario Ónix no manda al cel avisos que pueden esperar: se quedan en Inicio para cuando abras la app. Las alarmas, los timers, los recordatorios, los permisos y lo urgente siguen llegando.">
      <FilaToggle t="Horas de silencio" on={a.silencio_activo} cambiar={(v) => p("silencio_activo", v)} />
      {a.silencio_activo && <>
        <div className="fila"><span className="cuerpo"><div className="t">Empieza</div></span>
          <select className="sel-in" value={a.silencio_desde} onChange={(e) => p("silencio_desde", +e.target.value)}>{horas()}</select></div>
        <div className="fila"><span className="cuerpo"><div className="t">Termina</div></span>
          <select className="sel-in" value={a.silencio_hasta} onChange={(e) => p("silencio_hasta", +e.target.value)}>{horas()}</select></div>
      </>}
    </Grupo>
    <Grupo titulo="Recordatorio de pausa" pie="Un aviso chico arriba cuando llevas un rato largo en la app. Se quita con un toque y no detiene nada: es un recordatorio de lo que escogiste, no un límite.">
      <FilaToggle t="Recordatorio de pausa" on={a.pausa_activa} cambiar={(v) => p("pausa_activa", v)} />
      {a.pausa_activa && <>
        <FilaSeg t="Después de" s="Minutos seguidos con la app abierta" valor={a.pausa_minutos} cambiar={(v) => p("pausa_minutos", v)}
          opciones={[["15", 15], ["30", 30], ["45", 45], ["60", 60], ["90", 90]]} />
        <FilaSeg t="O al pasar de" s="Órdenes desde la app en una hora" valor={a.pausa_ordenes} cambiar={(v) => p("pausa_ordenes", v)}
          opciones={[["15", 15], ["25", 25], ["40", 40], ["No contar", 0]]} />
      </>}
    </Grupo>
  </>,
  conexion: (a, p) => <>
    <div className="conexion-dibujo">
      <div className={"nodo" + (a.pc ? " on" : "")}>PC</div><span className="linea-c" />
      <div className="nodo on pin">Pin</div><span className={"linea-c" + (a.pin_nube ? "" : " off")} />
      <div className={"nodo" + (a.pin_nube ? " on" : "")}>Nube</div>
    </div>
    <Grupo pie="Con tu PC prendida el Pin habla con ella (es más rápida). Si está apagada, habla con la nube por un túnel cifrado (WireGuard) que solo abre con la llave del Pin: la app, el Atajo y el Pin siguen funcionando con puro celular.">
      <FilaToggle t="Usar la nube si mi PC está apagada" on={a.pin_nube} cambiar={(v) => p("pin_nube", v)} />
      <Fila chev={false} t="Ahorita habla con" valor={a.pin_cerca ? (a.pc ? "Tu PC" : "La nube") : "Desconectado"} />
      <Fila chev={false} t="Wi-Fi del Pin" s="Se cambia en el Pin: perilla › Configuración › Wi-Fi" valor={a.pin_wifi || "—"} />
    </Grupo>
    <Grupo titulo="Ónix Pin">
      <Fila icono={<Ico.pin />} t="Comprar otro Pin" s="Para alguien más de tu casa, o para el Walkie" onClick={() => window.open(ENLACES.pin_comprar, "_blank")} />
      <Fila icono={<Ico.pin />} t="Qué es Ónix" s={ENLACES.pin_info.replace("https://", "")} onClick={() => window.open(ENLACES.pin_info, "_blank")} />
    </Grupo>
  </>,
  avisos_cel: (a, p, c) => <>
    <AvisosCel />
    {a.tiene_pc !== false && <Grupo titulo="Walkie en tu compu" pie="Cuando un amigo te manda una nota de voz, sale en la gomita de la compu que estés usando: la oyes y le contestas ahí. En el Pin y aquí te sigue llegando igual.">
      <FilaToggle t="Notas del Walkie en tu compu" on={!a.walkie_pc_silencio} cambiar={(v) => p("walkie_pc_silencio", !v)} />
    </Grupo>}
    {!a.cliente && <Grupo titulo="Si prefieres otra app" pie="Pushover (iPhone) y ntfy (Android) suenan como alarma aunque tengas el cel en silencio. Solo hacen falta si no activas los avisos de arriba.">
      <Fila chev={false} t="iPhone (Pushover)" valor={a.pushover ? "Conectado" : "Sin conectar"} />
      <Fila chev={false} t="Android (ntfy)" valor={a.ntfy ? "Conectado" : "Sin conectar"} />
      {a.repetir_alarma != null && <Fila chev={false} t="Que suene cada" valor={`${a.repetir_alarma} s`} />}
    </Grupo>}
    {!a.cliente && <Grupo titulo="Llaves de Pushover" pie="Toca cada una: ahí mismo te dice dónde sacarla.">
      <FilaClave k="pushover_usuario" t="User Key" a={a} cargar={c} />
      <FilaClave k="pushover_token" t="API Token" a={a} cargar={c} />
    </Grupo>}
    {!a.cliente && <PasoAPaso id="pushover" abierta={false} />}
  </>,
  respuestas_cel: (a, p) => <Grupo pie="Cuando le escribes desde aquí, además del texto te deja la respuesta con su voz en Inicio › Tu buzón.">
    <FilaSeg t="Respuestas con audio" valor={a.audio_al_cel} cambiar={(v) => p("audio_al_cel", v)} opciones={[["Si lo pido", "pedido"], ["Siempre", "siempre"], ["Nunca", "nunca"]]} />
  </Grupo>,
  notif: (a, p) => <Grupo pie="Solo funciona con tu PC prendida: son las notificaciones que le llegan a Windows.">
    <FilaToggle t="Leer mis notificaciones" s="Aparecen en la isla y en el Pin" on={a.notif_win} cambiar={(v) => p("notif_win", v)} />
    <FilaToggle t="Reenviarlas al cel si no estoy" s="Si llevas 5 min sin tocar la PC" on={a.notif_reenviar} cambiar={(v) => p("notif_reenviar", v)} />
    <Fila chev={false} multi t="De estas apps" s={(a.notif_apps || []).join(", ") || "Todas"} />
  </Grupo>,
  google: (a, p, c) => hayToque(a, "google") && !(a.claves || {}).gmail_clave ? <>
    <ConexionToque red="google" a={a} cargar={c} />
    <Plegable titulo="Otra forma (contraseña de app)">
      <Grupo pie="Solo si quieres que también mande correos desde tu Gmail. No es tu contraseña normal: es una de 16 letras.">
        <FilaClave k="gmail_correo" t="Tu correo" a={a} cargar={c} visible />
        <FilaClave k="gmail_clave" t="Contraseña de app" a={a} cargar={c} />
      </Grupo>
      <PasoAPaso id="gmail" abierta={false} />
    </Plegable>
  </> : <>
    <Grupo pie="Solo lectura: cuántos correos sin leer y de quién, y tu agenda.">
      <Fila chev={false} t="Gmail" valor={a.gmail || "Sin conectar"} />
      <Fila chev={false} t="Calendario" valor={a.calendario ? "Conectado" : "Sin conectar"} />
    </Grupo>
    <Grupo titulo="Gmail" pie="No es tu contraseña normal: es una de 16 letras que solo sirve para leer.">
      <FilaClave k="gmail_correo" t="Tu correo" a={a} cargar={c} visible />
      <FilaClave k="gmail_clave" t="Contraseña de app" a={a} cargar={c} />
    </Grupo>
    <Grupo titulo="Calendario">
      <FilaClave k="calendario_ical" t="Enlace iCal" a={a} cargar={c} />
    </Grupo>
    <PasoAPaso id="gmail" abierta={!a.gmail} />
    <PasoAPaso id="calendario" abierta={!a.calendario} />
  </>,
  canvas: (a, p, c) => <>
    <Grupo>
      <Fila chev={false} t="Calendario de Canvas" valor={a.canvas ? "Conectado" : "Sin conectar"} />
      <FilaToggle t="Avisarme un día antes" s="En la isla y en la app, 24 h antes de cada entrega" on={a.canvas_avisar} cambiar={(v) => p("canvas_avisar", v)} />
    </Grupo>
    <Grupo>
      <FilaClave k="canvas_ical" t="Enlace del calendario" a={a} cargar={c} />
    </Grupo>
    <PasoAPaso id="canvas" abierta={!a.canvas} />
  </>,
  spotify: (a, p, c) => hayToque(a, "spotify") ? <>   {/* de un toque desde el cel (portal) aunque tengas un Client ID viejo */}
    <ConexionToque red="spotify" a={a} cargar={c} />
    {a.spotify_suena && <Grupo><Fila chev={false} multi t="Sonando ahora" s={a.spotify_suena} /></Grupo>}
  </> : a.cliente && !(a.claves || {}).spotify_client_id ? <>
    {/* clientes: Spotify solo deja conectar 5 cuentas por app; sin conectar, Ónix igual encuentra la canción exacta */}
    <Grupo pie="Dile «pon Déjalo de Los Ángeles Azules» y te manda la canción exacta para abrirla en tu Spotify con un toque. No hace falta conectar nada.">
      <Fila chev={false} icono={<Ico.musica />} t="Spotify" valor={<span className="conectado-ok">Listo</span>} />
    </Grupo>
  </> : <>
    <Grupo>
      <Fila chev={false} t="Spotify" valor={a.spotify ? "Conectado" : "Sin conectar"} />
      {a.spotify_suena && <Fila chev={false} multi t="Sonando ahora" s={a.spotify_suena} />}
    </Grupo>
    <Grupo pie={a.spotify ? undefined : "Este modo viejo abre Spotify en la pantalla de tu PC o tu Mac (no en el cel): ve a la compu, entra y dale Aceptar. Para conectarlo desde el cel de un toque, tu Spotify tiene que estar dado de alta en el portal."}>
      <FilaClave k="spotify_client_id" t="Client ID" a={a} cargar={c} />
      {!a.spotify && <ConectarSpotify cargar={c} />}
    </Grupo>
    <PasoAPaso id="spotify" abierta={!a.spotify} />
  </>,
  llamadas: (a, p, c) => <>
    <Grupo titulo="Llamadas por teléfono" pie="Ónix llama por ti para darle un recado a alguien, pedir comida o hacer citas, y te cuenta cómo salió. Antes de marcar te dice qué va a decir y pregunta «¿Le marco?», como Siri. Cada minuto lo cobra Bland.">
      <FilaClave k="bland_clave" t="Clave de Bland" a={a} cargar={c} />
      {(a.claves || {}).bland_clave && <div className="fila"><span className="cuerpo"><div className="t">Voz</div>
        <div className="s multi">Vacío: Ricky Morales, voz latina. Para otra, escoge en Bland › Voices y pega su ID o su nombre.</div></span>
        <CajaTexto valor={a.voz_llamadas} max={80} placeholder="Automática" guardar={(v) => p("voz_llamadas", v)} /></div>}
      {(a.claves || {}).bland_clave && <div className="fila"><span className="cuerpo"><div className="t">Tu cel</div>
        <div className="s multi">Para «llámame» y para pasarte recados</div></span>
        <CajaTexto valor={a.mi_numero} max={18} placeholder="55 1234 5678" guardar={(v) => p("mi_numero", v)} /></div>}
    </Grupo>
    {(a.claves || {}).bland_clave && <Grupo titulo="Que Ónix conteste" pie={a.recados === "urgente"
      ? "Todos los recados te llegan a la app y, si es urgente, además te llama."
      : a.recados === "llamada" ? "Te llama para darte cada recado. Si no contestas, te llega a la app." : "Cada recado te llega a la app en cuanto cuelgan."}>
      <FilaToggle t="Contestar llamadas" s={a.numero_onix
        ? `Cuando alguien marca al ${a.numero_onix}, Ónix contesta, toma el recado y te lo pasa.`
        : "Compra un número en Bland (paso 4 de la guía) y Ónix contesta las llamadas y te pasa el recado."}
        on={a.recepcion} cambiar={(v) => p("recepcion", v)} />
      {a.recepcion && <>
        <FilaSeg t="El recado te llega" valor={a.recados} cambiar={(v) => p("recados", v)}
          opciones={[["En la app", "app"], ["Me llama", "llamada"], ["Si es urgente", "urgente"]]} />
      </>}
    </Grupo>}
    <PasoAPaso id="bland" abierta={!(a.claves || {}).bland_clave} />
  </>,
  contactos: (a, p, c) => <Contactos a={a} cargar={c} />,
  estudio: (a, p) => <>
    <Grupo titulo="Estudio">
      <FilaToggle t="Repaso antes de examen" s="Te arma preguntas de tus clases unos días antes" on={a.repaso} cambiar={(v) => p("repaso", v)} />
    </Grupo>
    <Grupo titulo="Tu semana" pie="El domingo en la noche te propone cuándo hacer cada entrega, con dos días de colchón.">
      <FilaToggle t="Planear mi semana el domingo" on={a.semana} cambiar={(v) => p("semana", v)} />
      <Fila chev={false} t="Entre semana" valor={a.semana_entre} />
      <Fila chev={false} t="Fin de semana" valor={a.semana_fin} />
      <FilaSeg t="Máximo al día" valor={a.semana_max} cambiar={(v) => p("semana_max", v)} opciones={[["2 h", 2], ["4 h", 4], ["6 h", 6]]} />
    </Grupo>
  </>,
  compras: (a, p) => <Grupo pie="Ónix llega hasta la pantalla de pago y tú pones la tarjeta. Nunca guarda tarjetas ni da clic en pagar.">
    <FilaToggle t="Dejar que Ónix arme compras" on={a.compras} cambiar={(v) => p("compras", v)} />
    <FilaSeg t="Máximo por compra" valor={a.tope_compra} cambiar={(v) => p("tope_compra", v)} opciones={[["$500", 500], ["$1,000", 1000], ["$2,000", 2000]]} />
    <FilaSeg t="Presupuesto al mes" valor={a.tope_mes} cambiar={(v) => p("tope_mes", v)} opciones={[["$1,000", 1000], ["$3,000", 3000], ["$5,000", 5000]]} />
    <FilaSeg t="Aprobar solo desde el cel arriba de" valor={a.aprobar_cel_desde || 0} cambiar={(v) => p("aprobar_cel_desde", v)} opciones={[["Siempre", 0], ["$500", 500], ["$2,000", 2000]]} />
  </Grupo>,
  gamz: (a, p) => <Grupo pie="Te recuerda dar seguimiento a prospectos y cotizaciones que no han contestado.">
    <FilaToggle t="Seguimientos de GAMZ" on={a.gamz} cambiar={(v) => p("gamz", v)} />
    <Fila chev={false} t="Prospectos activos" valor={a.gamz_prospectos ?? "—"} />
  </Grupo>,
  claude: (a, p, c) => <Grupo pie="Si Claude Code te pide permiso y llevas este tiempo sin tocar la PC, te llega al cel para que digas sí o no.">
    <FilaSeg t="Mandar los permisos al cel tras" valor={a.claude_cel} cambiar={(v) => p("claude_cel", v)} opciones={[["Nunca", 0], ["2 min", 120], ["5 min", 300]]} />
  </Grupo>,
  guia: (a, p, c) => {
    const k = a.claves || {};
    const listo = (si) => si ? " · listo" : "";
    // un cliente con su Ónix en la nube: solo lo suyo (la app, sus avisos, su Google). Nada de Tailscale, Pushover ni PC
    if (a.cliente) return <>
      <div className="gpasos"><p className="gpasos-intro">Tres cosas y queda. Lo que ya quedó dice «listo».</p></div>
      <PasoAPaso id="app_cliente" />
      <Titulo t="Alarmas y avisos en tu cel" />
      <AvisosCel />
      {hayToque(a, "google") && <><Titulo t={"Tu Gmail y tu agenda (opcional)" + listo(a.gmail)} /><ConexionToque red="google" a={a} cargar={c} /></>}
      {!a.claude_listo && <><Titulo t={"Tu cuenta de Claude" + listo(k.api_key)} />
        <Grupo><FilaClave k="api_key" t="Tu cuenta de Claude" s="Tócalo: ahí vienen los pasos" a={a} cargar={c} /></Grupo></>}
      {a.tiene_pc && <PasoAPaso id="actualizar_pc" abierta />}
      <PasoAPaso id="problemas" />
    </>;
    return <>
      <div className="gpasos"><p className="gpasos-intro">Hazlo en orden. Cada parte tiene los botones a las páginas que hacen falta y los textos para copiar ya con tu dirección. Lo que ya quedó dice «listo».</p></div>
      <PasoAPaso id="tailscale" />
      <PasoAPaso id="app" />
      <Titulo t={"Tu cuenta de Claude" + listo(k.api_key)} />
      <Grupo><FilaClave k="api_key" t="Tu cuenta de Claude" s="Tócalo: ahí vienen los pasos" a={a} cargar={c} /></Grupo>
      <Titulo t={"Alarmas aunque el cel esté en silencio (Pushover)" + listo(a.pushover)} />
      <Grupo>
        <FilaClave k="pushover_usuario" t="User Key" a={a} cargar={c} />
        <FilaClave k="pushover_token" t="API Token" a={a} cargar={c} />
      </Grupo>
      <Titulo t={"Gmail y calendario (opcional)" + listo(a.gmail)} />
      <Grupo>
        <FilaClave k="gmail_correo" t="Tu correo" a={a} cargar={c} visible />
        <FilaClave k="gmail_clave" t="Contraseña de app" a={a} cargar={c} />
        <FilaClave k="calendario_ical" t="Enlace iCal" a={a} cargar={c} />
      </Grupo>
      <Titulo t={"Spotify (opcional)" + listo(a.spotify)} />
      <Grupo pie="Con el Client ID puesto, dile a tu asistente «conecta Spotify» y te manda el enlace para entrar."><FilaClave k="spotify_client_id" t="Client ID" a={a} cargar={c} /></Grupo>
      <PasoAPaso id="walkie" />
      <PasoAPaso id="pc" />
      <PasoAPaso id="extension" />
      <PasoAPaso id="actualizar_pc" abierta={a.tiene_pc} />
      <PasoAPaso id="problemas" />
    </>;
  },
  actualizar: (a, p, c, aviso) => <Actualizacion a={a} poner={p} aviso={aviso} />,
  direccion: () => <TuDireccion />,
  cuenta_claude: (a, p, c) => a.llave_gamz ? (
    // cliente de GAMZ: su Ónix piensa con la cuenta de GAMZ, en su nube y en sus compus. Su propio Claude no entra
    // aquí (si entra a Claude Code en su compu, es solo para ver el uso de su plan en la isla)
    <Grupo pie="Tu Ónix piensa con la cuenta de GAMZ, en tu nube y en tus compus. No necesitas plan de Claude ni API key. Si en tu compu entras a Claude Code, es solo para ver el uso de tu propio plan en la isla.">
      <Fila chev={false} icono={<Ico.terminal />} t="Claude" valor={<span className="conectado-ok">Incluido</span>} />
    </Grupo>
  ) : <>
    {a.cliente && a.claude_listo && !(a.claves || {}).api_key && <Grupo pie="Tu asistente ya piensa con la cuenta que te dieron: no tienes que hacer nada. Si un día quieres que use tu propio Claude Pro o Max, aquí lo conectas.">
      <Fila chev={false} icono={<Ico.terminal />} t="Claude" valor={<span className="conectado-ok">Listo</span>} />
    </Grupo>}
    <Grupo pie="Con tu Claude Pro o Max: tu asistente piensa con tu plan y no se cobra nada aparte.">
      <FilaClave k="api_key" t="Tu cuenta de Claude" s="El código de tu Claude Pro o Max (o una llave de la API)" a={a} cargar={c} />
    </Grupo>
    {(!a.cliente || a.tiene_pc || !a.claude_listo) && <PasoAPaso id="claude" abierta={!(a.claves || {}).api_key && !(a.cliente && a.claude_listo)} />}
  </>,
  grabaciones: (a, p, c) => <>
    <Grupo pie={a.cliente ? "Pone el nombre de cada quien en la transcripción." : "Pone el nombre de cada quien en la transcripción. En la nube también funciona, más lento. Necesita un token de Hugging Face."}>
      <FilaToggle t="Separar quién habla" on={a.hablantes} cambiar={(v) => p("hablantes", v)} />
      <Fila chev={false} t="Voces que conoce" valor={a.voces ?? "—"} />
      {!a.cliente && <FilaClave k="hf_token" t="Token de Hugging Face" a={a} cargar={c} />}
    </Grupo>
    {!a.cliente && <PasoAPaso id="hf" abierta={a.hablantes && !(a.claves || {}).hf_token} />}
    <Grupo pie="Limpia el ruido parejo (ventilador, aire, zumbido) antes de transcribir. El audio que guardas no se toca.">
      <FilaToggle t="Quitar ruido de fondo" on={a.limpiar_ruido !== false} cambiar={(v) => p("limpiar_ruido", v)} />
    </Grupo>
    <Grupo pie="La transcripción queda en el idioma en que se habló. El resumen y las notas salen en español.">
      <FilaSeg t="Idioma de la transcripción" s="En automático Ónix lo detecta entre español, inglés y alemán." valor={a.idioma_grabaciones || "auto"} cambiar={(v) => p("idioma_grabaciones", v)}
        opciones={[["Automático", "auto"], ["Español", "es"], ["Inglés", "en"], ["Alemán", "de"]]} />
    </Grupo>
    <Grupo titulo="Palabras de tus materias" pie="Ónix las aprende solo de cada clase (los temas y puntos clave) y se las da a Whisper en la siguiente clase de esa materia, para que escriba bien los términos técnicos.">
      {Object.keys(a.vocabulario || {}).length === 0 && <Fila chev={false} t="Todavía nada" s="Se llena con tus primeras clases" />}
      {Object.entries(a.vocabulario || {}).map(([m, ls]) => <Fila key={m} chev={false} multi t={m} s={ls.slice(0, 8).join(", ") + (ls.length > 8 ? ` y ${ls.length - 8} más` : "")} />)}
    </Grupo>
  </>,
  pedidos: (a, p) => <Grupo pie="Mándale un link y dile «avísame si baja de 500»; revisa cada 6 horas.">
    <FilaToggle t="Rastrear mis pedidos" on={a.pedidos} cambiar={(v) => p("pedidos", v)} />
    <Fila chev={false} t="Alertas de precio" valor={a.precios ?? 0} />
  </Grupo>,
  isla: (a, p) => <Grupo titulo="La isla">
    <FilaSeg t="Mostrar" valor={a.mostrar} cambiar={(v) => p("mostrar", v)} opciones={[["Siempre", "siempre"], ["Al pasar", "hover"], ["Oculta", "oculto"]]} />
    <FilaSeg t="Tamaño" valor={a.tamano} cambiar={(v) => p("tamano", v)} opciones={[["Chica", "chico"], ["Mediana", "mediano"], ["Grande", "grande"]]} />
    <FilaSeg t="Tema" valor={a.tema} cambiar={(v) => p("tema", v)} opciones={[["Oscuro", "oscuro"], ["Claro", "claro"], ["Windows", "sistema"]]} />
    <FilaSeg t="Encima" s={a.isla_nivel === "maximo" ? "También sobre videos y juegos en pantalla completa" : "Se hace a un lado con videos y juegos en pantalla completa"}
      valor={a.isla_nivel || "alto"} cambiar={(v) => p("isla_nivel", v)} opciones={[["De todo", "maximo"], ["Sin tapar videos", "alto"]]} />
    <FilaToggle t="Uso de Claude" s="Las rayas de la sesión y la semana, afuera y adentro de la isla" on={!!a.uso_isla} cambiar={(v) => p("uso_isla", v)} />
    <ColorGomita valor={a.color_isla || "lila"} cambiar={(v) => p("color_isla", v)} />
    <FilaToggle t="Cambia de color con lo que hace" s={a.gomita_colores === false ? "Apagado: la gomita se queda de su color y lo que hace se ve en sus ojos y en el texto"
      : "Azul cuando escucha, amarillo cuando te pregunta, verde cuando termina y rojo si algo falla"}
      on={a.gomita_colores !== false} cambiar={(v) => p("gomita_colores", v)} />
  </Grupo>,
  firma: () => <Firma />,
  tu: (a, p) => <Tu a={a} poner={p} />,
  modulos: (a, p) => <Modulos a={a} poner={p} />,
  conector: (a) => <Conector a={a} />,
  pc: (a, p) => <TuPC a={a} poner={p} />,
};

function horas() { return Array.from({ length: 24 }).map((_, h) => <option key={h} value={h}>{`${h}:00`}</option>); }

// ---------------------------------------------------------------- alarmas
function Alarmas({ a, poner }) {
  const [edit, setEdit] = useState(null);
  const ls = a.alarmas || [];
  const soloCel = !!(a.cliente && !a.tiene_pc && a.pin_activo === false);   // solo su iPhone: todo suena ahí
  const guardarLista = (n) => poner("alarmas", n);
  const nueva = () => setEdit({ id: "n" + Date.now(), hora: "07:00", dias: [0, 1, 2, 3, 4], nombre: "", on: true, sonar: ["pin", "cel"] });
  const listo = () => {
    const n = ls.some((x) => x.id === edit.id) ? ls.map((x) => (x.id === edit.id ? edit : x)) : [...ls, edit];
    n.sort((x, y) => x.hora.localeCompare(y.hora)); guardarLista(n); setEdit(null);
  };
  return (
    <>
      <Grupo pie={soloCel ? "Suenan en tu iPhone, a tu hora, aunque tengas la app cerrada. Para eso prende los avisos en Ajustes › Avisos y alarmas en tu cel."
        : "Suenan en el Pin (con su sonido y los ojos despertando), en tu cel por Pushover y en la PC si está prendida. Funcionan aunque la PC esté apagada: el Pin las guarda."}>
        {ls.length === 0 && <Fila chev={false} t="Sin alarmas" s="Crea una aquí o dile «despiértame a las 7»" />}
        {ls.map((x) => (
          <div key={x.id} className={"fila alarma" + (x.on ? "" : " apagada")} onClick={() => setEdit({ ...x })}>
            <span className="cuerpo">
              <div className="al-hora">{x.hora}</div>
              <div className="s">{[x.nombre || "Alarma", diasTexto(x.dias)].filter(Boolean).join(" · ")}</div>
            </span>
            <Interruptor on={x.on} etiqueta={"Alarma " + x.hora} cambiar={(v) => guardarLista(ls.map((y) => (y.id === x.id ? { ...y, on: v } : y)))} />
          </div>
        ))}
      </Grupo>
      <div className="pad-h" style={{ marginTop: 18 }}><button className="btn" onClick={nueva}>Nueva alarma</button></div>
      {!soloCel && <Grupo titulo="Las que le pides a Ónix" pie="Cuando le dices «pon un timer de 10 minutos» o «despiértame a las 7» por voz, la app o el Pin.">
        <FilaLugares t="Timers" valor={a.timers_sonar} cambiar={(v) => poner("timers_sonar", v)} />
        <FilaLugares t="Alarmas" valor={a.alarmas_sonar} cambiar={(v) => poner("alarmas_sonar", v)} />
      </Grupo>}
      <Hoja abierta={!!edit} cerrar={() => setEdit(null)} titulo={edit && ls.some((x) => x.id === edit.id) ? "Editar alarma" : "Nueva alarma"}>
        {edit && <div className="pad">
          <input className="hora-grande" type="time" aria-label="Hora" value={edit.hora} onChange={(e) => setEdit({ ...edit, hora: e.target.value })} />
          <div className="etiq">Se repite</div>
          <div className="dias">{DIAS.map((d, i) => <button key={i} aria-pressed={edit.dias.includes(i)} aria-label={DIAS_LARGO[i]}
            onClick={() => setEdit({ ...edit, dias: edit.dias.includes(i) ? edit.dias.filter((y) => y !== i) : [...edit.dias, i].sort() })}>{d}</button>)}</div>
          <div className="etiq">Nombre</div>
          <input className="campo" placeholder="Alarma" value={edit.nombre} onChange={(e) => setEdit({ ...edit, nombre: e.target.value })} />
          <div className="etiq">Dónde suena</div>
          <SelLugares valor={edit.sonar} cambiar={(v) => setEdit({ ...edit, sonar: v })} />
          <button className="btn" style={{ marginTop: 22 }} onClick={listo}>Guardar</button>
          {ls.some((x) => x.id === edit.id) && <button className="btn borde" style={{ marginTop: 10 }} onClick={() => { guardarLista(ls.filter((x) => x.id !== edit.id)); setEdit(null); }}>Borrar alarma</button>}
        </div>}
      </Hoja>
    </>
  );
}
function diasTexto(d) {
  if (!d || !d.length) return "Una vez";
  if (d.length === 7) return "Todos los días";
  if (d.join() === "0,1,2,3,4") return "Entre semana";
  if (d.join() === "5,6") return "Fin de semana";
  return d.map((i) => DIAS_LARGO[i].slice(0, 3)).join(", ");
}

// ---------------------------------------------------------------- tu firma
function Firma() {
  const aviso = useAviso();
  const [f, setF] = useState(null);
  const [dibujando, setDibujando] = useState(false);
  const [vacio, setVacio] = useState(true);
  const [yendo, setYendo] = useState(false);
  const lienzo = useRef(null);
  const trazo = useRef(null);
  const cargar = async () => { try { const r = await api("/app/firma"); setF(r); setDibujando(!r.hay); } catch (e) { setF({ error: e.message }); } };
  useEffect(() => { cargar(); }, []);
  useEffect(() => {
    const c = lienzo.current; if (!c || !dibujando) return;
    const k = window.devicePixelRatio || 1, r = c.getBoundingClientRect();
    c.width = r.width * k; c.height = r.height * k;
    const g = c.getContext("2d"); g.scale(k, k); g.lineCap = "round"; g.lineJoin = "round"; g.strokeStyle = "#141C46"; g.lineWidth = 2.6;
    setVacio(true);
  }, [dibujando]);
  const punto = (e) => { const r = lienzo.current.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const baja = (e) => { e.preventDefault(); e.currentTarget.setPointerCapture(e.pointerId); trazo.current = punto(e); };
  const mueve = (e) => {
    if (!trazo.current) return;
    const g = lienzo.current.getContext("2d"), [x, y] = punto(e), [x0, y0] = trazo.current;
    g.beginPath(); g.moveTo(x0, y0); g.lineTo(x, y); g.stroke(); trazo.current = [x, y]; if (vacio) setVacio(false);
  };
  const sube = () => { trazo.current = null; };
  const limpiar = () => { const c = lienzo.current; c.getContext("2d").clearRect(0, 0, c.width, c.height); setVacio(true); };
  const guardarla = async () => {
    setYendo(true);
    try { setF(await api("/app/firma", { png: lienzo.current.toDataURL("image/png") })); setDibujando(false); aviso("Listo, tu firma quedó guardada"); }
    catch (e) { aviso(e.message); }
    setYendo(false);
  };
  const borrarla = async () => {
    try { setF(await api("/app/firma", { borrar: true })); setDibujando(true); aviso("Tu firma se borró"); } catch (e) { aviso(e.message); }
  };
  if (!f) return <Esqueleto filas={3} />;
  if (f.error) return <Grupo><Fila chev={false} multi t="No se pudo leer tu firma" s={f.error} onClick={cargar} /></Grupo>;
  return (
    <>
      {dibujando ? (
        <div className="pad-h">
          <div className="firma-pad">
            <canvas ref={lienzo} onPointerDown={baja} onPointerMove={mueve} onPointerUp={sube} onPointerCancel={sube} />
            <span className="firma-linea" />
            {vacio && <span className="firma-guia">Firma aquí con el dedo</span>}
          </div>
          <div className="firma-acc">
            <button className="btn borde" onClick={limpiar} disabled={vacio}>Otra vez</button>
            <button className="btn" onClick={guardarla} disabled={vacio || yendo}>{yendo ? "Guardando" : "Guardar firma"}</button>
          </div>
          {f.hay && <button className="btn borde" style={{ marginTop: 10 }} onClick={() => setDibujando(false)}>Cancelar</button>}
        </div>
      ) : (
        <div className="pad-h">
          <div className="firma-pad lista-firma"><img src={f.png} alt="Tu firma" /></div>
          <div className="firma-acc">
            <button className="btn borde" onClick={borrarla}>Borrar</button>
            <button className="btn" onClick={() => setDibujando(true)}>Cambiarla</button>
          </div>
        </div>
      )}
      <div className="pie" style={{ paddingTop: 16 }}>Se guarda en tu Ónix y no sale de ahí. Mándale un PDF o Word con el + del chat y «fírmalo» y la pega donde dice Firma. También puedes mandarle una foto de tu firma en una hoja blanca con «esta es mi firma». Es una imagen de tu firma, no una firma electrónica oficial como la e.firma del SAT.</div>
    </>
  );
}

// ---------------------------------------------------------------- contactos de WhatsApp
function Contactos({ a, cargar }) {
  const aviso = useAviso();
  const [edit, setEdit] = useState(null);
  const [yendo, setYendo] = useState(false);
  const ls = a.contactos_detalle || (a.contactos_lista || []).map((n) => ({ nombre: n, fin: "" }));
  const mandar = async (accion) => {
    setYendo(true);
    try {
      const nombre = accion === "quitar" ? edit.original : edit.nombre.trim();
      const r = await api("/app/ajustes", { contacto: { accion, nombre, numero: edit.numero, antes: edit.original } });
      if (r.ok === false) throw new Error(r.error || "No se pudo");
      aviso(r.aviso || "Listo"); setEdit(null); cargar && cargar();
    } catch (e) { aviso(e.message); }
    setYendo(false);
  };
  const existe = edit && ls.some((x) => x.nombre === edit.original);
  return (
    <>
      <Grupo pie="Ónix los usa para «mándale a Ana que...» y para entender bien sus nombres cuando le hablas. También puedes decirle «guarda a Ana, 442...».">
        {ls.length === 0 && <Fila chev={false} t="Sin contactos" s="Agrega el primero aquí abajo" />}
        {ls.map((x) => <Fila key={x.nombre} t={x.nombre} valor={x.fin ? "…" + x.fin : ""}
          onClick={() => setEdit({ nombre: x.nombre, original: x.nombre, numero: "" })} />)}
      </Grupo>
      <div className="pad-h" style={{ marginTop: 18 }}><button className="btn" onClick={() => setEdit({ nombre: "", original: "", numero: "" })}>Nuevo contacto</button></div>
      <Hoja abierta={!!edit} cerrar={() => setEdit(null)} titulo={existe ? edit.original : "Nuevo contacto"}>
        {edit && <div className="pad">
          <div className="etiq">Nombre</div>
          <input className="campo" placeholder="Cómo le dirás a Ónix, ej. Ana" value={edit.nombre} autoFocus={!existe}
            onChange={(e) => setEdit({ ...edit, nombre: e.target.value })} />
          <div className="etiq">Número de WhatsApp</div>
          <input className="campo" type="tel" inputMode="tel" placeholder={existe ? "Escribe el nuevo para cambiarlo" : "442 123 4567"} value={edit.numero}
            onChange={(e) => setEdit({ ...edit, numero: e.target.value })} />
          <div className="pie" style={{ padding: "8px 0 0" }}>Con 10 dígitos se toma como de México. Si es de otro país, ponle su lada (+1, +34...).</div>
          <button className="btn" style={{ marginTop: 16 }} disabled={yendo || !edit.nombre.trim() || (!existe && !edit.numero.trim()) || (existe && !edit.numero.trim() && edit.nombre.trim() === edit.original)}
            onClick={() => (existe && !edit.numero.trim() ? renombrar() : mandar("poner"))}>{yendo ? "Guardando" : "Guardar"}</button>
          {existe && <button className="btn borde peligro-t" style={{ marginTop: 10 }} disabled={yendo} onClick={() => mandar("quitar")}>Quitar contacto</button>}
        </div>}
      </Hoja>
    </>
  );
  function renombrar() { aviso("Para cambiarle el nombre escribe también su número"); }
}

// ---------------------------------------------------------------- tú y tu asistente
// Los textos se guardan al salir de la caja (no en cada letra): así no se manda medio nombre.
function CajaTexto({ valor, guardar, placeholder, largo, max = 60 }) {
  const [v, setV] = useState(valor || "");
  useEffect(() => { setV(valor || ""); }, [valor]);
  const listo = () => { if (v.trim() !== (valor || "")) guardar(v.trim()); };
  return largo
    ? <textarea className="area-in" maxLength={max} value={v} placeholder={placeholder} aria-label={placeholder} onChange={(e) => setV(e.target.value)} onBlur={listo} />
    : <input className="texto-in" maxLength={max} value={v} placeholder={placeholder} aria-label={placeholder} onChange={(e) => setV(e.target.value)} onBlur={listo}
        onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()} />;
}
// «Borrar los últimos 10 mensajes» y «Borrar toda su memoria»: desde el chat (Borrar) y desde Tú y tu asistente.
// Todo lo que borra pide confirmar en un segundo paso. La app avisa con «onix-olvidar» para que el chat quite lo mismo.
const CONFIRMAR = {
  platica: { titulo: "¿Borro esta plática?", boton: "Sí, borrar esta plática",
    nota: (n) => `Se borra de esta pantalla y ${n} empieza la plática de cero. Lo que le pediste recordar se queda.` },
  diez: { titulo: "¿Borro los últimos 10 mensajes?", boton: "Sí, borrar los últimos 10",
    nota: (n) => `${n} olvida tus últimos 5 mensajes y sus 5 respuestas, aquí y en tu PC. Lo que le pediste recordar se queda.` },
  todo: { titulo: "¿Borro toda su memoria?", boton: "Sí, borrar toda su memoria",
    nota: (n) => `${n} olvida lo que le pediste recordar y todas sus pláticas contigo, también en tu nube y tus otras compus. Tus grabaciones, notas, contactos, ajustes y archivos se quedan igual. No se puede deshacer.` },
};
export function HojaOlvidar({ abierta, cerrar, inicio = "menu", nombre = "Ónix", conPlatica, borrarPlatica }) {
  const aviso = useAviso();
  const [paso, setPaso] = useState(inicio);
  const [yendo, setYendo] = useState("");
  const [hecho, setHecho] = useState("");
  useEffect(() => { if (abierta) { setPaso(inicio); setHecho(""); } }, [abierta, inicio]);
  const hacer = async (que) => {
    if (que === "platica") { borrarPlatica && borrarPlatica(); setHecho("Listo, se borró esta plática."); setPaso("listo"); return; }
    setYendo(que);
    try {
      const r = await api("/app/orden", { texto: que === "diez" ? "__olvidar_10__" : "__borrar_memoria__" });
      document.dispatchEvent(new CustomEvent("onix-olvidar", { detail: que }));
      setHecho(typeof r === "string" && r ? r : (r && r.texto) || (que === "diez" ? "Listo, se borraron los últimos 10 mensajes." : "Listo, se borró toda su memoria."));
      setPaso("listo");                              // se queda abierta diciendo qué se borró
    } catch (e) { aviso(e.message || "No se pudo, intenta otra vez"); }
    finally { setYendo(""); }
  };
  const ocupado = !!yendo;
  const c = CONFIRMAR[paso];
  return (
    <Hoja abierta={abierta} cerrar={() => !ocupado && cerrar()} titulo={paso === "listo" ? "Borrado" : c ? c.titulo : "Borrar"}>
      {paso === "listo" ? <>
        <div className="nota">{hecho}</div>
        <div className="pad" style={{ display: "grid", gap: 10, paddingBottom: 8 }}>
          <button className="btn" onClick={cerrar}>Listo</button>
        </div>
      </> : c ? <>
        <div className="nota">{c.nota(nombre)}</div>
        <div className="pad" style={{ display: "grid", gap: 10, paddingBottom: 8 }}>
          <button className="btn peligro" disabled={ocupado} onClick={() => hacer(paso)}>{yendo ? "Borrando" : c.boton}</button>
          <button className="btn borde" disabled={ocupado} onClick={() => (inicio === "menu" ? setPaso("menu") : cerrar())}>Cancelar</button>
        </div>
      </> : <>
        <div className="nota">Borrar los últimos 10 mensajes sirve para que olvide algo que le dijiste por error o si se confundió. Borrar toda su memoria lo deja como nuevo.</div>
        <div className="pad" style={{ display: "grid", gap: 10, paddingBottom: 8 }}>
          {conPlatica && <button className="btn borde" onClick={() => setPaso("platica")}>Borrar solo esta plática</button>}
          <button className="btn borde" onClick={() => setPaso("diez")}>Borrar los últimos 10 mensajes</button>
          <button className="btn borde peligro-t" onClick={() => setPaso("todo")}>Borrar toda su memoria</button>
          <button className="btn borde" onClick={cerrar}>Cancelar</button>
        </div>
      </>}
    </Hoja>
  );
}

// Ónix (Claude, de fábrica) / Privado / Sin filtros (Venice). Sin filtros pide aceptar los riesgos y no sale en la
// app del iPhone (App Store); en la PC y en la web sí.
const MODOS_TEXTO = {
  onix: "El de siempre, con Claude: ve, contesta y hace cosas en tu compu.",
  privado: "Otro modelo que, según Venice, no guarda nada, y Ónix tampoco guarda la plática. Ve tu pantalla y contesta, pero no hace cosas en tu compu (nada de clics, correos ni compras).",
  sin_filtros: "Como privado, con un modelo sin filtros. Puede contestar cosas ofensivas o equivocadas y nadie revisa lo que dice.",
};
function ModoCerebro({ a, poner }) {
  const [confirmar, setConfirmar] = useState(false);
  const modo = a.cerebro_modo || "onix";
  const opciones = [["Ónix", "onix"], ["Privado", "privado"], ...(EN_APP_NATIVA && modo !== "sin_filtros" ? [] : [["Sin filtros", "sin_filtros"]])];
  const cambiar = (v) => {
    if (v === "sin_filtros" && !a.sin_filtros_acepto) { setConfirmar(true); return; }
    poner("cerebro_modo", v);
  };
  return <>
    <Grupo titulo="Modo privado" pie="En los modos privado y sin filtros, las alarmas, la música y los permisos de Ónix siguen igual.">
      <FilaSeg t="Con qué piensa" s={MODOS_TEXTO[modo]} valor={modo} cambiar={cambiar} opciones={opciones} />
    </Grupo>
    <Hoja abierta={confirmar} cerrar={() => setConfirmar(false)} titulo="¿Prendo el modo sin filtros?">
      <div className="nota">Puede contestar cosas ofensivas, peligrosas o equivocadas, y nadie revisa lo que dice. Solo ve tu pantalla y contesta; no hace cosas en tu compu. Tú respondes por cómo lo usas.</div>
      <div className="pad" style={{ display: "grid", gap: 10, paddingBottom: 8 }}>
        <button className="btn peligro" onClick={() => { poner("sin_filtros_acepto", true); poner("cerebro_modo", "sin_filtros"); setConfirmar(false); }}>Sí, acepto los riesgos</button>
        <button className="btn borde" onClick={() => setConfirmar(false)}>Cancelar</button>
      </div>
    </Hoja>
  </>;
}

// El chat de la app: con qué piensa, desde el chat mismo (8 dic 2026; antes solo en Ajustes › Voz). «Igual en tus
// compus» prendido (como venía) cambia el modo de todo: tu PC, tu Mac, el Pin y este chat. Apagado, solo este chat, y
// tus compus siguen como estaban (cerebro_modo_chat; lo aplica Ónix en nucleo/privado.py).
export const NOMBRE_MODO = { onix: "Ónix", privado: "Privado", sin_filtros: "Sin filtros" };
const modoValido = (m) => (["onix", "privado", "sin_filtros"].includes(m) ? m : "onix");
export function modoDelChat(a) {
  if (!a) return "onix";
  return modoValido(a.cerebro_chat_aparte ? a.cerebro_modo_chat : a.cerebro_modo);
}
export function ModoChat({ a, poner, alCambiar }) {
  const [abierta, setAbierta] = useState(false);
  const [confirmar, setConfirmar] = useState(false);
  if (!a) return null;
  const aparte = !!a.cerebro_chat_aparte;
  const modo = modoDelChat(a), compus = modoValido(a.cerebro_modo);
  const opciones = [["Ónix", "onix"], ["Privado", "privado"], ...(EN_APP_NATIVA && modo !== "sin_filtros" ? [] : [["Sin filtros", "sin_filtros"]])];
  const cerrar = () => { setAbierta(false); setConfirmar(false); };
  const ponerModo = (v) => { poner(aparte ? "cerebro_modo_chat" : "cerebro_modo", v); if (alCambiar) alCambiar(v); cerrar(); };
  const elegir = (v) => {
    if (v === modo) { cerrar(); return; }
    if (v === "sin_filtros" && !a.sin_filtros_acepto) { setConfirmar(true); return; }
    ponerModo(v);
  };
  // al volver a «igual», el chat toma el modo de tus compus; al separarlo, se queda con el que ya traía
  const igual = (on) => {
    if (on) { poner("cerebro_chat_aparte", false); if (compus !== modo && alCambiar) alCambiar(compus); }
    else { poner("cerebro_modo_chat", modo); poner("cerebro_chat_aparte", true); }
  };
  return <>
    <button className={"icono-btn con-texto modo-chat" + (modo !== "onix" ? " privado" : "")} onClick={() => setAbierta(true)}
      aria-label={`Con qué piensa este chat: ${NOMBRE_MODO[modo]}. Toca para cambiarlo`}>
      {modo !== "onix" && <Ico.candado />}<span>{NOMBRE_MODO[modo]}</span><Ico.abajo className="flecha" /></button>
    <Hoja abierta={abierta} cerrar={cerrar} titulo={confirmar ? "¿Prendo el modo sin filtros?" : "Con qué piensa este chat"}>
      {confirmar ? <>
        <div className="nota">Puede contestar cosas ofensivas, peligrosas o equivocadas, y nadie revisa lo que dice. Solo ve tu pantalla y contesta; no hace cosas en tu compu. Tú respondes por cómo lo usas.</div>
        <div className="pad" style={{ display: "grid", gap: 10, paddingBottom: 8 }}>
          <button className="btn peligro" onClick={() => { poner("sin_filtros_acepto", true); ponerModo("sin_filtros"); }}>Sí, acepto los riesgos</button>
          <button className="btn borde" onClick={() => setConfirmar(false)}>Regresar</button>
        </div>
      </> : <>
        <Grupo pie="En privado y sin filtros no se guarda la plática, ni en este cel ni en tus compus. Las alarmas, la música y los permisos siguen igual.">
          {opciones.map(([t, v]) => <Fila key={v} chev={false} multi t={t} s={MODOS_TEXTO[v]} valor={modo === v ? <Ico.check /> : null} onClick={() => elegir(v)} />)}
        </Grupo>
        <Grupo>
          <FilaToggle t="Igual en tus compus" on={!aparte} cambiar={igual}
            s={aparte ? `Solo cambia este chat. Tus compus siguen en ${NOMBRE_MODO[compus]}.` : "Lo que escojas aquí cambia también en tu PC, tu Mac y el Pin."} />
        </Grupo>
      </>}
    </Hoja>
  </>;
}

function Tu({ a, poner }) {
  const [olvidar, setOlvidar] = useState("");
  return <>
    <Grupo titulo="Tú">
      <div className="fila"><span className="cuerpo"><div className="t">Tu nombre</div></span>
        <CajaTexto valor={a.usuario} max={40} placeholder="Cómo te llamas" guardar={(v) => poner("usuario", v)} /></div>
      <div className="fila"><span className="cuerpo"><div className="t">Tu ciudad</div><div className="s">Para el clima, vuelos y lugares</div></span>
        <CajaTexto valor={a.ciudad} placeholder="Monterrey" guardar={(v) => v && poner("ciudad", v)} /></div>
      <div className="fila fila-seg"><span className="cuerpo"><div className="t">Quién eres</div>
        <div className="s multi">Una frase: «estudiante de Medicina en la UNAM», «contadora con despacho propio»</div></span>
        <CajaTexto largo max={160} valor={a.sobre_mi} placeholder="Opcional" guardar={(v) => poner("sobre_mi", v)} /></div>
    </Grupo>
    <Grupo titulo="Tu asistente">
      <div className="fila"><span className="cuerpo"><div className="t">Se llama</div></span>
        <CajaTexto valor={a.asistente} max={20} placeholder="Ónix" guardar={(v) => v && poner("asistente", v)} /></div>
    </Grupo>
    <Grupo titulo="Memoria" pie="Tus grabaciones, notas, contactos, ajustes y archivos no se borran.">
      <Fila chev={false} t="Borrar los últimos 10 mensajes" s="Para que olvide algo que le dijiste por error o si se confundió" onClick={() => setOlvidar("diez")} />
      <Fila chev={false} peligro t="Borrar toda su memoria" onClick={() => setOlvidar("todo")} />
    </Grupo>
    <HojaOlvidar abierta={!!olvidar} inicio={olvidar || "menu"} cerrar={() => setOlvidar("")} nombre={a.asistente || "Ónix"} />
    <Guia titulo="Para qué sirve esto">
      <p><b>Tu nombre y quién eres.</b> Tu asistente sabe a quién le habla, y tus apuntes, quizzes y correos salen pensados para ti: no es lo mismo una clase de Medicina que una junta con un cliente.</p>
      <p><b>Tu ciudad.</b> Para el clima, los vuelos («búscame vuelos a Cancún» sale desde ahí) y los lugares que le pides.</p>
      <p><b>Su nombre.</b> Así se presenta en la app y en el Pin. En la PC lo despiertas diciéndolo.</p>
    </Guia>
  </>;
}

// ---------------------------------------------------------------- módulos
function Modulos({ a, poner }) {
  const ms = a.modulos || {};
  const cambiar = (k, v) => poner("modulos", { ...Object.fromEntries(Object.entries(ms).map(([x, m]) => [x, { ...m }])), [k]: { ...ms[k], activo: v } });
  return <>
    <Grupo>
      {Object.entries(ms).map(([k, m]) => (
        <div key={k} className="fila"><span className="cuerpo"><div className="t">{m.nombre}</div><div className="modulo-d">{m.desc}</div></span>
          <Interruptor on={m.activo} etiqueta={m.nombre} cambiar={(v) => cambiar(k, v)} /></div>
      ))}
    </Grupo>
    {ms.escuela && ms.escuela.activo && <Grupo titulo="Escuela">
      <div className="fila"><span className="cuerpo"><div className="t">Portal</div></span>
        <CajaTexto valor={a.escuela_portal} max={200} placeholder="canvas.miescuela.mx" guardar={(v) => poner("escuela_portal", v)} /></div>
      <div className="fila"><span className="cuerpo"><div className="t">Matrícula</div></span>
        <CajaTexto valor={a.matricula} max={20} placeholder="Opcional" guardar={(v) => poner("matricula", v)} /></div>
    </Grupo>}
    {ms.negocio && ms.negocio.activo && <Grupo titulo="Tu negocio">
      <div className="fila"><span className="cuerpo"><div className="t">Nombre</div></span>
        <CajaTexto valor={a.negocio_nombre} placeholder="Mi negocio" guardar={(v) => poner("negocio_nombre", v)} /></div>
    </Grupo>}
    <Guia titulo="Cómo funcionan los módulos">
      <p><b>Apagar uno.</b> Desaparece de la app y del cerebro de tu asistente, así que también gasta menos. Tus datos no se borran: lo vuelves a prender y ahí siguen.</p>
      <p><b>Escuela.</b> El portal es donde ves tus tareas (el Canvas de tu escuela). La matrícula va al principio del nombre de los documentos de tus tareas.</p>
      <p><b>Lo básico siempre va.</b> Platicar, recordatorios, alarmas, clima, correo, agenda y WhatsApp no son módulos: vienen siempre.</p>
    </Guia>
  </>;
}

// ---------------------------------------------------------------- rutinas (crear, editar y borrar desde el cel)
const PASOS_RAPIDOS = ["activa no molestar", "quita no molestar", "pon la playlist lofi en spotify", "cómo está el clima",
  "dame el resumen del día", "pon un timer de 25 minutos", "recuérdame en 50 minutos tomar un descanso"];
function Rutinas({ a, poner }) {
  const [edit, setEdit] = useState(null);
  const ls = (a.rutinas || []).filter((r) => r && r.nombre !== undefined);
  const guardarLista = (n) => poner("rutinas", n);
  const nueva = () => setEdit({ i: -1, nombre: "", frases: "", pasos: [""], decir: "", hora: "", dias: [] });
  const abrirla = (r, i) => setEdit({ i, nombre: r.nombre || "", frases: (r.frases || []).join(", "), pasos: (r.pasos || []).length ? [...r.pasos] : [""],
    decir: r.decir || "", hora: r.hora || "", dias: r.dias || [] });
  const listo = () => {
    const r = { nombre: edit.nombre.trim(), frases: edit.frases.split(",").map((x) => x.trim()).filter(Boolean),
      pasos: edit.pasos.map((x) => x.trim()).filter(Boolean), decir: edit.decir.trim(), hora: edit.dias.length ? edit.hora : "", dias: edit.hora ? edit.dias : [] };
    guardarLista(edit.i < 0 ? [...ls, r] : ls.map((x, j) => (j === edit.i ? r : x))); setEdit(null);
  };
  return <>
    <Grupo>
      {ls.length === 0 && <Fila chev={false} t="Sin rutinas" s="Crea la primera aquí abajo" />}
      {ls.map((r, i) => <Fila key={i} multi t={`«${(r.frases || [])[0] || r.nombre}»`}
        s={[(r.pasos || []).slice(0, 3).join(", ") || "Sin pasos", r.hora && (r.dias || []).length ? `sola a las ${r.hora}` : ""].filter(Boolean).join(" · ")}
        onClick={() => abrirla(r, i)} />)}
    </Grupo>
    <div className="botones"><button className="btn" onClick={nueva}>Nueva rutina</button></div>
    <Guia titulo="Cómo funcionan las rutinas">
      <p><b>Una frase, varias cosas.</b> Le dices la frase (por voz, la app o el Pin) y hace los pasos en orden.</p>
      <p><b>Los pasos.</b> Cada uno se escribe como se lo dirías: «activa no molestar», «pon lofi en spotify», «recuérdame en 50 minutos tomar un descanso». Al escribir te sugiere algunos.</p>
      <p><b>Que corra sola.</b> Ponle hora y días y la corre a esa hora, aunque no le digas nada.</p>
    </Guia>
    <Hoja abierta={!!edit} cerrar={() => setEdit(null)} titulo={edit && edit.i >= 0 ? edit.nombre || "Rutina" : "Nueva rutina"}>
      {edit && <div className="pad">
        <div className="etiq">Nombre</div>
        <input className="campo" placeholder="Estudiar" value={edit.nombre} onChange={(e) => setEdit({ ...edit, nombre: e.target.value })} />
        <div className="etiq">Frases que la activan</div>
        <input className="campo" placeholder="vamos a estudiar, a estudiar" value={edit.frases} onChange={(e) => setEdit({ ...edit, frases: e.target.value })} />
        <div className="etiq">Pasos</div>
        {edit.pasos.map((x, i) => <div key={i} className="paso-rutina">
          <input className="campo" list="pasos-rapidos" placeholder="Como se lo dirías" value={x}
            onChange={(e) => setEdit({ ...edit, pasos: edit.pasos.map((y, j) => (j === i ? e.target.value : y)) })} />
          <button aria-label="Quitar paso" onClick={() => setEdit({ ...edit, pasos: edit.pasos.filter((_, j) => j !== i).length ? edit.pasos.filter((_, j) => j !== i) : [""] })}>×</button>
        </div>)}
        <datalist id="pasos-rapidos">{PASOS_RAPIDOS.map((x) => <option key={x} value={x} />)}</datalist>
        <button className="btn borde" style={{ marginTop: 14 }} onClick={() => setEdit({ ...edit, pasos: [...edit.pasos, ""] })}>Agregar paso</button>
        <div className="etiq">Qué te dice al terminar</div>
        <input className="campo" placeholder="A darle." value={edit.decir} onChange={(e) => setEdit({ ...edit, decir: e.target.value })} />
        <div className="etiq">Que corra sola (opcional)</div>
        <input className="hora-grande" type="time" aria-label="Hora" value={edit.hora} onChange={(e) => setEdit({ ...edit, hora: e.target.value })} />
        <div className="dias">{DIAS.map((d, i) => <button key={i} aria-pressed={edit.dias.includes(i)} aria-label={DIAS_LARGO[i]}
          onClick={() => setEdit({ ...edit, dias: edit.dias.includes(i) ? edit.dias.filter((y) => y !== i) : [...edit.dias, i].sort() })}>{d}</button>)}</div>
        <div className="botones sin-lados" style={{ marginTop: 24 }}>
          <button className="btn" disabled={!edit.nombre.trim()} onClick={listo}>Guardar</button>
          {edit.i >= 0 && <button className="btn borde peligro-t" onClick={() => { guardarLista(ls.filter((_, j) => j !== edit.i)); setEdit(null); }}>Borrar rutina</button>}
        </div>
      </div>}
    </Hoja>
  </>;
}

// ---------------------------------------------------------------- conectar con Claude (MCP)
export function Conector() {
  const aviso = useAviso();
  const [c, setC] = useState(null);
  const cargar = () => api("/app/conector").then(setC).catch((e) => setC({ error: e.message }));
  useEffect(() => { cargar(); }, []);
  const nueva = async () => { try { setC(await api("/app/conector", { nueva: true })); aviso("Listo, la dirección anterior ya no sirve"); } catch (e) { aviso(e.message); } };
  if (!c) return <Esqueleto filas={3} />;
  if (c.error) return <Grupo><Fila chev={false} multi t="No se pudo leer el conector" s={c.error} onClick={cargar} /></Grupo>;
  return <>
    <Grupo titulo="En claude.ai y la app de Claude">
      {c.url ? <div className="pad-h" style={{ padding: "12px 16px" }}><div className="codigo-mono">{c.url}</div></div>
        : <Fila chev={false} multi t="Todavía no hay dirección" s={c.falta || "Tu nube necesita su dirección https"} />}
    </Grupo>
    {c.url && <div className="botones">
      <button className="btn" onClick={async () => aviso(await copiar(c.url) ? "Copiada" : "Mantén presionada la dirección para copiarla")}>Copiar dirección</button>
      <button className="btn borde" onClick={nueva}>Hacer otra dirección</button>
    </div>}
    <Grupo titulo="En tu PC">
      <Fila chev={false} t="Claude de escritorio" valor={c.pc_escritorio ? "Conectado" : "—"} />
      <Fila chev={false} t="Claude Code" valor={c.pc_code ? "Conectado" : "—"} />
    </Grupo>
    <Guia titulo="Cómo conectarlo">
      <p><b>En claude.ai.</b> Configuración › Conectores › Agregar conector personalizado. Ponle de nombre el de tu asistente y pega la dirección de arriba.</p>
      <p><b>Qué puede hacer Claude.</b> Leer y buscar en tus grabaciones, preguntarles cosas, ver tu día y pedirle a tu asistente lo que sea (un recordatorio, mandarte algo al cel). Lo delicado te sigue pidiendo permiso en la app.</p>
      <p><b>En tu PC.</b> Si instalas a tu asistente en tu PC, se conecta solo a Claude de escritorio y a Claude Code. No tienes que hacer nada.</p>
      <p><b>Si alguien vio tu dirección.</b> Toca «Hacer otra dirección»: la vieja deja de servir al instante.</p>
    </Guia>
  </>;
}

// el color de la gomita en reposo (en la PC); los de escuchar, pensar, etc. no cambian
// ninguno se parece a los colores de los estados de la gomita (azul, amarillo, verde, rojo, naranja, gris)
const COLORES_GOMITA = [["Lila", "lila", "#b39ffb"], ["Orquídea", "orquidea", "#d493f3"], ["Chicle", "chicle", "#f491cc"],
  ["Perla", "perla", "#e7e2ef"]];
function ColorGomita({ valor, cambiar }) {
  return <div className="fila color-gomita">
    <span className="cuerpo"><div className="t">Color de la gomita</div></span>
    <div className="muestras" role="radiogroup" aria-label="Color de la gomita">
      {COLORES_GOMITA.map(([t, v, c]) => <button key={v} role="radio" aria-checked={valor === v} aria-label={t} title={t}
        className={"muestra" + (valor === v ? " si" : "")} style={{ background: c }} onClick={() => cambiar(v)} />)}
    </div>
  </div>;
}

// ---------------------------------------------------------------- tu PC (opcional)
// la versión de Ónix en tu PC contra la más nueva de tu nube, y el botón para actualizarla desde aquí
// Ajustes › Actualización de software: todo lo que se actualiza, en un solo lugar.
function Actualizacion({ a, poner, aviso }) {
  const [d, setD] = useState(null);           // latidos: versión de tu nube, tu PC y tu otra compu
  const [nueva, setNueva] = useState(null);   // la versión que tu nube reparte a las PC (/descargar/hay)
  const [fw, setFw] = useState(null);         // el firmware del Pin
  const [yendo, setYendo] = useState("");
  // cada parte se pinta en cuanto llega: antes se esperaba a las tres y, si el Pin tardaba (30 s sin Pin), todo
  // salía en «—» y tu PC como apagada
  const cargar = () => {
    api("/app/latidos").then((x) => x && setD((v) => v || x)).catch(() => null);
    api("/api/datos?dias=1").then((x) => x && setD(x)).catch(() => null);
    fetch("/descargar/hay").then((r) => r.json()).then((h) => setNueva(h && h.actualizacion)).catch(() => null);
    api("/app/pin/actualizar", { ver: true }).then(setFw).catch(() => setFw({ hay: false, mensaje: "No se pudo revisar" }));
  };
  useEffect(() => { cargar(); }, []);
  const ahora = d ? d.ahora : Date.now() / 1000;
  const lat = (d && d.latidos) || {};
  const viva = (k, seg = 60) => !!lat[k] && ahora - lat[k].t < seg;
  const ver = (k) => (lat[k] && lat[k].version) || "—";
  const num = (x) => String(x || "").split(".").map((n) => parseInt(n, 10) || 0);
  const menor = (x, y) => { if (!x || !y) return false; const p = num(x), q = num(y);
    for (let i = 0; i < Math.max(p.length, q.length); i++) if ((p[i] || 0) !== (q[i] || 0)) return (p[i] || 0) < (q[i] || 0); return false; };
  const hacer = async (que, ruta, cuerpo) => {
    setYendo(que);
    try { const r = await api(ruta, cuerpo || {}); aviso(r.texto || r.mensaje || r.error || "Listo"); }
    catch (e) { aviso(e.message); }
    setYendo(""); cargar();
  };
  const pcVieja = menor(ver("pc"), nueva), segVieja = menor(ver("segunda"), nueva);
  const fwTxt = !fw ? "Revisando…" : fw.error ? fw.error : !fw.hay ? (fw.mensaje || "Sin firmware compilado")
    : fw.nueva ? `Hay versión nueva (${dia(fw.fecha).toLowerCase()}, ${hora(fw.fecha)})` : "Al día";
  return <>
    <Grupo titulo="Tu nube" pie="Tu nube siempre está al día: es la que reparte las versiones a tus compus.">
      <Fila chev={false} t="Versión" valor={ver("nube")} />
      <Fila chev={false} t="La más nueva para tus compus" valor={nueva || "—"} />
    </Grupo>
    {(a.tiene_pc || lat.pc) && <>
      <Grupo titulo="Tu PC" pie={pcVieja ? "Hay una versión nueva. La baja de tu nube y se reinicia sola, tarda uno o dos minutos." : "Las versiones nuevas también le llegan solas cada media hora."}>
        <Fila chev={false} t="Versión" valor={ver("pc")} s={viva("pc") ? "Prendida" : "Apagada"} />
      </Grupo>
      <div className="botones"><button className={pcVieja ? "btn" : "btn borde"} disabled={!!yendo || !viva("pc")} onClick={() => hacer("pc", "/app/actualizar_pc")}>
        {yendo === "pc" ? "Mandando" : !viva("pc") ? "Prende tu PC para actualizarla" : pcVieja ? "Actualizar tu PC" : "Buscar y actualizar"}</button></div>
    </>}
    {lat.segunda && <>
      <Grupo titulo="Tu otra compu">
        <Fila chev={false} t="Versión" valor={ver("segunda")} s={viva("segunda") ? "Prendida" : "Apagada"} />
      </Grupo>
      <div className="botones"><button className={segVieja ? "btn" : "btn borde"} disabled={!!yendo || !viva("segunda")} onClick={() => hacer("segunda", "/app/actualizar_pc", { compu: "segunda" })}>
        {yendo === "segunda" ? "Mandando" : !viva("segunda") ? "Préndela para actualizarla" : segVieja ? "Actualizar tu otra compu" : "Buscar y actualizar"}</button></div>
    </>}
    <Grupo titulo="Ónix Pin" pie="El firmware se compila en la compu que tiene al Pin y se le manda por Wi-Fi; el Pin lo revisa y se reinicia con él.">
      <Fila chev={false} multi t="Firmware" s={fwTxt} />
      <FilaToggle t="Actualizarlo solo" s="Cuando hay uno nuevo, se lo manda al dejarlo un minuto sin usar" on={a.pin_actualizar_solo} cambiar={(v) => poner("pin_actualizar_solo", v)} />
    </Grupo>
    <div className="botones"><button className={fw && fw.nueva ? "btn" : "btn borde"} disabled={!!yendo || !a.pin_cerca || !fw || !fw.hay} onClick={() => hacer("pin", "/app/pin/actualizar")}>
      {yendo === "pin" ? "Mandándole la versión nueva" : !a.pin_cerca ? "Tu Pin no está conectado" : "Actualizar el Pin"}</button></div>
  </>;
}

function VersionPC({ pc }) {
  const aviso = useAviso();
  const [v, setV] = useState({});
  const [yendo, setYendo] = useState(false);
  useEffect(() => {
    let vivo = true;
    Promise.all([
      api("/api/datos?dias=1").then((d) => ((d.latidos || {}).pc || {}).version).catch(() => null),
      fetch("/descargar/hay").then((r) => r.json()).then((x) => x.actualizacion).catch(() => null),
    ]).then(([tuya, nueva]) => vivo && setV({ tuya, nueva }));
    return () => { vivo = false; };
  }, []);
  const num = (x) => String(x || "").split(".").map((n) => parseInt(n, 10) || 0);
  const vieja = v.tuya && v.nueva && (() => { const a = num(v.tuya), b = num(v.nueva);
    for (let i = 0; i < Math.max(a.length, b.length); i++) { if ((a[i] || 0) !== (b[i] || 0)) return (a[i] || 0) < (b[i] || 0); } return false; })();
  const actualizar = async () => {
    setYendo(true);
    try { const r = await api("/app/actualizar_pc", {}); aviso(r.texto || r.error || "Listo"); }
    catch (e) { aviso(e.message); }
    setYendo(false);
  };
  return <>
    <Grupo titulo="Ónix en tu PC" pie={vieja ? "Hay una versión nueva. Tu PC la baja de tu nube y se reinicia sola; tarda uno o dos minutos." : "Las versiones nuevas también le llegan solas y la isla te enseña el botón."}>
      <Fila chev={false} t="Versión en tu PC" valor={v.tuya || "—"} />
      <Fila chev={false} t="La más nueva" valor={v.nueva || "—"} />
    </Grupo>
    <div className="botones">
      <button className={vieja ? "btn" : "btn borde"} disabled={yendo || !pc} onClick={actualizar}>
        {yendo ? "Mandando" : !pc ? "Prende tu PC para actualizarla" : vieja ? "Actualizar tu PC" : "Buscar y actualizar"}</button>
    </div>
  </>;
}
function TuPC({ a, poner }) {
  const aviso = useAviso();
  const [codigo, setCodigo] = useState(null);
  const pedir = async () => { try { setCodigo(await api("/app/vincular", {})); } catch (e) { aviso(e.message); } };
  const [hay, setHay] = useState(null);                  // ¿ya subieron el instalador a tu servidor?
  useEffect(() => { if (!a.tiene_pc) fetch("/descargar/hay").then((r) => r.json()).then((x) => setHay(!!x.hay)).catch(() => setHay(null)); }, [a.tiene_pc]);
  // el instalador que da la app ya trae su código y la dirección en el nombre: la PC se conecta sola al instalarse.
  // Todos los hooks van antes del «return» de abajo: si no, al cambiar tiene_pc React truena y la app queda en negro
  const [link, setLink] = useState(null);
  const prepararLink = async () => {
    try { const c = await api("/app/vincular", { instalador: true }); setLink(`${location.protocol}//${location.host}${c.instalador}`); setCodigo(c); }
    catch (e) { aviso(e.message); }
  };
  useEffect(() => { if (!a.tiene_pc && hay) prepararLink(); }, [a.tiene_pc, hay]);
  if (a.tiene_pc) return <>
    <Grupo pie={a.pc ? "" : "Tu PC está apagada: lo de aquí se aplica cuando la prendas."}>
      <Fila chev={false} t="Estado" valor={a.pc ? "Prendida" : "Apagada"} />
      {a.abrir_al_iniciar !== undefined && a.abrir_al_iniciar !== null &&
        <FilaToggle t="Abrir al prender la PC" s="Ónix abre sola cada vez que prendes o inicias sesión en tu compu."
          on={!!a.abrir_al_iniciar} cambiar={(v) => poner("abrir_al_iniciar", v)} />}
    </Grupo>
    <VersionPC pc={a.pc} />
    {PAGINAS.isla(a, poner)}
    <PasoAPaso id="extension" />
    {a.cliente && <div className="gpasos">
      <p className="gpasos-intro"><b>Actualizar Ónix en tu PC.</b> Las versiones nuevas le llegan solas y la isla te enseña el botón de Actualizar. Si tu PC trae una versión vieja o algo se trabó, en tu PC abre el Símbolo del sistema (botón de Windows, escribe cmd y Enter), pega esto y dale Enter:</p>
      <Copiable texto={CMD_ACTUALIZAR} />
    </div>}
    <div className="gpasos">
      <details className="gpasos-mas"><summary>Si tu PC dejó de conectarse con tu nube</summary>
        <div className="paso-c">
          <div>Pasa si tu PC guardó una dirección vieja. En tu PC: en la gomita, clic derecho › Ajustes › Mi nube, pon esto en Conectar con mi nube y reinicia Ónix.</div>
          {codigo ? <>
            <div className="etiq" style={{ margin: "4px 0 0" }}>Dirección</div><Copiable texto={codigo.direccion} />
            <div className="etiq" style={{ margin: "4px 0 0" }}>Código (sirve una vez)</div><Copiable texto={codigo.codigo} grande />
          </> : <button className="btn borde paso-ir" onClick={pedir}>Darme un código</button>}
        </div>
      </details>
    </div>
    <Guia titulo="Qué hace en tu PC">
      <p><b>La isla.</b> Arriba de tu pantalla: le hablas diciendo su nombre o con Ctrl + Alt + Espacio, y te enseña lo que hace.</p>
      <p><b>Lo que solo se puede ahí.</b> Abrir apps, ver tu pantalla, controlar la música y el volumen, y grabar lo que suena en la compu (una clase en Zoom, por ejemplo).</p>
      <p><b>Con la PC apagada.</b> Todo lo demás sigue funcionando desde la app y tu nube; lo que cambies aquí le llega al prenderla.</p>
    </Guia>
  </>;
  const nombreExe = link ? link.split("/").pop() : "OnixSetup.exe";
  const esTailscale = /\.ts\.net/.test(location.hostname) || /^100\./.test(location.hostname);
  return <>
    <div className="gpasos pc-agregar">
      <p className="gpasos-intro">Se hace en tu PC con Windows. Tarda unos 5 minutos y no hay que escribir nada: el instalador ya viene conectado con tu Ónix.</p>
      <ol>
        {esTailscale && <li><span className="paso-n mono">0</span><div className="paso-c">
          <div>En tu PC, instala Tailscale e inicia sesión con la misma cuenta que en tu cel. Arriba debe decir «Connected». Sin esto tu PC no ve tu Ónix.</div>
          <a className="btn borde paso-ir" href="https://tailscale.com/download/windows" target="_blank" rel="noopener">Bajar Tailscale para Windows</a>
        </div></li>}
        <li><span className="paso-n mono">1</span><div className="paso-c">
          {hay === false ? <>
            <div><b>El instalador de PC todavía no está en tu servidor.</b> Avísale a quien te dio tu Ónix para que lo suba; cuando esté, aquí te sale el botón para bajarlo.</div>
          </> : EN_COMPU ? <>
            <div>Toca el botón. Se baja <b>{nombreExe}</b> a tu carpeta de Descargas (abajo o arriba a la derecha del navegador lo ves bajando). Ese archivo es tuyo: trae tu conexión y sirve una hora.</div>
            <a className="btn paso-ir" href={link || "#"} onClick={(e) => { if (!link) { e.preventDefault(); prepararLink(); } }} download={nombreExe}>{link ? "Bajar mi instalador" : "Preparando tu instalador"}</a>
          </> : <>
            <div>Esto se hace en tu PC: abre esta misma app ahí (la misma dirección, en Chrome o Edge), entra con tu cuenta y vuelve a esta pantalla. Ahí te sale el botón para bajarlo.</div>
            {link && <><div className="gpasos-nota">O copia el link y ábrelo en tu PC (sirve una hora):</div><Copiable texto={link} /></>}
          </>}
        </div></li>
        <li><span className="paso-n mono">2</span><div className="paso-c">
          <div>Abre el instalador. Si Windows dice «Windows protegió su PC», toca «Más información» y luego «Ejecutar de todas formas». Dale Siguiente hasta Terminar: se conecta solo.</div>
        </div></li>
        <li><span className="paso-n mono">3</span><div className="paso-c">
          <div>Listo: arriba de tu pantalla sale la isla de Ónix y aquí en Ajustes vas a ver «Tu PC · Prendida». Todo lo que pusiste en la app le llega sola en un minuto.</div>
        </div></li>
      </ol>
      <details className="gpasos-mas"><summary>Si ya tienes Ónix instalada y solo quieres conectarla</summary>
        <div className="paso-c">
          <div>En tu PC: en la gomita, clic derecho › Ajustes › Conectar con mi nube, y pon esto:</div>
          {codigo ? <>
            <div className="etiq" style={{ margin: "4px 0 0" }}>Dirección</div><Copiable texto={codigo.direccion} />
            <div className="etiq" style={{ margin: "4px 0 0" }}>Código (sirve una vez)</div><Copiable texto={codigo.codigo} grande />
          </> : <button className="btn borde paso-ir" onClick={prepararLink}>Darme un código</button>}
        </div>
      </details>
    </div>
    <Guia titulo="Para qué agregar tu PC">
      <p><b>No hace falta.</b> Tu asistente ya funciona completo con tu cel.</p>
      <p><b>Lo que suma.</b> En una PC con Windows además abre apps, ve tu pantalla, controla la música y graba lo que suena en la compu.</p>
    </Guia>
  </>;
}

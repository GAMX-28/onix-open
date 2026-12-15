import { createContext, useContext, useEffect, useMemo, useRef, useState } from "react";
import { Reorder, useDragControls } from "motion/react";
import { createPortal } from "react-dom";
import { AjustesInicio, useAjustes, HojaOlvidar, ModoChat, modoDelChat, NOMBRE_MODO } from "./ajustes.jsx";
import { TarjetaVida, TarjetaNotas, IcoV } from "./vida.jsx";
import { TarjetaMensajes, IconoMensajes } from "./mensajes/lista.jsx";
import { api, mmss, minutos, hora, dia, segundos, guardar, leer, compartir, enTuRed, abrirEscritorioNube } from "./base.js";
import { linkSeguro } from "./enlaces_seguros.js";
import { partesEnlaces } from "./texto_enlaces.js";
import { Pantalla, Fila, Ico, Ojos, Cara, Hoja, Esqueleto, Plegable, useAviso, Interruptor } from "./ui.jsx";
import { ElegirPlantilla, HojaApuntes, usePlantillas, COLORES, bloquesIniciales } from "./plantillas.jsx";
import { Diagrama } from "./mapa.jsx";
import { Mazo } from "./fichas.jsx";
import { useMantener, MenuFila, IcoMenu } from "./menu.jsx";
import { useTeclado } from "./teclado.js";
import { esVideo, audioDeArchivo } from "./video_audio.js";
import { sincronizarAlarmas } from "./alarmas_ios.js";
import { TeEspera, Avisos, Buzon, EnElChat, Visor } from "./avisos_app.jsx";
import { Trabajo, MARCA_ORDEN } from "./trabajo.jsx";
import { TarjetaProyectos } from "./proyectos.jsx";
import { TarjetaPulso } from "./pulso.jsx";
import { useIr } from "./ir.js";

// Una miniatura (JPEG chico, como data: URL) de una foto que vas a mandar, para enseñarla en tu burbuja del chat.
// Ojo: no se llama con fs.map(miniatura) (map le pasa el número de la foto como «lado» y salía de 1 px: el puntito
// que quedaba en tu burbuja en vez de la foto). Una foto que Safari no pudo leer (menos de 8 px) no da miniatura.
export const esFoto = (f) => !!f && (/^image\//.test(f.type || "") || /\.(jpe?g|png|webp|gif|heic|heif)$/i.test(f.name || ""));
export function miniatura(f, lado = 480) {
  lado = Number(lado) > 32 ? Number(lado) : 480;
  const dibujar = (fuente, w, h) => {
    if (!(w >= 8 && h >= 8)) return null;
    const k = Math.min(1, lado / Math.max(w, h));
    const c = document.createElement("canvas");
    c.width = Math.max(1, Math.round(w * k)); c.height = Math.max(1, Math.round(h * k));
    c.getContext("2d").drawImage(fuente, 0, 0, c.width, c.height);
    return c.toDataURL("image/jpeg", 0.72);
  };
  const conImagen = () => new Promise((listo) => {
    let url;
    const fin = (v) => { try { if (url) URL.revokeObjectURL(url); } catch (e) { /* nada */ } listo(v); };
    try {
      url = URL.createObjectURL(f);
      const im = new Image();
      im.onload = () => { try { fin(dibujar(im, im.naturalWidth, im.naturalHeight)); } catch (e) { fin(null); } };
      im.onerror = () => fin(null);
      im.src = url;
      setTimeout(() => fin(null), 4000);              // que una foto que no abre no detenga el mensaje
    } catch (e) { fin(null); }
  });
  if (!esFoto(f)) return Promise.resolve(null);
  if (typeof createImageBitmap !== "function") return conImagen();
  // primero createImageBitmap: en el iPhone abre bien las fotos grandes y las endereza; si no puede, con <img>
  let bm;
  try { bm = createImageBitmap(f); } catch (e) { return conImagen(); }
  const espera = new Promise((listo) => setTimeout(() => listo(null), 4000));
  return Promise.race([bm.then((b) => { try { return dibujar(b, b.width, b.height); } finally { if (b.close) b.close(); } }), espera])
    .catch(() => null).then((u) => u || conImagen());
}

// Los nombres que pone el iPhone o la cámara (33794436-C914-4812-9C6D-FC99C0B8B3DA.jpeg, image.png) no dicen nada: en
// el chat una foto sale como «Foto», un archivo así como «Archivo PDF», y en tu compu se guardan con la fecha.
const NOMBRE_SIN_SENTIDO = /^(?:[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}|[0-9a-f]{16,}|image|imagen|photo|foto|file|archivo|\d{9,})(?:[ _-]?\(?\d{1,3}\)?)?$/i;
export const extension = (f) => {
  const m = String((f && f.name) || "").match(/\.([a-z0-9]{1,8})$/i);
  return m ? m[1].toLowerCase() : String((f && f.type) || "").split("/")[1]?.replace("jpeg", "jpg").replace(/[^a-z0-9]/g, "").slice(0, 8) || "";
};
const sinSentido = (f) => NOMBRE_SIN_SENTIDO.test(String(f.name || "").replace(/\.[^.]+$/, "").trim());
export function nombreBonito(f) {            // lo que se lee en el chat
  if (esFoto(f)) return "Foto";
  const e = extension(f);
  return !f.name || sinSentido(f) ? `Archivo${e ? " " + e.toUpperCase() : ""}` : f.name;
}
const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
export function nombreParaGuardar(f, i = 0, d = new Date()) {     // con el que llega a tu compu
  if (f.name && !sinSentido(f)) return f.name;
  const h = String(d.getHours()).padStart(2, "0") + "." + String(d.getMinutes()).padStart(2, "0"), e = extension(f);
  return `${esFoto(f) ? "Foto" : "Archivo"} ${d.getDate()} ${MESES[d.getMonth()]} ${h}${i ? ` (${i + 1})` : ""}${e ? "." + e : ""}`;
}
export const etiquetaAdjuntos = (fs) => (fs.length === 1 ? nombreBonito(fs[0]) : `${fs.length} ${fs.every(esFoto) ? "fotos" : "archivos"}`);
const pesoTxt = (b) => (b < 1048576 ? Math.max(1, Math.round(b / 1024)) + " KB" : (b / 1048576).toFixed(1) + " MB");
// las miniaturas buenas pesan decenas de KB; las de 1 px que guardó la versión vieja no se enseñan (eran el puntito)
const fotosQueSeVen = (x) => (x.fotos || []).filter((u) => typeof u === "string" && u.length > 1500);
// la foto original de lo que mandaste mientras la app sigue abierta, para verla grande; después, la miniatura
const ORIGINALES = new Map();

const senal = (rssi) => (rssi == null ? 0.5 : Math.max(0.08, Math.min(1, (rssi + 90) / 40)));
const senalTxt = (rssi) => (rssi == null ? "" : rssi >= -60 ? "muy buena" : rssi >= -70 ? "buena" : rssi >= -80 ? "regular" : "débil");
// dónde está el Pin: con tu PC (en tu Wi-Fi) o con tu nube (por su túnel, aunque tu PC esté apagada)
function dondePin(d) {
  const ahora = d ? d.ahora : Date.now() / 1000;
  const lat = (d && d.latidos) || {};
  const pc = lat.pc, nube = lat.nube, seg = lat.segunda;   // segunda: tu otra compu (la Mac) con tu PC prendida
  const conPc = !!pc && ahora - pc.t < 60 && !!pc.pin_cerca;
  const conSegunda = !conPc && !!seg && ahora - seg.t < 60 && !!seg.pin_cerca;
  const conNube = !conPc && !conSegunda && !!nube && ahora - nube.t < 60 && !!nube.pin_cerca;
  const de = conPc ? pc : conSegunda ? seg : conNube ? nube : null;
  const visto = Math.max((pc && pc.pin_visto) || 0, (seg && seg.pin_visto) || 0, (nube && nube.pin_visto) || 0) || null;
  return { conPc, conSegunda, conNube, cerca: conPc || conSegunda || conNube, rssi: de ? de.pin_rssi : null, visto, bat: de && de.pin_bat != null ? de.pin_bat : null, carga: !!(de && de.pin_carga),
           nombre: conNube ? "tu nube" : nombreCompu(de && de.equipo) || (conPc ? "tu PC" : conSegunda ? "tu otra compu" : "") };
}
// «Alexs-Mac-Mini.local» -> «Alexs Mac Mini»; las compus nuevas ya mandan el nombre bonito («Mac mini de Alex»)
function nombreCompu(e) {
  const t = String(e || "").replace(/\.local$/i, "").replace(/\.(lan|home)$/i, "").trim();
  return t ? (t.includes(" ") ? t : t.replace(/[-_]+/g, " ")).slice(0, 28) : "";
}
const ATAJO_ONIX = "https://www.icloud.com/shortcuts/c89ff59503604c9e93099a35e866841b";
// el atajo para todos (Alex y clientes): al instalarlo pregunta «tu dirección» y «tu llave» (Ajustes › Atajo de Siri).
// Mientras no exista el link de iCloud, la hoja enseña cómo armarlo a mano.
const ATAJO_TODOS = "";
const ATAJO_CLASES = "https://www.icloud.com/shortcuts/8f4473fdf2914ab7813767732b0a73d6";   // compartir un audio › a Grabaciones
const ORIGEN = { voz: "Voz en la PC", pin: "Pin", cel: "App", teclado: "Teclado", iphone: "iPhone", app: "App" };

// ================================================================ Inicio
const hace = (t, ahora) => {
  const s = Math.max(0, ahora - t);
  if (s < 90) return "ahora mismo";
  if (s < 3600) return `hace ${Math.round(s / 60)} min`;
  if (s < 86400) return `hace ${Math.round(s / 3600)} h`;
  return `hace ${Math.round(s / 86400)} d`;
};

function Estado({ nombre, ok, texto }) {
  return (
    <div className="estado-celda">
      <div className="k">{nombre}</div>
      <div className="v"><span className={"luz" + (ok === true ? " si" : ok === false ? " no" : "")} />{texto}</div>
    </div>
  );
}

function Barras({ dias }) {
  const [sel, setSel] = useState(dias.length - 1);
  const max = Math.max(1, ...dias.map((x) => x.n));
  const d = dias[sel] || dias[dias.length - 1];
  return (
    <div className="grafica">
      <div className="g-cab"><span className="g-num">{d ? d.n : 0}</span><span className="g-que">{d ? (sel === dias.length - 1 ? "órdenes hoy" : `órdenes el ${d.nombre}`) : ""}</span></div>
      <div className="barras" role="img" aria-label="Órdenes por día, últimos 7 días">
        {dias.map((x, k) => (
          <button key={k} className={"barra" + (k === sel ? " sel" : "")} onClick={() => setSel(k)} aria-label={`${x.nombre}: ${x.n}`}>
            <span className="col"><span style={{ height: `${Math.max(3, (x.n / max) * 100)}%` }} /></span>
            <span className="dia">{x.corto}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

export function Medidor({ nombre, usado, reinicia }) {
  // si ya pasó la hora de reinicio, ese porcentaje es de la ventana anterior: va en 0 hasta que llegue el nuevo
  const paso = !!reinicia && reinicia * 1000 <= Date.now();
  const pct = usado == null ? null : paso ? 0 : Math.round(usado);
  const cuando = reinicia ? new Date(reinicia * 1000).toLocaleString("es-MX", { weekday: "short", hour: "numeric", minute: "2-digit" }) : "";
  return (
    <div className="medidor">
      <div className="m-cab"><span>{nombre}</span><span className="mono">{pct == null ? "—" : `${pct}%`}</span></div>
      <div className="m-riel"><span style={{ width: `${pct || 0}%` }} className={pct >= 90 ? "alto" : ""} /></div>
      {cuando && <div className="m-pie">{paso ? `Se reinició ${cuando}` : `Se reinicia ${cuando}`}</div>}
    </div>
  );
}


// ---------------------------------------------------------------- atajos: lo de todos los días, a un toque
const MINUTOS_TIMER = [1, 3, 5, 10, 15, 20, 25, 30, 45, 60, 90, 120];
const enTexto = (m) => (m < 60 ? `${m} min` : m % 60 ? `${Math.floor(m / 60)} h ${m % 60}` : `${m / 60} h`);

function HojaTimer({ abierta, cerrar, poner }) {
  const [nombre, setNombre] = useState("");
  const [otro, setOtro] = useState("");
  const [va, setVa] = useState(false);
  useEffect(() => { if (abierta) { setNombre(""); setOtro(""); setVa(false); } }, [abierta]);
  const dale = async (m) => { if (va) return; setVa(true); const ok = await poner(m, nombre.trim()); setVa(false); if (ok) cerrar(); };
  const min = parseFloat(String(otro).replace(",", "."));
  return (
    <Hoja abierta={abierta} cerrar={cerrar} titulo="Timer">
      <div className="timer-hoja">
        <input className="campo" placeholder="Para qué (opcional)" value={nombre} maxLength={60}
          onChange={(e) => setNombre(e.target.value)} />
        <div className="timer-rejilla">
          {MINUTOS_TIMER.map((m) => <button key={m} disabled={va} onClick={() => dale(m)}>{enTexto(m)}</button>)}
        </div>
        <div className="timer-otro">
          <input className="campo" inputMode="decimal" placeholder="Otro, en minutos" value={otro} onChange={(e) => setOtro(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && min > 0) dale(min); }} />
          <button className="btn" disabled={va || !(min >= 1 && min <= 1440)} onClick={() => dale(min)}>Poner</button>
        </div>
        <div className="pie" style={{ padding: "12px 0 0" }}>Suena donde escogiste en Alarmas y timers.</div>
      </div>
    </Hoja>
  );
}


function Atajos({ abrir, pedir, timer, sinCompu, sinPin }) {
  const { a } = useAjustes();
  const cliente = !!(a && a.cliente);     // el Ónix de un cliente: sin lo que solo existe en la instalación de Alex
  // Primera fila, tu día (lo que haces ya: timer, alarma, preguntar); segunda, tus aparatos y lo de tu negocio.
  // Sin repetidos (1 dic 2026; antes eran 11 en tres filas): Proyectos ya tiene su tarjeta aquí mismo en Inicio,
  // Compus vive en Ajustes › Conectar (es para acomodarlas, no de diario) y Buscar Pin nunca salía fuera de la compu
  // (el Pin tiene «Encontrar mi Pin» en su pestaña). Las tres siguen en la lupa de arriba.
  const lista = [
    ["Timer", Ico.timer, timer],
    ["Alarmas", Ico.alarma, () => abrir({ que: "ajuste", id: "alarmas", titulo: "Alarmas y timers", de: "Inicio" })],
    ["Mi día", Ico.dia, () => pedir("Dame el resumen del día")],
    ["Clima", Ico.clima, () => pedir("Cómo va a estar el clima hoy")],
    ["Salud", IcoV.salud, () => abrir({ que: "salud", de: "Inicio" })],     // comida, dieta, gym y medicinas
    // Mensajes abre la segunda fila (también para quien solo tiene su iPhone): chats cifrados con amigos y grupos
    ["Mensajes", IconoMensajes, () => abrir({ que: "mensajes" })],
    sinPin ? null : ["Walkie", Ico.walkie, () => abrir({ que: "walkie" })],
    sinCompu ? null : ["Tu PC", Ico.pc, () => abrir({ que: "pc", de: "Inicio" })],
    // el escritorio de la nube (para iniciar sesión, un captcha o pagar lo que Ónix dejó listo): solo por Tailscale
    enTuRed && !cliente ? ["Tu nube", Ico.nube, abrirEscritorioNube] : null,
    cliente ? null : ["Suscriptores", Ico.gente, () => abrir({ que: "suscriptores", de: "Inicio" })],   // solo tu Ónix
  ].filter(Boolean);
  // botones redondos con su nombre abajo, acomodados en filas de cinco (sin deslizar de lado)
  return (
    <nav className="redondos" aria-label="Atajos">
      {lista.map(([n, I, f]) => <button key={n} className="redondo" onClick={f}><span className="r-c"><I /></span><span className="r-n">{n}</span></button>)}
    </nav>
  );
}

// ---------------------------------------------------------------- lo que viene: timers, recordatorios y alarmas
const reloj = (s) => {
  s = Math.max(0, Math.round(s));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), x = s % 60;
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(x).padStart(2, "0")}` : `${m}:${String(x).padStart(2, "0")}`;
};

// Una compu prendida con una versión vieja: sale arriba en Inicio con su botón. Antes el aviso «Hay una versión
// nueva» abría la app y el botón quedaba hasta abajo, en Avisos (o ni salía, si te atendía otra compu)
const partesV = (x) => String(x || "").split(".").map((n) => parseInt(n, 10) || 0);
const masVieja = (x, y) => { if (!x || !y) return false; const p = partesV(x), q = partesV(y);
  for (let i = 0; i < Math.max(p.length, q.length); i++) if ((p[i] || 0) !== (q[i] || 0)) return (p[i] || 0) < (q[i] || 0); return false; };
function HayVersion({ lat, ahora, nueva, pcEsMac }) {
  const aviso = useAviso();
  const [yendo, setYendo] = useState("");
  const [mandada, setMandada] = useState({});        // ya se le pidió: no se vuelve a enseñar mientras se reinicia
  const compus = [["pc", pcEsMac ? "Tu Mac" : "Tu PC", {}], ["segunda", "Tu otra compu", { compu: "segunda" }]]
    .filter(([k]) => lat[k] && ahora - lat[k].t < 60 && masVieja(lat[k].version, nueva) && mandada[k] !== nueva);
  if (!compus.length) return null;
  const actualizar = async (k, cuerpo) => {
    setYendo(k);
    try {
      const r = await api("/app/actualizar_pc", cuerpo);
      aviso(r.texto || r.error || "Listo");
      if (!r.error) setMandada((m) => ({ ...m, [k]: nueva }));
    } catch (e) { aviso(e.message); }
    setYendo("");
  };
  return (
    <div className="grupo te-espera">
      <div className="cab"><span>Versión nueva</span></div>
      <div className="lista">
        {compus.map(([k, nombre, cuerpo]) => (
          <div key={k} className="av-fila urgente">
            <div className="av-cuerpo">
              <div className="t">{nombre} tiene la {lat[k].version}</div>
              <div className="s multi">Ya salió la {nueva}. La baja de tu nube y se reinicia sola, tarda uno o dos minutos.</div>
            </div>
            <div className="av-botones">
              <button className="mini lleno" disabled={!!yendo} onClick={() => actualizar(k, cuerpo)}>{yendo === k ? "Mandando" : "Actualizar"}</button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function LoQueViene({ datos, quitar, abrir }) {
  const [ahora, setAhora] = useState(Date.now() / 1000);
  // la nube y el cel no tienen la misma hora exacta: se cuenta con la diferencia que mandó el servidor
  const desfase = datos.ahora ? datos.ahora - datos.recibido : 0;
  const lista = datos.pendientes || [];
  const corre = lista.some((r) => r.tipo === "timer");
  useEffect(() => {
    const id = setInterval(() => setAhora(Date.now() / 1000), corre ? 1000 : 30000);
    return () => clearInterval(id);
  }, [corre]);
  const t = ahora + desfase;
  const vivos = lista.filter((r) => r.cuando > t - 5 && r.tipo !== "recordatorio");
  if (!vivos.length) return (
    <div className="grupo" data-ancla="viene">
      <div className="cab"><span>Lo que viene</span></div>
      <div className="pie" style={{ paddingTop: 0 }}>Nada pendiente. Pon un timer arriba o dile a Ónix «recuérdame…».</div>
    </div>
  );
  return (
    <div className="grupo" data-ancla="viene">
      <div className="cab"><span>Lo que viene</span><span className="mono">{vivos.length}</span></div>
      <div className="lista">
        {vivos.map((r) => {
          const falta = r.cuando - t;
          const esTimer = r.tipo === "timer";
          const que = esTimer ? (r.enfoque ? "Enfoque" : "Timer") : r.tipo === "alarma" ? "Alarma" : "Recordatorio";
          const titulo = esTimer ? (r.texto && !/^timer de /i.test(r.texto) ? r.texto : `Timer de ${enTexto(Math.round((r.duracion || 0) / 60)) || "—"}`)
            : r.texto || que;
          const avance = esTimer && r.duracion ? Math.min(1, Math.max(0, 1 - falta / r.duracion)) : null;
          return (
            <div key={r.id} className="viene">
              <div className={"viene-cuando" + (esTimer ? " corre" : "")}>{esTimer ? reloj(falta) : hora(r.cuando)}</div>
              <div className="viene-cuerpo">
                <div className="t">{titulo}</div>
                <div className="s">{esTimer ? que : `${que} · ${dia(r.cuando)}`}</div>
              </div>
              {r.de_app
                ? <button className="mini" onClick={() => abrir({ que: "ajuste", id: "alarmas", titulo: "Alarmas y timers", de: "Inicio" })}>Editar</button>
                : <button className="mini" onClick={() => quitar(r)}>Quitar</button>}
              {avance != null && <span className="viene-riel" aria-hidden="true"><span style={{ width: `${avance * 100}%` }} /></span>}
            </div>
          );
        })}
      </div>
    </div>
  );
}

// El uso de tu plan de Claude más reciente entre tu PC y tu nube (antes tomaba el de la PC aunque estuviera apagada
// desde anoche). viejo: «hace 2 h» si el dato tiene más de 20 min. Lo usan Inicio y Actividad y uso.
export function usoClaude(d) {
  const lat = (d && d.latidos) || {}, pc = lat.pc, nube = lat.nube;
  const ahora = d ? d.ahora : Date.now() / 1000;
  const conT = (u, l) => (u && (u.sesion || u.semana) ? { ...u, t: u.t || l.t } : null);
  const uso = [pc && conT(pc.uso, pc), nube && conT(nube.uso, nube)].filter(Boolean).sort((a, b) => b.t - a.t)[0] || {};
  return { uso, viejo: uso.t && ahora - uso.t > 20 * 60 ? hace(uso.t, ahora) : "" };
}
// si ya pasó la hora de reinicio, ese porcentaje es de la ventana anterior: cuenta como 0 (igual que el Medidor)
const pctUso = (x) => (!x || x.usado == null ? null : x.reinicia && x.reinicia * 1000 <= Date.now() ? 0 : Math.round(x.usado));
// la fila «Actividad y uso» de Inicio: cuánto le pediste hoy y cómo va tu plan de Claude, en una línea
function resumenActividad(n, uso, listo) {
  const hoy = !listo ? "" : n ? `Hoy le pediste ${n} ${n === 1 ? "cosa" : "cosas"}` : "Hoy no le has pedido nada";
  const ses = pctUso(uso.sesion), sem = pctUso(uso.semana);
  const tope = Math.max(ses || 0, sem || 0) >= 90 ? ", casi al tope" : "";
  const va = [ses != null && `${ses}% de la sesión`, sem != null && `${sem}% de la semana`].filter(Boolean).join(" y ");
  const plan = va ? `tu plan de Claude va en ${va}${tope}` : "";
  const txt = [hoy, plan].filter(Boolean).join(" · ");
  return txt ? txt.charAt(0).toUpperCase() + txt.slice(1) : "Lo que le has pedido, por dónde y tu plan de Claude";
}

// el estado de tus compus y el Pin: lo último que vi sale al instante, y /app/latidos (rápido) lo pone al día
// antes de que llegue todo lo demás de /api/datos. Una sola fuente para toda la app: Inicio y el chat leen lo mismo y
// se ponen al día juntos (el chat lo pedía una vez al abrirse y se quedaba en «Tu nube» aunque Inicio ya dijera que
// atendía tu Mac, 1 dic 2026); se vuelve a pedir cada 20 s mientras la app está a la vista
const LATIDOS = { v: leer("onix-latidos", null), subs: new Set(), pidiendo: null };
export function publicarLatidos(x) {
  if (!x || !x.latidos) return;
  if (LATIDOS.v && (LATIDOS.v.ahora || 0) > (x.ahora || 0)) return;       // ya tengo uno más nuevo
  LATIDOS.v = { ahora: x.ahora, latidos: x.latidos };
  guardar("onix-latidos", LATIDOS.v);
  LATIDOS.subs.forEach((f) => f(LATIDOS.v));
}
export function refrescarLatidos() {
  if (!LATIDOS.pidiendo) {
    LATIDOS.pidiendo = api("/app/latidos").then(publicarLatidos).catch(() => null)
      .finally(() => { LATIDOS.pidiendo = null; });
  }
  return LATIDOS.pidiendo;
}
export function useLatidos(tick) {
  const [lat, setLat] = useState(LATIDOS.v);
  useEffect(() => { LATIDOS.subs.add(setLat); setLat(LATIDOS.v); return () => { LATIDOS.subs.delete(setLat); }; }, []);
  useEffect(() => { refrescarLatidos(); }, [tick]);
  useEffect(() => {
    const ver = () => { if (document.visibilityState === "visible") refrescarLatidos(); };
    const id = setInterval(ver, 20000);
    document.addEventListener("visibilitychange", ver);
    return () => { clearInterval(id); document.removeEventListener("visibilitychange", ver); };
  }, []);
  return lat;
}
// quién te contesta ahorita, con la misma regla en Inicio y en el chat: la compu que late como «pc» (hace menos de un
// minuto) o tu nube si todas están apagadas
export function atiende(lat) {
  if (!lat || !lat.latidos) return { sabe: false, pc: false, mac: false, nombre: "Tu compu", corto: "tu compu" };
  const pc = lat.latidos.pc;
  if (!pc || (lat.ahora || Date.now() / 1000) - (pc.t || 0) >= 60) return { sabe: true, pc: false, mac: false, nombre: "Tu nube", corto: "tu nube" };
  const mac = !!(pc.relevo || /mac/i.test(pc.equipo || ""));
  return { sabe: true, pc: true, mac, nombre: pc.nombre || (pc.relevo ? pc.equipo || "Tu Mac" : "Tu PC"), corto: mac ? "tu Mac" : "tu PC" };
}
export const quienAtiende = (lat) => atiende(lat).nombre;
const conLatidos = (d, lat) => (!lat ? d : !d ? { ...lat, eventos: [] } : (lat.ahora >= (d.ahora || 0) ? { ...d, ahora: lat.ahora, latidos: lat.latidos } : d));

// La búsqueda de Inicio y del Pin: una píldora abajo del título grande, como Salud › Explorar o Ajustes del iPhone.
// Al tocarla se abre el buscador de toda la app (buscar.jsx) con el teclado listo. Antes era un botón cuadrado que
// flotaba solo arriba a la derecha, encima del saludo, y se veía aventado (Alex, 1 dic 2026).
function PildoraBuscar({ buscar }) {
  return (
    <div role="search" className="pildora-caja">
      <button type="button" className="pildora-buscar" aria-label="Buscar en Ónix" onClick={buscar}><Ico.buscar /><span>Buscar en Ónix</span></button>
    </div>
  );
}

const saludo = () => { const h = new Date().getHours(); return h < 5 ? "Buenas noches" : h < 12 ? "Buenos días" : h < 19 ? "Buenas tardes" : "Buenas noches"; };

export function Hoy({ abrir, tick, pedir, buscar }) {
  const [d0, setD] = useState(null);
  const latRapidos = useLatidos(tick);
  const d = conLatidos(d0, latRapidos);
  const [ult, setUlt] = useState(undefined);
  const [viene, setViene] = useState(() => { const v = leer("onix-viene", null); return v && { ...v, sonando: [], permisos: [] }; });   // lo último que vi, para que salga al instante
  const [hojaTimer, setHojaTimer] = useState(false);
  useIr((x) => { if (x.accion !== "timer") return false; setHojaTimer(true); return true; });   // «Poner un timer» desde la lupa
  const [nueva, setNueva] = useState(null);          // la versión que tu nube reparte a tus compus
  const aviso = useAviso();
  const conHora = (x) => ({ ...x, recibido: Date.now() / 1000 });
  const cargarViene = async (cuerpo = {}) => {
    const x = await api("/app/inicio", cuerpo);
    // lo que espera respuesta (sonando, permisos) no se guarda: al volver a abrir ya puede no estar
    if (x && x.pendientes) { const v = conHora(x); setViene(v); guardar("onix-viene", { ...v, sonando: [], permisos: [] }); sincronizarAlarmas(v); }
    return x;
  };
  // cada parte se pinta en cuanto llega: antes se esperaba a las tres y, si una tardaba (tu PC lejos), «Cómo está
  // todo» y tu plan se quedaban en «…»
  const cargar = async () => {
    await Promise.all([
      api("/api/datos?dias=7").then((datos) => { if (datos) { setD(datos); publicarLatidos(datos); } }).catch(() => null),
      api("/api/lista").then((lista) => setUlt(lista ? (lista.grabaciones || [])[0] || null : null)).catch(() => null),
      cargarViene().catch(() => null),
      fetch("/descargar/hay").then((r) => r.json()).then((h) => setNueva((h && h.actualizacion) || null)).catch(() => null),
    ]);
  };
  useEffect(() => { cargar(); }, [tick]);
  // lo que espera tu respuesta (algo sonando, un permiso) se revisa cada 15 s mientras ves Inicio
  useEffect(() => {
    const id = setInterval(() => { if (document.visibilityState === "visible") cargarViene().catch(() => {}); }, 15000);
    return () => clearInterval(id);
  }, []);
  // cuando se acaba un timer, la lista se vuelve a pedir sola (ya sonó: se quita)
  useEffect(() => {
    if (!viene || !viene.pendientes) return;
    const desfase = viene.ahora ? viene.ahora - viene.recibido : 0;
    const prox = Math.min(...viene.pendientes.map((r) => r.cuando - desfase - Date.now() / 1000).filter((x) => x > 0));
    if (!isFinite(prox) || prox > 6 * 3600) return;           // (lo ya pasado no vuelve a pedir la lista en bucle)
    const id = setTimeout(() => cargarViene().catch(() => {}), Math.max(2, prox + 3) * 1000);
    return () => clearTimeout(id);
  }, [viene]);
  const ponerTimer = async (minutos, nombre) => {
    try {
      const x = await cargarViene({ accion: "timer", minutos, nombre });
      if (x && x.ok === false) { aviso(x.error || "No se pudo poner"); return false; }
      aviso((x && x.texto) || "Timer puesto");
      return true;
    } catch (e) { aviso(e.message); return false; }
  };
  const quitar = async (r) => {
    setViene((v) => v && { ...v, pendientes: v.pendientes.filter((y) => y.id !== r.id) });
    try { const x = await cargarViene({ accion: "quitar", id: r.id }); aviso((x && x.texto) || "Listo"); }
    catch (e) { aviso(e.message); cargarViene().catch(() => {}); }
  };

  const ahora = d ? d.ahora : Date.now() / 1000;
  const lat = (d && d.latidos) || {};
  const pc = lat.pc, nube = lat.nube;
  const pcViva = atiende(d).pc;                   // la misma regla que el nombre de arriba del chat
  // con tu PC apagada, la Mac late como «pc» (relevo): que se vea que es la Mac la que atiende, no tu PC
  const pcEsMac = !!pc && (pc.relevo || /mac/i.test(pc.equipo || ""));
  const nubeViva = !!nube && ahora - nube.t < 90;
  const donde = dondePin(d);
  const { a: aj } = useAjustes();
  // el Ónix de un cliente que solo tiene su iPhone (sin compu ni Pin): su Ónix es la nube y no se le enseña lo demás
  const cliente = !!(aj && aj.cliente);
  const sinCompu = cliente && !pcViva && aj.tiene_pc === false;
  const sinPin = cliente && aj.pin_activo === false && !donde.visto;
  const ev = d ? (d.eventos || []).filter((e) => e.texto) : [];
  const hoy0 = new Date(); hoy0.setHours(0, 0, 0, 0);
  const deHoy = ev.filter((e) => e.t * 1000 >= hoy0.getTime()).reverse();
  const ultIphone = ev.filter((e) => e.origen === "iphone").pop();

  const dias = Array.from({ length: 7 }).map((_, k) => {
    const a = new Date(hoy0); a.setDate(a.getDate() - (6 - k));
    const b = new Date(a); b.setDate(b.getDate() + 1);
    return { n: ev.filter((e) => e.t * 1000 >= a.getTime() && e.t * 1000 < b.getTime()).length,
      corto: a.toLocaleDateString("es-MX", { weekday: "narrow" }).toUpperCase(),
      nombre: a.toLocaleDateString("es-MX", { weekday: "long" }) };
  });
  // por aparato, no por cómo le hablaste: la voz y el teclado son tu PC, el Atajo y la app son el iPhone
  const APARATO = { voz: "pc", teclado: "pc", pc: "pc", iphone: "iphone", app: "iphone", cel: "iphone", pin: "pin" };
  const canales = Object.entries(ev.reduce((m, e) => { const a = APARATO[e.origen] || "pc"; return { ...m, [a]: (m[a] || 0) + 1 }; }, {}))
    .sort((a, b) => b[1] - a[1]);
  const maxCanal = Math.max(1, ...canales.map((c) => c[1]));
  const sinClaude = ev.filter((e) => e.via && !String(e.via).toLowerCase().includes("claude")).length;
  const tiempos = ev.map((e) => e.ms_total).filter(Boolean).sort((a, b) => a - b);
  const tipico = tiempos.length ? tiempos[Math.floor(tiempos.length / 2)] / 1000 : null;
  const { uso } = usoClaude(d);
  const fecha = new Date().toLocaleDateString("es-MX", { weekday: "long", day: "numeric", month: "long" });

  return (
    <Pantalla titulo={saludo()} sub={fecha} recargar={cargar}>
      {buscar && <PildoraBuscar buscar={buscar} />}
      {/* cómo está todo: el Pin con sus ojos (lo único con personalidad) y tres renglones en letra de máquina que dicen quién */}
      <div className="estado-tarjeta" aria-label="Cómo está todo">
        <span className={"et-ojos" + (d && !donde.cerca ? " lejos" : "")}><Cara tam={56} modo={!d ? "piensa" : ""} /></span>
        <div className="et-lineas">
          {[
            sinCompu ? null : pcViva && pcEsMac ? ["Mac", "atendiendo", true] : ["PC", !d ? "viendo" : pcViva ? "en línea" : "apagada", pcViva],
            sinPin ? null : ["Pin", !d ? "viendo" : donde.cerca ? "con " + donde.nombre + (donde.bat != null ? ` · ${donde.carga ? "cargando " : ""}${donde.bat}%` : "") : "lejos", donde.cerca],
            sinCompu ? [String((aj && aj.asistente) || "Ónix").slice(0, 8), !d ? "viendo" : nube && !nubeViva ? "despertando" : "en línea", nube ? nubeViva : true]
              : ["Nube", !d ? "viendo" : pcViva ? "en espera" : "atendiendo", nube ? nubeViva : true],
          ].filter(Boolean).map(([k, v, on]) => <div key={k} className={"et-l" + (d && !on ? " apagado" : "")}><span>{k}</span><b>{v}</b></div>)}
        </div>
      </div>
      <TeEspera datos={viene} hacer={cargarViene} />
      {!sinCompu && <HayVersion lat={lat} ahora={ahora} nueva={nueva} pcEsMac={pcEsMac} />}
      <Atajos abrir={abrir} pedir={pedir} timer={() => setHojaTimer(true)} sinCompu={sinCompu} sinPin={sinPin} />
      <HojaTimer abierta={hojaTimer} cerrar={() => setHojaTimer(false)} poner={ponerTimer} />
      {/* justo abajo de los círculos: ahí sale lo que pones con Timer y Alarmas (antes quedaba abajo del Resumen de hoy) */}
      {viene && <LoQueViene datos={viene} quitar={quitar} abrir={abrir} />}
      <TarjetaMensajes abrir={abrir} />
      <TarjetaVida abrir={abrir} />
      <TarjetaNotas abrir={abrir} viene={viene} />
      <TarjetaPulso abrir={abrir} pedir={pedir} />
      <Avisos datos={viene} hacer={cargarViene} />
      {!sinCompu && <TarjetaProyectos abrir={abrir} tick={tick} />}
      <Buzon tick={tick} />


      {ult && (
        <div className="grupo">
          <div className="cab"><span>Última grabación</span></div>
          <div className="lista">
            <Fila multi t={ult.titulo || "Grabación"} s={`${dia(ult.inicio)} · ${minutos(ult.duracion)}`} onClick={() => abrir({ que: "detalle", id: ult.id, titulo: ult.titulo })} />
          </div>
        </div>
      )}

      {/* una sola fila (antes eran tres bloques: Hoy le pediste, Tu plan de Claude y Actividad y uso); lo de los tres
          vive adentro de Actividad y uso */}
      <div className="grupo" data-ancla="actividad">
        <div className="lista"><Fila icono={<Ico.grafica />} multi t="Actividad y uso" s={resumenActividad(deHoy.length, uso, !!d0)} onClick={() => abrir({ que: "panel" })} /></div>
      </div>
    </Pantalla>
  );
}

// ================================================================ Grabaciones
const EXT_AUDIO = ["m4a", "mp3", "wav", "aac", "ogg", "oga", "opus", "flac", "caf", "amr", "webm", "aiff", "aif", "wma"];

const ETAPA_TXT = { video: "Sacando el audio del video", subiendo: "Subiendo", juntando: "Juntando las tomas", recibido: "Transcribiendo", transcribiendo: "Transcribiendo", voces: "Separando voces",
  resumiendo: "Resumiendo", guardando: "Guardando", listo: "Listo" };
// Una grabación que todavía se está subiendo o procesando: su barra con la etapa real
function FilaProceso({ t, reintentar, quitar }) {
  const mal = t.etapa === "error";
  const pct = Math.max(0, Math.min(100, Math.round(t.pct || 0)));
  return (
    <div className={"fila proceso" + (mal ? " mal" : "")}>
      <span className="cuerpo">
        <div className="t">{t.titulo || t.nombre || "Grabación"}</div>
        <div className="s">{mal ? "Error al procesar" + (t.error ? ": " + t.error : "") : `${ETAPA_TXT[t.etapa] || "Procesando"}… ${pct} %`}</div>
        {!mal && <div className="pr-barra"><span style={{ transform: `scaleX(${pct / 100})` }} /></div>}
        {mal && !t.se_puede_reintentar && t.origen === "atajo" && t.reintentar !== false && <div className="s">El audio está a salvo y Ónix lo vuelve a intentar solo.</div>}
        {mal && <div className="pr-botones">
          {t.se_puede_reintentar && <button className="mini" onClick={() => reintentar(t)}>Reintentar</button>}
          <button className="mini" onClick={() => quitar(t)}>Quitar</button>
        </div>}
      </span>
    </div>
  );
}

// Una fila de la lista que se puede mantener presionada para el menú chiquito
function FilaGrabacion({ g, abrir, menu }) {
  const sub = [hora(g.inicio), minutos(g.duracion), g.materia, g.origen === "pin" ? "Pin" : g.origen === "iphone" ? "iPhone" : ""].filter(Boolean).join(" · ");
  const mantener = useMantener((caja) => menu(g, caja, sub));
  return <Fila multi t={g.titulo || "Grabación"} s={sub} mantener={mantener} onClick={() => abrir({ que: "detalle", id: g.id, titulo: g.titulo })} />;
}

export function Grabaciones({ abrir, tick, buscar }) {
  const aviso = useAviso();
  const [lista, setLista] = useState(null);
  const [menu, setMenu] = useState(null);            // { g, caja, sub }
  const [nombre, setNombre] = useState(null);        // { g, v }
  const [mat, setMat] = useState(null);              // { g, v }
  const [borrar, setBorrar] = useState(null);        // g
  // ---- grabaciones que subes: se ven en la lista desde que empiezan a subir hasta que quedan listas
  const [subiendo, setSubiendo] = useState(null);      // { nombre, pct 0-1 } mientras sube el archivo
  const [trabajos, setTrabajos] = useState([]);       // lo que reporta el servidor: etapa, pct, error, gid
  const [llego, setLlego] = useState(null);           // { titulo, gid } la tarjeta de «ya llegó» (solo al 100)
  const vistos = useRef(new Set(leer("onix-trabajos-vistos", [])));
  const elegir = useRef();
  const traerTrabajos = async () => {
    try {
      const t = (await api("/app/trabajos")).trabajos || [];
      setTrabajos(t);
      // los que acaban de quedar: recargar la lista (la final reemplaza a la de «procesando») y avisar una vez
      const nuevos = t.filter((x) => x.etapa === "listo" && !vistos.current.has(x.id));
      if (nuevos.length) {
        nuevos.forEach((x) => vistos.current.add(x.id));
        guardar("onix-trabajos-vistos", [...vistos.current].slice(-60));
        await cargar();
        const recien = nuevos.filter((x) => Date.now() / 1000 - (x.t || 0) < 15 * 60);
        if (recien.length) setLlego({ titulo: recien[0].titulo || recien[0].nombre, gid: recien[0].gid, notas: recien[0].notas !== false, motivo: recien[0].sin_notas || "" });
      }
      return t;
    } catch (e) { return null; }
  };
  const activos = trabajos.filter((x) => x.etapa !== "listo" && !(x.etapa === "error" && vistos.current.has(x.id + ":quitado")));
  const procesando = activos.some((x) => x.etapa !== "error") || !!subiendo;
  useEffect(() => { traerTrabajos(); }, [tick]);
  useEffect(() => {
    if (subiendo && trabajos.some((t) => (subiendo.tid ? t.id === subiendo.tid
      : subiendo.pct >= 1 && t.nombre === subiendo.nombre && (t.creado || 0) >= subiendo.inicio - 5))) setSubiendo(null);
  }, [trabajos]);
  useEffect(() => {                                    // mientras algo se procesa, cada 3 s
    if (!procesando) return;
    const id = setInterval(traerTrabajos, 3000);
    return () => clearInterval(id);
  }, [procesando]);
  // la primera vez que se ve una «listo» de antes (otra sesión), no se avisa
  useEffect(() => { trabajos.filter((x) => x.etapa === "listo").forEach((x) => vistos.current.add(x.id)); }, []);

  // subir un audio a mano (por si el Atajo no funciona): solo audio
  const subirAudio = async (f) => {
    if (elegir.current) elegir.current.value = "";
    if (!f) return;
    const ext = (f.name.match(/\.([a-z0-9]+)$/i) || [])[1] || "";
    const video = esVideo(f);
    if (!video && !/^audio\//.test(f.type || "") && !EXT_AUDIO.includes(ext.toLowerCase())) {
      aviso("Ese archivo no es de audio ni de video. Sube un video o un m4a, mp3, wav, aac, ogg, opus o flac."); return;
    }
    if (f.size < 20000) { aviso("Ese archivo está vacío o es demasiado corto."); return; }
    const nombre = (f.name.replace(/\.[^.]+$/, "") || "Video").slice(0, 80);
    if (video) {                                        // del video solo sube el audio (en el cel, sin convertir)
      setSubiendo({ nombre, pct: 0, inicio: Date.now() / 1000, video: true });
      const audio = await audioDeArchivo(f, (p) => setSubiendo((s) => s && { ...s, pct: p }));
      if (audio) f = audio;
      else if (f.size > 590 * 1048576) { setSubiendo(null); aviso("No se pudo sacar el audio de ese video y pesa más de 590 MB. Recórtalo o guárdalo como audio."); return; }
      if (audio && audio.size < 2000) { setSubiendo(null); aviso("Ese video no tiene audio."); return; }
    }
    if (f.size > 590 * 1048576) { aviso("Ese audio pesa más de 590 MB, es demasiado grande."); return; }
    setSubiendo({ nombre, pct: 0, inicio: Date.now() / 1000 });
    const x = new XMLHttpRequest();
    x.open("POST", "/app/grabacion?nombre=" + encodeURIComponent(nombre));
    x.withCredentials = true;
    x.setRequestHeader("X-Onix", "1");
    x.setRequestHeader("Content-Type", f.type || "audio/mp4");
    x.upload.onprogress = (e) => e.lengthComputable && setSubiendo((s) => s && { ...s, pct: e.loaded / e.total });
    x.onload = async () => {
      let r = {}; try { r = JSON.parse(x.responseText || "{}"); } catch (e) { r = {}; }
      // la fila de «Subiendo» se queda hasta que el servidor ya enseña la suya (si no, salían dos un instante)
      if (x.status >= 200 && x.status < 300 && r.trabajo) { setSubiendo((s) => s && { ...s, pct: 1, tid: r.trabajo }); traerTrabajos(); }
      else { setSubiendo(null); aviso(r.error || "No se pudo subir el audio, intenta otra vez"); }
    };
    x.onerror = () => { setSubiendo(null); aviso("Se cortó el internet mientras subía. Intenta otra vez."); };
    x.send(f);
  };
  // varias tomas de la misma clase (se cortó la grabación): se suben en orden y la nube las junta en una sola
  const mandarParte = (blob, url, avance) => new Promise((ok) => {
    const x = new XMLHttpRequest();
    x.open("POST", url);
    x.withCredentials = true;
    x.setRequestHeader("X-Onix", "1");
    x.setRequestHeader("Content-Type", blob.type || "audio/mp4");
    x.upload.onprogress = (e) => e.lengthComputable && avance(e.loaded / e.total);
    x.onload = () => { let r = {}; try { r = JSON.parse(x.responseText || "{}"); } catch (e) { r = {}; } ok({ bien: x.status >= 200 && x.status < 300, r }); };
    x.onerror = () => ok({ bien: false, r: { error: "Se cortó el internet mientras subía. Intenta otra vez." } });
    x.send(blob);
  });
  const subirVarias = async (lista0) => {
    lista0 = [...lista0];        // copia ANTES de limpiar el selector: su lista de archivos se vacía al limpiarlo
    if (elegir.current) elegir.current.value = "";
    // en orden: por fecha si cada toma trae la suya (Archivos); si no (Fotos a veces les pone la misma), por nombre
    const fechas = [...lista0].map((f) => Math.round((f.lastModified || 0) / 1000));
    const porFecha = new Set(fechas).size === fechas.length && fechas.every((t) => t > 0);
    const lista = [...lista0].sort((a, b) => (porFecha ? (a.lastModified - b.lastModified) : 0)
      || a.name.localeCompare(b.name, "es", { numeric: true }));
    if (lista.length > 20) { aviso("Junta hasta 20 tomas a la vez."); return; }
    for (const f of lista) {
      const ext = ((f.name.match(/\.([a-z0-9]+)$/i) || [])[1] || "").toLowerCase();
      if (!esVideo(f) && !/^audio\//.test(f.type || "") && !EXT_AUDIO.includes(ext)) { aviso(`«${f.name}» no es audio ni video.`); return; }
      if (f.size < 20000) { aviso(`«${f.name}» está vacío o es demasiado corto.`); return; }
    }
    const nombre = ((lista[0].name.replace(/\.[^.]+$/, "") || "Grabación").slice(0, 64) + ` (${lista.length} tomas)`);
    const grupo = Array.from(crypto.getRandomValues(new Uint8Array(6)), (b) => b.toString(16).padStart(2, "0")).join("");
    const n = lista.length, inicio = Date.now() / 1000;
    setSubiendo({ nombre, pct: 0, inicio });
    for (let i = 0; i < n; i++) {
      let f = lista[i];
      if (esVideo(f)) {                                 // de cada video solo va el audio
        setSubiendo((s) => s && { ...s, video: true, pct: 0, toma: i + 1, tomas: n });
        const audio = await audioDeArchivo(f, (p) => setSubiendo((s) => s && { ...s, pct: p }));
        if (audio && audio.size >= 2000) f = audio;
      }
      if (f.size > 590 * 1048576) { setSubiendo(null); aviso(`La toma ${i + 1} pesa más de 590 MB, es demasiado grande.`); return; }
      setSubiendo((s) => s && { ...s, video: false, pct: i / n, toma: i + 1, tomas: n });
      const url = `/app/grabacion?nombre=${encodeURIComponent(nombre)}&grupo=${grupo}&parte=${i}&de=${n}`;
      const { bien, r } = await mandarParte(f, url, (p) => setSubiendo((s) => s && { ...s, pct: (i + p) / n }));
      if (!bien) { setSubiendo(null); aviso(r.error || `No se pudo subir la toma ${i + 1}, intenta otra vez`); return; }
      if (r.trabajo) { setSubiendo((s) => s && { ...s, pct: 1, tid: r.trabajo }); traerTrabajos(); aviso(`Listo: junto las ${n} tomas en una sola grabación`); }
    }
  };
  const reintentar = async (t) => {
    setTrabajos((l) => l.map((y) => (y.id === t.id ? { ...y, etapa: "recibido", pct: 30, error: null } : y)));
    try { await api("/app/reintentar", { id: t.id }); } catch (e) { aviso(e.message); }
    traerTrabajos();
  };
  const quitarError = (t) => { vistos.current.add(t.id + ":quitado"); guardar("onix-trabajos-vistos", [...vistos.current].slice(-60)); setTrabajos((l) => [...l]); };
  const [materias, setMaterias] = useState([]);
  const [materia, setMateria] = useState("");
  const [q, setQ] = useState("");
  const [res, setRes] = useState(null);
  const [preg, setPreg] = useState(null);
  const cargar = async () => {
    const d = await api("/api/lista").catch(() => null);
    if (d) { setLista(d.grabaciones || []); setMaterias(d.materias || []); }
  };
  useEffect(() => { cargar(); }, [tick]);
  useEffect(() => {
    if (!q.trim()) { setRes(null); return; }
    const id = setTimeout(async () => {
      try { setRes((await api("/api/buscar?q=" + encodeURIComponent(q.trim()))).resultados || []); } catch (e) { setRes([]); }
    }, 280);
    return () => clearTimeout(id);
  }, [q]);

  const preguntar = async () => {
    const pregunta = q.trim(); if (!pregunta) return;
    setPreg({ q: pregunta, r: null });
    try { const x = await api("/api/preguntar", { q: pregunta }); setPreg({ q: pregunta, r: x.respuesta || "No hay nada sobre eso.", f: x.fuentes || [] }); }
    catch (e) { setPreg({ q: pregunta, r: "No se pudo preguntar a tus clases: " + e.message }); }
  };

  const receta = async (k, t) => {
    const titulo = materia ? `${t} · ${materia}` : t;
    setPreg({ q: titulo, r: null });
    try { const x = await api("/api/receta", { que: k, materia }); setPreg({ q: titulo, r: x.respuesta || "No hay nada.", f: x.fuentes || [] }); }
    catch (e) { setPreg({ q: titulo, r: "No se pudo: " + e.message }); }
  };

  const cambiar = (id, cambio) => setLista((l) => (l || []).map((x) => (x.id === id ? { ...x, ...cambio } : x)));
  const guardarNombre = async () => {
    const v = (nombre.v || "").trim(), g = nombre.g; setNombre(null); if (!v || v === g.titulo) return;
    cambiar(g.id, { titulo: v });
    try { await api("/api/editar", { id: g.id, titulo: v }); aviso("Nombre cambiado"); } catch (e) { aviso(e.message); cargar(); }
  };
  const guardarMateria = async (v) => {
    const g = mat.g; v = (v || "").trim(); setMat(null); if (v === (g.materia || "")) return;
    cambiar(g.id, { materia: v });
    try { await api("/api/editar", { id: g.id, materia: v }); aviso(v ? "Ahora es de " + v : "Ya no tiene materia"); cargar(); } catch (e) { aviso(e.message); cargar(); }
  };
  const fijar = async (g) => {
    const si = !g.favorita; cambiar(g.id, { favorita: si ? 1 : 0 });
    try { await api("/api/favorita", { id: g.id, si }); } catch (e) { aviso(e.message); cargar(); }
  };
  const mandarPapelera = async () => {
    const g = borrar; setBorrar(null);
    setLista((l) => (l || []).filter((x) => x.id !== g.id));
    try { await api("/api/papelera", { id: g.id }); aviso("Se fue a la papelera"); } catch (e) { aviso(e.message); cargar(); }
  };
  const opciones = (g) => [
    { t: "Abrir", ico: <IcoMenu.abrir />, hacer: () => abrir({ que: "detalle", id: g.id, titulo: g.titulo }) },
    { t: "Cambiar el nombre", ico: <IcoMenu.lapiz />, hacer: () => setNombre({ g, v: g.titulo || "" }) },
    { t: g.favorita ? "Quitar de arriba" : "Fijar arriba", ico: <IcoMenu.fijar />, hacer: () => fijar(g) },
    { t: g.materia ? "Cambiar la materia" : "Ponerle materia", ico: <IcoMenu.materia />, hacer: () => setMat({ g, v: "" }) },
    { t: "Borrar", ico: <IcoMenu.basura />, peligro: true, hacer: () => setBorrar(g) },
  ];

  const grupos = useMemo(() => {
    const todas = (lista || []).filter((g) => !materia || g.materia === materia);
    const fijas = todas.filter((g) => g.favorita), filas = todas.filter((g) => !g.favorita);
    const out = fijas.length ? [{ k: "Fijadas", filas: fijas }] : [];
    // lo que se está subiendo o procesando va hasta arriba de «Hoy»
    const ya = new Set((lista || []).map((g) => g.id));
    const delServidor = activos.filter((t) => !(t.gid && ya.has(t.gid)));
    // la fila del servidor es «la mía» si es el mismo id, o (si todavía no llega el id) mismo nombre y de ahorita
    const esMia = (t) => (subiendo.tid ? t.id === subiendo.tid
      : subiendo.pct >= 1 && t.nombre === subiendo.nombre && (t.creado || 0) >= subiendo.inicio - 5);
    const mio = subiendo && !delServidor.some(esMia)
      ? [{ id: "subiendo", nombre: subiendo.tomas ? `${subiendo.nombre} · toma ${subiendo.toma} de ${subiendo.tomas}` : subiendo.nombre,
           etapa: subiendo.video ? "video" : "subiendo", pct: subiendo.video ? subiendo.pct * 100 : subiendo.pct * 30 }] : [];
    const enProceso = [...mio, ...delServidor].map((t) => ({ ...t, _proceso: true }));
    if (enProceso.length && !materia) {
      const hoy = dia(Date.now() / 1000);
      const primero = filas.length && dia(filas[0].inicio) === hoy;
      if (primero) out.push({ k: hoy, filas: [...enProceso, ...filas.filter((g) => dia(g.inicio) === hoy)] });
      else out.push({ k: hoy, filas: enProceso });
    }
    const metido = out.length && out[out.length - 1].filas.some((x) => x._proceso) ? out[out.length - 1].k : null;
    filas.forEach((g) => { const k = dia(g.inicio); if (k === metido) return; const ultimo = out[out.length - 1];
      if (ultimo && ultimo.k === k) ultimo.filas.push(g); else out.push({ k, filas: [g] }); });
    return out;
  }, [lista, materia, subiendo, trabajos]);

  return (
    <Pantalla titulo="Grabaciones" recargar={async () => { await Promise.all([cargar(), traerTrabajos()]); }}
      der={<div className="botones-der">
        <button className="icono-btn con-texto" onClick={() => abrir({ que: "plantillas" })}><Ico.plantilla /><span>Plantillas</span></button>
        <button className="icono-btn mas-btn" onClick={() => elegir.current && elegir.current.click()} aria-label="Importar audios o videos (varias tomas se juntan en una)">
          <svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" /></svg>
        </button>
      </div>}>
      <input ref={elegir} type="file" accept="audio/*,video/*,.m4a,.mp3,.wav,.aac,.ogg,.oga,.opus,.flac,.caf,.amr,.webm,.aiff,.wma,.mp4,.mov,.m4v" hidden multiple
        onChange={(e) => {
          // se copian los archivos antes de nada: al limpiar el selector (para poder elegir los mismos otra vez) su
          // lista se vacía, y con varios audios no se subía nada ni salía ningún aviso
          const fs = [...(e.target.files || [])];
          if (!fs.length) return;
          (fs.length > 1 ? subirVarias(fs) : subirAudio(fs[0])).catch((err) => { setSubiendo(null); aviso("No se pudo subir: " + (err && err.message || err)); });
        }} />
      {llego && (
        <div className="subida bien">
          <div className="sb-t">«{llego.titulo}» ya llegó</div>
          <div className="sb-s">{llego.notas ? "Ya tiene su transcripción, resumen y título."
            : llego.motivo === "sin_voz" ? "Casi no se oye nada en el audio, así que no hay notas que hacer."
            : "Ya está su transcripción, pero Claude no contestó a tiempo y salió sin notas. Ábrela y desde ahí vuelve a hacer las notas."}</div>
          <div style={{ display: "flex", gap: 8, marginTop: 6 }}>
            {llego.gid && <button className="mini" onClick={() => { const g = llego; setLlego(null); abrir({ que: "detalle", id: g.gid, titulo: g.titulo }); }}>Abrirla</button>}
            <button className="mini" onClick={() => setLlego(null)}>Listo</button>
          </div>
        </div>
      )}
      <div className="buscador"><Ico.lupa /><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Buscar o preguntar a tus clases"
        enterKeyHint="search" onKeyDown={(e) => { if (e.key === "Enter") { e.target.blur(); } }} /></div>
      {!q && lista && lista.length > 0 && (
        <div className="chips recetas">
          {[["examen", "¿Qué entra en el examen?"], ["semana", "Resúmeme la semana"], ["pendientes", "¿Qué tengo pendiente?"],
            ["fechas", "¿Qué fechas dijeron?"], ["dudas", "¿Qué quedó en el aire?"]].map(([k, t]) => (
            <button key={k} className="chip" onClick={() => receta(k, t)}>{t}</button>))}
        </div>
      )}
      {!q && materias.length > 0 && (
        <div className="chips">
          {["", ...materias].map((m) => <button key={m || "todas"} className="chip" aria-pressed={m === materia} onClick={() => setMateria(m)}>{m || "Todas"}</button>)}
        </div>
      )}

      {q.trim() ? (
        <>
          <div className="grupo">
            <div className="lista"><Fila icono={<Cara tam={22} corona={false} />} t="Preguntarle a tus clases" s={`«${q.trim()}»`} onClick={preguntar} /></div>
          </div>
          <div className="grupo">
            <div className="cab"><span>Dónde se dijo</span><span className="mono">{res ? res.length : ""}</span></div>
            {res === null ? <Esqueleto filas={2} /> : res.length ? (
              <div className="lista">{res.map((r, i) => (
                <Fila key={i} multi t={r.texto} s={`${r.titulo || ""} · ${mmss(r.inicio)}`} onClick={() => abrir({ que: "detalle", id: r.grabacion, en: r.inicio, titulo: r.titulo })} />
              ))}</div>
            ) : <div className="vacio">No aparece en ninguna grabación. Prueba preguntándole a tus clases.</div>}
          </div>
          {/* al final: lo mismo en toda la app (pantallas, ajustes, Tu vida), por si no era de tus clases */}
          {buscar && <div className="grupo">
            <div className="lista"><Fila icono={<Ico.lupa />} t="Buscar en toda la app" s={`«${q.trim()}» en pantallas, ajustes y Tu vida`} onClick={() => buscar(q.trim())} /></div>
          </div>}
        </>
      ) : lista === null ? <div className="grupo"><Esqueleto filas={5} /></div> : grupos.length ? grupos.map((gr) => (
        <div className="grupo" key={gr.k}>
          <div className="cab"><span>{gr.k}</span></div>
          <div className="lista">{gr.filas.map((g) => (
            g._proceso ? <FilaProceso key={"p-" + g.id} t={g} reintentar={reintentar} quitar={quitarError} />
              : <FilaGrabacion key={g.id} g={g} abrir={abrir} menu={(g, caja, sub) => setMenu({ g, caja, sub })} />
          ))}</div>
        </div>
      )) : (
        <div className="vacio" style={{ paddingTop: 80 }}>
          <Cara tam={64} /><div style={{ marginTop: 18 }}>Todavía no hay grabaciones.<br />Sube un audio o video de tu clase o junta y aquí salen sus notas.</div>
          <button className="btn" style={{ marginTop: 22 }} onClick={() => elegir.current && elegir.current.click()}>Subir una grabación</button>
        </div>
      )}

      {menu && <MenuFila caja={menu.caja} cerrar={() => setMenu(null)} opciones={opciones(menu.g)}
        fila={<div className="fila"><span className="cuerpo"><div className="t">{menu.g.titulo || "Grabación"}</div><div className="s">{menu.sub}</div></span></div>} />}

      <Hoja abierta={!!nombre} cerrar={() => setNombre(null)} titulo="Cambiar el nombre">
        {nombre && <div className="pad">
          <input className="campo" autoFocus value={nombre.v} onChange={(e) => setNombre({ ...nombre, v: e.target.value })}
            onKeyDown={(e) => e.key === "Enter" && guardarNombre()} enterKeyHint="done" />
          <button className="btn" style={{ marginTop: 12 }} disabled={!nombre.v.trim()} onClick={guardarNombre}>Guardar</button>
        </div>}
      </Hoja>
      <Hoja abierta={!!mat} cerrar={() => setMat(null)} titulo={mat && mat.g.materia ? "Cambiar la materia" : "Ponerle materia"}>
        {mat && <div className="pad">
          {materias.length > 0 && <div className="chips envolver" style={{ padding: 0, marginBottom: 14 }}>{materias.map((m) => (
            <button key={m} className="chip" aria-pressed={m === mat.g.materia} onClick={() => guardarMateria(m)}>{m}</button>))}</div>}
          <input className="campo" value={mat.v} placeholder="Otra materia" onChange={(e) => setMat({ ...mat, v: e.target.value })}
            onKeyDown={(e) => e.key === "Enter" && mat.v.trim() && guardarMateria(mat.v)} enterKeyHint="done" />
          <button className="btn" style={{ marginTop: 12 }} disabled={!mat.v.trim()} onClick={() => guardarMateria(mat.v)}>Guardar</button>
          {mat.g.materia && <button className="btn borde" style={{ marginTop: 10 }} onClick={() => guardarMateria("")}>Quitarle la materia</button>}
        </div>}
      </Hoja>
      <Hoja abierta={!!borrar} cerrar={() => setBorrar(null)} titulo="¿Borrar esta grabación?">
        {borrar && <div className="pad">
          <div className="pie" style={{ padding: "0 0 14px" }}>«{borrar.titulo || "Grabación"}» se va a la papelera, con su audio y sus notas. Si te arrepientes, ahí sigue.</div>
          <button className="btn peligro" onClick={mandarPapelera}>Mandarla a la papelera</button>
          <button className="btn borde" style={{ marginTop: 10 }} onClick={() => setBorrar(null)}>Cancelar</button>
        </div>}
      </Hoja>

      <Hoja abierta={!!preg} cerrar={() => setPreg(null)} titulo={preg && preg.q}>
        {preg && (preg.r == null
          ? <div className="vacio"><Cara tam={40} corona={false} modo="piensa" /><div style={{ marginTop: 12 }}>Buscando en tus clases…</div></div>
          : <>
            <div className="respuesta">{String(preg.r).split(/(\[\d+\])/).map((t, i) => {
              const m = t.match(/^\[(\d+)\]$/); const f = m && (preg.f || [])[+m[1] - 1];
              return f ? <button key={i} className="fuente" onClick={() => { setPreg(null); abrir({ que: "detalle", id: f.grabacion, en: f.inicio, titulo: f.titulo }); }}>{mmss(f.inicio || 0)}</button> : <span key={i}>{t}</span>;
            })}</div>
            {(preg.f || []).length > 0 && <><div className="cab-hoja">De dónde salió</div><div className="lista">{preg.f.slice(0, 5).map((f, i) => (
              <Fila key={i} multi t={String(f.texto || "").replace(/[\[\]]/g, "")} s={`${f.titulo || ""} · ${mmss(f.inicio || 0)}`}
                onClick={() => { setPreg(null); abrir({ que: "detalle", id: f.grabacion, en: f.inicio, titulo: f.titulo }); }} />))}</div></>}
          </>)}
      </Hoja>
    </Pantalla>
  );
}

// ================================================================ Detalle de una grabación
const PARTES = [["resumen", "Resumen"], ["transcripcion", "Transcripción"], ["mapa", "Mapa"], ["repaso", "Repaso"], ["pendientes", "Pendientes"]];
const TONOS = ["#F2B38A", "#F2D7A6", "#9ED8C2", "#F5A3B5", "#A9C7F5", "#D9D3E3"];

// Compartir el Word o el PDF, escogiendo con qué versión de las notas (plantilla) y viéndola antes
function MandarTg({ abierta, cerrar, g, aviso, otraPlantilla }) {
  const [formato, setFormato] = useState("pdf");
  const [cual, setCual] = useState("actual");
  const [yendo, setYendo] = useState(false);
  const d = g.datos || {};
  const { ps, setPs } = usePlantillas();
  const bonito = (k) => (ps && ps[k] && ps[k].nombre) || (k ? k.charAt(0).toUpperCase() + k.slice(1) : "");
  const actualNom = (d.plantilla_nombre && d.plantilla_nombre !== d.plantilla ? d.plantilla_nombre : bonito(d.plantilla)) || "Notas de ahora";
  // una sola por nombre; si una versión vieja se llama igual que la de ahora, se le pone «antes»
  const vistos = new Set([actualNom.toLowerCase()]);
  const opciones = [{ k: "actual", nombre: actualNom, plantilla: d.plantilla },
    ...(g.versiones || []).map((v) => {
      let nombre = (v.nombre && v.nombre !== v.plantilla ? v.nombre : bonito(v.plantilla)) || "Otra versión";
      if (vistos.has(nombre.toLowerCase())) nombre += " (antes)";
      if (vistos.has(nombre.toLowerCase())) return null;
      vistos.add(nombre.toLowerCase());
      return { k: String(v.i), nombre, plantilla: v.plantilla };
    }).filter(Boolean)];
  const elegida = opciones.find((o) => o.k === cual) || opciones[0];
  const pl = (ps && ps[elegida.plantilla]) || {};
  // cómo se ve: arranca como lo dice la plantilla y lo cambias aquí mismo solo para este documento
  const [look, setLook] = useState(null);
  useEffect(() => { if (abierta) { setCual("actual"); setLook(null); } }, [abierta]);
  // qué partes lleva el documento: solo las que esta grabación sí tiene
  const extras = [["mapa", "Mapa", !!((d.mapa && (d.mapa.ramas || []).length) || (d.conceptos && (d.conceptos.nodos || []).length))],
    ["estudio", "Preguntas y tarjetas", !!((d.preguntas || []).length || (d.tarjetas || []).length)], ["transcripcion", "Transcripción", true]]
    .filter((x) => x[2]);
  const llevaPl = () => { const bs = bloquesIniciales(pl); return extras.map((x) => x[0]).filter((t) => { const b = bs.find((y) => y.tipo === t); return !b || b.on; }); };
  useEffect(() => { if (abierta && ps) setLook({ estilo: pl.estilo || "cuaderno", color: pl.color || "azul", titulos: pl.titulos || "normal",
    renglones: pl.renglones !== false, caratula: !!(pl.caratula && pl.caratula.on), lleva: llevaPl() }); }, [abierta, ps, elegida.plantilla]);
  const cambiado = look && pl && (look.estilo !== (pl.estilo || "cuaderno") || look.color !== (pl.color || "azul") || look.titulos !== (pl.titulos || "normal")
    || look.renglones !== (pl.renglones !== false) || look.caratula !== !!(pl.caratula && pl.caratula.on) || look.lleva.join() !== llevaPl().join());
  const qs = look ? `estilo=${look.estilo}&color=${look.color}&titulos=${look.titulos}&renglones=${look.renglones ? 1 : 0}&caratula=${look.caratula ? 1 : 0}`
    + `&partes=${extras.map((x) => x[0]).join(",")}&lleva=${look.lleva.join(",")}` : "";
  const llevar = (t) => setLook((x) => ({ ...x, lleva: extras.map((e) => e[0]).filter((k) => (k === t) !== x.lleva.includes(k)) }));
  const poner = (k, v) => setLook((x) => ({ ...x, [k]: v }));

  // las hojas de verdad, como imagen, y el archivo listo para compartir (así la hoja del iPhone sale al instante)
  const [hojas, setHojas] = useState(null), [listo, setListo] = useState(null), [armando, setArmando] = useState(false);
  useEffect(() => {
    if (!abierta || !look) return;
    let vivo = true; setArmando(true); setListo(null);
    const t = setTimeout(async () => {
      const ver = cual === "actual" ? "" : "&version=" + cual;
      try {
        const v = await api("/api/vista_doc/" + encodeURIComponent(g.id) + "?formato=" + formato + ver + "&" + qs);
        if (vivo) setHojas(v);
      } catch (e) { if (vivo) setHojas({ error: e.message }); }
      try {
        const r = await fetch("/api/exportar/" + encodeURIComponent(g.id) + "/" + (formato === "pdf" ? "pdf" : "word") + (cual === "actual" ? "" : "-v" + cual) + "?" + qs, { credentials: "same-origin" });
        if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "No se pudo armar");
        const nom = decodeURIComponent(((r.headers.get("Content-Disposition") || "").match(/filename\*=UTF-8''([^;]+)/) || [])[1] || "") || `${g.titulo || "Notas"}.${formato === "pdf" ? "pdf" : "docx"}`;
        const b = await r.blob();
        if (vivo) setListo(new File([b], nom, { type: b.type }));
      } catch (e) { if (vivo) setListo({ error: e.message }); }
      if (vivo) setArmando(false);
    }, 350);
    return () => { vivo = false; clearTimeout(t); };
  }, [abierta, formato, cual, qs, g && g.id]);

  const ir = async () => {
    setYendo(true);
    try { aviso((await api("/api/celular", { id: g.id, que: formato === "pdf" ? "pdf" : "word", version: cual, ajustes: { ...look, lleva: look.lleva.join(","), partes: extras.map((x) => x[0]).join(",") } })).texto || "Listo"); cerrar(); }
    catch (e) { aviso(e.message); }
    setYendo(false);
  };
  const guardarEnPlantilla = async () => {
    if (!elegida.plantilla || !pl.nombre) return;
    try {
      const bloques = bloquesIniciales(pl).map((b) => (extras.some((x) => x[0] === b.tipo) ? { ...b, on: look.lleva.includes(b.tipo) } : b));
      for (const t of look.lleva) if (!bloques.some((b) => b.tipo === t)) bloques.push({ tipo: t, on: true });
      const r = await api("/api/plantilla", { ...pl, clave: elegida.plantilla, estilo: look.estilo, color: look.color, titulos: look.titulos,
        renglones: look.renglones, bloques, caratula: { ...(pl.caratula || {}), on: look.caratula, estilo: CARATULA_DE[look.estilo] || "cuaderno" } });
      setPs(r.plantillas); aviso("Listo, así queda siempre en " + pl.nombre);
    } catch (e) { aviso(e.message); }
  };
  return (
    <Hoja abierta={abierta} cerrar={cerrar} titulo="Word o PDF">
      <div className="pad">
        <div className="seg-ajuste ancho">{[["PDF", "pdf"], ["Word", "word"]].map(([t, k]) => (
          <button key={k} aria-pressed={formato === k} onClick={() => setFormato(k)}>{t}</button>))}</div>
      </div>
      {opciones.length > 1 && <><div className="cab-hoja">Con qué plantilla</div>
        <div className="chips envolver" style={{ padding: "0 20px" }}>{opciones.map((o) => (
          <button key={o.k} className="chip" aria-pressed={o.k === cual} onClick={() => setCual(o.k)}>{o.nombre}</button>))}</div></>}

      {look && <div className="pad opciones-doc">
        <div className="od-fila">{[["cuaderno", "Cuaderno"], ["limpio", "Limpio"], ["profesional", "Profesional"], ["colores", "Colores"]].map(([k, t]) => (
          <button key={k} className="chip" aria-pressed={look.estilo === k} onClick={() => poner("estilo", k)}>{t}</button>))}</div>
        <div className="od-fila colores-pl">{Object.entries(COLORES).map(([k, [c]]) => (
          <button key={k} aria-pressed={look.color === k} aria-label={"Color " + k} style={{ background: c }} onClick={() => poner("color", k)} />))}</div>
        <div className="od-fila">
          {look.estilo === "cuaderno" && <button className="chip" aria-pressed={look.renglones} onClick={() => poner("renglones", !look.renglones)}>Renglones</button>}
          <button className="chip" aria-pressed={look.caratula} onClick={() => poner("caratula", !look.caratula)}>Carátula</button>
          <button className="chip" aria-pressed={look.titulos === "numerados"} onClick={() => poner("titulos", look.titulos === "numerados" ? "normal" : "numerados")}>Títulos numerados</button>
        </div>
        <div className="od-cab">Qué lleva</div>
        <div className="od-fila">{extras.map(([k, t]) => (
          <button key={k} className="chip" aria-pressed={look.lleva.includes(k)} onClick={() => llevar(k)}>{t}</button>))}</div>
        {cambiado && pl.nombre && <button className="mini" onClick={guardarEnPlantilla}>Dejarlo así siempre en {pl.nombre}</button>}
      </div>}

      <div className="hojas-doc">
        {(!hojas || armando) && !(hojas && hojas.hojas) && <div className="hd-cargando"><Cara tam={34} corona={false} modo="piensa" /><span>Armando el documento…</span></div>}
        {hojas && hojas.error && <div className="pie" style={{ padding: "0 20px" }}>{hojas.error}</div>}
        {hojas && hojas.hojas && <div className={"hd-riel" + (armando ? " opaco" : "")}>{hojas.hojas.map((src, i) => <img key={i} src={src} alt={"Hoja " + (i + 1)} />)}</div>}
        {hojas && hojas.hojas && <div className="pie" style={{ padding: "4px 20px 0" }}>{hojas.total} hoja{hojas.total !== 1 ? "s" : ""}{hojas.total > hojas.hojas.length ? `, aquí ves las primeras ${hojas.hojas.length}` : ""}. Desliza para verlas.</div>}
      </div>

      <div className="pad">
        <button className="btn" disabled={armando || !listo || listo.error} onClick={() => listo && !listo.error && compartir(listo)}>
          {armando ? "Armando el " + (formato === "pdf" ? "PDF" : "Word") : listo && listo.error ? "No se pudo armar" : "Compartir o guardar"}</button>
        {listo && listo.error && <div className="pie" style={{ padding: "6px 0 0" }}>{listo.error}</div>}
        <button className="btn borde" style={{ marginTop: 10 }} onClick={otraPlantilla}>Hacer las notas con otra plantilla</button>
      </div>
    </Hoja>
  );
}

// la carátula va con el estilo del documento, para que no se vea de otro lado
const CARATULA_DE = { cuaderno: "cuaderno", limpio: "moderna", colores: "moderna", profesional: "clasica" };

// El reproductor de abajo: lleva su propio tiempo, así la página no se vuelve a dibujar 4 veces por segundo
function Reproductor({ audio, a: elAudio, duracion, suena, ir }) {
  const [t, setT] = useState(0);
  const [dur, setDur] = useState(0);
  const [vel, setVel] = useState(() => leer("onix-vel", 1));
  const riel = useRef();
  useEffect(() => {
    const a = elAudio; if (!a) return;
    const tu = () => setT(Math.floor(a.currentTime * 2) / 2), md = () => setDur(a.duration || duracion || 0);
    a.addEventListener("timeupdate", tu); a.addEventListener("loadedmetadata", md); md();
    return () => { a.removeEventListener("timeupdate", tu); a.removeEventListener("loadedmetadata", md); };
  }, [elAudio]);
  const fin = (isFinite(dur) && dur) || duracion || 0;
  const arrastra = (e) => {
    const r = riel.current.getBoundingClientRect();
    const x = Math.min(1, Math.max(0, (e.clientX - r.left) / r.width));
    if (audio.current && fin) { audio.current.currentTime = x * fin; setT(x * fin); }
  };
  return (
    <div className="player">
      <button className="salto" onClick={() => ir(t - 15)} aria-label="15 s atrás"><Ico.atras15 /></button>
      <button className="play" onClick={() => (audio.current && (audio.current.paused ? audio.current.play() : audio.current.pause()))} aria-label={suena ? "Pausa" : "Reproducir"}>
        {suena ? <Ico.pausa /> : <Ico.play />}
      </button>
      <button className="salto" onClick={() => ir(t + 15)} aria-label="15 s adelante"><Ico.adel15 /></button>
      <button className="vel" aria-label="Velocidad" onClick={() => {
        const n = { 1: 1.25, 1.25: 1.5, 1.5: 2, 2: 2.5, 2.5: 3, 3: 1 }[vel] || 1;
        setVel(n); guardar("onix-vel", n); if (audio.current) audio.current.playbackRate = n;
      }}>{String(vel).replace(".", ",")}×</button>
      <div className="linea">
        <div className="riel" ref={riel} onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); arrastra(e); }}
          onPointerMove={(e) => { if (e.currentTarget.hasPointerCapture(e.pointerId)) arrastra(e); }}>
          <div><span style={{ width: fin ? `${(t / fin) * 100}%` : 0 }} /></div>
        </div>
        <div className="tiempos"><span>{mmss(t)}</span><span>-{mmss(Math.max(0, fin - t))}</span></div>
      </div>
    </div>
  );
}

// Las fuentes de un punto: el minuto donde se dijo. Al tocarlo se abre lo que se dijo ahí y lo puedes oír.
function Fuentes({ fs, ir, abierta, abrir }) {
  if (!fs || !fs.length) return null;
  return (
    <span className="fuentes">
      {fs.map((f, i) => <button key={i} className={"fuente" + (abierta === i ? " on" : "")} onClick={() => abrir(abierta === i ? null : i)}
        aria-label={"Fuente en el " + mmss(f.de)}>{mmss(f.de)}</button>)}
    </span>
  );
}
const MandarCtx = createContext(null);
function Cita({ f, ir }) {
  const mandar = useContext(MandarCtx);
  if (!f) return null;
  return (
    <div className="cita">
      <div className="cita-cab"><span>{f.quien ? f.quien + " · " : ""}{mmss(f.de)} a {mmss(f.a)}</span>
        <span style={{ display: "flex", gap: 6 }}>
          {mandar && <button className="mini" onClick={() => mandar(f.de, f.a)}><Ico.tele /> Mandar</button>}
          <button className="mini" onClick={() => ir(f.de)}><Ico.play /> Oír</button>
        </span></div>
      <div>{f.texto}</div>
    </div>
  );
}
// un renglón con sus fuentes (punto, párrafo, sección): muestra la cita abierta debajo
function ConFuentes({ fs, ir, children, como = "div", clase = "" }) {
  const [abierta, setAbierta] = useState(null);
  const Tag = como;
  return (
    <Tag className={clase}>
      {children}<Fuentes fs={fs} ir={ir} abierta={abierta} abrir={setAbierta} />
      {abierta != null && <Cita f={fs[abierta]} ir={ir} />}
    </Tag>
  );
}

export function Detalle({ id, en, titulo: tituloInicial, atras, tick, abrir }) {
  const aviso = useAviso();
  const [g, setG] = useState(null);
  const [error, setError] = useState(null);
  const [parte, setParte] = useState(en != null ? "transcripcion" : "resumen");
  const [menu, setMenu] = useState(false);
  // los archivos sueltos se bajan en cuanto abres el menú: así al picarle sale la hoja normal del iPhone
  // (Guardar en Archivos, WhatsApp, Correo, Anki…) y no una pestaña aparte sin tu sesión
  const sueltos = [["md", "Notas en Markdown", "Para Notion u Obsidian"], ["srt", "Subtítulos (SRT)", "Para un video"],
    ["anki", "Tarjetas para Anki", "Ábrelo con Anki o guárdalo en Archivos"], ["txt", "Transcripción en texto", ""]];
  const [archivos, setArchivos] = useState({});
  useEffect(() => {
    if (!menu || !g) return;
    let vivo = true;
    for (const [f] of sueltos) {
      if (archivos[f] && !archivos[f].error) continue;
      (async () => {
        let x;
        try {
          const r = await fetch("/api/exportar/" + encodeURIComponent(g.id) + "/" + f, { credentials: "same-origin" });
          if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "No se pudo preparar");
          const nom = decodeURIComponent(((r.headers.get("Content-Disposition") || "").match(/filename\*=UTF-8''([^;]+)/) || [])[1] || "") || `${g.titulo || "Notas"}.${f === "md" ? "md" : f === "srt" ? "srt" : "txt"}`;
          const b = await r.blob();
          x = new File([b], nom, { type: b.type || "text/plain" });
        } catch (e) { x = { error: e.message }; }
        if (vivo) setArchivos((a) => ({ ...a, [f]: x }));
      })();
    }
    return () => { vivo = false; };
  }, [menu, g && g.id]);
  useEffect(() => { setArchivos({}); }, [g && g.id, g && g.datos && (g.datos.tarjetas || []).length, g && g.datos && (g.datos.preguntas || []).length]);
  const [cambiar, setCambiar] = useState(false);
  const [renombrar, setRenombrar] = useState(null);
  const [voz, setVoz] = useState(null);
  const [actual, setActual] = useState(-1);     // el renglón que va sonando (solo cambia cuando cambia de renglón)
  const [suena, setSuena] = useState(false);
  const [aud, setAud] = useState(null);         // el mismo Audio, como estado: el reproductor se cuelga de él
  const audio = useRef(null);
  const zona = useRef(null);

  const cargar = async () => {
    try { setG(await api("/api/grabacion/" + encodeURIComponent(id))); setError(null); }
    catch (e) { setError(e.message); }
  };
  useEffect(() => { cargar(); }, [id, tick]);
  useEffect(() => {
    if (!g || !g.audio) return;
    const a = new Audio("/api/audio/" + encodeURIComponent(g.id));
    a.preload = "metadata"; audio.current = a; setAud(a);
    const segs = g.segmentos || [];
    a.addEventListener("timeupdate", () => {           // búsqueda binaria: con miles de renglones no se traba
      let lo = 0, hi = segs.length - 1, k = -1; const t = a.currentTime;
      while (lo <= hi) { const m = (lo + hi) >> 1; if (segs[m].inicio <= t) { k = m; lo = m + 1; } else hi = m - 1; }
      setActual(k);
    });
    a.addEventListener("loadedmetadata", () => { if (en) a.currentTime = en; });
    a.addEventListener("play", () => setSuena(true)); a.addEventListener("pause", () => setSuena(false));
    a.playbackRate = leer("onix-vel", 1); a.preservesPitch = true;
    return () => { a.pause(); a.src = ""; };
  }, [g && g.id]);

  const ir = (s) => { const a = audio.current; if (!a) return; a.currentTime = Math.max(0, s); a.play(); };
  const d = (g && g.datos) || {};
  const titulo = (g && (d.titulo_editado || g.titulo || d.titulo)) || tituloInicial || "Grabación";
  const quien = useMemo(() => {
    const m = {}; let i = 0;
    ((g && g.segmentos) || []).forEach((s) => { if (s.hablante && !(s.hablante in m)) m[s.hablante] = TONOS[i++ % TONOS.length]; });
    return m;
  }, [g]);
  const etiquetaDe = (nombre) => { const h = (g && g.hablantes) || {}; return Object.keys(h).find((k) => h[k] === nombre) || nombre; };

  // seguir la transcripción mientras suena
  useEffect(() => {
    if (!suena || parte !== "transcripcion" || actual < 0) return;
    const el = document.getElementById("seg-" + actual);
    const caja = el && el.closest(".desliza");     // solo se mueve la lista, nunca la página entera
    if (caja) caja.scrollTo({ top: caja.scrollTop + el.getBoundingClientRect().top - caja.getBoundingClientRect().top - caja.clientHeight * 0.35, behavior: "smooth" });
  }, [actual, suena, parte]);

  const accion = async (que) => {
    setMenu(false);
    try { aviso((await api("/api/celular", { id: g.id, que })).texto || "Listo"); } catch (e) { aviso(e.message); }
  };
  const guardarTitulo = async () => {
    const nuevo = (renombrar || "").trim(); setRenombrar(null); if (!nuevo || nuevo === titulo) return;
    try { setG(await api("/api/editar", { id: g.id, titulo: nuevo })); aviso("Nombre cambiado"); } catch (e) { aviso(e.message); }
  };
  const guardarVoz = async () => {
    const v = voz; setVoz(null); if (!v || !v.nombre.trim()) return;
    try { setG(await api("/api/hablante", { id: g.id, etiqueta: etiquetaDe(v.actual), nombre: v.nombre.trim() })); aviso(`Ahora es ${v.nombre.trim()}`); }
    catch (e) { aviso(e.message); }
  };

  // rehacer las notas, el mapa o el repaso corre en Ónix aunque te salgas de la app o bloquees el cel:
  // aquí solo se pregunta cada 3 segundos cómo va y, al regresar, ya está
  const trabajando = (g && g.trabajando) || [];
  const [verOriginal, setVerOriginal] = useState(false);
  const generando = trabajando.includes("notas");
  const antes = useRef([]);
  useEffect(() => {
    const ya = antes.current.filter((x) => !trabajando.includes(x)), err = (g && g.trabajo_error) || {};
    ya.forEach((x) => {
      const nom = x === "notas" ? "tus notas nuevas" : x === "mapa" ? "el mapa" : x === "pulir" ? "la transcripción pulida" : "el repaso";
      if (err[x]) aviso("No se pudo: " + err[x]); else aviso(`Listo, ya ${x === "notas" ? "están" : "está"} ${nom}`);
    });
    antes.current = trabajando;
    if (!trabajando.length) return;
    const t = setInterval(() => { if (!document.hidden) cargar(); }, 3000);
    return () => clearInterval(t);
  }, [trabajando.join(",")]);
  const pedir = async (cuerpo) => {
    try { setG(await api("/api/rehacer", { id: g.id, ...cuerpo })); }
    catch (e) { aviso("No se pudo: " + e.message); }
  };
  const generar = async (plantilla) => {
    setCambiar(false);
    aviso("Haciendo las notas de nuevo, tarda como un minuto. Puedes salirte, sigue solo");
    await pedir({ plantilla: typeof plantilla === "string" ? plantilla : (d.plantilla || "clase") });
  };
  const usarVersion = async (i) => {
    setCambiar(false);
    try { setG(await api("/api/version", { id: g.id, i })); aviso("Listo, ya es esa versión"); } catch (e) { aviso(e.message); }
  };
  const mandarClip = async (de, a) => {
    aviso("Cortando ese pedazo…");
    try { aviso((await api("/api/celular", { id: g.id, que: "clip", de, a: Math.max(a, de + 20) })).texto || "Listo"); } catch (e) { aviso(e.message); }
  };
  // en la app del iPhone ir a un archivo deja la app sin «atrás»: se abre aparte (con su botón Listo)
  const abrirAparte = (ruta) => { const w = window.open(ruta, "_blank"); if (!w) location.href = ruta; };
  // Calendario: en la app del iPhone el .ics se abría en blanco y sin forma de regresar. Ahora: Google Calendar
  // (se abre aparte, con su X para cerrar) o que Ónix te lo ponga de recordatorio.
  const [cal, setCal] = useState(null);
  const alCalendario = (i) => setCal(((g.datos || {}).fechas || [])[i] || null);
  const aGoogle = (x) => {
    const fmt = (dt) => dt.toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, "");
    let fechas;
    if (x.hora) { const ini = new Date(`${x.fecha}T${x.hora.padStart(5, "0")}:00`); fechas = `${fmt(ini)}/${fmt(new Date(ini.getTime() + 3600e3))}`; }
    else { const a = new Date(`${x.fecha}T12:00`), b = new Date(a); b.setDate(b.getDate() + 1); const dia_ = (z) => z.toISOString().slice(0, 10).replace(/-/g, ""); fechas = `${dia_(a)}/${dia_(b)}`; }
    const url = "https://calendar.google.com/calendar/render?action=TEMPLATE&text=" + encodeURIComponent(x.que || "Pendiente")
      + "&dates=" + fechas + "&details=" + encodeURIComponent(`Se dijo en «${g.titulo || "una grabación"}»${x.cuando ? ": " + x.cuando : ""}`);
    window.open(url, "_blank"); setCal(null);
  };
  const aRecordatorio = async (x) => {
    setCal(null);
    const largo = new Date(`${x.fecha}T12:00`).toLocaleDateString("es-MX", { weekday: "long", day: "numeric", month: "long" });
    try { const r = await api("/app/orden", { texto: `recuérdame el ${largo} ${x.hora ? "a las " + x.hora : "a las 9 de la mañana"}: ${x.que}`, desde: "app" }); aviso(String(r).trim().slice(0, 140) || "Listo"); }
    catch (e) { aviso(e.message); }
  };
  const [mandar, setMandar] = useState(false);
  const [borrar, setBorrar] = useState(false);
  const [otraVez, setOtraVez] = useState(false);   // la hoja de «Volver a transcribir»
  const borrarAudio = async () => {
    setBorrar(false);
    try { if (audio.current) { audio.current.pause(); } setG(await api("/api/borrar_audio", { id: g.id })); aviso("El audio se borró. La transcripción y las notas se quedan"); }
    catch (e) { aviso(e.message); }
  };
  // el mapa y el repaso se hacen cada uno por su lado (una llamada chica que pide solo eso)
  const generarParte = (parte) => pedir({ solo: parte });
  const Generar = ({ que, parte }) => {
    if (trabajando.includes("notas")) return (
      <div className="generar">
        <Cara tam={56} corona={false} modo="piensa" />
        <div>Se están haciendo de nuevo las notas completas con otra plantilla. {parte === "mapa" ? "El mapa" : "El repaso"} sale junto con ellas, no hace falta pedirlo aparte.</div>
      </div>
    );
    const ya = trabajando.includes(parte), nada = !!((g && g.trabajo_error) || {})[parte];
    return (
      <div className="generar">
        <Cara tam={56} corona={false} modo={ya ? "piensa" : ""} />
        <div>{ya ? `Haciendo ${que}… Puedes salirte de la app, sigue solo.` : nada
          ? `No salió ${que}: ${g.trabajo_error[parte]}` : `Esta grabación no tiene ${que}.`}</div>
        {!ya && <button className="btn" onClick={() => generarParte(parte)}>{nada ? "Intentar otra vez" : `Generar ${que}`}</button>}
        {!ya && !nada && <div className="pie" style={{ padding: 0 }}>Solo hace {que}, lo demás de tus notas se queda igual.</div>}
      </div>
    );
  };
  const Marca = ({ s }) => <button className="marca" onClick={() => ir(s)}>{mmss(s)}</button>;
  let cuerpo = null;
  if (g) {
    if (parte === "resumen") cuerpo = (
      <>
        {generando && <div className="rehaciendo"><Cara tam={28} corona={false} modo="piensa" /><span>Haciendo las notas de nuevo…</span></div>}
        {(d.resumen || "").split(/\n\n+/).filter(Boolean).map((x, i) => (
          <ConFuentes key={i} clase="parrafo" fs={(d.resumen_fuentes || [])[i]} ir={ir}>{x} </ConFuentes>))}
        {!d.resumen && <div className="vacio">Esta grabación no tiene resumen.</div>}
        {(d.puntos || []).length > 0 && <><h3>Puntos clave</h3>{d.puntos.map((x, i) => (
          (x.fuentes || []).length
            ? <ConFuentes key={i} clase="renglon col punto" fs={x.fuentes} ir={ir}><b>{x.tema}</b>{x.detalle && <span className="det">{x.detalle}</span>} </ConFuentes>
            : <div className="renglon punto" key={i}>{x.en != null && <Marca s={segundos(x.en)} />}<div><b>{x.tema}</b>{x.detalle && <span className="det">{x.detalle}</span>}</div></div>))}</>}
        {(d.secciones || []).filter((s) => (s.renglones || []).length).map((s, k) => (
          <div key={"s" + k}><h3>{s.titulo}</h3>{s.renglones.map((r, i) => (
            <ConFuentes key={i} clase="renglon col" fs={r.fuentes} ir={ir}>{r.texto} </ConFuentes>))}</div>
        ))}
        {(d.fotos || []).length > 0 && <><h3>Fotos de la clase</h3><div className="fotos">{d.fotos.map((x) => (
          <figure key={x.archivo}>
            <a href={"/api/foto/" + encodeURIComponent(g.id) + "/" + encodeURIComponent(x.archivo)} target="_blank" rel="noreferrer">
              <img loading="lazy" src={"/api/foto/" + encodeURIComponent(g.id) + "/" + encodeURIComponent(x.archivo)} alt={"Foto en el " + mmss(x.en)} /></a>
            <figcaption><Marca s={x.en} /></figcaption>
          </figure>))}</div></>}
        {(d.marcas || []).length > 0 && <><h3>Lo que marcaste</h3>{d.marcas.map((x, i) => (
          <div className="renglon" key={i}><Marca s={x.en} /><div>{x.que}</div></div>))}</>}
        {(d.capitulos || []).length > 0 && <><h3>Capítulos</h3>{d.capitulos.map((x, i) => (
          <div className="renglon" key={i}><Marca s={segundos(x.en)} /><div>{x.titulo}</div></div>))}</>}
        {d.resumen && <button className="plantilla-usada" onClick={() => setCambiar(true)}>
          <span>Plantilla: <b>{d.plantilla_nombre || d.plantilla || "Clase"}</b>{d.plantilla_porque ? ` · ${d.plantilla_porque}` : ""}</span>
          <span className="cambiar">Cambiar</span>
        </button>}
      </>
    );
    if (parte === "transcripcion") {
      const lista = (verOriginal && g.segmentos_whisper) || g.segmentos || [];
      const puliendo = trabajando.includes("pulir");
      cuerpo = lista.length ? <>
        <div className="fila-botones" style={{ display: "flex", gap: 8, marginBottom: 10, flexWrap: "wrap" }}>
          {g.segmentos_whisper && <button className="btn chico" onClick={() => setVerOriginal(!verOriginal)}>
            {verOriginal ? "Ver la corregida" : "Ver como la oyó Whisper"}</button>}
          <button className="btn chico" disabled={puliendo} onClick={async () => {
            aviso("Puliendo la transcripción, tarda un poco. Puedes salirte, sigue solo");
            try { setG(await api("/api/pulir", { id: g.id })); } catch (e) { aviso("No se pudo: " + e.message); }
          }}>{puliendo ? "Puliendo" : "Pulir otra vez"}</button>
        </div>
        {lista.map((s, i) => (
          <div key={i} id={"seg-" + i} className={"seg" + (i === actual && suena ? " ahora" : "")}>
            <Marca s={s.inicio} />
            <div>
              {s.hablante && <button className="quien" onClick={() => setVoz({ actual: s.hablante, nombre: "" })}>{s.hablante}</button>}
              <div>{s.texto}</div>
            </div>
          </div>
        ))}
      </> : <div className="vacio">No hay transcripción.</div>;
    }
    if (parte === "mapa") {
      const m = d.mapa, k = d.conceptos;
      const nom = Object.fromEntries(((k && k.nodos) || []).map((n) => [n.id, n.nombre]));
      cuerpo = (
        <>
          {m && (m.ramas || []).length > 0 && <><h3 style={{ marginTop: 6 }}>Mapa mental</h3>
            <Diagrama tipo="arbol" m={m} titulo={m.tema || "Mapa mental"} /></>}
          {k && (k.relaciones || []).length > 0 && <><h3>Cómo se relacionan</h3>
            <Diagrama tipo="conceptos" k={k} titulo="Cómo se relacionan" />
            <Plegable titulo="En lista">{k.relaciones.map((r, i) => (
              <div className="renglon" key={i}><div><b>{nom[r.de] || r.de}</b> {r.como} <b>{nom[r.a] || r.a}</b></div></div>))}</Plegable></>}
          {!(m && (m.ramas || []).length) && !(k && (k.relaciones || []).length) && <Generar que="el mapa" parte="mapa" />}
        </>
      );
    }
    if (parte === "repaso") cuerpo = (d.preguntas || []).length || (d.tarjetas || []).length ? <Repaso d={d} gid={g.id} titulo={d.titulo_editado || d.titulo || g.titulo} /> : <Generar que="el repaso" parte="repaso" />;
    if (parte === "pendientes") {
      const p = d.pendientes || [], f = d.fechas || [], u = d.dudas || [];
      cuerpo = (
        <>
          {p.length > 0 && <><h3 style={{ marginTop: 6 }}>Pendientes</h3>{p.map((x, i) => (
            <ConFuentes key={i} clase="renglon col" fs={x.fuentes} ir={ir}>{[x.que, x.quien, x.cuando].filter(Boolean).join(" · ")} {x.aviso && <span className="aviso-dia">{x.aviso}</span>}</ConFuentes>))}</>}
          {f.length > 0 && <><h3>Fechas</h3>{f.map((x, i) => (
            <div className="renglon fecha" key={i}>
              <div><b>{x.fecha ? new Date(x.fecha + "T12:00").toLocaleDateString("es-MX", { weekday: "short", day: "numeric", month: "short" }) + (x.hora ? ", " + x.hora : "") : x.cuando}</b> {x.que}
                {x.fecha && x.cuando && <div className="s-chico">Se dijo «{x.cuando}»</div>}
                {x.aviso && <div className="aviso-dia">{x.aviso}</div>}</div>
              {x.fecha ? <button className="mini" onClick={() => alCalendario(i)}><Ico.cal /> Calendario</button> : <span className="s-chico" style={{ whiteSpace: "nowrap" }}>Sin día</span>}
            </div>))}</>}
          {u.length > 0 && <><h3>Quedó en el aire</h3>{u.map((x, i) => <div className="renglon" key={i}><div>{x}</div></div>)}</>}
          {!p.length && !f.length && !u.length && <div className="vacio">No quedaron pendientes en esta grabación.</div>}
        </>
      );
    }
  }

  return (
    <Pantalla titulo={titulo} sinTituloGrande clase={g && g.audio ? "con-player" : ""} fijo={<>
      {g && g.audio && <Reproductor audio={audio} a={aud} duracion={g.duracion} suena={suena} ir={ir} />}

    </>}
      izq={<button className="atras" onClick={atras}><Ico.chevI /><span>Atrás</span></button>}
      der={g && <button className="icono-btn" onClick={() => setMenu(true)} aria-label="Más"><Ico.mas /></button>}
      recargar={cargar}>
      <div className="det-cab" ref={zona}>
        <h1>{titulo}</h1>
        {g && <div className="meta">
          <span>{dia(g.inicio)}, {hora(g.inicio)}</span><span className="mono" style={{ fontSize: 14 }}>{mmss(g.duracion)}</span>
          {g.materia && <span>{g.materia}</span>}{g.origen === "pin" && <span>Pin</span>}{g.origen === "iphone" && <span>iPhone</span>}
        </div>}
        {error && <div className="vacio">No se pudo abrir: {error}</div>}
      </div>
      {g && (
        <>
          <div className="segmentos">
            {PARTES.map(([k, n]) => <button key={k} aria-pressed={parte === k} onClick={() => setParte(k)}>{n}</button>)}
          </div>
          <MandarCtx.Provider value={g.audio ? mandarClip : null}><div className="texto">{cuerpo}</div></MandarCtx.Provider>
        </>
      )}
      {!g && !error && <div style={{ padding: 20 }}><Esqueleto filas={4} /></div>}

      <Hoja abierta={menu} cerrar={() => setMenu(false)}>
        <div className="lista">
          <Fila icono={<Ico.subir />} t="Word o PDF" s="Compartir o guardar en Archivos" onClick={() => { setMenu(false); setMandar(true); }} />
          <Fila icono={<Ico.tele />} t="Mandar un quiz al cel" s="Te llega a Inicio, con las respuestas al final" chev={false} onClick={() => accion("quiz")} />
          <Fila icono={<Ico.micro />} t="Repaso para escuchar" chev={false} onClick={() => accion("repaso")} />
        </div>
        <div className="lista" style={{ marginTop: 18 }}>
          {sueltos.map(([f, t, s2]) => {
            const x = archivos[f];
            return <Fila key={f} t={t} chev={false} s={!x ? "Preparando…" : x.error ? x.error : s2}
              onClick={() => { if (!x || x.error) return; setMenu(false); compartir(x); }} />;
          })}
        </div>
        <div className="lista" style={{ marginTop: 18 }}>
          <Fila t="Cambiar la plantilla" s={d.plantilla_nombre || ""} chev={false} onClick={() => { setMenu(false); setCambiar(true); }} />
          <Fila t="Cambiar el nombre" chev={false} onClick={() => { setMenu(false); setRenombrar(titulo); }} />
        </div>
        {g && g.audio && <div className="lista" style={{ marginTop: 18 }}>
          <Fila t="Volver a transcribir" s="En el idioma en que se habló. Las notas se hacen de nuevo" chev={false} onClick={() => { setMenu(false); setOtraVez(true); }} />
        </div>}
        {g && g.audio && <div className="lista" style={{ marginTop: 18 }}>
          <Fila peligro t="Borrar el audio" s="La transcripción y las notas se quedan" chev={false} onClick={() => { setMenu(false); setBorrar(true); }} />
        </div>}
        <div className="pad" style={{ marginTop: 14 }}><button className="btn borde" onClick={() => setMenu(false)}>Cerrar</button></div>
      </Hoja>

      <Hoja abierta={!!cal} cerrar={() => setCal(null)} titulo={cal ? cal.que : ""}>
        {cal && <div className="pad" style={{ display: "grid", gap: 12, paddingBottom: 8 }}>
          <button className="btn" onClick={() => aRecordatorio(cal)}>Que Ónix me lo recuerde</button>
          <button className="btn borde" onClick={() => aGoogle(cal)}>Agregar a Google Calendar</button>
          <div className="pie" style={{ padding: 0 }}>El recordatorio te suena en el cel (la app y el Pin). Google Calendar se abre aparte: guárdalo y ciérralo con la X.</div>
        </div>}
      </Hoja>
      <Hoja abierta={otraVez} cerrar={() => setOtraVez(false)} titulo="¿Volver a transcribirla?">
        <div className="pad">
          <div className="pie" style={{ padding: "0 0 14px" }}>Ónix oye el audio otra vez y escribe la transcripción y las notas desde cero. Tarda lo mismo que cuando la grabaste y avanza con su barra en Grabaciones. Cuando la nueva queda lista, esta se va a la papelera. Los nombres que les pusiste a las voces y los cambios que hiciste a mano no pasan a la nueva.</div>
          <button className="btn" onClick={async () => {
            setOtraVez(false);
            try { await api("/app/retranscribir", { id: g.id }); aviso("La estoy transcribiendo otra vez, la ves avanzar en Grabaciones"); }
            catch (e) { aviso("No se pudo: " + e.message); }
          }}>Volver a transcribir</button>
        </div>
      </Hoja>
      <Hoja abierta={borrar} cerrar={() => setBorrar(false)} titulo="¿Borrar el audio?">
        <div className="pad">
          <div className="pie" style={{ padding: "0 0 14px" }}>Se borra de tus compus y de la nube y no se puede recuperar. La transcripción, las notas y las fuentes se quedan, pero ya no vas a poder oírla ni mandar pedazos.</div>
          <button className="btn peligro" onClick={borrarAudio}>Borrar el audio</button>
          <button className="btn borde" style={{ marginTop: 10 }} onClick={() => setBorrar(false)}>Cancelar</button>
        </div>
      </Hoja>

      {g && <MandarTg abierta={mandar} cerrar={() => setMandar(false)} g={g} aviso={aviso} otraPlantilla={() => { setMandar(false); setCambiar(true); }} />}

      <ElegirPlantilla abierta={cambiar} cerrar={() => setCambiar(false)} actual={d.plantilla} versiones={g && g.versiones}
        elegir={generar} usarVersion={usarVersion} abrirPlantillas={() => abrir && abrir({ que: "plantillas" })} />

      <Hoja abierta={renombrar != null} cerrar={() => setRenombrar(null)} titulo="Cambiar el nombre">
        <div className="pad">
          <input className="campo" autoFocus value={renombrar || ""} onChange={(e) => setRenombrar(e.target.value)} onKeyDown={(e) => e.key === "Enter" && guardarTitulo()} />
          <button className="btn" style={{ marginTop: 12 }} onClick={guardarTitulo}>Guardar</button>
        </div>
      </Hoja>

      <Hoja abierta={!!voz} cerrar={() => setVoz(null)} titulo={voz ? `¿Quién es ${voz.actual}?` : ""}>
        <div className="pad">
          <input className="campo" autoFocus placeholder="Su nombre" value={(voz && voz.nombre) || ""} onChange={(e) => setVoz({ ...voz, nombre: e.target.value })}
            onKeyDown={(e) => e.key === "Enter" && guardarVoz()} />
          <div className="pie" style={{ padding: "8px 0 0" }}>Ónix guarda su voz y la reconoce sola en tus siguientes grabaciones.</div>
          <button className="btn" style={{ marginTop: 12 }} onClick={guardarVoz}>Guardar</button>
        </div>
      </Hoja>
    </Pantalla>
  );
}

function Repaso({ d, gid, titulo }) {
  const [resp, setResp] = useState({});
  const [vueltas, setVueltas] = useState({});
  const q = d.preguntas || [], tj = d.tarjetas || [];
  if (!q.length && !tj.length) return <div className="vacio">Esta grabación no tiene preguntas de repaso.</div>;
  return (
    <>
      <Mazo gid={gid} d={d} titulo={titulo} />
      {q.length > 0 && <h3>Preguntas</h3>}
      {q.map((p, i) => (
        <div className="pregunta" key={i}>
          <div className="q">{p.pregunta}</div>
          {(p.opciones || []).map((o, j) => {
            const elegida = resp[i];
            const cls = elegida == null ? "" : j === p.correcta ? " bien" : j === elegida ? " mal" : "";
            return <button key={j} className={"opcion" + cls} onClick={() => elegida == null && setResp({ ...resp, [i]: j })}>{o}</button>;
          })}
          {resp[i] != null && p.explicacion && <div className="explica">{p.explicacion}</div>}
        </div>
      ))}
      {tj.length > 0 && <div style={{ marginTop: 22 }}><Plegable titulo={`Ver las ${tj.length} tarjetas en lista`}>{tj.map((x, i) => (
        <button key={i} className="tarjeta" onClick={() => setVueltas({ ...vueltas, [i]: !vueltas[i] })}>
          <div>{x.frente}</div>{vueltas[i] && <div className="r">{x.reverso}</div>}
        </button>))}</Plegable></div>}
    </>
  );
}

// ================================================================ Ónix (platicar)
// Mientras Ónix piensa: solo sus dos ojos (la parte del Pin que se reconoce a cualquier tamaño), justo donde va a
// empezar la respuesta. Si tarda, dice en qué va, sin inventar pasos.
function Pensando({ desde }) {
  const [s, setS] = useState(0);
  useEffect(() => {
    const t0 = desde ? desde * 1000 : Date.now();
    const id = setInterval(() => setS((Date.now() - t0) / 1000), 500);
    return () => clearInterval(id);
  }, [desde]);
  const texto = s < 1.2 ? "" : s < 7 ? "Pensando…" : s < 20 ? "Sigue en eso" : "Va para largo: la respuesta sale aquí en cuanto acabe.";
  return (
    <div className="pensando" role="status" aria-label="Ónix está pensando">
      <Ojos tam={40} modo="piensa" sep={0.5} grosor={0.22} />   {/* los mismos ojos de la marca: del color del texto */}
      {texto && <span className="pensando-t">{texto}</span>}
    </div>
  );
}

// Botones para no tener que escribir: «manda» va directo; «escribe» deja el principio en la caja para completar
// (a quién, cuánto, a qué hora). Se ordenan por lo que esa persona más usa. Siempre frases completas, sin «…»
// (a Alex no le gustan las palabras a medias).
const CHIPS_INICIO = [
  { t: "Mi día", manda: "Dame el resumen del día" },
  { t: "¿Qué tengo pendiente?", manda: "¿Qué tengo pendiente?" },
  { t: "Crear un recordatorio", escribe: "Recuérdame " },
  { t: "Poner una alarma", escribe: "Ponme una alarma a las " },
  { t: "Apuntar un gasto", escribe: "Apunta un gasto de $" },
  { t: "¿Me alcanza?", escribe: "¿Me alcanza para " },
  { t: "Que me conozcas", manda: "Hazme el test para conocerme" },
];
// la compu contestó que Claude Code no le abre: no es una respuesta, es un error que se puede volver a mandar
const SIN_CEREBRO = /^(Claude Code no abre|No pude usar mi cerebro)/;
// Después de una respuesta solo salen botones que vienen al caso de lo que Ónix contestó (comida, recordatorio,
// alarma, gasto, súper, clase). Nada genérico («Explícame más», «Mandárselo a alguien»): a Alex no le gustan.
// Si Ónix te está preguntando algo, tampoco: lo que toca es contestarle.
const CHIPS_TEMA = [
  [/\bkcal\b|calor[ií]as|prote[ií]na/i, [{ t: "¿Cómo voy hoy?", manda: "¿Cómo voy hoy de comida?" }, { t: "Poner mi meta", escribe: "Mi meta al día es de " }]],
  [/recordatori|te recuerdo|te lo recuerdo/i, [{ t: "Cambiar la hora", escribe: "Cámbiale la hora a " }, { t: "¿Qué tengo pendiente?", manda: "¿Qué tengo pendiente?" }]],
  [/alarma/i, [{ t: "Cambiar la hora", escribe: "Cambia la alarma a las " }, { t: "Quítala", manda: "Quita esa alarma" }]],
  [/gasto|presupuesto/i, [{ t: "¿Cuánto llevo este mes?", manda: "¿Cuánto llevo gastado este mes?" }, { t: "Apuntar otro gasto", escribe: "Apunta un gasto de $" }]],
  [/lista del súper|lista de compras/i, [{ t: "Agregar algo más", escribe: "Agrega a la lista del súper " }, { t: "Ver la lista", manda: "¿Qué hay en la lista del súper?" }]],
  [/\bexamen|\bentrega\b/i, [{ t: "Hazme un repaso", manda: "Hazme un repaso de eso" }, { t: "¿Cuándo es la entrega?", manda: "¿Cuándo es la próxima entrega?" }]],
];
const chipsDespues = (x) => {
  const el = typeof x.el === "string" ? x.el.trim() : "";
  if (!el || /\?\s*$/.test(el)) return [];
  return (CHIPS_TEMA.find(([re]) => re.test(el)) || [null, []])[1];
};
const usoChips = () => leer("onix-chips-uso", {});
const porUso = (lista) => { const u = usoChips(); return [...lista].sort((a, b) => (u[b.t] || 0) - (u[a.t] || 0)); };

export function Onix({ abrir, pedido }) {
  // después de una hora sin usarla, la plática empieza de cero (igual que el contexto de Ónix en la PC)
  const HORA = 60 * 60;
  const trabajando = (x) => !!(x && x.orden && !x.orden.fin);
  const vieja = (p) => p.length && !p.some(trabajando) && Date.now() / 1000 - Math.max(...p.map((x) => x.t || 0)) > HORA;
  const [platica, setPlatica] = useState(() => { const p = leer("onix-platica", []).filter((x) => x.el != null); return vieja(p) ? [] : p; });
  useEffect(() => {
    const volver = () => { if (document.visibilityState === "visible") setPlatica((p) => (vieja(p) && !p.some((x) => x.el == null) ? [] : p)); };
    document.addEventListener("visibilitychange", volver); window.addEventListener("focus", volver);
    return () => { document.removeEventListener("visibilitychange", volver); window.removeEventListener("focus", volver); };
  }, []);
  const latChat = useLatidos(0);
  const latAhora = useRef(latChat); latAhora.current = latChat;
  const avisoChat = useAviso();
  const [texto, setTexto] = useState("");
  const [adjuntos, setAdjuntos] = useState([]);      // fotos o archivos esperando a que le des mandar (varios a la vez)
  const adjunto = adjuntos.length ? adjuntos[0] : null;
  // la vista previa de lo que vas a mandar: la foto misma (chiquita), no su nombre
  const vistas = useMemo(() => adjuntos.map((f) => (esFoto(f) ? URL.createObjectURL(f) : "")), [adjuntos]);
  useEffect(() => () => vistas.forEach((u) => u && URL.revokeObjectURL(u)), [vistas]);
  const [viendo, setViendo] = useState("");          // la foto que tocaste en el chat, en grande
  const [piensa, setPiensa] = useState(false);
  const desdeChat = useRef(Date.now() / 1000 - 120);   // los avisos con botones desde que abriste el chat
  const teclado = useTeclado();          // cuánto tapa el teclado (lo mide teclado.js para toda la app)
  const fin = useRef(), archivo = useRef(), caja = useRef(), recien = useRef({ t: "", en: 0 }), fila = useRef(Promise.resolve());
  // la plática se queda en el cel hasta que le das Borrar (solo texto: aunque sean cientos de mensajes son unos KB)
  // las miniaturas solo se guardan en los últimos 30 mensajes (pesan); en los de antes vuelve a salir el nombre
  // modo privado o sin filtros: la plática no se guarda ni en el cel (y al entrar al modo se borra lo guardado)
  // el modo de este chat: el de tus compus o, con «Igual en tus compus» apagado, el suyo (se cambia arriba, en ModoChat)
  const { a: ajustesChat, poner: ponerAjuste } = useAjustes();
  const modoChat = modoDelChat(ajustesChat);
  const privado = !!ajustesChat && modoChat !== "onix";
  useEffect(() => {
    if (privado) { guardar("onix-platica", []); return; }
    guardar("onix-platica", platica.slice(-400).map((x, i, a) => (x.fotos && i < a.length - 30 ? { ...x, fotos: undefined, ver: undefined } : x)));
  }, [platica, privado]);
  // siempre hasta abajo: al abrir, al mandar, cuando contesta y cuando sale el teclado
  const abajo = (suave) => {
    const d = fin.current && fin.current.closest(".desliza"); if (!d) return;
    const ir = () => d.scrollTo({ top: d.scrollHeight, behavior: suave ? "smooth" : "auto" });
    ir(); requestAnimationFrame(ir); setTimeout(ir, 120);
  };
  useEffect(() => { abajo(false); }, []);
  // un mensaje nuevo baja siempre; lo que va diciendo una orden larga (cada segundo) solo si ya estabas abajo
  const cuantos = useRef(0);
  useEffect(() => {
    const d = fin.current && fin.current.closest(".desliza");
    const nuevo = platica.length !== cuantos.current; cuantos.current = platica.length;
    if (nuevo || !d || d.scrollHeight - d.scrollTop - d.clientHeight < 180) abajo(true);
  }, [platica, piensa]);
  useEffect(() => { if (teclado) abajo(false); }, [teclado]);

  // los mensajes van en fila: si escribes mientras contesta, el tuyo sale de una vez y se manda al terminar
  // tu: lo que se ve en tu globo; manda: lo que de verdad se le manda (los atajos mandan instrucciones largas que no tienen
  // por qué salir en el chat). «Volver a mandar» usa la orden, no lo que se ve
  // «fotos»: las miniaturas de lo que mandaste, para que en tu burbuja se vea la foto y no solo «Archivo: image.jpg».
  // «ver»: lo que dice la burbuja cuando hay miniaturas (tu texto, sin el renglón del nombre del archivo).
  // «adj»: es una foto o archivo (después de cerrar la app no se puede «Volver a mandar»: el archivo ya no está)
  const turno = (tu, hacer, manda, fotos, ver, adj) => {
    const t = { tu, el: null, t: Date.now() / 1000, hacer, manda: manda && manda !== tu ? manda : undefined };
    if (fotos && fotos.length) { t.fotos = fotos; t.ver = ver || ""; }
    if (adj) t.adj = true;
    setPlatica((p) => [...p, t]);
    fila.current = fila.current.then(async () => {
      setPiensa(true);
      let el, fallo = false;
      try { el = String(await hacer()).trim() || "Listo."; }
      catch (e) {
        fallo = true;     // casi siempre es el internet (Wi-Fi de hotel, sin señal): se puede volver a mandar
        el = /load failed|failed to fetch|network/i.test(e.message || "") ? "Se cortó el internet antes de que contestara." : "No se pudo hablar con Ónix: " + e.message;
      }
      setPiensa(false);
      refrescarLatidos();                         // quién contestó puede haber cambiado (prendiste la Mac)
      if (SIN_CEREBRO.test(el)) fallo = true;     // la compu no pudo usar Claude Code: «Volver a mandar» y sin chips
      const m = !fallo && el.match(MARCA_ORDEN);
      if (m) {      // va para largo: la burbuja de trabajo sigue cómo va (y la fila deja pasar lo siguiente, como un «sí»)
        const id = m[1], resto = el.replace(MARCA_ORDEN, "").trim();
        setPlatica((p) => (p.some((y) => y !== t && y.orden && y.orden.id === id)
          ? p.map((x) => (x === t ? { ...x, el: resto || "Va." } : x))            // esa orden ya tiene su burbuja
          : p.map((x) => (x === t ? { ...x, el: resto, orden: { id, n: 0, eventos: [], estado: "trabajando", inicio: t.t, en: atiende(latAhora.current).corto } } : x))));
        return;
      }
      setPlatica((p) => p.map((x) => (x === t ? { ...x, el, fallo } : x)));
    });
  };
  const actualizarOrden = (o) => { if (o.estado === "cortada" || o.estado === "perdida") refrescarLatidos(); setOrden(o); };
  const setOrden = (o) => setPlatica((p) => p.map((x) => (x.orden && x.orden.id === o.id
    ? { ...x, orden: o, el: o.fin ? (o.respuesta || x.el || (o.estado === "detenida" ? "Lo paré." : "")) : x.el,
        fallo: x.fallo || (o.fin && SIN_CEREBRO.test(o.respuesta || "")) } : x)));
  const ordenar = (texto) => api("/app/orden", { texto, desde: "app", progreso: true });
  // un atajo de Inicio (resumen del día, clima): llega aquí ya escrito y se manda solo, una vez
  const pedidoVisto = useRef(null);
  useEffect(() => {
    if (!pedido || pedidoVisto.current === pedido.k) return;
    pedidoVisto.current = pedido.k;
    const f = pedido.archivo;                         // de Tu vida › Comida: la foto, con lo que hay que hacer
    const ver = pedido.ver || pedido.texto;
    if (f) miniatura(f).then((m) => {
      if (m) ORIGINALES.set(m, URL.createObjectURL(f));
      turno(ver, () => api(`/app/archivo?nombre=${encodeURIComponent(f.name || "comida.jpg")}&nota=${encodeURIComponent(pedido.texto)}`, f, f.type || "image/jpeg"),
        pedido.texto, m ? [m] : null, ver, true);
    });
    else turno(ver, () => ordenar(pedido.texto), pedido.texto);
  }, [pedido && pedido.k]);
  const limpiarCaja = () => {
    setTexto("");
    const c = caja.current; if (!c) return;
    c.value = ""; c.style.height = "";
    // en iPhone el dictado y el autocorrector a veces vuelven a escribir el texto justo después de mandarlo
    requestAnimationFrame(() => { if (c.value === recien.current.t) { c.value = ""; setTexto(""); } });
  };
  const mandar = () => {
    const tx = texto.trim();
    if (adjuntos.length) {                            // las fotos o archivos, con lo que escribiste como lo que hay que hacer
      const fs = adjuntos; setAdjuntos([]);
      recien.current = { t: texto, en: Date.now() }; limpiarCaja();
      // a tu compu llegan con un nombre que se entiende (no «33794436-C914-….jpeg»); en el chat, «Foto»
      const ahora = new Date();
      const nombres = fs.map((f, i) => nombreParaGuardar(f, fs.length > 1 ? i : 0, ahora));
      const dice = fs.length === 1 ? nombreBonito(fs[0]) : etiquetaAdjuntos(fs);
      const hacer = async () => {
        // se suben uno por uno; lo que escribiste va con el último, y ahí se le dice cuáles son los demás
        for (let i = 0; i < fs.length - 1; i++)
          await api(`/app/archivo?nombre=${encodeURIComponent(nombres[i])}&nota=`, fs[i], fs[i].type || "application/octet-stream");
        const ult = fs[fs.length - 1];
        const nota = tx && fs.length > 1 ? `${tx} (son ${fs.length} archivos que te mandé juntos desde la app y ya están guardados en la misma carpeta: ${nombres.join(", ")})` : tx;
        const r = await api(`/app/archivo?nombre=${encodeURIComponent(nombres[fs.length - 1])}&nota=${encodeURIComponent(nota)}`, ult, ult.type || "application/octet-stream");
        return fs.length > 1 && !tx ? `Ya llegaron los ${fs.length}. ${String(r || "")}` : r;
      };
      Promise.all(fs.map((f) => miniatura(f))).then((ms) => {
        ms.forEach((m, i) => { if (m) ORIGINALES.set(m, URL.createObjectURL(fs[i])); });
        const fotos = ms.filter(Boolean);
        // lo que no es foto (un PDF, un Excel) sale con su nombre (o «Archivo PDF» si el nombre no dice nada)
        const sinFoto = fs.filter((_, i) => !ms[i]).map(nombreBonito);
        const ver = [sinFoto.length === 1 ? sinFoto[0] : sinFoto.length ? `${sinFoto.length} archivos: ${sinFoto.join(", ")}` : "", tx].filter(Boolean).join("\n");
        turno(`${dice}${tx ? "\n" + tx : ""}`, hacer, undefined, fotos, ver, true);
      });
      return;
    }
    if (!tx) return;
    recien.current = { t: texto, en: Date.now() };
    limpiarCaja();
    turno(tx, () => ordenar(tx));
  };
  const usarChip = (c) => {
    const u = usoChips(); u[c.t] = (u[c.t] || 0) + 1; guardar("onix-chips-uso", u);
    if (c.manda) { turno(c.manda, () => ordenar(c.manda)); return; }
    setTexto(c.escribe);
    const k = caja.current;
    if (k) { k.value = c.escribe; k.focus(); k.setSelectionRange(c.escribe.length, c.escribe.length); }
  };
  // una foto o un archivo, después de cerrar la app, ya no se puede volver a mandar (el archivo ya no está)
  const puedeReenviar = (x) => !!x.tu && !!(x.hacer || (!x.adj && !x.tu.startsWith("Te mandé «") && !x.tu.startsWith("Archivo: ")));
  const reintentar = (x) => {
    setPlatica((p) => p.filter((y) => y !== x));
    turno(x.tu, x.hacer || (() => ordenar(x.manda || x.tu)), x.manda, x.fotos, x.ver, x.adj);     // una foto se vuelve a mandar con todo y foto
  };
  const escribir = (e) => {
    const v = e.target.value, r = recien.current;
    if (Date.now() - r.en < 700 && r.t && (v === r.t || v.trim() === r.t.trim())) { e.target.value = ""; setTexto(""); return; }
    setTexto(v); e.target.style.height = "auto"; e.target.style.height = Math.min(120, e.target.scrollHeight) + "px";
  };
  const borrar = () => {
    setPlatica([]);
    api("/app/orden", { texto: "__borrar_platica__" }).catch(() => {});   // que Ónix también empiece de cero
  };
  const [hojaBorrar, setHojaBorrar] = useState(false);
  // cambiaste de modo a media plática: una línea en el chat dice desde dónde ya no se guarda (o desde dónde sí)
  const avisoModo = (m) => setPlatica((p) => (p.length ? [...p, { sis: m === "onix"
    ? "Desde aquí, Ónix normal: la plática se guarda como siempre."
    : `Desde aquí, ${NOMBRE_MODO[m].toLowerCase()}: esta plática no se guarda.`, el: "", t: Date.now() / 1000 }] : p));
  // olvidó los últimos 10 mensajes (5 tuyos y 5 suyos) o toda su memoria: aquí se quita lo mismo
  useEffect(() => {
    const f = (e) => setPlatica((p) => (e.detail === "todo" ? [] : p.slice(0, Math.max(0, p.length - 5))));
    document.addEventListener("onix-olvidar", f);
    return () => document.removeEventListener("onix-olvidar", f);
  }, []);
  // lo que escoges con el +: audios (y videos de una clase) van a Grabaciones; fotos y documentos se los pasas a Ónix
  const AUDIO = /\.(m4a|mp3|wav|aac|ogg|oga|opus|flac|caf|amr|aiff?|wma|mp4|mov|m4v|webm)$/i;
  const elegido = (lista) => {
    const todos = Array.from(lista || []);
    archivo.current.value = "";
    if (!todos.length) return;
    const otros = [];
    for (const f of todos) {
      if (/^(audio|video)\//.test(f.type || "") || (!f.type && AUDIO.test(f.name))) { subir(f); continue; }
      if (f.size > 50 * 1048576) { setPlatica((p) => [...p, { tu: `Archivo: ${f.name}`, el: "Pesa más de 50 MB. Pásalo por Drive o manda la liga.", t: Date.now() / 1000 }]); continue; }
      otros.push(f);
    }
    if (!otros.length) return;
    setAdjuntos((a) => [...a, ...otros].slice(0, 20)); setTimeout(() => caja.current && caja.current.focus(), 50);
  };
  // pegar una captura en la caja (copiada en el iPhone o con Win + Shift + S en la PC): queda lista como si la
  // hubieras escogido con el +, y lo que escribas va con ella
  const pegar = (e) => {
    const fs = Array.from((e.clipboardData && e.clipboardData.files) || []).filter((f) => /^image\//.test(f.type || ""));
    if (!fs.length) return;                             // texto: se pega como siempre
    e.preventDefault();
    const sello = new Date().toTimeString().slice(0, 8).replace(/:/g, ".");
    elegido(fs.map((f, i) => new File([f], `Captura ${sello}${fs.length > 1 ? ` (${i + 1})` : ""}.${(f.type.split("/")[1] || "png").replace("jpeg", "jpg")}`, { type: f.type })));
  };
  const subir = (f) => {
    if (!f) return;
    const nombre = f.name.replace(/\.[^.]+$/, "");
    turno(`Te mandé «${nombre}» (${(f.size / 1048576).toFixed(1)} MB)`,
      async () => { const r = await api("/app/grabacion?nombre=" + encodeURIComponent(nombre), f, f.type || "audio/mp4");
        return typeof r === "string" ? r : "Ya llegó. Va en Grabaciones con su barra de avance; aquí sale cuando esté lista."; });
    archivo.current.value = "";
  };
  // los links salen con su nombre («Google Flights», «Ver vuelos»), nunca el link entero con sus %20
  // (texto_enlaces.js). Solo los de sitios conocidos se pueden tocar y se abren en Safari (enlaces_seguros.js); los
  // demás salen con su sitio y al tocarlos se copia el link, sin abrirlo
  const copiarLink = (u) => {
    try { navigator.clipboard.writeText(u).then(() => avisoChat("Link copiado. No es de un sitio conocido: ábrelo solo si confías en él.")).catch(() => avisoChat(u)); }
    catch (e) { avisoChat(u); }
  };
  const enlaces = (s) => partesEnlaces(s).map((p, i) => (p.tipo === "texto" ? p.texto
    : linkSeguro(p.url) ? <a key={i} className="enlace" href={p.url} target="_blank" rel="noopener noreferrer">{p.etiqueta}</a>
      : <button key={i} type="button" className="sin-link" onClick={() => copiarLink(p.url)}>{p.etiqueta === p.sitio ? p.sitio : `${p.etiqueta} (${p.sitio})`}</button>));

  return (
    <Pantalla titulo="Ónix" sinTituloGrande clase="con-player" izq={abrir && <button className="icono-btn con-texto" onClick={() => abrir({ que: "pc" })}><Ico.pc /><span>{quienAtiende(latChat)}</span></button>} fijo={<>
      <div className="componer">
        {adjunto && <div className={"adjunto" + (adjuntos.length > 1 ? " varias" : "")}>
          <div className="adj-minis">{adjuntos.map((f, i) => (
            <div className="adj-mini" key={i}>
              {vistas[i] ? <img src={vistas[i]} alt="" /> : <span className="adj-ext">{(extension(f) || "archivo").toUpperCase()}</span>}
              {adjuntos.length > 1 && <button className="adj-x" onClick={() => setAdjuntos((a) => a.filter((_, j) => j !== i))}
                aria-label={`Quitar ${esFoto(f) ? "la foto" : "el archivo"} ${i + 1}`}><Ico.x /></button>}
            </div>))}</div>
          <span className="adjunto-n">{etiquetaAdjuntos(adjuntos)}<span className="adjunto-p"> · {pesoTxt(adjuntos.reduce((a, f) => a + f.size, 0))}</span></span>
          <button className="adj-quitar" onClick={() => setAdjuntos([])} aria-label={adjuntos.length > 1 ? "Quitar todos" : "Quitar"}>{adjuntos.length > 1 ? "Quitar todo" : "Quitar"}</button>
        </div>}
        <button className="cuadro linea-b" onClick={() => archivo.current.click()} aria-label="Mandar una foto, archivo o grabación"><Ico.clip /></button>
        <input ref={archivo} type="file" hidden multiple onChange={(e) => elegido(e.target.files)} />
        <textarea ref={caja} rows={1} value={texto} placeholder={adjunto ? "Qué hago con esto (opcional)" : privado ? `${NOMBRE_MODO[modoChat]}: no se guarda nada` : "Escríbele a Ónix"}
          onChange={escribir} onCompositionEnd={escribir} onPaste={pegar} onFocus={() => setTimeout(() => abajo(false), 320)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); mandar(); } }} />
        <button className="cuadro lleno" disabled={!texto.trim() && !adjunto} onPointerDown={(e) => e.preventDefault()} onClick={mandar} aria-label="Mandar"><Ico.subir /></button>
      </div>
    </>}
      der={<><ModoChat a={ajustesChat} poner={ponerAjuste} alCambiar={avisoModo} />
        <button className="icono-btn" style={{ fontSize: 15, width: "auto", padding: "0 8px" }} onClick={() => setHojaBorrar(true)}>Borrar</button></>}>
      <HojaOlvidar abierta={hojaBorrar} cerrar={() => setHojaBorrar(false)} conPlatica={platica.length > 0} borrarPlatica={borrar} />
      {platica.length === 0 ? (
        <div className="bienvenida">
          <Cara tam={72} modo={piensa ? "piensa" : ""} />
          <h2>¿Qué hacemos?</h2>
          <div>{privado ? `${NOMBRE_MODO[modoChat]}: ve tu pantalla y contesta, pero no hace cosas en tu compu, y esta plática no se guarda.`
            : "Toca una opción o escríbele lo que necesites. Para dictar, usa el micrófono del teclado."}</div>
          <div className="chips envolver chips-onix" role="group" aria-label="Sugerencias">
            {porUso(CHIPS_INICIO).map((c) => <button key={c.t} className="chip" onClick={() => usarChip(c)}>{c.t}</button>)}
          </div>
        </div>
      ) : (
        <div className="platica">
          {platica.map((x, i) => x.sis ? <div key={i} className="aviso-modo" role="note">{x.sis}</div> : (
            <div key={i} style={{ display: "contents" }}>
              {fotosQueSeVen(x).length > 0
                ? <div className="yo con-fotos">
                    <div className={"yo-fotos" + (fotosQueSeVen(x).length > 1 ? " varias" : "")}>{fotosQueSeVen(x).map((u, j) => (
                      <button key={j} className="yo-foto" onClick={() => setViendo(ORIGINALES.get(u) || u)} aria-label="Ver la foto grande">
                        <img src={u} alt="La foto que mandaste" /></button>))}</div>
                    {x.ver && <div className="yo-nota">{x.ver}</div>}</div>
                : <div className="yo">{x.fotos && x.fotos.length ? ["Foto", x.ver].filter(Boolean).join("\n") : x.tu}</div>}
              <div className="el">{x.orden ? <div><Trabajo orden={x.orden} actualizar={actualizarOrden} enlaces={enlaces} ahora={atiende(latChat).corto} seguir={puedeReenviar(x) ? () => reintentar(x) : null} />
                {x.el && <div className="tr-respuesta">{enlaces(x.el)}</div>}
                {x.fallo && x.hacer && <button className="mini reintentar" onClick={() => reintentar(x)}>Volver a mandar</button>}</div>
                : x.el == null ? <Pensando desde={x.t} /> : <div>{enlaces(x.el)}
                {x.fallo && x.tu && (x.hacer || (!x.adj && !x.tu.startsWith("Te mandé «") && !x.tu.startsWith("Archivo: "))) && <button className="mini reintentar" onClick={() => reintentar(x)}>Volver a mandar</button>}</div>}</div>
            </div>
          ))}
          {!piensa && platica.length > 0 && !platica[platica.length - 1].sis && platica[platica.length - 1].el != null && !platica[platica.length - 1].fallo && !trabajando(platica[platica.length - 1]) && chipsDespues(platica[platica.length - 1]).length > 0 && (
            <div className="chips envolver chips-onix despues" role="group" aria-label="Qué sigue">
              {chipsDespues(platica[platica.length - 1]).map((c) => <button key={c.t} className="chip" onClick={() => usarChip(c)}>{c.t}</button>)}
            </div>)}
          <EnElChat desde={desdeChat.current} activo={piensa || platica.some(trabajando)}
            ocultar={platica.filter((x) => trabajando(x) && x.orden.permiso).map((x) => String(x.orden.permiso.id))} />
          <div ref={fin} />
        </div>
      )}
      {/* en document.body: dentro de la pantalla la barra de abajo le tapaba Cerrar y Compartir */}
      {viendo && createPortal(<Visor b={{ nombre: "Foto.jpg" }} url={viendo} cerrar={() => setViendo("")} />, document.body)}
    </Pantalla>
  );
}

// ================================================================ Atajo de Siri
// Para cualquiera (Alex o un cliente, sin Tailscale): el atajo le habla a https://<su dirección>/atajo con su llave.
// La llave se ve una sola vez al crearla (se guarda hasheada); «Cambiar la llave» deja sin servir la anterior.
function HojaAtajo({ abierta, cerrar, cliente }) {
  const aviso = useAviso();
  const [e, setE] = useState(null);
  const [llave, setLlave] = useState("");
  const [yendo, setYendo] = useState(false);
  useEffect(() => { if (abierta) { setLlave(""); api("/app/atajo", { accion: "estado" }).then(setE).catch(() => setE({ ok: false })); } }, [abierta]);
  const crear = async () => {
    setYendo(true);
    try { const r = await api("/app/atajo", { accion: "crear" }); setE(r); setLlave(r.llave || ""); }
    catch (x) { aviso(x.message || "No se pudo"); }
    finally { setYendo(false); }
  };
  const copiar = async (t, que) => {
    try { await navigator.clipboard.writeText(t); aviso(`${que} copiada`); }
    catch (x) { aviso("No me dejó copiar: mantén presionado el texto y Copiar"); }
  };
  const url = (e && e.url) || "";
  return (
    <Hoja abierta={abierta} cerrar={cerrar} titulo="Hablarle con el botón">
      <div className="pad">
        <p className="nota">Aprietas el <b>Botón de acción</b> del iPhone (o le dices a Siri <b>«Ónix»</b>), le hablas y te contesta en voz alta, sin abrir la app. Funciona con datos o Wi-Fi, en cualquier lugar.</p>
        {!e ? <p className="nota">Viendo…</p> : <>
          <div className="etiq">1. Tu dirección</div>
          <div className="atajo-dato"><code>{url || "Abre la app desde tu dirección (…onixpin.com) para verla"}</code>
            {url && <button className="btn borde chico" onClick={() => copiar(url, "Dirección")}>Copiar</button>}</div>
          <div className="etiq">2. Tu llave</div>
          {llave ? <>
            <div className="atajo-dato"><code>{llave}</code><button className="btn borde chico" onClick={() => copiar(llave, "Llave")}>Copiar</button></div>
            <p className="nota">Cópiala ahorita: por seguridad no se vuelve a enseñar. Si la pierdes, crea otra.</p>
          </> : <>
            <p className="nota">{e.tiene ? `Ya tienes una llave${e.usado ? ", tu atajo ya la usó" : ""}. Si cambias de iPhone o la perdiste, crea otra (la anterior deja de servir).` : "Todavía no tienes llave."}</p>
            <button className="btn" disabled={yendo} onClick={crear}>{yendo ? "Creando" : e.tiene ? "Crear otra llave" : "Crear mi llave"}</button>
          </>}
          <div className="etiq">3. El atajo</div>
          {ATAJO_TODOS ? <>
            <p className="nota">Al añadirlo te pregunta tu dirección y tu llave: pega las dos de arriba.</p>
            <button className="btn borde" onClick={() => window.open(ATAJO_TODOS, "_blank")}>Añadir el atajo</button>
          </> : <ol className="pasos">
            <li>Abre <b>Atajos</b> y crea uno nuevo que se llame <b>Ónix</b>.</li>
            <li>Agrega <b>Dictar texto</b>.</li>
            <li>Agrega <b>Obtener contenido de URL</b>: pega tu dirección; en Método pon <b>POST</b>; en Encabezados agrega <b>Authorization</b> con tu llave como valor; en Cuerpo de la solicitud pon <b>JSON</b> con el campo <b>texto</b> = Texto dictado.</li>
            <li>Agrega <b>Leer texto</b> (o <b>Mostrar resultado</b>) con el Contenido de la URL.</li>
          </ol>}
          <div className="etiq">4. El botón</div>
          <p className="nota">En el iPhone: <b>Configuración › Botón de acción</b>, desliza hasta <b>Atajo</b> y escoge <b>Ónix</b>. Si tu iPhone no tiene Botón de acción: <b>Configuración › Accesibilidad › Tocar › Toque atrás</b> (dos toques en la espalda del cel) y escoge Ónix.</p>
          {!cliente && <p className="nota">Tu atajo de antes (por Tailscale) sigue funcionando: <a href={ATAJO_ONIX} target="_blank" rel="noreferrer">añadirlo</a>.</p>}
        </>}
      </div>
    </Hoja>
  );
}

// ================================================================ Ajustes
export function Ajustes({ abrir, pedir, buscar }) {
  const salir = async () => { try { await api("/app/salir", {}); } catch (e) { /* igual recargamos */ } location.reload(); };
  const aviso = useAviso();
  const [widget, setWidget] = useState(false);
  const [atajo, setAtajo] = useState(false);
  const [codigo, setCodigo] = useState(null);
  const [verCodigo, setVerCodigo] = useState(false);
  // el código se pide al abrir la hoja: así el botón copia al instante (iOS solo deja copiar justo después del toque)
  const abrirWidget = () => { setWidget(true); if (!codigo) api("/api/widget/script").then(setCodigo).catch(() => setCodigo("")); };
  // desde la lupa: «Widget del iPhone» y «Hablarle con el botón» abren su hoja aquí
  useIr((x) => { if (x.accion !== "hoja") return false; if (x.hoja === "widget") abrirWidget(); else setAtajo(true); return true; });
  const { a: aj } = useAjustes();
  const cliente = !!(aj && aj.cliente);               // los Atajos de iCloud apuntan a la nube de Alex: a un cliente no le sirven
  const copiar = async () => {
    if (!codigo) return aviso("Todavía no llega el código, intenta en un segundo");
    // La app abre por http (Tailscale) y ahí iOS no da el portapapeles moderno. Truco: seleccionamos un textito
    // visible, pedimos "copiar" y en ese momento cambiamos lo que se copia por el código completo.
    const nodo = document.createElement("div");
    nodo.textContent = "Ónix";
    nodo.style.cssText = "position:fixed;top:0;left:0;z-index:99;font-size:16px;color:transparent;background:transparent;-webkit-user-select:text;user-select:text;white-space:pre;pointer-events:none";
    document.body.appendChild(nodo);
    const sel = window.getSelection(); const r = document.createRange();
    r.selectNodeContents(nodo); sel.removeAllRanges(); sel.addRange(r);
    let puesto = false;
    const alCopiar = (e) => { e.clipboardData.setData("text/plain", codigo); e.preventDefault(); puesto = true; };
    document.addEventListener("copy", alCopiar);
    let ok = false;
    try { ok = document.execCommand("copy") && puesto; } catch (e) { ok = false; }
    document.removeEventListener("copy", alCopiar); nodo.remove(); sel.removeAllRanges();
    if (!ok && navigator.clipboard) { try { await navigator.clipboard.writeText(codigo); ok = true; } catch (e) { ok = false; } }
    if (!ok) setVerCodigo(true);
    aviso(ok ? "Copiado. Ahora pégalo en Scriptable" : "No me dejó copiar. Mantén presionado el código, Seleccionar todo y Copiar");
  };
  return (
    <>
      <AjustesInicio abrir={abrir} buscar={buscar} deTi={<>
        <Fila icono={<Ico.perfil />} t="Tu vida" s="Lo que Ónix sabe de ti: fechas, proyectos, gym, comida y dinero" onClick={() => abrir({ que: "vida" })} />
        <Fila icono={<Ico.rutinas />} t="Tareas automáticas" s="Cosas que Ónix hace solo a una hora: revisar entregas, cuánto gastaste, la renta" onClick={() => abrir({ que: "tareas" })} />
      </>} extras={<>
        <Fila icono={<Ico.widget />} t="Widget del iPhone" s={cliente ? "Tu día y la última grabación en tu pantalla de inicio" : "El Pin, tu plan de Claude y la última grabación en tu pantalla de inicio"} onClick={abrirWidget} />
        <Fila icono={<Ico.clip />} t="Hablarle con el botón" s="Aprieta el Botón de acción del iPhone (o dile a Siri «Ónix») y háblale sin abrir la app" onClick={() => setAtajo(true)} />
        {!cliente && <Fila icono={<Ico.grab />} t="Añadir el Atajo de clases" s="Comparte un audio (Notas de voz, WhatsApp, Archivos) y le llega a Grabaciones" onClick={() => window.open(ATAJO_CLASES, "_blank")} />}
        {/* el mismo nombre que en Inicio (antes «Análisis completo» aquí y «Actividad y uso» allá, para la misma pantalla) */}
        <Fila icono={<Ico.grafica />} t="Actividad y uso" s="Lo que le has pedido, por dónde y qué tan rápido contesta" onClick={() => abrir({ que: "panel" })} />
        <Fila icono={<Ico.salir />} t="Cerrar sesión" peligro chev={false} onClick={salir} />
      </>} />
      <HojaAtajo abierta={atajo} cerrar={() => setAtajo(false)} cliente={cliente} />
      <Hoja abierta={widget} cerrar={() => setWidget(false)} titulo="Widget del iPhone">
        <ol className="pasos">
          <li>Instala <b>Scriptable</b> desde el App Store (es gratis).</li>
          <li>Toca <b>Copiar el código</b> aquí abajo.</li>
          <li>En Scriptable toca <b>+</b>, pega todo y ponle de nombre <b>Ónix</b>.</li>
          <li>En tu pantalla de inicio mantén presionado, toca <b>Editar › Agregar widget › Scriptable</b>, elige chico o mediano y en <b>Script</b> escoge Ónix.</li>
        </ol>
        <p className="nota">{cliente ? "Tocar el widget abre esta app." : <>Tocar el widget abre tu Atajo Ónix para hablarle (si no lo tienes, <a href={ATAJO_ONIX} target="_blank" rel="noreferrer">añádelo aquí</a>).</>} Se actualiza solo cada 10 minutos más o menos y solo funciona con Tailscale prendido.</p>
        {verCodigo && codigo && <div className="pad"><textarea className="codigo" defaultValue={codigo} spellCheck={false}
          ref={(el) => { if (el && !el.dataset.listo) { el.dataset.listo = "1"; el.addEventListener("pointerdown", (e) => e.stopPropagation()); } }} /></div>}
        <div className="pad"><button className="btn ancho" onClick={copiar} disabled={codigo === ""}>{codigo === "" ? "No se pudo traer el código" : "Copiar el código"}</button></div>
      </Hoja>
    </>
  );
}

// El análisis completo: la página del panel, como siempre. El marco se come los toques, así que una franja
// invisible en la orilla izquierda deja hacer el gesto de regresar.
export function Panel({ atras }) {
  return (
    <div className="pantalla panel-pant">
      <div className="panel-barra"><button className="atras" onClick={atras}><Ico.chevI /><span>Atrás</span></button><span className="t">Análisis</span></div>
      <iframe className="panel" src="/panel?en_app=1" title="Análisis" />
      <div className="orilla-regreso" aria-hidden="true" />
    </div>
  );
}

// ================================================================ Pin
export function Pin({ tick, abrir, buscar }) {
  const aviso = useAviso();
  const [d0, setD] = useState(null);
  const latRapidos = useLatidos(tick);
  const d = conLatidos(d0, latRapidos);
  const [buscando, setBuscando] = useState(false);
  const [todo, setTodo] = useState(false);
  const [fw, setFw] = useState(null);                 // ¿hay firmware nuevo en tu PC? {hay, nueva, fecha, error}
  const [actualizando, setActualizando] = useState(false);
  const [poniendo, setPoniendo] = useState(false);
  const cargar = async () => {
    const x = await api("/api/datos?dias=7").catch(() => null); if (x) setD(x);
    setFw(await api("/app/pin/actualizar", { ver: true }).catch(() => null));
  };
  useEffect(() => { cargar(); }, [tick]);
  const { cerca, rssi, visto, nombre, bat, carga } = dondePin(d);
  // Conectar a otro Wi-Fi: si el Pin está conectado, se le dice que prenda su red desde aquí (sin botones raros)
  const otraRed = async () => {
    if (!cerca) { abrir({ que: "conectar_pin" }); return; }
    setPoniendo(true);
    try {
      const r = await api("/app/pin/conectar_wifi", {});
      if (r && r.ok) abrir({ que: "conectar_pin", puesto: true });
      else { aviso((r && r.error) || "No se pudo poner a conectar"); abrir({ que: "conectar_pin" }); }
    } catch (e) { aviso(e.message); }
    setPoniendo(false);
  };
  const actualizar = async () => {
    setActualizando(true);
    try {
      const r = await api("/app/pin/actualizar", {});
      aviso((r && (r.mensaje || r.error)) || "Listo");
    } catch (e) { aviso(e.message); }
    setActualizando(false);
  };
  const fwTxt = !fw ? "Revisando…" : fw.error ? fw.error : !fw.hay ? (fw.mensaje || "No hay firmware en tu PC")
    : fw.nueva ? `Hay versión nueva: ${dia(fw.fecha).toLowerCase()}, ${hora(fw.fecha)}` : "Ya tiene la última versión";
  const ev = d ? (d.eventos || []).filter((e) => e.origen === "pin" && e.texto).reverse() : [];
  const encontrar = async () => {
    setBuscando(true);
    try { aviso(String(await api("/app/encontrar", {})).trim()); } catch (e) { aviso(e.message); }
    setBuscando(false);
  };
  let estado;
  if (!d) estado = "…";
  else if (cerca) estado = <><b>Conectado</b> a {nombre}{senalTxt(rssi) ? ` · señal ${senalTxt(rssi)}` : ""}{bat != null ? (carga ? ` · cargando, ${bat}%` : ` · batería ${bat}%${bat <= 20 ? ", cárgalo pronto" : ""}`) : ""}</>;
  else estado = <><b>Desconectado</b>{visto ? ` · visto por última vez ${dia(visto).toLowerCase()} a las ${hora(visto)}` : ""}</>;

  return (
    <Pantalla titulo="Ónix Pin" recargar={cargar}>
      {buscar && <PildoraBuscar buscar={buscar} />}
      <div className="pin-hero">
        <Cara real tam={150} muescas valor={cerca ? senal(rssi) : 0} modo={buscando ? "piensa" : ""} />
        <div className="estado">{estado}</div>
        <button className="btn" disabled={!cerca || buscando} onClick={encontrar}>{buscando ? "Buscando" : "Encontrar mi Pin"}</button>
        {d && !cerca && <div className="pie" style={{ padding: 0 }}>Revisa que esté prendido y con Wi-Fi. ¿Es nuevo o cambiaste de Wi-Fi? <button className="link-btn" onClick={() => abrir({ que: "conectar_pin" })}>Conéctalo</button></div>}
      </div>

      <div className="grupo">
        <div className="lista">
          <Fila icono={<Ico.walkie />} t="Walkie" s="Notas de voz de Pin a Pin"
            onClick={() => abrir({ que: "walkie" })} />
          <Fila icono={<Ico.caratulas />} t="Carátulas" s="Cuáles trae el Pin y en qué orden"
            onClick={() => abrir({ que: "caratulas" })} />
          <Fila icono={<Ico.wifi />} t={poniendo ? "Poniéndolo a conectar" : "Conectar a otro Wi-Fi"}
            s={cerca ? "Tu Pin prende su red y aquí sale qué hacer" : "O conectar un Pin nuevo"}
            onClick={poniendo ? undefined : otraRed} />
          <Fila icono={<Ico.descarga />} t={actualizando ? "Mandándole la versión nueva" : "Actualizar el Pin"} s={fwTxt}
            onClick={actualizando || !cerca || !fw || !fw.hay ? undefined : actualizar} chev={!!(cerca && fw && fw.hay)} />
        </div>
      </div>

      <div className="grupo">
        <div className="cab"><span>Lo que le pediste al Pin</span>
          {ev.length > 3 ? <button className="cab-ver" onClick={() => setTodo(!todo)}>{todo ? "Ver menos" : `Ver todas (${ev.length})`}</button>
            : <span className="mono">{ev.length ? ev.length : ""}</span>}</div>
        {!d0 ? <Esqueleto filas={2} /> : ev.length ? (
          <div className="lista">{(todo ? ev : ev.slice(0, 3)).map((e) => (
            <Fila key={e.id} chev={false} multi t={e.texto} s={`${dia(e.t)}, ${hora(e.t)}${e.respuesta ? " — " + e.respuesta : ""}`} />
          ))}</div>
        ) : <div className="lista"><Fila chev={false} t="Nada esta semana" s="Lo que le digas al Pin aparece aquí" /></div>}
      </div>

      <Plegable titulo="Cómo usarlo">
        <div className="lista">
          <Fila icono={<Ico.micro />} chev={false} multi t="Hablarle" s="Di «Ónix» o aprieta la perilla y habla. Te contesta en su pantalla." />
          <Fila icono={<Ico.grab />} chev={false} multi t="Grabar una clase" s="Pídele «graba esto». Al terminar, el resumen aparece en Grabaciones." />
        </div>
      </Plegable>
    </Pantalla>
  );
}

// ================================================================ Carátulas del Pin

function FilaCaratula({ c, cambiar }) {
  const controles = useDragControls();
  return (
    <Reorder.Item value={c} dragListener={false} dragControls={controles} className="fila caratula"
      onDragStart={() => document.body.classList.add("arrastrando")} onDragEnd={() => document.body.classList.remove("arrastrando")}
      whileDrag={{ scale: 1.03, boxShadow: "0 10px 28px rgba(0,0,0,.28)", backgroundColor: "var(--hoja)", zIndex: 2 }}
      transition={{ type: "spring", damping: 30, stiffness: 420 }} as="div">
      <span className="cuerpo">
        <div className="t">{c.nombre}</div>
        <div className="s multi">{c.desc}</div>
      </span>
      <Interruptor on={c.on} etiqueta={c.nombre} cambiar={(v) => cambiar({ ...c, on: v })} />
      <span className="agarre-fila" onPointerDown={(e) => { e.preventDefault(); document.body.classList.add("arrastrando"); try { window.getSelection().removeAllRanges(); } catch (x) { /* nada */ } controles.start(e); }}
        onContextMenu={(e) => e.preventDefault()}
        onTouchStart={(e) => e.stopPropagation()} onTouchMove={(e) => e.stopPropagation()} aria-label={"Mover " + c.nombre}><Ico.agarrar /></span>
    </Reorder.Item>
  );
}

// los ojos de cada forma, como los dibuja el Pin (main.cpp, un_ojo)
function OjosForma({ forma, color, cx, cy, r, sep }) {
  return [-1, 1].map((k) => {
    const x = cx + k * sep;
    if (forma === 1) return <rect key={k} x={x - r * 0.72} y={cy - r * 1.45} width={r * 1.44} height={r * 2.9} rx={r * 0.72} fill={color} />;
    if (forma === 3) return <rect key={k} x={x - r} y={cy - r} width={2 * r} height={2 * r} rx={Math.max(1.5, r / 3)} fill={color} />;
    if (forma === 4) return <g key={k}><circle cx={x} cy={cy} r={r * 1.25} fill={color} /><circle cx={x} cy={cy} r={r * 0.55} fill="#000" /><circle cx={x + r / 4} cy={cy - r / 3} r={Math.max(1, r / 6)} fill="#F3F3F6" /></g>;
    if (forma === 2) return <g key={k}><circle cx={x} cy={cy} r={r} fill={color} /><circle cx={x + r / 3} cy={cy - r / 3} r={Math.max(1, r / 4)} fill="#F3F3F6" /><circle cx={x - r / 3} cy={cy + r / 3} r={Math.max(0.6, r / 9)} fill="#F3F3F6" /></g>;
    return <circle key={k} cx={x} cy={cy} r={r} fill={color} />;
  });
}
// la vista previa de tu carátula: el Pin en la mano, dibujado con las mismas medidas que usa su pantalla (main.cpp,
// pantalla de 240: la hora en 0.29, ojos en 124, abajo en 0.745, el aro de 101 a 108) y con lo que enseña ahorita
const TINTA_PIN = "#ECEBEF", TENUE_PIN = "#9A95A3";
function oscuro(hex, k = 0.36) {
  const n = parseInt(hex.slice(1), 16);
  return `rgb(${Math.round(((n >> 16) & 255) * k)},${Math.round(((n >> 8) & 255) * k)},${Math.round((n & 255) * k)})`;
}
// los dibujitos del clima, iguales a los del Pin (caja de 20x16), con sus colores
function IconoClima({ i, x, y }) {
  const c = i === "sol" ? "#FFC24A" : i === "luna" ? "#EEEAD6" : i === "gota" ? "#62C2FF" : "#D6D8E2";
  const nube = (ox, oy) => <g fill={c}><circle cx={ox + 6} cy={oy + 10} r="4.9" /><circle cx={ox + 11} cy={oy + 7.2} r="6.3" />
    <circle cx={ox + 15.6} cy={oy + 10.4} r="4.4" /><rect x={ox + 1.1} y={oy + 8.5} width="19" height="6.6" rx="3.3" /></g>;
  if (i === "sol") return <g fill={c} stroke={c} strokeLinecap="round" strokeWidth="1.9"><circle cx={x + 10} cy={y + 8} r="4.7" stroke="none" />
    {[0, 1, 2, 3, 4, 5, 6, 7].map((k) => { const a = (k * Math.PI) / 4; return <line key={k} x1={x + 10 + 6.6 * Math.cos(a)} y1={y + 8 + 6.6 * Math.sin(a)} x2={x + 10 + 8.4 * Math.cos(a)} y2={y + 8 + 8.4 * Math.sin(a)} />; })}</g>;
  if (i === "luna") return <g><circle cx={x + 10} cy={y + 8} r="7.1" fill={c} /><circle cx={x + 13.6} cy={y + 5.4} r="6.1" fill="#000" /></g>;
  if (i === "nube") return nube(x, y);
  if (i === "lluvia") return <g>{nube(x, y - 3)}<g stroke="#62C2FF" strokeWidth="1.9" strokeLinecap="round">
    {[0, 1, 2].map((k) => <line key={k} x1={x + 6.5 + k * 4.5} y1={y + 13.6} x2={x + 6.5 + k * 4.5 - 1.35} y2={y + 16.6} />)}</g></g>;
  return <path d={`M${x + 10} ${y + 1} C ${x + 13} ${y + 6}, ${x + 15} ${y + 8}, ${x + 15} ${y + 11} A 5 5 0 0 1 ${x + 5} ${y + 11} C ${x + 5} ${y + 8}, ${x + 7} ${y + 6}, ${x + 10} ${y + 1} Z`} fill={c} />;
}
function VistaCara({ cara, op, vista }) {
  const color = (op.colores[cara.color] || op.colores[0])[1];
  const [ahora, setAhora] = useState(() => new Date());
  useEffect(() => { const t = setInterval(() => setAhora(new Date()), 10000); return () => clearInterval(t); }, []);
  const hora = `${ahora.getHours() % 12 || 12}:${String(ahora.getMinutes()).padStart(2, "0")}`;   // como el Pin: «5:41»
  const v = vista || {};
  const textos = v.textos || {};
  const clima = v.clima || null;
  const frac = cara.aro === "claude" ? (v.claude != null ? v.claude : 0) : cara.aro === "dia" ? (ahora.getHours() * 60 + ahora.getMinutes()) / 1440 : 0;
  const RM = 104.5, L = 2 * Math.PI * RM;
  const texto = (k) => (k === "hora" ? hora : textos[k] || "");
  // arriba: la hora en gris (los números del Pin) o el texto en gris; abajo: el texto en blanco o el clima con su dibujito
  const arriba = cara.arriba === "nada" ? null : <text x="120" y="69.6" textAnchor="middle" fill={cara.arriba === "hora" ? TINTA_PIN : TENUE_PIN}
    className={cara.arriba === "hora" ? "cv-hora" : "cv-txt"}>{texto(cara.arriba)}</text>;
  let abajo = null;
  if (cara.abajo === "clima") {
    if (clima && clima.t != null) {
      const g = `${clima.t}°`, w = g.length * 8.6, x0 = 120 - (20 + 6 + w) / 2;
      abajo = <g><IconoClima i={clima.i || "sol"} x={x0} y={178.8 - 13} /><text x={x0 + 26} y="178.8" fill={TINTA_PIN} className="cv-txt b">{g}</text></g>;
    }
  } else if (cara.abajo !== "nada") {
    abajo = <text x="120" y="178.8" textAnchor="middle" fill={TINTA_PIN} className={cara.abajo === "hora" ? "cv-num" : "cv-txt"}>{texto(cara.abajo)}</text>;
  }
  return (
    <div className="cara-vista" aria-hidden="true">
      <svg viewBox="-18 -18 276 276" width="236" height="236">
        <defs>
          <linearGradient id="cvBisel" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#4A4A50" /><stop offset=".45" stopColor="#1C1C20" /><stop offset="1" stopColor="#2E2E33" />
          </linearGradient>
          <linearGradient id="cvBrillo" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#fff" stopOpacity=".10" /><stop offset=".55" stopColor="#fff" stopOpacity="0" />
          </linearGradient>
          <clipPath id="cvPantalla"><circle cx="120" cy="120" r="120" /></clipPath>
        </defs>
        <circle cx="120" cy="120" r="137" fill="url(#cvBisel)" />
        <circle cx="120" cy="120" r="136.5" fill="none" stroke="#fff" strokeOpacity=".14" />
        <circle cx="120" cy="120" r="124" fill="#050506" />
        <g clipPath="url(#cvPantalla)">
          <circle cx="120" cy="120" r="120" fill="#000" />
          {cara.aro !== "nada" && <>
            <circle cx="120" cy="120" r={RM} fill="none" stroke={oscuro(color)} strokeWidth="7" />
            {frac > 0 && <circle cx="120" cy="120" r={RM} fill="none" stroke={frac >= 0.9 && cara.aro === "claude" ? "#FF6868" : color} strokeWidth="7"
              strokeDasharray={`${L * Math.min(1, frac)} ${L}`} transform="rotate(-90 120 120)" />}
          </>}
          {arriba}
          <g className="cv-ojos"><OjosForma forma={cara.ojos} color={color} cx={120} cy={124} r={18} sep={35} /></g>
          {abajo}
        </g>
        <path d="M 22 66 A 112 112 0 0 1 218 66" fill="none" stroke="url(#cvBrillo)" strokeWidth="34" opacity=".6" />
      </svg>
    </div>
  );
}
const NOMBRE_ARO = { nada: "Sin aro", claude: "Uso de Claude", dia: "Cuánto va del día" };
const LARGO = { hora: "La hora", fecha: "La fecha", siguiente: "Lo que sigue", clima: "El clima", claude: "Uso de Claude", nada: "Nada" };
function FilaLugar({ t, valor, opciones, nombres, cambiar }) {
  return (
    <div className="fila"><span className="cuerpo"><div className="t">{t}</div></span>
      <select className="sel-in" value={valor} onChange={(e) => cambiar(e.target.value)} aria-label={t}>
        {opciones.map(([k, n]) => <option key={k} value={k}>{nombres[k] || n}</option>)}
      </select>
    </div>
  );
}

export function Caratulas({ atras }) {
  const aviso = useAviso();
  const [d, setD] = useState(null);
  const [error, setError] = useState("");
  const [lista, setLista] = useState([]);
  const [monedas, setMonedas] = useState([]);
  const [acciones, setAcciones] = useState("");
  const [esfera, setEsfera] = useState({ esfera_hora: false, esfera_clima: true });
  const [cara, setCara] = useState(null);                 // tu carátula de los ojos
  const [estado, setEstado] = useState("");
  const tGuardar = useRef(null);
  const cargar = async () => {
    try {
      const x = await api("/app/caratulas");
      if (x.error) throw new Error(x.error);
      setD(x); setLista(x.tarjetas || []); setMonedas(x.monedas || []); setAcciones(x.acciones || "");
      setEsfera({ esfera_hora: !!x.esfera_hora, esfera_clima: !!x.esfera_clima }); setCara(x.cara || null); setError("");
    } catch (e) { setError(e.message || "No se pudieron leer las carátulas"); }
  };
  useEffect(() => { cargar(); }, []);
  // la vista previa al día: lo que enseña tu Pin cambia (la hora, lo que sigue, el clima, el uso de Claude)
  useEffect(() => {
    const t = setInterval(async () => {
      try { const x = await api("/app/caratulas"); if (x && !x.error && x.vista) setD((p) => (p ? { ...p, vista: x.vista } : p)); } catch (e) { /* nada */ }
    }, 30000);
    return () => clearInterval(t);
  }, []);
  // cada cambio se guarda solo, medio segundo después (así no se manda uno por cada movimiento)
  const guardar = (l = lista, m = monedas, a = acciones, es = esfera, ca = cara) => {
    setEstado("Guardando…");
    clearTimeout(tGuardar.current);
    tGuardar.current = setTimeout(async () => {
      try {
        const r = await api("/app/caratulas", { orden: l.map((x) => x.id), on: l.filter((x) => x.on).map((x) => x.id),
          monedas: m, acciones: a, ...es, ...(ca ? { cara: ca } : {}) });
        if (r.error) throw new Error(r.error);
        setEstado(r.aviso ? "" : "Guardado. El Pin lo toma en unos segundos.");
        if (r.aviso) aviso(r.aviso);
      } catch (e) { setEstado(""); aviso(e.message || "No se pudo guardar"); }
    }, 600);
  };
  const cambiarUna = (c) => { const l = lista.map((x) => (x.id === c.id ? c : x)); setLista(l); guardar(l); };
  const reordenar = (l) => { setLista(l); guardar(l); };
  const tiene = (id) => lista.some((x) => x.id === id && x.on);
  const ponerCara = (cambio) => {
    const ca = { ...cara, ...cambio };
    const es = { esfera_hora: ca.arriba === "hora", esfera_clima: ca.abajo === "clima" };   // (las versiones viejas)
    setCara(ca); setEsfera(es); guardar(lista, monedas, acciones, es, ca);
  };
  const op = (d && d.cara_opciones) || null;
  const color = cara && op ? (op.colores[cara.color] || op.colores[0])[1] : "#B8A1FF";
  const puestas = lista.filter((x) => x.on).length;

  return (
    <Pantalla titulo="Carátulas" sub={d ? `${puestas} de ${lista.length} puestas` : ""} recargar={cargar}
      izq={<button className="atras" onClick={atras}><Ico.chevI /><span>Pin</span></button>}>
      {error ? (
        <div className="lista"><Fila chev={false} multi t="No se pudieron leer las carátulas" s={error} onClick={cargar} /></div>
      ) : !d ? <Esqueleto filas={6} /> : (
        <>
          {cara && op && (
            <div className="grupo">
              <div className="cab"><span>Tu carátula</span></div>
              <VistaCara cara={cara} op={op} vista={d.vista} />
              <div className="lista">
                <FilaLugar t="Arriba" valor={cara.arriba} opciones={op.arriba} nombres={LARGO} cambiar={(v) => ponerCara({ arriba: v })} />
                <FilaLugar t="Abajo" valor={cara.abajo} opciones={op.abajo} nombres={LARGO} cambiar={(v) => ponerCara({ abajo: v })} />
                <FilaLugar t="Aro" valor={cara.aro} opciones={op.aro} nombres={NOMBRE_ARO} cambiar={(v) => ponerCara({ aro: v })} />
              </div>
              <div className="cab cara-cab"><span>Ojos</span></div>
              <div className="lista cara-op">
                <div className="cara-ojos">{op.ojos.map((n, i) => (
                  <button key={n} className="cara-ojo" aria-pressed={cara.ojos === i} onClick={() => ponerCara({ ojos: i })} aria-label={n} style={{ "--c": color }}>
                    <svg className="cara-mini" viewBox="0 0 52 52" width="52" height="52"><circle cx="26" cy="26" r="26" fill="#000" /><OjosForma forma={i} color={color} cx={26} cy={26} r={6} sep={10} /></svg>
                    <span className="n">{n}</span></button>))}</div>
                <div className="cara-colores">{op.colores.map(([n, c], i) => (
                  <button key={n} className="cara-color" aria-pressed={cara.color === i} onClick={() => ponerCara({ color: i })} aria-label={n} style={{ "--c": c }} />))}</div>
              </div>
              <div className="pie">Lo que enseña tu Pin cuando no está pasando nada. El aro va por la orilla; si corre un timer, el aro es el suyo.{estado ? " " + estado : ""}</div>
            </div>
          )}

          <div className="grupo">
            <div className="cab"><span>En el Pin</span></div>
            <Reorder.Group axis="y" values={lista} onReorder={reordenar} as="div" className="lista">
              {lista.map((c) => <FilaCaratula key={c.id} c={c} cambiar={cambiarUna} />)}
            </Reorder.Group>
            <div className="pie">Para cambiar el orden, mantén las tres rayitas de la derecha y arrastra: la perilla las pasa así. Timer, Grabación y Música solo salen mientras pasan.{estado ? " " + estado : ""}</div>
          </div>

          {tiene("monedas") && d.monedas_todas && d.monedas_todas.length > 0 && (
            <div className="grupo">
              <div className="cab"><span>Monedas</span></div>
              <div className="chips envolver">
                {d.monedas_todas.map(([cod, nombre]) => {
                  const on = monedas.includes(cod);
                  return <button key={cod} className="chip" aria-pressed={on} onClick={() => {
                    const m = on ? monedas.filter((x) => x !== cod) : [...monedas, cod]; setMonedas(m); guardar(lista, m);
                  }}>{nombre}</button>;
                })}
              </div>
              <div className="pie">Cuántos pesos vale cada una. Se actualiza cada media hora.</div>
            </div>
          )}

          {tiene("acciones") && (
            <div className="grupo">
              <div className="cab"><span>Acciones</span></div>
              <div className="pad-h"><input className="campo" value={acciones} placeholder="AAPL, NVDA, WALMEX.MX" autoCapitalize="characters"
                onChange={(e) => { setAcciones(e.target.value); guardar(lista, monedas, e.target.value); }} /></div>
              <div className="pie">Los símbolos separados por comas, como salen en Yahoo Finanzas.</div>
            </div>
          )}

        </>
      )}
    </Pantalla>
  );
}

// Notas de voz en Mensajes: la grabadora (mantener para grabar, deslizar para cancelar, candado para manos libres) y
// el reproductor (onda que se arrastra, velocidad, punto de no escuchada). La conversión a WAV y el cifrado son los
// de grupos/voz.js, tal cual; aquí solo está el micrófono (con pausa y la onda en vivo) y lo que se ve.
import { useEffect, useRef, useState } from "react";
import { Ico } from "../ui.jsx";
import { Onda, bip } from "../walkie.jsx";
import { aWav16k, puedeGrabar } from "../grupos/voz.js";
import { leer, guardar } from "../base.js";
import { gestoGrabar, segs, siguienteVelocidad, MAX_NOTA_S, CANCELA_PX, CANDADO_PX } from "./logica.js";
import { IcoCandado, IcoBasura, IcoPausa } from "./piezas.jsx";

// ------------------------------------------------------------ el micrófono
// Igual que grabar() de grupos/voz.js (los mismos formatos), más pausa y un analizador para la onda en vivo.
async function abrirMicro() {
  const flujo = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 } });
  const tipo = ["audio/mp4", "audio/webm;codecs=opus", "audio/webm"].find((t) => MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(t)) || "";
  const r = new MediaRecorder(flujo, tipo ? { mimeType: tipo } : undefined), partes = [];
  r.ondataavailable = (e) => e.data && e.data.size && partes.push(e.data);
  let ctx = null, analizador = null, datos = null;
  try {
    ctx = new (window.AudioContext || window.webkitAudioContext)();
    analizador = ctx.createAnalyser(); analizador.fftSize = 256;
    ctx.createMediaStreamSource(flujo).connect(analizador);
    datos = new Uint8Array(analizador.fftSize);
  } catch (e) { analizador = null; }
  const soltar = () => { flujo.getTracks().forEach((t) => t.stop()); try { ctx && ctx.close(); } catch (e) { /* ya cerrado */ } };
  let corrido = 0, desde = Date.now(), pausada = false;
  r.start();
  return {
    segundos: () => (corrido + (pausada ? 0 : Date.now() - desde)) / 1000,
    nivel: () => {                                       // 0..1, qué tan fuerte suena ahorita
      if (!analizador || pausada) return 0;
      analizador.getByteTimeDomainData(datos);
      let s = 0; for (let i = 0; i < datos.length; i++) { const x = (datos[i] - 128) / 128; s += x * x; }
      return Math.min(1, Math.sqrt(s / datos.length) * 3.2);
    },
    pausar: () => { if (!pausada && r.state === "recording") { try { r.pause(); } catch (e) { return; } corrido += Date.now() - desde; pausada = true; } },
    seguir: () => { if (pausada) { try { r.resume(); } catch (e) { return; } desde = Date.now(); pausada = false; } },
    get pausada() { return pausada; },
    parar: () => new Promise((ok) => {
      const dur = (corrido + (pausada ? 0 : Date.now() - desde)) / 1000;
      r.onstop = () => { soltar(); ok({ blob: new Blob(partes, { type: r.mimeType || tipo || "audio/mp4" }), dur }); };
      try { r.stop(); } catch (e) { soltar(); ok({ blob: new Blob(partes), dur: 0 }); }
    }),
    cancelar: () => { r.onstop = soltar; try { r.stop(); } catch (e) { soltar(); } },
  };
}

export const pasosMicrofono = () => {
  const ua = typeof navigator !== "undefined" ? navigator.userAgent : "";
  if (/iPhone|iPad|iPod/.test(ua)) return ["Abre Ajustes del iPhone.", "Entra a Apps y busca Safari (o Ónix, si la tienes en la pantalla de inicio).", "Toca Micrófono y elige Permitir.", "Regresa aquí e intenta de nuevo."];
  if (/Android/.test(ua)) return ["Toca el candado junto a la dirección de la página.", "Entra a Permisos.", "Activa Micrófono.", "Regresa aquí e intenta de nuevo."];
  return ["Haz clic en el candado junto a la dirección de la página.", "Busca Micrófono y elige Permitir.", "Recarga la página e intenta de nuevo."];
};

// La grabadora completa. modo: "" | "abriendo" | "grabando" (con el dedo) | "fijo" (candado) | "revisar" (lista para oírla)
// alTerminar({ wav, dur, forma }) recibe la nota ya en WAV; alNegar() cuando no hay permiso de micrófono.
export function useGrabadora({ alTerminar, alNegar, aviso }) {
  const [modo, setModo] = useState("");
  const [seg, setSeg] = useState(0);
  const [niveles, setNiveles] = useState([]);
  const [gesto, setGesto] = useState("grabando");
  const [pausada, setPausada] = useState(false);
  const [lista, setLista] = useState(null);             // { wav, dur, forma, url } en «revisar»
  const [tope, setTope] = useState(false);
  const mic = useRef(null), dedo = useRef(null), quiere = useRef(false), reloj = useRef(0), modoRef = useRef("");
  const poner = (m) => { modoRef.current = m; setModo(m); };

  const limpiar = () => { clearInterval(reloj.current); mic.current = null; setSeg(0); setNiveles([]); setGesto("grabando"); setPausada(false); };
  const descartar = (decir = true) => {
    if (mic.current) mic.current.cancelar();
    if (lista && lista.url) URL.revokeObjectURL(lista.url);
    limpiar(); setLista(null); setTope(false); poner("");
    if (decir) { bip(false); aviso("Nota descartada"); }
  };
  useEffect(() => () => { clearInterval(reloj.current); if (mic.current) mic.current.cancelar(); }, []);

  // para: convierte a WAV; si «enviar», sale de una vez; si no, queda lista para oírla antes
  const parar = async (enviar) => {
    const m = mic.current; if (!m) return;
    clearInterval(reloj.current); mic.current = null;
    poner("abriendo");
    const { blob, dur } = await m.parar();
    bip(false);
    if (dur < 0.7) { limpiar(); poner(""); aviso("Mantén presionado para grabar, o toca una vez para grabar con manos libres"); return; }
    try {
      const nota = await aWav16k(blob);
      limpiar();
      if (enviar) { poner(""); setTope(false); alTerminar(nota); }
      else { setLista({ ...nota, url: URL.createObjectURL(new Blob([nota.wav], { type: "audio/wav" })) }); poner("revisar"); }
    } catch (e) { limpiar(); poner(""); aviso("La nota no se pudo preparar. Intenta de nuevo."); }
  };

  const empezar = async (fijo) => {
    if (modoRef.current) return;
    if (!puedeGrabar()) { alNegar("https"); return; }
    poner("abriendo"); quiere.current = true;
    let m;
    try { m = await abrirMicro(); } catch (e) { poner(""); quiere.current = false; alNegar(e && e.name === "NotAllowedError" ? "permiso" : "micro"); return; }
    mic.current = m; bip(true);
    poner(fijo || !quiere.current ? "fijo" : "grabando");      // soltó antes de que abriera el micrófono: queda con manos libres
    reloj.current = setInterval(() => {
      const s = m.segundos(); setSeg(s);
      if (!m.pausada) setNiveles((n) => [...n.slice(-47), m.nivel()]);
      if (s >= MAX_NOTA_S) { setTope(true); parar(false); }
    }, 90);
  };

  // el botón del micrófono: mantener (deslizar cancela o pone el candado) o un toque corto (manos libres)
  const boton = {
    onPointerDown: (e) => {
      if (modoRef.current) return;
      e.preventDefault();
      try { e.currentTarget.setPointerCapture(e.pointerId); } catch (x) { /* nada */ }
      dedo.current = { x: e.clientX, y: e.clientY, t: Date.now() };
      empezar(false);
    },
    onPointerMove: (e) => {
      if (!dedo.current || modoRef.current !== "grabando") return;
      setGesto(gestoGrabar(e.clientX - dedo.current.x, e.clientY - dedo.current.y) === "grabando"
        ? (e.clientX - dedo.current.x < -CANCELA_PX * 0.5 ? "casi_cancelar" : e.clientY - dedo.current.y < -CANDADO_PX * 0.5 ? "casi_candado" : "grabando")
        : gestoGrabar(e.clientX - dedo.current.x, e.clientY - dedo.current.y));
    },
    onPointerUp: (e) => {
      const d = dedo.current; dedo.current = null; quiere.current = false;
      if (!d) return;
      const g = gestoGrabar(e.clientX - d.x, e.clientY - d.y), corto = Date.now() - d.t < 350;
      if (modoRef.current === "abriendo") return;                 // el micrófono aún no abre: al abrir queda fijo
      if (modoRef.current !== "grabando") return;
      if (g === "cancelar") return descartar();
      if (g === "candado" || corto) { setGesto("grabando"); return poner("fijo"); }
      parar(true);
    },
    onPointerCancel: () => { dedo.current = null; quiere.current = false; if (modoRef.current === "grabando") descartar(false); },
    onContextMenu: (e) => e.preventDefault(),
  };
  return {
    modo, seg, niveles, gesto, pausada, lista, tope, boton, descartar,
    pausar: () => { if (mic.current) { if (mic.current.pausada) mic.current.seguir(); else mic.current.pausar(); setPausada(mic.current.pausada); } },
    escuchar: () => parar(false),
    enviar: () => {
      if (modoRef.current === "revisar" && lista) { const { url, ...nota } = lista; URL.revokeObjectURL(url); setLista(null); setTope(false); poner(""); alTerminar(nota); }
      else parar(true);
    },
  };
}

// la onda mientras se graba: las últimas barras, de derecha a izquierda
export function OndaViva({ niveles }) {
  return (
    <span className="mj-vivo" aria-hidden="true">
      {niveles.map((n, i) => <i key={i} style={{ height: Math.max(3, Math.round(n * 26)) + "px" }} />)}
    </span>
  );
}

// Lo que ocupa el lugar del campo de texto mientras se graba
export function BarraGrabando({ g }) {
  if (g.modo === "revisar" && g.lista) {
    return (
      <div className="mj-fijo">
        <button className="mj-redondo peligro" onClick={() => g.descartar()} aria-label="Borrar la nota"><IcoBasura /></button>
        <ReproductorSuelto url={g.lista.url} dur={g.lista.dur} forma={g.lista.forma} />
        <button className="mj-redondo lleno" onClick={g.enviar} aria-label="Enviar la nota de voz"><Ico.subir /></button>
      </div>
    );
  }
  if (g.modo === "fijo") {
    return (
      <div className="mj-fijo" role="group" aria-label="Grabando con manos libres">
        <button className="mj-redondo peligro" onClick={() => g.descartar()} aria-label="Borrar la nota"><IcoBasura /></button>
        <div className="mj-grab" role="status" aria-live="off">
          <i className={"mj-grab-punto" + (g.pausada ? " pausa" : "")} aria-hidden="true" />
          <span className={"mj-grab-reloj" + (g.pausada ? " pausa" : "")} aria-label={`${Math.round(g.seg)} segundos`}>{segs(g.seg)}</span>
          <OndaViva niveles={g.niveles} />
        </div>
        <button className="mj-redondo" onClick={g.pausar} aria-label={g.pausada ? "Seguir grabando" : "Pausar"}>{g.pausada ? <Ico.micro /> : <IcoPausa />}</button>
        <button className="mj-redondo" onClick={g.escuchar} aria-label="Escuchar antes de enviar"><Ico.play /></button>
        <button className="mj-redondo lleno" onClick={g.enviar} aria-label="Enviar la nota de voz"><Ico.subir /></button>
      </div>
    );
  }
  return (
    <div className="mj-grab" role="status" aria-live="off">
      <i className="mj-grab-punto" aria-hidden="true" />
      <span className="mj-grab-reloj">{segs(g.seg)}</span>
      <OndaViva niveles={g.niveles} />
      <span className={"mj-desliza" + (g.gesto === "casi_cancelar" || g.gesto === "cancelar" ? " casi" : "")}>
        {g.gesto === "cancelar" ? "Suelta para cancelar" : "‹ Desliza para cancelar"}
      </span>
    </div>
  );
}
export function CandadoFlotante({ g }) {
  if (g.modo !== "grabando") return null;
  const casi = g.gesto === "casi_candado" || g.gesto === "candado";
  return <div className={"mj-candado" + (casi ? " casi" : "")} aria-hidden="true"><IcoCandado /><svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M3 7.5l3-3 3 3" /></svg></div>;
}

// ------------------------------------------------------------ el reproductor
const CLAVE_VEL = "onix-mj-velocidad", CLAVE_OIDAS = "onix-mj-oidas";
let oidas = null;
const cargarOidas = () => (oidas ||= new Set(leer(CLAVE_OIDAS, [])));
export const yaOida = (id) => cargarOidas().has(id);
export function marcarOida(id) { const s = cargarOidas(); if (!s.has(id)) { s.add(id); guardar(CLAVE_OIDAS, [...s].slice(-800)); } }

// Un solo audio para todo el hilo: tocar otra nota pausa la anterior; recuerda dónde iba cada una
export function useReproductor({ urlDe, alOir, aviso }) {
  const [sonando, setSonando] = useState("");
  const [cargando, setCargando] = useState("");
  const [avance, setAvance] = useState({});             // id -> 0..1
  const [vel, setVel] = useState(() => leer(CLAVE_VEL, 1));
  const [errores, setErrores] = useState({});
  const audio = useRef(null), actual = useRef(""), pos = useRef({}), siguiente = useRef(null);
  useEffect(() => () => { if (audio.current) audio.current.pause(); }, []);
  const parar = () => { if (audio.current) audio.current.pause(); actual.current = ""; setSonando(""); };
  const tocar = async (m, desde) => {
    if (actual.current === m.id && desde == null) { pos.current[m.id] = audio.current ? audio.current.currentTime : 0; return parar(); }
    if (audio.current) { if (actual.current) pos.current[actual.current] = audio.current.currentTime; audio.current.pause(); }
    actual.current = m.id; setCargando(m.id); setErrores((e) => ({ ...e, [m.id]: "" }));
    try {
      const url = await urlDe(m);
      if (actual.current !== m.id) return;
      const a = audio.current || (audio.current = new Audio());
      a.src = url; a.playbackRate = vel;
      a.onloadedmetadata = () => {
        const d = isFinite(a.duration) && a.duration ? a.duration : m.dur || 0;
        const t = desde != null ? desde * d : pos.current[m.id] || 0;
        if (t > 0 && t < d - 0.2) { try { a.currentTime = t; } catch (e) { /* no se pudo brincar */ } }
      };
      a.ontimeupdate = () => { const d = isFinite(a.duration) && a.duration ? a.duration : m.dur || 1; if (actual.current === m.id) setAvance((x) => ({ ...x, [m.id]: Math.min(1, a.currentTime / d) })); };
      a.onended = () => {
        pos.current[m.id] = 0; setAvance((x) => ({ ...x, [m.id]: 0 }));
        if (actual.current === m.id) { actual.current = ""; setSonando(""); }
        const sig = siguiente.current && siguiente.current(m);     // sigue la siguiente nota sin escuchar de la misma persona
        if (sig) tocar(sig);
      };
      await a.play();
      a.playbackRate = vel;
      setCargando(""); setSonando(m.id);
      alOir && alOir(m);
    } catch (e) {
      if (actual.current === m.id) actual.current = "";
      setCargando(""); setSonando("");
      if (e && e.name === "NotAllowedError") aviso("Toca otra vez para oírla");
      else setErrores((x) => ({ ...x, [m.id]: e && e.name === "NotSupportedError" ? "formato" : "descarga" }));
    }
  };
  const mover = (m, f) => {                              // arrastrar la onda
    setAvance((x) => ({ ...x, [m.id]: f }));
    if (actual.current === m.id && audio.current && isFinite(audio.current.duration)) { try { audio.current.currentTime = f * audio.current.duration; } catch (e) { /* nada */ } }
    else pos.current[m.id] = f * (m.dur || 0);
  };
  const cambiarVel = () => { const v = siguienteVelocidad(vel); setVel(v); guardar(CLAVE_VEL, v); if (audio.current) audio.current.playbackRate = v; };
  return { sonando, cargando, avance, vel, errores, tocar, mover, cambiarVel, parar, siguiente };
}

// la onda que se arrastra para adelantar o regresar
function OndaArrastrable({ forma, avance, mover, etiqueta, dur }) {
  const caja = useRef();
  const fraccion = (e) => { const r = caja.current.getBoundingClientRect(); return Math.max(0, Math.min(1, (e.clientX - r.left) / Math.max(1, r.width))); };
  const jala = useRef(false);
  return (
    <div ref={caja} className="mj-onda-caja" role="slider" tabIndex={0} aria-label={etiqueta} aria-valuemin={0} aria-valuemax={Math.round(dur || 0)}
      aria-valuenow={Math.round((avance || 0) * (dur || 0))} aria-valuetext={`${segs((avance || 0) * (dur || 0))} de ${segs(dur)}`}
      onPointerDown={(e) => { jala.current = true; try { e.currentTarget.setPointerCapture(e.pointerId); } catch (x) { /* nada */ } mover(fraccion(e)); }}
      onPointerMove={(e) => { if (jala.current) mover(fraccion(e)); }}
      onPointerUp={() => { jala.current = false; }} onPointerCancel={() => { jala.current = false; }}
      onKeyDown={(e) => { if (e.key === "ArrowRight") mover(Math.min(1, (avance || 0) + 0.05)); if (e.key === "ArrowLeft") mover(Math.max(0, (avance || 0) - 0.05)); }}>
      <Onda forma={forma} avance={avance || 0} barras={36} alto={26} />
    </div>
  );
}

// Una nota dentro del hilo. rep: lo que da useReproductor. pie: la hora y el estado (lo pone el hilo).
export function NotaDeVoz({ m, rep, nueva, quien, pie }) {
  const suena = rep.sonando === m.id, carga = rep.cargando === m.id, av = rep.avance[m.id] || 0, err = rep.errores[m.id];
  const queda = suena || av > 0 ? (m.dur || 0) * (1 - av) : m.dur;
  return (
    <>
      <button className={"mj-play" + (carga ? " cargando" : "")} onClick={() => rep.tocar(m)} disabled={m.hay_audio === false}
        aria-label={`${suena ? "Pausar" : "Reproducir"} la nota de voz de ${quien}, ${segs(m.dur)}${m.walkie ? ". Nota del Walkie, sin cifrado de extremo a extremo" : ""}`}>
        {suena ? <Ico.pausa /> : <Ico.play />}
      </button>
      <OndaArrastrable forma={m.forma} avance={av} dur={m.dur} mover={(f) => rep.mover(m, f)} etiqueta={`Posición de la nota de ${quien}`} />
      <button className="mj-vel" onClick={rep.cambiarVel} aria-label={`Velocidad ${rep.vel}x. Toca para cambiarla`}>{String(rep.vel).replace(".", ".")}x</button>
      <div className="mj-nota-pie">
        {nueva && <i className="mj-punto" role="img" aria-label="Sin escuchar" />}
        <span>{segs(queda)}</span>
        {pie}
      </div>
      {m.hay_audio === false && <div className="mj-nota-error">Esta nota ya se borró del servidor.</div>}
      {err && (
        <div className="mj-nota-error">
          {err === "formato" ? "Este dispositivo no puede reproducir la nota." : <>No se pudo descargar · <button onClick={() => rep.tocar(m)}>Reintentar</button></>}
        </div>
      )}
    </>
  );
}

// el reproductor de la nota que se acaba de grabar (antes de enviarla)
function ReproductorSuelto({ url, dur, forma }) {
  const [suena, setSuena] = useState(false);
  const [av, setAv] = useState(0);
  const a = useRef(null);
  useEffect(() => () => { if (a.current) a.current.pause(); }, []);
  const tocar = () => {
    if (!a.current) {
      a.current = new Audio(url);
      a.current.ontimeupdate = () => setAv(Math.min(1, a.current.currentTime / (a.current.duration || dur || 1)));
      a.current.onended = () => { setSuena(false); setAv(0); };
    }
    if (suena) { a.current.pause(); setSuena(false); } else a.current.play().then(() => setSuena(true), () => setSuena(false));
  };
  return (
    <div className="mj-revisar">
      <button className="mj-play" onClick={tocar} aria-label={suena ? "Pausar" : "Escuchar la nota antes de enviarla"}>{suena ? <Ico.pausa /> : <Ico.play />}</button>
      <OndaArrastrable forma={forma} avance={av} dur={dur} etiqueta="Posición de la nota"
        mover={(f) => { setAv(f); if (a.current && isFinite(a.current.duration)) a.current.currentTime = f * a.current.duration; }} />
      <span className="mj-dur">{segs(dur)}</span>
    </div>
  );
}

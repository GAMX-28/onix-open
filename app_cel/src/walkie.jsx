// Walkie: notas de voz de Pin a Pin (y desde el cel). Tus contactos, agregar con QR / link / código, y la plática con
// un botón que mantienes apretado mientras hablas. El audio pasa por la nube (nube/walkie_hub.py) y se borra solo.
import { useEffect, useRef, useState } from "react";
import { api, hora, dia } from "./base.js";
import { Pantalla, Fila, Ico, Cara, Hoja, Esqueleto, useAviso } from "./ui.jsx";
import { Qr, Escaner, leerQRdeFoto } from "./qr.jsx";
import { escuchaNueva, siguienteEscucha, pausaTras, dormir } from "./escucha.js";

const hace = (t) => {
  const s = Date.now() / 1000 - t;
  return s < 90 ? "En línea" : s < 3600 ? `Hace ${Math.round(s / 60)} min` : s < 86400 ? `Hace ${Math.round(s / 3600)} h` : `Hace ${Math.round(s / 86400)} días`;
};
// la forma real de la nota (la saca el conmutador al llegar): barras de 2 px, lo oído en lila
export function Onda({ forma, avance = 0, barras = 40, alto = 22 }) {
  let f = Array.isArray(forma) && forma.length >= 8 ? forma : null;
  if (f && f.length > barras) {                       // 64 del conmutador → las que caben: promedio por tramo
    const paso = f.length / barras, g = f;
    f = Array.from({ length: barras }, (_, i) => { const a = g.slice(Math.floor(i * paso), Math.floor((i + 1) * paso)); return a.reduce((x, y) => x + y, 0) / (a.length || 1); });
  }
  const altos = (f || Array.from({ length: barras }, () => 10)).map((v) => Math.max(8, Math.min(100, v)));
  const W = altos.length * 4, H = alto;
  const rects = altos.map((h, i) => { const a = Math.max(2, (h / 100) * H); return <rect key={i} x={i * 4 + 1} y={(H - a) / 2} width="2" height={a} rx="1" />; });
  return (
    <span className="wk-onda" aria-hidden="true">
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="fondo">{rects}</svg>
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="frente" style={{ clipPath: `inset(0 ${Math.max(0, 100 - avance * 100)}% 0 0)` }}>{rects}</svg>
    </span>
  );
}
export const segs = (d) => (d == null ? "" : d < 60 ? `0:${String(Math.round(d)).padStart(2, "0")}` : `${Math.floor(d / 60)}:${String(Math.round(d % 60)).padStart(2, "0")}`);

// el bip de Ónix al empezar y al soltar (dos notitas cortas, como un radio)
let ctx = null;
export function bip(subida) {
  try {
    ctx = ctx || new (window.AudioContext || window.webkitAudioContext)();
    const t = ctx.currentTime;
    [0, 0.09].forEach((d, i) => {
      const o = ctx.createOscillator(), g = ctx.createGain();
      o.type = "sine"; o.frequency.value = subida ? [660, 990][i] : [990, 660][i];
      g.gain.setValueAtTime(0.0001, t + d); g.gain.exponentialRampToValueAtTime(0.12, t + d + 0.01);
      g.gain.exponentialRampToValueAtTime(0.0001, t + d + 0.08);
      o.connect(g).connect(ctx.destination); o.start(t + d); o.stop(t + d + 0.09);
    });
  } catch (e) { /* sin audio */ }
}

export function Agregar({ abierta, cerrar, listo }) {
  const aviso = useAviso();
  const [inv, setInv] = useState(null);
  const [texto, setTexto] = useState("");
  const [yendo, setYendo] = useState(false);
  const [escanear, setEscanear] = useState(false);
  useEffect(() => {
    if (!abierta) { setTexto(""); setEscanear(false); return; }
    setInv(null);
    api("/app/walkie/invitar", {}).then(setInv).catch((e) => aviso(e.message));
  }, [abierta]);
  const mensaje = inv ? `Agrégame al Walkie de Ónix con este código: ${inv.codigo} (sirve 24 horas). En tu app: Pin › Walkie › Agregar.` : "";
  const compartir = async () => {
    try {
      if (navigator.share) { await navigator.share({ text: mensaje }); return; }
    } catch (e) { if (e && e.name === "AbortError") return; }
    // sin «compartir» (la app por http): se selecciona un textito invisible (un div, no una caja de texto: una caja
    // se quedaba con el foco, la app creía que estabas escribiendo y escondía la barra de abajo) y al «copiar» se
    // cambia por el mensaje completo
    const nodo = document.createElement("div");
    nodo.textContent = "Ónix";
    nodo.style.cssText = "position:fixed;top:0;left:0;z-index:99;font-size:16px;color:transparent;background:transparent;-webkit-user-select:text;user-select:text;white-space:pre;pointer-events:none";
    document.body.appendChild(nodo);
    const sel = window.getSelection(); const r = document.createRange();
    r.selectNodeContents(nodo); sel.removeAllRanges(); sel.addRange(r);
    let puesto = false;
    const alCopiar = (e) => { e.clipboardData.setData("text/plain", mensaje); e.preventDefault(); puesto = true; };
    document.addEventListener("copy", alCopiar);
    let ok = false; try { ok = document.execCommand("copy") && puesto; } catch (e) { ok = false; }
    document.removeEventListener("copy", alCopiar); nodo.remove(); sel.removeAllRanges();
    aviso(ok ? "Copiado: pégalo en WhatsApp o donde quieras" : "Mantén presionado el código para copiarlo");
  };
  const aceptar = async (t) => {
    const codigo = (t ?? texto).trim(); if (!codigo) return;
    setYendo(true);
    try {
      const r = await api("/app/walkie/aceptar", { codigo });
      aviso(`Listo, ${r.amigo.nombre} ya está en tu Walkie`); cerrar(); listo && listo(r.amigo);
    } catch (e) { aviso(e.message); }
    setYendo(false);
  };
  const camara = window.isSecureContext && navigator.mediaDevices && navigator.mediaDevices.getUserMedia;
  const foto = useRef();
  const abrirEscaner = () => (camara ? setEscanear(true) : foto.current && foto.current.click());
  const deFoto = async (f) => {
    if (foto.current) foto.current.value = "";
    if (!f) return;
    try {
      const t = await leerQRdeFoto(f);
      if (t) { setTexto(t); aceptar(t); } else aviso("No se ve el QR en la foto. Acércate más y que salga completo.");
    } catch (e) { aviso("No se pudo leer la foto"); }
  };
  return (
    <Hoja abierta={abierta} cerrar={cerrar} titulo="Agregar al Walkie">
      <div className="pad wk-agregar">
        <div className="etiq">Tu código</div>
        <div className="wk-tuyo">
          {inv ? <Qr texto={`ONIX-WALKIE:${inv.codigo}`} /> : <div className="wk-qr vacio" />}
          <div className="wk-codigo mono">{inv ? inv.codigo : "····-····"}</div>
          <div className="pie" style={{ padding: 0, textAlign: "center" }}>Que lo escanee o lo pegue en su app de Ónix. Sirve una vez y dura 24 horas.</div>
          <button className="btn borde" disabled={!inv} onClick={compartir}>Compartir código</button>
        </div>
        <div className="etiq" style={{ marginTop: 26 }}>Agregar con su código</div>
        {escanear ? <Escaner listo={(t) => { setEscanear(false); aceptar(t); }} /> : null}
        <input className="campo" placeholder="Su código o el mensaje" value={texto} autoCapitalize="characters"
          autoComplete="off" spellCheck={false} onChange={(e) => setTexto(e.target.value)} onKeyDown={(e) => e.key === "Enter" && aceptar()} />
        <div className="botones sin-lados">
          {!escanear && <button className="btn borde" onClick={abrirEscaner}>Escanear su QR</button>}
          <input ref={foto} type="file" accept="image/*" capture="environment" hidden onChange={(e) => deFoto(e.target.files[0])} />
          <button className="btn" disabled={!texto.trim() || yendo} onClick={() => aceptar()}>{yendo ? "Agregando" : "Agregar"}</button>
        </div>
      </div>
    </Hoja>
  );
}

export function Walkie({ abrir, atras }) {
  const aviso = useAviso();
  const [d, setD] = useState(null);
  const [error, setError] = useState("");
  const [agregar, setAgregar] = useState(false);
  const cargar = async () => {
    try { setD(await api("/app/walkie/amigos")); setError(""); } catch (e) { setError(e.message); }
  };
  useEffect(() => {
    let vivo = true, desde = 0, esc = escuchaNueva();
    cargar();
    // mientras estás aquí, la lista se pone al día sola cuando te llega algo
    (async () => {
      while (vivo) {
        const antes = esc;
        try {
          const b = await api(`/app/walkie/bandeja?desde=${desde}&espera=${antes.espera}`);
          desde = b.ahora; if (vivo) await cargar();
          esc = siguienteEscucha(antes, null);
          await dormir(pausaTras(antes, null));
        } catch (e) { esc = siguienteEscucha(antes, e); await dormir(pausaTras(antes, e)); }
      }
    })();
    return () => { vivo = false; };
  }, []);
  const amigos = (d && d.amigos) || [];
  const ahora = Date.now() / 1000;                 // conectado = su Ónix habló con el Walkie en el último minuto y medio
  return (
    <Pantalla titulo="Walkie" recargar={cargar} sub="Notas de voz de Pin a Pin"
      izq={<button className="atras" onClick={atras}><Ico.chevI /><span>Pin</span></button>}
      der={<button className="icono-btn" style={{ fontSize: 15, width: "auto", padding: "0 8px" }} onClick={() => setAgregar(true)}>Agregar</button>}>
      {error ? <div className="lista"><Fila chev={false} multi t="El Walkie no contesta" s={error} onClick={cargar} /></div>
        : !d ? <Esqueleto filas={3} />
        : amigos.length === 0 ? (
          <div className="wk-vacio">
            <Cara tam={84} />
            <h2>Todavía no tienes a nadie</h2>
            <div>Agrega a alguien con su código o su QR. Luego, en el Pin, entras a la tarjeta Walkie, escoges a la persona y
              mantienes la corona mientras hablas.</div>
            <button className="btn" onClick={() => setAgregar(true)}>Agregar a alguien</button>
          </div>
        ) : (
          <div className="grupo">
            <div className="cab">Amigos</div>
            <div className="lista wk-lista">
              {amigos.map((a) => (
                <Fila key={a.id} icono={<span className="wk-avatar" style={{ background: a.color }}><Cara tam={22} corona={false} ojo="rgba(0,0,0,.8)" /><span className={"wk-punto" + (a.visto && ahora - a.visto < 90 ? " on" : "")} aria-label={a.visto && ahora - a.visto < 90 ? "conectado" : "desconectado"} /></span>} t={a.nombre}
                  s={a.pendientes ? `${a.pendientes} ${a.pendientes === 1 ? "nota nueva" : "notas nuevas"}` : a.visto ? hace(a.visto) : ""}
                  valor={a.pendientes ? <span className="wk-burbuja">{a.pendientes}</span> : null}
                  onClick={() => abrir({ que: "walkie_chat", id: a.id, titulo: a.nombre, color: a.color })} />
              ))}
            </div>
            <div className="pie">En el Pin: tarjeta Walkie, clic para tu lista, clic en alguien y mantén la corona para hablar. Para salir, gira la corona o doble clic.</div>
            <div className="pie">Las notas entre amigos pasan por el servidor sin cifrado de extremo a extremo. Para eso, usa Mensajes.</div>
          </div>
        )}
      <div className="grupo">
        <div className="lista">
          <Fila icono={<Ico.onix />} t="Tus grupos ahora están en Mensajes" s="Texto y notas de voz cifrados, con tus amigos y grupos" onClick={() => abrir({ que: "mensajes" })} />
        </div>
      </div>
      <Agregar abierta={agregar} cerrar={() => setAgregar(false)} listo={() => cargar()} />
    </Pantalla>
  );
}

export function WalkieChat({ id, titulo, color, atras }) {
  const aviso = useAviso();
  const [msjs, setMsjs] = useState(null);
  const [grabando, setGrabando] = useState(0);         // segundos que llevas hablando (0 = no estás grabando)
  const [mandando, setMandando] = useState(false);
  const [sonando, setSonando] = useState("");
  const [borrar, setBorrar] = useState(0);              // «Borrar»: el primer toque pregunta, el segundo (en 4 s) borra
  const rec = useRef(null), audio = useRef(null), fin = useRef(), oidos = useRef(new Set()), reloj = useRef();
  const borrarChat = async () => {
    if (Date.now() - borrar > 4000) { setBorrar(Date.now()); setTimeout(() => setBorrar((b) => (Date.now() - b >= 4000 ? 0 : b)), 4100); return; }
    setBorrar(0);
    try { await api("/app/walkie/borrar", { con: id }); setMsjs([]); }
    catch (e) { aviso(e.message); }
  };
  const puede = window.isSecureContext && navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder;

  const [avance, setAvance] = useState(0);      // 0..1 de la nota que suena (la forma se va pintando en lila)
  const tocar = (m) => {
    if (!m.hay_audio) return aviso("Ese audio ya se borró");
    try {
      if (audio.current) audio.current.pause();
      if (sonando === m.id) { audio.current = null; setSonando(""); return; }   // tocar la que suena: pausa
      const a = new Audio(`/app/walkie/audio/${m.id}.mp3`); audio.current = a; setSonando(m.id); setAvance(0);
      a.onended = () => { setSonando((x) => (x === m.id ? "" : x)); setAvance(0); };
      a.ontimeupdate = () => { if (a.duration) setAvance(a.currentTime / a.duration); };
      a.play().catch(() => setSonando(""));
      if (!m.mio && !m.oido && !oidos.current.has(m.id)) { oidos.current.add(m.id); api("/app/walkie/oido", { id: m.id }).catch(() => {}); }
    } catch (e) { setSonando(""); }
  };

  useEffect(() => {
    let vivo = true, desde = 0, primera = true, esc = escuchaNueva();
    (async () => {
      while (vivo) {
        const antes = primera ? { espera: 0, quedan: 0 } : esc;   // la primera vuelta no espera: pinta lo que ya hay
        try {
          const b = await api(`/app/walkie/bandeja?con=${encodeURIComponent(id)}&desde=${desde}&espera=${antes.espera}`);
          if (!vivo) break;
          const nuevos = b.mensajes.filter((m) => !m.mio && !m.oido && m.t > desde && !primera);
          desde = b.ahora; setMsjs(b.mensajes);
          if (nuevos.length) tocar(nuevos[nuevos.length - 1]);      // llegó una nota mientras ves la plática: suena sola
          if (!primera) { esc = siguienteEscucha(antes, null); await dormir(pausaTras(antes, null)); }
          primera = false;
        } catch (e) { esc = siguienteEscucha(antes, e); await dormir(pausaTras(antes, e, 6000)); }
      }
    })();
    return () => { vivo = false; if (audio.current) audio.current.pause(); };
  }, [id]);
  useEffect(() => { if (fin.current) fin.current.scrollIntoView({ block: "end" }); }, [msjs && msjs.length, grabando > 0]);

  const empezar = async (e) => {
    e.preventDefault();
    if (!puede) return aviso("Para hablar desde aquí la app tiene que abrir con https. Desde el Pin sí funciona.");
    if (rec.current || mandando) return;
    try {
      const flujo = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
      const tipo = ["audio/mp4", "audio/webm;codecs=opus", "audio/webm"].find((t) => MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(t)) || "";
      const r = new MediaRecorder(flujo, tipo ? { mimeType: tipo } : undefined), partes = [];
      r.ondataavailable = (ev) => ev.data.size && partes.push(ev.data);
      r.onstop = async () => {
        flujo.getTracks().forEach((t) => t.stop());
        const dur = (Date.now() - r._inicio) / 1000;
        if (r._cancelar || dur < 0.6) { if (!r._cancelar) aviso("Mantén apretado mientras hablas"); return; }
        const blob = new Blob(partes, { type: r.mimeType || tipo || "audio/mp4" });
        setMandando(true);
        try {
          await api(`/app/walkie/mandar?para=${encodeURIComponent(id)}`, blob, blob.type || "audio/mp4");
          const b = await api(`/app/walkie/bandeja?con=${encodeURIComponent(id)}`); setMsjs(b.mensajes);
        } catch (err) { aviso(err.message); }
        setMandando(false);
      };
      r._inicio = Date.now(); r.start(); rec.current = r; bip(true);
      setGrabando(0.01); reloj.current = setInterval(() => {
        const s = (Date.now() - r._inicio) / 1000; setGrabando(s);
        if (s >= 60) soltar();                                            // tope de un minuto
      }, 200);
    } catch (err) { aviso("No me dejaron usar el micrófono"); }
  };
  const soltar = (cancelar) => {
    const r = rec.current; if (!r) return;
    rec.current = null; clearInterval(reloj.current); setGrabando(0);
    r._cancelar = cancelar === true; bip(false);
    try { r.stop(); } catch (e) { /* ya se paró */ }
  };

  return (
    <Pantalla titulo={titulo} sinTituloGrande clase="wk-chat"
      izq={<button className="atras" onClick={atras}><Ico.chevI /><span>Walkie</span></button>}
      der={msjs && msjs.length > 0 && <button className={"icono-btn con-texto" + (Date.now() - borrar < 4000 ? " peligro" : "")} onClick={borrarChat}>{Date.now() - borrar < 4000 ? "¿Seguro?" : "Borrar"}</button>}
      fijo={
        <div className="wk-hablar">
          <button className={"wk-boton" + (grabando ? " activo" : "") + (!puede ? " apagado" : "")}
            onPointerDown={empezar} onPointerUp={() => soltar()} onPointerCancel={() => soltar(true)} onPointerLeave={() => grabando && soltar()}
            onContextMenu={(e) => e.preventDefault()} aria-label="Mantén para hablar">
            <Cara tam={44} corona={false} modo={grabando ? "" : mandando ? "piensa" : ""} />
          </button>
          <div className="wk-ayuda">{mandando ? "Mandando…" : grabando ? `Hablando ${segs(grabando)} · suelta para mandar` : puede ? "Mantén para hablar" : "Desde el cel hace falta https · usa el Pin"}</div>
        </div>
      }>
      <div className="wk-cabeza">
        <span className="wk-avatar grande" style={{ background: color }}><Cara tam={44} corona={false} ojo="rgba(0,0,0,.8)" /></span>
        <div className="wk-nombre">{titulo}</div>
      </div>
      {!msjs ? <Esqueleto filas={3} /> : msjs.length === 0 ? (
        <div className="pie" style={{ textAlign: "center" }}>Todavía no se han mandado nada. Mantén el botón de abajo y háblale.</div>
      ) : (
        <div className="wk-lista">
          {msjs.map((m, i) => {
            const nuevoDia = i === 0 || dia(msjs[i - 1].t) !== dia(m.t);
            return (
              <div key={m.id} style={{ display: "contents" }}>
                {nuevoDia && <div className="wk-dia">{dia(m.t)}</div>}
                <button className={"wk-nota" + (m.mio ? " mia" : "") + (!m.mio && !m.oido && !oidos.current.has(m.id) ? " nueva" : "") + (sonando === m.id ? " suena" : "")}
                  onClick={() => tocar(m)} disabled={!m.hay_audio}>
                  <span className="wk-play">{sonando === m.id ? <Ico.pausa /> : <Ico.play />}</span>
                  <Onda forma={m.forma} avance={sonando === m.id ? avance : (m.mio || m.oido || oidos.current.has(m.id)) ? 1 : 0} />
                  <span className="wk-dur mono">{segs(m.dur)}</span>
                  <span className="wk-hora">{hora(m.t)}{m.mio && m.oido ? " · oído" : ""}{!m.hay_audio ? " · ya se borró" : ""}</span>
                </button>
              </div>
            );
          })}
        </div>
      )}
      <div ref={fin} />
    </Pantalla>
  );
}

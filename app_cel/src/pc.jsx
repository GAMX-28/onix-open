// Tu PC desde el cel: ves tu pantalla casi en vivo y la manejas con el dedo.
// · Tocar: donde tocas, ahí da clic (mantén el dedo para clic derecho).
// · Puntero: el dedo mueve el mouse como el trackpad de una laptop y un toque da clic donde está la flecha.
// · Acercar (o abrir con dos dedos): se acerca justo donde está la flecha (o donde tocaste) y pide ese pedazo
//   a tu PC en su resolución real, para que se lea nítido.
// La foto viaja chica y se pide seguido solo mientras la usas; si la dejas quieta, baja el ritmo para no gastar datos.
import { useEffect, useRef, useState } from "react";
import { api } from "./base.js";
import { Pantalla, Ico, Cara, Hoja, useAviso } from "./ui.jsx";

const RAPIDO = 900, LENTO = 4000, QUIETO = 30000;    // ms entre fotos; cuánto sin tocar para bajar el ritmo
const SIN_PC = 10000;                                // con tu PC apagada o sin conexión: lo más que espera para volver a intentar
const ESPERA = 8000;                                 // si una foto tarda más que esto, se da por perdida y se vuelve a pedir
const ACERCA = 2.5, MAX_ZOOM = 4;                    // cuánto se acerca con «Acercar»; lo más con dos dedos
const BASE_VIEJA = 6000;                             // acercada, la foto completa (lo de alrededor) se renueva cada tanto
const clamp = (v, a = 0, b = 0.999) => Math.min(b, Math.max(a, v));
// tres renglones de cuatro (antes dos de cinco y «Deshacer» no cabía): teclas, editar, ventanas
const TECLAS = [["Enter", "enter"], ["Esc", "esc"], ["Tab", "tab"], ["Borrar", "backspace"],
  ["Copiar", "ctrl+c"], ["Pegar", "ctrl+v"], ["Deshacer", "ctrl+z"], ["Rehacer", "ctrl+y"],
  ["Guardar", "ctrl+s"], ["Alt+Tab", "alt+tab"], ["Inicio", "win"], ["Cerrar", "alt+f4"]];

export function TuPC({ atras, de = "Ónix" }) {
  const avisar = useAviso();
  const [f, setF] = useState(null);                  // la última foto: {img, w, h, cursor, monitor, monitores, bloqueada}
  const [error, setError] = useState("");
  const [modo, setModo] = useState("tocar");         // tocar · puntero
  const [armado, setArmado] = useState(null);        // el siguiente toque es: derecho · doble · arrastrar
  const [desde, setDesde] = useState(null);          // arrastrar: dónde empieza
  const [vista, setVista] = useState({ s: 1, x: 0, y: 0 });   // acercar: escala y corrimiento (en px del marco)
  const zoom = vista.s > 1;
  const [monitor, setMonitor] = useState(0);
  const [texto, setTexto] = useState("");
  const [puntero, setPuntero] = useState(null);      // modo puntero: dónde va la flecha (0-1), antes de que llegue la foto
  const [marca, setMarca] = useState(null);          // el circulito donde tocaste
  const [hace, setHace] = useState(0);
  const [reconectando, setReconectando] = useState(false);
  const [hojaPegar, setHojaPegar] = useState(false);
  const [pegado, setPegado] = useState("");
  const [compus, setCompus] = useState(null);        // las compus prendidas (tu PC y tu otra compu); null: aún no sé
  const [compu, setCompu] = useState(null);          // cuál ves: "pc" o "segunda"; null mientras escoges
  const [esMac, setEsMac] = useState(false);         // tu PC apagada y la Mac atendiendo en su lugar
  const compuRef = useRef(null); compuRef.current = compu;

  const caja = useRef(), marco = useRef(), seq = useRef(0), aplicada = useRef(0), toque = useRef(null), ultimoToque = useRef(Date.now());
  const ocupado = useRef(false), monitorRef = useRef(0), t0 = useRef(0), fallos = useRef(0), ya = useRef(() => {});
  const pt = useRef(null), moverId = useRef(0), envio = useRef(0), baseT = useRef(0), vistaRef = useRef(vista), modoRef = useRef(modo);
  const [anima, setAnima] = useState(false);
  monitorRef.current = monitor; vistaRef.current = vista; modoRef.current = modo;
  const errorRef = useRef(""); errorRef.current = error;

  const aplicar = (id, r) => {
    if (id < aplicada.current) return;              // llegó tarde: ya hay una más nueva
    aplicada.current = id; t0.current = Date.now(); setReconectando(false);
    if (r && r.error) { fallos.current++; setError(r.error); return; }
    fallos.current = 0; setError("");
    if (r.zona) {                                    // el pedazo nítido de lo que estás viendo acercado
      setF((a) => (a ? { ...a, cursor: r.cursor, bloqueada: r.bloqueada, monitores: r.monitores, det: { img: r.img, zona: r.zona } } : r));
    } else {
      baseT.current = Date.now();
      setF((a) => (vistaRef.current.s > 1 && a && a.det ? { ...r, det: a.det } : r));
    }
    // la flecha morada se acomoda a donde de verdad está el mouse, pero solo con una foto tomada después de
    // tu último movimiento y sin el dedo encima: así no brinca para atrás mientras la mueves
    if (!toque.current && id >= moverId.current && r.cursor) { pt.current = r.cursor; setPuntero(r.cursor); }
    if (r.aviso) avisar(r.aviso);
  };

  // acercada: pide solo el pedazo que estás viendo (con un margen para recorrer), en su resolución real
  const extra = () => {
    const o = { sin_cursor: modoRef.current === "puntero" };   // en Puntero la flecha es la morada, no la de la foto
    const v = vistaRef.current;
    if (v.s > 1.05 && baseT.current && Date.now() - baseT.current < BASE_VIEJA) {
      const [W, H] = medida(), w = 1 / v.s, x0 = -v.x / (W * v.s), y0 = -v.y / (H * v.s), m = w * 0.25;
      o.zona = [clamp(x0 - m, 0, 1), clamp(y0 - m, 0, 1), clamp(x0 + w + m, 0, 1), clamp(y0 + w + m, 0, 1)].map((n) => +n.toFixed(4));
      o.ancho = 1920;
    }
    return o;
  };
  const pedir = (d) => Promise.race([
    api("/app/pantalla", { monitor: monitorRef.current, ancho: 1024, compu: compuRef.current || "pc", ...extra(), ...d }),
    new Promise((_, no) => setTimeout(() => no(new Error("Tu PC no contestó a tiempo.")), ESPERA)),
  ]);
  const fallo = (e) => { fallos.current++; setReconectando(false); setError(e.message); };

  const mandar = async (d) => {
    ultimoToque.current = Date.now();
    const id = ++seq.current; ocupado.current = true;
    if (d.x != null) moverId.current = id;          // la flecha va a quedar donde dice esta, no donde decía la foto de antes
    try { aplicar(id, await pedir(d)); }
    catch (e) { fallo(e); }
    finally { ocupado.current = false; }
  };

  // la foto en vivo: rápido mientras la usas, lento si la dejas quieta, nada si la app no está a la vista.
  // Si te sales de la app y regresas, se reconecta sola al momento; si falla, reintenta cada vez más espaciado
  // (1.5 s, 3 s, 6 s… hasta 10 s), y también puedes jalar hacia abajo para reconectar.
  // primero: ¿qué compus hay? Con una sola se abre directo; con dos (tu PC y tu otra compu) te pregunta cuál
  useEffect(() => {
    let vivo = true;
    api("/app/pantalla", { accion: "compus" }).then((r) => {
      if (!vivo) return;
      const c = (r && r.compus) || [];
      setCompus(c);
      if (c.length <= 1) setCompu(c.length ? c[0].id : "pc");
      setEsMac(c.length === 1 && /mac/i.test(c[0].nombre || ""));
    }).catch(() => { if (vivo) { setCompus([]); setCompu("pc"); } });
    return () => { vivo = false; };
  }, []);
  useEffect(() => {
    let vivo = true, t, gen = 0;                     // gen: si se arrancó otra vuelta (reconectar), esta ya no programa nada
    const vuelta = async () => {
      if (!vivo || !compuRef.current) return;
      clearTimeout(t);
      const g = ++gen;
      if (!document.hidden && !ocupado.current) {
        const id = ++seq.current;
        try { const r = await pedir({ accion: "ver" }); if (vivo) aplicar(id, r); }
        catch (e) { if (vivo && id === seq.current) fallo(e); }
      }
      if (g !== gen) return;
      const espera = errorRef.current ? Math.min(SIN_PC, 1500 * 2 ** Math.max(0, fallos.current - 1))
        : Date.now() - ultimoToque.current > QUIETO ? LENTO : RAPIDO;
      if (vivo) t = setTimeout(vuelta, espera);
    };
    ya.current = () => { ocupado.current = false; seq.current++; vuelta(); };
    vuelta();
    // al regresar a la app (o al volver el internet): reconectar ya, sin esperar la vuelta que toca
    const regresa = () => {
      if (document.hidden) return;
      if (!t0.current || Date.now() - t0.current > 3000) setReconectando(true);
      fallos.current = 0; ya.current();
    };
    document.addEventListener("visibilitychange", regresa);
    window.addEventListener("pageshow", regresa);
    window.addEventListener("online", regresa);
    window.addEventListener("focus", regresa);
    const reloj = setInterval(() => setHace(t0.current ? Math.round((Date.now() - t0.current) / 1000) : 0), 1000);
    return () => {
      vivo = false; clearTimeout(t); clearInterval(reloj);
      document.removeEventListener("visibilitychange", regresa);
      window.removeEventListener("pageshow", regresa); window.removeEventListener("online", regresa); window.removeEventListener("focus", regresa);
    };
  }, [monitor, compu]);

  // jalar hacia abajo (o «Reintentar»): pide una foto nueva ya y espera a que llegue
  const reconectar = async () => {
    setReconectando(true); fallos.current = 0; ocupado.current = false;
    const id = ++seq.current;
    try { aplicar(id, await pedir({ accion: "ver" })); }
    catch (e) { fallo(e); }
    ya.current();
  };

  // dónde tocaste, de 0 a 1 sobre la foto (sirve igual con la foto acercada)
  const sobre = (e) => {
    const r = caja.current.getBoundingClientRect(), p = e.changedTouches ? e.changedTouches[0] : e;
    return [Math.min(1, Math.max(0, (p.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (p.clientY - r.top) / r.height))];
  };
  const flecha = () => pt.current || (f && f.cursor) || [0.5, 0.5];
  const ponerFlecha = (p) => { pt.current = p; setPuntero(p); };

  // acercar sin barras de scroll: la foto se hace más grande adentro del marco (de verdad, no estirada) y se recorre
  const medida = () => (marco.current ? [marco.current.clientWidth || 1, marco.current.clientHeight || 1] : [1, 1]);
  const encuadre = (s, x, y) => {
    const [W, H] = medida();
    if (s <= 1.03) return { s: 1, x: 0, y: 0 };
    return { s, x: Math.min(0, Math.max(W - s * W, x)), y: Math.min(0, Math.max(H - s * H, y)) };
  };
  const centrarEn = ([fx, fy], s) => { const [W, H] = medida(); return encuadre(s, W / 2 - s * W * fx, H / 2 - s * H * fy); };
  const cambiarVista = (v, suave) => {
    vistaRef.current = v; setVista(v);
    if (suave) { setAnima(true); setTimeout(() => setAnima(false), 260); }
  };
  // a dónde se acerca: en Puntero, donde está la flecha; en Tocar, donde tocaste hace poco (o donde está el mouse)
  const objetivo = () => (modo === "puntero" ? flecha()
    : marca && Date.now() - marca.k < 20000 ? [marca.x, marca.y] : (f && f.cursor) || [0.5, 0.5]);
  const acercar = () => {
    if (vista.s > 1) { cambiarVista({ s: 1, x: 0, y: 0 }, true); return; }
    cambiarVista(centrarEn(objetivo(), ACERCA), true);
    setTimeout(() => ya.current(), 280);            // y pide ya el pedazo nítido
  };
  // acercada, la vista se recorre sola si la flecha se acerca a la orilla
  const seguir = ([fx, fy]) => {
    const v = vistaRef.current; if (v.s <= 1) return;
    const [W, H] = medida(), mx = W * 0.18, my = H * 0.18;
    const sx = v.x + fx * W * v.s, sy = v.y + fy * H * v.s;
    let x = v.x, y = v.y;
    if (sx < mx) x += mx - sx; else if (sx > W - mx) x -= sx - (W - mx);
    if (sy < my) y += my - sy; else if (sy > H - my) y -= sy - (H - my);
    if (x !== v.x || y !== v.y) cambiarVista(encuadre(v.s, x, y));
  };

  const tocarEn = ([x, y]) => {
    setMarca({ x, y, k: Date.now() });
    if (armado === "arrastrar") {
      if (!desde) { setDesde([x, y]); avisar("Ahora toca a dónde lo llevas"); return; }
      mandar({ accion: "arrastrar", x: desde[0], y: desde[1], x2: x, y2: y }); setDesde(null); setArmado(null); return;
    }
    const accion = armado === "derecho" ? "derecho" : armado === "doble" ? "doble" : "clic";
    setArmado(null);
    mandar({ accion, x, y });
  };

  const dosDedos = (e) => {
    const r = marco.current.getBoundingClientRect(), [a, b] = [e.touches[0], e.touches[1]];
    return { d: Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY) || 1,
      cx: (a.clientX + b.clientX) / 2 - r.left - marco.current.clientLeft, cy: (a.clientY + b.clientY) / 2 - r.top - marco.current.clientTop };
  };
  const empieza = (e) => {
    if (toque.current) clearTimeout(toque.current.largo);
    if (e.touches.length >= 2) {                    // dos dedos: acercar o alejar justo ahí
      toque.current = { pellizco: { ...dosDedos(e), v: vistaRef.current }, hecho: true };
      return;
    }
    const p = e.touches[0], ahora = Date.now();
    toque.current = { x: p.clientX, y: p.clientY, lx: p.clientX, ly: p.clientY, lt: ahora, t: ahora, movio: false, largo: null, vx: vista.x, vy: vista.y };
    if (modo === "tocar") {
      const donde = sobre(e);
      toque.current.largo = setTimeout(() => {      // dedo quieto medio segundo: clic derecho
        if (toque.current && !toque.current.movio) { toque.current.hecho = true; setMarca({ x: donde[0], y: donde[1], k: Date.now() }); mandar({ accion: "derecho", x: donde[0], y: donde[1] }); }
      }, 550);
    }
  };
  const mueve = (e) => {
    const c = toque.current; if (!c) return;
    if (c.pellizco) {
      if (e.touches.length < 2) return;
      const { d, cx, cy, v } = c.pellizco, n = dosDedos(e);
      const s = Math.min(MAX_ZOOM, Math.max(1, v.s * n.d / d));
      const ux = (cx - v.x) / v.s, uy = (cy - v.y) / v.s;      // el punto de la pantalla que quedó entre tus dedos
      cambiarVista(encuadre(s, n.cx - ux * s, n.cy - uy * s));
      return;
    }
    const p = e.touches[0], ahora = Date.now();
    if (!c.movio && Math.abs(p.clientX - c.x) + Math.abs(p.clientY - c.y) > 7) {
      c.movio = true; clearTimeout(c.largo); c.lx = p.clientX; c.ly = p.clientY; c.lt = ahora;
      return;
    }
    if (!c.movio) return;
    if (modo === "puntero") {
      // como trackpad: cuenta lo que se movió el dedo desde la última vez; rápido = más lejos, lento = fino
      const ddx = p.clientX - c.lx, ddy = p.clientY - c.ly, dt = Math.max(8, ahora - c.lt);
      c.lx = p.clientX; c.ly = p.clientY; c.lt = ahora;
      const vel = Math.hypot(ddx, ddy) / dt;         // px por ms
      const k = 1 + Math.min(1.8, vel * 1.1);
      const [W, H] = medida(), s = vistaRef.current.s, [ax, ay] = flecha();
      const nueva = [clamp(ax + (ddx * k) / (W * s)), clamp(ay + (ddy * k) / (H * s))];
      ponerFlecha(nueva);
      seguir(nueva);
      if (!ocupado.current && ahora - envio.current > 150) { envio.current = ahora; mandar({ accion: "mover", x: nueva[0], y: nueva[1] }); }
    } else if (vista.s > 1) {
      cambiarVista(encuadre(vista.s, c.vx + p.clientX - c.x, c.vy + p.clientY - c.y));   // acercada: el dedo recorre la foto
    }
  };
  const suelta = (e) => {
    const c = toque.current;
    if (c && c.pellizco) {
      if (e.touches.length === 0) { toque.current = null; if (vistaRef.current.s > 1) ya.current(); }
      return;
    }
    toque.current = null; if (!c) return;
    clearTimeout(c.largo);
    if (c.hecho) return;
    if (modo === "puntero") {
      if (c.movio) { const [x, y] = flecha(); mandar({ accion: "mover", x, y }); return; }
      if (Date.now() - c.t < 350) { e.preventDefault(); tocarEn(flecha()); }
      return;
    }
    if (!c.movio && Date.now() - c.t < 500) { e.preventDefault(); tocarEn(sobre(e)); }
  };

  // al cambiar de modo, una foto nueva ya (en Puntero va sin la flecha blanca, para que solo se vea la morada)
  useEffect(() => { if (f) ya.current(); }, [modo]);
  // si te alejas, ya no hace falta el pedazo nítido
  useEffect(() => { if (vista.s <= 1) setF((a) => (a && a.det ? { ...a, det: null } : a)); }, [vista.s <= 1]);

  const escribir = (conEnter) => {
    const t = texto; if (!t && !conEnter) return;
    setTexto("");
    if (t) mandar({ accion: "escribir", texto: t + (conEnter ? "\n" : "") });
    else mandar({ accion: "teclas", combo: "enter" });
  };

  // Pegar lo que copiaste en el cel: si el navegador deja leer el portapapeles, va directo; si no (por http el iPhone
  // no deja), se abre una hoja con un cuadro donde lo pegas tú con «Pegar» y se manda. En tu PC entra a su
  // portapapeles y se pega con Ctrl+V donde está el cursor (con saltos de línea y todo, y al instante).
  const pegarEnPC = async (t) => {
    if (!t) return;
    await mandar({ accion: "pegar", texto: t.slice(0, 20000) });
    if (!errorRef.current) avisar(t.length > 20000 ? "Pegué los primeros 20,000 caracteres en tu PC" : "Listo, lo pegué en tu PC");
  };
  const pegarDelCel = async () => {
    if (navigator.clipboard && navigator.clipboard.readText && window.isSecureContext) {
      try { const t = await navigator.clipboard.readText(); if (t) { pegarEnPC(t); return; } } catch (e) { /* no dio permiso: la hoja */ }
    }
    setPegado(""); setHojaPegar(true);
  };

  const armar = (que) => { setDesde(null); setArmado((a) => (a === que ? null : que)); };
  const [px, py] = flecha();

  return (
    <Pantalla titulo="Tu PC" sinTituloGrande recargar={reconectar} izq={<button className="atras" onClick={atras}><Ico.chevI /><span>{de}</span></button>}
      der={<>
        {f && f.monitores > 1 && <button className="icono-btn con-texto" onClick={() => { setF(null); pt.current = null; setPuntero(null); cambiarVista({ s: 1, x: 0, y: 0 }); setMonitor((m) => (m + 1) % f.monitores); }}>
          Pantalla {monitor + 1} de {f.monitores}</button>}
        {compu && compus && compus.length > 1 && <button className="icono-btn con-texto" onClick={() => { setF(null); setError(""); pt.current = null; setPuntero(null); cambiarVista({ s: 1, x: 0, y: 0 }); setCompu(null); }}>
          Otra compu</button>}
      </>}>
      <div className="pc-titulo"><h1>{(compus && compu && (compus.find((c) => c.id === compu) || {}).nombre) || (compu === "segunda" ? "Tu otra compu" : esMac ? "Tu Mac" : "Tu PC")}</h1>
        <div className="sub"><span className={"luz" + (error ? " no" : f && !f.bloqueada && hace <= 3 ? " si" : "")} />
          {reconectando ? "Reconectando…" : error ? `Sin conexión con tu ${esMac ? "Mac" : "PC"} · reintentando` : !f ? "Conectando…" : f.bloqueada ? "Bloqueada" : hace > 3 ? `Hace ${hace} s` : "En vivo"}</div>
      </div>

      {!compu && compus && compus.length > 1 ? (
        <div className="cx-hero"><Cara tam={96} /><h2>¿Cuál quieres ver?</h2><p>Tienes {compus.length} compus prendidas.</p>
          {compus.map((c) => <button key={c.id} className="btn" style={{ marginTop: 10 }} onClick={() => setCompu(c.id)}>{c.nombre || (c.id === "pc" ? "Tu PC" : "Tu otra compu")}{c.id === "pc" ? " · te atiende" : ""}</button>)}</div>
      ) : !compu ? (
        <div className="cx-hero"><Cara tam={96} modo="piensa" /><p>Viendo qué compus tienes prendidas…</p></div>
      ) : error && !f ? (
        <div className="cx-hero"><Cara tam={96} modo={reconectando ? "piensa" : ""} /><h2>Tu {esMac ? "Mac" : "PC"} no contesta</h2><p>{error}</p>
          <p className="pc-nota" style={{ marginTop: 0 }}>Lo vuelvo a intentar solo. También puedes deslizar hacia abajo.</p>
          <button className="btn borde" disabled={reconectando} onClick={reconectar}>{reconectando ? "Reconectando" : "Reintentar"}</button></div>
      ) : (
        <>
          <div ref={marco} className={"pc-marco" + (zoom ? " zoom" : "")} style={{ aspectRatio: f ? `${f.w} / ${f.h}` : "16 / 9" }}>
            <div ref={caja} className={"pc-pantalla " + modo + (anima ? " anima" : "")} style={{ aspectRatio: f ? `${f.w} / ${f.h}` : "16 / 9",
              width: `${vista.s * 100}%`, transform: zoom ? `translate3d(${vista.x}px, ${vista.y}px, 0)` : undefined }}
              onTouchStart={empieza} onTouchMove={mueve} onTouchEnd={suelta} onTouchCancel={() => { if (toque.current) clearTimeout(toque.current.largo); toque.current = null; }}
              onClick={(e) => { if (!("ontouchstart" in window)) tocarEn(sobre(e)); }}>
              {f && <img src={f.img} alt="Tu pantalla" draggable={false} />}
              {f && f.det && zoom && <img className="pc-det" src={f.det.img} alt="" draggable={false} style={{ left: `${f.det.zona[0] * 100}%`,
                top: `${f.det.zona[1] * 100}%`, width: `${(f.det.zona[2] - f.det.zona[0]) * 100}%`, height: `${(f.det.zona[3] - f.det.zona[1]) * 100}%` }} />}
              {modo === "puntero" && f && <div className="pc-flecha" style={{ left: `${px * 100}%`, top: `${py * 100}%` }} />}
              {marca && <div key={marca.k} className="pc-toque" style={{ left: `${marca.x * 100}%`, top: `${marca.y * 100}%` }} />}
              {desde && <div className="pc-desde" style={{ left: `${desde[0] * 100}%`, top: `${desde[1] * 100}%` }} />}
              {f && f.bloqueada && (
                <div className="pc-bloq">
                  <p>Tu PC está bloqueada. Windows no deja que ningún programa escriba el PIN, así que lo pones tú frente a la PC.</p>
                  <button className="btn borde" onClick={() => mandar({ accion: "despertar" })}>Prender la pantalla</button>
                </div>
              )}
            </div>
          </div>

          <div className="pc-barra">
            <div className="seg-ajuste pc-modos">
              <button aria-pressed={modo === "tocar"} onClick={() => setModo("tocar")}>Tocar</button>
              <button aria-pressed={modo === "puntero"} onClick={() => setModo("puntero")}>Puntero</button>
            </div>
            <button className="pc-redondo" onClick={pegarDelCel} aria-label="Pegar lo que copiaste en tu cel"><Ico.pegar /></button>
            <button className="pc-redondo" aria-pressed={zoom} onClick={acercar} aria-label={zoom ? "Alejar" : "Acercar"}><Ico.lupa /></button>
          </div>
          <p className="pc-ayuda">{armado === "arrastrar" ? (desde ? "Toca a dónde lo llevas." : "Toca lo que quieres arrastrar.")
            : armado === "derecho" ? "El siguiente toque es clic derecho." : armado === "doble" ? "El siguiente toque es doble clic."
            : modo === "tocar" ? (zoom ? "Desliza para recorrer la pantalla. Toca para dar clic." : "Toca para dar clic. Mantén el dedo para clic derecho. Con dos dedos acercas.")
            : "Desliza el dedo para mover la flecha morada. Toca para dar clic donde está. Con dos dedos acercas."}</p>

          <div className="grupo">
            <div className="cab"><span>Mouse</span></div>
            <div className="rejilla tres">
              <button aria-pressed={armado === "derecho"} onClick={() => (modo === "puntero" ? mandar({ accion: "derecho", x: px, y: py }) : armar("derecho"))}>Clic derecho</button>
              <button aria-pressed={armado === "doble"} onClick={() => (modo === "puntero" ? mandar({ accion: "doble", x: px, y: py }) : armar("doble"))}>Doble clic</button>
              <button aria-pressed={armado === "arrastrar"} onClick={() => armar("arrastrar")}>Arrastrar</button>
              <button onClick={() => mandar({ accion: "rueda", cantidad: 3 })}>Subir</button>
              <button onClick={() => mandar({ accion: "rueda", cantidad: -3 })}>Bajar</button>
              <button onClick={() => mandar({ accion: "despertar" })}>Prender pantalla</button>
            </div>
          </div>

          <div className="grupo">
            <div className="cab"><span>A tu cel</span></div>
            <div className="rejilla tres">
              <button onClick={async () => {
                avisar("Tomando la captura…");
                try { avisar(String(await api("/app/orden", { texto: "mándame una captura de mi pantalla al cel", desde: "app" }))); }
                catch (e) { avisar(e.message); }
              }}>Mandar una captura al cel</button>
            </div>
            <div className="pie">Te llega a Inicio › Tu buzón, para guardarla o compartirla.</div>
          </div>

          <div className="grupo">
            <div className="cab"><span>Teclado</span></div>
            <div className="pad-h"><button className="btn borde pc-pegar" onClick={pegarDelCel}><Ico.pegar />Pegar lo que copiaste en tu cel</button></div>
            <div className="pc-escribir">
              <input value={texto} onChange={(e) => setTexto(e.target.value)} placeholder="Escribir en tu PC" enterKeyHint="send"
                autoCapitalize="off" autoCorrect="off" onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); escribir(false); } }} />
              <button className="icono-btn con-texto" disabled={!texto} onClick={() => escribir(false)}>Escribir</button>
              <button className="icono-btn con-texto" onClick={() => escribir(true)}>{texto ? "+ Enter" : "Enter"}</button>
            </div>
            <div className="rejilla cuatro">
              {TECLAS.map(([n, k]) => <button key={k} onClick={() => mandar({ accion: "teclas", combo: k })}>{n}</button>)}
            </div>
          </div>
          <p className="pc-nota">En la isla de tu PC sale que la estás usando desde la app. Con la PC bloqueada solo puedes prender la pantalla.</p>
        </>
      )}
      <Hoja abierta={hojaPegar} cerrar={() => setHojaPegar(false)} titulo="Pegar en tu PC">
        <div className="pad-h">
          <p className="pc-ayuda" style={{ textAlign: "left", margin: "0 0 12px" }}>Mantén el dedo en el cuadro y toca <b>Pegar</b>. Se pega en tu PC donde está el cursor.</p>
          <textarea className="pc-pegado" value={pegado} onChange={(e) => setPegado(e.target.value)} rows={5} autoFocus
            placeholder="Mantén el dedo aquí y toca «Pegar»" />
          <button className="btn" style={{ marginTop: 12 }} disabled={!pegado.trim()} onClick={() => { const t = pegado; setHojaPegar(false); setPegado(""); pegarEnPC(t); }}>Pegar en tu PC</button>
        </div>
      </Hoja>
    </Pantalla>
  );
}

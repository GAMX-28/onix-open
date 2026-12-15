import { Component, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { flushSync } from "react-dom";
import { motion, AnimatePresence, useMotionValue, useTransform, animate, usePresence } from "motion/react";
import "./app.css";
import "./ios.css";                            // el diseño de app de iPhone (le gana a app.css)
import { registrarSW, mantenerAvisos } from "./push.js";
import { arrancarNativa } from "./nativa.js";
import "./bloqueo.js";                         // Face ID al abrir (solo en la app de iPhone)
import { Ico, Glifo, ProveedorAviso } from "./ui.jsx";
import { Hoy, Grabaciones, Detalle, Onix, Ajustes, Pin, Caratulas } from "./pantallas.jsx";
import { Analisis } from "./analisis.jsx";
import { AvisoPausa, Reflejo } from "./reflejo.jsx";
import { Walkie, WalkieChat } from "./walkie.jsx";
import { GrupoMiembros } from "./grupos/pantallas.jsx";
import { Mensajes } from "./mensajes/lista.jsx";
import { Hilo } from "./mensajes/hilo.jsx";
import { InfoChat } from "./mensajes/info.jsx";
import { ConectarPin } from "./conectar.jsx";
import { TuPC } from "./pc.jsx";
import { PCyNube } from "./pcnube.jsx";
import { TusCompus, InstalarCompu } from "./compus.jsx";
import { Suscriptores } from "./suscriptores.jsx";
import { Proyectos, ProyectoDetalle } from "./proyectos.jsx";
import { leer, guardar } from "./base.js";
import { PaginaAjuste, useAjustes } from "./ajustes.jsx";
import { Plantillas, PaginaPlantilla } from "./plantillas.jsx";
import { Bienvenida } from "./bienvenida.jsx";
import { TuVida, SeccionVida, SaludInicio } from "./vida.jsx";
import { TareasAutomaticas } from "./pulso.jsx";
import { Seguridad, TusSesiones, Actividad, PaginaSeg, HojaReauth, AvisoDispositivo, OfrecerFaceId, VerificarDispositivo } from "./seguridad.jsx";
import { api, abrirEscritorioNube } from "./base.js";
import { Buscador } from "./buscar.jsx";
import { avisarIr } from "./ir.js";
import { arrancarTeclado } from "./teclado.js";
// la letra de Ónix (la misma de onixpin.com): Plex Sans para todo, Condensed para los números, Mono para el estado del Pin
import "@fontsource/ibm-plex-sans/latin-400.css";
import "@fontsource/ibm-plex-sans/latin-500.css";
import "@fontsource/ibm-plex-sans/latin-600.css";
import "@fontsource/ibm-plex-sans-condensed/latin-600.css";
import "@fontsource/ibm-plex-mono/latin-500.css";
import "./marca.css";                          // la cara de Ónix: va al final y le gana a todo lo demás

// el Pin en la barra: de trazo como los otros íconos (antes era una figura rellena que pesaba más que las demás)
const PinTab = (p) => <svg width="26" height="26" viewBox="0 0 26 26" {...p}><rect x="3.5" y="5.5" width="19" height="15" rx="7.5" fill="none" stroke="currentColor" strokeWidth="1.8" /><circle cx="10" cy="13" r="1.7" fill="currentColor" /><circle cx="16" cy="13" r="1.7" fill="currentColor" /></svg>;
// «Tu vida» solo sale a quien no tiene Pin, en el lugar que deja libre la pestaña del Pin (1 dic 2026; antes ese lugar
// quedaba vacío y la barra tenía cuatro)
const TABS = [["hoy", "Inicio", Ico.hoy], ["grabaciones", "Grabaciones", Ico.grab], ["pin", "Pin", PinTab], ["vida", "Tu vida", Ico.vida],
  ["onix", "Ónix", Ico.onix], ["ajustes", "Ajustes", Ico.ajustes]];

// Si una pantalla truena (un error de React), se queda solo esa con un aviso y un botón para recargar, en vez de dejar
// toda la app en negro (así pasó con el buzón: abría y se cerraba en la PC y en el cel).
class Red extends Component {
  constructor(p) { super(p); this.state = { mal: false }; }
  static getDerivedStateFromError() { return { mal: true }; }
  componentDidCatch(e) { try { console.error("Pantalla que tronó:", e && e.message); } catch (x) { /* nada */ } }
  render() {
    if (!this.state.mal) return this.props.children;
    return <div className="pad-h" style={{ padding: "72px 20px" }}>
      <p className="nota" role="alert">Esta pantalla no cargó bien.</p>
      <div className="botones"><button className="btn" onClick={() => location.reload()}>Recargar</button></div>
    </div>;
  }
}

// Mientras una pantalla entra o sale, las barras de vidrio se vuelven sólidas: en el iPhone el desenfoque de lo que
// pasa por detrás de una capa que se mueve dejaba copias de la pantalla («se duplica al regresar», 2 dic 2026).
let empujes = 0;
function empujando(si) {
  empujes = Math.max(0, empujes + (si ? 1 : -1));
  document.body.classList.toggle("empujando", empujes > 0);
}

// Una pantalla empujada encima (detalle, panel): entra desde la derecha y se regresa deslizando desde el borde.
function Empujada({ children, atras }) {
  // Una sola capa que se mueve (como las pantallas de iOS): «prog» es qué tan afuera está, 1 = fuera a la derecha,
  // 0 = en su lugar. La entrada, el regreso con el botón y el regreso deslizando mueven ese mismo número, así no hay
  // dos animaciones encimadas (antes la capa de adentro se iba y luego la de afuera se volvía a ir: se veía repetido).
  const prog = useMotionValue(1);
  const x = useTransform(prog, (p) => `${p * 100}%`);
  const velo = useTransform(prog, (p) => 0.28 * (1 - p));          // la pantalla de abajo se oscurece un poco
  const inicio = useRef(null);
  const capa = useRef(null);
  const [presente, safeToRemove] = usePresence();
  const yendo = useRef(false);
  const veloRef = useRef(null);
  // Entrar y salir con el botón van por Web Animations (transform y opacity): las corre el compositor, no el hilo de
  // JavaScript. Antes era un resorte de motion que se calculaba cuadro por cuadro en JS y, como la pantalla nueva
  // carga sus datos y su audio justo al abrirse, en el iPhone se trababa a media entrada (lo que se veía como bug).
  // Deslizar con el dedo sí sigue en JS, porque ahí manda el dedo.
  const IOS = "cubic-bezier(.32,.72,0,1)";
  useEffect(() => {
    prog.set(0);
    const el = capa.current, v = veloRef.current;
    const a = el && el.animate([{ transform: "translate3d(100%,0,0)" }, { transform: "translate3d(0,0,0)" }], { duration: 420, easing: IOS });
    const b = v && v.animate([{ opacity: 0 }, { opacity: 0.28 }], { duration: 420, easing: IOS });
    let sigue = !!a;
    const listo = () => { if (sigue) { sigue = false; empujando(false); } };
    if (a) { empujando(true); a.finished.then(listo, listo); }
    return () => { a && a.cancel(); b && b.cancel(); listo(); };
  }, []);
  useEffect(() => {
    if (presente) return;
    if (yendo.current || prog.get() >= 0.999) { safeToRemove(); return; }   // ya se fue deslizando: nada que animar
    const el = capa.current, v = veloRef.current, desde = prog.get() * 100;
    const ops = { duration: 300, easing: "cubic-bezier(.4,0,.6,1)", fill: "forwards" };
    const a = el && el.animate([{ transform: `translate3d(${desde}%,0,0)` }, { transform: "translate3d(100%,0,0)" }], ops);
    v && v.animate([{ opacity: 0.28 * (1 - prog.get()) }, { opacity: 0 }], ops);
    // donde queda al terminar también va en su estilo: si el iPhone suelta la animación un cuadro antes de quitarla, ya
    // no regresa a su lugar (se veía la pantalla repetida un instante al regresar)
    prog.set(1);
    if (a) { empujando(true); const fin = () => { empujando(false); safeToRemove(); }; a.finished.then(fin, fin); } else safeToRemove();
  }, [presente]);
  // mientras deslizas para regresar, la página no se mueve para arriba o abajo (iOS la dejaba rebotar y se veía
  // que «se bajaba tantito»): el gesto se queda solo de lado, con su listener que sí puede frenar el scroll
  useEffect(() => {
    const el = capa.current; if (!el) return;
    const frena = (e) => { if (inicio.current && inicio.current.va) e.preventDefault(); };
    el.addEventListener("touchmove", frena, { passive: false });
    return () => el.removeEventListener("touchmove", frena);
  }, []);
  const ancho = () => window.innerWidth;
  const empieza = (e) => { const t = e.touches[0];
    if (t.clientX < 18 && !e.target.closest(".segmentos, .chips, .riel, .firma-pad")) inicio.current = { x: t.clientX, y: t.clientY, va: null }; };
  const mueve = (e) => {
    if (!inicio.current) return;
    const t = e.touches[0], dx = t.clientX - inicio.current.x, dy = t.clientY - inicio.current.y;
    if (inicio.current.va == null && Math.abs(dx) + Math.abs(dy) > 8) {
      inicio.current.va = Math.abs(dx) > Math.abs(dy);
      if (inicio.current.va) document.body.classList.add("regresando");
    }
    if (inicio.current.va) prog.set(Math.min(1, Math.max(0, dx / ancho())));
  };
  const suelta = () => {
    if (!inicio.current) return;
    const lejos = prog.get() > 0.33; inicio.current = null;
    document.body.classList.remove("regresando");
    if (lejos) { yendo.current = true; animate(prog, 1, { duration: 0.2, ease: "easeOut" }).then(atras); }
    else animate(prog, 0, { type: "spring", damping: 30, stiffness: 400 });
  };
  return (
    <>
      <motion.div ref={veloRef} className="pila velo" style={{ opacity: velo, zIndex: 2, pointerEvents: "none" }} />
      <motion.div ref={capa} className="pila empujada" style={{ x, zIndex: 3, pointerEvents: presente ? "auto" : "none" }}
        onTouchStart={empieza} onTouchMove={mueve} onTouchEnd={suelta} onTouchCancel={suelta}>
        {children}
      </motion.div>
    </>
  );
}

function App() {
  const [tab, setTab] = useState("hoy");   // siempre abre en Inicio
  const [pilas, setPilas] = useState({ hoy: [], grabaciones: [], pin: [], vida: [], onix: [], ajustes: [] });
  const [tick, setTick] = useState(0);
  const { a: aj } = useAjustes();
  const [vistas, setVistas] = useState(() => new Set(["hoy"]));
  const [bienvenida, setBienvenida] = useState(false);
  // desde la bienvenida abriste una página (conectar el Pin, el bot): la bienvenida se esconde y, al regresar de esa
  // página, vuelve a salir en el mismo paso donde ibas
  const [bvDesde, setBvDesde] = useState(null);
  useEffect(() => {
    if (bvDesde && pilas[bvDesde].length === 0) { setBvDesde(null); elegir("hoy"); }
  }, [pilas, bvDesde]);
  const [pedido, setPedido] = useState(null);       // algo que le pides a Ónix desde un atajo de Inicio
  // la píldora «Buscar en Ónix» (Inicio y el Pin): el buscador de toda la app. Se dibuja y se le pone el foco en el mismo toque
  // (flushSync), porque iOS solo saca el teclado si el foco llega dentro del toque
  // (desde el buscador propio de Grabaciones o de Ajustes llega lo que ya escribiste, para no volverlo a escribir)
  const [buscando, setBuscando] = useState(false);
  const [buscarInicial, setBuscarInicial] = useState("");
  const campoBuscar = useRef(null);
  const abrirBuscador = (q) => {
    flushSync(() => { setBuscarInicial(typeof q === "string" ? q : ""); setBuscando(true); });
    if (campoBuscar.current) campoBuscar.current.focus();
  };
  // vienes de onixpin.com/instalar: el instalador para tu compu se abre solo (la galleta dura 15 min y se borra aquí)
  const [instalar, setInstalar] = useState(() => {
    const si = /(^|;\s*)onix_ir=instalar(;|$)/.test(document.cookie) || new URLSearchParams(location.search).has("instalar");
    if (si) document.cookie = "onix_ir=; Path=/; Max-Age=0; SameSite=Lax";
    return si;
  });

  // VoiceOver: lo que queda tapado por una pantalla empujada no se lee ni se toca (inert). Se recalcula cuando
  // entra o sale una pantalla (también al terminar la animación de salida, por eso con MutationObserver).
  useEffect(() => {
    const marcar = () => document.querySelectorAll(".pila[data-tab]").forEach((p) => {
      const hijos = [...p.children].filter((h) => !h.classList.contains("velo"));
      hijos.forEach((h, i) => { const tapada = i < hijos.length - 1; if (h.hasAttribute("inert") !== tapada) h.toggleAttribute("inert", tapada); });
    });
    marcar();
    const mo = new MutationObserver(marcar);
    mo.observe(document.body, { childList: true, subtree: true });
    return () => mo.disconnect();
  }, []);

  // un dispositivo nuevo en la Ónix de un cliente: antes de todo, el código que llegó a su correo
  const [verificar, setVerificar] = useState(null);
  useEffect(() => {
    api("/app/dispositivo", { accion: "estado" }).then((x) => { if (x && x.pendiente) { window.__onixVerificando = true; setVerificar(x); } }).catch(() => {});
    const pedirla = () => setVerificar((v) => v || true);
    document.addEventListener("onix-verificar", pedirla);
    return () => document.removeEventListener("onix-verificar", pedirla);
  }, []);

  // la primera vez (o si la vuelves a pedir en Ajustes): la bienvenida
  useEffect(() => {
    api("/app/ajustes").then((x) => { if (x && x.bienvenida_hecha === false) setBienvenida(true); }).catch(() => {});
    const abrirla = () => setBienvenida(true);
    document.addEventListener("onix-bienvenida", abrirla);
    return () => document.removeEventListener("onix-bienvenida", abrirla);
  }, []);

  // al regresar a la app (o al volver a tener red) todo se vuelve a pedir solo
  useEffect(() => {
    let antes = Date.now();
    // al regresar de otra app (agregar un Atajo, Safari) iOS a veces deja la app en blanco hasta que tocas algo:
    // se le pide que la vuelva a pintar
    const repintar = () => {
      const raiz = document.getElementById("root"); if (!raiz) return;
      raiz.style.transform = "translateZ(0)";
      requestAnimationFrame(() => requestAnimationFrame(() => { raiz.style.transform = ""; window.scrollTo(0, 0); }));
    };
    const vuelve = () => {
      if (!document.hidden) { repintar(); if (Date.now() - antes > 1500) setTick((t) => t + 1); }
      if (document.hidden) antes = Date.now();
    };
    const red = () => { repintar(); setTick((t) => t + 1); };
    window.addEventListener("focus", repintar);
    document.addEventListener("visibilitychange", vuelve);
    window.addEventListener("pageshow", red);
    window.addEventListener("online", red);
    const cada = setInterval(() => !document.hidden && setTick((t) => t + 1), 60000);
    return () => { document.removeEventListener("visibilitychange", vuelve); window.removeEventListener("pageshow", red); window.removeEventListener("online", red);
      window.removeEventListener("focus", repintar); clearInterval(cada); };
  }, []);

  // si un arrastre de carátulas se corta a la mitad, que nunca se quede trabado el deslizar de toda la app
  useEffect(() => {
    const suelta = () => setTimeout(() => document.body.classList.remove("arrastrando"), 80);
    window.addEventListener("pointerup", suelta); window.addEventListener("touchend", suelta); window.addEventListener("pointercancel", suelta);
    return () => { window.removeEventListener("pointerup", suelta); window.removeEventListener("touchend", suelta); window.removeEventListener("pointercancel", suelta); };
  }, []);

  // el teclado (medirlo y que nunca tape lo que escribes) vive en teclado.js. Al cerrarlo, si iOS dejó la vista
  // encogida o recorrida, se acomoda; solo entonces (antes se escondía y volvía a enseñar todo en cada cambio de caja
  // y la app se sentía trabada)
  useEffect(() => {
    arrancarTeclado();
    const raiz = document.getElementById("root");
    const fuera = () => setTimeout(() => {
      if (document.body.classList.contains("con-teclado")) return;
      if (window.scrollY > 0) window.scrollTo(0, 0);
      if (raiz.getBoundingClientRect().height < window.innerHeight - 4) { raiz.style.display = "none"; void raiz.offsetHeight; raiz.style.display = ""; }
    }, 250);
    document.addEventListener("focusout", fuera);
    return () => document.removeEventListener("focusout", fuera);
  }, []);

  const elegir = (k) => {
    if (k === tab) {                      // tocar la pestaña activa: si hay pantallas encima regresa, si no, sube hasta arriba
      if (pilas[k].length) { setPilas((p) => ({ ...p, [k]: [] })); return; }
      const d = document.querySelector(`.pila[data-tab="${k}"] > .pantalla > .desliza`);
      // ya estaba hasta arriba: la vuelve a cargar (como jalar hacia abajo)
      if (d && d.scrollTop > 4) d.scrollTo({ top: 0, behavior: "smooth" });
      else document.dispatchEvent(new CustomEvent("onix-recargar", { detail: k }));
      return;
    }
    setTab(k); setVistas((v) => new Set(v).add(k));
  };
  // doble toque: la segunda vez no abre otra pantalla igual encima. Solo frena la MISMA pantalla: antes frenaba
  // cualquier toque en el medio segundo siguiente y a veces había que picarle dos o tres veces.
  const ultimoAbrir = useRef({ t: 0, llave: "" });
  const abrir = (k) => (pant) => {
    const ahora = Date.now(), llave = `${k}|${pant.que}|${pant.id || ""}`;
    if (ultimoAbrir.current.llave === llave && ahora - ultimoAbrir.current.t < 600) return;
    ultimoAbrir.current = { t: ahora, llave };
    setPilas((p) => {
      const arriba = p[k][p[k].length - 1];
      if (arriba && arriba.que === pant.que && arriba.id === pant.id) return p;   // (ajustes: id = la página)
      return { ...p, [k]: [...p[k], { ...pant, llave: ahora }] };
    });
  };
  // un atajo de Inicio que es pregunta (resumen del día, clima): se va a la plática de Ónix y se manda solo
  // texto: la instrucción completa para Ónix; ver: lo que sale en tu globo del chat (sin lo técnico). Sin ver, sale el texto
  const pedir = (texto, archivo, ver) => { setPedido({ texto, archivo, ver, k: Date.now() }); elegir("onix"); };
  const atras = (k) => () => setPilas((p) => ({ ...p, [k]: p[k].slice(0, -1) }));
  // a dónde lleva un resultado del buscador (indice.js): la pestaña con sus pantallas encima en orden (así «Atrás»
  // regresa por el camino de siempre), una parte de Inicio (ancla) o una acción
  const irA = (d) => {
    if (!d) return;
    if (d.accion === "pedir") { pedir(d.texto); return; }
    if (d.accion === "nube") { abrirEscritorioNube(); return; }
    if (d.accion === "link") { window.open(d.url, "_blank"); return; }
    if (d.accion === "bienvenida") { document.dispatchEvent(new Event("onix-bienvenida")); return; }
    let k = d.tab || "hoy", pila = d.pila || [];
    const ahora = Date.now();
    // sin Pin, Tu vida tiene su pestaña: lo de Tu vida se abre ahí y no encima de Inicio
    if (sinPin && k === "hoy" && pila[0] && pila[0].que === "vida") { k = "vida"; pila = pila.slice(1); }
    setTab(k); setVistas((v) => new Set(v).add(k));
    setPilas((p) => ({ ...p, [k]: pila.map((x, i) => ({ ...x, llave: ahora + i })) }));
    if (d.accion || d.buscar) avisarIr(d);
    if (d.ancla) setTimeout(() => {
      const el = document.querySelector(`.pila[data-tab="${k}"] [data-ancla="${d.ancla}"]`);
      const quieto = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      if (el) el.scrollIntoView({ block: "start", behavior: quieto ? "auto" : "smooth" });
    }, 120);
  };

  // la notificación de una versión nueva abre /#actualizar: va directo a Ajustes › Actualización de software, donde
  // está el botón (antes abría Inicio y el aviso con «Actualizar ahora» quedaba hasta abajo, o ni salía si te
  // atendía otra compu)
  useEffect(() => {
    const ir = () => {
      if (/^#aviso-/.test(location.hash)) { setTab("hoy"); setVistas((v) => new Set(v).add("hoy")); return; }   // el aviso está en Inicio (lo abre Avisos)
      // un aviso de Mensajes (nube/avisos_mensajes.py): «#mensajes=a:<amigo>» o «#mensajes=g:<grupo>» abre ese chat
      const mj = /^#mensajes(?:=([ag]):([A-Za-z0-9_-]{6,40}))?$/.exec(location.hash);
      if (mj) {
        history.replaceState(null, "", location.pathname + location.search);
        const t = Date.now(), pila = [{ que: "mensajes", llave: t }];
        if (mj[1]) pila.push({ que: "mensajes_chat", id: `${mj[1]}:${mj[2]}`, tipo: mj[1] === "a" ? "amigo" : "grupo", chat: mj[2], llave: t + 1 });
        setTab("hoy"); setVistas((v) => new Set(v).add("hoy"));
        setPilas((p) => ({ ...p, hoy: pila }));
        return;
      }
      if (location.hash !== "#actualizar") return;
      history.replaceState(null, "", location.pathname + location.search);
      setTab("ajustes"); setVistas((v) => new Set(v).add("ajustes"));
      setPilas((p) => ({ ...p, ajustes: [{ que: "ajuste", id: "actualizar", titulo: "Actualización de software", llave: Date.now() }] }));
    };
    ir();
    window.addEventListener("hashchange", ir);
    return () => window.removeEventListener("hashchange", ir);
  }, []);

  // un cliente sin Pin (no lo prendió en la bienvenida ni en Ajustes › Lo que usas) no ve su pestaña: en su lugar, Tu vida
  const sinPin = !!(aj && aj.cliente && aj.pin_activo === false);
  const raizDe = (k) => {
    if (k === "hoy") return <Hoy abrir={abrir(k)} tick={tick} pedir={pedir} buscar={abrirBuscador} />;
    if (k === "grabaciones") return <Grabaciones abrir={abrir(k)} tick={tick} buscar={abrirBuscador} />;
    if (k === "onix") return <Onix abrir={abrir(k)} pedido={pedido} />;
    if (k === "pin") return <Pin tick={tick} abrir={abrir(k)} buscar={abrirBuscador} />;
    if (k === "vida") return <TuVida abrir={abrir(k)} />;
    return <Ajustes abrir={abrir(k)} pedir={pedir} buscar={abrirBuscador} />;
  };
  const empujada = (k, p) => p.que === "detalle"
    ? <Detalle id={p.id} en={p.en} titulo={p.titulo} atras={atras(k)} tick={tick} abrir={abrir(k)} />
    : p.que === "walkie" ? <Walkie abrir={abrir(k)} atras={atras(k)} />
    : p.que === "walkie_chat" ? <WalkieChat id={p.id} titulo={p.titulo} color={p.color} atras={atras(k)} />
    : p.que === "mensajes" ? <Mensajes abrir={abrir(k)} atras={atras(k)} nuevo={p.nuevo} de={k === "hoy" ? "Inicio" : k === "pin" ? "Pin" : "Atrás"} />
    : p.que === "mensajes_chat" ? <Hilo tipo={p.tipo} chat={p.chat} titulo={p.titulo} invitar={p.invitar} abrir={abrir(k)} atras={atras(k)} />
    : p.que === "mensajes_info" ? <InfoChat tipo={p.tipo} chat={p.chat} titulo={p.titulo} verificar={p.verificar} abrir={abrir(k)} atras={atras(k)} />
    // un grupo abierto desde un enlace viejo (el Walkie, la lupa): el mismo hilo de Mensajes
    : p.que === "grupo" ? <Hilo tipo="grupo" chat={p.id} titulo={p.titulo} invitar={p.invitar} abrir={abrir(k)} atras={atras(k)} de="Atrás" />
    : p.que === "grupo_miembros" ? <GrupoMiembros id={p.id} atras={atras(k)} />
    : p.que === "conectar_pin" ? <ConectarPin atras={atras(k)} puesto={p.puesto} />
    : p.que === "pc" ? <TuPC atras={atras(k)} de={p.de} />
    : p.que === "pc_nube" ? <PCyNube atras={atras(k)} de={p.de} />
    : p.que === "compus" ? <TusCompus atras={atras(k)} de={p.de} />
    : p.que === "suscriptores" ? <Suscriptores atras={atras(k)} de={p.de} />
    : p.que === "proyectos" ? <Proyectos atras={atras(k)} abrir={abrir(k)} nuevo={p.nuevo} />
    : p.que === "proyecto" ? <ProyectoDetalle id={p.id} compu={p.compu} titulo={p.titulo} atras={atras(k)} />
    : p.que === "vida" ? <TuVida abrir={abrir(k)} atras={atras(k)} de={k === "ajustes" ? "Ajustes" : "Inicio"} />
    : p.que === "vida_sec" ? <SeccionVida id={p.id} titulo={p.titulo} abrir={abrir(k)} atras={atras(k)} pedir={pedir} de={p.de} />
    : p.que === "salud" ? <SaludInicio abrir={abrir(k)} atras={atras(k)} de={p.de || "Inicio"} />
    : p.que === "tareas" ? <TareasAutomaticas atras={atras(k)} de={k === "hoy" ? "Inicio" : "Ajustes"} />
    : p.que === "seguridad" ? <PaginaSeg titulo="Seguridad" atras={atras(k)}><Seguridad abrir={abrir(k)} /></PaginaSeg>
    : p.que === "sesiones" ? <PaginaSeg titulo="Tus sesiones" de="Seguridad" atras={atras(k)}><TusSesiones /></PaginaSeg>
    : p.que === "actividad" ? <PaginaSeg titulo="Historial de tu cuenta" de="Seguridad" atras={atras(k)}><Actividad /></PaginaSeg>
    : p.que === "caratulas" ? <Caratulas atras={atras(k)} />
    : p.que === "plantillas" ? <Plantillas abrir={abrir(k)} atras={atras(k)} />
    : p.que === "plantilla" ? <PaginaPlantilla id={p.id} borrador={p.borrador} atras={atras(k)} />
    : p.que === "ajuste" ? <PaginaAjuste id={p.id} titulo={p.titulo} de={p.de} resaltar={p.resaltar} atras={atras(k)} /> 
    : p.que === "reflejo" ? <Reflejo atras={atras(k)} abrir={abrir(k)} pedir={pedir} /> : <Analisis atras={atras(k)} abrir={abrir(k)} />;

  return (
    <>
      {TABS.map(([k]) => vistas.has(k) && (
        <div key={k} data-tab={k} className="pila" style={{ visibility: k === tab ? "visible" : "hidden", zIndex: k === tab ? 1 : 0 }}>
          <Red>{raizDe(k)}</Red>
          <AnimatePresence>
            {pilas[k].map((p) => <Empujada key={p.llave} atras={atras(k)}><Red>{empujada(k, p)}</Red></Empujada>)}
          </AnimatePresence>
        </div>
      ))}
      {verificar && <VerificarDispositivo inicial={verificar === true ? null : verificar} listo={() => { setVerificar(null); location.reload(); }} />}
      <InstalarCompu titulo="Ónix en tu compu" abierta={instalar} cerrar={() => setInstalar(false)} />
      <Buscador abierto={buscando} inicial={buscarInicial} cerrar={() => setBuscando(false)} ir={irA} pedir={pedir} campo={campoBuscar} />
      <HojaReauth />
      <AvisoDispositivo />
      <AvisoPausa />
      {!bienvenida && <OfrecerFaceId />}
      {bienvenida && <Bienvenida cerrar={() => { setBienvenida(false); setBvDesde(null); setTick((t) => t + 1); }} oculta={!!bvDesde}
        abrir={(pant) => { const k = pant.que === "conectar_pin" ? "pin" : "ajustes"; elegir(k); abrir(k)(pant); setBvDesde(k); }} />}
      <nav className="tabs">
        {TABS.filter(([k]) => (k !== "pin" || !sinPin || tab === "pin") && (k !== "vida" || sinPin || tab === "vida")).map(([k, n, I]) => (
          <button key={k} className={"tab-" + k} aria-current={k === tab ? "page" : undefined} onClick={() => elegir(k)}><I /><span>{n}</span></button>
        ))}
      </nav>
    </>
  );
}

// escribiendo en cualquier caja: se esconde la barra de abajo (en la app de inicio iOS encoge la página con el
// teclado y la barra quedaba flotando encima de él, cortada)
// (una caja de solo lectura no abre el teclado: no cuenta)
const esCaja = (el) => el && !el.readOnly && !el.disabled && (el.tagName === "TEXTAREA" ||
  (el.tagName === "INPUT" && !/^(checkbox|radio|range|button|submit|file|color)$/i.test(el.type || "")) || el.isContentEditable);
const yaNoEscribe = () => { if (!esCaja(document.activeElement)) document.body.classList.remove("escribiendo"); };
document.addEventListener("focusin", (e) => { if (esCaja(e.target)) document.body.classList.add("escribiendo"); });
document.addEventListener("focusout", () => setTimeout(yaNoEscribe, 60));
// red de seguridad: si una caja desapareció con el foco (iOS no avisa «focusout»), la barra se quedaba escondida
// hasta cerrar la app. Cualquier toque, o volver a la app, la regresa si ya no estás escribiendo.
document.addEventListener("pointerdown", () => { if (document.body.classList.contains("escribiendo")) setTimeout(yaNoEscribe, 120); }, true);
document.addEventListener("visibilitychange", () => { if (!document.hidden) yaNoEscribe(); });
window.addEventListener("pageshow", yaNoEscribe);

createRoot(document.getElementById("root")).render(<ProveedorAviso><App /></ProveedorAviso>);
// el service worker solo sirve para los avisos del teléfono: la app sigue bajando del servidor como siempre
registrarSW();
arrancarNativa();
// los avisos del cel vienen prendidos: se anotan solos al abrir la app y cada que regresas a ella
mantenerAvisos();
document.addEventListener("visibilitychange", () => { if (!document.hidden) mantenerAvisos(); });

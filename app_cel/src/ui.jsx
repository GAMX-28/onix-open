import { useEffect, useRef, useState, createContext, useContext } from "react";
import { createPortal } from "react-dom";
import { PIN_SIN, PIN_CON } from "./pin3d.js";
import { motion, AnimatePresence, useDragControls, useReducedMotion, useMotionValue, useTransform, animate } from "motion/react";

// ------------------------------------------------------------ los ojos de Ónix (la única pieza con personalidad)
export function Ojos({ tam = 64, modo = "", color = "var(--tinta)", x, y, sep: sepRel = 0.56, grosor = 0.2 }) {
  const [parpadea, setP] = useState(false);
  const quieto = useReducedMotion();
  const piensa = modo === "piensa";
  useEffect(() => {
    if (modo && !piensa) return;
    // pensando también parpadea, más seguido: así se ve vivo y nunca congelado
    const id = setInterval(() => { setP(true); setTimeout(() => setP(false), 130); }, piensa ? 2600 + Math.random() * 900 : 4200 + Math.random() * 1500);
    return () => clearInterval(id);
  }, [modo]);
  const w = tam * grosor, h = tam * grosor, sep = tam * sepRel;   // puntos redondos, como los ojos del Pin
  // pensando: los mismos puntos redondos (antes se aplastaban y se veían estirados), solo miran despacio a los lados
  const alto = parpadea ? h * 0.12 : h;
  const d = tam * 0.05;                                    // cuánto se mueven los ojos al «buscar»
  // pensando: miran a un lado, al otro y hacia arriba, como quien busca la respuesta (en bucle, con CSS: no se traba)
  return (
    <svg x={x} y={y} width={tam} height={tam} viewBox={`0 0 ${tam} ${tam}`} aria-hidden="true">
      <g className={piensa && !quieto ? "ojos-buscan" : undefined} style={piensa && !quieto ? { "--d": d + "px" } : undefined}>
        {[-1, 1].map((k) => (
          <motion.rect key={k} fill={color} width={w} rx={w / 2}
            x={tam / 2 + (k * sep) / 2 - w / 2}
            initial={{ height: h, y: (tam - h) / 2 }}
            animate={{ height: alto, y: (tam - alto) / 2, opacity: piensa && quieto ? [1, 0.45, 1] : 1 }}
            transition={piensa && quieto ? { opacity: { duration: 1.4, repeat: Infinity }, default: { duration: 0.3 } }
              : { duration: parpadea ? 0.07 : 0.35, ease: [0.3, 0.7, 0.2, 1] }} />
        ))}
      </g>
    </svg>
  );
}

// Ónix de frente: la misma gomita de la isla de la PC (domo arriba que se angosta, base más ancha y plana), en
// vidrio negro con borde y los ojos de punto lila del logo, y su coronita a la derecha.
export function gomita(cx, cy, rx, ry, pasos = 120) {
  let d = "";
  for (let k = 0; k <= pasos; k++) {
    const a = (k / pasos) * Math.PI * 2, c = Math.cos(a), s = Math.sin(a), abajo = s > 0;
    const nx = abajo ? 2.9 : 2.3, ny = abajo ? 3.3 : 2.05;           // arriba redondo, abajo más plano
    const angosto = abajo ? 1 : 1 - 0.13 * Math.pow(-s, 1.4);        // se angosta hacia arriba
    const x = cx + rx * Math.sign(c) * Math.pow(Math.abs(c), 2 / nx) * angosto;
    const y = cy + ry * Math.sign(s) * Math.pow(Math.abs(s), 2 / ny);
    d += (k ? "L" : "M") + x.toFixed(2) + " " + y.toFixed(2);
  }
  return d + "Z";
}

// El Pin en tres dibujos que comparten la misma silueta y los mismos ojos (como hacen las marcas con personaje:
// un héroe con brillo, una marca plana y un glifo de un color):
// · real: el render 3D del Pin de verdad, solo grande (la pantalla del Pin y conectarlo). Encima van sus ojos.
// · marca (lo de siempre): vector plano, cuerpo casi negro con un filo de luz arriba y los ojos lila con su brillo.
// · Glifo (más abajo): la silueta de un solo color con los ojos calados, para la barra de pestañas.
const PROP = { alto: 884 / 1015, corona: 69 / 1015, ojosY: 0.511, sep: 0.211 };
export function Cara({ tam = 64, modo = "", corona = true, muescas = false, valor = 0, ojo, real = false }) {
  const prendidas = Math.round(Math.max(0, Math.min(1, valor)) * 12);
  const senal = muescas && (
    <span className="senal-fila" role="img" aria-label="Señal del Pin">
      {Array.from({ length: 12 }).map((_, k) => <i key={k} className={k < prendidas ? "on" : ""} />)}
    </span>
  );
  // la marca ahora es solo los ojos (como el ícono de la app): negros en claro, blancos en oscuro; con color si es
  // un amigo del walkie. El cuerpo del Pin solo sale cuando de verdad es el Pin («real»).
  if (!real) return <span style={{ display: "inline-grid", justifyItems: "center", gap: tam * 0.08, flex: "none" }}>
    <svg width={tam} height={tam * 0.42} viewBox={`0 ${tam * 0.29} ${tam} ${tam * 0.42}`} aria-hidden="true" style={{ display: "block", overflow: "visible" }}>
      <Ojos tam={tam} modo={modo} color={ojo || "var(--tinta)"} x={0} y={0} sep={0.5} grosor={0.22} />
    </svg>{senal}</span>;
  const W = tam, H = W * PROP.alto, lado = corona ? W * PROP.corona : 0, ancho = W + lado * 2;
  const ojos = (W * PROP.sep) / 0.56;                     // Ojos pone sus puntos a 0.56 de su tamaño
  return (
    <span style={{ display: "inline-grid", justifyItems: "center", gap: tam * 0.08, flex: "none" }}>
      <span className="cara3d" style={{ width: ancho, height: H }}>
        <img src={corona ? PIN_CON : PIN_SIN} alt="" draggable={false} />
        <svg width={ancho} height={H} viewBox={`0 0 ${ancho} ${H}`} aria-hidden="true"
          style={{ filter: `drop-shadow(0 0 ${Math.max(1, tam * 0.025)}px rgba(230,231,226,.45))` }}>
          <Ojos tam={ojos} modo={modo} color={ojo || "var(--ojo)"} x={ancho / 2 - ojos / 2} y={H * PROP.ojosY - ojos / 2} />
        </svg>
      </span>
      {senal}
    </span>
  );
}

// la marca plana: se ve igual de limpia de 24 a 120 px (sin reflejos que a ese tamaño ya son ruido)
export function Marca({ tam = 64, modo = "", corona = true, ojo }) {
  const W = tam, H = W * 0.87, conCorona = corona && W >= 40, lado = conCorona ? W * 0.06 : 0, ancho = W + lado * 2;
  const cx = ancho / 2, cy = H / 2;
  const ojos = (W * 0.31) / 0.56;                         // ojos más grandes que en el Pin real: a este tamaño son la marca
  const id = useRef("m" + Math.random().toString(36).slice(2, 8)).current;
  const borde = Math.max(0.6, W * 0.012);
  return (
    <svg className="marca" width={ancho} height={H} viewBox={`0 0 ${ancho} ${H}`} aria-hidden="true" style={{ display: "block", overflow: "visible", flex: "none" }}>
      <defs>
        <linearGradient id={id + "c"} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#24222B" /><stop offset="0.55" stopColor="#121016" /><stop offset="1" stopColor="#0B0A0E" />
        </linearGradient>
        <linearGradient id={id + "b"} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#fff" stopOpacity="0.16" /><stop offset="0.3" stopColor="#fff" stopOpacity="0" />
        </linearGradient>
      </defs>
      {conCorona && <rect x={cx + W / 2 - W * 0.012} y={cy - H * 0.1} width={lado * 0.85} height={H * 0.2} rx={W * 0.018} fill="#2E2C35" />}
      <path d={gomita(cx, cy, W / 2, H / 2)} fill={`url(#${id}c)`} />
      <path d={gomita(cx, cy, W / 2, H / 2)} fill={`url(#${id}b)`} />
      <path d={gomita(cx, cy, W / 2 - borde / 2, H / 2 - borde / 2)} fill="none" stroke="#fff" strokeOpacity="0.09" strokeWidth={borde} />
      <g style={{ filter: `drop-shadow(0 0 ${Math.max(0.8, W * 0.03)}px rgba(230,231,226,.4))` }}>
        <Ojos tam={ojos} modo={modo} color={ojo || "var(--ojo)"} x={cx - ojos / 2} y={H * 0.48 - ojos / 2} />
      </g>
    </svg>
  );
}

// ------------------------------------------------------------ íconos (trazos al estilo SF Symbols)
const tr = { fill: "none", stroke: "currentColor", strokeWidth: 1.8, strokeLinecap: "round", strokeLinejoin: "round" };
export const Ico = {
  telefono: (p) => <svg width="26" height="26" viewBox="0 0 26 26" {...p}><path d="M8.2 4.5h-2a1.7 1.7 0 0 0-1.7 1.9C5.4 14.6 11.4 20.6 19.6 21.5a1.7 1.7 0 0 0 1.9-1.7v-2a1.3 1.3 0 0 0-1-1.3l-3.2-.8a1.3 1.3 0 0 0-1.3.4l-1.3 1.4a12 12 0 0 1-5.2-5.2l1.4-1.3a1.3 1.3 0 0 0 .4-1.3l-.8-3.2a1.3 1.3 0 0 0-1.3-1z" {...tr} /></svg>,
  hoy: (p) => <svg width="26" height="26" viewBox="0 0 26 26" {...p}><path d="M4.5 11.5 13 4.5l8.5 7V21a1 1 0 0 1-1 1h-4.8v-6h-5.4v6H5.5a1 1 0 0 1-1-1z" {...tr} /></svg>,
  pegar: (p) => <svg width="20" height="20" viewBox="0 0 26 26" {...p}><rect x="6" y="5.5" width="14" height="17" rx="2.2" {...tr} /><path d="M10 5.5V4.8A1.3 1.3 0 0 1 11.3 3.5h3.4A1.3 1.3 0 0 1 16 4.8v.7M10 12h6M10 16h4" {...tr} /></svg>,
  // Tu vida en la barra de abajo (solo a quien no tiene Pin): una persona, del mismo trazo que las otras pestañas
  vida: (p) => <svg width="26" height="26" viewBox="0 0 26 26" {...p}><circle cx="13" cy="9" r="3.6" {...tr} /><path d="M5.5 21.5c.9-4.2 3.9-6.4 7.5-6.4s6.6 2.2 7.5 6.4" {...tr} /></svg>,
  grab: (p) => <svg width="26" height="26" viewBox="0 0 26 26" {...p}><path d="M4 11v4M8.5 7v12M13 4v18M17.5 8v10M22 11v4" {...tr} /></svg>,
  onix: (p) => <svg width="26" height="26" viewBox="0 0 26 26" {...p}><path d="M5 6.5h16a1.5 1.5 0 0 1 1.5 1.5v9a1.5 1.5 0 0 1-1.5 1.5h-9.5L7 22v-3.5H5A1.5 1.5 0 0 1 3.5 17V8A1.5 1.5 0 0 1 5 6.5z" {...tr} /></svg>,
  ajustes: (p) => <svg width="26" height="26" viewBox="0 0 26 26" {...p}><circle cx="13" cy="13" r="3.2" {...tr} /><path d="M13 3.5v2.6M13 19.9v2.6M22.5 13h-2.6M6.1 13H3.5M19.7 6.3l-1.8 1.8M8.1 17.9l-1.8 1.8M19.7 19.7l-1.8-1.8M8.1 8.1 6.3 6.3" {...tr} /></svg>,
  chevD: () => <svg width="8" height="14" viewBox="0 0 8 14"><path d="M1.5 1.5 6.5 7l-5 5.5" {...tr} strokeWidth="2" /></svg>,
  chevI: () => <svg width="12" height="21" viewBox="0 0 12 21"><path d="M10 2 2 10.5 10 19" {...tr} strokeWidth="2.6" /></svg>,
  abajo: (p) => <svg width="12" height="12" viewBox="0 0 12 12" {...p}><path d="m2.5 4.5 3.5 3.5 3.5-3.5" {...tr} /></svg>,
  candado: (p) => <svg width="18" height="18" viewBox="0 0 18 18" {...p}><rect x="3.5" y="8" width="11" height="7.5" rx="1.8" {...tr} /><path d="M6 8V5.8a3 3 0 0 1 6 0V8" {...tr} /></svg>,
  mas: () => <svg width="22" height="22" viewBox="0 0 22 22"><circle cx="5" cy="11" r="1.8" fill="currentColor" /><circle cx="11" cy="11" r="1.8" fill="currentColor" /><circle cx="17" cy="11" r="1.8" fill="currentColor" /></svg>,
  lupa: () => <svg width="16" height="16" viewBox="0 0 16 16"><circle cx="7" cy="7" r="5" {...tr} /><path d="m11 11 3.5 3.5" {...tr} /></svg>,
  buscar: () => <svg width="22" height="22" viewBox="0 0 22 22"><circle cx="9.5" cy="9.5" r="6" {...tr} /><path d="m14 14 5 5" {...tr} /></svg>,   // la lupa de «Buscar en Ónix»
  x: () => <svg width="16" height="16" viewBox="0 0 16 16"><path d="m4 4 8 8M12 4l-8 8" {...tr} /></svg>,
  subir: () => <svg width="16" height="16" viewBox="0 0 16 16"><path d="M8 13V3M3.5 7.5 8 3l4.5 4.5" {...tr} strokeWidth="2.2" /></svg>,
  clip: () => <svg width="20" height="20" viewBox="0 0 20 20"><path d="M10 4v12M4 10h12" {...tr} strokeWidth="2" /></svg>,
  play: () => <svg width="16" height="18" viewBox="0 0 16 18"><path d="M3 1.8v14.4L15 9z" fill="currentColor" /></svg>,
  pausa: () => <svg width="16" height="18" viewBox="0 0 16 18"><rect x="2" y="2" width="4.2" height="14" rx="1.2" fill="currentColor" /><rect x="9.8" y="2" width="4.2" height="14" rx="1.2" fill="currentColor" /></svg>,
  atras15: () => <svg width="24" height="24" viewBox="0 0 24 24"><path d="M5 12a7 7 0 1 0 2.1-5M5 4v3.5h3.5" {...tr} /><text x="12" y="15.2" textAnchor="middle" fontSize="7" fontWeight="700" fill="currentColor" fontFamily="-apple-system">15</text></svg>,
  adel15: () => <svg width="24" height="24" viewBox="0 0 24 24"><path d="M19 12a7 7 0 1 1-2.1-5M19 4v3.5h-3.5" {...tr} /><text x="12" y="15.2" textAnchor="middle" fontSize="7" fontWeight="700" fill="currentColor" fontFamily="-apple-system">15</text></svg>,
  pc: () => <svg width="18" height="18" viewBox="0 0 18 18"><rect x="2" y="3" width="14" height="9.5" rx="1.6" {...tr} /><path d="M6 15.5h6M9 12.5v3" {...tr} /></svg>,
  pin: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M14.40 9.40L14.36 11.00L14.25 11.82L14.07 12.47L13.81 13.01L13.49 13.47L13.08 13.86L12.60 14.18L12.04 14.44L11.40 14.64L10.64 14.79L9.72 14.87L8.20 14.90L6.68 14.87L5.76 14.79L5.00 14.64L4.36 14.44L3.80 14.18L3.32 13.86L2.91 13.47L2.59 13.01L2.33 12.47L2.15 11.82L2.04 11.00L2.00 9.40L2.09 8.65L2.30 7.93L2.61 7.25L3.00 6.60L3.46 6.01L3.98 5.48L4.55 5.01L5.17 4.62L5.82 4.31L6.52 4.08L7.28 3.95L8.20 3.90L9.12 3.95L9.88 4.08L10.58 4.31L11.23 4.62L11.85 5.01L12.42 5.48L12.94 6.01L13.40 6.60L13.79 7.25L14.10 7.93L14.31 8.65Z" {...tr} /><path d="M14.4 7.9h1.5v3h-1.5" {...tr} /></svg>,
  nube: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M5.5 14h7.2a3.3 3.3 0 0 0 .4-6.6A4.6 4.6 0 0 0 4.3 8.6 2.8 2.8 0 0 0 5.5 14z" {...tr} /></svg>,
  tele: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M15.5 3 2.5 8.2l4.4 1.6 1.6 4.7 2.4-3 3.4 2.5z" {...tr} /></svg>,
  walkie: () => <svg width="18" height="18" viewBox="0 0 18 18"><rect x="4.5" y="5" width="9" height="11" rx="2.2" {...tr} /><path d="M11.5 5V1.8M7 8.2h4M7 10.6h4" {...tr} /></svg>,
  caratulas: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M15.00 9.40L14.96 11.06L14.85 11.91L14.66 12.58L14.40 13.14L14.06 13.62L13.64 14.02L13.14 14.35L12.57 14.62L11.90 14.83L11.12 14.98L10.17 15.07L8.60 15.10L7.03 15.07L6.08 14.98L5.30 14.83L4.63 14.62L4.06 14.35L3.56 14.02L3.14 13.62L2.80 13.14L2.54 12.58L2.35 11.91L2.24 11.06L2.20 9.40L2.30 8.62L2.51 7.88L2.83 7.17L3.23 6.50L3.71 5.89L4.24 5.34L4.83 4.85L5.47 4.45L6.15 4.12L6.87 3.89L7.65 3.75L8.60 3.70L9.55 3.75L10.33 3.89L11.05 4.12L11.73 4.45L12.37 4.85L12.96 5.34L13.49 5.89L13.97 6.50L14.37 7.17L14.69 7.88L14.90 8.62Z" {...tr} /><circle cx="6.6" cy="9.6" r="1" fill="currentColor" /><circle cx="10.6" cy="9.6" r="1" fill="currentColor" /></svg>,
  agarrar: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M4 6h10M4 9h10M4 12h10" {...tr} /></svg>,
  rutinas: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M3 5h8M3 9h12M3 13h6" {...tr} /><path d="m13 3 2 2-2 2" {...tr} /></svg>,
  timer: () => <svg width="18" height="18" viewBox="0 0 18 18"><circle cx="9" cy="10.4" r="5.6" {...tr} /><path d="M9 10.4V7.6M7.2 2.2h3.6M9 2.2v2.6M13.6 5.4l1-1" {...tr} /></svg>,
  dia: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M2 14h14M4.8 14a4.2 4.2 0 0 1 8.4 0M9 3.5v2.2M3.6 6.6l1.5 1.5M14.4 6.6l-1.5 1.5" {...tr} /></svg>,
  clima: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M6.6 2.6v1.3M2.6 6.6h1.3M3.8 3.8l.9.9M9.4 3.8l-.9.9M4.5 8.6a2.6 2.6 0 0 1 4.6-2.5" {...tr} /><path d="M7 15.4h6.7a2.6 2.6 0 0 0 .3-5.2 3.7 3.7 0 0 0-7 1.1A2.1 2.1 0 0 0 7 15.4z" {...tr} /></svg>,
  pcnube: () => <svg width="18" height="18" viewBox="0 0 18 18"><rect x="1.8" y="7.6" width="8.6" height="6" rx="1.2" {...tr} /><path d="M4.4 16.2h3.4M6.1 13.6v2.6M8.4 5.2a3 3 0 0 1 5.6.5 2.3 2.3 0 0 1 .3 4.6h-1.4" {...tr} /></svg>,
  alarma: () => <svg width="18" height="18" viewBox="0 0 18 18"><circle cx="9" cy="10" r="5.5" {...tr} /><path d="M9 7.5V10l1.8 1.2M3.5 3.5 2 5M14.5 3.5 16 5" {...tr} /></svg>,
  campana: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M4.5 12.5V8a4.5 4.5 0 0 1 9 0v4.5l1.2 1.5H3.3zM7.5 15.5a1.6 1.6 0 0 0 3 0" {...tr} /></svg>,
  correo: () => <svg width="18" height="18" viewBox="0 0 18 18"><rect x="2.5" y="4" width="13" height="10" rx="1.6" {...tr} /><path d="m3 5 6 4.5L15 5" {...tr} /></svg>,
  escuela: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M2 7 9 4l7 3-7 3zM5 8.5V12c0 1 1.8 2 4 2s4-1 4-2V8.5" {...tr} /></svg>,
  musica: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M7 13V4l7-1.5v9" {...tr} /><circle cx="5.3" cy="13.2" r="1.8" {...tr} /><circle cx="12.3" cy="11.7" r="1.8" {...tr} /></svg>,
  contactos: () => <svg width="18" height="18" viewBox="0 0 18 18"><circle cx="9" cy="6.5" r="2.8" {...tr} /><path d="M3.8 15a5.2 5.2 0 0 1 10.4 0" {...tr} /></svg>,
  gente: () => <svg width="18" height="18" viewBox="0 0 18 18"><circle cx="6.6" cy="6.4" r="2.5" {...tr} /><path d="M2 15a4.6 4.6 0 0 1 9.2 0" {...tr} /><path d="M11.4 4.2a2.5 2.5 0 0 1 0 4.4M13.2 10.6A4.6 4.6 0 0 1 16 15" {...tr} /></svg>,
  carrito: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M2 3h2l1.6 8h8l1.4-5.5H5" {...tr} /><circle cx="7" cy="14.5" r="1" fill="currentColor" /><circle cx="12.5" cy="14.5" r="1" fill="currentColor" /></svg>,
  gamz: () => <svg width="18" height="18" viewBox="0 0 18 18"><rect x="3" y="6" width="12" height="9" rx="1.6" {...tr} /><path d="M6.5 6V4.5h5V6" {...tr} /></svg>,
  terminal: () => <svg width="18" height="18" viewBox="0 0 18 18"><rect x="2.5" y="3.5" width="13" height="11" rx="1.6" {...tr} /><path d="m5.5 7.5 2 1.5-2 1.5M9.5 11h3" {...tr} /></svg>,
  etiqueta: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M2.5 9.2V3.5a1 1 0 0 1 1-1h5.7l6.3 6.3-6.7 6.7z" {...tr} /><circle cx="6" cy="6" r="1" fill="currentColor" /></svg>,
  wifi: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M2 7.2a10.5 10.5 0 0 1 14 0M4.5 9.9a6.8 6.8 0 0 1 9 0M7 12.6a3 3 0 0 1 4 0" {...tr} /><circle cx="9" cy="15" r="1" fill="currentColor" stroke="none" /></svg>,
  descarga: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M9 2.5v8.5M5.5 7.5L9 11l3.5-3.5M3 13.5v1.5a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1v-1.5" {...tr} /></svg>,
  reiniciar: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M14.5 9a5.5 5.5 0 1 1-1.6-3.9M13 2.5v3h-3" {...tr} /></svg>,
  perfil: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M3 5h12M3 9h12M3 13h12" {...tr} /><circle cx="6" cy="5" r="1.4" fill="var(--fondo)" {...tr} /><circle cx="12" cy="9" r="1.4" fill="var(--fondo)" {...tr} /><circle cx="8" cy="13" r="1.4" fill="var(--fondo)" {...tr} /></svg>,
  check: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="m4 9.5 3.2 3L14 5.5" {...tr} strokeWidth="2.2" /></svg>,
  widget: () => <svg width="18" height="18" viewBox="0 0 18 18"><rect x="2.5" y="2.5" width="5.5" height="5.5" rx="1.4" {...tr} /><rect x="10" y="2.5" width="5.5" height="5.5" rx="1.4" {...tr} /><rect x="2.5" y="10" width="13" height="5.5" rx="1.4" {...tr} /></svg>,
  grafica: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M3 15V9M7.5 15V4M12 15v-5M16 15V7" {...tr} /></svg>,
  salir: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M7 3H4v12h3M11 5.5 14.5 9 11 12.5M14.5 9H7" {...tr} /></svg>,
  boton: () => <svg width="18" height="18" viewBox="0 0 18 18"><rect x="5" y="1.8" width="8" height="14.4" rx="2.4" {...tr} /><path d="M3 6v3" {...tr} /></svg>,
  plantilla: () => <svg width="20" height="20" viewBox="0 0 20 20"><rect x="3.5" y="2.5" width="13" height="15" rx="1.8" {...tr} /><path d="M6.5 6.5h7M6.5 10h7M6.5 13.5h4" {...tr} /></svg>,
  cal: () => <svg width="16" height="16" viewBox="0 0 16 16"><rect x="2" y="3" width="12" height="11" rx="1.6" {...tr} /><path d="M2 6.5h12M5.5 1.5v3M10.5 1.5v3" {...tr} /></svg>,
  firma: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M2.5 13.5c2-4 3.5-8 5-8s-1 7 1 7 2.5-3 3.5-3 0 3 1.5 3 2-1 2-1M2.5 16h13" {...tr} /></svg>,
  micro: () => <svg width="18" height="18" viewBox="0 0 18 18"><rect x="6.5" y="2" width="5" height="9" rx="2.5" {...tr} /><path d="M3.8 8.6a5.2 5.2 0 0 0 10.4 0M9 13.8V16" {...tr} /></svg>,
};

// ------------------------------------------------------------ aviso flotante
const AvisoCtx = createContext(() => {});
export const useAviso = () => useContext(AvisoCtx);
export function ProveedorAviso({ children }) {
  const [t, setT] = useState(null);
  const [acc, setAcc] = useState(null);     // {t: "Deshacer", hacer}: un botón en el aviso, en vez de preguntar «¿Seguro?»
  const ref = useRef();
  // que se alcance a leer: ~4 s para algo corto y más tiempo si es largo (hasta 7 s; con Deshacer, 6 s mínimo)
  const avisar = (texto, accion) => {
    if (typeof window !== "undefined" && window.__onixVerificando && /Confirma este dispositivo/.test(String(texto || ""))) return;
    setT(texto); setAcc(accion || null); clearTimeout(ref.current);
    const largo = String(texto || "").length;
    ref.current = setTimeout(() => { setT(null); setAcc(null); }, Math.min(7000, Math.max(accion ? 6000 : 3800, 1800 + largo * 50)));
  };
  return (
    <AvisoCtx.Provider value={avisar}>
      {children}
      {/* se quita jalándolo hacia arriba (como las notificaciones del iPhone) o tocándolo */}
      <AnimatePresence>{t && <motion.div className="aviso" initial={{ opacity: 0, y: -12 }} animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0, y: -40 }} drag="y" dragConstraints={{ top: 0, bottom: 0 }} dragElastic={{ top: 0.9, bottom: 0.1 }}
        onDragEnd={(e, info) => { if (info.offset.y < -24 || info.velocity.y < -300) { clearTimeout(ref.current); setT(null); } }}
        onClick={() => { clearTimeout(ref.current); setT(null); setAcc(null); }} role="status" aria-live="polite">{t}
        {acc && <button className="aviso-acc" onClick={(e) => { e.stopPropagation(); clearTimeout(ref.current); setT(null); setAcc(null); acc.hacer(); }}>{acc.t}</button>}
      </motion.div>}</AnimatePresence>
    </AvisoCtx.Provider>
  );
}

// ------------------------------------------------------------ hoja que sube desde abajo (como iOS)
// Mientras Ajustes dibuja sus páginas en texto para el buscador, las hojas no se dibujan (van al <body> y se arrastran)
export const SOLO_TEXTO = { activo: false };
export function Hoja(props) {
  return SOLO_TEXTO.activo ? null : <HojaViva {...props} />;
}
function HojaViva({ abierta, cerrar, titulo, children }) {
  // va directo al <body>: así nunca queda atrapada dentro de una lista que se desliza.
  // Se cierra jalando solo desde la rayita o el título: lo de adentro se desliza normal (listas largas).
  const control = useDragControls();
  const jalar = (e) => control.start(e);
  // jalar hacia abajo desde cualquier parte de la hoja, como en iOS: solo si lo de adentro ya está hasta arriba
  // (si no, el dedo desliza la lista normal). Se mueve con la propiedad «translate», que no choca con la animación.
  const caja = useRef(), dedo = useRef(null);
  const tocaHoja = (e) => {
    const el = caja.current; if (!el || e.target.closest(".hoja-jalar, input, textarea, .firma-pad, .cuaderno-desliza")) { dedo.current = null; return; }
    dedo.current = el.scrollTop <= 0 ? { x: e.touches[0].clientX, y: e.touches[0].clientY, dy: 0, t: Date.now(), va: null } : null;
  };
  const mueveHoja = (e) => {
    const d = dedo.current, el = caja.current; if (!d || !el) return;
    d.dy = e.touches[0].clientY - d.y;
    const dx = e.touches[0].clientX - d.x;
    if (d.va == null && Math.abs(dx) + Math.abs(d.dy) > 8) d.va = Math.abs(d.dy) > Math.abs(dx);   // ¿vertical u horizontal?
    if (d.va === false) { dedo.current = null; return; }                // deslizar de lado (una fila de chips): no es para cerrar
    if (d.va == null) return;
    if (d.dy > 0 && el.scrollTop <= 0) { el.style.transition = "none"; el.style.translate = `0 ${d.dy}px`; if (e.cancelable) e.preventDefault(); }
    else if (d.dy < 0) { el.style.translate = ""; dedo.current = null; }
  };
  const sueltaHoja = () => {
    const d = dedo.current, el = caja.current; dedo.current = null; if (!d || !el) return;
    const rapido = d.dy > 40 && d.dy / Math.max(1, Date.now() - d.t) > 0.6;
    el.style.transition = "translate .25s cubic-bezier(.2,.8,.2,1)";
    if (d.dy > 110 || rapido) { el.style.translate = "0 100%"; setTimeout(() => { cerrar(); }, 200); }
    else el.style.translate = "";
  };
  useEffect(() => {
    const el = caja.current; if (!abierta || !el) return;
    el.style.translate = "";
    el.addEventListener("touchmove", mueveHoja, { passive: false });   // passive:false para poder frenar el scroll
    return () => el.removeEventListener("touchmove", mueveHoja);
  }, [abierta]);
  return createPortal(
    <AnimatePresence>
      {abierta && (
        <>
          <motion.div className="velo" onClick={cerrar} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} />
          <motion.div ref={caja} onTouchStart={tocaHoja} onTouchEnd={sueltaHoja} onTouchCancel={sueltaHoja} className="hoja-modal" initial={{ y: "100%" }} animate={{ y: 0 }} exit={{ y: "100%" }}
            transition={{ type: "spring", damping: 32, stiffness: 340 }}
            drag="y" dragListener={false} dragControls={control} dragConstraints={{ top: 0, bottom: 0 }} dragElastic={{ top: 0, bottom: 0.6 }}
            onDragEnd={(e, i) => { if (i.offset.y > 90 || i.velocity.y > 600) cerrar(); }}>
            <div className="hoja-jalar" onPointerDown={jalar}>
              <div className="agarre" />
              {titulo && <h2>{titulo}</h2>}
            </div>
            {children}
          </motion.div>
        </>
      )}
    </AnimatePresence>,
    document.body
  );
}

// ------------------------------------------------------------ pantalla: título grande, barra que aparece, jalar para recargar
export function Pantalla({ titulo, sub, izq, der, recargar, children, clase = "", sinTituloGrande, alDeslizar, fijo }) {
  const ref = useRef();
  const [solida, setSolida] = useState(0);
  const [jalon, setJalon] = useState(0);
  const [cargando, setCargando] = useState(false);
  const toque = useRef(null);
  const pico = useRef(0);                  // lo más que se jaló en este toque
  const nativo = useRef(false);            // este jalón lo está haciendo el rebote del iPhone
  const UMBRAL = 64;
  // En el iPhone la lista ya rebota sola al jalarla hacia abajo (scrollTop negativo): se usa ese rebote, como en Mail,
  // y solo se dibuja la carita en el hueco. En otros navegadores (sin rebote) la lista se mueve con el dedo.
  const toqueX = useRef(0);
  const IOS = typeof navigator !== "undefined" && /iPhone|iPad|iPod/.test(navigator.userAgent);

  const onScroll = (e) => {
    const y = e.currentTarget.scrollTop; setSolida(sinTituloGrande ? (y > 4 ? 2 : 0) : y > 44 ? 2 : y > 6 ? 1 : 0); alDeslizar && alDeslizar(y);   // 1: ya tapa (el grande pasa por abajo) · 2: sale el chiquito
    if (IOS && recargar && toque.current != null && !cargando && y < 0) {
      nativo.current = true;
      const p = -y; pico.current = Math.max(pico.current, p); setJalon(p);
    }
  };
  // jalar para recargar: no si el dedo empezó en algo que se arrastra (las rayitas de las carátulas)
  const empieza = (e) => {
    // los toques dentro de una hoja o menú (van por portal) también llegan aquí: esos no jalan para recargar
    if (!ref.current || !ref.current.contains(e.target) || document.querySelector(".hoja-modal, .menu-fila, .fichas-velo")) { toque.current = null; return; }
    if (e.target.closest && e.target.closest(".agarre-fila, .arrastrando, .firma-pad, .pc-pantalla")) { toque.current = null; return; }
    pico.current = 0; nativo.current = false;
    // desde la orilla izquierda es el gesto de regresar, no jalar para recargar (si no, la página se bajaba tantito)
    if (e.touches[0].clientX < 28) { toque.current = null; return; }
    if (recargar && ref.current.scrollTop <= 0 && !cargando) { toque.current = e.touches[0].clientY; toqueX.current = e.touches[0].clientX; }
  };
  const mueve = (e) => {
    if (toque.current == null) return;
    // si el dedo va más de lado que hacia abajo (regresar, un carrusel) o ya se está regresando, no se jala nada
    const ddx = Math.abs(e.touches[0].clientX - toqueX.current), ddy = e.touches[0].clientY - toque.current;
    if (document.body.classList.contains("regresando") || (ddx > 8 && ddx > ddy)) {
      toque.current = null; pico.current = 0; if (jalon) setJalon(0); return;
    }
    // en el iPhone, si la lista sí rebota (es más larga que la pantalla) el rebote manda; si es corta no rebota
    // nada y la movemos con el dedo, igual que en los demás navegadores
    if (IOS && ref.current.scrollTop < 0) { nativo.current = true; return; }
    if (IOS && nativo.current) return;
    const dy = e.touches[0].clientY - toque.current;
    // los primeros 14 px no mueven nada: un toque con el dedo algo movido sigue contando como toque
    if (dy > 14 && ref.current.scrollTop <= 0) {
      const p = 120 * (1 - Math.exp(-(dy - 14) / 150));        // se pone duro como liga, no se va infinito
      pico.current = Math.max(pico.current, p); setJalon(p);
    } else if (jalon) setJalon(0);
  };
  const suelta = async () => {
    if (toque.current == null) return;
    toque.current = null;
    const llego = pico.current >= UMBRAL; pico.current = 0;
    if (llego && !cargando) {
      setJalon(nativo.current ? 0 : 52);
      await conMinimo();
    } else setJalon(0);
  };
  // Recargar se ve al menos 0.7 s (si se acaba en 50 ms parece que no hizo nada y no da confianza) y termina con
  // «Actualizado» un momento. Más de un segundo ya no: estorbaría.
  const [hecho, setHecho] = useState(false);
  const conMinimo = async () => {
    setCargando(true); setHecho(false);
    const t0 = performance.now();
    try { await recargar(); } catch (e) { /* la pantalla enseña su propio error */ }
    const falta = 700 - (performance.now() - t0);
    if (falta > 0) await new Promise((r) => setTimeout(r, falta));
    setCargando(false); setJalon(0); setHecho(true);
    setTimeout(() => setHecho(false), 1300);
  };
  // tocar la pestaña en la que ya estás, estando hasta arriba: se vuelve a cargar con su carita
  useEffect(() => {
    if (!recargar) return;
    const otra = async (e) => {
      const el = ref.current; if (!el || cargando) return;
      const pila = el.closest(".pila[data-tab]");
      if (!pila || pila.dataset.tab !== e.detail || el.parentElement.parentElement !== pila) return;   // solo la de hasta abajo de esa pestaña
      await conMinimo();
    };
    document.addEventListener("onix-recargar", otra);
    return () => document.removeEventListener("onix-recargar", otra);
  }, [recargar, cargando]);
  const avance = Math.min(1, jalon / UMBRAL);
  // un título largo toma dos o tres renglones y la barra crece con él: lo que se pega abajo de ella (las pestañas de
  // una grabación) tiene que saber cuánto mide. Antes daba por hecho 44 px y el título se encimaba con las pestañas.
  const barra = useRef();
  const [altoBarra, setAltoBarra] = useState(44);
  useEffect(() => {
    const el = barra.current; if (!el) return;
    const medir = () => setAltoBarra(Math.max(44, Math.floor(el.getBoundingClientRect().height - (parseFloat(getComputedStyle(el).paddingTop) || 0))));
    medir();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(medir); ro.observe(el);
    return () => ro.disconnect();
  }, [titulo, solida]);
  return (
    <div className={"pantalla " + clase} style={{ "--nav-alto": altoBarra + "px" }}>
      <div ref={barra} className={"navbar" + (solida ? " solida" : "") + (solida === 2 ? " con-titulo" : "")}>
        {izq && <div className="izq">{izq}</div>}
        <div className="t">{titulo}</div>
        {der && <div className="der">{der}</div>}
      </div>
      {recargar && (jalon > 0 || cargando) && (
        <div className={"jalar" + (avance >= 1 ? " listo" : "")} style={{ transform: `translateY(${cargando ? 18 : Math.min(jalon, 90) * 0.5}px) scale(${cargando ? 1 : 0.7 + 0.3 * avance})`, opacity: cargando ? 1 : avance }}>
          <Cara tam={30} modo={cargando ? "piensa" : ""} corona={false} />
        </div>
      )}
      {/* sin «Actualizado» ni palomita: al terminar, los ojos simplemente se van (como las apps de Apple) */}
      <div ref={ref} className={"desliza " + clase + (cargando ? " recargando" : "")} onScroll={onScroll} onTouchStart={empieza} onTouchMove={mueve}
        onTouchEnd={suelta} onTouchCancel={suelta}
        style={nativo.current ? undefined : { transform: jalon ? `translateY(${jalon}px)` : undefined, transition: toque.current == null ? "transform .3s cubic-bezier(.2,.8,.2,1)" : "none" }}>
        {!sinTituloGrande && (
          <div className="titulo-grande">
            <h1>{titulo}</h1>
            {sub && <div className="sub">{sub}</div>}
          </div>
        )}
        {children}
      </div>
      {fijo}
    </div>
  );
}

export function Fila({ t, s, valor, onClick, chev = true, icono, multi, peligro, children, mantener }) {
  return (
    <button className={"fila" + (icono ? " con-icono" : "") + (peligro ? " peligro" : "") + (mantener ? " se-mantiene" : "")} onClick={onClick} {...(mantener || {})}>
      {icono && <span className="ico">{icono}</span>}
      <span className="cuerpo">
        <div className={"t" + (multi ? " multi" : "")}>{t}</div>
        {s && <div className={"s" + (multi ? " multi" : "")}>{s}</div>}
        {children}
      </span>
      {valor != null && <span className="valor">{valor}</span>}
      {chev && onClick && <span className="chev"><Ico.chevD /></span>}
    </button>
  );
}

export function Esqueleto({ filas = 4 }) {
  return (
    <div className="lista esqueleto">
      {Array.from({ length: filas }).map((_, i) => (
        <div key={i} className="fila" style={{ display: "block" }}>
          <div className="esq" style={{ height: 15, width: `${60 + ((i * 17) % 30)}%` }} />
          <div className="esq" style={{ height: 12, width: "38%", marginTop: 8 }} />
        </div>
      ))}
    </div>
  );
}

// Sección que se abre y se cierra (para que no todo sea texto)
export function Plegable({ titulo, children, abierto: inicial = false }) {
  const [abierto, setAbierto] = useState(inicial);
  return (
    <div className="grupo">
      <div className="lista">
        <button className="fila" onClick={() => setAbierto(!abierto)} aria-expanded={abierto}>
          <span className="cuerpo"><div className="t">{titulo}</div></span>
          <span className="chev" style={{ transform: abierto ? "rotate(90deg)" : "none", transition: "transform .15s" }}><Ico.chevD /></span>
        </button>
      </div>
      {abierto && <div className="plegado">{children}</div>}
    </div>
  );
}

// El glifo del Pin para la barra de pestañas: la silueta de un solo color (la pinta la barra, gris o tinta como las
// demás) con los ojos calados. 23 pt como pide Apple para íconos cuadrados, centrado sobre el cuerpo (sin la corona,
// que lo jalaba de lado) y medio punto más arriba, que es donde el ojo lo ve centrado.
export function Glifo({ tam = 26 }) {
  const W = 23, H = 20, cx = 13, cy = 13 - 0.6, r = 1.9, sep = 3.9, oy = cy - H / 2 + H * 0.47;
  const ojo = (x) => `M${x - r} ${oy}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0Z`;
  return (
    <svg className="glifo" width={tam} height={tam} viewBox="0 0 26 26" aria-hidden="true">
      <path fillRule="evenodd" fill="currentColor" d={gomita(cx, cy, W / 2, H / 2, 64) + ojo(cx - sep) + ojo(cx + sep)} />
    </svg>
  );
}
export const Disco = Glifo;

// ------------------------------------------------------------ el interruptor elástico
// Por capas, como uno de verdad: la perilla viaja (no brinca), se estira hacia donde va con sus dos puntas redondas
// (la de adelante sale primero y la de atrás la alcanza: nunca se deforma), rebota tantito al llegar, y al
// presionar ya se inclina hacia su destino. Si te arrepientes antes de soltar (sacas el dedo), regresa. También se
// puede arrastrar. Con «reducir movimiento» solo se desliza.
// medidas del interruptor de iOS: riel de 51 × 31 y perilla de 27 con 2 px de aire alrededor (antes la perilla era de 24
// en un riel de 31 y quedaba pegada arriba)
const K = 27, AIRE = 2, RIEL = 51;
const POS = { off: [AIRE, AIRE + K], on: [RIEL - AIRE - K, RIEL - AIRE] };   // puntas izquierda y derecha de la perilla
export function Interruptor({ on, cambiar, etiqueta, disabled }) {
  const quieto = useReducedMotion();
  const izq = useMotionValue(POS[on ? "on" : "off"][0]);
  const der = useMotionValue(POS[on ? "on" : "off"][1]);
  const aplasta = useMotionValue(0);                    // al presionar se aplasta un poquito de arriba y abajo
  const ancho = useTransform([izq, der], ([a, b]) => b - a);
  const alto = useTransform(aplasta, (v) => K - v * 2);
  const arriba = useTransform(aplasta, (v) => AIRE + v);
  const dedo = useRef(null), saltarClic = useRef(false), prev = useRef(on);

  const ir = (aOn, suave) => {
    const [a, b] = POS[aOn ? "on" : "off"];
    if (quieto) { animate(izq, a, { duration: 0.15 }); animate(der, b, { duration: 0.15 }); return; }
    // la punta que va adelante: rápida; la de atrás: más lenta y con rebote (de ahí el estirón y el «boing»)
    const rapida = { type: "spring", stiffness: 900, damping: 38 }, lenta = { type: "spring", stiffness: suave ? 520 : 330, damping: 17, mass: 0.9 };
    animate(der, b, aOn ? rapida : lenta);
    animate(izq, a, aOn ? lenta : rapida);
  };
  useEffect(() => { if (prev.current !== on) { prev.current = on; ir(on); } }, [on]);

  const abajo = (e) => {
    if (disabled) return;
    e.currentTarget.setPointerCapture && e.currentTarget.setPointerCapture(e.pointerId);
    dedo.current = { x: e.clientX, arrastra: false };
    if (quieto) return;
    animate(aplasta, 1, { type: "spring", stiffness: 600, damping: 30 });
    // anticipa: la punta de adelante ya se asoma hacia donde va
    if (on) animate(izq, POS.on[0] - 7, { type: "spring", stiffness: 500, damping: 26 });
    else animate(der, POS.off[1] + 7, { type: "spring", stiffness: 500, damping: 26 });
  };
  const mueve = (e) => {
    const d = dedo.current; if (!d) return;
    const dx = e.clientX - d.x;
    if (!d.arrastra && Math.abs(dx) > 5) d.arrastra = true;
    if (!d.arrastra) return;
    // arrastrando: la perilla sigue al dedo y se estira hacia donde la llevas
    const base = POS[on ? "on" : "off"][0], x = Math.max(AIRE, Math.min(POS.on[0], base + dx));
    const estira = quieto ? 0 : Math.min(8, Math.abs(dx) * 0.25);
    izq.set(dx < 0 ? x : Math.max(AIRE, x - estira)); der.set((dx < 0 ? x + estira : x) + K);
  };
  const suelta = (cancelada) => {
    const d = dedo.current; dedo.current = null; if (!d) return;
    animate(aplasta, 0, { type: "spring", stiffness: 500, damping: 18 });
    if (d.arrastra) {
      saltarClic.current = true;
      const nuevo = (izq.get() + der.get()) / 2 > RIEL / 2;
      if (!cancelada && nuevo !== on) { cambiar(nuevo); return; }
      ir(on, true); return;
    }
    if (cancelada) { ir(on, true); return; }       // te arrepentiste: regresa
    // si al final no cambió (el cambio no se pudo, o tarda), que la perilla no se quede estirada
    const antes = on;
    setTimeout(() => { if (prev.current === antes) ir(antes, true); }, 450);
  };
  return (
    <button type="button" className="interruptor" role="switch" aria-checked={!!on} aria-label={etiqueta} disabled={disabled}
      onPointerDown={abajo} onPointerMove={mueve} onPointerUp={() => suelta(false)} onPointerCancel={() => suelta(true)}
      onLostPointerCapture={() => dedo.current && suelta(true)}
      onClick={(e) => { e.stopPropagation(); if (saltarClic.current) { saltarClic.current = false; return; } if (!disabled) cambiar(!on); }}>
      <motion.i style={{ left: izq, width: ancho, height: alto, top: arriba }} />
    </button>
  );
}

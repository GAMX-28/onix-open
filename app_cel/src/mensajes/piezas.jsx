// Las piezas chicas de Mensajes: íconos de trazo (como los demás de la app), el avatar y el estado de seguridad.
import { useState } from "react";
import { Cara, Hoja } from "../ui.jsx";
import { GrupoAvatar } from "../grupos/hojas.jsx";
import { TOR_PASTILLA, TOR_EXPLICA } from "./logica.js";
import "./mensajes.css";

const I = ({ tam = 18, children, ...p }) => (
  <svg width={tam} height={tam} viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...p}>{children}</svg>
);
export const IcoMensajes = (p) => <svg width="22" height="22" viewBox="0 0 22 22" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...p}><path d="M4 4.5h14a1.5 1.5 0 0 1 1.5 1.5v8.5A1.5 1.5 0 0 1 18 16h-7l-4.2 3.2V16H4a1.5 1.5 0 0 1-1.5-1.5V6A1.5 1.5 0 0 1 4 4.5z" /><path d="M7 9h8M7 12h5" /></svg>;
export const IcoAntena = (p) => <I {...p}><path d="M9 9.5V16M5.6 12.4a4.8 4.8 0 1 1 6.8 0M3.4 14.6a7.9 7.9 0 1 1 11.2 0" /><circle cx="9" cy="9" r=".9" fill="currentColor" stroke="none" /></I>;
export const IcoCandado = (p) => <I {...p}><rect x="3.5" y="8" width="11" height="7.5" rx="2" /><path d="M6 8V5.8a3 3 0 0 1 6 0V8" /></I>;
export const IcoCandadoAbierto = (p) => <I {...p}><rect x="3.5" y="8" width="11" height="7.5" rx="2" /><path d="M6 8V5.8a3 3 0 0 1 5.6-1.5" /></I>;
export const IcoEscudo = (p) => <I {...p}><path d="M9 2.2l5.5 2v4.3c0 3.4-2.3 6-5.5 7.3-3.2-1.3-5.5-3.9-5.5-7.3V4.2z" /><path d="M9 6.2v3.3M9 12v.1" /></I>;
export const IcoPalomita = (p) => <I {...p}><path d="M3.8 9.5l3.4 3.4 7-7.3" /></I>;
export const IcoPalomitas = (p) => <I {...p}><path d="M1.6 9.6l3.2 3.2 6.6-7M7.6 12.2l.6.6 6.6-7" /></I>;
export const IcoFoto = (p) => <I {...p}><rect x="2.5" y="4" width="13" height="10.5" rx="2" /><circle cx="6.6" cy="7.8" r="1.3" /><path d="M2.8 13l3.7-3.4 2.6 2.3 2.4-2 3.8 3.3" /></I>;
export const IcoReloj = (p) => <I {...p}><circle cx="9" cy="9" r="6.5" /><path d="M9 5.5V9l2.3 1.5" /></I>;
export const IcoSinCampana = (p) => <I {...p}><path d="M13.5 12.5H4.2c.9-1 1.3-2 1.3-3.5V7.8M7 4.3A3.5 3.5 0 0 1 12.5 7v2c0 .5.1 1 .2 1.4M7.5 15h3M3 2.5l12 13" /></I>;
export const IcoCampana = (p) => <I {...p}><path d="M4.2 12.5h9.6c-.9-1-1.3-2-1.3-3.5V7a3.5 3.5 0 0 0-7 0v2c0 1.5-.4 2.5-1.3 3.5zM7.5 15h3" /></I>;
export const IcoResponder = (p) => <I {...p}><path d="M7.5 5L3.5 9l4 4M4 9h6.5a4 4 0 0 1 4 4v.5" /></I>;
export const IcoCopiar = (p) => <I {...p}><rect x="6.5" y="6.5" width="8.5" height="8.5" rx="2" /><path d="M11.5 6.5V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v4.5a2 2 0 0 0 2 2h1.5" /></I>;
export const IcoBasura = (p) => <I {...p}><path d="M3.5 5h11M7 5V3.5h4V5M5 5l.7 9a1.5 1.5 0 0 0 1.5 1.4h3.6a1.5 1.5 0 0 0 1.5-1.4L13 5" /></I>;
export const IcoFlechaAbajo = (p) => <I {...p}><path d="M9 3.5v11M4.5 10L9 14.5 13.5 10" /></I>;
export const IcoPausa = (p) => <I {...p}><path d="M6.5 4.5v9M11.5 4.5v9" /></I>;
export const IcoSinRed = (p) => <I {...p}><path d="M2.5 7.2a9.6 9.6 0 0 1 3-1.9M15.5 7.2a9.6 9.6 0 0 0-5.3-2.6M5 10a6 6 0 0 1 2.3-1.4M13 10a6 6 0 0 0-1.8-1.2M9 13.5v.1M3 2.5l12 13" /></I>;
export const IcoPersonaMas = (p) => <I {...p}><circle cx="7" cy="6" r="2.8" /><path d="M2.5 15c.3-2.6 2.1-4 4.5-4s4.2 1.4 4.5 4M14 5.5v4M12 7.5h4" /></I>;
export const IcoGrupo = (p) => <I {...p}><circle cx="6.5" cy="6.5" r="2.5" /><circle cx="12.5" cy="7.5" r="2" /><path d="M2.5 14.5c.3-2.3 1.9-3.5 4-3.5s3.7 1.2 4 3.5M12 11.5c1.9 0 3.2 1 3.5 3" /></I>;
export const IcoLapiz = (p) => <I {...p}><path d="M3 15l.7-3.2 8-8a1.6 1.6 0 0 1 2.3 0l.2.2a1.6 1.6 0 0 1 0 2.3l-8 8z" /></I>;
export const IcoLupa = (p) => <I {...p}><circle cx="8" cy="8" r="4.8" /><path d="M11.6 11.6L15 15" /></I>;
export const IcoX = (p) => <I {...p}><path d="M4.5 4.5l9 9M13.5 4.5l-9 9" /></I>;
export const IcoSalir = (p) => <I {...p}><path d="M7 3.5H4.5A1.5 1.5 0 0 0 3 5v8a1.5 1.5 0 0 0 1.5 1.5H7M11 6l3 3-3 3M14 9H7" /></I>;
export const IcoOjos = (p) => <I {...p}><rect x="2.5" y="5" width="13" height="8" rx="4" /><circle cx="6.8" cy="9" r=".9" fill="currentColor" stroke="none" /><circle cx="11.2" cy="9" r=".9" fill="currentColor" stroke="none" /></I>;
// Tor: tres capas, como la cebolla de su nombre (el trazo de los demás íconos)
export const IcoTor = (p) => <I {...p}><circle cx="9" cy="9" r="6.5" /><path d="M9 2.5c-2.2 1.6-3.4 3.9-3.4 6.5s1.2 4.9 3.4 6.5M9 2.5c2.2 1.6 3.4 3.9 3.4 6.5s-1.2 4.9-3.4 6.5M9 5.6c-.9.9-1.3 2-1.3 3.4s.4 2.5 1.3 3.4" /></I>;

// El avatar de un chat: la carita del amigo sobre su color (como en el Walkie) o las caritas del grupo
export function Avatar({ chat, clase = "", soloPin = false }) {
  const tam = clase.includes("grande") ? 84 : clase.includes("chico") ? 30 : 44;
  return (
    <span className={"mj-avatar " + clase} style={chat.tipo === "amigo" ? { background: chat.colores[0] || "var(--campo)" } : undefined} aria-hidden="true">
      {chat.tipo === "amigo" ? <Cara tam={Math.round(tam * 0.6)} corona={false} ojo="rgba(0,0,0,.8)" /> : <GrupoAvatar colores={chat.colores} tam={tam} />}
      {soloPin && <span className="mj-avatar-pin"><IcoAntena tam={13} /></span>}
    </span>
  );
}

// «Verificado» (palomita), «Sin verificar» (gris, sin alarma) o «El número cambió» (lo único que pide atención)
export function Seguridad({ estado }) {
  if (estado === "verificado") return <span className="mj-titulo-s ok"><IcoPalomita tam={12} />Verificado</span>;
  if (estado === "cambio") return <span className="mj-titulo-s ojo"><IcoEscudo tam={12} />El número de seguridad cambió</span>;
  if (estado === "sin_verificar") return <span className="mj-titulo-s">Sin verificar</span>;
  return null;
}

// el estado de un mensaje propio: en cola (reloj), enviado (palomita) o no se envió
export function EstadoMio({ m, visto }) {
  if (!m.mio || m.tipo === "borrado") return null;
  if (m.estado === "cola" || m.estado === "mandando" || m.estado === "sin_confirmar") return <IcoReloj tam={12} aria-label="En cola" aria-hidden={undefined} role="img" />;
  if (m.estado === "mandado" && visto) return <span className="mj-visto"><IcoPalomitas tam={14} aria-label="Visto" aria-hidden={undefined} role="img" /></span>;
  if (m.estado === "mandado") return <IcoPalomita tam={12} aria-label="Enviado" aria-hidden={undefined} role="img" />;
  return null;
}

// «Por Tor» (6.00): una pastilla discreta cuando tu nube dice que tu conexión con ella va por Tor (red.js); al tocarla,
// una hoja corta con lo que significa. Sin Tor no se enseña nada.
export function PastillaTor({ tor }) {
  const [abierta, setAbierta] = useState(false);
  if (!tor) return null;
  return (
    <>
      <button type="button" className="mj-tor" onClick={() => setAbierta(true)} aria-label="Por Tor. Ver qué significa"><IcoTor tam={13} />{TOR_PASTILLA}</button>
      <Hoja abierta={abierta} cerrar={() => setAbierta(false)} titulo={TOR_PASTILLA}>
        <div className="pad mj-hoja">
          <p>{TOR_EXPLICA}</p>
          <div className="botones sin-lados"><button className="btn" onClick={() => setAbierta(false)}>Entendido</button></div>
        </div>
      </Hoja>
    </>
  );
}

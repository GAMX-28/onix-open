// Menú de mantener presionado (como el de iOS): la fila se levanta, lo de atrás se apaga y sale un menú chiquito
// justo ahí. En la compu sale con clic derecho. Mientras lo mantienes no se selecciona texto ni sale el menú de iOS.
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { motion, useReducedMotion } from "motion/react";
import { vibrar } from "./nativa.js";

const ESPERA = 430, TOLERANCIA = 9;

// Los manejadores para la fila: onPointerDown/Move/Up, onContextMenu y un onClickCapture que se traga el clic
// que el navegador manda al soltar después de abrir el menú.
export function useMantener(alAbrir) {
  const r = useRef({ t: null, x: 0, y: 0, abrio: false, el: null });
  const limpiar = () => { clearTimeout(r.current.t); r.current.t = null; if (r.current.el) r.current.el.classList.remove("apretando"); };
  useEffect(() => () => clearTimeout(r.current.t), []);
  const abrir = (el) => {
    r.current.abrio = true; limpiar();
    vibrar("LIGHT");   // como al mantener el dedo en iOS: un toque y sale el menú
    alAbrir(el.getBoundingClientRect());
  };
  return {
    onPointerDown: (e) => {
      if (e.pointerType === "mouse" && e.button !== 0) return;
      if (e.pointerType === "mouse") return;            // en la compu es el clic derecho
      const el = e.currentTarget;
      r.current = { ...r.current, x: e.clientX, y: e.clientY, abrio: false, el };
      el.classList.add("apretando");
      clearTimeout(r.current.t);
      r.current.t = setTimeout(() => abrir(el), ESPERA);
    },
    onPointerMove: (e) => {
      if (!r.current.t) return;
      if (Math.abs(e.clientX - r.current.x) > TOLERANCIA || Math.abs(e.clientY - r.current.y) > TOLERANCIA) limpiar();
    },
    onPointerUp: limpiar, onPointerCancel: limpiar, onPointerLeave: limpiar,
    onContextMenu: (e) => { e.preventDefault(); if (!r.current.abrio) abrir(e.currentTarget); },
    onClickCapture: (e) => { if (r.current.abrio) { e.preventDefault(); e.stopPropagation(); r.current.abrio = false; } },
  };
}

// opciones: [{ t, ico, hacer, peligro }]; fila: lo que se ve levantado (el título y su línea de abajo)
export function MenuFila({ caja, fila, opciones, cerrar }) {
  const quieto = useReducedMotion();
  const [saliendo, setSaliendo] = useState(false);
  const [sobre, setSobre] = useState(-1);          // la opción bajo el dedo mientras sigues apretando
  const suelto = useRef(false);                    // el dedo que abrió el menú todavía no se levanta
  const opRef = useRef([]);
  useEffect(() => {
    const cual = (e) => { const el = document.elementFromPoint(e.clientX, e.clientY); const b = el && el.closest(".mf-op"); return b ? opRef.current.indexOf(b) : -1; };
    const mueve = (e) => { if (!suelto.current) setSobre(cual(e)); };
    const suelta = (e) => {
      if (suelto.current) return;
      const i = cual(e); setSobre(-1);
      // al soltar encima de una opción, se escoge (como en iOS); el clic que sigue al soltar no cierra el menú
      setTimeout(() => { suelto.current = true; }, 380);
      if (i >= 0 && e.pointerType !== "mouse") irse(opciones[i].hacer);
    };
    window.addEventListener("pointermove", mueve); window.addEventListener("pointerup", suelta);
    return () => { window.removeEventListener("pointermove", mueve); window.removeEventListener("pointerup", suelta); };
  }, []);
  useEffect(() => {
    const tecla = (e) => e.key === "Escape" && irse();
    window.addEventListener("keydown", tecla);
    const antes = document.body.style.overflow; document.body.style.overflow = "hidden";
    return () => { window.removeEventListener("keydown", tecla); document.body.style.overflow = antes; };
  }, []);
  const fuera = () => { if (suelto.current) irse(); };
  const irse = (despues) => { if (saliendo) return; setSaliendo(true); setTimeout(() => { cerrar(); despues && despues(); }, quieto ? 0 : 140); };

  // dónde va: abajo de la fila; si no cabe, arriba; si tampoco, la fila se sube para que quepa (como iOS)
  const alto = opciones.length * 46 + (opciones.some((o) => o.peligro) ? 8 : 0);
  const arriba = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--arriba")) || 0;
  const piso = window.innerHeight - 96, techo = arriba + 12;
  let y = caja.top, abajo = true;
  if (caja.bottom + 8 + alto > piso) {
    if (caja.top - 8 - alto >= techo) abajo = false;
    else y = Math.max(techo, piso - alto - 8 - caja.height);
  }
  const menuTop = abajo ? y + caja.height + 8 : y - 8 - alto;
  const ancho = Math.min(260, window.innerWidth - 32);

  return createPortal(
    <div className="menu-fila" onPointerDown={(e) => e.target === e.currentTarget && fuera()} onContextMenu={(e) => e.preventDefault()}>
      <motion.div className="mf-velo" initial={{ opacity: 0 }} animate={{ opacity: saliendo ? 0 : 1 }} transition={{ duration: quieto ? 0 : 0.18 }}
        onClick={fuera} />
      <motion.div className="mf-levantada" style={{ left: caja.left, width: caja.width, height: caja.height, top: caja.top }}
        initial={{ y: 0, scale: 1 }} animate={{ y: saliendo ? 0 : y - caja.top, scale: saliendo ? 1 : 1.025 }}
        transition={{ type: "spring", stiffness: 520, damping: 34 }} onClick={fuera}>
        {fila}
      </motion.div>
      <motion.div className="mf-menu" role="menu" style={{ top: menuTop, left: 16, width: ancho, transformOrigin: abajo ? "16px 0" : "16px 100%" }}
        initial={quieto ? false : { opacity: 0, scale: 0.86 }} animate={{ opacity: saliendo ? 0 : 1, scale: saliendo ? 0.94 : 1 }}
        transition={{ type: "spring", stiffness: 560, damping: 36 }}>
        {opciones.map((o, i) => (
          <button key={i} role="menuitem" ref={(el) => (opRef.current[i] = el)}
            className={"mf-op" + (o.peligro ? " peligro" : "") + (o.peligro && i > 0 ? " separada" : "") + (sobre === i ? " sobre" : "")}
            onClick={() => suelto.current && irse(o.hacer)}>
            <span>{o.t}</span>{o.ico && <span className="mf-ico">{o.ico}</span>}
          </button>
        ))}
      </motion.div>
    </div>,
    document.body
  );
}

const tr = { fill: "none", stroke: "currentColor", strokeWidth: 1.5, strokeLinecap: "round", strokeLinejoin: "round" };
export const IcoMenu = {
  abrir: () => <svg width="20" height="20" viewBox="0 0 20 20"><path d="M8 4H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1v-3M11 4h5v5M16 4l-7 7" {...tr} /></svg>,
  lapiz: () => <svg width="20" height="20" viewBox="0 0 20 20"><path d="M12.5 4.5l3 3L7 16H4v-3z M11 6l3 3" {...tr} /></svg>,
  fijar: () => <svg width="20" height="20" viewBox="0 0 20 20"><path d="M7.5 3.5h5l-.8 4.5 2.8 2.5h-9L8.3 8zM10 10.5V16.5" {...tr} /></svg>,
  materia: () => <svg width="20" height="20" viewBox="0 0 20 20"><path d="M4 5.5A1.5 1.5 0 0 1 5.5 4H10l6 6-6 6-6-6z" {...tr} /><circle cx="7.5" cy="7.5" r="1" fill="currentColor" /></svg>,
  basura: () => <svg width="20" height="20" viewBox="0 0 20 20"><path d="M4.5 6h11M8 6V4.5h4V6M6 6l.7 9.5a1 1 0 0 0 1 .9h4.6a1 1 0 0 0 1-.9L14 6" {...tr} /></svg>,
};

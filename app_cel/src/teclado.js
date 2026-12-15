// El teclado del iPhone no encoge la página (en modo app tampoco): aquí se mide cuánto tapa y se le avisa a toda la
// app. Deja --kb (alto del teclado) en <html> y body.con-teclado, y acomoda lo que estás escribiendo para que siempre
// se vea: las hojas suben encima del teclado y las listas dejan espacio abajo y se recorren solas hasta la caja.
import { useEffect, useState } from "react";
import { medirTeclado, conZoom } from "./zoom.js";

let kb = 0;
const oyentes = new Set();
const esCaja = (el) => el && !el.readOnly && !el.disabled && (el.tagName === "TEXTAREA" ||
  (el.tagName === "INPUT" && !/^(checkbox|radio|range|button|submit|file|color)$/i.test(el.type || "")) || el.isContentEditable);

function contenedor(el) {
  for (let p = el.parentElement; p; p = p.parentElement) {
    const o = getComputedStyle(p).overflowY;
    if ((o === "auto" || o === "scroll") && p.scrollHeight > p.clientHeight) return p;
  }
  return null;
}

// que la caja donde escribes quede a la vista (sin mover la página entera: eso es lo que dejaba todo chueco)
function mostrar(el) {
  if (!el || !esCaja(el) || el.closest(".componer")) return;
  const vv = window.visualViewport;
  const visible = (vv ? vv.height : window.innerHeight) - 12;
  const c = contenedor(el); if (!c) return;
  const r = el.getBoundingClientRect(), rc = c.getBoundingClientRect();
  const abajo = Math.min(visible, rc.bottom - 8), arriba = Math.max(0, rc.top) + 8;
  if (r.bottom > abajo) c.scrollTop += r.bottom - abajo + 8;
  else if (r.top < arriba) c.scrollTop -= arriba - r.top + 8;
}

let zoom = false;
function medir() {
  const vv = window.visualViewport; if (!vv) return;
  // con zoom de dos dedos: html.con-zoom (marca.css apaga el desenfoque y no pinta lo tapado) y el teclado no se toca
  const z = conZoom(vv.scale);
  if (z !== zoom) { zoom = z; document.documentElement.classList.toggle("con-zoom", z); }
  const raiz = document.getElementById("root");
  const alto = (raiz && raiz.clientHeight) || window.innerHeight;
  const { kb: k, regresar } = medirTeclado(alto, vv, window.scrollY, kb);
  // iOS a veces recorre toda la página para enseñar la caja: con la página fija eso deja todo movido; se regresa
  // (nunca con zoom: ahí quien mueve la vista eres tú, y regresarla a cada rato era el parpadeo)
  if (regresar) window.scrollTo(0, 0);
  if (k !== kb) {
    kb = k;
    document.documentElement.style.setProperty("--kb", kb + "px");
    document.body.classList.toggle("con-teclado", kb > 0);
    oyentes.forEach((f) => f(kb));
    if (kb) requestAnimationFrame(() => mostrar(document.activeElement));
  }
}

let vigila = 0;
function seguido() {                 // mientras el teclado sube o baja (iOS no avisa cuando termina)
  const hasta = performance.now() + 1000; cancelAnimationFrame(vigila);
  const paso = () => { medir(); if (performance.now() < hasta) vigila = requestAnimationFrame(paso); };
  paso();
}

export function arrancarTeclado() {
  const vv = window.visualViewport;
  document.documentElement.style.setProperty("--kb", "0px");
  if (vv) { vv.addEventListener("resize", seguido); vv.addEventListener("scroll", medir); }
  window.addEventListener("scroll", medir);
  document.addEventListener("focusin", (e) => { if (esCaja(e.target)) { seguido(); setTimeout(() => mostrar(e.target), 350); } });
  document.addEventListener("focusout", () => setTimeout(seguido, 50));
}

export function useTeclado() {
  const [v, setV] = useState(kb);
  useEffect(() => { oyentes.add(setV); setV(kb); return () => oyentes.delete(setV); }, []);
  return v;
}

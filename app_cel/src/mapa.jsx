// Mapas de una grabación dibujados como diagrama (cajas, líneas y flechas, como en draw.io):
// - el mapa mental: el tema al centro-izquierda y sus ramas abriéndose a la derecha, cada rama con su color
// - el de conceptos: cajas con flechas que dicen cómo se relaciona una idea con otra («MQTT usa broker»)
// Se mueven con el dedo, se acercan con dos dedos o con los botones, y se pueden ver en pantalla completa.
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { compartir } from "./base.js";

const COLORES = [
  ["#2F6FDB", "#E6EEFC"], ["#1F7A5A", "#E3F5EC"], ["#C2551B", "#FDEDE2"], ["#5B40C4", "#EEE9FF"],
  ["#B5306B", "#FBE6EF"], ["#7A6A12", "#F6F1D6"], ["#0E7C86", "#E0F4F5"],
];
const LETRA = 13.5, ALTO_LINEA = 17;

// parte un texto en renglones de máximo n letras sin cortar palabras
function renglones(t, n) {
  const out = []; let r = "";
  String(t || "").split(/\s+/).filter(Boolean).forEach((p) => {
    if ((r + " " + p).trim().length > n && r) { out.push(r); r = p; } else r = (r + " " + p).trim();
  });
  if (r) out.push(r);
  return out.length ? out : [""];
}
function caja(nombre, maxLetras, nivel) {
  const ls = renglones(nombre, maxLetras);
  const ancho = Math.max(64, Math.min(maxLetras, Math.max(...ls.map((l) => l.length))) * (LETRA * 0.56) + 26 + (nivel === 0 ? 10 : 0));
  return { ls, w: ancho, h: ls.length * ALTO_LINEA + (nivel === 0 ? 22 : 16) };
}

// ---------------------------------------------------------------- el mapa mental (árbol hacia la derecha)
function acomodarArbol(m) {
  const raiz = { nombre: m.tema || "Tema", hijos: m.ramas || [] };
  const COL = 46, FILA = 12, nodos = [], lineas = [];
  const medir = (n, nivel, color) => {
    const c = caja(n.nombre, nivel === 0 ? 16 : nivel === 1 ? 18 : 22, nivel);
    const hijos = (n.hijos || []).map((h, i) => medir(h, nivel + 1, nivel === 0 ? i % COLORES.length : color));
    const altoHijos = hijos.reduce((a, h) => a + h.alto, 0) + Math.max(0, hijos.length - 1) * FILA;
    return { ...c, nombre: n.nombre, nivel, color, hijos, alto: Math.max(c.h, altoHijos) };
  };
  const arbol = medir(raiz, 0, 0);
  // el ancho de cada columna es el de su caja más ancha
  const anchos = [];
  const anchoCol = (n) => { anchos[n.nivel] = Math.max(anchos[n.nivel] || 0, n.w); n.hijos.forEach(anchoCol); };
  anchoCol(arbol);
  const xCol = anchos.reduce((a, w, i) => { a.push(i ? a[i - 1] + anchos[i - 1] + COL : 0); return a; }, []);
  const colocar = (n, y0) => {
    const x = xCol[n.nivel];
    let y = y0 + (n.alto - n.h) / 2;
    if (n.hijos.length) {
      let yy = y0 + (n.alto - (n.hijos.reduce((a, h) => a + h.alto, 0) + (n.hijos.length - 1) * FILA)) / 2;
      const centros = n.hijos.map((h) => { const c = colocar(h, yy); yy += h.alto + FILA; return c; });
      y = (centros[0] + centros[centros.length - 1]) / 2 - n.h / 2;      // el papá queda a la mitad de sus hijos
      n.hijos.forEach((h, i) => lineas.push({ x1: x + n.w, y1: y + n.h / 2, x2: xCol[h.nivel], y2: centros[i], color: h.color, nivel: h.nivel }));
    }
    nodos.push({ ...n, x, y });
    return y + n.h / 2;
  };
  colocar(arbol, 0);
  const ancho = xCol[xCol.length - 1] + anchos[anchos.length - 1];
  return { nodos, lineas, ancho, alto: arbol.alto };
}

function SvgArbol({ m }) {
  const { nodos, lineas, ancho, alto } = useMemo(() => acomodarArbol(m), [m]);
  const P = 16;
  return (
    <svg width={ancho + P * 2} height={alto + P * 2} viewBox={`${-P} ${-P} ${ancho + P * 2} ${alto + P * 2}`} className="diagrama" role="img" aria-label={"Mapa mental de " + (m.tema || "")}>
      {lineas.map((l, i) => {
        const mx = (l.x1 + l.x2) / 2;
        return <path key={i} d={`M${l.x1} ${l.y1} C${mx} ${l.y1}, ${mx} ${l.y2}, ${l.x2} ${l.y2}`} fill="none"
          stroke={COLORES[l.color][0]} strokeOpacity={l.nivel > 1 ? 0.55 : 0.85} strokeWidth={l.nivel > 1 ? 1.5 : 2.2} />;
      })}
      {nodos.map((n, i) => {
        const [fuerte, suave] = COLORES[n.color];
        const raiz = n.nivel === 0, rama = n.nivel === 1;
        return (
          <g key={i} transform={`translate(${n.x} ${n.y})`}>
            <rect width={n.w} height={n.h} rx={raiz ? 12 : 8} fill={raiz ? "#1d1b24" : rama ? suave : "#ffffff"}
              stroke={raiz ? "#1d1b24" : fuerte} strokeWidth={rama ? 1.8 : 1.2} />
            {n.ls.map((t, j) => (
              <text key={j} x={n.w / 2} y={(n.h - n.ls.length * ALTO_LINEA) / 2 + ALTO_LINEA * (j + 0.78)} textAnchor="middle"
                fontSize={raiz ? 15 : LETRA} fontWeight={raiz || rama ? 600 : 400} fill={raiz ? "#ffffff" : rama ? fuerte : "#2a2833"}>{t}</text>
            ))}
          </g>
        );
      })}
    </svg>
  );
}

// ---------------------------------------------------------------- el de conceptos (cajas y flechas con verbo)
function acomodarConceptos(k) {
  const nodos = (k.nodos || []).map((n) => ({ ...n, ...caja(n.nombre, 16, 2) }));
  const porId = Object.fromEntries(nodos.map((n) => [n.id, n]));
  const rel = (k.relaciones || []).filter((r) => porId[r.de] && porId[r.a]);
  const grado = {};
  rel.forEach((r) => { grado[r.de] = (grado[r.de] || 0) + 1; grado[r.a] = (grado[r.a] || 0) + 1; });
  // capas: desde el concepto más conectado, cada vecino una capa más abajo (los sueltos al final)
  const capa = {}, orden = [...nodos].sort((a, b) => (grado[b.id] || 0) - (grado[a.id] || 0));
  orden.forEach((ini) => {
    if (capa[ini.id] != null) return;
    const base = Object.keys(capa).length ? Math.max(...Object.values(capa)) + 1 : 0;
    capa[ini.id] = base; const cola = [ini.id];
    while (cola.length) {
      const id = cola.shift();
      rel.forEach((r) => {
        const otro = r.de === id ? r.a : r.a === id ? r.de : null;
        if (otro && capa[otro] == null) { capa[otro] = capa[id] + 1; cola.push(otro); }
      });
    }
  });
  const capas = [];
  nodos.forEach((n) => { (capas[capa[n.id]] = capas[capa[n.id]] || []).push(n); });
  // acomoda cada capa para que las flechas se crucen menos: por el promedio de la posición de sus vecinos de arriba
  const SEP_X = 46, SEP_Y = 100, anchoCapa = (c) => c.reduce((a, n) => a + n.w, 0) + (c.length - 1) * SEP_X;
  const ancho = Math.max(...capas.filter(Boolean).map(anchoCapa), 200);
  let y = 0;
  capas.forEach((c, i) => {
    if (!c) return;
    if (i > 0) c.sort((a, b) => {
      const pos = (n) => { const v = rel.filter((r) => r.de === n.id || r.a === n.id).map((r) => porId[r.de === n.id ? r.a : r.de]).filter((o) => o.cx != null);
        return v.length ? v.reduce((s, o) => s + o.cx, 0) / v.length : ancho / 2; };
      return pos(a) - pos(b);
    });
    let x = (ancho - anchoCapa(c)) / 2;
    const alto = Math.max(...c.map((n) => n.h));
    c.forEach((n) => { n.x = x; n.y = y + (alto - n.h) / 2; n.cx = x + n.w / 2; n.cy = n.y + n.h / 2; x += n.w + SEP_X; });
    y += alto + SEP_Y;
  });
  return { nodos, rel, porId, ancho, alto: y - SEP_Y };
}

// Las flechas y dónde va cada etiqueta, sin encimarse: entre cajas de la misma fila la flecha hace una curva por
// abajo (si no, la etiqueta queda tapada entre las dos cajas); en las demás, la etiqueta se corre a lo largo de la
// línea hasta un lugar libre de otras etiquetas y de las cajas.
function rutas({ nodos, rel, porId, ancho, alto }) {
  const ocupado = nodos.map((n) => ({ x: n.x - 4, y: n.y - 4, w: n.w + 8, h: n.h + 8 }));
  const choca = (r) => ocupado.some((o) => r.x < o.x + o.w && r.x + r.w > o.x && r.y < o.y + o.h && r.y + r.h > o.y);
  let abajo = alto;
  const curvas = {};                                 // varias curvas en la misma fila: cada una más honda
  const flechas = rel.map((r) => {
    const a = porId[r.de], b = porId[r.a];
    const lw = Math.max(40, (r.como || "").length * 6.4 + 14);
    if (Math.abs(a.cy - b.cy) < 6) {
      const fila = Math.round(a.cy), n = (curvas[fila] = (curvas[fila] || 0) + 1);
      const x1 = a.cx, x2 = b.cx, y0 = Math.max(a.y + a.h, b.y + b.h);
      const hondo = 26 + n * 14 + Math.abs(x2 - x1) * 0.08;
      const cy = y0 + hondo * 2 - 6;
      const lx = (x1 + x2) / 2, ly = y0 + hondo;
      ocupado.push({ x: lx - lw / 2, y: ly - 10, w: lw, h: 20 });
      abajo = Math.max(abajo, ly + 16);
      return { d: `M${x1} ${a.y + a.h} Q${lx} ${cy} ${x2} ${b.y + b.h + 2}`, como: r.como, lx, ly, lw };
    }
    const [x1, y1] = orilla(a, b.cx, b.cy), [x2, y2] = orilla(b, a.cx, a.cy);
    let mejor = null;
    for (const t of [0.5, 0.38, 0.62, 0.28, 0.72, 0.2, 0.8]) {
      const lx = x1 + (x2 - x1) * t, ly = y1 + (y2 - y1) * t, caja = { x: lx - lw / 2, y: ly - 10, w: lw, h: 20 };
      if (!choca(caja)) { mejor = { lx, ly, caja }; break; }
      if (!mejor) mejor = { lx, ly, caja };
    }
    if (r.como) ocupado.push(mejor.caja);
    return { d: `M${x1} ${y1} L${x2} ${y2}`, como: r.como, lx: mejor.lx, ly: mejor.ly, lw };
  });
  return { flechas, alto: abajo, ancho };
}

// dónde sale la línea de la orilla de una caja hacia (x, y)
function orilla(n, x, y) {
  const dx = x - n.cx, dy = y - n.cy;
  if (!dx && !dy) return [n.cx, n.cy];
  const t = Math.min(Math.abs((n.w / 2 + 3) / (dx || 1e-6)), Math.abs((n.h / 2 + 3) / (dy || 1e-6)));
  return [n.cx + dx * t, n.cy + dy * t];
}

function SvgConceptos({ k }) {
  const { nodos, flechas, ancho, alto } = useMemo(() => { const x = acomodarConceptos(k); return { ...x, ...rutas(x) }; }, [k]);
  const P = 20;
  return (
    <svg width={ancho + P * 2} height={alto + P * 2} viewBox={`${-P} ${-P} ${ancho + P * 2} ${alto + P * 2}`} className="diagrama" role="img" aria-label="Mapa de conceptos">
      <defs>
        <marker id="punta" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0 0 L10 5 L0 10 z" fill="#6b6878" />
        </marker>
      </defs>
      {flechas.map((f, i) => (
        <g key={i}>
          <path d={f.d} fill="none" stroke="#8d8a99" strokeWidth="1.4" markerEnd="url(#punta)" />
          {f.como && <>
            <rect x={f.lx - f.lw / 2} y={f.ly - 10} width={f.lw} height={20} rx={10} fill="var(--fondo-diagrama, #fff)" stroke="#d8d5e0" />
            <text x={f.lx} y={f.ly + 4} textAnchor="middle" fontSize="11.5" fill="#5d5a6a" fontStyle="italic">{f.como}</text>
          </>}
        </g>
      ))}
      {nodos.map((n, i) => {
        const [fuerte, suave] = COLORES[i % COLORES.length];
        return (
          <g key={n.id} transform={`translate(${n.x} ${n.y})`}>
            <rect width={n.w} height={n.h} rx={8} fill={suave} stroke={fuerte} strokeWidth="1.6" />
            {n.ls.map((t, j) => (
              <text key={j} x={n.w / 2} y={(n.h - n.ls.length * ALTO_LINEA) / 2 + ALTO_LINEA * (j + 0.78)} textAnchor="middle" fontSize={LETRA} fontWeight="600" fill={fuerte}>{t}</text>
            ))}
          </g>
        );
      })}
    </svg>
  );
}

// ---------------------------------------------------------------- el lienzo: mover, acercar, pantalla completa
function Lienzo({ children, alto = 470, completo, cerrar, abrir, titulo }) {
  const caja = useRef(null), dentro = useRef(null);
  const [zoom, setZoom] = useState(1);
  const [base, setBase] = useState(null);      // tamaño natural del dibujo
  const dedos = useRef(null);
  const png = useRef(null);
  useEffect(() => {             // la imagen lista de antemano (tarda un instante, sin trabar nada)
    let vivo = true; png.current = null;
    const t = setTimeout(() => hacerPng(dentro.current, titulo).then((f) => { if (vivo) png.current = f; }).catch(() => {}), 400);
    return () => { vivo = false; clearTimeout(t); };
  }, [children, titulo]);
  useLayoutEffect(() => {
    const svg = dentro.current && dentro.current.querySelector("svg"); const c = caja.current;
    if (!svg || !c) return;
    const w = +svg.getAttribute("width"), h = +svg.getAttribute("height");
    setBase({ w, h });
    const alAncho = (c.clientWidth - 8) / w;
    // en grande cabe todo; en la página, al ancho (pero sin hacer las letras tan chiquitas que no se lean)
    setZoom(completo ? Math.max(0.3, Math.min(1.2, alAncho, (c.clientHeight - 8) / h)) : Math.max(0.62, Math.min(1, alAncho)));
  }, [children, completo]);
  // dos dedos: acercar/alejar
  const empieza = (e) => {
    if (e.touches.length === 2) {
      const [a, b] = e.touches; dedos.current = { d: Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY), z: zoom };
    }
  };
  const mueve = (e) => {
    if (e.touches.length === 2 && dedos.current) {
      if (e.cancelable) e.preventDefault();
      const [a, b] = e.touches; const d = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
      setZoom(Math.max(0.3, Math.min(2.6, dedos.current.z * d / dedos.current.d)));
    }
  };
  useEffect(() => {
    const c = caja.current; if (!c) return;
    c.addEventListener("touchmove", mueve, { passive: false });
    return () => c.removeEventListener("touchmove", mueve);
  });
  const z = (f) => setZoom((x) => Math.max(0.3, Math.min(2.6, x * f)));
  const cuerpo = (
    <div className={"lienzo" + (completo ? " completo" : "")}>
      <div className="lienzo-zona" ref={caja} style={completo ? undefined : { height: base ? Math.min(alto, base.h * zoom + 12) : alto }}
        onTouchStart={(e) => { e.stopPropagation(); empieza(e); }} onTouchEnd={() => { dedos.current = null; }}>
        <div ref={dentro} className="lienzo-dibujo" style={base ? { width: base.w * zoom, height: base.h * zoom } : undefined}>
          <div style={{ transform: `scale(${zoom})`, transformOrigin: "0 0", width: base ? base.w : undefined }}>{children}</div>
        </div>
      </div>
      <div className="lienzo-botones">
        <button onClick={() => z(1 / 1.25)} aria-label="Alejar">−</button>
        <button onClick={() => z(1.25)} aria-label="Acercar">+</button>
        <button onClick={() => { if (png.current) compartir(png.current, titulo); else hacerPng(dentro.current, titulo).then((f) => f && compartir(f, titulo)); }} aria-label="Guardar o compartir el mapa"><svg width="18" height="18" viewBox="0 0 18 18"><path d="M9 2.5v9M5 8l4 4 4-4M3 15h12" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg></button>
        {completo ? <button className="ancho" onClick={cerrar}>Listo</button> : <button className="ancho" onClick={abrir}>Ver grande</button>}
      </div>
    </div>
  );
  if (!completo) return cuerpo;
  return createPortal(<div className="lienzo-velo"><div className="lienzo-tit">{titulo}</div>{cuerpo}</div>, document.body);
}

// el mapa como imagen PNG (nítida, con fondo blanco y su título). Se prepara apenas se dibuja el mapa para que al
// tocar «descargar» la hoja de compartir del iPhone salga al instante (Guardar en Archivos, Fotos, WhatsApp...)
async function hacerPng(caja, titulo) {
  const svg = caja && caja.querySelector("svg"); if (!svg) return null;
  const w = +svg.getAttribute("width"), h = +svg.getAttribute("height"), cab = titulo ? 46 : 0, k = 3;
  let xml = new XMLSerializer().serializeToString(svg).replace(/var\(--fondo-diagrama, #fff\)/g, "#ffffff");
  if (!/xmlns=/.test(xml)) xml = xml.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"');
  xml = xml.replace(/<svg([^>]*)>/, '<svg$1><style>text{font-family:-apple-system,"Segoe UI",Helvetica,Arial,sans-serif}</style>');
  const img = new Image();
  await new Promise((ok, mal) => { img.onload = ok; img.onerror = mal; img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(xml); });
  const c = document.createElement("canvas"); c.width = w * k; c.height = (h + cab) * k;
  const g = c.getContext("2d"); g.scale(k, k);
  g.fillStyle = "#ffffff"; g.fillRect(0, 0, w, h + cab);
  if (titulo) { g.fillStyle = "#1d1b24"; g.font = '600 18px -apple-system, "Segoe UI", Helvetica, Arial, sans-serif'; g.fillText(titulo, 18, 30); }
  g.drawImage(img, 0, cab, w, h);
  const blob = await new Promise((ok) => c.toBlob(ok, "image/png"));
  const nombre = (titulo || "Mapa").replace(/[\\/:*?"<>|]+/g, "").slice(0, 60) + ".png";
  return new File([blob], nombre, { type: "image/png" });
}

export function Diagrama({ tipo, m, k, titulo }) {
  const [grande, setGrande] = useState(false);
  const dibujo = tipo === "arbol" ? <SvgArbol m={m} /> : <SvgConceptos k={k} />;
  return (
    <>
      <Lienzo titulo={titulo} abrir={() => setGrande(true)}>{dibujo}</Lienzo>
      {grande && <Lienzo completo titulo={titulo} cerrar={() => setGrande(false)}>{dibujo}</Lienzo>}
    </>
  );
}

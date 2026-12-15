// Tu vida: lo que Ónix sabe de ti y te ayuda a llevar (lo que pidió Vero). Un menú con siete secciones, cada una
// lee y cambia nucleo/vida.py por /app/vida, directo y sin gastar Claude. Lo que sí necesita a Claude (el test
// largo, estimar la comida de una foto, armar un plan) se lo pide al chat de Ónix con `pedir`.
//
// Ideas tomadas de las apps que mejor lo hacen (los patrones, no su cara):
// - Hevy / Strong: la carga anterior a la vista al registrar, más/menos de un toque, PR marcado en el historial.
// - Cal AI / MyFitnessPal: un número grande de lo que te queda hoy, proteína aparte, foto para apuntar.
// - Copilot / YNAB: barra por categoría que avisa antes de pasarte, «te quedan $X» arriba.
// - Dex / Clay: cumpleaños con aviso días antes y una sugerencia de qué hacer.
// - Duolingo: siempre a la vista el siguiente paso, y la racha de días seguidos.
// - Finch / Rise: preguntas de una en una, con respuestas de un toque y todas saltables.
import { useEffect, useMemo, useRef, useState } from "react";
import { api, leer, guardar, dia, hora } from "./base.js";
import { Pantalla, Fila, Hoja, Esqueleto, Ico, useAviso, Interruptor } from "./ui.jsx";
import { Dividir } from "./dividir.jsx";
import { Figura } from "./figura.jsx";
import "./vida.css";

// ---------------------------------------------------------------- datos: una sola copia para todas las pantallas
const tienda = { v: leer("onix-vida", null), subs: new Set(), cargando: null };
const publicar = (v) => { tienda.v = v; if (v) guardar("onix-vida", v); tienda.subs.forEach((f) => f(v)); };
// la fecha de aquí (no la de UTC: toISOString después de las 6 pm en México ya era mañana)
const isoLocal = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
// «Hoy», «Mañana», «En 5 días» o, si ya pasó, «Venció hace 3 días»
const cuandoAt = (f) => f === 0 ? "Hoy" : f === 1 ? "Mañana" : f < 0 ? `Venció hace ${-f} día${f === -1 ? "" : "s"}` : `En ${f} días`;

// «1.5 min» → «1 min 30 s»; «2 min» igual
const descansoTxt = (d) => String(d || "").replace(/^(\d+)\.5 min$/, (_, m) => `${m} min 30 s`);

export async function vidaHacer(accion, datos = {}) {
  const x = await api("/app/vida", accion ? { accion, ...datos } : {});
  if (x && x.ok === false) throw new Error(x.error || "No se pudo");
  if (x && x.temas) publicar(x);
  return x;
}
function traer() {
  if (!tienda.cargando) tienda.cargando = vidaHacer().catch(() => null).finally(() => { tienda.cargando = null; });
  return tienda.cargando;
}
export function useVida() {
  const [v, setV] = useState(tienda.v);
  const [error, setError] = useState(null);
  useEffect(() => {
    tienda.subs.add(setV);
    traer().then((x) => { if (!x && !tienda.v) setError("No se pudo hablar con tu Ónix. Revisa que tu PC o tu nube estén prendidas."); });
    return () => { tienda.subs.delete(setV); };
  }, []);
  const aviso = useAviso();
  const hacer = async (accion, datos, decir = true) => {
    try { const x = await vidaHacer(accion, datos); if (decir && x && x.texto) aviso(String(x.texto).split("\n")[0]); return x; }
    catch (e) { aviso(e.message); return null; }
  };
  return { v, error, hacer, cargar: () => vidaHacer().catch(() => null) };
}

// ---------------------------------------------------------------- piezas
const tr = { fill: "none", stroke: "currentColor", strokeWidth: 1.6, strokeLinecap: "round", strokeLinejoin: "round" };
export const IcoV = {
  dividir: () => <svg width="18" height="18" viewBox="0 0 18 18"><circle cx="6" cy="6" r="2.4" {...tr} /><circle cx="12.5" cy="6.5" r="2" {...tr} /><path d="M2 15c.4-2.6 2-4 4-4s3.6 1.4 4 4M10.8 11.2c.5-.2 1.1-.3 1.7-.3 1.8 0 3.1 1.2 3.5 3.6" {...tr} /></svg>,
  notas: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M4 2.5h7.5l3 3v10H4z" {...tr} /><path d="M7 8h5M7 11h5M7 14h3" {...tr} /></svg>,
  conoceme: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M9 9.2a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM3.5 15.5c.6-2.9 2.8-4.4 5.5-4.4s4.9 1.5 5.5 4.4" {...tr} /></svg>,
  fechas: () => <svg width="18" height="18" viewBox="0 0 18 18"><rect x="2.5" y="3.5" width="13" height="12" rx="1.6" {...tr} /><path d="M2.5 7h13M6 2v3M12 2v3M6 10.5h2" {...tr} /></svg>,
  proyectos: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M2.5 5.5h5l1.5 1.5h6.5v8h-13z" {...tr} /><path d="M6 11h6" {...tr} /></svg>,
  aprender: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M3 14.5V4.2c2.3-.9 4.3-.6 6 .8 1.7-1.4 3.7-1.7 6-.8v10.3c-2.3-.9-4.3-.6-6 .8-1.7-1.4-3.7-1.7-6-.8ZM9 5v10" {...tr} /></svg>,
  gym: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M5 5.5v7M13 5.5v7M2.8 7.2v3.6M15.2 7.2v3.6M5 9h8" {...tr} strokeWidth="1.8" /></svg>,
  comida: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M5 2.5v5.2c0 1 .7 1.8 1.6 1.8M8.2 2.5v5.2c0 1-.7 1.8-1.6 1.8v6M6.6 2.5v4M13 15.5V2.6c-1.7.4-2.7 2.3-2.7 5.1 0 1.4.9 2 2.7 2" {...tr} /></svg>,
  dinero: () => <svg width="18" height="18" viewBox="0 0 18 18"><rect x="2" y="4.5" width="14" height="9" rx="1.4" {...tr} /><path d="M9 7v4M10.6 7.6c-.4-.5-1-.7-1.6-.7-.8 0-1.5.4-1.5 1.1 0 1.5 3.1.8 3.1 2.2 0 .7-.7 1.1-1.6 1.1-.7 0-1.3-.3-1.7-.8" {...tr} strokeWidth="1.3" /></svg>,
  camara: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M2.5 6a1.5 1.5 0 0 1 1.5-1.5h1.8L7 3h4l1.2 1.5H14A1.5 1.5 0 0 1 15.5 6v7.5A1.5 1.5 0 0 1 14 15H4a1.5 1.5 0 0 1-1.5-1.5Z" {...tr} /><path d="M9 12.4a2.6 2.6 0 1 0 0-5.2 2.6 2.6 0 0 0 0 5.2Z" {...tr} /></svg>,
  vence: () => <svg width="18" height="18" viewBox="0 0 18 18"><rect x="3" y="2.5" width="12" height="13" rx="1.6" {...tr} /><path d="M6 6h6M6 9h4M11.5 12.5l1.5 1.5" {...tr} /></svg>,
  super: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M2 3h2l1.6 8h8l1.4-5.5H5" {...tr} /><path d="M7 14.5h.01M13 14.5h.01" {...tr} strokeWidth="2.4" /></svg>,
  habitos: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M3 4.5h2M3 9h2M3 13.5h2M7.5 4.5h7.5M7.5 9h7.5M7.5 13.5h7.5" {...tr} /></svg>,
  animo: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M3 4.5A1.5 1.5 0 0 1 4.5 3h9A1.5 1.5 0 0 1 15 4.5v9a1.5 1.5 0 0 1-1.5 1.5h-9A1.5 1.5 0 0 1 3 13.5ZM6.2 10.6c.7.9 1.7 1.4 2.8 1.4s2.1-.5 2.8-1.4M6.8 7h.01M11.2 7h.01" {...tr} /></svg>,
  salud: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M9 15S2.5 11.2 2.5 6.8A3.3 3.3 0 0 1 9 5.2a3.3 3.3 0 0 1 6.5 1.6C15.5 11.2 9 15 9 15Z" {...tr} /><path d="M6 9h1.8l1-1.8 1.4 3.4 1-1.6H12" {...tr} strokeWidth="1.3" /></svg>,
  viajes: () => <svg width="18" height="18" viewBox="0 0 18 18"><path d="M2.5 10.5 15.5 5l-1.2-1.2-5.4 1.4L5.6 2.6 4.6 3.4l2 2.9-2.8.8-1.4-1-.9.6 1.6 2.3M2.5 15h13" {...tr} /></svg>,
  mas: () => <svg width="16" height="16" viewBox="0 0 16 16"><path d="M8 3v10M3 8h10" {...tr} strokeWidth="2" /></svg>,
  menos: () => <svg width="16" height="16" viewBox="0 0 16 16"><path d="M3 8h10" {...tr} strokeWidth="2" /></svg>,
  x: () => <svg width="14" height="14" viewBox="0 0 14 14"><path d="m3.5 3.5 7 7M10.5 3.5l-7 7" {...tr} /></svg>,
};

const pesos = (n) => (n == null ? "—" : "$" + Number(n).toLocaleString("es-MX", { maximumFractionDigits: n % 1 ? 2 : 0 }));
const numero = (n) => Number(n || 0).toLocaleString("es-MX", { maximumFractionDigits: 1 });
const MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
const fechaCorta = (f) => `${f.dia} de ${MESES[(f.mes || 1) - 1]}`;
const enCuanto = (n) => (n == null ? "" : n === 0 ? "hoy" : n === 1 ? "mañana" : n < 7 ? `en ${n} días` : n < 14 ? "la otra semana" : `en ${n} días`);
const NOMBRE_TEMA = { para_que: "Para qué me quieres", trabajo: "Trabajo", estudios: "Estudios", dinero: "Dinero", gym: "Gym",
  dieta: "Comida", metas: "Metas", gustos: "Gustos", rutina: "Rutina", personas: "Personas", busqueda: "Búsqueda de trabajo" };
const temaNombre = (t) => NOMBRE_TEMA[t] || t.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());

function Barra({ t, valor, de, unidad = "", pie, invertida, dinero, tono }) {
  const f = dinero ? pesos : numero;
  const pct = de ? Math.min(100, Math.round((valor / de) * 100)) : 0;
  const pasado = de && valor > de;
  return (
    <div className={"medidor" + (tono ? ` tono-${tono}` : "")}>
      <div className="m-cab"><span>{t}</span><span className="mono">{f(valor)}{unidad}{de ? <span className="v-de"> / {f(de)}{unidad}</span> : ""}</span></div>
      <div className="m-riel"><span style={{ width: `${pct}%` }} className={pasado && !invertida ? "alto" : ""} /></div>
      {pie && <div className="m-pie">{pie}</div>}
    </div>
  );
}
function Grupo({ titulo, der, pie, children, sinLista }) {
  return (
    <div className="grupo">
      {(titulo || der) && <div className="cab"><span>{titulo}</span>{der}</div>}
      {sinLista ? children : <div className="lista">{children}</div>}
      {pie && <div className="pie">{pie}</div>}
    </div>
  );
}
function Paso({ valor, cambiar, paso = 1, min = 0, unidad, ancho }) {
  const v = Number(valor) || 0;
  return (
    <div className={"v-paso" + (ancho ? " ancho" : "")}>
      <button aria-label="Menos" onClick={() => cambiar(Math.max(min, Math.round((v - paso) * 100) / 100))}><IcoV.menos /></button>
      <input inputMode="decimal" value={valor} onChange={(e) => cambiar(e.target.value.replace(",", "."))} onFocus={(e) => e.target.select()} />
      {unidad && <span className="v-unidad">{unidad}</span>}
      <button aria-label="Más" onClick={() => cambiar(Math.round((v + paso) * 100) / 100)}><IcoV.mas /></button>
    </div>
  );
}
function Chips({ opciones, valor, cambiar, multi }) {
  const es = (o) => (multi ? (valor || []).includes(o) : valor === o);
  return (
    <div className="chips envolver v-chips">
      {opciones.map((o) => <button key={o} className="chip" aria-pressed={es(o)}
        onClick={() => cambiar(multi ? (es(o) ? valor.filter((x) => x !== o) : [...(valor || []), o]) : es(o) ? "" : o)}>{o}</button>)}
    </div>
  );
}
const Quitar = ({ onClick, etiqueta = "Quitar" }) => <button className="v-quitar" aria-label={etiqueta} onClick={(e) => { e.stopPropagation(); onClick(); }}><IcoV.x /></button>;

// racha con perdón (como Brilliant): días seguidos con un paso hecho, donde un día suelto sin aprender no la rompe
function racha(planes) {
  const dias = new Set();
  (planes || []).forEach((p) => p.pasos.forEach((x) => { if (x.hecho && x.cuando) dias.add(new Date(x.cuando * 1000).toDateString()); }));
  const d = new Date(); let n = 0, perdon = 1;
  if (!dias.has(d.toDateString())) d.setDate(d.getDate() - 1);
  for (let k = 0; k < 400; k++) {
    if (dias.has(d.toDateString())) { n += 1; perdon = 1; }
    else if (perdon > 0 && n > 0) { perdon -= 1; }
    else break;
    d.setDate(d.getDate() - 1);
  }
  return n;
}

// ---------------------------------------------------------------- el inicio de Tu vida
// Como dice la investigación: arriba lo urgente de todas las secciones (se oculta si no hay nada), luego una
// cuadrícula de secciones con UN dato vivo cada una (sirve aunque no la abras), y todo con líneas, no tarjetas.
export const SECCIONES = [
  ["notas", "Notas", IcoV.notas],
  ["conoceme", "Conóceme", IcoV.conoceme],
  ["fechas", "Fechas", IcoV.fechas],
  ["proyectos", "Personas y pendientes", IcoV.proyectos],
  ["aprender", "Aprender", IcoV.aprender],
  ["gym", "Gym", IcoV.gym],
  ["comida", "Comida", IcoV.comida],
  ["dinero", "Dinero", IcoV.dinero],
  ["dividir", "Dividir gastos", IcoV.dividir],
  ["vencimientos", "Vencimientos", IcoV.vence],
  ["super", "Súper y casa", IcoV.super],
  ["habitos", "Hábitos", IcoV.habitos],
  ["animo", "Ánimo y diario", IcoV.animo],
  ["salud", "Medicinas y citas", IcoV.salud],
  ["viajes", "Viajes", IcoV.viajes],
];
// «Personas y pendientes» (antes «Proyectos y personas», que chocaba con Proyectos de video en Inicio; dic 2026)
export const TITULOS = { fechas: "Fechas importantes", proyectos: "Personas y pendientes" };
// Tu vida acomodada por temas (Salud también tiene su botón redondo en Inicio)
export const GRUPOS_VIDA = [
  ["Salud", ["comida", "gym", "salud", "habitos", "animo"], "verde"],
  ["Dinero y casa", ["dinero", "dividir", "vencimientos", "super"], "amarillo"],
  ["Tu día a día", ["notas", "fechas", "proyectos", "aprender", "viajes", "conoceme"], "azul"],
];
const SEC = (id) => SECCIONES.find((x) => x[0] === id);
function Rejilla({ ids, v, abrir, de, tono }) {
  return (
    <div className={"v-rejilla" + (tono ? ` tono-${tono}` : "")}>
      {ids.map(SEC).filter(Boolean).map(([id, t, I]) => { const [n, s] = dato(id, v); return (
        <button key={id} className="v-celda" onClick={() => abrir({ que: "vida_sec", id, titulo: TITULOS[id] || t, de })}>
          <span className="v-celda-t"><I />{t}</span>
          {n != null ? <span className="v-celda-n mono">{n}</span> : null}
          <span className="v-celda-s">{s}</span>
        </button>); })}
    </div>
  );
}
const sinNumeros = () => leer("onix-vida-sin-kcal", false);
// el dato vivo de cada sección: [número corto o null, texto]
function dato(id, v) {
  if (!v) return [null, ""];
  if (id === "dividir") return [null, "Con amigos, por link o QR"];
  if (id === "notas") { const n = (v.notas || []).filter((x) => !x.hecho).length; return n ? [String(n), `nota${n === 1 ? "" : "s"} pendiente${n === 1 ? "" : "s"}`] : [null, "Lo que le pides que anote"]; }
  if (id === "conoceme") { const n = v.temas.filter((t) => t.datos.length).length; return n ? [`${n}/${v.temas.length}`, "temas"] : [null, "Preguntas rápidas"]; }
  if (id === "fechas") { const f = v.fechas.find((x) => x.faltan != null); return f ? [f.faltan === 0 ? "Hoy" : `${f.faltan} d`, f.que] : [null, "Cumpleaños y fechas"]; }
  if (id === "proyectos") { const n = v.proyectos.reduce((a, p) => a + (p.pendientes || []).length, 0); return v.proyectos.length ? [String(n), `pendiente${n === 1 ? "" : "s"} en ${v.proyectos.length}`] : [null, "Quién está en qué"]; }
  if (id === "aprender") { const p = v.planes.find((x) => x.hechos < x.pasos.length); const r = racha(v.planes); return p ? [r > 1 ? `${r} d` : `${p.hechos}/${p.pasos.length}`, r > 1 ? "seguidos" : p.nombre] : [null, "Planes paso a paso"]; }
  if (id === "gym") { const e = v.gym.ejercicios[0]; return e ? [`${numero(e.ultimo.peso)}`, `kg ${e.nombre.toLowerCase()}`] : [null, "Rutina y cargas"]; }
  if (id === "comida") { const c = v.comida; if (sinNumeros()) return c.objetivo.proteina ? [`${numero(c.total.proteina)} g`, "proteína hoy"] : [null, c.hoy.length ? `${c.hoy.length} comidas hoy` : "Foto de tu comida"];
    return c.objetivo.kcal ? [numero(Math.max(0, c.objetivo.kcal - c.total.kcal)), "kcal quedan hoy"] : c.hoy.length ? [numero(c.total.kcal), "kcal hoy"] : [null, "Foto de tu comida"]; }
  if (id === "dinero") { const d = v.dinero; const tope = d.categorias.reduce((a, c) => a + (c.presupuesto || 0), 0) || d.entro; return tope ? [pesos(Math.max(0, tope - d.gastado)), "te quedan"] : d.gastado ? [pesos(d.gastado), "gastado"] : [null, "¿Me alcanza?"]; }
  if (id === "vencimientos") { const x = (v.vencimientos || []).find((y) => y.faltan != null && y.faltan >= -30); return x ? [x.faltan < 0 ? "Vencido" : `${x.faltan} d`, x.que] : [null, "INE, licencia, Spotify…"]; }
  if (id === "super") { const n = ((v.super && v.super.lista) || []).filter((x) => !x.hecho).length; const c = (v.casa || []).filter((x) => x.nivel >= 1).length; return n || c ? [String(n), `en la lista${c ? ` · ${c} quehacer${c > 1 ? "es" : ""}` : ""}`] : [null, "Lista y quehaceres"]; }
  if (id === "habitos") { const h = v.habitos || []; return h.length ? [`${h.filter((x) => x.hoy).length}/${h.length}`, "hoy"] : [null, "Por semana, sin culpa"]; }
  if (id === "animo") { const a = v.animo || {}; return a.hoy ? [CARAS[a.hoy.nivel - 1], "hoy"] : [null, "¿Cómo va tu día?"]; }
  if (id === "salud") { const s = v.salud || {}; const m = (s.meds || []).reduce((a, x) => a + x.horas.length - x.hoy.length, 0); const c = (s.citas || [])[0];
    return m ? [String(m), "tomas pendientes hoy"] : c ? [c.fecha ? c.fecha.slice(8, 10) + "/" + c.fecha.slice(5, 7) : "", c.nombre] : [null, "Medicinas y citas"]; }
  if (id === "viajes") { const x = (v.viajes || [])[0]; return x ? [x.faltan <= 0 ? "Ya" : `${x.faltan} d`, x.destino] : [null, "Checklist y fechas"]; }
  return [null, ""];
}

const SEC_DE = { fechas: "fechas", vencimientos: "vencimientos", salud: "salud", viajes: "viajes" };
function Atencion({ v, abrir }) {
  const at = v.atencion || [];
  if (!at.length) return null;
  const ir = (sec) => abrir({ que: "vida_sec", id: sec, titulo: TITULOS[sec] || SECCIONES.find((x) => x[0] === sec)[1] });
  return (
    <Grupo titulo="Atención">
      {at.map((x, k) => <Fila key={k} t={x.que} s={cuandoAt(x.faltan)}
        valor={<span className="mono">{x.faltan === 0 ? "Hoy" : x.faltan < 0 ? "Vencido" : `${x.faltan} d`}</span>} onClick={() => ir(SEC_DE[x.sec] || x.sec)} />)}
    </Grupo>
  );
}

export function TuVida({ abrir, atras, de = "Inicio" }) {
  const { v, error, cargar } = useVida();
  return (
    <Pantalla titulo="Tu vida" sub="Lo que Ónix sabe de ti para ayudarte sin que le expliques todo" recargar={cargar}
      izq={atras && <button className="atras" onClick={atras}><Ico.chevI /><span>{de}</span></button>}>
      {!v ? (error ? <Grupo><Fila chev={false} t="No se pudo leer Tu vida" s={error} /></Grupo> : <Esqueleto filas={7} />) : <>
        {GRUPOS_VIDA.map(([g, ids, tono]) => <div key={g} className="grupo">
          <div className="cab"><span>{g}</span></div>
          <Rejilla ids={ids} v={v} abrir={abrir} de="Tu vida" tono={tono} />
        </div>)}
        <Atencion v={v} abrir={abrir} />
        <div className="pie">Se guarda en tus compus y en tu nube, y Ónix lo usa cuando le pides algo. También aprende solo de lo que le platicas: «el 12 de marzo es el cumple de Ana», «agrega leche al súper».</div>
      </>}
    </Pantalla>
  );
}

// la tarjeta de Inicio: lo urgente de Tu vida (o la entrada si todavía no hay nada)
// Inicio, justo abajo de los botones redondos: tus notas pendientes a la vista al abrir la app. Se ponen al día al
// regresar a la app y cada 30 s, así lo que le dictas al atajo de Siri sale casi al momento.
// Los recordatorios («recuérdame cancelar Amazon Prime») se ven como los renglones de Tu vida: con mayúscula, de qué
// son y cuándo, y a la derecha cuántos días faltan en número grande. Salen en Inicio › Notas y dentro de Notas.
const mayus = (t) => String(t || "").replace(/^\s*\p{Ll}/u, (c) => c.toUpperCase());
const diasA = (ts) => { const d = new Date(ts * 1000), h = new Date();
  return Math.round((new Date(d.getFullYear(), d.getMonth(), d.getDate()) - new Date(h.getFullYear(), h.getMonth(), h.getDate())) / 86400000); };
function recordatoriosDe(viene) {
  const ahora = Date.now() / 1000 + (viene && viene.ahora && viene.recibido ? viene.ahora - viene.recibido : 0);
  return ((viene && (viene.recordatorios || viene.pendientes)) || []).filter((r) => r.tipo === "recordatorio" && r.cuando > ahora - 5)
    .sort((a, b) => a.cuando - b.cuando);
}
function FilaRecordatorio({ r }) {
  const f = diasA(r.cuando);
  const cuando = f === 0 ? `hoy a las ${hora(r.cuando)}` : f === 1 ? `mañana a las ${hora(r.cuando)}`
    : `${new Date(r.cuando * 1000).toLocaleDateString("es-MX", { weekday: "short", day: "numeric", month: "short" }).replace(/\./g, "").replace(",", "")}, ${hora(r.cuando)}`;
  return <Fila t={mayus(r.texto) || "Recordatorio"} s={<><span className="vt-tema tono-azul">Recordatorio</span>, {cuando}</>}
    valor={<Dias f={f} />} chev={false} />;
}

export function TarjetaNotas({ abrir, viene }) {
  const { v, hacer } = useVida();
  useEffect(() => {
    const ya = () => { if (document.visibilityState === "visible") traer(); };
    document.addEventListener("visibilitychange", ya);
    const id = setInterval(ya, 30000);
    return () => { document.removeEventListener("visibilitychange", ya); clearInterval(id); };
  }, []);
  const pend = ((v && v.notas) || []).filter((x) => !x.hecho);
  const ir = () => abrir({ que: "vida_sec", id: "notas", titulo: "Notas" });
  const recs = recordatoriosDe(viene);
  const total = pend.length + recs.length;
  return (
    <div className="grupo">
      <div className="cab"><span>Notas{total > 0 ? ` · ${total}` : ""}</span><button className="cab-ver" onClick={ir}>{pend.length > 4 ? "Ver todas" : "Abrir"}</button></div>
      <div className="lista">
        {recs.slice(0, 4).map((r) => <FilaRecordatorio key={r.id} r={r} />)}
        {pend.slice(0, 4).map((x) => <div key={x.id} className="fila v-pend v-nota" onClick={() => hacer("nota_hecha", { id: x.id, hecho: true }, false)}>
          <span className="v-check" aria-label="Marcar como hecha" />
          <span className="cuerpo"><div className="t">{mayus(x.texto)}</div>{x.sobre && <div className="s">{x.sobre}</div>}</span></div>)}
        {!total && <Fila icono={<IcoV.notas />} t="Sin notas pendientes" s="Escribe una o díctasela a Ónix" onClick={ir} />}
      </div>
    </div>
  );
}

// en Inicio cada pendiente dice de qué tema es (con el color apagado del tema) y cuánto falta en número grande
const GRUPO_DE = { fechas: "Tu día a día", viajes: "Tu día a día", vencimientos: "Dinero y casa", salud: "Salud" };
function TemaDe({ sec, faltan }) {
  const g = GRUPOS_VIDA.find((x) => x[0] === GRUPO_DE[sec]) || GRUPOS_VIDA.find((x) => x[1].includes(sec));
  const cuando = faltan < 0 ? cuandoAt(faltan) : "";
  return <><span className={"vt-tema" + (g ? ` tono-${g[2]}` : "")}>{g ? g[0] : "Tu vida"}</span>{cuando ? `, ${cuando.toLowerCase()}` : ""}</>;
}
function Dias({ f }) {
  if (f <= 0) return <span className={"vt-dias" + (f < 0 ? " urge" : "")}>{f === 0 ? "Hoy" : "Vencido"}</span>;
  return <span className="vt-dias"><b>{f}</b>{f === 1 ? "día" : "días"}</span>;
}
export function TarjetaVida({ abrir }) {
  const { v } = useVida();
  // lo urgente primero y, si es poco, lo que sigue aunque falte más: siempre tres renglones si tienes algo guardado
  const urgente = (v && v.atencion) || [];
  const ya = new Set(urgente.map((x) => (x.que || "").toLowerCase()));
  const at = [...urgente, ...((v && v.proximos) || []).filter((x) => !ya.has((x.que || "").toLowerCase()))];
  const p = v && v.viene && v.viene.pendiente;
  return (
    <div className="grupo">
      <div className="cab"><span>Tu vida</span><button className="cab-ver" onClick={() => abrir({ que: "vida" })}>Ver todo</button></div>
      <div className="lista">
        {at.slice(0, 3).map((x, k) => <Fila key={k} t={x.que} s={<TemaDe sec={x.sec} faltan={x.faltan} />}
          valor={<Dias f={x.faltan} />} onClick={() => abrir({ que: "vida_sec", id: SEC_DE[x.sec] || x.sec, titulo: TITULOS[x.sec] || SECCIONES.find((y) => y[0] === x.sec)[1] })} />)}
        {p && <Fila icono={<IcoV.proyectos />} t={p.que} s={[p.proyecto, p.quien, p.cuando].filter(Boolean).join(" · ")} onClick={() => abrir({ que: "vida_sec", id: "proyectos", titulo: "Personas y pendientes" })} />}
        {!at.length && !p && <Fila icono={<IcoV.conoceme />} t="Tu vida" s="Fechas, proyectos, gym, comida, dinero, súper y más" onClick={() => abrir({ que: "vida" })} />}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- una sección
export function SeccionVida({ id, titulo, atras, abrir, pedir, de = "Tu vida" }) {
  const { v, error, hacer, cargar } = useVida();
  const C = { conoceme: Conoceme, fechas: Fechas, proyectos: Proyectos, aprender: Aprender, gym: Gym, comida: Comida, dinero: Dinero,
    vencimientos: Vencimientos, super: Super, notas: Notas, dividir: Dividir, habitos: Habitos, animo: Animo, salud: Salud, viajes: Viajes }[id];
  return (
    <Pantalla titulo={titulo} recargar={cargar} izq={<button className="atras" onClick={atras}><Ico.chevI /><span>{de}</span></button>}>
      {!v ? (error ? <Grupo><Fila chev={false} t="No se pudo leer Tu vida" s={error} /></Grupo> : <Esqueleto filas={5} />)
        : C ? <C v={v} hacer={hacer} abrir={abrir} pedir={pedir} /> : null}
    </Pantalla>
  );
}

// ================================================================ Conóceme
// Las preguntas rápidas (la bienvenida usa las mismas): una por pantalla, con respuestas de un toque, todas saltables.
export const PREGUNTAS = [
  { tema: "para_que", p: "¿Qué quieres que haga por ti?", s: "Escoge las que quieras. Con eso sé qué preguntarte después.", multi: true,
    op: ["Recordarme cosas", "Organizar mi trabajo", "Cuidar mi dinero", "El gym", "Comer mejor", "Aprender algo", "Buscar trabajo", "Mis clases"] },
  { tema: "trabajo", p: "¿A qué te dedicas?", op: ["Estudio", "Trabajo", "Estudio y trabajo", "Tengo un negocio"], texto: "¿De qué? (carrera, puesto o negocio)" },
  { tema: "gym", p: "¿Vas al gym?", si: "El gym", op: ["No voy", "1 o 2 días", "3 o 4 días", "5 o más"], op2: ["Fuerza", "Músculo", "Bajar grasa", "Salud"], p2: "¿Para qué?" },
  { tema: "dieta", p: "¿Cómo quieres comer?", si: "Comer mejor", op: ["Bajar de peso", "Mantenerme", "Subir masa", "Solo comer mejor"], texto: "Algo que no comas (opcional)" },
  { tema: "dinero", p: "¿Cada cuándo te pagan?", si: "Cuidar mi dinero", op: ["Cada semana", "Cada quincena", "Cada mes", "Varía"], op2: ["Quiero ahorrar", "Tengo deudas", "Solo saber en qué se me va"], p2: "¿Y qué buscas?", multi2: true },
  { tema: "busqueda", p: "¿Qué trabajo buscas?", si: "Buscar trabajo", op: ["Medio tiempo", "Tiempo completo", "Prácticas", "Freelance"], op2: ["Remoto", "Presencial", "Me da igual"], texto: "Puesto o área" },
  { tema: "metas", p: "Algo que quieras lograr o aprender este año", texto: "Inglés, dibujar, terminar la tesis…" },
  { tema: "fechas", p: "Cumpleaños que no se te pueden pasar", s: "Te llega un aviso unos días antes con una idea de qué hacer.", cumples: true },
];

export function TestRapido({ alTerminar, desde = 0, compacto, ahoritaNo }) {
  const aviso = useAviso();
  const [i, setI] = useState(desde);
  const [r, setR] = useState({});
  const [elegidas, setElegidas] = useState([]);
  const [cumples, setCumples] = useState([{ quien: "", fecha: "" }]);
  // solo las preguntas de lo que escogiste en la primera (si no escogiste nada, todas)
  const lista = PREGUNTAS.filter((q) => !q.si || !elegidas.length || elegidas.includes(q.si));
  const q = lista[Math.min(i, lista.length - 1)];
  const guardarDato = (tema, dato) => dato && vidaHacer("perfil_guardar", { tema, dato }).catch((e) => aviso(e.message));
  const siguiente = async (saltar) => {
    if (!saltar) {
      if (q.cumples) {
        for (const c of cumples.filter((x) => x.quien.trim() && x.fecha))
          await vidaHacer("fecha_agregar", { que: `Cumpleaños de ${c.quien.trim()}`, fecha: c.fecha, anual: true, avisar_dias: 3 }).catch((e) => aviso(e.message));
      } else {
        const x = r[q.tema] || {};
        const partes = [].concat(x.a || [], x.b || [], (x.t || "").trim() || []).filter(Boolean);
        if (q.tema === "para_que") setElegidas(x.a || []);
        if (partes.length) guardarDato(q.tema, partes.join(", "));
      }
    }
    if (i + 1 >= lista.length) { alTerminar && alTerminar(); return; }
    setI(i + 1);
  };
  const pon = (k, val) => setR({ ...r, [q.tema]: { ...(r[q.tema] || {}), [k]: val } });
  const x = r[q.tema] || {};
  return (
    <div className={"v-test" + (compacto ? " compacto" : "")}>
      <div className="v-test-cuenta mono">{i + 1} de {lista.length}</div>
      <h2>{q.p}</h2>
      {q.s && <p className="v-tenue">{q.s}</p>}
      {q.op && <Chips opciones={q.op} multi={q.multi} valor={x.a || (q.multi ? [] : "")} cambiar={(val) => pon("a", val)} />}
      {q.op2 && <>{q.p2 && <div className="etiq">{q.p2}</div>}<Chips opciones={q.op2} multi={q.multi2} valor={x.b || (q.multi2 ? [] : "")} cambiar={(val) => pon("b", val)} /></>}
      {q.texto && <input className="campo v-test-texto" placeholder={q.texto} value={x.t || ""} onChange={(e) => pon("t", e.target.value)} maxLength={140} />}
      {q.cumples && <div className="v-cumples">
        {cumples.map((c, k) => <div key={k} className="v-cumple">
          <input className="campo" placeholder="Quién" value={c.quien} maxLength={40} onChange={(e) => setCumples(cumples.map((y, j) => (j === k ? { ...y, quien: e.target.value } : y)))} />
          <input className="campo" type="date" value={c.fecha} onChange={(e) => setCumples(cumples.map((y, j) => (j === k ? { ...y, fecha: e.target.value } : y)))} />
        </div>)}
        {cumples.length < 8 && <button className="v-link" onClick={() => setCumples([...cumples, { quien: "", fecha: "" }])}>Agregar otro</button>}
      </div>}
      <div className="v-test-botones">
        <button className="btn" onClick={() => siguiente(false)}>{i + 1 >= lista.length ? "Listo" : "Seguir"}</button>
        <button className="btn borde" onClick={() => siguiente(true)}>Saltar esta</button>
        {ahoritaNo && <button className="v-link" onClick={ahoritaNo}>Ahorita no, después</button>}
      </div>
    </div>
  );
}

function Conoceme({ v, hacer, pedir }) {
  const aviso = useAviso();
  const [test, setTest] = useState(false);
  const [nuevo, setNuevo] = useState(null);         // {tema, dato}
  return <>
    <div className="pad-h v-acciones">
      <button className="btn" onClick={() => setTest(true)}>Preguntas rápidas</button>
      {pedir && <button className="btn borde" onClick={() => pedir("Hazme el test para conocerme")}>Platícalo con Ónix</button>}
    </div>
    <div className="pie">Las rápidas son de un toque y no gastan nada. Con Ónix es una plática: pregunta más a fondo.</div>
    {v.temas.filter((t) => t.datos.length).map((t) => (
      <Grupo key={t.tema} titulo={temaNombre(t.tema)} der={<button className="cab-ver" onClick={() => setNuevo({ tema: t.tema, dato: "" })}>Agregar</button>}>
        {t.datos.map((d) => <div key={d} className="fila v-dato"><span className="cuerpo"><div className="t multi">{d}</div></span>
          <Quitar etiqueta={`Quitar «${d}»`} onClick={async () => { await hacer("perfil_quitar", { tema: t.tema, dato: d }, false); aviso("Quitado", { t: "Deshacer", hacer: () => hacer("perfil_guardar", { tema: t.tema, dato: d }, false) }); }} /></div>)}
      </Grupo>
    ))}
    {v.temas.some((t) => !t.datos.length) && <Grupo titulo="Todavía sin datos">
      {v.temas.filter((t) => !t.datos.length).map((t) => <Fila key={t.tema} t={temaNombre(t.tema)} s={t.que ? t.que.replace(/^./, (c) => c.toUpperCase()) : ""} onClick={() => setNuevo({ tema: t.tema, dato: "" })} />)}
    </Grupo>}
    <Hoja abierta={test} cerrar={() => setTest(false)} titulo="Que te conozca">
      {test && <div className="pad"><TestRapido compacto alTerminar={() => { setTest(false); vidaHacer().catch(() => {}); }} /></div>}
    </Hoja>
    <Hoja abierta={!!nuevo} cerrar={() => setNuevo(null)} titulo={nuevo ? temaNombre(nuevo.tema) : ""}>
      {nuevo && <div className="pad">
        <input className="campo" autoFocus placeholder="Escríbelo en una frase" value={nuevo.dato} maxLength={200} onChange={(e) => setNuevo({ ...nuevo, dato: e.target.value })} />
        <button className="btn v-mt" disabled={!nuevo.dato.trim()} onClick={async () => { await hacer("perfil_guardar", nuevo); setNuevo(null); }}>Guardar</button>
      </div>}
    </Hoja>
  </>;
}

// ================================================================ Fechas
function Fechas({ v, hacer, pedir }) {
  const [nueva, setNueva] = useState(null);
  const lista = v.fechas;
  const en = (a, b) => lista.filter((f) => f.faltan != null && f.faltan >= a && f.faltan <= b);
  const grupos = [["Hoy", en(0, 0)], ["Esta semana", en(1, 7)], ["Este mes", en(8, 31)], ["Más adelante", lista.filter((f) => f.faltan == null || f.faltan > 31)]];
  const fila = (f) => (
    <div key={f.id} className="fila v-fecha">
      <span className="v-dia mono"><b>{f.dia}</b><span>{MESES[(f.mes || 1) - 1].slice(0, 3)}</span></span>
      <span className="cuerpo"><div className="t">{f.que}</div><div className="s">{[f.faltan != null ? enCuanto(f.faltan) : "ya pasó", f.anual ? "cada año" : null, `aviso ${f.avisar_dias} d antes`].filter(Boolean).join(" · ")}</div></span>
      {pedir && /cumple/i.test(f.que) && f.faltan === 0 && <button className="v-mini" onClick={() => pedir(`Hoy es el ${f.que.toLowerCase()}: escríbeme una felicitación corta y natural, con lo que sabes de esa persona, para que yo la mande`)}>Felicitar</button>}
      {pedir && /cumple/i.test(f.que) && f.faltan != null && f.faltan > 0 && f.faltan <= 14 && <button className="v-mini" onClick={() => pedir(`Dame 3 ideas de regalo para el ${f.que.toLowerCase()} (es ${enCuanto(f.faltan)}), según lo que sabes de esa persona, con link para comprarlas`)}>Ideas</button>}
      <Quitar onClick={() => hacer("fecha_quitar", { id: f.id })} />
    </div>
  );
  return <>
    <div className="pad-h v-acciones"><button className="btn" onClick={() => setNueva({ que: "", fecha: "", anual: true, avisar_dias: 3 })}>Nueva fecha</button></div>
    <div className="pie">Días antes te llega un recordatorio a las 9 con una sugerencia. También se las puedes decir: «el 12 de marzo es el cumple de Ana».</div>
    {grupos.map(([t, l]) => l.length > 0 && <Grupo key={t} titulo={t}>{l.map(fila)}</Grupo>)}
    {!lista.length && <Grupo><Fila chev={false} t="Sin fechas todavía" s="Agrega cumpleaños, aniversarios, viajes o entregas" /></Grupo>}
    <Hoja abierta={!!nueva} cerrar={() => setNueva(null)} titulo="Nueva fecha">
      {nueva && <div className="pad">
        <div className="etiq">Qué es</div>
        <input className="campo" autoFocus placeholder="Cumpleaños de Ana" value={nueva.que} maxLength={120} onChange={(e) => setNueva({ ...nueva, que: e.target.value })} />
        <div className="etiq">Cuándo</div>
        <input className="campo" type="date" value={nueva.fecha} onChange={(e) => setNueva({ ...nueva, fecha: e.target.value })} />
        <div className="etiq">Se repite</div>
        <div className="seg-ajuste"><button aria-pressed={nueva.anual} onClick={() => setNueva({ ...nueva, anual: true })}>Cada año</button><button aria-pressed={!nueva.anual} onClick={() => setNueva({ ...nueva, anual: false })}>Solo esta vez</button></div>
        <div className="etiq">Avísame antes</div>
        <div className="seg-ajuste">{[1, 3, 7, 14].map((n) => <button key={n} aria-pressed={nueva.avisar_dias === n} onClick={() => setNueva({ ...nueva, avisar_dias: n })}>{n === 1 ? "1 día" : `${n} días`}</button>)}</div>
        <button className="btn v-mt" disabled={!nueva.que.trim() || !nueva.fecha} onClick={async () => { const x = await hacer("fecha_agregar", nueva); if (x) setNueva(null); }}>Guardar</button>
      </div>}
    </Hoja>
  </>;
}

// ================================================================ Personas y pendientes (antes «Proyectos y personas»)
function Proyectos({ v, hacer, pedir }) {
  const [abierto, setAbierto] = useState(null);      // id del proyecto
  const [nuevo, setNuevo] = useState(null);
  const [persona, setPersona] = useState(null);
  const [pend, setPend] = useState("");
  const [vista, setVista] = useState("proyectos");
  const p = v.proyectos.find((x) => x.id === abierto);
  return <>
    <div className="pad-h"><div className="seg-ajuste"><button aria-pressed={vista === "proyectos"} onClick={() => setVista("proyectos")}>Proyectos</button><button aria-pressed={vista === "personas"} onClick={() => setVista("personas")}>Personas</button></div></div>
    {vista === "proyectos" ? <>
      <Grupo der={<button className="cab-ver" onClick={() => setNuevo({ nombre: "", estado: "" })}>Nuevo</button>} titulo={`${v.proyectos.length} proyecto${v.proyectos.length === 1 ? "" : "s"}`}>
        {v.proyectos.map((x) => <Fila key={x.id} multi t={x.nombre} s={[x.estado || "Sin estado", (x.pendientes || []).length ? `${x.pendientes.length} pendiente${x.pendientes.length > 1 ? "s" : ""}` : null, (x.personas || []).slice(0, 3).join(", ")].filter(Boolean).join(" · ")} onClick={() => setAbierto(x.id)} />)}
        {!v.proyectos.length && <Fila chev={false} t="Sin proyectos" s="Crea uno o dile a Ónix «el proyecto X va en bocetos, está Luis»" />}
      </Grupo>
      <div className="pie">Si grabas una junta y se menciona un proyecto, sus pendientes llegan aquí solos.</div>
    </> : <>
      <Grupo titulo={`${v.personas.length} persona${v.personas.length === 1 ? "" : "s"}`} der={<button className="cab-ver" onClick={() => setPersona({ nombre: "", rol: "", disponibilidad: "", nuevo: true })}>Nueva</button>}>
        {v.personas.map((x) => <Fila key={x.id} multi t={x.nombre + (x.rol ? ` · ${x.rol}` : "")} s={[(x.proyectos || []).join(", "), x.disponibilidad && `Disponible: ${x.disponibilidad}`].filter(Boolean).join(" · ") || "Sin proyectos"} onClick={() => setPersona({ ...x })} />)}
        {!v.personas.length && <Fila chev={false} t="Sin personas" s="Se agregan solas cuando las pones en un proyecto" />}
      </Grupo>
    </>}
    <Hoja abierta={!!p} cerrar={() => setAbierto(null)} titulo={p ? p.nombre : ""}>
      {p && <div className="pad">
        <div className="etiq">Estado</div>
        <CampoGuarda valor={p.estado || ""} placeholder="En qué va" guardar={(estado) => hacer("proyecto", { nombre: p.nombre, estado }, false)} />
        <div className="etiq">Siguiente paso</div>
        <CampoGuarda valor={p.siguiente || ""} placeholder="Lo que sigue" guardar={(siguiente) => hacer("proyecto", { nombre: p.nombre, siguiente }, false)} />
        <div className="etiq-fila"><span className="etiq">Pendientes</span></div>
        <div className="lista v-borde">
          {(p.pendientes || []).map((x) => <div key={x.que} className="fila v-pend">
            <button className="v-check" aria-label="Hecho" onClick={() => hacer("proyecto", { nombre: p.nombre, hecho: x.que })} />
            <span className="cuerpo"><div className="t multi">{x.que}</div>{(x.quien || x.cuando) && <div className="s">{[x.quien, x.cuando].filter(Boolean).join(" · ")}</div>}</span>
          </div>)}
          <div className="fila v-pend"><span className="v-check v-hueco" /><input className="v-in" placeholder="Agregar pendiente" value={pend} maxLength={300}
            onChange={(e) => setPend(e.target.value)} onKeyDown={async (e) => { if (e.key === "Enter" && pend.trim()) { await hacer("proyecto", { nombre: p.nombre, pendiente: pend.trim() }, false); setPend(""); } }} /></div>
        </div>
        <div className="etiq">Personas</div>
        <div className="chips envolver v-chips">{(p.personas || []).map((n) => <span key={n} className="chip">{n}</span>)}
          <CampoChip placeholder="+ Persona" agregar={(n) => hacer("proyecto", { nombre: p.nombre, personas: [n] }, false)} /></div>
        <div className="etiq">Procesos y SOPs</div>
        {(p.procesos || []).map((x, k) => <div key={k} className="v-proceso">{x}</div>)}
        <CampoGuarda largo valor="" placeholder="Pega o escribe cómo se hace algo (pasos)" limpiar guardar={(procesos) => procesos && hacer("proyecto", { nombre: p.nombre, procesos }, false)} />
        {pedir && <button className="btn borde v-mt" onClick={() => { setAbierto(null); pedir(`Revisa los procesos y pendientes del proyecto ${p.nombre}: ¿qué falta, qué paso se me está olvidando y qué le pido a quién?`); }}>¿Qué me falta? (Ónix)</button>}
        <button className="btn texto v-peligro v-mt" onClick={() => { hacer("proyecto_quitar", { id: p.id }); setAbierto(null); }}>Quitar proyecto</button>
      </div>}
    </Hoja>
    <Hoja abierta={!!nuevo} cerrar={() => setNuevo(null)} titulo="Nuevo proyecto">
      {nuevo && <div className="pad">
        <input className="campo" autoFocus placeholder="Nombre del proyecto" value={nuevo.nombre} maxLength={80} onChange={(e) => setNuevo({ ...nuevo, nombre: e.target.value })} />
        <input className="campo v-mt-c" placeholder="En qué va (opcional)" value={nuevo.estado} maxLength={200} onChange={(e) => setNuevo({ ...nuevo, estado: e.target.value })} />
        <button className="btn v-mt" disabled={!nuevo.nombre.trim()} onClick={async () => { await hacer("proyecto", { nombre: nuevo.nombre.trim(), estado: nuevo.estado || "Empezando" }, false); setNuevo(null); }}>Crear</button>
      </div>}
    </Hoja>
    <Hoja abierta={!!persona} cerrar={() => setPersona(null)} titulo={persona && !persona.nuevo ? persona.nombre : "Nueva persona"}>
      {persona && <div className="pad">
        {persona.nuevo && <><div className="etiq">Nombre</div><input className="campo" autoFocus value={persona.nombre} maxLength={60} onChange={(e) => setPersona({ ...persona, nombre: e.target.value })} /></>}
        <div className="etiq">Qué hace</div>
        <input className="campo" placeholder="Diseñador, mi jefa, cliente" value={persona.rol || ""} maxLength={120} onChange={(e) => setPersona({ ...persona, rol: e.target.value })} />
        <div className="etiq">Cuándo tiene tiempo</div>
        <input className="campo" placeholder="Martes y jueves en la tarde" value={persona.disponibilidad || ""} maxLength={200} onChange={(e) => setPersona({ ...persona, disponibilidad: e.target.value })} />
        {(persona.proyectos || []).length > 0 && <div className="pie v-pie0">En: {persona.proyectos.join(", ")}</div>}
        <button className="btn v-mt" disabled={!String(persona.nombre || "").trim()} onClick={async () => { await hacer("persona", { nombre: persona.nombre, rol: persona.rol, disponibilidad: persona.disponibilidad }, false); setPersona(null); }}>Guardar</button>
        {!persona.nuevo && <button className="btn texto v-peligro v-mt" onClick={() => { hacer("persona_quitar", { id: persona.id }); setPersona(null); }}>Quitar</button>}
      </div>}
    </Hoja>
  </>;
}
function CampoGuarda({ valor, guardar, placeholder, largo, limpiar }) {
  const [x, setX] = useState(valor);
  useEffect(() => setX(valor), [valor]);
  const listo = () => { if (x.trim() !== (valor || "").trim()) { guardar(x.trim()); if (limpiar) setX(""); } };
  return largo ? <textarea className="campo area" rows={3} placeholder={placeholder} value={x} maxLength={1500} onChange={(e) => setX(e.target.value)} onBlur={listo} />
    : <input className="campo" placeholder={placeholder} value={x} maxLength={300} onChange={(e) => setX(e.target.value)} onBlur={listo} onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()} />;
}
function CampoChip({ agregar, placeholder }) {
  const [x, setX] = useState("");
  return <input className="chip v-chip-in" placeholder={placeholder} value={x} maxLength={40} onChange={(e) => setX(e.target.value)}
    onKeyDown={(e) => { if (e.key === "Enter" && x.trim()) { agregar(x.trim()); setX(""); } }} onBlur={() => { if (x.trim()) { agregar(x.trim()); setX(""); } }} />;
}

// ================================================================ Aprender
function Aprender({ v, hacer, pedir }) {
  const [nuevo, setNuevo] = useState("");
  const r = racha(v.planes);
  return <>
    {v.planes.length > 0 && r > 0 && <div className="v-racha"><span className="mono">{r}</span><span>{r === 1 ? "día seguido aprendiendo" : "días seguidos aprendiendo"}</span></div>}
    {v.planes.map((p) => {
      const sig = p.pasos.findIndex((x) => !x.hecho);
      return (
        <Grupo key={p.id} titulo={p.nombre} der={<span className="mono">{p.hechos}/{p.pasos.length}</span>} sinLista>
          <div className="pad-h"><div className="m-riel"><span style={{ width: `${Math.round((p.hechos / Math.max(1, p.pasos.length)) * 100)}%` }} /></div></div>
          {sig >= 0 && <div className="v-sigue"><div className="v-sigue-e">Lo que sigue</div><div className="v-sigue-t">{p.pasos[sig].que}</div>
            <button className="btn" onClick={() => hacer("plan_paso", { id: p.id, i: sig, hecho: true })}>Ya lo hice</button></div>}
          <div className="lista">
            {p.pasos.map((x, k) => <div key={k} className={"fila v-pend" + (x.hecho ? " hecho" : "") + (k === sig ? " actual" : "")}>
              <button className={"v-check" + (x.hecho ? " si" : "")} aria-label={x.hecho ? "Regresar" : "Hecho"} onClick={() => hacer("plan_paso", { id: p.id, i: k, hecho: !x.hecho }, false)}>{x.hecho && <Ico.check />}</button>
              <span className="cuerpo"><div className="t multi">{x.que}</div></span>
            </div>)}
          </div>
          <div className="pad-h v-fila-acc"><button className="v-link" onClick={() => hacer("plan_quitar", { id: p.id })}>Quitar plan</button></div>
        </Grupo>
      );
    })}
    <Grupo titulo={v.planes.length ? "Otro plan" : "Aprende algo nuevo"} sinLista>
      <div className="pad-h">
        <input className="campo" placeholder="Qué quieres aprender" value={nuevo} maxLength={120} onChange={(e) => setNuevo(e.target.value)} />
        <button className="btn v-mt-c" disabled={!nuevo.trim() || !pedir} onClick={() => { pedir(`Ármame un plan para aprender ${nuevo.trim()}: pasos chicos, en orden, con recursos reales, y guárdalo con vida plan_crear`, null, `Ármame un plan para aprender ${nuevo.trim()}`); setNuevo(""); }}>Que Ónix me arme el plan</button>
      </div>
      <div className="pie">Ónix lo arma con pasos chicos y recursos reales, y aquí lo vas palomeando.</div>
    </Grupo>
  </>;
}

// ================================================================ Gym
// ---------------------------------------------------------------- armar tu rutina (cuestionario → nucleo/rutina.py)
// Como Hevy Trainer, Gravl o Boostcamp: una pregunta por pantalla, con «Paso 3 de 8» y Atrás; al final una vista previa
// con el porqué y «Guardar». Las series, reps y descansos los decide el código, no Claude.
const SEMANA = [["lunes", "Lun"], ["martes", "Mar"], ["miercoles", "Mié"], ["jueves", "Jue"], ["viernes", "Vie"], ["sabado", "Sáb"], ["domingo", "Dom"]];
const SALUD_GYM = [
  ["corazon", "Un médico me dijo que tengo algo del corazón o presión alta"],
  ["pecho", "Siento dolor en el pecho al hacer ejercicio o en reposo"],
  ["mareo", "Me he mareado fuerte o desmayado en el último año"],
  ["cronica", "Tengo otra enfermedad crónica o tomo medicina para una"],
  ["huesos", "Tengo una lesión de huesos o articulaciones que puede empeorar"],
  ["supervisado", "Un médico me dijo que solo haga ejercicio supervisado"],
  ["embarazo", "Estoy embarazada"],
];
const CASA_GYM = [["mesa", "Una mesa firme, sin pata en medio"], ["puerta", "Una puerta que cierre firme y una toalla"],
  ["silla", "Una silla firme o un banco"], ["toalla", "Una toalla y piso liso"], ["mochila", "Una mochila que pueda cargar con libros"],
  ["escalon", "Un escalón o cajón"], ["ligas", "Ligas de resistencia"], ["barra_dominadas", "Una barra para dominadas"]];
const conMayus = (t) => t ? t[0].toUpperCase() + t.slice(1) : t;
const yLista = (xs) => xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} y ${xs[xs.length - 1]}`;
const tanque = (e) => e.tiempo ? "Para antes de perder la forma" : `Deja ${e.rir} en el tanque`;

// «Cómo hacerlo»: la figurita que se mueve (figura.jsx), qué es, qué necesitas, pasos, errores y con qué cambiarlo.
// Texto de nucleo/guia_ejercicios.py, escrito para Ónix.
function ComoHacerlo({ e, cerrar, cambiar }) {
  return <Hoja abierta={!!e} cerrar={cerrar} titulo={e ? e.nombre : ""}>
    {e && <div className="pad v-como">
      {e.anim && <Figura anim={e.anim} nombre={e.nombre} />}
      {e.que && <p className="v-como-que">{e.que}</p>}
      <dl className="v-como-datos">
        {e.usa && <div><dt>Necesitas</dt><dd>{conMayus(e.usa)}</dd></div>}
        <div><dt>Trabaja</dt><dd>{e.musculo}{e.ayudan && e.ayudan.length ? `, con ayuda de ${yLista(e.ayudan).toLowerCase()}` : ""}</dd></div>
        <div><dt>En tu rutina</dt><dd>{e.series} × {e.reps}. {tanque(e)}.</dd></div>
      </dl>
      {e.pasos && <><h3 className="v-como-h">Cómo se hace</h3><ol className="v-como-pasos">{e.pasos.map((x) => <li key={x}>{x}</li>)}</ol></>}
      {e.ojo && <><h3 className="v-como-h">Cuidado con</h3><ul className="v-como-ojo">{e.ojo.map((x) => <li key={x}>{x}</li>)}</ul></>}
      {cambiar && e.alternativas && e.alternativas.length > 0 && <>
        <h3 className="v-como-h">Cambiar por otro</h3>
        <div className="v-como-s">Del mismo movimiento y con lo que tienes.</div>
        <div className="v-como-alt">{e.alternativas.map((a) => <button key={a.id} className="v-como-op" onClick={() => cambiar(e, a)}>
          <span className="t">{a.nombre}</span>
          {(a.que || a.usa) && <span className="s">{a.usa ? `Necesitas ${a.usa}. ` : ""}{a.que}</span>}
        </button>)}</div>
      </>}
    </div>}
  </Hoja>;
}

function ArmarRutina({ v, hacer }) {
  const plan = v.gym_plan;
  const [r, setR] = useState(null);
  const [abierta, setAbierta] = useState(false);     // cerrar la hoja no borra lo que llevas contestado
  const [paso, setPaso] = useState(0);
  const [vista, setVista] = useState(null);
  const [error, setError] = useState("");
  const [como, setComo] = useState(null);           // el ejercicio de «Cómo hacerlo»
  const [cambiado, setCambiado] = useState(false);  // hay algo que guardar (vista nueva o un ejercicio cambiado)
  const aviso = useAviso();
  const edadDieta = v.dieta && v.dieta.datos && v.dieta.datos.edad;
  const desde = (prev, salud) => ({ objetivo: prev.objetivo || "", nivel: prev.nivel || "", dias: prev.dias || [], minutos: prev.minutos || 60,
    equipo: prev.equipo || "", lesiones: prev.lesiones || [], prioridad: prev.prioridad || [], salud, edad: prev.edad || edadDieta || "",
    casa: prev.casa || [], lagartijas: prev.lagartijas || "", variedad: prev.variedad || "normal", cambios: prev.cambios || {} });
  const empezar = () => {
    setAbierta(true);
    if (r && !vista) return;                          // sigues donde te quedaste
    setR({ ...desde((plan && plan.respuestas) || {}, []), cambios: {} });
    setPaso(0); setVista(null); setError("");
  };
  // tu rutina guardada se abre tal cual; desde ahí puedes ver cómo se hace cada ejercicio y cambiarlo
  const verGuardada = () => {
    const prev = plan.respuestas || {};
    setR(desde(prev, prev.parq ? ["antes"] : [])); setVista(plan); setCambiado(false); setError(""); setAbierta(true);
  };
  const una = (k, val) => setR({ ...r, [k]: val });
  const varias = (k, val, tope = 9) => setR({ ...r, [k]: r[k].includes(val) ? r[k].filter((x) => x !== val) : [...r[k], val].slice(-tope) });
  // todas las opciones del mismo tamaño: en rejilla de columnas iguales (1 si son largas, 7 los días)
  const chips = (k, ops, multi, tope, cols = 2) => <div className="v-cuest-ops" style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>{ops.map(([id, t]) =>
    <button key={id} className="v-cuest-op" aria-pressed={multi ? r[k].includes(id) : r[k] === id} onClick={() => multi ? varias(k, id, tope) : una(k, id)}>{t}</button>)}</div>;
  const enCasaDe = (rr) => rr && (rr.equipo === "peso_corporal" || rr.equipo === "casa_mancuernas");
  const enCasa = enCasaDe(r);
  const PASOS = r ? [
    ["¿Qué quieres lograr?", null, chips("objetivo", [["musculo", "Ganar músculo"], ["fuerza", "Más fuerza"], ["bajar", "Bajar grasa"], ["salud", "Salud y condición"]]), !!r.objetivo],
    ["¿Cuánto llevas entrenando sin parar?", "Cuenta solo el tiempo seguido, sin pausas de meses.",
      chips("nivel", [["nuevo", "Nunca he entrenado"], ["principiante", "Menos de 1 año"], ["intermedio", "De 1 a 3 años"], ["avanzado", "Más de 3 años"]], false, 9, 1), !!r.nivel],
    ["¿Qué días puedes ir?", r.dias.length ? `${r.dias.length} ${r.dias.length === 1 ? "día" : "días"} a la semana${r.dias.length > 6 ? ": se arman 6 y uno es de descanso" : ""}` : "Escoge los días que de verdad puedes. Si un día faltas, sigues con la sesión que tocaba.",
      chips("dias", SEMANA, true, 9, 7), r.dias.length >= 2],
    ["¿Cuánto tiempo tienes por sesión?", "Contando calentamiento y descansos.", chips("minutos", [[30, "30 min"], [45, "45 min"], [60, "1 hora"], [75, "1 h 15 min"], [90, "1 h 30 min"], [120, "2 horas"]], false, 9, 3), !!r.minutos],
    ["¿Dónde entrenas?", "Solo salen ejercicios que puedas hacer ahí.",
      chips("equipo", [["gym_completo", "Gym completo, con racks y barras"], ["gym_maquinas", "Gym de máquinas, tipo Smart Fit"], ["casa_mancuernas", "En casa con mancuernas"], ["peso_corporal", "Solo con mi peso"]], false, 9, 1), !!r.equipo],
    ...(enCasa ? [
      ["¿Qué tienes en casa?", "Sin máquinas, pero para jalar sí necesitas de dónde agarrarte. Con una mesa firme o una toalla en la puerta ya puedes trabajar espalda. Marca todo lo que tengas.",
        chips("casa", CASA_GYM, true, 9, 1), true],
      ["¿Cuántas lagartijas seguidas te salen ahorita?", "Bien hechas, con el cuerpo recto. Con eso escojo qué tan difíciles van los ejercicios de empuje.",
        chips("lagartijas", [["0", "Ninguna"], ["1-5", "De 1 a 5"], ["6-15", "De 6 a 15"], ["15+", "Más de 15"]]), !!r.lagartijas],
    ] : []),
    ["¿Algo te duele o tienes alguna lesión?", "Quito los ejercicios que cargan esa zona. Si no, sigue.",
      chips("lesiones", [["rodilla", "Rodilla"], ["espalda", "Espalda baja"], ["hombro", "Hombro"]], true, 9, 3), true],
    ["¿Algún músculo que quieras priorizar?", "Hasta 2. Llevan un poco más de series. Es opcional.",
      chips("prioridad", [["pecho", "Pecho"], ["espalda", "Espalda"], ["hombro", "Hombros"], ["biceps", "Bíceps"], ["triceps", "Tríceps"], ["cuadriceps", "Pierna"], ["gluteo", "Glúteo"], ["femoral", "Femoral"]], true, 2), true],
    ["¿Qué tanto quieres que cambien los ejercicios?", "Repetir los básicos te deja ver si vas subiendo; cambiar los demás hace que no se vuelva aburrido.",
      chips("variedad", [["poca", "Poco: los mismos, para ver cómo avanzo"], ["normal", "Normal: los básicos fijos y los demás cambian"], ["mucha", "Mucho: que cada día se sienta distinto"]], false, 9, 1), true],
    ["Antes de empezar, ¿algo de esto te aplica?", "Si sí, la rutina sale ligera y conviene que lo veas con un médico. No se bloquea nada.",
      <>{chips("salud", SALUD_GYM, true, 9, 1)}
        <label className="v-cuest-edad"><span>Tu edad</span><input className="campo" inputMode="numeric" value={r.edad} onChange={(e) => una("edad", e.target.value.replace(/\D/g, "").slice(0, 3))} /></label>
        <div className="v-cuest-s">La edad sí cambia la rutina: antes de los 18 y después de los 65 va distinta. Tu peso, estatura y sexo no cambian las series ni las repeticiones, por eso no se piden; el peso que cargas se ajusta con lo que vas apuntando.</div></>, true],
  ] : [];
  const respuestas = (rr) => { const { salud, ...resto } = rr; return { ...resto, parq: salud.length > 0, casa: enCasaDe(rr) ? rr.casa : [] }; };
  const verPrevia = async (rr = r) => {
    setError("");
    const x = await hacer("gym_cuestionario_ver", respuestas(rr), false);
    if (x && x.plan) { setVista(x.plan); setCambiado(true); return x.plan; }
    setError((x && (x.error || x.texto)) || "No se pudo armar, intenta otra vez.");
    return null;
  };
  const cambiar = async (e, a) => {
    const rr = { ...r, cambios: { ...(r.cambios || {}), [e.clave]: a.id } };
    setR(rr); setComo(null);
    if (await verPrevia(rr)) aviso(`Cambiado por ${a.nombre.toLowerCase()}`);
  };
  const guardarla = async () => { const x = await hacer("gym_cuestionario", respuestas(r)); if (x && x.ok) { setR(null); setVista(null); setAbierta(false); setCambiado(false); } };
  const otrasRespuestas = () => { setR({ ...r, salud: r.salud.filter((x) => x !== "antes"), cambios: {} }); setVista(null); setPaso(0); };
  const P = PASOS[paso];
  return <>
    <Grupo titulo="Tu plan" der={plan && <button className="cab-ver" onClick={empezar}>Rehacer</button>}>
      {plan ? <Fila multi t={plan.split} s={`${plan.objetivo}. ${yLista(plan.sesiones.map((x) => x.dia_t))}. ${plan.equipo}.`} onClick={verGuardada} />
        : <Fila multi t="Armar mi rutina" s="Contestas unas preguntas (qué días puedes, cuánto tiempo, dónde entrenas) y Ónix te arma la rutina con series, reps, descansos y cómo hacer cada ejercicio" onClick={empezar} />}
    </Grupo>
    <Hoja abierta={abierta && !!r} cerrar={() => setAbierta(false)} titulo={vista ? "Tu rutina" : "Armar mi rutina"}>
      {r && !vista && P && <div className="pad v-cuest">
        <div className="v-cuest-paso">Paso {paso + 1} de {PASOS.length}</div>
        <div className="v-cuest-p">{P[0]}</div>
        {P[1] && <div className="v-cuest-s">{P[1]}</div>}
        {P[2]}
        {error && <div className="v-cuest-error">{error}</div>}
        <div className="v-dos v-mt">
          <button className="btn borde" onClick={() => paso ? setPaso(paso - 1) : (setR(null), setAbierta(false))}>{paso ? "Atrás" : "Cancelar"}</button>
          {paso < PASOS.length - 1 ? <button className="btn" disabled={!P[3]} onClick={() => setPaso(paso + 1)}>Siguiente</button>
            : <button className="btn" onClick={() => verPrevia()}>Ver mi rutina</button>}
        </div>
      </div>}
      {r && vista && <div className="pad v-cuest v-rutina">
        <div className="v-cuest-p">{vista.split}</div>
        <div className="v-cuest-s">{vista.objetivo}, {vista.equipo.toLowerCase()}. Unos {Math.round(vista.minutos_est.reduce((a, b) => a + b, 0) / vista.minutos_est.length)} minutos por sesión.</div>
        {vista.notas.map((n, i) => <div key={i} className="v-cuest-nota">{n}</div>)}
        {vista.sesiones.map((ses, i) => <section key={i} className="v-rdia">
          <header className="v-rdia-cab">
            <h3>{ses.dia_t}</h3>
            <span>{ses.nombre}, {ses.ejercicios.length} ejercicios, unos {vista.minutos_est[i]} min</span>
          </header>
          <ol className="v-ejercicios">
            {ses.ejercicios.map((e) => <li key={e.clave || e.id}>
              <div className="v-ej-n">{e.nombre}</div>
              {e.pasos && <button className="v-ej-como" onClick={() => setComo(e)}>Cómo hacerlo</button>}
              <div className="v-ej-mas">
                {e.usa && <div className="v-ej-usa">Con {e.usa}</div>}
                <div className="v-ej-dosis"><b>{e.series} × {e.reps}</b><span>{tanque(e)}</span><span>Descansa {descansoTxt(e.descanso)}</span></div>
              </div>
            </li>)}
          </ol>
        </section>)}
        <div className="pie v-pie0">«Deja 2 en el tanque» quiere decir que terminas la serie sintiendo que te salían 2 más. 4 × 6-10 son 4 series de 6 a 10 repeticiones. En «Cómo hacerlo» ves la figura, los pasos y puedes cambiar el ejercicio por otro. Al apuntar tus series, Ónix te dice cuándo subir peso.</div>
        {cambiado ? <div className="v-dos v-mt">
          <button className="btn borde" onClick={otrasRespuestas}>Cambiar respuestas</button>
          <button className="btn" onClick={guardarla}>Guardar mi rutina</button>
        </div> : <button className="btn borde v-mt" onClick={otrasRespuestas}>Rehacer con otras respuestas</button>}
      </div>}
    </Hoja>
    <ComoHacerlo e={como} cerrar={() => setComo(null)} cambiar={vista && vista.sesiones.some((x) => x.ejercicios.some((y) => y.clave)) ? cambiar : null} />
  </>;
}

function Gym({ v, hacer }) {
  const ej = v.gym.ejercicios;
  const deRutina = [...new Set(v.gym.rutina.flatMap((r) => r.ejercicios.map((x) => x.replace(/^\d+\s*x\s*[\d-]+\s*/i, "").trim())).filter(Boolean))];
  // sin repetidos aunque cambie la mayúscula («press banca» de la rutina y «Press banca» registrado)
  const vistos = new Set();
  const nombres = [...ej.map((x) => x.nombre), ...deRutina].map((n) => n.replace(/^./, (c) => c.toUpperCase()))
    .filter((n) => { const k = n.toLowerCase(); if (vistos.has(k)) return false; vistos.add(k); return true; }).slice(0, 14);
  const [sel, setSel] = useState(nombres[0] || "");
  const [otro, setOtro] = useState("");
  const actual = ej.find((x) => x.nombre.toLowerCase() === (sel || "").toLowerCase());
  const [peso, setPeso] = useState(actual ? actual.ultimo.peso : 20);
  const [reps, setReps] = useState(actual ? actual.ultimo.reps : 10);
  const [rir, setRir] = useState(2);
  const [series, setSeries] = useState(1);
  const [rutina, setRutina] = useState(null);
  const [verHist, setVerHist] = useState(null);
  useEffect(() => { if (actual) { setPeso(actual.ultimo.peso); setReps(actual.ultimo.reps); } }, [sel]);   // la carga anterior, como en Hevy
  const nombre = (otro.trim() || sel).trim();
  const aviso = useAviso();
  const [descanso, setDescanso] = useState(null);     // {hasta}: arranca solo al apuntar la serie (como Hevy)
  const [, tic] = useState(0);
  useEffect(() => { if (!descanso) return; const id = setInterval(() => { tic((n) => n + 1); if (Date.now() > descanso.hasta) { setDescanso(null); try { navigator.vibrate && navigator.vibrate(300); } catch (e) { /* sin vibrar */ } } }, 500); return () => clearInterval(id); }, [descanso]);
  const apuntar = async () => {
    const e1 = Number(peso) * (1 + Number(reps) / 30);
    const esPr = actual && e1 > actual.pr.e1rm + 0.05;
    const x = await hacer("gym_registrar", { ejercicio: nombre, peso: Number(peso), reps: Number(reps), series, rir }, false);
    if (x) { setOtro(""); setSel(nombre); aviso(esPr ? `PR en ${nombre}: ${numero(peso)} kg × ${reps}` : "Apuntada"); setDescanso({ hasta: Date.now() + 90000 }); }
  };
  const ult = actual && actual.ultimo;
  return <>
    <ArmarRutina v={v} hacer={hacer} />
    <Grupo titulo="Apuntar serie" sinLista>
      <div className="pad-h">
        <div className="chips envolver v-chips v-sin-pad">{nombres.map((n) => <button key={n} className="chip" aria-pressed={!otro && sel === n} onClick={() => { setSel(n); setOtro(""); }}>{n}</button>)}</div>
        <input className="campo v-mt-c" placeholder={nombres.length ? "Otro ejercicio" : "Ejercicio, ej. sentadilla"} value={otro} maxLength={60} onChange={(e) => setOtro(e.target.value)} />
        {ult && !otro && <div className="v-anterior">La vez pasada: <b className="mono">{numero(ult.peso)} kg × {ult.reps}</b>{ult.rir != null && <> · RIR {ult.rir}</>} · {ult.dia}</div>}
        <div className="v-gym-pasos">
          <div><div className="etiq">Peso</div><Paso valor={peso} cambiar={setPeso} paso={2.5} unidad="kg" /></div>
          <div><div className="etiq">Reps</div><Paso valor={reps} cambiar={setReps} paso={1} min={1} /></div>
        </div>
        <div className="etiq">Te sobraron (RIR)</div>
        <div className="seg-ajuste">{[0, 1, 2, 3, 4].map((n) => <button key={n} aria-pressed={rir === n} onClick={() => setRir(n)}>{n === 4 ? "4+" : n}</button>)}</div>
        <div className="etiq">Series iguales</div>
        <div className="seg-ajuste">{[1, 2, 3, 4, 5].map((n) => <button key={n} aria-pressed={series === n} onClick={() => setSeries(n)}>{n}</button>)}</div>
        <button className="btn v-mt" disabled={!nombre || !Number(peso) && Number(peso) !== 0 || !Number(reps)} onClick={apuntar}>Apuntar {series > 1 ? `${series} series` : "serie"}</button>
      </div>
      {descanso && <div className="v-descanso"><span>Descanso</span><b className="mono">{Math.max(0, Math.ceil((descanso.hasta - Date.now()) / 1000))} s</b>
        <button className="v-mini" onClick={() => setDescanso({ hasta: descanso.hasta + 15000 })}>+15 s</button><button className="v-mini" onClick={() => setDescanso(null)}>Saltar</button></div>}
      {actual && <div className="v-sugerencia">{actual.sugerencia}</div>}
    </Grupo>
    {ej.length > 0 && <Grupo titulo="Tus ejercicios">
      {ej.map((x) => <Fila key={x.nombre} multi t={x.nombre} s={`Último ${numero(x.ultimo.peso)} kg × ${x.ultimo.reps} · Mejor ${numero(x.pr.peso)} kg × ${x.pr.reps}`}
        valor={<span className="mono">{numero(x.pr.e1rm)}</span>} onClick={() => setVerHist(x.nombre)} />)}
    </Grupo>}
    {ej.length > 0 && <div className="pie">El número de la derecha es tu fuerza estimada a una repetición: si sube, vas progresando.</div>}
    <Grupo titulo="Tu rutina" der={<button className="cab-ver" onClick={() => setRutina({ dia: "", ejercicios: "" })}>Agregar día</button>}>
      {v.gym.rutina.map((r) => <div key={r.id} className="fila"><span className="cuerpo" onClick={() => setRutina({ dia: r.nombre, ejercicios: r.ejercicios.join(", ") })}>
        <div className="t">{r.nombre.replace(/^./, (c) => c.toUpperCase())}</div><div className="s multi">{r.ejercicios.join(" · ")}</div></span>
        <Quitar onClick={() => hacer("gym_rutina_quitar", { id: r.id })} /></div>)}
      {!v.gym.rutina.length && <Fila chev={false} t="Sin rutina" s="Agrega tus días (lunes, push, pierna…) y sus ejercicios" />}
    </Grupo>
    <Hoja abierta={!!verHist} cerrar={() => setVerHist(null)} titulo={verHist || ""}>
      {verHist && (() => {
        const x = ej.find((y) => y.nombre === verHist); if (!x) return null;
        return <div className="pad">
          <div className="v-sugerencia v-sin-m">{x.sugerencia}</div>
          <div className="lista v-borde">{x.historial.map((s) => {
            const esPr = s.peso === x.pr.peso && s.reps === x.pr.reps;
            return <div key={s.id} className="fila"><span className="cuerpo"><div className="t mono">{s.series > 1 ? `${s.series} × ` : ""}{numero(s.peso)} kg × {s.reps}{esPr && <span className="v-pr">PR</span>}</div>
              <div className="s">{s.dia}{s.rir != null ? ` · RIR ${s.rir}` : ""}</div></span>
              <Quitar onClick={() => hacer("gym_quitar", { id: s.id })} /></div>;
          })}</div>
        </div>;
      })()}
    </Hoja>
    <Hoja abierta={!!rutina} cerrar={() => setRutina(null)} titulo="Día de rutina">
      {rutina && <div className="pad">
        <div className="etiq">Día</div>
        <Chips opciones={["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Push", "Pull", "Pierna"]} valor={rutina.dia} cambiar={(dia) => setRutina({ ...rutina, dia })} />
        <input className="campo v-mt-c" placeholder="U otro nombre" value={rutina.dia} maxLength={40} onChange={(e) => setRutina({ ...rutina, dia: e.target.value })} />
        <div className="etiq">Ejercicios</div>
        <textarea className="campo area" rows={4} placeholder="4x8 sentadilla, 3x10 prensa, 3x12 extensiones" value={rutina.ejercicios} onChange={(e) => setRutina({ ...rutina, ejercicios: e.target.value })} />
        <button className="btn v-mt" disabled={!rutina.dia.trim() || !rutina.ejercicios.trim()} onClick={async () => { await hacer("gym_rutina", { dia: rutina.dia.trim(), ejercicios: rutina.ejercicios }, false); setRutina(null); }}>Guardar</button>
      </div>}
    </Hoja>
  </>;
}

// ================================================================ Comida
// ---------------------------------------------------------------- tu dieta (las cuentas las hace nucleo/dieta.py)
const ACTIVIDADES = [["sedentario", "Casi no me muevo"], ["ligero", "Camino o entreno 1 a 3 días"], ["moderado", "Entreno 3 a 5 días"],
  ["alto", "Entreno 6 o 7 días"], ["muy_alto", "Entreno doble o trabajo pesado"]];
const CUIDADOS = [["embarazo", "Embarazo"], ["lactancia", "Lactancia"], ["tca", "Tuve un trastorno de la alimentación"],
  ["diabetes_insulina", "Diabetes con insulina"], ["renal", "Enfermedad de los riñones"]];
function TuDieta({ v, hacer, pedir, apuntar, sinKcal }) {
  const dt = v.dieta || {};
  const c = dt.calculo;
  const [form, setForm] = useState(null);
  const abrirForm = () => setForm({ sexo: "", edad: "", peso: "", altura: "", actividad: "", objetivo: "", cuidados: [], comidas: 4, no_come: "", presupuesto: "", ...(dt.datos || {}) });
  const listo = form && form.sexo && form.edad && form.peso && form.altura && form.actividad && form.objetivo;
  const chips = (k, ops) => <div className="chips envolver v-sin-pad">{ops.map(([id, t]) => <button key={id} className="chip" aria-pressed={form[k] === id} onClick={() => setForm({ ...form, [k]: id })}>{t}</button>)}</div>;
  const armarMenu = () => pedir && pedir(`Ármame mi menú de un día tipo con mi dieta (usa dieta_ver para ver mi meta y mis datos). Usa comida mexicana normal y barata, porciones que se entienden y 2 opciones por comida. Guárdalo con vida accion dieta_menu y dime en 2 o 3 frases cómo quedó, y que es un estimado.`);
  return <>
    <Grupo titulo="Tu dieta" der={c && <button className="cab-ver" onClick={abrirForm}>Cambiar mis datos</button>}>
      {!c ? <Fila multi t="Arma tu dieta" s="Con tu peso, altura, edad y objetivo calcula cuánto comer y te arma un menú con comida mexicana" onClick={abrirForm} />
        : <div className="fila"><span className="cuerpo">
            <div className="t multi">{c.sin_numeros || sinKcal ? `${c.objetivo_t}${c.proteina ? ` · ${c.proteina} g de proteína` : ""}` : `${numero(c.rango[0])} a ${numero(c.rango[1])} kcal · ${c.objetivo_t.toLowerCase()}`}</div>
            {!c.sin_numeros && <div className="s multi">{[c.proteina ? `Proteína ${c.proteina} g` : "", sinKcal ? "" : `carbs ${c.carbs} g`, sinKcal ? "" : `grasa ${c.grasa} g`, `fibra ${c.fibra} g`].filter(Boolean).join(" · ")}{c.cambio_semana_kg ? ` · ~${Math.abs(c.cambio_semana_kg).toFixed(1)} kg por semana` : ""}</div>}
            {c.avisos.map((x, i) => <div key={i} className="s multi v-aviso">{x}</div>)}
          </span></div>}
    </Grupo>
    {c && <Grupo titulo="Tu menú" der={dt.menu.length > 0 && <button className="cab-ver" onClick={() => hacer("dieta_al_super")}>Mandar al súper</button>}>
      {dt.menu.map((m, i) => <div key={i} className="v-menu">
        <div className="v-menu-n">{m.nombre}</div>
        {m.opciones.map((o, j) => <div key={j} className="fila"><span className="cuerpo"><div className="t multi">{o.que}</div>
          <div className="s multi">{o.porciones}{!sinKcal && !c.sin_numeros && o.kcal ? ` · ${numero(o.kcal)} kcal · P ${numero(o.proteina)}` : ""}</div></span>
          <button className="v-mini" onClick={() => apuntar({ que: o.que, kcal: o.kcal, proteina: o.proteina, carbs: o.carbs, grasa: o.grasa })}>Me lo comí</button></div>)}
      </div>)}
      {!dt.menu.length && <Fila multi t="Armar mi menú" s="Ónix te arma un día tipo con 2 opciones por comida, a tu meta" onClick={armarMenu} />}
      {dt.menu.length > 0 && <div className="fila"><button className="v-link" onClick={armarMenu}>Armar otro menú</button></div>}
    </Grupo>}
    <Hoja abierta={!!form} cerrar={() => setForm(null)} titulo="Tu dieta">
      {form && <div className="pad v-dieta-form">
        <div className="etiq">Sexo (solo para la fórmula)</div>{chips("sexo", [["mujer", "Mujer"], ["hombre", "Hombre"]])}
        <div className="v-tres">{[["edad", "Edad", "años"], ["peso", "Peso", "kg"], ["altura", "Altura", "cm"]].map(([k, t, u]) =>
          <label key={k}><span>{t} ({u})</span><input className="campo" inputMode="decimal" value={form[k] || ""} onChange={(e) => setForm({ ...form, [k]: e.target.value.replace(",", ".") })} /></label>)}</div>
        <div className="etiq">¿Qué tanto te mueves?</div>{chips("actividad", ACTIVIDADES)}
        <div className="etiq">¿Qué buscas?</div>{chips("objetivo", [["bajar", "Bajar grasa"], ["mantener", "Mantenerme"], ["subir", "Subir músculo"]])}
        <div className="etiq">Comidas al día</div>{chips("comidas", [[3, "3"], [4, "4"], [5, "5"]])}
        <div className="etiq">¿Algo de esto aplica? (opcional)</div>
        <div className="chips envolver v-sin-pad">{CUIDADOS.map(([id, t]) => <button key={id} className="chip" aria-pressed={form.cuidados.includes(id)}
          onClick={() => setForm({ ...form, cuidados: form.cuidados.includes(id) ? form.cuidados.filter((x) => x !== id) : [...form.cuidados, id] })}>{t}</button>)}</div>
        <input className="campo v-mt" placeholder="Lo que no comes (opcional)" value={form.no_come || ""} maxLength={200} onChange={(e) => setForm({ ...form, no_come: e.target.value })} />
        <input className="campo" placeholder="Presupuesto semanal (opcional)" value={form.presupuesto || ""} maxLength={40} onChange={(e) => setForm({ ...form, presupuesto: e.target.value })} />
        <div className="pie v-pie0">Las cuentas usan la fórmula de Mifflin-St Jeor y guías de nutrición deportiva. Es un punto de partida, no sustituye a un nutriólogo.</div>
        <button className="btn v-mt" disabled={!listo} onClick={async () => { await hacer("dieta_perfil", form); setForm(null); }}>Calcular mi dieta</button>
      </div>}
    </Hoja>
  </>;
}

function Comida({ v, hacer, pedir }) {
  const c = v.comida;
  const foto = useRef(), galeria = useRef();
  const [objetivo, setObjetivo] = useState(null);
  const [mano, setMano] = useState(null);
  const [sinKcal, setSinKcal] = useState(sinNumeros);
  const cambiarSinKcal = (x) => {
    setSinKcal(x); guardar("onix-vida-sin-kcal", x);
    // que Ónix también lo sepa (y no te hable de calorías en el chat)
    if (x) vidaHacer("perfil_guardar", { tema: "preferencias", dato: "Sin calorías: prefiere no ver calorías, solo proteína" }).catch(() => {});
    else vidaHacer("perfil_quitar", { tema: "preferencias", dato: "sin calorias" }).catch(() => {});
  };
  const queda = c.objetivo.kcal ? c.objetivo.kcal - c.total.kcal : null;
  const elegida = (f) => {
    if (!f || !pedir) return;
    pedir("Esta es mi comida. Dime qué ves, ingrediente por ingrediente con gramos aproximados; si lleva aceite, crema, queso o salsa pregúntame cuánto. Luego regístralo con la herramienta vida (accion comida_registrar: que, kcal, proteina, carbs, grasa) y dime cómo voy hoy" + (sinKcal ? " (sin hablarme de calorías, solo proteína)" : "") + ". Dime que es un estimado.", f, "Registra esta comida");
  };
  // los que más comes, para apuntarlos de un toque (como «Recientes» de MacroFactor)
  const recientes = useMemo(() => leer("onix-vida-recientes", []), [c.hoy.length]);
  const apuntar = async (x) => {
    const r = await hacer("comida_registrar", x, false);
    if (r) guardar("onix-vida-recientes", [x, ...leer("onix-vida-recientes", []).filter((y) => y.que !== x.que)].slice(0, 8));
  };
  return <>
    <div className="v-grande">
      {sinKcal ? <><div className="v-grande-n mono">{numero(c.total.proteina)} g</div><div className="v-grande-t">de proteína hoy{c.objetivo.proteina ? ` · meta ${numero(c.objetivo.proteina)} g` : ""}</div></>
        : queda != null ? <><div className="v-grande-n mono">{numero(Math.abs(queda))}</div><div className="v-grande-t">{queda >= 0 ? "kcal te quedan hoy" : "kcal por encima de tu meta, todo bien"}</div></>
        : <><div className="v-grande-n mono">{numero(c.total.kcal)}</div><div className="v-grande-t">kcal hoy</div></>}
    </div>
    <div className="medidores v-medidores">
      {!sinKcal && <Barra t="Calorías" valor={c.total.kcal} de={c.objetivo.kcal} invertida />}
      <Barra t="Proteína" valor={c.total.proteina} de={c.objetivo.proteina} unidad=" g" invertida tono="coral" />
      {!sinKcal && <div className="v-macros mono"><span className="c">Carbs {numero(c.total.carbs)} g</span><span className="g">Grasa {numero(c.total.grasa)} g</span></div>}
    </div>
    <div className="pad-h v-acciones">
      <div className="v-dos">
        <button className="btn v-con-ico" disabled={!pedir} onClick={() => foto.current && foto.current.click()}><IcoV.camara />Tomar foto</button>
        <button className="btn borde" disabled={!pedir} onClick={() => galeria.current && galeria.current.click()}>Subir foto</button>
      </div>
      <button className="btn borde" onClick={() => setMano({ que: "", kcal: "", proteina: "", carbs: "", grasa: "" })}>Apuntar a mano</button>
      <input ref={foto} type="file" accept="image/*" capture="environment" hidden onChange={(e) => { elegida(e.target.files && e.target.files[0]); e.target.value = ""; }} />
      {/* sin «capture»: abre tus fotos (una que ya tomaste) */}
      <input ref={galeria} type="file" accept="image/*" hidden onChange={(e) => { elegida(e.target.files && e.target.files[0]); e.target.value = ""; }} />
    </div>
    {recientes.length > 0 && <div className="pad-h"><div className="chips envolver v-chips v-sin-pad v-recientes">{recientes.map((x) => <button key={x.que} className="chip v-chip-mas" onClick={() => apuntar(x)}>+ {x.que}</button>)}</div></div>}
    <div className="pie">Con la foto (nueva o de tu galería), Ónix te dice qué ve y cuánto calcula. Es un estimado (las fotos suelen quedarse cortas con el aceite y la crema): si algo no cuadra, quítalo y apúntalo a mano.</div>
    <Grupo titulo="Hoy" der={<button className="cab-ver" onClick={() => setObjetivo({ kcal: c.objetivo.kcal || 2000, proteina: c.objetivo.proteina || 100 })}>{c.objetivo.kcal ? "Cambiar meta" : "Poner meta"}</button>}>
      {c.hoy.map((x) => <div key={x.id} className="fila"><span className="cuerpo"><div className="t multi">{x.que}</div>
        <div className="s mono">{x.hora}{sinKcal ? "" : ` · ${numero(x.kcal)} kcal`} · P {numero(x.proteina)}{sinKcal ? "" : ` · C ${numero(x.carbs)} · G ${numero(x.grasa)}`}</div></span>
        <Quitar onClick={() => hacer("comida_quitar", { id: x.id })} /></div>)}
      {!c.hoy.length && <Fila chev={false} t="Nada apuntado hoy" s="Tómale foto a lo que comas" />}
    </Grupo>
    <TuDieta v={v} hacer={hacer} pedir={pedir} apuntar={apuntar} sinKcal={sinKcal} />
    <Grupo>
      <div className="fila"><span className="cuerpo"><div className="t">Sin calorías</div><div className="s multi">Esconde las calorías y deja la proteína. Ónix tampoco te habla de calorías.</div></span>
        <Interruptor on={sinKcal} etiqueta="Sin calorías" cambiar={cambiarSinKcal} /></div>
    </Grupo>
    <Hoja abierta={!!objetivo} cerrar={() => setObjetivo(null)} titulo="Tu meta del día">
      {objetivo && <div className="pad">
        {!sinKcal && <><div className="etiq">Calorías</div><Paso ancho valor={objetivo.kcal} paso={50} min={1200} cambiar={(kcal) => setObjetivo({ ...objetivo, kcal })} unidad="kcal" /></>}
        <div className="etiq">Proteína</div><Paso ancho valor={objetivo.proteina} paso={5} cambiar={(proteina) => setObjetivo({ ...objetivo, proteina })} unidad="g" />
        <div className="pie v-pie0">¿No sabes cuánto? Pregúntale a Ónix con tu peso y lo que buscas. Si quieres bajar, mejor poquito a poquito; menos de 1,200 kcal ya es para verlo con un nutriólogo.</div>
        <button className="btn v-mt" onClick={async () => { await hacer("comida_objetivo", objetivo); setObjetivo(null); }}>Guardar</button>
      </div>}
    </Hoja>
    <Hoja abierta={!!mano} cerrar={() => setMano(null)} titulo="Apuntar comida">
      {mano && <div className="pad">
        <input className="campo" autoFocus placeholder="Qué comiste" value={mano.que} maxLength={200} onChange={(e) => setMano({ ...mano, que: e.target.value })} />
        <div className="v-cuatro">{[["kcal", "kcal"], ["proteina", "Proteína g"], ["carbs", "Carbs g"], ["grasa", "Grasa g"]].map(([k, t]) =>
          <label key={k}><span>{t}</span><input className="campo" inputMode="decimal" value={mano[k]} onChange={(e) => setMano({ ...mano, [k]: e.target.value })} /></label>)}</div>
        <button className="btn v-mt" disabled={!mano.que.trim()} onClick={async () => { await apuntar(mano); setMano(null); }}>Apuntar</button>
      </div>}
    </Hoja>
  </>;
}

// ================================================================ Dinero
function Dinero({ v, hacer, pedir }) {
  const d = v.dinero;
  const [pregunta, setPregunta] = useState({ monto: "", categoria: "" });
  const [respuesta, setRespuesta] = useState(null);
  const [pres, setPres] = useState(null);
  const [ing, setIng] = useState(null);
  const tope = d.categorias.reduce((a, c) => a + (c.presupuesto || 0), 0) || d.entro;
  const queda = tope ? tope - d.gastado : null;
  // a qué ritmo vas: lo que llevas contra lo que tocaría a estas alturas del mes (como Copilot)
  const hoy = new Date(); const diasMes = new Date(hoy.getFullYear(), hoy.getMonth() + 1, 0).getDate();
  const ritmo = hoy.getDate() / diasMes;
  const preguntar = async () => {
    const x = await hacer("me_alcanza", { monto: Number(pregunta.monto), categoria: pregunta.categoria }, false);
    if (x) setRespuesta(x.texto);
  };
  return <>
    <div className="v-grande">
      {queda != null ? <><div className={"v-grande-n mono" + (queda < 0 ? " mal" : "")}>{pesos(Math.abs(queda))}</div><div className="v-grande-t">{queda >= 0 ? "te quedan este mes" : "arriba de tu presupuesto"}</div></>
        : <><div className="v-grande-n mono">{pesos(d.gastado)}</div><div className="v-grande-t">gastados este mes</div></>}
      <div className="v-grande-s mono">Entró {pesos(d.entro)} · Gastado {pesos(d.gastado)}</div>
    </div>
    <Grupo titulo="¿Me alcanza?" sinLista>
      <div className="pad-h v-alcanza">
        <input className="campo" inputMode="decimal" placeholder="$ cuánto" value={pregunta.monto} onChange={(e) => { setPregunta({ ...pregunta, monto: e.target.value }); setRespuesta(null); }} />
        <select className="campo" value={pregunta.categoria} onChange={(e) => { setPregunta({ ...pregunta, categoria: e.target.value }); setRespuesta(null); }}>
          <option value="">Del mes</option>
          {d.categorias.filter((c) => c.presupuesto != null).map((c) => <option key={c.categoria} value={c.categoria}>{c.categoria}</option>)}
        </select>
        <button className="btn" disabled={!Number(pregunta.monto)} onClick={preguntar}>Ver</button>
      </div>
      {respuesta && <div className="v-respuesta">{respuesta}</div>}
    </Grupo>
    <Grupo titulo="Por categoría" der={<button className="cab-ver" onClick={() => setPres({ categoria: "", monto: "" })}>Presupuesto</button>} sinLista>
      <div className="medidores v-medidores">
        {d.categorias.map((c) => {
          const pct = c.presupuesto ? c.gastado / c.presupuesto : 0;
          const estado = !c.presupuesto ? "" : pct > 1 ? "Te pasaste" : pct > 0.5 && pct > ritmo + 0.25 ? "Vas rápido" : "Vas bien";
          return <div key={c.categoria} className="v-cat" onClick={() => c.presupuesto != null && setPres({ categoria: c.categoria, monto: c.presupuesto, id: c.id })}>
            <Barra dinero t={c.categoria} valor={c.gastado} de={c.presupuesto} pie={c.presupuesto ? `${estado} · ${c.gastado <= c.presupuesto ? `te quedan ${pesos(c.presupuesto - c.gastado)}` : `${pesos(c.gastado - c.presupuesto)} de más`}` : "Sin presupuesto"} />
          </div>;
        })}
        {!d.categorias.length && <div className="pie v-pie0">Todavía no hay gastos este mes. También los puedes dictar: «gasté 120 en el oxxo».
          {pedir && <div><button className="btn borde v-mt" onClick={() => pedir("Quiero apuntar un gasto: pregúntame cuánto, en qué y de qué categoría, con opciones para escoger", null, "Quiero apuntar un gasto")}>Apuntar un gasto</button></div>}</div>}
      </div>
    </Grupo>
    <Grupo titulo="Lo que te entró" der={<button className="cab-ver" onClick={() => setIng({ monto: "", nota: "" })}>Apuntar</button>}>
      {d.ingresos.map((x) => <div key={x.id} className="fila"><span className="cuerpo"><div className="t mono">{pesos(x.monto)}</div><div className="s">{[x.nota, x.dia].filter(Boolean).join(" · ")}</div></span>
        <Quitar onClick={() => hacer("ingreso_quitar", { id: x.id })} /></div>)}
      {!d.ingresos.length && <Fila chev={false} t="Nada este mes" s="Apunta tu sueldo o lo que te paguen" />}
    </Grupo>
    {pedir && <div className="pad-h v-acciones"><button className="btn borde" onClick={() => pedir("Revisa mis gastos de este mes contra mi presupuesto y dime en qué se me está yendo el dinero y qué recortarías", null, "¿En qué se me va el dinero?")}>¿En qué se me va? (Ónix)</button></div>}
    <Hoja abierta={!!pres} cerrar={() => setPres(null)} titulo="Presupuesto al mes">
      {pres && <div className="pad">
        <div className="etiq">Categoría</div>
        <input className="campo" placeholder="Comida, transporte, maquillaje" value={pres.categoria} maxLength={40} onChange={(e) => setPres({ ...pres, categoria: e.target.value })} />
        <div className="etiq">Cuánto al mes</div>
        <input className="campo" inputMode="decimal" placeholder="$" value={pres.monto} onChange={(e) => setPres({ ...pres, monto: e.target.value })} />
        <button className="btn v-mt" disabled={!pres.categoria.trim() || !Number(pres.monto)} onClick={async () => { await hacer("presupuesto", { categoria: pres.categoria.trim(), monto: Number(pres.monto) }); setPres(null); }}>Guardar</button>
        {pres.id && <button className="btn texto v-peligro v-mt" onClick={() => { hacer("presupuesto_quitar", { id: pres.id }); setPres(null); }}>Quitar presupuesto</button>}
      </div>}
    </Hoja>
    <Hoja abierta={!!ing} cerrar={() => setIng(null)} titulo="Te entró dinero">
      {ing && <div className="pad">
        <input className="campo" autoFocus inputMode="decimal" placeholder="$ cuánto" value={ing.monto} onChange={(e) => setIng({ ...ing, monto: e.target.value })} />
        <Chips opciones={["Quincena", "Sueldo", "Freelance", "Regalo", "Venta"]} valor={ing.nota} cambiar={(nota) => setIng({ ...ing, nota })} />
        <button className="btn v-mt" disabled={!Number(ing.monto)} onClick={async () => { await hacer("ingreso", { monto: Number(ing.monto), nota: ing.nota }); setIng(null); }}>Apuntar</button>
      </div>}
    </Hoja>
  </>;
}

// ================================================================ Vencimientos y suscripciones
const urgencia = (n) => (n == null ? "" : n < 0 ? "vencido" : n <= 15 ? "urgente" : n <= 30 ? "pronto" : "");
function Vencimientos({ v, hacer }) {
  const [vista, setVista] = useState("docs");
  const [nuevo, setNuevo] = useState(null);
  const [renovar, setRenovar] = useState(null);
  const docs = (v.vencimientos || []).filter((x) => x.tipo !== "suscripcion");
  const subs = (v.vencimientos || []).filter((x) => x.tipo === "suscripcion");
  const alMes = subs.reduce((a, x) => a + (Number(x.monto) || 0), 0);
  const TIPOS = Object.entries(v.tipos_vence || {}).filter(([k]) => k !== "suscripcion");
  return <>
    <div className="pad-h"><div className="seg-ajuste"><button aria-pressed={vista === "docs"} onClick={() => setVista("docs")}>Documentos</button><button aria-pressed={vista === "subs"} onClick={() => setVista("subs")}>Suscripciones</button></div></div>
    {vista === "docs" ? <>
      <Grupo titulo="Lo que vence" der={<button className="cab-ver" onClick={() => setNuevo({ tipo: "licencia", que: "", fecha: "", quien: "" })}>Agregar</button>}>
        {docs.map((x) => <div key={x.id} className={"fila v-vence " + urgencia(x.faltan)} onClick={() => setRenovar({ ...x, nueva: "" })}>
          <span className="cuerpo"><div className="t">{x.que}{x.quien ? <span className="v-tenue"> · {x.quien}</span> : null}</div>
            <div className="s">{x.fecha ? `${x.fecha.slice(8, 10)}/${x.fecha.slice(5, 7)}/${x.fecha.slice(0, 4)}` : ""}{x.faltan != null ? ` · ${x.faltan < 0 ? `venció hace ${-x.faltan} día${x.faltan === -1 ? "" : "s"}` : enCuanto(x.faltan)}` : ""}</div></span>
          <span className="valor mono">{x.faltan != null && x.faltan >= 0 ? `${x.faltan} d` : x.faltan != null ? "Vencido" : "—"}</span></div>)}
        {!docs.length && <Fila chev={false} t="Nada apuntado" s="INE, pasaporte, licencia, verificación, tenencia, seguro… Te llega un aviso 30, 15, 7 y 1 día antes (el pasaporte 90 días antes, por la cita)." />}
      </Grupo>
      <div className="pie">Toca uno cuando lo renueves y pon la fecha nueva. También se lo puedes decir a Ónix: «mi licencia vence en marzo».</div>
    </> : <>
      <div className="v-grande"><div className="v-grande-n mono">{pesos(alMes)}</div><div className="v-grande-t">al mes en suscripciones</div><div className="v-grande-s mono">{pesos(alMes * 12)} al año</div></div>
      <Grupo titulo="Se cobran" der={<button className="cab-ver" onClick={() => setNuevo({ tipo: "suscripcion", que: "", monto: "", dia_cobro: new Date().getDate() })}>Agregar</button>}>
        {subs.map((x) => <div key={x.id} className="fila"><span className="cuerpo"><div className="t">{x.que}</div><div className="s">Día {x.dia_cobro} · {x.faltan === 0 ? "se cobra hoy" : `se cobra ${enCuanto(x.faltan)}`}</div></span>
          <span className="valor mono">{pesos(x.monto)}</span><Quitar etiqueta="Ya no la uso" onClick={() => hacer("vence_quitar", { id: x.id })} /></div>)}
        {!subs.length && <Fila chev={false} t="Sin suscripciones" s="Spotify, iCloud, Netflix, el gym… Te llega un aviso 3 días antes de cada cobro para que decidas si la sigues usando." />}
      </Grupo>
    </>}
    <Hoja abierta={!!nuevo} cerrar={() => setNuevo(null)} titulo={nuevo && nuevo.tipo === "suscripcion" ? "Nueva suscripción" : "Algo que vence"}>
      {nuevo && (nuevo.tipo === "suscripcion" ? <div className="pad">
        <input className="campo" autoFocus placeholder="Spotify, iCloud, gym" value={nuevo.que} maxLength={80} onChange={(e) => setNuevo({ ...nuevo, que: e.target.value })} />
        <div className="v-cuatro"><label><span>Cuánto</span><input className="campo" inputMode="decimal" placeholder="$" value={nuevo.monto} onChange={(e) => setNuevo({ ...nuevo, monto: e.target.value })} /></label>
          <label><span>Día de cobro</span><input className="campo" inputMode="numeric" value={nuevo.dia_cobro} onChange={(e) => setNuevo({ ...nuevo, dia_cobro: e.target.value })} /></label></div>
        <button className="btn v-mt" disabled={!nuevo.que.trim()} onClick={async () => { await hacer("vence_agregar", { ...nuevo, monto: Number(nuevo.monto) || 0, dia_cobro: Number(nuevo.dia_cobro) || 1 }); setNuevo(null); }}>Guardar</button>
      </div> : <div className="pad">
        <div className="etiq">Qué es</div>
        <div className="chips envolver v-chips">{TIPOS.map(([k, n]) => <button key={k} className="chip" aria-pressed={nuevo.tipo === k} onClick={() => setNuevo({ ...nuevo, tipo: k, que: k === "otro" ? "" : n })}>{n}</button>)}</div>
        {nuevo.tipo === "otro" && <input className="campo v-mt-c" placeholder="Qué vence" value={nuevo.que} maxLength={80} onChange={(e) => setNuevo({ ...nuevo, que: e.target.value })} />}
        <div className="etiq">Vence el</div>
        <input className="campo" type="date" value={nuevo.fecha} onChange={(e) => setNuevo({ ...nuevo, fecha: e.target.value })} />
        <div className="etiq">De quién (opcional)</div>
        <input className="campo" placeholder="Yo, mamá, el carro" value={nuevo.quien} maxLength={40} onChange={(e) => setNuevo({ ...nuevo, quien: e.target.value })} />
        <button className="btn v-mt" disabled={!nuevo.fecha || !(nuevo.que || "").trim()} onClick={async () => { await hacer("vence_agregar", nuevo); setNuevo(null); }}>Guardar</button>
      </div>)}
    </Hoja>
    <Hoja abierta={!!renovar} cerrar={() => setRenovar(null)} titulo={renovar ? renovar.que : ""}>
      {renovar && <div className="pad">
        <div className="pie v-pie0">¿Ya lo renovaste? Pon la fecha nueva y vuelvo a avisarte a tiempo.</div>
        <input className="campo v-mt-c" type="date" value={renovar.nueva} onChange={(e) => setRenovar({ ...renovar, nueva: e.target.value })} />
        <button className="btn v-mt" disabled={!renovar.nueva} onClick={async () => { await hacer("vence_renovado", { id: renovar.id, fecha: renovar.nueva }); setRenovar(null); }}>Ya lo renové</button>
        <button className="btn texto v-peligro v-mt" onClick={() => { hacer("vence_quitar", { id: renovar.id }); setRenovar(null); }}>Quitar</button>
      </div>}
    </Hoja>
  </>;
}

// ================================================================ Súper y casa
// ================================================================ Notas
// Lo que le dices a Ónix «anótame…» (por voz, el atajo de Siri o el chat) sale aquí al momento; se tacha al tocarla.
function Notas({ v, hacer }) {
  const aviso = useAviso();
  const [nuevo, setNuevo] = useState("");
  const notas = v.notas || [];
  const hechas = notas.filter((x) => x.hecho);
  const agregar = async () => { if (nuevo.trim()) { await hacer("nota_agregar", { texto: nuevo }, false); setNuevo(""); } };
  const recs = recordatoriosDe(leer("onix-viene", null));
  const fila = (x) => <div key={x.id} className={"fila v-pend v-nota" + (x.hecho ? " hecho" : "")} onClick={() => hacer("nota_hecha", { id: x.id, hecho: !x.hecho }, false)}>
    <span className={"v-check" + (x.hecho ? " si" : "")}>{x.hecho && <Ico.check />}</span>
    <span className="cuerpo"><div className="t">{mayus(x.texto)}</div>{(x.sobre || x.creada) && <div className="s">{[x.sobre, x.creada ? new Date(x.creada * 1000).toLocaleDateString("es-MX", { day: "numeric", month: "short" }) : ""].filter(Boolean).join(" · ")}</div>}</span>
    <Quitar etiqueta="Quitar nota" onClick={async () => { await hacer("nota_quitar", { id: x.id }, false); aviso("Nota quitada", { t: "Deshacer", hacer: () => hacer("nota_agregar", { texto: x.texto, sobre: x.sobre }, false) }); }} /></div>;
  return <>
    <div className="pad-h v-agregar">
      <input className="campo" placeholder="Anota algo" value={nuevo} maxLength={1000} onChange={(e) => setNuevo(e.target.value)} onKeyDown={(e) => e.key === "Enter" && agregar()} />
      <button className="btn" disabled={!nuevo.trim()} onClick={agregar}>Anotar</button>
    </div>
    {recs.length > 0 && <Grupo titulo="Recordatorios">{recs.map((r) => <FilaRecordatorio key={r.id} r={r} />)}</Grupo>}
    {notas.some((x) => !x.hecho) && <Grupo>{notas.filter((x) => !x.hecho).map(fila)}</Grupo>}
    {!notas.length && !recs.length && <Grupo><Fila chev={false} t="Todavía no hay notas" s="Escríbela aquí o dile a Ónix «anótame que compre leche» por voz, el chat o el atajo de Siri." /></Grupo>}
    {hechas.length > 0 && <Grupo titulo={`Hechas (${hechas.length})`}>{hechas.slice(0, 30).map(fila)}</Grupo>}
  </>;
}

function Super({ v, hacer }) {
  const aviso = useAviso();
  const [nuevo, setNuevo] = useState("");
  const [que, setQue] = useState(null);
  const sp = v.super || { lista: [], siempre: [] };
  const pasillos = [...new Set(sp.lista.map((x) => x.pasillo))];
  const comprados = sp.lista.filter((x) => x.hecho).length;
  const agregar = async () => { if (nuevo.trim()) { await hacer("super_agregar", { cosas: nuevo }, false); setNuevo(""); } };
  return <>
    <div className="pad-h v-agregar">
      <input className="campo" placeholder="Qué falta, ej. leche" value={nuevo} maxLength={300} onChange={(e) => setNuevo(e.target.value)} onKeyDown={(e) => e.key === "Enter" && agregar()} />
      <button className="btn" disabled={!nuevo.trim()} onClick={agregar}>Agregar</button>
    </div>
    {pasillos.map((p) => <Grupo key={p} titulo={p}>
      {sp.lista.filter((x) => x.pasillo === p).map((x) => <div key={x.id} className={"fila v-pend" + (x.hecho ? " hecho" : "")} onClick={() => hacer("super_marcar", { id: x.id, hecho: !x.hecho }, false)}>
        <span className={"v-check" + (x.hecho ? " si" : "")}>{x.hecho && <Ico.check />}</span><span className="cuerpo"><div className="t">{x.que}</div></span>
        <Quitar etiqueta={`Quitar ${x.que}`} onClick={async () => { await hacer("super_quitar", { id: x.id }, false); aviso(`${x.que}, quitado`, { t: "Deshacer", hacer: () => hacer("super_agregar", { cosas: x.que }, false) }); }} /></div>)}
    </Grupo>)}
    {!sp.lista.length && <Grupo><Fila chev={false} t="La lista está vacía" s="Agrégale aquí o dile a Ónix «agrega leche al súper». Se acomoda por pasillo." /></Grupo>}
    {comprados > 0 && <div className="pad-h v-fila-acc"><button className="v-link" onClick={() => hacer("super_limpiar")}>Quitar lo comprado ({comprados})</button></div>}
    {sp.siempre.length > 0 && <Grupo titulo="Lo de siempre" sinLista>
      <div className="pad-h"><div className="chips envolver v-chips v-sin-pad">{sp.siempre.map((x) => <button key={x.id} className="chip v-chip-mas" onClick={() => hacer("super_agregar", { cosas: x.que }, false)}>+ {x.que}</button>)}</div></div>
    </Grupo>}
    <Grupo titulo="Quehaceres" der={<button className="cab-ver" onClick={() => setQue({ que: "", cada_dias: 7, quien: "" })}>Agregar</button>} sinLista>
      <div className="medidores v-medidores v-casa">
        {(v.casa || []).map((c) => <div key={c.id} className="v-que">
          <div className="m-cab"><span>{c.que}{c.quien ? <span className="v-tenue"> · {c.quien}</span> : null}</span>
            <span className="v-que-acc"><button className="v-mini" onClick={() => hacer("casa_hecho", { id: c.id })}>Hecho</button><Quitar onClick={() => hacer("casa_quitar", { id: c.id }, false)} /></span></div>
          <div className="m-riel"><span style={{ width: `${Math.min(100, Math.round(c.nivel * 100))}%` }} /></div>
          <div className="m-pie">{c.hace === 0 ? "Hecho hoy" : `Hace ${c.hace} día${c.hace > 1 ? "s" : ""}`} · cada {c.cada_dias} día{c.cada_dias > 1 ? "s" : ""}</div>
        </div>)}
        {!(v.casa || []).length && <div className="pie v-pie0">La barra se va llenando con los días; cuando lo haces, regresa a cero. Sin fechas fijas que te hagan sentir atrasado.</div>}
      </div>
    </Grupo>
    <Hoja abierta={!!que} cerrar={() => setQue(null)} titulo="Quehacer">
      {que && <div className="pad">
        <input className="campo" autoFocus placeholder="Limpiar arenero, lavar ropa" value={que.que} maxLength={60} onChange={(e) => setQue({ ...que, que: e.target.value })} />
        <div className="etiq">Cada cuánto</div>
        <div className="seg-ajuste">{[[1, "Diario"], [2, "2 días"], [3, "3 días"], [7, "Semana"], [14, "2 sem"], [30, "Mes"]].map(([n, t]) => <button key={n} aria-pressed={que.cada_dias === n} onClick={() => setQue({ ...que, cada_dias: n })}>{t}</button>)}</div>
        <div className="etiq">A quién le toca (opcional)</div>
        <input className="campo" value={que.quien} maxLength={40} onChange={(e) => setQue({ ...que, quien: e.target.value })} />
        <button className="btn v-mt" disabled={!que.que.trim()} onClick={async () => { await hacer("casa_agregar", que); setQue(null); }}>Guardar</button>
      </div>}
    </Hoja>
  </>;
}

// ================================================================ Hábitos (por semana, sin rachas que se rompan)
const DIAS_C = ["L", "M", "M", "J", "V", "S", "D"];
const PLANTILLAS = [["Tomar agua", 7], ["Leer 10 min", 5], ["Dormir antes de 12", 5], ["Estudiar", 5], ["Gym", 3], ["Meditar", 4], ["Caminar", 4]];
function Habitos({ v, hacer }) {
  const [nuevo, setNuevo] = useState(null);
  const hs = v.habitos || [];
  const hoyI = (new Date().getDay() + 6) % 7;
  const lunes = new Date(); lunes.setDate(lunes.getDate() - hoyI);
  const diaIso = (i) => { const d = new Date(lunes); d.setDate(d.getDate() + i); return isoLocal(d); };
  return <>
    <div className="pie v-pie-arriba">Cada hábito tiene una meta por semana. Si un día no se pudo, no pasa nada: cuenta la semana.</div>
    {hs.map((h) => <Grupo key={h.id} titulo={h.nombre} der={<span className="mono">{h.hechos}/{h.meta} esta semana</span>} sinLista>
      <div className="pad-h v-semana">
        {h.semana.map((on, i) => <button key={i} className={"v-dia-h" + (on ? " si" : "") + (i === hoyI ? " hoy" : "") + (i > hoyI ? " futuro" : "")} disabled={i > hoyI}
          aria-label={`${DIAS_C[i]} ${on ? "hecho" : "sin hacer"}`} onClick={() => hacer("habito_marcar", { id: h.id, dia: diaIso(i), hecho: !on }, false)}>{DIAS_C[i]}</button>)}
      </div>
      <div className="pad-h v-mapa" aria-label="Últimas 8 semanas">{h.semanas.map((n, i) => <span key={i} title={`${n} de ${h.meta}`} style={{ opacity: 0.15 + 0.85 * Math.min(1, n / h.meta) }} />)}<em>8 semanas</em></div>
      <div className="pad-h v-fila-acc"><button className="v-link" onClick={() => hacer("habito_quitar", { id: h.id })}>Quitar</button></div>
    </Grupo>)}
    <Grupo titulo={hs.length ? "Otro hábito" : "Empieza con uno o dos"} sinLista>
      <div className="pad-h"><div className="chips envolver v-chips v-sin-pad">{PLANTILLAS.filter(([n]) => !hs.some((h) => h.nombre === n)).map(([n, m]) => <button key={n} className="chip v-chip-mas" onClick={() => hacer("habito_agregar", { nombre: n, meta: m })}>+ {n}</button>)}
        <button className="chip v-chip-mas" onClick={() => setNuevo({ nombre: "", meta: 3 })}>Otro</button></div></div>
      {hs.length >= 5 && <div className="pie">Con 5 ya es bastante: los que se quedan son los pocos que sí importan.</div>}
    </Grupo>
    <Hoja abierta={!!nuevo} cerrar={() => setNuevo(null)} titulo="Nuevo hábito">
      {nuevo && <div className="pad">
        <input className="campo" autoFocus placeholder="Qué hábito" value={nuevo.nombre} maxLength={50} onChange={(e) => setNuevo({ ...nuevo, nombre: e.target.value })} />
        <div className="etiq">Veces por semana</div>
        <div className="seg-ajuste">{[1, 2, 3, 4, 5, 6, 7].map((n) => <button key={n} aria-pressed={nuevo.meta === n} onClick={() => setNuevo({ ...nuevo, meta: n })}>{n}</button>)}</div>
        <button className="btn v-mt" disabled={!nuevo.nombre.trim()} onClick={async () => { await hacer("habito_agregar", nuevo); setNuevo(null); }}>Guardar</button>
      </div>}
    </Hoja>
  </>;
}

// ================================================================ Ánimo y diario
const CARAS = ["Muy mal", "Mal", "Normal", "Bien", "Muy bien"];
const CHIPS_ANIMO = ["Clase", "Trabajo", "Gym", "Amigos", "Familia", "Pareja", "Dormí bien", "Dormí mal", "Comí bien", "Estrés", "Descansé", "Salí"];
function Animo({ v, hacer, pedir }) {
  const a = v.animo || { dias: [] };
  const [hoy, setHoy] = useState(() => ({ nivel: a.hoy ? a.hoy.nivel : 0, chips: (a.hoy && a.hoy.chips) || [], nota: (a.hoy && a.hoy.nota) || "" }));
  const guardar = async (x) => { setHoy(x); if (x.nivel) await hacer("animo", x, false); };
  return <>
    <Grupo titulo="¿Cómo va tu día?" sinLista>
      <div className="pad-h">
        <div className="seg-ajuste v-niveles">{CARAS.map((t, i) => <button key={t} aria-pressed={hoy.nivel === i + 1} onClick={() => guardar({ ...hoy, nivel: i + 1 })}>{t}</button>)}</div>
        {hoy.nivel > 0 && <>
          <div className="etiq">¿Qué hiciste?</div>
          <Chips multi opciones={CHIPS_ANIMO} valor={hoy.chips} cambiar={(chips) => guardar({ ...hoy, chips })} />
          <div className="etiq">¿Algo que quieras guardar de hoy?</div>
          <CampoGuarda largo valor={hoy.nota} placeholder="Opcional. Solo lo ves tú y Ónix." guardar={(nota) => guardar({ ...hoy, nota })} />
        </>}
      </div>
    </Grupo>
    <Grupo titulo="Últimas 5 semanas" sinLista>
      <div className="pad-h v-pixeles">{a.dias.map((d) => <span key={d.dia} className={d.nivel ? `n${d.nivel}` : ""} title={`${d.dia}${d.nivel ? ": " + CARAS[d.nivel - 1] : ""}`} />)}</div>
      <div className="pie">Más oscuro, mejor día. {a.promedio ? `Tu promedio: ${CARAS[Math.round(a.promedio) - 1].toLowerCase()}.` : ""}</div>
    </Grupo>
    {(a.lo_que_sube || []).length > 0 && <Grupo titulo="Lo que más te sube el ánimo">
      {a.lo_que_sube.map((x) => <Fila key={x.chip} chev={false} t={x.chip} s={`Esos días andas ${CARAS[Math.round(x.promedio) - 1].toLowerCase()}`} />)}
    </Grupo>}
    {a.hace_un_mes && a.hace_un_mes.nota && <Grupo titulo="Hace un mes"><Fila chev={false} multi t={a.hace_un_mes.nota} s={CARAS[(a.hace_un_mes.nivel || 3) - 1]} /></Grupo>}
    {pedir && <div className="pad-h v-acciones"><button className="btn borde" onClick={() => pedir("Quiero platicar de cómo me fue hoy")}>Platicarlo con Ónix</button></div>}
    <div className="pie">Si te sientes mal varios días seguidos, platícalo con alguien de confianza o con un profesional. En México puedes llamar a la Línea de la Vida: 800 911 2000.</div>
  </>;
}

// ================================================================ Salud
function Salud({ v, hacer, pedir }) {
  const s = v.salud || { meds: [], citas: [], datos: [] };
  const [nuevo, setNuevo] = useState(null);
  const ahora = new Date(); const hhmm = `${String(ahora.getHours()).padStart(2, "0")}:${String(ahora.getMinutes()).padStart(2, "0")}`;
  return <>
    <Grupo titulo="Hoy" der={<button className="cab-ver" onClick={() => setNuevo({ tipo: "med", nombre: "", dosis: "", horas: "09:00", quien: "Yo" })}>Medicina</button>}>
      {s.meds.flatMap((m) => m.horas.map((h) => {
        const tomada = m.hoy.length > m.horas.indexOf(h);
        return <div key={m.id + h} className={"fila v-pend" + (tomada ? " hecho" : "")}>
          <span className="mono v-hora">{h}</span>
          <span className="cuerpo"><div className="t">{m.nombre}{m.quien !== "Yo" ? <span className="v-tenue"> · {m.quien}</span> : null}</div>{m.dosis && <div className="s">{m.dosis}</div>}</span>
          {tomada ? <span className="v-tenue v-ok">Tomada</span> : <button className="v-mini" onClick={() => hacer("salud_tome", { id: m.id, hora: hhmm })}>Tomé</button>}
        </div>;
      }))}
      {!s.meds.length && <Fila chev={false} t="Sin medicinas" s="Si tomas algo, apúntalo y te llega un aviso a la hora. También sirve para tu mamá o tu gato." />}
    </Grupo>
    <Grupo titulo="Citas" der={<button className="cab-ver" onClick={() => setNuevo({ tipo: "cita", nombre: "", fecha: "", nota: "", quien: "Yo" })}>Agregar</button>}>
      {s.citas.map((c) => <div key={c.id} className="fila"><span className="cuerpo"><div className="t">{c.nombre}{c.quien !== "Yo" ? <span className="v-tenue"> · {c.quien}</span> : null}</div>
        <div className="s multi">{(c.fecha || "").replace("T", " ")}{c.nota ? ` · Preguntar: ${c.nota}` : ""}</div></span><Quitar onClick={() => hacer("salud_quitar", { id: c.id })} /></div>)}
      {!s.citas.length && <Fila chev={false} t="Sin citas" s="Te llega un aviso la noche anterior con lo que querías preguntarle al doctor." />}
    </Grupo>
    <Grupo titulo="A la mano" der={<button className="cab-ver" onClick={() => setNuevo({ tipo: "dato", nombre: "", nota: "", quien: "Yo" })}>Agregar</button>}>
      {s.datos.map((d) => <div key={d.id} className="fila"><span className="cuerpo"><div className="t">{d.nombre}{d.quien !== "Yo" ? <span className="v-tenue"> · {d.quien}</span> : null}</div>{d.nota && <div className="s multi">{d.nota}</div>}</span>
        <Quitar onClick={() => hacer("salud_quitar", { id: d.id })} /></div>)}
      {!s.datos.length && <Fila chev={false} t="Alergias, tipo de sangre, seguro" s="Para tenerlo a la mano en una emergencia." />}
    </Grupo>
    {s.meds.length > 0 && <Grupo>{s.meds.map((m) => <Fila key={m.id} chev={false} peligro t={`Quitar ${m.nombre}`} onClick={() => hacer("salud_quitar", { id: m.id })} />)}</Grupo>}
    <div className="pie">Ónix no da diagnósticos. Para dudas de dosis o síntomas, tu doctor o tu farmacia.</div>
    <Hoja abierta={!!nuevo} cerrar={() => setNuevo(null)} titulo={nuevo ? { med: "Medicina", cita: "Cita", dato: "Dato de salud" }[nuevo.tipo] : ""}>
      {nuevo && <div className="pad">
        <input className="campo" autoFocus placeholder={{ med: "Nombre de la medicina", cita: "Dentista, ginecóloga", dato: "Alergia, tipo de sangre" }[nuevo.tipo]} value={nuevo.nombre} maxLength={80} onChange={(e) => setNuevo({ ...nuevo, nombre: e.target.value })} />
        {nuevo.tipo === "med" && <><div className="etiq">Dosis</div><input className="campo" placeholder="1 pastilla" value={nuevo.dosis} maxLength={60} onChange={(e) => setNuevo({ ...nuevo, dosis: e.target.value })} />
          <div className="etiq">A qué horas</div><input className="campo" placeholder="08:00, 20:00" value={nuevo.horas} maxLength={60} onChange={(e) => setNuevo({ ...nuevo, horas: e.target.value })} /></>}
        {nuevo.tipo === "cita" && <><div className="etiq">Cuándo</div><input className="campo" type="datetime-local" value={nuevo.fecha} onChange={(e) => setNuevo({ ...nuevo, fecha: e.target.value })} />
          <div className="etiq">Qué le quieres preguntar</div><input className="campo" placeholder="Opcional" value={nuevo.nota} maxLength={300} onChange={(e) => setNuevo({ ...nuevo, nota: e.target.value })} /></>}
        {nuevo.tipo === "dato" && <><div className="etiq">Detalle</div><input className="campo" placeholder="Opcional" value={nuevo.nota} maxLength={300} onChange={(e) => setNuevo({ ...nuevo, nota: e.target.value })} /></>}
        <div className="etiq">De quién</div>
        <Chips opciones={["Yo", "Mamá", "Papá", "Mascota"]} valor={nuevo.quien} cambiar={(quien) => setNuevo({ ...nuevo, quien: quien || "Yo" })} />
        <button className="btn v-mt" disabled={!nuevo.nombre.trim() || (nuevo.tipo === "cita" && !nuevo.fecha)} onClick={async () => { await hacer("salud_agregar", nuevo); setNuevo(null); }}>Guardar</button>
      </div>}
    </Hoja>
  </>;
}

// ================================================================ Viajes
function Viajes({ v, hacer, pedir }) {
  const [nuevo, setNuevo] = useState(null);
  const [mas, setMas] = useState({});
  const vs = v.viajes || [];
  return <>
    <div className="pad-h v-acciones"><button className="btn" onClick={() => setNuevo({ destino: "", ida: "", regreso: "" })}>Nuevo viaje</button></div>
    {vs.map((x) => {
      const hechos = x.checklist.filter((c) => c.hecho).length;
      return <Grupo key={x.id} titulo={x.destino} der={<span className="mono">{x.faltan > 0 ? `en ${x.faltan} d` : x.faltan === 0 ? "hoy" : "de viaje"}</span>} sinLista>
        <div className="pie v-pie-arriba">{x.ida.slice(8, 10)}/{x.ida.slice(5, 7)}{x.regreso ? ` al ${x.regreso.slice(8, 10)}/${x.regreso.slice(5, 7)}` : ""} · {hechos} de {x.checklist.length} listo</div>
        {(x.alertas || []).map((a) => <div key={a} className="v-respuesta v-alerta">{a}</div>)}
        <div className="lista">
          {x.checklist.map((c) => <div key={c.que} className={"fila v-pend" + (c.hecho ? " hecho" : "")} onClick={() => hacer("viaje_check", { id: x.id, que: c.que, hecho: !c.hecho }, false)}>
            <span className={"v-check" + (c.hecho ? " si" : "")}>{c.hecho && <Ico.check />}</span><span className="cuerpo"><div className="t">{c.que}</div></span></div>)}
          <div className="fila v-pend"><span className="v-check v-hueco" /><input className="v-in" placeholder="Agregar a la lista" value={mas[x.id] || ""} maxLength={80}
            onChange={(e) => setMas({ ...mas, [x.id]: e.target.value })} onKeyDown={async (e) => { if (e.key === "Enter" && (mas[x.id] || "").trim()) { await hacer("viaje_check", { id: x.id, agregar: mas[x.id].trim() }, false); setMas({ ...mas, [x.id]: "" }); } }} /></div>
        </div>
        <div className="pad-h v-fila-acc v-dos">
          {pedir && <button className="v-link" onClick={() => pedir(`Ayúdame con mi viaje a ${x.destino} del ${x.ida}${x.regreso ? " al " + x.regreso : ""}: qué llevar según el clima allá y qué me falta del checklist`)}>¿Qué llevo? (Ónix)</button>}
          <button className="v-link" onClick={() => hacer("viaje_quitar", { id: x.id })}>Quitar</button>
        </div>
      </Grupo>;
    })}
    {!vs.length && <Grupo><Fila chev={false} t="Sin viajes" s="Apunta uno y se arma el checklist. Si tu pasaporte vence antes de regresar, te llega un aviso." /></Grupo>}
    <Hoja abierta={!!nuevo} cerrar={() => setNuevo(null)} titulo="Nuevo viaje">
      {nuevo && <div className="pad">
        <input className="campo" autoFocus placeholder="A dónde" value={nuevo.destino} maxLength={60} onChange={(e) => setNuevo({ ...nuevo, destino: e.target.value })} />
        <div className="v-cuatro"><label><span>Ida</span><input className="campo" type="date" value={nuevo.ida} onChange={(e) => setNuevo({ ...nuevo, ida: e.target.value })} /></label>
          <label><span>Regreso</span><input className="campo" type="date" value={nuevo.regreso} onChange={(e) => setNuevo({ ...nuevo, regreso: e.target.value })} /></label></div>
        <button className="btn v-mt" disabled={!nuevo.destino.trim() || !nuevo.ida} onClick={async () => { await hacer("viaje", nuevo); setNuevo(null); }}>Guardar</button>
      </div>}
    </Hoja>
  </>;
}


// ================================================================ Salud (botón redondo de Inicio)
// Todo lo de tu cuerpo junto: comida y tu dieta, gym, medicinas y citas, hábitos y ánimo.
export function SaludInicio({ abrir, atras, de = "Inicio" }) {
  const { v, error, cargar } = useVida();
  const c = v && v.comida;
  const ir = (id) => abrir({ que: "vida_sec", id, titulo: TITULOS[id] || SEC(id)[1], de: "Salud" });
  const medsHoy = v && v.salud ? v.salud.meds.reduce((n, m) => n + Math.max(0, m.horas.length - m.hoy.length), 0) : 0;
  return (
    <Pantalla titulo="Salud" sub="Tu comida, tu dieta, el gym y tus medicinas en un solo lugar" recargar={cargar}
      izq={atras && <button className="atras" onClick={atras}><Ico.chevI /><span>{de}</span></button>}>
      {!v ? (error ? <Grupo><Fila chev={false} t="No se pudo leer tu salud" s={error} /></Grupo> : <Esqueleto filas={5} />) : <>
        <Grupo titulo="Hoy">
          <Fila icono={<span className="ico-tono tono-verde"><IcoV.comida /></span>} t="Comida" onClick={() => ir("comida")}
            s={c ? (c.objetivo.kcal ? `${numero(c.total.kcal)} de ${numero(c.objetivo.kcal)} kcal, ${numero(c.total.proteina)} g de proteína` : `${numero(c.total.kcal)} kcal. Arma tu dieta para tener meta`) : "Foto de tu comida"} />
          <Fila icono={<span className="ico-tono tono-azul"><IcoV.gym /></span>} t={v.gym_plan ? "Gym" : "Armar mi rutina"} onClick={() => ir("gym")} multi
            s={v.gym_plan ? `${v.gym_plan.split} · ${v.gym_plan.sesiones.map((x) => x.dia_t).join(", ")}`
              : "Contestas unas preguntas y Ónix te arma la rutina con series, reps, descansos y cómo hacer cada ejercicio"} />
          <Fila icono={<span className="ico-tono tono-rosa"><IcoV.salud /></span>} t="Medicinas y citas" s={medsHoy ? `${medsHoy} por tomar hoy` : dato("salud", v)[1] || "Aviso a la hora"} onClick={() => ir("salud")} />
        </Grupo>
        <div className="grupo"><div className="cab"><span>También</span></div><Rejilla ids={["habitos", "animo"]} v={v} abrir={abrir} de="Salud" tono="verde" /></div>
        <div className="pie">Ónix no es tu doctor ni tu nutriólogo: si algo duele, te marea o tienes una condición, pregúntale a un profesional.</div>
      </>}
    </Pantalla>
  );
}

// Plantillas de las notas: las de fábrica, las de tus clases y las tuyas. Se ven, se editan y se crean aquí,
// a mano o pidiéndoselas a la IA (con una frase o una foto de apuntes que te gusten).
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { api } from "./base.js";
import { Reorder, useDragControls } from "motion/react";
import { Pantalla, Fila, Ico, Hoja, Esqueleto, Cara, Plegable, useAviso } from "./ui.jsx";
import { Interruptor } from "./ajustes.jsx";

const ORDEN_GRUPOS = ["Tus clases", "Tuyas", "Escuela", "Trabajo", "Personal"];

export function usePlantillas() {
  const [ps, setPs] = useState(null);
  const [yo, setYo] = useState(null);           // tu escuela, nombre y matrícula para las carátulas
  const [error, setError] = useState("");
  const cargar = async () => {
    try { const r = await api("/api/plantillas"); setPs(r.plantillas || {}); setYo(r.caratula_datos || {}); setError(""); }
    catch (e) { setError(e.message); }
  };
  useEffect(() => { cargar(); }, []);
  return { ps, setPs, yo, setYo, error, cargar };
}

function agrupar(ps) {
  const g = {};
  Object.values(ps || {}).forEach((p) => { (g[p.grupo] = g[p.grupo] || []).push(p); });
  return Object.keys(g).sort((a, b) => (ORDEN_GRUPOS.indexOf(a) + 99) % 99 - (ORDEN_GRUPOS.indexOf(b) + 99) % 99).map((k) => [k, g[k]]);
}

function cuandoSola(p) {
  return (p.materias || []).length ? "Se usa sola en tu clase" : (p.palabras || []).length ? `Se usa sola si dices «${p.palabras[0]}»` : "";
}

// ---------------------------------------------------------------- la lista
export function Plantillas({ abrir, atras }) {
  const { ps, error, cargar } = usePlantillas();
  const [nueva, setNueva] = useState(false);
  return (
    <Pantalla titulo="Plantillas" recargar={cargar} sub="Cómo se hacen las notas de cada grabación"
      izq={atras && <button className="atras" onClick={atras}><Ico.chevI /><span>Atrás</span></button>}
      der={<button className="icono-btn con-texto" onClick={() => setNueva(true)}><Ico.clip /><span>Nueva</span></button>}>
      <div className="grupo guia-grupo"><Plegable titulo="Cómo funcionan las plantillas">
        <div className="guia-pl">
          <p><b>Qué son.</b> Una plantilla le dice a Ónix cómo hacer las notas de una grabación: qué secciones lleva, en qué orden, en qué tono escribe y cómo se ve el Word o PDF.</p>
          <p><b>Se escoge sola.</b> Por lo que dices al empezar a grabar («graba la clase de redes»), por la materia que tienes en tu calendario a esa hora o, si nada cuadra, la IA lee los primeros minutos.</p>
          <p><b>Arma la tuya.</b> Toca el + de arriba. La puedes escribir tú, pedírsela a la IA con una frase o mandarle foto de unos apuntes que te gusten. Adentro mueves los bloques, escoges el tono, el estilo, los títulos y si lleva carátula.</p>
          <p><b>Cambiarla en una grabación.</b> En la grabación, abajo del resumen, toca «Cambiar». Las versiones que ya hiciste se cambian sin gastar; una plantilla nueva vuelve a hacer las notas completas con Claude.</p>
          <p><b>Solo el mapa o el repaso.</b> Si a una grabación le falta uno, en su pestaña dale «Generar». Solo hace eso, lo demás se queda igual.</p>
        </div>
      </Plegable></div>
      {error && <div className="grupo"><div className="lista"><Fila chev={false} multi t="No se pudieron leer las plantillas" s={error} onClick={cargar} /></div></div>}
      {!ps && !error && <div className="grupo"><Esqueleto filas={6} /></div>}
      {ps && agrupar(ps).map(([g, ls]) => (
        <div className="grupo" key={g}>
          <div className="cab"><span>{g}</span></div>
          <div className="lista">{ls.map((p) => (
            <Fila key={p.clave} multi t={p.nombre + (p.editada ? " (editada)" : "")}
              s={[p.descripcion, cuandoSola(p)].filter(Boolean).join(" · ")}
              onClick={() => abrir({ que: "plantilla", id: p.clave, titulo: p.nombre })} />
          ))}</div>
        </div>
      ))}
      {ps && <div className="pie" style={{ paddingBottom: 30 }}>Ónix escoge sola la plantilla: primero por lo que dices al empezar a grabar, luego por la materia que tienes en tu calendario a esa hora y, si nada cuadra, la IA lee los primeros minutos. Siempre puedes cambiarla después en la grabación.</div>}
      <NuevaPlantilla abierta={nueva} cerrar={() => setNueva(false)} abrir={abrir} />
    </Pantalla>
  );
}

// ---------------------------------------------------------------- crear: a mano o con la IA
function achicar(archivo, lado = 1280) {
  return new Promise((ok, mal) => {
    const img = new Image();
    img.onload = () => {
      const k = Math.min(1, lado / Math.max(img.width, img.height));
      const c = document.createElement("canvas");
      c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      ok(c.toDataURL("image/jpeg", 0.82)); URL.revokeObjectURL(img.src);
    };
    img.onerror = () => mal(new Error("No se pudo abrir la foto"));
    img.src = URL.createObjectURL(archivo);
  });
}

function NuevaPlantilla({ abierta, cerrar, abrir }) {
  const aviso = useAviso();
  const [modo, setModo] = useState("");
  const [pedido, setPedido] = useState("");
  const [foto, setFoto] = useState(null);
  const [yendo, setYendo] = useState(false);
  useEffect(() => { if (!abierta) { setModo(""); setPedido(""); setFoto(null); setYendo(false); } }, [abierta]);
  const armar = async () => {
    setYendo(true);
    try {
      const { borrador } = await api("/api/plantilla_ia", { pedido, imagen: foto || undefined });
      cerrar(); abrir({ que: "plantilla", id: "nueva-" + Date.now(), titulo: borrador.nombre, borrador });
    } catch (e) { aviso("No se pudo: " + e.message); setYendo(false); }
  };
  return (
    <Hoja abierta={abierta} cerrar={cerrar} titulo={modo === "ia" ? "Que la arme la IA" : "Nueva plantilla"}>
      {!modo && <>
        <div className="lista">
          <Fila icono={<Cara tam={22} corona={false} />} multi t="Que la arme la IA" s="Le dices para qué es, o le mandas foto de unos apuntes que te gusten" onClick={() => setModo("ia")} />
          <Fila icono={<Ico.etiqueta />} multi t="Escribirla yo" s="Desde cero" onClick={() => { cerrar(); abrir({ que: "plantilla", id: "nueva-" + Date.now(), titulo: "Nueva plantilla", borrador: VACIA }); }} />
        </div>
        <div className="pad" style={{ marginTop: 14 }}><button className="btn borde" onClick={cerrar}>Cancelar</button></div>
      </>}
      {modo === "ia" && <div className="pad">
        <textarea className="campo area" rows={4} autoFocus value={pedido} onChange={(e) => setPedido(e.target.value)}
          placeholder="Para mi clase de redes: que saque los comandos de Cisco, las topologías y lo que dijo que entra en el examen" />
        <label className="foto-in">
          <input type="file" accept="image/*" onChange={async (e) => { const f = e.target.files[0]; if (f) { try { setFoto(await achicar(f)); } catch (x) { aviso(x.message); } } }} />
          {foto ? <img src={foto} alt="Tus apuntes" /> : <span>Agregar foto de apuntes (opcional)</span>}
        </label>
        <div className="pie" style={{ padding: "8px 0 0" }}>La IA copia la estructura de tus apuntes y arma las secciones. Antes de guardarla la puedes cambiar.</div>
        <button className="btn" style={{ marginTop: 14 }} disabled={yendo || (!pedido.trim() && !foto)} onClick={armar}>{yendo ? "Armándola" : "Armar plantilla"}</button>
      </div>}
    </Hoja>
  );
}

// un textarea que crece con lo que escribes (en el cel no hay que andar haciendo scroll adentro)
function Area({ value, onChange, min = 2, ...resto }) {
  const r = useRef(null);
  useLayoutEffect(() => { const t = r.current; if (!t) return; t.style.height = "auto"; t.style.height = t.scrollHeight + 2 + "px"; }, [value]);
  return <textarea ref={r} className="campo area" rows={min} value={value} onChange={onChange} {...resto} />;
}

const VACIA = { nombre: "", grupo: "Tuyas", descripcion: "", enfoque: "", secciones: [], materias: [], palabras: [], estudio: true,
  tono: "normal", largo: "normal", estilo: "cuaderno", color: "azul", titulos: "normal", aprendido: "", fotos: [],
  caratula: { on: false, estilo: "cuaderno", color: "", profesor: "", titulo: "" } };
const CARATULAS = [["cuaderno", "Cuaderno"], ["moderna", "Moderna"], ["clasica", "Clásica"]];
const DATOS_YO = [["escuela", "Escuela", "Tu universidad"], ["carrera", "Carrera", "Ingeniería en..."],
  ["nombre", "Tu nombre", "Como va en tus trabajos"], ["matricula", "Matrícula", "A0..."], ["grupo", "Grupo", "Opcional"]];

// ---------------------------------------------------------------- lo que se escoge
export const TONOS = [
  ["normal", "Normal", "Vimos MQTT y CoAP, cómo manda mensajes cada uno y cuándo conviene usar cuál."],
  ["profesional", "Profesional", "Se revisaron los protocolos MQTT y CoAP, sus diferencias de funcionamiento y los criterios para elegir entre ellos."],
  ["divertido", "Divertido", "MQTT y CoAP se pelearon por ver quién gasta menos batería. Spoiler: depende de si tienes broker o no."],
  ["academico", "Académico", "MQTT (publicación/suscripción con broker) y CoAP (modelo REST sobre UDP) se compararon en latencia, confiabilidad y consumo."],
  ["al_grano", "Al grano", "MQTT: pub/sub con broker. CoAP: REST sobre UDP. Batería baja: CoAP."],
];
const LARGOS = [["corto", "Corto"], ["normal", "Normal"], ["detallado", "Detallado"]];
const ESTILOS = [["cuaderno", "Cuaderno"], ["limpio", "Limpio"], ["profesional", "Profesional"], ["colores", "Colores"]];
export const COLORES = { morado: ["#5B40C4", "#EEE9FF"], azul: ["#2F6FDB", "#E6EEFC"], verde: ["#1F7A5A", "#E3F5EC"],
  rojo: ["#C0392B", "#FBE7E4"], naranja: ["#C2551B", "#FDEDE2"], negro: ["#222222", "#EEEEEE"] };
const TITULOS = [["normal", "Normales"], ["numerados", "1. Numerados"], ["mayusculas", "MAYÚSCULAS"], ["subrayados", "Subrayados"]];
const TIPOS = {
  resumen: ["Resumen", "Lo importante en párrafos"],
  puntos: ["Puntos clave", "Cada idea con el minuto donde se dijo"],
  capitulos: ["Capítulos", "Los temas de la clase con su minuto"],
  pendientes: ["Pendientes", "Tareas y acuerdos, con quién y cuándo"],
  fechas: ["Fechas", "Exámenes y entregas, van a tu calendario"],
  mapa: ["Mapa", "Mapa mental y de conceptos con flechas"],
  estudio: ["Repaso", "Preguntas tipo examen y tarjetas"],
  dudas: ["Quedó en el aire", "Lo que no se resolvió o no se entendió"],
  transcripcion: ["Transcripción", "Todo lo que se dijo, al final del documento"],
};
const SUGERIDAS = [
  ["Definiciones", "Cada término nuevo con su definición exacta"],
  ["Fórmulas", "Cada fórmula escrita completa, qué es cada variable y cuándo se usa"],
  ["Comandos o código", "Cada comando o pedazo de código tal cual, con para qué sirve"],
  ["Ejemplos", "Los ejemplos y ejercicios que se resolvieron, paso a paso"],
  ["Entra en el examen", "Lo que el profe dijo que viene en el examen"],
  ["Acuerdos", "Lo que se decidió, quién lo hace y para cuándo"],
  ["Ideas", "Ideas o propuestas que salieron, aunque no se decidieran"],
];

export function bloquesIniciales(p) {
  if ((p.bloques || []).length) return p.bloques;
  return [{ tipo: "resumen", on: true },
    ...(p.secciones || []).filter((x) => (x.titulo || "").trim()).map((x) => ({ tipo: "seccion", on: true, titulo: x.titulo, que: x.que || "" })),
    ...["puntos", "pendientes", "fechas", "mapa"].map((t) => ({ tipo: t, on: true })), { tipo: "estudio", on: p.estudio !== false },
    { tipo: "dudas", on: true }, { tipo: "capitulos", on: false }, { tipo: "transcripcion", on: true }];
}
const nombreBloque = (b) => (b.tipo === "seccion" ? b.titulo : TIPOS[b.tipo][0]);
const subBloque = (b) => (b.tipo === "seccion" ? b.que || "Tu sección" : TIPOS[b.tipo][1]);
let llaves = 0;
const conLlave = (b) => (b._k ? b : { ...b, _k: "b" + ++llaves });

function ListaChips({ valores, poner, placeholder }) {
  const [t, setT] = useState("");
  const agregar = () => { const v = t.trim(); if (v && !valores.includes(v)) poner([...valores, v]); setT(""); };
  return (
    <div className="chips-edit">
      {valores.map((v) => <button key={v} className="chip quitar" onClick={() => poner(valores.filter((x) => x !== v))} aria-label={"Quitar " + v}>{v}<span aria-hidden="true">×</span></button>)}
      <input value={t} onChange={(e) => setT(e.target.value)} placeholder={placeholder} enterKeyHint="done"
        onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); agregar(); } }} onBlur={agregar} />
    </div>
  );
}

// ---------------------------------------------------------------- una fila de bloque (se arrastra de la rayita)
function FilaBloque({ b, cambiar, abrir }) {
  const controles = useDragControls();
  return (
    <Reorder.Item value={b} dragListener={false} dragControls={controles} className={"fila caratula bloque-fila" + (b.on ? "" : " apagado")}
      onDragStart={() => document.body.classList.add("arrastrando")} onDragEnd={() => document.body.classList.remove("arrastrando")}
      whileDrag={{ scale: 1.03, boxShadow: "0 10px 28px rgba(0,0,0,.28)", backgroundColor: "var(--hoja)", zIndex: 2 }}
      transition={{ type: "spring", damping: 30, stiffness: 420 }} as="div">
      <span className="agarre-fila" onPointerDown={(e) => { e.preventDefault(); document.body.classList.add("arrastrando"); try { window.getSelection().removeAllRanges(); } catch (x) { /* nada */ } controles.start(e); }}
        onContextMenu={(e) => e.preventDefault()} onTouchStart={(e) => e.stopPropagation()} onTouchMove={(e) => e.stopPropagation()} aria-label={"Mover " + nombreBloque(b)}><Ico.agarrar /></span>
      <button className="cuerpo" onClick={abrir}>
        <div className="t">{nombreBloque(b)}</div>
        <div className="s multi">{subBloque(b)}</div>
      </button>
      {b.tipo === "resumen" ? <span className="siempre">Siempre</span> : <Interruptor on={b.on} etiqueta={nombreBloque(b)} cambiar={(v) => cambiar({ ...b, on: v })} />}
    </Reorder.Item>
  );
}

function achicarFoto(f) { return achicar(f, 1100); }

export function PaginaPlantilla({ id, borrador, atras }) {
  const aviso = useAviso();
  const { ps, setPs, yo, setYo } = usePlantillas();
  const [yoCambio, setYoCambio] = useState(false);
  const nueva = String(id).startsWith("nueva-");
  const preparar = (x) => ({ ...VACIA, ...x, caratula: { ...VACIA.caratula, ...(x.caratula || {}) }, bloques: bloquesIniciales({ ...VACIA, ...x }).map(conLlave) });
  const [p, setP] = useState(nueva ? preparar(borrador || {}) : null);
  const [cambio, setCambio] = useState(nueva && !!(borrador && (borrador.enfoque || borrador.nombre)));
  const [guardando, setGuardando] = useState(false);
  const [borrar, setBorrar] = useState(false);
  const [editando, setEditando] = useState(null);       // el bloque que estás editando (índice) o "nuevo"
  const [leyendo, setLeyendo] = useState(false);
  const [aprendio, setAprendio] = useState(null);
  const [hojaToda, setHojaToda] = useState(false);
  const tono = useRef(null);
  useEffect(() => { if (!nueva && ps && !p && ps[id]) setP(preparar(ps[id])); }, [ps]);
  const poner = (k, v) => { setP((x) => ({ ...x, [k]: v })); setCambio(true); };
  const original = !nueva && ps && ps[id];

  const guardar = async () => {
    if (!p.nombre.trim()) { aviso("Ponle nombre"); return; }
    setGuardando(true);
    try {
      const bloques = p.bloques.map(({ _k, ...b }) => b);
      const r = await api("/api/plantilla", { ...p, bloques, clave: nueva ? "" : id, ...(yoCambio ? { caratula_datos: yo } : {}),
        secciones: bloques.filter((b) => b.tipo === "seccion" && b.on).map((b) => ({ titulo: b.titulo, que: b.que })),
        estudio: bloques.some((b) => b.tipo === "estudio" && b.on) });
      setPs(r.plantillas); if (r.caratula_datos) setYo(r.caratula_datos); setCambio(false); setYoCambio(false); aviso(nueva ? "Plantilla guardada" : "Cambios guardados");
      if (nueva) atras();
    } catch (e) { aviso(e.message); }
    setGuardando(false);
  };
  const quitar = async () => {
    setBorrar(false);
    try { await api("/api/plantilla", { clave: id, borrar: true }); aviso(original && original.editada ? "Regresó a como venía" : "Plantilla borrada"); atras(); }
    catch (e) { aviso(e.message); }
  };
  // una foto de tus apuntes: se guarda en la plantilla y la IA saca cómo los tomas (títulos, orden, tono)
  const subirFoto = async (f) => {
    if (!f) return;
    if ((p.fotos || []).length >= 4) { aviso("Caben 4 fotos, quita una"); return; }
    setLeyendo(true);
    try {
      const img = await achicarFoto(f);
      const r = await api("/api/plantilla_foto", { imagen: img });
      const cambios = [], x = p;
      const n = { ...x, fotos: [...(x.fotos || []), r.id].slice(0, 4) };
      n.aprendido = [x.aprendido, r.aprendido].filter(Boolean).join(" ").slice(0, 1400);
      if (r.titulos && r.titulos !== x.titulos) { n.titulos = r.titulos; cambios.push("los títulos a " + TITULOS.find((t) => t[0] === r.titulos)[1].toLowerCase()); }
      if (r.tono && r.tono !== x.tono) { n.tono = r.tono; cambios.push("el tono a " + TONOS.find((t) => t[0] === r.tono)[1].toLowerCase()); }
      if (r.estilo && r.estilo !== x.estilo) { n.estilo = r.estilo; cambios.push("el estilo a " + ESTILOS.find((t) => t[0] === r.estilo)[1].toLowerCase()); }
      const ya = new Set(x.bloques.filter((b) => b.tipo === "seccion").map((b) => b.titulo.toLowerCase()));
      const nuevas = (r.secciones || []).filter((s2) => !ya.has(s2.titulo.toLowerCase()));
      if (nuevas.length) {
        const i = x.bloques.findIndex((b) => b.tipo === "resumen") + 1;
        n.bloques = [...x.bloques.slice(0, i), ...nuevas.map((s2) => conLlave({ tipo: "seccion", on: true, ...s2 })), ...x.bloques.slice(i)];
        cambios.push(nuevas.length === 1 ? `se agregó la sección «${nuevas[0].titulo}»` : `se agregaron ${nuevas.length} secciones (${nuevas.map((z) => z.titulo).join(", ")})`);
      }
      setP(n);
      setCambio(true);
      setAprendio({ texto: r.aprendido, cambios });
    } catch (e) { aviso("No se pudo leer la foto: " + e.message); }
    setLeyendo(false);
  };
  const ponerBloque = (i, b) => poner("bloques", p.bloques.map((x, j) => (j === i ? b : x)));
  const agregar = (b) => {
    const nb = conLlave(b), i = p.bloques.findIndex((x) => x.tipo === "transcripcion");
    const lista = [...p.bloques]; lista.splice(i < 0 ? lista.length : i, 0, nb);
    poner("bloques", lista); setEditando(b.tipo === "seccion" && !b.titulo ? lista.indexOf(nb) : null);
  };
  const muestra = (TONOS.find((t) => t[0] === (p && p.tono)) || TONOS[0])[2];
  const vista = p ? p.bloques.filter((b) => b.on).map((b) => b.tipo === "resumen" ? { titulo: "Resumen", texto: muestra, tipo: b.tipo }
    : { titulo: nombreBloque(b), que: subBloque(b), tipo: b.tipo }) : [];
  const enEdicion = typeof editando === "number" && p ? p.bloques[editando] : null;
  const faltan = p ? Object.keys(TIPOS).filter((t) => !p.bloques.some((b) => b.tipo === t)) : [];

  return (
    <Pantalla titulo={(p && p.nombre) || "Plantilla"} sinTituloGrande
      izq={<button className="atras" onClick={atras}><Ico.chevI /><span>Plantillas</span></button>}
      der={<button className="icono-btn" disabled={!cambio || guardando} onClick={guardar} style={{ fontWeight: 600, opacity: cambio ? 1 : 0.35 }}>{guardando ? "Un momento" : "Guardar"}</button>}>
      {!p ? <div style={{ padding: 20 }}><Esqueleto filas={6} /></div> : (
        <div className="editor">
          {nueva && borrador && borrador.enfoque && <div className="aviso-ia">La armó la IA. Revísala y dale Guardar.</div>}
          <input className="campo nombre-pl" value={p.nombre} onChange={(e) => poner("nombre", e.target.value)} placeholder="Ponle nombre: Clase de redes" />

          <div className={"vista-pl" + (hojaToda ? " toda" : "")}><HojaApuntes titulo={p.nombre || "Tus apuntes"} fecha={new Date().toLocaleDateString("es-MX", { day: "numeric", month: "short" })}
            bloques={vista} estilo={p.estilo} color={p.color} titulos={p.titulos}
            tocar={(i) => { const b = p.bloques.filter((x) => x.on)[i]; if (b && b.tipo === "resumen") tono.current && tono.current.scrollIntoView({ behavior: "smooth", block: "center" }); else setEditando(p.bloques.indexOf(b)); }} /></div>
          <div className="vista-pie"><span>Toca un bloque de la hoja para cambiarlo</span>
            <button className="mini" onClick={() => setHojaToda((v) => !v)}>{hojaToda ? "Ver menos" : "Ver toda la hoja"}</button></div>

          <div className="etiq-fila"><label className="etiq">Bloques, en el orden en que salen</label></div>
          <Reorder.Group axis="y" values={p.bloques} onReorder={(v) => poner("bloques", v)} className="lista bloques" as="div">
            {p.bloques.map((b, i) => <FilaBloque key={b._k} b={b} cambiar={(nb) => ponerBloque(i, nb)} abrir={() => setEditando(i)} />)}
          </Reorder.Group>
          <button className="btn borde" style={{ marginTop: 10 }} onClick={() => setEditando("nuevo")}>Agregar un bloque</button>

          <label className="etiq" ref={tono}>Cómo escribe</label>
          <div className="chips envolver">{TONOS.map(([k, t]) => <button key={k} className="chip" aria-pressed={p.tono === k} onClick={() => poner("tono", k)}>{t}</button>)}</div>
          <div className="muestra-tono">«{muestra}»</div>
          <div className="seg-ajuste ancho" style={{ marginTop: 10 }}>{LARGOS.map(([k, t]) => <button key={k} aria-pressed={p.largo === k} onClick={() => poner("largo", k)}>{t}</button>)}</div>

          <label className="etiq">Cómo se ve el Word y el PDF</label>
          <div className="estilos">{ESTILOS.map(([k, t]) => (
            <button key={k} className={"estilo-mini hj-" + k} aria-pressed={p.estilo === k} onClick={() => { poner("estilo", k); if (p.caratula) poner("caratula", { ...p.caratula, estilo: { cuaderno: "cuaderno", limpio: "moderna", colores: "moderna", profesional: "clasica" }[k] }); }}
              style={{ "--hj-acento": COLORES[p.color][0], "--hj-suave": COLORES[p.color][1] }}>
              <span className="em-hoja"><i /><b /><i /><i /><b /><i /></span><span className="em-t">{t}</span></button>))}</div>
          <div className="colores-pl">{Object.entries(COLORES).map(([k, [c]]) => (
            <button key={k} aria-pressed={p.color === k} aria-label={"Color " + k} style={{ background: c }} onClick={() => poner("color", k)} />))}</div>
          <label className="etiq">Tus títulos</label>
          <div className="chips envolver">{TITULOS.map(([k, t]) => <button key={k} className={"chip tit-" + k} aria-pressed={p.titulos === k} onClick={() => poner("titulos", k)}>{t}</button>)}</div>

          <label className="etiq">Carátula</label>
          <div className="fila fila-suelta"><span className="cuerpo"><div className="t">Ponerle carátula</div><div className="s multi">Una hoja al principio con la escuela, la materia, el tema y tus datos</div></span>
            <Interruptor on={p.caratula.on} etiqueta="Ponerle carátula" cambiar={(v) => poner("caratula", { ...p.caratula, on: v })} /></div>
          {p.caratula.on && <>
            <div className="estilos tres">{CARATULAS.map(([k, t]) => {
              const [ac, su] = COLORES[p.caratula.color || p.color] || COLORES.azul;
              return (
                <button key={k} className={"car-mini car-" + k} aria-pressed={p.caratula.estilo === k} onClick={() => poner("caratula", { ...p.caratula, estilo: k })}
                  style={{ "--hj-acento": ac, "--hj-suave": su }}>
                  <span className="cm-hoja"><b className="cm-esc" /><i className="cm-mat" /><b className="cm-tit" /><i className="cm-yo" /><i className="cm-yo" /><i className="cm-yo" /></span>
                  <span className="em-t">{t}</span></button>
              );
            })}</div>
            <div className="colores-pl">{Object.entries(COLORES).map(([k, [c]]) => (
              <button key={k} aria-pressed={(p.caratula.color || p.color) === k} aria-label={"Color de la carátula " + k} style={{ background: c }}
                onClick={() => poner("caratula", { ...p.caratula, color: k })} />))}</div>
            <label className="etiq">Profesor de esta materia</label>
            <input className="campo" value={p.caratula.profesor} placeholder="Opcional" onChange={(e) => poner("caratula", { ...p.caratula, profesor: e.target.value })} />
            <Plegable titulo={yo && yo.nombre ? `Tus datos: ${yo.nombre}` : "Tus datos (escuela, nombre, matrícula)"} abierto={!(yo && yo.nombre)}>
              {DATOS_YO.map(([k, t, ph]) => (
                <div key={k} style={{ marginBottom: 10 }}>
                  <label className="etiq" style={{ margin: "4px 0 6px" }}>{t}</label>
                  <input className="campo" value={(yo && yo[k]) || ""} placeholder={ph}
                    onChange={(e) => { setYo({ ...(yo || {}), [k]: e.target.value }); setYoCambio(true); setCambio(true); }} />
                </div>))}
              <div className="pie" style={{ padding: 0 }}>Se ponen en las carátulas de todas tus plantillas. Viven en Ónix, no en el documento hasta que lo mandas.</div>
            </Plegable>
          </>}

          <label className="etiq">Aprende de tus apuntes</label>
          <div className="fotos-pl">
            {(p.fotos || []).map((f) => (
              <div key={f} className="foto-pl"><img src={"/api/plantilla_foto/" + f} alt="Tus apuntes" />
                <button aria-label="Quitar foto" onClick={() => poner("fotos", p.fotos.filter((x) => x !== f))}>×</button></div>))}
            {(p.fotos || []).length < 4 && <label className={"foto-pl mas" + (leyendo ? " leyendo" : "")}>
              <input type="file" accept="image/*" disabled={leyendo} onChange={(e) => { subirFoto(e.target.files[0]); e.target.value = ""; }} />
              {leyendo ? <><Cara tam={26} corona={false} modo="piensa" /><span>Leyendo…</span></> : <><span className="mas-i">+</span><span>Foto</span></>}
            </label>}
          </div>
          <div className="pie" style={{ padding: "6px 0 0" }}>Sube fotos de apuntes que te gusten (tuyos o de alguien). Ónix ve cómo son los títulos, cómo se ordena y el tono, y escribe así.</div>
          {(p.aprendido || "").trim() && <>
            <label className="etiq">Lo que aprendió de tus fotos</label>
            <Area min={3} value={p.aprendido} onChange={(e) => poner("aprendido", e.target.value)} />
          </>}

          <label className="etiq">Para qué es</label>
          <input className="campo" value={p.descripcion} onChange={(e) => poner("descripcion", e.target.value)} placeholder="Una frase. La IA la usa para escogerla sola" />
          <Plegable titulo="Instrucciones extra (opcional)" abierto={!!(p.enfoque || "").trim() && nueva}>
            <Area min={4} value={p.enfoque} onChange={(e) => poner("enfoque", e.target.value)}
              placeholder="Lo que quieras que haga siempre: qué copiar exacto, qué priorizar, qué ignorar" />
          </Plegable>

          <label className="etiq">Se usa sola en estas materias</label>
          <ListaChips valores={p.materias} poner={(v) => poner("materias", v)} placeholder="Como sale en tu calendario" />
          <label className="etiq">O si dices al empezar</label>
          <ListaChips valores={p.palabras} poner={(v) => poner("palabras", v)} placeholder="clase de redes" />
          <div className="pie" style={{ padding: "8px 0 0" }}>Por ejemplo «Ónix, graba la clase de redes», o si el profe lo dice en el primer minuto.</div>

          {!nueva && original && (original.propia || original.editada) && (
            <button className="btn borde" style={{ marginTop: 28 }} onClick={() => setBorrar(true)}>{original.editada ? "Regresarla a como venía" : "Borrar plantilla"}</button>
          )}
          {nueva && <button className="btn" style={{ marginTop: 28 }} disabled={guardando} onClick={guardar}>Guardar plantilla</button>}
        </div>
      )}

      {/* editar un bloque */}
      <Hoja abierta={!!enEdicion} cerrar={() => setEditando(null)} titulo={enEdicion ? (enEdicion.tipo === "seccion" ? "Tu sección" : TIPOS[enEdicion.tipo][0]) : ""}>
        {enEdicion && enEdicion.tipo === "seccion" && <div className="pad">
          <input className="campo" autoFocus={!enEdicion.titulo} value={enEdicion.titulo} placeholder="Título, p. ej. Fórmulas"
            onChange={(e) => ponerBloque(editando, { ...enEdicion, titulo: e.target.value })} />
          <div style={{ height: 10 }} />
          <Area value={enEdicion.que} placeholder="Qué va aquí, p. ej. cada fórmula completa y qué es cada variable"
            onChange={(e) => ponerBloque(editando, { ...enEdicion, que: e.target.value })} />
          <button className="btn" style={{ marginTop: 14 }} onClick={() => { if (!enEdicion.titulo.trim()) poner("bloques", p.bloques.filter((_, j) => j !== editando)); setEditando(null); }}>Listo</button>
          <button className="btn borde peligro-t" style={{ marginTop: 10 }} onClick={() => { poner("bloques", p.bloques.filter((_, j) => j !== editando)); setEditando(null); }}>Quitar esta sección</button>
        </div>}
        {enEdicion && enEdicion.tipo !== "seccion" && <div className="pad">
          <div className="nota" style={{ margin: "0 0 14px" }}>{TIPOS[enEdicion.tipo][1]}.</div>
          {enEdicion.tipo !== "resumen" && <div className="fila fila-suelta"><span className="cuerpo"><div className="t">Incluirlo</div></span>
            <Interruptor on={enEdicion.on} etiqueta="Incluirlo" cambiar={(v) => ponerBloque(editando, { ...enEdicion, on: v })} /></div>}
          {(enEdicion.tipo === "mapa" || enEdicion.tipo === "estudio") && <div className="pie" style={{ padding: "8px 0 0" }}>Si lo apagas, Ónix ni lo pide y gasta menos.</div>}
          <button className="btn" style={{ marginTop: 14 }} onClick={() => setEditando(null)}>Listo</button>
        </div>}
      </Hoja>

      {/* agregar un bloque */}
      <Hoja abierta={editando === "nuevo"} cerrar={() => setEditando(null)} titulo="Agregar un bloque">
        <div className="cab-hoja">Una sección tuya</div>
        <div className="lista">
          {SUGERIDAS.filter(([t]) => !(p && p.bloques.some((b) => b.tipo === "seccion" && b.titulo.toLowerCase() === t.toLowerCase()))).map(([t, q]) => (
            <Fila key={t} multi t={t} s={q} chev={false} onClick={() => agregar({ tipo: "seccion", on: true, titulo: t, que: q })} />))}
          <Fila t="Otra, le pongo nombre yo" chev={false} onClick={() => agregar({ tipo: "seccion", on: true, titulo: "", que: "" })} />
        </div>
        {faltan.length > 0 && <><div className="cab-hoja">De las que trae Ónix</div>
          <div className="lista">{faltan.map((t) => <Fila key={t} multi t={TIPOS[t][0]} s={TIPOS[t][1]} chev={false} onClick={() => agregar({ tipo: t, on: true })} />)}</div></>}
        <div className="pad" style={{ marginTop: 14 }}><button className="btn borde" onClick={() => setEditando(null)}>Cancelar</button></div>
      </Hoja>

      {/* lo que sacó de la foto */}
      <Hoja abierta={!!aprendio} cerrar={() => setAprendio(null)} titulo="Lo que se vio en tu foto">
        {aprendio && <div className="pad">
          <div className="nota" style={{ margin: "0 0 12px" }}>{aprendio.texto}</div>
          {aprendio.cambios.length > 0 && <div className="pie" style={{ padding: "0 0 12px" }}>Cambios: {aprendio.cambios.join(", ")}. Si no te gusta, cámbialo abajo antes de guardar.</div>}
          <button className="btn" onClick={() => setAprendio(null)}>Va</button>
        </div>}
      </Hoja>

      <Hoja abierta={borrar} cerrar={() => setBorrar(false)} titulo={original && original.editada ? "¿Regresarla a como venía?" : "¿Borrar esta plantilla?"}>
        <div className="pad">
          <div className="pie" style={{ padding: "0 0 14px" }}>Las grabaciones que ya se hicieron con ella no cambian.</div>
          <button className="btn" onClick={quitar}>{original && original.editada ? "Regresarla" : "Borrar"}</button>
          <button className="btn borde" style={{ marginTop: 10 }} onClick={() => setBorrar(false)}>Cancelar</button>
        </div>
      </Hoja>
    </Pantalla>
  );
}

// ---------------------------------------------------------------- escoger otra en una grabación
export function ElegirPlantilla({ abierta, cerrar, actual, versiones, elegir, usarVersion, abrirPlantillas }) {
  const { ps } = usePlantillas();
  const grupos = useMemo(() => agrupar(ps), [ps]);
  return (
    <Hoja abierta={abierta} cerrar={cerrar} titulo="Cambiar plantilla">
      {(versiones || []).length > 0 && <>
        <div className="cab-hoja">Versiones que ya tienes (sin gastar)</div>
        <div className="lista">{versiones.map((v) => (
          <Fila key={v.i} chev={false} t={v.nombre} s={"Hecha " + new Date(v.cuando * 1000).toLocaleDateString("es-MX", { day: "numeric", month: "short" })} onClick={() => usarVersion(v.i)} />
        ))}</div>
      </>}
      <div className="cab-hoja">Hacer las notas de nuevo con</div>
      <div className="pie" style={{ padding: "0 20px 8px" }}>Vuelve a hacer todo (resumen, secciones, mapa y repaso) con Claude. Tarda como un minuto y puedes salirte de la app.</div>
      {!ps ? <Esqueleto filas={4} /> : grupos.map(([g, ls]) => (
        <div key={g}>
          <div className="cab-hoja chica">{g}</div>
          <div className="lista">{ls.map((p) => (
            <Fila key={p.clave} chev={false} multi t={p.nombre} s={p.descripcion} valor={p.clave === actual ? <Ico.check /> : null}
              onClick={() => elegir(p.clave)} />
          ))}</div>
        </div>
      ))}
      <div className="pad" style={{ marginTop: 14 }}>
        <button className="btn borde" onClick={() => { cerrar(); abrirPlantillas(); }}>Ver y editar plantillas</button>
      </div>
    </Hoja>
  );
}

// ---------------------------------------------------------------- la hoja de apuntes (vista previa)
// Como se va a ver el documento: cuaderno (renglones y margen), limpio, profesional o con colores; los títulos como
// los escogiste. Tocar un bloque lo abre para cambiarlo.
const tituloComo = (t, n, modo) => (modo === "numerados" && t !== "Transcripción" ? `${n}. ${t}` : modo === "mayusculas" ? t.toUpperCase() : t);
export function HojaApuntes({ titulo, fecha, bloques, chica, estilo = "cuaderno", color = "azul", titulos = "normal", tocar }) {
  const [acento, suave] = COLORES[color] || COLORES.morado;
  let n = 0;
  return (
    <div className={"cuaderno hj-" + estilo + (chica ? " chica" : "") + (titulos === "subrayados" ? " hj-sub" : "")} aria-label="Vista previa de los apuntes"
      style={{ "--hj-acento": acento, "--hj-suave": suave }}>
      <div className="cu-cab"><span className="cu-t">{titulo || "Tus apuntes"}</span>{fecha && <span className="cu-f">{fecha}</span>}</div>
      {bloques.map((b, i) => {
        if (b.tipo !== "transcripcion") n++;
        const Caja = tocar ? "button" : "div";
        return (
          <Caja className={"cu-b" + (tocar ? " tocable" : "")} key={i} onClick={tocar ? () => tocar(i) : undefined}>
            <div className="cu-h">{tituloComo(b.titulo, n, titulos)}</div>
            {b.texto ? <div className="cu-x">{b.texto}</div>
              : <><div className="cu-q">{b.que || ""}</div><div className="cu-l" style={{ width: `${88 - (i % 3) * 14}%` }} /><div className="cu-l" style={{ width: `${62 + (i % 2) * 18}%` }} /></>}
          </Caja>
        );
      })}
    </div>
  );
}
export function bloquesDePlantilla(p) {
  return bloquesIniciales(p).filter((b) => b.on).map((b) => ({ titulo: nombreBloque(b), que: subBloque(b), tipo: b.tipo }));
}

// Proyectos: le pasas una carpeta de Google Drive (o subes los archivos desde el cel, del tamaño que sean) y le dices
// qué hacer: editar un video, revisar tomas, sacar fotos, llenar un documento. Lo baja tu PC (o tu Mac), lo trabaja
// Ónix con ffmpeg y faster-whisper y te deja el resultado con su link.
// Tomado de otras apps: un solo campo para pegar el link o subir (Opus Clip, Riverside), el avance por etapas con
// nombre (Opus Clip), pedir lo que quieres con texto y botones rápidos (Descript), las tomas con su minuto (Frame.io)
// y «Pedir cambios» sobre el resultado (Frame.io, Descript).
import { useEffect, useRef, useState } from "react";
import { api } from "./base.js";
import { linkDeDrive } from "./enlaces_seguros.js";
import { Pantalla, Ico, Fila, Hoja, Interruptor, useAviso } from "./ui.jsx";
import { useAjustes } from "./ajustes.jsx";
import "./proyectos.css";

const PEDAZO = 8 * 1048576;
const ETAPAS = [["archivos", "Archivos"], ["preparar", "Preparar"], ["trabajar", "Trabajar"], ["listo", "Listo"]];
const PASO = { listando: 0, descargando: 0, subiendo: 0, preparando: 1, listo_archivos: 2, trabajando: 2, listo: 4, error: -1 };
const RAPIDOS = [   // lo que más se pide, para no escribirlo (se agrega al texto y lo puedes cambiar)
  ["Une los videos", "Une todos los videos en uno solo, en orden."],
  ["Quita silencios", "Quita los tiempos muertos sin cortar frases."],
  ["Revisa tomas", "Transcribe cada video y dime qué tomas están bien y cuáles mal (minuto y qué está mal)."],
  ["Subtítulos", "Ponle subtítulos."],
  ["Portada y cierre", "Ponle una portada de 4 s y un cierre de 2 s."],
  ["Sube a Drive con link", "Al final compártelo como «cualquiera con el enlace puede ver» y dame el link."],
];
export const mb = (b) => (b >= 1073741824 ? `${(b / 1073741824).toFixed(1)} GB` : `${Math.max(0.1, b / 1048576).toFixed(b < 10485760 ? 1 : 0)} MB`);
const hace = (t) => {
  const s = Date.now() / 1000 - t;
  return s < 60 ? "ahora" : s < 3600 ? `hace ${Math.round(s / 60)} min` : s < 86400 ? `hace ${Math.round(s / 3600)} h` : new Date(t * 1000).toLocaleDateString("es-MX", { day: "numeric", month: "short" });
};

// ------------------------------------------------------------ las subidas siguen aunque cambies de pantalla
const subidas = {};                   // id -> {hecho, total, archivo, error, yendo}
const oyentes = new Set();
const avisar = () => oyentes.forEach((f) => f({ ...subidas }));
function useSubidas() {
  const [s, setS] = useState({ ...subidas });
  useEffect(() => { oyentes.add(setS); return () => oyentes.delete(setS); }, []);
  return s;
}
// el nombre con que el servidor guarda cada archivo (dos IMG_0001.MOV: el segundo es «IMG_0001 (2).MOV»)
function asignarNombres(files, delServidor) {
  const libres = [...delServidor];
  return files.map((f) => {
    const base = f.name.replace(/\.[^.]*$/, ""), ext = f.name.slice(base.length);
    const i = libres.findIndex((n) => n === f.name || new RegExp(`^${base.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")} \\(\\d+\\)${ext.replace(".", "\\.")}$`).test(n));
    return i >= 0 ? libres.splice(i, 1)[0] : null;
  });
}
async function subirTodo(p, archivos, faltan, nombres) {
  const total = archivos.reduce((n, f) => n + f.size, 0);
  const estado = subidas[p.id] = { hecho: 0, total, archivo: "", error: "", yendo: true };
  avisar();
  try {
    for (const [k, f] of archivos.entries()) {
      const nombre = (nombres && nombres[k]) || f.name;
      const n = Math.max(1, Math.ceil(f.size / PEDAZO));
      const quedan = faltan && faltan[nombre] ? new Set(faltan[nombre]) : null;
      estado.archivo = nombre;
      for (let i = 0; i < n; i++) {
        const tam = Math.min(PEDAZO, f.size - i * PEDAZO);
        if (quedan && !quedan.has(i)) { estado.hecho += tam; avisar(); continue; }   // ya había llegado
        const q = new URLSearchParams({ id: p.id, nombre, i: String(i), compu: p.compu || "" });
        let ok = false;
        for (let intento = 0; intento < 5 && !ok; intento++) {
          try {
            const r = await api("/app/proyectos/pedazo?" + q, f.slice(i * PEDAZO, i * PEDAZO + tam), "application/octet-stream");
            if (r && r.ok === false) throw new Error(r.error || "No llegó");
            ok = true;
          } catch (e) {
            if (intento === 4) throw e;
            await new Promise((res) => setTimeout(res, 1500 * (intento + 1)));
          }
        }
        estado.hecho += tam; avisar();
      }
    }
    estado.archivo = ""; avisar();
    const r = await api("/app/proyectos", { accion: "subidos", id: p.id, compu: p.compu });
    if (r && r.ok === false) throw new Error(r.error || "No se pudo cerrar la subida");
  } catch (e) {
    estado.error = (e && e.message) || "Se cortó";
  }
  estado.yendo = false; avisar();
}

const pedir = (cuerpo) => api("/app/proyectos", cuerpo);

// ------------------------------------------------------------ Inicio: la tarjeta
export function TarjetaProyectos({ abrir, tick }) {
  const [d, setD] = useState(null);
  const sub = useSubidas();
  useEffect(() => {
    let vivo = true;
    const ir = () => pedir({ accion: "lista" }).then((x) => vivo && setD(x)).catch(() => vivo && setD((v) => v || { proyectos: [] }));
    ir();
    // mientras algo se baja o se trabaja, se revisa seguido; si no, cada 30 s. Y al momento cuando le picas a algo en
    // un proyecto (Reintentar, Pedir cambios) o regresas a la app: antes se quedaba enseñando el error de antes
    const activo = d && (d.proyectos || []).some((p) => !["listo", "error"].includes(p.estado));
    const id = setInterval(() => document.visibilityState === "visible" && ir(), activo ? 6000 : 30000);
    const ya = () => setTimeout(ir, 600);
    const alVolver = () => document.visibilityState === "visible" && ir();
    window.addEventListener("onix-proyectos", ya);
    document.addEventListener("visibilitychange", alVolver);
    return () => { vivo = false; clearInterval(id); window.removeEventListener("onix-proyectos", ya); document.removeEventListener("visibilitychange", alVolver); };
  }, [tick, d && (d.proyectos || []).map((p) => p.estado).join()]);
  const lista = (d && d.proyectos) || [];
  const recientes = lista.filter((p) => !["listo", "error"].includes(p.estado) || Date.now() / 1000 - p.t < 3 * 86400).slice(0, 3);
  return (
    <div className="grupo">
      <div className="cab"><span>Proyectos</span>{lista.length > 0 && <button className="cab-ver" onClick={() => abrir({ que: "proyectos" })}>Ver todos</button>}</div>
      <div className="lista">
        {recientes.map((p) => <FilaProyecto key={p.id} p={p} sub={sub[p.id]} onClick={() => abrir({ que: "proyecto", id: p.id, compu: p.compu, titulo: p.nombre })} />)}
        <Fila icono={<Ico.clip />} t="Nuevo proyecto" s={recientes.length ? null : "Pega una carpeta de Drive o sube tus videos y dile qué hacer"}
          onClick={() => abrir({ que: "proyectos", nuevo: true })} />
      </div>
    </div>
  );
}

function estadoTexto(p, s) {
  if (s && s.yendo) return `Subiendo ${mb(s.hecho)} de ${mb(s.total)}`;
  if (s && s.error) return `Se cortó la subida: ${s.error}`;
  if (p.estado === "descargando") return `Bajando ${Math.min(p.hechos + 1, p.total)} de ${p.total} · ${p.pct}%`;
  if (p.estado === "subiendo") return p.hechos === p.total && p.total ? "Ya llegó todo" : "Faltan archivos por subir";
  if (p.estado === "listando") return "Viendo qué hay en la carpeta";
  if (p.estado === "error") return p.error || "Algo falló";
  if (p.estado === "listo") return (p.resultado && linkDeDrive(p.resultado.link)) ? "Listo · con link de Drive" : "Listo";
  return p.etapa || "";
}

function FilaProyecto({ p, sub, onClick }) {
  const pct = sub && sub.yendo ? Math.round(100 * sub.hecho / Math.max(1, sub.total)) : p.estado === "descargando" ? p.pct : null;
  return (
    <button className={"fila proy-fila" + (p.estado === "error" ? " mal" : "")} onClick={onClick}>
      <span className="proy-mini">{p.vistas && p.vistas[0] ? <img src={p.vistas[0].img} alt="" /> : <Ico.grab />}
        {p.estado === "trabajando" && <span className="proy-latido" aria-hidden="true" />}</span>
      <span className="cuerpo">
        <div className="t">{p.nombre}</div>
        <div className="s">{estadoTexto(p, sub)}</div>
        {pct != null && <div className="proy-barra"><i style={{ width: `${pct}%` }} /></div>}
      </span>
      <span className="chev"><Ico.chevD /></span>
    </button>
  );
}

// ------------------------------------------------------------ la lista y «Nuevo»
export function Proyectos({ atras, abrir, nuevo }) {
  const [d, setD] = useState(null);
  const [hoja, setHoja] = useState(!!nuevo);
  const sub = useSubidas();
  const cargar = () => pedir({ accion: "lista" }).then(setD).catch((e) => setD({ proyectos: [], error: e.message }));
  useEffect(() => { cargar(); const id = setInterval(() => document.visibilityState === "visible" && cargar(), 8000); return () => clearInterval(id); }, []);
  const lista = (d && d.proyectos) || [];
  const herr = (d && d.herramientas) || {};
  const { a: aj } = useAjustes();
  return (
    <Pantalla titulo="Proyectos" recargar={cargar} sub="Carpetas de Drive o archivos tuyos, y lo que quieres que haga con ellos"
      izq={<button className="atras" onClick={atras}><Ico.chevI /><span>Inicio</span></button>}
      der={d && d.sin_compu && !lista.length ? null : <button className="der-boton" onClick={() => setHoja(true)}>Nuevo</button>}>
      {d && d.sin_compu && (lista.length || !(aj && aj.cliente)
        ? <div className="proy-nota">Prende tu PC o tu Mac: ahí se bajan y se editan los archivos.</div>
        : <div className="proy-vacio">
            <p>Los proyectos (editar videos, revisar tomas, armar un video con tus archivos) se hacen en una compu con {(aj && aj.asistente) || "Ónix"} instalado, porque los videos son pesados para la nube.</p>
            <p>Si algún día lo instalas en tu compu, aquí te salen. Mientras, todo lo demás funciona desde tu iPhone.</p>
          </div>)}
      <Herramientas herr={herr} recargar={cargar} arriba />
      <div className="grupo">
        {lista.length ? <div className="lista">
          {lista.map((p) => <FilaProyecto key={p.id + p.compu} p={p} sub={sub[p.id]} onClick={() => abrir({ que: "proyecto", id: p.id, compu: p.compu, titulo: p.nombre })} />)}
        </div> : d && !d.sin_compu && <Vacio nuevo={() => setHoja(true)} />}
      </div>
      {lista.length > 0 && <Herramientas herr={herr} recargar={cargar} />}
      <NuevoProyecto abierta={hoja} cerrar={() => setHoja(false)} listo={(p) => { setHoja(false); cargar(); abrir({ que: "proyecto", id: p.id, compu: p.compu, titulo: p.nombre }); }} />
    </Pantalla>
  );
}

// Las herramientas de video de la compu. Antes era un recuadro amarillo que decía «corre INSTALAR_VIDEO.bat una vez»:
// ahora un botón que lo instala solo en tu compu. arriba: lo que hace falta para editar (o se está instalando);
// abajo: la edición avanzada, que es opcional.
function Herramientas({ herr, recargar, compu, arriba }) {
  const aviso = useAviso();
  const [yendo, setYendo] = useState(false);
  if (!herr) return null;
  const instalar = async () => {
    setYendo(true);
    try {
      await pedir({ accion: "instalar_herramientas", compu: compu || herr.compu || "" });
      aviso("Se está instalando en tu compu");
      recargar && recargar();
    } catch (e) { aviso(e.message || "No se pudo empezar, intenta otra vez"); }
    finally { setYendo(false); }
  };
  const faltan = (herr.faltan || []).length > 0;
  if (arriba) {
    if (herr.instalando) return (
      <div className="proy-herr"><div className="txt"><b>Instalando herramientas de video</b>
        <span>Tarda unos minutos. Puedes seguir usando la app mientras.</span></div></div>);
    if (herr.instalacion === "fallo") return (
      <div className="proy-herr"><div className="txt"><b>No se pudieron instalar las herramientas</b>
        <span>Revisa el internet de tu compu y vuelve a intentarlo.</span></div>
        <button className="btn" disabled={yendo} onClick={instalar}>Reintentar</button></div>);
    if (faltan) return (
      <div className="proy-herr"><div className="txt"><b>Faltan herramientas para editar videos</b>
        <span>Se instalan solas en tu compu, sin hacer nada más.</span></div>
        <button className="btn" disabled={yendo} onClick={instalar}>Instalar</button></div>);
    return null;
  }
  if (herr.instalando || faltan || herr.avanzada !== false || herr.instalacion === "fallo") return null;
  return (
    <div className="proy-herr sutil"><div className="txt"><b>Edición avanzada</b>
      <span>Letras para subtítulos, voz más limpia y encuadre de caras.</span></div>
      <button className="btn" disabled={yendo} onClick={instalar}>Instalar</button></div>);
}

function Vacio({ nuevo }) {
  return (
    <div className="proy-vacio">
      <p>Pega el link de una carpeta de Drive (o sube tus videos) y escríbele qué quieres: «une los videos y quita los silencios», «revisa qué tomas están mal», o pega tus instrucciones completas.</p>
      <button className="btn" onClick={nuevo}>Nuevo proyecto</button>
    </div>
  );
}

function NuevoProyecto({ abierta, cerrar, listo }) {
  const aviso = useAviso();
  const [link, setLink] = useState("");
  const [archivos, setArchivos] = useState([]);
  const [fotos, setFotos] = useState([]);
  const [texto, setTexto] = useState("");
  const [nombre, setNombre] = useState("");
  const [empezar, setEmpezar] = useState(true);
  const [yendo, setYendo] = useState(false);
  const elegir = useRef(), elegirFotos = useRef();
  useEffect(() => { if (!abierta) { setLink(""); setArchivos([]); setFotos([]); setTexto(""); setNombre(""); setYendo(false); } }, [abierta]);
  const esDrive = /drive\.google\.com|docs\.google\.com/.test(link);
  const total = archivos.reduce((n, f) => n + f.size, 0);
  const pegar = async () => {
    try { const t = await navigator.clipboard.readText(); if (t) setLink(t.trim()); } catch (e) { aviso("Mantén presionado el campo y pega"); }
  };
  const rapido = (t) => setTexto((x) => (x.includes(t) ? x : (x ? x.trimEnd() + "\n" : "") + t));
  const leerFoto = (f) => new Promise((res) => { const r = new FileReader(); r.onload = () => res({ nombre: f.name, datos: r.result }); r.readAsDataURL(f); });
  const crear = async () => {
    if (!link && !archivos.length) { aviso("Pega un link de Drive o escoge archivos"); return; }
    if (link && !esDrive) { aviso("Ese link no es de Google Drive"); return; }
    setYendo(true);
    try {
      const fs = await Promise.all(fotos.slice(0, 8).map(leerFoto));
      const r = await pedir({ accion: "crear", link: link.trim(), nombre: nombre.trim(), instrucciones: texto, empezar, fotos: fs,
        archivos: link ? undefined : archivos.map((f) => ({ nombre: f.name, tam: f.size })) });
      if (!r || r.ok === false) throw new Error((r && r.error) || "No se pudo");
      const p = r.proyecto;
      if (!link) subirTodo(p, archivos, null, r.nombres);          // sigue sola aunque cierres esto
      aviso(link ? "Bajando el link" : "Subiendo tus archivos");
      window.dispatchEvent(new Event("onix-proyectos"));
      listo(p);
    } catch (e) { aviso(e.message); setYendo(false); }
  };
  return (
    <Hoja abierta={abierta} cerrar={cerrar} titulo="Nuevo proyecto">
      <div className="proy-hoja">
        <label className="proy-et" htmlFor="proy-link">Carpeta o archivo de Google Drive</label>
        <div className="proy-link">
          <input id="proy-link" className="campo" inputMode="url" autoCapitalize="off" autoCorrect="off" placeholder="https://drive.google.com/"
            value={link} onChange={(e) => setLink(e.target.value)} disabled={archivos.length > 0} />
          {!link && !archivos.length && <button className="mini" onClick={pegar}>Pegar</button>}
        </div>
        <div className="proy-o"><span>o</span></div>
        <input ref={elegir} type="file" multiple hidden onChange={(e) => { setArchivos([...e.target.files]); e.target.value = ""; }} />
        <button className="btn borde" disabled={!!link} onClick={() => elegir.current.click()}>
          {archivos.length ? `${archivos.length} archivo${archivos.length > 1 ? "s" : ""} · ${mb(total)}` : "Subir archivos de este cel"}</button>
        {archivos.length > 0 && <p className="proy-tenue">Sin límite de tamaño: se suben por pedazos y, si se corta, sigue donde se quedó. {total > 2 * 1073741824 ? "Es mucho: mejor con Wi-Fi." : ""}</p>}

        <label className="proy-et" htmlFor="proy-texto">¿Qué hago con ellos?</label>
        <div className="chips envolver proy-chips">{RAPIDOS.map(([t, x]) => <button key={t} className="chip" aria-pressed={texto.includes(x)} onClick={() => rapido(x)}>{t}</button>)}</div>
        <textarea id="proy-texto" className="campo area proy-texto" rows={6} placeholder="Escríbelo como se lo dirías a alguien, o pega tus instrucciones completas"
          value={texto} onChange={(e) => setTexto(e.target.value)} />
        <input ref={elegirFotos} type="file" accept="image/*" multiple hidden onChange={(e) => { setFotos([...e.target.files].slice(0, 8)); e.target.value = ""; }} />
        <button className="proy-fotos" onClick={() => elegirFotos.current.click()}>{fotos.length ? `${fotos.length} foto${fotos.length > 1 ? "s" : ""} de referencia` : "Agregar fotos de referencia (opcional)"}</button>

        <label className="proy-et" htmlFor="proy-nombre">Nombre (opcional)</label>
        <input id="proy-nombre" className="campo" placeholder="Actividad 2, video de la boda" value={nombre} maxLength={60} onChange={(e) => setNombre(e.target.value)} />
        <div className="proy-toggle"><span>Empezar en cuanto llegue todo</span><Interruptor on={empezar} cambiar={setEmpezar} etiqueta="Empezar en cuanto llegue todo" /></div>
        <button className="btn" disabled={yendo || (!link && !archivos.length)} onClick={crear}>{yendo ? "Un segundo" : "Crear proyecto"}</button>
        <p className="proy-tenue">Se baja a tu PC (o a tu Mac si está apagada) y ahí se trabaja. Con Google conectado entra a tus carpetas; sin conectar, solo a las que son «cualquiera con el enlace».</p>
      </div>
    </Hoja>
  );
}

// ------------------------------------------------------------ un proyecto
export function ProyectoDetalle({ id, compu, titulo, atras }) {
  const aviso = useAviso();
  const [p, setP] = useState(null);
  const [error, setError] = useState("");
  const [cambios, setCambios] = useState("");
  const [hojaVideo, setHojaVideo] = useState(false);
  const [yendo, setYendo] = useState("");
  const [googleUrl, setGoogleUrl] = useState(null);
  const [ver, setVer] = useState(null);           // null = la versión de ahora; 1, 2… = una anterior
  const reanudar = useRef();
  const video = useRef();
  const caja = useRef();
  const sub = useSubidas()[id];
  const cargar = () => pedir({ accion: "detalle", id, compu }).then((r) => {
    if (!r || r.ok === false) throw new Error((r && r.error) || "No aparece");
    setP(r.proyecto); setError("");
  }).catch((e) => setError(e.message));
  useEffect(() => {
    cargar();
    const id_ = setInterval(() => document.visibilityState === "visible" && cargar(), 5000);
    return () => clearInterval(id_);
  }, [id]);
  const sinDrive = p && (p.permiso_drive === false || !!(p.resultado && p.resultado.error_drive));
  useEffect(() => {   // el link para reconectar Google se pide antes, así el toque abre al instante
    if (!sinDrive) return;
    api("/app/ajustes", { conexion_url: "google" }).then((x) => x && x.url && setGoogleUrl(x.url)).catch(() => {});
  }, [sinDrive]);
  const hacer = async (cuerpo, texto) => {
    setYendo(cuerpo.accion);
    try {
      const r = await pedir({ ...cuerpo, id, compu });
      if (r && r.ok === false) throw new Error(r.error || "No se pudo");
      aviso((r && r.texto) || texto || "Va");
      cargar();
      window.dispatchEvent(new Event("onix-proyectos"));   // Inicio se pone al día (Reintentar, Pedir cambios…)
      return true;
    } catch (e) { aviso(e.message); return false; } finally { setYendo(""); }
  };
  const seguirSubiendo = async (files) => {
    const f = await pedir({ accion: "faltan", id, compu });
    if (!f || f.ok === false) { aviso((f && f.error) || "No se pudo ver qué falta"); return; }
    const asignados = asignarNombres([...files], Object.keys(f.faltan || {}));
    const mios = [...files].filter((x, k) => asignados[k]);
    if (!mios.length) { aviso("Esos no son los archivos de este proyecto"); return; }
    subirTodo({ ...p, compu }, mios, f.faltan, asignados.filter(Boolean));
  };
  const res = (p && p.resultado) || {};
  const paso = p ? PASO[p.estado] ?? 0 : 0;
  const faltanArchivos = p && p.origen === "subida" && p.hechos < p.total && !(sub && sub.yendo);
  return (
    <Pantalla titulo={(p && p.nombre) || titulo || "Proyecto"} recargar={cargar}
      sub={p ? `${p.total} archivo${p.total === 1 ? "" : "s"}${p.bytes_total ? " · " + mb(p.bytes_total) : ""}${p.compu_nombre ? " · en " + p.compu_nombre : ""}` : ""}
      izq={<button className="atras" onClick={atras}><Ico.chevI /><span>Atrás</span></button>}>
      {error && <div className="proy-nota">{error}</div>}
      {p && <>
        <ol className="proy-etapas" aria-label="Cómo va">
          {ETAPAS.map(([k, n], i) => {
            const fallo = p.hechos < p.total ? 0 : 2;          // dónde se atoró: al bajar o al trabajar
            const clase = p.estado === "error" ? (i < fallo ? "hecho" : i === fallo ? "mal" : "")
              : i < paso ? "hecho" : i === paso ? (p.estado === "listo_archivos" ? "ahora quieto" : "ahora") : "";
            return <li key={k} className={clase} aria-current={i === paso ? "step" : undefined}><i />{n}</li>;
          })}
        </ol>
        {p.estado !== "listo" && <div className="proy-estado">
          <b>{estadoTexto(p, sub)}</b>
          {p.estado === "trabajando" && <span>Transcribe, revisa y edita: con muchos videos tarda un buen rato. Al terminar te llega un aviso.</span>}
          {(p.estado === "descargando" || (sub && sub.yendo)) && <div className="proy-barra grande"><i style={{ width: `${sub && sub.yendo ? Math.round(100 * sub.hecho / Math.max(1, sub.total)) : p.pct}%` }} /></div>}
          {sub && sub.yendo && sub.archivo && <span>{sub.archivo}</span>}
        </div>}
        {sinDrive && !(p.resultado && p.resultado.error_drive) && <div className="proy-accion">
          <p>Tu Google conectado no tiene permiso de Drive. Reconéctalo una vez y le das «Permitir».</p>
          <a className="btn" href={googleUrl || undefined} target="_blank" rel="noopener" aria-disabled={!googleUrl}
            onClick={(e) => { if (!googleUrl) { e.preventDefault(); aviso("Un segundo…"); } }}>Reconectar Google para Drive</a>
        </div>}
        <Herramientas herr={p.herramientas} recargar={cargar} compu={compu} arriba />
        {(p.estado === "error" || (sub && sub.error)) && <div className="proy-botones">
          {faltanArchivos ? <button className="btn" onClick={() => reanudar.current.click()}>Seguir subiendo</button>
            : <button className="btn" disabled={yendo === "reintentar"} onClick={() => hacer({ accion: "reintentar" }, "Sigue donde se quedó")}>Reintentar</button>}
        </div>}
        {faltanArchivos && p.estado !== "error" && !(sub && sub.error) && <div className="proy-accion">
          <p>Faltan archivos por llegar. Si se cortó, escoge los mismos archivos y sigue donde se quedó.</p>
          <button className="btn borde" onClick={() => reanudar.current.click()}>Seguir subiendo</button>
        </div>}
        <input ref={reanudar} type="file" multiple hidden onChange={(e) => { seguirSubiendo(e.target.files); e.target.value = ""; }} />

        {p.estado === "trabajando" && (p.revision || []).length > 0 && <div className="grupo">
          <div className="cab"><span>Lo último que revisó</span></div>
          <div className="proy-tira">{p.revision.map((v) => <figure key={v.nombre}><img src={v.img} alt="" /><figcaption>{v.nombre}</figcaption></figure>)}</div>
        </div>}

        {linkDeDrive(res.link) || res.archivo_final ? <div className="grupo">
          <div className="cab"><span>Resultado</span>{res.duracion ? <span className="mono">{Math.floor(res.duracion / 60)}:{String(res.duracion % 60).padStart(2, "0")}</span> : null}</div>
          <Reproductor p={p} res={res} compu={compu || p.compu} ver={ver} setVer={setVer} video={video} cambios={cambios}
            marcar={(t) => {
              const linea = `[${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}] `;
              setCambios((c) => (c && !c.endsWith("\n") ? c + "\n" : c) + linea);
              // el foco va dentro del mismo toque (si no, el iPhone no saca el teclado); el cursor al final, ya con la línea
              const el = caja.current;
              if (el) el.focus({ preventScroll: true });
              setTimeout(() => { const x = caja.current; if (x) { x.setSelectionRange(x.value.length, x.value.length); x.scrollIntoView({ block: "center", behavior: "smooth" }); } }, 60);
            }} />
          <div className="proy-resultado">
            <div className="t">{(res.archivo_final || "").split("/").pop()}</div>
            {res.resumen && <p>{res.resumen}</p>}
            {res.error_drive && <>
              <p className="proy-tenue proy-drive-nota">Para subirlo a tu Drive, conecta Google una vez y luego toca «Subir a Drive».</p>
              {/* antes solo lo decía en rojo: ahora conectas Google con Drive aquí mismo y lo subes sin rehacer nada */}
              <div className="proy-botones proy-drive">
                <a className="btn" href={googleUrl || undefined} target="_blank" rel="noopener" aria-disabled={!googleUrl}
                  onClick={(e) => { if (!googleUrl) { e.preventDefault(); aviso("Un segundo…"); } }}>Conectar Google</a>
                <button className="btn borde" disabled={yendo === "subir_drive"} onClick={() => hacer({ accion: "subir_drive" }, "Subiendo a tu Drive")}>
                  {yendo === "subir_drive" ? "Subiendo" : "Subir a Drive"}</button>
              </div>
            </>}
            <div className="proy-botones">
              {linkDeDrive(res.link) && <a className="btn" href={linkDeDrive(res.link)} target="_blank" rel="noopener">Abrir en Drive</a>}
              {linkDeDrive(res.link) && <button className="btn borde" onClick={async () => {
                try { if (navigator.share) await navigator.share({ title: p.nombre, url: linkDeDrive(res.link) }); else { await navigator.clipboard.writeText(linkDeDrive(res.link)); aviso("Link copiado"); } } catch (e) { /* lo cerró */ }
              }}>Compartir link</button>}
            </div>
            {res.archivo_final && <a className="proy-bajar" href={urlVideo(compu || p.compu, id, "final", ver, true)} download>Descargar original</a>}
            {res.compartido && <p className="proy-tenue">Cualquiera con el link lo puede ver.</p>}
          </div>
        </div> : null}

        {["listo", "listo_archivos", "error"].includes(p.estado) && p.total > 0 && p.hechos === p.total && <div className="grupo">
          <div className="cab"><span>{p.estado === "listo" ? "Pedir cambios" : "¿Qué hago?"}</span></div>
          <div className="proy-pedir">
            {p.estado === "listo" && (res.clase === "video" || res.clase === "audio") && <p className="proy-tenue proy-marcas-ayuda">Pausa el video donde quieras un cambio y toca «Marcar aquí»: se agrega el minuto y escribes qué cambiar.</p>}
            <textarea ref={caja} className="campo area" rows={3} value={cambios} onChange={(e) => setCambios(e.target.value)}
              placeholder={p.estado === "listo" ? "«Corta los primeros 5 segundos», «la portada más grande», «usa la toma 2 del problema 4»" : "Escribe lo que quieres que haga con estos archivos"} />
            <div className="proy-botones">
              <button className="btn" disabled={!cambios.trim() || !!yendo} onClick={async () => {
                if (await hacer(p.estado === "listo" ? { accion: "cambios", texto: cambios } : { accion: "trabajar", instrucciones: cambios })) setCambios("");
              }}>{yendo ? "Un momento" : p.estado === "listo" ? "Pedir cambios" : "Empezar"}</button>
              <button className="btn borde" onClick={() => setHojaVideo(true)}>Editar video</button>
            </div>
          </div>
        </div>}

        {(res.tomas || []).length > 0 && <Tomas tomas={res.tomas} regrabar={res.regrabar} />}

        {p.vistas && p.vistas.length > 0 && <div className="grupo">
          <div className="cab"><span>Videos</span><span className="mono">{p.vistas.length}</span></div>
          <div className="proy-tira">{p.vistas.map((v) => <figure key={v.nombre}><img src={v.img} alt="" /><figcaption>{v.nombre}</figcaption></figure>)}</div>
        </div>}

        {(p.historial || []).length > 0 && <div className="grupo">
          <div className="cab"><span>Lo que le pediste</span></div>
          <div className="lista">{p.historial.slice().reverse().map((h, i) => <Fila key={i} chev={false} multi t={h.pedido} s={hace(h.t)} />)}</div>
        </div>}

        {p.instrucciones && <div className="grupo">
          <div className="cab"><span>Instrucciones</span></div>
          <div className="proy-instr">{p.instrucciones}</div>
        </div>}

        <div className="grupo">
          <div className="cab"><span>Archivos</span><span className="mono">{p.hechos}/{p.total}</span></div>
          <div className="lista">{(p.archivos || []).slice(0, 60).map((a) => (
            <Fila key={a.nombre} chev={false} t={a.nombre} s={a.doc ? "Documento de Google (se abre por su link)" : a.hecho ? mb(a.tam) : a.tam ? `${mb(a.bajado)} de ${mb(a.tam)}` : a.bajado ? `${mb(a.bajado)} bajados` : "En espera"}
              valor={a.hecho ? <Ico.check /> : null} />))}</div>
          {p.carpeta && <div className="pie">En tu compu: {p.carpeta}</div>}
        </div>
        <div className="grupo"><div className="lista">
          <Fila peligro chev={false} t="Quitar de la lista" s="Los archivos se quedan en la carpeta de tu compu" onClick={async () => {
            if (await hacer({ accion: "borrar" })) atras();
          }} />
        </div></div>
      </>}
      <EditarVideo abierta={hojaVideo} cerrar={() => setHojaVideo(false)} mandar={async (opciones, nota) => {
        if (await hacer({ accion: "editar_video", opciones, nota })) setHojaVideo(false);
      }} />
    </Pantalla>
  );
}

// la vista previa del resultado (o una versión anterior) con las marcas de lo que vas a pedir cambiar
const urlVideo = (compu, id, v, ver, bajar) =>
  `/app/proyectos/video/${encodeURIComponent(compu || "pc")}/${encodeURIComponent(id)}?v=${v}${ver ? `&ver=${ver}` : ""}${bajar ? "&bajar=1" : ""}`;
const mmss = (t) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}`;

function Reproductor({ p, res, compu, ver, setVer, video, cambios, marcar }) {
  const [dur, setDur] = useState(0);
  const [fallo, setFallo] = useState(false);
  useEffect(() => { setFallo(false); }, [ver, res.previa, res.archivo_final]);
  const versiones = p.versiones || [];
  const datos = ver ? versiones.find((v) => v.n === ver) || {} : res;
  const clase = datos.clase || res.clase || "video";
  const hay = ver ? datos.previa || datos.final : res.previa || ["imagen", "pdf"].includes(clase);
  // las marcas salen de lo que escribiste: «[1:23] la portada más grande» (si borras la línea, se va la marca)
  const marcas = [...(cambios || "").matchAll(/\[(\d+):(\d{2})\]/g)].map((m) => +m[1] * 60 + +m[2]);
  const src = urlVideo(compu, p.id, hay && (ver ? datos.previa : res.previa) ? "previa" : "final", ver);
  return (
    <div className="proy-video">
      {versiones.length > 0 && <div className="chips proy-versiones" role="group" aria-label="Versiones">
        <button className="chip" aria-pressed={!ver} onClick={() => setVer(null)}>Ahora</button>
        {versiones.slice().reverse().map((v) => <button key={v.n} className="chip" aria-pressed={ver === v.n} onClick={() => setVer(v.n)}>{`v${v.n}`}</button>)}
      </div>}
      {!hay ? null : fallo ? <div className="proy-video-nota">
        <p>No se pudo traer: la compu que lo tiene está apagada o dormida.</p>
        {linkDeDrive(res.link) && <a className="btn borde" href={linkDeDrive(res.link)} target="_blank" rel="noopener">Ver en Drive</a>}
      </div> : clase === "imagen" ? <img className="proy-video-medio" src={src} alt="Resultado" onError={() => setFallo(true)} />
        : clase === "pdf" ? <a className="btn borde" href={src} target="_blank" rel="noopener">Ver el PDF</a>
        : clase === "audio" ? <audio ref={video} className="proy-audio" controls preload="metadata" src={src} onError={() => setFallo(true)}
            onLoadedMetadata={(e) => setDur(e.currentTarget.duration || 0)} />
        : <div className="proy-video-caja">
          <video ref={video} key={src} className="proy-video-medio" playsInline controls preload="metadata" src={src}
            poster={urlVideo(compu, p.id, "poster", ver)} onError={() => setFallo(true)}
            onLoadedMetadata={(e) => setDur(e.currentTarget.duration || 0)} />
        </div>}
      {hay && !fallo && !ver && (clase === "video" || clase === "audio") && <div className="proy-marcas">
        <div className="proy-marcas-barra" aria-label="Tus marcas">
          {dur > 0 && marcas.map((t, i) => <button key={i} className="proy-marca" style={{ left: `${Math.min(100, 100 * t / dur)}%` }}
            aria-label={`Ir a ${mmss(t)}`} onClick={() => { const v = video.current; if (v) { v.currentTime = t; v.pause(); } }} />)}
        </div>
        {<button className="btn borde proy-marcar" onClick={() => { const v = video.current; if (v) { v.pause(); marcar(v.currentTime || 0); } }}>Marcar aquí</button>}
      </div>}
      {ver && datos.resumen && <p className="proy-tenue">{`v${ver}: ${datos.resumen}`}</p>}
    </div>
  );
}

function Tomas({ tomas, regrabar }) {
  const malas = tomas.filter((t) => !t.ok).length;
  return (
    <div className="grupo">
      <div className="cab"><span>Tomas</span><span className="mono">{tomas.length - malas} bien · {malas} mal</span></div>
      <div className="lista">
        {tomas.map((t, i) => (
          <div key={i} className={"proy-toma" + (t.ok ? "" : " mal")}>
            <span className="proy-toma-m" aria-label={t.ok ? "Bien" : "Mal"}>{t.ok ? "✓" : "✕"}</span>
            <div><div className="t">{[t.problema, t.toma && `toma ${t.toma}`].filter(Boolean).join(" · ") || t.video}</div>
              <div className="s">{t.video}{t.detalle ? ` · ${t.detalle}` : ""}</div></div>
          </div>
        ))}
      </div>
      {regrabar && regrabar.length > 0 && <div className="pie"><b>Hay que regrabar:</b> {regrabar.join("; ")}</div>}
    </div>
  );
}

// agrupadas como en un editor: qué se corta, cómo suena, cómo se ve, qué texto lleva y para dónde sale
const GRUPOS = [
  ["Cortes", [["unir", "Unir en un solo video"], ["silencios", "Quitar silencios"], ["errores", "Quitar errores y repeticiones"],
    ["transiciones", "Transiciones suaves"]]],
  ["Audio", [["audio", "Mismo volumen en todo"], ["limpiar", "Limpiar la voz (ruido y eco)"], ["musica", "Música de fondo (si subes una)"]]],
  ["Imagen", [["color", "Corregir color"], ["estabilizar", "Estabilizar lo grabado a mano"], ["vertical", "También en vertical, siguiendo la cara"]]],
  ["Texto", [["portada", "Portada y cierre"], ["subtitulos", "Subtítulos sencillos"], ["subs_estilo", "Subtítulos con estilo (tipo TikTok)"],
    ["miniatura", "Miniatura con título"]]],
];
const DESTINOS = [["exp_clase", "Escuela / Drive"], ["exp_youtube", "YouTube"], ["exp_reels", "Reels / TikTok"], ["exp_whatsapp", "WhatsApp"]];

function EditarVideo({ abierta, cerrar, mandar }) {
  const [sel, setSel] = useState(["unir", "silencios", "audio", "limpiar", "exp_clase"]);
  const [nota, setNota] = useState("");
  const [yendo, setYendo] = useState(false);
  useEffect(() => { if (!abierta) { setYendo(false); } }, [abierta]);
  const cambiar = (k) => setSel((s) => (s.includes(k) ? s.filter((x) => x !== k) : [...s, k]));
  return (
    <Hoja abierta={abierta} cerrar={cerrar} titulo="Editar video">
      <div className="proy-hoja">
        {GRUPOS.map(([g, ops]) => (
          <div key={g}>
            <div className="proy-grupo">{g}</div>
            <div className="lista">
              {ops.map(([k, t]) => <div key={k} className="proy-op"><span>{t}</span><Interruptor on={sel.includes(k)} cambiar={() => cambiar(k)} etiqueta={t} /></div>)}
            </div>
          </div>
        ))}
        <div className="proy-grupo">Sacarlo para</div>
        <div className="chips envolver proy-chips">
          {DESTINOS.map(([k, t]) => <button key={k} className="chip" aria-pressed={sel.includes(k)} onClick={() => cambiar(k)}>{t}</button>)}
        </div>
        <textarea className="campo area proy-texto" rows={3} placeholder="Algo más (opcional): título de la portada, música, orden" value={nota} onChange={(e) => setNota(e.target.value)} />
        <button className="btn" disabled={yendo || (!sel.length && !nota.trim())} onClick={async () => { setYendo(true); await mandar(sel, nota.trim()); setYendo(false); }}>
          {yendo ? "Un segundo" : "Editar"}</button>
        <p className="proy-tenue">El video queda en tu Drive, en la misma carpeta, y te llega un aviso cuando esté.</p>
      </div>
    </Hoja>
  );
}

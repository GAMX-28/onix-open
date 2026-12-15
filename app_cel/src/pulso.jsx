// Tu Pulso (Inicio) y las Tareas automáticas (Ajustes). El Pulso es tu mañana en tarjetas que se acaban: las pasas
// con «Listo» y al final dice «Eso es todo por hoy». Cada tarjeta trae «No me muestres esto», que aprende (sin pulgares: se veían de relleno).
// Las Tareas automáticas son cosas que Ónix hace solo a una hora; se crean con plantillas de un toque.
// Ideas tomadas de: ChatGPT Pulse (tarjetas que se acaban, retroalimentación por tarjeta), Apple Atajos
// (automatizaciones con plantillas y «Probar»), Google Gemini (acciones programadas con su hora a la vista).
import { useEffect, useState } from "react";
import { api } from "./base.js";
import { Pantalla, Fila, Hoja, Esqueleto, Ico, useAviso, Interruptor } from "./ui.jsx";
import { SECCIONES, TITULOS } from "./vida.jsx";
import "./pulso.css";

// ---------------------------------------------------------------- Tu Pulso (en Inicio)
const ICONO = { agenda: "cal", clima: "clima", alarma: "alarma", fecha: "cal", documento: "plantilla", salud: "timer", proyecto: "widget",
  grabacion: "grab", escuela: "escuela", aprender: "etiqueta", correo: "correo", idea: "dia" };
const IcoP = ({ n }) => { const I = Ico[ICONO[n]] || Ico.dia; return <I />; };

export function TarjetaPulso({ pedir, abrir }) {
  const [p, setP] = useState(null);
  const [error, setError] = useState(false);
  const [i, setI] = useState(0);
  const [ajustes, setAjustes] = useState(false);
  const [buscando, setBuscando] = useState(false);
  const aviso = useAviso();
  const hacer = async (accion, datos = {}) => {
    const x = await api("/app/pulso", accion ? { accion, ...datos } : {});
    if (x && x.ok === false) throw new Error(x.error || "No se pudo");
    if (x && x.tarjetas) { setP(x); setI(0); }
    return x;
  };
  useEffect(() => { hacer().catch(() => setError(true)); }, []);
  if (error && !p) return null;                    // sin Pulso (compu y nube lejos): Inicio sigue igual
  if (!p) return <div className="grupo"><div className="cab"><span>Resumen de hoy</span></div><Esqueleto filas={2} /></div>;
  const t = p.tarjetas[i];
  const listo = async () => { try { await hacer("visto", { id: t.id }); } catch (e) { aviso(e.message); } };
  // «Ver si hay algo nuevo»: arma el resumen otra vez; lo que cambió sale como nuevo y, si no hay nada, lo dice
  const buscarNuevo = async () => {
    setBuscando(true);
    try { const x = await hacer("actualizar"); const n = (x && x.tarjetas || []).length; aviso(n ? (n === 1 ? "Hay 1 nueva" : `Hay ${n} nuevas`) : "Nada nuevo por ahora"); }
    catch (e) { aviso(e.message || "No se pudo hablar con tu Ónix"); }
    finally { setBuscando(false); }
  };
  const ocultar = async () => {
    try { await hacer("ocultar", { tipo: t.tipo }); aviso(`Ya no te muestro «${t.titulo}». Lo regresas en ⚙`); } catch (e) { aviso(e.message); }
  };
  const ir = () => {
    if (t.pedir) { pedir(t.pedir); return; }
    if (t.abrir && t.abrir.startsWith("vida:")) { const id = t.abrir.slice(5); abrir({ que: "vida_sec", id, titulo: TITULOS[id] || (SECCIONES.find((x) => x[0] === id) || [0, t.titulo])[1] }); }
  };
  return (
    <div className="grupo pulso" data-ancla="resumen">
      <div className="cab"><span>Resumen de hoy</span>
        <span className="pulso-der">
          {!!p.total && !p.fin && <span className="pulso-n" aria-label={`${p.tarjetas.length} por ver`}>{p.tarjetas.length}</span>}
          <button className="cab-ver" aria-label="Ajustes del resumen de hoy" onClick={() => setAjustes(true)}><Ico.ajustes width="20" height="20" /></button>
        </span>
      </div>
      {p.fin || !t ? (
        <div className="pulso-fin">
          <b>{p.total ? "Eso es todo por hoy" : "Hoy no hay nada en tu resumen"}</b>
          <span>{p.total ? `Mañana a las ${p.hora} te llega el siguiente.` : "Cuando tengas agenda, fechas o pendientes, salen aquí."}</span>
          <button className="btn borde chico" disabled={buscando} onClick={buscarNuevo}>{buscando ? "Buscando" : "Ver si hay algo nuevo"}</button>
        </div>
      ) : (
        <div className="pulso-tarjeta">
          <div className="pt-cab"><span className="pt-ico"><IcoP n={t.icono} /></span><span className="pt-tit">{t.titulo}</span>
            <span className="pt-pos">{i + 1} de {p.tarjetas.length}</span></div>
          <div className="pt-texto">{t.texto}</div>
          {!!(t.lineas || []).length && <ul className="pt-lineas">{t.lineas.map((l, k) => <li key={k}>{l}</li>)}</ul>}
          <div className="pt-acciones">
            <button className="btn chico" onClick={listo}>Listo</button>
            {(t.pedir || t.abrir) && <button className="btn borde chico" onClick={ir}>{t.pedir ? "Pregúntale a Ónix" : "Ver"}</button>}
          </div>
          <div className="pt-pie">
            {p.tarjetas.length > 1 && <button className="pt-link" onClick={() => setI((i + 1) % p.tarjetas.length)}>Ver la siguiente</button>}
            <button className="pt-link" onClick={ocultar}>No me muestres esto</button>
          </div>
        </div>
      )}
      <Hoja abierta={ajustes} cerrar={() => setAjustes(false)} titulo="Resumen de hoy">
        <div className="lista">
          <Fila icono={<Ico.dia />} t="Hora del resumen" s={`Te llega a las ${p.hora} · Cámbiala en Resumen de la mañana y la noche`}
            onClick={() => { setAjustes(false); abrir({ que: "ajuste", id: "manana", titulo: "Resumen de la mañana y la noche", de: "Inicio" }); }} />
        </div>
        <div className="pulso-ocultos">
          <b>Tarjetas que escondiste</b>
          {(p.ocultos || []).length ? p.ocultos.map((o) => (
            <Fila key={o.tipo} chev={false} t={o.titulo} valor={<button className="btn borde chico" onClick={() => hacer("mostrar", { tipo: o.tipo }).catch((e) => aviso(e.message))}>Volver a mostrar</button>} />
          )) : <span className="pulso-nada">Ninguna. Con «No me muestres esto» se esconden.</span>}
        </div>
      </Hoja>
    </div>
  );
}

// ---------------------------------------------------------------- Tareas automáticas (Ajustes)
const HORAS = ["06:00", "07:00", "08:00", "09:00", "12:00", "14:00", "18:00", "19:00", "20:00", "21:00", "22:00"];
const FRECS = [["diario", "Todos los días"], ["laborables", "Lunes a viernes"], ["semanal", "Ciertos días"], ["mensual", "Una vez al mes"]];
const DIAS_C = ["L", "M", "Mi", "J", "V", "S", "D"];
const h12 = (h) => { const [a, b] = h.split(":").map(Number); return `${a % 12 || 12}${b ? ":" + String(b).padStart(2, "0") : ""} ${a < 12 ? "am" : "pm"}`; };
const pesos = (n) => n < 1 ? `$${n.toFixed(2)}` : `$${Math.round(n)}`;

export function TareasAutomaticas({ atras, de }) {
  const [d, setD] = useState(null);
  const [error, setError] = useState(null);
  const [nueva, setNueva] = useState(false);
  const [editar, setEditar] = useState(null);
  const aviso = useAviso();
  const hacer = async (accion, datos = {}) => {
    const x = await api("/app/tareas", accion ? { accion, ...datos } : {});
    if (x && x.tareas) setD(x);
    if (x && x.ok === false) throw new Error(x.error || "No se pudo");
    return x;
  };
  const cargar = () => hacer().catch((e) => setError(e.message || "No se pudo hablar con tu Ónix"));
  useEffect(() => { cargar(); }, []);
  const accion = async (a, datos, ok) => { try { const x = await hacer(a, datos); aviso(ok || x.texto || "Listo"); } catch (e) { aviso(e.message); } };
  return (
    <Pantalla titulo="Tareas automáticas" recargar={cargar}
      izq={<button className="atras" onClick={atras}><Ico.chevI /><span>{de || "Ajustes"}</span></button>}
      der={<button className="cab-ver" onClick={() => setNueva(true)}>Nueva</button>}>
      {!d ? (error ? <div className="grupo"><div className="lista"><Fila chev={false} t="No se pudieron leer tus tareas" s={error} /></div></div> : <Esqueleto filas={4} />) : (<>
        <div className="grupo">
          <div className="lista">
            {d.tareas.map((t) => (
              <div key={t.id} className={"tarea" + (t.activa ? "" : " pausada")}>
                <button className="tarea-cuerpo" onClick={() => setEditar(t)}>
                  <b>{t.nombre}</b>
                  <span>{t.cuando}{t.activa ? "" : " · En pausa"}</span>
                </button>
                <Interruptor on={t.activa} etiqueta={`${t.nombre} activa`} cambiar={(v) => accion(v ? "reanudar" : "pausar", { id: t.id })} />
              </div>
            ))}
            {!d.tareas.length && <Fila icono={<Ico.rutinas />} t="Todavía no tienes tareas" s="Ónix puede hacer cosas solo a una hora. Toca para escoger una" onClick={() => setNueva(true)} />}
          </div>
          <div className="pie">Lo que necesite mandar, llamar o comprar siempre te pide permiso antes. Hoy van {d.hoy} de {d.max_dia} posibles.</div>
        </div>
        {!d.tareas.length && <PlantillasTarea d={d} escoger={async (pl) => accion("crear", { plantilla: pl.id }, `Va: «${pl.nombre}»`)} />}
      </>)}
      <Hoja abierta={nueva} cerrar={() => setNueva(false)} titulo="Nueva tarea automática">
        {d && <NuevaTarea d={d} listo={async (datos) => { try { await hacer("crear", datos); aviso("Va, quedó"); setNueva(false); } catch (e) { aviso(e.message); } }} />}
      </Hoja>
      <Hoja abierta={!!editar} cerrar={() => setEditar(null)} titulo={editar ? editar.nombre : ""}>
        {editar && <EditarTarea t={editar} d={d}
          probar={() => accion("probar", { id: editar.id })}
          guardar={async (cambios) => { try { await hacer("editar", { id: editar.id, ...cambios }); aviso("Listo"); setEditar(null); } catch (e) { aviso(e.message); } }}
          borrar={async () => { try { await hacer("borrar", { id: editar.id }); aviso("Borrada"); setEditar(null); } catch (e) { aviso(e.message); } }} />}
      </Hoja>
    </Pantalla>
  );
}

function PlantillasTarea({ d, escoger }) {
  return (
    <div className="grupo">
      <div className="cab"><span>Empieza con una</span></div>
      <div className="lista">
        {d.plantillas.map((pl) => (
          <Fila key={pl.id} icono={<Ico.rutinas />} t={pl.nombre} s={describir(pl)} onClick={() => escoger(pl)} />
        ))}
      </div>
    </div>
  );
}

function describir(t) {
  const h = h12(t.hora || "09:00");
  if (t.frecuencia === "diario") return `Todos los días a las ${h}`;
  if (t.frecuencia === "laborables") return `De lunes a viernes a las ${h}`;
  if (t.frecuencia === "mensual") return `El ${t.dia_mes === "ultimo" ? "último día" : t.dia_mes || 1} de cada mes a las ${h}`;
  const n = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"];
  return `Cada ${(t.dias || [0]).map((x) => n[x]).join(", ")} a las ${h}`;
}

// la hora y los días, con botones (sin escribir)
function Cuando({ v, cambiar }) {
  const set = (k, x) => cambiar({ ...v, [k]: x });
  return (
    <div className="tarea-cuando">
      <div className="tc-lbl">¿Cada cuándo?</div>
      <div className="chips envolver">{FRECS.map(([k, n]) => <button key={k} className="chip" aria-pressed={v.frecuencia === k} onClick={() => set("frecuencia", k)}>{n}</button>)}</div>
      {v.frecuencia === "semanal" && <>
        <div className="tc-lbl">¿Qué días?</div>
        <div className="chips envolver">{DIAS_C.map((n, k) => {
          const on = (v.dias || []).includes(k);
          return <button key={k} className="chip dia" aria-pressed={on} aria-label={["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"][k]}
            onClick={() => set("dias", on ? (v.dias || []).filter((x) => x !== k) : [...(v.dias || []), k].sort())}>{n}</button>;
        })}</div>
      </>}
      {v.frecuencia === "mensual" && <>
        <div className="tc-lbl">¿Qué día del mes?</div>
        <div className="chips envolver">{[1, 5, 10, 15, 20, 25, "ultimo"].map((x) => <button key={x} className="chip" aria-pressed={String(v.dia_mes || 1) === String(x)} onClick={() => set("dia_mes", x)}>{x === "ultimo" ? "El último" : x}</button>)}</div>
      </>}
      <div className="tc-lbl">¿A qué hora?</div>
      <div className="chips envolver">{HORAS.map((h) => <button key={h} className="chip" aria-pressed={v.hora === h} onClick={() => set("hora", h)}>{h12(h)}</button>)}
        <input className="hora-in" type="time" aria-label="Otra hora" value={v.hora || "09:00"} onChange={(e) => set("hora", e.target.value)} /></div>
    </div>
  );
}

function NuevaTarea({ d, listo }) {
  const [pl, setPl] = useState(null);
  const [v, setV] = useState(null);
  const [propia, setPropia] = useState(false);
  const elegir = (x) => { setPl(x); setPropia(false); setV({ frecuencia: x.frecuencia, hora: x.hora, dias: x.dias, dia_mes: x.dia_mes }); };
  if (!pl && !propia) return (
    <div className="nueva-tarea">
      <p className="nt-intro">Escoge una y ajusta la hora. Ónix la hace solo y te avisa.</p>
      <div className="nt-plantillas">
        {d.plantillas.map((x) => <button key={x.id} className="nt-pl" onClick={() => elegir(x)}><b>{x.nombre}</b><span>{describir(x)}</span></button>)}
        <button className="nt-pl propia" onClick={() => { setPropia(true); setV({ frecuencia: "diario", hora: "09:00", nombre: "", orden: "" }); }}><b>Escribir la mía</b><span>Lo que quieras, a la hora que quieras</span></button>
      </div>
    </div>
  );
  const datos = propia ? { ...v } : { plantilla: pl.id, ...v };
  return (
    <div className="nueva-tarea">
      {propia ? <>
        <div className="tc-lbl">¿Qué hago?</div>
        <textarea className="campo" rows={3} placeholder="Ej. Revisa si bajó el precio de los tenis que te pasé y dime" value={v.orden} onChange={(e) => setV({ ...v, orden: e.target.value })} />
        <input className="campo" placeholder="Nombre corto (opcional)" value={v.nombre} onChange={(e) => setV({ ...v, nombre: e.target.value })} />
      </> : <div className="nt-elegida"><b>{pl.nombre}</b><span>{pl.orden}</span></div>}
      <Cuando v={v} cambiar={setV} />
      <div className="nt-costo">{costoTexto(d.plantillas[0] && d.plantillas[0].costo_vez, v)}</div>
      <button className="btn" onClick={() => listo(datos)} disabled={propia && !(v.orden || "").trim()}>Crear tarea</button>
      <button className="btn borde" onClick={() => { setPl(null); setPropia(false); }}>Escoger otra</button>
    </div>
  );
}

const VECES = (v) => ({ diario: 30, laborables: 22, mensual: 1 }[v.frecuencia] || 4.3 * Math.max(1, (v.dias || [0]).length));
function costoTexto(vez, v) {
  if (vez == null) return "";
  return `Si pagas Claude por API, cada vez sale en unos ${pesos(vez)} MXN (≈ ${pesos(vez * VECES(v))} al mes). Con tu plan de Claude no se cobra aparte.`;
}

function EditarTarea({ t, probar, guardar, borrar }) {
  const [v, setV] = useState({ frecuencia: t.frecuencia, hora: t.hora, dias: t.dias, dia_mes: t.dia_mes });
  const [seguro, setSeguro] = useState(false);
  return (
    <div className="nueva-tarea">
      <div className="nt-elegida"><span>{t.orden}</span></div>
      <Cuando v={v} cambiar={setV} />
      <div className="nt-costo">{costoTexto(t.costo_vez, v)}</div>
      <button className="btn" onClick={() => guardar(v)}>Guardar</button>
      <button className="btn borde" onClick={probar}>Probar ahora</button>
      {seguro ? <button className="btn peligro" onClick={borrar}>Sí, borrarla</button>
        : <button className="btn borde peligro-t" onClick={() => setSeguro(true)}>Borrar</button>}
    </div>
  );
}

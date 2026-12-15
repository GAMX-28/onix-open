// La burbuja de una orden larga en el chat, como Claude: cada paso con su ruedita mientras corre y ✓ / ✗ al acabar,
// lo que va escribiendo, el tiempo, «Detener» y, si pide permiso, la tarjeta ahí mismo. Al terminar se cierra en
// «Hecho en 3 min · 5 pasos» (se abre para ver los pasos). Pregunta /app/orden/progreso cada segundo; si cerraste la
// app, al volver sigue donde iba (la orden se guarda en la plática) y, si terminó mientras no veías, Ónix te lo mandó
// también como aviso. Si la compu que la estaba haciendo se apaga (o ya te atiende otra), la burbuja lo dice luego luego
// con un botón para seguir en la que te atiende ahora (antes se quedaba 2 min en «Esperando a que Ónix regrese»).
import { useEffect, useRef, useState } from "react";
import { api } from "./base.js";
import { useAviso } from "./ui.jsx";

export const MARCA_ORDEN = /\[\[orden:([0-9a-f]{6,24})\]\]/;

const dur = (s) => {
  s = Math.max(0, Math.round(s || 0));
  if (s < 60) return `${s} s`;
  const m = Math.floor(s / 60), x = s % 60;
  if (m < 60) return x && m < 10 ? `${m} min ${x} s` : `${m} min`;
  return `${Math.floor(m / 60)} h ${m % 60 ? (m % 60) + " min" : ""}`.trim();
};
const reloj = (s) => { s = Math.max(0, Math.floor(s || 0)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };

// lo que llega del servidor se junta con lo que ya había (eventos nuevos desde `n`)
export function juntar(o, r) {
  const ev = [...(o.eventos || []), ...((r && r.eventos) || []).filter((e) => e.n > (o.n || 0))].slice(-120);
  return { ...o, eventos: ev, n: Math.max(o.n || 0, (r && r.n) || 0), estado: r.estado, inicio: r.inicio || o.inicio,
           fin: r.fin || null, desfase: r.ahora ? r.ahora - Date.now() / 1000 : o.desfase || 0,
           escribe: r.escribe || "", permiso: r.permiso || null, pasos: r.pasos != null ? r.pasos : o.pasos, fallos: 0,
           respuesta: r.respuesta || o.respuesta || "" };
}

// los eventos hechos lista: pasos (con cómo acabaron) y notas, en orden
function armar(eventos) {
  const filas = [], porId = {};
  for (const e of eventos || []) {
    if (e.tipo === "paso") { const f = { k: "p" + e.id, tipo: "paso", frase: e.frase, t: e.t, ok: null }; porId[e.id] = f; filas.push(f); }
    else if (e.tipo === "fin_paso" && porId[e.id]) Object.assign(porId[e.id], { ok: e.ok, salida: e.salida || [], segundos: e.segundos });
    else if (e.tipo === "nota" && e.texto) filas.push({ k: "n" + e.n, tipo: "nota", texto: e.texto });
  }
  return filas;
}

function Rueda() { return <span className="tr-rueda" aria-hidden="true" />; }
function Marca({ ok }) {
  return ok === false
    ? <svg className="tr-ico mal" viewBox="0 0 16 16" aria-label="Falló"><path d="M4.5 4.5l7 7M11.5 4.5l-7 7" /></svg>
    : <svg className="tr-ico ok" viewBox="0 0 16 16" aria-label="Listo"><path d="M3.5 8.5l3 3 6-7" /></svg>;
}

// «Se cortó cuando cambiaste de tu nube a tu Mac.»: de dónde a dónde, si se sabe
export function textoCorte(o, ahora) {
  const de = o.en, a = o.a || ahora;
  if (de && a && de !== a && de !== "tu compu" && a !== "tu compu") return `Se cortó cuando cambiaste de ${de} a ${a}.`;
  return o.estado === "perdida" ? "Se perdió la conexión con esta orden. Si terminó, te llegó como aviso en Inicio."
    : "Se cortó: la compu que lo estaba haciendo se apagó o ya te atiende otra.";
}

export function Trabajo({ orden, actualizar, enlaces, ahora: atiendeAhora, seguir }) {
  const aviso = useAviso();
  const [abierto, setAbierto] = useState(false);       // ya terminó: ver los pasos
  const [detalles, setDetalles] = useState(false);     // lo que dijo cada comando
  const [yendo, setYendo] = useState("");
  const [, setTic] = useState(0);
  const o = orden;
  const vivo = !o.fin && (o.estado === "trabajando" || o.estado === "permiso" || !o.estado);
  const ref = useRef(o); ref.current = o;
  const quien = useRef(atiendeAhora); quien.current = atiendeAhora;

  // cada segundo mientras trabaja (y la app está a la vista); al volver a abrirla, sigue desde el último evento
  useEffect(() => {
    if (!vivo) return;
    let parar = false, t;
    const pedir = async () => {
      if (parar) return;
      if (document.visibilityState === "visible") {
        try {
          const r = await api("/app/orden/progreso", { id: ref.current.id, desde: ref.current.n || 0 });
          if (parar) return;
          if (r && r.ok) actualizar(juntar(ref.current, r));
          else if (r && r.cortada) {                          // tu nube ya sabe que la compu que la tenía no está
            // «a» solo si ya se sabe que cambió; si no, sigue al nombre de arriba del chat cuando se ponga al día
            actualizar({ ...ref.current, estado: "cortada", fin: Date.now() / 1000, a: quien.current !== ref.current.en ? quien.current : undefined });
          } else {
            const fallos = (ref.current.fallos || 0) + 1;    // no la conoce (se está reiniciando, otra compu): se espera
            // hasta 2 min (un reinicio tarda ~30 s y al regresar retoma la orden); antes a los 8 s ya decía «perdida».
            // Si ya te atiende otra compu, no se esperan los 2 min
            const cambio = !!(ref.current.en && quien.current && ref.current.en !== quien.current
              && ref.current.en !== "tu compu" && quien.current !== "tu compu");
            actualizar(cambio && fallos >= 20 ? { ...ref.current, estado: "cortada", fin: Date.now() / 1000, a: quien.current, fallos }
              : fallos >= 120 ? { ...ref.current, estado: "perdida", fin: Date.now() / 1000, fallos }
                : { ...ref.current, fallos });
          }
        } catch (e) { /* sin red un momento: se vuelve a intentar */ }
      }
      t = setTimeout(pedir, 1000);
    };
    pedir();
    const id = setInterval(() => setTic((x) => x + 1), 1000);
    const volver = () => { if (document.visibilityState === "visible") { clearTimeout(t); pedir(); } };
    document.addEventListener("visibilitychange", volver);
    return () => { parar = true; clearTimeout(t); clearInterval(id); document.removeEventListener("visibilitychange", volver); };
  }, [vivo, o.id]);

  const filas = armar(o.eventos);
  const pasos = filas.filter((f) => f.tipo === "paso");
  const ahora = Date.now() / 1000 + (o.desfase || 0);
  const lleva = (o.fin || ahora) - (o.inicio || ahora);
  const conSalida = pasos.some((p) => p.salida && p.salida.length);

  const detener = async () => {
    setYendo("detener");
    try { const r = await api("/app/orden/progreso", { id: o.id, desde: o.n || 0, accion: "detener" }); if (r && r.ok) actualizar(juntar(o, r)); }
    catch (e) { aviso(e.message); }
    setYendo("");
  };
  const permiso = async (ok) => {
    setYendo(ok ? "si" : "no");
    try {
      const x = await api("/app/inicio", { accion: "permiso", id: o.permiso.id, ok });
      aviso((x && x.texto) || (ok ? "Permitido" : "Negado"));
      actualizar({ ...o, permiso: null, estado: "trabajando" });
    } catch (e) { aviso(e.message); }
    setYendo("");
  };

  const lista = (
    <ol className="tr-pasos">
      {filas.map((f) => f.tipo === "nota"
        ? <li key={f.k} className="tr-nota">{enlaces ? enlaces(f.texto) : f.texto}</li>
        : <li key={f.k} className={"tr-paso" + (f.ok === null ? " vivo" : "")}>
            <span className="tr-estado">{f.ok === null ? (vivo ? <Rueda /> : <Marca ok={false} />) : <Marca ok={f.ok} />}</span>
            <span className="tr-frase">{f.frase}</span>
            <span className="tr-t mono">{f.ok === null ? (vivo ? reloj(ahora - f.t) : "") : dur(f.segundos)}</span>
            {detalles && f.salida && f.salida.length > 0 && <pre className="tr-salida">{f.salida.join("\n")}</pre>}
          </li>)}
      {vivo && !pasos.length && !o.escribe && <li className="tr-paso vivo"><span className="tr-estado"><Rueda /></span><span className="tr-frase">Empezando…</span></li>}
      {vivo && (o.fallos || 0) >= 4 && <li className="tr-paso vivo"><span className="tr-estado"><Rueda /></span><span className="tr-frase">Esperando a que Ónix regrese (se puede estar reiniciando)…</span></li>}
    </ol>
  );

  if (!vivo) {
    const n = o.pasos != null ? o.pasos : pasos.length;
    const corte = o.estado === "perdida" || o.estado === "cortada";
    const que = o.estado === "detenida" ? "Lo paraste" : o.estado === "error" ? "Se atoró" : corte ? "Se cortó" : "Hecho";
    return (
      <div className={"trabajo fin " + (o.estado || "")}>
        <button className="tr-resumen" aria-expanded={abierto} onClick={() => setAbierto(!abierto)}>
          {o.estado === "listo" ? <Marca ok /> : <Marca ok={false} />}
          <span>{que}{corte ? "" : ` en ${dur(lleva)}`}{n ? ` · ${n} ${n === 1 ? "paso" : "pasos"}` : ""}</span>
          <svg className={"tr-flecha" + (abierto ? " arriba" : "")} viewBox="0 0 16 16" aria-hidden="true"><path d="M4 6l4 4 4-4" /></svg>
        </button>
        {abierto && <>{lista}{conSalida && <button className="tr-ver" onClick={() => setDetalles(!detalles)}>{detalles ? "Ocultar detalles" : "Ver detalles"}</button>}</>}
        {corte && <div className="tr-corte">
          <div className="tr-nota">{textoCorte(o, atiendeAhora)}{seguir ? " Puedes seguirlo desde aquí." : ""}</div>
          {seguir && <button className="mini lleno tr-seguir" onClick={seguir}>Seguir</button>}
        </div>}
      </div>
    );
  }
  return (
    <div className="trabajo" role="status" aria-live="polite">
      <div className="tr-cab">
        <Rueda />
        <span className="tr-titulo">{o.estado === "permiso" ? "Esperando tu permiso" : "Trabajando"}</span>
        <span className="tr-t mono">{reloj(lleva)}</span>
        <button className="mini" disabled={!!yendo} onClick={detener}>{yendo === "detener" ? "Un momento" : "Detener"}</button>
      </div>
      {lista}
      {o.escribe && <div className="tr-escribe">{enlaces ? enlaces(o.escribe) : o.escribe}<span className="tr-cursor" aria-hidden="true" /></div>}
      {o.permiso && (
        <div className="av-fila urgente tr-permiso">
          <div className="av-cuerpo"><div className="t">{o.permiso.cabeza || "¿Te parece?"}</div><div className="s multi">{o.permiso.texto}</div>
            <div className="av-botones">
              <button className="mini" disabled={!!yendo} onClick={() => permiso(false)}>{yendo === "no" ? "Un momento" : "Negar"}</button>
              <button className="mini lleno" disabled={!!yendo} onClick={() => permiso(true)}>{yendo === "si" ? "Un momento" : "Permitir"}</button>
            </div></div>
        </div>)}
      {conSalida && <button className="tr-ver" onClick={() => setDetalles(!detalles)}>{detalles ? "Ocultar detalles" : "Ver detalles"}</button>}
    </div>
  );
}

// Lo que Ónix te manda sin que se lo pidas, con sus botones: lo que está sonando («Ya», «10 min más»), los permisos
// que esperan («Permitir», «Negar»), los avisos recientes (Actualizar, Aprobar plan…) y el buzón «Te mandé» (los
// archivos, capturas y audios que le pides «al cel», guardados en tu nube 7 días).
import { useEffect, useRef, useState } from "react";
import { api, hora, dia, compartir } from "./base.js";
import { useAviso } from "./ui.jsx";
import { linkSeguro } from "./enlaces_seguros.js";

const tamano = (b) => (b < 1048576 ? Math.max(1, Math.round(b / 1024)) + " KB" : (b / 1048576).toFixed(1) + " MB");
const cuando = (t) => { const d = dia(t); return d === "Hoy" ? hora(t) : `${d} ${hora(t)}`; };

// Botones de un aviso: un link se abre; lo demás se lo pasa a Ónix y el aviso queda con lo que pasó
function Botones({ filas, tocar, aviso }) {
  const [yendo, setYendo] = useState("");
  if (!filas || !filas.length) return null;
  return (
    <div className="av-botones">
      {filas.flat().map((b) => /^https?:\/\//.test(b.d)
        ? (linkSeguro(b.d) ? <a key={b.d} className="mini" href={b.d} target="_blank" rel="noopener noreferrer">{b.t}</a>
          : <button key={b.d} className="mini" title={b.d} onClick={() => navigator.clipboard && navigator.clipboard.writeText(b.d).then(() => aviso("Link copiado: revísalo antes de abrirlo"), () => aviso(b.d))}>Copiar link</button>)
        : <button key={b.d} className="mini" disabled={!!yendo} onClick={async () => {
            setYendo(b.d);
            try { await tocar(b.d); } catch (e) { aviso(e.message); }
            setYendo("");
          }}>{yendo === b.d ? "Un momento" : b.t}</button>)}
    </div>
  );
}

// Arriba de todo en Inicio: lo que necesita que le contestes ya
export function TeEspera({ datos, hacer }) {
  const aviso = useAviso();
  const sonando = (datos && datos.sonando) || [];
  const permisos = (datos && datos.permisos) || [];
  if (!sonando.length && !permisos.length) return null;
  const paso = async (cuerpo, dicho) => {
    try { const x = await hacer(cuerpo); aviso((x && x.texto) || dicho); } catch (e) { aviso(e.message); }
  };
  return (
    <div className="grupo te-espera">
      <div className="cab"><span>Te espera</span></div>
      <div className="lista">
        {sonando.map((s) => (
          <div key={"s" + s.id} className="av-fila urgente">
            <div className="av-cuerpo"><div className="t">{s.titulo || "Alarma"}</div><div className="s multi">{s.texto}</div></div>
            <div className="av-botones">
              <button className="mini" onClick={() => paso({ accion: "posponer", id: s.id, minutos: 10 }, "Pospuesta 10 min")}>10 min más</button>
              <button className="mini lleno" onClick={() => paso({ accion: "ya", id: s.id }, "Listo")}>Ya</button>
            </div>
          </div>
        ))}
        {permisos.map((p) => (
          <div key={"p" + p.id} className="av-fila urgente">
            <div className="av-cuerpo"><div className="t">{p.cabeza || "¿Te parece?"}</div><div className="s multi">{p.texto}</div></div>
            <div className="av-botones">
              <button className="mini" onClick={() => paso({ accion: "permiso", id: p.id, ok: false }, "Negado")}>Negar</button>
              <button className="mini lleno" onClick={() => paso({ accion: "permiso", id: p.id, ok: true }, "Permitido")}>Permitir</button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

// Un aviso largo (el Pulso, Tu día en clases) se ve corto: sus primeras líneas, cortado siempre al final de una frase
// (nada de palabras a medias ni «…»), y «Ver todo» lo abre completo
const CORTO = 90;
function corto(texto) {
  const lineas = String(texto || "").split("\n").map((l) => l.trim()).filter(Boolean);
  const salida = [];
  let n = 0;
  for (const l of lineas) {
    if (n >= CORTO) break;
    if (n + l.length <= CORTO + 60) { salida.push(l); n += l.length; continue; }
    const frases = l.match(/[^.!?]+[.!?]+(\s|$)|[^.!?]+$/g) || [l];   // una línea larga: frases enteras
    let parte = "";
    for (const f of frases) { if (parte && n + parte.length >= CORTO) break; parte += f; }
    salida.push(parte.trim());
    n += parte.length;
  }
  const todo = lineas.join("\n");
  const c = salida.join("\n");
  return c.length < todo.length ? c : null;
}

function TextoAviso({ texto, deEntrada = false }) {
  const [abierto, setAbierto] = useState(deEntrada);
  const c = corto(texto);
  return <>
    <div className={"s multi av-texto" + (abierto ? " abierto" : "")}>{abierto || !c ? texto : c}</div>
    {c && <button className="av-mas" onClick={() => setAbierto(!abierto)}>{abierto ? "Ver menos" : "Ver todo"}</button>}
  </>;
}

// Los avisos de los últimos días (resumen, entregas, recados, Claude Code…), con sus botones
export function Avisos({ datos, hacer }) {
  const aviso = useAviso();
  const [todos, setTodos] = useState(false);
  const lista = (datos && datos.avisos) || [];
  // la notificación de un aviso abre la app en #aviso-<id>: se va a ese aviso y se abre completo (un plan de Claude
  // Code con sus botones). Antes abría Inicio y había que buscarlo
  const deHash = () => (/^#aviso-([\w-]+)$/.exec(location.hash) || [])[1] || "";
  const [destino, setDestino] = useState(deHash);
  useEffect(() => {
    const ir = () => { const d = deHash(); if (d) setDestino(d); };
    window.addEventListener("hashchange", ir);
    return () => window.removeEventListener("hashchange", ir);
  }, []);
  const esta = !!destino && lista.some((a) => a.id === destino);
  useEffect(() => {
    if (!esta) return;
    const t = setTimeout(() => {
      const el = document.getElementById("aviso-" + destino);
      if (el) el.scrollIntoView({ block: "start", behavior: "smooth" });
      if (deHash() === destino) history.replaceState(null, "", location.pathname + location.search);
    }, 60);
    return () => clearTimeout(t);
  }, [esta, destino]);
  if (!lista.length) return null;
  const tocar = async (a, d) => {
    const x = await hacer({ accion: "boton", dato: d, aviso: a.id });
    aviso((x && x.texto) || "Listo");
  };
  const quitar = async (a) => { try { await hacer({ accion: "quitar_aviso", aviso: a.id }); } catch (e) { aviso(e.message); } };
  const ver = (todos || (esta && lista.findIndex((a) => a.id === destino) > 1) ? lista : lista.slice(0, 2)).map((a) => {
    const m = /^Tu Pulso\s*·\s*([^\n]*)\n?/.exec(a.texto || "");
    return m ? { ...a, titulo: "Tu Pulso", texto: (a.texto || "").slice(m[0].length) } : a;
  });
  return (
    <div className="grupo">
      <div className="cab"><span>Avisos</span>
        {lista.length > 2 && <button className="cab-ver" onClick={() => setTodos(!todos)}>{todos ? "Ver menos" : `Ver todos (${lista.length})`}</button>}</div>
      <div className="lista">
        {ver.map((a) => (
          <div key={a.id} id={"aviso-" + a.id} className="av-fila">
            <div className="av-cuerpo">
              <div className="t">{a.titulo}<span className="av-hora">{cuando(a.t)}</span></div>
              <TextoAviso key={a.id === destino ? "abierto" : "corto"} texto={a.texto} deEntrada={a.id === destino} />
              {a.hecho && <div className="s av-hecho">{a.hecho}</div>}
              <Botones filas={a.botones} tocar={(d) => tocar(a, d)} aviso={aviso} />
            </div>
            <button className="av-quitar" aria-label="Quitar este aviso" onClick={() => quitar(a)}>×</button>
          </div>
        ))}
      </div>
    </div>
  );
}

// «Te mandé»: lo que le pediste al cel. Abrir lo enseña en el iPhone; Compartir abre la hoja (Archivos, WhatsApp…)
export function Buzon({ tick }) {
  const aviso = useAviso();
  const [lista, setLista] = useState(null);
  const [yendo, setYendo] = useState("");
  const raiz = useRef();
  // antes de cualquier «return»: este useState iba después del de «sin nada en el buzón» y, en cuanto llegaba algo
  // al buzón, React tronaba y toda la app se quedaba en negro (abría y se cerraba)
  const [viendo, setViendo] = useState(null);
  const cargar = () => api("/app/buzon").then((x) => setLista((x && x.buzon) || [])).catch(() => setLista((l) => l || []));
  useEffect(() => { cargar(); }, [tick]);
  useEffect(() => {   // la notificación «Te mandé…» abre la app en #buzon: que se vea de una vez
    if (lista && lista.length && location.hash === "#buzon" && raiz.current) {
      raiz.current.scrollIntoView({ block: "start", behavior: "smooth" });
      history.replaceState(null, "", location.pathname);
    }
  }, [lista]);
  if (!lista || !lista.length) return null;
  const url = (b) => `/app/buzon/${b.id}`;
  const comp = async (b) => {
    setYendo(b.id);
    try {
      const r = await fetch(url(b), { credentials: "same-origin" });
      if (!r.ok) throw new Error("Ya no está (se borran a los 7 días)");
      const blob = await r.blob();
      await compartir(new File([blob], b.nombre, { type: blob.type || "application/octet-stream" }));
    } catch (e) { aviso(e.message); }
    setYendo("");
  };
  const esImagen = (b) => /\.(jpe?g|png|gif|webp|heic)$/i.test(b.nombre || "");
  // «Abrir» ya no saca la app a una página aparte: en la app instalada esa página no tiene para dónde regresar y había
  // que cerrar la app. Una imagen se ve aquí mismo; lo demás abre la hoja de Apple, que ya trae la vista previa.
  const abrir = (b) => (esImagen(b) ? setViendo(b) : comp(b));
  const quitar = async (b) => {
    setLista((l) => l.filter((x) => x.id !== b.id));
    try { const x = await api("/app/buzon/borrar", { id: b.id }); setLista(x.buzon || []); } catch (e) { aviso(e.message); cargar(); }
  };
  return (
    <div className="grupo" ref={raiz}>
      <div className="cab"><span>Tu buzón</span><span className="mono">{lista.length}</span></div>
      <div className="lista">
        {lista.slice(0, 8).map((b) => (
          <div key={b.id} className="av-fila">
            <div className="av-cuerpo">
              <div className="t av-nombre">{b.nombre}</div>
              <div className="s">{cuando(b.t)}, {tamano(b.bytes || 0)}</div>
              {b.nota && <TextoAviso texto={b.nota} />}
              <div className="av-botones">
                <button className="mini" disabled={yendo === b.id} onClick={() => abrir(b)}>Abrir</button>
                <button className="mini" disabled={yendo === b.id} onClick={() => comp(b)}>{yendo === b.id ? "Un momento" : "Compartir"}</button>
              </div>
            </div>
            <button className="av-quitar" aria-label={`Quitar ${b.nombre}`} onClick={() => quitar(b)}>×</button>
          </div>
        ))}
      </div>
      <div className="pie">Se borran solos a los 7 días.</div>
      {viendo && <Visor b={viendo} url={url(viendo)} cerrar={() => setViendo(null)} />}
    </div>
  );
}

// Una imagen del buzón, aquí mismo: ajustada a la pantalla (tócala para verla de su tamaño y recorrerla), con
// Compartir (la hoja de Apple: Fotos, WhatsApp, AirDrop…) y Cerrar.
export function Visor({ b, url, cerrar }) {
  const aviso = useAviso();
  const [blob, setBlob] = useState(null);
  const [src, setSrc] = useState("");
  const [grande, setGrande] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    let vivo = true, liga = "";
    fetch(url, { credentials: "same-origin" })
      .then((r) => { if (!r.ok) throw new Error("Ya no está: se borran a los 7 días."); return r.blob(); })
      .then((x) => { if (!vivo) return; liga = URL.createObjectURL(x); setBlob(x); setSrc(liga); })
      .catch((e) => vivo && setError(e.message || "No se pudo abrir. Revisa tu internet y vuelve a abrirla."));
    const tecla = (e) => e.key === "Escape" && cerrar();
    document.addEventListener("keydown", tecla);
    return () => { vivo = false; document.removeEventListener("keydown", tecla); if (liga) URL.revokeObjectURL(liga); };
  }, [url]);
  const comp = async () => {
    if (!blob) return;
    try { await compartir(new File([blob], b.nombre, { type: blob.type || "image/jpeg" })); }
    catch (e) { aviso(e.message); }
  };
  return (
    <div className="visor" role="dialog" aria-modal="true" aria-label={b.nombre}>
      <div className={"visor-foto" + (grande ? " grande" : "")} onClick={() => src && setGrande((g) => !g)}>
        {src ? <img src={src} alt={b.nombre} /> : <p className="visor-msg">{error || "Abriendo la imagen"}</p>}
      </div>
      {src && <p className="visor-pista">{grande ? "Tócala para ajustarla a la pantalla" : "Tócala para verla de su tamaño"}</p>}
      <div className="visor-botones">
        <button className="btn borde" onClick={cerrar}>Cerrar</button>
        <button className="btn" disabled={!blob} onClick={comp}>Compartir</button>
      </div>
    </div>
  );
}

// En el chat: los permisos que esperan y los avisos con botones que llegaron mientras platicas
export function EnElChat({ desde, activo, ocultar = [] }) {
  const aviso = useAviso();
  const [d, setD] = useState(null);
  const vistos = useRef(new Set());
  const pedir = (cuerpo = {}) => api("/app/inicio", cuerpo).then((x) => { if (x && x.pendientes) setD(x); return x; });
  const hay = d && ((d.permisos || []).length || (d.avisos || []).some((a) => a.t >= desde && (a.botones || []).length));
  useEffect(() => {   // mientras Ónix trabaja (o algo espera tu respuesta), se revisa seguido; si no, nada
    if (!activo && !hay) return;
    pedir().catch(() => null);
    const id = setInterval(() => { if (document.visibilityState === "visible") pedir().catch(() => null); }, 3500);
    return () => clearInterval(id);
  }, [activo, hay]);
  if (!d) return null;
  // los que ya salen en la burbuja de la orden que los pidió no se repiten aquí abajo (el id puede venir «compu~7»)
  const permisos = (d.permisos || []).filter((p) => !ocultar.includes(String(p.id).split("~").pop()));
  const avisos = (d.avisos || []).filter((a) => a.t >= desde && (a.botones || []).length && !vistos.current.has(a.id)).reverse();
  if (!permisos.length && !avisos.length) return null;
  const hacer = async (cuerpo, dicho) => {
    try { const x = await pedir(cuerpo); aviso((x && x.texto) || dicho); } catch (e) { aviso(e.message); }
  };
  return (
    <div className="chat-espera">
      {permisos.map((p) => (
        <div key={"p" + p.id} className="av-fila urgente">
          <div className="av-cuerpo"><div className="t">{p.cabeza || "¿Te parece?"}</div><div className="s multi">{p.texto}</div>
            <div className="av-botones">
              <button className="mini" onClick={() => hacer({ accion: "permiso", id: p.id, ok: false }, "Negado")}>Negar</button>
              <button className="mini lleno" onClick={() => hacer({ accion: "permiso", id: p.id, ok: true }, "Permitido")}>Permitir</button>
            </div></div>
        </div>
      ))}
      {avisos.map((a) => (
        <div key={a.id} className="av-fila">
          <div className="av-cuerpo"><div className="t">{a.titulo}</div><div className="s multi av-texto">{a.texto}</div>
            <Botones filas={a.botones} aviso={aviso} tocar={async (dato) => {
              vistos.current.add(a.id);
              const x = await pedir({ accion: "boton", dato, aviso: a.id });
              aviso((x && x.texto) || "Listo");
            }} /></div>
        </div>
      ))}
    </div>
  );
}

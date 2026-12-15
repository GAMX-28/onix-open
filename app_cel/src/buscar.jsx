// El buscador de toda la app: la píldora «Buscar en Ónix» de Inicio (y del Pin) abre esta capa. Busca en todas las pantallas y
// ajustes (indice.js, con sinónimos: «despertador» encuentra Alarmas, «calorías» encuentra Comida), adentro de cada
// página de Ajustes (la misma lectura que «Buscar en Ajustes»), en Tu vida (notas, fechas, vencimientos, proyectos y
// personas), en los nombres de tus grabaciones y en lo que se dijo en ellas. Si no hay nada, ofrece pedírselo a Ónix.
// Las pantallas y Tu vida salen sin internet (el índice va en la app y Tu vida está guardada en el cel).
//
// Ideas tomadas de (los patrones, no su cara):
// - Ajustes del iPhone: un resultado lleva directo a la fila de adentro y dice en qué página vive.
// - Spotlight: resultados mientras escribes, agrupados, y «buscar en la app» cuando no está entre los primeros.
// - Paleta de comandos (Superhuman, Linear): sinónimos para quien no sabe cómo se llama algo, y lo reciente primero.
// - Apple HIG «Searching»: un solo lugar para encontrar todo, recientes antes de escribir y una forma de borrarlas.
import { useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { api, leer, guardar, mmss, dia, minutos, enTuRed } from "./base.js";
import { Fila, Ico, Cara } from "./ui.jsx";
import { IcoV, useVida } from "./vida.jsx";
import { useAjustes, buscarEnPaginas } from "./ajustes.jsx";
import { INDICE, buscarIndice, porId, normalizar, vida } from "./indice.js";
import "./buscar.css";

const RECIENTES = "onix-buscar-recientes", MAX_RECIENTES = 8;
const GRABS = "onix-buscar-grabs";                 // los nombres de tus grabaciones, para buscarlas sin internet
const MAX = { pantallas: 8, ajustes: 8, cosas: 5, grabs: 5, dichos: 4 };

// lo que existe para esta persona, con las mismas reglas que sus pantallas (cliente, Pin, PC y módulos)
export function contextoDe(a) {
  const cliente = !!(a && a.cliente);
  return { cliente, conPin: !a || a.pin_activo !== false, tienePc: !a || a.tiene_pc !== false, enTuRed,
           mod: (k) => !a || !a.modulos || !a.modulos[k] || a.modulos[k].activo };
}

const icono = (n) => { const I = Ico[n] || IcoV[n] || Ico.hoy; return <I />; };

// ---------------------------------------------------------------- la capa
export function Buscador({ abierto, inicial, cerrar, ir, pedir, campo }) {
  if (!abierto) return null;
  return createPortal(<Abierto inicial={inicial} cerrar={cerrar} ir={ir} pedir={pedir} campo={campo} />, document.body);
}

function Abierto({ inicial, cerrar, ir, pedir, campo }) {
  const [q, setQ] = useState(inicial || "");
  const { a } = useAjustes();
  const { v } = useVida();
  const c = contextoDe(a);
  const [recientes, setRecientes] = useState(() => leer(RECIENTES, []));
  const [grabs, setGrabs] = useState(() => leer(GRABS, null));
  const [dichos, setDichos] = useState(null);
  const qt = q.trim();

  useEffect(() => {
    api("/api/lista").then((d) => {
      const l = ((d && d.grabaciones) || []).map((g) => ({ id: g.id, titulo: g.titulo, materia: g.materia || "", inicio: g.inicio, duracion: g.duracion }));
      setGrabs(l); guardar(GRABS, l.slice(0, 300));
    }).catch(() => {});
    const tecla = (e) => e.key === "Escape" && cerrar();
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  }, []);
  // lo que se dijo en tus grabaciones: la misma búsqueda de la pestaña Grabaciones, con tres letras o más
  useEffect(() => {
    setDichos(null);
    if (qt.length < 3) return;
    const id = setTimeout(async () => {
      try { setDichos((await api("/api/buscar?q=" + encodeURIComponent(qt))).resultados || []); } catch (e) { setDichos([]); }
    }, 320);
    return () => clearTimeout(id);
  }, [qt]);

  const res = useMemo(() => {
    if (!qt) return null;
    const idx = buscarIndice(qt, c);
    const pantallas = idx.filter((e) => e.grupo === "pantallas").slice(0, MAX.pantallas);
    // adentro de las páginas de Ajustes: «modo noche» lleva a esa fila, aunque la página se llame de otra forma
    const paginas = INDICE.filter((e) => e.grupo === "ajustes" && e.ir.pila && e.ir.pila.length === 1 && e.ir.pila[0].que === "ajuste"
      && (!e.si || e.si(c)));
    const dentro = qt.length >= 3 && a ? buscarEnPaginas(qt, a, paginas.map((e) => e.ir.pila[0].id)) : {};
    const directos = idx.filter((e) => e.grupo === "ajustes");
    const extra = [];
    paginas.forEach((e) => (dentro[e.ir.pila[0].id] || []).forEach((t) => {
      if (normalizar(t) === normalizar(e.t) || directos.some((x) => normalizar(x.t) === normalizar(t))) return;
      extra.push({ id: `${e.id}|${t}`, t, s: `${e.donde} › ${e.t}`, ico: e.ico, ir: { tab: "ajustes", pila: [{ ...e.ir.pila[0], resaltar: t }] } });
    }));
    const ajustes = [...directos.map((e) => ({ ...e, s: e.donde })), ...extra].slice(0, MAX.ajustes);

    const palabras = normalizar(qt).split(" ");
    const tiene = (txt) => { const n = normalizar(txt); return palabras.every((w) => n.includes(w)); };
    const cosas = [];
    if (v) {
      (v.notas || []).filter((x) => !x.hecho && tiene(x.texto)).forEach((x) => cosas.push({ id: `nota|${x.id}`, t: x.texto, s: "Nota pendiente", ico: "notas", ir: vida("notas", "Notas") }));
      (v.fechas || []).filter((x) => tiene(x.que)).forEach((x) => cosas.push({ id: `fecha|${x.que}`, t: x.que, s: "Fecha importante", ico: "fechas", ir: vida("fechas", "Fechas importantes") }));
      (v.vencimientos || []).filter((x) => tiene(x.que)).forEach((x) => cosas.push({ id: `vence|${x.que}`, t: x.que, s: "Vencimiento", ico: "vence", ir: vida("vencimientos", "Vencimientos") }));
      (v.proyectos || []).filter((x) => tiene(x.nombre)).forEach((x) => cosas.push({ id: `proy|${x.nombre}`, t: x.nombre, s: "Proyecto en Tu vida", ico: "proyectos", ir: vida("proyectos", "Personas y pendientes") }));
      (v.personas || []).filter((x) => tiene(x.nombre)).forEach((x) => cosas.push({ id: `pers|${x.nombre}`, t: x.nombre, s: "Persona en Tu vida", ico: "conoceme", ir: vida("proyectos", "Personas y pendientes") }));
    }
    const tusGrabs = (grabs || []).filter((g) => tiene(`${g.titulo || ""} ${g.materia}`)).slice(0, MAX.grabs).map((g) => ({
      id: `grab|${g.id}`, t: g.titulo || "Grabación", s: [dia(g.inicio), minutos(g.duracion), g.materia].filter(Boolean).join(" · "), ico: "grab",
      ir: { tab: "grabaciones", pila: [{ que: "detalle", id: g.id, titulo: g.titulo }] } }));
    return { pantallas, ajustes, cosas: cosas.slice(0, MAX.cosas), grabs: tusGrabs };
  }, [qt, a, v, grabs]);

  const dichosFilas = (qt.length >= 3 && dichos ? dichos : []).slice(0, MAX.dichos).map((r, i) => ({
    id: `dicho|${r.grabacion}|${r.inicio}|${i}`, t: r.texto, s: `${r.titulo || "Grabación"} · ${mmss(r.inicio || 0)}`, ico: "grab",
    ir: { tab: "grabaciones", pila: [{ que: "detalle", id: r.grabacion, en: r.inicio, titulo: r.titulo }] } }));

  const anotar = (r) => {
    const k = r.id;
    const guardado = porId(k) ? { k } : { k, t: r.t, s: r.s, ico: r.ico, ir: r.ir };
    const nuevos = [guardado, ...recientes.filter((x) => x.k !== k)].slice(0, MAX_RECIENTES);
    setRecientes(nuevos); guardar(RECIENTES, nuevos);
  };
  const escoger = (r) => { anotar(r); cerrar(); ir(r.ir); };
  const borrarRecientes = () => { setRecientes([]); guardar(RECIENTES, []); };
  const preguntar = () => { cerrar(); pedir(qt); };

  // lo reciente: lo del índice se vuelve a leer (por si cambió su nombre o ya no existe para ti)
  const filasRecientes = recientes.map((x) => {
    const e = porId(x.k);
    if (e) return (!e.si || e.si(c)) ? { ...e, s: e.donde } : null;
    return x.t && x.ir ? { id: x.k, t: x.t, s: x.s, ico: x.ico, ir: x.ir } : null;
  }).filter(Boolean);

  const grupo = (titulo, filas) => filas.length > 0 && (
    <div className="grupo" key={titulo}>
      <div className="cab"><span>{titulo}</span></div>
      <div className="lista">
        {filas.map((r) => <Fila key={r.id} icono={icono(r.ico)} t={r.t} s={r.s} onClick={() => escoger(r)} />)}
      </div>
    </div>
  );
  // nada de la app le queda («pon música para estudiar»): lo primero es pedírselo a Ónix, arriba de lo que se dijo
  const sinApp = !!res && !(res.pantallas.length || res.ajustes.length || res.cosas.length || res.grabs.length);
  const hay = res && (!sinApp || dichosFilas.length);
  const filaOnix = qt && (
    <div className="grupo">
      <div className="lista"><Fila icono={<Cara tam={22} corona={false} />} t="Pedírselo a Ónix" s={`«${qt}»`} onClick={preguntar} /></div>
    </div>
  );
  // al deslizar los resultados se esconde el teclado (como Spotlight), para ver más
  const esconderTeclado = () => { if (document.activeElement === campo.current) campo.current.blur(); };

  return (
    <div className="bz" role="dialog" aria-modal="true" aria-label="Buscar en toda la app">
      <div className="bz-cab">
        <label className="bz-campo">
          <Ico.lupa />
          <input ref={campo} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Buscar en Ónix" aria-label="Buscar en Ónix"
            enterKeyHint="search" autoComplete="off" autoCorrect="off" autoCapitalize="off" spellCheck={false}
            onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} />
          {q && <button type="button" className="borrar" aria-label="Borrar lo que escribiste" onClick={() => { setQ(""); campo.current && campo.current.focus(); }}><Ico.x /></button>}
        </label>
        <button type="button" className="bz-cerrar" onClick={cerrar}>Cerrar</button>
      </div>
      <div className="bz-lista" onTouchMove={esconderTeclado}>
        {!qt ? (filasRecientes.length ? (
          <div className="grupo">
            <div className="cab"><span>Recientes</span><button className="cab-ver" onClick={borrarRecientes}>Borrar</button></div>
            <div className="lista">{filasRecientes.map((r) => <Fila key={r.id} icono={icono(r.ico)} t={r.t} s={r.s} onClick={() => escoger(r)} />)}</div>
          </div>
        ) : <p className="bz-vacio">Escribe lo que buscas: una pantalla, un ajuste, una nota o el nombre de una clase. Por ejemplo despertador, calorías o Wi-Fi. Si no está en la app, se lo puedes pedir a Ónix.</p>) : <>
          {!hay && <p className="bz-nada">No hay nada con «{qt}» en la app.</p>}
          {sinApp && filaOnix}
          {grupo("Pantallas", res.pantallas)}
          {grupo("Ajustes", res.ajustes)}
          {grupo("Tu vida", res.cosas)}
          {grupo("Grabaciones", res.grabs)}
          {grupo("Dónde se dijo", dichosFilas)}
          {!sinApp && filaOnix}
        </>}
      </div>
    </div>
  );
}

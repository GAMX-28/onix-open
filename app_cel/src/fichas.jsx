// Tarjetas de estudio dentro de la app: una ficha de papel que se voltea, deslizas a la derecha si te la sabes
// y a la izquierda si no. Las que no te sabes regresan al final del mazo hasta que salgan todas.
import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { motion, useMotionValue, useTransform, animate, useReducedMotion } from "motion/react";
import { guardar, leer } from "./base.js";

const clave = (x) => (x.frente || "").trim().toLowerCase().slice(0, 80);
const revolver = (l) => { const a = [...l]; for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };

// las tarjetas de la grabación; si no hay, las preguntas del repaso hechas tarjeta (pregunta al frente, respuesta atrás)
export function tarjetasDe(d) {
  const tj = (d.tarjetas || []).filter((x) => x && x.frente).map((x) => ({ frente: x.frente, reverso: x.reverso || "" }));
  if (tj.length) return tj;
  return (d.preguntas || []).filter((q) => q && q.pregunta && (q.opciones || [])[q.correcta] != null)
    .map((q) => ({ frente: q.pregunta, reverso: q.opciones[q.correcta], nota: q.explicacion || "" }));
}

// lo que ya te sabes se queda en este cel (unos bytes por grabación)
const llave = (gid) => "onix-fichas-" + gid;
export function sabidas(gid) { return new Set(leer(llave(gid), [])); }

// El mazo en la pestaña Repaso: se ve como fichas apiladas y lleva al modo estudio
export function Mazo({ gid, d, titulo }) {
  const todas = useMemo(() => tarjetasDe(d), [d]);
  const [abierto, setAbierto] = useState(null);
  const [ya, setYa] = useState(() => sabidas(gid));
  useEffect(() => { if (!abierto) setYa(sabidas(gid)); }, [abierto, gid]);
  if (!todas.length) return null;
  const faltan = todas.filter((x) => !ya.has(clave(x)));
  const sabe = todas.length - faltan.length;
  return (
    <div className="mazo">
      <button className="mazo-pila" onClick={() => setAbierto(faltan.length ? "faltan" : "todas")} aria-label="Estudiar las tarjetas">
        <span className="mp-atras2" /><span className="mp-atras" />
        <span className="mp-ficha">
          <span className="mp-frente">{(faltan[0] || todas[0]).frente}</span>
          <span className="mp-pie">Toca para estudiar</span>
        </span>
      </button>
      <div className="mazo-info">
        <div>
          <div className="mi-t">{todas.length} tarjeta{todas.length !== 1 ? "s" : ""}</div>
          <div className="mi-s">{sabe === 0 ? "Todavía no estudias estas" : sabe === todas.length ? "Ya te las sabes todas" : `Te sabes ${sabe}, te faltan ${faltan.length}`}</div>
        </div>
        {sabe > 0 && sabe < todas.length && <button className="mini" onClick={() => setAbierto("todas")}>Todas</button>}
      </div>
      {sabe > 0 && <div className="mazo-barra"><span style={{ width: `${(sabe / todas.length) * 100}%` }} /></div>}
      {abierto && <Estudio gid={gid} titulo={titulo} todas={todas} solo={abierto === "faltan" ? faltan : todas} cerrar={() => setAbierto(null)} />}
    </div>
  );
}

function Estudio({ gid, titulo, todas, solo, cerrar }) {
  const quieto = useReducedMotion();
  const [fila, setFila] = useState(() => solo.map((x, i) => ({ ...x, n: i })));
  const total = useRef(solo.length);
  const [vista, setVista] = useState(false);
  const [hechas, setHechas] = useState(0);        // las que salieron del mazo (te las supiste)
  const [fallos, setFallos] = useState([]);        // las que pediste otra vez, aunque luego te las supieras
  const [ronda, setRonda] = useState(0);
  const x = useMotionValue(0);
  const giro = useTransform(x, [-220, 0, 220], [-9, 0, 9]);
  const siSe = useTransform(x, [20, 110], [0, 1]), noSe = useTransform(x, [-110, -20], [1, 0]);
  const actual = fila[0];

  useEffect(() => {                                // que no se mueva lo de atrás mientras estudias
    const antes = document.body.style.overflow; document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = antes; };
  }, []);
  useEffect(() => {
    const tecla = (e) => {
      if (e.key === "Escape") cerrar();
      else if (e.key === " " || e.key === "Enter") { e.preventDefault(); setVista((v) => !v); }
      else if (e.key === "ArrowRight" && vista) responder(true);
      else if (e.key === "ArrowLeft" && vista) responder(false);
    };
    window.addEventListener("keydown", tecla); return () => window.removeEventListener("keydown", tecla);
  });

  const marcar = (t, se) => {
    const s = sabidas(gid); se ? s.add(clave(t)) : s.delete(clave(t)); guardar(llave(gid), [...s].slice(-500));
  };
  const responder = (se, desdeArrastre) => {
    if (!actual) return;
    const fuera = se ? 520 : -520;
    const seguir = () => {
      marcar(actual, se);
      if (se) setHechas((h) => h + 1);
      else setFallos((f) => (f.some((y) => y.n === actual.n) ? f : [...f, actual]));
      setFila((f) => { const [a, ...r] = f; if (se) return r; const pos = Math.min(r.length, 3); return [...r.slice(0, pos), a, ...r.slice(pos)]; });
      setVista(false); x.set(0);
    };
    if (quieto) return seguir();
    animate(x, fuera, { duration: desdeArrastre ? 0.18 : 0.26, ease: [0.3, 0.7, 0.4, 1] }).then(seguir);
  };
  const otraVez = (lista) => {
    total.current = lista.length; setFila(revolver(lista).map((y, i) => ({ ...y, n: i })));
    setHechas(0); setFallos([]); setVista(false); setRonda((r) => r + 1); x.set(0);
  };

  const fin = !actual;
  const avance = total.current ? hechas / total.current : 0;
  const cuerpo = (
    <div className="fichas-velo" role="dialog" aria-label="Estudiar tarjetas">
      <div className="fv-arriba">
        <button className="fv-listo" onClick={cerrar}>Listo</button>
        <div className="fv-tit">{titulo}</div>
        <div className="fv-cuenta">{fin ? total.current : Math.min(hechas + 1, total.current)}/{total.current}</div>
      </div>
      <div className="fv-progreso"><motion.span animate={{ scaleX: avance }} transition={{ duration: quieto ? 0 : 0.35 }} /></div>

      <div className="fv-mesa">
        {fin ? (
          <motion.div key={"fin" + ronda} className="fv-ficha fin" initial={quieto ? false : { opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}>
            <div className="fv-cara">
              <div className="fv-grande">{fallos.length ? `Te supiste ${total.current - fallos.length} de ${total.current} a la primera` : `Te las supiste todas a la primera`}</div>
              <div className="fv-chico">{fallos.length ? `Las ${fallos.length === 1 ? "que te costó" : fallos.length + " que te costaron"} ya quedaron, pero repasarlas otra vez ayuda a que no se te olviden.` : "Ya quedaron guardadas como sabidas en este dispositivo."}</div>
            </div>
          </motion.div>
        ) : (
          <>
            {fila[1] && <div className="fv-ficha detras" aria-hidden="true" />}
              <motion.div key={actual.n + "-" + ronda + "-" + fila.length} className="fv-ficha"
                style={{ x, rotate: giro }} drag={vista ? "x" : false} dragElastic={0.9} dragMomentum={false}
                dragConstraints={{ left: 0, right: 0 }}
                onDragEnd={(e, i) => { if (i.offset.x > 110 || i.velocity.x > 600) responder(true, true); else if (i.offset.x < -110 || i.velocity.x < -600) responder(false, true); }}
                initial={quieto ? false : { opacity: 0, scale: 0.97, y: 8 }} animate={{ opacity: 1, scale: 1, y: 0 }}
                transition={{ duration: 0.22 }}>
                <motion.button className="fv-volteo" onClick={() => setVista((v) => !v)} aria-label={vista ? "Ver la pregunta" : "Ver la respuesta"}
                  animate={{ rotateY: vista ? 180 : 0 }} transition={{ duration: quieto ? 0 : 0.42, ease: [0.4, 0.1, 0.2, 1] }}>
                  <div className="fv-cara fv-anverso">
                    <div className="fv-grande">{actual.frente}</div>
                  </div>
                  <div className="fv-cara fv-reves">
                    <div className="fv-pregunta">{actual.frente}</div>
                    <div className="fv-respuesta">{actual.reverso}</div>
                    {actual.nota && <div className="fv-chico">{actual.nota}</div>}
                  </div>
                </motion.button>
                <motion.div className="fv-sello si" style={{ opacity: siSe }}>Me la sé</motion.div>
                <motion.div className="fv-sello no" style={{ opacity: noSe }}>Otra vez</motion.div>
              </motion.div>
          </>
        )}
      </div>

      <div className="fv-abajo">
        {fin ? (
          <>
            {fallos.length > 0 && <button className="btn" onClick={() => otraVez(fallos)}>Repasar las {fallos.length === 1 ? "que te costó" : fallos.length + " que te costaron"}</button>}
            <button className={"btn" + (fallos.length ? " borde" : "")} onClick={() => otraVez(todas)}>Empezar de nuevo con todas</button>
          </>
        ) : vista ? (
          <div className="fv-dos">
            <button className="btn borde" onClick={() => responder(false)}>Otra vez</button>
            <button className="btn" onClick={() => responder(true)}>Me la sé</button>
          </div>
        ) : (
          <div className="fv-pista">Toca la tarjeta para ver la respuesta</div>
        )}
      </div>
    </div>
  );
  return createPortal(cuerpo, document.body);
}

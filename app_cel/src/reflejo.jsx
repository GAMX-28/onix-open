// Tu reflejo (Actividad y uso › Tu reflejo): un resumen de cómo usas Ónix que se arma cuando lo pides («Ver mi
// reflejo») y se guarda en tu nube con su fecha. Todo lo decide la nube (nube/reflejo.py): qué cuenta, qué se puede
// enseñar y qué no (nada del modo privado; salud y dinero solo como tema; nada de texto de correos ni mensajes).
// Aquí solo se dibuja. La idea sale de leer cómo lo resuelven Claude Reflect, Tiempo en pantalla y otras
// (docs/INGENIERIA_INVERSA_USO.md). Abajo vive también el Recordatorio de pausa (AvisoPausa).
import { useEffect, useRef, useState } from "react";
import { api, guardar, leer } from "./base.js";
import { Ico } from "./ui.jsx";
import { Canales, Columnas } from "./analisis.jsx";
import { useAjustes } from "./ajustes.jsx";
import * as P from "./pausa.js";
import "./reflejo.css";

export const PERIODOS = [["Este mes", "mes"], ["Mes pasado", "mes_pasado"], ["3 meses", "3m"], ["6 meses", "6m"], ["12 meses", "12m"]];
const EN = { mes: "este mes", mes_pasado: "el mes pasado", "3m": "los últimos 3 meses", "6m": "los últimos 6 meses", "12m": "los últimos 12 meses" };
const ANTES = { mes: "a estas alturas del mes pasado", mes_pasado: "el mes anterior", "3m": "los 3 meses anteriores",
  "6m": "los 6 meses anteriores", "12m": "los 12 meses anteriores" };
const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
const num = (n) => Number(n || 0).toLocaleString("es-MX");
const plural = (n, uno, varios) => `${num(n)} ${n === 1 ? uno : varios}`;
const hora12 = (h) => (h == null ? "–" : `${h % 12 || 12} ${h < 12 ? "am" : "pm"}`);
const fecha = (iso) => { const [a, m, d] = iso.split("-").map(Number); return new Date(a, m - 1, d); };
const cuando = (t) => new Date(t * 1000).toLocaleString("es-MX", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }).replace(/\./g, "");

// la comparación contra el tramo anterior, sin juicio: más, menos o parecido. Con pocas órdenes no se compara.
export function comparacion(total, antes, periodo) {
  if (!antes || !antes.total || antes.total < 5) return "";
  const d = total - antes.total;
  if (Math.abs(d) <= Math.max(2, antes.total * 0.05)) return `Parecido a ${ANTES[periodo]}`;
  return `${num(Math.abs(d))} ${d > 0 ? "más" : "menos"} que ${ANTES[periodo]}`;
}

function etiquetaSerie(paso) {
  return (f) => (paso === "mes" ? MESES[f.d.getMonth()] : `${f.d.getDate()} ${MESES[f.d.getMonth()]}`);
}
function tipSerie(paso) {
  const et = etiquetaSerie(paso);
  return (f) => `${paso === "semana" ? "Semana del " : ""}${et(f)} · ${plural(f.a, "orden", "órdenes")}`;
}

function Temas({ temas }) {
  if (temas.solo_personales) return <div className="an-vacio rf-vacio">En este periodo casi todo fue de temas personales. Esos no se desglosan aquí.</div>;
  if (!temas.filas.length) return <div className="an-vacio rf-vacio">Todavía no hay suficiente para agrupar por tema.</div>;
  const max = Math.max(...temas.filas.map((f) => f.pct || 0), 1);
  return temas.filas.map((f, k) => (
    <div key={f.id} className="an-canal" style={k ? { borderTop: "1px solid var(--linea)" } : null}>
      <div className="an-canal-a"><span style={{ flex: 1 }}>{f.nombre}</span>
        {f.sensible ? <span className="mono">sin detalle</span> : <span className="an-num">{f.pct}%</span>}</div>
      {!f.sensible && <div className="an-riel"><div style={{ width: `${((100 * f.pct) / max).toFixed(1)}%` }} /></div>}
    </div>
  ));
}

function Observacion({ t, ejemplo, titulo, que }) {
  return (
    <div className="rf-obs">
      {titulo && <div className="rf-obs-cab"><b>{titulo}</b><span>{que}</span></div>}
      <div className="rf-obs-t">{t}</div>
      {ejemplo && <div className="rf-obs-ej">{ejemplo}</div>}
    </div>
  );
}

const PRIVACIDAD = ["Lo del modo privado no entra.", "Salud y dinero salen solo como tema, sin detalle.",
  "De tus correos y mensajes no sale ningún texto.", "Se guarda en tu nube y no se usa para nada más."];

export function Reflejo({ atras, abrir, pedir }) {
  const [periodo, setPeriodo] = useState(() => leer("onix-reflejo-periodo", "mes"));
  const [d, setD] = useState(null);                 // { reflejo, ordenes } de este periodo
  const [estado, setEstado] = useState("cargando"); // cargando · listo · generando
  const [error, setError] = useState("");
  const { a } = useAjustes();
  const pide = useRef(0);
  const cuerpo = (accion) => ({ accion, periodo, desfase: new Date().getTimezoneOffset(),
    ajustes: { silencio_activo: !!(a && a.silencio_activo), pausa_activa: !!(a && a.pausa_activa) } });
  useEffect(() => {
    const n = ++pide.current;
    setEstado("cargando"); setError(""); guardar("onix-reflejo-periodo", periodo);
    api("/app/reflejo", cuerpo("ver")).then((r) => { if (n === pide.current) { setD(r); setEstado("listo"); } })
      .catch((e) => { if (n === pide.current) { setD(null); setError(e.message || "No se pudo leer tu reflejo"); setEstado("listo"); } });
  }, [periodo]);
  const generar = async () => {
    const n = ++pide.current;
    setEstado("generando"); setError("");
    try { const r = await api("/app/reflejo", cuerpo("generar")); if (n === pide.current) setD(r); }
    catch (e) { if (n === pide.current) { setError(e.message || "No se pudo armar"); if (e.datos && e.datos.reflejo) setD((x) => ({ ...(x || {}), reflejo: e.datos.reflejo })); } }
    if (n === pide.current) setEstado("listo");
  };
  const ir = (dest) => (dest.ajuste ? abrir({ que: "ajuste", id: dest.ajuste, titulo: dest.titulo, de: "Tu reflejo" }) : abrir({ que: dest.que }));
  const platicar = (q) => pedir(`Quiero platicar esta pregunta de mi reflejo de uso: «${q}». Hazme una o dos preguntas para pensarla, sin contestarla por mí.`, null, q);

  const r = d && d.reflejo, c = r && r.cifras;
  const vacio = estado === "listo" && d && !d.ordenes && !(c && c.total);
  return (
    <div className="pantalla panel-pant analisis reflejo">
      <div className="panel-barra"><button className="atras" onClick={atras}><Ico.chevI /><span>Atrás</span></button><span className="t">Tu reflejo</span></div>
      <div className="an-desliza">
        <div className="an-sel rf-sel" role="group" aria-label="Periodo">{PERIODOS.map(([t, v]) =>
          <button key={v} aria-pressed={periodo === v} onClick={() => setPeriodo(v)}>{t}</button>)}</div>

        {estado === "cargando" && <div className="rf-espera" aria-live="polite">Buscando tu reflejo de {EN[periodo]}</div>}
        {estado === "generando" && (
          <section className="an-bloque rf-arma" aria-live="polite">
            <div className="rf-puntos" aria-hidden="true"><i /><i /><i /></div>
            <h2>Armando tu reflejo</h2>
            <p>Cuenta tus órdenes de {EN[periodo]} y escribe lo que se nota. Puede tardar hasta un minuto.</p>
          </section>
        )}
        {error && estado === "listo" && <div className="rf-error" role="alert">{error}</div>}

        {estado === "listo" && vacio && (
          <section className="an-bloque rf-entrada">
            <div className="rf-cero">0</div>
            <h2>Sin órdenes en {EN[periodo]}</h2>
            <p>El reflejo sale de lo que le pides a Ónix. Háblale unos días por el Pin, el cel o tu compu y vuelve: aquí va a estar qué le dejas, a qué hora y cómo se lo pides.</p>
            {periodo !== "12m" && <button className="btn borde" onClick={() => setPeriodo("12m")}>Ver 12 meses</button>}
          </section>
        )}

        {estado === "listo" && !vacio && !r && d && (
          <section className="an-bloque rf-entrada">
            <div className="mono">Órdenes en {EN[periodo]}</div>
            <div className="an-cifra">{num(d.ordenes)}</div>
            <p>Tu reflejo junta qué le dejas a Ónix, cuándo y cómo se lo pides, y te deja una pregunta para pensarlo. Se arma cuando lo pides y se guarda en tu nube.</p>
            <button className="btn" onClick={generar}>Ver mi reflejo</button>
            <ul className="rf-priv">{PRIVACIDAD.map((x) => <li key={x}>{x}</li>)}</ul>
          </section>
        )}

        {estado === "listo" && r && c && !vacio && <>
          <section className="an-principal rf-principal">
            <div className="mono">Órdenes en {EN[periodo]}</div>
            <div className="an-cifra">{num(c.total)}</div>
            {comparacion(c.total, r.antes, periodo) && <div className="rf-compara">{comparacion(c.total, r.antes, periodo)}</div>}
          </section>
          <section className="an-bloque">
            <div className="an-cab"><h2>Tu actividad</h2><span className="mono">{c.paso === "dia" ? "por día" : c.paso === "semana" ? "por semana" : "por mes"}</span></div>
            <Columnas filas={c.serie.map((x) => ({ d: fecha(x.d), a: x.n, b: 0 }))} etiqueta={etiquetaSerie(c.paso)} tip={tipSerie(c.paso)}
              aria="Órdenes en el periodo" vacio="Sin órdenes en este periodo." />
            <div className="an-datos rf-datos">
              <div className="an-dato"><div className="mono">Días activos</div><div className="v">{c.dias_activos}<small>de {c.dias_periodo}</small></div></div>
              <div className="an-dato"><div className="mono">Hora pico</div><div className="v">{hora12(c.hora_pico)}</div></div>
              <div className="an-dato"><div className="mono">Día más activo</div><div className="v rf-dia">{c.dia_mas_activo || "–"}</div></div>
              <div className="an-dato"><div className="mono">Racha más larga</div><div className="v">{c.racha}<small>{c.racha === 1 ? "día" : "días"}</small></div></div>
            </div>
          </section>
          <section className="an-bloque"><div className="an-cab"><h2>Por dónde le hablas</h2></div><Canales filas={c.canales} /></section>
          <section className="an-bloque"><div className="an-cab"><h2>Lo que le delegas</h2><span className="mono">por tipo</span></div><Temas temas={r.temas} /></section>
          {r.se_nota.length > 0 && <section className="an-bloque">
            <div className="an-cab"><h2>Lo que se nota</h2></div>
            {r.se_nota.map((o, i) => <Observacion key={i} {...o} />)}
          </section>}
          {r.cuatro_d.length > 0 && <section className="an-bloque">
            <div className="an-cab"><h2>Cómo trabajas con Ónix</h2></div>
            {r.cuatro_d.map((o) => <Observacion key={o.id} titulo={o.nombre} que={o.que} t={o.t} ejemplo={o.ejemplo} />)}
            <div className="rf-credito">Son observaciones, no calificaciones. Siguen el marco 4D de AI Fluency de Anthropic: Delegación, Descripción, Discernimiento y Diligencia.</div>
          </section>}
          {r.sugerencias.length > 0 && <section className="an-bloque">
            <div className="an-cab"><h2>Para probar</h2></div>
            {r.sugerencias.map((s) => (
              <div key={s.id} className="rf-sug">
                <div className="rf-obs-t">{s.t}</div>
                <div className="rf-obs-ej">{s.s}</div>
                <button className="mini" onClick={() => ir(s.ir)}>{s.boton}</button>
              </div>))}
          </section>}
          <section className="an-bloque rf-pregunta">
            <div className="mono">Para pensarlo</div>
            <blockquote>{r.pregunta}</blockquote>
            <button className="btn borde" onClick={() => platicar(r.pregunta)}>Platicarlo con Ónix</button>
          </section>
          <section className="rf-pie">
            <p>Generado el {cuando(r.generado)}. Puede tener imprecisiones: sale de cuentas{r.fuente !== "reglas" ? " y de un modelo que solo ve números y pedacitos de tus órdenes" : ""}.</p>
            <ul className="rf-priv">{PRIVACIDAD.map((x) => <li key={x}>{x}</li>)}</ul>
            <button className="btn borde" onClick={generar}>Volver a generar</button>
            <button className="btn texto" onClick={() => abrir({ que: "ajuste", id: "enfoque", titulo: "Tiempo y enfoque", de: "Tu reflejo" })}>Tiempo y enfoque</button>
          </section>
        </>}
      </div>
      <div className="orilla-regreso" aria-hidden="true" />
    </div>
  );
}

// ---------------------------------------------------------------- Recordatorio de pausa
// Un aviso arriba, chico, cuando llevas un rato largo con la app a la vista o muchas órdenes en una hora. Se quita con
// un toque y no tapa nada: la app se sigue usando igual con el aviso puesto. La cuenta vive en pausa.js.
export function AvisoPausa() {
  const { a } = useAjustes();
  const [aviso, setAviso] = useState(null);
  const est = useRef(leer("onix-pausa", null));
  const escribir = (e) => { est.current = e; guardar("onix-pausa", e); };
  useEffect(() => {
    if (!a || !a.pausa_activa) { setAviso(null); return; }
    const revisar = () => {
      if (document.hidden) return;
      const e = P.latido(est.current, Date.now()); escribir(e);
      setAviso(P.toca(e, a, Date.now()));
    };
    const alMandar = () => { escribir(P.orden(est.current, Date.now())); revisar(); };
    revisar();
    const t = setInterval(revisar, 30000);
    document.addEventListener("visibilitychange", revisar);
    document.addEventListener("onix-orden", alMandar);
    return () => { clearInterval(t); document.removeEventListener("visibilitychange", revisar); document.removeEventListener("onix-orden", alMandar); };
  }, [a && a.pausa_activa, a && a.pausa_minutos, a && a.pausa_ordenes]);
  if (!aviso) return null;
  const va = () => { escribir(P.descartar(est.current, Date.now())); setAviso(null); };
  const hoyNo = () => { escribir(P.hoyNo(est.current, Date.now())); setAviso(null); };
  return (
    <div className="pausa-aviso" role="status">
      <div className="pausa-txt"><b>{aviso.texto}</b><span>Buen momento para una pausa.</span></div>
      <button className="mini" onClick={hoyNo}>Hoy ya no</button>
      <button className="mini lleno" onClick={va}>Va</button>
    </div>
  );
}

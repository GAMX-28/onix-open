// Análisis: el mismo panel de siempre (Resumen e iPhone, el dial, las columnas por día, de dónde llegan, el Pin y
// las últimas órdenes), pero dibujado aquí en la app. Antes era nube/panel.html dentro de un marco, y en el iPhone
// el marco salía en blanco y se comía el gesto de regresar. Mismos cálculos que el panel.
import { useEffect, useRef, useState } from "react";
import { api } from "./base.js";
import { Ico } from "./ui.jsx";
import { Medidor, usoClaude } from "./pantallas.jsx";

const ORIGEN = { voz: "Voz", pin: "Pin", cel: "App", teclado: "Teclado", iphone: "iPhone", app: "App", telegram: "Telegram" };
const ORIGEN_LARGO = { voz: "Voz en la PC", pin: "Pin", cel: "App del cel", teclado: "Teclado", iphone: "iPhone", app: "App del iPhone",
  telegram: "Telegram" };
const QUIEN = { rapido: "Sin Claude", claude: "Claude", ignorado: "Ignorada", cancelado: "Cancelada" };
const seg = (ms) => (ms == null ? "–" : ms < 60000 ? (ms / 1000).toFixed(1) : String(Math.round(ms / 60000)));
const unidad = (ms) => (ms == null ? "" : ms < 60000 ? "s" : "min");
const mediana = (xs) => { xs = xs.filter((x) => x != null).sort((a, b) => a - b); if (!xs.length) return null; const m = xs.length >> 1; return xs.length % 2 ? xs[m] : (xs[m - 1] + xs[m]) / 2; };
const diaClave = (t) => { const d = new Date(t * 1000); return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`; };
const diaEt = (d) => d.toLocaleDateString("es-MX", { day: "numeric", month: "short" }).replace(".", "");
const horaEt = (t) => new Date(t * 1000).toLocaleTimeString("es-MX", { hour: "2-digit", minute: "2-digit", hour12: false });
const fechaHora = (t) => `${diaEt(new Date(t * 1000))} ${horaEt(t)}`;
const Valor = ({ ms }) => <>{seg(ms)}{ms != null && <small>{unidad(ms)}</small>}</>;

// el dial: la carátula del Pin, 60 muescas; las encendidas son el % sin Claude. Ojos abiertos si tu PC está en línea.
function Dial({ pct, despierto }) {
  const c = 110, encendidas = pct == null ? 0 : Math.round((pct * 60) / 100);
  return (
    <svg className="an-dial" viewBox="0 0 220 220" role="img" aria-label={pct == null ? "Sin datos" : `${pct} por ciento sin Claude`}>
      <circle cx={c} cy={c} r={109} fill="var(--hoja)" stroke="var(--linea)" strokeWidth={1} />
      {Array.from({ length: 60 }).map((_, i) => {
        const a = (i / 60) * Math.PI * 2 - Math.PI / 2, largo = i % 5 === 0 ? 11 : 6, r1 = 98, r2 = r1 - largo;
        return <line key={i} x1={c + r1 * Math.cos(a)} y1={c + r1 * Math.sin(a)} x2={c + r2 * Math.cos(a)} y2={c + r2 * Math.sin(a)}
          stroke={i < encendidas ? "var(--acento)" : "var(--linea)"} strokeWidth={i % 5 === 0 ? 2 : 1.5} strokeLinecap="round" />;
      })}
      {[c - 22, c + 22].map((x) => despierto ? <circle key={x} cx={x} cy={c - 6} r={8} fill="var(--acento)" />
        : <rect key={x} x={x - 8} y={c - 7} width={16} height={2.5} rx={1.25} fill="var(--tinta-3)" />)}
      <text x={c} y={c + 40} textAnchor="middle" fontSize={11} fill="var(--tinta-2)">{pct == null ? "Sin datos" : `${pct}% sin Claude`}</text>
    </svg>
  );
}

function useAncho() {
  const ref = useRef(null);
  const [w, setW] = useState(340);
  useEffect(() => {
    const medir = () => ref.current && setW(Math.max(200, ref.current.clientWidth));
    medir(); const ro = new ResizeObserver(medir); if (ref.current) ro.observe(ref.current);
    return () => ro.disconnect();
  }, []);
  return [ref, w];
}

// columnas apiladas: abajo sin Claude, arriba con Claude. Tu reflejo (reflejo.jsx) usa la misma gráfica con una sola
// serie, por día, semana o mes: por eso la etiqueta de abajo y el renglón del dedo se pueden cambiar.
export function Columnas({ filas, etiqueta = (f) => diaEt(f.d), tip = (f) => `${diaEt(f.d)} · ${f.a} sin Claude · ${f.b} con Claude`,
  aria = "Órdenes por día", vacio = "Todavía no hay órdenes en este periodo. Háblale a Ónix y aparecen aquí." }) {
  const [ref, W] = useAncho();
  const [sel, setSel] = useState(null);
  if (!filas.some((f) => f.a + f.b)) return <div ref={ref} className="an-vacio">{vacio}</div>;
  const H = 210, m = { t: 14, r: 0, b: 24, l: 28 };
  const max = Math.max(...filas.map((f) => f.a + f.b));
  const paso = max <= 5 ? 1 : max <= 10 ? 2 : max <= 25 ? 5 : max <= 50 ? 10 : Math.ceil(max / 50) * 10;
  const tope = Math.ceil(max / paso) * paso;
  const y = (v) => m.t + (H - m.t - m.b) * (1 - v / tope);
  const banda = (W - m.l - m.r) / filas.length, ancho = Math.min(22, banda * 0.56);
  const cadaEt = Math.ceil(filas.length / Math.max(1, Math.floor((W - m.l) / 56)));
  const tramo = (x, y0, y1, redondo) => {
    const h = y0 - y1; if (h <= 0) return null;
    const r = redondo ? Math.min(3, h / 2) : 0;
    return `M${x},${y0}V${y1 + r}${r ? `Q${x},${y1} ${x + r},${y1}` : ""}H${x + ancho - r}${r ? `Q${x + ancho},${y1} ${x + ancho},${y1 + r}` : ""}V${y0}Z`;
  };
  const lineas = []; for (let v = 0; v <= tope; v += paso) lineas.push(v);
  const f = sel != null ? filas[sel] : null;
  return (
    <div ref={ref}>
      <svg viewBox={`0 0 ${W} ${H}`} height={H} role="img" aria-label={aria} onPointerLeave={() => setSel(null)}>
        {lineas.map((v) => <g key={v}><line x1={m.l} x2={W - m.r} y1={y(v)} y2={y(v)} stroke="var(--linea)" strokeWidth={1} opacity={v ? 0.55 : 1} />
          <text x={0} y={y(v) + 3.5}>{v}</text></g>)}
        {filas.map((f, i) => {
          const cx = m.l + banda * (i + 0.5), x = cx - ancho / 2, yA = y(f.a), yT = y(f.a + f.b);
          const a = tramo(x, y(0), yA, !f.b), b = f.b ? tramo(x, f.a ? yA - 2 : y(0), yT, true) : null;
          return (
            <g key={i} opacity={sel != null && sel !== i ? 0.8 : 1} onPointerDown={() => setSel(i)} onPointerEnter={() => setSel(i)}>
              <rect x={cx - banda / 2} y={m.t} width={banda} height={H - m.t - m.b} fill="transparent" />
              {a && <path d={a} fill="var(--tinta)" />}
              {b && <path d={b} fill="var(--tinta-3)" />}
              {f.a + f.b === max && <text x={cx} y={yT - 7} textAnchor="middle" style={{ fill: "var(--tinta)" }}>{max}</text>}
              {i % cadaEt === 0 && <text x={cx} y={H - 6} textAnchor="middle">{etiqueta(f)}</text>}
            </g>
          );
        })}
      </svg>
      <div className="an-tip mono" aria-live="polite">{f ? tip(f) : " "}</div>
    </div>
  );
}

// línea fina para el Pin (voz y Wi-Fi)
function Linea({ puntos, unidadTxt, vacio, rangoFijo }) {
  const [ref, W] = useAncho();
  if (!puntos.length) return <div ref={ref} className="an-vacio">{vacio}</div>;
  const H = 166, m = { t: 22, r: 0, b: 22, l: 30 };
  const ys = puntos.map((p) => p.v);
  let lo = Math.min(...ys), hi = Math.max(...ys);
  if (rangoFijo) { lo = Math.min(lo, rangoFijo[0]); hi = Math.max(hi, rangoFijo[1]); }
  lo = Math.floor((lo - 2) / 10) * 10; hi = Math.ceil((hi + 2) / 10) * 10;
  const t0 = puntos[0].t, t1 = puntos[puntos.length - 1].t;
  const x = (t) => m.l + (W - m.l - m.r) * (t1 === t0 ? 0.5 : (t - t0) / (t1 - t0));
  const y = (v) => m.t + (H - m.t - m.b) * (1 - (v - lo) / (hi - lo));
  const paso = hi - lo <= 30 ? 10 : 20;
  const marcas = []; for (let v = lo; v <= hi; v += paso) marcas.push(v);
  const ult = puntos[puntos.length - 1];
  return (
    <div ref={ref}>
      <svg viewBox={`0 0 ${W} ${H}`} height={H} role="img" aria-label={`${puntos.length} mediciones`}>
        {marcas.map((v) => <g key={v}><line x1={m.l} x2={W - m.r} y1={y(v)} y2={y(v)} stroke="var(--linea)" strokeWidth={1} opacity={0.55} />
          <text x={0} y={y(v) + 3.5}>{v}</text></g>)}
        <text x={m.l} y={H - 4}>{fechaHora(t0)}</text>
        <text x={W - m.r} y={H - 4} textAnchor="end">{fechaHora(t1)}</text>
        {puntos.length > 1 && <path d={puntos.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)},${y(p.v).toFixed(1)}`).join("")}
          fill="none" stroke="var(--tinta)" strokeWidth={1.5} strokeLinejoin="round" strokeLinecap="round" />}
        <circle cx={x(ult.t)} cy={y(ult.v)} r={4} fill="var(--tinta)" stroke="var(--fondo)" strokeWidth={2} />
        <text x={W - m.r} y={4} textAnchor="end" style={{ fill: "var(--tinta)" }}>{`Última ${ult.v} ${unidadTxt}`}</text>
      </svg>
    </div>
  );
}

export function Canales({ filas }) {
  if (!filas.length) return <div className="an-vacio">Sin órdenes todavía.</div>;
  const total = filas.reduce((s, f) => s + f.v, 0), max = Math.max(...filas.map((f) => f.v));
  return filas.map((f, k) => (
    <div key={f.n} className="an-canal" style={k ? { borderTop: "1px solid var(--linea)" } : null}>
      <div className="an-canal-a"><span style={{ flex: 1 }}>{f.n}</span><span className="an-num">{f.v}</span>
        <span className="mono" style={{ width: 40, textAlign: "right" }}>{Math.round((100 * f.v) / total)}%</span></div>
      <div className="an-riel"><div style={{ width: `${((100 * f.v) / max).toFixed(1)}%` }} /></div>
    </div>
  ));
}

// contra el tramo anterior del mismo largo, sin juicio: «12 más que los 7 días anteriores». Con casi nada no compara.
export function contraAntes(total, antes, dias) {
  if (antes < 3) return "";
  const que = dias === 1 ? "ayer a esta hora" : `los ${dias} días anteriores`, d = total - antes;
  if (Math.abs(d) <= Math.max(1, antes * 0.05)) return `Parecido a ${que}`;
  return `${Math.abs(d).toLocaleString("es-MX")} ${d > 0 ? "más" : "menos"} que ${que}`;
}

export function Analisis({ atras, abrir }) {
  const [vista, setVista] = useState("resumen");
  const [dias, setDias] = useState(7);
  const [datos, setDatos] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [tabla, setTabla] = useState(false);
  const pide = useRef(0);
  const cargar = async (atenuar) => {
    const n = ++pide.current;                       // si cambias de periodo rápido, solo cuenta la última respuesta
    if (atenuar) setCargando(true);
    // el doble de días: la mitad de atrás es solo para comparar contra el tramo anterior
    try { const d = await api(`/api/datos?dias=${dias * 2}`); if (n === pide.current) setDatos({ ...d, de: dias }); }
    catch (e) { /* sin red: se queda lo último */ }
    if (n === pide.current) setCargando(false);
  };
  useEffect(() => { cargar(true); const t = setInterval(() => !document.hidden && cargar(false), 10000); return () => clearInterval(t); }, [dias]);

  const ahora = datos ? datos.ahora : Date.now() / 1000;
  const pc = datos && datos.latidos ? datos.latidos.pc : null;
  const enLinea = !!pc && ahora - pc.t < 60;
  const todos = datos && datos.de === dias ? datos.eventos || [] : [];
  const corte = ahora - dias * 86400;
  const ev = todos.filter((e) => e.t >= corte);
  const atendida = (e) => e.via === "rapido" || e.via === "claude";
  const validas = ev.filter(atendida);
  const antes = todos.filter((e) => e.t < corte && atendida(e)).length;
  const compara = datos ? contraAntes(validas.length, antes, dias) : "";
  const sin = validas.filter((e) => e.via === "rapido"), con = validas.filter((e) => e.via === "claude");
  const pct = validas.length ? Math.round((100 * sin.length) / validas.length) : null;
  const porDia = new Map();
  for (let i = dias - 1; i >= 0; i--) { const d = new Date((ahora - i * 86400) * 1000); porDia.set(diaClave(d / 1000), { d, a: 0, b: 0 }); }
  for (const e of validas) { const f = porDia.get(diaClave(e.t)); if (f) f[e.via === "rapido" ? "a" : "b"]++; }
  const filasDia = [...porDia.values()];
  const conteo = {}; for (const e of validas) conteo[e.origen] = (conteo[e.origen] || 0) + 1;
  const origenes = Object.entries(conteo).sort((a, b) => b[1] - a[1]).map(([k, v]) => ({ n: ORIGEN_LARGO[k] || k, v }));
  const delPin = ev.filter((e) => e.pin);
  const ult = ev.slice(-25).reverse();
  const ip = ev.filter((e) => e.origen === "iphone");
  const cuando = (t) => (dias === 1 ? horaEt(t) : fechaHora(t));
  const { uso, viejo } = usoClaude(datos);         // tu plan de Claude (antes en Inicio, ahora aquí con lo demás)

  return (
    <div className="pantalla panel-pant analisis">
      <div className="panel-barra"><button className="atras" onClick={atras}><Ico.chevI /><span>Atrás</span></button><span className="t">Actividad y uso</span></div>
      <div className="an-desliza">
        <div className="an-sel">{[["Resumen", "resumen"], ["iPhone", "iphone"]].map(([t, v]) =>
          <button key={v} aria-pressed={vista === v} onClick={() => setVista(v)}>{t}</button>)}</div>
        <div className="an-sel" style={{ marginTop: 12 }}>{[["Hoy", 1], ["7 días", 7], ["30 días", 30]].map(([t, v]) =>
          <button key={v} aria-pressed={dias === v} onClick={() => setDias(v)}>{t}</button>)}</div>

        <div className={cargando && datos ? "an-vivo cargando" : "an-vivo"}>
          {vista === "resumen" ? <>
            <section className="an-principal">
              <div className="an-arriba">
                <Dial pct={pct} despierto={enLinea} />
                <div>
                  <div className="an-cifra">{datos ? validas.length.toLocaleString("es-MX") : "–"}</div>
                  <div className="mono an-nota">{dias === 1 ? "órdenes atendidas hoy" : `órdenes atendidas en ${dias} días`}</div>
                  {compara && <div className="rf-compara">{compara}</div>}
                </div>
              </div>
              {datos && !validas.length && <p className="an-texto an-sin">{dias === 1 ? "Hoy todavía no le pides nada." : `Nada en ${dias} días.`} Háblale por el Pin, el cel o tu compu y esto se va llenando.</p>}
              <div>
                <div className="an-datos">
                  <div className="an-dato"><div className="mono">Fueron a Claude</div><div className="v">{con.length.toLocaleString("es-MX")}</div></div>
                  <div className="an-dato"><div className="mono">Respuesta sin Claude</div><div className="v"><Valor ms={mediana(sin.map((e) => e.ms_total))} /></div></div>
                  <div className="an-dato"><div className="mono">Respuesta con Claude</div><div className="v"><Valor ms={mediana(con.map((e) => e.ms_total))} /></div></div>
                  <div className="an-dato"><div className="mono">Ignoradas</div><div className="v">{ev.filter((e) => e.via === "ignorado").length}</div></div>
                </div>
              </div>
            </section>
            {abrir && <section className="an-bloque rf-puerta">
              <button className="rf-fila" onClick={() => abrir({ que: "reflejo" })}>
                <span><b>Tu reflejo</b><small>Qué le dejas a Ónix, cuándo y cómo se lo pides. Por mes o hasta 12 meses.</small></span><Ico.chevD /></button>
              <button className="rf-fila" onClick={() => abrir({ que: "ajuste", id: "enfoque", titulo: "Tiempo y enfoque", de: "Actividad y uso" })}>
                <span><b>Tiempo y enfoque</b><small>Horas de silencio y Recordatorio de pausa</small></span><Ico.chevD /></button>
            </section>}
            <section className="an-bloque">
              <div className="an-cab"><h2>Tu plan de Claude</h2>{viejo && <span className="mono">{viejo.replace("hace", "de hace")}</span>}</div>
              <div className="medidores">
                <Medidor nombre="Sesión de 5 h" usado={uso.sesion && uso.sesion.usado} reinicia={uso.sesion && uso.sesion.reinicia} />
                <Medidor nombre="Semana" usado={uso.semana && uso.semana.usado} reinicia={uso.semana && uso.semana.reinicia} />
              </div>
            </section>
            <section className="an-bloque">
              <div className="an-cab"><h2>Órdenes por día</h2><button className="an-mini mono" onClick={() => setTabla(!tabla)}>{tabla ? "Ocultar tabla" : "Ver tabla"}</button></div>
              <div className="an-leyenda mono"><span><i style={{ background: "var(--tinta)" }} />Sin Claude</span><span><i style={{ background: "var(--tinta-3)" }} />Con Claude</span></div>
              <Columnas filas={filasDia} />
              {tabla && <table className="an-mini-tabla"><thead><tr className="mono"><th>Día</th><th className="num">Sin Claude</th><th className="num">Con Claude</th></tr></thead>
                <tbody>{filasDia.map((f, i) => <tr key={i}><td>{diaEt(f.d)}</td><td className="num">{f.a}</td><td className="num">{f.b}</td></tr>)}</tbody></table>}
            </section>
            <section className="an-bloque"><div className="an-cab"><h2>De dónde llegan</h2></div><Canales filas={origenes} /></section>
            <section className="an-bloque"><div className="an-cab"><h2>Tu voz en el Pin</h2><span className="mono">dBFS</span></div>
              <Linea puntos={delPin.filter((e) => e.pin_nivel != null).map((e) => ({ t: e.t, v: Math.round(e.pin_nivel) }))} unidadTxt="dBFS"
                vacio="Cuando le hables al Pin, aquí sale qué tan fuerte llegó tu voz. Más cerca de 0 es más fuerte." /></section>
            <section className="an-bloque"><div className="an-cab"><h2>Wi-Fi del Pin</h2><span className="mono">dBm</span></div>
              <Linea puntos={delPin.filter((e) => e.pin_rssi != null).map((e) => ({ t: e.t, v: e.pin_rssi }))} unidadTxt="dBm" rangoFijo={[-80, -50]}
                vacio="Sale cuando el Pin tenga el firmware nuevo. Arriba de −67 dBm es buena señal." /></section>
            <section className="an-bloque">
              <div className="an-cab"><h2>Últimas órdenes</h2><span className="mono">{ult.length ? `${ult.length} más recientes` : ""}</span></div>
              {ult.length ? ult.map((e) => (
                <div key={e.id} className="an-orden">
                  <span className="mono">{cuando(e.t)}</span><span className="mono">{ORIGEN[e.origen] || e.origen}</span>
                  <span className="mono an-der">{e.ms_total == null ? "–" : `${seg(e.ms_total)} ${unidad(e.ms_total)}`}</span>
                  <div className="an-dicho">{e.texto}</div>
                  <span className="mono an-quien"><i className={e.via === "rapido" ? "s1" : e.via === "claude" ? "s2" : "hueco"} />
                    {(QUIEN[e.via] || e.via || "") + (e.via === "claude" && e.modelo ? " " + e.modelo : "")}</span>
                </div>)) : <div className="an-vacio">Todavía no hay órdenes. Háblale a Ónix y aparecen aquí.</div>}
            </section>
          </> : <>
            <div className="an-cab" style={{ marginTop: 24 }}><h2>Ónix en tu iPhone</h2><span className="mono">{dias === 1 ? "hoy" : `${dias} días`}</span></div>
            <p className="an-texto">Lo que le dices con el botón del iPhone. Si tu PC está prendida lo hace ella; si no, la nube. La respuesta sale en la pantalla del cel.</p>
            <div className="an-datos ip">
              <div className="an-dato"><div className="mono">Órdenes</div><div className="v">{ip.length}</div></div>
              <div className="an-dato"><div className="mono">Respuesta típica</div><div className="v"><Valor ms={mediana(ip.filter((e) => e.via === "rapido" || e.via === "claude").map((e) => e.ms_total))} /></div></div>
              <div className="an-dato"><div className="mono">Las hizo tu PC</div><div className="v">{ip.filter((e) => e.dispositivo !== "nube").length}</div></div>
              <div className="an-dato"><div className="mono">Las hizo la nube</div><div className="v">{ip.filter((e) => e.dispositivo === "nube").length}</div></div>
            </div>
            <section className="an-bloque">
              <div className="an-cab"><h2>Lo que le pediste</h2></div>
              {ip.length ? ip.slice(-30).reverse().map((e) => {
                const resp = (e.respuesta || (e.via === "ignorado" ? "No lo tomó como orden" : "")).replace(/\s+/g, " ");
                return (
                  <div key={e.id} className="an-orden">
                    <span className="mono">{cuando(e.t)}</span><span className="mono">{e.dispositivo === "nube" ? "Nube" : "PC"}</span>
                    <span className="mono an-der">{e.ms_total == null ? "–" : `${seg(e.ms_total)} ${unidad(e.ms_total)}`}</span>
                    <div className="an-dicho">{e.texto}</div>
                    {resp && <div className="an-resp">{resp.length > 140 ? resp.slice(0, 140) + "…" : resp}</div>}
                  </div>);
              }) : <div className="an-vacio">Todavía no le hablas desde el iPhone. Aprieta el botón y aparece aquí.</div>}
            </section>
          </>}
        </div>
      </div>
      <div className="orilla-regreso" aria-hidden="true" />
    </div>
  );
}

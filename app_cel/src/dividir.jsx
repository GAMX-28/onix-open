// Tu vida › Dividir gastos: grupos como los de Splitwise o Tricount. Viven en onixpin.com (los comparten todas las
// Ónix): cada grupo tiene su link y su QR, y lo abre cualquiera, tenga Ónix o no. Ónix no mueve dinero.
import { useEffect, useState } from "react";
import qrcode from "qrcode-generator";
import { api } from "./base.js";
import { Fila, Hoja, Esqueleto, useAviso } from "./ui.jsx";

const pesos = (c) => "$" + (Math.abs(c || 0) / 100).toLocaleString("es-MX", { minimumFractionDigits: (c || 0) % 100 ? 2 : 0, maximumFractionDigits: 2 });
const llamar = (cuerpo) => api("/app/dividir", cuerpo).then((j) => { if (!j || j.ok === false) throw new Error((j && j.error) || "No se pudo"); return j; });

function Qr({ texto, tam = 200 }) {
  const q = qrcode(0, "M"); q.addData(texto); q.make();
  const n = q.getModuleCount(), c = tam / (n + 2);
  const cuadros = [];
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) if (q.isDark(y, x)) cuadros.push(`M${(x + 1) * c} ${(y + 1) * c}h${c}v${c}h-${c}z`);
  return (
    <svg className="dv-qr" width={tam} height={tam} viewBox={`0 0 ${tam} ${tam}`} role="img" aria-label="Código QR del grupo">
      <rect width={tam} height={tam} rx="10" fill="#fff" /><path d={cuadros.join("")} fill="#0B0A0C" shapeRendering="crispEdges" />
    </svg>
  );
}

function compartirLink(nombre, url, aviso) {
  if (navigator.share) { navigator.share({ title: nombre, text: `Apunta aquí lo que vamos gastando en «${nombre}»`, url }).catch(() => {}); return; }
  navigator.clipboard?.writeText(url).then(() => aviso("Link copiado"), () => aviso(url));
}

export function Dividir() {
  const aviso = useAviso();
  const [grupos, setGrupos] = useState(null);
  const [error, setError] = useState("");
  const [nuevo, setNuevo] = useState("");
  const [link, setLink] = useState("");
  const [abierto, setAbierto] = useState(null);
  const cargar = () => llamar({ accion: "mios" }).then((j) => { setGrupos(j.grupos || []); setError(""); }, (e) => setError(e.message));
  useEffect(() => { cargar(); }, []);
  const crear = async () => {
    if (!nuevo.trim()) return;
    try { const j = await llamar({ accion: "crear", nombre: nuevo.trim() }); setNuevo(""); setGrupos(j.grupos || []); setAbierto(j.token); }
    catch (e) { aviso(e.message); }
  };
  const unir = async () => {
    if (!link.trim()) return;
    try { const j = await llamar({ accion: "unir", token: link.trim() }); setLink(""); setGrupos(j.grupos || []); setAbierto(j.token); }
    catch (e) { aviso(e.message); }
  };
  return <>
    <div className="pad-h v-agregar">
      <input className="campo" placeholder="Nombre del grupo" value={nuevo} maxLength={60} onChange={(e) => setNuevo(e.target.value)} onKeyDown={(e) => e.key === "Enter" && crear()} />
      <button className="btn" disabled={!nuevo.trim()} onClick={crear}>Crear</button>
    </div>
    {error ? <div className="grupo"><div className="lista"><Fila chev={false} t="No se pudieron traer tus grupos" s={error} /></div></div>
      : !grupos ? <Esqueleto filas={3} />
      : grupos.length ? <div className="grupo"><div className="cab"><span>Tus grupos</span></div><div className="lista">
          {grupos.map((g) => <Fila key={g.token} multi t={g.nombre}
            s={<><span className={"dv-saldo " + (g.saldo > 0 ? "mas" : g.saldo < 0 ? "menos" : "")}>{g.saldo > 0 ? `Te deben ${pesos(g.saldo)}` : g.saldo < 0 ? `Debes ${pesos(g.saldo)}` : "A mano"}</span>
              {` · ${g.personas} ${g.personas === 1 ? "persona" : "personas"}`}</>}
            onClick={() => setAbierto(g.token)} />)}
        </div></div>
      : <div className="grupo"><div className="lista"><Fila chev={false} t="Todavía no tienes grupos" s="Crea uno arriba y pásales el link o el QR. Lo abren aunque no tengan Ónix." /></div></div>}
    <div className="grupo"><div className="cab"><span>¿Te pasaron un link?</span></div>
      <div className="pad-h v-agregar">
        <input className="campo" placeholder="Pega el link del grupo" value={link} onChange={(e) => setLink(e.target.value)} onKeyDown={(e) => e.key === "Enter" && unir()} />
        <button className="btn" disabled={!link.trim()} onClick={unir}>Unirme</button>
      </div>
    </div>
    <Hoja abierta={!!abierto} cerrar={() => { setAbierto(null); cargar(); }} titulo={((grupos || []).find((g) => g.token === abierto) || {}).nombre || "Grupo"}>
      {abierto && <Grupo token={abierto} salir={() => { setAbierto(null); cargar(); }} />}
    </Hoja>
  </>;
}

function Grupo({ token, salir }) {
  const aviso = useAviso();
  const [d, setD] = useState(null);
  const [error, setError] = useState("");
  const [que, setQue] = useState("");
  const [monto, setMonto] = useState("");
  const [pago, setPago] = useState(null);
  const [entre, setEntre] = useState(null);
  const [otra, setOtra] = useState("");
  const [qr, setQr] = useState(false);
  const hacer = (cuerpo) => llamar({ token, ...cuerpo }).then((j) => { setD(j); setError(""); return j; });
  useEffect(() => { hacer({ accion: "ver" }).catch((e) => setError(e.message)); }, [token]);
  if (error && !d) return <div className="lista"><Fila chev={false} t="No se pudo abrir el grupo" s={error} /></div>;
  if (!d) return <Esqueleto filas={4} />;
  const nombre = (id) => (d.miembros.find((m) => m.id === id) || {}).nombre || "Alguien";
  const quien = pago || d.yo || (d.miembros[0] || {}).id;
  const elegidos = entre || Object.fromEntries(d.miembros.map((m) => [m.id, true]));
  const agregar = async () => {
    try {
      await hacer({ accion: "gasto", que, monto, pago: quien, entre: Object.keys(elegidos).filter((k) => elegidos[k]) });
      setQue(""); setMonto(""); aviso("Listo, apuntado");
    } catch (e) { aviso(e.message); }
  };
  return <div className="dv">
    <div className="dv-cab">
      <div className="dv-sub">{d.miembros.length} {d.miembros.length === 1 ? "persona" : "personas"} · {pesos(d.total)} en total</div>
    </div>
    <div className="dv-acciones">
      <button className="btn" onClick={() => compartirLink(d.nombre, d.url, aviso)}>Compartir link</button>
      <button className="btn borde" onClick={() => setQr(!qr)}>{qr ? "Ocultar QR" : "Ver QR"}</button>
    </div>
    {qr && <div className="dv-qr-caja"><Qr texto={d.url} /><p>Que lo escaneen con la cámara. No necesitan Ónix.</p></div>}

    <div className="grupo"><div className="cab"><span>Cómo van</span></div><div className="lista">
      {d.miembros.map((m) => { const v = d.saldos[m.id] || 0; return <Fila key={m.id} chev={false} t={m.nombre + (m.id === d.yo ? " (tú)" : "")}
        s={v > 0 ? "Le deben" : v < 0 ? "Debe" : "A mano"} valor={<span className={"dv-saldo " + (v > 0 ? "mas" : v < 0 ? "menos" : "")}>{v ? pesos(v) : "—"}</span>} />; })}
    </div></div>

    {d.sugerencias.length > 0 && <div className="grupo"><div className="cab"><span>Para quedar a mano</span></div><div className="lista">
      {d.sugerencias.map((x, i) => <div key={i} className="fila dv-saldar">
        <span className="cuerpo"><div className="t multi">{`${nombre(x.de)} le paga a ${nombre(x.a)}`}</div><div className="s">{pesos(x.monto)}</div></span>
        <button className="btn chico" onClick={() => hacer({ accion: "pago", de: x.de, a: x.a, monto: (x.monto / 100).toFixed(2) }).then(() => aviso("Apuntado"), (e) => aviso(e.message))}>Ya le pagó</button>
      </div>)}
    </div></div>}

    <div className="grupo"><div className="cab"><span>Agregar un gasto</span></div>
      <div className="pad-h dv-form">
        <input className="campo" placeholder="Qué fue: cena, Uber, súper" value={que} maxLength={80} onChange={(e) => setQue(e.target.value)} />
        <input className="campo" placeholder="Cuánto ($)" inputMode="decimal" value={monto} onChange={(e) => setMonto(e.target.value.replace(",", "."))} />
        <div className="dv-etq">Pagó</div>
        <div className="chips envolver">{d.miembros.map((m) => <button key={m.id} className="chip" aria-pressed={quien === m.id} onClick={() => setPago(m.id)}>{m.nombre}</button>)}</div>
        <div className="dv-etq">Se divide entre</div>
        <div className="chips envolver">{d.miembros.map((m) => <button key={m.id} className="chip" aria-pressed={!!elegidos[m.id]} onClick={() => setEntre({ ...elegidos, [m.id]: !elegidos[m.id] })}>{m.nombre}</button>)}</div>
        <button className="btn" disabled={!que.trim() || !monto.trim()} onClick={agregar}>Agregar gasto</button>
      </div>
    </div>

    <div className="grupo"><div className="cab"><span>Gastos</span></div><div className="lista">
      {d.gastos.length ? d.gastos.slice(0, 100).map((x) => <Fila key={x.id} chev={false} multi t={x.que}
        s={(x.tipo === "pago" ? `${nombre(x.pago)} le pagó a ${nombre(Object.keys(x.entre)[0])}` : `Pagó ${nombre(x.pago)} · entre ${Object.keys(x.entre).length}`)
          + " · " + new Date(x.t * 1000).toLocaleDateString("es-MX", { day: "numeric", month: "short" })}
        valor={<span className="dv-monto">{pesos(x.monto)}</span>}
        onClick={() => { if (confirm(`¿Quitar «${x.que}» de ${pesos(x.monto)}?`)) hacer({ accion: "quitar", id: x.id }).then(() => aviso("Quitado"), (e) => aviso(e.message)); }} />)
        : <Fila chev={false} t="Todavía no hay gastos" s="Agrega el primero arriba. Para quitar uno, tócalo." />}
    </div></div>

    <div className="grupo"><div className="cab"><span>Personas</span></div>
      <div className="pad-h">
        <div className="chips envolver">{d.miembros.map((m) => <span key={m.id} className="chip">{m.nombre}{m.onix ? " · Ónix" : ""}</span>)}</div>
        <div className="v-agregar">
          <input className="campo" placeholder="Agregar a alguien" value={otra} maxLength={40} onChange={(e) => setOtra(e.target.value)} />
          <button className="btn" disabled={!otra.trim()} onClick={() => hacer({ accion: "miembro", nombre: otra.trim() }).then(() => { setOtra(""); setEntre(null); }, (e) => aviso(e.message))}>Agregar</button>
        </div>
        <button className="v-link" onClick={() => { if (confirm("¿Quitar este grupo de tu app? Tus gastos se quedan en el grupo.")) llamar({ accion: "salir", token }).then(salir, (e) => aviso(e.message)); }}>Quitar de mi app</button>
      </div>
    </div>
  </div>;
}

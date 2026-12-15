// «Tu dirección»: cómo se llama tu Ónix en internet (ana.onixpin.com). La decide el portal; la app solo pregunta
// por su nube (/app/direccion, firmado). La primera vez la escoges libre (en el registro, en la bienvenida o aquí);
// después la puedes cambiar UNA vez, en el portal y con tu contraseña o tu código. La de antes te manda a la nueva
// 30 días y luego nadie la puede volver a usar. Tu Ónix de dueño (alex) no se cambia.
import { useEffect, useRef, useState } from "react";
import { api } from "./base.js";
import { Fila, useAviso, Esqueleto } from "./ui.jsx";
import { copiar } from "./guias.jsx";

const pedir = (accion, d) => api("/app/direccion", d === undefined ? { accion } : { accion, d });

export function useDireccion() {
  const [info, setInfo] = useState(null);
  const cargar = () => pedir("info").then(setInfo).catch((e) => setInfo({ error: e.message }));
  useEffect(() => { cargar(); }, []);
  return { info, cargar, setInfo };
}

export const completa = (info) => (info && info.direccion ? `${info.direccion}.${info.dominio || "onixpin.com"}` : "");

// chips con sugerencias de tu nombre (las ocupadas salen tachadas, sin decir de quién son) y la caja con revisión en vivo
export function EscogerDireccion({ info, cambio, preseleccion = true }) {
  const [sug, setSug] = useState(null);
  const [v, setV] = useState("");
  const [estado, setEstado] = useState({ t: "", ok: false });
  const ult = useRef("");
  const reloj = useRef(null);
  useEffect(() => {
    pedir("sugerencias").then((r) => {
      const ls = r.sugerencias || [];
      setSug(ls);
      const primera = (ls.find((x) => x.libre && x.d !== info.direccion) || {}).d;
      if (primera && preseleccion) revisar(primera);
    }).catch(() => setSug([]));
    return () => clearTimeout(reloj.current);
  }, []);
  const revisar = (crudo) => {
    const x = crudo.trim().toLowerCase();
    setV(x);
    ult.current = x;
    clearTimeout(reloj.current);
    if (!x) { setEstado({ t: "", ok: false }); cambio && cambio(null); return; }
    if (x === info.direccion) { setEstado({ t: "Es la que ya tienes", ok: false }); cambio && cambio(null); return; }
    setEstado({ t: "Revisando…", ok: false }); cambio && cambio(null);
    reloj.current = setTimeout(() => {
      pedir("libre", x).then((r) => {
        if (ult.current !== x) return;
        setEstado({ t: r.libre ? `Libre: ${x}.${info.dominio}` : (r.motivo || "Esa no está libre"), ok: !!r.libre, no: !r.libre });
        cambio && cambio(r.libre ? x : null);
      }).catch((e) => ult.current === x && setEstado({ t: e.message, ok: false, no: true }));
    }, 280);
  };
  return <div className="dir-escoger">
    <div className="chips envolver dir-chips">
      {sug === null ? <span className="dir-pista">Buscando ideas con tu nombre…</span>
        : sug.map((s) => <button key={s.d} className="chip" disabled={!s.libre} aria-pressed={v === s.d}
          aria-label={s.libre ? s.d : `${s.d} (ocupada)`} onClick={() => s.libre && revisar(s.d)}>{s.d}</button>)}
    </div>
    <label className="dir-caja">
      <input value={v} maxLength={20} autoCapitalize="none" autoCorrect="off" spellCheck={false} inputMode="url"
        placeholder="tu-nombre" aria-label="Tu dirección" onChange={(e) => revisar(e.target.value)} />
      <span>.{info.dominio || "onixpin.com"}</span>
    </label>
    <div className={"dir-estado" + (estado.ok ? " ok" : estado.no ? " no" : "")} role="status">{estado.t}</div>
    <p className="dir-pista">De 3 a 20 letras, números o guiones. Sin acentos ni espacios.</p>
  </div>;
}

export function AccionesDireccion({ info }) {
  const aviso = useAviso();
  const url = "https://" + completa(info);
  const compartir = async () => {
    try { if (navigator.share) { await navigator.share({ title: "Mi Ónix", url }); return; } } catch (e) { if (e && e.name === "AbortError") return; }
    aviso(await copiar(url) ? "Copiada" : "Mantén presionada la dirección para copiarla");
  };
  return <div className="botones dir-botones">
    <button className="btn borde" onClick={async () => aviso(await copiar(url) ? "Copiada" : "Mantén presionada la dirección para copiarla")}>Copiar</button>
    <button className="btn borde" onClick={compartir}>Compartir</button>
  </div>;
}

// Ajustes › Cuenta › Tu dirección
export function TuDireccion() {
  const aviso = useAviso();
  const { info, cargar, setInfo } = useDireccion();
  const [cambiando, setCambiando] = useState(false);
  const [nueva, setNueva] = useState(null);
  const [guardando, setGuardando] = useState(false);
  if (!info) return <Esqueleto filas={3} />;
  if (info.error) return <div className="grupo"><Fila chev={false} multi t="No se pudo ver tu dirección" s={info.error} onClick={cargar} /></div>;
  if (info.sin_portal) return <div className="dir-tarjeta"><div className="dir-grande">{info.direccion || "Sin dirección"}</div>
    <p className="dir-pista">Tu Ónix no usa una dirección de onixpin.com.</p></div>;
  const elegir = async () => {
    setGuardando(true);
    try { const r = await pedir("elegir", nueva); setInfo(r); setCambiando(false); aviso(r.mensaje || "Listo"); }
    catch (e) { aviso(e.message); } finally { setGuardando(false); }
  };
  const cambiar = () => {
    if (info.elegida) { window.open(info.url_cambiar, "_blank", "noopener"); return; }   // la 2a vez: en el portal, con tu contraseña
    setCambiando(true);
  };
  return <>
    <div className="dir-tarjeta">
      <div className="dir-etiq">Tu Ónix está en</div>
      <div className="dir-grande"><b>{info.direccion}</b>.{info.dominio}</div>
    </div>
    <AccionesDireccion info={info} />
    {info.dueno ? <p className="dir-nota">Es la tuya: no se cambia.</p>
      : !info.puede ? <p className="dir-nota">Ya la cambiaste una vez, así se queda.</p>
      : cambiando ? <>
        <EscogerDireccion info={info} cambio={setNueva} />
        <div className="botones dir-botones">
          <button className="btn" disabled={!nueva || guardando} onClick={elegir}>{guardando ? "Guardando" : "Usar esta"}</button>
          <button className="btn borde" disabled={guardando} onClick={() => setCambiando(false)}>Cancelar</button>
        </div>
        <p className="dir-nota">Escógela con calma: después solo la puedes cambiar una vez más.</p>
      </> : <>
        <div className="botones dir-botones"><button className="btn" onClick={cambiar}>Cambiar</button></div>
        <p className="dir-nota">{info.elegida
          ? "La puedes cambiar una sola vez (te pide tu contraseña). La de antes te manda a la nueva 30 días y luego nadie la puede usar."
          : "Te tocó una sugerida con tu nombre. Escoge la tuya cuando quieras; después la puedes cambiar una vez más."}</p>
      </>}
  </>;
}

// Seguridad de tu Ónix: llaves de acceso (Face ID), confirmar que eres tú antes de lo delicado, Tus sesiones,
// Actividad, Descargar mis datos y Borrar mi cuenta. El servidor es el que decide (nube/seguridad_rutas.py); aquí
// solo se pide Face ID / contraseña y se enseña.
import { useEffect, useState } from "react";
import { api, dia, hora } from "./base.js";
import { Fila, Hoja, Ico, Esqueleto, useAviso, Interruptor, Pantalla } from "./ui.jsx";

// ---------------------------------------------------------------- WebAuthn (bytes <-> base64url)
const aB = (s) => { s = s.replace(/-/g, "+").replace(/_/g, "/"); while (s.length % 4) s += "="; return Uint8Array.from(atob(s), (c) => c.charCodeAt(0)).buffer; };
const aS = (b) => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
export const HAY_LLAVES = typeof window !== "undefined" && !!window.PublicKeyCredential;
// la app nativa de Ónix (iPhone): ahí sí se ofrece Face ID para entrar; la versión web entra con código al cel
export const ES_NATIVA = typeof window !== "undefined" && /OnixApp/.test(navigator.userAgent || "");
// cómo se llama la llave en este aparato: en el iPhone es Face ID; en una compu (Mac mini, Windows) no hay Face ID, es
// tu llave de acceso (la passkey se confirma con la contraseña de la compu, Windows Hello o tu cel)
const EN_IPHONE = typeof navigator !== "undefined" && /iPhone|iPad|OnixApp/.test(navigator.userAgent || "");
export const LLAVE = EN_IPHONE ? "Face ID" : "tu llave de acceso";
const LLAVE_T = EN_IPHONE ? "Face ID" : "Llave de acceso";
const ACTIVAR = EN_IPHONE ? "Activar Face ID" : "Crear mi llave de acceso";

async function usar(opciones) {
  const o = { ...opciones, challenge: aB(opciones.challenge) };
  if (o.allowCredentials) o.allowCredentials = o.allowCredentials.map((c) => ({ ...c, id: aB(c.id) }));
  const k = await navigator.credentials.get({ publicKey: o });
  const r = k.response;
  return { id: k.id, rawId: aS(k.rawId), type: k.type, response: { clientDataJSON: aS(r.clientDataJSON),
    authenticatorData: aS(r.authenticatorData), signature: aS(r.signature), userHandle: r.userHandle ? aS(r.userHandle) : "" } };
}

async function crear(opciones) {
  const o = { ...opciones, challenge: aB(opciones.challenge), user: { ...opciones.user, id: aB(opciones.user.id) },
    excludeCredentials: (opciones.excludeCredentials || []).map((c) => ({ ...c, id: aB(c.id) })) };
  const k = await navigator.credentials.create({ publicKey: o });
  return { id: k.id, rawId: aS(k.rawId), type: k.type, response: { clientDataJSON: aS(k.response.clientDataJSON),
    attestationObject: aS(k.response.attestationObject) } };
}

const nombreCel = () => (navigator.userAgent.match(/iPhone|iPad|Mac|Android|Windows/) || ["Mi cel"])[0];
// «en este cel ya hay Face ID»: la pantalla de entrada solo enseña «Entrar con Face ID» con esta marca (sin llave,
// iOS sacaba la hoja de «usar una llave de otro dispositivo» y parecía que pedía algo raro)
const marcarFaceId = () => { try { localStorage.setItem("onix-faceid", "1"); } catch (e) { /* sin guardado */ } };

// Activa Face ID (crea la llave de acceso de este cel, que se guarda en el llavero). Regresa true si quedó.
export async function crearLlave() {
  const j = await api("/app/llave/opciones", {});
  const cred = await crear(j.opciones);
  await api("/app/llave/registro", { t: j.t, credencial: cred, nombre: nombreCel() });
  marcarFaceId();
  return true;
}

// ---------------------------------------------------------------- «Confirma que eres tú»
// base.js llama a window.__onixReauth() cuando el servidor contesta {reauth: true}; esta hoja la contesta.
let pedir = null;
export function confirmarQueEresTu() {
  return new Promise((ok) => { if (pedir) pedir(ok); else ok(false); });
}
if (typeof window !== "undefined") window.__onixReauth = confirmarQueEresTu;

export function HojaReauth() {
  const [abierta, setAbierta] = useState(null);
  const [clave, setClave] = useState("");
  const [msg, setMsg] = useState("");
  const [yendo, setYendo] = useState(false);
  useEffect(() => { pedir = (ok) => { setMsg(""); setClave(""); setAbierta(() => ok); }; return () => { pedir = null; }; }, []);
  const terminar = (v) => { const f = abierta; setAbierta(null); f && f(v); };
  const conFaceId = async () => {
    setYendo(true); setMsg("");
    try {
      const j = await api("/app/reauth/opciones", {});
      const cred = await usar(j.opciones);
      await api("/app/reauth", { t: j.t, credencial: cred });
      marcarFaceId();
      terminar(true);
    } catch (e) { setMsg(e && e.name === "NotAllowedError" ? "Se canceló." : (e.message || "No se pudo")); }
    setYendo(false);
  };
  const conClave = async () => {
    setYendo(true); setMsg("");
    try { await api("/app/reauth", { clave }); terminar(true); } catch (e) { setMsg(e.message || "No se pudo"); }
    setYendo(false);
  };
  return <Hoja abierta={!!abierta} cerrar={() => !yendo && terminar(false)} titulo="Confirma que eres tú">
    <div className="pad-h" style={{ padding: "4px 16px 16px" }}>
      <p className="nota">Es algo delicado (tus llaves, tus compus o tus datos). Confírmalo con {LLAVE} o con tu contraseña.</p>
      {HAY_LLAVES && <div className="botones"><button className="btn" disabled={yendo} onClick={conFaceId}>{yendo ? "Revisando" : `Confirmar con ${LLAVE}`}</button></div>}
      <input className="campo" type="password" autoComplete="current-password" placeholder="O tu contraseña" value={clave}
        onChange={(e) => setClave(e.target.value)} aria-label="Tu contraseña" style={{ width: "100%", marginTop: 12 }} />
      <div className="botones"><button className="btn borde" disabled={yendo || !clave} onClick={conClave}>Confirmar con contraseña</button></div>
      {msg && <p className="nota" role="alert">{msg}</p>}
      <a className="liga-olvide" href="https://onixpin.com/olvide" target="_blank" rel="noopener">Olvidé mi contraseña</a>
    </div>
  </Hoja>;
}

// ---------------------------------------------------------------- aviso de dispositivo nuevo («No fui yo»)
export function AvisoDispositivo() {
  const q = typeof location !== "undefined" ? new URLSearchParams(location.search) : new URLSearchParams();
  const [sid, setSid] = useState(q.get("nofui") || "");
  const [hecho, setHecho] = useState(sid === "listo" ? "Listo: esa sesión y las demás se cerraron. Cambia tu contraseña." : "");
  const aviso = useAviso();
  if (!sid) return null;
  const cerrar = () => { setSid(""); try { history.replaceState(null, "", location.pathname); } catch (e) { /* nada */ } };
  const noFui = async () => {
    try { const r = await api("/app/sesiones/no_fui_yo", { id: sid }); setHecho(r.texto || "Listo"); } catch (e) { aviso(e.message); }
  };
  return <Hoja abierta cerrar={cerrar} titulo={hecho ? "Sesión cerrada" : "Alguien entró a tu Ónix"}>
    <div className="pad-h" style={{ padding: "4px 16px 16px" }}>
      {hecho ? <p className="nota">{hecho}</p> : <>
        <p className="nota">Entró un dispositivo nuevo. Si no fuiste tú, ciérrala ahora: también se cierran tus demás sesiones y lo delicado te va a pedir confirmar otra vez.</p>
        <div className="botones"><button className="btn peligro" onClick={noFui}>No fui yo</button>
          <button className="btn borde" onClick={cerrar}>Fui yo</button></div>
      </>}
    </div>
  </Hoja>;
}

// ---------------------------------------------------------------- recién entraste sin Face ID: «Activa Face ID»
// Solo en la app nativa: si entraste sin Face ID (tu cuenta no tenía llave), al entrar se ofrece una vez. Recién entrado,
// la sesión cuenta como confirmada 5 minutos, así que crear la llave no pide nada más.
export function OfrecerFaceId() {
  const aviso = useAviso();
  const [ver, setVer] = useState(false);
  const [yendo, setYendo] = useState(false);
  useEffect(() => {
    if (!HAY_LLAVES || !ES_NATIVA) return;
    let ya = false;
    try { ya = localStorage.getItem("onix-faceid") === "1" || Date.now() - Number(localStorage.getItem("onix-faceid-no") || 0) < 7 * 86400000; } catch (e) { /* nada */ }
    if (ya) return;
    api("/app/seguridad", {}).then((r) => { if (r.portal && !(r.llaves || []).length) setVer(true); else if ((r.llaves || []).length) marcarFaceId(); }).catch(() => {});
  }, []);
  const ahoraNo = () => { try { localStorage.setItem("onix-faceid-no", String(Date.now())); } catch (e) { /* nada */ } setVer(false); };
  const activar = async () => {
    setYendo(true);
    try { await crearLlave(); setVer(false); aviso("Listo, la próxima entras con Face ID"); }
    catch (e) { aviso(e && e.name === "NotAllowedError" ? "Se canceló" : e.message); }
    setYendo(false);
  };
  return <Hoja abierta={ver} cerrar={() => !yendo && ahoraNo()} titulo="Activa Face ID">
    <div className="pad-h" style={{ padding: "4px 16px 16px" }}>
      <p className="nota">La próxima vez entras con tu cara, sin contraseña. Se guarda en el llavero de tu iPhone y solo sirve en tu dirección real.</p>
      <div className="botones"><button className="btn" disabled={yendo} onClick={activar}>{yendo ? "Activando" : "Activar Face ID"}</button>
        <button className="btn borde" disabled={yendo} onClick={ahoraNo}>Ahora no</button></div>
    </div>
  </Hoja>;
}

// ---------------------------------------------------------------- bienvenida: «Activa Face ID»
export function PasoLlave({ nombre = "Ónix" }) {
  const aviso = useAviso();
  const [listo, setListo] = useState(false);
  const [yendo, setYendo] = useState(false);
  const hacer = async () => {
    setYendo(true);
    try { await crearLlave(); setListo(true); aviso(`Listo, ya entras con ${LLAVE}`); }
    catch (e) { aviso(e && e.name === "NotAllowedError" ? "Se canceló" : e.message); }
    setYendo(false);
  };
  return <>
    <h1>{EN_IPHONE ? "Activa Face ID" : "Crea tu llave de acceso"}</h1>
    <p className="bv-tenue">Desde ahora entras a tu {nombre} {EN_IPHONE ? "con tu cara" : "con la llave que guarda esta compu o tu cel"}, sin contraseña. Solo sirve en tu dirección real: un sitio falso no la puede usar.</p>
    {!HAY_LLAVES ? <p className="bv-tenue">Este navegador no puede usar llaves de acceso. Créala después desde la app o Safari en Ajustes › Seguridad.</p>
      : <div className="botones"><button className={listo ? "btn borde" : "btn"} disabled={yendo || listo} onClick={hacer}>
        {listo ? "Listo" : yendo ? "Activando" : ACTIVAR}</button></div>}
    <p className="bv-tenue">Si ahorita no, toca Seguir: lo activas cuando quieras en Ajustes › Seguridad.</p>
  </>;
}

// ---------------------------------------------------------------- Ajustes › Seguridad
const cuando = (t) => (t ? `${dia(t)}, ${hora(t)}` : "—");
const TIPOS = { entrada: "Entrada", sesion: "Sesiones", seguridad: "Seguridad", compu: "Compus", correo: "Correo", whatsapp: "WhatsApp",
  llamada: "Llamada", compra: "Compra", pago: "Pago", archivo: "Archivo", datos: "Tus datos", agente: "Ónix" };

function useFaceIdAlAbrir() {
  const C = typeof window !== "undefined" && window.Capacitor, P = C && C.Plugins;
  const nativa = !!(P && P.Preferences && C.isNativePlatform && C.isNativePlatform());
  const [on, setOn] = useState(null);
  useEffect(() => { if (nativa) P.Preferences.get({ key: "onix_bloqueo" }).then((r) => setOn(r && r.value !== "0")).catch(() => setOn(true)); }, []);
  const poner = (v) => { setOn(v); P.Preferences.set({ key: "onix_bloqueo", value: v ? "1" : "0" }); };
  return { nativa, on, poner };
}

export function Seguridad({ abrir }) {
  const aviso = useAviso();
  const [s, setS] = useState(null);
  const [baja, setBaja] = useState(null);
  const [borrar, setBorrar] = useState(false);
  const fid = useFaceIdAlAbrir();
  const cargar = () => {
    api("/app/seguridad", {}).then(setS).catch((e) => setS({ error: e.message }));
    api("/app/cuenta/estado", {}).then((r) => setBaja(r.vence || null)).catch(() => setBaja(null));
  };
  useEffect(cargar, []);
  const nueva = async () => { try { await crearLlave(); aviso(EN_IPHONE ? "Face ID activado" : "Tu llave de acceso quedó guardada"); cargar(); } catch (e) { aviso(e.name === "NotAllowedError" ? "Se canceló" : e.message); } };
  const quitar = async (id) => { try { await api("/app/llave/quitar", { id }); cargar(); } catch (e) { aviso(e.message); } };
  const bajar = async () => {
    try {
      let r = await fetch("/app/datos/exportar", { method: "POST", credentials: "same-origin", headers: { "X-Onix": "1", "Content-Type": "application/json" }, body: "{}" });
      if (r.status === 403 && await confirmarQueEresTu()) r = await fetch("/app/datos/exportar", { method: "POST", credentials: "same-origin", headers: { "X-Onix": "1", "Content-Type": "application/json" }, body: "{}" });
      if (!r.ok) throw new Error("No se pudieron armar tus datos");
      const url = URL.createObjectURL(await r.blob());
      const a = document.createElement("a"); a.href = url; a.download = `mis-datos-onix.zip`; a.click();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    } catch (e) { aviso(e.message); }
  };
  const pedirBaja = async () => { try { const r = await api("/app/cuenta/borrar", {}); setBaja(r.vence); setBorrar(false); aviso("Tu cuenta se borra en 7 días"); } catch (e) { aviso(e.message); } };
  const noBorrar = async () => { try { await api("/app/cuenta/no_borrar", {}); setBaja(null); aviso("Tu cuenta ya no se va a borrar"); } catch (e) { aviso(e.message); } };
  if (!s) return <Esqueleto filas={6} />;
  const llaves = s.llaves || [];
  return <>
    <div className="grupo de-ajustes"><div className="cab"><span>{EN_IPHONE ? "Face ID" : "Llaves de acceso"}</span></div><div className="lista">
      {llaves.map((l) => <Fila key={l.id} chev={false} t={l.nombre || "Llave"} s={`Creada ${cuando(l.creada)}${l.usada ? ` · usada ${cuando(l.usada)}` : ""}`}
        valor={<button className="mini" onClick={() => quitar(l.id)}>Quitar</button>} />)}
      {!llaves.length && <Fila chev={false} multi t={EN_IPHONE ? "Todavía no tienes Face ID" : "Todavía no tienes llave de acceso"} s={s.dueno ? "Tu Ónix la pide para entrar desde internet." : "Recomendado: entras sin contraseña y nadie puede usar la tuya aunque se la roben."} />}
      {HAY_LLAVES && <Fila icono={<Ico.check />} t={EN_IPHONE ? (llaves.length ? "Activar Face ID en este dispositivo" : "Activar Face ID") : (llaves.length ? "Crear una llave en esta compu" : "Crear mi llave de acceso")} onClick={nueva} />}
    </div><div className="pie">{s.dueno ? `Tu cuenta es la del dueño: entrar desde internet siempre pide un segundo paso (${LLAVE_T.toLowerCase()} o código).` : "Cambiar tus llaves te pide confirmar que eres tú."}</div></div>
    {fid.nativa && <div className="grupo de-ajustes"><div className="lista"><div className="fila"><span className="cuerpo"><div className="t">Pedir Face ID al abrir Ónix</div>
      <div className="s multi">Cada vez que abres la app o regresas a ella</div></span><Interruptor on={!!fid.on} etiqueta="Pedir Face ID al abrir Ónix" cambiar={fid.poner} /></div></div></div>}
    <div className="grupo de-ajustes"><div className="lista">
      <Fila icono={<Ico.pc />} t="Tus sesiones" s="Dónde está abierta tu Ónix y cerrarlas" onClick={() => abrir({ que: "sesiones" })} />
      {/* «Historial de tu cuenta» (antes «Actividad», que se confundía con «Actividad y uso» de Inicio) */}
      <Fila icono={<Ico.hoy />} t="Historial de tu cuenta" s="Entradas, llaves, compus y lo que hizo Ónix por ti" onClick={() => abrir({ que: "actividad" })} />
    </div></div>
    <div className="grupo de-ajustes"><div className="cab"><span>Tus datos</span></div><div className="lista">
      <Fila icono={<Ico.descarga />} t="Descargar mis datos" s="Un .zip con lo que tu Ónix guarda de ti en la nube" onClick={bajar} />
      {baja ? <Fila chev={false} multi t={`Tu cuenta se borra el ${dia(baja).toLowerCase()}`} s="Hasta entonces lo puedes cancelar" valor={<button className="mini" onClick={noBorrar}>No borrar</button>} />
        : !s.dueno && <Fila peligro chev={false} t="Borrar mi cuenta" onClick={() => setBorrar(true)} />}
    </div><div className="pie">Ley Federal de Protección de Datos Personales: puedes ver, bajar y borrar lo tuyo cuando quieras.</div></div>
    <Hoja abierta={borrar} cerrar={() => setBorrar(false)} titulo="¿Borro tu cuenta?">
      <div className="pad-h" style={{ padding: "4px 16px 16px" }}>
        <p className="nota">En 7 días se borran tu cuenta y tu Ónix con todo lo que tiene. Antes puedes bajar tus datos y cambiar de opinión aquí mismo.</p>
        <div className="botones"><button className="btn peligro" onClick={pedirBaja}>Borrar en 7 días</button><button className="btn borde" onClick={() => setBorrar(false)}>Mejor no</button></div>
      </div>
    </Hoja>
  </>;
}

export function TusSesiones() {
  const aviso = useAviso();
  const [l, setL] = useState(null);
  const cargar = () => api("/app/sesiones", {}).then((r) => setL(r.sesiones)).catch((e) => aviso(e.message));
  useEffect(() => { cargar(); }, []);
  const cerrar = async (id) => { try { const r = await api("/app/sesiones/cerrar", { id }); setL(r.sesiones); } catch (e) { aviso(e.message); } };
  const demas = async () => { try { const r = await api("/app/sesiones/cerrar_demas", {}); setL(r.sesiones); aviso(r.cerradas === 1 ? "Se cerró 1" : `Se cerraron ${r.cerradas}`); } catch (e) { aviso(e.message); } };
  const salir = async () => { try { await api("/app/salir", {}); } catch (e) { /* ya */ } location.reload(); };
  if (!l) return <Esqueleto filas={4} />;
  return <>
    <div className="grupo de-ajustes"><div className="lista">
      {l.map((x) => <Fila key={x.id} chev={false} multi t={x.nombre + (x.actual ? " · este" : "")} s={x.sin_confirmar ? "Sin confirmar: no ha puesto el código de tu correo" : `Último uso ${cuando(x.ultima)}${x.red ? ` · red ${x.red}` : ""}`}
        valor={<button className="mini" onClick={() => (x.actual ? salir() : cerrar(x.id))}>{x.actual ? "Cerrar esta" : "Cerrar"}</button>} />)}
    </div><div className="pie">Una sesión se cierra sola a los 14 días sin usarse. Si entra un dispositivo nuevo te llega un aviso con «No fui yo», y en tu cuenta tiene que poner el código que llega a tu correo.</div></div>
    {l.length > 1 && <div className="botones"><button className="btn borde" onClick={demas}>Cerrar todas las demás</button></div>}
  </>;
}

export function Actividad() {
  const [l, setL] = useState(null);
  useEffect(() => { api("/app/actividad", {}).then((r) => setL(r.actividad)).catch(() => setL([])); }, []);
  if (!l) return <Esqueleto filas={6} />;
  return <div className="grupo de-ajustes"><div className="lista">
    {l.length ? l.map((x, i) => <Fila key={i} chev={false} multi t={x.texto} s={`${TIPOS[x.tipo] || "Ónix"} · ${cuando(x.t)}`} />)
      : <Fila chev={false} t="Todavía no hay nada" />}
  </div><div className="pie">Se guarda en tu nube, fuera del alcance de tus compus (ellas solo pueden agregar), y sin correos ni teléfonos completos.</div></div>;
}

export function PaginaSeg({ titulo, atras, de = "Ajustes", children }) {
  return <Pantalla titulo={titulo} izq={<button className="atras" onClick={atras}><Ico.chevI /><span>{de}</span></button>}>{children}</Pantalla>;
}

// ---------------------------------------------------------------- un dispositivo nuevo: «Confirma este dispositivo»
// La sesión de un dispositivo que nunca había entrado nace pendiente: la nube solo deja abrir la app y esta pantalla.
// El código llega al correo de la cuenta (15 min). Si el plan ya tiene la app abierta en todos sus dispositivos, aquí
// mismo se cierra uno. Así la cuenta no se presta (nube/seguridad_rutas.py › dispositivo).
const nombreBonito = (n) => String(n || "Un dispositivo").replace(" · App de Ónix", " con la app de Ónix").replace(" · ", " con ");

export function VerificarDispositivo({ inicial, listo }) {
  const [d, setD] = useState(inicial || null);
  const [codigo, setCodigo] = useState("");
  const [msg, setMsg] = useState("");
  const [yendo, setYendo] = useState("");
  const pedir = async (cuerpo, que) => {
    setYendo(que); setMsg("");
    try {
      const r = await api("/app/dispositivo", cuerpo);
      if (r && r.pendiente === false) { window.__onixVerificando = false; listo(); return; }
      setD((v) => ({ ...(v || {}), ...r }));
      if (r && r.error) setMsg(r.error);
    } catch (e) { setMsg(e.message || "No se pudo"); }
    setYendo("");
  };
  useEffect(() => { if (!inicial) pedir({ accion: "estado" }, "estado"); }, []);
  const verificar = (e) => { e.preventDefault(); if (codigo.length === 6) pedir({ accion: "verificar", codigo }, "verificar"); };
  const otro = async () => {
    setYendo("mandar"); setMsg("");
    try { const r = await api("/app/dispositivo", { accion: "mandar" }); setD((v) => ({ ...(v || {}), ...r, mandado: true })); setMsg("Se mandó otro código."); }
    catch (e) { setMsg(e.message || "No se pudo"); }
    setYendo("");
  };
  const salir = async () => { try { await api("/app/salir", {}); } catch (e) { /* ya */ } location.reload(); };
  const lleno = d && d.lleno;
  return <div className="bv-pantalla vd-pantalla" role="dialog" aria-modal="true" aria-labelledby="vd-titulo">
    <div className="bv-cuerpo">
      {!d ? <Esqueleto filas={3} /> : lleno ? <>
        <h1 id="vd-titulo">Ya tienes la app abierta en {d.tope} dispositivos</h1>
        <p>Tu plan {d.plan || ""} la incluye en {d.tope}. Para entrar aquí, cierra uno de estos. Lo que tengas guardado se queda igual.</p>
        <div className="grupo de-ajustes"><div className="lista">
          {(d.dispositivos || []).map((x) => <Fila key={x.id} chev={false} multi t={nombreBonito(x.nombre)} s={`Último uso ${cuando(x.ultima)}`}
            valor={<button className="mini" disabled={!!yendo} onClick={() => pedir({ accion: "cerrar", id: x.id }, "cerrar-" + x.id)}>
              {yendo === "cerrar-" + x.id ? "Cerrando" : "Cerrar"}</button>} />)}
        </div><div className="pie">Si necesitas más, en tu cuenta puedes cambiar de plan.</div></div>
      </> : <>
        <h1 id="vd-titulo">Confirma este dispositivo</h1>
        <p>Es la primera vez que entras a tu Ónix desde aquí. {d.correo ? <>Se mandó un código a <b>{d.correo}</b>.</> : "Se mandó un código a tu correo."} Ponlo para seguir; vence en 15 minutos.</p>
        <form onSubmit={verificar}>
          <input className="campo vd-codigo" inputMode="numeric" autoComplete="one-time-code" maxLength={6} aria-label="Código de 6 dígitos"
            value={codigo} onChange={(e) => setCodigo(e.target.value.replace(/\D/g, "").slice(0, 6))} autoFocus />
          <div className="botones"><button className="btn" type="submit" disabled={codigo.length !== 6 || !!yendo}>{yendo === "verificar" ? "Revisando" : "Confirmar"}</button></div>
        </form>
        <div className="botones"><button className="btn borde" disabled={!!yendo} onClick={otro}>{yendo === "mandar" ? "Mandando" : "Mandar otro código"}</button></div>
        <p className="bv-tenue">Tu cuenta es personal: cada dispositivo nuevo se confirma así, y a tus otros dispositivos les llega un aviso.</p>
      </>}
      {msg && <p className="nota" role="alert">{msg}</p>}
      {d && <div className="botones"><button className="btn borde" onClick={salir}>Salir</button></div>}
    </div>
  </div>;
}

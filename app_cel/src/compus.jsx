// Tus compus: la PC, la Mac mini, la MacBook... cuantas quieras. Quién atiende ahorita (la primera prendida en tu
// orden), el estado y la versión de cada una, y qué hacer con ellas: renombrar, subir o bajar en el orden, reiniciar,
// actualizar o quitar. «Agregar compu» da un código de un solo uso y el comando ya armado para la compu nueva.
import { useEffect, useState } from "react";
import { api } from "./base.js";
import { Pantalla, Ico, Hoja, useAviso, Cara } from "./ui.jsx";
import { useAjustes } from "./ajustes.jsx";
import "./compus.css";

const ESTADO = { prendida: "Prendida", dormida: "Dormida", apagada: "Apagada", quitada: "Quitada" };
const SISTEMA = { mac: "Mac", windows: "Windows", linux: "Linux" };
const hace = (t) => {
  const s = Date.now() / 1000 - t;
  return s < 90 ? "ahorita" : s < 3600 ? `hace ${Math.round(s / 60)} min` : s < 86400 ? `hace ${Math.round(s / 3600)} h`
    : new Date(t * 1000).toLocaleDateString("es-MX", { day: "numeric", month: "short" });
};

export function TusCompus({ atras, de = "Ajustes" }) {
  const aviso = useAviso();
  const [d, setD] = useState(null);
  const [abierta, setAbierta] = useState(null);       // id de la compu con sus acciones abiertas
  const [agregar, setAgregar] = useState(false);
  const [yendo, setYendo] = useState("");
  const cargar = () => api("/app/compus").then(setD).catch((e) => setD((v) => v || { compus: [], error: e.message }));
  useEffect(() => {
    cargar();
    const id = setInterval(() => document.visibilityState === "visible" && cargar(), 10000);
    return () => clearInterval(id);
  }, []);
  const hacer = async (cuerpo, clave) => {
    setYendo(clave || cuerpo.accion);
    try { const r = await api("/app/compus", cuerpo); if (r.compus) setD(r); aviso(r.texto || "Listo"); return r; }
    catch (e) { aviso(e.message); }
    finally { setYendo(""); }
  };
  const lista = (d && d.compus) || [];
  const activas = lista.filter((c) => c.estado !== "quitada");
  const quitadas = lista.filter((c) => c.estado === "quitada");
  const mover = (c, paso) => {
    const ids = activas.map((x) => x.id);
    const i = ids.indexOf(c.id), j = i + paso;
    if (j < 0 || j >= ids.length) return;
    [ids[i], ids[j]] = [ids[j], ids[i]];
    hacer({ accion: "orden", orden: ids }, "orden-" + c.id);
  };

  return (
    <Pantalla titulo="Tus compus" recargar={cargar}
      sub={d ? (d.atiende ? `Ahorita te atiende ${d.atiende}` : "Ninguna compu prendida: te atiende tu nube") : "Viendo cuáles están prendidas…"}
      izq={<button className="atras" onClick={atras}><Ico.chevI /><span>{de}</span></button>}
      der={<button className="der-boton" onClick={() => setAgregar(true)}>Agregar</button>}>
      {d && d.pc_vieja && <div className="cmp-nota">Tu PC trae una versión vieja de Ónix ({d.pc_vieja.version || "sin versión"}): mientras no la actualices, ella atiende siempre que esté prendida, como antes.</div>}
      {!d ? null : !activas.length ? (
        <div className="cmp-vacio"><Cara tam={72} /><p>Todavía no hay compus en la lista. Se agregan solas cuando cada una tiene Ónix 4.58 o más nueva; para una compu nueva, toca Agregar.</p>
          <button className="btn" onClick={() => setAgregar(true)}>Agregar compu</button></div>
      ) : (
        <div className="grupo">
          <div className="cab"><span>En este orden atienden</span></div>
          <div className="lista">
            {activas.map((c, n) => (
              <Compu key={c.id} c={c} n={n} total={activas.length} abierta={abierta === c.id} nueva={d.version_nueva}
                abrir={() => setAbierta(abierta === c.id ? null : c.id)} mover={mover} hacer={hacer} yendo={yendo} />
            ))}
          </div>
          <div className="pie">La primera prendida contesta la app, el Pin y suena tus alarmas; si se apaga, sigue la siguiente. Con todas apagadas, tu nube.</div>
        </div>
      )}
      {activas.length > 0 && <Trabajos d={d} activas={activas} hacer={hacer} />}
      {quitadas.length > 0 && (
        <div className="grupo">
          <div className="cab"><span>Quitadas</span></div>
          <div className="lista">
            {quitadas.map((c) => (
              <div key={c.id} className="fila cmp-quitada">
                <span className="cuerpo"><div className="t">{c.nombre}</div><div className="s">No atiende ni suena · {SISTEMA[c.sistema] || "Compu"}</div></span>
                <span className="cmp-mini-acciones">
                  <button className="btn borde chico" disabled={!!yendo} onClick={() => hacer({ accion: "volver", id: c.id })}>Regresar</button>
                  <button className="btn borde chico peligro" disabled={!!yendo} onClick={() => hacer({ accion: "olvidar", id: c.id })}>Borrar</button>
                </span>
              </div>
            ))}
          </div>
          <div className="pie">Al quitar una compu agregada desde aquí, su llave deja de servir al instante. Las que se conectaron antes de la versión 4.63 usan la llave general de tu nube: si una se perdió, hay que cambiar esa llave (CAMBIAR_TOKEN) y volver a conectar las demás.</div>
        </div>
      )}
      <InstalarCompu titulo="Agregar compu" abierta={agregar} cerrar={() => { setAgregar(false); cargar(); }} />
    </Pantalla>
  );
}

function Compu({ c, n, total, abierta, abrir, mover, hacer, yendo, nueva }) {
  const [nombre, setNombre] = useState(null);
  const sub = [c.atiende ? "Atiende ahorita" : ESTADO[c.estado], SISTEMA[c.sistema], c.version && `Ónix ${c.version}`,
    c.estado !== "prendida" && c.visto && `visto ${hace(c.visto)}`].filter(Boolean).join(" · ");
  const cap = c.capacidades || {};
  const puede = [cap.whisper && "transcribe", cap.ffmpeg && "edita video", cap.gpu && "GPU", c.pin_cerca && "Pin cerca",
    cap.whatsapp && "WhatsApp"].filter(Boolean);
  return (
    <div className={"cmp" + (abierta ? " abierta" : "")}>
      <button className="fila con-icono" onClick={abrir} aria-expanded={abierta}>
        <span className="ico cmp-ico"><Ico.pc /><i className={"cmp-punto " + (c.atiende ? "atiende" : c.estado)} aria-hidden /></span>
        <span className="cuerpo">
          <div className="t">{c.nombre}{c.atrasada && <span className="cmp-atras">Actualizar</span>}</div>
          <div className="s">{sub}</div>
        </span>
        <span className="valor mono">{n + 1}</span>
      </button>
      {abierta && (
        <div className="cmp-acciones">
          {puede.length > 0 && <div className="cmp-puede">Puede: {puede.join(", ")}{!c.tailscale && c.estado === "prendida" ? " · sin Tailscale (la nube no le llega directo)" : ""}</div>}
          {nombre === null ? (
            <div className="cmp-botones">
              <button className="btn borde chico" disabled={n === 0 || !!yendo} onClick={() => mover(c, -1)} aria-label="Subir en el orden">Subir</button>
              <button className="btn borde chico" disabled={n === total - 1 || !!yendo} onClick={() => mover(c, 1)} aria-label="Bajar en el orden">Bajar</button>
              <button className="btn borde chico" onClick={() => setNombre(c.nombre)}>Renombrar</button>
            </div>
          ) : (
            <form className="cmp-renombrar" onSubmit={async (e) => { e.preventDefault(); const r = await hacer({ accion: "renombrar", id: c.id, nombre }); if (r && r.ok) setNombre(null); }}>
              <input autoFocus value={nombre} maxLength={40} onChange={(e) => setNombre(e.target.value)} aria-label="Nombre de la compu" />
              <button className="btn chico" disabled={!nombre.trim() || !!yendo}>Guardar</button>
              <button type="button" className="btn borde chico" onClick={() => setNombre(null)}>Cancelar</button>
            </form>
          )}
          <div className="cmp-botones">
            <button className={"btn chico" + (c.atrasada ? "" : " borde")} disabled={!!yendo} onClick={() => hacer({ accion: "actualizar", id: c.id }, "act-" + c.id)}>
              {yendo === "act-" + c.id ? "Mandando" : c.atrasada ? `Actualizar a ${nueva}` : "Actualizar"}</button>
            <button className="btn borde chico" disabled={!!yendo} onClick={() => hacer({ accion: "reiniciar", id: c.id }, "rei-" + c.id)}>
              {yendo === "rei-" + c.id ? "Mandando" : "Reiniciar Ónix"}</button>
            <button className="btn borde chico peligro" disabled={!!yendo} onClick={() => hacer({ accion: "quitar", id: c.id })}>Quitar</button>
          </div>
          {c.estado !== "prendida" && <div className="cmp-puede">Está {ESTADO[c.estado].toLowerCase()}: lo que le pidas le llega al prenderla.</div>}
        </div>
      )}
    </div>
  );
}

// quién hace lo pesado: grabaciones (resumir) y proyectos (videos). «Automático» = como antes.
function Trabajos({ d, activas, hacer }) {
  const opciones = [["auto", "Automático"], ...activas.map((c) => [c.id, c.nombre])];
  const Elegir = ({ que, titulo, auto }) => (
    <label className="fila cmp-elegir">
      <span className="cuerpo"><div className="t">{titulo}</div><div className="s">{d[que] === "auto" ? auto : "Si está apagada, la siguiente prendida"}</div></span>
      <select value={d[que] || "auto"} onChange={(e) => hacer({ accion: que, valor: e.target.value })} aria-label={titulo}>
        {opciones.map(([v, n]) => <option key={v} value={v}>{n}</option>)}
      </select>
    </label>
  );
  return (
    <div className="grupo">
      <div className="cab"><span>Lo pesado</span></div>
      <div className="lista">
        <Elegir que="grabaciones" titulo="Resume tus grabaciones" auto="La primera Mac prendida; si no hay, tu nube" />
        <Elegir que="proyectos" titulo="Edita tus proyectos" auto="La que atiende y luego las demás, nunca la nube" />
      </div>
    </div>
  );
}

function Copiar({ texto, grande }) {
  const aviso = useAviso();
  const copiar = async () => {
    try { await navigator.clipboard.writeText(texto); aviso("Copiado"); } catch (e) { aviso("Mantén presionado para copiar"); }
  };
  return <button className={"cmp-copiar mono" + (grande ? " grande" : "")} onClick={copiar}>{texto}<span>Copiar</span></button>;
}

const MI_SISTEMA = /Windows/i.test(navigator.userAgent) ? "windows"
  : /Linux/i.test(navigator.userAgent) && !/Android/i.test(navigator.userAgent) ? "linux" : "mac";

// «Instalar en tu computadora» (Ajustes, hasta arriba) y «Agregar compu» (Tus compus): escoges Mac, Windows o Linux y
// con un botón se baja el instalador, ya conectado contigo (el código va dentro y sirve una hora, una sola vez)
export function InstalarCompu({ abierta, cerrar, titulo = "Instalar en tu computadora" }) {
  const aviso = useAviso();
  const { a } = useAjustes();
  const cliente = !!(a && a.cliente);
  const [sis, setSis] = useState(MI_SISTEMA);
  const [c, setC] = useState(null);               // {codigo, direccion, instalador, instalador_mac, vence}
  const [hayExe, setHayExe] = useState(null);
  const [ahora, setAhora] = useState(Date.now());
  const pedir = async () => {
    try {
      const r = await api("/app/vincular", { compu: true, instalador: true });
      setC({ ...r, vence: Date.now() + 3600000 });
    } catch (e) { aviso(e.message); }
  };
  useEffect(() => { if (abierta && !c && sis !== "linux") pedir(); }, [abierta, sis]);
  useEffect(() => {
    if (!abierta) { setC(null); return; }
    fetch("/descargar/hay").then((r) => r.json()).then((h) => setHayExe(!!h.hay)).catch(() => setHayExe(null));
    const id = setInterval(() => setAhora(Date.now()), 1000);
    return () => clearInterval(id);
  }, [abierta]);
  const resta = c ? Math.max(0, Math.round((c.vence - ahora) / 1000)) : 0;
  const numero = c ? String(c.codigo || "").replace(/\s/g, "") : "";
  const dir = c ? "https://" + String(c.direccion || "").replace(/^https?:\/\//, "") : "https://" + location.host;
  const mac = `curl -fsSL ${dir}/descargar/mac.sh | bash -s ${numero}`;
  const git = `git clone https://github.com/GAMX-28/onix-open.git ~/dev/onix; cd ~/dev/onix && bash INSTALAR_MAC.command && bash VINCULAR_COMPU.command ${dir} ${numero}`;
  const exe = c && c.instalador ? dir + c.instalador : "";
  const zipMac = c && c.instalador_mac ? dir + c.instalador_mac : "";
  const enCompu = !/iPhone|iPad|Android/i.test(navigator.userAgent);
  const reloj = `${Math.floor(resta / 60)}:${String(resta % 60).padStart(2, "0")}`;
  const desdeCel = (link) => <>
    <li>Esto se hace en tu compu. Ahí abre el navegador, entra a <b>{dir.replace("https://", "")}</b> con tu cuenta y ve a Ajustes, Instalar en tu computadora.</li>
    <li>O manda este link a tu compu y ábrelo allá:</li>
    <Copiar texto={link} />
  </>;
  return (
    <Hoja abierta={abierta} cerrar={cerrar} titulo={titulo}>
      <div className="cmp-hoja">
        <div className="cmp-sis tres" role="tablist">
          {[["mac", "Mac"], ["windows", "Windows"], ["linux", "Linux"]].map(([k, n]) => (
            <button key={k} role="tab" aria-selected={sis === k} className={sis === k ? "si" : ""} onClick={() => setSis(k)}>{n}</button>
          ))}
        </div>
        {sis === "linux" ? (
          <>
            <p className="cmp-txt">Ónix para Linux todavía no está listo. Mientras, en tu compu con Linux abre el navegador y entra a <b>{dir.replace("https://", "")}</b>: ahí tienes toda la app, igual que en el cel.</p>
          </>
        ) : !c ? <p className="cmp-txt">Preparando tu instalador</p> : resta === 0 ? (
          <><p className="cmp-txt">Ya caducó.</p><button className="btn" onClick={pedir}>Darme otro</button></>
        ) : sis === "mac" ? (
          <>
            <ol className="cmp-pasos">
              {enCompu ? <>
                <li>Toca el botón. Se baja «Instalar Ónix» a tu carpeta de Descargas, ya conectado contigo.</li>
                <a className="btn" href={zipMac} download>Bajar Ónix para Mac</a>
                <li>Ábrelo con doble clic. Como Ónix todavía no está firmado por Apple, la Mac te va a decir que no lo puede verificar: toca <b>Listo</b>, ve a <b>Ajustes del Sistema</b>, <b>Privacidad y seguridad</b>, baja hasta el final y toca <b>Abrir de todas formas</b>.</li>
                <li>Se abre la Terminal y se instala solo. Tarda unos minutos. Cuando la Mac pida el micrófono, dale Permitir. Al terminar aparece en tu lista de compus.</li>
              </> : desdeCel(zipMac)}
            </ol>
            <p className="cmp-txt">El instalador sirve una sola vez y por {reloj}. No necesitas instalar nada más.</p>
            <details className="cmp-mas"><summary>Sin avisos de la Mac: con la Terminal</summary>
              <div className="cmp-txt">Abre la Terminal (Cmd y espacio, escribe Terminal), pega esto y dale Enter:</div>
              <Copiar texto={mac} />
            </details>
            <details className="cmp-mas"><summary>Si Ónix ya está instalado en esa Mac</summary>
              <div className="cmp-txt">Para cuando en Tus compus sale apagada aunque esté prendida. Abre la Terminal, pega esto y dale Enter: se vuelve a conectar sin reinstalar nada.</div>
              <Copiar texto={`cd ~/Onix 2>/dev/null || cd ~/dev/onix && bash VINCULAR_COMPU.command ${dir} ${numero}`} />
            </details>
            {!cliente && <details className="cmp-mas"><summary>Con GitHub (para programar en esa Mac)</summary><Copiar texto={git} /></details>}
          </>
        ) : hayExe === false ? (
          <p className="cmp-txt">El instalador para Windows se está preparando. Mientras, abre <b>{dir.replace("https://", "")}</b> en el navegador de tu PC: ahí tienes toda la app.</p>
        ) : (
          <>
            <ol className="cmp-pasos">
              {enCompu ? <>
                <li>Toca el botón. Se baja tu instalador a Descargas, ya conectado contigo.</li>
                <a className="btn" href={exe} download>Bajar Ónix para Windows</a>
                <li>Ábrelo. Si Windows dice «Windows protegió su PC», toca <b>Más información</b> y luego <b>Ejecutar de todas formas</b>. Siguiente hasta Terminar.</li>
                <li>Al terminar aparece en tu lista de compus.</li>
              </> : desdeCel(exe)}
            </ol>
            <p className="cmp-txt">El instalador sirve una sola vez y por {reloj}. No necesitas instalar nada más.</p>
            <details className="cmp-mas"><summary>Si Ónix ya está instalado en esa PC</summary>
              <div className="cmp-txt">Abre PowerShell en la carpeta de Ónix y pega:</div>
              <Copiar texto={`.\\VINCULAR_COMPU.bat ${dir} ${numero}`} />
            </details>
          </>
        )}
      </div>
    </Hoja>
  );
}

// Las piezas de los Grupos del Walkie que se usan en varias pantallas: el avatar, los textos de sistema y las hojas
// (nuevo grupo, unirse, invitar, quién quiere entrar y verificar el número de seguridad).
import { useEffect, useState } from "react";
import { Hoja, useAviso } from "../ui.jsx";
import { Qr, Escaner, leerQRdeFoto } from "../qr.jsx";
import { TIEMPOS } from "./mls.js";
import "./grupos.css";

export const NOMBRE_TIEMPO = { 3600: "1 hora", 86400: "24 horas", 604800: "7 días" };
// auditoría del cifrado (1 dic 2026, A1): se dice lo que sí se puede sostener. El servidor solo guarda paquetes
// cifrados, pero quien sirve la app podría cambiarla: por eso ya no dice «ni el servidor puede leerlo». Va sin punto
// final porque las pantallas le siguen otra frase.
export const LINEA_CIFRADO = "Cifrado de extremo a extremo: el servidor solo guarda paquetes cifrados. Verifiquen sus números en persona";
// duración de una nota: 0:07, 1:05 (igual que en el Walkie de amigos)
export const segs = (d) => { const s = Math.max(0, Math.round(d || 0)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };

export const Candado = () => (
  <svg width="13" height="13" viewBox="0 0 14 14" aria-hidden="true" className="gr-candado">
    <rect x="2.5" y="6" width="9" height="6.5" rx="1.6" fill="none" stroke="currentColor" strokeWidth="1.5" />
    <path d="M4.6 6V4.4a2.4 2.4 0 0 1 4.8 0V6" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
  </svg>
);
export const IcoQr = () => (
  <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
    <rect x="2.5" y="2.5" width="5" height="5" rx="1" /><rect x="10.5" y="2.5" width="5" height="5" rx="1" /><rect x="2.5" y="10.5" width="5" height="5" rx="1" />
    <path d="M10.5 10.5h2v2M15.5 10.5v.01M10.5 15.5h5v-2" />
  </svg>
);
export const IcoMas = () => (
  <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><path d="M9 3.5v11M3.5 9h11" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" /></svg>
);

// El avatar de un grupo: hasta tres caritas juntas, cada una con los ojos sobre el color de esa persona (el mismo
// color que en su Walkie). Sin color conocido, una carita gris.
export function GrupoAvatar({ colores = [], tam = 36 }) {
  const cs = colores.filter(Boolean).slice(0, 3);
  const lista = cs.length ? cs : [null];
  const n = lista.length, r = n === 1 ? tam / 2 : tam * 0.29;
  const pos = n === 1 ? [[0.5, 0.5]] : n === 2 ? [[0.35, 0.4], [0.65, 0.6]] : [[0.31, 0.35], [0.69, 0.35], [0.5, 0.69]];
  return (
    <svg className="gr-avatar" width={tam} height={tam} viewBox={`0 0 ${tam} ${tam}`} aria-hidden="true">
      {lista.map((c, i) => {
        const cx = pos[i][0] * tam, cy = pos[i][1] * tam;
        return (
          <g key={i}>
            <circle cx={cx} cy={cy} r={r} className={"gr-cara" + (c ? "" : " sin")} style={c ? { fill: c } : undefined} />
            <circle cx={cx - r * 0.3} cy={cy} r={Math.max(1, r * 0.13)} className={"gr-ojo" + (c ? "" : " sin")} />
            <circle cx={cx + r * 0.3} cy={cy} r={Math.max(1, r * 0.13)} className={"gr-ojo" + (c ? "" : " sin")} />
          </g>
        );
      })}
    </svg>
  );
}

// auditoría del cifrado (1 dic 2026, M1): solo la persona sabe cuántos cels tiene. Sale en la plática, en «Tu número»
// y la pantalla del grupo lo puede poner arriba cuando g.misOtrosCels > 0.
export const AVISO_CEL_PROPIO = "Tu cuenta tiene otro cel en este grupo que este cel no conoce";
// con cuántos cels entra alguien: «1 cel», «2 cels»
export const cuantosCels = (n) => (n === 1 ? "1 cel" : `${n} cels`);

// los avisos de sistema que la plática pinta resaltados (algo de seguridad que la persona tiene que ver)
const AVISOS_FUERTES = ["llave", "commit_raro", "atrasado", "cel_propio", "rol_servidor", "admin_falso", "cambio_sin_verificar", "falta_en_hub", "hueco"];
export const esAvisoFuerte = (m) => !!m && m.tipo === "sistema" && AVISOS_FUERTES.includes(m.que);

// los mensajes que pone cada app (el servidor no los sabe)
export function textoSistema(m) {
  const n = m.nombre || "Alguien";
  switch (m.que) {
    case "creaste": return "Creaste el grupo";
    case "entraste": return "Entraste al grupo. Solo ves lo que se mande desde ahora.";
    case "entro": return m.cels > 1 ? `${n} entró al grupo con ${m.cels} cels, sin verificar` : `${n} entró al grupo, sin verificar`;
    case "cel_propio": return `${AVISO_CEL_PROPIO}. Si no es tuyo, alguien más lee el grupo con tu cuenta: avisa a un admin.`;
    case "salio": return `${n} salió del grupo`;
    case "te_sacaron": return "Ya no estás en este grupo";
    case "llave": return `La llave de seguridad de ${n} cambió. Verifícala en persona.`;
    case "nombre": return n === "Tú" ? `Le pusiste «${m.texto}» al grupo` : `${n} le puso «${m.texto}» al grupo`;
    case "ilegible": return "Un mensaje no se pudo abrir en este cel";
    case "commit_raro": return "Llegó un cambio del grupo que no venía de un admin o no se pudo aplicar. Este cel lo ignoró.";
    case "hueco": return m.faltan > 1 ? `Pueden faltar ${m.faltan} mensajes de ${n}` : `Puede faltar un mensaje de ${n}`;
    case "falta_en_hub": return `El servidor ya no tiene a ${n} en este grupo, pero su cel sigue con las llaves. Si ya no debe estar, toca su nombre en Miembros y «Sacar del grupo».`;
    case "admin": return n === "Tú" ? "Ahora eres admin del grupo" : `${n} ahora es admin del grupo`;
    case "admin_falso": return `${n} quiso nombrar a un admin sin serlo. Este cel lo ignoró.`;
    case "rol_servidor": return m.propio ? "El servidor dice que eres admin, pero el grupo no te dio ese papel. En este cel no puedes cambiar el grupo."
      : `El servidor dice que ${n} es admin, pero el grupo no le dio ese papel. Este cel no le hace caso.`;
    case "cambio_sin_verificar": return m.propio ? "Otro cel de tu cuenta, que este cel no conoce, cambió el grupo. Si no es tuyo, avisa a un admin."
      : `Un cel sin verificar de ${n} cambió el grupo. Comparen sus números en persona.`;
    case "atrasado": return "Este cel se quedó atrás del grupo y ya no puede abrir lo nuevo. Sal y pide que te vuelvan a invitar.";
    default: return "";
  }
}

// ------------------------------------------------------------ nuevo grupo
export function HojaNuevoGrupo({ abierta, cerrar, cliente, listo }) {
  const aviso = useAviso();
  const [nombre, setNombre] = useState("");
  const [ttl, setTtl] = useState(604800);
  const [yendo, setYendo] = useState(false);
  useEffect(() => { if (abierta) { setNombre(""); setTtl(604800); } }, [abierta]);
  const crear = async () => {
    const n = nombre.trim();
    if (!n || yendo || !cliente) return;
    setYendo(true);
    try { const id = await cliente.crearGrupo(n, ttl); cerrar(); listo && listo(id, n); } catch (e) { aviso(e.message); }
    setYendo(false);
  };
  return (
    <Hoja abierta={abierta} cerrar={cerrar} titulo="Nuevo grupo">
      <div className="pad gr-hoja">
        <div className="etiq">Nombre del grupo</div>
        <input className="campo" placeholder="Por ejemplo, Los del taller" maxLength={60} value={nombre} autoComplete="off"
          onChange={(e) => setNombre(e.target.value)} onKeyDown={(e) => e.key === "Enter" && crear()} />
        <div className="etiq">Los mensajes se borran solos después de</div>
        <div className="rejilla tres gr-tiempos">
          {TIEMPOS.map((s) => <button key={s} aria-pressed={ttl === s} onClick={() => setTtl(s)}>{NOMBRE_TIEMPO[s]}</button>)}
        </div>
        <p className="gr-nota-cifrado"><Candado /> {LINEA_CIFRADO}. Solo entra quien tú aceptes.</p>
        <div className="botones sin-lados">
          <button className="btn" disabled={!nombre.trim() || yendo} onClick={crear}>{yendo ? "Creando grupo" : "Crear grupo"}</button>
        </div>
      </div>
    </Hoja>
  );
}

// ------------------------------------------------------------ unirse con un código o su QR
export function HojaUnirse({ abierta, cerrar, cliente, listo }) {
  const aviso = useAviso();
  const [texto, setTexto] = useState("");
  const [yendo, setYendo] = useState(false);
  const [escanear, setEscanear] = useState(false);
  useEffect(() => { if (!abierta) { setTexto(""); setEscanear(false); } }, [abierta]);
  const unir = async (t) => {
    const codigo = String(t ?? texto).trim();
    if (!codigo || yendo || !cliente) return;
    setYendo(true);
    try {
      const id = await cliente.unirse(codigo);
      aviso("Listo: cuando un admin te acepte, el grupo se abre solo");
      cerrar(); listo && listo(id);
    } catch (e) { aviso(e.message); }
    setYendo(false);
  };
  const camara = typeof window !== "undefined" && window.isSecureContext && navigator.mediaDevices && navigator.mediaDevices.getUserMedia;
  const deFoto = async (f) => {
    if (!f) return;
    try { const t = await leerQRdeFoto(f); if (t) { setTexto(t); unir(t); } else aviso("No se ve el QR en la foto. Acércate más y que salga completo."); }
    catch (e) { aviso("No se pudo leer la foto"); }
  };
  return (
    <Hoja abierta={abierta} cerrar={cerrar} titulo="Unirme a un grupo">
      <div className="pad gr-hoja">
        <p className="gr-explica">Escribe el código que te pasaron o escanea su QR. Entras cuando un admin del grupo te acepte.</p>
        {escanear && <Escaner listo={(t) => { setEscanear(false); setTexto(t); unir(t); }} />}
        <input className="campo" placeholder="Código del grupo" value={texto} autoCapitalize="characters" autoComplete="off" spellCheck={false}
          onChange={(e) => setTexto(e.target.value)} onKeyDown={(e) => e.key === "Enter" && unir()} />
        <div className="botones sin-lados gr-dos">
          {!escanear && (camara
            ? <button className="btn borde" onClick={() => setEscanear(true)}>Escanear QR</button>
            : <label className="btn borde gr-label">Escanear QR<input type="file" accept="image/*" capture="environment" hidden onChange={(e) => { deFoto(e.target.files[0]); e.target.value = ""; }} /></label>)}
          <button className="btn" disabled={!texto.trim() || yendo} onClick={() => unir()}>{yendo ? "Pidiendo entrar" : "Pedir entrar"}</button>
        </div>
      </div>
    </Hoja>
  );
}

// ------------------------------------------------------------ invitar: código grande y QR
export function HojaInvitar({ abierta, cerrar, cliente, grupo, nombre }) {
  const aviso = useAviso();
  const [inv, setInv] = useState(null);
  const pedir = () => {
    setInv(null);
    cliente.invitar(grupo).then(setInv).catch((e) => aviso(e.message));
  };
  useEffect(() => { if (abierta && cliente) pedir(); }, [abierta, cliente]);
  const mensaje = inv ? `Entra a mi grupo${nombre ? ` «${nombre}»` : ""} del Walkie de Ónix con este código: ${inv.codigo} (sirve 24 horas). En tu app: Pin, Walkie, Unirme a un grupo.` : "";
  const compartir = async () => {
    try { if (navigator.share) { await navigator.share({ text: mensaje }); return; } } catch (e) { if (e && e.name === "AbortError") return; }
    try { await navigator.clipboard.writeText(mensaje); aviso("Copiado: pégalo en WhatsApp o donde quieras"); } catch (e) { aviso("Mantén presionado el código para copiarlo"); }
  };
  return (
    <Hoja abierta={abierta} cerrar={cerrar} titulo="Invitar al grupo">
      <div className="pad gr-hoja gr-invitar">
        {inv ? <Qr texto={`ONIX-GRUPO:${inv.codigo}`} etiqueta="Código QR para entrar al grupo" /> : <div className="wk-qr vacio" />}
        <div className="gr-codigo" aria-label={inv ? `Código ${inv.codigo.split("").join(" ")}` : "Preparando el código"}>{inv ? inv.codigo : " "}</div>
        <p className="gr-explica centro">Quien lo use queda esperando hasta que lo aceptes. Sirve una vez y dura 24 horas.</p>
        <div className="botones sin-lados">
          <button className="btn" disabled={!inv} onClick={compartir}>Compartir código</button>
          <button className="btn borde" disabled={!inv} onClick={pedir}>Hacer otro código</button>
        </div>
      </div>
    </Hoja>
  );
}

// ------------------------------------------------------------ quién quiere entrar
// Nadie que pide entrar está verificado: su nombre lo pone el servidor. Aceptar pide un segundo toque.
// El primer toque en «Aceptar» pregunta con cuántos cels entraría (M1) y lo enseña; el segundo acepta justo esos.
const SEGURO_MS = 12000;
const subPendiente = (p, s) => (s ? (s.cels === null ? "Salió y volvió a pedir entrar. Sin verificar."
    : s.cels > 1 ? `Entra con ${cuantosCels(s.cels)}. Si solo tiene uno, no aceptes: el otro no es suyo.`
    : "Entra con 1 cel. Sin verificar: el nombre lo pone el servidor.")
  : p.por_quitar ? "Salió y volvió a pedir entrar. Sin verificar."
  : !p.con_llaves ? "Todavía no tiene llaves: que abra Grupos en su app."
  : "Sin verificar: el nombre lo pone el servidor.");
export function ListaPendientes({ cliente, grupo, pendientes, alTerminar }) {
  const aviso = useAviso();
  const [haciendo, setHaciendo] = useState({});
  const [seguro, setSeguro] = useState({});                       // cuenta -> { t, cels }: el primer toque en «Aceptar»
  const vigente = (p) => (seguro[p.cuenta] && Date.now() - seguro[p.cuenta].t < SEGURO_MS ? seguro[p.cuenta] : null);
  const hacer = async (p, que) => {
    const s = vigente(p);
    setHaciendo((h) => ({ ...h, [p.cuenta]: que }));
    try {
      if (que === "aceptar" && !s) {
        const r = await cliente.porEntrar(grupo, p.cuenta);
        if (r.cels === 0) aviso("Esa persona todavía no tiene llaves listas. Pídele que abra Grupos en su app.");
        else {
          setSeguro((x) => ({ ...x, [p.cuenta]: { t: Date.now(), cels: r.cels } }));
          setTimeout(() => setSeguro((x) => ({ ...x })), SEGURO_MS + 100);       // que el botón regrese a «Aceptar»
        }
      } else if (que === "aceptar") {
        await cliente.aprobar(grupo, p.cuenta, s.cels === null ? {} : { cels: s.cels });
        aviso(`${p.nombre || "Ya"} está en el grupo`);
        alTerminar && alTerminar();
      } else { await cliente.rechazar(grupo, p.cuenta); aviso(`No aceptaste a ${p.nombre || "esa persona"}`); alTerminar && alTerminar(); }
    } catch (e) {
      aviso(e.message);
      if (e.codigo === "cels") setSeguro((x) => { const y = { ...x }; delete y[p.cuenta]; return y; });
    }
    setHaciendo((h) => { const x = { ...h }; delete x[p.cuenta]; return x; });
  };
  if (!pendientes.length) return <p className="gr-explica">Nadie está esperando.</p>;
  return (
    <div className="gr-pendientes">                              {/* sin .lista: en una hoja se pinta del color de los botones */}
      {pendientes.map((p) => (
        <div key={p.cuenta} className="fila con-icono gr-pendiente">
          <span className="ico"><GrupoAvatar colores={[p.color]} tam={32} /></span>
          <span className="cuerpo"><div className="t">{p.nombre || "Alguien"}</div><div className="s">{subPendiente(p, vigente(p))}</div></span>
          <span className="gr-acciones">
            <button className="btn borde peligro-t" disabled={!!haciendo[p.cuenta]} onClick={() => hacer(p, "rechazar")}>{haciendo[p.cuenta] === "rechazar" ? "Rechazando" : "Rechazar"}</button>
            <button className="btn borde" disabled={!!haciendo[p.cuenta]} onClick={() => hacer(p, "aceptar")}>
              {haciendo[p.cuenta] === "aceptar" ? (vigente(p) ? "Aceptando" : "Revisando") : vigente(p) ? "Sí, aceptar" : "Aceptar"}</button>
          </span>
        </div>
      ))}
    </div>
  );
}
export function HojaPendientes({ abierta, cerrar, cliente, grupo, pendientes }) {
  return (
    <Hoja abierta={abierta} cerrar={cerrar} titulo="Quieren entrar">
      <div className="pad gr-hoja">
        <ListaPendientes cliente={cliente} grupo={grupo} pendientes={pendientes} alTerminar={() => pendientes.length <= 1 && cerrar()} />
        <p className="gr-explica">Al aceptar a alguien, su cel recibe las llaves del grupo: puede leer lo que se mande desde ese momento, no lo de antes. El nombre lo pone el servidor: cuando entre, compara su número en persona.</p>
      </div>
    </Hoja>
  );
}

// ------------------------------------------------------------ número de seguridad
export function Numero({ numero }) {
  return (
    <div className="gr-numero" role="text" aria-label={`Número de seguridad: ${numero.join(" ")}`}>
      {numero.map((g, i) => <span key={i}>{g}</span>)}
    </div>
  );
}

export function HojaVerificar({ abierta, cerrar, cliente, grupo, miembro, esAdmin, recargar, alQuitar, alOlvidar }) {
  const aviso = useAviso();
  const [escanear, setEscanear] = useState(false);
  const [quitar, setQuitar] = useState(0);
  const [olvidar, setOlvidar] = useState(0);
  const [yendo, setYendo] = useState(false);
  useEffect(() => { if (!abierta) { setEscanear(false); setQuitar(0); setOlvidar(0); } }, [abierta]);
  if (!miembro) return <Hoja abierta={false} cerrar={cerrar} />;
  const varios = miembro.dispositivos.length > 1;
  const otrosMios = miembro.yo ? miembro.dispositivos.filter((d) => !d.yo) : [];
  const todos = miembro.dispositivos.every((d) => d.verificado);
  const escaneado = async (t) => {
    setEscanear(false);
    const r = await cliente.verificarCodigo(t);
    // B4: con varios cels en la cuenta, escanear uno no deja verificada a la persona
    const falta = r.faltan === 1 ? "falta otro" : `faltan otros ${r.faltan}`;
    aviso(!r.ok ? r.motivo : r.propio ? (r.faltan ? `Ese cel tuyo quedó verificado; ${falta}` : "Listo: tu otro cel quedó verificado")
      : r.faltan ? `Este cel de ${r.nombre} quedó verificado; ${falta}` : `Listo: ${r.nombre} quedó verificado`);
    recargar && recargar();
  };
  const marcar = async (d) => {
    await cliente.marcarVerificado(miembro.cuenta, d.dispositivo, !d.verificado);
    recargar && recargar();
  };
  const sacar = async () => {
    if (Date.now() - quitar > 4000) { setQuitar(Date.now()); return; }
    setYendo(true);
    try { await cliente.quitar(grupo, miembro.cuenta); aviso(`${miembro.nombre} ya no está en el grupo`); cerrar(); alQuitar && alQuitar(); }
    catch (e) { aviso(e.message); }
    setYendo(false); setQuitar(0);
  };
  // «Borrar mis llaves de este cel»: el hub da de baja este dispositivo y aquí se borra todo lo de los grupos
  const borrarLlaves = async () => {
    if (Date.now() - olvidar > 4000) { setOlvidar(Date.now()); return; }
    setYendo(true);
    try { await cliente.olvidarEsteCel(); aviso("Listo: este cel ya no tiene llaves de grupos"); cerrar(); alOlvidar && alOlvidar(); }
    catch (e) { aviso(e.message); }
    setYendo(false); setOlvidar(0);
  };
  return (
    <Hoja abierta={abierta} cerrar={cerrar} titulo={miembro.yo ? "Tu número de seguridad" : `Verificar a ${miembro.nombre}`}>
      <div className="pad gr-hoja gr-verificar">
        {miembro.yo ? (
          <>
            {miembro.dispositivos.filter((d) => d.yo).map((d) => (
              <div key={d.dispositivo} className="gr-mio">
                <Qr texto={d.codigo} etiqueta="Tu código QR de seguridad" />
                <Numero numero={d.numero} />
              </div>
            ))}
            <p className="gr-explica">Que la otra persona lo escanee desde su cel: Mensajes, este chat, el nombre de arriba y luego el tuyo. También pueden comparar los números en voz alta.</p>
            {otrosMios.length > 0 && (
              <>
                {otrosMios.some((d) => !d.verificado) && <div className="gr-estado-ver">{AVISO_CEL_PROPIO}</div>}
                <p className="gr-explica">Si es tuyo, abre ahí este grupo, Miembros y tu nombre, y compara los números. Si no es tuyo, alguien más lee el grupo con tu cuenta: pide a un admin que te saque y vuelve a entrar con un código nuevo.</p>
                {otrosMios.map((d, i) => (
                  <div key={d.dispositivo} className="gr-dispositivo">
                    <div className="etiq">Otro cel de tu cuenta{otrosMios.length > 1 ? ` ${i + 1}` : ""}{d.verificado ? ", verificado" : ", sin verificar"}</div>
                    <Numero numero={d.numero} />
                    <button className="btn borde" onClick={() => marcar(d)}>{d.verificado ? "Quitar verificación" : "Es mío y son iguales: marcar como verificado"}</button>
                  </div>
                ))}
                {escanear && <Escaner listo={escaneado} />}
                {!escanear && <div className="botones sin-lados"><button className="btn borde" onClick={() => setEscanear(true)}>Escanear el QR de mi otro cel</button></div>}
              </>
            )}
            <div className="botones sin-lados">
              <button className="btn borde peligro-t" disabled={yendo} onClick={borrarLlaves}>
                {yendo ? "Borrando tus llaves" : Date.now() - olvidar < 4000 ? "Toca otra vez para borrarlas" : "Borrar mis llaves de este cel"}
              </button>
            </div>
            <p className="gr-explica">Si las borras, este cel deja todos sus grupos y para volver te tienen que invitar otra vez.</p>
          </>
        ) : (
          <>
            <div className={"gr-estado-ver" + (todos ? " si" : "")}>{todos ? "Verificado" : "Sin verificar"}</div>
            <p className="gr-explica centro">En su cel: Mensajes, este chat, el nombre de arriba y luego su propio nombre. Si ve los mismos 60 números, nadie se metió entre ustedes.</p>
            {miembro.dispositivos.map((d, i) => (
              <div key={d.dispositivo} className="gr-dispositivo">
                {varios && <div className="etiq">Cel {i + 1}{d.verificado ? ", verificado" : ""}</div>}
                <Numero numero={d.numero} />
                <button className="btn borde" onClick={() => marcar(d)}>{d.verificado ? "Quitar verificación" : "Son iguales: marcar como verificado"}</button>
              </div>
            ))}
            {escanear && <Escaner listo={escaneado} />}
            <div className="botones sin-lados">
              {!escanear && <button className="btn" onClick={() => setEscanear(true)}>Escanear su QR</button>}
              {esAdmin && (
                <button className="btn borde peligro-t" disabled={yendo} onClick={sacar}>
                  {yendo ? "Sacando del grupo" : Date.now() - quitar < 4000 ? `Toca otra vez para sacar a ${miembro.nombre}` : "Sacar del grupo"}
                </button>
              )}
            </div>
          </>
        )}
      </div>
    </Hoja>
  );
}

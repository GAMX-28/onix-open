// Mensajes: la información de un chat o de un grupo. Verificación (la misma hoja de números y QR de los grupos),
// miembros con «Admin» y su estado, silenciar, buscar en el chat y salir. Y las dos líneas que siempre se dicen: qué
// no va cifrado (el Walkie) y que el asistente no lee estos chats.
import { useEffect, useMemo, useState } from "react";
import { hora, dia } from "../base.js";
import { Pantalla, Fila, Ico, Esqueleto, Hoja, useAviso } from "../ui.jsx";
import { GrupoAvatar, HojaVerificar, HojaInvitar, ListaPendientes, NOMBRE_TIEMPO } from "../grupos/hojas.jsx";
import { useMensajes } from "./gancho.js";
import { marcas, asegurarDirecto, borrarChat, vistosPrendidos, olvidarEspera, vaciarCola } from "./tienda.js";
import { leerCita, LINEA_CIFRADO, QUE_VE_LA_NUBE, PIE_QUE_VE } from "./logica.js";
import { Avatar, Seguridad, IcoAntena, IcoCandado, IcoOjos, IcoCampana, IcoSinCampana, IcoLupa, IcoPalomita, IcoPalomitas, IcoSalir, IcoX, IcoPersonaMas, IcoBasura } from "./piezas.jsx";

const sinAcentos = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

function Encontrado({ texto, q }) {
  const i = sinAcentos(texto).indexOf(sinAcentos(q));
  if (i < 0 || !q) return texto;
  const a = Math.max(0, i - 24);
  return <span className="mj-encontrado">{a > 0 ? "…" : ""}{texto.slice(a, i)}<mark>{texto.slice(i, i + q.length)}</mark>{texto.slice(i + q.length, i + q.length + 60)}</span>;
}

// «Qué ve tu nube» (5.98): lo honesto de una vez, sin «anónimo» ni «inhackeable»
export function HojaQueVe({ abierta, cerrar }) {
  return (
    <Hoja abierta={abierta} cerrar={cerrar} titulo="Qué ve tu nube">
      <div className="mj-que-ve">
        {QUE_VE_LA_NUBE.map((g) => (
          <div key={g.titulo} className="grupo">
            <div className="cab"><span>{g.titulo}</span></div>
            <div className="lista">
              {g.filas.map(([t, s]) => <div key={t} className="mj-renglon sin-ico"><div><b>{t}</b>{s}</div></div>)}
            </div>
          </div>
        ))}
        <p className="pie">{PIE_QUE_VE}</p>
      </div>
    </Hoja>
  );
}

export function InfoChat({ tipo, chat: chatId, titulo, verificar: verificarAlAbrir, abrir, atras }) {
  const aviso = useAviso();
  const mj = useMensajes();
  const { cliente } = mj;
  const clave = (tipo === "amigo" ? "a:" : "g:") + chatId;
  const c = mj.chats.find((x) => x.clave === clave) || null;
  const gid = tipo === "grupo" ? chatId : c && c.gid;
  const g = gid ? mj.vista.grupos.find((x) => x.id === gid) || null : null;
  const nombre = (c && c.titulo) || titulo || "Chat";
  const corto = nombre.split(" ")[0];
  const [datos, setDatos] = useState(null);
  const [ver, setVer] = useState(null);
  const [verAbierta, setVerAbierta] = useState(false);
  const [hojaInvitar, setHojaInvitar] = useState(false);
  const [queVe, setQueVe] = useState(false);
  const [salir, setSalir] = useState(0);
  const [yendo, setYendo] = useState(false);
  const [buscando, setBuscando] = useState(false);
  const [q, setQ] = useState("");
  const [msjs, setMsjs] = useState([]);
  const [abrioSolo, setAbrioSolo] = useState(false);
  const [abriendo, setAbriendo] = useState(false);
  const [deNuevo, setDeNuevo] = useState(0);              // «Empezar de nuevo»: el segundo toque confirma
  const [mio, setMio] = useState(null);                   // tu número sin chat abierto todavía (es el mismo en todos)
  const [borrarYa, setBorrarYa] = useState(0);            // «Borrar chat»: el segundo toque confirma
  const [perdido, setPerdido] = useState("");             // el chat que el hub tiene y este cel ya no (lo dijo «Empezar»)

  const cargar = async () => {
    if (!cliente || !gid) { setDatos({ miembros: [], pendientes: [] }); return; }
    const d = await cliente.miembros(gid);
    setDatos(d);
    setVer((v) => (v ? d.miembros.find((m) => m.cuenta === v.cuenta) || null : v));
  };
  useEffect(() => { cargar().catch((e) => aviso(e.message)); }, [cliente, mj.vista, gid]);
  useEffect(() => {                                        // llegó desde «El número cambió. Toca para verificar»
    if (abrioSolo || !verificarAlAbrir || !datos) return;
    const m = datos.miembros.find((x) => x.cuenta === verificarAlAbrir);
    if (m) { setVer(m); setVerAbierta(true); setAbrioSolo(true); }
  }, [datos]);
  useEffect(() => {
    if (!buscando || !cliente || !c) return;
    Promise.all(c.gids.map((id) => cliente.mensajes(id).catch(() => []))).then((l) => setMsjs(l.flat().filter((m) => m.tipo === "texto").sort((a, b) => b.t - a.t)));
  }, [buscando, cliente, mj.vista]);
  const hallados = useMemo(() => (q.trim().length < 2 ? [] : msjs.filter((m) => sinAcentos(leerCita(m.texto).texto).includes(sinAcentos(q.trim()))).slice(0, 40)), [q, msjs]);

  const esAdmin = tipo === "grupo" && g && g.rol === "admin";
  const amigoM = tipo === "amigo" && datos ? datos.miembros.find((m) => m.cuenta === chatId) : null;
  const yoM = (datos && datos.miembros.find((m) => m.yo)) || mio;
  // los chats de dos con este amigo que este cel conoce, aunque no tenga sus llaves (2 dic 2026: con un chat que el hub
  // tenía y este cel ya no, «Empezar el chat cifrado» no hacía nada y no decía por qué)
  const dirs = tipo === "amigo" && c ? c.gids.map((id) => mj.vista.grupos.find((y) => y.id === id)).filter(Boolean) : [];
  // (o el que dijo el hub al tocar «Empezar»: si borraste tus llaves, la lista a veces todavía no lo trae)
  const sinLlaves = !c || c.gid ? null : dirs.find((x) => x.activo === "sin_llaves" || x.activo === "roto") || (perdido ? { id: perdido, activo: "sin_llaves" } : null);
  const esperando = !c || c.gid || sinLlaves ? null : dirs.find((x) => x.activo === "pendiente") || null;
  useEffect(() => {                                        // «Tu número de seguridad» también sin chat abierto
    if (!cliente || tipo !== "amigo" || (datos && datos.miembros.some((m) => m.yo))) return;
    let vivo = true;
    cliente.miNumero().then((n) => {
      if (!vivo || !cliente.dispositivo) return;
      setMio({ cuenta: cliente.dispositivo.cuenta, nombre: "Tú", rol: "miembro", yo: true,
        dispositivos: [{ dispositivo: cliente.dispositivo.id, yo: true, numero: n.numero, codigo: n.codigo, verificado: false }] });
    }).catch(() => {});
    return () => { vivo = false; };
  }, [cliente, datos, tipo]);
  const tieneWalkie = tipo === "amigo" && c && (c.visto || (mj.amigos.find((a) => a.id === chatId) || {}).ultimo);
  const estadoDe = (m) => (m.yo ? "Tu número de seguridad" : m.dispositivos.every((d) => d.verificado) ? "Verificado" : "Sin verificar");
  const alVerificar = () => { cargar().catch(() => {}); if (tipo === "amigo") marcas.cambioVisto(chatId); };
  const irse = async () => {
    if (Date.now() - salir > 4000) { setSalir(Date.now()); setTimeout(() => setSalir((x) => (Date.now() - x >= 4000 ? 0 : x)), 4100); return; }
    setYendo(true);
    try {
      await cliente.salir(gid);
      aviso(tipo === "grupo" ? "Saliste del grupo" : "El chat cifrado se cerró");
      atras(); if (tipo === "grupo") atras();
    } catch (e) { aviso(e.message); setYendo(false); }
  };
  const borrarEsteChat = async () => {
    if (Date.now() - borrarYa > 4000) { setBorrarYa(Date.now()); setTimeout(() => setBorrarYa((x) => (Date.now() - x >= 4000 ? 0 : x)), 4100); return; }
    setBorrarYa(0);
    try { await borrarChat(cliente, c); aviso("Chat borrado de este dispositivo"); atras(); } catch (e) { aviso(e.message || "No se pudo borrar"); }
  };
  const irAlMensaje = (m) => { atras(); document.dispatchEvent(new CustomEvent("onix-mj-ir", { detail: { clave, id: m.id } })); };
  // Empezar el chat cifrado: siempre dice qué pasó (antes, si no quedaba listo, no pasaba nada a la vista)
  const empezar = async () => {
    if (abriendo) return;
    if (!cliente) return aviso("Los mensajes cifrados todavía están cargando. Intenta en un momento.");
    setAbriendo(true);
    try {
      const r = await asegurarDirecto(cliente, chatId);
      if (r.listo) { olvidarEspera(chatId); vaciarCola(cliente); }
      if (r.listo) aviso(`Listo: el chat cifrado con ${corto} quedó abierto`);
      else if (r.estado === "esperando") aviso(`${corto} tiene que abrir Mensajes en su cel una vez. Después se arma solo.`);
      else if (r.estado === "pendiente") aviso(`Ya está pedido: se abre solo en cuanto llegue la respuesta de ${corto}`);
      else if (r.estado === "sin_llaves") { setPerdido(r.gid); aviso("Este cel ya no tiene las llaves de ese chat: toca «Empezar de nuevo»."); }
      else if (r.estado === "intruso") aviso("Ese chat tiene a alguien más. Ciérralo y empieza uno nuevo.");
    } catch (e) { aviso(e.status === 429 ? "El servidor pidió esperar un minuto. Intenta otra vez en un momento." : e.message || "No se pudo abrir el chat cifrado"); }
    setAbriendo(false);
  };
  // este cel perdió las llaves (se borraron los datos de la app, o es otro cel): el chat anterior se cierra para los
  // dos y se abre uno nuevo. Con el segundo toque.
  const empezarDeNuevo = async () => {
    if (Date.now() - deNuevo > 4000) { setDeNuevo(Date.now()); setTimeout(() => setDeNuevo((x) => (Date.now() - x >= 4000 ? 0 : x)), 4100); return; }
    setDeNuevo(0); setAbriendo(true);
    try {
      const cerrar = new Set([...dirs.filter((x) => x.activo !== "fuera").map((x) => x.id), ...(perdido ? [perdido] : [])]);
      for (const id of cerrar) await cliente.salir(id);
      setPerdido("");
      const r = await asegurarDirecto(cliente, chatId);
      aviso(r.listo ? `Listo: chat cifrado nuevo con ${corto}. Vuelvan a verificarse.` : `Listo. Se termina de armar cuando ${corto} abra Mensajes.`);
    } catch (e) { aviso(e.message || "No se pudo empezar de nuevo"); }
    setAbriendo(false);
  };
  const entrarAqui = async () => {
    setAbriendo(true);
    try { await cliente.entrarConEsteCel(sinLlaves.id); aviso("Abriendo el chat cifrado en este cel…"); } catch (e) { aviso(e.message); }
    setAbriendo(false);
  };

  return (
    <Pantalla titulo={tipo === "grupo" ? "Info del grupo" : "Info del chat"} sinTituloGrande
      izq={<button className="atras" onClick={atras}><Ico.chevI /><span>Chat</span></button>}>
      <div className="mj-info-cab">
        {c ? <Avatar chat={c} clase="grande" /> : <span className="mj-avatar grande" />}
        <h1>{nombre}</h1>
        {tipo === "amigo" ? (c && c.gid ? <Seguridad estado={c.seguridad} /> : <span className="mj-titulo-s">{c && !c.cifrado ? "Solo Walkie" : "Sin chat cifrado todavía"}</span>)
          : g && <span className="mj-titulo-s">{g.miembros.length === 1 ? "Solo tú" : `${g.miembros.length} miembros`}</span>}
      </div>

      {buscando ? (
        <div className="grupo" style={{ marginTop: 18 }}>
          <div className="mj-buscar">
            <IcoLupa /><input type="search" autoFocus value={q} placeholder="Buscar en el chat" aria-label="Buscar en el chat" autoComplete="off" onChange={(e) => setQ(e.target.value)} />
            <button onClick={() => { setBuscando(false); setQ(""); }} aria-label="Cerrar la búsqueda"><IcoX /></button>
          </div>
          <div className="lista" style={{ marginTop: 14 }}>
            {hallados.map((m) => <Fila key={m.id} multi t={<Encontrado texto={leerCita(m.texto).texto} q={q.trim()} />} s={`${m.mio ? "Tú" : (g && g.nombres[m.de] && g.nombres[m.de].nombre) || nombre} · ${dia(m.t)} ${hora(m.t)}`} onClick={() => irAlMensaje(m)} />)}
          </div>
          <div className="pie">{q.trim().length < 2 ? "La búsqueda se hace en este dispositivo: el servidor no puede leer los mensajes." : hallados.length ? "" : "Nada con esas palabras en lo que este dispositivo tiene guardado."}</div>
        </div>
      ) : (
        <>
          {/* verificación */}
          {tipo === "amigo" && (
            <div className="grupo">
              <div className="cab"><span>Verificación</span></div>
              <div className="lista">
                {!datos ? <Esqueleto filas={1} /> : amigoM ? (
                  <Fila icono={c.seguridad === "verificado" ? <span className="mj-marca ok"><IcoPalomita /></span> : <IcoCandado />}
                    t={c.seguridad === "verificado" ? `${corto}: verificado` : c.seguridad === "cambio" ? "El número cambió: verificar de nuevo" : `Verificar a ${corto}`}
                    s={c.seguridad === "verificado" ? "Toca para ver su número de seguridad" : "Compara los códigos en persona o en una llamada"} multi
                    onClick={() => { setVer(amigoM); setVerAbierta(true); }} />
                ) : sinLlaves && sinLlaves.porEntrar ? (
                  <Fila icono={<IcoCandado />} t={abriendo ? "Entrando" : "Entrar con este cel"} s={`${corto} ya agregó este cel al chat cifrado`} multi onClick={entrarAqui} />
                ) : sinLlaves ? (
                  <Fila peligro icono={<IcoCandado />} multi onClick={empezarDeNuevo}
                    t={abriendo ? "Empezando de nuevo" : Date.now() - deNuevo < 4000 ? "Toca otra vez para empezar de nuevo" : "Empezar de nuevo el chat cifrado"}
                    s={`Este cel ya no tiene las llaves de tu chat con ${corto} (se borraron los datos de la app o es otro cel). El anterior se cierra para los dos.`} />
                ) : esperando ? (
                  <Fila chev={false} icono={<IcoCandado />} t={`Esperando las llaves de ${corto}`} s={`El chat cifrado se abre solo en cuanto ${corto} abra Ónix`} multi />
                ) : c && c.cifrado ? (
                  <Fila icono={<IcoCandado />} t={abriendo ? "Abriendo el chat cifrado" : "Empezar el chat cifrado"} s={`Para verificar a ${corto} primero se abre el chat cifrado`} multi onClick={empezar} />
                ) : <Fila chev={false} icono={<IcoAntena />} t={`${corto} solo tiene el Walkie`} s="Cuando abra Ónix en su teléfono se podrán escribir cifrado" multi />}
                {yoM && <Fila icono={<IcoOjos />} t="Tu número de seguridad" s="El código que escanea la otra persona" onClick={() => { setVer(yoM); setVerAbierta(true); }} />}
              </div>
              <div className="pie">
                {c && c.seguridad === "cambio" ? `El número de seguridad de ${corto} cambió. Pasa cuando cambia de teléfono o reinstala Ónix.`
                  : `Compara los códigos con ${corto} en persona o en una llamada para confirmar que este chat es con esa persona. Por este mismo chat no sirve.`}
              </div>
            </div>
          )}
          {tipo === "grupo" && (
            <div className="grupo">
              <div className="cab"><span>Miembros</span></div>
              <div className="lista mj-lista">
                {!datos ? <Esqueleto filas={3} /> : datos.miembros.map((m) => (
                  <Fila key={m.cuenta} icono={<span className="mj-avatar"><GrupoAvatar colores={[m.color]} tam={44} /></span>}
                    t={<><span>{m.yo ? `${m.nombre} (este dispositivo)` : m.nombre}</span>{m.rol === "admin" && <span className="mj-admin">Admin</span>}</>} s={estadoDe(m)}
                    valor={!m.yo && m.dispositivos.every((d) => d.verificado) ? <span className="mj-marca ok" aria-hidden="true"><IcoPalomita /></span> : null}
                    onClick={() => { setVer(m); setVerAbierta(true); }} />
                ))}
              </div>
              <div className="pie">Toca a alguien para ver su número de seguridad y verificarlo en persona.</div>
            </div>
          )}
          {esAdmin && datos && datos.pendientes.length > 0 && (
            <div className="grupo">
              <div className="cab"><span>Quieren entrar</span></div>
              <ListaPendientes cliente={cliente} grupo={gid} pendientes={datos.pendientes} />
            </div>
          )}

          <div className="grupo">
            <div className="lista">
              <Fila chev={false} icono={c && c.silenciado ? <IcoSinCampana /> : <IcoCampana />} t="Silenciar" s={c && c.silenciado ? "No suma al globo de Inicio" : ""}
                valor={c && c.silenciado ? "Sí" : "No"} onClick={() => marcas.silenciar(clave, !(c && c.silenciado))} />
              <Fila icono={<IcoLupa />} t="Buscar en el chat" onClick={() => setBuscando(true)} />
              <Fila chev={false} icono={<IcoPalomitas />} t="Vistos" valor={vistosPrendidos() ? "Sí" : "No"} multi
                s={vistosPrendidos() ? "Ven cuando lees sus mensajes y tú ves cuando leen los tuyos. Vale para todos tus chats." : "No ves cuando leen los tuyos y nadie ve cuando lees los suyos."}
                onClick={() => marcas.vistos(!vistosPrendidos())} />
              {esAdmin && g.activo === "activo" && <Fila icono={<IcoPersonaMas />} t="Invitar a alguien" onClick={() => setHojaInvitar(true)} />}
              {tipo === "grupo" && g && <Fila icono={<Ico.ajustes />} t="Nombre y borrado automático" valor={NOMBRE_TIEMPO[g.ttl] || "7 días"} onClick={() => abrir({ que: "grupo_miembros", id: gid })} />}
              {tipo === "amigo" && g && <Fila chev={false} icono={<Ico.timer />} t="Se borran solos" valor={`a los ${NOMBRE_TIEMPO[g.ttl] || "7 días"}`} />}
            </div>
          </div>

          <div className="grupo">
            <div className="cab"><span>Privacidad</span></div>
            <div className="lista">
              <div className="mj-renglon"><IcoCandado /><div><b>Cifrado de extremo a extremo</b>{LINEA_CIFRADO.replace("Cifrado de extremo a extremo: ", "").replace(/^./, (x) => x.toUpperCase())}</div></div>
              {tieneWalkie ? <div className="mj-renglon"><IcoAntena /><div><b>Walkie</b>Las notas del Walkie en este chat no van cifradas de extremo a extremo.</div></div> : null}
              <div className="mj-renglon"><IcoOjos /><div><b>El asistente</b>Ónix (el asistente) no lee estos chats: solo se abren en tus dispositivos.</div></div>
              <Fila icono={<Ico.nube />} t="Qué ve tu nube" s="Lo que no puede leer, lo que olvida y lo que sí ve" multi onClick={() => setQueVe(true)} />
            </div>
          </div>

          {c && (
            <div className="grupo">
              <div className="lista">
                <Fila peligro chev={false} icono={<IcoBasura />} onClick={borrarEsteChat} multi
                  t={Date.now() - borrarYa < 4000 ? "Toca otra vez para borrar el chat" : "Borrar chat"}
                  s="Se borran los mensajes de este dispositivo. A los demás no les pasa nada." />
              </div>
            </div>
          )}
          {gid && g && g.activo !== "fuera" && (
            <div className="grupo">
              <div className="lista">
                <Fila peligro chev={false} icono={<IcoSalir />} onClick={irse}
                  t={yendo ? "Saliendo" : Date.now() - salir < 4000 ? "Toca otra vez para confirmar" : tipo === "grupo" ? "Salir del grupo" : "Cerrar el chat cifrado"}
                  s={tipo === "amigo" ? `Se borra de este dispositivo y también se cierra para ${corto}. ${corto} sigue en tus amigos.` : ""} multi />
              </div>
            </div>
          )}
        </>
      )}
      <HojaVerificar abierta={verAbierta && !!ver} cerrar={() => setVerAbierta(false)} cliente={cliente} grupo={gid} miembro={ver} esAdmin={esAdmin && ver && !ver.yo}
        recargar={alVerificar} alOlvidar={() => { atras(); atras(); }} />
      <HojaQueVe abierta={queVe} cerrar={() => setQueVe(false)} />
      {g && tipo === "grupo" && <HojaInvitar abierta={hojaInvitar} cerrar={() => setHojaInvitar(false)} cliente={cliente} grupo={gid} nombre={g.nombre} />}
    </Pantalla>
  );
}

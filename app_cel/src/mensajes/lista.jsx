// Mensajes: la lista unificada (amigos y grupos por última actividad), con filtros, buscador y «Nuevo». Y lo que se
// ve en Inicio: el globo del círculo y la tarjeta con los tres chats más recientes.
import { useRef, useState } from "react";
import { Pantalla, Fila, Ico, Cara, Hoja, Esqueleto, useAviso } from "../ui.jsx";
import { HojaNuevoGrupo, HojaUnirse, IcoQr } from "../grupos/hojas.jsx";
import { Agregar } from "../walkie.jsx";
import { useMensajes } from "./gancho.js";
import { marcas, borrarChat } from "./tienda.js";
import { FILTROS, filtrarChats, horaLista, globo } from "./logica.js";
import { Avatar, IcoMensajes, IcoAntena, IcoEscudo, IcoPalomita, IcoSinCampana, IcoSinRed, IcoPersonaMas, IcoGrupo, IcoLapiz, IcoLupa, IcoX, IcoCandado, IcoCampana, IcoBasura, PastillaTor } from "./piezas.jsx";
import { usePorTor } from "./red.js";

const IOS = typeof navigator !== "undefined" && /iPhone|iPad|iPod/.test(navigator.userAgent || "");
const INSTALADA = typeof window !== "undefined" && ((window.matchMedia && window.matchMedia("(display-mode: standalone)").matches) || window.navigator.standalone === true);

export const abrirChat = (abrir, c, extra = {}) => abrir({ que: "mensajes_chat", id: c.clave, tipo: c.tipo, chat: c.id, titulo: c.titulo, ...extra });

// Una fila de chat: avatar, nombre (con su marca de seguridad), vista previa, hora y contador
export function FilaChat({ c, abrir, menu }) {
  const nueva = c.noLeidos > 0;
  // mantener presionado (o clic derecho): el menú del chat, con «Borrar chat»
  const reloj = useRef(0), abrio = useRef(false), inicio = useRef(null);
  const gestos = menu ? {
    onContextMenu: (e) => { e.preventDefault(); abrio.current = true; menu(c); },
    onPointerDown: (e) => { abrio.current = false; inicio.current = { x: e.clientX, y: e.clientY }; clearTimeout(reloj.current); reloj.current = setTimeout(() => { abrio.current = true; menu(c); }, 520); },
    onPointerMove: (e) => { const i = inicio.current; if (i && Math.abs(e.clientX - i.x) + Math.abs(e.clientY - i.y) > 10) clearTimeout(reloj.current); },
    onPointerUp: () => clearTimeout(reloj.current), onPointerCancel: () => clearTimeout(reloj.current), onPointerLeave: () => clearTimeout(reloj.current),
  } : {};
  const etiqueta = `${c.titulo}. ${c.previa || "Sin mensajes"}. ${horaLista(c.t)}${nueva ? `. ${c.noLeidos} sin leer` : ""}${c.seguridad === "cambio" ? ". El número de seguridad cambió" : ""}`;
  return (
    <Fila chev={false} icono={<Avatar chat={c} soloPin={c.tipo === "amigo" && !c.cifrado} />}
      t={<>
        <span>{c.titulo}</span>
        {c.seguridad === "verificado" && <span className="mj-marca ok" role="img" aria-label="Verificado"><IcoPalomita tam={14} /></span>}
        {c.seguridad === "cambio" && <span className="mj-marca ojo" role="img" aria-label="El número de seguridad cambió"><IcoEscudo tam={14} /></span>}
        {c.silenciado && <span className="mj-marca" role="img" aria-label="Silenciado"><IcoSinCampana tam={14} /></span>}
      </>}
      s={c.previa || (c.tipo === "amigo" ? (c.cifrado ? "Toca para escribirle" : "Solo tiene el Walkie") : "")}
      valor={<><span className="mj-hora">{horaLista(c.t)}</span>{nueva ? <span className={"mj-cuenta" + (c.silenciado ? " callado" : "")}>{globo(c.noLeidos)}</span> : <span />}</>}
      onClick={() => { if (abrio.current) { abrio.current = false; return; } abrirChat(abrir, c); }} mantener={{ "aria-label": etiqueta, ...gestos }} />
  );
}

// El menú de un chat de la lista: silenciar y borrar (solo en este dispositivo; el segundo toque confirma)
function HojaChat({ c, cerrar, cliente }) {
  const aviso = useAviso();
  const [seguro, setSeguro] = useState(false);
  const [yendo, setYendo] = useState(false);
  const borrar = async () => {
    if (!seguro) { setSeguro(true); return; }
    setYendo(true);
    try { await borrarChat(cliente, c); aviso("Chat borrado de este dispositivo"); cerrar(); } catch (e) { aviso(e.message || "No se pudo borrar"); }
    setYendo(false); setSeguro(false);
  };
  return (
    <Hoja abierta={!!c} cerrar={() => { setSeguro(false); cerrar(); }} titulo={c ? c.titulo : ""}>
      {c && (
        <div className="lista">
          <Fila chev={false} icono={c.silenciado ? <IcoCampana /> : <IcoSinCampana />} t={c.silenciado ? "Quitar el silencio" : "Silenciar"}
            onClick={() => { marcas.silenciar(c.clave, !c.silenciado); cerrar(); }} />
          <Fila chev={false} peligro icono={<IcoBasura />} t={yendo ? "Borrando" : seguro ? "Toca otra vez para borrar el chat" : "Borrar chat"}
            s="Se borran los mensajes de este dispositivo. A los demás no les pasa nada y, si te vuelven a escribir, el chat regresa." multi onClick={borrar} />
        </div>
      )}
    </Hoja>
  );
}

// ------------------------------------------------------------ Inicio: el círculo y la tarjeta
export function IconoMensajes() {
  const { noLeidos } = useMensajes();
  return <><IcoMensajes />{noLeidos > 0 && <span className="mj-globo" aria-label={`${noLeidos} sin leer`}>{globo(noLeidos)}</span>}</>;
}

export function TarjetaMensajes({ abrir }) {
  const mj = useMensajes();
  const tres = mj.chats.filter((c) => c.t > 0).slice(0, 3);
  return (
    <div className="grupo" data-ancla="mensajes">
      <div className="cab"><span>Mensajes</span><button className="cab-ver" onClick={() => abrir({ que: "mensajes" })}>Ver todo</button></div>
      <div className="lista mj-lista">
        {!mj.listo ? <Esqueleto filas={2} />
          : tres.length ? tres.map((c) => <div key={c.clave} className={c.noLeidos ? "mj-fila-nueva" : ""}><FilaChat c={c} abrir={abrir} /></div>)
          : <Fila icono={<span className="mj-avatar"><IcoMensajes /></span>} t="Mensajes" s="Texto y notas de voz cifrados con tus amigos y grupos" onClick={() => abrir({ que: "mensajes" })} />}
      </div>
    </div>
  );
}

// ------------------------------------------------------------ primer uso e instalar en iOS
export function PrimerUso() {
  return (
    <section className="mj-primer" aria-label="Cómo funciona Mensajes">
      <h2>Antes de empezar</h2>
      <ul>
        <li><IcoCandado /><span>Lo que escribes y grabas aquí va cifrado de extremo a extremo.</span></li>
        <li><IcoAntena /><span>Las notas del Walkie no van cifradas, porque el Pin las necesita así. Cada una lo indica.</span></li>
        <li><IcoPalomita /><span>Puedes verificar a tus amigos cuando quieras, en persona y con su código QR.</span></li>
      </ul>
      <button className="btn" onClick={() => marcas.primerUsoVisto()}>Entendido</button>
    </section>
  );
}
export function AvisoInstalar() {
  return (
    <section className="mj-instalar" aria-label="Agrega Ónix a tu pantalla de inicio">
      <b>Agrega Ónix a tu pantalla de inicio</b> para recibir notificaciones y conservar tus mensajes. Sin eso, Safari puede borrar los chats de este dispositivo.
      <ol><li>Toca Compartir, abajo en Safari.</li><li>Elige «Agregar a inicio».</li><li>Abre Ónix desde su ícono.</li></ol>
      <button onClick={() => marcas.instalarVisto()}>Ahora no</button>
    </section>
  );
}

// ------------------------------------------------------------ Nuevo: chat con un amigo, grupo, unirme, agregar amigo
export function HojaNuevo({ abierta, cerrar, mj, abrir, alGrupo, alUnirme, alAgregar }) {
  const [q, setQ] = useState("");
  const amigos = mj.chats.filter((c) => c.tipo === "amigo").sort((a, b) => a.titulo.localeCompare(b.titulo, "es"));
  const vistos = filtrarChats(amigos, "todos", q);
  return (
    <Hoja abierta={abierta} cerrar={cerrar} titulo="Nuevo">
      <div className="lista">
        <Fila icono={<IcoGrupo />} t="Nuevo grupo" onClick={() => { cerrar(); alGrupo(); }} />
        <Fila icono={<IcoQr />} t="Unirme con un código" onClick={() => { cerrar(); alUnirme(); }} />
        <Fila icono={<IcoPersonaMas />} t="Agregar amigo" onClick={() => { cerrar(); alAgregar(); }} />
      </div>
      <div className="cab-hoja">Escribirle a un amigo</div>
      {amigos.length > 5 && (
        <div className="mj-buscar" style={{ marginBottom: 8 }}>
          <IcoLupa /><input type="search" value={q} placeholder="Buscar amigo" aria-label="Buscar amigo" autoComplete="off" onChange={(e) => setQ(e.target.value)} />
        </div>
      )}
      {amigos.length === 0 ? (
        <p className="pie" style={{ paddingBottom: 18 }}>Aún no tienes amigos en Ónix. Agrega a alguien con su código para escribirle.</p>
      ) : (
        <div className="lista mj-lista">
          {vistos.map((c) => (
            <Fila key={c.clave} chev={false} icono={<Avatar chat={c} soloPin={!c.cifrado} />} t={c.titulo}
              s={c.cifrado ? (c.seguridad === "verificado" ? "Verificado" : "Chat cifrado") : "Solo Walkie, sin cifrado"}
              onClick={() => { cerrar(); abrirChat(abrir, c); }} />
          ))}
          {vistos.length === 0 && <p className="pie" style={{ paddingBottom: 18 }}>Nadie con ese nombre.</p>}
        </div>
      )}
    </Hoja>
  );
}

// ------------------------------------------------------------ la pantalla
export function Mensajes({ abrir, atras, de = "Inicio", nuevo }) {
  const mj = useMensajes();
  const tor = usePorTor(useAviso());                        // «Por Tor» bajo el título, solo si la nube dice que sí
  const [filtro, setFiltro] = useState("todos");
  const [q, setQ] = useState("");
  const [hoja, setHoja] = useState(nuevo || "");            // "nuevo" | "grupo" | "unirme" | "agregar"
  const [menuDe, setMenuDe] = useState(null);               // el chat al que se le mantuvo presionado
  const vistos = filtrarChats(mj.chats, filtro, q);
  const vacia = mj.listo && mj.chats.length === 0;
  return (
    <Pantalla titulo="Mensajes" recargar={mj.recargar} sub={tor ? <PastillaTor tor /> : undefined}
      izq={atras && <button className="atras" onClick={atras}><Ico.chevI /><span>{de}</span></button>}
      der={<button className="icono-btn con-texto" onClick={() => setHoja("nuevo")} aria-label="Nuevo chat o grupo"><IcoLapiz /><span>Nuevo</span></button>}>
      {mj.sinConexion && <div className="mj-banner" role="status"><IcoSinRed /><span>Sin conexión. Los mensajes se enviarán al reconectar.</span></div>}
      {!mj.sinConexion && mj.error && (
        <div className="mj-banner" role="alert"><span>No se pudieron cargar los mensajes nuevos.</span><button onClick={mj.recargar}>Reintentar</button></div>
      )}
      {mj.sinHttps && <div className="mj-banner" role="status"><IcoCandado /><span>Los chats cifrados necesitan que la app abra con https, desde su dirección segura.</span></div>}
      {!mj.local.primerUso && <PrimerUso />}
      {IOS && !INSTALADA && !mj.local.instalarVisto && <AvisoInstalar />}
      {!vacia && (
        <>
          <div className="mj-buscar" role="search" style={{ marginTop: 16 }}>
            <IcoLupa /><input type="search" value={q} placeholder="Buscar en Mensajes" aria-label="Buscar en Mensajes" autoComplete="off" enterKeyHint="search" onChange={(e) => setQ(e.target.value)} />
            {q && <button onClick={() => setQ("")} aria-label="Borrar la búsqueda"><IcoX /></button>}
          </div>
          <div className="mj-filtros" role="group" aria-label="Filtros">
            {FILTROS.map(([k, n]) => <button key={k} aria-pressed={filtro === k} onClick={() => setFiltro(k)}>{n}</button>)}
          </div>
        </>
      )}
      {!mj.listo ? <div className="lista mj-lista" style={{ marginTop: 16 }}><Esqueleto filas={6} /></div>
        : vacia ? (
          <div className="mj-vacio">
            <Cara tam={76} />
            <h2>Aún no hay chats.</h2>
            <div>Escríbele a un amigo o arma un grupo. Todo lo que mandes desde aquí va cifrado de extremo a extremo.</div>
            <button className="btn" onClick={() => setHoja("nuevo")}>Nuevo chat</button>
          </div>
        ) : vistos.length === 0 ? (
          <p className="pie" style={{ textAlign: "center", paddingTop: 28 }}>
            {q ? "Nada con ese nombre." : filtro === "no_leidos" ? "Todo leído." : "Todavía no estás en ningún grupo."}
          </p>
        ) : (
          <div className="lista mj-lista" role="list" aria-label="Chats">
            {vistos.map((c) => <div key={c.clave} role="listitem" className={"mj-fila-sostener" + (c.noLeidos ? " mj-fila-nueva" : "")}><FilaChat c={c} abrir={abrir} menu={setMenuDe} /></div>)}
          </div>
        )}
      {mj.listo && !vacia && <div className="pie">Lo que mandas desde aquí va cifrado de extremo a extremo. Las notas del Walkie no, y cada una lo dice.</div>}
      <HojaNuevo abierta={hoja === "nuevo"} cerrar={() => setHoja("")} mj={mj} abrir={abrir}
        alGrupo={() => setHoja("grupo")} alUnirme={() => setHoja("unirme")} alAgregar={() => setHoja("agregar")} />
      <HojaNuevoGrupo abierta={hoja === "grupo"} cerrar={() => setHoja("")} cliente={mj.cliente}
        listo={(id, nombre) => abrir({ que: "mensajes_chat", id: "g:" + id, tipo: "grupo", chat: id, titulo: nombre, invitar: true })} />
      <HojaUnirse abierta={hoja === "unirme"} cerrar={() => setHoja("")} cliente={mj.cliente}
        listo={(id) => abrir({ que: "mensajes_chat", id: "g:" + id, tipo: "grupo", chat: id, titulo: "Grupo nuevo" })} />
      <Agregar abierta={hoja === "agregar"} cerrar={() => setHoja("")} listo={() => mj.recargar()} />
      <HojaChat c={menuDe ? mj.chats.find((x) => x.clave === menuDe.clave) || menuDe : null} cerrar={() => setMenuDe(null)} cliente={mj.cliente} />
    </Pantalla>
  );
}

// Mensajes: el hilo de un chat. Con un amigo, un solo hilo junta lo cifrado (el chat de dos) y las notas del Walkie en
// orden de llegada; cada nota del Walkie lleva su chip «Walkie · Sin cifrado de extremo a extremo». Lo que se escribe
// o se graba aquí sale SIEMPRE cifrado; mandar al Pin del amigo es una acción aparte que hay que elegir cada vez.
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api, hora, dia } from "../base.js";
import { Pantalla, Fila, Ico, Cara, Hoja, Esqueleto, useAviso } from "../ui.jsx";
import { GrupoAvatar, HojaInvitar, HojaPendientes, textoSistema, esAvisoFuerte, AVISO_CEL_PROPIO } from "../grupos/hojas.jsx";
import { useMensajes } from "./gancho.js";
import { enviar, reintentarCola, quitarDeCola, marcas, borrarEnEsteDispositivo, asegurarDirecto, vistosPrendidos } from "./tienda.js";
import { mezclarHilo, armarLineas, leerCita, previaDe, traeNumeroSeguridad, CHIP_WALKIE, LINEA_CIFRADO, MAX_NOTA_S, segs, visto as yaVisto, vistoPor, hastaLeido } from "./logica.js";
import { Avatar, Seguridad, EstadoMio, IcoAntena, IcoCandado, IcoResponder, IcoCopiar, IcoBasura, IcoFlechaAbajo, IcoSinRed, IcoX, IcoEscudo, IcoFoto, IcoPalomitas, PastillaTor } from "./piezas.jsx";
import { usePorTor } from "./red.js";
import { escuchaNueva, siguienteEscucha, pausaTras, dormir } from "../escucha.js";
import { useGrabadora, BarraGrabando, CandadoFlotante, useReproductor, NotaDeVoz, yaOida, marcarOida, pasosMicrofono } from "./voz.jsx";

const PRECARGAR = 10;
const wkVisto = new Map();               // las últimas notas del Walkie de cada amigo, para verlas también sin conexión
const cifVisto = new Map();              // lo cifrado de cada chat ya leído: al volver a abrirlo se pinta al instante
const fotosVistas = new Map();           // id -> la foto ya descifrada (blob:), para no bajarla otra vez
const vistoMandado = new Map();          // gid -> hasta dónde ya se mandó el visto desde esta pantalla
const CERCA_PX = 140;                    // a esta distancia del final el hilo baja solo con lo nuevo
const ENTRADA_MS = 460;                  // lo que tarda la pantalla en entrar: lo pesado espera a que termine
const LADO_FOTO = 1600;                  // el lado más largo de una foto al mandarla

// Una foto elegida, lista para mandar: se vuelve a dibujar en JPEG (así no lleva sus datos EXIF, como la ubicación),
// a lo más de 1600 px, con una miniatura de 24 px para pintar algo mientras baja la de verdad.
export async function prepararFoto(file) {
  if (!file || (file.type && !/^image\//.test(file.type))) throw new Error("Eso no es una foto.");
  let img;
  try { img = await createImageBitmap(file, { imageOrientation: "from-image" }); }
  catch (e) {
    img = await new Promise((ok, mal) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => mal(new Error("Esa foto no se pudo abrir.")); i.src = URL.createObjectURL(file); });
  }
  const w0 = img.width || img.naturalWidth, h0 = img.height || img.naturalHeight;
  if (!w0 || !h0) throw new Error("Esa foto no se pudo abrir.");
  const k = Math.min(1, LADO_FOTO / Math.max(w0, h0)), w = Math.max(1, Math.round(w0 * k)), h = Math.max(1, Math.round(h0 * k));
  const lienzo = document.createElement("canvas"); lienzo.width = w; lienzo.height = h;
  lienzo.getContext("2d").drawImage(img, 0, 0, w, h);
  if (img.close) img.close();
  const blob = await new Promise((ok) => lienzo.toBlob(ok, "image/jpeg", 0.82));
  if (!blob) throw new Error("Esa foto no se pudo preparar.");
  const km = 24 / Math.max(w, h), chico = document.createElement("canvas");
  chico.width = Math.max(1, Math.round(w * km)); chico.height = Math.max(1, Math.round(h * km));
  chico.getContext("2d").drawImage(lienzo, 0, 0, chico.width, chico.height);
  const mini = (chico.toDataURL("image/jpeg", 0.5).split(",")[1] || "").slice(0, 6000);
  return { jpeg: new Uint8Array(await blob.arrayBuffer()), ancho: w, alto: h, mini, url: URL.createObjectURL(blob) };
}

// Una foto en el chat: la miniatura borrosa al instante y la de verdad en cuanto se descifra
function Foto({ m, cliente, verla }) {
  const [url, setUrl] = useState(() => fotosVistas.get(m.id) || "");
  useEffect(() => {
    if (url) return undefined;
    let vivo = true;
    (async () => {
      try {
        const bytes = m.enCola ? m.jpeg : await cliente.fotoDe(m);
        const u = URL.createObjectURL(new Blob([bytes], { type: "image/jpeg" }));
        fotosVistas.set(m.id, u);
        if (vivo) setUrl(u);
      } catch (e) { if (vivo) setUrl("error"); }
    })();
    return () => { vivo = false; };
  }, [m.id]);
  const lista = url && url !== "error";
  return (
    <span className="mj-foto" style={{ aspectRatio: `${m.ancho || 4} / ${m.alto || 3}` }} onClick={(e) => { e.stopPropagation(); if (lista) verla(url); }}>
      {m.mini && !lista && <img className="mj-foto-mini" src={"data:image/jpeg;base64," + m.mini} alt="" />}
      {lista && <img className="mj-foto-img" src={url} alt="Foto" />}
      {url === "error" && <span className="mj-foto-error">La foto ya no está en el servidor o no se pudo abrir</span>}
    </span>
  );
}

// ------------------------------------------------------------ hojas chicas
function HojaCifrado({ abierta, cerrar }) {
  return (
    <Hoja abierta={abierta} cerrar={cerrar} titulo="Cifrado de extremo a extremo">
      <div className="pad mj-hoja">
        <p>Solo los dispositivos de las personas del chat tienen las llaves para abrir los mensajes. El servidor de Ónix los transporta, pero no puede leerlos ni escucharlos.</p>
        <p>El servidor sí sabe quién está en cada chat y cuándo hay movimiento. Quién mandó cada mensaje lo olvida en menos de 15 minutos. El cifrado no protege un teléfono con malware ni lo que alguien capture de su pantalla.</p>
        <p>Las notas del Walkie son distintas: pasan por el servidor para que el Pin las pueda reproducir, así que no van cifradas de extremo a extremo. Cada una lo indica.</p>
        <p className="chico">Los mensajes se borran solos de los dispositivos y del servidor después del tiempo del chat (7 días, si nadie lo cambió).</p>
        <div className="botones sin-lados"><button className="btn" onClick={cerrar}>Entendido</button></div>
      </div>
    </Hoja>
  );
}
function HojaMicrofono({ motivo, cerrar }) {
  return (
    <Hoja abierta={!!motivo} cerrar={cerrar} titulo="Falta el micrófono">
      <div className="pad mj-hoja">
        {motivo === "https" ? <p>Para grabar, la app tiene que abrir con https, desde su dirección segura.</p> : (
          <>
            <p>Ónix necesita el micrófono para grabar notas de voz. Para activarlo:</p>
            <ol>{pasosMicrofono().map((p, i) => <li key={i}>{p}</li>)}</ol>
          </>
        )}
        <div className="botones sin-lados"><button className="btn" onClick={cerrar}>Entendido</button></div>
      </div>
    </Hoja>
  );
}
function HojaCambio({ abierta, cerrar, nombre, verificar, enviarIgual }) {
  return (
    <Hoja abierta={abierta} cerrar={cerrar} titulo={`El número de seguridad de ${nombre} cambió`}>
      <div className="pad mj-hoja">
        <p>Puede ser un teléfono nuevo. Confírmalo con {nombre} antes de mandar algo importante.</p>
        <div className="botones sin-lados">
          <button className="btn" onClick={verificar}>Verificar de nuevo</button>
          <button className="btn borde" onClick={enviarIgual}>Enviar de todos modos</button>
        </div>
      </div>
    </Hoja>
  );
}
function HojaAlPin({ abierta, cerrar, nombre, elegir }) {
  return (
    <Hoja abierta={abierta} cerrar={cerrar} titulo={`Mandar al Pin de ${nombre}`}>
      <div className="pad mj-hoja">
        <p>La nota llega a su Pin por el Walkie. Pasa por el servidor de Ónix para que el Pin la pueda reproducir, así que <b>no va cifrada de extremo a extremo</b>.</p>
        <p className="chico">Solo vale para la siguiente nota de voz. Después, el chat vuelve a mandar cifrado.</p>
        <div className="botones sin-lados">
          <button className="btn" onClick={elegir}>Grabar una nota para su Pin</button>
          <button className="btn borde" onClick={cerrar}>Cancelar</button>
        </div>
      </div>
    </Hoja>
  );
}

// El menú de un mensaje: responder, copiar, quién lo vio, borrar para todos y borrar para mí (el segundo toque confirma)
function HojaMensaje({ m, cerrar, responder, copiar, borrar, borrarTodos, reintentar, vistoPorNombres }) {
  const [seguro, setSeguro] = useState(false);
  const [seguroTodos, setSeguroTodos] = useState(false);
  useEffect(() => { setSeguro(false); setSeguroTodos(false); }, [m && m.id]);
  const texto = m ? (m.tipo === "texto" ? leerCita(m.texto).texto : m.tipo === "foto" ? "Foto" : m.tipo === "borrado" ? previaDe(m)
    : m.walkie ? `Nota del Walkie · ${segs(m.dur)}` : `Nota de voz · ${segs(m.dur)}`) : "";
  const paraTodos = m && m.mio && !m.walkie && !m.enCola && m.estado === "mandado" && ["texto", "voz", "foto"].includes(m.tipo);
  return (
    <Hoja abierta={!!m} cerrar={cerrar} titulo="Mensaje">
      {m && (
        <>
          <div className="mj-menu-previa">{texto}</div>
          <div className="lista">
            {m.estado === "fallo" && <Fila chev={false} icono={<Ico.reiniciar />} t="Reintentar el envío" onClick={() => { reintentar(m); cerrar(); }} />}
            {!m.enCola && m.tipo !== "borrado" && <Fila chev={false} icono={<IcoResponder />} t="Responder" onClick={() => { responder(m); cerrar(); }} />}
            {m.tipo === "texto" && <Fila chev={false} icono={<IcoCopiar />} t="Copiar" onClick={() => { copiar(texto); cerrar(); }} />}
            {vistoPorNombres && <Fila chev={false} icono={<IcoPalomitas />} t={vistoPorNombres.length ? `Visto por ${vistoPorNombres.join(", ")}` : "Nadie lo ha visto todavía"} />}
            {paraTodos && (
              <Fila chev={false} peligro icono={<IcoBasura />} t={seguroTodos ? "Toca otra vez para borrarlo para todos" : "Borrar para todos"}
                s="Se quita de los dispositivos de todos y queda «Se eliminó este mensaje». Si alguien ya lo vio, no se puede deshacer."
                onClick={() => { if (!seguroTodos) return setSeguroTodos(true); borrarTodos(m); cerrar(); }} />
            )}
            <Fila chev={false} peligro icono={<IcoBasura />} t={seguro ? "Toca otra vez para borrarlo" : m.enCola ? "Quitar de la cola" : "Borrar para mí"}
              s={m.enCola ? "" : m.walkie ? "Deja de verse aquí. La nota sigue en el servidor hasta que se borra sola." : "Solo se borra en este dispositivo. Las demás personas lo siguen viendo."}
              onClick={() => { if (!seguro && !m.enCola) return setSeguro(true); borrar(m); cerrar(); }} />
          </div>
        </>
      )}
    </Hoja>
  );
}

// ------------------------------------------------------------ una burbuja
function Burbuja({ l, quien, mostrarQuien, sinVerificar, color, rep, nueva, citado, irA, abrirMenu, responder, reintentar, resaltada, visto, cliente, verFoto }) {
  const m = l.m;
  const dedo = useRef(null), caja = useRef(), largo = useRef(0);
  const [apretada, setApretada] = useState(false);
  // deslizar a la derecha para responder; mantener presionado para el menú (el mismo menú sale con un toque en el texto)
  const baja = (e) => {
    if (e.pointerType === "mouse" && e.button !== 0) return;
    dedo.current = { x: e.clientX, y: e.clientY, va: null };
    clearTimeout(largo.current);
    largo.current = setTimeout(() => { if (dedo.current && dedo.current.va == null) { dedo.current = null; setApretada(false); abrirMenu(m); } }, 480);
    setApretada(true);
  };
  const mueve = (e) => {
    const d = dedo.current; if (!d) return;
    const dx = e.clientX - d.x, dy = e.clientY - d.y;
    if (d.va == null && Math.abs(dx) + Math.abs(dy) > 9) { d.va = dx > 0 && Math.abs(dx) > Math.abs(dy) * 1.4 && !m.enCola; clearTimeout(largo.current); setApretada(false); if (!d.va) dedo.current = null; }
    if (d.va && caja.current) caja.current.style.transform = `translateX(${Math.min(72, Math.max(0, dx) * 0.7)}px)`;
  };
  const sube = (e) => {
    const d = dedo.current; dedo.current = null; clearTimeout(largo.current); setApretada(false);
    if (caja.current) caja.current.style.transform = "";
    if (d && d.va && e.clientX - d.x > 64) responder(m);
  };
  const gestos = { onPointerDown: baja, onPointerMove: mueve, onPointerUp: sube, onPointerCancel: sube, onPointerLeave: (e) => dedo.current && dedo.current.va == null && sube(e),
    onContextMenu: (e) => { e.preventDefault(); abrirMenu(m); } };
  const { re, texto } = m.tipo === "texto" ? leerCita(m.texto) : { re: null, texto: "" };
  const pie = <span className="mj-meta"><span>{hora(m.t)}</span><EstadoMio m={m} visto={visto} /></span>;
  const que = m.tipo === "texto" ? texto : m.tipo === "foto" ? "foto" : m.tipo === "borrado" ? previaDe(m) : "nota de voz de " + segs(m.dur);
  const lee = `${m.mio ? "Tú" : quien}, ${hora(m.t)}, ${que}${m.walkie ? ". Nota del Walkie, sin cifrado de extremo a extremo" : ""}${m.mio && m.tipo !== "borrado" ? (m.estado === "mandado" ? (visto ? ". Visto" : ". Enviado") : m.estado === "fallo" ? ". No se envió" : ". En cola") : ""}`;
  return (
    <div className={"mj-r " + l.lugar + (m.mio ? " mia" : "") + (l.cabeza ? " cabeza" : "")} {...gestos}>
      {mostrarQuien && l.cabeza && !m.mio && (
        <div className="mj-quien" aria-hidden="true"><GrupoAvatar colores={[color]} tam={16} />{quien}{sinVerificar && <i>sin verificar</i>}</div>
      )}
      {m.tipo === "borrado" ? (
        <button ref={caja} className={"mj-b mj-borrado" + (apretada ? " apretada" : "")} aria-label={lee} aria-haspopup="menu" data-mid={m.id} onClick={() => abrirMenu(m)}>
          <div className="mj-texto"><IcoBasura tam={13} />{previaDe(m)}</div>{pie}
        </button>
      ) : m.tipo === "foto" ? (
        <div ref={caja} className={"mj-b mj-foto-b" + (apretada ? " apretada" : "") + (resaltada ? " resaltada" : "")} data-mid={m.id} role="group" aria-label={lee}>
          <Foto m={m} cliente={cliente} verla={verFoto} />{pie}
        </div>
      ) : m.tipo === "texto" ? (
        <button ref={caja} className={"mj-b" + (apretada ? " apretada" : "") + (resaltada ? " resaltada" : "")} aria-label={lee} aria-haspopup="menu" data-mid={m.id}
          onClick={() => abrirMenu(m)}>
          {re && (
            <span className="mj-cita" role="link" onClick={(e) => { e.stopPropagation(); citado && irA(citado.id); }}>
              <b>{citado ? (citado.mio ? "Tú" : citado.quien) : "Mensaje"}</b>
              <span>{citado ? citado.texto : "Ese mensaje ya no está en este dispositivo"}</span>
            </span>
          )}
          <div className="mj-texto">{texto}</div>
          {pie}
        </button>
      ) : (
        <div ref={caja} className={"mj-b mj-nota" + (m.walkie ? " walkie" : "") + (apretada ? " apretada" : "") + (resaltada ? " resaltada" : "")} data-mid={m.id} role="group" aria-label={lee}>
          <NotaDeVoz m={m} rep={rep} nueva={nueva} quien={m.mio ? "ti" : quien} pie={pie} />
        </div>
      )}
      {m.walkie && <span className="mj-chip-wk"><IcoAntena tam={12} />{CHIP_WALKIE}</span>}
      {m.mio && m.estado === "fallo" && (
        <button className="mj-fallo" onClick={() => reintentar(m)}><Ico.reiniciar />No se envió · Toca para reintentar</button>
      )}
    </div>
  );
}

// Lo que se ve cuando un grupo no está para platicar
function EstadoGrupo({ g, cliente, atras }) {
  const aviso = useAviso();
  const [yendo, setYendo] = useState(false);
  const accion = async (que) => {
    setYendo(true);
    try {
      if (que === "entrar") { await cliente.entrarConEsteCel(g.id); setYendo(false); return; }   // el hilo se abre solo al tener llaves
      if (que === "salir") await cliente.salir(g.id); else await cliente.borrarDeEsteCel(g.id); atras();
    }
    catch (e) { aviso(e.message); setYendo(false); }
  };
  const textos = {
    pendiente: ["Esperando que te acepten", "Cuando un admin te acepte, aquí aparece el chat."],
    fuera: ["Ya no estás en este grupo", "Lo que quedó en este dispositivo se borra solo con el tiempo del grupo."],
    roto: ["Este grupo dejó de cuadrar aquí", "Los mensajes nuevos ya no se pueden abrir en este dispositivo. Sal y pide que te vuelvan a invitar."],
    sin_llaves: ["Este dispositivo no tiene las llaves del grupo", "Se borraron los datos de la app. Sal y pide que te vuelvan a invitar."],
  }[g.activo];
  if (!textos) return null;
  return (
    <div className="mj-vacio">
      <Cara tam={72} modo={g.activo === "pendiente" ? "piensa" : ""} />
      <h2>{textos[0]}</h2>
      <div>{textos[1]}</div>
      {g.activo === "fuera" && <button className="btn borde peligro-t" disabled={yendo} onClick={() => accion("borrar")}>Borrar de este dispositivo</button>}
      {g.activo === "sin_llaves" && g.porEntrar && <button className="btn" disabled={yendo} onClick={() => accion("entrar")}>{yendo ? "Entrando" : "Entrar con este cel"}</button>}
      {(g.activo === "roto" || g.activo === "sin_llaves") && <button className="btn borde peligro-t" disabled={yendo} onClick={() => accion("salir")}>Salir del grupo</button>}
    </div>
  );
}

// ------------------------------------------------------------ el hilo
export function Hilo({ tipo, chat: chatId, titulo, invitar: invitarAlAbrir, abrir, atras, de = "Mensajes" }) {
  const aviso = useAviso();
  const mj = useMensajes();
  const tor = usePorTor(aviso);                             // «Por Tor» a la derecha de la barra, solo si la nube dice que sí
  const { cliente } = mj;
  const clave = (tipo === "amigo" ? "a:" : "g:") + chatId;
  const c = mj.chats.find((x) => x.clave === clave) || null;
  const g = tipo === "grupo" ? mj.vista.grupos.find((x) => x.id === chatId) || null : null;
  const nombre = (c && c.titulo) || titulo || (tipo === "amigo" ? "Chat" : "Grupo");
  const corto = nombre.split(" ")[0];
  const gids = c ? c.gids.join(",") : "";

  const [cif, setCifCrudo] = useState(() => cifVisto.get(clave) || null);
  const setCif = (l) => { cifVisto.set(clave, l); setCifCrudo(l); };
  const [entro, setEntro] = useState(false);             // ya terminó de entrar la pantalla
  const [foto, setFoto] = useState(null);                 // la foto elegida, antes de mandarla
  const [verFoto, setVerFoto] = useState("");             // la foto en grande
  const [wk, setWkCrudo] = useState(tipo === "amigo" ? wkVisto.get(chatId) || null : []);
  const setWk = (l) => { wkVisto.set(chatId, l); setWkCrudo(l); };
  const [leidoT, setLeidoT] = useState(null);             // hasta dónde se había leído al abrir (para «mensajes nuevos»)
  const [texto, setTexto] = useState("");
  const [re, setRe] = useState(null);
  const [menu, setMenu] = useState(null);
  const [hoja, setHoja] = useState(invitarAlAbrir ? "invitar" : "");
  const [micro, setMicro] = useState("");
  const [alPin, setAlPin] = useState(false);              // la siguiente nota va al Pin (Walkie, sin cifrar): se elige cada vez
  const [nuevosAbajo, setNuevosAbajo] = useState(0);
  const [lejos, setLejos] = useState(false);
  const [resaltado, setResaltado] = useState("");
  const [okCambio, setOkCambio] = useState(false);
  const [mandandoPin, setMandandoPin] = useState(false);
  const abiertoT = useRef(Date.now() / 1000);
  const fin = useRef(), comp = useRef(), area = useRef(), cerca = useRef(true), urls = useRef(new Map()), vistos = useRef(0), pantalla = useRef(), fotoInput = useRef();
  const desliza = () => (fin.current ? fin.current.closest(".desliza") : null);

  // lo cifrado (de este dispositivo) y, con un amigo, las notas del Walkie. Solo se vuelve a leer si cambiaron los
  // mensajes de estos chats (su versión), no con cualquier cambio de la lista: antes se leía y se pintaba todo otra vez
  // con cada vuelta, también mientras la pantalla entraba, y se sentía trabado (2 dic 2026)
  const firma = (gids ? gids.split(",") : []).map((id) => { const x = mj.vista.grupos.find((y) => y.id === id); return `${id}:${x ? x.v || 0 : "-"}:${x ? x.activo : ""}`; }).join("|");
  useEffect(() => {
    if (!cliente) return undefined;
    let vivo = true;
    const ids = gids ? gids.split(",") : [];
    Promise.all(ids.map((id) => cliente.mensajes(id).then((ms) => ms.map((m) => ({ ...m, gid: id }))).catch(() => []))).then((l) => vivo && setCif(l.flat()));
    return () => { vivo = false; };
  }, [cliente, firma, mj.vista.listo]);
  useEffect(() => { const t = setTimeout(() => setEntro(true), ENTRADA_MS); return () => clearTimeout(t); }, []);
  useEffect(() => {
    if (!cliente || leidoT !== null) return;
    const ids = gids ? gids.split(",") : [];
    if (!ids.length) { if (mj.listo) setLeidoT(0); return; }
    Promise.all(ids.map((id) => cliente.grupo(id).then((x) => (x && x.leidoT) || 0).catch(() => 0))).then((ts) => setLeidoT(Math.max(0, ...ts)));
  }, [cliente, gids, mj.listo]);
  useEffect(() => {
    if (tipo !== "amigo") return undefined;
    let vivo = true, desde = 0, primera = true, esc = escuchaNueva();
    (async () => {
      while (vivo) {
        const antes = primera ? { espera: 0, quedan: 0 } : esc;   // la primera vuelta no espera: pinta lo que ya hay
        try {
          const b = await api(`/app/walkie/bandeja?con=${encodeURIComponent(chatId)}&desde=${desde}&espera=${antes.espera}`);
          if (!vivo) break;
          desde = b.ahora; setWk(b.mensajes || []);
          if (!primera) { esc = siguienteEscucha(antes, null); await dormir(pausaTras(antes, null)); }
          primera = false;
        } catch (e) {
          if (vivo && primera && !wkVisto.has(chatId)) setWkCrudo([]);
          esc = siguienteEscucha(antes, e);
          await dormir(pausaTras(antes, e, 6000));
        }
      }
    })();
    return () => { vivo = false; };
  }, [tipo, chatId]);
  useEffect(() => () => { for (const u of urls.current.values()) URL.revokeObjectURL(u); }, []);

  const cola = mj.cola.filter((x) => (tipo === "amigo" ? x.amigo === chatId : x.gid === chatId));
  const desdeBorrado = (mj.local.chatBorrado || {})[clave] || 0;  // «Borrar chat»: lo del Walkie de antes ya no sale
  const msjs = useMemo(() => (cif && wk ? mezclarHilo({ cifrados: cif, walkie: wk, cola, borrados: mj.local.borradosWk.map((x) => "wk:" + x), desde: desdeBorrado }) : null),
    [cif, wk, mj.cola, mj.local.borradosWk, desdeBorrado]);
  const lineas = useMemo(() => (msjs ? armarLineas(msjs, { leidoT: leidoT || 0, abiertoT: abiertoT.current, directo: tipo === "amigo", diaDe: dia }) : []), [msjs, leidoT]);
  const nombreDe = (cuenta) => (tipo === "amigo" ? nombre : (g && g.nombres[cuenta] && g.nombres[cuenta].nombre) || "Alguien");
  const porId = useMemo(() => new Map((msjs || []).map((m) => [m.id, m])), [msjs]);
  const citadoDe = (reId) => {
    const m = porId.get(reId) || porId.get("wk:" + String(reId).replace(/^wk_/, ""));
    return m ? { id: m.id, mio: m.mio, quien: nombreDe(m.de), texto: previaDe({ ...m, mio: false }) || "Nota de voz" } : null;
  };

  // ---- el audio: lo cifrado se baja y se descifra aquí; lo del Walkie viene del servidor
  const urlDe = async (m) => {
    if (m.walkie) return `/app/walkie/audio/${m.wid}.mp3`;
    if (m.enCola && m.wav) { const u = URL.createObjectURL(new Blob([m.wav], { type: "audio/wav" })); urls.current.set(m.id, u); return u; }
    let u = urls.current.get(m.id);
    if (!u) { u = URL.createObjectURL(new Blob([await cliente.audioDe(m)], { type: "audio/wav" })); urls.current.set(m.id, u); }
    return u;
  };
  const [, repintar] = useState(0);
  const rep = useReproductor({ urlDe, aviso, alOir: (m) => {
    if (m.mio) return;
    if (m.walkie) { if (!m.oido) api("/app/walkie/oido", { id: m.wid }).catch(() => {}); }
    marcarOida(m.id); repintar((x) => x + 1);
  } });
  const sinOir = (m) => !m.mio && m.tipo === "voz" && !yaOida(m.id) && !(m.walkie && m.oido);
  rep.siguiente.current = (m) => {
    const i = msjs ? msjs.findIndex((x) => x.id === m.id) : -1;
    return i < 0 ? null : msjs.slice(i + 1).find((x) => x.tipo === "voz" && !x.mio && x.de === m.de && !!x.walkie === !!m.walkie && sinOir(x)) || null;
  };
  useEffect(() => {                                          // las últimas notas cifradas quedan listas para sonar al primer toque
    if (!cliente || !cif || !entro) return;
    const notas = cif.filter((m) => m.tipo === "voz" && !urls.current.has(m.id)).slice(-PRECARGAR);
    (async () => { for (const m of notas) { try { await urlDe(m); } catch (e) { /* se intenta al tocarla */ } } })();
  }, [cliente, cif, entro]);

  // ---- vistos: quién leyó lo tuyo (de la vista de cada grupo) y mandar el tuyo cuando lees (si no los apagaste)
  const vistosOn = vistosPrendidos();
  const grupoDe = (m) => (m && m.gid ? mj.vista.grupos.find((x) => x.id === m.gid) : null);
  const mandarVistos = () => {
    if (!cliente || !cif || !vistosOn || (typeof document !== "undefined" && document.hidden)) return;
    for (const id of gids ? gids.split(",") : []) {
      const hasta = hastaLeido(cif.filter((m) => m.gid === id));
      if (hasta > (vistoMandado.get(id) || 0)) { vistoMandado.set(id, hasta); cliente.mandarVisto(id, hasta).catch(() => {}); }
    }
  };

  // ---- leer: al llegar al final se marca leído (lo cifrado y, con un amigo, las notas del Walkie vistas)
  const marcarLeido = () => {
    if (!cliente || !c) return;
    mandarVistos();
    if (c.noLeidos > 0) {
      for (const id of c.gids) { const x = mj.vista.grupos.find((y) => y.id === id); if (x && x.noLeidos) cliente.marcarLeido(id).catch(() => {}); }
      if (tipo === "amigo") marcas.walkieVisto(chatId);
    }
  };
  const bajar = (suave) => { const d = desliza(); if (d) d.scrollTo({ top: d.scrollHeight, behavior: suave ? "smooth" : "auto" }); setNuevosAbajo(0); };
  useEffect(() => {
    const d = desliza(); if (!d) return undefined;
    const ver = () => {
      const falta = d.scrollHeight - d.scrollTop - d.clientHeight;
      cerca.current = falta < CERCA_PX; setLejos(falta > 600);
      if (cerca.current) { setNuevosAbajo(0); marcarLeido(); }
    };
    d.addEventListener("scroll", ver, { passive: true });
    return () => d.removeEventListener("scroll", ver);
  });
  const n = msjs ? msjs.length : 0;
  useLayoutEffect(() => {
    if (!msjs || leidoT === null) return;
    const d = desliza(); if (!d) return;
    if (!vistos.current) {                                     // al abrir: a la raya de «mensajes nuevos», o al final
      const raya = d.querySelector(".mj-nuevos-linea");
      if (raya) d.scrollTop = Math.max(0, raya.offsetTop - 90); else d.scrollTop = d.scrollHeight;
      cerca.current = d.scrollHeight - d.scrollTop - d.clientHeight < CERCA_PX;
      if (cerca.current) setTimeout(marcarLeido, ENTRADA_MS);   // al terminar de entrar: marcarlo rearma la lista
    } else if (n > vistos.current) {
      const nuevos = msjs.slice(vistos.current);
      if (cerca.current || nuevos.some((m) => m.mio)) { d.scrollTop = d.scrollHeight; marcarLeido(); }
      else setNuevosAbajo((x) => x + nuevos.filter((m) => !m.mio && m.tipo !== "sistema").length);
    }
    vistos.current = n || 1;
  }, [n, leidoT === null]);
  // la altura de lo de abajo (crece con el texto, la cita o la grabadora): la lista deja ese espacio
  useLayoutEffect(() => {                                    // antes de pintar (si no, el chat brincaba al entrar)
    const el = comp.current, p = pantalla.current && pantalla.current.closest(".pantalla");
    if (!el || !p || typeof ResizeObserver === "undefined") return undefined;
    let alto = 0;
    const medir = () => {
      const h = Math.ceil(el.getBoundingClientRect().height);
      if (h === alto) return;
      alto = h; p.style.setProperty("--mj-comp", h + "px");
      if (cerca.current) { const d = desliza(); if (d) d.scrollTop = d.scrollHeight; }
    };
    const ro = new ResizeObserver(medir); ro.observe(el); medir();
    return () => ro.disconnect();
  }, []);
  useEffect(() => {
    const acomodar = () => [80, 320].forEach((ms) => setTimeout(() => { if (cerca.current) { const d = desliza(); if (d) d.scrollTop = d.scrollHeight; } }, ms));
    document.addEventListener("focusin", acomodar); document.addEventListener("focusout", acomodar);
    return () => { document.removeEventListener("focusin", acomodar); document.removeEventListener("focusout", acomodar); };
  }, []);
  // ir a un mensaje (desde una cita o desde «Buscar en el chat»)
  const irA = (id) => {
    const d = desliza(), el = d && d.querySelector(`[data-mid="${String(id).replace(/"/g, "")}"]`);
    if (!el) return aviso("Ese mensaje ya no está en este dispositivo");
    el.scrollIntoView({ block: "center", behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    setResaltado(id); setTimeout(() => setResaltado((x) => (x === id ? "" : x)), 1600);
  };
  useEffect(() => {
    const oir = (e) => { if (e.detail && e.detail.clave === clave) setTimeout(() => irA(e.detail.id), 450); };
    document.addEventListener("onix-mj-ir", oir);
    return () => document.removeEventListener("onix-mj-ir", oir);
  });

  // ---- mandar
  const seguroDeEnviar = () => {
    if (c && c.bloquea && !okCambio) { setHoja("cambio"); return false; }
    return true;
  };
  const mandar = () => {
    const t = texto.trim();
    if (!t || !cliente) return;
    if (t.length > 4000) return aviso("Es muy largo: parte el mensaje en dos.");
    if (!seguroDeEnviar()) return;
    enviar(cliente, { tipo, id: chatId }, { tipo: "texto", texto: t, re: re ? re.reId : null });
    setTexto(""); setRe(null);
    if (area.current) area.current.style.height = "";
  };
  const alTerminarNota = async (nota) => {
    if (alPin) {                                                // elegido a propósito: por el Walkie, sin cifrado de extremo a extremo
      setAlPin(false); setMandandoPin(true);
      try {
        await api(`/app/walkie/mandar?para=${encodeURIComponent(chatId)}`, new Blob([nota.wav], { type: "audio/wav" }), "audio/wav");
        const b = await api(`/app/walkie/bandeja?con=${encodeURIComponent(chatId)}`); setWk(b.mensajes || []);
      } catch (e) { aviso((e && e.message) || "La nota no llegó al Pin"); }
      setMandandoPin(false);
      return;
    }
    if (!seguroDeEnviar()) return aviso("La nota no se envió: revisa primero el número de seguridad.");
    enviar(cliente, { tipo, id: chatId }, { tipo: "voz", wav: nota.wav, dur: nota.dur, forma: nota.forma });
    setRe(null);
  };
  const grab = useGrabadora({ alTerminar: alTerminarNota, alNegar: (m) => setMicro(m === "https" ? "https" : "permiso"), aviso });
  const reintentar = (m) => {
    if (m.enCola) reintentarCola(cliente, m.id);
    else cliente.reintentar(m.gid, m.id).catch((e) => aviso(e.message));
  };
  const borrar = async (m) => {
    try {
      if (m.enCola) quitarDeCola(m.id);
      else if (m.walkie) marcas.borrarWalkie(m.wid);
      else await borrarEnEsteDispositivo(cliente, m.gid, m.id);
    } catch (e) { aviso(e.message); }
  };
  const borrarTodos = async (m) => {
    try { await cliente.borrarParaTodos(m.gid, [m.id]); aviso("Se borró para todos"); } catch (e) { aviso(e.message); }
  };
  const elegirFoto = async (e) => {
    const f = e.target.files && e.target.files[0];
    e.target.value = "";
    if (!f) return;
    try { setFoto(await prepararFoto(f)); } catch (x) { aviso((x && x.message) || "Esa foto no se pudo abrir"); }
  };
  const soltarFoto = () => { if (foto && foto.url) URL.revokeObjectURL(foto.url); setFoto(null); };
  const mandarFoto = () => {
    if (!foto || !cliente) return;
    if (!seguroDeEnviar()) { soltarFoto(); return; }
    enviar(cliente, { tipo, id: chatId }, { tipo: "foto", jpeg: foto.jpeg, ancho: foto.ancho, alto: foto.alto, mini: foto.mini });
    soltarFoto(); setRe(null);
  };
  const copiar = async (t) => { try { await navigator.clipboard.writeText(t); aviso("Copiado"); } catch (e) { aviso("No se pudo copiar"); } };
  const responder = (m) => {
    setRe({ id: m.id, reId: m.walkie ? "wk_" + m.wid : m.id, quien: m.mio ? "Tú" : nombreDe(m.de), texto: previaDe({ ...m, mio: false }) || "Nota de voz", walkie: !!m.walkie });
    if (area.current) area.current.focus();
  };
  const crecer = (el) => { el.style.height = "auto"; el.style.height = Math.min(132, el.scrollHeight + 2) + "px"; };

  // ---- qué se puede hacer abajo
  const grupoActivo = tipo === "grupo" && g && g.activo === "activo";
  const sinCifrado = tipo === "amigo" && c && !c.cifrado;       // el amigo solo tiene el Walkie
  const intruso = c && c.gid && mj.intrusos[c.gid];
  const gDirecto = tipo === "amigo" && c && c.gid ? mj.vista.grupos.find((x) => x.id === c.gid) : null;
  const atrasado = (gDirecto && gDirecto.atrasado) || (tipo === "amigo" && c && !c.gid && c.gids.some((id) => { const x = mj.vista.grupos.find((y) => y.id === id); return x && (x.activo === "roto" || x.activo === "sin_llaves"); }));
  const preparando = tipo === "amigo" && cola.some((x) => x.estado === "cola") && (!c || !c.gid);
  const puedeEscribir = !mj.sinHttps && (tipo === "amigo" ? !!c && !sinCifrado && !intruso : grupoActivo && !g.atrasado);
  const numeroPegado = traeNumeroSeguridad(texto) || (msjs || []).slice(-6).some((m) => m.tipo === "texto" && traeNumeroSeguridad(m.texto));
  const reiniciar = async () => {
    try {
      for (const id of c.gids) { const x = mj.vista.grupos.find((y) => y.id === id); if (x && (x.activo !== "fuera")) await cliente.salir(id); }
      await asegurarDirecto(cliente, chatId);
      aviso("Listo: el chat cifrado empezó de nuevo");
    } catch (e) { aviso(e.message); }
  };
  const grabando = !!grab.modo;
  const marcador = alPin ? `Nota al Pin de ${corto} · Walkie` : re && re.walkie ? "Respuesta cifrada" : "Mensaje";

  const cabeza = (
    <button className="mj-titulo" onClick={() => abrir({ que: "mensajes_info", id: clave, tipo, chat: chatId, titulo: nombre })} aria-label={`${nombre}. Ver la información del chat`}>
      {c && <Avatar chat={c} clase="chico" />}
      <span className="mj-titulo-txt">
        <span className="mj-titulo-n">{nombre}</span>
        {tipo === "amigo" ? (c && c.gid ? <Seguridad estado={c.seguridad} /> : sinCifrado ? <span className="mj-titulo-s">Solo Walkie</span> : null)
          : g && g.activo === "activo" ? <span className="mj-titulo-s">{g.miembros.length === 1 ? "Solo tú" : `${g.miembros.length} miembros`}</span> : null}
      </span>
    </button>
  );

  return (
    <Pantalla titulo={cabeza} sinTituloGrande clase="mj-chat"
      izq={<button className="atras" onClick={atras} aria-label={`Regresar a ${de}`}><Ico.chevI /></button>}
      der={tor ? <PastillaTor tor /> : undefined}
      fijo={
        <>
          {(nuevosAbajo > 0 || lejos) && (
            <button className={"mj-pildora" + (nuevosAbajo ? "" : " sola")} onClick={() => bajar(true)} aria-label={nuevosAbajo ? `${nuevosAbajo} mensajes nuevos. Ir al final` : "Ir al final"}>
              {nuevosAbajo > 0 && <span>{nuevosAbajo === 1 ? "1 mensaje nuevo" : `${nuevosAbajo} mensajes nuevos`}</span>}<IcoFlechaAbajo tam={16} />
            </button>
          )}
          <div className="componer mj-componer" ref={comp}>
            {mj.sinConexion && <div className="mj-banner en-chat" role="status"><IcoSinRed /><span>Sin conexión. Los mensajes se enviarán al reconectar.</span></div>}
            {numeroPegado && <div className="mj-banner en-chat" role="note"><IcoEscudo /><span>Comparar el número por este mismo chat no sirve: si alguien se hace pasar por {corto}, también mandaría uno falso. Compáralo en persona o en una llamada.</span></div>}
            {intruso && <div className="mj-sin-cifrado" role="alert">Este chat tiene a alguien más que no debería estar. No se manda nada aquí.<button className="btn borde" onClick={reiniciar}>Cerrarlo y empezar uno nuevo</button></div>}
            {atrasado && !intruso && <div className="mj-sin-cifrado" role="alert">Este dispositivo ya no puede abrir lo nuevo de este chat.<button className="btn borde" onClick={reiniciar}>Empezar de nuevo el chat cifrado</button></div>}
            {mj.sinHttps && <div className="mj-sin-cifrado">Para escribir y grabar aquí, la app tiene que abrir con https, desde su dirección segura.</div>}
            {sinCifrado && !alPin && !grabando && (
              <div className="mj-sin-cifrado">
                {corto} solo tiene el Walkie. Lo que le mandes irá sin cifrado de extremo a extremo.
                <button className="btn borde" onClick={() => setAlPin(true)}>Mandar por Walkie</button>
              </div>
            )}
            {tipo === "grupo" && g && g.activo === "activo" && g.atrasado && <div className="mj-sin-cifrado" role="alert">Este dispositivo se quedó atrás del grupo. Sal y pide que te vuelvan a invitar.</div>}
            {(puedeEscribir || alPin || grabando) && (
              <>
                {re && !grabando && (
                  <div className="mj-barra-re">
                    <div><b>Respondiendo a {re.quien}</b><span>{re.texto}</span></div>
                    <button onClick={() => setRe(null)} aria-label="Quitar la respuesta"><IcoX /></button>
                  </div>
                )}
                {alPin && (
                  <div className="mj-destino" role="status"><IcoAntena tam={13} /><span>La siguiente nota va al Pin de {corto} por el Walkie, sin cifrado de extremo a extremo.</span>
                    {!grabando && <button onClick={() => setAlPin(false)} style={{ fontWeight: 600, color: "var(--tinta-2)", minHeight: 32, marginLeft: "auto" }}>Cancelar</button>}</div>
                )}
                {grab.tope && <div className="mj-fijo-nota" role="status">Se alcanzó el máximo de {Math.round(MAX_NOTA_S / 60)} min. Envíala o bórrala.</div>}
                <div className="mj-comp-fila" style={{ position: "relative" }}>
                  <CandadoFlotante g={grab} />
                  {grab.modo === "fijo" || grab.modo === "revisar" ? <BarraGrabando g={grab} /> : (
                    <>
                      {tipo === "amigo" && !grabando && !alPin && !sinCifrado && !texto.trim() && (
                        <button className="mj-redondo" onClick={() => setHoja("alpin")} aria-label={`Mandar al Pin de ${corto} (Walkie, sin cifrado de extremo a extremo)`}><IcoAntena /></button>
                      )}
                      {!grabando && !alPin && !sinCifrado && (
                        <button className="mj-redondo" onClick={() => fotoInput.current && fotoInput.current.click()} aria-label="Mandar una foto cifrada"><IcoFoto /></button>
                      )}
                      {grab.modo === "grabando" || grab.modo === "abriendo" ? <BarraGrabando g={grab} /> : (
                        <textarea ref={area} rows={1} value={texto} maxLength={4000} placeholder={mandandoPin ? "Mandando al Pin…" : marcador} aria-label={marcador} disabled={alPin}
                          enterKeyHint="enter" onChange={(e) => { setTexto(e.target.value); crecer(e.target); }} />
                      )}
                      {texto.trim() && !grabando
                        ? <button className="mj-redondo lleno" onPointerDown={(e) => e.preventDefault()} onClick={mandar} aria-label="Enviar mensaje cifrado"><Ico.subir /></button>
                        : <button className={"mj-redondo" + (grab.modo === "grabando" ? " grabando" : "")} disabled={mandandoPin || grab.modo === "abriendo"} {...grab.boton}
                            aria-label={alPin ? `Grabar una nota para el Pin de ${corto}. Mantén presionado, o toca una vez para manos libres` : "Grabar nota de voz. Mantén presionado, o toca una vez para manos libres"}><Ico.micro /></button>}
                    </>
                  )}
                </div>
              </>
            )}
          </div>
        </>
      }>
      <div ref={pantalla} />
      {!mj.listo || !msjs || (tipo === "grupo" && !g && !mj.vista.listo) ? <div style={{ paddingTop: 18 }}><Esqueleto filas={4} /></div>
        : tipo === "grupo" && !g ? <p className="mj-sistema" style={{ marginTop: 40 }}>Este grupo ya no está en este dispositivo.</p>
        : tipo === "grupo" && g.activo !== "activo" ? <EstadoGrupo g={g} cliente={cliente} atras={atras} />
        : (
          <div className="mj-hilo" role="log" aria-label={tipo === "amigo" ? `Mensajes con ${nombre}` : `Mensajes de ${nombre}`}>
            {!sinCifrado && (
              <p className="mj-sistema"><IcoCandado tam={12} />Los mensajes y notas de este chat van cifrados de extremo a extremo. El servidor de Ónix los transporta, pero no puede leerlos ni escucharlos. <button onClick={() => setHoja("cifrado")}>Más información</button></p>
            )}
            {(g || gDirecto) && (g || gDirecto).misOtrosCels > 0 && (
              <div className="mj-banner en-chat" role="alert" style={{ margin: "4px 0 8px" }}><IcoEscudo /><span>{AVISO_CEL_PROPIO}. Si no es tuyo, alguien más lee este chat con tu cuenta.</span></div>
            )}
            {tipo === "grupo" && (g.faltanEnHub || []).length > 0 && (
              <div className="mj-banner en-chat" role="alert" style={{ margin: "4px 0 8px" }}><IcoEscudo />
                <span>El servidor ya no tiene a {g.faltanEnHub.map((x) => x.nombre).join(", ")} en este grupo, pero su dispositivo sigue con las llaves.</span>
                <button onClick={() => abrir({ que: "mensajes_info", id: clave, tipo, chat: chatId, titulo: nombre })}>Revisar</button></div>
            )}
            {tipo === "grupo" && g.rol === "admin" && g.pendientes.length > 0 && (
              <div className="lista" style={{ margin: "4px -12px 8px" }}><Fila icono={<GrupoAvatar colores={g.pendientes.map((p) => p.color)} tam={32} />}
                t={g.pendientes.length === 1 ? `${g.pendientes[0].nombre || "Alguien"} quiere entrar` : `${g.pendientes.length} personas quieren entrar`}
                s="Toca para aceptar o rechazar" onClick={() => setHoja("pendientes")} /></div>
            )}
            {tipo === "grupo" && g.rol === "admin" && g.miembros.length <= 1 && !g.pendientes.length && (
              <div className="mj-saluda"><span>Solo estás tú. Invita a alguien con un código: entra cuando lo aceptes.</span>
                <button className="btn borde" style={{ width: "auto", padding: "0 22px", textDecoration: "none", color: "var(--tinta)" }} onClick={() => setHoja("invitar")}>Invitar a alguien</button></div>
            )}
            {msjs.length === 0 && tipo === "amigo" && !sinCifrado && (
              <div className="mj-saluda"><Avatar chat={c} clase="grande" /><b>Saluda a {corto}.</b>
                <button onClick={() => abrir({ que: "mensajes_info", id: clave, tipo, chat: chatId, titulo: nombre })}>Verificar</button></div>
            )}
            {msjs.length === 0 && sinCifrado && (
              <div className="mj-saluda"><Avatar chat={c} clase="grande" /><b>{corto} usa el Walkie.</b><span>Aquí aparecen sus notas de voz. Van sin cifrado de extremo a extremo.</span></div>
            )}
            {lineas.map((l) => {
              if (l.clase === "dia") return <div key={l.id} className="mj-dia" role="separator">{dia(l.t)}</div>;
              if (l.clase === "nuevos") return <div key={l.id} className="mj-nuevos-linea" role="separator">{l.n === 1 ? "1 mensaje nuevo" : `${l.n} mensajes nuevos`}</div>;
              if (l.clase === "walkie_explica") return <p key={l.id} className="mj-sistema"><IcoAntena tam={12} />Las notas del Walkie pasan por el servidor de Ónix para que el Pin las pueda reproducir, así que no van cifradas de extremo a extremo. Lo que mandes desde aquí sí va cifrado.</p>;
              if (l.clase === "sistema") {
                const m = l.m;
                if (m.que === "ilegible") return <div key={l.id} className="mj-r sola"><div className="mj-b rota">Este mensaje no se pudo abrir en este dispositivo.<button onClick={() => setHoja("cifrado")}>Más información</button></div></div>;
                if (m.que === "llave") return (
                  <button key={l.id} className="mj-sistema fuerte toca" onClick={() => abrir({ que: "mensajes_info", id: clave, tipo, chat: chatId, titulo: nombre, verificar: m.cuenta })}>
                    <IcoEscudo tam={12} />El número de seguridad de {tipo === "amigo" ? corto : m.nombre || "alguien"} cambió. Pasa cuando cambia de teléfono o reinstala Ónix. Toca para verificar.
                  </button>
                );
                if (tipo === "amigo" && m.que === "te_sacaron") return <p key={l.id} className="mj-sistema">Este chat cifrado se cerró. Al escribir se abre uno nuevo.</p>;
                const t = textoSistema(m);
                return t ? <p key={l.id} className={"mj-sistema" + (esAvisoFuerte(m) ? " fuerte" : "")}>{t}</p> : null;
              }
              const m = l.m;
              return <Burbuja key={l.id} l={l} quien={nombreDe(m.de)} mostrarQuien={tipo === "grupo"} color={g && g.nombres[m.de] && g.nombres[m.de].color}
                sinVerificar={tipo === "grupo" && g && !m.mio && g.verificados[m.de] !== true} rep={rep} nueva={sinOir(m)} resaltada={resaltado === m.id}
                citado={m.tipo === "texto" && leerCita(m.texto).re ? citadoDe(leerCita(m.texto).re) : null} irA={irA}
                abrirMenu={setMenu} responder={responder} reintentar={reintentar} cliente={cliente} verFoto={setVerFoto}
                visto={vistosOn && m.mio && yaVisto(m, grupoDe(m))} />;
            })}
            {preparando && <p className="mj-sistema" role="status">{{
              esperando: `Falta que ${corto} abra Mensajes en su cel una vez: ahí se terminan de armar sus llaves. Tu mensaje sale solo en cuanto lo haga.`,
              pendiente: `${corto} abrió un chat cifrado contigo. Se termina de armar en cuanto llegue su respuesta; tu mensaje sale solo.`,
              sin_llaves: "Este cel ya no tiene las llaves de este chat. En la info del chat toca «Empezar de nuevo el chat cifrado».",
              intruso: "Este chat tiene a alguien más. Ciérralo y empieza uno nuevo.",
            }[(mj.preparando || {})[chatId]] || "Preparando el chat cifrado…"}</p>}
          </div>
        )}
      <div ref={fin} />
      <HojaCifrado abierta={hoja === "cifrado"} cerrar={() => setHoja("")} />
      <HojaMicrofono motivo={micro} cerrar={() => setMicro("")} />
      <HojaMensaje m={menu} cerrar={() => setMenu(null)} responder={responder} copiar={copiar} borrar={borrar} borrarTodos={borrarTodos} reintentar={reintentar}
        vistoPorNombres={vistosOn && tipo === "grupo" && menu && menu.mio && menu.estado === "mandado" ? vistoPor(menu, grupoDe(menu)).map(nombreDe) : null} />
      <input ref={fotoInput} type="file" accept="image/*" hidden onChange={elegirFoto} />
      <Hoja abierta={!!foto} cerrar={soltarFoto} titulo="Mandar foto">
        {foto && (
          <div className="pad mj-hoja">
            <img className="mj-foto-previa" src={foto.url} alt="La foto que vas a mandar" />
            <p className="chico">Va cifrada de extremo a extremo y sin sus datos de ubicación.</p>
            <div className="botones sin-lados">
              <button className="btn" onClick={mandarFoto}>Enviar</button>
              <button className="btn borde" onClick={soltarFoto}>Cancelar</button>
            </div>
          </div>
        )}
      </Hoja>
      {verFoto && createPortal(
        // fuera de la pantalla que se desliza: encima de todo, también de la barra de abajo
        <div className="mj-visor" role="dialog" aria-label="Foto" onClick={() => setVerFoto("")}>
          <img src={verFoto} alt="Foto" />
          <button className="mj-visor-x" aria-label="Cerrar la foto" onClick={() => setVerFoto("")}><IcoX /></button>
        </div>, document.body)}
      <HojaAlPin abierta={hoja === "alpin"} cerrar={() => setHoja("")} nombre={corto} elegir={() => { setHoja(""); setAlPin(true); }} />
      <HojaCambio abierta={hoja === "cambio"} cerrar={() => setHoja("")} nombre={corto}
        verificar={() => { setHoja(""); abrir({ que: "mensajes_info", id: clave, tipo, chat: chatId, titulo: nombre, verificar: chatId }); }}
        enviarIgual={() => { marcas.cambioVisto(chatId); setOkCambio(true); setHoja(""); aviso("Listo. Vuelve a tocar enviar."); }} />
      {g && <HojaInvitar abierta={hoja === "invitar"} cerrar={() => setHoja("")} cliente={cliente} grupo={chatId} nombre={g.nombre} />}
      {g && <HojaPendientes abierta={hoja === "pendientes"} cerrar={() => setHoja("")} cliente={cliente} grupo={chatId} pendientes={g.pendientes} />}
    </Pantalla>
  );
}

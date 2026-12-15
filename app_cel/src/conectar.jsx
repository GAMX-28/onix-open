// Conectar un Pin nuevo.
// Con tu PC prendida: la app pide a tu PC un código de 6 números, tú lo escribes en la página que abre el Pin (su propia
// red Wi-Fi, «Onix-XXXX») junto con tu Wi-Fi, y aquí esperamos a que el Pin llegue a tu PC con ese código. Cuando llega,
// la app enseña la huella de la llave que se conectó y tú la comparas con la de la pantalla del Pin: si alguien de tu
// Wi-Fi se hizo pasar por tu PC y conectó otra llave con tu código, no coincide y tu PC la suelta (y la quita de tu nube).
// Con tu PC apagada: el código lo da tu nube y la app hace de mensajera (docs/pin-nube-wireguard.md). Con tu cel en la
// red del Pin, la app le habla directo en http://192.168.4.1 (sin internet). Primero el Pin dice su llave pública y tú
// comparas su huella con la que sale en la pantalla del Pin (si alguien hizo una red falsa con su nombre, no coincide):
// hasta que digas que sí, la app no le pasa nada. Luego le pasa tu Wi-Fi, el código y lo público del túnel. El Pin
// apaga su red, tu cel regresa a su Wi-Fi y la app le pasa esa llave a tu nube; el Pin entra solo por el túnel
// cifrado con el código.
// Por tu nube con código (lo normal desde la 5.33, si tu nube tiene dirección de onixpin.com): la app enseña un código
// que trae el nombre de tu nube, «alex-123456». Se pega en la página del Pin igual que con tu PC, y el Pin, ya en ese
// Wi-Fi, le toca él solo a https://alex.onixpin.com/pin/alta. Sirve desde cualquier Wi-Fi (la escuela, los datos del
// cel) y sin Tailscale; al final se compara la huella, igual que con tu PC. Lo de la app de mensajera queda para las
// nubes sin dirección de onixpin.com.
// La red del Pin lleva contraseña (sale en su pantalla, también como QR). Nada secreto del Pin pasa por aquí.
// En el iPhone esto funciona porque la app se abre por http en tu Tailscale (100.x): una página https no podría
// hablarle al Pin, que también va por http. El Pin solo contesta a la página de tu nube (CORS), y en cuanto la app le
// manda tu Wi-Fi, solo a esa misma página.
import { copiar as copiarTexto } from "./guias.jsx";
import { useEffect, useRef, useState } from "react";
import { api, guardar, leer } from "./base.js";
import { huellaCorta, origenParaElPin } from "./huella.js";
import { Pantalla, Ico, Cara } from "./ui.jsx";
import "./conectar.css";

const bonito = (c) => (c ? `${c.slice(0, 3)} ${c.slice(3)}` : "");

// la huella en dos renglones, como en la pantalla del Pin («A1B2 C3D4» / «E5F6 0718»)
function Huella({ texto }) {
  const t = String(texto || "");
  return (
    <div className="cx-huella mono" aria-label={`Huella del Pin: ${t}`}>
      <span>{t.slice(0, 9)}</span><span>{t.slice(10)}</span>
    </div>
  );
}
const PIN = "http://192.168.4.1";                     // la red del Pin en modo conectar
const GUARDADO = "onix_conectar_nube";                 // por si el iPhone recarga la app a la mitad

// le habla al Pin en su red (sin internet): GET si no hay cuerpo; POST con JSON si lo hay
async function alPin(ruta, cuerpo, ms = 4000) {
  const c = new AbortController();
  const t = setTimeout(() => c.abort(), ms);
  try {
    const op = { cache: "no-store", signal: c.signal };
    if (cuerpo !== undefined) {
      op.method = "POST";
      op.headers = { "Content-Type": "application/json" };
      op.body = JSON.stringify(cuerpo);
    }
    const r = await fetch(PIN + ruta, op);
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.error || `El Pin contestó ${r.status}`);
    return d;
  } finally {
    clearTimeout(t);
  }
}

const barras = (rssi) => (rssi > -60 ? "Excelente" : rssi > -72 ? "Buena" : "Débil");
const sinRed = (e) => e instanceof TypeError || (e && e.name === "AbortError");   // sin internet todavía, no un «no»

export function ConectarPin({ atras, puesto }) {
  const [cod, setCod] = useState(null);              // {codigo, dura, modo, nube?}
  const [estado, setEstado] = useState("pidiendo");  // pidiendo · esperando · confirmar · listo · quitado · vencido · error
  const [error, setError] = useState("");
  const [quedan, setQuedan] = useState(0);
  // con tu PC apagada (la app de mensajera): pin · huella · wifi · probando · volver · avisando
  const [paso, setPaso] = useState("pin");
  const [pinVisto, setPinVisto] = useState(null);    // {id, version} de /hola
  const [redes, setRedes] = useState(null);
  const [ssid, setSsid] = useState("");
  const [manual, setManual] = useState(false);
  const [clave, setClave] = useState("");
  const [cuenta, setCuenta] = useState("");          // el usuario, en redes de escuela u oficina (WPA2-Enterprise)
  const [conCuenta, setConCuenta] = useState(false);
  const [msg, setMsg] = useState("");
  const [huellaPc, setHuellaPc] = useState("");      // (con tu PC) la huella de la llave que se conectó con tu código
  const [quitando, setQuitando] = useState(false);
  const [copiado, setCopiado] = useState(false);
  const [yaPuesto, setYaPuesto] = useState(!!puesto);   // el Pin ya prendió su red (se lo pediste desde la app)
  const [poniendo, setPoniendo] = useState(false);
  // el código hay que llevarlo a la página del Pin, y esa página tapa la app: se copia para pegarlo allá
  const copiar = async () => {
    if (await copiarTexto(cod.pegar || cod.codigo)) setCopiado(true);
    else { setCopiado(false); setMsg(cod.pegar ? "No se pudo copiar. Escríbelo tal cual en la página del Pin, con todo y guion." : "No se pudo copiar. Apréndetelo: son 6 números."); }
  };
  const ponerAConectar = async () => {
    setPoniendo(true); setMsg("");
    try {
      const r = await api("/app/pin/conectar_wifi", {});
      if (r && r.ok) setYaPuesto(true); else setMsg((r && r.error) || "No se pudo poner a conectar");
    } catch (e) { setMsg(e.message); }
    setPoniendo(false);
  };
  const relevo = useRef(null);                       // {codigo, nube, pin: {id, wg_pub}, confirmado, enviado, paso, t, dura}

  const nube = cod && cod.modo === "nube";
  const conCodigo = !!(nube && cod.pegar);           // por tu nube, pegando el código en la página del Pin
  const mensajera = nube && !conCodigo;              // por tu nube, con la app pasándole todo al Pin (por Tailscale)

  const recordar = (cambios) => {
    relevo.current = { ...(relevo.current || {}), ...cambios };
    guardar(GUARDADO, relevo.current);
  };
  const olvidar = () => { relevo.current = null; guardar(GUARDADO, null); };
  const irA = (p) => { setPaso(p); if (relevo.current) recordar({ paso: p }); };

  const pedir = async (porNube) => {
    setEstado("pidiendo"); setError(""); setMsg(""); setCopiado(false); setPaso("pin"); setPinVisto(null); setRedes(null); setHuellaPc("");
    olvidar();
    try {
      const r = await api("/app/pin/codigo", porNube ? { modo: "nube" } : {});
      if (!r || !r.ok) throw new Error((r && r.error) || "No se pudo pedir el código");
      setCod(r); setQuedan(r.dura || 900); setEstado("esperando");
      if (r.modo === "nube") recordar({ codigo: r.codigo, pegar: r.pegar || "", nube: r.nube, dura: r.dura || 900, t: Date.now(), paso: "pin" });
    } catch (e) { setError(e.message); setEstado("error"); }
  };

  // al abrir: si el iPhone recargó la app a la mitad de conectarlo por la nube, se sigue donde iba
  useEffect(() => {
    const g = leer(GUARDADO, null);
    const vivo = g && g.codigo && g.t && (Date.now() - g.t) / 1000 < (g.dura || 900) - 20;
    if (!vivo) { pedir(); return; }
    relevo.current = g;
    setCod({ ok: true, codigo: g.codigo, pegar: g.pegar || "", dura: g.dura, modo: "nube", nube: g.nube });
    setQuedan(Math.max(0, Math.round((g.dura || 900) - (Date.now() - g.t) / 1000)));
    setEstado("esperando");
    // sin haberle pasado tu Wi-Fi todavía: se vuelve a buscar al Pin (y a comparar su huella)
    setPaso(!(g.pin && g.pin.wg_pub && g.confirmado && g.enviado) ? "pin" : g.paso === "avisando" ? "avisando" : "volver");
  }, []);

  // mientras esperas: cada pocos segundos pregunta si el Pin ya llegó (si el cel está en la red del Pin, falla y sigue)
  useEffect(() => {
    if (estado !== "esperando") return;
    let vivo = true;
    const id = setInterval(async () => {
      try {
        const v = await api("/app/pin/vinculo", {});
        if (!vivo) return;
        if (v.estado === "listo") {
          // con tu PC: antes de «Listo», comparar la huella de la llave que se conectó con la de la pantalla del Pin
          const h = !mensajera && typeof v.huella === "string" ? v.huella : "";
          setHuellaPc(h); setEstado(h ? "confirmar" : "listo"); olvidar();
        }
        else if (v.estado === "vencido") { setEstado("vencido"); olvidar(); }
        if (typeof v.quedan === "number") setQuedan(v.quedan);
      } catch (e) { /* sin internet mientras estás en la red del Pin: ya contestará */ }
    }, 2500);
    const reloj = setInterval(() => setQuedan((q) => Math.max(0, q - 1)), 1000);
    return () => { vivo = false; clearInterval(id); clearInterval(reloj); };
  }, [estado]);

  // (nube) paso «pin»: en cuanto el cel ve al Pin en su red, guarda su llave pública (para comparar la huella) y pide
  // las redes Wi-Fi que el Pin alcanza
  useEffect(() => {
    if (!mensajera || estado !== "esperando" || paso !== "pin") return;
    let vivo = true;
    const buscar = async () => {
      try {
        const h = await alPin("/hola", undefined, 2500);
        if (!vivo || !h.onix_pin) return;
        if (!h.nube || !huellaCorta(h.wg_pub)) { setError("Este Pin tiene un firmware viejo. Actualízalo a la versión 0.6 o conéctalo con tu PC prendida."); setEstado("error"); return; }
        vivo = false;                       // ya lo vimos: que no se repita mientras bajan las redes
        setPinVisto(h);
        recordar({ pin: { id: h.id, wg_pub: h.wg_pub }, confirmado: false, enviado: false });  // solo lo público del Pin
        irA("huella");
        try { setRedes(await alPin("/redes", undefined, 8000)); } catch (e) { setRedes([]); }
      } catch (e) { /* todavía no estás en la red del Pin */ }
    };
    buscar();
    const id = setInterval(buscar, 2500);
    return () => { vivo = false; clearInterval(id); };
  }, [mensajera, estado, paso]);

  // (nube) paso «probando»: el Pin entra a tu Wi-Fi; cuando ya entró, se le dice que apague su red
  useEffect(() => {
    if (!mensajera || paso !== "probando") return;
    let vivo = true, fallas = 0;
    const id = setInterval(async () => {
      try {
        const e = await alPin("/estado", undefined, 2500);
        fallas = 0;
        if (!vivo) return;
        if (e.estado === "wifi_mal") { setMsg("El Pin no se pudo conectar a ese Wi-Fi. Revisa la contraseña y que sea de 2.4 GHz."); irA("wifi"); }
        else if (e.estado === "esperando_nube" || e.estado === "vinculando") {
          alPin("/cerrar_red", {}).catch(() => {});
          irA("volver");
        } else if (e.estado === "codigo_mal" || e.estado === "sin_nube") { setError(e.detalle || "El Pin no pudo terminar."); setEstado("error"); olvidar(); }
      } catch (x) {                       // al entrar a tu Wi-Fi el Pin a veces cambia de canal y el cel se sale un momento
        if (++fallas >= 6 && vivo) irA("volver");
      }
    }, 1200);
    return () => { vivo = false; clearInterval(id); };
  }, [mensajera, paso]);

  // (nube) paso «volver»: en cuanto el cel tiene internet otra vez, le pasa a tu nube la llave pública del Pin
  useEffect(() => {
    if (!mensajera || estado !== "esperando" || paso !== "volver") return;
    let vivo = true, ocupado = false;
    const avisar = async () => {
      const g = relevo.current;
      if (ocupado || !g || !g.pin || !g.confirmado || !g.enviado) return;   // sin la huella confirmada, nada a tu nube
      ocupado = true;
      try {
        await api("/app/pin/registrar", { codigo: g.codigo, wg_pub: g.pin.wg_pub, id: g.pin.id });
        if (vivo) irA("avisando");
      } catch (e) {
        if (vivo && !sinRed(e)) { setError(e.message); setEstado("error"); olvidar(); }
      } finally { ocupado = false; }
    };
    avisar();
    const id = setInterval(avisar, 3000);
    return () => { vivo = false; clearInterval(id); };
  }, [mensajera, estado, paso]);

  // ya confirmaste la huella: ahora sí se le pasa tu Wi-Fi al Pin, y tiene que contestar con la misma llave
  const conectarNube = async () => {
    const red = (ssid || "").trim();
    const g = relevo.current;
    if (!red || !g || !g.pin || !g.confirmado) return;
    setMsg("");
    try {
      const r = await alPin("/nube", { ssid: red, clave, cuenta: conCuenta ? cuenta.trim() : "", codigo: cod.codigo, nube: cod.nube }, 8000);
      if (!r.ok || !r.wg_pub) throw new Error(r.error || "El Pin no contestó bien");
      if (r.wg_pub !== g.pin.wg_pub || r.id !== g.pin.id) {
        olvidar();
        setError("El Pin contestó con otra llave distinta a la de la huella que revisaste. No se le pasó nada a tu nube. Por si acaso cambia la contraseña de tu Wi-Fi y vuelve a empezar.");
        setEstado("error");
        return;
      }
      recordar({ enviado: true });
      irA("probando");
    } catch (e) {
      setMsg(sinRed(e) ? "Perdí al Pin. Revisa que tu cel siga en la red del Pin." : e.message);
    }
  };

  // la huella no es la de la pantalla: esa red no era la de tu Pin. No se le pasó nada (ni tu Wi-Fi)
  const noEsMiPin = () => {
    olvidar();
    setError("Entonces esa red no era la de tu Pin: alguien cerca puede tener una con el mismo nombre. No se le pasó nada, ni tu Wi-Fi. Sal de esa red, aléjate un poco y vuelve a empezar; entra a la red con la contraseña que sale en la pantalla de tu Pin.");
    setEstado("error");
  };
  const siEsMiPin = () => { recordar({ confirmado: true }); irA("wifi"); };

  // con tu PC: la huella no es la de la pantalla (o el Pin enseña una y aquí no llegó ninguna): tu PC suelta esa llave
  const noEraMiPin = async () => {
    setQuitando(true);
    try {
      const r = await api("/app/pin/rechazar", { huella: huellaPc });
      if (!r || !r.ok) throw new Error((r && r.error) || "No se pudo desconectar");
      setError(r.pendiente ? "Tu nube no contestó: en cuanto conteste, tu PC le quita esa llave." : "");
      setEstado("quitado");
    } catch (e) { setError(e.message || "No se pudo desconectar. Intenta otra vez."); }
    finally { setQuitando(false); }
  };

  const min = Math.floor(quedan / 60), seg = String(quedan % 60).padStart(2, "0");
  const vence = `se vence en ${min}:${seg}`;

  const heroNube = () => {
    if (paso === "wifi") return (<>
      <h2>Es tu Pin</h2>
      <p>{pinVisto && pinVisto.id ? `${pinVisto.id}: ` : ""}¿a qué Wi-Fi se conecta? Tiene que ser de 2.4 GHz; casi todos los módems tienen una.</p>
    </>);
    if (paso === "huella") return (<>
      <h2>Hay un Pin cerca. ¿Es el tuyo?</h2>
      <p>Revisa que la pantalla del Pin diga esta misma huella:</p>
      <Huella texto={huellaCorta(relevo.current && relevo.current.pin && relevo.current.pin.wg_pub)} />
    </>);
    if (paso === "probando") return (<>
      <h2>Entrando a tu Wi-Fi…</h2>
      <p>Quédate en la red del Pin unos segundos.</p>
    </>);
    if (paso === "volver") return (<>
      <h2>El Pin ya entró a tu Wi-Fi</h2>
      <p>Ahora tu cel tiene que regresar a su Wi-Fi o a sus datos. El Pin apaga su red en unos segundos y casi siempre tu cel se cambia solo; si no, cámbiate en Ajustes › Wi-Fi.</p>
      <div className="cx-buscando">Esperando internet para avisarle a tu nube</div>
    </>);
    if (paso === "avisando") return (<>
      <h2>Tu nube ya sabe</h2>
      <p>El Pin está entrando por su túnel cifrado. Casi siempre tarda menos de un minuto.</p>
      <div className="cx-sub">Tu código {vence}</div>
    </>);
    return (<>
      <h2>Conectar con tu nube</h2>
      <p>Tu PC está apagada, así que tu cel le pasa todo al Pin. Deja esta pantalla abierta.</p>
      <div className="cx-buscando">Buscando a tu Pin</div>
    </>);
  };

  return (
    <Pantalla titulo="Conectar un Pin" izq={<button className="atras" onClick={atras}><Ico.chevI /><span>Pin</span></button>}>
      <div className="cx-hero">
        <Cara real tam={120} modo={estado === "pidiendo" || (estado === "esperando" && (!mensajera || (paso !== "wifi" && paso !== "huella"))) ? "piensa" : ""} />
        {estado === "confirmar" ? (
          <>
            <h2>Se conectó un Pin. ¿Es el tuyo?</h2>
            <p>Revisa que la pantalla de tu Pin diga esta misma huella:</p>
            <Huella texto={huellaPc} />
          </>
        ) : estado === "quitado" ? (
          <>
            <h2>Quedó desconectado</h2>
            {conCodigo ? <>
              <p>Ese no era tu Pin: tu nube quitó su llave y ya no entra. {error}</p>
              <p>Alguien más usó tu código antes que tu Pin. Pide otro, no se lo enseñes a nadie y conecta tu Pin otra vez.</p>
            </> : <>
              <p>Ese no era tu Pin: tu PC soltó su llave y ya no entra a tu nube. {error}</p>
              <p>Alguien de tu Wi-Fi pudo hacerse pasar por tu PC y quedarse con la llave de tu casa. Por si acaso, en tu PC corre «CAMBIAR_TOKEN», cambia la contraseña de tu Wi-Fi y conecta tu Pin otra vez.</p>
            </>}
            <button className="btn" onClick={() => pedir(nube)}>Conectar otra vez</button>
          </>
        ) : estado === "listo" ? (
          <>
            <h2>Listo, ya está conectado</h2>
            <p>{nube ? "Tu Pin habla con tu nube por un túnel cifrado. Para que también hable directo con tu PC en tu Wi-Fi (es más rápido), conéctalo una vez con tu PC prendida."
              : "Tu Pin ya habla con tu PC. Gira la corona y vas a ver tus carátulas."}</p>
            <button className="btn" onClick={atras}>Ver mi Pin</button>
            {!nube && !huellaPc && (
              <button className="cx-enlace" disabled={quitando} onClick={noEraMiPin}>Este Pin no mandó su huella. ¿La pantalla de tu Pin enseña una? Entonces no fue él: desconéctalo</button>
            )}
            {!nube && !huellaPc && error && <p className="cx-msg mal">{error}</p>}
          </>
        ) : estado === "error" ? (
          <>
            <h2>No se pudo terminar</h2>
            <p>{error}</p>
            <button className="btn" onClick={() => pedir(nube)}>Intentar otra vez</button>
          </>
        ) : estado === "vencido" ? (
          <>
            <h2>El código ya no sirve</h2>
            <p>Duran 15 minutos y se cancelan después de 5 intentos equivocados.</p>
            <button className="btn" onClick={() => pedir(nube)}>Pedir otro código</button>
          </>
        ) : mensajera && estado === "esperando" ? heroNube() : (
          <>
            <div className={"cx-cod mono" + (conCodigo ? " cx-cod-nube" : "")} aria-label="Tu código">
              {conCodigo && <span>{cod.pegar.slice(0, -6)}</span>}
              {estado === "pidiendo" ? "··· ···" : bonito(cod && cod.codigo)}
            </div>
            <div className="cx-sub">{estado === "pidiendo" ? "Pidiendo el código" : `Código para la página del Pin, ${vence}`}</div>
            {estado === "esperando" && <button className="btn" style={{ marginTop: 14 }} onClick={copiar}>{copiado ? "Copiado ✓" : "Copiar código"}</button>}
          </>
        )}
      </div>

      {/* con tu PC prendida: como siempre, el código se escribe en la página del Pin */}
      {/* por tu nube con código: igual que con tu PC, pero el Pin puede estar en cualquier Wi-Fi */}
      {estado === "esperando" && conCodigo && <>
        <ol className="pasos cx-pasos">
          <li><b>Pon el Pin a conectar.</b> En el Pin: Configuración › Conectar a otro Wi-Fi. En su pantalla sale un código QR.</li>
          <li><b>Copia el código</b> con el botón de arriba. Lleva el nombre de tu nube y 6 números, todo junto.</li>
          <li><b>Apunta la cámara de tu iPhone al QR del Pin</b> y toca el aviso para entrar a su red. Si no lo lee, entra en Ajustes › Wi-Fi a la red que empieza con Onix, con la contraseña que sale abajo del QR. Se abre sola una página del Pin.</li>
          <li><b>Escoge el Wi-Fi</b> donde va a vivir el Pin, escribe su contraseña y pega el código. Si es la red de una escuela u oficina, la página también pide tu usuario. Sirve el hotspot de tu cel.</li>
          <li><b>Regresa aquí.</b> Cuando el Pin entre a tu nube, aquí comparas su huella con la de su pantalla.</li>
        </ol>
        {msg && <p className="cx-msg mal">{msg}</p>}
        <p className="cx-nota">No hace falta tu PC ni estar en tu casa. Si el Pin dice que el código ya no sirve o se te pasa el tiempo, pide otro.</p>
        <div className="pad-h"><button className="btn borde" onClick={() => pedir(true)}>Pedir otro código</button></div>
      </>}

      {(estado === "pidiendo" || (estado === "esperando" && !nube)) && <>
        <ol className="pasos cx-pasos">
          {yaPuesto
            ? <li><b>Tu Pin ya prendió su red.</b> En su pantalla salen su nombre, como <b>Onix-7F3A</b>, y su contraseña.</li>
            : <li><b>Pon el Pin a conectar.</b> {estado === "esperando" && <button className="link-btn" disabled={poniendo} onClick={ponerAConectar}>{poniendo ? "Avisándole" : "Ponlo a conectar desde aquí"}</button>} (si está conectado), o en el Pin: Configuración › Conectar a otro Wi-Fi. En su pantalla sale su red, como <b>Onix-7F3A</b>, y su contraseña.</li>}
          <li><b>Copia el código</b> con el botón de arriba antes de cambiarte de red: la página del Pin se abre encima y tapa esta app.</li>
          <li><b>Conéctate a esa red</b> en Ajustes › Wi-Fi de tu iPhone, con la contraseña de la pantalla del Pin (son 10 letras, todo junto, sin espacios). Se abre sola una página del Pin.</li>
          <li><b>Escoge tu Wi-Fi</b>, escribe su contraseña y pega el código (mantén el dedo en la casilla del código y dale Pegar). Tiene que ser de 2.4 GHz; casi todos los módems tienen una.</li>
          <li><b>Regresa aquí.</b> Cuando el Pin llegue a tu PC, sus ojos parpadean dos veces y aquí sale Listo.</li>
        </ol>
        {msg && <p className="cx-msg mal">{msg}</p>}
        <p className="cx-nota">Tu PC tiene que estar prendida, con Ónix abierto y en el mismo Wi-Fi. Si se te pasa el tiempo, pide otro código.</p>
        {estado === "esperando" && <div className="pad-h"><button className="btn borde" onClick={() => pedir()}>Pedir otro código</button></div>}
        {estado === "esperando" && cod && cod.nube_posible && (
          <button className="cx-enlace" onClick={() => pedir(true)}>¿Tu Pin está en otro Wi-Fi que tu PC, o tu PC se va a apagar? Conéctalo con tu nube</button>
        )}
      </>}

      {/* con tu PC apagada: la app le pasa todo al Pin */}
      {estado === "esperando" && mensajera && paso === "pin" && <>
        <ol className="pasos cx-pasos">
          <li><b>Pon el Pin a conectar.</b> Mantén la corona y el botón del puntito lila 3 segundos. En su pantalla sale el nombre de su red, como <b>Onix-7F3A</b>.</li>
          <li><b>Conéctate a esa red</b> en Ajustes › Wi-Fi de tu iPhone, con la contraseña que sale abajo en la pantalla del Pin. Si se abre sola una página del Pin, ciérrala con «Cancelar» y escoge «Usar sin internet».</li>
          <li><b>Regresa aquí</b> sin cerrar la app. En cuanto tu cel vea al Pin, aquí mismo comparas su huella y le pasas tu Wi-Fi.</li>
        </ol>
        {!origenParaElPin() && <p className="cx-msg mal">Para conectarlo así, abre la app con la dirección de tu nube que empieza con «http://100.» (la de Tailscale): desde esta dirección el Pin no le contesta.</p>}
        <p className="cx-nota">Tu código {vence}. Si no encuentra al Pin, revisa que sigas en su red; si tienes prendido «Exit Node» en Tailscale, apágalo un momento.</p>
        <div className="pad-h"><button className="btn borde" onClick={() => pedir(true)}>Pedir otro código</button></div>
      </>}

      {estado === "esperando" && mensajera && paso === "wifi" && <>
        <div className="cx-redes" role="list">
          {redes === null ? <p className="cx-nota">Buscando redes…</p>
            : !redes.length ? <p className="cx-nota">El Pin no vio ninguna red de 2.4 GHz. Escribe el nombre abajo.</p>
            : redes.map((r) => (
              <button key={r.ssid} type="button" role="listitem" className={"cx-red" + (!manual && ssid === r.ssid ? " si" : "")}
                onClick={() => { setManual(false); setSsid(r.ssid); setConCuenta(!!r.cuenta); }}>
                <span>{r.ssid}</span><small>{barras(r.rssi)}{r.segura ? "" : " · abierta"}</small>
              </button>
            ))}
        </div>
        {!manual ? <button className="cx-enlace" onClick={() => { setManual(true); setSsid(""); }}>Escribir el nombre de otra red</button> : (
          <label className="cx-campo">Nombre de la red
            <input value={ssid} onChange={(e) => setSsid(e.target.value)} autoComplete="off" autoCapitalize="none" />
          </label>
        )}
        {conCuenta ? (
          <label className="cx-campo">Usuario de esa red (matrícula o correo)
            <input value={cuenta} onChange={(e) => setCuenta(e.target.value)} autoComplete="username" autoCapitalize="none" autoCorrect="off" spellCheck={false} />
          </label>
        ) : <button className="cx-enlace" onClick={() => setConCuenta(true)}>Mi red pide usuario y contraseña</button>}
        <label className="cx-campo">Contraseña
          <input type="password" value={clave} onChange={(e) => setClave(e.target.value)} autoComplete="current-password" />
        </label>
        <div className="pad-h"><button className="btn" disabled={!ssid.trim()} onClick={conectarNube}>Conectar</button></div>
        {msg && <p className="cx-msg mal">{msg}</p>}
      </>}

      {estado === "esperando" && mensajera && paso === "huella" && <>
        <div className="pad-h cx-botones">
          <button className="btn" onClick={siEsMiPin}>Sí, dice lo mismo</button>
          <button className="btn borde" onClick={noEsMiPin}>No, dice otra cosa</button>
        </div>
        <p className="cx-nota">Así sabes que le estás hablando a tu Pin y no a una red que se llama igual. Hasta que digas que sí, no se le pasa nada.</p>
      </>}

      {estado === "confirmar" && <>
        <div className="pad-h cx-botones">
          <button className="btn" onClick={() => {
            setError(""); setEstado("listo");
            api("/app/pin/confirmar", {}).catch(() => {});       // el Pin quita su huella de la pantalla y regresa a lo suyo
          }}>Sí, dice lo mismo</button>
          <button className="btn borde" disabled={quitando} onClick={noEraMiPin}>{quitando ? "Desconectándolo" : "No, dice otra cosa"}</button>
        </div>
        {error && <p className="cx-msg mal">{error}</p>}
        <p className="cx-nota">{conCodigo ? "Así sabes que lo que entró a tu nube con tu código es tu Pin y no alguien más." : "Así sabes que lo que se conectó con tu código es tu Pin, y no alguien de tu Wi-Fi haciéndose pasar por tu PC."} La huella se queda unos minutos en la pantalla del Pin (con un clic a la corona se quita).</p>
      </>}

      {estado === "esperando" && mensajera && (paso === "volver" || paso === "avisando") && (
        <p className="cx-nota">Si el Pin enseña que no llegó a tu nube, pide otro código y vuelve a empezar. Tu código {vence}.</p>
      )}
    </Pantalla>
  );
}

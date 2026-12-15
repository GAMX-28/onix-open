// La bienvenida: la primera vez que entras (o cuando la vuelves a abrir desde Ajustes) deja a tu asistente a tu
// medida en unas cuantas pantallas. Cada respuesta se guarda en cuanto sigues, así que si cierras a la mitad no se
// pierde nada. Todo se puede cambiar después en Ajustes.
import { useEffect, useState } from "react";
import { motion, AnimatePresence } from "motion/react";
import { api } from "./base.js";
import { Cara, useAviso } from "./ui.jsx";
import { ENLACES } from "./enlaces.js";
import { useAjustes, FilaClave, Grupo, Conector, Interruptor, oirVoz, callarVoz, AvisosCel, ConexionToque, hayToque } from "./ajustes.jsx";
import { PasoAPaso, ES_IPHONE, ES_ANDROID, EN_COMPU, ES_MAC, COMO_APP, Copiable } from "./guias.jsx";
import { TestRapido } from "./vida.jsx";
import { useDireccion, EscogerDireccion, AccionesDireccion } from "./direccion.jsx";
import { PasoLlave, HAY_LLAVES, ES_NATIVA } from "./seguridad.jsx";

const TONOS = [["Respetuoso", "respetuoso", "De usted y sin apodos"], ["Casual", "casual", "Educado pero en confianza"], ["De compas", "compa", "Bien relajado"]];
const VOCES = [["Dalia", "es-MX-DaliaNeural"], ["Jorge", "es-MX-JorgeNeural"], ["Álvaro", "es-ES-AlvaroNeural"]];

function Caja({ etiqueta, valor, cambiar, placeholder, max = 60, auto }) {
  return <label className="bv-caja"><span>{etiqueta}</span>
    <input className="campo" maxLength={max} autoFocus={auto} value={valor} placeholder={placeholder} onChange={(e) => cambiar(e.target.value)} /></label>;
}
function Opciones({ valor, opciones, cambiar }) {
  return <div className="bv-opciones">{opciones.map(([t, v, d]) => (
    <button key={v} aria-pressed={valor === v} onClick={() => cambiar(v)}><b>{t}</b>{d && <span>{d}</span>}</button>))}</div>;
}

// Ónix en tu compu. En una compu: el instalador ya conectado (trae su código y tu dirección en el nombre). En el cel:
// qué abrir en la compu para bajarlo desde ahí.
function PasoCompu({ nombre }) {
  const aviso = useAviso();
  const [yendo, setYendo] = useState(false);
  const bajar = async () => {
    setYendo(true);
    try {
      const c = await api("/app/vincular", { instalador: true });
      const ruta = ES_MAC ? c.instalador_mac : c.instalador;
      if (!ruta) throw new Error("Todavía no hay instalador para esta compu");
      location.href = ruta;
      aviso(ES_MAC ? "Se está bajando: ábrelo cuando termine" : "Se está bajando: ábrelo cuando termine y dale Instalar");
    } catch (e) { aviso(e.message); }
    setYendo(false);
  };
  const aqui = typeof location !== "undefined" ? location.host : "";
  return EN_COMPU ? <>
    <h1>{nombre} en esta compu</h1>
    <p className="bv-tenue">En la compu además abre apps, ve tu pantalla, controla la música y graba lo que suena. El instalador ya viene conectado con tu {nombre}: no hay que escribir nada.</p>
    <div className="botones"><button className="btn" disabled={yendo} onClick={bajar}>{yendo ? "Preparando" : ES_MAC ? "Bajar para esta Mac" : "Bajar para esta PC"}</button></div>
    <p className="bv-tenue">El instalador sirve 15 minutos. Si lo haces después, está en Ajustes › Agregar tu PC.</p>
  </> : <>
    <h1>{nombre} en tu compu</h1>
    <p className="bv-tenue">En la compu además abre apps, ve tu pantalla, controla la música y graba lo que suena.</p>
    <ol className="bv-pasos">
      <li>En tu compu abre esta dirección y entra con tu cuenta:</li>
    </ol>
    <Copiable texto={aqui} />
    <ol className="bv-pasos" start={2}>
      <li>Ve a <b>Ajustes › Agregar tu PC</b> y baja el instalador. Ya viene conectado: no hay que escribir nada.</li>
      <li>Ábrelo y dale <b>Instalar</b>. Al terminar, {nombre} sale arriba de tu pantalla.</li>
    </ol>
    <p className="bv-tenue">Si no tienes compu o lo haces después, toca Seguir.</p>
  </>;
}

export function Bienvenida({ cerrar, abrir, oculta = false }) {
  const { a, poner, cargar } = useAjustes();
  const aviso = useAviso();
  const [paso, setPaso] = useState(0);
  const [d, setD] = useState(null);                    // lo que vas escribiendo (se guarda al seguir)
  const dir = useDireccion();                          // tu dirección (ana.onixpin.com): la escoges aquí si no lo hiciste en el portal
  const [dirNueva, setDirNueva] = useState(null);
  useEffect(() => callarVoz, []);                      // si se cierra con la muestra sonando, se calla
  useEffect(() => {
    if (a && !d) setD({ usuario: a.usuario || "", ciudad: a.ciudad && a.usuario ? a.ciudad : "", asistente: a.asistente || "Ónix",
      tono: a.tono || "casual", voz: a.voz, escuela_portal: a.escuela_portal || "", matricula: a.matricula || "", negocio_nombre: a.negocio_nombre || "" });
  }, [a]);
  if (!a || !d) return <div className="bv-pantalla"><div className="bv-centro"><Cara tam={88} modo="piensa" /></div></div>;
  const ms = a.modulos || {};
  const on = (k) => ms[k] && ms[k].activo;
  const nombre = d.asistente.trim() || "Ónix";
  const pon = (k, v) => setD({ ...d, [k]: v });
  const guardarTexto = (...ks) => ks.forEach((k) => { if ((d[k] || "").trim() !== (k === "asistente" ? a.asistente : a[k] || "")) poner(k, d[k].trim()); });

  // corta: lo que de verdad hace falta para empezar, y todo con botones. Lo demás (Spotify, Canvas, el conector de
  // Claude) sale en Ajustes y Ónix lo pide cuando lo necesita.
  const PASOS = [
    { id: "tu", listo: d.usuario.trim() && d.ciudad.trim(), al_seguir: () => guardarTexto("usuario", "ciudad") },
    // el dueño no la cambia (no ve el paso); sin portal (Tailscale) no hay dirección que escoger
    ...(dir.info && !dir.info.error && !dir.info.sin_portal && !dir.info.dueno && dir.info.direccion ? [{ id: "direccion", listo: true, al_seguir: () => {
      if (!dirNueva || dir.info.elegida) return;          // saltarlo: se queda la sugerida y la escoges luego en Ajustes
      api("/app/direccion", { accion: "elegir", d: dirNueva }).then((r) => { dir.setInfo(r); aviso(r.mensaje || "Listo"); }).catch((e) => aviso(e.message));
    } }] : []),
    // tu llave de acceso (Face ID): después de tu dirección, para que la llave ya sirva ahí
    ...(HAY_LLAVES && ES_NATIVA && !a.cliente_sin_portal ? [{ id: "llave", listo: true, al_seguir: () => {} }] : []),
    ...(COMO_APP ? [] : [{ id: "inicio", listo: true, al_seguir: () => {} }]),
    ...(a.claude_listo ? [] : [{ id: "tu_claude", listo: true, al_seguir: () => {} }]),
    { id: "modulos", listo: true, al_seguir: () => {} },
    ...(on("escuela") || on("negocio") ? [{ id: "detalles", listo: true, al_seguir: () => guardarTexto("escuela_portal", "matricula", "negocio_nombre") }] : []),
    { id: "conoceme", listo: true, al_seguir: () => {} },
    { id: "avisos", listo: true, al_seguir: () => {} },
    ...(hayToque(a, "google") ? [{ id: "google", listo: true, al_seguir: () => {} }] : []),
    // su compu: antes no había paso para esto y al primer cliente le tuvieron que explicar cómo conectarla
    ...(a.tiene_pc || a.cliente_sin_portal ? [] : [{ id: "tu_pc", listo: true, al_seguir: () => {} }]),
    { id: "extras", listo: true, al_seguir: () => {} },
    { id: "listo", listo: true, al_seguir: () => { if (d.asistente.trim()) guardarTexto("asistente"); } },
  ];
  const p = PASOS[Math.min(paso, PASOS.length - 1)];
  const seguir = () => {
    callarVoz();
    try { p.al_seguir(); } catch (e) { aviso(e.message); }
    if (p.id === "listo") { poner("bienvenida_hecha", true); setTimeout(cerrar, 250); return; }
    setPaso(paso + 1);
  };
  const saltar = () => { callarVoz(); poner("bienvenida_hecha", true); cerrar(); };

  const cuerpo = {
    hola: <div className="bv-centro">
      <Cara tam={110} />
      <h1>Hola</h1>
      <p>Tu asistente, a tu medida en un minuto: tu nombre, cómo quieres que te hable y qué quieres que haga.</p>
      <p className="bv-tenue">Todo se puede cambiar después en Ajustes.</p>
    </div>,
    tu: <>
      <div className="bv-hola"><Cara tam={72} /></div>
      <h1>Hola, ¿cómo te llamas?</h1>
      <Caja etiqueta="Tu nombre" auto valor={d.usuario} cambiar={(v) => pon("usuario", v)} placeholder="Ana" max={40} />
      <Caja etiqueta="Tu ciudad" valor={d.ciudad} cambiar={(v) => pon("ciudad", v)} placeholder="Monterrey" />
      <p className="bv-tenue">La ciudad es para el clima, los vuelos y los lugares que le pidas. Todo lo demás es con botones y se puede cambiar después.</p>
    </>,
    llave: <PasoLlave nombre={nombre} />,
    direccion: dir.info && (dir.info.elegida ? <>
      <h1>Tu dirección</h1>
      <p className="bv-tenue">Ya la escogiste al crear tu cuenta. Con ella entras a tu {nombre} desde cualquier navegador.</p>
      <div className="dir-tarjeta"><div className="dir-etiq">Tu {nombre} está en</div>
        <div className="dir-grande"><b>{dir.info.direccion}</b>.{dir.info.dominio}</div></div>
      <AccionesDireccion info={dir.info} />
      <p className="dir-nota">Si un día la quieres cambiar, está en Ajustes › Cuenta (una sola vez).</p>
    </> : <>
      <h1>Escoge tu dirección</h1>
      <p className="bv-tenue">Así se va a llamar tu {nombre} en internet. Ya está apartada <b>{dir.info.direccion}.{dir.info.dominio}</b>; si te gusta otra, escógela.</p>
      <EscogerDireccion info={dir.info} cambio={setDirNueva} preseleccion={false} />
      <p className="dir-nota">Si ahorita no, toca Seguir: se queda la apartada y la escoges después en Ajustes › Cuenta.</p>
    </>),
    asistente: <>
      <h1>¿Cómo se llama tu asistente?</h1>
      <Caja etiqueta="Su nombre" valor={d.asistente} cambiar={(v) => pon("asistente", v)} placeholder="Ónix" max={20} />
      <div className="bv-etiq">Cómo te habla</div>
      <Opciones valor={d.tono} opciones={TONOS} cambiar={(v) => pon("tono", v)} />
      <div className="bv-etiq">Su voz <span className="bv-pista">· toca una para oírla</span></div>
      <Opciones valor={d.voz} opciones={VOCES} cambiar={(v) => { pon("voz", v); oirVoz(v, aviso); }} />
    </>,
    inicio: <>
      <h1>Ponla como app</h1>
      <p className="bv-tenue">Así abre directo, a pantalla completa y te puede mandar avisos.</p>
      <ol className="bv-pasos">
        {ES_IPHONE ? <>
          <li>Abre esta página en <b>Safari</b> (en Chrome no sale la opción).</li>
          <li>Toca el botón de <b>Compartir</b>: el cuadrito con la flecha para arriba, abajo en medio (o arriba a la derecha en iPad).</li>
          <li>Baja y toca <b>«Agregar a pantalla de inicio»</b>, luego <b>«Agregar»</b>.</li>
          <li>Cierra Safari y abre {nombre} desde su ícono. Ahí sigues.</li>
        </> : ES_ANDROID ? <>
          <li>En Chrome toca los tres puntitos de arriba a la derecha.</li>
          <li>Toca <b>«Agregar a la pantalla principal»</b> o <b>«Instalar app»</b>.</li>
          <li>Ábrela desde su ícono.</li>
        </> : <>
          <li>En Chrome o Edge, busca el ícono de <b>instalar</b> a la derecha de la barra de dirección (una pantallita con flecha).</li>
          <li>Si no sale: menú de los tres puntitos › <b>Transmitir, guardar y compartir</b> › <b>Instalar página como app</b> (en Edge: Aplicaciones › Instalar este sitio).</li>
          <li>Se abre en su propia ventana y te queda en el menú Inicio.</li>
        </>}
      </ol>
      <p className="bv-tenue">Si ahora no puedes, toca Seguir: lo haces cuando quieras.</p>
    </>,
    tu_claude: <>
      <h1>Conecta tu Claude</h1>
      <p className="bv-tenue">Si tienes Claude Pro o Max, {nombre} piensa con tu plan y no se cobra nada aparte. Se hace una vez{EN_COMPU ? "" : " desde una compu"}.</p>
      <Grupo>
        <FilaClave k="api_key" t="Tu cuenta de Claude" s="Tócalo y te dice paso a paso cómo sacarlo" a={a} cargar={cargar} />
      </Grupo>
      <p className="bv-tenue">Si no tienes Claude o lo haces después, toca Seguir.</p>
    </>,
    modulos: <>
      <h1>¿Qué quieres que haga {nombre}?</h1>
      <p className="bv-tenue">Lo básico siempre va: platicar, recordatorios, alarmas, clima, correos y WhatsApp.</p>
      <div className="bv-modulos">
        {Object.entries(ms).map(([k, m]) => (
          <div key={k} className={"bv-modulo" + (m.activo ? " on" : "")} onClick={() => poner("modulos", { ...ms, [k]: { ...m, activo: !m.activo } })}>
            <div><b>{m.nombre}</b><span>{m.desc}</span></div>
            <Interruptor on={m.activo} etiqueta={m.nombre} cambiar={(v) => poner("modulos", { ...ms, [k]: { ...m, activo: v } })} />
          </div>
        ))}
      </div>
    </>,
    detalles: <>
      <h1>Unos detalles</h1>
      {on("escuela") && <>
        <Caja etiqueta="Dónde ves tus tareas (tu Canvas)" valor={d.escuela_portal} cambiar={(v) => pon("escuela_portal", v)} placeholder="canvas.miescuela.mx" max={200} />
        <Caja etiqueta="Tu matrícula (opcional)" valor={d.matricula} cambiar={(v) => pon("matricula", v)} placeholder="A0123456" max={20} />
        {d.escuela_portal.trim() && <a className="btn borde bv-link" target="_blank" rel="noopener"
          href={"https://" + d.escuela_portal.trim().replace(/^https?:\/\//, "").replace(/\/.*$/, "") + "/calendar"}>Abrir el calendario de mi Canvas</a>}
        <Grupo>
          <FilaClave k="canvas_ical" t="Calendario de Canvas" s="Copia «Feed del calendario» y toca aquí: se pega solo" a={a} cargar={cargar} />
        </Grupo>
      </>}
      {on("negocio") && <div style={{ marginTop: 22 }}><Caja etiqueta="El nombre de tu negocio" valor={d.negocio_nombre} cambiar={(v) => pon("negocio_nombre", v)} placeholder="Mi negocio" /></div>}
      {on("escuela") && <PasoAPaso id="canvas" abierta={!a.canvas} />}
    </>,
    tu_pc: <PasoCompu nombre={nombre} />,
    avisos: <>
      <h1>Conecta lo tuyo</h1>
      <p className="bv-tenue">Un toque cada uno. Lo que no quieras ahorita, sáltatelo: queda en Ajustes.</p>
      <AvisosCel />
    </>,
    conoceme: <>
      <h1>Que {nombre} te conozca</h1>
      <p className="bv-tenue">Unas preguntas de un toque para ayudarte sin que le expliques todo. Sáltate las que quieras; luego lo cambias en Tu vida › Conóceme.</p>
      <TestRapido compacto alTerminar={seguir} ahoritaNo={seguir} />
    </>,
    google: <>
      <h1>Conecta Google</h1>
      <p className="bv-tenue">Para que {nombre} lea tu correo y tu calendario, y use tu Drive: de ahí saca los videos y archivos de tus Proyectos (le pasas el link de una carpeta y aparece en Inicio).</p>
      <ConexionToque compacto red="google" a={a} cargar={cargar} />
      <p className="bv-tenue">Solo lee lo que le pidas. Si ahorita no, toca Seguir: está en Ajustes.</p>
    </>,
    cuentas: <>
      <h1>Tus cuentas</h1>
      <p className="bv-tenue">Opcional. Con tu correo y tu calendario te dice qué tienes hoy y qué correos llegaron, solo los lee.</p>
      <Grupo titulo="Correo">
        <FilaClave k="gmail_correo" t="Tu Gmail" a={a} cargar={cargar} visible />
        <FilaClave k="gmail_clave" t="Contraseña de app" a={a} cargar={cargar} />
      </Grupo>
      <Grupo titulo="Calendario">
        <FilaClave k="calendario_ical" t="Tu calendario" a={a} cargar={cargar} />
      </Grupo>
      <Grupo titulo="Spotify">
        <FilaClave k="spotify_client_id" t="Client ID" a={a} cargar={cargar} />
      </Grupo>
      <p className="bv-tenue">Toca cada fila y te dice paso a paso dónde sacarla. Con Spotify tu asistente pone música en tu cuenta.</p>
    </>,
    extras: <>
      <h1>Más para {nombre}</h1>
      <div className="bv-tarjeta">
        <Cara real tam={64} />
        <div><b>Ónix Pin</b><span>Un aparatito con pantalla redonda: le hablas a {nombre} sin sacar el cel, ves la hora, tu agenda y le mandas notas de voz a tus amigos.</span>
          <div className="bv-acciones-fila">
            <button className="btn chico" onClick={() => abrir && abrir({ que: "conectar_pin" })}>Ya tengo uno</button>
            <a className="btn borde chico" href={ENLACES.pin_comprar} target="_blank" rel="noopener">Comprar</a>
          </div></div>
      </div>
      <p className="bv-tenue">Si ahorita no, toca Seguir: {a.cliente && !on("pin") ? "luego lo prendes en Ajustes › Qué puede hacer y te sale su pestaña." : "están en la pestaña Pin y en Ajustes."}</p>
    </>,
    pin: <div className="bv-centro bv-producto">
      <Cara real tam={120} />
      <h1>Tu Ónix Pin</h1>
      <p>Un aparatito con pantalla redonda y una perilla: le hablas a {nombre} sin sacar el cel, ves la hora, el clima, tu agenda y tus entregas, y le mandas notas de voz a tus amigos con el Walkie.</p>
      <div className="bv-acciones">
        <button className="btn" onClick={() => abrir && abrir({ que: "conectar_pin" })}>Ya tengo uno: configurarlo</button>
        <a className="btn borde" href={ENLACES.pin_comprar} target="_blank" rel="noopener">Comprar un Pin</a>
        <button className="btn texto" onClick={seguir}>Más tarde</button>
      </div>
      <p className="bv-tenue">Después lo encuentras en la pestaña Pin.</p>
    </div>,
    claude: <>
      <h1>Úsalo desde Claude</h1>
      <p className="bv-tenue">Opcional. Si usas Claude, pega esta dirección como conector y Claude podrá usar a {nombre}: tus grabaciones, recordatorios y avisos.</p>
      <Conector />
    </>,
    listo: <div className="bv-centro">
      <Cara tam={110} />
      <h1>Listo, {d.usuario.trim() || "ya quedó"}</h1>
      <p>Escríbele o háblale a {nombre} en la pestaña de abajo o desde el Pin.</p>
      <p className="bv-tenue">Prueba con «¿qué tengo hoy?» o «recuérdame en 10 minutos tomar agua».</p>
    </div>,
  }[p.id];

  return (
    <div className="bv-pantalla" role="dialog" aria-label="Bienvenida" style={oculta ? { display: "none" } : undefined}>
      <div className="bv-arriba">
        <span className="bv-lado">{paso > 0 && <button className="bv-atras" onClick={() => { callarVoz(); setPaso(paso - 1); }}>Atrás</button>}</span>
        <span className="bv-cuenta">{paso + 1} de {PASOS.length}</span>
        <span className="bv-lado der">{p.id !== "listo" && <button className="bv-atras" onClick={saltar}>Saltar</button>}</span>
      </div>
      <AnimatePresence mode="wait">
        <motion.div key={p.id} className="bv-cuerpo" initial={{ opacity: 0, x: 24 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -24 }}
          transition={{ duration: 0.22, ease: "easeOut" }}>{cuerpo}</motion.div>
      </AnimatePresence>
      <div className="bv-abajo">
        {!["pin", "conoceme"].includes(p.id) && <button className="btn" disabled={!p.listo} onClick={seguir}>{p.id === "listo" ? `Abrir a ${nombre}` : p.id === "direccion" && dirNueva && !dir.info.elegida ? `Usar ${dirNueva}` : "Seguir"}</button>}
      </div>
    </div>
  );
}

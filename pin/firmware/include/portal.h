#pragma once
// La página de «Conectar un Pin». No la edites aquí: sale de docs/pin-portal.html de Ónix con
// herramientas/portal_h.py
static const char PORTAL_HTML[] PROGMEM = R"ONIX(<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Ónix Pin</title>
<style>
:root{--t:#EDE8DF;--g:#8A867F;--l:#B8A1FF;--b:#26252A;--f:#000}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--f);color:var(--t);font:16px/1.45 -apple-system,system-ui,"Segoe UI",Roboto,sans-serif;padding:28px 20px 40px;max-width:480px;margin:0 auto}
.ojos{display:flex;gap:22px;justify-content:center;margin:8px 0 22px}
.ojos i{width:18px;height:18px;border-radius:50%;background:var(--l);box-shadow:0 0 18px rgba(184,161,255,.55)}
h1{font-size:28px;letter-spacing:-.03em;font-weight:650}
p.s{color:var(--g);margin-top:4px}
label{display:block;font-size:13px;color:var(--g);margin:22px 0 6px}
.red{display:flex;justify-content:space-between;align-items:center;width:100%;padding:14px 2px;border:0;border-top:1px solid var(--b);background:none;color:var(--t);font:inherit;text-align:left}
.red:last-child{border-bottom:1px solid var(--b)}
.red.si{color:var(--l)}
.red small{color:var(--g);font-size:13px}
input{width:100%;height:50px;border-radius:10px;border:1px solid #333;background:#0E0D11;color:var(--t);font:inherit;padding:0 14px;outline:none}
input:focus{border-color:var(--l)}
#codigo{font:26px/1 ui-monospace,Menlo,monospace;letter-spacing:.3em;text-align:center}
button.ir{width:100%;height:52px;border:0;border-radius:10px;background:var(--t);color:#000;font-family:inherit;font-size:17px;font-weight:600;margin-top:26px}
button.ir:disabled{opacity:.35}
.otra{background:none;border:0;color:var(--g);font:inherit;text-decoration:underline;margin-top:10px}
#msg{margin-top:18px;min-height:22px;color:var(--g)}
#msg.mal{color:#F08A80}
#msg.bien{color:var(--l)}
.oculto{display:none}
.con-ver{position:relative}
.con-ver input{padding-right:64px}
.con-ver button{position:absolute;right:6px;top:7px;height:36px;padding:0 12px;border:0;border-radius:8px;background:#1C1B20;color:var(--t);font:inherit;font-size:14px}
p.chico{font-size:13px;margin-top:6px}
</style></head>
<body>
<div class="ojos" aria-hidden="true"><i></i><i></i></div>
<h1>Conecta tu Pin</h1>
<p class="s" id="intro">Escoge tu Wi-Fi, escribe su contraseña y pega el código de 6 números que te dio la app de Ónix.</p>
<p class="s" id="apagada">¿Tu PC está apagada? Cierra esta página y regresa a la app: ella me conecta con tu nube.</p>

<div id="paso1">
  <label>Tu Wi-Fi</label>
  <div id="redes"><p class="s">Buscando redes…</p></div>
  <button class="otra" id="manual" type="button">Escribir el nombre de otra red</button>
  <div id="otraRed" class="oculto"><label for="ssid">Nombre de la red</label><input id="ssid" autocomplete="off" autocapitalize="none"></div>

  <div id="conCuenta" class="oculto"><label for="cuenta">Usuario de esa red (matrícula o correo)</label><input id="cuenta" autocomplete="username" autocapitalize="none" autocorrect="off" spellcheck="false">
  <p class="s chico">Es una red de escuela u oficina: entra con tu usuario y tu contraseña, y el Pin los guarda para volver a entrar.</p></div>
  <button class="otra" id="pideCuenta" type="button">Mi red pide usuario y contraseña</button>

  <label for="clave">Contraseña de tu Wi-Fi</label>
  <div class="con-ver"><input id="clave" type="password" autocomplete="current-password" autocapitalize="none" autocorrect="off" spellcheck="false"><button type="button" id="ver">Ver</button></div>

  <div id="conCodigo">
  <label for="codigo" id="etqCodigo">Código de la app de Ónix (6 números)</label>
  <input id="codigo" inputmode="numeric" maxlength="7" placeholder="123 456" autocomplete="one-time-code">
  <p class="s chico" id="ayudaCodigo">Está en la app: Pin › Conectar a otro Wi-Fi. Si lo copiaste, mantén el dedo aquí y dale Pegar.</p>
  </div>

  <button class="ir" id="ir" disabled>Conectar</button>
  <div id="msg"></div>
</div>

<script>
const $ = (id) => document.getElementById(id);
let ssid = "";
let vinculado = false;              // el Pin ya es tuyo: para cambiar de Wi-Fi no hace falta el código
const TXT = {
  probando: "Entrando a tu Wi-Fi…", buscando: "Buscando tu PC…", vinculando: "Conectando con Ónix…",
  listo: "Listo. Regresa a la app: te va a pedir que compares la huella que sale en la pantalla del Pin.",
  listoWifi: "Listo, ya entré a tu Wi-Fi. Me reinicio y en unos segundos llego a Ónix solo.",
  wifi_mal: "No pude entrar a ese Wi-Fi. Revisa la contraseña y que sea de 2.4 GHz.",
  sin_pc: "No encontré tu PC en ese Wi-Fi. Revisa que esté prendida, con Ónix abierto y en la misma red. Si está apagada, regresa a la app: ella me conecta con tu nube.",
  perdido: "Perdí tu cel un momento. Si la app ya dice Listo, ya quedó; si no, vuelve a entrar a la red del Pin.",
};
function listo() {
  const c = $("codigo").value.replace(/\D/g, "");
  $("ir").disabled = !(ssid && (c.length === 6 || (vinculado && c.length === 0)));
}
function cuenta(si) { $("conCuenta").classList.toggle("oculto", !si); $("pideCuenta").classList.toggle("oculto", si); if (!si) $("cuenta").value = ""; }
function escoger(n, b, conCuenta) {
  cuenta(!!conCuenta);
  ssid = n; document.querySelectorAll(".red").forEach((x) => x.classList.toggle("si", x === b)); listo();
}
async function redes() {
  try {
    const r = await (await fetch("/redes")).json();
    $("redes").innerHTML = "";
    r.forEach((x) => {
      const b = document.createElement("button"); b.className = "red"; b.type = "button";
      const barras = x.rssi > -60 ? "Excelente" : x.rssi > -72 ? "Buena" : "Débil";
      b.innerHTML = `<span></span><small>${barras}${x.segura ? "" : " · abierta"}</small>`;
      b.firstChild.textContent = x.ssid;
      b.onclick = () => escoger(x.ssid, b, x.cuenta);
      $("redes").appendChild(b);
    });
    if (!r.length) $("redes").innerHTML = '<p class="s">No vi ninguna red de 2.4 GHz. Escribe el nombre abajo.</p>';
  } catch (e) { $("redes").innerHTML = '<p class="s">No pude buscar redes. Escribe el nombre abajo.</p>'; }
}
$("ver").onclick = () => { const c = $("clave"); const v = c.type === "password"; c.type = v ? "text" : "password"; $("ver").textContent = v ? "Ocultar" : "Ver"; };
$("pideCuenta").onclick = () => { cuenta(true); $("cuenta").focus(); };
$("manual").onclick = () => { $("otraRed").classList.remove("oculto"); $("ssid").focus(); };
$("ssid").oninput = (e) => { ssid = e.target.value.trim(); document.querySelectorAll(".red").forEach((x) => x.classList.remove("si")); listo(); };
$("codigo").oninput = (e) => {
  const d = e.target.value.replace(/\D/g, "").slice(0, 6);
  e.target.value = d.length > 3 ? d.slice(0, 3) + " " + d.slice(3) : d; listo();
};
function msg(t, c) { $("msg").textContent = t; $("msg").className = c || ""; }
$("ir").onclick = async () => {
  $("ir").disabled = true; msg(TXT.probando);
  try {
    await fetch("/conectar", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ssid, clave: $("clave").value, cuenta: $("cuenta").value.trim(), codigo: $("codigo").value.replace(/\D/g, "") }) });
  } catch (e) { msg("El Pin no contestó. Revisa que sigas en su red.", "mal"); $("ir").disabled = false; return; }
  const t0 = Date.now();
  let fallas = 0;
  const vuelta = async () => {
    let e = {};
    try { e = await (await fetch("/estado")).json(); fallas = 0; }
    catch (x) {                       // al entrar a tu Wi-Fi el Pin a veces cambia de canal y el cel se sale un momento
      if (++fallas >= 5) { msg(TXT.perdido, "mal"); $("ir").disabled = false; return; }
      return setTimeout(vuelta, 1500);
    }
    if (e.estado === "listo") return msg(e.detalle === "Wi-Fi guardado" ? TXT.listoWifi : TXT.listo, "bien");
    if (e.estado === "codigo_mal") { msg(e.detalle || "Código equivocado. Revísalo en la app.", "mal"); $("ir").disabled = false; return; }
    if (e.estado === "wifi_mal" || e.estado === "sin_pc") { msg(e.detalle || TXT[e.estado], "mal"); $("ir").disabled = false; return; }
    msg(TXT[e.estado] || TXT.probando);
    if (Date.now() - t0 > 60000) { msg("Se está tardando mucho. Intenta otra vez.", "mal"); $("ir").disabled = false; return; }
    setTimeout(vuelta, 1000);
  };
  setTimeout(vuelta, 1000);
};
async function hola() {
  try {
    const h = await (await fetch("/hola")).json();
    vinculado = !!h.vinculado;
  } catch (e) { vinculado = false; }
  if (vinculado) {
    $("intro").textContent = "Escoge tu Wi-Fi y escribe su contraseña. Este Pin ya es tuyo: no necesitas código.";
    $("apagada").classList.add("oculto");
    $("etqCodigo").textContent = "Código de la app (solo si Ónix ya no reconoce a tu Pin)";
    $("ayudaCodigo").textContent = "Déjalo vacío para nomás cambiar de Wi-Fi. Si tu compu ya no lo reconoce, pide uno en la app: Pin › Conectar a otro Wi-Fi.";
  }
  listo();
}
hola();
redes();
</script>
</body></html>
)ONIX";

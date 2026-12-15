const URL_ONIX = "__URL__";
const CLAVE = "__CLAVE__";
const ATAJO = "Ónix";

const C = {
  fondo: Color.dynamic(new Color("#ECEBE7"), new Color("#000000")),
  tinta: Color.dynamic(new Color("#121212"), new Color("#EDE8DF")),
  tinta2: Color.dynamic(new Color("#57534D"), new Color("#A8A196")),
  tinta3: Color.dynamic(new Color("#8A867F"), new Color("#6F6A62")),
  riel: Color.dynamic(new Color("#D6D3CC"), new Color("#2A2826")),
};
const hablar = "__HABLAR__";   // tocar el widget: tu Atajo Ónix (o la app, si no tienes Atajo)

async function pedir() {
  try {
    const r = new Request(URL_ONIX + "/api/widget");
    r.headers = { "X-Widget": CLAVE };
    r.timeoutInterval = 8;
    const d = await r.loadJSON();
    if (r.response.statusCode !== 200) return { error: "La clave del widget ya no sirve. Cópialo otra vez desde la app." };
    return d;
  } catch (e) {
    return { error: "No alcanzo a Ónix. Revisa que Tailscale esté prendido." };
  }
}

function medidas(fam) {
  const w = Device.screenSize().width;
  const tabla = [[440, 170, 364], [430, 170, 364], [428, 170, 364], [414, 169, 360], [402, 162, 350], [393, 158, 338], [390, 158, 338], [375, 148, 321], [360, 141, 306]];
  let f = tabla.find((t) => Math.abs(t[0] - w) <= 1) || [w, Math.round(w * 0.402), Math.round(w * 0.86)];
  return { lado: f[1] - 2, ancho: (fam === "small" ? f[1] : f[2]) - 2 };
}
const PAD = 15;

// Ónix: la gomita (domo arriba, base más ancha) con su borde y los ojos lila, igual que en la app
function gomita(cx, cy, rx, ry) {
  const p = new Path();
  for (let k = 0; k <= 72; k++) {
    const a = (k / 72) * Math.PI * 2, c = Math.cos(a), s = Math.sin(a), abajo = s > 0;
    const nx = abajo ? 2.9 : 2.3, ny = abajo ? 3.3 : 2.05, ang = abajo ? 1 : 1 - 0.13 * Math.pow(-s, 1.4);
    const pt = new Point(cx + rx * Math.sign(c) * Math.pow(Math.abs(c), 2 / nx) * ang, cy + ry * Math.sign(s) * Math.pow(Math.abs(s), 2 / ny));
    k ? p.addLine(pt) : p.move(pt);
  }
  p.closeSubpath();
  return p;
}

function cara(tam, prendida) {
  const d = new DrawContext();
  d.size = new Size(tam, tam); d.opaque = false; d.respectScreenScale = true;
  const W = tam * 0.98, H = W * 0.89, cx = tam / 2, cy = tam / 2, b = W * 0.065;
  d.addPath(gomita(cx, cy, W / 2, H / 2)); d.setFillColor(new Color("#1C1B20")); d.fillPath();
  d.addPath(gomita(cx, cy + W * 0.004, W / 2 - b, H / 2 - b)); d.setFillColor(new Color("#0B0A0C")); d.fillPath();
  const o = W * 0.12, sep = W * 0.336, y = cy + H * 0.03 - o / 2;
  d.setFillColor(new Color(prendida ? "#B8A1FF" : "#6E5FA3"));
  d.fillEllipse(new Rect(cx - sep / 2 - o / 2, y, o, o));
  d.fillEllipse(new Rect(cx + sep / 2 - o / 2, y, o, o));
  return d.getImage();
}

function texto(pila, t, tam, color, peso) {
  const x = pila.addText(t);
  x.font = peso === "fuerte" ? Font.semiboldSystemFont(tam) : peso === "num" ? Font.mediumMonospacedSystemFont(tam) : Font.systemFont(tam);
  x.textColor = color || C.tinta;
  x.lineLimit = 1;
  return x;
}

function medidor(pila, ancho, nombre, valor) {
  const fila = pila.addStack(); fila.size = new Size(ancho, 0); fila.centerAlignContent();
  const n = texto(fila, nombre, 12, C.tinta2); n.minimumScaleFactor = 0.8;
  fila.addSpacer(4);
  fila.addSpacer();
  const v0 = texto(fila, valor == null ? "—" : `${Math.round(valor)} %`, 12, C.tinta, "num"); v0.rightAlignText();
  pila.addSpacer(5);
  const riel = pila.addStack(); riel.size = new Size(ancho, 5); riel.backgroundColor = C.riel; riel.cornerRadius = 2.5;
  const v = Math.max(0, Math.min(100, valor || 0));
  if (v > 0) { const lleno = riel.addStack(); lleno.size = new Size(Math.max(5, Math.round(ancho * v / 100)), 5); lleno.backgroundColor = C.tinta; lleno.cornerRadius = 2.5; }
  riel.addSpacer();
}

function cuando(t) {
  const d = new Date(t * 1000), hoy = new Date();
  const n = Math.round((new Date(hoy.toDateString()) - new Date(d.toDateString())) / 86400000);
  if (n === 0) return "Hoy";
  if (n === 1) return "Ayer";
  return d.toLocaleDateString("es-MX", { weekday: "long" }).replace(/^./, (c) => c.toUpperCase());
}
const min = (s) => { const m = Math.round((s || 0) / 60); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`; };

function columna(pila, ancho, d) {
  const arriba = pila.addStack(); arriba.centerAlignContent();
  arriba.addImage(cara(40, !d.error && d.pin)).imageSize = new Size(40, 40);
  arriba.addSpacer(10);
  const est = arriba.addStack(); est.layoutVertically();
  texto(est, d.error ? "Sin conexión" : d.pin ? "Pin conectado" : "Pin lejos", 15, C.tinta, "fuerte");
  est.addSpacer(1);
  texto(est, d.error ? "Revisa Tailscale" : d.pc ? "PC prendida" : "PC apagada", 12, C.tinta3);
  pila.addSpacer();
  if (d.error) {
    const x = pila.addText(d.error); x.font = Font.systemFont(12); x.textColor = C.tinta2; x.lineLimit = 3; x.minimumScaleFactor = 0.8;
    return;
  }
  medidor(pila, ancho, "Claude 5 h", d.sesion);
  pila.addSpacer(9);
  medidor(pila, ancho, "Semana", d.semana);
}

async function armar(fam) {
  const d = await pedir();
  const { ancho, lado } = medidas(fam);
  const alto = lado - 2 * PAD;
  const w = new ListWidget();
  w.backgroundColor = C.fondo;
  w.setPadding(PAD, PAD, PAD, PAD);
  w.url = hablar;
  w.refreshAfterDate = new Date(Date.now() + 10 * 60 * 1000);
  const util = ancho - 2 * PAD;

  if (fam === "small") {
    const col = w.addStack(); col.layoutVertically(); col.size = new Size(util, alto);
    columna(col, util, d);
    return w;
  }

  const mitad = Math.floor((util - 29) / 2);
  const fila = w.addStack();
  const izq = fila.addStack(); izq.layoutVertically(); izq.size = new Size(mitad, alto);
  columna(izq, mitad, d);
  fila.addSpacer(14);
  const raya = fila.addStack(); raya.size = new Size(1, alto); raya.backgroundColor = C.riel;
  fila.addSpacer(14);

  const der = fila.addStack(); der.layoutVertically(); der.size = new Size(mitad, alto);
  if (!d.error) {
    texto(der, "Última grabación", 12, C.tinta3);
    der.addSpacer(3);
    if (d.ultima) {
      const t = der.addText(d.ultima.titulo); t.font = Font.semiboldSystemFont(14); t.textColor = C.tinta; t.lineLimit = 2;
      der.addSpacer(2);
      texto(der, `${cuando(d.ultima.inicio)} · ${min(d.ultima.duracion)}`, 12, C.tinta2);
    } else texto(der, "Todavía no hay", 14, C.tinta2);
  }
  der.addSpacer();
  const pie = der.addStack(); pie.size = new Size(mitad, 0); pie.centerAlignContent();
  if (!d.error) texto(pie, d.hoy === 1 ? "1 orden hoy" : `${d.hoy} órdenes hoy`, 12, C.tinta2);
  pie.addSpacer();
  const btn = pie.addStack();
  btn.backgroundColor = C.tinta; btn.cornerRadius = 8; btn.setPadding(6, 11, 6, 11); btn.url = hablar;
  texto(btn, "Hablarle", 13, C.fondo, "fuerte");
  return w;
}

if (config.runsInWidget) {
  Script.setWidget(await armar(config.widgetFamily || "small"));
} else {
  const a = new Alert();
  a.title = "Vista previa";
  a.addAction("Chico");
  a.addAction("Mediano");
  a.addCancelAction("Cancelar");
  const i = await a.presentSheet();
  if (i === 0) await (await armar("small")).presentSmall();
  if (i === 1) await (await armar("medium")).presentMedium();
}
Script.complete();

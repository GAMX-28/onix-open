// Pruebas de la lógica de Mensajes (node --test src/mensajes/mensajes.test.mjs): la lista unificada, el hilo que
// mezcla lo cifrado con el Walkie, las burbujas, la cita, la seguridad y los textos.
import { test } from "node:test";
import assert from "node:assert/strict";
import { armarChats, filtrarChats, totalNoLeidos, globo, mezclarHilo, armarLineas, previaDe, conCita, leerCita, seguridadDe,
  ultimoCambio, directoSano, traeNumeroSeguridad, horaLista, textoNotificacion, gestoGrabar, siguienteVelocidad, tituloGrupo,
  CHIP_WALKIE, LINEA_CIFRADO, MAX_NOTA_S, leerTor, siguienteTor, TOR_PASTILLA, TOR_AVISO, TOR_EXPLICA } from "./logica.js";

const T = 1796000000;      // un momento fijo
const grupo = (id, extra = {}) => ({ id, nombre: "", activo: "activo", rol: "miembro", miembros: [{}, {}], pendientes: [], noLeidos: 0,
  ultimo: null, t: 0, colores: [], nombres: {}, verificados: {}, ...extra });

test("la lista junta amigos y grupos y la ordena por la última actividad", () => {
  const amigos = [
    { id: "wana", nombre: "Ana", color: "#111", pendientes: 2, ultimo: T - 50, cifrado: true },
    { id: "wluis", nombre: "Luis", color: "#222", pendientes: 0, ultimo: null, cifrado: false },
    { id: "wbeto", nombre: "Beto", color: "#333", pendientes: 0, ultimo: T - 5000, cifrado: true },
  ];
  const grupos = [
    grupo("Gd1", { ultimo: { tipo: "texto", texto: "ya voy", mio: false, de: "wana", t: T - 100 }, t: T - 100, noLeidos: 1, verificados: { wana: false } }),
    grupo("Gvex", { nombre: "Equipo VEX", ultimo: { tipo: "voz", dur: 12, mio: false, de: "wbeto", t: T - 10 }, t: T - 10, noLeidos: 3,
      nombres: { wbeto: { nombre: "Beto" } }, colores: ["#333"] }),
    grupo("Gd2", { ultimo: { tipo: "texto", texto: "va", mio: true, t: T - 4000 }, t: T - 4000, verificados: { wbeto: true } }),
  ];
  const tipos = { Gd1: { tipo: "directo", amigo: "wana" }, Gd2: { tipo: "directo", amigo: "wbeto" }, Gvex: { tipo: "grupo" } };
  const chats = armarChats({ amigos, grupos, tipos, ahora: T });
  assert.deepEqual(chats.map((c) => c.clave), ["g:Gvex", "a:wana", "a:wbeto", "a:wluis"]);
  const [vex, ana, beto, luis] = chats;
  assert.equal(vex.previa, "Beto: Nota de voz 0:12");
  assert.equal(vex.noLeidos, 3);
  // Ana: lo último fue una nota del Walkie (más nueva que su último mensaje cifrado) y la fila lo dice
  assert.equal(ana.previa, "Walkie · Nota de voz");
  assert.equal(previaDe({ walkie: true, dur: 12 }), "Walkie · Nota de voz 0:12");
  assert.equal(ana.noLeidos, 3);                         // 1 cifrado + 2 notas del Walkie
  assert.equal(ana.gid, "Gd1");
  assert.equal(ana.seguridad, "sin_verificar");
  // Beto: lo último fue cifrado y propio
  assert.equal(beto.previa, "Tú: va");
  assert.equal(beto.seguridad, "verificado");
  // Luis solo tiene Pin: sale en la lista, sin chat cifrado
  assert.equal(luis.cifrado, false);
  assert.equal(luis.gid, null);
  assert.equal(luis.previa, "");
  // un directo no sale además como grupo
  assert.equal(chats.filter((c) => c.tipo === "grupo").length, 1);
});

test("las notas del Walkie ya vistas no cuentan como no leídas; lo silenciado no suma al globo", () => {
  const amigos = [{ id: "wana", nombre: "Ana", pendientes: 2, ultimo: T - 50, cifrado: true }];
  const grupos = [grupo("Gvex", { nombre: "VEX", noLeidos: 4, t: T })];
  const base = { amigos, grupos, tipos: {} };
  assert.equal(armarChats(base)[1].noLeidos, 2);
  assert.equal(armarChats({ ...base, local: { vistoWalkie: { wana: T - 10 } } })[1].noLeidos, 0);
  assert.equal(totalNoLeidos(armarChats(base)), 6);
  assert.equal(totalNoLeidos(armarChats({ ...base, local: { silenciados: ["g:Gvex"] } })), 2);
  assert.equal(globo(0), ""); assert.equal(globo(7), "7"); assert.equal(globo(150), "99+");
});

test("filtros y buscador", () => {
  const chats = armarChats({ amigos: [{ id: "wana", nombre: "Ana Pérez", pendientes: 1, ultimo: T }, { id: "wb", nombre: "Beto", pendientes: 0 }],
    grupos: [grupo("G1", { nombre: "Equipo VEX" })], tipos: {} });
  assert.deepEqual(filtrarChats(chats, "todos").length, 3);
  assert.deepEqual(filtrarChats(chats, "no_leidos").map((c) => c.titulo), ["Ana Pérez"]);
  assert.deepEqual(filtrarChats(chats, "grupos").map((c) => c.titulo), ["Equipo VEX"]);
  assert.deepEqual(filtrarChats(chats, "todos", "perez").map((c) => c.titulo), ["Ana Pérez"]);     // sin acentos
  assert.deepEqual(filtrarChats(chats, "grupos", "ana"), []);
});

test("lo que espera en la cola es la vista previa mientras no sale", () => {
  const chats = armarChats({ amigos: [{ id: "wana", nombre: "Ana", cifrado: true }], cola: [{ id: "c1", amigo: "wana", tipo: "texto", texto: "hola", t: T }] });
  assert.equal(chats[0].previa, "Tú: hola");
  assert.equal(chats[0].t, T);
});

test("títulos y vistas previas de un grupo", () => {
  assert.equal(tituloGrupo({ nombre: "", activo: "pendiente" }), "Grupo nuevo");
  assert.equal(previaDe({ tipo: "texto", texto: "x".repeat(200), mio: false }).length, 80);
  assert.equal(previaDe({ tipo: "sistema", que: "ilegible" }), "Mensaje que no se pudo abrir en este dispositivo");
  assert.equal(previaDe({ tipo: "texto", texto: conCita("claro", "abcdefgh1234"), mio: true }), "Tú: claro");
  const c = armarChats({ grupos: [grupo("G", { rol: "admin", pendientes: [{ nombre: "Caro" }] })] })[0];
  assert.equal(c.previa, "Caro quiere entrar");
});

test("el hilo mezcla lo cifrado y el Walkie por orden de llegada y marca cada nota del Walkie", () => {
  const cifrados = [{ id: "m1", tipo: "texto", texto: "hola", mio: true, t: T }, { id: "m3", tipo: "texto", texto: "ok", mio: false, de: "wana", t: T + 20 }];
  const walkie = [{ id: "n2", mio: false, t: T + 10, dur: 4, oido: null, hay_audio: true, forma: [1, 2] }];
  const cola = [{ id: "c9", tipo: "texto", texto: "en cola", t: T + 30 }];
  const h = mezclarHilo({ cifrados, walkie, cola });
  assert.deepEqual(h.map((m) => m.id), ["m1", "wk:n2", "m3", "c9"]);
  assert.equal(h[1].walkie, true);
  assert.equal(h[0].walkie, undefined);                 // lo cifrado nunca lleva la marca
  assert.equal(h[3].estado, "cola");
  // borrado en este dispositivo: no sale
  assert.deepEqual(mezclarHilo({ cifrados, walkie, borrados: ["m1", "wk:n2"] }).map((m) => m.id), ["m3"]);
});

test("las líneas: días, bloques por autor y tiempo, y la explicación del Walkie una sola vez", () => {
  const diaDe = (t) => String(Math.floor(t / 86400));
  const base = Math.floor(T / 86400) * 86400 + 3600;
  const msjs = mezclarHilo({
    cifrados: [
      { id: "a", tipo: "texto", texto: "1", mio: false, de: "wana", t: base },
      { id: "b", tipo: "texto", texto: "2", mio: false, de: "wana", t: base + 30 },
      { id: "c", tipo: "texto", texto: "3", mio: false, de: "wana", t: base + 60 },
      { id: "d", tipo: "texto", texto: "4", mio: true, t: base + 70 },
      { id: "e", tipo: "texto", texto: "5", mio: true, t: base + 70 + 600 },      // más de 2 min: bloque aparte
      { id: "f", tipo: "texto", texto: "6", mio: true, t: base + 86400 },         // otro día
      { id: "s", tipo: "sistema", que: "entro", t: base + 86400 + 1 },
    ],
    walkie: [{ id: "w1", mio: false, t: base + 86400 + 5, dur: 3 }, { id: "w2", mio: false, t: base + 86400 + 9, dur: 3 }],
  });
  const l = armarLineas(msjs, { diaDe, directo: true });
  const forma = l.map((x) => (x.clase === "burbuja" ? `${x.id}:${x.lugar}` : x.clase));
  assert.deepEqual(forma, ["dia", "a:primera", "b:media", "c:ultima", "d:sola", "e:sola", "dia", "f:sola", "walkie_explica", "wk:w1:primera", "wk:w2:ultima"]);
  assert.equal(l.filter((x) => x.clase === "walkie_explica").length, 1);
  // en un grupo el mensaje de sistema sí se ve
  assert.ok(armarLineas(msjs, { diaDe }).some((x) => x.clase === "sistema"));
  // varios avisos seguidos del mismo día: un solo separador de día
  const avisos = [1, 2, 3].map((i) => ({ id: "s" + i, tipo: "sistema", que: "entro", t: base + i }));
  assert.deepEqual(armarLineas(avisos, { diaDe }).map((x) => x.clase), ["dia", "sistema", "sistema", "sistema"]);
  // sin notas del Walkie no hay explicación
  assert.ok(!armarLineas(msjs.filter((m) => !m.walkie), { diaDe }).some((x) => x.clase === "walkie_explica"));
});

test("la marca de mensajes nuevos va antes del primero sin leer y dice cuántos son", () => {
  const msjs = [{ id: "a", tipo: "texto", mio: false, de: "x", t: 10 }, { id: "b", tipo: "texto", mio: false, de: "x", t: 20 },
    { id: "c", tipo: "texto", mio: true, t: 25 }, { id: "d", tipo: "texto", mio: false, de: "x", t: 30 }];
  const l = armarLineas(msjs, { leidoT: 15, diaDe: () => "d" });
  const i = l.findIndex((x) => x.clase === "nuevos");
  assert.equal(l[i].n, 2);
  assert.equal(l[i + 1].id, "b");
  assert.equal(l[i - 1].lugar, "sola");                  // la de antes no se pega con la primera nueva
  assert.ok(!armarLineas(msjs, { leidoT: 100, diaDe: () => "d" }).some((x) => x.clase === "nuevos"));
  // lo que llega con el hilo ya abierto no pone raya ni cuenta
  assert.ok(!armarLineas(msjs, { leidoT: 15, abiertoT: 18, diaDe: () => "d" }).some((x) => x.clase === "nuevos"));
  assert.equal(armarLineas(msjs, { leidoT: 15, abiertoT: 22, diaDe: () => "d" }).find((x) => x.clase === "nuevos").n, 1);
});

test("la cita va dentro del texto y solo se lee si viene bien formada", () => {
  const t = conCita("de acuerdo", "abcDEF_-1234");
  assert.deepEqual(leerCita(t), { re: "abcDEF_-1234", texto: "de acuerdo" });
  assert.deepEqual(leerCita("hola"), { re: null, texto: "hola" });
  assert.equal(conCita("hola", "corto"), "hola");                       // un id que no es id: sin cita
  assert.deepEqual(leerCita("⁣<script>⁣x"), { re: null, texto: "⁣<script>⁣x" });
});

test("seguridad: sin verificar es neutral, verificado, y el cambio solo bloquea si antes estaba verificado", () => {
  assert.deepEqual(seguridadDe({ verificado: false }), { estado: "sin_verificar", bloquea: false });
  assert.deepEqual(seguridadDe({ verificado: true, cambioT: 50, vistoT: 0 }), { estado: "verificado", bloquea: false });
  assert.deepEqual(seguridadDe({ verificado: false, cambioT: 50, vistoT: 10 }), { estado: "cambio", bloquea: false });
  assert.deepEqual(seguridadDe({ verificado: false, cambioT: 50, vistoT: 10, eraVerificado: true }), { estado: "cambio", bloquea: true });
  assert.deepEqual(seguridadDe({ verificado: false, cambioT: 50, vistoT: 60, eraVerificado: true }), { estado: "sin_verificar", bloquea: false });
  const msjs = [{ tipo: "sistema", que: "llave", cuenta: "wana", t: 5 }, { tipo: "sistema", que: "llave", cuenta: "wotro", t: 9 }, { tipo: "texto", t: 20 }];
  assert.equal(ultimoCambio(msjs, "wana"), 5);
  assert.equal(ultimoCambio(msjs, "wnadie"), 0);
});

test("un chat de dos con una tercera cuenta no está sano", () => {
  assert.equal(directoSano(["wyo", "wana"], "wyo", "wana"), true);
  assert.equal(directoSano(["wyo", "wana", "wana"], "wyo", "wana"), true);     // dos dispositivos de la misma cuenta
  assert.equal(directoSano(["wyo", "wana", "wmalo"], "wyo", "wana"), false);
});

test("se nota cuando pegan un número de seguridad en el chat", () => {
  assert.equal(traeNumeroSeguridad("12345 67890 12345 67890 12345 67890 12345 67890 12345 67890 12345 67890"), true);
  assert.equal(traeNumeroSeguridad("mi número es 5512345678"), false);
  assert.equal(traeNumeroSeguridad("12345 67890"), false);
});

test("textos: sin absolutos, la notificación nunca lleva contenido y la hora de la lista", () => {
  for (const t of [CHIP_WALKIE, LINEA_CIFRADO]) assert.ok(!/inhackeable|militar|100\s?%|nadie nunca/i.test(t));
  assert.equal(CHIP_WALKIE, "Walkie · Sin cifrado de extremo a extremo");
  assert.deepEqual(textoNotificacion({ nombre: "Ana" }), { titulo: "Ana", cuerpo: "Mensaje nuevo" });
  assert.deepEqual(textoNotificacion({ nombre: "Ana", voz: true }), { titulo: "Ana", cuerpo: "Nota de voz nueva" });
  assert.deepEqual(textoNotificacion({ nombre: "Ana", mostrar: "nada" }), { titulo: "Ónix", cuerpo: "Mensaje nuevo" });
  const hoy = new Date(2026, 11, 1, 15, 5).getTime() / 1000;
  assert.equal(horaLista(new Date(2026, 11, 1, 9, 7).getTime() / 1000, hoy), "9:07 a.m.");
  assert.equal(horaLista(new Date(2026, 10, 30, 23, 0).getTime() / 1000, hoy), "Ayer");
  assert.equal(horaLista(new Date(2026, 10, 27, 12, 0).getTime() / 1000, hoy), "vie");
  assert.equal(horaLista(new Date(2026, 9, 3, 12, 0).getTime() / 1000, hoy), "3 oct");
  assert.equal(horaLista(0, hoy), "");
  assert.ok(MAX_NOTA_S <= 120);                          // lo que aceptan quienes reciben
});

test("la grabadora: deslizar a la izquierda cancela, hacia arriba pone el candado; la velocidad da la vuelta", () => {
  assert.equal(gestoGrabar(0, 0), "grabando");
  assert.equal(gestoGrabar(-40, -10), "grabando");
  assert.equal(gestoGrabar(-120, 0), "cancelar");
  assert.equal(gestoGrabar(-10, -80), "candado");
  assert.equal(gestoGrabar(-100, -80), "grabando");      // en diagonal, ni una ni otra
  assert.equal(siguienteVelocidad(1), 1.5); assert.equal(siguienteVelocidad(1.5), 2); assert.equal(siguienteVelocidad(2), 1);
});

// ------------------------------------------------------------ la cola de salida (tienda.js) con un cliente de mentiras
import { enviar, vaciarCola, asegurarDirecto, reintentarCola, quitarDeCola , olvidarEspera } from "./tienda.js";

function clienteFalso({ estado = "activo", amigoAdentro = true, intruso = false } = {}) {
  const c = {
    estado, amigoAdentro, intruso, mandados: [], aprobados: [], propios: [], fallaDirecto: null, fallaMandar: null, guardaAntesDeFallar: false,
    dispositivo: { id: "d", cuenta: "wyo" },
    vista: { grupos: [] },
    directo: async (amigo, pedir) => { assert.equal(typeof pedir, "function"); if (c.fallaDirecto) throw c.fallaDirecto; return { grupo: "G" + amigo, estado: c.estado }; },
    miembros: async () => ({ miembros: [{ cuenta: "wyo" }, ...(c.amigoAdentro ? [{ cuenta: "wana" }] : []), ...(c.intruso ? [{ cuenta: "wmalo" }] : [])] }),
    aprobar: async (gid, cuenta) => { if (c.sinLlaves) throw new Error("todavía no tiene llaves"); c.aprobados.push([gid, cuenta]); c.amigoAdentro = true; },
    mandarTexto: async (gid, texto) => {
      if (c.fallaMandar) { if (c.guardaAntesDeFallar) c.propios.push({ mio: true, tipo: "texto", texto, t: Date.now() / 1000 }); throw c.fallaMandar; }
      c.mandados.push([gid, "texto", texto]);
    },
    mandarVoz: async (gid, nota) => { if (c.fallaMandar) throw c.fallaMandar; c.mandados.push([gid, "voz", nota.dur]); },
    mensajes: async () => c.propios,
  };
  olvidarEspera("wana");                                    // cada prueba empieza sin esperas de la anterior
  return c;
}
const colaDe = async (cliente, chat, cosa) => {              // manda y espera a que la cola dé su vuelta
  const id = enviar(cliente, chat, cosa);
  await new Promise((r) => setTimeout(r, 30));
  await vaciarCola(cliente);
  return id;
};
const conStatus = (status) => Object.assign(new Error("no"), { status });

test("lo escrito sale cifrado por el chat de dos, con su cita; a un grupo va directo", async () => {
  const c = clienteFalso();
  await colaDe(c, { tipo: "amigo", id: "wana" }, { tipo: "texto", texto: "hola", re: "abcdefgh1234" });
  await colaDe(c, { tipo: "grupo", id: "Gvex" }, { tipo: "voz", wav: new Uint8Array(4), dur: 3, forma: [] });
  assert.deepEqual(c.mandados, [["Gwana", "texto", conCita("hola", "abcdefgh1234")], ["Gvex", "voz", 3]]);
  assert.deepEqual(c.aprobados, []);                      // el amigo ya estaba adentro: no se le vuelve a meter
});

test("si el amigo todavía no está adentro, se le mete con sus llaves y luego sale el mensaje", async () => {
  const c = clienteFalso({ amigoAdentro: false });
  await colaDe(c, { tipo: "amigo", id: "wana" }, { tipo: "texto", texto: "hola" });
  assert.deepEqual(c.aprobados, [["Gwana", "wana"]]);
  assert.deepEqual(c.mandados, [["Gwana", "texto", "hola"]]);
});

test("mientras el chat cifrado se prepara, el mensaje espera en la cola y sale solo cuando queda listo", async () => {
  const c = clienteFalso({ estado: "pendiente" });         // lo abrió el amigo y falta su Welcome
  const id = await colaDe(c, { tipo: "amigo", id: "wana" }, { tipo: "texto", texto: "espera" });
  assert.deepEqual(c.mandados, []);
  await vaciarCola(c);
  assert.deepEqual(c.mandados, [], "no se vuelve a pedir en cada vuelta (antes llenaba el tope del hub)");
  c.estado = "activo";
  c.vista = { grupos: [{ id: "Gwana", activo: "activo" }] };   // llegó su Welcome: ya está en este cel
  await vaciarCola(c);
  assert.deepEqual(c.mandados, [["Gwana", "texto", "espera"]]);
  quitarDeCola(id);
  // el amigo sin llaves todavía: tampoco sale, ni se manda a un grupo de uno
  const d = clienteFalso({ amigoAdentro: false }); d.sinLlaves = true;
  const id2 = await colaDe(d, { tipo: "amigo", id: "wana" }, { tipo: "texto", texto: "luego" });
  assert.deepEqual(d.mandados, []);
  quitarDeCola(id2);
});

test("un chat de dos con una tercera cuenta en el árbol no recibe nada", async () => {
  const c = clienteFalso({ intruso: true });
  assert.deepEqual(await asegurarDirecto(c, "wana"), { gid: "Gwana", listo: false, estado: "intruso" });
  const id = await colaDe(c, { tipo: "amigo", id: "wana" }, { tipo: "texto", texto: "secreto" });
  assert.deepEqual(c.mandados, []);
  quitarDeCola(id);
});

test("sin conexión la nota de voz se queda en la cola; un no del servidor la marca «no se envió» y se puede reintentar", async () => {
  const c = clienteFalso();
  c.fallaMandar = new Error("se cayó la red");
  const id = await colaDe(c, { tipo: "grupo", id: "Gvex" }, { tipo: "voz", wav: new Uint8Array(4), dur: 5, forma: [] });
  assert.deepEqual(c.mandados, []);
  c.fallaMandar = null;                                    // volvió la red: sale sola
  await vaciarCola(c);
  assert.deepEqual(c.mandados, [["Gvex", "voz", 5]]);
  quitarDeCola(id);
  // el hub dice que no (no son amigos): queda «no se envió» y no se reintenta sola
  const d = clienteFalso(); d.fallaDirecto = conStatus(403);
  const id2 = await colaDe(d, { tipo: "amigo", id: "wana" }, { tipo: "texto", texto: "x" });
  d.fallaDirecto = null;
  await vaciarCola(d);
  assert.deepEqual(d.mandados, []);
  reintentarCola(d, id2);                                  // «Toca para reintentar»
  await new Promise((r) => setTimeout(r, 30)); await vaciarCola(d);
  assert.deepEqual(d.mandados, [["Gwana", "texto", "x"]]);
  quitarDeCola(id2);
});

test("si el cliente ya guardó el mensaje como propio, la cola lo suelta (no sale dos veces)", async () => {
  const c = clienteFalso();
  c.fallaMandar = new Error("se cayó la red"); c.guardaAntesDeFallar = true;
  await colaDe(c, { tipo: "amigo", id: "wana" }, { tipo: "texto", texto: "una vez" });
  c.fallaMandar = null;
  await vaciarCola(c);
  assert.deepEqual(c.mandados, []);                        // lo reintenta el cliente con su mismo id, no la cola
});

// ------------------------------------------------------------ 2 dic 2026: vistos, borrados, fotos y el chat de dos sin marca
test("vistos: en un chat de dos basta la otra cuenta; en un grupo, todas", async () => {
  const { vistoPor, visto, hastaLeido, previaDe } = await import("./logica.js");
  const m = { mio: true, estado: "mandado", t: 100 };
  const dos = { lecturas: { wana: 100.004 }, cuentas: ["wana"] };
  assert.deepEqual(vistoPor(m, dos), ["wana"]);
  assert.equal(visto(m, dos), true);
  const grupo = { lecturas: { wana: 120, wbeto: 90 }, cuentas: ["wana", "wbeto"] };
  assert.deepEqual(vistoPor(m, grupo), ["wana"]);
  assert.equal(visto(m, grupo), false, "falta Beto");
  assert.equal(visto({ ...m, estado: "cola" }, dos), false, "lo que no ha salido no está visto");
  assert.equal(visto({ ...m, mio: false }, dos), false);
  assert.equal(hastaLeido([{ mio: false, tipo: "texto", t: 5 }, { mio: true, tipo: "texto", t: 9 }, { mio: false, tipo: "sistema", t: 12 }, { mio: false, walkie: true, t: 13 }]), 5);
  assert.equal(previaDe({ tipo: "foto", mio: true }), "Tú: Foto");
  assert.equal(previaDe({ tipo: "borrado", mio: false }), "Se eliminó este mensaje");
  assert.equal(previaDe({ tipo: "borrado", mio: true }), "Eliminaste este mensaje");
});

test("un chat de dos sin la marca del hub se pega igual a su amigo, y «Borrar chat» deja fuera el Walkie de antes", async () => {
  const { armarChats, mezclarHilo } = await import("./logica.js");
  const amigos = [{ id: "wval00000001", nombre: "Rodri", color: "#B8A1FF", cifrado: true, ultimo: 50 }];
  const grupos = [{ id: "G1", tipo: "directo", activo: "activo", miembros: [{ cuenta: "wval00000001" }], nombres: {}, verificados: { wval00000001: true }, ultimo: null, noLeidos: 0 }];
  const [c] = armarChats({ amigos, grupos, tipos: {} });
  assert.equal(c.gid, "G1");
  assert.equal(c.seguridad, "verificado");
  assert.equal(armarChats({ amigos, grupos, tipos: {} }).length, 1, "no sale además como grupo suelto");
  const [b] = armarChats({ amigos, grupos: [], tipos: {}, local: { chatBorrado: { "a:wval00000001": 60 } } });
  assert.equal(b.t, 0, "lo del Walkie de antes de borrar ya no cuenta");
  const h = mezclarHilo({ walkie: [{ id: "n1", t: 40 }, { id: "n2", t: 70 }], desde: 60 });
  assert.deepEqual(h.map((m) => m.wid), ["n2"]);
});

test("«Por Tor» solo con tor: true de la nube; lo demás (o un error) no enseña nada", () => {
  assert.equal(leerTor({ tor: true }), true);
  for (const r of [{ tor: false }, {}, null, undefined, "<html>entra</html>", { tor: "true" }, { tor: 1 }, [true]]) assert.equal(leerTor(r), false);
});

test("el aviso «Vas por Tor» sale solo la primera vez de la sesión", () => {
  let e = siguienteTor({ avisado: false }, { tor: false });
  assert.deepEqual(e, { tor: false, avisado: false, avisar: false });
  e = siguienteTor(e, null);                                  // la consulta falló: nada
  assert.deepEqual(e, { tor: false, avisado: false, avisar: false });
  e = siguienteTor(e, { tor: true });
  assert.deepEqual(e, { tor: true, avisado: true, avisar: true });
  e = siguienteTor(e, { tor: true });                         // a los 60 s: la pastilla sigue, el aviso ya no
  assert.deepEqual(e, { tor: true, avisado: true, avisar: false });
  e = siguienteTor(e, { tor: false });                        // dejó de ir por Tor: se quita la pastilla
  assert.deepEqual(e, { tor: false, avisado: true, avisar: false });
  e = siguienteTor(e, { tor: true });                         // volvió: pastilla, sin repetir el aviso
  assert.deepEqual(e, { tor: true, avisado: true, avisar: false });
  assert.deepEqual(siguienteTor(undefined, { tor: true }), { tor: true, avisado: true, avisar: true });
});

test("los textos de Tor son cortos, sin primera persona y sin prometer de más", () => {
  assert.equal(TOR_PASTILLA, "Por Tor");
  assert.equal(TOR_AVISO, "Vas por Tor");
  assert.equal(TOR_EXPLICA, "Tu conexión con tu nube va por la red Tor: tu compañía de internet no ve con quién hablas y tu nube no ve tu IP. Los mensajes van cifrados de punta a punta con o sin Tor.");
  for (const t of [TOR_PASTILLA, TOR_AVISO, TOR_EXPLICA]) {
    assert.doesNotMatch(t.toLowerCase(), /inhackeable|anonimato total|detect[eé]|\byo\b/);
  }
});

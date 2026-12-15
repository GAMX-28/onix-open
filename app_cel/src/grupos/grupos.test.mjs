// Pruebas de los Grupos del Walkie con node (node --test src/grupos/): cels de verdad (ts-mls y WebCrypto de node)
// contra un hub falso en memoria que sigue docs/GRUPOS.md con los cambios de la auditoría del 1 dic 2026: el hub da el
// id del grupo, lee los encabezados en claro de cada mensaje MLS (grupo, época, tipo), solo deja mandar Commits a un
// admin, lleva un seq por grupo, guarda los Welcome hasta su ack y nunca abre lo que guarda.
//
// Caso que cuidan: A crea y aprueba, B y C entran con su Welcome, platican en todas direcciones, los 409 de época se
// resuelven solos, a B lo sacan y ya no puede leer lo nuevo, las notas de voz llegan igualitas (y rellenas a 256 KB),
// el número de seguridad es el mismo de los dos lados, lo guardado va cifrado y otro cliente sobre el mismo almacén
// sigue platicando.
import { test } from "node:test";
import assert from "node:assert/strict";
import { decode, mlsMessageDecoder, processMessage, createCommit, generateKeyPackage, getCiphersuiteImpl, encode,
  mlsMessageEncoder, defaultCredentialTypes, wireformats, contentTypes } from "ts-mls";
import { crearCliente, contexto, estadoDe, numeroSeguridad, leerContenido, leerSobre, horasDe, conRelleno, SUITE, borradoDe } from "./mls.js";
import { abrirAlmacen, almacenCifrado, memoriaCruda, nuevaLlave } from "./almacen.js";
import { wavDe, formaDe, cifrarNota, descifrarNota, rellenarNota, quitarRelleno, BLOQUE_VOZ } from "./voz.js";
import { b64, deB64, b64url, deB64url, utf8, iguales, aleatorio } from "./bytes.js";

// ------------------------------------------------------------ el hub falso (store-and-forward, como el de verdad)
const LETRAS = "23456789ABCDEFGHJKMNPQRSTUVWXYZ";
const copia = (x) => (x === undefined ? x : JSON.parse(JSON.stringify(x)));
const falla = (status, msj, datos = {}) => { const e = new Error(msj); e.status = status; e.datos = { error: msj, ...datos }; return e; };
const RE_DISP = /^[A-Za-z0-9_-]{16,64}$/;

// lo que el hub de verdad lee en claro de un MLSMessage: grupo, época y tipo de contenido
function encabezado(datos) {
  let m;
  try { m = decode(mlsMessageDecoder, deB64(datos)); } catch (e) { m = null; }
  if (m && m.wireformat === wireformats.mls_private_message) return { grupo: m.privateMessage.groupId, epoca: Number(m.privateMessage.epoch), tipo: m.privateMessage.contentType };
  if (m && m.wireformat === wireformats.mls_public_message) return { grupo: m.publicMessage.content.groupId, epoca: Number(m.publicMessage.content.epoch), tipo: m.publicMessage.content.contentType };
  throw falla(400, "no es un mensaje de grupo");
}

class HubFalso {
  constructor() {
    this.cuentas = new Map(); this.disps = new Map(); this.paquetes = new Map(); this.grupos = new Map();
    this.welcomes = new Map(); this.invitaciones = new Map(); this.blobs = new Map();
    this.antes = new Map(); this.conflictos = 0; this.limite = 500;
    this.sinRevisar = false;                // un hub malo: deja pasar un Commit de quien no es admin
    this.perder = null;                     // { ruta, cuando: "antes" | "despues" }: la red se cae en esa ruta, una vez
    this.welcomeId = 0;
  }
  alta(cuenta, nombre, color) { this.cuentas.set(cuenta, { nombre, color }); this.disps.set(cuenta, new Set()); }
  _mio(yo, d) { if (!this.disps.get(yo).has(d)) throw falla(404, "ese dispositivo no está registrado"); }
  _g(id) { const g = this.grupos.get(id); if (!g) throw falla(404, "no existe"); return g; }
  _admin(yo, id) { const g = this._g(id); if (g.activos.get(yo) !== "admin") throw falla(403, "solo un admin"); return g; }
  _activo(yo, id) { const g = this._g(id); if (!g.activos.has(yo)) throw falla(403, "no eres miembro"); return g; }
  _revisar(gid, g, datos, { soloCommit = false, yo = "" } = {}) {
    const e = encabezado(datos);
    if (!iguales(e.grupo, deB64url(gid))) throw falla(400, "ese paquete es de otro grupo");
    if (e.tipo === contentTypes.proposal) throw falla(400, "las propuestas sueltas no se usan");
    if (soloCommit && e.tipo !== contentTypes.commit) throw falla(400, "eso no es un Commit");
    if (e.tipo === contentTypes.commit && g.activos.get(yo) !== "admin" && !this.sinRevisar) throw falla(403, "solo un admin manda Commits");
    if (e.epoca !== g.epoca) throw falla(409, "época vieja", { motivo: "epoca", epoca: g.epoca });
    return e;
  }
  _push(gid, g, tipo, epoca, datos, de) {
    const m = { grupo: gid, seq: ++g.seq, tipo, epoca, datos, de, t: Date.now() / 1000 };
    g.log.push(m);
    return m;
  }
  vista(yo) {
    const h = this;
    const ruta = (nombre, fn) => async (...args) => {
      const gancho = h.antes.get(nombre);
      if (gancho) { h.antes.delete(nombre); await gancho(); }
      const perder = h.perder && h.perder.ruta === nombre ? h.perder : null;
      if (perder) h.perder = null;
      if (perder && perder.cuando === "antes") throw new Error("se cayó la red");      // nunca llegó
      let r;
      try { r = copia(await fn(...copia(args))); } catch (e) { if (e.status === 409) h.conflictos++; throw e; }
      if (perder) throw new Error("se cayó la red");                                     // llegó, la respuesta no
      return r;
    };
    const publico = (c, extra = {}) => ({ cuenta: c, ...h.cuentas.get(c), ...extra });
    return {
      yo: ruta("yo", () => ({ id: yo, ...h.cuentas.get(yo) })),
      llaves: ruta("llaves", ({ dispositivo, paquetes }) => {
        if (!RE_DISP.test(dispositivo || "")) throw falla(400, "dispositivo inválido");
        for (const [c, o] of h.disps) if (c !== yo && o.has(dispositivo)) throw falla(403, "es de otra cuenta");
        const s = h.disps.get(yo);
        if (!s.has(dispositivo) && s.size >= 5) throw falla(400, "tope de dispositivos");
        s.add(dispositivo);
        const l = h.paquetes.get(dispositivo) || []; let n = 0;
        for (const p of paquetes) if (l.length < 20) { l.push(p); n++; }
        h.paquetes.set(dispositivo, l);
        return { guardados: n, total: l.length };
      }),
      olvidar: ruta("olvidar", ({ dispositivo }) => {
        h._mio(yo, dispositivo);
        h.disps.get(yo).delete(dispositivo); h.paquetes.delete(dispositivo); h.welcomes.delete(dispositivo);
        return { ok: true };
      }),
      crear: ruta("crear", ({ dispositivo }) => {
        h._mio(yo, dispositivo);
        const grupo = b64url(aleatorio(16));
        h.grupos.set(grupo, { activos: new Map([[yo, "admin"]]), pendientes: new Map(), salidos: new Set(), porQuitar: new Set(),
          desde: new Map([[yo, 0]]), epoca: 0, ttl: 604800, seq: 0, log: [] });
        return { grupo, rol: "admin", epoca: 0, ttl: 604800 };
      }),
      lista: ruta("lista", () => {
        const grupos = [];
        for (const [id, g] of h.grupos) {
          const rol = g.activos.get(yo);
          if (rol) {
            grupos.push({ grupo: id, rol, estado: "activo", ttl: g.ttl, epoca: g.epoca, ultimo_seq: g.seq, desde: g.desde.get(yo),
              miembros: [...g.activos].map(([c, r]) => publico(c, { rol: r })),
              ...(rol === "admin" ? {
                pendientes: [...g.pendientes].map(([c, p]) => publico(c, { con_llaves: [...h.disps.get(c)].filter((d) => (h.paquetes.get(d) || []).length).length, por_quitar: p.por_quitar })),
                por_quitar: [...g.porQuitar].filter((c) => !g.pendientes.has(c)).map((c) => publico(c)),
              } : {}) });
          } else if (g.pendientes.has(yo)) grupos.push({ grupo: id, estado: "pendiente" });
          else if (g.salidos.has(yo)) grupos.push({ grupo: id, estado: "salio" });
        }
        return { grupos };
      }),
      invitar: ruta("invitar", ({ grupo }) => {
        h._admin(yo, grupo);
        let c = ""; for (let i = 0; i < 8; i++) c += LETRAS[Math.floor(Math.random() * LETRAS.length)];
        h.invitaciones.set(c, { grupo, expira: Date.now() / 1000 + 86400 });
        return { codigo: `${c.slice(0, 4)}-${c.slice(4)}`, expira: Date.now() / 1000 + 86400 };
      }),
      unirse: ruta("unirse", ({ codigo, dispositivo }) => {
        const c = String(codigo).replace(/-/g, ""), inv = h.invitaciones.get(c);
        if (!inv || inv.expira < Date.now() / 1000) throw falla(404, "Ese código ya no sirve");
        h.invitaciones.delete(c);
        h._mio(yo, dispositivo);
        const g = h._g(inv.grupo);
        if (g.activos.has(yo)) throw falla(400, "ya eres miembro");
        g.pendientes.set(yo, { por_quitar: g.porQuitar.has(yo) });
        g.salidos.delete(yo);
        return { grupo: inv.grupo, estado: "pendiente" };
      }),
      paquetes: ruta("paquetes", ({ grupo, cuenta }) => {
        const g = h._admin(yo, grupo), p = g.pendientes.get(cuenta);
        if (!p) throw falla(404, "no está pendiente");
        if (p.por_quitar) throw falla(409, "primero hay que quitarlo", { motivo: "por_quitar" });
        const paquetes = [];
        for (const d of h.disps.get(cuenta)) { const l = h.paquetes.get(d) || []; if (l.length) paquetes.push({ dispositivo: d, paquete: l.shift() }); }
        return { paquetes };
      }),
      aprobar: ruta("aprobar", ({ grupo, cuenta, commit, welcome }) => {
        const g = h._admin(yo, grupo), p = g.pendientes.get(cuenta);
        if (!p) throw falla(404, "no está pendiente");
        if (p.por_quitar) throw falla(409, "primero hay que quitarlo", { motivo: "por_quitar" });
        const e = h._revisar(grupo, g, commit, { soloCommit: true, yo });
        for (const w of welcome) if (!h.disps.get(cuenta).has(w.dispositivo)) throw falla(400, "welcome para otro");
        const m = h._push(grupo, g, "handshake", e.epoca, commit, yo);
        g.epoca++; g.activos.set(cuenta, "miembro"); g.pendientes.delete(cuenta); g.desde.set(cuenta, m.seq);
        for (const w of welcome) {
          const l = h.welcomes.get(w.dispositivo) || [];
          l.push({ id: "w" + ++h.welcomeId, grupo, datos: w.datos, seq: m.seq, epoca: g.epoca });
          h.welcomes.set(w.dispositivo, l);
        }
        return { seq: m.seq, epoca: g.epoca };
      }),
      rechazar: ruta("rechazar", ({ grupo, cuenta }) => { h._admin(yo, grupo).pendientes.delete(cuenta); return { ok: true }; }),
      quitar: ruta("quitar", ({ grupo, cuenta, commit }) => {
        const g = h._admin(yo, grupo);
        if (!g.activos.has(cuenta) && !g.porQuitar.has(cuenta)) throw falla(404, "no es miembro");
        const e = h._revisar(grupo, g, commit, { soloCommit: true, yo });
        const m = h._push(grupo, g, "handshake", e.epoca, commit, yo);
        g.epoca++; g.activos.delete(cuenta); g.porQuitar.delete(cuenta);
        if (g.pendientes.has(cuenta)) g.pendientes.set(cuenta, { por_quitar: false }); else g.salidos.add(cuenta);
        for (const d of h.disps.get(cuenta)) h.welcomes.set(d, (h.welcomes.get(d) || []).filter((w) => w.grupo !== grupo));
        return { seq: m.seq, epoca: g.epoca };
      }),
      salir: ruta("salir", ({ grupo }) => {
        const g = h._activo(yo, grupo);
        g.activos.delete(yo); g.salidos.add(yo); g.porQuitar.add(yo);
        if (![...g.activos.values()].includes("admin") && g.activos.size) g.activos.set([...g.activos.keys()][0], "admin");
        return { ok: true };
      }),
      mandar: ruta("mandar", ({ grupo, dispositivo, datos, aviso }) => {
        h.callados = h.callados || [];
        if (aviso === false) h.callados.push(grupo);
        const g = h._activo(yo, grupo);
        h._mio(yo, dispositivo);
        const e = h._revisar(grupo, g, datos, { yo });
        const commit = e.tipo === contentTypes.commit;
        const m = h._push(grupo, g, commit ? "handshake" : "app", e.epoca, datos, yo);
        if (commit) g.epoca++;
        return { seq: m.seq, epoca: g.epoca };
      }),
      ttl: ruta("ttl", ({ grupo, segundos }) => { h._admin(yo, grupo).ttl = segundos; return { ttl: segundos }; }),
      bandeja: ruta("bandeja", ({ dispositivo, desde = "", ack = "" }) => {
        h._mio(yo, dispositivo);
        const acks = new Set(String(ack).split(",").filter(Boolean));
        h.welcomes.set(dispositivo, (h.welcomes.get(dispositivo) || []).filter((w) => !acks.has(w.id)));
        const cursores = new Map(String(desde).split(",").filter(Boolean).map((x) => { const [gid, s] = x.split(":"); return [gid, Number(s)]; }));
        const mensajes = [];
        let mas = false;
        for (const [id, g] of h.grupos) {
          if (!g.activos.has(yo)) continue;
          const de = cursores.has(id) ? cursores.get(id) : g.desde.get(yo);
          for (const m of g.log) {
            if (m.seq <= de) continue;
            if (mensajes.length >= h.limite) { mas = true; break; }
            mensajes.push(m);
          }
        }
        return { ahora: Date.now() / 1000, mensajes, welcomes: h.welcomes.get(dispositivo) || [], mas };
      }),
      subirBlob: ruta("blob", (grupo, bytes) => {
        h._activo(yo, grupo);
        const id = "b" + Math.random().toString(36).slice(2, 12);
        h.blobs.set(id, { grupo, bytes: Uint8Array.from(Object.values(bytes)) });
        return { blob: id };
      }),
      bajarBlob: async (id) => {
        const b = h.blobs.get(id); if (!b) throw falla(404, "no existe");
        h._activo(yo, b.grupo);
        return new Uint8Array(b.bytes);
      },
    };
  }
}

// ------------------------------------------------------------ ayudantes
async function nuevoCel(hub, cuenta, { crudo = memoriaCruda(), llave } = {}) {
  llave = llave || await nuevaLlave();
  const almacen = await abrirAlmacen({ crudo, llave });
  const cliente = crearCliente({ api: hub.vista(cuenta), almacen, candado: null, log: () => {} });
  return { cliente, almacen, crudo, llave };
}
const textos = async (cel, gid) => (await cel.cliente.mensajes(gid)).filter((m) => m.tipo === "texto").map((m) => m.texto);
const sistemas = async (cel, gid) => (await cel.cliente.mensajes(gid)).filter((m) => m.tipo === "sistema").map((m) => `${m.que}:${m.cuenta || ""}`);
const contiene = (bytes, aguja) => Buffer.from(bytes).includes(Buffer.from(aguja));
function todoCrudo(crudo) {
  const partes = [];
  for (const [, v] of crudo.m) partes.push(Buffer.from(JSON.stringify(v, (k, x) => (x instanceof Uint8Array ? Buffer.from(x).toString("latin1") : x))));
  return Buffer.concat(partes);
}

// ------------------------------------------------------------ la historia completa, en orden
test("grupos de punta a punta: entrar, platicar, 409, quitar, voz, verificar y guardar", async (t) => {
  const hub = new HubFalso();
  hub.alta("wana000000a1", "Ana", "#9ED8C2"); hub.alta("wbeto00000b2", "Beto", "#A9C7F5"); hub.alta("wcaro00000c3", "Caro", "#F5D35C");
  hub.alta("wdani00000d4", "Dani", "#BEAF91");
  const A = await nuevoCel(hub, "wana000000a1"), B = await nuevoCel(hub, "wbeto00000b2"), C = await nuevoCel(hub, "wcaro00000c3");
  let gid;

  await t.test("cada cel se registra con sus KeyPackages al iniciar", async () => {
    for (const x of [A, B, C]) await x.cliente.iniciar();
    for (const x of [A, B, C]) assert.equal(hub.paquetes.get(x.cliente.dispositivo.id).length, 10);
  });

  await t.test("el hub da el id del grupo y ese es el group_id de MLS; B pide entrar y queda pendiente", async () => {
    gid = await A.cliente.crearGrupo("Los del taller");
    assert.ok(hub.grupos.has(gid));
    assert.deepEqual(estadoDe((await A.cliente.grupo(gid)).estado).groupContext.groupId, deB64url(gid));
    const { codigo } = await A.cliente.invitar(gid);
    assert.equal(await B.cliente.unirse(`ONIX-GRUPO:${codigo}`), gid);
    assert.equal((await B.cliente.grupo(gid)).activo, "pendiente");
    await A.cliente.sincronizar();
    const p = A.cliente.vista.grupos.find((g) => g.id === gid).pendientes;
    assert.deepEqual(p.map((x) => [x.cuenta, x.con_llaves]), [["wbeto00000b2", 1]]);     // un número, como el hub de verdad (B5)
  });

  await t.test("A aprueba, B entra con su Welcome (solo su secreto) y lo confirma con su ack", async () => {
    await A.cliente.aprobar(gid, "wbeto00000b2");
    const w = hub.welcomes.get(B.cliente.dispositivo.id);
    assert.equal(w.length, 1);
    assert.equal(decode(mlsMessageDecoder, deB64(w[0].datos)).welcome.secrets.length, 1);
    await B.cliente.sincronizar();
    assert.equal(hub.welcomes.get(B.cliente.dispositivo.id).length, 1);   // se entregó, pero todavía sin ack
    const g = await B.cliente.grupo(gid);
    assert.equal(g.activo, "activo");
    assert.equal(g.nombre, "Los del taller");                       // el nombre le llegó cifrado, ya en su época
    assert.ok((await sistemas(B, gid)).includes("entraste:"));
    assert.ok((await sistemas(A, gid)).includes("entro:wbeto00000b2"));
    await B.cliente.sincronizar();
    assert.equal(hub.welcomes.get(B.cliente.dispositivo.id).length, 0);   // la siguiente bandeja lo confirmó
    assert.equal((await B.cliente.grupo(gid)).activo, "activo");
  });

  await t.test("texto en las dos direcciones; el hub no ve el texto ni cuánto mide", async () => {
    await A.cliente.mandarTexto(gid, "Hola Beto");
    await B.cliente.sincronizar();
    assert.deepEqual(await textos(B, gid), ["Hola Beto"]);
    assert.equal((await B.cliente.mensajes(gid)).find((m) => m.texto === "Hola Beto").de, "wana000000a1");
    await B.cliente.mandarTexto(gid, "Hola Ana, ¿qué tal? " + "Mañana llevo todo lo del taller. ".repeat(8));
    await A.cliente.sincronizar();
    assert.equal((await textos(A, gid)).length, 2);
    const apps = hub.grupos.get(gid).log.filter((m) => m.tipo === "app");
    assert.equal(new Set(apps.map((m) => deB64(m.datos).length)).size, 1);   // uno corto y uno largo, mismo tamaño
    for (const m of hub.grupos.get(gid).log) {
      assert.ok(!contiene(deB64(m.datos), "Hola"));
      assert.ok(!contiene(deB64(m.datos), "Los del taller"));
    }
  });

  await t.test("el hub no deja mandar un Commit a quien no es admin", async () => {
    await assert.rejects(B.cliente.renovar(gid), /Solo un admin/);
    const g = await B.cliente.grupo(gid);
    const cr = await createCommit({ context: await contexto(), state: estadoDe(g.estado), extraProposals: [] });
    await assert.rejects(hub.vista("wbeto00000b2").mandar({ grupo: gid, dispositivo: B.cliente.dispositivo.id, tipo: "handshake", epoca: 1, datos: b64(encode(mlsMessageEncoder, cr.commit)) }),
      (e) => e.status === 403);
  });

  await t.test("C entra aunque la época cambió a medio aprobar (409 resuelto)", async () => {
    // un segundo admin: lo nombra A con un mensaje cifrado (M2) y además el hub lo tiene que dejar mandar Commits
    assert.equal(await A.cliente.nombrarAdmin(gid, "wbeto00000b2"), true);
    hub.grupos.get(gid).activos.set("wbeto00000b2", "admin");
    await B.cliente.sincronizar();
    assert.equal(B.cliente.vista.grupos.find((x) => x.id === gid).rol, "admin");
    assert.ok((await sistemas(B, gid)).includes("admin:wbeto00000b2"));
    assert.ok((await sistemas(A, gid)).includes("admin:wbeto00000b2"));
    for (const x of [A, B]) assert.ok(!(await x.cliente.mensajes(gid)).some((m) => m.tipo === "admins"), "nombrar a un admin es un aviso, no una burbuja");
    const { codigo } = await A.cliente.invitar(gid);
    await C.cliente.unirse(codigo);
    await A.cliente.sincronizar();
    hub.antes.set("aprobar", () => B.cliente.renovar(gid));         // B renueva justo antes: la época sube
    const antes = hub.conflictos;
    await A.cliente.aprobar(gid, "wcaro00000c3");
    assert.equal(hub.conflictos, antes + 1);
    hub.grupos.get(gid).activos.set("wbeto00000b2", "miembro");
    await B.cliente.sincronizar(); await C.cliente.sincronizar();
    assert.equal((await C.cliente.grupo(gid)).activo, "activo");
    await A.cliente.mandarTexto(gid, "Bienvenida, Caro");
    await B.cliente.sincronizar(); await C.cliente.sincronizar();
    assert.ok((await textos(B, gid)).includes("Bienvenida, Caro"));
    assert.deepEqual(await textos(C, gid), ["Bienvenida, Caro"]);   // lo de antes de entrar no se puede leer
  });

  await t.test("un mensaje armado en la época vieja da 409 y se vuelve a cifrar solo", async () => {
    hub.antes.set("mandar", () => A.cliente.renovar(gid));          // justo antes de que salga el de C, A cambia la época
    const antes = hub.conflictos;
    await C.cliente.mandarTexto(gid, "Gracias");
    assert.equal(hub.conflictos, antes + 1);
    await A.cliente.sincronizar(); await B.cliente.sincronizar();
    assert.ok((await textos(A, gid)).includes("Gracias"));
    assert.ok((await textos(B, gid)).includes("Gracias"));
  });

  await t.test("A quita a B: B ya no puede descifrar lo nuevo", async () => {
    const copiaB = memoriaCruda();                                   // lo que B tenía justo antes (por si lo guardó)
    for (const [k, v] of B.crudo.m) copiaB.m.set(k, structuredClone(v));
    await A.cliente.quitar(gid, "wbeto00000b2");
    assert.ok((await sistemas(A, gid)).includes("salio:wbeto00000b2"));
    await A.cliente.mandarTexto(gid, "Esto ya no lo ve Beto");
    await C.cliente.sincronizar();
    assert.ok((await textos(C, gid)).includes("Esto ya no lo ve Beto"));
    assert.ok((await sistemas(C, gid)).includes("salio:wbeto00000b2"));
    await B.cliente.sincronizar();
    assert.equal((await B.cliente.grupo(gid)).activo, "fuera");      // la lista le dice «salio»
    assert.ok(!(await textos(B, gid)).includes("Esto ya no lo ve Beto"));
    // y aunque un hub malo le pasara todo: con el estado que tenía, ni siguiendo el Remove lo abre
    const viejo = await almacenCifrado(copiaB, B.llave).leer("grupo:" + gid);
    const ctx = await contexto();
    const log = hub.grupos.get(gid).log;
    const remove = log.filter((m) => m.tipo === "handshake").at(-1), nuevo = log.at(-1);
    const msg = (m) => decode(mlsMessageDecoder, deB64(m.datos));
    const r = await processMessage({ context: ctx, state: estadoDe(viejo.estado), message: msg(remove) });
    assert.equal(r.newState.groupActiveState.kind, "removedFromGroup");
    await assert.rejects(processMessage({ context: ctx, state: r.newState, message: msg(nuevo) }));
    await assert.rejects(processMessage({ context: ctx, state: estadoDe(viejo.estado), message: msg(nuevo) }));
  });

  await t.test("nota de voz: rellena a 256 KB, cifrada, subida, bajada y descifrada igual byte por byte", async () => {
    const muestras = Float32Array.from({ length: 16000 }, (_, i) => 0.6 * Math.sin((2 * Math.PI * 220 * i) / 16000) * Math.min(1, i / 4000));
    const wav = wavDe(muestras), forma = formaDe(muestras);
    await A.cliente.mandarVoz(gid, { wav, dur: 1, forma });
    const subido = [...hub.blobs.values()].at(-1).bytes;
    assert.ok(!contiene(subido, "RIFF") && !contiene(subido, "WAVE"));
    assert.equal((subido.length - 16) % BLOQUE_VOZ, 0);              // múltiplo de 256 KB más la etiqueta de AES-GCM
    await C.cliente.sincronizar();
    const nota = (await C.cliente.mensajes(gid)).find((m) => m.tipo === "voz");
    assert.equal(nota.dur, 1);
    assert.deepEqual(nota.forma, forma);
    assert.deepEqual(await C.cliente.audioDe(nota), wav);
    assert.deepEqual(await A.cliente.audioDe((await A.cliente.mensajes(gid)).find((m) => m.tipo === "voz")), wav);
  });

  await t.test("todos salen sin verificar; el número es el mismo de los dos lados y el QR lo verifica", async () => {
    assert.equal(A.cliente.vista.grupos.find((g) => g.id === gid).verificados.wcaro00000c3, false);
    const { miembros } = await A.cliente.miembros(gid);
    const caro = miembros.find((m) => m.cuenta === "wcaro00000c3");
    const suyo = await C.cliente.miNumero();
    assert.equal(suyo.numero.length, 12);
    assert.ok(suyo.numero.every((x) => /^\d{5}$/.test(x)));
    assert.deepEqual(caro.dispositivos[0].numero, suyo.numero);
    const { miembros: deC } = await C.cliente.miembros(gid);
    assert.deepEqual(deC.find((m) => m.cuenta === "wana000000a1").dispositivos[0].numero, (await A.cliente.miNumero()).numero);
    assert.equal(caro.dispositivos[0].verificado, false);
    assert.equal((await A.cliente.verificarCodigo(suyo.codigo)).ok, true);
    assert.equal((await A.cliente.miembros(gid)).miembros.find((m) => m.cuenta === "wcaro00000c3").dispositivos[0].verificado, true);
    assert.equal(A.cliente.vista.grupos.find((g) => g.id === gid).verificados.wcaro00000c3, true);
    const falso = suyo.codigo.slice(0, -4) + (suyo.codigo.endsWith("AAAA") ? "BBBB" : "AAAA");
    assert.equal((await A.cliente.verificarCodigo(falso)).ok, false);
    assert.equal((await A.cliente.verificarCodigo("hola")).ok, false);
  });

  await t.test("lo guardado va cifrado y otro cliente sobre el mismo almacén sigue platicando", async () => {
    const crudo = todoCrudo(A.crudo);
    for (const aguja of ["Los del taller", "Hola Beto", "Bienvenida", "wana000000a1:"]) assert.ok(!crudo.includes(aguja), aguja);
    const A2 = await nuevoCel(hub, "wana000000a1", { crudo: A.crudo, llave: A.llave });
    assert.deepEqual(await textos(A2, gid), await textos(A, gid));
    await A2.cliente.sincronizar();
    await A2.cliente.mandarTexto(gid, "Sigo aquí");
    await C.cliente.sincronizar();
    assert.ok((await textos(C, gid)).includes("Sigo aquí"));
    await C.cliente.mandarTexto(gid, "Te leo");
    await A2.cliente.sincronizar();
    assert.ok((await textos(A2, gid)).includes("Te leo"));
    const ajeno = await abrirAlmacen({ crudo: A.crudo });            // con otra llave, lo mismo no se abre
    await assert.rejects(ajeno.leer("dispositivo"));
    A.cliente = A2.cliente;
  });

  await t.test("si Beto vuelve con un cel nuevo, Ana y Caro ven el aviso de llave nueva", async () => {
    const B2 = await nuevoCel(hub, "wbeto00000b2");                  // borró los datos: dispositivo y llaves nuevas
    await B2.cliente.iniciar();
    const { codigo } = await A.cliente.invitar(gid);
    await B2.cliente.unirse(codigo);
    await A.cliente.sincronizar();
    await A.cliente.aprobar(gid, "wbeto00000b2");
    await B2.cliente.sincronizar(); await C.cliente.sincronizar();
    assert.equal((await B2.cliente.grupo(gid)).activo, "activo");
    assert.ok((await sistemas(A, gid)).includes("llave:wbeto00000b2"));
    assert.ok((await sistemas(C, gid)).includes("llave:wbeto00000b2"));
    B.cliente = B2.cliente;
  });

  await t.test("cuando alguien sale, la app del admin manda el Remove sola (por_quitar)", async () => {
    await C.cliente.salir(gid);
    assert.equal(await C.cliente.grupo(gid), undefined);              // su estado se borró
    await A.cliente.sincronizar();
    assert.ok(!hub.grupos.get(gid).porQuitar.has("wcaro00000c3"));
    assert.ok((await sistemas(A, gid)).includes("salio:wcaro00000c3"));
    await A.cliente.mandarTexto(gid, "Ya nada más nosotros");
    await B.cliente.sincronizar();
    assert.ok((await textos(B, gid)).includes("Ya nada más nosotros"));
  });

  await t.test("quien salió y vuelve a pedir entrar antes del Remove: el admin la quita y la vuelve a meter", async () => {
    const D = await nuevoCel(hub, "wdani00000d4");
    await D.cliente.iniciar();
    let { codigo } = await A.cliente.invitar(gid);
    await D.cliente.unirse(codigo);
    await A.cliente.sincronizar();
    await A.cliente.aprobar(gid, "wdani00000d4");
    await D.cliente.sincronizar();
    await D.cliente.salir(gid);
    ({ codigo } = await A.cliente.invitar(gid));
    await D.cliente.unirse(codigo);                                    // A todavía no ha visto que salió
    await A.cliente.aprobar(gid, "wdani00000d4");                      // paquetes da 409 por_quitar: Remove y luego Add
    await D.cliente.sincronizar();
    assert.equal((await D.cliente.grupo(gid)).activo, "activo");
    await D.cliente.mandarTexto(gid, "Ya volví");
    await A.cliente.sincronizar();
    assert.ok((await textos(A, gid)).includes("Ya volví"));
    t.D = D;
  });

  await t.test("si el hub olvida el dispositivo, la bandeja da 404 y el cel se vuelve a registrar", async () => {
    const d = B.cliente.dispositivo.id;
    hub.disps.get("wbeto00000b2").delete(d); hub.paquetes.delete(d);
    await A.cliente.mandarTexto(gid, "¿Me oyes?");
    await B.cliente.sincronizar();
    assert.ok(hub.disps.get("wbeto00000b2").has(d));
    assert.ok((await textos(B, gid)).includes("¿Me oyes?"));
  });

  await t.test("si se pierde la respuesta del hub, el commit se confirma solo al ver la bandeja", async () => {
    hub.perder = { ruta: "mandar", cuando: "despues" };
    await assert.rejects(A.cliente.renovar(gid), /conexión/);
    assert.ok((await A.cliente.grupo(gid)).pendiente);
    await B.cliente.sincronizar();
    await A.cliente.sincronizar();
    assert.equal((await A.cliente.grupo(gid)).pendiente, null);
    await A.cliente.mandarTexto(gid, "Después del corte");
    await B.cliente.sincronizar();
    assert.ok((await textos(B, gid)).includes("Después del corte"));
  });

  await t.test("un mensaje cuya respuesta se perdió llega una sola vez y queda como mandado", async () => {
    hub.perder = { ruta: "mandar", cuando: "despues" };
    await assert.rejects(A.cliente.mandarTexto(gid, "¿Llegó?"), /conexión/);
    assert.equal((await A.cliente.mensajes(gid)).find((m) => m.texto === "¿Llegó?").estado, "sin_confirmar");
    await A.cliente.sincronizar();
    assert.equal((await A.cliente.mensajes(gid)).find((m) => m.texto === "¿Llegó?").estado, "mandado");
    await B.cliente.sincronizar();
    assert.equal((await textos(B, gid)).filter((x) => x === "¿Llegó?").length, 1);
  });

  await t.test("un commit que nunca llegó al hub se descarta y el grupo sigue", async () => {
    hub.perder = { ruta: "mandar", cuando: "antes" };
    await assert.rejects(A.cliente.renovar(gid), /conexión/);
    const g = await A.almacen.leer("grupo:" + gid);
    g.pendiente.t -= 1000;                                            // ya pasó el rato en que podía llegar
    await A.almacen.guardar("grupo:" + gid, g);
    await A.cliente.sincronizar();
    assert.equal((await A.cliente.grupo(gid)).pendiente, null);
    await A.cliente.renovar(gid);
    await A.cliente.mandarTexto(gid, "Seguimos");
    await B.cliente.sincronizar();
    assert.ok((await textos(B, gid)).includes("Seguimos"));
  });

  await t.test("un KeyPackage vencido en el hub no se usa y el admin ve un mensaje claro", async () => {
    hub.alta("wemi000000e5", "Emi", "#98B6CB");
    const impl = await getCiphersuiteImpl(SUITE), disp = "dispositivo_emi_00001";
    const t0 = BigInt(Math.floor(Date.now() / 1000));
    const viejo = await generateKeyPackage({ credential: { credentialType: defaultCredentialTypes.basic, identity: utf8(`wemi000000e5:${disp}`) },
      cipherSuite: impl, lifetime: { notBefore: t0 - 40n * 86400n, notAfter: t0 - 86400n } });
    const E = hub.vista("wemi000000e5");
    await E.llaves({ dispositivo: disp, paquetes: [b64(encode(mlsMessageEncoder, { wireformat: wireformats.mls_key_package, version: 1, keyPackage: viejo.publicPackage }))] });
    const { codigo } = await A.cliente.invitar(gid);
    await E.unirse({ codigo, dispositivo: disp });
    await A.cliente.sincronizar();
    await assert.rejects(A.cliente.aprobar(gid, "wemi000000e5"), /todavía no tiene llaves listas/);
    assert.equal((await A.cliente.grupo(gid)).activo, "activo");
    await A.cliente.rechazar(gid, "wemi000000e5");
  });

  await t.test("«Borrar mis llaves de este cel»: el hub lo da de baja y el cel queda sin nada de grupos", async () => {
    const D = t.D, d = D.cliente.dispositivo.id;
    await D.cliente.olvidarEsteCel();
    assert.ok(!hub.disps.get("wdani00000d4").has(d));
    assert.ok(!hub.paquetes.has(d));
    assert.deepEqual(await D.almacen.claves(""), []);
  });

  await t.test("con un hub malo, un Commit de quien no es admin se ignora, se avisa y nada truena", async () => {
    hub.sinRevisar = true;
    const ctx = await contexto(), impl = await getCiphersuiteImpl(SUITE);
    const g = await B.cliente.grupo(gid);
    const intruso = await generateKeyPackage({ credential: { credentialType: defaultCredentialTypes.basic, identity: utf8("wintruso0001:dispositivo_intruso") }, cipherSuite: impl });
    const cr = await createCommit({ context: ctx, state: estadoDe(g.estado), extraProposals: [{ proposalType: 1, add: { keyPackage: intruso.publicPackage } }] });
    await hub.vista("wbeto00000b2").mandar({ grupo: gid, dispositivo: B.cliente.dispositivo.id, tipo: "handshake", epoca: hub.grupos.get(gid).epoca, datos: b64(encode(mlsMessageEncoder, cr.commit)) });
    await A.cliente.sincronizar();                                    // ya no espera otra lista: los admins son del estado
    const gA = await A.cliente.grupo(gid);
    assert.equal(gA.activo, "activo");
    assert.ok((await sistemas(A, gid)).some((x) => x.startsWith("commit_raro")));
    assert.ok(!(await A.cliente.miembros(gid)).miembros.some((m) => m.cuenta === "wintruso0001"));
    hub.sinRevisar = false;
  });
});

// ------------------------------------------------------------ piezas sueltas
test("el WAV sale de 16 kHz mono y 16 bits, y la forma trae 64 niveles de 0 a 100", () => {
  const m = Float32Array.from({ length: 8000 }, (_, i) => (i < 4000 ? 0.01 : 0.8) * Math.sin(i / 3));
  const w = wavDe(m), v = new DataView(w.buffer);
  assert.equal(Buffer.from(w.slice(0, 4)).toString(), "RIFF");
  assert.equal(v.getUint16(22, true), 1);
  assert.equal(v.getUint32(24, true), 16000);
  assert.equal(v.getUint16(34, true), 16);
  assert.equal(w.length, 44 + 8000 * 2);
  const f = formaDe(m);
  assert.equal(f.length, 64);
  assert.ok(f.every((x) => Number.isInteger(x) && x >= 0 && x <= 100));
  assert.equal(Math.max(...f), 100);
  assert.ok(f[0] < f[63]);
  assert.deepEqual(formaDe(new Float32Array(100)), new Array(64).fill(0));
});

test("una nota cifrada con otra llave o tocada no se abre, y el relleno guarda el largo real", async () => {
  const n = await cifrarNota(utf8("audio de prueba"));
  assert.equal(n.cifrado.length, BLOQUE_VOZ + 16);
  assert.deepEqual(await descifrarNota(n.cifrado, n.llave, n.iv), utf8("audio de prueba"));
  const otra = await cifrarNota(utf8("x"));
  await assert.rejects(descifrarNota(n.cifrado, otra.llave, n.iv));
  const tocado = n.cifrado.slice(); tocado[0] ^= 1;
  await assert.rejects(descifrarNota(tocado, n.llave, n.iv));
  const justo = new Uint8Array(BLOQUE_VOZ - 4).fill(9);
  assert.equal(rellenarNota(justo).length, BLOQUE_VOZ);
  assert.equal(rellenarNota(new Uint8Array(BLOQUE_VOZ - 3)).length, 2 * BLOQUE_VOZ);
  assert.deepEqual(quitarRelleno(rellenarNota(justo)), justo);
  const malo = rellenarNota(utf8("abc")); new DataView(malo.buffer).setUint32(0, BLOQUE_VOZ);
  assert.throws(() => quitarRelleno(malo));
});

test("los mensajes van rellenos a múltiplos de 1 KB y el relleno se ignora al leer", () => {
  const corto = conRelleno({ tipo: "texto", texto: "hola", id: "abcdefgh12" });
  const largo = conRelleno({ tipo: "texto", texto: "x".repeat(1500), id: "abcdefgh12" });
  assert.equal(utf8(corto).length, 1024);
  assert.equal(utf8(largo).length, 2048);
  assert.equal(leerContenido(utf8(corto)).texto, "hola");
  assert.equal(leerContenido(utf8(corto)).relleno, undefined);
});

test("lo que llega raro de otro miembro no se acepta", () => {
  const j = (o) => utf8(JSON.stringify(o));
  assert.equal(leerContenido(j({ tipo: "texto", texto: "hola" })).texto, "hola");
  assert.equal(leerContenido(j({ tipo: "texto", texto: "   " })), null);
  assert.equal(leerContenido(j({ tipo: "html", texto: "<b>" })), null);
  assert.equal(leerContenido(utf8("no es json")), null);
  const voz = { tipo: "voz", blob: "abc123", llave: b64(new Uint8Array(32)), iv: b64(new Uint8Array(12)), dur: 3, forma: [1, 200, -5], mime: "audio/wav" };
  assert.deepEqual(leerContenido(j(voz)).forma, [1, 100, 0]);
  assert.equal(leerContenido(j({ ...voz, blob: "../../etc" })), null);
  assert.equal(leerContenido(j({ ...voz, llave: b64(new Uint8Array(16)) })), null);
  assert.equal(leerContenido(j({ ...voz, dur: 9999 })), null);
});

test("el número de seguridad son 12 grupos de 5 dígitos y cambia con la llave", async () => {
  const a = await numeroSeguridad(new Uint8Array(32)), b = await numeroSeguridad(new Uint8Array(32).fill(1));
  assert.equal(a.length, 12);
  assert.ok(a.every((x) => /^\d{5}$/.test(x)));
  assert.notDeepEqual(a, b);
});

test("un registro del almacén copiado encima de otro no se descifra", async () => {
  const crudo = memoriaCruda(), al = await abrirAlmacen({ crudo });
  await al.guardarVarios({ a: { x: 1 }, b: { x: 2 } });
  crudo.m.set("b", structuredClone(crudo.m.get("a")));
  await assert.rejects(al.leer("b"));
  assert.deepEqual(await al.leer("a"), { x: 1 });
});

// M7 (auditoría dic 2026): con 64 KB una nota de 3 s pesaba 131,088 bytes y el hub veía la duración de 2 en 2 s
test("M7: el relleno de voz va en escalones de 256 KB: el hub ve la duración de 8 en 8 s", () => {
  assert.equal(BLOQUE_VOZ, 256 * 1024);
  const nota = (s) => rellenarNota(wavDe(new Float32Array(Math.round(s * 16000)))).length + 16;   // lo que se sube (con la etiqueta de GCM)
  assert.equal(nota(1), BLOQUE_VOZ + 16);
  assert.equal(nota(3), nota(8), "una nota de 3 s y una de 8 s pesan lo mismo");
  assert.equal(nota(8.3), 2 * BLOQUE_VOZ + 16);
  assert.equal(nota(16), nota(9));
  assert.equal(nota(60), 8 * BLOQUE_VOZ + 16);                       // el máximo: 2 MB
  assert.ok(nota(60) < 6 * 1024 * 1024, "cabe en el tope de blob del hub y de la nube (6 MB)");
});

// ------------------------------------------------------------ M4: consecutivo y hora del remitente (auditoría dic 2026)
async function dosEnUnGrupo() {
  const hub = new HubFalso();
  hub.alta("wana000000a1", "Ana", "#9ED8C2"); hub.alta("wbeto00000b2", "Beto", "#A9C7F5");
  const A = await nuevoCel(hub, "wana000000a1"), B = await nuevoCel(hub, "wbeto00000b2");
  for (const x of [A, B]) await x.cliente.iniciar();
  const gid = await A.cliente.crearGrupo("Dos");
  await B.cliente.unirse((await A.cliente.invitar(gid)).codigo);
  await A.cliente.sincronizar();
  await A.cliente.aprobar(gid, "wbeto00000b2");
  for (const x of [B, B, A]) await x.cliente.sincronizar();
  return { hub, A, B, gid };
}

test("M4: cada mensaje lleva su consecutivo y su hora dentro de lo cifrado", async () => {
  assert.deepEqual(leerSobre(utf8(conRelleno({ tipo: "texto", texto: "hola", id: "abcdefgh1234", n: 7, t: 1700000000.5 }))), { n: 7, tr: 1700000000.5 });
  assert.deepEqual(leerSobre(utf8(JSON.stringify({ tipo: "texto", texto: "hola", n: -1, t: "ayer" }))), { n: undefined, tr: undefined });
  assert.deepEqual(leerSobre(utf8("no es json")), {});
  const { A, B, gid } = await dosEnUnGrupo();
  for (const t of ["uno", "dos", "tres"]) await B.cliente.mandarTexto(gid, t);
  await A.cliente.sincronizar();
  const deB = (await A.cliente.mensajes(gid)).filter((m) => m.tipo === "texto");
  assert.deepEqual(deB.map((m) => m.texto), ["uno", "dos", "tres"]);
  assert.ok(!(await sistemas(A, gid)).some((x) => x.startsWith("hueco")), "en orden y completos: ningún aviso");
  assert.deepEqual((await B.cliente.mensajes(gid)).filter((m) => m.mio).map((m) => m.n), [1, 2, 3]);
});

test("M4: un mensaje que el hub rechazó no deja hueco, y uno que se reintenta conserva su consecutivo", async () => {
  const { hub, A, B, gid } = await dosEnUnGrupo();
  await B.cliente.mandarTexto(gid, "uno");
  hub.antes.set("mandar", () => { throw falla(400, "no"); });           // el hub dice que no lo guardó
  await assert.rejects(B.cliente.mandarTexto(gid, "este no sale"), (e) => e.status === 400);
  await B.cliente.mandarTexto(gid, "dos");
  hub.perder = { ruta: "mandar", cuando: "antes" };                     // este se pierde en el camino: quizá llegó, quizá no
  await assert.rejects(B.cliente.mandarTexto(gid, "tres"));
  await B.cliente.mandarTexto(gid, "cuatro");
  await A.cliente.sincronizar();
  assert.deepEqual(await textos(A, gid), ["uno", "dos", "cuatro"]);
  const huecos = (await A.cliente.mensajes(gid)).filter((m) => m.que === "hueco");
  assert.deepEqual(huecos.map((m) => m.faltan), [1], "solo falta el que se perdió en el camino, no el que el hub rechazó");
  const tres = (await B.cliente.mensajes(gid)).find((m) => m.texto === "tres");
  assert.equal(tres.n, 3);
  await B.cliente.reintentar(gid, tres.id);                             // «Volver a mandar»: el mismo consecutivo
  assert.equal((await B.cliente.mensajes(gid)).find((m) => m.texto === "tres").n, 3);
  await B.cliente.mandarTexto(gid, "cinco");
  await A.cliente.sincronizar();
  assert.deepEqual(await textos(A, gid), ["uno", "dos", "cuatro", "tres", "cinco"]);
  assert.equal((await A.cliente.mensajes(gid)).filter((m) => m.que === "hueco").length, 1, "el que llegó tarde no avisa otra vez");
});

test("M4: para el borrado gana la hora que conserva, y nunca después de cuando llegó", () => {
  const llego = 1_800_000_000;
  // las dos se parecen: la del remitente
  assert.deepEqual(horasDe(llego - 5, llego - 3, llego), { t: llego - 5, tb: llego - 5 });
  // el servidor dice «hace dos horas»: se pinta y se borra con la del remitente
  assert.deepEqual(horasDe(llego - 5, llego - 7200, llego), { t: llego - 5, tb: llego - 5 });
  // el remitente trae el reloj atrasado un día: se pinta con la suya, pero el borrado cuenta con la del servidor
  assert.deepEqual(horasDe(llego - 86400, llego - 3, llego), { t: llego - 86400, tb: llego - 3 });
  // cualquiera de las dos en el futuro: nunca después de cuando llegó
  assert.deepEqual(horasDe(llego + 9e6, llego - 3, llego), { t: llego + 60, tb: llego });
  assert.deepEqual(horasDe(llego - 5, llego + 9e6, llego), { t: llego - 5, tb: llego });
  // sin hora del remitente (una app de antes): la del servidor, de respaldo
  assert.deepEqual(horasDe(undefined, llego - 40, llego), { t: llego - 40, tb: llego - 40 });
  assert.deepEqual(horasDe(undefined, NaN, llego), { t: llego, tb: llego });
});

// ------------------------------------------------------------ las bajas de la auditoría del cifrado (dic 2026)
test("B3: un fallo pasajero al leer lo guardado no borra nada; solo se empieza de cero si ya no se puede descifrar", async () => {
  const { hub, A, gid } = await dosEnUnGrupo();
  const cuantos = A.crudo.m.size;
  // 1) la base falla un momento al leer (no es un error de descifrado)
  let fallar = true;
  const crudoFlojo = { ...A.crudo, leer: async (k) => { if (fallar && k === "dispositivo") throw new Error("la base está ocupada"); return A.crudo.leer(k); } };
  const flojo = crearCliente({ api: hub.vista("wana000000a1"), almacen: await abrirAlmacen({ crudo: crudoFlojo, llave: A.llave }), candado: null, log: () => {} });
  await assert.rejects(flojo.iniciar(), (e) => e.codigo === "almacen");
  assert.equal(A.crudo.m.size, cuantos, "no se borró nada");
  fallar = false;
  await flojo.iniciar();                                                // al volver a abrir, todo sigue ahí
  await flojo.sincronizar();
  assert.equal(flojo.vista.grupos.find((g) => g.id === gid).activo, "activo");
  assert.ok(!flojo.vista.reinicio);
  // 2) la llave del almacén ya no abre lo guardado (se borró una parte de los datos del navegador): de cero, y se avisa
  const otro = crearCliente({ api: hub.vista("wana000000a1"), almacen: await abrirAlmacen({ crudo: A.crudo, llave: await nuevaLlave() }), candado: null, log: () => {} });
  await otro.iniciar();
  assert.equal(otro.vista.reinicio, true, "la pantalla avisa que este cel empezó de cero");
  assert.notEqual(otro.dispositivo.id, A.cliente.dispositivo.id);
  otro.avisoVisto();
  assert.equal(otro.vista.reinicio, false);
});

test("B4: con dos cels en la cuenta, verificar uno dice que falta otro", async () => {
  const hub = new HubFalso();
  hub.alta("wana000000a1", "Ana", "#9ED8C2"); hub.alta("wbeto00000b2", "Beto", "#A9C7F5");
  const A = await nuevoCel(hub, "wana000000a1"), B1 = await nuevoCel(hub, "wbeto00000b2"), B2 = await nuevoCel(hub, "wbeto00000b2");
  for (const x of [A, B1, B2]) await x.cliente.iniciar();
  const gid = await A.cliente.crearGrupo("Dos cels");
  await B1.cliente.unirse((await A.cliente.invitar(gid)).codigo);
  await A.cliente.sincronizar();
  assert.deepEqual(await A.cliente.porEntrar(gid, "wbeto00000b2"), { cels: 2 });
  await A.cliente.aprobar(gid, "wbeto00000b2", { cels: 2 });
  const r1 = await A.cliente.verificarCodigo((await B1.cliente.miNumero()).codigo);
  assert.deepEqual([r1.ok, r1.faltan], [true, 1]);
  assert.equal(A.cliente.vista.grupos.find((g) => g.id === gid).verificados.wbeto00000b2, false);
  const r2 = await A.cliente.verificarCodigo((await B2.cliente.miNumero()).codigo);
  assert.deepEqual([r2.ok, r2.faltan], [true, 0]);
  assert.equal(A.cliente.vista.grupos.find((g) => g.id === gid).verificados.wbeto00000b2, true);

  // B8: el segundo cel de Beto no pidió entrar. Su Welcome no lo mete solo: la persona decide.
  for (const x of [B1, B1, B2, B2]) await x.cliente.sincronizar();
  assert.equal((await B1.cliente.grupo(gid)).activo, "activo");
  assert.equal(await B2.cliente.grupo(gid), undefined, "el cel que no pidió entrar no entró solo");
  const v = B2.cliente.vista.grupos.find((g) => g.id === gid);
  assert.deepEqual([v.activo, v.porEntrar], ["sin_llaves", true]);
  assert.equal(hub.welcomes.get(B2.cliente.dispositivo.id).length, 1, "su Welcome sigue en el hub: no se confirmó");
  await B2.cliente.entrarConEsteCel(gid);                               // «Entrar con este cel»
  for (let i = 0; i < 2; i++) await B2.cliente.sincronizar();
  assert.equal((await B2.cliente.grupo(gid)).activo, "activo");
  await A.cliente.mandarTexto(gid, "para los dos cels");
  for (const x of [B1, B2]) { await x.cliente.sincronizar(); assert.deepEqual(await textos(x, gid), ["para los dos cels"]); }
  // y a cada cel de Beto le sale que su cuenta tiene otro cel que no conoce (M1), hasta que los compara
  assert.equal(B1.cliente.vista.grupos.find((g) => g.id === gid).misOtrosCels, 1);
});

test("B8: un Welcome de un grupo que este cel nunca pidió no lo mete al grupo", async () => {
  const { hub, A, B, gid } = await dosEnUnGrupo();
  // Ana (o su servidor) arma otro grupo y mete a Beto con uno de sus KeyPackages, sin que Beto use ningún código
  const otro = await A.cliente.crearGrupo("Uno que Beto no pidió");
  hub.grupos.get(otro).pendientes.set("wbeto00000b2", { por_quitar: false });
  await A.cliente.sincronizar();
  await A.cliente.aprobar(otro, "wbeto00000b2");
  for (let i = 0; i < 2; i++) await B.cliente.sincronizar();
  assert.equal(await B.cliente.grupo(otro), undefined);
  assert.equal(B.cliente.vista.grupos.find((g) => g.id === otro).activo, "sin_llaves");
  assert.equal((await B.cliente.grupo(gid)).activo, "activo");          // el que sí pidió sigue igual
});

test("B6: se guardan las llaves de una sola época atrás", async () => {
  const { A, B, gid } = await dosEnUnGrupo();
  for (let i = 0; i < 4; i++) { await A.cliente.renovar(gid); await B.cliente.sincronizar(); }
  for (const x of [A, B]) assert.ok(estadoDe((await x.cliente.grupo(gid)).estado).historicalReceiverData.size <= 1);
  const { clientConfig } = await contexto();
  assert.deepEqual([clientConfig.keyRetentionConfig.retainKeysForEpochs, clientConfig.keyRetentionConfig.retainKeysForGenerations], [1, 4]);
  assert.equal(clientConfig.lifetimeConfig.validateLifetimeOnReceive, false);   // a propósito: ver docs/GRUPOS.md
});

test("B7: la app del admin renueva sola las llaves cada semana, en silencio", async () => {
  const { A, B, gid } = await dosEnUnGrupo();
  const epoca = async (x) => Number(estadoDe((await x.cliente.grupo(gid)).estado).groupContext.epoch);
  const e0 = await epoca(A);
  for (let i = 0; i < 2; i++) await A.cliente.sincronizar();
  assert.equal(await epoca(A), e0, "un grupo recién hecho no se renueva");
  const avisos = (await sistemas(A, gid)).length;
  // pasaron ocho días desde que se creó (o desde la última renovación)
  await A.almacen.guardar("grupo:" + gid, { ...(await A.cliente.grupo(gid)), creado: Date.now() / 1000 - 8 * 86400 });
  await B.almacen.guardar("grupo:" + gid, { ...(await B.cliente.grupo(gid)), creado: Date.now() / 1000 - 8 * 86400 });
  await A.cliente.sincronizar();
  assert.equal(await epoca(A), e0 + 1, "la del admin renovó sola");
  await A.cliente.sincronizar();
  assert.equal(await epoca(A), e0 + 1, "y no otra vez hasta la otra semana");
  for (let i = 0; i < 2; i++) await B.cliente.sincronizar();
  assert.equal(await epoca(B), e0 + 1, "la de quien no es admin solo la sigue, no manda nada");
  assert.equal((await sistemas(A, gid)).length, avisos, "sin nada en la plática");
  await B.cliente.mandarTexto(gid, "seguimos");
  await A.cliente.sincronizar();
  assert.ok((await textos(A, gid)).includes("seguimos"));
});

test("B9: un mensaje que no se pudo abrir se avisa aunque el servidor diga que es tuyo", async () => {
  const { hub, A, B, gid } = await dosEnUnGrupo();
  await B.cliente.mandarTexto(gid, "uno");
  const g = hub.grupos.get(gid);
  // el servidor repite el paquete de Beto y jura que lo mandó Ana: antes la app de Ana se lo callaba
  g.log.push({ ...g.log.at(-1), seq: ++g.seq, de: "wana000000a1" });
  await A.cliente.sincronizar();
  assert.deepEqual(await textos(A, gid), ["uno"]);
  assert.ok((await sistemas(A, gid)).includes("ilegible:"));
  // lo que sí es suyo (la respuesta se perdió y luego llega en la bandeja) sigue sin hacer ruido
  const antes = (await sistemas(A, gid)).length;
  hub.perder = { ruta: "mandar", cuando: "despues" };
  await assert.rejects(A.cliente.mandarTexto(gid, "de Ana"));
  await A.cliente.sincronizar();
  assert.equal((await sistemas(A, gid)).length, antes);
  assert.equal((await A.cliente.mensajes(gid)).find((m) => m.texto === "de Ana").estado, "mandado");
});

// ------------------------------------------------------------ Mensajes: el directo (docs/MENSAJES.md)
// La ruta POST /grupos/directo del hub, sobre el hub falso: solo amigos, único por pareja, las dos cuentas admin.
function rutaDirecto(hub, yo, amigos) {
  return async ({ dispositivo, amigo }) => {
    hub._mio(yo, dispositivo);
    if (!amigos.has([yo, amigo].sort().join("|"))) throw falla(403, "no son amigos", { motivo: "amigos" });
    for (const [id, g] of hub.grupos) {
      if (g.par === [yo, amigo].sort().join("|")) {
        const activo = g.activos.has(yo);
        return { grupo: id, tipo: "directo", amigo, rol: "admin", nuevo: false, estado: activo ? "activo" : "pendiente", epoca: activo ? g.epoca : null, ttl: g.ttl };
      }
    }
    const grupo = b64url(aleatorio(16));
    hub.grupos.set(grupo, { activos: new Map([[yo, "admin"]]), pendientes: new Map([[amigo, { por_quitar: false }]]), salidos: new Set(), porQuitar: new Set(),
      desde: new Map([[yo, 0]]), epoca: 0, ttl: 604800, seq: 0, log: [], par: [yo, amigo].sort().join("|") });
    return { grupo, tipo: "directo", amigo, rol: "admin", nuevo: true, estado: "activo", epoca: 0, ttl: 604800 };
  };
}

// un cel cuyo «lista» dice, como el hub de verdad, qué grupos son un chat de dos y con quién
async function celDirecto(hub, cuenta) {
  const almacen = await abrirAlmacen({ crudo: memoriaCruda(), llave: await nuevaLlave() });
  const api = hub.vista(cuenta), lista = api.lista;
  api.lista = async () => {
    const r = await lista();
    for (const g of r.grupos) { const par = hub.grupos.get(g.grupo).par; if (par) { g.tipo = "directo"; g.amigo = par.split("|").find((c) => c !== cuenta); } }
    return r;
  };
  return { cliente: crearCliente({ api, almacen, candado: null, log: () => {} }), almacen };
}

test("directo: un chat de dos nace con el id del hub, es el mismo si se vuelve a pedir y los dos mandan Commits", async () => {
  const hub = new HubFalso();
  const ANA = "wana000000a1", BETO = "wbeto00000b2", CARO = "wcaro00000c3";
  hub.alta(ANA, "Ana", "#9ED8C2"); hub.alta(BETO, "Beto", "#A9C7F5"); hub.alta(CARO, "Caro", "#F5D35C");
  const amigos = new Set([[ANA, BETO].sort().join("|")]);
  const A = await celDirecto(hub, ANA), B = await celDirecto(hub, BETO), C = await celDirecto(hub, CARO);
  for (const x of [A, B, C]) await x.cliente.iniciar();

  // no amigos: el hub dice que no y en el cel no queda nada
  await assert.rejects(C.cliente.directo(ANA, rutaDirecto(hub, CARO, amigos)), (e) => e.status === 403);
  assert.equal(C.cliente.vista.grupos.length, 0);
  // consigo mismo, o sin la ruta: ni se pregunta
  await assert.rejects(A.cliente.directo(ANA, rutaDirecto(hub, ANA, amigos)));
  await assert.rejects(A.cliente.directo(BETO));
  assert.equal(hub.grupos.size, 0);

  const r = await A.cliente.directo(BETO, rutaDirecto(hub, ANA, amigos));
  assert.equal(r.estado, "activo");
  const gid = r.grupo;
  const g = await A.cliente.grupo(gid);
  assert.deepEqual(estadoDe(g.estado).groupContext.groupId, deB64url(gid));
  assert.equal(g.tipo, "directo");
  assert.equal(g.amigo, BETO);
  // pedirlo otra vez: el mismo grupo y el mismo estado MLS (no nace otro encima)
  const antes = b64(g.estado);
  assert.deepEqual(await A.cliente.directo(BETO, rutaDirecto(hub, ANA, amigos)), { grupo: gid, estado: "activo" });
  assert.equal(b64((await A.cliente.grupo(gid)).estado), antes);
  assert.equal(hub.grupos.size, 1);
  // del lado de Beto, antes de que Ana lo meta: pendiente, sin estado en su cel
  assert.deepEqual(await B.cliente.directo(ANA, rutaDirecto(hub, BETO, amigos)), { grupo: gid, estado: "pendiente" });
  assert.equal(await B.cliente.grupo(gid), undefined);

  // Ana lo mete con el aprobar de siempre (sus KeyPackages, Commit y Welcome); en el hub los dos quedan de admin
  await A.cliente.sincronizar();
  await A.cliente.aprobar(gid, BETO);
  hub.grupos.get(gid).activos.set(BETO, "admin");
  await B.cliente.sincronizar();
  assert.equal((await B.cliente.grupo(gid)).activo, "activo");
  await A.cliente.mandarTexto(gid, "hola Beto");
  await B.cliente.sincronizar();
  await B.cliente.mandarTexto(gid, "hola Ana");
  await A.cliente.sincronizar();
  assert.deepEqual(await textos(A, gid), ["hola Beto", "hola Ana"]);
  assert.deepEqual(await textos(B, gid), ["hola Beto", "hola Ana"]);
  // el hub no vio el texto
  assert.ok(!hub.grupos.get(gid).log.some((m) => contiene(deB64(m.datos), "hola Beto")));

  // los dos son admin: Beto rota sus llaves con un Commit y Ana lo acepta y sigue leyendo
  await B.cliente.renovar(gid);
  await A.cliente.sincronizar();
  await B.cliente.mandarTexto(gid, "después de rotar");
  await A.cliente.sincronizar();
  assert.deepEqual((await textos(A, gid)).slice(-1), ["después de rotar"]);
  assert.ok(!(await sistemas(A, gid)).some((x) => x.startsWith("commit_raro")));

  // este cel perdió su estado pero el hub ya avanzó: no se inventa un grupo nuevo encima
  const A2 = await celDirecto(hub, ANA);
  await A2.cliente.iniciar();
  assert.deepEqual(await A2.cliente.directo(BETO, rutaDirecto(hub, ANA, amigos)), { grupo: gid, estado: "sin_llaves" });
});


// ------------------------------------------------------------ borrar para todos, vistos y fotos (2 dic 2026)
test("borrar para todos: lo cambia en los dos cels, sin contenido, y solo se puede lo propio", async () => {
  const { hub, A, B, gid } = await dosEnUnGrupo();
  await B.cliente.mandarTexto(gid, "se me fue");
  await B.cliente.mandarTexto(gid, "este se queda");
  await A.cliente.mandarTexto(gid, "de Ana");
  await A.cliente.sincronizar();
  const [malo] = (await B.cliente.mensajes(gid)).filter((m) => m.texto === "se me fue");
  const [deAna] = (await A.cliente.mensajes(gid)).filter((m) => m.texto === "de Ana");
  await assert.rejects(B.cliente.borrarParaTodos(gid, [deAna.id]), /Solo puedes borrar/);      // lo de otro, no
  await B.cliente.borrarParaTodos(gid, [malo.id]);
  assert.deepEqual(hub.callados, [gid], "el aviso de borrado sale callado");
  await A.cliente.sincronizar(); await B.cliente.sincronizar();
  for (const cel of [A, B]) {
    const ms = await cel.cliente.mensajes(gid);
    const x = ms.find((m) => m.id === malo.id);
    assert.equal(x.tipo, "borrado");
    assert.equal(x.texto, undefined, "no queda el texto");
    assert.ok(ms.some((m) => m.texto === "este se queda") && ms.some((m) => m.texto === "de Ana"));
    assert.ok(!ms.some((m) => m.tipo === "borrar"), "el aviso no es una burbuja");
  }
  assert.ok(!contiene(todoCrudo(A.crudo), "se me fue") && !contiene(todoCrudo(B.crudo), "se me fue"));
  const v = A.cliente.vista.grupos.find((g) => g.id === gid);
  assert.equal(v.noLeidos, 1, "un mensaje borrado no cuenta como no leído");
});

test("borrar para todos: un borrado que llega antes que su mensaje lo tira al llegar, y otra cuenta no puede borrar lo ajeno", () => {
  assert.deepEqual(leerContenido(utf8(JSON.stringify({ tipo: "borrar", ids: ["abcdefgh1234", "abcdefgh1234", "x"] }))), { tipo: "borrar", ids: ["abcdefgh1234"], id: null });
  assert.equal(leerContenido(utf8(JSON.stringify({ tipo: "borrar", ids: [] }))), null);
  const b = borradoDe({ id: "abcdefgh1234", tipo: "texto", texto: "secreto", de: "w1", mio: false, t: 5, tb: 5, r: 5, seq: 3, estado: "mandado" });
  assert.equal(b.texto, undefined); assert.equal(b.tipo, "borrado"); assert.equal(b.de, "w1");
});

test("borrar para mí y vaciar el chat: solo en este cel", async () => {
  const { A, B, gid } = await dosEnUnGrupo();
  for (const t of ["uno", "dos", "tres"]) await B.cliente.mandarTexto(gid, t);
  await A.cliente.sincronizar();
  const dos = (await A.cliente.mensajes(gid)).find((m) => m.texto === "dos");
  const v0 = A.cliente.vista.grupos.find((g) => g.id === gid).v;
  await A.cliente.borrarParaMi(gid, [dos.id]);
  assert.deepEqual(await textos(A, gid), ["uno", "tres"]);
  assert.deepEqual(await textos(B, gid), ["uno", "dos", "tres"], "a Beto no le pasa nada");
  assert.ok(A.cliente.vista.grupos.find((g) => g.id === gid).v > v0, "la versión sube: el chat se vuelve a leer");
  await A.cliente.vaciarChat(gid);
  assert.deepEqual(await A.cliente.mensajes(gid), []);
  assert.equal(A.cliente.vista.grupos.find((g) => g.id === gid).noLeidos, 0);
  await B.cliente.mandarTexto(gid, "sigue el chat");
  await A.cliente.sincronizar();
  assert.deepEqual(await textos(A, gid), ["sigue el chat"], "el grupo sigue: solo se vació aquí");
});

test("vistos: salen callados, solo avanzan, y cuadran con la hora de cada mensaje", async () => {
  const { hub, A, B, gid } = await dosEnUnGrupo();
  await A.cliente.mandarTexto(gid, "¿ya viste?");
  await B.cliente.sincronizar();
  const llego = (await B.cliente.mensajes(gid)).find((m) => m.texto === "¿ya viste?");
  const mio = (await A.cliente.mensajes(gid)).find((m) => m.texto === "¿ya viste?");
  assert.equal(llego.t, mio.t, "la hora de mi copia es la misma que va cifrada");
  assert.equal(await B.cliente.mandarVisto(gid, llego.t), true);
  assert.equal(await B.cliente.mandarVisto(gid, llego.t), false, "el mismo visto no sale dos veces");
  assert.deepEqual(hub.callados, [gid]);
  await A.cliente.sincronizar();
  const v = A.cliente.vista.grupos.find((g) => g.id === gid);
  assert.ok(v.lecturas.wbeto00000b2 >= mio.t, "Ana ve que Beto lo leyó");
  assert.deepEqual(v.cuentas, ["wbeto00000b2"]);
  assert.ok(!(await A.cliente.mensajes(gid)).some((m) => m.tipo === "visto"), "un visto no es una burbuja");
  assert.equal(leerContenido(utf8(JSON.stringify({ tipo: "visto", hasta: "ayer" }))), null);
});

test("fotos: el JPEG va cifrado aparte, relleno, y solo los del grupo lo abren", async () => {
  const { hub, A, B, gid } = await dosEnUnGrupo();
  const jpeg = new Uint8Array(70000); jpeg.set([0xff, 0xd8, 0xff, 0xe0]); for (let i = 4; i < jpeg.length; i++) jpeg[i] = (i * 31) % 251;
  await A.cliente.mandarFoto(gid, { jpeg, ancho: 1600, alto: 1200, mini: "AAAA" });
  await B.cliente.sincronizar();
  const [f] = (await B.cliente.mensajes(gid)).filter((m) => m.tipo === "foto");
  assert.ok(f && f.ancho === 1600 && f.alto === 1200 && f.mini === "AAAA");
  assert.deepEqual(Buffer.from(await B.cliente.fotoDe(f)), Buffer.from(jpeg));
  const blob = [...hub.blobs.values()].pop();
  const bytes = blob.bytes || blob;
  assert.equal(bytes.length % BLOQUE_VOZ, 16, "relleno a 256 KB (más la etiqueta de AES-GCM)");
  assert.ok(!contiene(bytes, Buffer.from(jpeg.slice(0, 64))), "el servidor no ve la foto");
  assert.equal(leerContenido(utf8(JSON.stringify({ tipo: "foto", blob: "b1", llave: b64(new Uint8Array(32)), iv: b64(new Uint8Array(12)), ancho: 0, alto: 10 }))), null);
  await assert.rejects(A.cliente.mandarFoto(gid, { jpeg: new Uint8Array(6 * 1024 * 1024), ancho: 10, alto: 10 }), /muy grande/);
});

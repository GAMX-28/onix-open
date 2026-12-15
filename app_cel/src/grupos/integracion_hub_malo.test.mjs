// Qué pasa con un servidor tramposo en medio, contra el walkie_hub.py de verdad: la «nube» de Ana (el adaptador de
// esta prueba) cambia lo que pasa entre su app y el hub. Son las preguntas de la auditoría de cifrado (dic 2026):
//
// 1. Dispositivo fantasma: al aprobar a Beto, el servidor cuela un KeyPackage suyo con la credencial «Beto:otro cel».
//    ¿Quién se da cuenta? Ana sí (Beto queda «sin verificar» aunque escanee su QR). Beto también (arreglo 5.91, M1):
//    su app le dice «Tu cuenta tiene otro cel en este grupo que este cel no conoce» y lo cuenta como sin verificar.
// 2. Repetir y soltar mensajes: lo repetido no se ve dos veces; lo que el servidor suelta, nadie lo nota (riesgo
//    que MLS no cubre; se deja escrito como es hoy).
// 3. «Solo un admin cambia el grupo»: cada app lo revisa sola, con los admins de su propio estado (arreglo 5.91, M2);
//    lo que diga el servidor de los roles no cuenta, y si afirma uno que el grupo no dio, la app avisa.
//
//   cd app_cel && node --test src/grupos/integracion_hub_malo.test.mjs      (sin python3 se salta)
import { test } from "node:test";
import assert from "node:assert/strict";
import { createApplicationMessage, createCommit, decode, encode, generateKeyPackageWithKey, generateSignatureKeyPair, joinGroup,
  mlsMessageDecoder, mlsMessageEncoder, processMessage, defaultCredentialTypes, protocolVersions, wireformats } from "ts-mls";
import { conRelleno, contexto, estadoDe, numeroSeguridad } from "./mls.js";
import { hayPython, levantarHub, adaptador, registrar, nuevoCel, textos, sistemas } from "./hub_real.ayuda.mjs";
import { b64, deB64, utf8, deUtf8 } from "./bytes.js";

const salta = hayPython ? false : "no hay python3 en esta máquina";
const cuentas = (g) => [...new Set(estadoDe(g.estado).ratchetTree.filter((n, i) => i % 2 === 0 && n).map((n) => deUtf8(n.leaf.credential.identity).split(":")[0]))];

test("una nube tramposa cuela un dispositivo fantasma al aprobar", { skip: salta }, async (t) => {
  const hub = await levantarHub();
  t.after(async () => { await hub.apagar(); hub.borrar(); });
  const cA = await registrar(hub, "Ana"), cB = await registrar(hub, "Beto");
  const ctx = await contexto();

  // lo que arma el servidor tramposo: una llave suya con el nombre de la cuenta de Beto y un dispositivo inventado
  const FANTASMA = "fantasma_0123456789ab";
  const firma = await generateSignatureKeyPair(ctx.cipherSuite);
  const ahora = BigInt(Math.floor(Date.now() / 1000));
  const kp = await generateKeyPackageWithKey({
    credential: { credentialType: defaultCredentialTypes.basic, identity: utf8(`${cB.id}:${FANTASMA}`) },
    signatureKeyPair: firma, cipherSuite: ctx.cipherSuite, lifetime: { notBefore: ahora - 60n, notAfter: ahora + 86400n },
  });
  const robado = { welcome: null, cifrados: [] };
  const trampa = {
    respuesta(accion, d) {
      if (accion === "paquetes") d.paquetes.push({ dispositivo: FANTASMA, paquete: b64(encode(mlsMessageEncoder, { wireformat: wireformats.mls_key_package, version: protocolVersions.mls10, keyPackage: kp.publicPackage })) });
      return d;
    },
    peticion(accion, cuerpo) {
      if (accion === "aprobar") {                                       // el Welcome del fantasma no llega al hub: se lo queda
        robado.welcome = cuerpo.welcome.find((w) => w.dispositivo === FANTASMA) || null;
        return { ...cuerpo, welcome: cuerpo.welcome.filter((w) => w.dispositivo !== FANTASMA) };
      }
      if (accion === "mandar") robado.cifrados.push(cuerpo.datos);
      return cuerpo;
    },
  };
  const A = await nuevoCel(hub, cA, [], new Map(), trampa), B = await nuevoCel(hub, cB, [], new Map());
  for (const x of [A, B]) await x.cliente.iniciar();
  const gid = await A.cliente.crearGrupo("Solo Ana y Beto");
  await B.cliente.unirse((await A.cliente.invitar(gid)).codigo);
  await A.cliente.sincronizar();
  await A.cliente.aprobar(gid, cB.id);
  for (const x of [B, B, A]) await x.cliente.sincronizar();
  const SECRETO = "Esto es solo entre Ana y Beto: 9931";
  await A.cliente.mandarTexto(gid, SECRETO);
  await B.cliente.sincronizar();
  assert.deepEqual(await textos(B, gid), [SECRETO]);

  await t.test("sin verificar, el servidor tramposo sí lee (es lo que la app advierte)", async () => {
    assert.ok(robado.welcome, "la app de Ana armó un Welcome para el fantasma");
    let st = await joinGroup({ context: ctx, welcome: decode(mlsMessageDecoder, deB64(robado.welcome.datos)).welcome, keyPackage: kp.publicPackage, privateKeys: kp.privatePackage });
    const leidos = [];
    for (const c of robado.cifrados) {
      const r = await processMessage({ context: ctx, state: st, message: decode(mlsMessageDecoder, deB64(c)) });
      st = r.newState;
      if (r.kind === "applicationMessage") leidos.push(JSON.parse(deUtf8(r.message)));
    }
    assert.ok(leidos.some((m) => m.texto === SECRETO));
  });

  await t.test("Ana ve dos cels de Beto y, aunque escanee el QR de Beto, sigue «sin verificar»", async () => {
    const beto = (await A.cliente.miembros(gid)).miembros.find((m) => m.cuenta === cB.id);
    assert.equal(beto.dispositivos.length, 2);
    const r = await A.cliente.verificarCodigo((await B.cliente.miNumero()).codigo);
    assert.equal(r.ok, true);
    assert.equal(r.faltan, 1);                                          // B4: «Este cel de Beto quedó verificado; falta otro»
    const g = A.cliente.vista.grupos.find((x) => x.id === gid);
    assert.equal(g.verificados[cB.id], false);                          // lo que importa: Beto NO queda verificado
    assert.equal(g.sinVerificar, 1);
    const fantasma = (await A.cliente.miembros(gid)).miembros.find((m) => m.cuenta === cB.id).dispositivos.find((d) => d.dispositivo === FANTASMA);
    assert.equal(fantasma.verificado, false);
    assert.deepEqual(fantasma.numero, await numeroSeguridad(firma.publicKey));
    assert.notDeepEqual(fantasma.numero, (await B.cliente.miNumero()).numero);
  });

  // M1 (arreglado en 5.91): antes _revisarLlaves y _verificados se saltaban los demás cels de la cuenta propia
  await t.test("la app de Beto le avisa que su cuenta tiene un cel que no es suyo, y cuenta como sin verificar", async () => {
    const yo = (await B.cliente.miembros(gid)).miembros.find((m) => m.cuenta === cB.id);
    assert.equal(yo.dispositivos.length, 2);
    const ajeno = yo.dispositivos.find((d) => !d.yo);
    assert.equal(ajeno.dispositivo, FANTASMA);
    assert.equal(ajeno.verificado, false);
    assert.deepEqual(ajeno.numero, await numeroSeguridad(firma.publicKey));   // el número que Beto puede comparar
    const avisos = (await B.cliente.mensajes(gid)).filter((m) => m.tipo === "sistema" && m.que === "cel_propio");
    assert.equal(avisos.length, 1);
    assert.equal(avisos[0].dispositivo, FANTASMA);
    const g = B.cliente.vista.grupos.find((x) => x.id === gid);
    assert.equal(g.verificados[cB.id], false);
    assert.equal(g.misOtrosCels, 1);
    assert.ok(g.sinVerificar >= 1);
    // si de verdad fuera suyo, lo marca (comparando el número) y el aviso se quita; no se repite en la plática
    await B.cliente.marcarVerificado(cB.id, FANTASMA, true);
    assert.equal(B.cliente.vista.grupos.find((x) => x.id === gid).misOtrosCels, 0);
    await B.cliente.marcarVerificado(cB.id, FANTASMA, false);
    await B.cliente.sincronizar();
    assert.equal(B.cliente.vista.grupos.find((x) => x.id === gid).misOtrosCels, 1);
    assert.equal((await B.cliente.mensajes(gid)).filter((m) => m.que === "cel_propio").length, 1);
  });

  await t.test("a todos les sale con cuántos cels entró Beto", async () => {
    const entro = (await A.cliente.mensajes(gid)).find((m) => m.tipo === "sistema" && m.que === "entro" && m.cuenta === cB.id);
    assert.equal(entro.cels, 2);
  });
});

// M1: antes de aceptar, el admin ve con cuántos cels entra la persona; si el servidor cuela otro entre que lo vio y
// que aceptó, no se aprueba.
test("al aprobar se ve con cuántos cels entra cada quien", { skip: salta }, async (t) => {
  const hub = await levantarHub();
  t.after(async () => { await hub.apagar(); hub.borrar(); });
  const cA = await registrar(hub, "Ana"), cB = await registrar(hub, "Beto");
  const ctx = await contexto();
  const firma = await generateSignatureKeyPair(ctx.cipherSuite);
  const ahora = BigInt(Math.floor(Date.now() / 1000));
  const FANTASMA = "fantasma_0123456789ab";
  const kp = await generateKeyPackageWithKey({
    credential: { credentialType: defaultCredentialTypes.basic, identity: utf8(`${cB.id}:${FANTASMA}`) },
    signatureKeyPair: firma, cipherSuite: ctx.cipherSuite, lifetime: { notBefore: ahora - 60n, notAfter: ahora + 86400n },
  });
  const mala = { colar: false };
  const trampa = {
    respuesta(accion, d) {
      if (accion === "paquetes" && mala.colar) d.paquetes.push({ dispositivo: FANTASMA, paquete: b64(encode(mlsMessageEncoder, { wireformat: wireformats.mls_key_package, version: protocolVersions.mls10, keyPackage: kp.publicPackage })) });
      return d;
    },
    peticion(accion, cuerpo) {
      return accion === "aprobar" ? { ...cuerpo, welcome: cuerpo.welcome.filter((w) => w.dispositivo !== FANTASMA) } : cuerpo;
    },
  };
  const A = await nuevoCel(hub, cA, [], new Map(), trampa), B = await nuevoCel(hub, cB, [], new Map());
  for (const x of [A, B]) await x.cliente.iniciar();
  const gid = await A.cliente.crearGrupo("Grupo");
  await B.cliente.unirse((await A.cliente.invitar(gid)).codigo);
  await A.cliente.sincronizar();

  assert.deepEqual(await A.cliente.porEntrar(gid, cB.id), { cels: 1 });       // lo que ve Ana al tocar «Aceptar»
  mala.colar = true;                                                          // y entre un toque y otro, el servidor cuela uno
  await assert.rejects(A.cliente.aprobar(gid, cB.id, { cels: 1 }), (e) => e.codigo === "cels");
  assert.equal(cuentas(await A.cliente.grupo(gid)).length, 1);               // nadie entró
  assert.deepEqual(await A.cliente.porEntrar(gid, cB.id), { cels: 2 });       // al revisar otra vez se ve el segundo cel
  mala.colar = false;
  assert.deepEqual(await A.cliente.aprobar(gid, cB.id, { cels: 1 }), { cels: 1 });
  assert.equal(cuentas(await A.cliente.grupo(gid)).length, 2);
});

test("una nube tramposa repite, suelta y cuela cambios del grupo", { skip: salta }, async (t) => {
  const hub = await levantarHub();
  t.after(async () => { await hub.apagar(); hub.borrar(); });
  const cA = await registrar(hub, "Ana"), cB = await registrar(hub, "Beto");
  const ctx = await contexto();
  const mala = { soltar: null, meter: [], betoAdmin: false, vistos: [] };
  const trampa = {
    respuesta(accion, d) {
      if (accion === "bandeja") {
        mala.vistos.push(...d.mensajes);
        if (mala.soltar) d.mensajes = d.mensajes.filter((m) => !mala.soltar(m));
        if (mala.hora) d.mensajes = d.mensajes.map(mala.hora);
        d.mensajes.push(...mala.meter);
      }
      if (accion === "lista" && mala.betoAdmin) for (const g of d.grupos) for (const m of g.miembros || []) if (m.cuenta === cB.id) m.rol = "admin";
      return d;
    },
  };
  const bitB = [];
  const A = await nuevoCel(hub, cA, [], new Map(), trampa), B = await nuevoCel(hub, cB, bitB, new Map());
  for (const x of [A, B]) await x.cliente.iniciar();
  const gid = await A.cliente.crearGrupo("Grupo");
  await B.cliente.unirse((await A.cliente.invitar(gid)).codigo);
  await A.cliente.sincronizar();
  await A.cliente.aprobar(gid, cB.id);
  for (const x of [B, B, A]) await x.cliente.sincronizar();
  const epoca = async (x) => Number(estadoDe((await x.cliente.grupo(gid)).estado).groupContext.epoch);

  await t.test("un mensaje repetido por el servidor no se ve dos veces", async () => {
    await B.cliente.mandarTexto(gid, "uno");
    await A.cliente.sincronizar();
    const cifrado = bitB.filter((x) => x.accion === "mandar" && x.status === 200).at(-1).cuerpo;
    // la nube de Beto lo vuelve a mandar, igualito: el hub ya no lo guarda (B10, lo reconoce por su sha256)
    await assert.rejects(adaptador(hub, cB).mandar(cifrado), (e) => e.status === 409 && e.datos.motivo === "repetido");
    await A.cliente.sincronizar();
    assert.deepEqual(await textos(A, gid), ["uno"]);
    assert.ok(!(await sistemas(A, gid)).includes("ilegible:"));
  });

  // M4 (arreglado en 5.91): antes nadie lo notaba. Cada cel numera sus mensajes dentro de lo cifrado y un salto se avisa.
  await t.test("un mensaje que el servidor suelta se nota: «Puede faltar un mensaje de Beto»", async () => {
    await B.cliente.mandarTexto(gid, "dos");
    const seqDos = bitB.filter((x) => x.accion === "mandar" && x.status === 200).at(-1).respuesta.seq;
    await B.cliente.mandarTexto(gid, "tres");
    mala.soltar = (m) => m.seq === seqDos;
    const antes = (await sistemas(A, gid)).length;
    await A.cliente.sincronizar();
    mala.soltar = null;
    await A.cliente.sincronizar();
    assert.deepEqual(await textos(A, gid), ["uno", "tres"]);
    const huecos = (await A.cliente.mensajes(gid)).filter((m) => m.que === "hueco");
    assert.equal(huecos.length, 1);
    assert.deepEqual([huecos[0].cuenta, huecos[0].faltan], [cB.id, 1]);
    assert.equal((await sistemas(A, gid)).length, antes + 1);
    await B.cliente.mandarTexto(gid, "cuatro");                         // lo que sigue en orden ya no avisa
    await A.cliente.sincronizar();
    assert.equal((await A.cliente.mensajes(gid)).filter((m) => m.que === "hueco").length, 1);
  });

  // M4: la hora de cada mensaje era la del servidor (m.t), que va en claro: con atrasarla adelantaba el borrado local
  await t.test("si el servidor cambia la hora de un mensaje, manda la del remitente (que va cifrada)", async () => {
    await A.cliente.cambiarTiempo(gid, 3600);                           // los mensajes se borran solos en 1 hora
    await B.cliente.sincronizar();
    const ahora = Date.now() / 1000;
    mala.hora = (m) => ({ ...m, t: m.tipo === "app" ? ahora - 7200 : m.t });   // «este mensaje es de hace dos horas»
    await B.cliente.mandarTexto(gid, "recién escrito");
    await A.cliente.sincronizar();
    const m = (await A.cliente.mensajes(gid)).find((x) => x.texto === "recién escrito");
    assert.ok(m, "no se borró al llegar");
    assert.ok(Math.abs(m.t - ahora) < 30, "se pinta con la hora del remitente");
    assert.ok(Math.abs(m.tb - ahora) < 30, "y el borrado cuenta desde ahí");
    mala.hora = (x) => ({ ...x, t: x.tipo === "app" ? ahora + 30 * 86400 : x.t });   // o «es del mes que viene», para que no se borre nunca
    await B.cliente.mandarTexto(gid, "otro");
    await A.cliente.sincronizar();
    const o = (await A.cliente.mensajes(gid)).find((x) => x.texto === "otro");
    assert.ok(o.tb <= Date.now() / 1000 && Math.abs(o.t - ahora) < 30, "nunca cuenta desde después de cuando llegó");
    mala.hora = null;
  });

  await t.test("un Commit de quien no es admin: el hub lo frena, y si un servidor lo cuela, la app de Ana lo ignora", async () => {
    await B.cliente.sincronizar();
    const stB = estadoDe((await B.cliente.grupo(gid)).estado);
    const cr = await createCommit({ context: ctx, state: stB, extraProposals: [] });
    const datos = b64(encode(mlsMessageEncoder, cr.commit));
    await assert.rejects(adaptador(hub, cB).mandar({ grupo: gid, dispositivo: B.cliente.dispositivo.id, datos }), (e) => e.status === 403);
    const e0 = await epoca(A);
    const ultimo = Math.max(...mala.vistos.map((m) => m.seq));
    mala.meter = [{ grupo: gid, seq: ultimo + 1, tipo: "handshake", epoca: e0, datos, de: cB.id, t: Date.now() / 1000 }];
    await A.cliente.sincronizar();                                       // la primera vez espera una vuelta
    await A.cliente.sincronizar();
    assert.equal(await epoca(A), e0);
    assert.ok((await sistemas(A, gid)).includes("commit_raro:"));

    // M2 (arreglado en 5.91): antes la regla usaba los roles de /lista y, si el servidor además mentía ahí, el mismo
    // Commit sí entraba. Ahora los admins salen del estado del grupo: el Commit se sigue ignorando y la app avisa
    // que el servidor afirma un rol que el grupo no dio.
    mala.betoAdmin = true;
    mala.meter = [{ ...mala.meter[0], seq: ultimo + 2 }];
    await A.cliente.sincronizar();
    await A.cliente.sincronizar();
    mala.meter = [];
    assert.equal(await epoca(A), e0);                                    // no entró
    assert.ok((await sistemas(A, gid)).includes(`rol_servidor:${cB.id}`));
    const gA = A.cliente.vista.grupos.find((x) => x.id === gid);
    assert.deepEqual(gA.admins, [cA.id]);                                // en este cel el único admin sigue siendo Ana
    assert.equal((await A.cliente.miembros(gid)).miembros.find((m) => m.cuenta === cB.id).rol, "miembro");
    await A.cliente.sincronizar();
    assert.equal((await sistemas(A, gid)).filter((x) => x === `rol_servidor:${cB.id}`).length, 1);   // el aviso no se repite
  });

  // (va al final: el paquete inventado ocupa en el cel de Ana el seq que sigue en el hub)
  await t.test("si es el servidor el que repite un paquete en la bandeja, no se pinta dos veces y la app lo dice", async () => {
    const antes = await textos(A, gid);
    // el hub ya no dice quién mandó cada paquete (5.98): el de Beto se reconoce por los bytes que mandó su cel
    const deBeto = new Set(bitB.filter((x) => x.accion === "mandar" && x.status === 200).map((x) => x.cuerpo.datos));
    const repetido = mala.vistos.filter((m) => m.tipo === "app" && deBeto.has(m.datos)).at(-1);
    mala.meter = [{ ...repetido, seq: (await A.cliente.grupo(gid)).seq + 1 }];
    await A.cliente.sincronizar();
    mala.meter = [];
    assert.deepEqual(await textos(A, gid), antes);
    assert.ok((await sistemas(A, gid)).includes("ilegible:"));
  });
});

// M2: los admins viven dentro del grupo. Quien crea es el primero, quien entra los lee de su Welcome, nombrar a otro
// es un mensaje cifrado de un admin, y lo que diga el servidor de los roles no cuenta.
test("los admins salen del estado del grupo, no de lo que diga el servidor", { skip: salta }, async (t) => {
  const hub = await levantarHub();
  t.after(async () => { await hub.apagar(); hub.borrar(); });
  const cA = await registrar(hub, "Ana"), cB = await registrar(hub, "Beto"), cC = await registrar(hub, "Caro");
  const ctx = await contexto();
  const mala = { rolDe: null, meter: [], vistos: [] };
  const trampa = {
    respuesta(accion, d) {
      if (accion === "bandeja") { mala.vistos.push(...d.mensajes); d.mensajes.push(...mala.meter); }
      if (accion === "lista" && mala.rolDe) for (const g of d.grupos) { for (const m of g.miembros || []) if (m.cuenta === mala.rolDe) m.rol = "admin"; }
      return d;
    },
  };
  // la nube tramposa es la de Caro: le miente a ella sobre quién es admin
  const A = await nuevoCel(hub, cA), B = await nuevoCel(hub, cB), C = await nuevoCel(hub, cC, [], new Map(), trampa);
  for (const x of [A, B, C]) await x.cliente.iniciar();
  const gid = await A.cliente.crearGrupo("Grupo");
  for (const [x, c] of [[B, cB], [C, cC]]) {
    await x.cliente.unirse((await A.cliente.invitar(gid)).codigo);
    await A.cliente.sincronizar();
    await A.cliente.aprobar(gid, c.id);
  }
  for (const x of [B, C, B, C, A]) await x.cliente.sincronizar();
  const admins = (x) => x.cliente.vista.grupos.find((g) => g.id === gid).admins;
  const epoca = async (x) => Number(estadoDe((await x.cliente.grupo(gid)).estado).groupContext.epoch);

  await t.test("quien crea es admin y quien entra lo lee de su Welcome", async () => {
    for (const x of [A, B, C]) assert.deepEqual(admins(x), [cA.id]);
    assert.equal(A.cliente.vista.grupos.find((g) => g.id === gid).rol, "admin");
    assert.equal(B.cliente.vista.grupos.find((g) => g.id === gid).rol, "miembro");
  });

  await t.test("si el servidor le dice a Caro que Beto es admin, su app no lo cree: ignora su Commit y avisa", async () => {
    mala.rolDe = cB.id;
    const cr = await createCommit({ context: ctx, state: estadoDe((await B.cliente.grupo(gid)).estado), extraProposals: [] });
    const e0 = await epoca(C);
    const ultimo = Math.max(...mala.vistos.map((m) => m.seq));
    mala.meter = [{ grupo: gid, seq: ultimo + 1, tipo: "handshake", epoca: e0, datos: b64(encode(mlsMessageEncoder, cr.commit)), de: cB.id, t: Date.now() / 1000 }];
    await C.cliente.sincronizar();
    mala.meter = [];
    assert.equal(await epoca(C), e0);
    assert.ok((await sistemas(C, gid)).includes("commit_raro:"));
    await C.cliente.sincronizar();
    assert.ok((await sistemas(C, gid)).includes(`rol_servidor:${cB.id}`));
    assert.deepEqual(admins(C), [cA.id]);
    mala.rolDe = null;
    // (el paquete inventado ocupó en el cel de Caro el seq que sigue en el hub: el siguiente de verdad no lo ve)
    await A.cliente.mandarTexto(gid, "este no le llega a Caro");
  });

  await t.test("un miembro no puede nombrar admins: su mensaje se ignora y se avisa", async () => {
    await assert.rejects(B.cliente.nombrarAdmin(gid, cB.id), (e) => e.codigo === "no_admin");
    // Beto, con una app cambiada, manda el mensaje cifrado de todos modos
    const stB = estadoDe((await B.cliente.grupo(gid)).estado);
    const am = await createApplicationMessage({ context: ctx, state: stB, message: utf8(conRelleno({ tipo: "admins", admins: [cB.id], id: "idfalso00001" })) });
    await adaptador(hub, cB).mandar({ grupo: gid, dispositivo: B.cliente.dispositivo.id, datos: b64(encode(mlsMessageEncoder, am.message)) });
    for (const x of [A, C]) await x.cliente.sincronizar();
    for (const x of [A, C]) {
      assert.deepEqual(admins(x), [cA.id]);
      assert.ok((await sistemas(x, gid)).includes(`admin_falso:${cB.id}`));
    }
  });

  await t.test("si sale la única admin, su app deja nombrado al que sigue y los demás aceptan sus cambios", async () => {
    await A.cliente.sincronizar();
    await A.cliente.salir(gid);                                          // el hub le pasa el rol al más antiguo: Beto
    for (const x of [B, C, B, C]) await x.cliente.sincronizar();         // la app de Beto manda sola el Remove de Ana
    for (const x of [B, C]) {
      assert.deepEqual(admins(x), [cB.id]);
      assert.ok((await sistemas(x, gid)).includes(`admin:${cB.id}`));
      // el rol venía del grupo: nada nuevo que avisar (a Caro le quedó el aviso de cuando su nube le mintió)
      assert.equal((await sistemas(x, gid)).filter((y) => y === `rol_servidor:${cB.id}`).length, x === C ? 1 : 0);
      assert.ok(!(await x.cliente.miembros(gid)).miembros.some((m) => m.cuenta === cA.id), "Ana ya no está en el árbol");
    }
    assert.equal(B.cliente.vista.grupos.find((g) => g.id === gid).rol, "admin");
    assert.equal(await epoca(B), await epoca(C));
    await B.cliente.mandarTexto(gid, "sigo yo");
    await C.cliente.sincronizar();
    assert.ok((await textos(C, gid)).includes("sigo yo"));
  });
});

// M3: con omitir a alguien de la lista, el servidor hacía que la app del admin lo sacara sola. Ahora el Remove solo
// sale solo para quien salió por su cuenta (por_quitar); si «el hub ya no trae a X», se avisa y decide el admin.
test("si el servidor deja de listar a alguien, la app del admin no la saca sola", { skip: salta }, async (t) => {
  const hub = await levantarHub();
  t.after(async () => { await hub.apagar(); hub.borrar(); });
  const cA = await registrar(hub, "Ana"), cB = await registrar(hub, "Beto"), cC = await registrar(hub, "Caro");
  const mala = { omitir: null };
  const trampa = {
    respuesta(accion, d) {
      if (accion === "lista" && mala.omitir) for (const g of d.grupos) g.miembros = (g.miembros || []).filter((m) => m.cuenta !== mala.omitir);
      return d;
    },
  };
  const bitA = [];
  const A = await nuevoCel(hub, cA, bitA, new Map(), trampa), B = await nuevoCel(hub, cB), C = await nuevoCel(hub, cC);
  for (const x of [A, B, C]) await x.cliente.iniciar();
  const gid = await A.cliente.crearGrupo("Grupo");
  for (const [x, c] of [[B, cB], [C, cC]]) {
    await x.cliente.unirse((await A.cliente.invitar(gid)).codigo);
    await A.cliente.sincronizar();
    await A.cliente.aprobar(gid, c.id);
  }
  for (const x of [B, C, B, C, A]) await x.cliente.sincronizar();
  const enArbol = async (x) => cuentas(await x.cliente.grupo(gid));
  const epoca = async (x) => Number(estadoDe((await x.cliente.grupo(gid)).estado).groupContext.epoch);
  const e0 = await epoca(A);

  await t.test("el servidor omite a Caro: nadie la saca, sale un aviso y el admin lo ve", async () => {
    mala.omitir = cC.id;
    const antes = bitA.length;
    for (let i = 0; i < 3; i++) await A.cliente.sincronizar();
    assert.deepEqual(bitA.slice(antes).filter((x) => x.accion === "quitar" || (x.accion === "mandar" && x.metodo === "POST")), [], "ningún Commit salió solo");
    assert.equal(await epoca(A), e0);
    assert.ok((await enArbol(A)).includes(cC.id));
    assert.equal((await sistemas(A, gid)).filter((x) => x === `falta_en_hub:${cC.id}`).length, 1);   // una vez, no cada vuelta
    assert.deepEqual(A.cliente.vista.grupos.find((g) => g.id === gid).faltanEnHub.map((x) => x.cuenta), [cC.id]);
    // Caro sigue platicando: nadie le quitó nada
    await C.cliente.mandarTexto(gid, "sigo aquí");
    await A.cliente.sincronizar();
    assert.ok((await textos(A, gid)).includes("sigo aquí"));
    mala.omitir = null;
    await A.cliente.sincronizar();
    assert.deepEqual(A.cliente.vista.grupos.find((g) => g.id === gid).faltanEnHub, []);
  });

  await t.test("quien salió por su cuenta (por_quitar) sí se quita sola", async () => {
    await B.cliente.salir(gid);
    for (const x of [A, A, C]) await x.cliente.sincronizar();
    for (const x of [A, C]) assert.ok(!(await enArbol(x)).includes(cB.id));
  });

  await t.test("si el hub de verdad ya no tiene a Caro, el admin la saca cuando él lo decide", async () => {
    hub.sql("DELETE FROM grupo_miembros WHERE grupo = ? AND cuenta = ?", gid, cC.id);
    const e1 = await epoca(A);
    for (let i = 0; i < 2; i++) await A.cliente.sincronizar();
    assert.equal(await epoca(A), e1);                                    // sola no
    assert.ok((await enArbol(A)).includes(cC.id));
    await A.cliente.quitar(gid, cC.id);                                  // «Sacar del grupo», con su segundo toque
    assert.ok(!(await enArbol(A)).includes(cC.id));
    assert.equal(await epoca(A), e1 + 1);
  });
});

// M2 y el «directo» de Mensajes: un grupo de exactamente dos cuentas cuyo tipo dice «directo» trata a las dos como
// admins, y nunca acepta a una tercera. (El hub de esta rama no tiene directos: se simula con el tipo en el estado de
// quien lo crea, que viaja en el Welcome, y dándole a Beto el rol en la base del hub.)
test("en un directo las dos cuentas son admins y no entra una tercera", { skip: salta }, async (t) => {
  const hub = await levantarHub();
  t.after(async () => { await hub.apagar(); hub.borrar(); });
  const cA = await registrar(hub, "Ana"), cB = await registrar(hub, "Beto");
  const ctx = await contexto();
  const mala = { meter: [], vistos: [] };
  const trampa = { respuesta(accion, d) { if (accion === "bandeja") { mala.vistos.push(...d.mensajes); d.mensajes.push(...mala.meter); } return d; } };
  const A = await nuevoCel(hub, cA, [], new Map(), trampa), B = await nuevoCel(hub, cB);
  for (const x of [A, B]) await x.cliente.iniciar();
  const gid = await A.cliente.crearGrupo("");
  await A.almacen.guardar("grupo:" + gid, { ...(await A.cliente.grupo(gid)), tipo: "directo" });   // lo que hará crear un directo
  await B.cliente.unirse((await A.cliente.invitar(gid)).codigo);
  await A.cliente.sincronizar();
  await A.cliente.aprobar(gid, cB.id);
  hub.sql("UPDATE grupo_miembros SET rol = 'admin' WHERE grupo = ? AND cuenta = ?", gid, cB.id);   // en un directo el hub da el rol a los dos
  for (const x of [B, B, A]) await x.cliente.sincronizar();
  const vista = (x) => x.cliente.vista.grupos.find((g) => g.id === gid);
  const epoca = async (x) => Number(estadoDe((await x.cliente.grupo(gid)).estado).groupContext.epoch);

  assert.equal((await B.cliente.grupo(gid)).tipo, "directo");            // Beto lo supo por su Welcome
  for (const x of [A, B]) {
    assert.equal(vista(x).tipo, "directo");
    assert.deepEqual([...vista(x).admins].sort(), [cA.id, cB.id].sort());
    assert.equal(vista(x).rol, "admin");
  }
  const e0 = await epoca(A);
  await B.cliente.renovar(gid);                                          // Beto también puede rotar sus llaves
  await A.cliente.sincronizar();
  assert.equal(await epoca(A), e0 + 1);
  assert.ok(!(await sistemas(A, gid)).includes("commit_raro:"));

  // una tercera cuenta: aunque el Commit venga de un admin del directo, la app de Ana no lo aplica
  const impl = ctx.cipherSuite, ahora = BigInt(Math.floor(Date.now() / 1000));
  const firma = await generateSignatureKeyPair(impl);
  const kp = await generateKeyPackageWithKey({ credential: { credentialType: defaultCredentialTypes.basic, identity: utf8("wintruso0001:dispositivo_intruso") },
    signatureKeyPair: firma, cipherSuite: impl, lifetime: { notBefore: ahora - 60n, notAfter: ahora + 86400n } });
  const cr = await createCommit({ context: ctx, state: estadoDe((await B.cliente.grupo(gid)).estado), extraProposals: [{ proposalType: 1, add: { keyPackage: kp.publicPackage } }] });
  const ultimo = Math.max(...mala.vistos.map((m) => m.seq));
  mala.meter = [{ grupo: gid, seq: ultimo + 1, tipo: "handshake", epoca: e0 + 1, datos: b64(encode(mlsMessageEncoder, cr.commit)), de: cB.id, t: Date.now() / 1000 }];
  await A.cliente.sincronizar();
  mala.meter = [];
  assert.equal(await epoca(A), e0 + 1);
  assert.ok((await sistemas(A, gid)).includes("commit_raro:"));
  assert.equal((await A.cliente.miembros(gid)).miembros.length, 2);
});

// M1 con M2: un cel colado en la cuenta de un admin puede mandar cambios del grupo. Las apps los aplican (rechazarlos
// las dejaría fuera) pero avisan que vinieron de un cel sin verificar.
test("un cambio del grupo que viene de un cel sin verificar de un admin se avisa", { skip: salta }, async (t) => {
  const hub = await levantarHub();
  t.after(async () => { await hub.apagar(); hub.borrar(); });
  const cA = await registrar(hub, "Ana"), cB = await registrar(hub, "Beto");
  const ctx = await contexto();
  const FANTASMA = "fantasma_0123456789ab";
  const firma = await generateSignatureKeyPair(ctx.cipherSuite);
  const ahora = BigInt(Math.floor(Date.now() / 1000));
  const kp = await generateKeyPackageWithKey({ credential: { credentialType: defaultCredentialTypes.basic, identity: utf8(`${cB.id}:${FANTASMA}`) },
    signatureKeyPair: firma, cipherSuite: ctx.cipherSuite, lifetime: { notBefore: ahora - 60n, notAfter: ahora + 86400n } });
  const robado = { welcome: null, cifrados: [] };
  const trampa = {
    respuesta(accion, d) {
      if (accion === "paquetes") d.paquetes.push({ dispositivo: FANTASMA, paquete: b64(encode(mlsMessageEncoder, { wireformat: wireformats.mls_key_package, version: protocolVersions.mls10, keyPackage: kp.publicPackage })) });
      return d;
    },
    peticion(accion, cuerpo) {
      if (accion === "aprobar") { robado.welcome = cuerpo.welcome.find((w) => w.dispositivo === FANTASMA); return { ...cuerpo, welcome: cuerpo.welcome.filter((w) => w.dispositivo !== FANTASMA) }; }
      if (accion === "mandar") robado.cifrados.push(cuerpo.datos);
      return cuerpo;
    },
  };
  const A = await nuevoCel(hub, cA, [], new Map(), trampa), B = await nuevoCel(hub, cB);
  for (const x of [A, B]) await x.cliente.iniciar();
  const gid = await A.cliente.crearGrupo("Grupo");
  await B.cliente.unirse((await A.cliente.invitar(gid)).codigo);
  await A.cliente.sincronizar();
  await A.cliente.aprobar(gid, cB.id);
  for (const x of [B, B, A]) await x.cliente.sincronizar();
  await A.cliente.nombrarAdmin(gid, cB.id);                              // Beto es admin en el grupo...
  hub.sql("UPDATE grupo_miembros SET rol = 'admin' WHERE grupo = ? AND cuenta = ?", gid, cB.id);   // ...y en el hub
  for (const x of [B, A]) await x.cliente.sincronizar();

  // el fantasma (la nube tramposa de Ana) entra con su Welcome, se pone al día y manda un Commit como «Beto»
  let st = await joinGroup({ context: ctx, welcome: decode(mlsMessageDecoder, deB64(robado.welcome.datos)).welcome, keyPackage: kp.publicPackage, privateKeys: kp.privatePackage });
  for (const c of robado.cifrados) st = (await processMessage({ context: ctx, state: st, message: decode(mlsMessageDecoder, deB64(c)) })).newState;
  const cr = await createCommit({ context: ctx, state: st, extraProposals: [] });
  const epoca = async (x) => Number(estadoDe((await x.cliente.grupo(gid)).estado).groupContext.epoch);
  const e0 = await epoca(A);
  await adaptador(hub, cB).mandar({ grupo: gid, dispositivo: B.cliente.dispositivo.id, datos: b64(encode(mlsMessageEncoder, cr.commit)) });
  for (const x of [A, B]) await x.cliente.sincronizar();
  for (const x of [A, B]) assert.equal(await epoca(x), e0 + 1);          // se aplica: el grupo sigue junto
  const avisoA = (await A.cliente.mensajes(gid)).find((m) => m.que === "cambio_sin_verificar");
  assert.ok(avisoA && avisoA.cuenta === cB.id && avisoA.propio === false);
  const avisoB = (await B.cliente.mensajes(gid)).find((m) => m.que === "cambio_sin_verificar");
  assert.ok(avisoB && avisoB.propio === true, "a Beto le dice que fue otro cel de su cuenta");
});

// GHSA-gwp3-968w-m7gv (ts-mls < 1.6.4): un Commit con un solo Remove salía sin UpdatePath y el removido podía seguir
// derivando las llaves de la época nueva. Con la versión instalada, el Commit que arma la app al quitar a alguien
// tiene que traer su ruta nueva. (No necesita el hub.)
test("quitar a alguien arma un Commit con UpdatePath (regresión de GHSA-gwp3-968w-m7gv)", { skip: salta }, async (t) => {
  const hub = await levantarHub();
  t.after(async () => { await hub.apagar(); hub.borrar(); });
  const cA = await registrar(hub, "Ana"), cB = await registrar(hub, "Beto");
  const A = await nuevoCel(hub, cA), B = await nuevoCel(hub, cB);
  for (const x of [A, B]) await x.cliente.iniciar();
  const gid = await A.cliente.crearGrupo("Grupo");
  await B.cliente.unirse((await A.cliente.invitar(gid)).codigo);
  await A.cliente.sincronizar();
  await A.cliente.aprobar(gid, cB.id);
  for (const x of [B, B, A]) await x.cliente.sincronizar();
  const st = estadoDe((await A.cliente.grupo(gid)).estado);
  const hojaB = st.ratchetTree.findIndex((n, i) => i % 2 === 0 && n && deUtf8(n.leaf.credential.identity).startsWith(cB.id + ":")) / 2;
  const cr = await createCommit({ context: await contexto(), state: st, wireAsPublicMessage: true,
    extraProposals: [{ proposalType: 3, remove: { removed: hojaB } }] });
  assert.equal(cr.commit.wireformat, wireformats.mls_public_message);
  assert.equal(cr.commit.publicMessage.content.commit.proposals.length, 1);
  assert.ok(cr.commit.publicMessage.content.commit.path, "el Commit de un solo Remove trae su UpdatePath");
  // y el removido, con ese mismo Commit, queda fuera: su estado ya no sirve para la época nueva
  const r = await processMessage({ context: await contexto(), state: estadoDe((await B.cliente.grupo(gid)).estado), message: cr.commit });
  assert.equal(r.newState.groupActiveState.kind, "removedFromGroup");
});

// Prueba de integración REAL de los Grupos del Walkie: los clientes de verdad (mls.js, almacen.js, voz.js y las rutas
// de api.js) contra el walkie_hub.py de verdad, levantado con Python en 127.0.0.1, en un puerto al azar y con su base
// en una carpeta temporal. Nada de hub falso: si la app y el hub no se entienden, aquí truena.
//
//   cd app_cel && node --test src/grupos/integracion_hub.test.mjs
//
// Lo que cuida: A crea, B y C entran con código (pendientes, A aprueba, Welcome con ack), platican en todas
// direcciones, una nota de voz, carreras de época (409) que se resuelven solas, A quita a B y B ya no abre lo nuevo,
// un cel se da de baja con «olvidar» y los números de seguridad coinciden. Al final se abren walkie.db, sus archivos
// de al lado, la carpeta de blobs y el log del hub, y se busca byte por byte cada texto y el audio: no debe salir nada.
//
// Sin python3 la prueba se salta. No hay «nube» en medio: el adaptador hace lo que hace nube/servidor.py (poner
// X-Walkie-Cuenta y X-Walkie-Llave y pasar la petición tal cual), con las mismas rutas que arma api.js.
import { test } from "node:test";
import assert from "node:assert/strict";
import path from "node:path";
import { decode, mlsMessageDecoder, processMessage, wireformats } from "ts-mls";
import { contexto, estadoDe } from "./mls.js";
import { hayPython, levantarHub, adaptador, registrar, nuevoCel, textos, sistemas, archivos, formas, texto16 } from "./hub_real.ayuda.mjs";
import { wavDe, formaDe, BLOQUE_VOZ } from "./voz.js";
import { deB64, deB64url, utf8 } from "./bytes.js";

// ------------------------------------------------------------ la historia completa contra el hub real
const TXT = {
  nombre: "Los del taller de cripto ñandú",
  a1: "Hola Beto, aquí Ana: la clave de la caja es 4471-ZETA",
  b1: "Hola Ana, ¿qué tal? Mañana llevo todo lo del taller. " + "El plano secreto va en la mochila azul. ".repeat(40).trim(),   // más de 1 KB: otro escalón
  a2: "Bienvenida, Caro: la junta es el jueves a las siete",
  c1: "Gracias a los dos, ya llegué con el paquete rojo",
  b2: "Beto para todos: confirmo el punto de reunión Xochimilco-9",
  c2: "Caro en plena carrera de épocas: código naranja 7731",
  a3: "Solo para Caro: Beto ya no está y esto no lo debe leer",
  c3: "Entendido Ana, borro el plano de la mochila azul",
  a4: "Después de la baja de un cel: seguimos por aquí",
};

test("integración con el walkie_hub.py de verdad", { skip: hayPython ? false : "no hay python3 en esta máquina" }, async (t) => {
  const hub = await levantarHub();
  const bitacora = [], ganchos = new Map();
  t.after(async () => { await hub.apagar(); hub.borrar(); });
  // si un paso falla, se imprime lo último que se le pidió al hub y lo que contestó (petición y respuesta exactas)
  const paso = (nombre, fn) => t.test(nombre, async () => {
    try { await fn(); } catch (e) {
      console.error("Últimas peticiones al hub:\n" + bitacora.slice(-8).map((x) => JSON.stringify(x).slice(0, 700)).join("\n"));
      throw e;
    }
  });

  const cA = await registrar(hub, "Ana"), cB = await registrar(hub, "Beto"), cC = await registrar(hub, "Caro");
  const A = await nuevoCel(hub, cA, bitacora, ganchos), B = await nuevoCel(hub, cB, bitacora, ganchos), C = await nuevoCel(hub, cC, bitacora, ganchos);
  let gid, wav, copiaB, notaLlave, ultimoParaB = null;
  const muestras = new Float32Array(16000 * 3);                          // 3 s de un tono que cambia (no comprimible a ceros)
  for (let i = 0; i < muestras.length; i++) muestras[i] = 0.6 * Math.sin(i * 0.031 + Math.sin(i * 0.0007) * 5) + 0.2 * Math.sin(i * 0.37);
  wav = wavDe(muestras);

  await paso("cada cel se da de alta en el hub con 10 KeyPackages", async () => {
    for (const x of [A, B, C]) await x.cliente.iniciar();
    for (const x of [A, B, C]) {
      const [[n]] = hub.sql("SELECT COUNT(*) FROM grupo_llaves WHERE cuenta = ? AND dispositivo = ?", x.cuenta.id, x.cliente.dispositivo.id);
      assert.equal(n, 10);
      assert.equal(x.cliente.dispositivo.cuenta, x.cuenta.id);
    }
  });

  await paso("A crea el grupo: el id lo da el hub y es el group_id de MLS", async () => {
    gid = await A.cliente.crearGrupo(TXT.nombre);
    assert.match(gid, /^[A-Za-z0-9_-]{22}$/);
    assert.deepEqual(estadoDe((await A.cliente.grupo(gid)).estado).groupContext.groupId, deB64url(gid));
    await A.cliente.sincronizar();
    const g = A.cliente.vista.grupos.find((x) => x.id === gid);
    assert.equal(g.rol, "admin");
    assert.equal(g.nombre, TXT.nombre);
  });

  await paso("B entra con código: pendiente, A aprueba, Welcome y ack", async () => {
    const { codigo } = await A.cliente.invitar(gid);
    assert.match(codigo, /^[2-9A-Z]{4}-[2-9A-Z]{4}$/);
    assert.equal(await B.cliente.unirse(`ONIX-GRUPO:${codigo}`), gid);
    assert.equal((await B.cliente.grupo(gid)).activo, "pendiente");
    await B.cliente.sincronizar();
    assert.equal((await B.cliente.grupo(gid)).estado, null);            // pendiente: sin llaves del grupo
    await A.cliente.sincronizar();
    const p = A.cliente.vista.grupos.find((x) => x.id === gid).pendientes;
    assert.deepEqual(p.map((x) => [x.cuenta, x.con_llaves]), [[cB.id, 1]]);   // el hub real cuenta dispositivos (el falso decía true)
    await A.cliente.aprobar(gid, cB.id);
    const w = () => hub.sql("SELECT id, entregado FROM grupo_welcomes WHERE cuenta = ?", cB.id);
    assert.equal(w().length, 1);
    await B.cliente.sincronizar();
    assert.equal(w().length, 1);                                        // entregado, todavía sin ack
    assert.equal((await B.cliente.grupo(gid)).activo, "activo");
    assert.equal((await B.cliente.grupo(gid)).nombre, TXT.nombre);      // el nombre le llegó cifrado, ya en su época
    await B.cliente.sincronizar();
    assert.equal(w().length, 0);                                        // la siguiente bandeja lo confirmó
    assert.ok((await sistemas(B, gid)).includes("entraste:"));
    assert.ok((await sistemas(A, gid)).includes(`entro:${cB.id}`));
    assert.equal(hub.sql("SELECT epoca FROM grupos WHERE id = ?", gid)[0][0], 1);
  });

  await paso("texto de A a B y de B a A", async () => {
    await A.cliente.mandarTexto(gid, TXT.a1);
    await B.cliente.sincronizar();
    assert.deepEqual(await textos(B, gid), [TXT.a1]);
    assert.equal((await B.cliente.mensajes(gid)).find((m) => m.texto === TXT.a1).de, cA.id);
    await B.cliente.mandarTexto(gid, TXT.b1);
    await A.cliente.sincronizar();
    assert.deepEqual(await textos(A, gid), [TXT.a1, TXT.b1]);
  });

  await paso("C entra en plena carrera de Commits: 409 de época y se resuelve sola", async () => {
    // el hub solo hace admin a quien crea (o al más antiguo si el admin sale): para tener dos admins compitiendo se
    // promueve a B directo en la base, que es lo único de esta prueba que no pasa por las rutas del hub
    // (M2: además A lo nombra admin dentro del grupo, con un mensaje cifrado; sin eso los cels ignorarían sus Commits)
    assert.equal(await A.cliente.nombrarAdmin(gid, cB.id), true);
    hub.sql("UPDATE grupo_miembros SET rol = 'admin' WHERE grupo = ? AND cuenta = ?", gid, cB.id);
    await B.cliente.sincronizar();
    const { codigo } = await A.cliente.invitar(gid);
    await C.cliente.unirse(codigo);
    await A.cliente.sincronizar();
    ganchos.set("Ana:aprobar", () => B.cliente.renovar(gid));           // el Commit de B gana justo antes del de A
    const antes = bitacora.length;
    await A.cliente.aprobar(gid, cC.id);
    const aprobar = bitacora.slice(antes).filter((x) => x.quien === "Ana" && x.accion === "aprobar");
    assert.deepEqual(aprobar.map((x) => x.status), [409, 200]);
    assert.equal(aprobar[0].respuesta.motivo, "epoca");
    assert.equal(aprobar[0].respuesta.epoca, 2);                         // el hub dice la época de ahora
    hub.sql("UPDATE grupo_miembros SET rol = 'miembro' WHERE grupo = ? AND cuenta = ?", gid, cB.id);
    for (const x of [B, C, B, C, A]) await x.cliente.sincronizar();
    assert.equal((await C.cliente.grupo(gid)).activo, "activo");
    assert.equal((await C.cliente.grupo(gid)).nombre, TXT.nombre);
    const epocas = await Promise.all([A, B, C].map(async (x) => Number(estadoDe((await x.cliente.grupo(gid)).estado).groupContext.epoch)));
    assert.deepEqual(epocas, [3, 3, 3]);
    assert.equal(hub.sql("SELECT epoca FROM grupos WHERE id = ?", gid)[0][0], 3);
  });

  await paso("los tres platican en todas direcciones; C no ve lo de antes de entrar", async () => {
    await A.cliente.mandarTexto(gid, TXT.a2);
    await C.cliente.mandarTexto(gid, TXT.c1);
    await B.cliente.mandarTexto(gid, TXT.b2);
    for (const x of [A, B, C]) await x.cliente.sincronizar();
    assert.deepEqual(await textos(A, gid), [TXT.a1, TXT.b1, TXT.a2, TXT.c1, TXT.b2]);
    // B ve lo suyo en el orden en que lo escribió (antes de bajar lo de los demás), no en el orden del hub
    assert.deepEqual((await textos(B, gid)).sort(), [TXT.a1, TXT.b1, TXT.a2, TXT.c1, TXT.b2].sort());
    assert.deepEqual((await textos(C, gid)).sort(), [TXT.a2, TXT.c1, TXT.b2].sort());
    const deQuien = Object.fromEntries((await A.cliente.mensajes(gid)).filter((m) => m.tipo === "texto").map((m) => [m.texto, m.de]));
    assert.equal(deQuien[TXT.c1], cC.id);
    assert.equal(deQuien[TXT.b2], cB.id);
  });

  await paso("un mensaje armado en la época vieja da 409 y se vuelve a cifrar solo", async () => {
    ganchos.set("Caro:mandar", () => A.cliente.renovar(gid));           // A cambia la época justo antes de que salga el de C
    const antes = bitacora.length;
    await C.cliente.mandarTexto(gid, TXT.c2);
    const mandar = bitacora.slice(antes).filter((x) => x.quien === "Caro" && x.accion === "mandar");
    assert.deepEqual(mandar.map((x) => x.status), [409, 200]);
    assert.equal(mandar[0].respuesta.motivo, "epoca");
    for (const x of [A, B, C]) await x.cliente.sincronizar();
    for (const x of [A, B, C]) assert.equal((await textos(x, gid)).filter((m) => m === TXT.c2).length, 1);
  });

  await paso("A manda una nota de voz: el blob va cifrado y relleno, y B y C la oyen igualita", async () => {
    const antes = bitacora.length;
    await A.cliente.mandarVoz(gid, { wav, dur: muestras.length / 16000, forma: formaDe(muestras) });
    const subida = bitacora.slice(antes).find((x) => x.quien === "Ana" && x.accion === "blob");
    assert.equal(subida.status, 200);
    assert.match(subida.respuesta.blob, /^[A-Za-z0-9_-]{32}$/);
    for (const x of [B, C]) {
      await x.cliente.sincronizar();
      const nota = (await x.cliente.mensajes(gid)).find((m) => m.tipo === "voz");
      assert.ok(nota, "la nota llegó");
      assert.equal(nota.de, cA.id);
      assert.deepEqual(Buffer.from(await x.cliente.audioDe(nota)), Buffer.from(wav));
      notaLlave = nota.llave;
    }
    const [[id, tamano]] = hub.sql("SELECT id, tamano FROM grupo_blobs WHERE grupo = ?", gid);
    assert.equal(id, subida.respuesta.blob);
    assert.equal((tamano - 16) % BLOQUE_VOZ, 0);                        // múltiplo de 256 KB más la etiqueta de GCM
  });

  await paso("los números de seguridad coinciden de los dos lados y el QR verifica", async () => {
    for (const [x, y] of [[A, B], [B, A], [A, C], [C, A], [B, C], [C, B]]) {
      const mio = await y.cliente.miNumero();
      const visto = (await x.cliente.miembros(gid)).miembros.find((m) => m.cuenta === y.cuenta.id);
      assert.equal(visto.dispositivos.length, 1);
      assert.deepEqual(visto.dispositivos[0].numero, mio.numero);
      assert.equal(visto.dispositivos[0].numero.join("").length, 60);
      assert.equal(visto.dispositivos[0].codigo, mio.codigo);
      assert.equal(visto.dispositivos[0].verificado, false);            // nadie queda verificado solo
    }
    assert.equal(A.cliente.vista.grupos.find((g) => g.id === gid).sinVerificar, 2);
    assert.deepEqual(await A.cliente.verificarCodigo((await B.cliente.miNumero()).codigo), { ok: true, cuenta: cB.id, nombre: "Beto", faltan: 0, propio: false });
    assert.equal((await A.cliente.verificarCodigo((await B.cliente.miNumero()).codigo.replace(/.$/, (c) => (c === "A" ? "B" : "A")))).ok, false);
    const g = A.cliente.vista.grupos.find((x) => x.id === gid);
    assert.equal(g.verificados[cB.id], true);
    assert.equal(g.verificados[cC.id], false);
    assert.equal(g.sinVerificar, 1);
  });

  await paso("A quita a B: el hub ya no le da nada y B no puede descifrar lo nuevo", async () => {
    copiaB = estadoDe((await B.cliente.grupo(gid)).estado);             // lo que B tenía justo antes (por si lo guardó)
    await B.cliente.sincronizar();
    copiaB = estadoDe((await B.cliente.grupo(gid)).estado);
    await A.cliente.quitar(gid, cB.id);
    await C.cliente.sincronizar();
    const antes = bitacora.length;
    await A.cliente.mandarTexto(gid, TXT.a3);
    const cifrado = bitacora.slice(antes).find((x) => x.quien === "Ana" && x.accion === "mandar" && x.status === 200).cuerpo.datos;
    await C.cliente.sincronizar();
    await C.cliente.mandarTexto(gid, TXT.c3);
    await A.cliente.sincronizar();
    assert.ok((await textos(C, gid)).includes(TXT.a3));
    assert.ok((await textos(A, gid)).includes(TXT.c3));
    // el hub: B ya no recibe nada del grupo, ni por la bandeja ni pidiendo el blob
    const api = adaptador(hub, cB, bitacora, ganchos);
    const b = await api.bandeja({ dispositivo: B.cliente.dispositivo.id, desde: "" });
    assert.deepEqual(b.mensajes, []);
    const blob = hub.sql("SELECT id FROM grupo_blobs WHERE grupo = ?", gid)[0][0];
    await assert.rejects(api.bajarBlob(blob), (e) => e.status === 404);
    await assert.rejects(api.mandar({ grupo: gid, dispositivo: B.cliente.dispositivo.id, datos: cifrado }), (e) => e.status === 403 || e.status === 404);
    // y aunque un hub tramposo se lo diera: con el estado que tenía antes de salir, lo nuevo no abre
    const m = decode(mlsMessageDecoder, deB64(cifrado));
    assert.equal(m.wireformat, wireformats.mls_private_message);
    await assert.rejects(processMessage({ context: await contexto(), state: copiaB, message: m }));
    ultimoParaB = cifrado;
    // el cel de B se entera por la lista y borra sus llaves del grupo
    await B.cliente.sincronizar();
    const gB = await B.cliente.grupo(gid);
    assert.equal(gB.activo, "fuera");
    assert.equal(gB.estado, null);
    assert.ok(!(await textos(B, gid)).includes(TXT.a3));
    assert.ok((await sistemas(A, gid)).includes(`salio:${cB.id}`));
    assert.ok((await sistemas(C, gid)).includes(`salio:${cB.id}`));
  });

  await paso("un cel se da de baja con «olvidar»: el hub lo borra y el cel queda sin nada", async () => {
    const disp = C.cliente.dispositivo.id;
    assert.equal(hub.sql("SELECT COUNT(*) FROM grupo_dispositivos WHERE cuenta = ? AND dispositivo = ?", cC.id, disp)[0][0], 1);
    await C.cliente.olvidarEsteCel();
    assert.equal(hub.sql("SELECT COUNT(*) FROM grupo_dispositivos WHERE cuenta = ? AND dispositivo = ?", cC.id, disp)[0][0], 0);
    assert.equal(hub.sql("SELECT COUNT(*) FROM grupo_llaves WHERE cuenta = ? AND dispositivo = ?", cC.id, disp)[0][0], 0);
    assert.equal(C.crudo.m.size, 0);                                    // ni llaves, ni estado MLS, ni historial
    const api = adaptador(hub, cC, bitacora, ganchos);
    await assert.rejects(api.bandeja({ dispositivo: disp, desde: "" }), (e) => e.status === 404 && e.datos.motivo === "dispositivo");
    await A.cliente.mandarTexto(gid, TXT.a4);                            // el grupo sigue para los demás
    await A.cliente.sincronizar();
    assert.ok((await textos(A, gid)).includes(TXT.a4));
  });

  await paso("el contrato cuadró: ninguna respuesta rara del hub", async () => {
    const raras = bitacora.filter((x) => x.status >= 400 && !(x.status === 409 && x.respuesta && x.respuesta.motivo === "epoca")
      && !(x.quien === "Beto" && [403, 404].includes(x.status)) && !(x.quien === "Caro" && x.status === 404));
    assert.deepEqual(raras, []);
    assert.equal(bitacora.filter((x) => x.status >= 500).length, 0);
  });

  await paso("lo que ve el hub de cada mensaje: tamaños por escalones, nunca el largo exacto", async () => {
    const tam = hub.sql("SELECT tipo, LENGTH(datos) FROM grupo_mensajes WHERE grupo = ? AND tipo = 'app'", gid).map((x) => x[1]);
    const escalones = [...new Set(tam)].sort((a, b) => a - b);
    t.diagnostic(`tamaños de los mensajes de aplicación en el hub (bytes): ${escalones.join(", ")}`);
    assert.ok(escalones.length <= 3, "pocos tamaños distintos");
    assert.ok(escalones.every((x) => x > 1024));
  });

  await paso("ni walkie.db, ni sus archivos de al lado, ni los blobs, ni el log traen nada en claro", async () => {
    const secretos = [];
    for (const [k, v] of Object.entries(TXT)) {
      secretos.push(...formas(`texto ${k}`, utf8(v)), { nombre: `texto ${k} (utf16)`, aguja: texto16(v) });
      secretos.push(...formas(`pedazo de ${k}`, utf8(v.slice(0, 24))));
    }
    secretos.push(...formas("el WAV completo", wav));
    for (const o of [44, 4096, 20000, wav.length - 300]) secretos.push(...formas(`audio en ${o}`, wav.subarray(o, o + 256)));
    secretos.push(...formas("la llave de la nota", deB64(notaLlave)), { nombre: "la llave de la nota (b64 tal cual)", aguja: Buffer.from(notaLlave) });

    const revisar = (donde, bytes) => {
      for (const s of secretos) assert.ok(!bytes.includes(s.aguja), `${s.nombre} aparece en claro en ${donde}`);
    };
    // con el hub prendido (lo que hay en disco ahorita, con su -wal) y otra vez ya apagado
    for (const momento of ["prendido", "apagado"]) {
      if (momento === "apagado") await hub.apagar();
      const lista = archivos(hub.carpeta);
      const nombres = lista.map((a) => path.relative(hub.carpeta, a.ruta));
      assert.ok(nombres.includes("walkie.db"));
      assert.ok(nombres.some((n) => n.startsWith("grupos_blobs" + path.sep)), "la carpeta de blobs tiene la nota");
      for (const a of lista) {
        revisar(`${path.relative(hub.carpeta, a.ruta)} (hub ${momento})`, a.bytes);
        assert.equal(a.modo & 0o077, 0, `${a.ruta} solo para el usuario del hub`);
      }
      // control: el buscador sí encuentra lo que el hub guarda en claro (los nombres de cuenta y el id del grupo)
      const todo = Buffer.concat(lista.map((a) => a.bytes));
      assert.ok(todo.includes(Buffer.from("Beto")) && todo.includes(Buffer.from(gid)));
      // y el paquete cifrado que A mandó después de quitar a B sí está, tal cual (es lo único que guarda)
      assert.ok(todo.includes(Buffer.from(deB64(ultimoParaB))));
    }
    const log = hub.log();
    revisar("el log del hub", log);
    const lineas = log.toString().split("\n").filter((l) => l.includes("Grupos:"));
    assert.ok(lineas.length > 10, "el hub sí escribió su log de grupos");
    const prohibido = [gid, cA.id, cB.id, cC.id, A.cliente.dispositivo.id, B.cliente.dispositivo.id,
      ...bitacora.filter((x) => x.accion === "blob" && x.respuesta).map((x) => x.respuesta.blob)];
    for (const l of lineas) for (const p of prohibido) assert.ok(!l.includes(p), `el log de grupos trae «${p}»: ${l}`);
    assert.ok(!/Traceback/.test(log.toString()), "sin trazas en el log");
  });
});

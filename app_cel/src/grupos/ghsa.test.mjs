// M5 (auditoría del cifrado, 1 dic 2026): ts-mls va fijada en una versión exacta y los avisos de seguridad de su
// repositorio (github.com/LukaJCB/ts-mls/security) se revisaron uno por uno contra el código instalado; el resultado
// está en docs/GRUPOS.md («Los avisos de ts-mls»). Aquí queda lo que se puede comprobar corriendo la librería: si un
// día se cambia de versión y algo de esto regresa, truena aquí.
//   cd app_cel && node --test "src/grupos/*.test.mjs"
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createGroup, createCommit, joinGroup, processMessage, generateKeyPackage, processKeyPackage, nodeTypes } from "ts-mls";
import { contexto } from "./mls.js";
import { utf8, borrarBytes } from "./bytes.js";

const AQUI = path.dirname(fileURLToPath(import.meta.url));
const json = (...p) => JSON.parse(readFileSync(path.resolve(AQUI, ...p), "utf8"));

test("M5: ts-mls y @noble/hashes van en una versión exacta, con su huella en el lock", () => {
  const paquete = json("../../package.json"), lock = json("../../package-lock.json");
  for (const [nombre, version] of [["ts-mls", "2.0.0"], ["@noble/hashes", "2.4.0"]]) {
    assert.equal(paquete.dependencies[nombre], version, `${nombre} sin ^ ni ~ en package.json`);
    assert.equal(lock.packages[""].dependencies[nombre], version, `${nombre} igual en el lock`);
    const instalado = lock.packages["node_modules/" + nombre];
    assert.equal(instalado.version, version);
    assert.match(instalado.integrity, /^sha512-/);
    assert.equal(json("../../node_modules", nombre, "package.json").version, version, `${nombre} instalado`);
  }
});

async function tres() {
  const ctx = await contexto(), cs = ctx.cipherSuite;
  const kp = (n) => generateKeyPackage({ credential: { credentialType: 1, identity: utf8(`w${n}00000000001:dispositivo_${n}_0001`) }, cipherSuite: cs });
  const a = await kp("a"), b = await kp("b"), c = await kp("c");
  let sa = await createGroup({ context: ctx, groupId: new Uint8Array(16).fill(7), keyPackage: a.publicPackage, privateKeyPackage: a.privatePackage });
  const alta = await createCommit({ context: ctx, state: sa, ratchetTreeExtension: true, extraProposals: [
    await processKeyPackage({ context: ctx, state: sa, keyPackage: b.publicPackage }), await processKeyPackage({ context: ctx, state: sa, keyPackage: c.publicPackage })] });
  sa = alta.newState;
  const sb = await joinGroup({ context: ctx, welcome: alta.welcome.welcome, keyPackage: b.publicPackage, privateKeys: b.privatePackage });
  return { ctx, cs, sa, sb };
}

// GHSA-x6x3-8486-59pm (< 2.0.0): un índice enorme en unmerged_leaves congelaba segundos y tronaba con RangeError, y
// quien recibía ese Welcome ya no podía entrar. GHSA-54c3-pxm4-rw3c: se aceptaba una hoja vacía como «sin fusionar».
test("GHSA-x6x3 y GHSA-54c3: un árbol con unmerged_leaves fuera de rango o en una hoja vacía se rechaza al instante", async () => {
  const { validateRatchetTree } = await import("../../node_modules/ts-mls/dist/src/validation.js");
  const { ctx, cs, sa } = await tres();
  const st = (await createCommit({ context: ctx, state: sa, extraProposals: [] })).newState;   // con ruta: ya hay nodos padre
  const revisar = (arbol) => validateRatchetTree(arbol, st.groupContext, ctx.clientConfig.lifetimeConfig, ctx.authService, st.groupContext.treeHash, cs, []);
  assert.equal(await revisar(structuredClone(st.ratchetTree)), undefined, "el árbol de verdad es válido");
  const raiz = st.ratchetTree.findIndex((n, i) => n && n.nodeType === nodeTypes.parent && i === 3);
  assert.equal(raiz, 3, "la raíz de un árbol de 4 hojas");
  for (const [malo, dice] of [[0x40000000, /out of range/], [0xffffffff, /out of range/], [3, /non-blank descendant/]]) {
    const arbol = structuredClone(st.ratchetTree);
    arbol[raiz].parent.unmergedLeaves = [malo];                       // la hoja 3 existe pero está vacía
    const t0 = Date.now();
    const r = await revisar(arbol);
    assert.ok(r instanceof Error && dice.test(r.message), `${malo}: ${r && r.message}`);
    assert.ok(Date.now() - t0 < 500, "sin congelarse");
  }
});

// GHSA-w5j2-8wph-8rgw (1.6.4 y 2.0.0-rc.16): volver a armar un Commit desde la misma época reusaba la llave del
// handshake y, después de borrar «consumed», salía cifrado con un secreto en ceros. En 2.0.0 createCommit regresa
// newStateOnReject y consumedOnReject, que es lo que usa la app cuando el hub contesta 409 (mls.js, _comprometer).
test("GHSA-w5j2: tras un Commit rechazado, el estado de rechazo sigue sirviendo aunque se borre lo gastado", async () => {
  const { ctx, sa, sb } = await tres();
  const mio = await createCommit({ context: ctx, state: sa, extraProposals: [] });        // el de Ana: el hub dirá 409
  const gana = await createCommit({ context: ctx, state: sb, extraProposals: [] });       // el de Beto ganó
  borrarBytes(mio.consumedOnReject);                                                      // lo que hace la app al rechazo
  const r = await processMessage({ context: ctx, state: mio.newStateOnReject, message: gana.commit });
  assert.equal(r.kind, "newState");
  assert.equal(r.newState.groupContext.epoch, gana.newState.groupContext.epoch);
  const otra = await createCommit({ context: ctx, state: r.newState, extraProposals: [] });   // y se vuelve a armar en la época nueva
  const rb = await processMessage({ context: ctx, state: gana.newState, message: otra.commit });
  assert.equal(rb.newState.groupContext.epoch, otra.newState.groupContext.epoch, "Beto acepta el Commit vuelto a armar");
});

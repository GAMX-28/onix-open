// node --test app_cel/src/escucha.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { ESPERA_LARGA, VUELTAS_SIN_ESPERA, PAUSA_SIN_ESPERA, escuchaNueva, siguienteEscucha, pausaTras } from "./escucha.js";

const E429 = Object.assign(new Error("Hay demasiadas esperas abiertas de tu cuenta"), { status: 429 });
const E502 = Object.assign(new Error("sin red"), { status: 502 });

test("normalmente espera largo y no hace pausa entre vueltas", () => {
  const a = escuchaNueva();
  assert.deepEqual(a, { espera: ESPERA_LARGA, quedan: 0 });
  assert.deepEqual(siguienteEscucha(a, null), a);
  assert.equal(pausaTras(a, null), 0);
});

test("tras «demasiadas esperas» sigue preguntando, sin esperar, y luego vuelve a la espera larga", () => {
  let e = siguienteEscucha(escuchaNueva(), E429);
  assert.deepEqual(e, { espera: 0, quedan: VUELTAS_SIN_ESPERA });
  assert.equal(pausaTras(escuchaNueva(), E429), 500);          // la vuelta sin espera sale casi de inmediato
  let vueltas = 0;
  while (!e.espera) {                                            // cada vuelta sin espera salió bien
    assert.equal(pausaTras(e, null), PAUSA_SIN_ESPERA);          // sin espera no puede dar vueltas en seco
    e = siguienteEscucha(e, null); vueltas++;
    assert.ok(vueltas <= VUELTAS_SIN_ESPERA);
  }
  assert.equal(vueltas, VUELTAS_SIN_ESPERA);
  assert.deepEqual(e, escuchaNueva());
});

test("otro error (sin red) no cambia la espera: aguanta y reintenta igual que antes", () => {
  assert.deepEqual(siguienteEscucha(escuchaNueva(), E502), escuchaNueva());
  assert.equal(pausaTras(escuchaNueva(), E502), 8000);
  assert.equal(pausaTras(escuchaNueva(), E502, 6000), 6000);
  assert.equal(pausaTras(escuchaNueva(), new Error("se cortó")), 8000);
});

test("si a media racha sin espera vuelve el 429, la racha empieza otra vez", () => {
  const a = { espera: 0, quedan: 2 };
  assert.deepEqual(siguienteEscucha(a, E429), { espera: 0, quedan: VUELTAS_SIN_ESPERA });
});

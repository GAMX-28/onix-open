// Ónix en la app de iPhone: «Mantener sesión con Face ID», como los bancos. Lo mismo corre en las cuentas (portal)
// y en tu Ónix: si lo activaste, al abrir la app (o al volver después de más de un minuto) se tapa todo y pide Face ID.
// Al irte a otra app se tapa al instante (el selector de apps no enseña tus cosas). Sin la app nativa no hace nada.
(function () {
  var C = window.Capacitor, P = C && C.Plugins;
  if (!P || !P.Preferences || !(C.isNativePlatform && C.isNativePlatform())) return;
  var Pr = P.Preferences, B = P.NativeBiometric, LIM = 60000, capa = null, pidiendo = false;
  function get(k) { return Pr.get({ key: k }).then(function (r) { return r && r.value; }).catch(function () { return null; }); }
  function set(k, v) { return Pr.set({ key: k, value: String(v) }).catch(function () {}); }
  function marcar() { if (!capa) set("onix_visto", Date.now()); }
  function quitar() {
    if (capa) {                                     // se desvanece en vez de desaparecer de golpe
      var c = capa; capa = null;
      c.style.transition = "opacity .2s cubic-bezier(.2,0,0,1)"; c.style.opacity = "0";
      setTimeout(function () { c.remove(); }, 220);
      try { P.Haptics && P.Haptics.notification({ type: "SUCCESS" }); } catch (e) {}
    }
    set("onix_visto", Date.now());
    set("onix_salio", "0");
  }
  function pedir() {
    if (pidiendo || !B) return;
    pidiendo = true;
    B.verifyIdentity({ reason: "Desbloquea Ónix", useFallback: true, fallbackTitle: "Usar código" })
      .then(quitar).catch(function () {}).then(function () { pidiendo = false; });
  }
  function mostrar(conFaceId) {
    if (!capa) {
      capa = document.createElement("div");
      capa.setAttribute("role", "dialog");
      capa.setAttribute("aria-label", "Ónix está bloqueado");
      // armado con nodos, sin innerHTML (auditoría dic 2026: el paso que sigue en la CSP es require-trusted-types-for)
      var ojos = document.createElement("div"), boton = document.createElement("button");
      ojos.className = "ob-ojos"; ojos.appendChild(document.createElement("i")); ojos.appendChild(document.createElement("i"));
      boton.type = "button"; boton.textContent = "Desbloquear";
      capa.appendChild(ojos); capa.appendChild(boton);
      var st = document.createElement("style");
      st.textContent = '#onix-bloqueo{position:fixed;inset:0;z-index:2147483647;display:flex;flex-direction:column;align-items:center;' +
        'justify-content:center;gap:56px;background:#fff;color:#0B0B0D;-webkit-user-select:none;user-select:none}' +
        '#onix-bloqueo .ob-ojos{display:flex;gap:22px}#onix-bloqueo .ob-ojos i{width:26px;height:26px;border-radius:50%;background:currentColor}' +
        '#onix-bloqueo button{font:600 17px/1 -apple-system,system-ui,sans-serif;color:inherit;background:none;border:1px solid rgba(0,0,0,.14);' +
        'border-radius:14px;height:50px;padding:0 28px;transition:transform .12s cubic-bezier(.2,.8,.2,1)}' +
        '#onix-bloqueo button:active{transform:scale(.97)}#onix-bloqueo{animation:ob-entra .18s cubic-bezier(.2,0,0,1) both}' +
        '@keyframes ob-entra{from{opacity:0}}@media (prefers-reduced-motion:reduce){#onix-bloqueo,#onix-bloqueo button{animation:none;transition:none}}' +
        '@media (prefers-color-scheme:dark){#onix-bloqueo{background:#000;color:#F4F4F6}#onix-bloqueo button{border-color:rgba(255,255,255,.18)}}';
      capa.id = "onix-bloqueo";
      capa.appendChild(st);
      boton.onclick = function () { try { P.Haptics && P.Haptics.impact({ style: "LIGHT" }); } catch (e) {} pedir(); };
      document.documentElement.appendChild(capa);
    }
    if (conFaceId) pedir();
  }
  // Prendido de fábrica (como los bancos): si nunca lo has tocado y el cel tiene Face ID, se activa solo.
  // Se apaga en Tu cuenta › Face ID al abrir (o con el interruptor al entrar).
  function encendido() {
    return get("onix_bloqueo").then(function (on) {
      if (on === "1" || on === "0") return on === "1";
      if (!B) return false;
      return B.isAvailable({ useFallback: true }).then(function (r) {
        var si = !!(r && r.isAvailable);
        if (si) set("onix_bloqueo", "1");
        return si;
      }).catch(function () { return false; });
    });
  }
  function revisar() {
    return encendido().then(function (on) {
      if (!on) { if (capa) quitar(); return; }
      // cada vez que la app se fue al fondo o se cerró pide Face ID otra vez (es acceso a tu compu): no hay
      // «un minuto de gracia». Pasar de las cuentas a tu Ónix dentro de la app no cuenta como salir.
      return Promise.all([get("onix_salio"), get("onix_visto")]).then(function (r) {
        if (r[0] === "1" || !r[1] || Date.now() - Number(r[1]) > LIM) mostrar(true); else if (capa) quitar();
      });
    });
  }
  revisar();
  setInterval(function () { if (document.visibilityState === "visible") marcar(); }, 10000);
  if (P.App) {
    P.App.addListener("pause", function () {
      set("onix_salio", "1");
      encendido().then(function (on) { if (on) mostrar(false); });   // tapa antes de la foto del selector
    });
    P.App.addListener("resume", revisar);
  }
  window.OnixBloqueo = {
    disponible: function () {
      return B ? B.isAvailable({ useFallback: true }).then(function (r) { return !!(r && r.isAvailable); }).catch(function () { return false; })
               : Promise.resolve(false);
    },
    estado: encendido,
    activar: function () {
      if (!B) return Promise.resolve(false);
      return B.verifyIdentity({ reason: "Activa Face ID para Ónix", useFallback: true, fallbackTitle: "Usar código" })
        .then(function () { set("onix_visto", Date.now()); return set("onix_bloqueo", "1").then(function () { return true; }); })
        .catch(function () { return false; });
    },
    apagar: function () { return set("onix_bloqueo", "0"); },
  };
})();

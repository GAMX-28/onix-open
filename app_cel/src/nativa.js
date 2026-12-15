// Solo en la app de iPhone (la que se instala con Xcode/TestFlight): barra de estado del color del sistema,
// quitar la pantalla de arranque cuando ya se pintó la app, y una vibración suave solo en
// interruptores y selectores, como las apps de Apple. En Safari o en la app de la pantalla de inicio no hace nada.
export function arrancarNativa() {
  const C = typeof window !== "undefined" ? window.Capacitor : null;
  if (!C || !C.isNativePlatform || !C.isNativePlatform()) return;
  const P = C.Plugins || {};
  document.documentElement.classList.add("nativa");
  try { P.StatusBar && P.StatusBar.setStyle({ style: "DEFAULT" }); } catch (e) { /* sin barra */ }
  try { P.Keyboard && P.Keyboard.setAccessoryBarVisible({ isVisible: false }); } catch (e) { /* sin teclado */ }
  requestAnimationFrame(() => setTimeout(() => {
    try { P.SplashScreen && P.SplashScreen.hide({ fadeOutDuration: 180 }); } catch (e) { /* ya se quitó */ }
  }, 60));
  // Vibración solo donde iOS la da: al mover un interruptor o al cambiar de opción en un control segmentado,
  // y en los momentos marcados con data-vibra (empezar a grabar, borrar). Nunca al tocar cualquier botón ni al
  // deslizar: se usa "click" (no pointerdown) para que un dedo que solo pasa por encima no vibre.
  if (P.Haptics) {
    document.addEventListener("click", (ev) => {
      const t = ev.target && ev.target.closest && ev.target.closest('input[type=checkbox], .interruptor, .seg-ajuste button:not([aria-pressed="true"]), .segmentos button:not([aria-pressed="true"]), [data-vibra]');
      if (!t || t.disabled) return;
      try { P.Haptics.selectionChanged ? P.Haptics.selectionChanged() : P.Haptics.impact({ style: "LIGHT" }); } catch (e) { /* sin motor */ }
    }, { passive: true, capture: true });
  }
}

// Para usar en momentos especiales (empezar a grabar, llegó un walkie): vibración más marcada
export function vibrar(tipo = "MEDIUM") {
  const P = (typeof window !== "undefined" && window.Capacitor && window.Capacitor.Plugins) || {};
  try { if (P.Haptics) P.Haptics.impact({ style: tipo }); else if (navigator.vibrate) navigator.vibrate(12); } catch (e) { /* nada */ }
}

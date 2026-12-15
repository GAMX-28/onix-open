// Configuración del Pin, desde la perilla. Se incluye a la mitad de main.cpp (usa lienzo, linea, nvs, esfera,
// manos_libres, rapido_pendiente y tarea_vol, que ya están declarados arriba).
//
// Lo que se cambia aquí se guarda en el Pin (sobrevive a reinicios) y le gana a lo que diga Ónix en Ajustes.
//   girar        recorre la lista; editando un valor, lo cambia
//   clic         prende/apaga (sí/no) o entra a editar; otro clic guarda
//   mantener     sale al carrusel
#pragma once

enum FilaConfig { CF_SALIR, CF_OJOS, CF_COLOR, CF_BRILLO, CF_MANOS, CF_RESPUESTAS, CF_HORA, CF_CLIMA, CF_NOCHE, CF_VOLVER, CF_DORMIR,
                  CF_VOLTEAR, CF_INVERTIR, CF_CENTRO, CF_MUTE, CF_WIFI, CF_IP, CF_PC, CF_BAT, CF_NUBE, CF_CONECTAR, CF_REINICIAR, N_FILAS_CONFIG };
static int cf_idx = 1;
static bool cf_editando = false;
static int cf_eje = 0;                                  // Centrar pantalla: 0 de lado, 1 de arriba abajo
static int cf_confirmar = -1;
static uint32_t cf_confirmar_hasta = 0;

static const int VOLVER_OPC[] = {5, 10, 30, 60, 300};           // segundos
static const int DORMIR_OPC[] = {60, 300, 600, 0};              // 0 = nunca
static int opc_idx(const int *opc, int n, int v) { for (int i = 0; i < n; i++) if (opc[i] == v) return i; return 0; }
static String seg_texto(int s) {
  if (s == 0) return "nunca";
  if (s < 60) return String(s) + " s";
  return String(s / 60) + " min";
}

static void guardar_ajustes() {
  nvs.putInt("aj_brillo", aj.brillo); nvs.putInt("aj_volver", aj.volver); nvs.putInt("aj_dormir", aj.dormir);
  nvs.putInt("aj_hora", aj.hora); nvs.putInt("aj_clima", aj.clima); nvs.putInt("aj_noche", aj.noche); nvs.putInt("aj_resp", aj.respuestas);
  nvs.putBool("aj_voltear", aj.voltear); nvs.putBool("aj_invertir", aj.invertir); nvs.putBool("aj_manos", manos_libres);
  nvs.putInt("aj_mute", aj.mute);
  nvs.putInt("aj_ojos", aj.ojos); nvs.putInt("aj_color", aj.color);
  nvs.putInt("aj_cx3", aj.centro_x); nvs.putInt("aj_cy3", aj.centro_y);
  aplicar_ajustes();
}
static String cf_fila(int i) {
  auto sino = [](bool b) { return String(b ? "sí" : "no"); };
  switch (i) {
    // «nombre\nvalor»: en la redonda el valor va en un renglón chico abajo del elegido; en la OLED, «nombre: valor»
    case CF_SALIR: return "< Salir";
    case CF_OJOS: return String("Ojos\n") + OJOS_NOMBRE[constrain(aj.ojos, 0, N_OJOS - 1)];
    case CF_COLOR: return String("Color de los ojos\n") + COLOR_NOMBRE[constrain(aj.color, 0, N_COLORES - 1)];
    case CF_BRILLO: return "Brillo\n" + String(aj.brillo) + " de 10";
    case CF_MANOS: return "Manos libres\n" + sino(manos_libres);
    case CF_RESPUESTAS: return "Respuestas en pantalla\n" + sino(aj.respuestas != 0);
    case CF_HORA: return "Hora\n" + sino(esfera.hora);
    case CF_CLIMA: return "Clima\n" + sino(aj.clima != 0);
    case CF_NOCHE: return "Modo noche\n" + sino(esfera.noche_activa);
    case CF_VOLVER: return "Volver a los ojos\n" + seg_texto(esfera.volver);
    case CF_DORMIR: return "Dormir\n" + seg_texto(esfera.dormir);
    case CF_VOLTEAR: return "Voltear pantalla\n" + sino(aj.voltear);
    case CF_INVERTIR: return "Invertir perilla\n" + sino(aj.invertir);
    case CF_CENTRO: return "Centrar pantalla";
    case CF_MUTE: return aj.mute == 2 ? String("Switch de mute\nsin switch") : aj.mute == 1 ? String("Switch de mute\nal revés")
                                                                              : String("Switch de mute\nnormal");
    case CF_WIFI: return WiFi.status() == WL_CONNECTED ? "Wi-Fi\n" + String(WiFi.RSSI()) + " dBm" : String("Wi-Fi\nsin conexión");
    case CF_IP: return "IP\n" + (WiFi.status() == WL_CONNECTED ? WiFi.localIP().toString() : String("--"));
    case CF_PC: {                                         // con quién habla ahora: tu PC, tu Mac o tu nube
      String n = String(pc_nombre); uint32_t visto = pc_visto;   // sin candado: es solo texto para enseñar
      if (!visto || millis() - visto > 60000) return "Conectado a\nnadie";
      return "Conectado a\n" + (n.length() ? n : String(tunel_activo ? "tu nube" : "tu PC"));
    }
    case CF_BAT: return bat_pct >= 0 ? "Batería\n" + String((int)bat_pct) + "%" : String("Batería\nsin medidor");
    case CF_NUBE:                                         // el túnel a tu nube cuando tu PC está apagada
      if (!TUNEL_NUBE) return "Nube\nno incluida";
      if (!tunel_permitido) return "Nube\nno";
      if (tunel_activo) return "Nube\nconectada";
      return tunel_cfg_lista() ? String("Nube\nsí") : String("Nube\nsin conectar");
    case CF_CONECTAR: return "Conectar a otro Wi-Fi";
    case CF_REINICIAR: return "Reiniciar el Pin";
  }
  return "";
}
static void config_abrir() { cf_idx = 1; cf_editando = false; cf_confirmar = -1; }
static void config_perilla(int dir) {
  if (!cf_editando) { cf_idx = constrain(cf_idx + dir, 0, (int)N_FILAS_CONFIG - 1); cf_confirmar = -1; return; }
  if (cf_idx == CF_BRILLO) aj.brillo = constrain(aj.brillo + dir, 1, 10);
  else if (cf_idx == CF_CENTRO) {
    if (cf_eje == 0) aj.centro_x = constrain(aj.centro_x + dir, -12, 12);
    else aj.centro_y = constrain(aj.centro_y + dir, -12, 12);
  }
  else if (cf_idx == CF_OJOS) aj.ojos = (aj.ojos + dir + N_OJOS) % N_OJOS;
  else if (cf_idx == CF_COLOR) aj.color = (aj.color + dir + N_COLORES) % N_COLORES;
  else if (cf_idx == CF_VOLVER) {
    int n = sizeof(VOLVER_OPC) / sizeof(int);
    aj.volver = VOLVER_OPC[constrain(opc_idx(VOLVER_OPC, n, esfera.volver) + dir, 0, n - 1)];
  } else if (cf_idx == CF_DORMIR) {
    int n = sizeof(DORMIR_OPC) / sizeof(int);
    aj.dormir = DORMIR_OPC[constrain(opc_idx(DORMIR_OPC, n, esfera.dormir) + dir, 0, n - 1)];
  }
  aplicar_ajustes();                                     // se ve al instante (el brillo, sobre todo)
}
// clic (al soltar). Devuelve true si hay que salir de la app.
static bool config_clic() {
  if (cf_editando && cf_idx == CF_CENTRO && cf_eje == 0) { cf_eje = 1; return false; }   // ahora de arriba abajo
  if (cf_editando) { cf_editando = false; guardar_ajustes(); return false; }
  switch (cf_idx) {
    case CF_SALIR: return true;
    case CF_BRILLO: case CF_VOLVER: case CF_DORMIR: case CF_OJOS: case CF_COLOR: cf_editando = true; return false;
    case CF_CENTRO: cf_editando = true; cf_eje = 0; return false;
    case CF_MANOS: manos_libres = !manos_libres; break;
    case CF_RESPUESTAS: {                                 // eso vive en Ónix: se le avisa
      aj.respuestas = aj.respuestas ? 0 : 1;
      xSemaphoreTake(candado, portMAX_DELAY);
      rapido_pendiente = String("{\"tipo\":\"config\",\"clave\":\"respuestas_en_pantalla\",\"valor\":") +
                         (aj.respuestas ? "true" : "false") + "}";
      xSemaphoreGive(candado);
      if (tarea_vol) xTaskNotifyGive(tarea_vol);
      break;
    }
    case CF_HORA: aj.hora = esfera.hora ? 0 : 1; break;
    case CF_CLIMA: aj.clima = aj.clima == 0 ? 1 : 0; break;
    case CF_NOCHE: aj.noche = esfera.noche_activa ? 0 : 1; break;
    case CF_VOLTEAR: aj.voltear = !aj.voltear; break;
    case CF_INVERTIR: aj.invertir = !aj.invertir; break;
    case CF_MUTE: aj.mute = (aj.mute + 1) % 3; break;     // normal → al revés → no tengo switch
    case CF_NUBE:                                         // apagado: el Pin solo habla con tu PC (como en v0.5)
      if (!TUNEL_NUBE) return false;
      tunel_poner_permitido(!tunel_permitido);
      if (!tunel_permitido) tunel_cerrar = true;          // lo cierra la tarea de red (puede estar a media petición)
      return false;
    case CF_CONECTAR:                                     // prende la red del Pin para conectarlo desde la app
      if (cf_confirmar != CF_CONECTAR || millis() > cf_confirmar_hasta) { cf_confirmar = CF_CONECTAR; cf_confirmar_hasta = millis() + 4000; return false; }
      entrar_modo_conectar();
      return true;
    case CF_REINICIAR:
      if (cf_confirmar != CF_REINICIAR || millis() > cf_confirmar_hasta) { cf_confirmar = CF_REINICIAR; cf_confirmar_hasta = millis() + 4000; return false; }
      lienzo->fillScreen(NEGRO); linea("Reiniciando", LCD_H / 2 + 6, u8g2_font_helvB18_tf, TINTA); lienzo->flush();
      delay(400); ESP.restart();
      return false;
    default: return false;                                // Wi-Fi e IP solo se ven
  }
  guardar_ajustes();
  return false;
}
static String cf_plana(int i) { String f = cf_fila(i); f.replace("\n", ": "); return f; }   // «nombre: valor» (OLED)
static void config_dibujar(uint32_t t) {
  const int c = LCD_H / 2;
  if (cf_editando && cf_idx == CF_CENTRO) {              // un aro en la orilla y una cruz: gira hasta que el aro
    const int r = LCD_W / 2 - 3;                         // quede parejo con el borde del vidrio
    lienzo->drawCircle(LCD_W / 2, c, r, TINTA);
    lienzo->drawFastHLine(LCD_W / 2 - 10, c, 21, TENUE); lienzo->drawFastVLine(LCD_W / 2, c - 10, 21, TENUE);
    linea("Centrar pantalla", c - 52, u8g2_font_helvR10_tf, TENUE);
    linea(String(aj.centro_x) + ", " + String(aj.centro_y), c - 26, F_MONO, TENUE);
    linea(cf_eje == 0 ? "Gira a la izquierda o derecha" : "Gira hacia arriba o abajo", c + 36, u8g2_font_helvR14_tf, TINTA);
    linea(cf_eje == 0 ? "Clic para seguir con arriba y abajo" : "Clic para guardar", c + 58, u8g2_font_helvR10_tf, TENUE);
    return;
  }
  if (cf_editando && (cf_idx == CF_OJOS || cf_idx == CF_COLOR)) {   // girando ves cómo quedan, en grande
    const int r = LCD_W / 11, sep = LCD_W / 6;
    for (int lado = -1; lado <= 1; lado += 2) un_ojo(LCD_W / 2 + lado * sep, c - 18, r, 1.0f, color_ojos());
#if LCD_OLED
    linea((t / 400) % 2 ? "< " + cf_plana(cf_idx) + " >" : "  " + cf_plana(cf_idx) + "  ", c + 44, u8g2_font_helvB14_tf, TINTA);
    linea("clic: guardar", c + 70, u8g2_font_helvR14_tf, TENUE);
#else
    linea(cf_idx == CF_OJOS ? OJOS_NOMBRE[constrain(aj.ojos, 0, N_OJOS - 1)] : COLOR_NOMBRE[constrain(aj.color, 0, N_COLORES - 1)],
          c + 38, u8g2_font_helvB18_tf, TINTA);
    linea("Gira para cambiar", c + 62, u8g2_font_helvR10_tf, TENUE);
    linea("Clic para guardar", c + 78, u8g2_font_helvR10_tf, TENUE);
#endif
    return;
  }
#if !LCD_OLED
  String sel;
  if (cf_confirmar == cf_idx && millis() < cf_confirmar_hasta) sel = cf_idx == CF_CONECTAR ? "Clic otra vez para conectar" : "Clic otra vez para reiniciar";
  dibujar_menu(cf_editando ? String("Gira para cambiar el valor") : String("Configuración"), N_FILAS_CONFIG, cf_idx,
               [](int k) { return cf_fila(k); }, sel);
#else
  String sel = cf_plana(cf_idx);
  linea("Configuración", c + MENU_TITULO, u8g2_font_helvR14_tf, TINTA);
  lienzo->drawFastHLine(60, c + MENU_RAYA, LCD_W - 120, TINTA);
  if (cf_idx > 0) linea(cf_plana(cf_idx - 1), c + MENU_ANTES, u8g2_font_helvR14_tf, TINTA);
  if (cf_editando) sel = ((t / 400) % 2 ? "< " : "  ") + sel + ((t / 400) % 2 ? " >" : "  ");   // lo que editas late
  if (cf_confirmar == cf_idx && millis() < cf_confirmar_hasta) sel = cf_idx == CF_CONECTAR ? "clic otra vez: conectar" : "clic otra vez: reiniciar";
  lienzo->drawRoundRect(MENU_X, c + MENU_CAJA, LCD_W - 2 * MENU_X, MENU_CAJA_ALTO, 6, TINTA);
  linea(sel, c + MENU_SEL, u8g2_font_helvB14_tf, TINTA);
  if (cf_idx + 1 < N_FILAS_CONFIG) linea(cf_plana(cf_idx + 1), c + MENU_DESPUES, u8g2_font_helvR14_tf, TINTA);
#endif
}

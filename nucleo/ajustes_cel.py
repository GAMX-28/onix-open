"""Ajustes desde la app del cel: lo mismo que la ventana de Ajustes de la PC, pero por JSON.

- leer(cerebro): un dict plano con lo que enseña la pantalla de Ajustes de la app (src/ajustes.jsx).
- guardar(cerebro, cambios): {clave: valor} de la app. Solo pasan las claves de la lista blanca, cada una a su
  lugar de verdad en config.json y con su formato; se guarda igual que la ventana de Ajustes
  (cerebro._guardar_config + cerebro.cambio_ajuste), así se aplica al momento o avisa si hay que reiniciar.

Las llaves, tokens, contraseñas, chat ids, enlaces iCal, llaves de Pushover y el Wi-Fi NUNCA viajan al cel ni se
cambian desde ahí: esas filas de la app dicen "En tu PC".
"""
import json
import os
import logging
import re
import sys
import threading
import time
from pathlib import Path

log = logging.getLogger("onix")
_candado = threading.Lock()

REINICIO = "Se aplica cuando reinicies Ónix"
VOCES = ("es-MX-DaliaNeural", "es-MX-JorgeNeural", "es-ES-AlvaroNeural")
# la app manda "+16%" para "Muy rápida"; en la PC esa opción es "+20%": se guarda como la PC para que las dos
# pantallas digan lo mismo
VELOCIDAD_A_CFG = {"+0%": "+0%", "+8%": "+8%", "+16%": "+20%"}
VELOCIDAD_DE_CFG = {"+0%": "+0%", "-10%": "+0%", "+8%": "+8%", "+20%": "+16%", "+16%": "+16%"}
CEREBRO_A_CFG = {"auto": "auto", "haiku": "rapido", "sonnet": "potente"}
CEREBRO_DE_CFG = {v: k for k, v in CEREBRO_A_CFG.items()}
CLAUDE_A_CFG = {0: None, 120: 2, 300: 5}                 # la app en segundos, la config en minutos (None = nunca)

# lo que jamás se toca desde el cel (aunque alguien lo mande a mano)
_SECRETO = re.compile(r"token|pass|contrase|clave|api|key|chat|ical|pushover|ntfy|wifi|ssid|tarjeta|ultimos4|"
                      r"perfil|secret|gmail|correo|spotify|client|cuenta|pin_token", re.I)


# ---------------------------------------------------------------- piezas
def _cfg(cerebro):
    c = getattr(cerebro, "cfg", None)
    return c if isinstance(c, dict) else {}


def _sub(cfg, clave):
    d = cfg.get(clave)
    return d if isinstance(d, dict) else {}


def _horario(texto):
    """"10:00-14:00,16:00-20:00" -> "10:00 a 14:00 y 16:00 a 20:00" (como lo enseña la app)."""
    tramos = [t.strip().replace("-", " a ") for t in str(texto or "").split(",") if t.strip()]
    if not tramos:
        return ""
    return tramos[0] if len(tramos) == 1 else ", ".join(tramos[:-1]) + " y " + tramos[-1]


def _hora(v):
    """"7:30" / "07:30" -> "07:30", o None si no es una hora."""
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", str(v or "").strip())
    return f"{int(m.group(1)):02d}:{m.group(2)}" if m else None


def _entero(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, str) and re.fullmatch(r"\s*\d{1,9}\s*", v):
        return int(v)
    return None


def _n(x):
    return f"{x:,.2f}"


# ---------------------------------------------------------------- leer
def _abre_al_iniciar():
    """¿Ónix abre sola al iniciar sesión en esta PC? None fuera de Windows (en la nube o la Mac no aplica)."""
    if sys.platform != "win32" or os.environ.get("ONIX_NUBE"):
        return None
    try:
        from nucleo import inicio as I
        return bool(I.esta_en_inicio())
    except Exception:
        return None


def leer(cerebro):
    """Todo lo que ocupa la pantalla de Ajustes de la app. Cada parte va en su try: si una falla, las demás salen."""
    cfg = _cfg(cerebro)
    a = {"pc": True}

    def parte(fn):
        try:
            fn()
        except Exception as e:
            log.warning("Ajustes del cel, %s: %s", fn.__name__, e)

    def general():
        a["nombre"] = str(cfg.get("usuario") or "Tú")
        a["modo"] = "sencillo" if cfg.get("modo_app") == "sencillo" else "completo"
        a["habla"] = cfg.get("habla", "breve")
        a["tono"] = cfg.get("tono", "casual") if cfg.get("tono") in ("respetuoso", "casual", "compa") else "casual"
        a["velocidad"] = VELOCIDAD_DE_CFG.get(str(cfg.get("velocidad_voz", "+8%")), "+8%")
        a["voz"] = cfg.get("voz", "es-MX-DaliaNeural")
        a["cerebro"] = CEREBRO_DE_CFG.get(cfg.get("cerebro", "auto"), "auto")
        a["tareas"] = "sonnet" if "sonnet" in str(cfg.get("modelo_tareas", "opus")) else "opus"
        a["proyectos_esfuerzo"] = cfg.get("esfuerzo_proyectos") or "medium"     # Proyectos con Sonnet: medio o alto
        a["corrector"] = bool(cfg.get("corrector", True))
        a["solo_mi_voz"] = bool(cfg.get("solo_mi_voz", False))
        a["interrumpir"] = bool(cfg.get("interrumpir_hablando", True))
        a["followup"] = bool(cfg.get("followup_automatico", True))
        a["contar_horas"] = bool(cfg.get("contar_horas", True))
        a["audio_al_cel"] = cfg.get("audio_al_cel", "pedido")
        a["mostrar"] = cfg.get("mostrar", "siempre")
        a["tamano"] = cfg.get("tamano", "mediano")
        a["uso_isla"] = bool(cfg.get("uso_isla", False))
        a["gomita_colores"] = bool(cfg.get("gomita_colores", True))
        a["cerebro_modo"] = cfg.get("cerebro_modo") if cfg.get("cerebro_modo") in ("onix", "privado", "sin_filtros") else "onix"
        a["sin_filtros_acepto"] = bool(cfg.get("sin_filtros_acepto"))
        # el chat de la app con su propio modo (8 dic 2026): apagado «Igual en tus compus», piensa con cerebro_modo_chat
        a["cerebro_chat_aparte"] = bool(cfg.get("cerebro_chat_aparte"))
        a["cerebro_modo_chat"] = cfg.get("cerebro_modo_chat") if cfg.get("cerebro_modo_chat") in ("onix", "privado", "sin_filtros") else a["cerebro_modo"]
        a["isla_nivel"] = cfg.get("isla_nivel", "alto") if cfg.get("isla_nivel") in ("alto", "maximo") else "alto"
        a["abrir_al_iniciar"] = _abre_al_iniciar()
        a["color_isla"] = cfg.get("color_isla", "lila")
        if a["color_isla"] not in ("lila", "orquidea", "chicle", "perla"):     # los de antes chocaban con los estados
            a["color_isla"] = "chicle" if a["color_isla"] == "rosa" else "lila"
        a["cliente"] = _es_cliente()
        si, pa = _sub(cfg, "silencio"), _sub(cfg, "pausa")    # Tiempo y enfoque: los dos apagados si no los prendes
        a["silencio_activo"] = bool(si.get("activo", False))
        a["silencio_desde"], a["silencio_hasta"] = int(si.get("desde", 22)), int(si.get("hasta", 7))
        a["pausa_activa"] = bool(pa.get("activa", False))
        a["pausa_minutos"] = int(pa.get("minutos", 30)) if pa.get("minutos") in (15, 30, 45, 60, 90) else 30
        a["pausa_ordenes"] = int(pa.get("ordenes", 25)) if pa.get("ordenes") in (0, 15, 25, 40) else 25
        bl = cfg.get("bland") or {}
        a["recepcion"] = bool(bl.get("recepcion", False))
        a["recados"] = bl.get("recados", "app") if bl.get("recados") in ("app", "llamada", "urgente") else "app"
        a["mi_numero"] = str(bl.get("mi_numero") or "")
        a["voz_llamadas"] = str(bl.get("voz") or "")
        try:
            from nucleo import llamadas as _LL
            a["numero_onix"] = str(bl.get("numero_onix") or _LL.NUMERO_ONIX or "")
        except Exception:
            a["numero_onix"] = ""
        a["tema"] = cfg.get("tema", "oscuro")
        minutos = cfg.get("aprobar_claude_desde_cel_min", 2)
        a["claude_cel"] = 0 if minutos is None else int(minutos) * 60
        a["limpiar_ruido"] = bool(cfg.get("limpiar_ruido", True))
        a["idioma_grabaciones"] = cfg.get("idioma_grabaciones", "auto") if cfg.get("idioma_grabaciones") in ("es", "en", "de") else "auto"
        a["hablantes"] = bool(_sub(cfg, "hablantes").get("activo", True))

    def manana():
        m = cfg.get("resumen_manana") or {"activo": True, "hora": "07:30"}
        a["resumen_activo"] = bool(m.get("activo", True))
        a["resumen_hora"] = _hora(m.get("hora")) or "07:30"
        n = cfg.get("resumen_noche") or {"activo": True, "hora": "21:30"}
        a["noche_resumen"] = bool(n.get("activo", True))
        a["noche_resumen_hora"] = _hora(n.get("hora")) or "21:30"
        for k in ("timers_sonar", "alarmas_sonar"):    # dónde suenan los timers y alarmas que le pides a Ónix
            v = cfg.get(k)
            a[k] = [x for x in ("pin", "cel", "pc") if x in v] if isinstance(v, list) and v else ["pin", "cel", "pc"]
        from nucleo import clima as CL
        a["ciudad"] = CL.ciudad_de_cfg(cfg)["nombre"]
        a["zona_horaria"] = str(cfg.get("zona_horaria") or "")

    def alarmas():
        # no hay alarmas que se repitan en recordatorios.json (solo de una vez): las de la app viven en alarmas_cel
        a["alarmas"] = [x for x in (cfg.get("alarmas_cel") or []) if isinstance(x, dict)]

    def pin():
        c = _sub(cfg, "pin")
        from nucleo import modulos as MO
        a["pin_activo"] = MO.activo(cfg, "pin")                     # sin Pin, la app no enseña su sección
        a["volver"] = max(15, int(c.get("volver", 20)))
        a["dormir"] = int(c.get("dormir", 60))
        a["pin_contesta"] = c.get("contesta") if c.get("contesta") in ("silencio", "poco", "habla") else "poco"
        a["notif_pin"] = bool(c.get("notificaciones", True))
        a["noche_activa"] = bool(c.get("noche_activa", True))
        a["noche_desde"] = int(c.get("noche_desde", 23))
        a["noche_hasta"] = int(c.get("noche_hasta", 7))
        a["pin_nube"] = bool(c.get("nube", True))
        a["pin_actualizar_solo"] = bool(c.get("actualizar_solo", True))
        p = getattr(cerebro, "pin", None)
        a["pin_cerca"] = bool(p and p.cerca())
        if not a["pin_activo"] and p:                  # ya conectó un Pin aunque no prendió el módulo: que sí lo vea
            try:
                a["pin_activo"] = bool(p.latido_pin().get("pin_visto"))
            except Exception:
                pass
        a["pin_wifi"] = None                        # el Pin no le dice a Ónix a qué red está conectado

    def avisos():
        p = _sub(cfg, "pushover")
        a["pushover"] = bool(p.get("usuario") and p.get("token"))   # solo si están, nunca su valor
        a["ntfy"] = bool(_sub(cfg, "ntfy").get("listo"))
        a["repetir_alarma"] = int(p.get("cada", 10))
        a["walkie_pc_silencio"] = bool(_sub(cfg, "walkie_pc").get("silencio"))

    def notif():
        from nucleo.notificaciones import DEFECTO
        n = _sub(cfg, "notificaciones")
        a["notif_win"] = bool(n.get("activo", True))
        a["notif_reenviar"] = bool(n.get("reenviar", False))
        a["notif_apps"] = [str(x) for x in (n.get("apps") or DEFECTO)]

    def cuentas():
        from nucleo import google as G
        correo = str(_sub(cfg, "gmail").get("correo") or "")
        a["gmail"] = correo if correo and G.gmail_conectado(cfg) else ""
        if not a["gmail"]:                            # con «Conectar Google» (de un toque): la cuenta que conectó
            try:
                from nucleo import claves_cel as CC
                g = (CC.conexion_estado() or {}).get("google") or {}
                if g.get("conectado"):
                    a["gmail"] = str(g.get("cuenta") or "Conectado")
            except Exception:
                pass
        a["calendario"] = G.calendario_conectado(cfg)
        a["canvas"] = bool(_sub(cfg, "canvas").get("ical"))
        a["canvas_avisar"] = bool(_sub(cfg, "canvas").get("avisar", True))

    def spotify():
        sp = getattr(cerebro, "spotify", None)
        a["spotify"] = bool(sp and sp.conectado())
        a["spotify_suena"] = ""
        if a["spotify"]:
            caja = {}

            def pedir():                              # le pregunta a Spotify, pero sin detener los ajustes
                try:
                    caja["t"] = sp.actual()
                except Exception:
                    pass
            h = threading.Thread(target=pedir, daemon=True)
            h.start()
            h.join(2.5)
            t = caja.get("t")
            if t and t.get("sonando"):
                a["spotify_suena"] = " · ".join(x for x in (t.get("nombre"), t.get("artistas")) if x)

    def contactos():
        from nucleo import rutas
        try:
            d = json.loads(rutas.dato("contactos.json").read_text(encoding="utf-8"))
        except Exception:
            d = {}
        nombres = sorted((str(k) for k in d) if isinstance(d, dict) else [], key=str.lower)
        a["contactos"] = len(nombres)
        a["contactos_lista"] = nombres                 # solo los nombres, los números se quedan en la PC

        def fin(v):
            n = v.get("numero") if isinstance(v, dict) else v
            n = re.sub(r"\D", "", str(n or ""))
            return n[-4:] if n else ""
        a["contactos_detalle"] = [{"nombre": k, "fin": fin(d[k])} for k in nombres] if isinstance(d, dict) else []

    def escuela():
        a["repaso"] = bool(_sub(cfg, "estudio").get("avisar", True))
        s = _sub(cfg, "plan_semana")
        a["semana"] = bool(s.get("activo", True))
        a["semana_entre"] = _horario(s.get("entre_semana", "16:00-22:00"))
        a["semana_fin"] = _horario(s.get("fin_de_semana", "10:00-14:00,16:00-20:00"))
        a["semana_max"] = _entero(s.get("max_horas_dia", 4)) or 4

    def compras():
        from nucleo import compras as CO
        c = CO.conf(cfg)                                # solo activo y topes; la tarjeta ni se asoma
        a["compras"] = c["activo"]
        a["tope_compra"] = int(c["tope_compra"])
        a["tope_mes"] = int(c["tope_mes"])
        try:                                            # pagos arriba de esto: el «sí» solo vale desde la app del cel
            a["aprobar_cel_desde"] = int(float((cfg.get("compras") or {}).get("aprobar_cel_desde") or 0))
        except (TypeError, ValueError):
            a["aprobar_cel_desde"] = 0

    def extras():
        a["gamz"] = bool(_sub(cfg, "gamz").get("seguimiento", True))
        a["pedidos"] = bool(_sub(cfg, "pedidos").get("activo", False))
        a["gamz_prospectos"] = None
        a["precios"] = 0
        try:
            from nucleo import gamz as GZ
            a["gamz_prospectos"] = sum(1 for p in GZ.lista() if p.get("etapa") not in ("cliente", "perdido"))
        except Exception as e:
            log.debug("Ajustes del cel, GAMZ: %s", e)
        try:
            from nucleo import precios as PR
            a["precios"] = len(PR.lista() or [])
        except Exception as e:
            log.debug("Ajustes del cel, precios: %s", e)

    def grabaciones():
        a["voces"] = None
        try:
            from nucleo import hablantes as H
            a["voces"] = len(H.voces() or {})
        except Exception as e:
            log.debug("Ajustes del cel, voces: %s", e)
        try:
            voc = json.loads((Path.home() / ".onix" / "vocabulario.json").read_text(encoding="utf-8"))
        except Exception:
            voc = {}
        a["vocabulario"] = {str(m): [str(x) for x in ls] for m, ls in (voc.items() if isinstance(voc, dict) else [])
                            if m != "_todas" and isinstance(ls, list) and ls}

    def claves():                                 # solo si están puestas, nunca su valor
        from nucleo import claves_cel as CC
        a["claves"] = CC.estado(cfg)
        import os as _os                               # ¿ya tiene con qué pensar? (su Claude, o la llave de GAMZ del plan)
        a["claude_listo"] = bool(str(cfg.get("api_key") or "").strip() or _os.environ.get("ANTHROPIC_API_KEY")
                                 or _os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"))
        from nucleo import llave_gamz as LG            # cliente de GAMZ: piensa con la llave de Alex, no se le pide cuenta
        a["llave_gamz"] = bool(LG.llave())
        try:                                          # Google y Spotify de un toque (por el portal de GAMZ)
            a["conexiones"] = CC.conexion_estado()
        except Exception:
            a["conexiones"] = None
        try:                                      # con qué voces está hablando ahorita (Microsoft o Piper)
            from nucleo import tts as TTS
            a["voz_motor"] = TTS.familia(cfg)
        except Exception:
            a["voz_motor"] = "ms"

    def tu():                                     # quién eres, cómo se llama tu asistente y qué módulos usas
        from nucleo import modulos as MO
        a["usuario"] = str(cfg.get("usuario") or "")
        a["sobre_mi"] = str(cfg.get("sobre_mi") or "")
        a["asistente"] = str(cfg.get("nombre") or "Ónix")
        a["modulos"] = MO.todos(cfg)
        a["escuela_portal"] = str(_sub(cfg, "escuela").get("portal") or "")
        a["matricula"] = str(_sub(cfg, "escuela").get("matricula") or "")
        a["negocio_nombre"] = str(_sub(cfg, "negocio").get("nombre") or "")
        a["bienvenida_hecha"] = bool(cfg.get("bienvenida_hecha", False))
        a["tiene_pc"] = tiene_pc()
        a["rutinas"] = [{k: r.get(k) for k in ("nombre", "frases", "pasos", "decir", "hora", "dias")}
                        for r in __import__("nucleo.rutinas", fromlist=["x"]).lista(cfg) if isinstance(r, dict)]

    for fn in (general, manana, alarmas, pin, avisos, notif, cuentas, spotify, contactos, escuela,
               compras, extras, grabaciones, claves, tu):
        parte(fn)
    return a


# ---------------------------------------------------------------- guardar
def _uno_de(*opciones):
    def v(x):
        if isinstance(x, bool) or x not in opciones:
            raise ValueError
        return x
    return v


def _bool(x):
    if not isinstance(x, bool):
        raise ValueError
    return x


def _hora_ok(x):
    h = _hora(x)
    if not h:
        raise ValueError
    return h


def _hora_dia(x):
    n = _entero(x)
    if n is None or not 0 <= n <= 23:
        raise ValueError
    return n


def _entre(minimo, maximo):
    def v(x):
        n = _entero(x)
        if n is None or not minimo <= n <= maximo:
            raise ValueError
        return n
    return v


def _int_de(*opciones):
    def v(x):
        n = _entero(x)
        if n not in opciones:
            raise ValueError
        return n
    return v


def _mapa(tabla):
    def v(x):
        if isinstance(x, bool) or x not in tabla:
            raise ValueError
        return tabla[x]
    return v


def _alarmas(x):
    """La lista completa de alarmas de la app, revisada pieza por pieza (si una viene rara, no se guarda nada)."""
    if not isinstance(x, list) or len(x) > 30:
        raise ValueError
    salida, ids = [], set()
    for al in x:
        if not isinstance(al, dict):
            raise ValueError
        aid = re.sub(r"[^\w-]", "", str(al.get("id") or ""))[:40] or f"n{int(time.time() * 1000)}{len(salida)}"
        if aid in ids:
            raise ValueError
        ids.add(aid)
        dias = al.get("dias") or []
        if not isinstance(dias, list) or any(_entero(d) is None or not 0 <= _entero(d) <= 6 for d in dias):
            raise ValueError
        sonar = al.get("sonar") or []
        if not isinstance(sonar, list) or any(s not in ("pin", "cel", "pc") for s in sonar):
            raise ValueError
        salida.append({"id": aid, "hora": _hora_ok(al.get("hora")), "dias": sorted({_entero(d) for d in dias}),
                       "nombre": re.sub(r"\s+", " ", str(al.get("nombre") or "")).strip()[:40],
                       "on": _bool(al.get("on", True)), "sonar": [s for s in ("pin", "cel", "pc") if s in sonar]})
    return sorted(salida, key=lambda y: y["hora"])


def _es_cliente():
    """¿Este Ónix es el de un cliente en el servidor (usuario onix-<nombre>, de clientes.py)? La app le esconde lo que
    solo existe en la instalación de Alex (su escritorio de la nube, PC y nube por SSH)."""
    import getpass
    import os
    try:
        return bool(os.environ.get("ONIX_NUBE")) and getpass.getuser().startswith("onix-")
    except Exception:
        return False


def tiene_pc():
    """¿Este Ónix tiene una PC? En la PC, sí. En la nube: si alguna PC ha latido en los últimos 30 días."""
    import os
    if not os.environ.get("ONIX_NUBE"):
        return True
    try:
        import urllib.request
        from nucleo import nube_segura as NS
        from nucleo import rutas
        con = json.loads((rutas.DATOS / "nube_conexion.json").read_text(encoding="utf-8-sig"))
        url = (con.get("url_local") or con.get("url") or "").rstrip("/")
        req = urllib.request.Request(url + "/api/pc", headers={"Authorization": f"Bearer {con.get('token', '')}"})
        with NS.abrir(req, timeout=3) as r:
            d = json.loads(r.read() or b"{}")
        return d.get("hace") is not None and float(d["hace"]) < 30 * 86400
    except Exception:
        return True                     # si no se pudo saber, como si hubiera PC: así nada se queda sin pasarle


def _texto_corto(maximo, vacio_ok=True):
    def v(x):
        if not isinstance(x, str):
            raise ValueError
        x = re.sub(r"\s+", " ", x).strip()
        if len(x) > maximo or (not x and not vacio_ok):
            raise ValueError
        return x
    return v


def _modulos(x):
    """{nombre: true/false} (o como los enseña la app: {nombre: {"activo": true, ...}})."""
    from nucleo import modulos as MO
    if not isinstance(x, dict):
        raise ValueError
    out = {}
    for k, v in x.items():
        v = v.get("activo") if isinstance(v, dict) else v
        if k not in MO.MODULOS or not isinstance(v, bool):
            raise ValueError
        out[k] = v
    return out


def _portal(x):
    x = _texto_corto(200)(x)
    if x and not re.fullmatch(r"(https?://)?[\w.-]+\.[a-z]{2,}(/\S*)?", x, re.I):
        raise ValueError
    return x


def _rutinas(x):
    """La lista completa de rutinas desde la app (crear, editar, borrar). Cada paso se dice como a Ónix."""
    if not isinstance(x, list) or len(x) > 40:
        raise ValueError
    out = []
    for r in x:
        if not isinstance(r, dict):
            raise ValueError
        nombre = _texto_corto(40, vacio_ok=False)(r.get("nombre") or "")
        if not isinstance(r.get("frases") or [], list) or not isinstance(r.get("pasos") or [], list):
            raise ValueError
        frases = [_texto_corto(80)(f) for f in (r.get("frases") or []) if isinstance(f, str) and f.strip()][:8]
        pasos = [_texto_corto(200)(f) for f in (r.get("pasos") or []) if isinstance(f, str) and f.strip()][:20]
        hora = r.get("hora") or ""
        if hora and not _hora(hora):
            raise ValueError
        dias = r.get("dias") or []
        if not isinstance(dias, list) or any(not isinstance(d, int) or isinstance(d, bool) or not 0 <= d <= 6 for d in dias):
            raise ValueError
        uno = {"nombre": nombre, "frases": frases or [nombre.lower()], "pasos": pasos,
               "decir": _texto_corto(160)(r.get("decir") or "")}
        if hora and dias:
            uno.update(hora=_hora(hora), dias=sorted(set(dias)))
        out.append(uno)
    return out


def _tel(x):
    """Tu cel para que Ónix te llame con los recados: 10 dígitos o con lada de país -> +52..."""
    from nucleo.llamadas import numero_e164
    if x in ("", None):
        return ""
    n = numero_e164(str(x))
    if not n:
        raise ValueError("número")
    return n


def _ciudad(x):
    if not isinstance(x, str) or not x.strip() or len(x) > 60:
        raise ValueError
    return x.strip()


def _zona(x):
    """La zona horaria del cel (Intl de la app), p. ej. «Europe/Zurich»: tiene que existir en el sistema."""
    x = str(x or "").strip()
    if not re.fullmatch(r"[A-Za-z_]+(/[A-Za-z0-9_+-]+){1,2}|UTC", x) or len(x) > 50:
        raise ValueError("zona")
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(x)
    except Exception:
        raise ValueError("zona")
    return x


def aplicar_zona(zona):
    """En la nube (el Ónix de un cliente que vive en otro país): sus alarmas, recordatorios y su Resumen de hoy van a
    SU hora. Se aplica al momento en este proceso (sin reiniciar)."""
    import os
    import time as _t
    if not zona or not os.environ.get("ONIX_NUBE") or not hasattr(_t, "tzset"):
        return False
    try:
        _zona(zona)
    except ValueError:
        return False
    os.environ["TZ"] = zona
    _t.tzset()
    log.info("Zona horaria: %s", zona)
    return True


# app -> (clave de config, subclave o None, validar/convertir, ¿pide reiniciar?)
# es la lista blanca: lo que no esté aquí no se guarda
CLAVES = {
    "modo": ("modo_app", None, _uno_de("completo", "sencillo"), False),
    "habla": ("habla", None, _uno_de("callado", "breve", "platicador"), False),
    "tono": ("tono", None, _uno_de("respetuoso", "casual", "compa"), False),
    "velocidad": ("velocidad_voz", None, _mapa(VELOCIDAD_A_CFG), True),
    "voz": ("voz", None, _uno_de(*VOCES), True),
    "cerebro": ("cerebro", None, _mapa(CEREBRO_A_CFG), False),
    "tareas": ("modelo_tareas", None, _uno_de("opus", "sonnet"), False),
    "proyectos_esfuerzo": ("esfuerzo_proyectos", None, _uno_de("medium", "high"), False),
    "corrector": ("corrector", None, _bool, False),
    "solo_mi_voz": ("solo_mi_voz", None, _bool, False),
    "interrumpir": ("interrumpir_hablando", None, _bool, True),
    "followup": ("followup_automatico", None, _bool, True),
    "contar_horas": ("contar_horas", None, _bool, True),
    "resumen_activo": ("resumen_manana", "activo", _bool, False),
    "resumen_hora": ("resumen_manana", "hora", _hora_ok, False),
    "noche_resumen": ("resumen_noche", "activo", _bool, False),
    "noche_resumen_hora": ("resumen_noche", "hora", _hora_ok, False),
    "timers_sonar": ("timers_sonar", None, lambda v: _lugares(v), False),
    "alarmas_sonar": ("alarmas_sonar", None, lambda v: _lugares(v), False),
    "ciudad": ("ciudad", None, _ciudad, False),
    "zona_horaria": ("zona_horaria", None, _zona, False),   # la manda la app sola (la del cel del cliente)        # se busca en internet antes de guardarla (abajo)
    "alarmas": ("alarmas_cel", None, _alarmas, False),
    "volver": ("pin", "volver", _int_de(5, 8, 15, 20, 30, 60), False),
    "dormir": ("pin", "dormir", _int_de(0, 30, 60, 120, 300), False),
    "pin_contesta": ("pin", "contesta", _uno_de("silencio", "poco", "habla"), False),
    "notif_pin": ("pin", "notificaciones", _bool, False),
    "noche_activa": ("pin", "noche_activa", _bool, False),
    "noche_desde": ("pin", "noche_desde", _hora_dia, False),
    "noche_hasta": ("pin", "noche_hasta", _hora_dia, False),
    "pin_nube": ("pin", "nube", _bool, False),
    "silencio_activo": ("silencio", "activo", _bool, False),
    "silencio_desde": ("silencio", "desde", _hora_dia, False),
    "silencio_hasta": ("silencio", "hasta", _hora_dia, False),
    "pausa_activa": ("pausa", "activa", _bool, False),
    "pausa_minutos": ("pausa", "minutos", _int_de(15, 30, 45, 60, 90), False),
    "pausa_ordenes": ("pausa", "ordenes", _int_de(0, 15, 25, 40), False),
    "pin_actualizar_solo": ("pin", "actualizar_solo", _bool, False),
    "audio_al_cel": ("audio_al_cel", None, _uno_de("pedido", "siempre", "nunca"), False),
    "notif_win": ("notificaciones", "activo", _bool, True),
    "notif_reenviar": ("notificaciones", "reenviar", _bool, False),
    "canvas_avisar": ("canvas", "avisar", _bool, False),
    "recepcion": ("bland", "recepcion", _bool, False),
    "recados": ("bland", "recados", _uno_de("app", "llamada", "urgente"), False),
    "mi_numero": ("bland", "mi_numero", _tel, False),
    "voz_llamadas": ("bland", "voz", _texto_corto(80), False),
    "repaso": ("estudio", "avisar", _bool, False),
    "semana": ("plan_semana", "activo", _bool, False),
    "semana_max": ("plan_semana", "max_horas_dia", _entre(1, 12), False),
    "compras": ("compras", "activo", _bool, False),
    "tope_compra": ("compras", "tope_compra", _entre(0, 1_000_000), False),
    "tope_mes": ("compras", "tope_mes", _entre(0, 1_000_000), False),
    "aprobar_cel_desde": ("compras", "aprobar_cel_desde", _entre(0, 1_000_000), False),
    "gamz": ("gamz", "seguimiento", _bool, False),
    "claude_cel": ("aprobar_claude_desde_cel_min", None, _mapa(CLAUDE_A_CFG), False),
    "hablantes": ("hablantes", "activo", _bool, False),
    "limpiar_ruido": ("limpiar_ruido", None, _bool, False),
    "idioma_grabaciones": ("idioma_grabaciones", None, _uno_de("auto", "es", "en", "de"), False),
    "pedidos": ("pedidos", "activo", _bool, False),
    "mostrar": ("mostrar", None, _uno_de("siempre", "hover", "oculto"), False),
    "tamano": ("tamano", None, _uno_de("chico", "mediano", "grande"), False),
    "tema": ("tema", None, _uno_de("oscuro", "claro", "sistema"), False),
    "color_isla": ("color_isla", None, _uno_de("lila", "orquidea", "chicle", "perla"), False),
    "uso_isla": ("uso_isla", None, _bool, False),
    "gomita_colores": ("gomita_colores", None, _bool, False),
    "cerebro_modo": ("cerebro_modo", None, _uno_de("onix", "privado", "sin_filtros"), False),
    "sin_filtros_acepto": ("sin_filtros_acepto", None, _bool, False),
    "cerebro_chat_aparte": ("cerebro_chat_aparte", None, _bool, False),   # el chat de la app, aparte de tus compus
    "cerebro_modo_chat": ("cerebro_modo_chat", None, _uno_de("onix", "privado", "sin_filtros"), False),
    "isla_nivel": ("isla_nivel", None, _uno_de("alto", "maximo"), False),
    "abrir_al_iniciar": ("abrir_al_iniciar", None, _bool, False),     # lo aplica cambio_ajuste (el acceso de Windows)
    # tú y tu asistente (la bienvenida y Ajustes > Tú)
    "usuario": ("usuario", None, _texto_corto(40), False),
    "sobre_mi": ("sobre_mi", None, _texto_corto(160), False),
    "asistente": ("nombre", None, _texto_corto(20, vacio_ok=False), False),
    "modulos": ("modulos", None, _modulos, False),
    "escuela_portal": ("escuela", "portal", _portal, False),
    "matricula": ("escuela", "matricula", _texto_corto(20), False),
    "negocio_nombre": ("negocio", "nombre", _texto_corto(60), False),
    "bienvenida_hecha": ("bienvenida_hecha", None, _bool, False),
    "walkie_pc_silencio": ("walkie_pc", "silencio", _bool, False),
    "rutinas": ("rutinas", None, _rutinas, False),
}


def _escribir(cerebro, cfg, clave, valor):
    """Igual que la ventana de Ajustes: guarda en config.json y avisa a Ónix para que lo aplique."""
    guardar_cfg = getattr(cerebro, "_guardar_config", None)
    if guardar_cfg:
        guardar_cfg(clave, valor)
    else:                                          # sin el cerebro completo: como VentanaAjustes.set
        from nucleo import rutas
        cfg[clave] = valor
        rutas.CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    aplicar = getattr(cerebro, "cambio_ajuste", None)
    if aplicar:
        try:
            aplicar(clave, valor)
        except Exception as e:
            log.warning("Ajustes del cel, aplicar %s: %s", clave, e)


def _lugares(v):
    if not isinstance(v, list):
        raise ValueError("lista")
    out = [x for x in ("pin", "cel", "pc") if x in v]
    if not out:
        raise ValueError("vacía")
    return out


def _contacto(cerebro, c):
    """{"accion": "poner"|"quitar", "nombre", "numero"} -> contactos.json (lo mismo que «guarda a Ana, 442...»)."""
    from nucleo import rutas
    if not isinstance(c, dict):
        return {"ok": False, "error": "Contacto raro"}
    nombre = re.sub(r"\s+", " ", str(c.get("nombre") or "")).strip()[:40]
    if not nombre:
        return {"ok": False, "error": "Ponle nombre"}
    ruta = rutas.dato("contactos.json")
    try:
        d = json.loads(ruta.read_text(encoding="utf-8"))
        d = d if isinstance(d, dict) else {}
    except Exception:
        d = {}
    previo = next((k for k in d if k.lower() == nombre.lower()), None)
    if c.get("accion") == "quitar":
        if previo is None:
            return {"ok": False, "error": "Ese contacto ya no está"}
        d.pop(previo)
        aviso = f"Quité a {previo}"
    else:
        numero = re.sub(r"[\s\-().]", "", str(c.get("numero") or ""))
        if not re.fullmatch(r"\+?\d{10,13}", numero):
            return {"ok": False, "error": "El número debe tener 10 dígitos (o con lada de país)"}
        if len(numero) == 10:
            numero = "52" + numero                   # México por defecto, como WhatsApp lo quiere
        numero = numero.lstrip("+")
        antes = str(c.get("antes") or "").strip()
        if antes and antes != nombre and antes in d:      # le cambiaste el nombre
            previo = previo or antes
            d.pop(antes)
        elif previo and previo != nombre:
            d.pop(previo)
        anterior = d.get(nombre)
        d[nombre] = {**anterior, "numero": numero} if isinstance(anterior, dict) else numero
        aviso = f"Listo, {nombre} quedó en tus contactos"
    rutas.DATOS.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        if hasattr(cerebro, "cambio_ajuste"):
            cerebro.cambio_ajuste("contactos", d)
    except Exception as e:
        log.debug("contactos: %s", e)
    return {"ok": True, "aviso": aviso}


# Cómo viene Ónix de fábrica. No entran tus datos: modo de la app, ciudad, alarmas, contactos, claves, firma,
# plantillas ni los topes de compras (eso de dinero lo cambias tú a propósito).
PREDETERMINADOS = {
    "habla": "breve", "tono": "casual", "velocidad": "+8%", "voz": "es-MX-DaliaNeural", "cerebro": "auto", "tareas": "opus",
    "corrector": True, "solo_mi_voz": False, "interrumpir": True, "followup": True, "contar_horas": True,
    "audio_al_cel": "pedido", "mostrar": "siempre", "tamano": "mediano", "tema": "oscuro", "claude_cel": 120,
    "limpiar_ruido": True, "idioma_grabaciones": "auto", "hablantes": True, "resumen_activo": True, "resumen_hora": "07:30",
    "noche_resumen": True, "noche_resumen_hora": "21:30", "timers_sonar": ["pin", "cel", "pc"],
    "alarmas_sonar": ["pin", "cel", "pc"], "volver": 20, "dormir": 60, "notif_pin": True, "noche_activa": True,
    "noche_desde": 23, "noche_hasta": 7, "pin_nube": True, "pin_actualizar_solo": True, "notif_win": True, "notif_reenviar": False,
    "canvas_avisar": True, "repaso": True, "semana": True, "semana_max": 4, "gamz": True, "pedidos": False,
}


# ------------------------------------------------------------------ cuándo cambió cada ajuste
# Para que entre compus y nube gane el cambio MÁS NUEVO: antes la Mac copiaba lo de la nube cada 5 min aunque lo de la
# nube fuera más viejo, y lo que pusiste («Callado») regresaba solo a «Platicador» al reiniciar.
def _archivo_tiempos():
    from nucleo import rutas
    return rutas.DATOS / "ajustes_tiempos.json"


def tiempos():
    try:
        d = json.loads(_archivo_tiempos().read_text(encoding="utf-8"))
        return {str(k): float(v) for k, v in d.items()} if isinstance(d, dict) else {}
    except Exception:
        return {}


def marcar(claves, t=None):
    """Anota que estos ajustes (claves de la app) cambiaron ahora (o en t, si vienen de otra compu con su hora)."""
    claves = [k for k in claves if k in CLAVES]
    if not claves:
        return
    import time as _t
    d = tiempos()
    for k in claves:
        d[k] = float(t if t is not None else _t.time())
    try:
        a = _archivo_tiempos()
        a.parent.mkdir(parents=True, exist_ok=True)
        tmp = a.with_name(a.name + ".tmp")
        tmp.write_text(json.dumps(d), encoding="utf-8")
        import os as _os
        _os.replace(tmp, a)
    except OSError as e:
        log.debug("Ajustes, tiempos: %s", e)


def clave_de_config(clave_cfg):
    """La clave de la app de un ajuste de config.json de primer nivel («habla» -> «habla»), o None."""
    for k, (clave, sub, _v, _p) in CLAVES.items():
        if clave == clave_cfg and sub is None:
            return k
    return None


def guardar(cerebro, cambios):
    """Aplica lo que cambiaste en la app. {"ok": True} y, si toca, "aviso" (reiniciar, valor raro, etc.)."""
    if not isinstance(cambios, dict) or len(cambios) > 41:
        return {"ok": False, "error": "Cambios raros, no guardé nada"}
    cambios = dict(cambios)
    _hora_de = cambios.pop("_t", None)                 # viene de otra compu: se guarda con SU hora, no con la de ahora
    try:
        _hora_de = float(_hora_de) if _hora_de is not None else None
    except (TypeError, ValueError):
        _hora_de = None
    cfg = _cfg(cerebro)
    avisos, ignoradas = [], []
    if "contacto" in cambios:                      # agregar, cambiar o quitar un contacto de WhatsApp
        r = _contacto(cerebro, cambios.pop("contacto"))
        if not cambios:
            return r
        if r.get("aviso"):
            avisos.append(r["aviso"])
    red = cambios.pop("conexion_url", None)            # botón «Conectar Google / Spotify» (de un toque, por el portal)
    if red in ("google", "spotify"):
        from nucleo import claves_cel as CC
        url = CC.conexion_url(red)
        return {"ok": bool(url), "url": url} if url else {"ok": False, "error": "Esta Ónix no tiene conexiones de un toque"}
    red = cambios.pop("conexion_quitar", None)
    if red in ("google", "spotify"):
        from nucleo import claves_cel as CC
        try:
            CC.conexion_quitar(red)
        except Exception as e:
            return {"ok": False, "error": f"No pude desconectarlo: {e}"}
        return {"ok": True, "aviso": "Listo, lo desconecté"}
    if cambios.pop("spotify_conectar", None) is True:   # botón Conectar de Ajustes › Spotify: el login se abre en la compu
        import os
        if os.environ.get("ONIX_NUBE"):                 # la nube no tiene pantalla: esto lo hace la compu (se le pasa)
            return {"ok": True}
        sp = getattr(cerebro, "spotify", None)
        if not sp or not hasattr(cerebro, "cambio_ajuste"):
            return {"ok": False, "error": "Spotify se conecta desde una compu con Ónix prendida (PC o Mac)"}
        if not sp.client_id():
            return {"ok": False, "error": "Primero pon el Client ID de Spotify"}
        import platform
        cerebro.cambio_ajuste("spotify_conectar", True)
        equipo = platform.node().split(".")[0] or "tu compu"
        return {"ok": True, "aviso": f"Se abrió Spotify en {equipo}: entra ahí y dale Aceptar"}
    if cambios.pop("predeterminados", None) is True:   # «Regresar a como venía»: lo de tus datos no se toca
        cambios = {**PREDETERMINADOS, **cambios}
        log.info("Ajustes del cel: regresé los ajustes a como venían")
    with _candado:
        nuevos = {}                                    # clave de config -> valor nuevo (los dicts ya mezclados)
        reiniciar = False
        for k, v in cambios.items():
            if not isinstance(k, str) or k not in CLAVES:
                ignoradas.append(str(k)[:40])
                if isinstance(k, str) and _SECRETO.search(k):
                    log.warning("Ajustes del cel: alguien quiso cambiar %r, eso solo se hace en la PC", k[:40])
                continue
            clave, sub, validar, pide = CLAVES[k]
            try:
                valor = validar(v)
            except (ValueError, TypeError):
                ignoradas.append(k)
                avisos.append("Ese valor no es válido, no lo guardé")
                continue
            if k == "ciudad":                         # como la PC: se busca para tener sus coordenadas del clima
                from nucleo import clima as CL
                if valor == CL.ciudad_de_cfg(cfg)["nombre"]:
                    continue
                try:
                    hallada = CL.buscar_ciudad(valor)
                except Exception:
                    avisos.append("Sin internet, no pude buscar esa ciudad")
                    continue
                if not hallada:
                    avisos.append("No encontré esa ciudad")
                    continue
                valor = hallada
            if k == "modulos":
                valor = {**_sub(cfg, "modulos"), **(nuevos.get("modulos") or {}), **valor}
            if sub:
                d = dict(nuevos.get(clave) or _sub(cfg, clave))
                if clave == "notificaciones" and sub == "activo" and bool(d.get("activo", True)) == valor:
                    pide = False                     # no cambió nada: no hace falta reiniciar
                d[sub] = valor
                valor = d
            elif pide and cfg.get(clave) == valor:
                pide = False
            nuevos[clave] = valor
            reiniciar = reiniciar or pide
        for clave, valor in nuevos.items():
            _escribir(cerebro, cfg, clave, valor)
        if nuevos:
            log.info("Ajustes desde el cel: %s", ", ".join(nuevos))
            marcar([k for k in cambios if k in CLAVES and k not in ignoradas], t=_hora_de)
        if {"usuario", "sobre_mi", "nombre", "modulos", "escuela", "negocio"} & set(nuevos):
            try:                                        # el cerebro lo toma ya
                from nucleo import perfil as PF
                PF.olvidar()
            except Exception as e:
                log.debug("Ajustes del cel, perfil: %s", e)
        if "zona_horaria" in nuevos and aplicar_zona(nuevos["zona_horaria"]):
            try:
                sincronizar_alarmas(cerebro)            # sus alarmas de la app, recalculadas a su hora
            except Exception as e:
                log.warning("Alarmas tras cambiar la zona: %s", e)
        if "alarmas_cel" in nuevos:
            try:
                sincronizar_alarmas(cerebro)            # que queden en la agenda ya, no en 5 minutos
            except Exception as e:
                log.warning("Alarmas de la app: %s", e)
        if "pin" in nuevos or "alarmas_cel" in nuevos:
            p = getattr(cerebro, "pin", None)
            if p:
                try:                                   # que el Pin pida su estado ya (trae volver, dormir, noche...)
                    p.agenda_cambio()
                except Exception as e:
                    log.debug("Ajustes del cel, Pin: %s", e)
    if ignoradas and not nuevos and not avisos:
        avisos.append("Eso solo se cambia en tu PC")
    r = {"ok": True}
    if reiniciar:
        avisos.insert(0, REINICIO)
    if avisos:
        r["aviso"] = avisos[0]
    if ignoradas:
        r["ignoradas"] = ignoradas
    return r


# ---------------------------------------------------------------- prueba (no toca nada de verdad)

# ------------------------------------------------------------------ alarmas que se repiten (las de la app)
def proxima(alarma, desde=None):
    """El siguiente epoch en que suena (o None). dias: 0=lunes ... 6=domingo; vacío = una vez."""
    import datetime as _dt
    ahora = _dt.datetime.fromtimestamp(desde or time.time())
    try:
        h, m = (int(x) for x in str(alarma.get("hora", "")).split(":"))
    except ValueError:
        return None
    dias = alarma.get("dias") or []
    for k in range(0, 8):
        d = (ahora + _dt.timedelta(days=k)).replace(hour=h, minute=m, second=0, microsecond=0)
        if d <= ahora:
            continue
        if not dias or d.weekday() in dias:
            return d.timestamp()
    return None


_candado_alarmas = threading.RLock()


def sincronizar_alarmas(cerebro):
    """Pone en la agenda de Ónix la siguiente vez que suena cada alarma de la app (con 30 h de anticipación), así
    suenan en el Pin, el cel y la PC con lo que ya existe, y el Pin las guarda aunque se apague la PC. Las que
    quitaste o cambiaste se cancelan. Las de una sola vez se apagan solas después de sonar."""
    agenda = getattr(cerebro, "agenda", None)
    if agenda is None:
        return
    with _candado_alarmas:
        cfg = getattr(cerebro, "cfg", None) or {}
        todas = [a for a in (cfg.get("alarmas_cel") or []) if isinstance(a, dict)]
        ahora, cambio, quiero = time.time(), False, {}
        for a in todas:
            if not a.get("on"):
                continue
            if not a.get("dias"):                       # una sola vez
                puesta = a.get("_puesta")
                if puesta and ahora > puesta + 60:      # ya sonó
                    a["on"] = False
                    a.pop("_puesta", None)
                    cambio = True
                    continue
                t = puesta or proxima(a)
                if t and not puesta:
                    a["_puesta"] = t
                    cambio = True
            else:
                t = proxima(a)
            if t and t - ahora < 30 * 3600 and t > ahora - 60:
                quiero[f"{a['id']}@{int(t)}"] = (a, t)
        hay = {r.get("cel_alarma"): r for r in agenda.pendientes() if r.get("cel_alarma")}
        for k, r in hay.items():
            if k not in quiero:
                agenda.cancelar(id_=r["id"])
        for k, (a, t) in quiero.items():
            if k not in hay and t > ahora:
                agenda.crear("alarma", t, a.get("nombre") or "Alarma", origen="app",
                             extra={"cel_alarma": k, "sonar": a.get("sonar") or ["pin", "cel"]})
        if cambio and hasattr(cerebro, "_guardar_config"):
            cerebro._guardar_config("alarmas_cel", todas)


def arrancar_alarmas(cerebro):
    import threading

    def vuelta():
        n = 0
        log.info("Ajustes de la app: reviso cada 30 s lo que llegue de la nube")
        while True:
            if n % 10 == 0:                         # cada 5 min
                try:
                    sincronizar_alarmas(cerebro)
                except Exception as e:
                    log.warning("Alarmas de la app: %s", e)
                try:                                # lo que cambiaste desde el cel con la PC apagada (por SSH)
                    from nucleo import claves_cel as CC
                    CC.aplicar_local(cerebro)
                except Exception as e:
                    log.warning("Cambios del cel pendientes: %s", e)
            try:                                    # PC de cliente: lo de la app le llega de su nube por HTTP
                from nucleo import claves_cel as CC
                CC.traer_http(cerebro)
            except Exception as e:
                log.warning("Cambios de la app (nube): %s", e)
            if n % 10 == 0:                         # tu segunda compu (la Mac): lo de la app desde tu nube, cada 5 min
                try:
                    from nucleo import claves_cel as CC
                    CC.traer_segunda(cerebro)
                except Exception as e:
                    log.warning("Mac, cambios de la app: %s", e)
            n += 1
            time.sleep(30)
    threading.Thread(target=vuelta, daemon=True, name="alarmas-cel").start()


if __name__ == "__main__":
    import os
    import sys
    import tempfile

    raiz = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(raiz))
    tmp = Path(tempfile.mkdtemp(prefix="onix-ajcel-"))
    os.environ["HOME"] = str(tmp)                     # todo lo de ~/.onix va a la carpeta temporal
    os.environ["USERPROFILE"] = str(tmp)
    (tmp / ".onix").mkdir()
    (tmp / ".onix" / "vocabulario.json").write_text(json.dumps(
        {"Cálculo integral": ["Sustitución trigonométrica", "Identidad pitagórica"], "_todas": ["Tec"]}), "utf-8")
    (tmp / ".onix" / "precios.json").write_text(json.dumps([{"url": "x"}, {"url": "y"}]), "utf-8")

    from nucleo import rutas
    rutas.DATOS = rutas.RECURSOS = tmp                # contactos.json y config.json, también en la temporal
    rutas.CONFIG = tmp / "config.json"
    (tmp / "contactos.json").write_text(json.dumps({"Rodrigo": "442", "mamá": "55", "Papá": "55"}), "utf-8")
    defaults = Path(os.environ.get("ONIX_DEFAULTS") or Path(__file__).resolve().parent.parent / "config.defaults.json")
    cfg = json.loads(defaults.read_text(encoding="utf-8"))
    cfg["pin_token"] = "SECRETO-PIN"
    cfg["api_key"] = "SECRETO-API"
    cfg["pushover"] = {"usuario": "SECRETO-PU", "token": "SECRETO-PT", "cada": 15}
    cfg["calendario"] = {"ical": "https://SECRETO-ICAL"}
    cfg["compras"]["tarjeta"] = "SECRETO-TARJETA"
    cfg["gmail"] = {"correo": "alguien@gmail.com"}

    from nucleo import clima as CL
    CL.buscar_ciudad = lambda n: {"nombre": "Monterrey", "lat": 25.67, "lon": -100.31} if "monte" in n.lower() else None

    class PinFalso:
        empujes = 0

        def cerca(self):
            return True

        def agenda_cambio(self):
            PinFalso.empujes += 1

    class CerebroFalso:
        def __init__(self, c):
            self.cfg, self.pin, self.spotify, self.aplicados = c, PinFalso(), None, []

        def _guardar_config(self, clave, valor):
            self.cfg[clave] = valor
            rutas.CONFIG.write_text(json.dumps(self.cfg, ensure_ascii=False, indent=2), encoding="utf-8")

        def cambio_ajuste(self, clave, valor):
            self.aplicados.append(clave)

    c = CerebroFalso(cfg)
    a = leer(c)
    falso = Path(__file__).resolve().parent.parent / "app_cel" / "falso.py"
    if falso.exists():                                 # mismas claves que el AJ del servidor falso de la app
        txt = falso.read_text(encoding="utf-8")
        ns = {}
        exec(txt[txt.index("AJ = {"):txt.index("\n\n\ndef wav")], ns)
        faltan, sobran = set(ns["AJ"]) - set(a), set(a) - set(ns["AJ"])
        assert not faltan and not sobran, (faltan, sobran)
        for k, v in ns["AJ"].items():
            if a[k] is not None and v is not None and k not in ("gamz_prospectos", "voces"):
                assert isinstance(a[k], type(v)) or (isinstance(v, (int, float)) and isinstance(a[k], (int, float))), k
    texto = json.dumps(a, ensure_ascii=False)
    assert "SECRETO" not in texto, "se coló un secreto"
    assert a["gmail"] == "" and a["calendario"] is True and a["pushover"] is True and a["repetir_alarma"] == 15
    assert a["contactos"] == 3 and a["contactos_lista"] == ["mamá", "Rodrigo", "Papá"]
    assert a["vocabulario"] == {"Cálculo integral": ["Sustitución trigonométrica", "Identidad pitagórica"]}
    assert a["precios"] == 2
    assert a["semana_fin"] == "10:00 a 14:00 y 16:00 a 20:00" and a["modo"] == "completo"

    r = guardar(c, {"habla": "callado", "volver": 15, "noche_desde": "22", "cerebro": "haiku", "claude_cel": 0})
    assert r == {"ok": True}, r
    assert cfg["pin"]["volver"] == 15 and cfg["pin"]["noche_desde"] == 22 and cfg["pin"]["puerto"] == 8766
    assert cfg["cerebro"] == "rapido" and cfg["aprobar_claude_desde_cel_min"] is None and PinFalso.empujes == 1
    r = guardar(c, {"velocidad": "+16%"})
    assert r["aviso"] == REINICIO and cfg["velocidad_voz"] == "+20%" and leer(c)["velocidad"] == "+16%"
    r = guardar(c, {"pin_token": "x", "api_key": "x", "pin_wifi": "x", "pushover": {}})
    assert r["aviso"] == "Eso solo se cambia en tu PC" and cfg["api_key"] == "SECRETO-API", r
    assert cfg["pin_token"] == "SECRETO-PIN"
    for malo in ({"velocidad": "+50%"}, {"noche_hasta": 24}, {"volver": True}, {"tope_mes": -5},
                 {"resumen_hora": "25:00"}, {"alarmas": [{"hora": "7:00", "dias": [9]}]}, {"compras": "si"}):
        r = guardar(c, malo)
        assert r["aviso"] == "Ese valor no es válido, no lo guardé", (malo, r)
    r = guardar(c, {"resumen_hora": "6:45", "resumen_activo": False, "modo": "sencillo", "tope_compra": 1000})
    assert cfg["resumen_manana"] == {"hora": "06:45", "activo": False} and cfg["modo_app"] == "sencillo"
    assert cfg["compras"]["tope_compra"] == 1000 and cfg["compras"]["tarjeta"] == "SECRETO-TARJETA"
    r = guardar(c, {"alarmas": [{"id": "a2", "hora": "9:30", "dias": [6, 5], "nombre": " Finde ", "on": False,
                                 "sonar": ["pin"]},
                                {"id": "a1", "hora": "06:45", "dias": [0, 1, 2, 3, 4], "nombre": "Tec", "on": True,
                                 "sonar": ["cel", "pin"]}]})
    al = leer(c)["alarmas"]
    assert [x["hora"] for x in al] == ["06:45", "09:30"] and al[1]["dias"] == [5, 6] and al[1]["nombre"] == "Finde"
    assert al[0]["sonar"] == ["pin", "cel"]
    assert guardar(c, {"ciudad": "Atlantis"})["aviso"] == "No encontré esa ciudad"
    assert guardar(c, {"ciudad": "Monterrey"}) == {"ok": True} and leer(c)["ciudad"] == "Monterrey"
    r = guardar(c, {"notif_win": False})
    assert r["aviso"] == REINICIO and cfg["notificaciones"] == {"activo": False}
    assert guardar(c, {"notif_win": False}) == {"ok": True}       # igual que antes: sin aviso de reiniciar
    guardado = json.loads(rutas.CONFIG.read_text(encoding="utf-8"))
    assert guardado["pin"]["volver"] == 15 and guardado["modo_app"] == "sencillo"
    guardar(c, {"tema": "claro"})
    assert c.aplicados[-1] == "tema" and cfg["tema"] == "claro"
    assert guardar(c, "no soy dict")["ok"] is False
    tope = cfg["compras"]["tope_compra"]
    guardar(c, {"predeterminados": True})
    d = leer(c)
    assert d["tema"] == "oscuro" and d["volver"] == 8 and d["modo"] == "sencillo" and d["ciudad"] == "Monterrey"
    assert cfg["compras"]["tope_compra"] == tope and len(d["alarmas"]) == 2 and d["notif_win"] is True
    print(f"ajustes_cel: todo bien ({len(a)} claves para la app, {len(CLAVES)} se pueden cambiar). Temporal: {tmp}")

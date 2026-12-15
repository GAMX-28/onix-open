"""Alarmas de verdad en tu celular con ntfy (app gratis para Android y iPhone, sin cuenta).

Los avisos de la app son notificaciones normales. ntfy, con prioridad máxima, en Android puede sonar como
alarma sin parar hasta que la quites ("Seguir sonando" en la prioridad más alta) y saltarse el No molestar.

- Ónix publica en un tema privado tuyo (un nombre largo al azar: nadie más lo conoce).
- Los botones "Ya" y "10 min más" de la notificación le contestan a Ónix por otro tema (<tema>-r), que Ónix
  escucha solo mientras hay una alarma pendiente.
"""
import json
import logging
import secrets
import threading
import time
import urllib.error
import urllib.request

log = logging.getLogger("onix")
SERVIDOR = "https://ntfy.sh"


def configuracion(cfg):
    """{"tema", "servidor"}; si no hay tema todavía, crea uno al azar y lo guarda en cfg."""
    n = cfg.get("ntfy")
    if not isinstance(n, dict):
        n = {}
    if not n.get("tema"):
        n["tema"] = "onix-" + secrets.token_hex(10)
        cfg["ntfy"] = n
        try:
            from nucleo import rutas
            rutas.CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as e:
            log.warning("No pude guardar el tema de ntfy: %s", e)
    return {"tema": n["tema"], "servidor": (n.get("servidor") or SERVIDOR).rstrip("/")}


def _post(url, cuerpo, timeout=10):
    req = urllib.request.Request(url, json.dumps(cuerpo).encode("utf-8"), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status


def alarma(cfg, titulo, texto, id_="", prioridad=5, botones=True):
    """Manda la alarma al celular. True si ntfy la recibió."""
    c = configuracion(cfg)
    cuerpo = {"topic": c["tema"], "title": titulo, "message": texto, "priority": prioridad}
    if botones and id_:
        respuesta = f"{c['servidor']}/{c['tema']}-r"
        cuerpo["actions"] = [
            {"action": "http", "label": "Ya", "url": respuesta, "method": "POST", "body": f"ok:{id_}", "clear": True},
            {"action": "http", "label": "10 min más", "url": respuesta, "method": "POST", "body": f"p:{id_}",
             "clear": True}]
    try:
        _post(c["servidor"], cuerpo)
        return True
    except Exception as e:
        log.warning("ntfy: no pude mandar la alarma al celular: %s", e)
        return False


class Respuestas:
    """Escucha los botones de la notificación ("Ya", "10 min más") mientras haga falta."""

    def __init__(self, cfg, al_responder):
        self.cfg = cfg
        self.al_responder = al_responder          # al_responder(accion, id_)  accion: "ok" | "p"
        self.hasta = 0.0
        self.hilo = None
        self.candado = threading.Lock()

    def escuchar(self, minutos=20):
        with self.candado:
            self.hasta = max(self.hasta, time.time() + minutos * 60)
            if self.hilo and self.hilo.is_alive():
                return
            self.hilo = threading.Thread(target=self._correr, daemon=True)
            self.hilo.start()

    def _correr(self):
        c = configuracion(self.cfg)
        desde = int(time.time()) - 5
        espera = 2
        while time.time() < self.hasta:
            try:
                url = f"{c['servidor']}/{c['tema']}-r/json?since={desde}"
                with urllib.request.urlopen(url, timeout=70) as r:      # ntfy manda "keepalive" cada ~45 s
                    espera = 2
                    for linea in r:
                        if time.time() > self.hasta:
                            return
                        try:
                            ev = json.loads(linea.decode("utf-8"))
                        except ValueError:
                            continue
                        if ev.get("event") != "message":
                            continue
                        desde = max(desde, int(ev.get("time", desde)) + 1)
                        accion, _, id_ = str(ev.get("message", "")).partition(":")
                        if accion in ("ok", "p"):
                            log.info("ntfy: tocaste %s en el celular", "Ya" if accion == "ok" else "10 min más")
                            try:
                                self.al_responder(accion, id_)
                            except Exception as e:
                                log.warning("ntfy respuesta: %s", e)
            except Exception as e:
                log.debug("ntfy escuchar: %s", e)
                time.sleep(espera)
                espera = min(60, espera * 2)


# ---------------------------------------------------------------- Pushover (iPhone: alarma aunque esté en silencio)
# ntfy en iPhone es una notificación normal: si tu cel está en silencio, no suena. Pushover tiene "alertas
# críticas" de iOS: con prioridad de emergencia suena aunque esté en silencio o en No molestar y repite cada
# 30 s hasta que le das "Acknowledge". (App de 5 USD una sola vez, 30 días gratis.)
PUSHOVER = "https://api.pushover.net/1"


def pushover(cfg):
    """(usuario, token) si ya pegaste tus llaves de Pushover, si no None."""
    p = cfg.get("pushover") or {}
    usuario, token = str(p.get("usuario", "")).strip(), str(p.get("token", "")).strip()
    return (usuario, token) if usuario and token else None


def _form(url, campos, timeout=10):
    import urllib.parse
    datos = urllib.parse.urlencode(campos).encode("utf-8")
    with urllib.request.urlopen(urllib.request.Request(url, datos), timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def alarma_pushover(cfg, titulo, texto, minutos=15):
    """Alarma de emergencia (suena y repite hasta que la atiendes). Regresa el recibo, o None."""
    llaves = pushover(cfg)
    if not llaves:
        return None
    try:
        r = _form(f"{PUSHOVER}/messages.json", {
            "token": llaves[1], "user": llaves[0], "title": titulo, "message": texto, "priority": 2,
            "retry": 30, "expire": max(60, int(minutos * 60)), "sound": "persistent"})
        return r.get("receipt")
    except Exception as e:
        log.warning("Pushover: no pude mandar la alarma: %s", e)
        return None


def validar_pushover(usuario, token):
    """¿Pushover acepta esa User Key con ese API Token? (True, "") sí; (False, por qué) no; (None, "") no se pudo
    saber (sin internet). No manda nada al cel."""
    try:
        r = _form(f"{PUSHOVER}/users/validate.json", {"token": token, "user": usuario})
    except urllib.error.HTTPError as e:            # Pushover contesta 400 con el motivo cuando algo está mal
        try:
            r = json.loads(e.read().decode("utf-8") or "{}")
        except Exception:
            return None, ""
    except Exception as e:
        log.info("Pushover: no pude revisar las llaves (%s)", e.__class__.__name__)
        return None, ""
    if r.get("status") == 1:
        return True, ""
    errores = " ".join(str(x) for x in (r.get("errors") or []))
    if "token" in errores and "invalid" in errores:
        return False, "Pushover dice que ese API Token no es válido (cópialo de pushover.net/apps, de la app que creaste)"
    if "user" in errores or "key" in errores:
        return False, "Pushover dice que esa User Key no es válida (es la que sale arriba en la app de Pushover)"
    return False, "Pushover no aceptó esas llaves" + (f": {errores}" if errores else "")


def aviso_pushover(cfg, titulo, texto, prioridad=0):
    """Un aviso normal de Pushover (un recordatorio): llega aunque la app de Ónix esté cerrada, sin repetir.
    True si salió."""
    llaves = pushover(cfg)
    if not llaves:
        return False
    try:
        r = _form(f"{PUSHOVER}/messages.json", {"token": llaves[1], "user": llaves[0], "title": titulo,
                                                "message": texto, "priority": prioridad})
        return r.get("status") == 1 or bool(r.get("request"))
    except Exception as e:
        log.info("Pushover: no salió el aviso (%s)", e.__class__.__name__)
        return False


def pushover_atendida(cfg, recibo):
    """True si ya le diste Acknowledge; False si sigue sonando; None si ya expiró o no se pudo saber."""
    llaves = pushover(cfg)
    if not llaves or not recibo:
        return None
    try:
        with urllib.request.urlopen(f"{PUSHOVER}/receipts/{recibo}.json?token={llaves[1]}", timeout=10) as r:
            d = json.loads(r.read().decode("utf-8"))
        if d.get("acknowledged"):
            return True
        return None if d.get("expired") else False
    except Exception as e:
        log.debug("Pushover recibo: %s", e)
        return False


def pushover_callar(cfg, recibo):
    """Deja de sonar en el celular (la apagaste en la PC o en la app)."""
    llaves = pushover(cfg)
    if not llaves or not recibo:
        return
    try:
        _form(f"{PUSHOVER}/receipts/{recibo}/cancel.json", {"token": llaves[1]})
    except Exception as e:
        log.debug("Pushover cancelar: %s", e)


# ---------------------------------------------------------------- avisos del teléfono (Web Push, por tu nube)
def _nube(cfg):
    """(url, token) de tu nube: config.json › nube, o nube_conexion.json junto a config.json."""
    n = cfg.get("nube") or {}
    if not n.get("url"):
        try:
            from nucleo import rutas
            n = json.loads((rutas.DATOS / "nube_conexion.json").read_text(encoding="utf-8"))
        except Exception:
            n = {}
    return (n.get("url") or "").strip(), (n.get("token") or "").strip()


def push_web(cfg, titulo, texto, id_="", alarma=True, insistir=False, tema=None, ttl=1800, abrir=None):
    """Manda un aviso a la app del cel (instalada en la pantalla de inicio, con los avisos activados) por tu nube.

    Regresa cuántos teléfonos lo tomaron (0 si no hay nube, no hay teléfonos suscritos o falló)."""
    url, token = _nube(cfg)
    if not url or not token:
        return 0
    cuerpo = {"titulo": titulo, "texto": texto, "id": id_, "alarma": bool(alarma), "insistir": bool(insistir),
              "tema": tema or (f"onix-{id_}" if id_ else None), "ttl": ttl}
    if abrir:
        cuerpo["abrir"] = abrir
    try:
        from nucleo import nube_segura as NS
        req = urllib.request.Request(url.rstrip("/") + "/api/push", json.dumps(cuerpo).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"})
        with NS.abrir(req, timeout=12) as r:
            return int((json.loads(r.read() or b"{}") or {}).get("mandadas") or 0)
    except Exception as e:
        log.info("Avisos del teléfono: no salió (%s)", e.__class__.__name__)
        return 0


BUZON_MAX = 50 * 1048576          # lo más grande que se sube al buzón de la app (la nube también lo limita)


def subir_buzon(cfg, ruta=None, nota="", datos=None, nombre=None):
    """Deja un archivo en el buzón «Te mandé» de la app (vive en tu nube 7 días). (id, "") si llegó, o
    (None, por qué no)."""
    from pathlib import Path
    import urllib.parse
    url, token = _nube(cfg)
    if not url or not token:
        return None, "No tengo conectada tu nube"
    try:
        if datos is None:
            datos = Path(ruta).read_bytes()
        nombre = nombre or Path(str(ruta)).name or "archivo"
    except OSError:
        return None, "No pude leer el archivo"
    if len(datos) > BUZON_MAX:
        return None, f"Pesa {len(datos) / 1048576:.0f} MB y el buzón de la app aguanta 50 MB"
    q = urllib.parse.urlencode({"nombre": nombre[:120], "nota": str(nota or "")[:500]})
    req = urllib.request.Request(url.rstrip("/") + "/api/buzon?" + q, datos, method="POST",
                                 headers={"Content-Type": "application/octet-stream", "Authorization": f"Bearer {token}"})
    for intento in range(3):           # con Starlink a veces se corta la subida: reintenta
        try:
            from nucleo import nube_segura as NS
            with NS.abrir(req, timeout=180) as r:
                d = json.loads(r.read() or b"{}") or {}
            if d.get("id"):
                return d["id"], ""
            return None, d.get("error") or "La nube no lo guardó"
        except Exception as e:
            log.info("Buzón de la app (intento %d): %s", intento + 1, e.__class__.__name__)
            time.sleep(1.5 * (intento + 1))
    return None, "No pude subirlo a tu nube, revisa el internet"

"""¿Quién me escribió que no he contestado? Sin Claude.

- WhatsApp: las notificaciones que siguen en tu centro de notificaciones de Windows. WhatsApp las quita cuando
  abres ese chat, así que las que quedan son de chats que no has abierto.
- Gmail: los correos sin leer de tu bandeja principal de los últimos días (sin promociones ni redes).

Primero van tus importantes ("pon a Rodrigo en mis importantes"), luego los profes (correos de @tec.mx que no son
de alumnos) y luego lo demás, del más nuevo al más viejo.
"""
import email
import logging
import re
import time
import unicodedata
from email.utils import parseaddr, parsedate_to_datetime

log = logging.getLogger("onix")
APPS_CHAT = ("WhatsApp", "Messenger", "Instagram")
_AUTOMATICO = re.compile(r"no-?reply|do-?not-?reply|notifica(?:tions?|ciones)@|mailer|newsletter|alerts?@|bounce|"
                         r"@(?:.*\.)?(?:github|vercel|google|facebookmail|linkedin|binance|instagram)\.com$", re.I)
_GENERICOS = re.compile(r"^(whatsapp|messenger|instagram|\d+ (?:mensajes|messages|chats)|nuevos mensajes)", re.I)


def _n(t):
    t = unicodedata.normalize("NFD", (t or "").lower())
    return " ".join("".join(c for c in t if unicodedata.category(c) != "Mn").split())


def chats(dias=3):
    """[{"app", "quien", "n", "t", "ultimo"}] de chats con notificaciones que no has abierto."""
    from nucleo import notificaciones as N
    if not N.DB.exists():
        return []
    con, tmp = N._conectar()
    try:
        filas = con.execute(
            "SELECT n.Id, h.PrimaryId, n.Payload, n.ArrivalTime FROM Notification n "
            "LEFT JOIN NotificationHandler h ON h.RecordId = n.HandlerId "
            "WHERE (n.Type IS NULL OR n.Type = 'toast') ORDER BY n.Id DESC LIMIT 400").fetchall()
    finally:
        con.close()
        if tmp:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)
    limite = time.time() - dias * 86400
    grupos = {}
    for _id, app_id, payload, llegada in filas:
        app = N.app_bonita(app_id)
        if app not in APPS_CHAT:
            continue
        textos = N._textos(payload)
        if not textos:
            continue
        try:
            t = (int(llegada) - 116444736000000000) / 1e7 if llegada else time.time()
        except (TypeError, ValueError):
            t = time.time()
        if t < limite:
            continue
        quien = textos[0].strip()
        if not quien or _GENERICOS.match(quien):
            continue
        g = grupos.setdefault((app, quien), {"app": app, "quien": quien, "n": 0, "t": 0, "ultimo": ""})
        g["n"] += 1
        if t > g["t"]:
            g["t"], g["ultimo"] = t, " ".join(textos[1:])[:120]
    return sorted(grupos.values(), key=lambda g: -g["t"])


def correos(cfg, dias=5, maximo=15):
    """[{"de", "correo", "asunto", "t"}] sin leer de la bandeja principal. [] si Gmail no está conectado."""
    from nucleo import google as G
    if not G.gmail_conectado(cfg):
        return []
    m, _ = G._imap(cfg)
    try:
        m.select("INBOX", readonly=True)
        try:
            _, datos = m.search(None, "X-GM-RAW", f'"is:unread category:primary newer_than:{dias}d"')
        except Exception:
            _, datos = m.search(None, "UNSEEN")
        ids = (datos[0] or b"").split()[-maximo:]
        salida = []
        for i in reversed(ids):
            _, partes = m.fetch(i, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
            crudo = next((p[1] for p in partes if isinstance(p, tuple)), b"")
            msg = email.message_from_bytes(crudo)
            nombre, direccion = parseaddr(G._dec(msg.get("From")))
            try:
                t = parsedate_to_datetime(msg.get("Date")).timestamp()
            except Exception:
                t = 0
            if _AUTOMATICO.search(direccion or ""):        # avisos de sistemas (deploys, noreply): no se contestan
                continue
            salida.append({"de": nombre or direccion, "correo": (direccion or "").lower(),
                           "asunto": G._dec(msg.get("Subject")) or "(sin asunto)", "t": t})
        return salida
    finally:
        try:
            m.logout()
        except Exception:
            pass


def es_profe(direccion):
    d = (direccion or "").lower()
    return d.endswith(("@tec.mx", "@itesm.mx")) and not re.match(r"^a0\d{7}@", d)


def _prioridad(nombre, direccion, importantes):
    n = _n(nombre)
    if any(i and (i in n or i in _n(direccion)) for i in importantes):
        return 0
    if es_profe(direccion):
        return 1
    return 2


def _hace(t):
    if not t:
        return ""
    m = int((time.time() - t) // 60)
    if m < 60:
        return f"hace {max(1, m)} min"
    h = m // 60
    return f"hace {h} h" if h < 24 else f"hace {h // 24} día{'s' if h >= 48 else ''}"


def resumen(cfg):
    """(texto corto para decir, texto largo para la isla y la app)."""
    importantes = [_n(x) for x in (cfg.get("importantes") or []) if x]
    try:
        cs = chats()
    except Exception as e:
        log.warning("Sin contestar (chats): %s", e)
        cs = []
    try:
        cr = correos(cfg)
    except RuntimeError as e:
        cr, error_correo = [], str(e)
    except Exception as e:
        log.warning("Sin contestar (Gmail): %s", e)
        cr, error_correo = [], "No pude revisar tu correo"
    else:
        error_correo = ""
    cs.sort(key=lambda g: (_prioridad(g["quien"], "", importantes), -g["t"]))
    cr.sort(key=lambda c: (_prioridad(c["de"], c["correo"], importantes), -c["t"]))
    if not cs and not cr:
        return ("No tienes nada sin contestar" + (f" en tus chats; {error_correo}" if error_correo else ""),) * 2
    corto, largo = [], []
    if cs:
        nombres = [f"{g['quien']} ({g['n']})" if g["n"] > 1 else g["quien"] for g in cs[:4]]
        corto.append("por " + ("WhatsApp" if all(g["app"] == "WhatsApp" for g in cs) else "chat") + " " + _y(nombres))
        largo.append("Chats que no has abierto:")
        for g in cs[:10]:
            marca = "★ " if _prioridad(g["quien"], "", importantes) == 0 else ""
            largo.append(f"- {marca}{g['quien']} ({g['app']}, {g['n']} msj, {_hace(g['t'])}): {g['ultimo']}")
    if cr:
        primeros = [c["de"] for c in cr[:3]]
        corto.append("por correo " + _y(primeros) + (f" y {len(cr) - 3} más" if len(cr) > 3 else ""))
        largo.append("Correos sin leer:")
        for c in cr[:10]:
            p = _prioridad(c["de"], c["correo"], importantes)
            marca = "★ " if p == 0 else "Profe · " if p == 1 else ""
            largo.append(f"- {marca}{c['de']}: {c['asunto']} ({_hace(c['t'])})")
    if error_correo:
        largo.append(error_correo)
    return "Te falta contestar " + "; ".join(corto), "\n".join(largo)


def _y(lista):
    if len(lista) <= 1:
        return "".join(lista)
    return ", ".join(lista[:-1]) + " y " + lista[-1]

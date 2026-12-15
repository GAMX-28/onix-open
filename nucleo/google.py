"""Gmail y Google Calendar sin crear proyectos en Google Cloud:

- Gmail por IMAP con una "contraseña de app" (myaccount.google.com/apppasswords, necesita la verificación en
  dos pasos). Solo lectura: Ónix ve cuántos correos sin leer tienes y de quién, sin marcarlos como leídos.
  La contraseña se guarda en el Administrador de credenciales de Windows (en la Mac, en el Llavero), no en config.json.
- Calendar con la "dirección secreta en formato iCal" de tu calendario (Google Calendar > Configuración >
  tu calendario > Integrar el calendario). Solo lectura.
- O, para los clientes, con el botón «Conectar Google» de su app: el portal de GAMZ guarda el permiso y le da a su
  Ónix un token corto (nucleo/claves_cel.conexion_token). Ahí se usa la API de Gmail y la de Calendar, solo lectura.
  Si hay contraseña de app o iCal puestos, esos van primero (así sigue igual en la PC de Alex).
"""
import email
import imaplib
import json
import logging
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from email.header import decode_header, make_header
from email.utils import parseaddr

log = logging.getLogger("onix")
CREDENCIAL = "Onix/gmail"
_cache_ical = {"t": 0.0, "url": None, "cal": None}


# ---------------------------------------------------------------- contraseña (Administrador de credenciales)
def guardar_contrasena(correo, contrasena):
    contrasena = re.sub(r"\s+", "", contrasena or "")          # Google la muestra en bloques de 4
    if sys.platform == "darwin":                                # en la Mac: al Llavero
        from . import llavero as LL
        from pathlib import Path
        if LL.guardar(CREDENCIAL, correo, contrasena):
            try:
                (Path.home() / ".onix" / "gmail_clave").unlink()
            except OSError:
                pass
            return
    if sys.platform != "win32":                                 # en la nube: un archivo que solo tu usuario lee
        from pathlib import Path
        f = Path.home() / ".onix" / "gmail_clave"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(contrasena, encoding="utf-8")
        f.chmod(0o600)
        return
    import win32cred
    win32cred.CredWrite({"Type": win32cred.CRED_TYPE_GENERIC, "TargetName": CREDENCIAL, "UserName": correo,
                         "CredentialBlob": contrasena, "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE}, 0)


def leer_contrasena():
    if sys.platform != "win32":
        from pathlib import Path
        if sys.platform == "darwin":
            from . import llavero as LL
            _, c = LL.leer(CREDENCIAL)
            if c:
                return c
        try:
            c = (Path.home() / ".onix" / "gmail_clave").read_text(encoding="utf-8").strip() or None
        except OSError:
            return None
        if c and sys.platform == "darwin":          # la de antes (archivo): se pasa al Llavero una vez
            try:
                guardar_contrasena("", c)
            except Exception:
                pass
        return c
    try:
        import win32cred
        c = win32cred.CredRead(CREDENCIAL, win32cred.CRED_TYPE_GENERIC)
        blob = c.get("CredentialBlob") or b""
        return blob.decode("utf-16-le") if isinstance(blob, bytes) else str(blob)
    except Exception:
        return None


def _token_google():
    try:
        from . import claves_cel as CC
        return CC.conexion_token("google")
    except Exception:
        return None


def _api_google(url, token, params=None):
    import urllib.parse
    if params:
        url += "?" + urllib.parse.urlencode(params, doseq=True)
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise RuntimeError("Google ya no me deja leer tu cuenta: vuelve a tocar «Conectar Google» en Ajustes")
        raise


def _por_app(cfg):                     # ¿hay contraseña de app de Gmail? (la forma de siempre, va primero)
    return bool((cfg.get("gmail") or {}).get("correo") and leer_contrasena())


def gmail_conectado(cfg):
    return _por_app(cfg) or bool(_token_google())


def _cabeceras(msg):
    return {h.get("name", "").lower(): h.get("value", "") for h in (msg.get("payload") or {}).get("headers") or []}


def _sin_leer_api(token, maximo):
    base = "https://gmail.googleapis.com/gmail/v1/users/me"
    d = _api_google(base + "/messages", token, {"q": "is:unread in:inbox", "maxResults": max(1, maximo)})
    try:
        total = _api_google(base + "/labels/INBOX", token).get("messagesUnread", d.get("resultSizeEstimate", 0))
    except Exception:
        total = d.get("resultSizeEstimate", 0)
    lista = []
    for m in (d.get("messages") or [])[:maximo if maximo > 0 else 0]:
        x = _api_google(f"{base}/messages/{m['id']}", token, {"format": "metadata", "metadataHeaders": ["From", "Subject", "Date"]})
        c = _cabeceras(x)
        nombre, direccion = parseaddr(_dec(c.get("from")))
        lista.append({"de": nombre or direccion, "asunto": _dec(c.get("subject")) or "(sin asunto)", "fecha": c.get("date", "")})
    return int(total or 0), lista


# ---------------------------------------------------------------- Gmail
def _dec(valor):
    try:
        return str(make_header(decode_header(valor or ""))).strip()
    except Exception:
        return (valor or "").strip()


def correos_sin_leer(cfg, maximo=5):
    """(total sin leer, [{"de", "asunto", "fecha"}] de los más nuevos). Lanza RuntimeError si no se puede."""
    correo = (cfg.get("gmail") or {}).get("correo", "").strip()
    clave = leer_contrasena()
    if not correo or not clave:
        token = _token_google()
        if token:
            return _sin_leer_api(token, maximo)
        raise RuntimeError("Gmail no está conectado: en Ajustes › Google toca «Conectar Google»")
    try:
        m = imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=15)
    except TypeError:
        m = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    try:
        try:
            m.login(correo, clave)
        except imaplib.IMAP4.error:
            raise RuntimeError("Gmail rechazó la contraseña de app; créala otra vez y pégala en Ajustes")
        m.select("INBOX", readonly=True)                       # solo lectura: no los marca como leídos
        _, datos = m.search(None, "UNSEEN")
        ids = (datos[0] or b"").split()
        lista = []
        for i in (reversed(ids[-maximo:]) if maximo > 0 else []):
            _, partes = m.fetch(i, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
            crudo = next((p[1] for p in partes if isinstance(p, tuple)), b"")
            msg = email.message_from_bytes(crudo)
            nombre, direccion = parseaddr(_dec(msg.get("From")))
            lista.append({"de": nombre or direccion, "asunto": _dec(msg.get("Subject")) or "(sin asunto)",
                          "fecha": msg.get("Date", "")})
        return len(ids), lista
    finally:
        try:
            m.logout()
        except Exception:
            pass


NOTA_SIN_LEER = ("Esto es solo lo más nuevo sin leer: para correos de alguien o de algo en especial, búscalos con "
                 "correo_buscar")


def resumen_correo_partes(cfg):
    """(lo que viene de Gmail, nota de Ónix o ""). La nota la escribe Ónix y va aparte: pegada al texto de los correos
    pasaba por el lector seguro, que la tomaba por una orden escondida en un correo (1 dic 2026: «el resumen traía una
    instrucción escondida para usar otra herramienta de búsqueda, que no hice», y un aviso falso al cel)."""
    try:
        n, lista = correos_sin_leer(cfg)
    except RuntimeError as e:
        return str(e), ""
    except Exception as e:
        log.warning("Gmail: %s", e)
        return "No pude revisar tu correo, revisa tu internet", ""
    if not n:
        return "No tienes correos sin leer", ""
    de = "; ".join(f"{c['de']}: {c['asunto'][:60]}" for c in lista[:3])
    return f"Tienes {n:,} correo{'s' if n > 1 else ''} sin leer. Los 3 más nuevos: {de}.", NOTA_SIN_LEER


def resumen_correo(cfg):
    texto, nota = resumen_correo_partes(cfg)
    return f"{texto} ({nota})" if nota else texto


# ---------------------------------------------------------------- mandar correos (SMTP, misma contraseña de app)
CORREOS = __import__("pathlib").Path.home() / ".onix" / "correos.json"
_TITULOS = {"mi", "mis", "el", "la", "los", "las", "al", "a", "profe", "profesor", "profesora", "maestro", "maestra",
            "doctor", "doctora", "dr", "dra", "ing", "inge", "ingeniero", "ingeniera", "lic", "licenciado", "licenciada"}


def _n(t):
    import unicodedata
    t = unicodedata.normalize("NFD", (t or "").lower())
    return " ".join(re.sub(r"[^\w\s@.]", " ", "".join(c for c in t if unicodedata.category(c) != "Mn")).split())


def _imap(cfg):
    correo = (cfg.get("gmail") or {}).get("correo", "").strip()
    clave = leer_contrasena()
    if not correo or not clave:
        raise RuntimeError("Gmail no está conectado: ponlo en Ajustes > Cuenta")
    try:
        m = imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=15)
    except TypeError:
        m = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    try:
        m.login(correo, clave)
    except imaplib.IMAP4.error:
        raise RuntimeError("Gmail rechazó la contraseña de app; créala otra vez y pégala en Ajustes")
    return m, correo


def buscar_correo(cfg, nombre):
    """El correo de alguien: si ya lo dijiste ("juan@gmail.com"), ese; si no, el que más aparece con ese nombre en
    tu Gmail (de quién te escribe y a quién le escribes). Lo recuerda en ~/.onix/correos.json. None si no hay."""
    from email.utils import getaddresses
    m_dir = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", nombre or "")
    if m_dir:
        return m_dir.group(0)
    palabras = [w for w in _n(nombre).split() if w not in _TITULOS]
    if not palabras:
        return None
    clave = " ".join(palabras)
    try:
        guardados = json.loads(CORREOS.read_text(encoding="utf-8"))
    except Exception:
        guardados = {}
    if clave in guardados:
        return guardados[clave]
    if not _por_app(cfg) and _token_google():
        mejor = _buscar_correo_api(_token_google(), palabras)
        if mejor:
            guardados[clave] = mejor
            CORREOS.parent.mkdir(parents=True, exist_ok=True)
            CORREOS.write_text(json.dumps(guardados, ensure_ascii=False, indent=1), encoding="utf-8")
        return mejor
    m, mio = _imap(cfg)
    try:
        carpeta = '"[Gmail]/All Mail"'
        try:
            _, carpetas = m.list()
            for linea in carpetas or []:
                l = linea.decode("utf-8", "replace") if isinstance(linea, bytes) else str(linea)
                if "\\All" in l:
                    carpeta = l.split(' "/" ')[-1].strip()
                    break
        except Exception:
            pass
        m.select(carpeta, readonly=True)
        consulta = " ".join(f"{w}" for w in palabras)
        _, datos = m.search(None, "X-GM-RAW", f'"from:({consulta}) OR to:({consulta})"')
        ids = (datos[0] or b"").split()[-40:]
        cuenta = {}
        for i in reversed(ids):
            _, partes = m.fetch(i, "(BODY.PEEK[HEADER.FIELDS (FROM TO CC)])")
            crudo = next((p[1] for p in partes if isinstance(p, tuple)), b"")
            msg = email.message_from_bytes(crudo)
            for nom, dirc in getaddresses([_dec(msg.get(h)) for h in ("From", "To", "Cc") if msg.get(h)]):
                dirc = (dirc or "").lower()
                if not dirc or dirc == mio.lower():
                    continue
                texto = _n(f"{nom} {dirc.split('@')[0]}")
                if all(w in texto for w in palabras):
                    cuenta[dirc] = cuenta.get(dirc, 0) + 1
    finally:
        try:
            m.logout()
        except Exception:
            pass
    if not cuenta:
        return None
    mejor = max(cuenta, key=cuenta.get)
    guardados[clave] = mejor
    CORREOS.parent.mkdir(parents=True, exist_ok=True)
    CORREOS.write_text(json.dumps(guardados, ensure_ascii=False, indent=1), encoding="utf-8")
    return mejor


def _buscar_correo_api(token, palabras):
    from email.utils import getaddresses
    base = "https://gmail.googleapis.com/gmail/v1/users/me"
    consulta = " ".join(palabras)
    mio = (_api_google(base + "/profile", token).get("emailAddress") or "").lower()
    d = _api_google(base + "/messages", token, {"q": f"from:({consulta}) OR to:({consulta})", "maxResults": 25})
    cuenta = {}
    for m in d.get("messages") or []:
        c = _cabeceras(_api_google(f"{base}/messages/{m['id']}", token, {"format": "metadata", "metadataHeaders": ["From", "To", "Cc"]}))
        for nom, dirc in getaddresses([_dec(c[h]) for h in ("from", "to", "cc") if c.get(h)]):
            dirc = (dirc or "").lower()
            if not dirc or dirc == mio:
                continue
            if all(w in _n(f"{nom} {dirc.split('@')[0]}") for w in palabras):
                cuenta[dirc] = cuenta.get(dirc, 0) + 1
    return max(cuenta, key=cuenta.get) if cuenta else None


def _partes_del_fetch(partes):
    """(cabeceras, texto) de un FETCH de HEADER.FIELDS y TEXT, por lo que dice cada parte y no por su orden.

    Gmail puede mandar primero el TEXT: se tomaba el texto como cabeceras y «¿qué correos tengo de Apple?» contestaba
    «(sin asunto)» () en todos (2 dic 2026). Si una parte no dice qué es, va en el hueco que falte, en orden."""
    cabeceras = cuerpo = None
    sueltas = []
    for p in partes or []:
        if not isinstance(p, tuple) or len(p) < 2:
            continue
        que = p[0] if isinstance(p[0], bytes) else str(p[0] or "").encode("utf-8", "replace")
        que, datos = que.upper(), p[1] or b""
        if b"HEADER" in que and cabeceras is None:
            cabeceras = datos
        elif b"TEXT" in que and cuerpo is None:
            cuerpo = datos
        else:
            sueltas.append(datos)
    if cabeceras is None and sueltas:
        cabeceras = sueltas.pop(0)
    if cuerpo is None and sueltas:
        cuerpo = sueltas.pop(0)
    return cabeceras or b"", cuerpo or b""


def buscar_correos(cfg, consulta, maximo=10):
    """Busca en TODO su Gmail con la sintaxis del buscador de Gmail (to:, from:, subject:, newer_than:7d, "frase"...).
    [{"de", "para", "asunto", "fecha", "extracto"}], los más nuevos primero. Solo lectura: no marca nada como leído."""
    consulta = (consulta or "").strip()
    if not consulta:
        raise RuntimeError("¿Qué busco? Dime de quién, para quién o de qué trata el correo")
    maximo = max(1, min(int(maximo or 10), 25))
    if not _por_app(cfg) and _token_google():
        token = _token_google()
        base = "https://gmail.googleapis.com/gmail/v1/users/me"
        d = _api_google(base + "/messages", token, {"q": consulta, "maxResults": maximo})
        lista = []
        for m in d.get("messages") or []:
            x = _api_google(f"{base}/messages/{m['id']}", token,
                            {"format": "metadata", "metadataHeaders": ["From", "To", "Subject", "Date"]})
            c = _cabeceras(x)
            nombre, direccion = parseaddr(_dec(c.get("from")))
            lista.append({"de": nombre or direccion, "correo": direccion, "para": _dec(c.get("to"))[:120],
                          "asunto": _dec(c.get("subject")) or "(sin asunto)", "fecha": c.get("date", ""),
                          "extracto": (x.get("snippet") or "")[:240]})
        return lista
    m, _mio = _imap(cfg)
    try:
        carpeta = '"[Gmail]/All Mail"'
        try:
            _, carpetas = m.list()
            for linea in carpetas or []:
                l = linea.decode("utf-8", "replace") if isinstance(linea, bytes) else str(linea)
                if "\\All" in l:
                    carpeta = l.split(' "/" ')[-1].strip()
                    break
        except Exception:
            pass
        m.select(carpeta, readonly=True)
        # la búsqueda va como literal en UTF-8: con acentos («pidió invitación») imaplib tronaba al pasarla a ASCII
        # y Ónix contestaba con lo más reciente en vez de lo que pediste
        m.literal = consulta.encode("utf-8")
        _, datos = m.search("UTF-8", "X-GM-RAW")
        ids = (datos[0] or b"").split()[-maximo:]
        lista = []
        for i in reversed(ids):
            _, partes = m.fetch(i, "(BODY.PEEK[HEADER.FIELDS (FROM TO SUBJECT DATE)] BODY.PEEK[TEXT]<0.600>)")
            cabeceras, cuerpo = _partes_del_fetch(partes)
            msg = email.message_from_bytes(cabeceras)
            texto = cuerpo.decode("utf-8", "replace")
            texto = " ".join(re.sub(r"<[^>]+>", " ", texto).split())[:240]
            nombre, direccion = parseaddr(_dec(msg.get("From")))
            lista.append({"de": nombre or direccion, "correo": direccion, "para": _dec(msg.get("To"))[:120],
                          "asunto": _dec(msg.get("Subject")) or "(sin asunto)", "fecha": msg.get("Date", ""),
                          "extracto": texto})
        return lista
    finally:
        try:
            m.logout()
        except Exception:
            pass


_MESES_CORTOS = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
_ULTIMOS_DE = {}                                   # quien -> (epoch, consulta, lista): la voz y el Pin piden lo mismo


def fecha_corta(fecha):
    """«Fri, 27 Nov 2026 10:00:00 -0600» -> «27 nov» (lo de hoy, con la hora)."""
    from email.utils import parsedate_to_datetime
    try:
        d = parsedate_to_datetime(str(fecha))
        if d.tzinfo:
            d = d.astimezone()
        hoy = __import__("datetime").datetime.now(d.tzinfo).date()
        if d.date() == hoy:
            return f"hoy {d.strftime('%H:%M')}"
        return f"{d.day} {_MESES_CORTOS[d.month - 1]}"
    except Exception:
        return str(fecha or "")[:16]


def correos_de(cfg, quien, maximo=6):
    """(consulta usada, [correos]) de un remitente: primero from:quien y, si no trae nada, la palabra en todo el correo."""
    quien = (quien or "").strip()
    if not quien:
        raise RuntimeError("¿De quién busco los correos?")
    guardado = _ULTIMOS_DE.get(quien.lower())
    if guardado and time.time() - guardado[0] < 60:
        return guardado[1], guardado[2]
    nombre = f'"{quien}"' if " " in quien else quien
    consulta = f"from:{nombre}"
    lista = buscar_correos(cfg, consulta, maximo)
    if not lista:
        consulta = nombre
        lista = buscar_correos(cfg, consulta, maximo)
    _ULTIMOS_DE[quien.lower()] = (time.time(), consulta, lista)
    return consulta, lista


def resumen_de(cfg, quien, maximo=6):
    """Lo que se dice: cuántos y los asuntos con su fecha. Nunca el texto de los correos (nadie lo lee aquí)."""
    try:
        _, lista = correos_de(cfg, quien, maximo)
    except RuntimeError as e:
        return str(e)
    except Exception as e:
        log.warning("Gmail (de %s): %s", quien, e)
        return "No pude buscar en tu correo, revisa tu internet"
    if not lista:
        return f"No encontré correos de {quien}"
    asuntos = []
    for c in lista[:5]:
        cuando = fecha_corta(c.get("fecha"))                 # sin fecha no se dice «()»
        asuntos.append(f"«{' '.join(str(c['asunto']).split())[:70]}»" + (f" ({cuando})" if cuando else ""))
    if len(lista) == 1:
        return f"Tienes un correo de {quien}: {asuntos[0]}"
    cuantos = f"Tienes {len(lista)} correos de {quien}" if len(lista) < maximo else f"Los {len(lista)} más nuevos de {quien}"
    return f"{cuantos}. El más nuevo: {asuntos[0]}. Los demás: " + "; ".join(asuntos[1:])


def _mas_amplia(consulta):
    """«from:apple newer_than:30d» -> «apple newer_than:30d»: la misma búsqueda sin el from:/to:, o None si no tenía."""
    nueva = re.sub(r"\b(?:from|to):(\S+)", r"\1", consulta or "").strip()
    return nueva if nueva and nueva != (consulta or "").strip() else None


def resumen_busqueda(cfg, consulta, maximo=10):
    try:
        lista = buscar_correos(cfg, consulta, maximo)
    except RuntimeError as e:
        return str(e)
    except Exception as e:
        log.warning("Gmail (buscar): %s", e)
        return "No pude buscar en tu correo, revisa tu internet"
    if not lista:
        # «from:apple» no encuentra los que mandó «no_reply@email.apple.com» con otro nombre: antes de decir que no
        # hay, se busca la palabra sola en todo el correo (28 nov 2026; antes contestaba «no encontré» o, peor, con
        # los sin leer más nuevos)
        amplia = _mas_amplia(consulta)
        if amplia:
            try:
                lista = buscar_correos(cfg, amplia, maximo)
            except Exception as e:
                log.debug("Gmail (búsqueda amplia): %s", e)
            if lista:
                consulta = amplia
    if not lista:
        return f"No encontré correos con «{consulta}»"
    renglones = [f"- {c['fecha'][:16]} · de {c['de']} <{c['correo']}> · para {c['para']} · «{c['asunto'][:90]}»: "
                 f"{c['extracto']}" for c in lista]
    return f"Encontré {len(lista)} correo{'s' if len(lista) != 1 else ''} con «{consulta}»:\n" + "\n".join(renglones)


def asunto_de(texto):
    palabras = re.sub(r"\s+", " ", texto or "").strip().split(" ")
    a = " ".join(palabras[:7]).rstrip(".,;:")
    return (a[:1].upper() + a[1:] + ("…" if len(palabras) > 7 else "")) or "(sin asunto)"


def mandar_correo(cfg, para, asunto, texto, html=None):
    """Lo manda desde tu Gmail. html: la versión con presentación (el texto va también, para quien no ve HTML).
    Lanza RuntimeError con la frase para el usuario si no se puede."""
    import smtplib
    from email.message import EmailMessage
    correo = (cfg.get("gmail") or {}).get("correo", "").strip()
    clave = leer_contrasena()
    if not correo or not clave:
        if _token_google():
            raise RuntimeError("Con «Conectar Google» puedo leer tu correo pero no mandar desde él. Mándalo tú o pon una "
                               "contraseña de app en Ajustes › Google › Otra forma")
        raise RuntimeError("Gmail no está conectado: ponlo en Ajustes > Cuenta")
    msg = EmailMessage()
    quien = cfg.get("nombre_completo") or cfg.get("usuario") or ""
    msg["From"] = f"{quien} <{correo}>" if quien else correo
    msg["To"] = para
    msg["Subject"] = asunto or asunto_de(texto)
    msg.set_content(texto)
    if html:
        msg.add_alternative(html, subtype="html")
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as s:
            s.login(correo, clave)
            s.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        raise RuntimeError("Gmail rechazó la contraseña de app; créala otra vez y pégala en Ajustes")
    except (OSError, smtplib.SMTPException) as e:
        raise RuntimeError(f"No pude mandar el correo: {e}")


# ---------------------------------------------------------------- Calendar (iCal secreto)
def _calendario(url):
    import icalendar
    if _cache_ical["url"] == url and _cache_ical["cal"] is not None and time.time() - _cache_ical["t"] < 600:
        return _cache_ical["cal"]
    req = urllib.request.Request(url, headers={"User-Agent": "Onix/1.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        cal = icalendar.Calendar.from_ical(r.read())
    _cache_ical.update(t=time.time(), url=url, cal=cal)
    return cal


def calendario_conectado(cfg):
    return bool((cfg.get("calendario") or {}).get("ical")) or bool(_token_google())


def _eventos_api(token, desde, hasta):
    zona = datetime.now().astimezone().tzinfo
    d = _api_google("https://www.googleapis.com/calendar/v3/calendars/primary/events", token,
                    {"timeMin": desde.astimezone(zona).isoformat(), "timeMax": hasta.astimezone(zona).isoformat(),
                     "singleEvents": "true", "orderBy": "startTime", "maxResults": 50})
    salida = []
    for ev in d.get("items") or []:
        if ev.get("status") == "cancelled":
            continue
        a, b = ev.get("start") or {}, ev.get("end") or {}
        todo = "date" in a
        if todo:
            ini = datetime.combine(date.fromisoformat(a["date"]), datetime.min.time()).replace(tzinfo=zona)
            fin = datetime.combine(date.fromisoformat(b["date"]), datetime.min.time()).replace(tzinfo=zona) if b.get("date") else None
        else:
            ini = datetime.fromisoformat(a["dateTime"].replace("Z", "+00:00")).astimezone(zona)
            fin = datetime.fromisoformat(b["dateTime"].replace("Z", "+00:00")).astimezone(zona) if b.get("dateTime") else None
        salida.append({"inicio": ini, "fin": fin, "titulo": (ev.get("summary") or "").strip() or "(sin título)",
                       "lugar": (ev.get("location") or "").strip(), "todo_el_dia": todo})
    return salida


def eventos(cfg, desde, hasta):
    """[{"inicio": datetime local, "fin", "titulo", "lugar", "todo_el_dia"}] entre dos datetimes locales."""
    url = (cfg.get("calendario") or {}).get("ical", "").strip()
    if not url:
        token = _token_google()
        if token:
            return sorted(_eventos_api(token, desde, hasta), key=lambda e: e["inicio"])
        raise RuntimeError("Tu calendario no está conectado: en Ajustes › Google toca «Conectar Google»")
    import recurring_ical_events
    cal = _calendario(url)
    zona = datetime.now().astimezone().tzinfo
    salida = []
    for ev in recurring_ical_events.of(cal).between(desde.astimezone(zona), hasta.astimezone(zona)):
        ini, fin = ev.get("DTSTART").dt, (ev.get("DTEND").dt if ev.get("DTEND") else None)
        todo = not isinstance(ini, datetime)
        if todo:
            ini = datetime.combine(ini, datetime.min.time()).replace(tzinfo=zona)
            fin = datetime.combine(fin, datetime.min.time()).replace(tzinfo=zona) if isinstance(fin, date) else None
        else:
            ini = ini.astimezone(zona) if ini.tzinfo else ini.replace(tzinfo=zona)
            fin = (fin.astimezone(zona) if getattr(fin, "tzinfo", None) else fin.replace(tzinfo=zona)) if fin else None
        salida.append({"inicio": ini, "fin": fin, "titulo": str(ev.get("SUMMARY", "")).strip() or "(sin título)",
                       "lugar": str(ev.get("LOCATION", "") or "").strip(), "todo_el_dia": todo})
    return sorted(salida, key=lambda e: e["inicio"])


def _hora(d):
    return d.strftime("%I:%M").lstrip("0") + (" am" if d.hour < 12 else " pm")


def resumen_agenda(cfg, dia="hoy"):
    """Frase con tu agenda de hoy / mañana / pasado."""
    ahora = datetime.now().astimezone()
    base = ahora.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(
        days={"hoy": 0, "manana": 1, "pasado": 2}.get(dia, 0))
    desde = ahora if dia == "hoy" else base
    try:
        lista = eventos(cfg, desde, base + timedelta(days=1))
    except RuntimeError as e:
        return str(e)
    except ImportError:
        return "Falta un componente para leer tu calendario; actualiza Ónix"
    except Exception as e:
        log.warning("Calendario: %s", e)
        return "No pude leer tu calendario, revisa tu internet"
    nombre = {"hoy": "hoy", "manana": "mañana", "pasado": "pasado mañana"}.get(dia, "hoy")
    if not lista:
        return f"No tienes nada en el calendario {nombre}" + (" lo que queda del día" if dia == "hoy" else "")
    partes = [(f"{e['titulo']} todo el día" if e["todo_el_dia"] else f"{_hora(e['inicio'])} {e['titulo']}")
              for e in lista[:6]]
    mas = f" y {len(lista) - 6} más" if len(lista) > 6 else ""
    return f"{nombre[0].upper() + nombre[1:]} tienes: " + "; ".join(partes) + mas


_ = json

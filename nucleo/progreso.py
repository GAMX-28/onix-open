"""Cómo va una orden que mandaste desde la app: los pasos que va dando Ónix (con una frase que se entiende), si
salieron bien o no, lo que va escribiendo y, si pidió permiso, la tarjeta. La app lo pide cada segundo
(/cel/orden/progreso) y lo pinta como Claude: la lista de pasos con su ruedita y al final «Hecho en 3 min · 5 pasos».

Todo en memoria y con tope: las últimas órdenes, pocos eventos por orden y textos cortos. Lo que sale de un comando
pasa por un filtro: sin llaves, contraseñas ni caracteres invisibles."""
import re
import secrets
import threading
import time

_MAX_ORDENES = 12          # las últimas órdenes (las viejas se olvidan)
_MAX_EVENTOS = 80          # por orden
_MAX_TEXTO = 4000          # lo que va escribiendo, como se ve en la burbuja
_VIDA = 3 * 3600           # una orden terminada se olvida a las 3 h

_candado = threading.Lock()
_ordenes = {}              # id -> dict
_hilo = threading.local()  # la orden que se está atendiendo en este hilo (el de orden_del_cel)

_INVISIBLES = re.compile("[\U000E0000-\U000E007F​-‏ -‮⁠-⁤⁦-⁯﻿­"
                         "\x00-\x08\x0b-\x1f\x7f]")
_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07")
_SECRETOS = [
    re.compile(r"\b(sk|pk|rk)[-_](live|test|ant|proj)?[-_]?[A-Za-z0-9_\-]{12,}"),
    re.compile(r"\b(ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{16,}"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}"),
    re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{5,}"),          # JWT
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(-----END [A-Z ]*PRIVATE KEY-----|$)"),
    re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=\-]{12,}"),
    re.compile(r"(?i)((?:pass(?:word|wd)?|contrase[ñn]a|secret|secreto|token|api[_-]?key|llave|clave|auth)"
               r"[\"']?\s*[:=]\s*[\"']?)[^\s\"',;]{4,}"),
    re.compile(r"(?i)\b(tskey|nvapi|hf)[-_][A-Za-z0-9_\-]{12,}"),
    re.compile(r"\b[A-Fa-f0-9]{40,}\b"),                         # hashes largos / llaves en hex
    re.compile(r"\b[A-Za-z0-9+/_\-]{48,}={0,2}"),                 # base64 largo
    re.compile(r"(?i)(https?://)[^/\s:@]+:[^/\s@]+@"),            # usuario:contraseña en un link
]


def limpiar(texto, largo=600):
    """Sin códigos de color, invisibles, llaves ni contraseñas. Se corta a `largo`."""
    t = _ANSI.sub("", str(texto or ""))
    t = _INVISIBLES.sub("", t.replace("\r\n", "\n").replace("\r", "\n"))
    for p in _SECRETOS:
        if p.pattern.startswith("(?i)((?:pass"):            # «password=…»: se deja el nombre, se tapa el valor
            t = p.sub(lambda m: m.group(1) + "•••", t)
        elif p.pattern.startswith("(?i)(https?"):
            t = p.sub(lambda m: m.group(1) + "•••@", t)
        else:
            t = p.sub("•••", t)
    return t[:largo]


def ultimas_lineas(texto, n=3, ancho=140):
    """Las últimas líneas que dijo un comando (sin las vacías), ya filtradas."""
    lineas = [x.rstrip() for x in limpiar(str(texto or "")[-6000:], 6000).split("\n") if x.strip()]
    return [x if len(x) <= ancho else x[:ancho - 1] + "…" for x in lineas[-n:]]


# ------------------------------------------------------------ la frase de cada herramienta
def _corto(s, n=60):
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[:n - 1] + "…"


def _archivo(p):
    p = str(p or "").rstrip("/\\")
    return p.replace("\\", "/").split("/")[-1] or p


_FRASES = {
    "terminal_proyecto": "Abriendo la terminal",
    "claude_code": "Pidiéndole a Claude Code",
    "claude_code_pedido": "Revisando lo que hizo Claude Code",
    "claude_en_proyecto": "Trabajando en el proyecto",
    "programar": "Preparando el trabajo",
    "trabajo_programa": "Revisando el trabajo",
    "programa_nota": "Anotándolo",
    "claude_chat": "Preguntándole a Claude",
    "claude_app": "Abriendo Claude",
    "en_tu_compu": "Pasándoselo a tu otra compu",
    "control_pc": "Usando tu compu",
    "ver_pantalla": "Viendo tu pantalla",
    "captura_pantalla": "Tomando una captura",
    "buscar_archivo": "Buscando archivos",
    "mostrar_visual": "Dibujándote la explicación",
    "grafica": "Armando la gráfica",
    "convertir_video": "Convirtiendo el video",
    "proyecto_archivos": "Revisando el proyecto",
    "enviar_archivo": "Mandándote el archivo",
    "mensaje_al_celular": "Mandándote un mensaje",
    "correo": "Revisando tu correo",
    "correo_mandar": "Preparando el correo",
    "whatsapp_leer": "Leyendo WhatsApp",
    "whatsapp_mensaje": "Preparando el WhatsApp",
    "agenda": "Revisando tu agenda",
    "recordatorio_crear": "Poniendo el recordatorio",
    "recordatorios_listar": "Revisando tus recordatorios",
    "clima": "Viendo el clima",
    "navegar": "Abriendo una página",
    "abrir_url": "Abriendo el link",
    "abrir_app": "Abriendo la app",
    "cerrar_app": "Cerrando la app",
    "memoria": "Revisando lo que sé de ti",
    "platica_buscar": "Buscando en lo que platicamos",
    "google_docs": "Abriendo el documento",
    "office_leer": "Leyendo el documento",
    "word_escribir": "Escribiendo en Word",
    "excel_escribir": "Escribiendo en Excel",
    "spotify_reproducir": "Poniendo música",
    "youtube_buscar": "Buscando en YouTube",
    "precio": "Buscando el precio",
    "buscar_vuelos": "Buscando vuelos",
    "grabaciones": "Revisando tus grabaciones",
    "tarea_en_segundo_plano": "Dejándolo trabajando",
}


def frase(nombre, entrada=None):
    """«Bash» + {"command": "npm run build"} -> «Corriendo npm run build». Sin secretos ni rutas larguísimas."""
    e = entrada if isinstance(entrada, dict) else {}
    n = str(nombre or "").split("__")[-1]
    if n == "en_tu_compu":
        c = _corto(e.get("compu"), 30)
        return f"Pasándoselo a {c}: " + limpiar(_corto(e.get("orden"), 50), 60) if c else "Pasándoselo a tu otra compu"
    if n in ("claude_en_proyecto", "terminal_proyecto") and e.get("proyecto"):
        que = "Abriendo la terminal en " if n == "terminal_proyecto" else "Poniendo a Claude a trabajar en "
        return que + limpiar(_corto(e.get("proyecto"), 40), 50)
    if n == "Bash":
        cmd = e.get("description") or e.get("command") or e.get("cmd") or ""
        if e.get("description"):
            return limpiar(_corto(cmd[:1].upper() + cmd[1:], 70), 80)
        return "Corriendo " + limpiar(_corto(cmd, 60), 70) if cmd else "Corriendo un comando"
    if n in ("Read", "office_leer"):
        return "Leyendo " + _archivo(e.get("file_path") or e.get("ruta") or "") if (e.get("file_path") or e.get("ruta")) else "Leyendo un archivo"
    if n in ("Edit", "MultiEdit"):
        return "Editando " + _archivo(e.get("file_path") or "el archivo")
    if n == "Write":
        return "Escribiendo " + _archivo(e.get("file_path") or "el archivo")
    if n in ("Glob", "Grep"):
        q = e.get("pattern") or ""
        return "Buscando " + limpiar(_corto(q, 40), 50) if q else "Buscando en los archivos"
    if n == "WebSearch":
        return "Buscando «" + limpiar(_corto(e.get("query"), 50), 60) + "» en internet"
    if n == "WebFetch":
        u = re.sub(r"^https?://(www\.)?", "", str(e.get("url") or "")).split("/")[0]
        return "Leyendo " + u if u else "Leyendo una página"
    if n in _FRASES:
        return _FRASES[n]
    bonito = n.replace("_", " ").strip()
    return ("Usando " + bonito) if bonito else "Trabajando"


# ------------------------------------------------------------ las órdenes
def _purgar():
    ahora = time.time()
    for k in [k for k, o in _ordenes.items() if o["fin"] and ahora - o["fin"] > _VIDA]:
        _ordenes.pop(k, None)
    while len(_ordenes) > _MAX_ORDENES:
        _ordenes.pop(min(_ordenes, key=lambda k: _ordenes[k]["inicio"]), None)


def nueva(texto=""):
    """Una orden nueva desde la app. Regresa su id y la deja como la de este hilo (usar_en_hilo para otro)."""
    oid = secrets.token_hex(6)
    with _candado:
        _ordenes[oid] = {"id": oid, "texto": limpiar(texto, 300), "inicio": time.time(), "fin": 0.0,
                         "estado": "trabajando", "eventos": [], "n": 0, "escribe": "", "respuesta": "",
                         "pasos": {}, "permiso": None, "ultimo_poll": 0.0}
        _purgar()
    _hilo.id = oid
    return oid


def marca(oid):
    """Lo que va en la respuesta de /cel/texto para que la app siga esta orden."""
    return f"[[orden:{oid}]]" if oid else ""


def usar_en_hilo(oid):
    """El hilo que corre la orden (no el que la recibió) es el que la anota."""
    _hilo.id = oid


def del_hilo():
    return getattr(_hilo, "id", None)


def soltar_hilo():
    _hilo.id = None


def activa():
    """La orden de la app que sigue trabajando (la más reciente), o None."""
    with _candado:
        vivas = [o for o in _ordenes.values() if not o["fin"]]
        return max(vivas, key=lambda o: o["inicio"])["id"] if vivas else None


def _evento(o, **ev):
    o["n"] += 1
    ev = {"n": o["n"], "t": round(time.time(), 2), **ev}
    o["eventos"].append(ev)
    if len(o["eventos"]) > _MAX_EVENTOS:
        # se quitan los más viejos, pero nunca el «paso» de algo que sigue corriendo
        vivos = {k for k, p in o["pasos"].items() if p.get("ok") is None}
        quitar = next((i for i, e in enumerate(o["eventos"]) if not (e["tipo"] == "paso" and e.get("id") in vivos)), 0)
        o["eventos"].pop(quitar)
    return ev


def paso(oid, pid, nombre, entrada=None):
    """Empezó a usar una herramienta. Regresa la frase (para la isla)."""
    f = frase(nombre, entrada)
    with _candado:
        o = _ordenes.get(oid)
        if not o or o["fin"]:
            return f
        if o["escribe"].strip():                      # lo que dijo antes del paso queda como nota
            _evento(o, tipo="nota", texto=o["escribe"].strip()[-600:])
            o["escribe"] = ""
        pid = str(pid or o["n"] + 1)
        o["pasos"][pid] = {"frase": f, "ok": None, "t": time.time()}
        _evento(o, tipo="paso", id=pid, frase=f)
    return f


def fin_paso(oid, pid, error=False, salida=""):
    with _candado:
        o = _ordenes.get(oid)
        if not o or str(pid) not in o["pasos"]:
            return
        p = o["pasos"][str(pid)]
        if p["ok"] is not None:
            return
        p["ok"] = not error
        _evento(o, tipo="fin_paso", id=str(pid), ok=not error, salida=ultimas_lineas(salida),
                segundos=round(time.time() - p["t"], 1))


def texto(oid, completo):
    """Lo que va escribiendo (el trozo desde el último paso), para que se vea en vivo."""
    with _candado:
        o = _ordenes.get(oid)
        if o and not o["fin"]:
            o["escribe"] = limpiar(completo, _MAX_TEXTO)


def permiso(oid, pid, descripcion, cabeza="¿Te parece?"):
    with _candado:
        o = _ordenes.get(oid)
        if o and not o["fin"]:
            o["permiso"] = {"id": pid, "texto": limpiar(descripcion, 400), "cabeza": cabeza}
            o["estado"] = "permiso"
            _evento(o, tipo="permiso", id=pid, texto=o["permiso"]["texto"], cabeza=cabeza)


def fin_permiso(oid, pid, ok):
    with _candado:
        o = _ordenes.get(oid)
        if o and o["permiso"] and o["permiso"]["id"] == pid:
            o["permiso"] = None
            if not o["fin"]:
                o["estado"] = "trabajando"
            _evento(o, tipo="fin_permiso", id=pid, ok=bool(ok))


def fondo(oid, titulo):
    """La orden lanzó un trabajo de fondo (tarea_en_segundo_plano): la burbuja de la app no se cierra hasta que acabe
    y ahí mismo sale el resultado (1 dic 2026: Ónix decía «Buscando…», el resultado se iba a un aviso aparte y en el
    chat parecía que se había quedado en el limbo). Regresa el id del paso, o None si la orden ya no existe."""
    with _candado:
        o = _ordenes.get(oid)
        if not o or o["fin"]:
            return None
        fid = f"fondo{o['n'] + 1}"
        o.setdefault("fondos", {})[fid] = time.time()
        o["pasos"][fid] = {"frase": f"En segundo plano: {_corto(titulo or 'tu encargo', 60)}", "ok": None, "t": time.time()}
        _evento(o, tipo="paso", id=fid, frase=o["pasos"][fid]["frase"])
        return fid


def con_fondo(oid):
    """¿La orden todavía espera un trabajo de fondo?"""
    with _candado:
        o = _ordenes.get(oid)
        return bool(o and not o["fin"] and o.get("fondos"))


def fin_fondo(oid, fid, resultado="", error=False):
    """Acabó el trabajo de fondo. Si era lo último que faltaba, la orden termina con su resultado. Regresa True si
    alguien está viendo la burbuja (la app preguntó hace poco): entonces no hace falta mandarlo también como aviso."""
    with _candado:
        o = _ordenes.get(oid)
        if not o or fid not in o.get("fondos", {}):
            return False
        o["fondos"].pop(fid, None)
        p = o["pasos"].get(fid)
        if p and p["ok"] is None:
            p["ok"] = not error
            _evento(o, tipo="fin_paso", id=fid, ok=not error, salida=[], segundos=round(time.time() - p["t"], 1))
        o.setdefault("de_fondo", []).append(limpiar(resultado, 6000))
        viendo = time.time() - o["ultimo_poll"] < 25
        pendiente = o.get("fin_pendiente")
    if pendiente is not None and not con_fondo(oid):
        # fin() le suma lo de fondo a lo que ya había dicho («Va, lo busco»)
        hay_algo = any(x and x.strip() for x in [pendiente.get("respuesta", "")] + o.get("de_fondo", []))
        fin(oid, pendiente.get("respuesta", "") if hay_algo else "Listo.",
            "error" if error and pendiente.get("estado") == "listo" else pendiente.get("estado", "listo"))
    return viendo


def fin(oid, respuesta="", estado="listo"):
    """Terminó (listo, error o detenida). Los pasos que seguían abiertos se cierran. Si todavía espera un trabajo
    de fondo (y no la paraste), se queda trabajando: termina cuando acabe ese trabajo (fin_fondo). Lo que ya
    terminó de fondo va en la respuesta, después de lo que dijo."""
    with _candado:
        o = _ordenes.get(oid)
        if not o or o["fin"]:
            return
        if o.get("fondos") and estado != "detenida":
            o["fin_pendiente"] = {"respuesta": respuesta, "estado": estado}
            if respuesta and respuesta.strip():          # lo que dijo («Va, lo busco») queda como nota en la burbuja
                _evento(o, tipo="nota", texto=limpiar(respuesta, 600))
            o["escribe"] = ""
            return
        # un trabajo de fondo que acabó ANTES de que cerrara la orden: su resultado se quedaba en «de_fondo» y nadie
        # lo leía (ni burbuja ni aviso, porque la app estaba viendo) (1 dic 2026, auditoría)
        de_fondo = [x for x in o.pop("de_fondo", []) if x and x.strip()]
        if de_fondo:
            partes = ([respuesta] if respuesta and respuesta.strip() else []) + de_fondo
            respuesta = "\n\n".join(partes[-2:])
        for k, p in o["pasos"].items():
            if p["ok"] is None:
                p["ok"] = estado == "listo"
                _evento(o, tipo="fin_paso", id=k, ok=p["ok"], salida=[], segundos=round(time.time() - p["t"], 1))
        o["permiso"] = None
        o["fin"] = time.time()
        o["estado"] = estado
        o["respuesta"] = limpiar(respuesta, 8000)
        o["escribe"] = ""
        _evento(o, tipo="fin", estado=estado, segundos=round(o["fin"] - o["inicio"], 1),
                pasos=len(o["pasos"]))


def estado_de(oid):
    with _candado:
        o = _ordenes.get(oid)
        return o["estado"] if o else None


def ultimo_poll(oid):
    with _candado:
        o = _ordenes.get(oid)
        return o["ultimo_poll"] if o else 0.0


def leer(oid, desde=0):
    """Para la app: los eventos después de `desde` y cómo va. None si no la conozco (otra compu, se reinició)."""
    try:
        desde = int(desde or 0)
    except (TypeError, ValueError):
        desde = 0
    with _candado:
        o = _ordenes.get(str(oid or ""))
        if not o:
            return None
        o["ultimo_poll"] = time.time()
        return {"ok": True, "id": o["id"], "estado": o["estado"], "inicio": o["inicio"], "fin": o["fin"] or None,
                "ahora": time.time(), "n": o["n"], "eventos": [dict(e) for e in o["eventos"] if e["n"] > desde],
                "escribe": o["escribe"], "respuesta": o["respuesta"] if o["fin"] else "",
                "permiso": dict(o["permiso"]) if o["permiso"] else None,
                "pasos": len(o["pasos"])}


# ---------------------------------------------------------------- se reinicia a sí misma a media orden
# Al «actualízate y reiníciate», el proceso se muere a la mitad y la app se quedaba con «Ya no supe cómo terminó».
# Antes de reiniciar se guarda la orden en disco; al arrancar, se vuelve a poner como terminada con un «ya regresé».
def _archivo_reinicio():
    from pathlib import Path
    return Path.home() / ".onix" / "orden_al_reiniciar.json"


def guardar_para_reinicio(oid):
    import json
    import os
    with _candado:
        o = _ordenes.get(str(oid or ""))
        if not o or o["fin"]:
            return False
        datos = {"id": o["id"], "texto": o["texto"], "inicio": o["inicio"], "n": o["n"],
                 "eventos": [dict(e) for e in o["eventos"]][-_MAX_EVENTOS:],
                 "pasos": {k: dict(v) for k, v in o["pasos"].items()}, "t": time.time()}
    try:
        a = _archivo_reinicio()
        a.parent.mkdir(parents=True, exist_ok=True)
        tmp = a.with_name(a.name + ".tmp")
        tmp.write_text(json.dumps(datos), encoding="utf-8")
        os.replace(tmp, a)
        return True
    except OSError:
        return False


def al_arrancar(mensaje):
    """Si me reinicié a media orden (hace menos de 15 min), la orden queda como «Hecho» con `mensaje`. Regresa su id."""
    import json
    a = _archivo_reinicio()
    try:
        datos = json.loads(a.read_text(encoding="utf-8"))
    except Exception:
        return None
    finally:
        try:
            a.unlink()
        except OSError:
            pass
    if not isinstance(datos, dict) or time.time() - float(datos.get("t") or 0) > 15 * 60 or not datos.get("id"):
        return None
    with _candado:
        o = {"id": str(datos["id"]), "texto": str(datos.get("texto") or "")[:300], "inicio": float(datos["inicio"]),
             "fin": 0.0, "estado": "trabajando", "eventos": list(datos.get("eventos") or [])[-_MAX_EVENTOS:],
             "n": int(datos.get("n") or 0), "escribe": "", "respuesta": "", "pasos": dict(datos.get("pasos") or {}),
             "permiso": None, "ultimo_poll": 0.0}
        _ordenes[o["id"]] = o
    fin(o["id"], mensaje, "listo")
    return o["id"]


def _reiniciar():
    """(Para las pruebas.)"""
    with _candado:
        _ordenes.clear()
    _hilo.id = None

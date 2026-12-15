"""Puente entre Ónix (la PC) y el Ónix Pin.

El Pin manda tu voz por Wi-Fi, aquí se transcribe con el mismo Whisper de Ónix y entra como si le hubieras
hablado al micrófono de la PC. Lo que Ónix contesta en voz se manda al Pin (MP3 con la misma voz de Edge)
y sus estados (escuchando, pensando, feliz...) se vuelven los ojos del Pin.

Endpoints (todos piden el encabezado X-Onix-Token con config.json > pin > token):
  POST /pin/voz        audio PCM 16 bits, 16 kHz, mono (crudo, sin encabezado WAV)
  GET  /pin/estado     {"ojos", "texto", "audio", "v"}; ?v=N espera hasta 20 s a que algo cambie
  GET  /pin/audio/ID.mp3?t=TOKEN   el MP3 que el Pin tiene que reproducir (token en la URL: el reproductor no manda encabezados)
  POST /pin/evento     {"tipo": "mute"|"bateria"|"corona"|"volumen_pc", ...} para que Ónix sepa del Pin
                       ("volumen_pc" con {"delta": ±n} sube o baja la PC 2 puntos por clic y contesta {"pct"})
  POST /pin/grabacion  una grabación larga (clase o junta), PCM igual que /pin/voz: se transcribe y resume como
                       las clases grabadas en la PC, y el resumen te llega a la app (modo Plaud)
  GET  /pin/imagen/ID.jpg?t=TOKEN   la imagen que Ónix quiere enseñar en la pantalla

En /pin/estado también viene "pantalla": lo que Ónix quiere que enseñes, con "id" para que el Pin sepa cuándo
cambió, "segundos" para regresar a los ojos y "paginas": las URLs de los JPEG que Ónix ya dibujó (pin_pantallas.py:
letra IBM Plex, íconos y todo centrado para la pantalla redonda). Los campos sencillos (titulo, texto, items...)
quedan por si una imagen no llega. Un timer o el modo enfoque vienen como tipo "cuenta" con {"total", "quedan"}: el
Pin dibuja el avance y los números él mismo.

También viene "grabando" (segundos que lleva Ónix grabando una clase, o nada), "alarmas" (tus próximas alarmas,
para que el Pin suene solo como despertador aunque la PC esté apagada), "callar" (una alarma que ya apagaste en
otro lado), "ahora" y "offset" (la hora de la PC, por si el Pin no tiene NTP).
  GET  /pin/sonido/alarma.wav   el sonido del despertador (el Pin lo guarda una vez)
  POST /pin/grabacion/trozo?id=X&n=N   un pedazo (10 s, PCM 16 kHz) de una grabación larga hecha en el Pin
  POST /pin/grabacion/fin?id=X&n=TOTAL&nombre=...   ya subieron todos: se junta, se transcribe y se resume
En /pin/estado viene "grabar" ({"id", "accion": empezar|parar, "nombre"}) cuando le dices «graba la clase» al Pin.

Firmware v0.4 (manda X-Onix-Version: 4): la corona pasa "tarjetas" desde las caritas, como en un reloj. En /pin/estado
vienen "tarjetas" ([{"id", "url", "dig"}], ya en orden: primero las que aplican ahorita, timer, grabación y música,
luego las que escogiste en Ajustes), "cuenta" (el timer que corre, {"id", "total", "quedan"}: el Pin lo dibuja
alrededor de los ojos) y "esfera" (cuándo regresar a las caritas, cuándo dormirse, modo noche). "dig" dice qué
números pone el Pin encima del fondo: "hora", "cuenta" o "grab". Al hablar, el Pin manda X-Onix-Viendo con la
tarjeta que tenías enfrente, para que «¿y mañana?» se entienda.

Firmware v0.6: el túnel cifrado a la nube (WireGuard) para cuando tu PC está apagada (pin_nube.py y
docs/pin-nube-wireguard.md):
  POST /pin/vincular   también trae "wg_pub" (la llave pública que hizo el Pin): si la nube del Pin está prendida, tu
                       PC amarra ese par (nombre, llave), contesta al instante con "nube_pendiente" y lo da de alta en la
                       nube en segundo plano
  POST /pin/nube       {"id", "wg_pub"}: el Pin, en tu Wi-Fi, pide lo de su túnel {endpoint, server_pub, ip, token}; solo
                       para el par amarrado al vincularse (con el token de la casa no se mete otra llave)
  En /pin/estado viene "nube" (si el Pin puede usar el túnel cuando tu PC no contesta) y "nube_ep"/"nube_srv" (dónde
  está tu nube ahorita: si no es lo que el Pin tiene guardado, se lo vuelve a pedir a tu PC).
  En la nube, lo que llega por el túnel (10.77.0.0/24) solo puede pedir /pin/*, con la llave del túnel de ESE Pin y
  desde SU IP; nunca /cel/* (pin_nube.py, _ok_tunel). Con tu PC apagada, /cel/pin/codigo lo da la nube ("modo":
  "nube") y la app le pasa al Pin lo público del túnel; /cel/pin/registrar trae de la app la llave pública del Pin
  (después de que confirmaste su huella) y el Pin, por el túnel, solo recibe su llave del túnel.
"""
import asyncio
import json
import logging
import os
import re
import sys
import threading
import time
import uuid
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

from . import nube_segura as NS
from . import olvidar as OL
from . import pin_firma as PF
from . import pin_nube as PN
from . import pin_pantallas as PP
from . import tts as TTS
from . import tunel_pc as _TUN

log = logging.getLogger("onix.pin")

# Con la perilla apretada sí le estás hablando: un «sí», «no» o «va» contesta lo que preguntó (¿le marco?, ¿lo junto?).
# Antes todo lo de 2 letras o menos se tiraba como ruido y el «sí» del Pin se perdía sin aviso (30 nov 2026).
_CORTAS_QUE_SI = {"si", "no", "va", "ok", "ya", "sip", "nop", "nel"}

# En la nube, Inicio y Proyectos le preguntan a tus compus todas a la vez y con este tope (5.92). Antes iban en fila y
# con 20 s cada una: una MacBook dormida (o que despertó un rato y se volvió a dormir) congelaba la app 18 a 22 s
ESPERA_COMPUS_S = 6
ESPERA_OTRAS_S = 4             # lo de Inicio de las compus que no atienden (avisos, permisos): ya era 4 s


def es_ruido(texto):
    """True si lo que oyó Whisper es ruido de 1 o 2 letras («y», «a», «eh»), no una respuesta corta de verdad."""
    import unicodedata
    t = "".join(c for c in unicodedata.normalize("NFD", (texto or "").lower()) if unicodedata.category(c) != "Mn")
    t = t.strip(" .,!?¡¿").replace(" ", "")
    return len(t) <= 2 and t not in _CORTAS_QUE_SI

class _PeticionMala(ValueError):
    """Algo que mandó el cliente no sirve (cuerpo, tamaño, JSON): se contesta con este código, sin traza."""
    def __init__(self, codigo=400, texto="Petición inválida"):
        super().__init__(texto)
        self.codigo, self.texto = codigo, texto


def _objeto(crudo, defecto=b"{}"):
    """El cuerpo JSON de una petición, que tiene que ser un objeto ({...}); si no, _PeticionMala (400)."""
    v = json.loads(crudo or defecto)
    if not isinstance(v, dict):
        raise _PeticionMala(400, "Se esperaba un objeto JSON")
    return v


def _igual(a, b):
    """Comparación en tiempo constante que nunca revienta: con texto no ASCII (un token raro en una cabecera)
    hmac.compare_digest(str, str) lanzaba TypeError antes de revisar la llave."""
    a = a if isinstance(a, (bytes, bytearray)) else str(a if a is not None else "").encode("utf-8", "surrogatepass")
    b = b if isinstance(b, (bytes, bytearray)) else str(b if b is not None else "").encode("utf-8", "surrogatepass")
    import hmac
    return hmac.compare_digest(a, b)


BORRAR_PLATICA = "__borrar_platica__"

OJOS = {  # estados de Ónix -> animación de ojos del Pin
    "idle": "reposo", "escuchando": "escuchando", "siguiendo": "escuchando", "pensando": "pensando", "trabajando": "pensando",
    "hablando": "hablando", "feliz": "feliz", "triste": "triste", "alerta": "alerta", "dormido": "dormido",
}


TARJETAS = {  # todas las carátulas, en el orden sugerido. Las del momento solo salen cuando aplican.
    "timer": ("Timer", "Solo mientras corre uno: el anillo y lo que falta"),
    "grabacion": ("Grabación", "Solo mientras grabas una clase, en el Pin o en la PC"),
    "musica": ("Música", "Lo que suena en tu Spotify con la portada del álbum (con clic: siguiente, pausa, volumen)"),
    "hora": ("Hora", "La hora grande con el día"),
    "ultimo": ("Lo último", "Lo último que te contestó Ónix en el Pin, para leerlo otra vez (con clic, lo de antes)"),
    "clima": ("Clima", "Temperatura, máxima, mínima y si va a llover"),
    "agenda": ("Agenda", "Lo que te queda hoy (o mañana, ya en la noche)"),
    "tareas": ("Entregas", "Lo que tienes que entregar en Canvas esta semana"),
    "notificaciones": ("Notificaciones", "Las últimas de tus apps importantes"),
    "walkie": ("Walkie", "Notas de voz con tus amigos: clic, escoges a quién y mantienes la perilla para hablarle"),
    "claude": ("Uso de Claude", "Cuánto llevas de tus 5 horas y de la semana"),
    "monedas": ("Monedas", "Cuántos pesos vale cada moneda que escojas"),
    "correo": ("Correo", "Cuántos sin leer y de quién"),
    "pendientes": ("Pendientes", "Tus recordatorios y alarmas que vienen"),
    "acciones": ("Acciones", "Precio y cuánto cambió hoy, de los símbolos que pongas"),
}
DEL_MOMENTO = ("timer", "grabacion", "musica")
DEFECTO_TARJETAS = ["timer", "grabacion", "musica", "hora", "ultimo", "clima", "agenda", "tareas", "notificaciones", "walkie",
                    "claude", "monedas"]
CADA = {"hora": 30, "ultimo": 60, "agenda": 300, "clima": 900, "notificaciones": 60, "tareas": 900, "claude": 300, "musica": 20,
        "grabacion": 30, "walkie": 120, "correo": 300, "pendientes": 60, "monedas": 1800, "acciones": 300}


# carátulas con texto de otros (asuntos, mensajes, títulos de Canvas o de la agenda, notas del Walkie): si al hablar
# la tenías enfrente, eso entra a la plática y el cerebro lo ve, así que va marcado como de fuera
TARJETAS_DE_FUERA = frozenset({"notificaciones", "correo", "walkie", "agenda", "tareas", "pendientes"})
NUEVAS = ("walkie", "ultimo")   # carátulas que llegaron después: salen prendidas aunque ya hayas escogido las tuyas


def orden_y_elegidas(conf):
    """(orden completo de las carátulas, las que están prendidas) según Ajustes, con las nuevas al final."""
    orden = [x for x in (conf.get("orden") or []) if x in TARJETAS]
    conocidas = set(conf.get("conocidas") or [])
    for x in NUEVAS:                                   # una nueva que nunca habías visto: donde va por defecto
        if orden and x not in orden and x not in conocidas:
            antes = [y for y in list(TARJETAS) if y in orden and list(TARJETAS).index(y) < list(TARJETAS).index(x)]
            orden.insert((orden.index(antes[-1]) + 1) if antes else 0, x)
    orden += [x for x in TARJETAS if x not in orden]
    elegidas = set(x for x in (conf.get("tarjetas") or DEFECTO_TARJETAS) if x in TARJETAS)
    if conf.get("tarjetas"):
        elegidas |= {x for x in NUEVAS if x not in conocidas}
    return orden, elegidas


# tokens equivocados por IP (para frenar a quien intente adivinar el token desde internet)
_fallos, _bloqueados = {}, {}
_candado_fallos = threading.Lock()


def _fecha_compilado(texto):
    """«Oct 18 2026 03:40:12» (__DATE__ __TIME__ del firmware, hora de tu PC) -> epoch, o 0."""
    meses = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]   # sin depender del idioma
    try:
        mes, dia, anio, hms = str(texto or "").split()
        h, m, sg = (int(x) for x in hms.split(":"))
        return time.mktime((int(anio), meses.index(mes) + 1, int(dia), h, m, sg, 0, 0, -1))
    except (ValueError, OverflowError):
        return 0.0


# Placas que no se actualizan por Wi-Fi. La Zero trae 4 MB de memoria y el firmware no cabe dos veces: antes Ónix
# se lo mandaba de todos modos, el Pin bajaba 2 MB para nada y la app decía «se está actualizando» sin ser cierto.
POR_CABLE = {"onix-zero": "Este Pin se actualiza por cable: conéctalo a tu compu y corre SUBIR_AL_PIN.command"}


def _subir_volumen(audio):
    """El micrófono del prototipo (analógico) llega bajito: lo sube parejo hasta un buen nivel, sin saturar."""
    x = audio.astype(np.float32)
    x -= float(np.mean(x))
    pico = float(np.percentile(np.abs(x), 99.5)) if len(x) else 0.0
    if 200 < pico < 12000:
        x *= min(10.0, 12000.0 / pico)
    return np.clip(x, -32768, 32767).astype(np.int16)



def _mp3_mas_fuerte(mp3, pico_meta=0.89, tope=10.0):
    """Una nota del Walkie con el volumen emparejado: el pico al ~-1 dB (sin saturar), hasta 10 veces más fuerte.
    Las del iPhone y las del Pin llegan muy distintas; en la bocinita del Pin las bajitas casi no se oían."""
    import io
    import av
    muestras, rate = [], 24000
    with av.open(io.BytesIO(mp3), "r") as ent:
        rem = av.AudioResampler(format="s16", layout="mono", rate=rate)
        for frame in ent.decode(audio=0):
            for f in rem.resample(frame):
                muestras.append(f.to_ndarray().reshape(-1))
        for f in rem.resample(None) or []:
            muestras.append(f.to_ndarray().reshape(-1))
    if not muestras:
        return mp3
    x = np.concatenate(muestras).astype(np.float32)
    pico = float(np.percentile(np.abs(x), 99.9)) if len(x) else 0.0
    if pico < 50:
        return mp3
    g = min(tope, pico_meta * 32767.0 / pico)
    if g <= 1.05:
        return mp3
    x = np.clip(x * g, -32767, 32767).astype(np.int16)
    sal = io.BytesIO()
    with av.open(sal, "w", format="mp3", options={"id3v2_version": "0", "write_xing": "0"}) as out:
        st = out.add_stream("libmp3lame", rate=rate)
        st.layout = "mono"
        st.bit_rate = 48000
        paso = 1152 * 8
        for i in range(0, len(x), paso):
            fr = av.AudioFrame.from_ndarray(x[i:i + paso].reshape(1, -1), format="s16", layout="mono")
            fr.sample_rate = rate
            for p in st.encode(fr):
                out.mux(p)
        for p in st.encode(None):
            out.mux(p)
    return sal.getvalue()


# La Ónix de la nube (por Tailscale): lo de la app le llega a tu PC desde aquí
from nucleo import mi_nube as _mi_nube
_NUBE_IPS = {_mi_nube.host()}


def _sin_cerebro_aqui(ruta, ip):
    """Una orden de la app que te pasó la nube (texto, foto o voz) y en esta compu Claude Code no abre (se quedó a
    medio actualizar): mejor que la haga la nube, que tiene el suyo, en vez de contestar «no pude usar mi cerebro»."""
    if os.environ.get("ONIX_NUBE") or ip not in _NUBE_IPS:
        return False
    if not str(ruta or "").split("?")[0] in ("/cel/texto", "/cel/archivo", "/cel/voz", "/cel"):
        return False
    try:
        from nucleo import jarvis as J
        return not J.claude_code_responde()
    except Exception:
        return False


def _ext_audio(tipo):
    """La extensión para el archivo temporal según el tipo que mandó el cel (el decodificador abre cualquiera)."""
    t = (tipo or "").lower()
    for clave, ext in (("wav", ".wav"), ("caf", ".caf"), ("mpeg", ".mp3"), ("mp3", ".mp3"), ("aac", ".aac"),
                       ("ogg", ".ogg"), ("opus", ".opus"), ("flac", ".flac"), ("webm", ".webm"), ("amr", ".amr")):
        if clave in t:
            return ext
    return ".m4a"


def _de_confianza(ip):
    """La misma PC o alguien dentro de tu Tailscale (100.64.0.0/10). Los Pines del túnel de la nube (10.77.0.0/24)
    nunca: ellos solo piden /pin/* (pin_nube.py) y jamás tienen los poderes de la app."""
    import ipaddress
    try:
        a = ipaddress.ip_address(str(ip).split("%")[0])
        if getattr(a, "ipv4_mapped", None):
            a = a.ipv4_mapped
        if PN.ip_del_tunel(a):
            return False
        return a.is_loopback or a in ipaddress.ip_network("100.64.0.0/10") or a in ipaddress.ip_network("fd7a:115c:a1e0::/48")
    except ValueError:
        return False


def _de_la_red(ip):
    """Alguien de tu Wi-Fi (o la misma PC): un Pin recién conectado todavía no tiene token. En la nube, lo que llega por
    el túnel del Pin no es «tu Wi-Fi» (10.77.0.0/24 también es privada): eso lo revisa pin_nube.py aparte."""
    import ipaddress
    try:
        a = ipaddress.ip_address(str(ip).split("%")[0])
        if getattr(a, "ipv4_mapped", None):
            a = a.ipv4_mapped
        if os.environ.get("ONIX_NUBE") and PN.ip_del_tunel(a):
            return False
        return a.is_loopback or (a.is_private and a not in ipaddress.ip_network("100.64.0.0/10"))
    except ValueError:
        return False


# Conectar un Pin nuevo: un código de 6 números que da la app y que se escribe en la página del Pin
VINCULO_DURA = 15 * 60
VINCULO_INTENTOS = 5
PUERTO_DESCUBRIR = 8769                 # UDP: el Pin pregunta «ONIX?» en la red y tu PC le contesta dónde está
ESPERA_WALKIE = 20                      # segundos que la nube aguanta una /bandeja del Walkie hasta que llegue una nota
PAUSA_WALKIE = 30                       # cada cuánto pregunta una compu que no se queda esperando
ESPERA_RELEVO = 0.4                     # lo que espera cada compu de relevo, por su lugar en «Tus compus», para contestar
ESPERA_RELEVO_MAX = 1.2                 # el Pin escucha 1.5 s por intento: la última de la fila todavía alcanza
_vinculo = {"codigo": "", "vence": 0.0, "intentos": 0, "estado": "", "pin": "", "t": 0.0, "wg_pub": "", "huella": ""}
VINCULO_RECHAZO = 30 * 60               # cuánto tiempo después de conectarlo puedes decir «no era mi Pin»
_candado_vinculo = threading.Lock()


def _frase_corta(texto, tope=140):
    """La primera frase (para el modo «poco»): lo demás ya está escrito en la pantalla."""
    t = " ".join(str(texto).split())
    m = re.match(r"(.+?[.!?…])(\s|$)", t)
    corta = m.group(1) if m else t
    if len(corta) > tope:
        corta = corta[:tope].rsplit(" ", 1)[0] + "…"
    return corta


_CORTAS_VALEN = {"si", "no", "va", "ok", "ya"}


def _muy_corto(texto):
    """¿Llegó vacío (o una letra suelta)? «Sí» y «no» son cortitos pero SÍ valen: contestan un permiso pendiente.
    Antes cualquier cosa de 2 letras se tiraba como «dictado vacío» y tu «sí» desde el iPhone nunca llegaba."""
    import unicodedata
    t = (texto or "").strip(" .,!?¡¿").replace(" ", "").lower()
    t = "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")
    return len(t) <= 2 and t not in _CORTAS_VALEN

_PEDAZO_VIDEO = 4 * 1048576          # por el túnel cada respuesta viaja entera (base64): de 4 en 4 MB


def _rango(cabecera, desde, hasta, tam):
    """(inicio, fin) inclusivo a servir. Primero desde/hasta de la URL (la nube por el túnel), luego Range: bytes=a-b,
    bytes=a- o bytes=-n. None si no pidió rango; False si el rango no se puede."""
    if desde not in (None, ""):
        try:
            a = int(desde)
            b = int(hasta) if hasta not in (None, "") else tam - 1
        except ValueError:
            return False
    else:
        m = re.fullmatch(r"\s*bytes=(\d*)-(\d*)\s*", cabecera or "")
        if not cabecera:
            return None
        if not m or (not m.group(1) and not m.group(2)):
            return False
        if m.group(1):
            a = int(m.group(1))
            b = int(m.group(2)) if m.group(2) else tam - 1
        else:                                       # bytes=-500: los últimos 500
            n = int(m.group(2))
            a, b = max(0, tam - n), tam - 1
    b = min(b, tam - 1)
    if a < 0 or a > b or a >= tam:
        return False
    return a, b


def _servir_video(h, puente, qs):
    """App › Proyectos: el video (o audio, imagen, PDF) de un proyecto, con Range para que el reproductor del iPhone
    adelante sin bajarlo todo. En tu compu sale del disco (solo lo que está dentro de la carpeta del proyecto). En la nube
    se pide a la compu que lo tiene, de 4 en 4 MB (directo o por su túnel), y se va pasando sin guardarlo entero."""
    import urllib.parse
    from nucleo import proyectos as PR
    g = lambda k, n=60: (qs.get(k) or [""])[0][:n]
    pid, v, ver, bajar = g("id", 20), g("v", 10) or "previa", g("ver", 6), g("bajar", 2) == "1"
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,20}", pid or "-") or v not in ("previa", "final", "poster"):
        return h._json({"error": "No existe"}, 404)
    if not os.environ.get("ONIX_NUBE"):
        ruta, tipo = PR.ruta_de(pid, v, ver or None)
        if not ruta:
            return h._json({"error": "Ese archivo ya no está en la compu"}, 404)
        tam = ruta.stat().st_size
        rango = _rango(h.headers.get("Range"), g("desde", 20), g("hasta", 20), tam)
        if rango is False:
            h.send_response(416)
            h.send_header("Content-Range", f"bytes */{tam}")
            h.send_header("Content-Length", "0")
            h.end_headers()
            return
        a, b = rango if rango else (0, tam - 1)
        h.send_response(206 if rango else 200)
        h.send_header("Content-Type", tipo)
        h.send_header("Accept-Ranges", "bytes")
        h.send_header("Content-Length", str(b - a + 1))
        if rango:
            h.send_header("Content-Range", f"bytes {a}-{b}/{tam}")
        h.send_header("X-Onix-Tam", str(tam))
        if bajar:
            h.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(ruta.name))
        h.end_headers()
        with open(ruta, "rb") as f:
            f.seek(a)
            falta = b - a + 1
            while falta > 0:
                trozo = f.read(min(1048576, falta))
                if not trozo:
                    break
                try:
                    h.wfile.write(trozo)
                except (BrokenPipeError, ConnectionResetError):
                    return                              # el reproductor cerró la conexión (se movió a otro punto)
                falta -= len(trozo)
        return
    # en la nube: a la compu que tiene el proyecto
    compus = puente._compus_de_trabajo()
    quiere = g("compu", 20)
    destino = next((c for c in compus if c[0] == quiere), None) if quiere else (compus[0] if compus else None)
    if not destino:
        return h._json({"error": "La compu que tiene ese proyecto está apagada", "apagada": True}, 503)
    base = {"id": pid, "v": v, "ver": ver}
    try:
        info = puente._a_la_pc(destino[2], "POST", "/cel/proyectos", {"accion": "video_info", **base}, espera=20)
    except Exception as e:
        return h._json({"error": f"{destino[1]} no contestó ({e.__class__.__name__})"}, 502)
    if not info.get("ok"):
        return h._json({"error": info.get("error") or "No está"}, 404)
    tam, tipo = int(info.get("tam") or 0), str(info.get("tipo") or "application/octet-stream")
    if tam <= 0:
        return h._json({"error": "Está vacío"}, 404)
    rango = _rango(h.headers.get("Range"), None, None, tam)
    if rango is False:
        h.send_response(416)
        h.send_header("Content-Range", f"bytes */{tam}")
        h.send_header("Content-Length", "0")
        h.end_headers()
        return
    a, b = rango if rango else (0, tam - 1)
    h.send_response(206 if rango else 200)
    h.send_header("Content-Type", tipo)
    h.send_header("Accept-Ranges", "bytes")
    h.send_header("Content-Length", str(b - a + 1))
    if rango:
        h.send_header("Content-Range", f"bytes {a}-{b}/{tam}")
    if bajar:
        h.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(str(info.get("nombre") or "video")))
    h.end_headers()
    import urllib.request
    cab = {"X-Onix-Token": puente.token or ""}
    if puente.token_app():
        cab["Authorization"] = "Bearer " + puente.token_app()
    ip = destino[2]
    pos = a
    while pos <= b:
        fin = min(b, pos + _PEDAZO_VIDEO - 1)
        q = urllib.parse.urlencode({**base, "desde": pos, "hasta": fin})
        req = urllib.request.Request(f"http://{ip}:{_TUN.puerto(ip, puente.puerto)}/cel/proyectos/video?{q}", headers=cab)
        try:
            with NS.abrir(req, timeout=120) as r:
                datos = r.read(fin - pos + 1)
        except Exception as e:
            log.info("Video del proyecto: se cortó en %d de %d (%s)", pos, tam, e.__class__.__name__)
            return
        if not datos:
            return
        try:
            h.wfile.write(datos)
        except (BrokenPipeError, ConnectionResetError):
            return
        pos += len(datos)


def OL_privado():
    from nucleo import privado
    return privado


ARCHIVO_PENDIENTE_SEG = 15 * 60         # la foto que mandaste sin mensaje la toma el siguiente mensaje hasta 15 min


def _orden_cel(cerebro, texto, desde, progreso=False):
    """Pasa la orden al cerebro. Antes un TypeError de ADENTRO (un bug) se tomaba como «cerebro viejo sin desde» y
    la orden se volvía a correr: dos veces la misma (dos permisos, dos suspensiones). Ahora se revisa la firma.
    progreso: el chat de la app nueva sabe seguir la orden paso a paso (si el cerebro también sabe)."""
    import inspect
    try:
        params = inspect.signature(cerebro.orden_del_cel).parameters
        acepta, con_progreso = "desde" in params, "progreso" in params
    except (TypeError, ValueError):
        acepta, con_progreso = True, False
    if not acepta:
        return cerebro.orden_del_cel(texto)
    if progreso and con_progreso:
        return cerebro.orden_del_cel(texto, desde=desde, progreso=True)
    return cerebro.orden_del_cel(texto, desde=desde)

class _Servidor(ThreadingHTTPServer):
    """El puente. En la Mac con SO_REUSEPORT: al reiniciar Ónix, las conexiones que dejó el Ónix anterior (el Pin
    esperando su consulta larga) se quedan medio cerradas hasta 30 s y macOS no dejaba abrir el puerto otra vez; la
    app del cel tardaba eso en encontrar a la Mac. (En Windows no hace falta y ahí significa otra cosa.)"""
    allow_reuse_port = sys.platform == "darwin"
    daemon_threads = True


class PuentePin(threading.Thread):
    def __init__(self, cerebro, cfg):
        super().__init__(daemon=True)
        self.cerebro = cerebro
        self.cfg = cfg                  # el mismo dict de Ónix: lo que cambies en Ajustes se ve aquí al instante
        pc = cfg.get("pin", {})
        self.puerto = int(os.environ.get("ONIX_PUENTE_PUERTO") or pc.get("puerto", 8766))
        self.token = pc.get("token", "")
        self.voz = cfg.get("voz", "es-MX-DaliaNeural")
        self.velocidad = cfg.get("velocidad_voz", "+8%")
        if os.environ.get("ONIX_NUBE"):             # en la PC lo deja listo la voz de la PC (voz.py)
            TTS.preparar(self.voz, cfg)
        self.carpeta = Path.home() / ".onix" / "pin"
        self.carpeta.mkdir(parents=True, exist_ok=True)
        self.cambio = threading.Condition()
        self._candado_resp = threading.Lock()
        self._ultima_resp = ("", 0)
        self.v = 0
        self.estado = {"ojos": "reposo", "texto": "", "audio": None, "pantalla": None, "grabando": None,
                       "walkie": {"amigos": [], "pendientes": []}}
        self.fuente_pantalla = None     # (tipo, datos) de la pantalla actual, para redibujarla si cambia el tamaño
        self.alarmas_de = None          # función que regresa tus próximas alarmas (la pone app.py)
        self.al_evento_alarma = None    # (accion, id) cuando la pospones o apagas en el Pin
        self.pantalla_sonando = None    # (id de la pantalla, id del timer/alarma) mientras suena en la PC
        self.lista_app = None           # función (id) -> [{"linea","titulo","texto","decir"}] o None (la pone app.py)
        self.clima_ojos = None          # función () -> {"t": 24, "i": "sol|nube|lluvia|gota|luna"} (la pone app.py)
        self._clima_cache = (0.0, None)
        self._clima_pidiendo = False
        self._listas = {}               # lo último que se mandó de cada app, para saber qué elegiste
        self._callar = ("", 0.0)
        self._buscar = ("", 0.0)       # «encontrar mi Pin» desde la app: el Pin suena (lo lee en su consulta)
        self._a_conectar = ("", 0.0)   # App › Pin › Conectar a otro Wi-Fi: el Pin prende su red (se manda una vez)
        self._actualizar = None        # App › Pin › Actualizar: {id, sha256, n, t} (se manda una vez)
        self._fw_servir = None         # el firmware que el Pin baja de /pin/firmware.bin: {id, datos, t}
        self.fw_placa = ""             # qué firmware trae el Pin (X-Onix-Placa, el env de PlatformIO)
        self.fw_compilado = 0.0        # cuándo se compiló (X-Onix-Compilado)
        self.segunda = False           # esta Ónix es tu segunda compu (la Mac): atiende al Pin pero no toca el túnel
        self._auto_fw = {"fuente": 0.0, "enviado": 0.0, "fallo": 0.0}   # la actualización sola (ver _bucle_auto_fw)
        self.base = None                # la cuenta (timer / enfoque) que regresa cuando se quita otra pantalla
        self.fuente_base = None
        self._fondos = {}
        self.orden_grab = None          # {"id", "accion", "nombre", "t"}: que el Pin empiece/pare de grabar él solo
        self.grabando_pin = None        # (id de la orden, epoch) mientras el Pin graba una clase
        self.marcas_pin = None          # {"desde": epoch, "marcas": [...]} lo que marcaste mientras graba
        self.imagenes = {}
        self.oled = False                 # el prototipo con OLED 128x64 lo dice en cada consulta (X-Onix-Oled)
        self.lado = int(pc.get("pantalla", 390))        # lo dice el Pin en cada consulta (240 la Fase 1, 390 la M6.9)
        self.ultimo_uso = 0.0          # cuándo le hablaste por última vez desde el Pin
        self.ultimo_libre = 0.0        # cuándo mandó el Pin lo último que oyó en manos libres (estás cerca de él)
        self.rssi = None               # señal de Wi-Fi del Pin en dBm (si el firmware la manda)
        self.bateria = None            # (porcentaje, cuándo) de la batería del Pin, si la sabe medir
        self.cargando = False          # el Pin dice que está cargando
        self.audios = {}
        self.conectado = 0.0
        self.visto_tunel = 0.0          # (nube) cuándo habló el Pin por el túnel cifrado por última vez
        self.fuente_tarjetas = None     # función (id) -> (tipo, datos, resumen) o None (la pone app.py)
        self.tarjetas = {}              # id -> {"url", "dig", "clave", "resumen", "t", "ruta"}
        self.notifs = deque(maxlen=12)  # (epoch, app, titulo, texto) para la tarjeta de notificaciones
        self.respuestas = deque(maxlen=5)   # (epoch, texto, pregunta) lo último que contestó Ónix en el Pin (carátula «Lo último»)
        self._forzar = set()
        self._hay_que_dibujar = threading.Event()   # despierta al que dibuja las carátulas
        self._revisada = {}             # id -> cuándo se revisó (aunque no aplicara), para no preguntar a cada rato
        self._envolver()
        threading.Thread(target=self._tarjetero, daemon=True).start()

    # ------------------------------------------------------------ enganches con Ónix
    def estado_texto(self):
        if not self.conectado:
            return "El Pin no se ha conectado desde que abrí Ónix"
        hace = int(time.time() - self.conectado)
        return "El Pin está conectado" if hace < 60 else f"El Pin se conectó por última vez hace {hace // 60} min"

    def cerca(self):
        """El Pin se reportó hace poco: vale la pena mandarle pantallas. En tu PC: le habló en tu Wi-Fi. En la nube:
        solo cuenta si le habló por el túnel cifrado (es como un Pin llega a la nube cuando tu PC está apagada)."""
        visto = self.visto_tunel if os.environ.get("ONIX_NUBE") else self.conectado
        return time.time() - visto < 75

    def latido_pin(self):
        """Lo del Pin que va en el latido de esta Ónix (latidos.pc o latidos.nube, lo lee la app): pin_cerca (le habló
        en los últimos 75 s; en la nube, solo por el túnel), pin_rssi (su última señal de Wi-Fi en dBm, o None) y
        pin_visto (epoch de la última vez que le habló, o None)."""
        visto = self.visto_tunel if os.environ.get("ONIX_NUBE") else self.conectado
        b = self.bateria if self.bateria and time.time() - self.bateria[1] < 600 else None
        return {"pin_cerca": self.cerca(), "pin_rssi": self.rssi, "pin_visto": visto or None,
                "pin_bat": b[0] if b else None, "pin_carga": bool(b and self.cargando)}

    def te_oyo_tambien(self):
        """La PC oyó «Ónix» con su micro, pero el Pin está prendido junto a ti y oyendo (mandó voz hace poco):
        le hablabas al Pin. La respuesta sale en el Pin, no en las bocinas de la PC."""
        if self.cerca() and time.time() - self.ultimo_libre < 20:
            self.ultimo_uso = time.time()
            return True
        return False

    def en_uso(self):
        """Mientras platicas desde el Pin (90 s), Ónix contesta en el Pin y no en las bocinas de la PC."""
        return time.time() - self.ultimo_uso < 90

    def _envolver(self):
        puente = self.cerebro.puente
        enviar = puente.enviar

        def enviar_tambien(**datos):
            enviar(**datos)
            try:
                if datos.get("tipo") == "estado":
                    self._poner(ojos=OJOS.get(datos.get("valor"), "reposo"), texto=(datos.get("texto") or "")[:120])
                    # la respuesta final de Jarvis llega así (estado "feliz" con el texto): también va a la pantalla
                    if datos.get("valor") == "feliz" and datos.get("texto") and self.en_uso():
                        self._recordar_respuesta(datos["texto"])
                    if (datos.get("valor") == "feliz" and datos.get("texto") and self.en_uso()
                            and self.cfg.get("pin", {}).get("respuestas_en_pantalla", True)):
                        threading.Thread(target=self._respuesta_en_pantalla, args=(datos["texto"],), daemon=True).start()
                elif datos.get("tipo") == "grabando":            # Ónix empezó / terminó de grabar una clase
                    self.grabando(datos.get("desde"))
            except Exception as e:
                log.debug("pin estado: %s", e)
        puente.enviar = enviar_tambien

        # le hablaste al Pin: lo que contesta Ónix también sale escrito en su pantalla (aunque Ónix esté en modo
        # callado o breve y no lo diga en voz alta). Pasas páginas con la perilla.
        decir_app = getattr(self.cerebro, "decir", None)
        if decir_app is not None:
            def decir_app_tambien(texto, origen, siempre=False):
                try:
                    if origen == "voz" and texto and self.en_uso():
                        self._recordar_respuesta(texto)
                    if (origen == "voz" and texto and self.en_uso()
                            and self.cfg.get("pin", {}).get("respuestas_en_pantalla", True)):
                        threading.Thread(target=self._respuesta_en_pantalla, args=(texto,), daemon=True).start()
                except Exception as e:
                    log.debug("Pin, respuesta: %s", e)
                return decir_app(texto, origen, siempre)
            self.cerebro.decir = decir_app_tambien

        voz = self.cerebro.voz
        if voz is not None:
            decir = voz.decir

            def decir_tambien(texto, forzar=False):
                if texto and self.en_uso():                  # lo que dice en voz alta también se puede volver a leer
                    self._recordar_respuesta(texto)
                if self.en_uso() and self.cfg.get("pin", {}).get("voz_en_pc"):
                    # el Pin no tiene bocina (prototipo): contesta la PC y el Pin mueve los ojos mientras
                    if texto and not voz.mudo and (voz.activo or forzar):
                        self._poner(ojos="hablando", texto=texto[:120])
                        threading.Thread(target=self._ojos_al_terminar, daemon=True).start()
                    return decir(texto, forzar)
                if self.en_uso():
                    if texto and not voz.mudo and (voz.activo or forzar):
                        threading.Thread(target=self._hablar, args=(texto,), daemon=True).start()
                    return
                return decir(texto, forzar)
            voz.decir = decir_tambien

    def _tarea_de_fondo(self):
        """Una grabación que llegó del Pin o del cel cuenta como trabajo en curso en la isla (al terminar se descuenta)."""
        try:
            self.cerebro.tarea_inicio("Resumen de tu grabación")
        except Exception as e:
            log.debug("Pin, trabajo en curso: %s", e)

    def _dibujar_ya(self):
        e = getattr(self, "_hay_que_dibujar", None)
        if e is not None:
            e.set()

    def _pregunta_nueva(self, pregunta):
        """Le preguntaste algo al Pin con tu voz: lo que conteste Ónix de aquí en adelante es la respuesta a ESTO (una
        sola entrada en «Lo último», por pregunta)."""
        with self._candado_resp:
            self._turno = {"t": time.time(), "pregunta": " ".join(str(pregunta or "").split()), "guardada": False}

    def _recordar_respuesta(self, texto):
        """Guarda lo que contestó Ónix a lo que le preguntaste en el Pin, para leerlo otra vez (carátula «Lo último»):
        su pantalla se quita sola a los 15 a 90 s. Una entrada por pregunta: lo que llega por varios caminos o por
        frases se junta en la de esa pregunta. Lo que Ónix dice sin que le preguntes (un aviso, un timer puesto con
        la perilla, que ya quedó una grabación) no se guarda."""
        try:
            import re as _re
            limpio = _re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", str(texto or ""))
            limpio = _re.sub(r"\s*Fuentes:.*$", "", limpio, flags=_re.S).strip()
            limpio = _re.sub(r"\[\[[a-z_]+:[^\]]*\]\]", "", limpio).strip()      # marcas internas de la app
            if not limpio:
                return
            junto = lambda x: " ".join(x.split()).lower()
            with self._candado_resp:
                turno = getattr(self, "_turno", None)
                if not turno or time.time() - turno["t"] > 180:      # nadie preguntó (o ya fue hace rato): no es respuesta
                    return
                if turno["guardada"] and self.respuestas:
                    t0, antes, preg = self.respuestas[-1]
                    a, n = junto(antes), junto(limpio)
                    if n in a:                               # ya la tengo (o es una frase de la misma)
                        return
                    # llegó completa después de sus pedazos, o es otra frase de la misma respuesta
                    self.respuestas[-1] = (t0, limpio if a in n else f"{antes} {limpio}", preg)
                else:
                    self.respuestas.append((time.time(), limpio, turno["pregunta"]))
                    turno["guardada"] = True
            self._forzar.add("ultimo")
            self._dibujar_ya()
        except Exception as e:
            log.debug("Pin, guardar la respuesta: %s", e)

    def _respuesta_en_pantalla(self, texto):
        """Lo que contestó Ónix, escrito en el Pin. Si ya puso su propia pantalla (lista, clima...), no la tapa."""
        try:
            import re as _re
            limpio = _re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", texto)            # links [sitio](url) -> sitio
            limpio = _re.sub(r"\s*Fuentes:.*$", "", limpio, flags=_re.S).strip()
            if not limpio:
                return
            clave = " ".join(limpio.split())[:80].lower()          # la misma respuesta por dos caminos: una vez
            with self._candado_resp:
                if clave == getattr(self, "_ultima_resp", ("", 0))[0] and time.time() - self._ultima_resp[1] < 30:
                    return
                self._ultima_resp = (clave, time.time())
            self._recordar_respuesta(limpio)
            p = self.estado.get("pantalla")
            if p and p.get("hasta", 0) > time.time() and time.time() - getattr(self, "_t_pantalla_propia", 0) < 20:
                return
            self._mostrando_respuesta = True
            try:
                self.mostrar("texto", titulo="", texto=limpio, segundos=max(15, min(90, len(limpio) // 10)))
            finally:
                self._mostrando_respuesta = False
        except Exception as e:
            log.debug("Pin, respuesta en pantalla: %s", e)

    def _ojos_al_terminar(self):
        """Con la voz en la PC: cuando la PC termina de hablar, el Pin regresa a sus ojos de siempre."""
        voz = self.cerebro.voz
        time.sleep(1.5)
        for _ in range(240):
            if not getattr(voz, "pendientes", 0):
                break
            time.sleep(0.5)
        if self.estado.get("ojos") == "hablando":
            self._poner(ojos="reposo")

    def _poner(self, **cambios):
        with self.cambio:
            if "ojos" in cambios and cambios["ojos"] != self.estado.get("ojos"):
                self._ojos_desde = time.time()
            self.estado.update(cambios)
            self.v += 1
            self.cambio.notify_all()

    # cuánto puede durar cada cara «ocupada» antes de que el Pin regrese solo a reposo. Si algo se traba a la mitad
    # (se fue la red, nadie contestó, escogiste a alguien en el Walkie y no hablaste), el Pin se quedaba con esos ojos
    # para siempre y con ellos no deja entrar a las carátulas ni al menú (ni reiniciándolo: la cara vive aquí)
    OJOS_TOPE = {"escuchando": 25, "pensando": 240, "hablando": 180}

    def _ojos_vencidos(self):
        o = self.estado.get("ojos")
        tope = self.OJOS_TOPE.get(o)
        if tope and time.time() - getattr(self, "_ojos_desde", 0) > tope:
            log.info("Pin: llevaba %s s con ojos de «%s», lo regreso a reposo", tope, o)
            self._walkie_para = None
            self._poner(ojos="reposo", audio=None if o != "hablando" else self.estado.get("audio"))

    def _hablar(self, texto):
        from nucleo.voz import _para_decir
        texto = _para_decir(texto)
        if not texto:
            return
        modo = self.contesta()
        if modo == "silencio" or self.es_noche():
            self._poner(ojos="feliz", texto=texto[:120])        # en silencio o de noche solo se lee en la pantalla
            return
        if modo == "poco":
            texto = _frase_corta(texto)
        ruta = self.carpeta / f"{uuid.uuid4().hex[:12]}.mp3"
        try:
            TTS.a_archivo(texto, ruta, self.voz, self.velocidad, self.cfg)
        except Exception as e:
            log.warning("Pin: no pude preparar la voz: %s", e)
            return
        aid = ruta.stem
        self.audios[aid] = ruta
        self._limpiar_viejos()
        self._poner(audio=f"/pin/audio/{aid}.mp3", ojos="hablando", texto=texto[:120])

    # ------------------------------------------------------------ Walkie (notas de voz Pin con Pin)
    def _nube_walkie(self):
        """(url, token) de la nube de Ónix: en la nube, ella misma (url_local); en la PC, la de config o vincular."""
        n = self.cfg.get("nube") or {}
        try:
            from . import rutas
            con = json.loads((rutas.DATOS / "nube_conexion.json").read_text(encoding="utf-8"))
        except Exception:
            con = {}
        if con.get("url_local"):                   # en la nube: el servidor de aquí mismo
            return con["url_local"].rstrip("/"), str(con.get("token") or "")
        if n.get("url"):
            return n["url"].rstrip("/"), str(n.get("token") or "")
        return str(con.get("url") or "").rstrip("/"), str(con.get("token") or "")

    def walkie(self, metodo, resto, datos=None, tipo="application/json", espera=30, crudo=False):
        """Le pasa al Walkie de la nube (servidor.py -> walkie_hub.py) lo que pide el Pin."""
        import urllib.error
        import urllib.request
        url, token = self._nube_walkie()
        if not url or not token:
            raise RuntimeError("Ónix no está conectado a la nube")
        req = urllib.request.Request(f"{url}/api/walkie/{resto}", data=datos, method=metodo,
                                     headers={"Authorization": f"Bearer {token}", "Content-Type": tipo})
        try:
            with NS.abrir(req, timeout=espera) as r:      # por http solo por Tailscale (revisado antes de mandar)
                cuerpo = r.read()
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read() or b"{}").get("error")
            except ValueError:
                msg = None
            err = RuntimeError(msg or f"El Walkie contestó {e.code}")
            err.codigo = e.code                           # 429 = las esperas de tu cuenta están ocupadas
            raise err
        return cuerpo if crudo else json.loads(cuerpo or b"{}")

    def _walkie_al_dia(self, amigos, mensajes):
        """Lo que el Pin enseña en su tarjeta Walkie: tus contactos y las notas que no has oído (la más vieja primero)."""
        ahora = time.time()
        lista = [{"id": a["id"], "nombre": a["nombre"], "color": a["color"], "pendientes": a.get("pendientes", 0),
                  "en_linea": bool(a.get("visto") and ahora - a["visto"] < 90)} for a in amigos]
        pend = [{"id": m["id"], "de": m["de"], "nombre": m["con"]["nombre"], "color": m["con"]["color"],
                 "dur": m["dur"], "url": f"/pin/walkie/audio/{m['id']}.mp3", "t": m.get("t"), "forma": m.get("forma") or None}
                for m in mensajes if not m["mio"] and not m["oido"] and m.get("hay_audio")]
        nuevo = {"amigos": lista, "pendientes": pend}
        w = getattr(self.cerebro, "walkie_pc", None)      # la isla de esta compu (la nube no tiene)
        if w:
            try:
                w.al_dia(pend)
            except Exception as e:
                log.info("Walkie en la isla: %s", e)
        if nuevo != self.estado.get("walkie"):
            self._poner(walkie=nuevo)
            self.refrescar("walkie")                   # que la carátula diga ya quién te mandó algo

    def _espera_walkie(self):
        """Cuántos segundos se queda esta compu esperando notas en la nube. Solo espera la que tiene al Pin cerca o la
        que atiende (su isla y el Pin se enteran al momento); una compu de relevo pregunta cada 30 s sin esperar. El
        Walkie da pocas esperas abiertas por cuenta y cada compu prendida tenía una ocupada todo el día: con la PC en
        la Expo, la Mac en casa y la app, al segundo dispositivo ya le tocaba «demasiadas esperas» (4 dic 2026)."""
        if self.cerca():
            return ESPERA_WALKIE
        try:
            from . import eventos as EV
            sub = EV._subidor
        except Exception:
            sub = None
        if sub is not None and sub.registro and sub.atiende is False:
            return 0
        return 0 if (sub is None or not sub.registro) and self.segunda else ESPERA_WALKIE

    def _bucle_walkie(self):
        """Espera notas de voz para ti (la nube contesta en cuanto llega una) y se las avisa al Pin en /pin/estado."""
        time.sleep(15)
        desde, avisado, sin_espera_hasta = 0.0, False, 0.0
        while True:
            try:
                if not self._nube_walkie()[0]:
                    time.sleep(60)
                    continue
                espera = 0 if time.time() < sin_espera_hasta else self._espera_walkie()
                b = self.walkie("GET", f"bandeja?desde={desde:.3f}&espera={espera}", espera=40)
                desde = float(b.get("ahora") or time.time())
                a = self.walkie("GET", "amigos")
                self._walkie_al_dia(a.get("amigos") or [], b.get("mensajes") or [])
                avisado = False
                if not espera:
                    time.sleep(PAUSA_WALKIE)               # sin espera no ocupa lugar: pregunta cada rato
            except Exception as e:
                if getattr(e, "codigo", None) == 429:      # las esperas de la cuenta están ocupadas: sin esperar
                    if time.time() >= sin_espera_hasta:
                        log.info("Walkie: las esperas de tu cuenta están ocupadas; pregunto cada %s s sin esperar",
                                 PAUSA_WALKIE)
                    sin_espera_hasta = time.time() + 300
                    time.sleep(1)
                    continue
                if not avisado:
                    log.info("Walkie: %s", e)
                    avisado = True
                time.sleep(30)

    def walkie_audio(self, mid):
        """El MP3 de una nota de voz (se guarda un rato aquí: el Pin lo puede pedir otra vez si se corta)."""
        if not re.fullmatch(r"[0-9a-f]{16}", mid or ""):
            return None
        ruta = self.carpeta / f"walkie_{mid}.mp3"
        if not ruta.exists():
            mp3 = self.walkie("GET", f"audio/{mid}.mp3", crudo=True)
            try:
                mp3 = _mp3_mas_fuerte(mp3)
            except Exception as e:                      # sin PyAV o un audio raro: tal cual
                log.info("Walkie, subir volumen: %s", e)
            ruta.write_bytes(mp3)
        for viejo in self.carpeta.glob("walkie_*.mp3"):            # lo de hace más de una hora ya no
            if time.time() - viejo.stat().st_mtime > 3600:
                viejo.unlink(missing_ok=True)
        return ruta.read_bytes()

    def walkie_mandar(self, para, pcm):
        """Lo que grabaste en el Pin (PCM 16 kHz mono) como WAV a la nube."""
        import io
        import wave
        if len(pcm) < 16000:                       # menos de medio segundo
            return {"ok": False, "error": "Fue muy cortito, mantén la corona mientras hablas"}
        try:                                       # el micro del Pin (y el de la compu) llega bajito: parejo y fuerte
            pcm = _subir_volumen(np.frombuffer(pcm[: len(pcm) // 2 * 2], dtype="<i2")).astype("<i2").tobytes()
        except Exception as e:
            log.debug("Walkie, volumen al mandar: %s", e)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(pcm[: 16000 * 2 * 65])  # tope: 65 s
        from urllib.parse import quote
        r = self.walkie("POST", f"mandar?para={quote(para)}", buf.getvalue(), "audio/wav", espera=60)
        log.info("Walkie: nota de voz de %.1f s enviada", r.get("dur") or 0)
        return {"ok": True, **r}

    def walkie_oido(self, mid):
        self.walkie("POST", "oido", json.dumps({"id": mid}).encode())
        w = dict(self.estado.get("walkie") or {})
        w["pendientes"] = [p for p in w.get("pendientes", []) if p["id"] != mid]
        self._poner(walkie=w)
        self.refrescar("walkie")
        return {"ok": True}

    # la carátula Walkie del Pin: clic, escoges a quién, y lo siguiente que le digas al Pin es para esa persona
    def _carátula_walkie(self):
        w = self.estado.get("walkie") or {}
        amigos, pend = w.get("amigos") or [], w.get("pendientes") or []
        if pend:
            items = [[p["nombre"], f"{max(1, round(p.get('dur') or 0))} s"] for p in pend[:3]]
            quien = ", ".join(dict.fromkeys(p["nombre"] for p in pend))
            return "lista", {"titulo": f"Walkie ({len(pend)})" if len(pend) > 1 else "Walkie", "items": items,
                             "icono": "micro"}, f"el Walkie: tienes {len(pend)} notas de voz sin oír de {quien}", None
        if amigos:
            items = [[a["nombre"], "en línea" if a.get("en_linea") else ""] for a in amigos[:3]]
            return "lista", {"titulo": "Walkie", "items": items, "icono": "micro"}, \
                "el Walkie, con " + ", ".join(a["nombre"] for a in amigos[:8]), None
        return "texto", {"titulo": "Walkie", "texto": "Agrega a tus amigos en la app: Inicio › Walkie", "icono": "micro"}, \
            "el Walkie, todavía sin amigos", None

    def _lista_walkie(self):
        """Adentro de la carátula: primero lo que no has oído (clic y suena), luego a quién le hablas."""
        w = self.estado.get("walkie") or {}
        salida = []
        for p in w.get("pendientes") or []:
            dur = max(1, round(p.get("dur") or 0))
            salida.append({"linea": f"Oír a {p['nombre']} ({dur} s)", "accion": (lambda p=p: self._walkie_oir(p)),
                           "mostrado": True})
        for a in w.get("amigos") or []:
            salida.append({"linea": f"Hablarle a {a['nombre']}" + (", en línea" if a.get("en_linea") else ""),
                           "accion": (lambda a=a: self._walkie_hablarle(a)), "mostrado": True})
        if not salida:
            salida.append({"linea": "Sin amigos todavía", "titulo": "Walkie",
                           "texto": "Agrega a tus amigos en la app del cel: Inicio › Walkie › Agregar. Luego aquí "
                                    "escoges a quién, mantienes la perilla un momento y le hablas.", "decir": ""})
        return salida

    def _walkie_oir(self, p):
        dur = max(1, round(p.get("dur") or 0))
        self.mostrar("texto", titulo=p["nombre"], texto=f"Nota de voz de {dur} s. Ahorita te la escribo aquí.",
                     segundos=dur + 20)
        self._walkie_oyendo = (p["url"], time.time() + dur + 4)     # mientras suena, la corona la corta
        self._poner(audio=p["url"], ojos="hablando")

        def despues():
            try:
                self.walkie_oido(p["id"])
            except Exception as e:
                log.info("Walkie, marcar oída: %s", e)
            time.sleep(dur + 3)
            if getattr(self, "_walkie_oyendo", None) and self._walkie_oyendo[0] == p["url"]:
                self._walkie_oyendo = None
            if self.estado.get("ojos") == "hablando":
                self._poner(ojos="reposo", audio=None)
        threading.Thread(target=despues, daemon=True).start()
        threading.Thread(target=self._walkie_escrita, args=(p,), daemon=True).start()
        log.info("Walkie: oyendo la nota de %s en el Pin", p["nombre"])

    def _walkie_escrita(self, p):
        """La nota de voz, escrita en la pantalla del Pin. El Pin armado a mano no tiene bocina: antes «Oír» no sonaba
        nada, la nota quedaba como oída y se perdía. Con bocina sale además de sonar."""
        try:
            from nucleo.voz import decodificar_audio
            self.walkie_audio(p["id"])                       # la deja en self.carpeta (y la baja si hace falta)
            ruta = self.carpeta / f"walkie_{p['id']}.mp3"
            audio = (np.clip(decodificar_audio(ruta), -1.0, 1.0) * 32767).astype("<i2")
            oido = getattr(self.cerebro, "oido", None)
            if oido is not None:
                texto = oido.transcribir(audio)
            else:
                from nucleo.voz import transcribir_sin_oido
                texto = transcribir_sin_oido(audio, self.cerebro.cfg)
            texto = (texto or "").strip()
        except Exception as e:
            log.info("Walkie, escribir la nota: %s", e)
            texto = ""
        self.mostrar("texto", titulo=p["nombre"], texto=texto or "No se entendió la nota. Óyela en la app, en Walkie.",
                     segundos=max(20, min(90, len(texto) // 8)))

    def _walkie_hablarle(self, a):
        self._walkie_para = (a["id"], a["nombre"], time.time() + 60)
        self.mostrar("texto", titulo=f"Para {a['nombre']}",
                     texto="Mantén la perilla un momento y habla. Se manda cuando terminas de hablar.", segundos=60)
        self._poner(ojos="alerta")                      # (no «escuchando»: con esa cara el Pin no deja usar el menú)

        def vencer():
            time.sleep(61)
            wp = getattr(self, "_walkie_para", None)
            if wp and wp[0] == a["id"] and time.time() >= wp[2]:
                self._walkie_para = None
                if self.estado.get("ojos") == "alerta":
                    self._poner(ojos="reposo")
        threading.Thread(target=vencer, daemon=True).start()

    def _walkie_mandar_lo_dicho(self, crudo):
        """Lo que grabaste después de escoger a alguien en el Walkie: se le manda a esa persona, no a Ónix."""
        para, nombre, _ = self._walkie_para
        self._walkie_para = None
        try:
            r = self.walkie_mandar(para, crudo)
        except (RuntimeError, OSError, ValueError) as e:
            r = {"ok": False, "error": str(e)}
        if r.get("ok"):
            self.mostrar("texto", titulo="Walkie", texto=f"Se lo mandé a {nombre}", segundos=6)
            self._poner(ojos="feliz")
            return f"Se lo mandé a {nombre}"
        self.mostrar("texto", titulo="Walkie", texto=r.get("error") or "No pude mandarlo", segundos=10)
        self._poner(ojos="triste")
        return r.get("error") or "No pude mandarlo"

    VOCES_MUESTRA = ("es-MX-JorgeNeural", "es-MX-DaliaNeural", "es-ES-AlvaroNeural")

    def muestra_voz(self, voz):
        """Unos segundos de cómo suena una voz (para escogerla en la app). Se hace una vez y se guarda."""
        if voz not in self.VOCES_MUESTRA:
            return None
        self.carpeta.mkdir(parents=True, exist_ok=True)
        def guardada(fam):
            return self.carpeta / f"muestra_{voz}{'' if fam == 'ms' else '_' + TTS.ETIQUETA_PIPER}.mp3"
        ruta = guardada(TTS.familia(self.cfg))
        if not ruta.exists() or ruta.stat().st_size < 1000:
            nombre = (self.cfg.get("nombre") or "Ónix").strip() or "Ónix"
            texto = f"Hola, soy {nombre}. Así sueno cuando te contesto. ¿Qué hacemos hoy?"
            try:
                datos, motor = TTS.mp3(texto, voz, self.velocidad, self.cfg)
                ruta = guardada("piper" if motor == "piper" else "ms")       # con la voz que de veras salió
                ruta.write_bytes(datos)
            except Exception as e:
                ruta.unlink(missing_ok=True)
                datos = self._muestra_de_la_pc(voz)        # en la nube: si su edge-tts falla, que la haga tu PC
                if not datos:
                    log.warning("Muestra de voz %s: %s", voz, e)
                    return None
                ruta.write_bytes(datos)
        return ruta.read_bytes()

    def _muestra_de_la_pc(self, voz):
        """La muestra hecha en tu PC (solo en la nube y si la PC está prendida). None si no se pudo."""
        ip = self._pc_por_tailscale()
        if not ip:
            return None
        try:
            import urllib.request
            from urllib.parse import quote
            h = {"X-Onix-Token": self.token or ""}
            if self.token_app():
                h["Authorization"] = "Bearer " + self.token_app()
            req = urllib.request.Request(f"http://{ip}:{_TUN.puerto(ip, self.puerto)}/cel/voz_muestra?voz={quote(voz)}", headers=h)
            with NS.abrir(req, timeout=20) as r:
                datos = r.read()
            return datos if len(datos) > 1000 and r.headers.get("Content-Type", "").startswith("audio/") else None
        except Exception as e:
            log.info("Muestra de voz desde la PC: %s", e)
            return None

    def _limpiar_viejos(self):
        viejos = sorted((p for p in self.carpeta.glob("*.mp3") if not p.name.startswith("muestra_")),
                        key=lambda p: p.stat().st_mtime)[:-20]
        for p in viejos:
            self.audios.pop(p.stem, None)
            try:
                p.unlink()
            except OSError:
                pass

    # ------------------------------------------------------------ la pantalla del Pin
    def mostrar(self, tipo="texto", titulo="", texto="", items=None, valor="", etiqueta="", imagen=None, segundos=30,
                **extra):
        """Pone algo en la pantalla del Pin. tipo: texto | lista | dato | progreso | clima | hora | musica |
        notificacion | imagen. Ónix la dibuja aquí (JPEG por página) y el Pin la enseña. Regresa cuántas páginas."""
        tipo = {"numero": "dato", "número": "dato", "música": "musica", "notificación": "notificacion"}.get(tipo, tipo)
        if not getattr(self, "_mostrando_respuesta", False):
            self._t_pantalla_propia = time.time()        # una pantalla que Ónix puso a propósito: la respuesta no la tapa
        lim = [(x if isinstance(x, str) else [str(y)[:60] for y in x][:2]) for x in (items or [])][:24]
        datos = {"titulo": str(titulo)[:60], "texto": str(texto)[:900], "items": lim, "valor": valor,
                 "etiqueta": str(etiqueta)[:60], **extra}
        pantalla = {"id": uuid.uuid4().hex[:8], "tipo": tipo, "titulo": datos["titulo"][:40], "texto": datos["texto"][:280],
                    "items": [x if isinstance(x, str) else " · ".join(x) for x in lim], "valor": str(valor)[:16],
                    "etiqueta": datos["etiqueta"][:40], "paginas": [],
                    "hasta": time.time() + max(5, min(int(segundos or 30), 3600))}
        if imagen is not None:
            pantalla["imagen"] = self._guardar_imagen(imagen, pantalla["id"])
            pantalla["tipo"] = "imagen"
        else:
            self._dibujar(pantalla, tipo, datos)
        self.fuente_pantalla = (tipo, datos) if imagen is None else None
        self._poner(pantalla=pantalla)
        return max(1, len(pantalla["paginas"]))

    def _pintar(self, tipo, datos):
        """Las páginas de una pantalla: en el prototipo con OLED, letras parejas y nítidas para 128x64."""
        if self.oled:
            try:
                from . import pin_oled as PO
                r = PO.pintar(tipo, datos, self.lado)
                if r:
                    return r
            except Exception as e:
                log.warning("Pin: no pude dibujar para la OLED (%s): %s", tipo, e)
        return PP.pintar(tipo, datos, self.lado)

    def _dibujar(self, pantalla, tipo, datos):
        """Las páginas de la pantalla, dibujadas aquí al tamaño del Pin."""
        try:
            paginas = self._pintar(tipo, datos)[:8]
        except Exception as e:
            log.warning("Pin: no pude dibujar la pantalla (%s): %s", tipo, e)
            return
        pantalla["paginas"] = [self._guardar_imagen(im, f"{pantalla['id']}-{i}") for i, im in enumerate(paginas)]
        pantalla["lado"] = self.lado

    def cuenta(self, titulo, abajo, total, fin):
        """Un timer o el modo enfoque: el Pin enseña cuánto falta (anillo y números) hasta "fin" (epoch)."""
        pantalla = {"id": uuid.uuid4().hex[:8], "tipo": "cuenta", "titulo": titulo, "texto": abajo, "items": [],
                    "valor": "", "etiqueta": "", "paginas": [], "total": int(total), "fin": float(fin),
                    "hasta": float(fin) + 6}
        datos = {"titulo": titulo, "texto": abajo}
        self._dibujar(pantalla, "cuenta", datos)
        self.fuente_pantalla = ("cuenta", datos)
        self.base, self.fuente_base = pantalla, ("cuenta", datos)
        self._poner(pantalla=pantalla)

    def quitar(self, tipo=None):
        """Quita lo que hay en la pantalla (o solo si es de ese tipo)."""
        if tipo in (None, "cuenta"):
            self.base = self.fuente_base = None
        p = self.estado.get("pantalla")
        if p and (tipo is None or p.get("tipo") == tipo):
            self._poner(pantalla=None)

    def grabando(self, inicio):
        """Ónix empezó (epoch) o terminó (None) de grabar una clase: el Pin lo enseña arriba de los ojos."""
        self._poner(grabando=inicio)
        self.refrescar("grabacion")

    def callar(self, rid):
        """Ya apagaste esa alarma en otro lado: que el Pin deje de sonar."""
        self._callar = (str(rid), time.time())
        ps, self.pantalla_sonando = self.pantalla_sonando, None
        p = self.estado.get("pantalla")
        if ps and str(ps[1]) == str(rid) and p and p.get("id") == ps[0]:
            self._poner(pantalla=None)                  # la apagaste en la PC o el celular: quita el aviso del Pin
            return
        self._poner()

    def agenda_cambio(self):
        """Cambiaron tus alarmas: que el Pin pida la lista nueva."""
        self._poner()

    def _alarmas(self):
        if not self.alarmas_de:
            return []
        salida = []
        try:
            for a in self.alarmas_de()[:8]:
                rid = str(a["id"])
                texto = a.get("texto") or "Alarma"
                if texto.startswith("Alarma de las") or texto == "Alarma":
                    texto = "Despertador"                          # la hora ya sale grande
                a = dict(a, texto=texto)
                clave = (rid, texto, self.lado)
                if clave not in self._fondos:
                    im = PP.despertador_fondo(self.lado, a.get("texto") or "Alarma")[0]
                    self._fondos[clave] = self._guardar_imagen(im, f"al-{rid[:24]}", conservar=True)
                salida.append({"id": rid, "t": int(a["cuando"]), "texto": (a.get("texto") or "Alarma")[:40],
                               "fondo": self._fondos[clave]})
        except Exception as e:
            log.debug("Pin, alarmas: %s", e)
        return salida

    def pedir_grabacion(self, accion="empezar", nombre=""):
        """«Graba la clase» dicho desde el Pin: el Pin graba en su memoria (aunque se vaya el Wi-Fi) y la va subiendo."""
        if accion == "parar":
            if not self.grabando_pin:
                return None
            self.grabando_pin = None
        else:
            if self.grabando_pin:
                return f"Ya estoy grabando en el Pin desde hace {int((time.time() - self.grabando_pin[1]) // 60)} min"
            self.grabando_pin = (uuid.uuid4().hex[:8], time.time())
            self.marcas_pin = {"desde": time.time(), "marcas": []}
        self.orden_grab = {"id": uuid.uuid4().hex[:8], "accion": accion, "nombre": (nombre or "")[:60], "t": time.time()}
        self.refrescar("grabacion")
        self._poner()
        if accion == "parar":
            return "Listo, paré la grabación del Pin; en cuanto termine de subir te aviso en la app"
        return "Grabando en el Pin. Cuando acabe dime «ya» o «para la grabación»"

    def en_la_pc(self, metodo, ruta, datos=None, espera=12):
        """Para lo que vive solo en tu PC (ajustes, firma): en la PC regresa None y se atiende aquí; en la nube se
        lo pasa a tu PC por Tailscale y regresa su respuesta, o {"pc": False} si está apagada o no contestó a tiempo."""
        import os
        if not os.environ.get("ONIX_NUBE"):
            return None
        ip = self._pc_por_tailscale()
        if not ip:
            return {"pc": False, "error": "No le llego a tu compu. Revisa que esté prendida y con Tailscale."}
        try:
            return self._a_la_pc(ip, metodo, ruta, datos, espera)
        except Exception as e:
            return {"pc": False, "error": f"Tu PC no contestó ({e.__class__.__name__})"}

    def actualizar_pc(self, compu=""):
        """App › Ajustes › Tu PC › Actualizar. En la nube: se lo pasa a tu PC (directo si le llega; si no, en la cola que
        tu PC revisa cada 30 s). En la PC: baja la versión de tu nube y se instala sola. compu="segunda": tu otra compu."""
        import os
        if os.environ.get("ONIX_NUBE") and compu and compu != "pc":
            seg = self._compu_por_id(compu)
            if not seg:
                return {"ok": False, "error": "Tu otra compu está apagada"}
            try:
                return self._a_la_pc(seg["ip"], "POST", "/cel/actualizar_pc", {})
            except Exception as e:
                return {"ok": False, "error": f"Tu otra compu no contestó ({e.__class__.__name__})"}
        if os.environ.get("ONIX_NUBE"):
            lejos = self.en_la_pc("POST", "/cel/actualizar_pc", {})
            if lejos is not None and lejos.get("pc") is not False:
                return lejos
            from nucleo import claves_cel as CC
            CC.encolar("actualizar", {})
            return {"ok": True, "texto": "Listo: tu PC se actualiza sola en menos de un minuto (si está apagada, al prenderla)."}
        f = getattr(self.cerebro, "actualizar_desde_app", None)
        if not f:
            return {"ok": False, "texto": "Esta versión de Ónix no se puede actualizar desde la app"}
        threading.Thread(target=f, daemon=True).start()
        return {"ok": True, "texto": "Actualizando tu PC: Ónix se cierra y vuelve en uno o dos minutos."}

    def cambio_del_cel(self, ruta, datos):
        """Un cambio desde la app (ajustes, una clave, tu firma, reiniciar). En la PC se aplica aquí. En la nube se
        aplica también aquí (para que todo funcione sin tu PC) y se le pasa a tu PC; si está apagada, se queda en
        cola y la PC lo toma al prender. Regresa (respuesta, código HTTP)."""
        import os
        from nucleo import claves_cel as CC
        tipo = {"/cel/ajustes": "ajustes", "/cel/clave": "clave", "/cel/firma": "firma"}.get(ruta)
        if ruta == "/cel/reiniciar":
            lejos = self.en_la_pc("POST", ruta, {})
            if lejos is not None and lejos.get("pc") is not False:
                return ({"texto": lejos.get("texto") or lejos.get("error")}, 200)
            if lejos is not None:                       # en la nube con tu PC apagada: se reinicia la Ónix de la nube
                import subprocess
                try:
                    subprocess.Popen(["sudo", "-n", "/usr/local/sbin/onix-admin", "reiniciar-luego"],   # lo único que puede
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except OSError as e:
                    return ({"texto": f"No pude reiniciar a Ónix en tu nube ({e.__class__.__name__})"}, 200)
                return ({"texto": "Tu PC está apagada: reinicié a Ónix en tu nube. Tarda unos 20 segundos."}, 200)
            r = getattr(self.cerebro, "reiniciar_desde_cel", None)
            if not r:
                return ({"texto": "Esta versión de Ónix no se puede reiniciar desde el cel"}, 200)
            threading.Thread(target=r, daemon=True).start()
            return ({"texto": "Listo, Ónix se está reiniciando en tu PC."}, 200)
        if not tipo:
            return ({"ok": False, "error": "No existe"}, 404)
        if not isinstance(datos, dict):
            return ({"ok": False, "error": "Datos raros"}, 400)
        if datos.pop("_de_compu", None):
            # una compu (tu Mac) cambió un ajuste en su ventana o por voz: la nube lo toma si es más nuevo que lo suyo,
            # para que la siguiente vuelta no se lo regrese al valor viejo. Solo ajustes de la lista, nunca claves.
            from nucleo import ajustes_cel as AC
            if tipo != "ajustes" or not os.environ.get("ONIX_NUBE"):
                return ({"ok": False, "error": "No"}, 403)
            mios, aplicados = AC.tiempos(), []
            for k, v in (datos.get("ajustes") or {}).items():
                try:
                    tk = float((datos.get("tiempos") or {}).get(k) or 0)
                except (TypeError, ValueError):
                    continue
                if k in AC.CLAVES and k not in CC.MAC_NO_TRAE and tk > mios.get(k, 0):
                    r = AC.guardar(self.cerebro, {k: v, "_t": tk})
                    if r.get("ok") is not False:
                        aplicados.append(k)
                        CC.encolar("ajustes", {k: v})     # y a tu PC cuando prenda
            return ({"ok": True, "aplicados": aplicados}, 200)
        if datos.pop("_de_la_pc", None):
            # tu compu le pasa a tu nube las llaves de Pushover que pegaste en su ventana de Ajustes (/api/clave_pc):
            # se ponen solo aquí (no se le regresan a la PC) y solo esas
            if tipo != "clave" or not os.environ.get("ONIX_NUBE") or datos.get("clave") not in CC.PUSHOVER:
                return ({"ok": False, "error": "No"}, 403)
            return (CC.poner(self.cerebro, datos.get("clave", ""), datos.get("valor", "")), 200)
        try:
            local = self._aplicar_cambio(tipo, datos)
        except (ValueError, OSError, RuntimeError) as e:
            return ({"ok": False, "error": str(e)}, 400)
        if not os.environ.get("ONIX_NUBE"):
            return (local, 200)
        if local.get("ok") is False or local.get("error"):
            return (local, 400)
        from nucleo import ajustes_cel as AC
        if not AC.tiene_pc():                           # sin PC: la nube es tu Ónix, no hay a quién pasárselo
            return (local, 200)
        lejos = self.en_la_pc("POST", ruta, datos)
        if lejos is not None and lejos.get("pc") is not False:
            if self._contesta_relevo():                 # lo recibió tu Mac (tu PC apagada): que tu PC también lo tenga
                CC.encolar(tipo, datos)
            return (lejos, 200)
        CC.encolar(tipo, datos)
        if self._pc_en_linea():                         # PC de cliente: ella lo recoge sola en unos segundos
            return ({**local, "pc": True}, 200)
        aviso = "Tu PC está apagada: ya quedó en la nube y se pasa a tu PC cuando la prendas"
        return ({**local, "aviso": aviso, "pc": False}, 200)

    def sincro(self, datos):
        """App › Ajustes › Tu PC y tu nube. Lo atiende la nube (siempre prendida); a tu PC solo le pasa lo suyo."""
        import os
        from . import desde_nube as DN
        from . import sincro as SI
        accion = str(datos.get("accion") or "estado")
        if accion == "carpeta_local":                  # la nube le pide a esta compu prender o apagar una carpeta
            return SI.cambiar_carpeta(str(datos.get("id") or ""), bool(datos.get("on")))
        if accion == "estado":
            pc = True if not os.environ.get("ONIX_NUBE") else bool(self._pc_por_tailscale())
            return {"sincro": SI.estado(), "pc": pc, "repos": DN.todos_los_repos(bool(datos.get("traer"))) if datos.get("repos", True) else None,
                    "github": DN.hay_token(), "encargos": len(SI.encargos()), "nube": bool(os.environ.get("ONIX_NUBE"))}
        if accion == "carpeta":
            cid, on = str(datos.get("id") or ""), bool(datos.get("on"))
            if SI.carpeta(cid) is None:
                return {"ok": False, "texto": "Esa carpeta no existe"}
            if os.environ.get("ONIX_NUBE"):
                lejos = self.en_la_pc("POST", "/cel/sincro", {"accion": "carpeta_local", "id": cid, "on": on})
                if not lejos or lejos.get("pc") is False:
                    return {"ok": False, "texto": "Prende tu PC para cambiar qué carpetas se copian."}
                if not lejos.get("ok"):
                    return {"ok": False, "texto": lejos.get("error") or "Tu PC no pudo cambiarla."}
            r = SI.cambiar_carpeta(cid, on)
            return {"ok": bool(r.get("ok")), "texto": ("Listo, " + ("ya se copia." if on else "ya no se copia; tus "
                                                                     "archivos se quedan en los dos lados."))
                    if r.get("ok") else r.get("error")}
        if accion == "github":
            r = DN.poner_token(datos.get("token"))
            listo = "Listo, ya puedo subir a GitHub desde la nube." if datos.get("token") else "Listo, lo quité."
            return {"ok": r["ok"], "texto": listo if r["ok"] else r["error"]}
        if accion in ("subir", "bajar", "actualizar_nube", "actualizar_pc", "actualizar_las_dos"):
            return DN.hacer(accion, datos, self.cerebro)
        return {"ok": False, "texto": "No conozco esa acción"}

    def vida(self, datos):
        """App › Tu vida: lo que Ónix sabe de ti (perfil, fechas, proyectos, planes, gym, comida y dinero) y lo que
        cambias ahí. En la nube, con tu PC prendida, lo atiende tu PC (ahí está tu Excel de gastos); si está apagada,
        la nube (lo demás se junta entre las dos solo)."""
        lejos = self.en_la_pc("POST", "/cel/vida", datos)
        if lejos is not None and lejos.get("pc") is not False and not lejos.get("error"):
            return lejos
        from . import vida as V
        return V.accion_app(datos)

    def pulso(self, datos):
        """App › Inicio › Tu Pulso. En la nube, con tu compu prendida, lo arma ella (ahí están tu agenda, tus gastos y
        tus grabaciones); si está apagada, la nube."""
        lejos = self.en_la_pc("POST", "/cel/pulso", datos)
        if lejos is not None and lejos.get("pc") is not False and not lejos.get("error"):
            return lejos
        from . import pulso as PU
        return PU.accion_app(datos, self.cerebro, self.cfg)

    def tareas(self, datos):
        """App › Tareas automáticas. Se guardan juntas con tu nube; «Probar ahora» la corre quien atiende."""
        lejos = self.en_la_pc("POST", "/cel/tareas", datos)
        if lejos is not None and lejos.get("pc") is not False and not lejos.get("error"):
            return lejos
        from . import tareas_prog as TP
        return TP.accion_app(datos, self.cfg.get("modelo", "haiku"))

    def reflejo(self, datos):
        """App › Actividad y uso › Tu reflejo: escribe las observaciones con lo que ya filtró la nube (números y
        recortes). Piensa quien atiende aquí; si esta Ónix no tiene cerebro, se le pide a tu compu."""
        from . import reflejo as RF
        j = getattr(self.cerebro, "jarvis", None)
        if j is None:
            lejos = self.en_la_pc("POST", "/cel/reflejo", datos)
            if lejos is not None and lejos.get("ok"):
                return lejos
        return RF.observar(j, self.cfg, datos)

    def _compus_de_trabajo(self):
        """En la nube: dónde se bajan y editan los proyectos de archivos: tu PC y, si no, tu Mac. [(id, nombre, ip)]."""
        # Solo cuenta como «tu PC» si la nube la ve prendida: con la PC apagada, _pc_por_tailscale regresa el túnel,
        # que puede llevar a la Mac, y la tarjeta decía «en tu PC» aunque trabajara la Mac
        salida = []
        info = self._info_compus()
        if isinstance(info.get("compus"), list) and info["compus"]:
            compus = self._compus()
            quiere = str(info.get("proyectos") or "auto")
            primero = self._compu_por_id(quiere, compus) if quiere != "auto" else None
            for c in ([primero] if primero else []) + compus:
                if c and c.get("ip") and c["ip"] not in [x[2] for x in salida]:
                    salida.append((c.get("compu_id") or c["id"], c.get("nombre") or "tu compu", c["ip"]))
            return salida
        compus = self._compus()
        if any(c["id"] == "pc" for c in compus):
            ip = self._pc_por_tailscale()
            if ip:
                salida.append(("pc", "tu PC", ip))
        for c in compus:
            if c.get("ip") and c["ip"] not in [x[2] for x in salida] and c["id"] != "pc":
                salida.append((c["id"], "tu Mac" if c["id"] == "segunda" else (c.get("nombre") or "tu compu"), c["ip"]))
        return salida

    def proyectos(self, datos, crudo=None):
        """App › Proyectos (nucleo/proyectos.py). En tu PC o tu Mac se atiende aquí. En la nube se pasa a la compu que
        trabaja: la que ya tiene ese proyecto («compu»), o para uno nuevo tu PC y, si está apagada, tu Mac. Los videos
        nunca se quedan en la nube. crudo: los bytes de un pedazo que subió la app."""
        import base64
        import os
        from nucleo import proyectos as PR
        accion = datos.get("accion") or "lista"
        if not os.environ.get("ONIX_NUBE"):
            if accion == "pedazo":
                bruto = crudo if crudo is not None else base64.b64decode(str(datos.get("datos") or ""))
                try:
                    i = int(datos.get("i"))
                except (TypeError, ValueError):
                    return {"ok": False, "error": "Pedazo raro"}
                return PR.pedazo(str(datos.get("id") or ""), str(datos.get("nombre") or ""), i, bruto)
            return PR.atender(datos, self.cerebro)
        compus = self._compus_de_trabajo()
        if accion == "lista":
            todos, herr, sin, opciones = [], None, [], []
            # a todas a la vez y con tope: la que no contesta (dormida) sale en «sin» y no detiene a las demás
            respuestas = self._a_varias([(cid, ip) for cid, _, ip in compus], "/cel/proyectos", {"accion": "lista"})
            for cid, nombre, ip in compus:
                r = respuestas.get(cid)
                if not isinstance(r, dict):
                    log.info("Proyectos en %s: %s", nombre, r.__class__.__name__)
                    sin.append(nombre)
                    continue
                for p in r.get("proyectos") or []:
                    todos.append({**p, "compu": cid, "compu_nombre": nombre})
                if not herr and r.get("herramientas"):
                    herr = {**r["herramientas"], "compu": cid}
                opciones = opciones or r.get("opciones_video") or []
            todos.sort(key=lambda p: -(p.get("t") or 0))
            return {"ok": True, "proyectos": todos, "herramientas": herr or {}, "opciones_video": opciones,
                    "compus": [c[1] for c in compus], "sin": sin, "sin_compu": not compus}
        if not compus:
            return {"ok": False, "error": "Prende tu PC o tu Mac: ahí se bajan y se editan los archivos (la nube es chica "
                                          "para videos)."}
        quiere = str(datos.get("compu") or "")
        destino = next((c for c in compus if c[0] == quiere), None) if quiere else compus[0]
        if not destino:
            return {"ok": False, "error": "La compu que tiene ese proyecto está apagada. Préndela y sigue donde se quedó."}
        pasar = {k: v for k, v in datos.items() if k != "compu"}
        if accion == "pedazo":
            pasar["datos"] = base64.b64encode(crudo or b"").decode("ascii")
        try:
            r = self._a_la_pc(destino[2], "POST", "/cel/proyectos", pasar, espera=120 if accion == "pedazo" else 45)
        except Exception as e:
            return {"ok": False, "error": f"{destino[1].capitalize()} no contestó ({e.__class__.__name__}), intenta otra vez"}
        if isinstance(r.get("proyecto"), dict):
            r["proyecto"].update(compu=destino[0], compu_nombre=destino[1])
        return r

    # avisos, permisos y alarmas sonando de las OTRAS compus (y de la nube): su id va con «<compu>~» para que el toque
    # de un botón le llegue a la compu que lo creó
    _SEP = "~"
    _CAMPO_ID = {"permiso": "id", "ya": "id", "posponer": "id", "boton": "aviso", "quitar_aviso": "aviso"}

    def _de_otra_compu(self, datos):
        """Un toque de la app sobre algo de otra compu: (compu o «nube», datos con el id sin prefijo) o None."""
        campo = self._CAMPO_ID.get(str(datos.get("accion") or ""))
        valor = str(datos.get(campo) or "") if campo else ""
        if self._SEP not in valor:
            return None
        quien, _, propio = valor.partition(self._SEP)
        return quien, {**datos, campo: int(propio) if datos.get("accion") == "permiso" and propio.isdigit() else propio}

    def _a_varias(self, compus, ruta, datos, espera=None):
        """En la nube: lo mismo a varias compus a la vez, con tope corto. compus: [(clave, ip)]. Regresa {clave:
        respuesta o la excepción}; la que no contestó a tiempo sale con TimeoutError y no se le espera (su hilo acaba
        solo con su propio tiempo límite)."""
        import concurrent.futures as CF
        espera = ESPERA_COMPUS_S if espera is None else espera
        if not compus:
            return {}
        ex = CF.ThreadPoolExecutor(max_workers=min(6, len(compus)), thread_name_prefix="a-compus")
        futuros = {ex.submit(self._a_la_pc, ip, "POST", ruta, datos, espera): clave for clave, ip in compus}
        CF.wait(futuros, timeout=espera + 0.5)
        ex.shutdown(wait=False)
        salida = {}
        for f, clave in futuros.items():
            if not f.done():
                salida[clave] = TimeoutError(f"no contestó en {espera} s")
                continue
            try:
                salida[clave] = f.result()
            except Exception as e:
                salida[clave] = e
        return salida

    def _de_las_otras(self):
        """En la nube: lo de Inicio de las compus prendidas que no atienden (avisos, permisos, alarmas sonando), a la
        vez y con poco tiempo. [(compu, respuesta o None)]."""
        otras = [c for c in self._compus() if c.get("id") != "pc" and c.get("ip")]
        r = self._a_varias([(n, c["ip"]) for n, c in enumerate(otras)], "/cel/inicio", {}, espera=ESPERA_OTRAS_S)
        return [(c, r.get(n) if isinstance(r.get(n), dict) else None) for n, c in enumerate(otras)]

    def _juntar_otras(self, base, otras=None):
        """En la nube: suma a lo que contestó la compu que atiende los avisos, permisos y alarmas de las demás compus
        prendidas y los de la nube misma (antes solo salían los de tu PC). En paralelo y con poco tiempo. otras: lo
        que ya trajo _de_las_otras (si no, se les pregunta aquí)."""
        resultados = list(self._de_las_otras() if otras is None else otras)
        cel = getattr(self.cerebro, "cel", None)
        if cel is not None and base.get("pc") is True:          # lo de la nube (cuando contestó una compu, no ella)
            ahora = time.time()
            resultados.append(({"compu_id": "nube", "nombre": "tu nube"}, {
                **cel.estado(), "sonando": [v for v in (getattr(self.cerebro, "sonando_cel", {}) or {}).values()
                                           if ahora - v["t"] < 20 * 60]}))
        for c, r in resultados:
            if not isinstance(r, dict):
                continue
            quien = c.get("compu_id") or c.get("id")
            for clave in ("avisos", "permisos", "sonando"):
                for x in r.get(clave) or []:
                    if isinstance(x, dict) and x.get("id") is not None and self._SEP not in str(x["id"]):
                        base.setdefault(clave, []).append({**x, "id": f"{quien}{self._SEP}{x['id']}",
                                                           "compu": c.get("nombre")})
        if base.get("avisos"):
            base["avisos"].sort(key=lambda a: -(a.get("t") or 0))
        return base

    def inicio(self, datos):
        """App › Inicio: lo que viene (timers, recordatorios y alarmas de las próximas 36 h). Con accion: poner un
        timer o quitar uno. En la nube, con tu PC prendida, lo atiende tu PC (ahí viven); si está apagada, la nube.
        Los avisos, permisos y alarmas de tus otras compus también salen aquí (y sus botones les llegan a ellas)."""
        import os
        if os.environ.get("ONIX_NUBE"):
            otra = self._de_otra_compu(datos or {})
            if otra:
                quien, propio = otra
                if quien == "nube":                   # algo de la nube misma: lo hace aquí y regresa todo junto
                    texto = self._inicio(propio, local=True).get("texto")
                    r = self._inicio({})
                    r["texto"] = texto
                    return self._juntar_otras(r)
                c = next((x for x in self._compus() if quien in (x.get("compu_id"), x.get("id"))), None)
                texto = None
                if not c:
                    texto = "Esa compu ya no está prendida"
                else:
                    try:
                        texto = (self._a_la_pc(c["ip"], "POST", "/cel/inicio", propio, espera=10) or {}).get("texto")
                    except Exception as e:
                        texto = f"{c.get('nombre') or 'Esa compu'} no contestó ({e.__class__.__name__})"
                r = self._inicio({}, local=False)
                r["texto"] = texto
                return self._juntar_otras(r)
            # la que atiende y las demás a la vez, con tope corto si solo es ver (5.92: con una compu dormida Inicio
            # tardaba 18 s: 12 s a la que atiende y luego, en fila, las demás). Una acción conserva sus 12 s
            import concurrent.futures as CF
            ex = CF.ThreadPoolExecutor(max_workers=1, thread_name_prefix="inicio-otras")
            otras = ex.submit(self._de_las_otras)
            ex.shutdown(wait=False)
            base = self._inicio(datos, espera=12 if (datos or {}).get("accion") else ESPERA_COMPUS_S)
            try:
                return self._juntar_otras(base, otras.result())
            except Exception as e:
                log.info("Inicio: las otras compus (%s)", e.__class__.__name__)
                return self._juntar_otras(base, [])
        return self._inicio(datos)

    def _inicio(self, datos, local=False, espera=12):
        lejos = None if local else self.en_la_pc("POST", "/cel/inicio", datos, espera)
        if lejos is not None and lejos.get("pc") is not False and not lejos.get("error"):
            return lejos                                  # (lo que quitó tu PC le llega a la nube con la copia)
        from . import recordatorios as R
        c = self.cerebro
        ag = getattr(c, "agenda", None)
        accion, texto = datos.get("accion"), None
        if accion == "quitar" and ag is not None:
            rid = str(datos.get("id") or "")
            if rid and hasattr(c, "atender_aviso"):     # si está sonando (PC, cel, Pin), también se calla
                c.atender_aviso(rid)
            n = ag.cancelar(id_=rid)
            texto = "Listo, lo quité" if n else "Ya no estaba"
        elif accion == "ya" and hasattr(c, "atender_aviso"):    # «Ya» en la tarjeta de lo que está sonando
            c.atender_aviso(str(datos.get("id") or "") or None)
            texto = "Listo"
        elif accion == "permiso" and hasattr(c, "responder_permiso"):   # Permitir / Negar en la app
            try:
                pid = int(datos.get("id"))
            except (TypeError, ValueError):
                return {"ok": False, "error": "Ese permiso ya no está"}
            ok = bool(datos.get("ok"))
            vale = c.responder_permiso(pid, ok, canal="cel")
            if getattr(c, "cel", None):
                c.cel.cerrar_permiso(pid, ok)
            if vale is False:
                return {"ok": False, "error": "Ya no está esperando (ya lo contestaste o se acabó el tiempo)"}
            texto = "Permitido" if ok else "Negado"
        elif accion == "boton" and getattr(c, "cel", None):     # un botón de un aviso (Actualizar, Aprobar plan…)
            texto = c.cel.boton(str(datos.get("dato") or "")[:200], str(datos.get("aviso") or "")[:16] or None)
        elif accion == "quitar_aviso" and getattr(c, "cel", None):
            texto = c.cel.quitar_aviso(str(datos.get("aviso") or "")[:16])
        elif accion == "posponer" and hasattr(c, "posponer"):   # «10 min más» desde la notificación del cel
            try:
                minutos = max(1, min(180, int(datos.get("minutos") or 10)))
            except (TypeError, ValueError):
                minutos = 10
            texto = c.posponer(minutos, str(datos.get("id") or "") or None)
        elif accion == "timer":
            try:
                seg = int(round(float(datos.get("minutos") or 0) * 60))
            except (TypeError, ValueError):
                seg = 0
            if not 10 <= seg <= 24 * 3600:
                return {"ok": False, "error": "Ponle entre 1 minuto y 24 horas"}
            nombre = " ".join(str(datos.get("nombre") or "").split())[:60]
            texto = c._recordatorio({"accion": "crear", "clase": "timer", "cuando": time.time() + seg, "duracion": seg,
                                     "texto": nombre or f"Timer de {R.humano_duracion(seg)}"}, "app")
        ahora = time.time()
        # lo que ya pasó no sale (si esta Ónix no lo suena, p. ej. la nube con tu PC prendida, se quedaría ahí)
        lista = [r for r in (ag.pendientes() if ag is not None else []) if ahora - 5 < r["cuando"] < ahora + 36 * 3600]
        # los recordatorios van completos aunque falten semanas (Inicio › Notas los enseña con su fecha); «pendientes»
        # se queda en 36 h porque con esa lista el iPhone programa sus alarmas
        recs = [r for r in (ag.pendientes() if ag is not None else []) if r["tipo"] == "recordatorio" and r["cuando"] > ahora - 5]
        cel = getattr(c, "cel", None)
        extra = cel.estado() if cel else {"avisos": [], "permisos": []}
        sonando = [v for v in (getattr(c, "sonando_cel", {}) or {}).values() if ahora - v["t"] < 20 * 60]
        return {"ok": True, "texto": texto, "ahora": ahora, "pc": lejos is None and not local, "sonando": sonando, **extra,
                "pendientes": [{"id": r["id"], "tipo": r["tipo"], "texto": r.get("texto") or "", "cuando": r["cuando"],
                                "duracion": r.get("duracion"), "enfoque": bool(r.get("enfoque")),
                                "de_app": bool(r.get("cel_alarma"))} for r in lista[:10]],
                "recordatorios": [{"id": r["id"], "tipo": "recordatorio", "texto": r.get("texto") or "", "cuando": r["cuando"]}
                                  for r in sorted(recs, key=lambda r: r["cuando"])[:20]]}

    def pantalla(self, datos):
        """App › Tu PC: tu pantalla casi en vivo y el mouse y teclado. En la nube se le pasa a tu PC (por Tailscale);
        en tu PC se hace aquí, y en la isla se ve que la estás usando desde el cel."""
        import os
        if os.environ.get("ONIX_NUBE"):
            compus = self._compus()
            if (datos or {}).get("accion") == "compus":   # la app pregunta qué compus hay para escoger cuál ver
                return {"ok": True, "compus": compus}
            cual = str((datos or {}).get("compu") or "")
            if cual and cual != "pc":                  # otra de tus compus (la Mac, la MacBook): directo por Tailscale
                seg = self._compu_por_id(cual, compus)
                if not seg or not seg.get("ip"):
                    return {"pc": False, "error": "Tu otra compu está apagada"}
                try:
                    return self._a_la_pc(seg["ip"], "POST", "/cel/pantalla", datos)
                except Exception as e:
                    return {"pc": False, "error": f"Tu otra compu no contestó ({e.__class__.__name__})"}
            lejos = self.en_la_pc("POST", "/cel/pantalla", datos)
            return lejos if lejos is not None else {"pc": False, "error": "Tu PC está apagada"}
        from . import control_pc as CP

        def avisar(texto):
            p = getattr(self.cerebro, "puente", None)
            if p is not None:
                p.enviar(tipo="estado", valor="alerta", texto=texto)

        return CP.desde_app(datos, avisar)

    def _aplicar_cambio(self, tipo, datos):
        if not isinstance(datos, dict):                 # de la cola o de la nube: solo objetos
            return {"ok": False, "error": "Datos raros"}
        from nucleo import ajustes_cel as AC
        from nucleo import claves_cel as CC
        if tipo == "ajustes":
            return AC.guardar(self.cerebro, datos)
        if tipo == "clave":
            return CC.poner(self.cerebro, datos.get("clave", ""), datos.get("valor", ""),
                            reauth=datos.get("_reauth") is True)
        from nucleo import firmar as FI
        if datos.get("borrar"):
            FI.borrar_firma()
        else:
            import base64
            FI.guardar_firma(base64.b64decode(str(datos.get("png") or "").split(",", 1)[-1]))
        return self.firma()

    def firma(self):
        """Si ya hay firma guardada y cómo se ve (para la app)."""
        import base64
        from nucleo import firmar as FI
        png = FI.firma_png()
        return {"hay": bool(png), "png": ("data:image/png;base64," + base64.b64encode(png).decode()) if png else ""}

    def marcar_pin(self, nota="", origen="pin", t=None, seg=None):
        """Una marca mientras graba el Pin (con su botón, la corona o diciéndole «marca esto»). Se guarda la hora y
        al juntar la grabación se vuelve el segundo exacto. El botón manda la hora del Pin (t) o los segundos desde
        que empezó (seg): así la marca cae donde fue aunque el aviso llegue tarde (sin Wi-Fi se reintenta)."""
        if not self.grabando_pin:
            if origen != "boton":
                return None
            self.grabando_pin = ("pin", time.time() - float(seg or 0))   # el «empezar» no llegó: se arma aquí
        mp = getattr(self, "marcas_pin", None) or {"desde": self.grabando_pin[1], "marcas": []}
        try:
            t = float(t or 0)
        except (TypeError, ValueError):
            t = 0
        if not (1_600_000_000 < t < time.time() + 120):
            try:
                t = mp["desde"] + float(seg) if seg is not None else time.time() - 3
            except (TypeError, ValueError):
                t = time.time() - 3
        mp["marcas"].append({"t": t, "nota": (nota or "")[:200], "de": origen})
        self.marcas_pin = mp
        en = int(mp["marcas"][-1]["t"] - mp["desde"])
        return f"Marcado en el {en // 60:02d}:{en % 60:02d}" + (f": {nota}" if nota else "")

    def recibir_trozo(self, gid, n, crudo):
        import re
        if not re.fullmatch(r"[A-Za-z0-9]{1,24}", gid or ""):
            raise ValueError("id raro")
        d = self.carpeta / "grab" / gid
        nueva = not d.exists()
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{int(n):05d}.pcm").write_bytes(crudo)
        # su barra en Grabaciones de la app desde el primer pedazo: antes no salía nada hasta que terminaba de subir
        # y de transcribirse, y parecía que la grabación se había perdido
        try:
            from nucleo import trabajos_cel as TC
            tid = self._trabajo_de_grab(gid)
            if nueva:
                inicio = int(gid) if gid.isdigit() and int(gid) > 1_600_000_000 else time.time()
                TC.reportar(tid, "subiendo", 10, nombre="Grabación del Pin", creado=inicio, origen="pin")
            else:
                TC.sigo(tid, "subiendo", 10)
        except Exception as e:
            log.debug("Pin, avisar de la grabación: %s", e)

    @staticmethod
    def _trabajo_de_grab(gid):
        """El id del trabajo (la barra de la app) de una grabación del Pin: siempre el mismo para esa grabación."""
        import hashlib
        return hashlib.sha1(f"pin-{gid}".encode()).hexdigest()[:12]

    def terminar_grabacion(self, gid, total, nombre=""):
        """Junta los pedazos de una grabación del Pin y la manda a la grabadora de Ónix (Whisper + notas + Word)."""
        import re
        import shutil
        import wave
        if not re.fullmatch(r"[A-Za-z0-9]{1,24}", gid or ""):
            raise ValueError("id raro")
        from nucleo import trabajos_cel as TC
        tid = self._trabajo_de_grab(gid)
        d = self.carpeta / "grab" / gid
        trozos = sorted(d.glob("*.pcm")) if d.exists() else []
        if not trozos:
            return "No llegó nada de esa grabación"
        faltan = int(total or 0) - len(trozos)
        if faltan > 0:
            log.warning("Pin: a la grabación %s le faltan %d pedazos", gid, faltan)
        g = getattr(self.cerebro, "grabadora", None)
        if g is None:
            TC.reportar(tid, "error", 0, error="La grabadora de Ónix no estaba lista")
            return "La grabadora de Ónix no está lista"
        inicio = int(gid) if gid.isdigit() and int(gid) > 1_600_000_000 else time.time()
        carpeta = Path.home() / ".onix" / "grabando" / f"pin-{time.strftime('%Y%m%d-%H%M%S', time.localtime(inicio))}"
        carpeta.mkdir(parents=True, exist_ok=True)
        muestras = 0
        with wave.open(str(carpeta / "mic.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            for t in trozos:
                datos = t.read_bytes()
                muestras += len(datos) // 2
                w.writeframes(datos)
        shutil.rmtree(d, ignore_errors=True)
        if muestras < 16000 * 5:
            TC.reportar(tid, "error", 0, error="La grabación salió muy cortita (menos de 5 segundos)", reintentar=False)
            return "La grabación salió muy cortita"
        mp = getattr(self, "marcas_pin", None)
        if mp and mp.get("marcas"):
            from nucleo import grabadora as GR
            base = inicio if gid.isdigit() and int(gid) > 1_600_000_000 else mp["desde"]
            for m in mp["marcas"]:
                if m["t"] >= base:
                    GR.guardar_marca(carpeta, m["t"] - base, m["nota"], m["de"])
        self.marcas_pin = None
        a = {"carpeta": carpeta, "inicio": inicio, "nombre": nombre or "Grabación del Pin", "origen": "pin",
             "trabajo": tid}
        (carpeta / "trabajo.txt").write_text(tid, encoding="utf-8")     # sigue reportando aunque Ónix se reinicie
        TC.reportar(tid, "transcribiendo", 30)
        log.info("Pin: grabación %s de %.0f min, la mando a resumir", gid, muestras / 16000 / 60)
        self.grabando_pin = None
        self.mostrar("texto", titulo="Grabación", texto="Guardada. Te aviso cuando esté el resumen.", segundos=4)
        self._tarea_de_fondo()
        threading.Thread(target=g._procesar, args=(a, "cel"), daemon=True).start()
        return "Recibí tu grabación, el resumen te sale en Grabaciones de la app"

    def sonido_alarma(self):
        ruta = self.carpeta / "alarma.wav"
        if not ruta.exists():
            PP.sonido_despertador(ruta)
        return ruta

    def _guardar_imagen(self, imagen, iid, lado=None, conservar=False):
        """La imagen a JPEG cuadrado chiquito (lo que cabe en la pantalla redonda) y su URL para el Pin."""
        from PIL import Image, ImageOps
        im = Image.open(imagen) if not isinstance(imagen, Image.Image) else imagen
        im = ImageOps.exif_transpose(im).convert("RGB")
        lado = lado or self.lado
        im = ImageOps.fit(im, (lado, lado))
        ruta = self.carpeta / f"img-{iid}.jpg"
        # JPEG normal (el Pin no decodifica progresivo) y sin submuestrear el color: las letras quedan limpias
        im.save(ruta, "JPEG", quality=90, progressive=False, optimize=True, subsampling=0)
        self.imagenes[iid] = ruta
        if conservar:
            return f"/pin/imagen/{iid}.jpg"
        for viejo in [p for p in sorted(self.carpeta.glob("img-*.jpg"), key=lambda p: p.stat().st_mtime)
                      if not p.name.startswith(("img-al-", "img-t-"))][:-24]:
            self.imagenes.pop(viejo.stem[4:], None)
            try:
                viejo.unlink()
            except OSError:
                pass
        return f"/pin/imagen/{iid}.jpg"

    # ------------------------------------------------------------ tarjetas (la corona las pasa desde las caritas)
    def conf(self):
        return self.cfg.get("pin") or {}

    def es_noche(self, cuando=None):
        """Modo noche (por defecto de 23 a 7): caritas dormidas, brillo bajito y solo suenan las alarmas."""
        c = self.conf()
        if not c.get("noche_activa", True):
            return False
        desde, hasta = int(c.get("noche_desde", 23)), int(c.get("noche_hasta", 7))
        h = (cuando or time.localtime()).tm_hour
        if desde == hasta:                    # (igual que antes: de 23 a 23 no era noche a ninguna hora)
            return False
        from . import silencio as SI          # la misma cuenta que las Horas de silencio de los avisos
        return SI.en_horario(desde, hasta, h)

    def notif_llego(self, n):
        self.notifs.append((time.time(), n.get("app", ""), n.get("titulo", ""), n.get("texto", "")))
        self._forzar.add("notificaciones")
        self._dibujar_ya()

    def refrescar(self, *ids):
        """Algo cambió (agenda, música...): que esas tarjetas se vuelvan a armar ya."""
        self._forzar.update(ids or list(TARJETAS) + ["musica", "grabacion"])
        self._dibujar_ya()

    def _activas(self):
        """Los ids que tocan ahorita, en orden: primero las del momento y luego las que escogiste."""
        orden, elegidas = orden_y_elegidas(self.conf())
        salida = []
        for x in orden:
            if x not in elegidas:
                continue
            if x == "timer" and not self.base:
                continue
            if x == "grabacion" and not (self.estado.get("grabando") or self.grabando_pin):
                continue
            salida.append(x)                       # música: la quita _armar si no suena nada
        return salida

    def _armar(self, cual):
        """(tipo, datos, resumen, dig) de una tarjeta, o None si no aplica ahorita."""
        ahora = time.localtime()
        if cual == "hora":
            from .pin_pantallas import DIAS, MESES
            fecha = f"{DIAS[ahora.tm_wday].capitalize()} {ahora.tm_mday} de {MESES[ahora.tm_mon - 1]}"
            ampm = "am" if ahora.tm_hour < 12 else "pm"
            return "hora_fondo", {"fecha": fecha, "ampm": ampm}, f"la hora, {fecha}", "hora"
        if cual == "grabacion":
            if not (self.estado.get("grabando") or self.grabando_pin):
                return None
            nombre = "En el Pin" if self.grabando_pin else "En la PC"
            return "grabacion_fondo", {"nombre": nombre}, "la grabación que va corriendo", "grab"
        if cual == "notificaciones":
            recientes = [x for x in self.notifs if time.time() - x[0] < 6 * 3600][-3:][::-1]
            if not recientes:
                return None
            items = [[f"{a}: {t}" if t else a, x[:80]] for _, a, t, x in recientes]
            resumen = "; ".join(f"{a} {t}: {x}" for _, a, t, x in recientes)
            return "lista", {"titulo": "Notificaciones", "items": items, "icono": "campana"}, \
                f"tus últimas notificaciones ({resumen[:400]})", None
        if cual == "ultimo":
            # lo último que contestó Ónix en el Pin, completo: si no cabe en una pantalla son varias seguidas (la
            # perilla las pasa). Solo sale si ya te contestó algo desde que Ónix se abrió.
            if not self.respuestas:
                return None
            txt = self.respuestas[-1][1]
            return "texto", {"titulo": "Lo último", "texto": txt}, f"lo último que te contestó Ónix: {txt[:400]}", None
        if cual == "walkie":
            return self._carátula_walkie()
        if not self.fuente_tarjetas:
            return None
        r = self.fuente_tarjetas(cual)
        return (r[0], r[1], r[2], None) if r else None

    def _tarjetero(self):
        """Arma y redibuja las tarjetas mientras el Pin está cerca (cada una a su ritmo)."""
        while True:
            # cada 3 s, o luego luego si algo pidió redibujar (una respuesta nueva, una notificación): antes la
            # carátula «Lo último» podía tardar esos 3 s más lo que tardaran las demás
            self._hay_que_dibujar.wait(3)
            self._hay_que_dibujar.clear()
            if not self.cerca():
                continue
            cambio = False
            activas = self._activas()
            for cual in activas:
                if cual == "timer":
                    continue                       # su fondo ya lo dibujó cuenta()
                t = self.tarjetas.get(cual)
                forzar = cual in self._forzar
                self._forzar.discard(cual)
                if not forzar and time.time() - self._revisada.get(cual, 0) < CADA.get(cual, 300):
                    continue
                self._revisada[cual] = time.time()
                try:
                    r = self._armar(cual)
                except Exception as e:
                    log.debug("Pin, tarjeta %s: %s", cual, e)
                    r = None
                if r is None:
                    if cual in self.tarjetas:
                        self._soltar_tarjeta(cual)
                        cambio = True
                    continue
                tipo, datos, resumen, dig = r
                clave = json.dumps([tipo, datos, self.lado, self.oled], sort_keys=True, default=str, ensure_ascii=False)
                if t and t["clave"] == clave:
                    t["resumen"] = resumen
                    continue
                try:
                    # una carátula larga son varias seguidas; «Lo último» solo dos, para no darle tantas vueltas a la
                    # perilla (completa sale con un clic)
                    ims = self._pintar(tipo, datos)[:1 if self.oled else 2 if cual == "ultimo" else 4]
                    # (en la OLED solo la primera: las demás parecían la misma carátula repetida, y con un
                    # clic ya entras a la lista completa)
                except Exception as e:
                    log.warning("Pin: no pude dibujar la tarjeta %s: %s", cual, e)
                    continue
                import hashlib
                iid = f"t-{cual}-{hashlib.sha1(clave.encode()).hexdigest()[:8]}"
                urls = [self._guardar_imagen(im, f"{iid}-{i}", conservar=True) for i, im in enumerate(ims)]
                if t:
                    self._borrar_imagen(t["iid"], t["n"])
                self.tarjetas[cual] = {"urls": urls, "dig": dig, "clave": clave, "resumen": resumen, "iid": iid,
                                       "n": len(urls)}
                cambio = True
            for cual in [c for c in self.tarjetas if c not in activas]:   # las que quitaste en Ajustes
                self._soltar_tarjeta(cual)
                cambio = True
            if cambio:
                self._poner()

    def _soltar_tarjeta(self, cual):
        t = self.tarjetas.pop(cual, None)
        if t:
            self._borrar_imagen(t["iid"], t["n"])

    def _borrar_imagen(self, iid, n=1):
        for i in range(n):
            ruta = self.imagenes.pop(f"{iid}-{i}", None)
            if ruta:
                try:
                    ruta.unlink()
                except OSError:
                    pass

    def _tarjetas_para_pin(self):
        salida = []
        for cual in self._activas():
            if cual == "timer":
                b = self.base
                if b and b.get("paginas"):
                    salida.append({"id": "timer", "url": b["paginas"][0], "dig": "cuenta"})
                continue
            t = self.tarjetas.get(cual)
            if t:
                for i, url in enumerate(t["urls"]):
                    salida.append({"id": cual if i == 0 else f"{cual}#{i + 1}", "url": url, "dig": t["dig"] or ""})
        return salida[:16]

    def _clima_para_ojos(self):
        """La temperatura y el ícono para abajo de los ojos. Se pide en segundo plano cada 15 min (nunca frena al Pin)."""
        if not self.conf().get("esfera_clima", True) or not self.clima_ojos:
            return None
        ts, dato = self._clima_cache
        if time.time() - ts > 900 and not self._clima_pidiendo:
            self._clima_pidiendo = True

            def pedir():
                try:
                    self._clima_cache = (time.time(), self.clima_ojos())
                except Exception as e:
                    log.debug("Pin, clima de los ojos: %s", e)
                    self._clima_cache = (time.time() - 600, dato)    # reintenta en 5 min
                finally:
                    self._clima_pidiendo = False
            threading.Thread(target=pedir, daemon=True).start()
        return dato

    def _poner_acento(self, c=None):
        """El color de los ojos que escogiste en la app también es el acento de las carátulas que dibuja Ónix."""
        c = c if c is not None else self.conf()
        try:
            i = int(c.get("cara_color", 0) or 0)
            hexa = self.COLORES[max(0, min(len(self.COLORES) - 1, i))][1].lstrip("#")
            if PP.acento(tuple(int(hexa[k:k + 2], 16) for k in (0, 2, 4))):
                self.refrescar()                          # que se vuelvan a dibujar con el color nuevo
        except Exception as e:
            log.debug("acento: %s", e)

    def _esfera(self):
        c = self.conf()
        self._poner_acento(c)
        e = {"volver": max(15, int(c.get("volver", 20))),   # menos de 15 s regresaba a los ojos muy rápido
              "dormir": int(c.get("dormir", 60)),
             "hora": bool(c.get("esfera_hora", False)), "noche": self.es_noche(),
             "noche_desde": int(c.get("noche_desde", 23)), "noche_hasta": int(c.get("noche_hasta", 7)),
             "noche_activa": bool(c.get("noche_activa", True)), "clima": self._clima_para_ojos(),
             "contesta": self.contesta()}
        e.update(self._cara())
        return e

    # ---- tu carátula de los ojos: qué va arriba, qué va abajo, el aro de la orilla, la forma y el color de los ojos
    CARA_ARRIBA = {"hora": "La hora", "fecha": "La fecha", "siguiente": "Lo que sigue", "nada": "Nada"}
    CARA_ABAJO = {"clima": "El clima", "siguiente": "Lo que sigue", "fecha": "La fecha", "claude": "Uso de Claude",
                  "hora": "La hora", "nada": "Nada"}
    CARA_ARO = {"nada": "Sin aro", "claude": "Uso de Claude (sesión)", "dia": "Cuánto va del día"}
    OJOS = ["Clásicos", "Píldora", "Brillitos", "Robot", "Grandes"]
    COLORES = [["Lavanda", "#B8A1FF"], ["Menta", "#5EE6B0"], ["Ámbar", "#FFB447"], ["Cielo", "#62C2FF"],
               ["Rosa", "#FF8CC6"], ["Blanco", "#F2F0EA"]]

    def _cara(self):
        """Lo que el Pin pone alrededor de los ojos, ya escrito (el Pin no sabe de agenda ni de Claude). Sin nada
        escogido en la app no manda nada y el Pin hace lo de antes (la hora si la prendiste y el clima)."""
        c = self.conf()
        if not any(k in c for k in ("cara_arriba", "cara_abajo", "cara_aro", "cara_ojos", "cara_color")):
            return {}
        sal = {}
        for lugar in ("arriba", "abajo"):
            k = c.get(f"cara_{lugar}")
            if not k:
                continue
            if k in ("hora", "clima", "nada"):
                sal[lugar] = {"k": k}
            else:
                txt = self._texto_cara(k)
                sal[lugar] = {"k": "texto", "s": txt} if txt else {"k": "nada"}
        aro = c.get("cara_aro") or "nada"
        if aro == "claude":
            try:
                from . import uso as U
                d = U.leer_cache() or {}
                sal["aro"] = {"k": "claude", "f": round(min(1.0, (d.get("sesion") or {}).get("usado", 0) / 100), 3)}
            except Exception:
                sal["aro"] = {"k": "nada"}
        else:
            sal["aro"] = {"k": aro}
        if isinstance(c.get("cara_ojos"), int):
            sal["ojos"] = max(0, min(len(self.OJOS) - 1, c["cara_ojos"]))
        if isinstance(c.get("cara_color"), int):
            sal["color"] = max(0, min(len(self.COLORES) - 1, c["cara_color"]))
        return sal

    def _texto_cara(self, k):
        """El texto corto de un lugar de la carátula, guardado un minuto (el Pin pregunta seguido)."""
        cache = getattr(self, "_cara_cache", None)
        if cache is None:
            cache = self._cara_cache = {}
        t, v = cache.get(k, (0, None))
        if time.time() - t < 60:
            return v
        v = None
        try:
            if k == "fecha":
                import datetime
                hoy = datetime.datetime.now()
                v = f"{['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom'][hoy.weekday()]} {hoy.day}"
            elif k == "siguiente":
                ag = getattr(self.cerebro, "agenda", None)
                ls = [x for x in (ag.pendientes() if ag else []) if x.get("tipo") != "timer" and x.get("cuando", 0) > time.time()]
                if ls:
                    x = min(ls, key=lambda y: y["cuando"])
                    lt = time.localtime(x["cuando"])
                    h = time.strftime("%I:%M", lt).lstrip("0")
                    que = "Alarma" if x.get("tipo") == "alarma" else (x.get("texto") or "Recordatorio")
                    v = f"{h} {que}"[:22]
            elif k == "claude":
                from . import uso as U
                d = U.leer_cache() or {}
                if d.get("sesion"):
                    v = f"Claude {d['sesion']['usado']}%"
        except Exception as e:
            log.debug("Pin, carátula %s: %s", k, e)
        cache[k] = (time.time(), v)
        return v

    def contesta(self):
        """Cómo te contesta el Pin (App › Ajustes › Pin): «silencio» todo en pantalla y nada suena, «poco» una
        frase corta con voz y lo demás escrito, «habla» todo con voz. Las alarmas suenan en los tres."""
        v = self.conf().get("contesta")
        return v if v in ("silencio", "poco", "habla") else "poco"

    def app_de(self, cual):
        """Lo que hay dentro de una carátula, como lista de texto para recorrerla con la perilla."""
        titulo = {"avisos": "Timers y alarmas", "musica": "Música"}.get(cual) or TARJETAS.get(cual, (cual.capitalize(),))[0]
        items = []
        if cual == "walkie":
            lista = self._lista_walkie()[:20]
            self._listas[cual] = lista
            return {"titulo": "Walkie", "items": [(PP.limpio(str(x["linea"])) or "·")[:90] for x in lista]}
        if cual == "ultimo":                            # las últimas respuestas, la más nueva arriba; con clic, completa
            lista = []
            for t, txt, preg in reversed(self.respuestas):   # cada renglón es lo que preguntaste; con clic, su respuesta
                lt = time.localtime(t)
                hora = time.strftime("%I:%M", lt).lstrip("0") + (" am" if lt.tm_hour < 12 else " pm")
                lista.append({"linea": f"{hora}  {preg or ' '.join(txt.split())}", "titulo": "", "texto": txt, "decir": ""})
            self._listas[cual] = lista
            return {"titulo": "Lo último", "items": [(PP.limpio(str(x["linea"])) or "·")[:90] for x in lista]}
        if self.lista_app:                              # la lista completa, con lo que sale al elegir cada una
            try:
                lista = self.lista_app(cual)
            except Exception as e:
                log.debug("Pin, lista %s: %s", cual, e)
                lista = None
            if lista:
                lista = lista[:20]
                self._listas[cual] = lista
                return {"titulo": str(titulo)[:30], "items": [(PP.limpio(str(x["linea"])) or "·")[:90] for x in lista]}
        try:
            r = self._armar(cual)
        except Exception as e:
            log.debug("Pin, app %s: %s", cual, e)
            r = None
        if cual == "claude":                           # uso de Claude: los dos límites con cuándo se reinician
            try:
                from . import uso as U
                d = U.leer_cache() or {}

                def reinicio(b):
                    ts = (b or {}).get("reinicia")
                    if not ts:
                        return ""
                    lt = time.localtime(ts)
                    hora = time.strftime("%I:%M", lt).lstrip("0") + (" am" if lt.tm_hour < 12 else " pm")
                    if time.strftime("%Y%m%d", lt) == time.strftime("%Y%m%d"):
                        return f"vuelve a 0 a las {hora}"
                    dias = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
                    return f"vuelve a 0 el {dias[lt.tm_wday]} {hora}"
                items = []                             # un renglón por límite; el Pin enseña el 2.º renglón al elegirlo
                if d.get("sesion"):
                    items.append(f"Sesión: {d['sesion']['usado']}%\n{reinicio(d['sesion'])}".strip())
                if d.get("semana"):
                    items.append(f"Semana: {d['semana']['usado']}%\n{reinicio(d['semana'])}".strip())
                if items:
                    return {"titulo": "Uso de Claude", "items": items}
            except Exception as e:
                log.debug("Pin, app claude: %s", e)
        if r:
            tipo, datos, resumen, _ = r
            titulo = (datos or {}).get("titulo") or titulo
            if tipo in ("progreso", "dato") and (datos or {}).get("valor") not in (None, ""):
                v = datos["valor"]
                linea = f"{titulo}: {v}{'%' if tipo == 'progreso' else ''}"
                if datos.get("etiqueta"):
                    linea += "\n" + str(datos["etiqueta"])[:60]
                items.append(linea)
                return {"titulo": str(TARJETAS.get(cual, (titulo,))[0])[:30], "items": items}
            for it in (datos or {}).get("items") or []:
                if isinstance(it, (list, tuple)):
                    items.append(" - ".join(str(x) for x in it if x)[:90])
                else:
                    items.append(str(it)[:90])
            if not items:
                for k in ("texto", "valor", "etiqueta", "nombre", "cancion", "artista", "fecha"):
                    v = (datos or {}).get(k)
                    if v:
                        items.append(str(v)[:90])
            if not items and resumen:
                items.append(str(resumen)[:90])
        items = [PP.limpio(x) for x in items if PP.limpio(x)]
        if not items:
            items = ["No hay nada por ahora"]
        items = items[:20]
        self._listas[cual] = [{"linea": x, "titulo": str(titulo)[:30], "texto": x, "decir": ""} for x in items]
        return {"titulo": str(titulo)[:30], "items": items}

    def elegir(self, cual, i):
        """Diste clic en un renglón de una app del Pin: su detalle en la pantalla (y Ónix te lo dice)."""
        lista = self._listas.get(cual) or []
        if not 0 <= i < len(lista):
            return
        x = lista[i]
        self.ultimo_uso = time.time()
        if x.get("accion"):                             # ese renglón hace algo (cancelar un timer o una alarma)
            try:
                x["accion"]()
                log.info("Pin: %s", x.get("texto") or x.get("linea"))
            except Exception as e:
                log.warning("Pin, acción de %s: %s", cual, e)
                x = dict(x, titulo="No pude", texto="No pude hacerlo. Inténtalo otra vez o desde la app.")
            self._listas.pop(cual, None)
            if x.get("quedarse"):                       # música: no tapes la lista con una pantalla
                self._listas[cual] = lista
                return
            if x.get("mostrado"):                       # la acción ya puso su pantalla (Walkie)
                return
        self.mostrar("texto", titulo=x.get("titulo", ""), texto=x.get("texto") or x.get("linea", ""),
                     segundos=max(20, min(90, len(x.get("texto") or "") // 8)))
        if x.get("decir"):
            try:
                self.cerebro.decir(x["decir"], "voz", siempre=True)
            except Exception as e:
                log.debug("Pin, decir lo elegido: %s", e)

    def _anotar_lo_que_ve(self, viendo, que):
        """Deja en la plática lo que tenías en la pantalla del Pin al hablar. Si es una carátula con texto de otros,
        va marcado como de fuera y el cerebro queda avisado (lo que mande datos te pregunta primero)."""
        fuera = str(viendo or "").split("#")[0] in TARJETAS_DE_FUERA
        try:
            from nucleo import platica as PL
            PL.agregar("Ónix", f"(En la pantalla del Pin le estoy enseñando {que})", "pin", fuera=fuera)
        except Exception as e:
            log.debug("platica: %s", e)
        if fuera:
            marcar = getattr(self.cerebro, "_marcar_fuera", None)
            if callable(marcar):
                marcar()

    def _que_ve(self, viendo):
        """Lo que tenías en la pantalla del Pin al hablar, en palabras, para que Ónix entienda «¿y mañana?»."""
        if not viendo or viendo == "ojos":
            return ""
        if viendo == "timer" and self.base:
            quedan = max(0, int(self.base["fin"] - time.time()))
            return f"el timer, le quedan {quedan // 60} min {quedan % 60} s"
        if viendo.startswith("pantalla") and self.fuente_pantalla:
            tipo, datos = self.fuente_pantalla
            partes = [str(datos.get(k)) for k in ("titulo", "texto", "ciudad", "app", "valor", "etiqueta") if datos.get(k)]
            items = datos.get("items") or []
            partes += [x if isinstance(x, str) else " ".join(map(str, x)) for x in items[:8]]
            return f"una pantalla de {tipo}: " + "; ".join(partes)[:500]
        t = self.tarjetas.get(viendo.split("#")[0])
        return t["resumen"] if t else ""

    # ------------------------------------------------------------ grabar como Plaud
    def recibir_grabacion(self, crudo, nombre="", origen="pin", trabajo=""):
        """Una clase o junta grabada en el Pin: la procesa la misma grabadora de Ónix (Whisper + resumen + Word)."""
        import wave
        from nucleo import trabajos_cel as TC
        audio = np.frombuffer(crudo[: len(crudo) // 2 * 2], dtype="<i2")   # un byte suelto al final tumbaba todo
        if len(audio) < 16000 * 5:
            TC.reportar(trabajo, "error", 0, error="La grabación salió muy cortita (menos de 5 segundos)", reintentar=False)
            return "La grabación salió muy cortita"
        g = getattr(self.cerebro, "grabadora", None)
        if g is None:
            TC.reportar(trabajo, "error", 0, error="La grabadora de Ónix no estaba lista")
            return "La grabadora de Ónix no está lista"
        carpeta = Path.home() / ".onix" / "grabando" / f"{'cel' if origen == 'cel' else 'pin'}-{time.strftime('%Y%m%d-%H%M%S')}"
        carpeta.mkdir(parents=True, exist_ok=True)
        with wave.open(str(carpeta / "mic.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(audio.tobytes())
        a = {"carpeta": carpeta, "inicio": time.time() - len(audio) / 16000, "nombre": nombre or "Grabación del Pin"}
        if nombre:
            (carpeta / "nombre.txt").write_text(nombre, encoding="utf-8")
        if TC.valido(trabajo):                         # para seguir reportando aunque Ónix se reinicie a medias
            a["trabajo"] = trabajo
            (carpeta / "trabajo.txt").write_text(trabajo, encoding="utf-8")
            TC.reportar(trabajo, "transcribiendo", 30)
        log.info("Pin: grabación de %.0f min, la mando a resumir", len(audio) / 16000 / 60)
        if origen == "pin":                             # un aviso corto y de regreso a lo suyo: no se queda pensando
            a["origen"] = "pin"
            self.mostrar("texto", titulo="Grabación", texto="Guardada. Te aviso cuando esté el resumen.", segundos=4)
        self._tarea_de_fondo()
        threading.Thread(target=g._procesar, args=(a, "cel"), daemon=True).start()
        return "Recibí tu grabación, el resumen te sale en Grabaciones de la app"

    def _con_nombre(self, texto, estricto=False):
        """(dijo «Ónix», lo que dijo después del nombre). Usa el mismo oído de la PC si está. estricto: solo el
        nombre tal cual (lo que transcribió Whisper), no parecidos."""
        oido = self.cerebro.oido
        if oido is not None:
            try:
                return oido._es_nombre(texto, estricto=estricto), oido._despues_del_nombre(texto)
            except Exception:
                pass
        import re as _re, unicodedata as _u
        t = "".join(c for c in _u.normalize("NFD", texto.lower()) if _u.category(c) != "Mn")
        m = _re.search(r"\b(onix|onyx|onics|oniks)\b" if estricto else r"\b(onix|onyx|onics|oniks|unix)\b", t)
        if not m:
            return False, texto
        return True, t[m.end():].strip(" ,.!?¡¿")

    def recibir_voz(self, crudo, viendo="", despertar=False):
        audio = np.frombuffer(crudo[: len(crudo) // 2 * 2], dtype="<i2")
        if len(audio) < 16000 * 0.4:
            return ""
        try:                                           # las últimas 5 grabaciones, para revisar el micrófono
            import wave
            d = Path.home() / ".onix" / "audios_pin"; d.mkdir(parents=True, exist_ok=True)
            n = int(time.time())
            with wave.open(str(d / f"pin_{n}.wav"), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(audio.tobytes())
            for viejo in sorted(d.glob("pin_*.wav"))[:-5]:
                viejo.unlink()
        except Exception as e:
            log.debug("Pin, guardar audio: %s", e)
        try:                                           # para el dashboard: qué tan fuerte llegó tu voz (dBFS)
            pico = float(np.percentile(np.abs(audio.astype(np.float32)), 99)) or 1.0
            nivel = round(20 * np.log10(pico / 32768.0), 1)
        except Exception:
            nivel = None
        audio = _subir_volumen(audio)
        if despertar:                                  # manos libres: el Pin oyó voz; solo cuenta si dijiste «Ónix»
            self.ultimo_libre = time.time()
            return self._voz_libre(audio, viendo)
        wo = getattr(self, "_walkie_oyendo", None)
        if wo and time.time() < wo[1]:                 # estabas oyendo una nota del Walkie: la corona es «ya, salir»
            self._walkie_oyendo = None
            self._poner(audio=None, ojos="reposo", pantalla=None)
            log.info("Walkie: cortaste la nota en el Pin")
            return ""
        wp = getattr(self, "_walkie_para", None)
        if wp and time.time() < wp[2]:                 # escogiste a alguien en el Walkie: esto es para esa persona
            self.ultimo_uso = time.time()
            return self._walkie_mandar_lo_dicho(audio.astype("<i2").tobytes())
        self.ultimo_uso = time.time()
        self.cerebro._pin_t = time.time()          # le picaste al botón: no es ruido, no se filtra
        que = ""
        try:
            que = self._que_ve(viendo)
        except Exception as e:
            log.debug("Pin, qué ves: %s", e)
        self._poner(ojos="pensando", audio=None)
        oido = self.cerebro.oido
        t_wh = time.time()
        if oido is not None:
            texto = oido.transcribir(audio)
        else:
            from nucleo.voz import transcribir_sin_oido
            texto = transcribir_sin_oido(audio, self.cerebro.cfg)
        self.cerebro._pin_info = {"t": time.time(), "seg": round(len(audio) / 16000, 2), "nivel": nivel,
                                  "rssi": self.rssi, "ms_whisper": int((time.time() - t_wh) * 1000)}
        log.info("Pin oyó (%.1f s): %s", len(audio) / 16000, texto[:120])
        if texto and es_ruido(texto):                 # «y», «a»: ruido que Whisper inventa (un «sí» o «no» sí cuenta)
            texto = ""
        if texto:
            self._pregunta_nueva(texto)
            if que:
                self._anotar_lo_que_ve(viendo, que)
            self.cerebro.a_la_orden(texto, "voz")
        elif len(audio) < 16000 * 3:
            # menos de 3 s y nada de voz: fue un clic que se alargó tantito, no le estabas hablando. Sin cara triste.
            self._poner(ojos="reposo", texto="")
        else:
            self._poner(ojos="triste", texto="No te oí bien")
        return texto

    def token_app(self):
        """El token del servidor de la nube (nube_conexion.json): con él la app web también puede mandar órdenes."""
        if not hasattr(self, "_token_app"):
            try:
                from . import rutas
                self._token_app = json.loads((rutas.DATOS / "nube_conexion.json").read_text(encoding="utf-8")).get("token") or ""
            except Exception:
                self._token_app = ""
        return self._token_app

    # ------------------------------------------------------------ carátulas desde la app del cel
    def caratulas(self):
        """Las carátulas para la app: todas en su orden, cuáles están puestas y lo que se puede escoger dentro."""
        if os.environ.get("ONIX_NUBE"):                # en la nube: las de verdad son las de la compu que tiene al Pin
            for comp in self._compus_con_pin():
                try:
                    return self._a_la_pc(comp["ip"], "GET", "/cel/caratulas")
                except Exception as e:
                    log.warning("Carátulas: no pude leerlas de %s (%s)", comp["nombre"], e)
        c = self.conf()
        orden, elegidas = orden_y_elegidas(c)
        try:
            from . import dinero as D
            todas_m = [[k, v[0]] for k, v in D.MONEDAS.items()]
        except Exception:
            todas_m = []
        return {"tarjetas": [{"id": x, "nombre": TARJETAS[x][0], "desc": TARJETAS[x][1], "on": x in elegidas,
                              "momento": x in DEL_MOMENTO} for x in orden],
                "monedas": list(c.get("monedas") or ["USD", "EUR"]), "monedas_todas": todas_m,
                "acciones": str(c.get("acciones") or ""), "esfera_hora": bool(c.get("esfera_hora", False)),
                "esfera_clima": bool(c.get("esfera_clima", True)), "cerca": self.cerca(),
                "cara": {"arriba": c.get("cara_arriba") or ("hora" if c.get("esfera_hora") else "nada"),
                         "abajo": c.get("cara_abajo") or ("clima" if c.get("esfera_clima", True) else "nada"),
                         "aro": c.get("cara_aro") or "nada", "ojos": int(c.get("cara_ojos", 0) or 0),
                         "color": int(c.get("cara_color", 0) or 0)},
                "vista": self._vista_cara(),
                "cara_opciones": {"arriba": [[k, v] for k, v in self.CARA_ARRIBA.items()],
                                  "abajo": [[k, v] for k, v in self.CARA_ABAJO.items()],
                                  "aro": [[k, v] for k, v in self.CARA_ARO.items()],
                                  "ojos": self.OJOS, "colores": self.COLORES}}

    def _vista_cara(self):
        """Lo que tu Pin enseña ahorita alrededor de los ojos (los textos de verdad, el clima, el uso de Claude), para
        que la vista previa de la app sea igual al Pin."""
        v = {"textos": {}, "clima": None, "claude": None}
        for k in ("fecha", "siguiente", "claude"):
            try:
                v["textos"][k] = self._texto_cara(k) or ""
            except Exception:
                v["textos"][k] = ""
        try:
            v["clima"] = self._clima_para_ojos()
        except Exception:
            pass
        try:
            from . import uso as U
            d = U.leer_cache() or {}
            v["claude"] = round(min(1.0, (d.get("sesion") or {}).get("usado", 0) / 100), 3)
        except Exception:
            pass
        return v

    def guardar_caratulas(self, d):
        """Lo que cambiaste en la app: se guarda en tu PC (y en la nube, para cuando el Pin le hable a ella)."""
        if not isinstance(d, dict):
            raise ValueError("datos raros")
        c = dict(self.conf())
        if isinstance(d.get("orden"), list):
            orden = [x for x in d["orden"] if x in TARJETAS]
            c["orden"] = orden + [x for x in TARJETAS if x not in orden]
        if isinstance(d.get("on"), list):
            on = set(x for x in d["on"] if x in TARJETAS)
            c["tarjetas"] = [x for x in (c.get("orden") or list(TARJETAS)) if x in on]
            c["conocidas"] = list(TARJETAS)            # ya las viste todas: lo que apagaste se queda apagado
        if isinstance(d.get("monedas"), list):
            try:
                from . import dinero as D
                validas = set(D.MONEDAS)
            except Exception:
                validas = None
            c["monedas"] = [str(x)[:6] for x in d["monedas"] if validas is None or x in validas][:8]
        if "acciones" in d:
            c["acciones"] = ", ".join(x.strip().upper() for x in str(d["acciones"])[:160].split(",") if x.strip())[:160]
        for k in ("esfera_hora", "esfera_clima"):
            if k in d:
                c[k] = bool(d[k])
        cara = d.get("cara")
        if isinstance(cara, dict):                     # tu carátula de los ojos (App › Pin › Tu carátula)
            if cara.get("arriba") in self.CARA_ARRIBA:
                c["cara_arriba"] = cara["arriba"]
            if cara.get("abajo") in self.CARA_ABAJO:
                c["cara_abajo"] = cara["abajo"]
            if cara.get("aro") in self.CARA_ARO:
                c["cara_aro"] = cara["aro"]
            for k, n in (("ojos", len(self.OJOS)), ("color", len(self.COLORES))):
                if isinstance(cara.get(k), int) and 0 <= cara[k] < n:
                    c[f"cara_{k}"] = cara[k]
        guardar = getattr(self, "guardar_conf", None)
        if guardar:
            guardar(c)
        else:
            self.cfg["pin"] = c
        self._cara_cache = {}                          # lo de arriba/abajo de los ojos: que se escriba de nuevo ya
        self._poner_acento(c)
        self.refrescar()
        if hasattr(self, "cambio"):
            self._poner()                              # que el Pin se entere YA: sin esto esperaba hasta 20 s a su siguiente vuelta
        log.info("Carátulas desde la app: %s", ", ".join(c.get("tarjetas") or []))
        if os.environ.get("ONIX_NUBE"):                # en la nube: también a tus compus (la que tenga al Pin las usa)
            compus, llegaron = self._compus_con_pin(), 0
            for comp in compus:                        # a todas (la Mac que tiene al Pin y tu PC), no solo a la primera
                try:
                    self._a_la_pc(comp["ip"], "POST", "/cel/caratulas", d)   # lo mismo que mandó la app (con «on» y «cara»)
                    llegaron += 1
                except Exception as e:
                    log.warning("Carátulas: no pude mandarlas a %s (%s)", comp["nombre"], e)
            if compus and not llegaron:
                return {"ok": True, "aviso": "Guardé los cambios, pero tu compu no contestó. Se aplican cuando la prendas."}
        return {"ok": True}

    def _a_la_pc(self, ip, metodo, ruta, datos=None, espera=12):
        import urllib.request
        cuerpo = json.dumps(datos).encode("utf-8") if datos is not None else None
        h = {"X-Onix-Token": self.token or "", "Content-Type": "application/json"}
        if ruta.startswith("/cel/") and self.token_app():          # lo de la app viaja con la llave de la app
            h["Authorization"] = "Bearer " + self.token_app()
        req = urllib.request.Request(f"http://{ip}:{_TUN.puerto(ip, self.puerto)}{ruta}", data=cuerpo, method=metodo, headers=h)
        with NS.abrir(req, timeout=espera) as r:          # solo por Tailscale: lleva la llave de la casa y la de la app
            return json.loads(r.read() or b"{}")

    # ------------------------------------------------------------ el iPhone (Atajo del botón)
    def _pc_en_linea(self):
        """En la nube: ¿tu PC está prendida (latió hace poco)? Aunque la nube no le pueda abrir (la PC de un cliente
        con Tailscale compartido: ella pregunta cada 30 s y así le llega lo de la app)."""
        try:
            import urllib.request
            from . import rutas
            con = json.loads((rutas.DATOS / "nube_conexion.json").read_text(encoding="utf-8"))
            url = (con.get("url_local") or con.get("url") or "").rstrip("/")
            req = urllib.request.Request(url + "/api/pc", headers={"Authorization": f"Bearer {con.get('token', '')}"})
            with NS.abrir(req, timeout=3) as r:
                return bool(json.loads(r.read() or b"{}").get("en_linea"))
        except Exception:
            return False

    def _info_compus(self):
        """En la nube: lo que dice /api/pc (quién atiende, la lista de compus, a quién le tocan grabaciones). {} si no."""
        try:
            import urllib.request
            from . import rutas
            con = json.loads((rutas.DATOS / "nube_conexion.json").read_text(encoding="utf-8"))
            url = (con.get("url_local") or con.get("url") or "").rstrip("/")
            req = urllib.request.Request(url + "/api/pc", headers={"Authorization": f"Bearer {con.get('token', '')}"})
            with NS.abrir(req, timeout=3) as r:
                return json.loads(r.read() or b"{}")
        except Exception as e:
            log.debug("compus: %s", e)
            return {}

    def _le_llego(self, ip):
        """¿Le llego directo a esta IP de Tailscale? (2 s; la de un cliente no se puede: va por el túnel)"""
        if not ip or not _de_confianza(ip):
            return False
        import socket
        try:
            socket.create_connection((ip, self.puerto), timeout=2).close()
            return True
        except OSError:
            return False

    def _compus(self):
        """En la nube: las compus prendidas que se pueden ver desde App › Tu PC, en el orden de quién atiende. La que
        atiende va con id «pc» (así siguen sirviendo las pantallas de antes); las demás con su id. [{id, nombre, ip,
        pin, sistema, compu_id}]. Con una nube que todavía no lleva la lista: tu PC y, si hay, tu otra compu."""
        d = self._info_compus()
        if isinstance(d.get("compus"), list) and d["compus"]:
            salida = []
            for c in d["compus"]:
                if not c.get("en_linea"):
                    continue
                if c.get("atiende"):
                    ip = self._pc_por_tailscale()          # la que atiende: lo mismo que la app (o por el túnel)
                else:                                      # las demás: directo por Tailscale o por su propio túnel
                    ts = c.get("ts_ip") if c.get("ts_ip") and _de_confianza(c.get("ts_ip")) else None
                    ip = self._directo_o_tunel(ts, c.get("id"), None)
                if ip:
                    salida.append({"id": "pc" if c.get("atiende") else c.get("id"), "compu_id": c.get("id"),
                                   "nombre": c.get("nombre") or "Tu compu", "ip": ip, "pin": bool(c.get("pin_cerca")),
                                   "sistema": c.get("sistema"), "capacidades": c.get("capacidades") or {}})
            if salida:
                salida.sort(key=lambda c: 0 if c["id"] == "pc" else 1)
                return salida
        try:
            import urllib.request
            from . import rutas
            con = json.loads((rutas.DATOS / "nube_conexion.json").read_text(encoding="utf-8"))
            url = (con.get("url_local") or con.get("url") or "").rstrip("/")
            req = urllib.request.Request(url + "/api/pc", headers={"Authorization": f"Bearer {con.get('token', '')}"})
            with NS.abrir(req, timeout=3) as r:
                d = json.loads(r.read() or b"{}")
        except Exception as e:
            log.debug("compus: %s", e)
            return []
        salida = []
        if d.get("en_linea"):
            salida.append({"id": "pc", "nombre": d.get("equipo") or "Tu PC", "ip": d.get("ts_ip"), "pin": bool(d.get("pin_cerca"))})
        seg = d.get("segunda") or {}
        from nucleo import tunel_pc as TU
        if seg.get("en_linea"):
            ip = seg.get("ts_ip") if seg.get("ts_ip") and _de_confianza(seg["ts_ip"]) else None
            if ip:                                     # ¿le llego directo? (la Mac de Alex sí; la de un cliente no)
                import socket
                try:
                    socket.create_connection((ip, self.puerto), timeout=2).close()
                except OSError:
                    ip = None
            if not ip and TU.vivo("segunda"):
                ip = TU.RELAY_IP_SEGUNDA               # la segunda PC de un cliente: por el túnel
            if ip:
                salida.append({"id": "segunda", "nombre": seg.get("equipo") or "Tu otra compu", "ip": ip, "pin": bool(seg.get("pin_cerca"))})
        return salida

    def _compu_por_id(self, cual, compus=None):
        """La compu que pidió la app: «pc» (la que atiende), «segunda» (la primera de relevo, como antes) o su id."""
        compus = self._compus() if compus is None else compus
        cual = str(cual or "")
        if cual == "segunda":
            return next((c for c in compus if c["id"] != "pc"), None)
        return next((c for c in compus if cual in (c.get("id"), c.get("compu_id"))), None)

    def _resumir_fuera(self):
        """En tu PC con Windows: las grabaciones no se resumen aquí sino en la Mac o en la nube (siempre prendidas),
        salvo con "grabaciones_en": "pc". La Mac y la nube sí las hacen ellas."""
        import os
        if os.environ.get("ONIX_NUBE") or sys.platform != "win32":
            return False
        return str(self.cfg.get("grabaciones_en") or "mac").lower() != "pc"

    def _contesta_relevo(self):
        """En la nube: ¿quien late como «tu PC» es la Mac de relevo (tu PC apagada)?"""
        try:
            import urllib.request
            from . import rutas
            con = json.loads((rutas.DATOS / "nube_conexion.json").read_text(encoding="utf-8"))
            url = (con.get("url_local") or con.get("url") or "").rstrip("/")
            req = urllib.request.Request(url + "/api/pc", headers={"Authorization": f"Bearer {con.get('token', '')}"})
            with NS.abrir(req, timeout=3) as r:
                return bool(json.loads(r.read() or b"{}").get("relevo"))
        except Exception:
            return False

    def _compu_para_grabaciones(self):
        """En la nube: a qué compu le paso una grabación para resumirla. Por default a la Mac (siempre prendida, y más
        rápida que el servidor); si no está, se queda aquí en la nube. "grabaciones_en": "pc" = tu PC como antes,
        "nube" = nunca sale de aquí. Regresa la IP o None (= la resumo aquí)."""
        import os
        if not os.environ.get("ONIX_NUBE"):
            return None
        modo = str(self.cfg.get("grabaciones_en") or "mac").lower()
        if modo == "nube":
            return None
        if modo == "pc":
            return self._pc_por_tailscale()
        info = self._info_compus()
        if isinstance(info.get("compus"), list) and info["compus"]:
            compus = self._compus()
            quiere = str(info.get("grabaciones") or "auto")
            elegida = self._compu_por_id(quiere, compus) if quiere != "auto" else None
            if not elegida:                            # «auto»: la primera Mac prendida (siempre prendida y rápida)
                elegida = next((c for c in compus if c.get("sistema") == "mac"), None)
            if elegida:
                log.info("Grabación: se la paso a %s (%s)", elegida.get("nombre"), elegida["ip"])
                return elegida["ip"]
            log.info("Grabación: ninguna Mac prendida, la resumo aquí en la nube")
            return None
        import socket
        from nucleo import tunel_pc as TU
        try:
            import urllib.request
            from . import rutas
            con = json.loads((rutas.DATOS / "nube_conexion.json").read_text(encoding="utf-8"))
            url = (con.get("url_local") or con.get("url") or "").rstrip("/")
            req = urllib.request.Request(url + "/api/pc", headers={"Authorization": f"Bearer {con.get('token', '')}"})
            with NS.abrir(req, timeout=3) as r:
                d = json.loads(r.read() or b"{}")
        except Exception as e:
            log.debug("¿Mac prendida?: %s", e)
            return None
        if d.get("en_linea") and d.get("relevo"):       # tu PC está apagada y la Mac late en su lugar
            ip = d.get("ts_ip")
            if ip and _de_confianza(ip):
                try:
                    socket.create_connection((ip, self.puerto), timeout=2).close()
                    log.info("Grabación: se la paso a tu Mac (%s)", ip)
                    return ip
                except OSError:
                    pass
            return TU.RELAY_IP if TU.vivo() else None
        for c in self._compus():
            if c.get("id") == "segunda" and c.get("ip"):
                log.info("Grabación: se la paso a %s (%s)", c.get("nombre") or "tu Mac", c["ip"])
                return c["ip"]
        log.info("Grabación: tu Mac no está, la resumo aquí en la nube")
        return None

    def _pc_por_tailscale(self):
        """En la nube: la dirección de tu PC en Tailscale si está prendida (la manda en su latido), o None."""
        import os
        if not os.environ.get("ONIX_NUBE"):
            return None
        try:
            import urllib.request
            from . import rutas
            con = json.loads((rutas.DATOS / "nube_conexion.json").read_text(encoding="utf-8"))
            url = (con.get("url_local") or con.get("url") or "").rstrip("/")
            req = urllib.request.Request(url + "/api/pc", headers={"Authorization": f"Bearer {con.get('token', '')}"})
            with NS.abrir(req, timeout=3) as r:
                d = json.loads(r.read() or b"{}")
            ip = d.get("ts_ip") if d.get("en_linea") else None
            if ip and not _de_confianza(ip):                # nunca le mandes el token a una IP fuera de Tailscale
                log.warning("Nube: la IP de la PC (%s) no es de Tailscale, no la uso", ip)
                ip = None
            supo = True
        except Exception as e:
            log.debug("¿PC prendida?: %s", e)
            ip, d, supo = None, {}, False
        from nucleo import tunel_pc as TU
        r = self._directo_o_tunel(ip, d.get("compu_id") if d.get("en_linea") else None, "pc")
        # cuál compu atiende ahorita (no su IP: la misma Mac puede llegar directo o por su túnel)
        quien = d.get("compu_id") or d.get("ts_ip")
        if r:
            self._pc_actual = quien or r
        elif d.get("en_linea") and quien:
            # el portal la ve en línea pero no abre el puerto unos segundos (se está reiniciando): sigue siendo la que
            # atiende y su orden no se da por cortada (1 dic 2026: salía «cortada» al primer intento, y antes de 5.84
            # se esperaba y se retomaba sola al regresar)
            self._pc_actual = quien
        elif supo:
            self._pc_actual = None                        # el portal dice que no hay ninguna prendida
        return r                                          # (si el portal no contestó, no se sabe: queda la de antes)

    def _tunel_de(self, compu_id, legado="pc"):
        """La dirección del túnel de esa compu si está preguntando (su id; o «pc»/«segunda» con Ónix viejo), o None."""
        from nucleo import tunel_pc as TU
        if compu_id and TU.vivo(compu_id):
            return TU.ip_de(compu_id, crear=True)
        if legado and TU.vivo(legado):
            return TU.ip_de(legado)
        return None

    def _directo_o_tunel(self, ip, compu_id=None, legado="pc"):
        """Directo por Tailscale si le llego (la de Alex), si no por su túnel (un cliente, o sin Tailscale)."""
        if not ip:
            return self._tunel_de(compu_id, legado)
        clave = ("_sin_llegar", ip)
        if time.time() < getattr(self, "_sin_llegar_hasta", {}).get(clave, 0):
            t = self._tunel_de(compu_id, legado)
            if t:
                return t                                # ya sé que directo no le llego: no espero otros 2 s
        import socket                                  # ¿le llego? (si el firewall de Windows la tapa, la conexión
        try:                                           # se queda colgada y el iPhone se cansa de esperar)
            socket.create_connection((ip, self.puerto), timeout=2).close()
            return ip
        except OSError as e:
            t = self._tunel_de(compu_id, legado)
            if t:                                       # no se le puede abrir, pero ella pregunta por su túnel
                self._sin_llegar_hasta = {**getattr(self, "_sin_llegar_hasta", {}), clave: time.time() + 300}
                return t
            log.warning("Nube: la compu está prendida pero no le llego por Tailscale ni por su túnel (%s)", e)
            return None

    # ------------------------------------------------------------ conectar un Pin nuevo (App › Pin › Conectar un Pin)
    def _a_tu_pc(self, ruta, datos=None, espera=15):
        """En la nube: lo que solo hace tu PC se lo pasa por Tailscale. None si estás en la PC o si está apagada."""
        ip = self._pc_por_tailscale()
        if not ip:
            return None
        return self._a_la_compu(ip, ruta, datos, espera)

    def _a_la_compu(self, ip, ruta, datos=None, espera=15):
        import urllib.request
        req = urllib.request.Request(f"http://{ip}:{_TUN.puerto(ip, self.puerto)}{ruta}", data=json.dumps(datos or {}).encode("utf-8"),
                                     method="POST", headers={"X-Onix-Token": self.token or "", "Content-Type": "application/json"})
        with NS.abrir(req, timeout=espera) as r:          # solo por Tailscale: lleva la llave de la casa
            return json.loads(r.read() or b"{}")

    def orden_en_compu(self, texto, desde="nube", compu="", fuera=False):
        """En la nube: lo que solo se hace en una compu (abrir apps, volumen, tu pantalla, Spotify de la compu...) se lo
        paso a la que esté prendida: tu PC y, si no, tu Mac. Regresa (nombre de la compu, su respuesta) o None si
        ninguna contesta. Va solo por Tailscale (o el túnel), con la llave de la casa, igual que el dictado del iPhone."""
        import os
        import urllib.request
        if not os.environ.get("ONIX_NUBE") or not (texto or "").strip():
            return None
        destinos = []
        if compu:                                   # «hazlo en la Mac mini»: solo esa
            from nucleo import compus as CO
            todas = self._compus()
            c = CO.buscar(compu, todas)
            if not c:
                return None
            destinos.append((c.get("nombre") or "tu compu", c["ip"]))
        ip = self._pc_por_tailscale() if not compu else None
        if ip:
            destinos.append(("tu PC", ip))
        for c in (self._compus() if not compu else []):
            if c.get("ip") and c["ip"] not in [d[1] for d in destinos]:
                destinos.append(("tu Mac" if c["id"] == "segunda" else (c.get("nombre") or "tu PC"), c["ip"]))
        for nombre, ip in destinos:
            try:
                req = urllib.request.Request(f"http://{ip}:{_TUN.puerto(ip, self.puerto)}/cel/texto", method="POST",
                                             data=json.dumps({"texto": texto, "desde": desde,
                                                              "fuera": bool(fuera)}).encode("utf-8"),
                                             headers={"X-Onix-Token": self.token or "", "Content-Type": "application/json"})
                with NS.abrir(req, timeout=58) as r:
                    log.info("Nube: se lo pasé a %s (%s)", nombre, ip)
                    return nombre, r.read().decode("utf-8", "ignore")
            except Exception as e:
                log.warning("Nube: %s no contestó (%s)", nombre, e.__class__.__name__)
        return None

    def _compus_con_pin(self):
        """Las compus prendidas, primero la que tiene al Pin cerca (según su latido), luego las demás."""
        return sorted(self._compus(), key=lambda c: 0 if c.get("pin") else 1)

    def _a_quien_tiene_el_pin(self, ruta, datos=None, espera=15):
        """En la nube, para lo del Pin (encontrarlo, conectarlo a otro Wi-Fi, actualizarlo): a la compu que lo tiene
        cerca. Primero tu PC; si ella no lo tiene (o está apagada) y hay otra compu (la Mac, la segunda PC), a esa."""
        ultimo = None
        for c in self._compus_con_pin():
            try:
                r = self._a_la_compu(c["ip"], ruta, datos, espera)
            except Exception as e:
                log.info("Pin, %s: %s no contestó (%s)", ruta, c["nombre"], e.__class__.__name__)
                continue
            if isinstance(r, dict) and (r.get("ok") is False or r.get("hay") is False) and \
                    "conectado" in str(r.get("error") or r.get("mensaje") or ""):
                ultimo = r                               # esa compu no tiene al Pin: prueba la siguiente
                continue
            return r
        return ultimo

    def _nube_del_pin(self):
        """¿El Pin puede usar el túnel a la nube? (App › Ajustes › Pin › Conexión, «Usar la nube si mi PC está apagada»)"""
        return bool(self.conf().get("nube", True))

    def _info_nube(self):
        """Lo público de la nube para /pin/estado: en la nube, su wg.json; en tu PC, lo último que le preguntó."""
        try:
            return PN.tunel().info() if os.environ.get("ONIX_NUBE") else PN.EnLaPC(self.cfg).info_guardada()
        except Exception:
            return None

    def codigo_pin(self, datos=None, es_app=True):
        """La app pide un código para conectar un Pin. Con tu PC prendida lo da tu PC (el Pin la busca en tu Wi-Fi).
        Con tu PC apagada (o si pides {"modo": "nube"}) lo da la nube y el Pin entra por el túnel cifrado: la respuesta
        trae "nube" con lo público del servidor y la IP apartada, para que la app se lo pase al Pin. Dura 15 min y
        sirve una sola vez. Pedir otro cancela el anterior."""
        import os
        import secrets
        datos = datos if isinstance(datos, dict) else {}
        if os.environ.get("ONIX_NUBE"):
            t = PN.tunel()
            puede_nube = self._nube_del_pin() and t.disponible()
            error_pc = None
            if datos.get("modo") != "nube":
                try:
                    r = self._a_tu_pc("/cel/pin/codigo")
                except Exception as e:
                    log.warning("Conectar el Pin: no pude hablar con tu PC (%s)", e)
                    r, error_pc = None, "No pude hablar con tu PC. Revisa que esté prendida y con Ónix abierto."
                if r:
                    self._modo_vinculo = "pc"
                    return {**r, "modo": "pc", "nube_posible": puede_nube}
            if not es_app:                               # el túnel solo se abre con la llave de la app
                return {"ok": False, "error": error_pc or "Para conectar tu Pin con tu PC apagada, hazlo desde la app de Ónix."}
            if not puede_nube:
                if not self._nube_del_pin():
                    return {"ok": False, "error": error_pc or "Para conectar tu Pin con tu PC apagada, prende «Usar la "
                            "nube si mi PC está apagada» en Ajustes › Pin. O prende tu PC y conéctalo con ella."}
                return {"ok": False, "error": error_pc or "Tu nube todavía no está lista para conectar el Pin sin tu PC "
                        "(falta correr INSTALAR_TUNEL_PIN desde tu PC). Mientras, prende tu PC y conéctalo con ella."}
            try:
                s = t.nueva_sesion()
            except (RuntimeError, OSError) as e:
                log.warning("Conectar el Pin por la nube: %s", e)
                return {"ok": False, "error": "Tu nube no pudo preparar la conexión del Pin. Intenta otra vez."}
            self._modo_vinculo = "nube"
            self._huella_vista = 0.0                     # un código nuevo: la huella todavía no la confirma nadie
            return {"ok": True, "codigo": s["codigo"], "dura": s["dura"], "modo": "nube", "nube": s["nube"]}
        with _candado_vinculo:
            _vinculo.update(codigo=f"{secrets.randbelow(10 ** 6):06d}", vence=time.time() + VINCULO_DURA, intentos=0,
                            estado="esperando", pin="", t=time.time())
            codigo = _vinculo["codigo"]
        log.info("Conectar un Pin: código nuevo (dura %d min)", VINCULO_DURA // 60)
        return {"ok": True, "codigo": codigo, "dura": VINCULO_DURA}

    def vinculo_pin(self):
        """La app pregunta cómo va: esperando, registrado (por la nube: falta que el Pin entre), listo o vencido."""
        import os
        if os.environ.get("ONIX_NUBE"):
            if getattr(self, "_modo_vinculo", "") == "nube":
                return PN.tunel().estado_sesion() or {"estado": "ninguno", "modo": "nube"}
            try:
                return self._a_tu_pc("/cel/pin/vinculo", espera=8) or {"estado": "sin_pc"}
            except Exception:
                return {"estado": "sin_pc"}
        with _candado_vinculo:
            v = dict(_vinculo)
        if v["estado"] == "esperando" and time.time() > v["vence"]:
            v["estado"] = "vencido"
        r = {"estado": v["estado"] or "ninguno", "pin": v["pin"], "quedan": max(0, int(v["vence"] - time.time()))}
        if v["estado"] == "listo":
            # la huella de la llave que se conectó con tu código: la app te pide compararla con la pantalla del Pin
            # (si alguien de tu Wi-Fi se hizo pasar por tu PC, su llave es otra). "" si el Pin no mandó llave
            r["huella"] = v.get("huella") or ""
        return r

    def confirmar_vinculo(self, datos=None):
        """La app: «sí, dice lo mismo». Tu PC se lo apunta y el Pin, que anda preguntando (/pin/huella_vista), deja de
        enseñar su huella y regresa a lo suyo; antes se quedaba con ella en la pantalla hasta 3 minutos. En la nube:
        se le pasa a tu PC. Regresa (respuesta, HTTP)."""
        import os
        if os.environ.get("ONIX_NUBE"):
            if getattr(self, "_modo_vinculo", "") == "nube":  # entró con el código de tu nube: el Pin le pregunta a ella
                self._huella_vista = time.time()
                return {"ok": True}, 200
            try:
                return (self._a_tu_pc("/cel/pin/confirmar", {}, espera=10) or {"ok": False}), 200
            except Exception as e:
                log.info("Conectar el Pin: no pude avisarle a tu PC que sí era tu Pin (%s)", e)
                return {"ok": False}, 200                    # no pasa nada: el Pin quita su huella solo en 3 minutos
        self._huella_vista = time.time()
        return {"ok": True}, 200

    def huella_vista(self):
        """¿Ya dijiste en la app que la huella es la misma? (vale 5 minutos)"""
        return time.time() - getattr(self, "_huella_vista", 0.0) < 300

    def rechazar_vinculo(self, datos):
        """La app: «la huella no es la de mi Pin». En tu PC: se suelta ese par, su llave se quita de tu nube para
        siempre y el código ya no cuenta como conectado. En la nube: se le pasa a tu PC. Regresa (respuesta, HTTP)."""
        import os
        datos = datos if isinstance(datos, dict) else {}
        if os.environ.get("ONIX_NUBE"):
            if getattr(self, "_modo_vinculo", "") == "nube":  # entró con el código de tu nube: ella misma lo quita
                r, codigo = PN.tunel().rechazar_sesion(str(datos.get("huella") or "")[:24])
                if codigo == 200:
                    log.warning("Conectar un Pin por la nube: dijiste que el que se conectó no era tu Pin")
                return r, codigo
            if getattr(self, "_modo_vinculo", "") != "pc":
                return {"ok": False, "error": "No hay un Pin conectándose con tu PC"}, 400
            import urllib.error
            try:
                r = self._a_tu_pc("/cel/pin/rechazar", {"huella": str(datos.get("huella") or "")[:24]}, espera=25)
            except urllib.error.HTTPError as e:              # tu PC contestó que no (ya no hay a quién quitar)
                try:
                    r = json.loads(e.read() or b"{}")
                except ValueError:
                    r = {}
                return (r if isinstance(r, dict) and r.get("error") else {"ok": False, "error": "Tu PC no lo quitó"}), 409
            except Exception as e:
                log.warning("Conectar el Pin: no pude avisarle a tu PC que no era tu Pin (%s)", e)
                r = None
            if not r:
                return {"ok": False, "error": "No pude hablar con tu PC. Revisa que esté prendida y vuelve a intentar."}, 503
            return r, 200 if r.get("ok") else 409
        with _candado_vinculo:
            v = _vinculo
            if v["estado"] != "listo" or time.time() - float(v.get("t") or 0) > VINCULO_RECHAZO:
                return {"ok": False, "error": "Ya no hay un Pin recién conectado para quitar"}, 409
            if datos.get("huella") and str(datos["huella"]) != (v.get("huella") or ""):
                return {"ok": False, "error": "Ese ya no es el Pin que se conectó"}, 409
            pin_id, wg_pub = v["pin"], v.get("wg_pub") or ""
            v.update(estado="rechazado", wg_pub="", huella="")
        log.warning("Conectar un Pin: dijiste que %s no era tu Pin", pin_id or "el que se conectó")
        r = {"ok": True, "revocado": False, "pendiente": False}
        if wg_pub:
            try:
                r.update(PN.EnLaPC(self.cfg).rechazar(pin_id, wg_pub))
            except Exception as e:
                log.warning("Conectar un Pin: no pude quitar esa llave (%s); se reintenta solo", e.__class__.__name__)
                r["pendiente"] = True
        self._poner(ojos="triste", texto="Ese no era tu Pin")
        return r, 200

    def registrar_desde_cel(self, datos):
        """App (con tu PC apagada): ya habló con el Pin en su red y trae {codigo, wg_pub, id}; la nube lo da de alta en
        el túnel. Regresa (respuesta, código HTTP)."""
        import os
        if not os.environ.get("ONIX_NUBE"):
            return {"ok": False, "error": "Esto lo hace tu nube"}, 400
        if not self._nube_del_pin():
            return {"ok": False, "error": "Prende «Usar la nube si mi PC está apagada» en Ajustes › Pin"}, 403
        datos = datos if isinstance(datos, dict) else {}
        r, codigo = PN.tunel().registrar_sesion(datos.get("codigo"), datos.get("wg_pub"), datos.get("id"))
        if codigo == 401:
            time.sleep(1)                                    # cada intento malo cuesta un segundo
            codigo = 400                                     # a la app nunca un 401: para ella es «tu sesión se cerró»
        return r, codigo

    def alta_por_codigo(self, datos):
        """El Pin, ya en un Wi-Fi con internet, le toca directo a tu nube (https://tunombre.onixpin.com/pin/alta) con
        el código que copiaste de la app y su llave pública. Hace lo mismo que la app de mensajera (registrar_desde_cel)
        pero sin el teléfono en medio, y le contesta lo público para abrir el túnel. Lo único secreto es el código:
        dura 15 minutos, sirve una vez y se muere a los 5 intentos malos; después la app te pide comparar la huella.
        Regresa (respuesta, código HTTP)."""
        import os
        if not os.environ.get("ONIX_NUBE"):
            return {"ok": False, "error": "Esto lo hace tu nube"}, 400
        if not self._nube_del_pin():
            return {"ok": False, "error": "Prende «Usar la nube si mi PC está apagada» en Ajustes › Pin"}, 403
        if getattr(self, "_modo_vinculo", "") != "nube":     # nadie pidió un código de la nube: ni se cuenta el intento
            return {"ok": False, "error": "Ese código ya no sirve. Pide otro en la app."}, 410
        datos = datos if isinstance(datos, dict) else {}
        t = PN.tunel()
        info = t.info()
        if not info:
            return {"ok": False, "error": "Tu nube todavía no tiene el túnel del Pin"}, 503
        r, codigo = t.registrar_sesion(datos.get("codigo"), datos.get("wg_pub"), datos.get("id"))
        if codigo == 401:
            time.sleep(1)                                    # cada intento malo cuesta un segundo
        if codigo != 200:
            return r, codigo
        log.info("Conectar un Pin por la nube: %s llegó con el código", str(datos.get("id") or "")[:16])
        return {"ok": True, "nube": {"endpoint": info["endpoint"], "server_pub": info["server_pub"], "ip": r["ip"]}}, 200

    def registrar_en_nube(self, datos):
        """Tu PC (por Tailscale, con la llave de la nube) da de alta en el túnel a un Pin que se conectó en tu Wi-Fi."""
        import os
        if not os.environ.get("ONIX_NUBE"):
            return {"ok": False, "error": "Esto lo hace tu nube"}, 400
        if not self._nube_del_pin():
            return {"ok": False, "apagado": True, "error": "El Pin tiene la nube apagada en Ajustes"}, 403
        datos = datos if isinstance(datos, dict) else {}
        if datos.get("accion") == "info":                    # tu PC pregunta lo público (por si cambió la IP)
            i = PN.tunel().info()
            if not i:
                return {"ok": False, "error": "Tu nube todavía no tiene el túnel del Pin"}, 503
            return {"ok": True, "endpoint": i["endpoint"], "server_pub": i["server_pub"]}, 200
        if datos.get("accion") == "revocar":                 # «no era mi Pin»: esa llave fuera, para siempre
            try:
                quite = PN.tunel().revocar(str(datos.get("id") or "")[:32], str(datos.get("wg_pub") or ""))
            except ValueError as e:
                return {"ok": False, "error": str(e)}, 400
            except (RuntimeError, OSError) as e:
                log.warning("Túnel del Pin: no pude quitar esa llave (%s)", e)
                return {"ok": False, "error": str(e)}, 503
            return {"ok": True, "quitado": quite}, 200
        try:
            r = PN.tunel().registrar(str(datos.get("id") or ""), str(datos.get("wg_pub") or ""),
                                     explicito=datos.get("vinculando") is True)
        except PermissionError as e:                         # solo si esa llave se quitó a propósito: tu PC lo olvida
            return {"ok": False, "quitado": True, "error": str(e)}, 403
        except PN.NoEsta as e:                               # no está, pero nadie lo quitó: que se quede con su llave
            return {"ok": False, "no_esta": True, "reintenta": True, "id_ocupado": e.id_ocupado, "error": str(e)}, 409
        except ValueError as e:
            return {"ok": False, "error": str(e)}, 400
        except (RuntimeError, OSError) as e:
            log.warning("Túnel del Pin: no pude darlo de alta (%s)", e)
            return {"ok": False, "error": str(e)}, 503
        return r, 200

    def nube_para_pin(self, datos):
        """El Pin (en tu Wi-Fi, con su token) pide lo de su túnel: tu PC se lo pide a la nube y se lo pasa."""
        import os
        datos = datos if isinstance(datos, dict) else {}
        if os.environ.get("ONIX_NUBE"):
            return {"ok": False, "error": "Esto lo contesta tu PC"}
        if not self._nube_del_pin():
            return {"ok": False, "apagado": True}
        # solo el par amarrado al vincularse con su código: el token de la casa no basta para meter otra llave
        return PN.EnLaPC(self.cfg).para_el_pin(str(datos.get("id") or "")[:32], str(datos.get("wg_pub") or "").strip())

    def _bucle_nube_pc(self):
        """En tu PC, cada 10 min: lo que se quedó pendiente con la nube (no contestó cuando se vinculó un Pin) y lo
        público de la nube (si cambió su IP, el Pin lo nota en /pin/estado y pide lo nuevo)."""
        import os
        if os.environ.get("ONIX_NUBE"):
            return
        time.sleep(60)
        while True:
            try:
                if self._nube_del_pin():
                    pc = PN.EnLaPC(self.cfg)
                    if pc.pendientes() and pc.reintentar():
                        log.info("Túnel del Pin: la nube ya dio de alta lo pendiente")
                    if pc.por_revocar() and pc.revocar_pendientes():
                        log.info("Túnel del Pin: la nube ya quitó las llaves que no eran de tu Pin")
                    if pc._leer()["pines"]:                  # ¿cambió la IP pública de tu nube? el Pin lo ve en /pin/estado
                        pc.actualizar_info()
            except Exception as e:
                log.debug("Túnel del Pin, reintento: %s", e)
            time.sleep(600)

    def _vincular_por_tunel(self, ip, datos):
        """En la nube: el Pin entra por el túnel con el código que le pasó la app. Si es el bueno, se le da SOLO su llave
        del túnel: nunca el token de la casa (ni se inventa uno que tu PC no conoce). Para que también hable directo con
        tu PC en tu Wi-Fi, se conecta una vez con tu PC prendida."""
        if not self._nube_del_pin():
            return {"ok": False, "error": "La nube del Pin está apagada en Ajustes"}, 403
        r, codigo = PN.tunel().vincular_sesion(ip, datos.get("codigo"), str(datos.get("id") or "")[:32],
                                               str(datos.get("wg_pub") or "").strip())
        if codigo != 200:
            if codigo == 401:
                time.sleep(1)
            log.warning("Conectar un Pin por la nube: %s desde %s", r.get("error"), ip)
            return r, codigo
        return {"ok": True, "puerto": self.puerto, "nombre": self.cfg.get("nombre") or "Ónix",
                "usuario": self.cfg.get("usuario") or "",
                "nube": {k: r[k] for k in ("endpoint", "server_pub", "ip", "token")}}, 200

    def vincular_pin(self, ip, datos, local=""):
        """El Pin, ya en tu Wi-Fi, manda el código que escribiste en su página. Si es el bueno le damos el token
        (el mismo de siempre del puente; si no había, se hace uno) y queda conectado. Si trae "wg_pub" (firmware 0.6)
        y la nube del Pin está prendida, tu PC amarra ese par y lo da de alta en el túnel en segundo plano
        ("nube_pendiente": el Pin lo recoge con /pin/nube); si la nube no contesta, se reintenta después.
        En la nube, lo que llega por el túnel va por _vincular_por_tunel (el código de la sesión de la nube)."""
        self._huella_vista = 0.0                       # un Pin nuevo: su huella todavía no la confirma nadie
        import hmac
        import secrets
        if PN.es_del_tunel(ip, local):
            return self._vincular_por_tunel(ip, datos)
        if not _de_la_red(ip):
            return {"ok": False, "error": "Solo desde tu Wi-Fi"}, 403
        codigo = "".join(ch for ch in str(datos.get("codigo") or "") if ch.isdigit())[:6]
        with _candado_vinculo:
            v = _vinculo
            if v["estado"] != "esperando" or time.time() > v["vence"]:
                bueno = False
                razon = "Ese código ya no sirve. Pide otro en la app."
            else:
                bueno = len(codigo) == 6 and _igual(codigo, v["codigo"])
                razon = "Código equivocado"
                if not bueno:
                    v["intentos"] += 1
                    if v["intentos"] >= VINCULO_INTENTOS:     # 5 intentos malos: el código se muere
                        v.update(estado="vencido", codigo="")
                        razon = "Muchos intentos. Pide otro código en la app."
            if bueno:
                llave = str(datos.get("wg_pub") or "").strip()
                llave = llave if PN.llave_valida(llave) else ""
                v.update(estado="listo", codigo="", pin=str(datos.get("id") or "")[:32], t=time.time(), wg_pub=llave,
                         huella=PN.huella_corta(llave) if llave else "")
        if not bueno:
            time.sleep(1)                                    # cada intento malo cuesta un segundo
            log.warning("Conectar un Pin: código equivocado desde %s", ip)
            return {"ok": False, "error": razon}, 401
        if not self.token:                                   # primera vez: el puente todavía no tenía token
            self.token = secrets.token_urlsafe(24)
            nuevo = {**(self.cfg.get("pin") or {}), "token": self.token, "activo": True}
            guardar = getattr(self.cerebro, "_guardar_config", None)
            if guardar:
                guardar("pin", nuevo)
            else:
                self.cfg["pin"] = nuevo
        log.info("Conectar un Pin: listo (%s desde %s)", datos.get("id") or "sin id", ip)
        self._poner(ojos="feliz", texto="Ya estoy conectado")
        resp = {"ok": True, "token": self.token, "puerto": self.puerto,
                "nombre": self.cfg.get("nombre") or "Ónix", "usuario": self.cfg.get("usuario") or ""}
        wg_pub = str(datos.get("wg_pub") or "").strip()
        if wg_pub and not os.environ.get("ONIX_NUBE") and not self.segunda and self._nube_del_pin():
            # el túnel a la nube: se amarra este par (nombre, llave) y se da de alta en segundo plano, sin hacer esperar
            # al Pin (si la nube tarda, el código ya se gastó y el Pin se rendiría). El Pin lo pide después con /pin/nube
            try:
                if PN.EnLaPC(self.cfg).al_vincular(str(datos.get("id") or "")[:32], wg_pub):
                    resp["nube_pendiente"] = True
            except Exception as e:
                log.info("Conectar un Pin: no pude apuntar su túnel (%s)", e.__class__.__name__)
        return resp, 200

    def _espera_de_relevo(self):
        """Cuántos segundos espera esta compu antes de contestarle al Pin que busca a Ónix en la red. La que atiende
        según el orden de «Tus compus» contesta al momento; las de relevo, un poco después y en su orden. El Pin se
        queda con la primera respuesta (escucha 1.5 s): así gana la primera compu del orden que lo alcance, no la más
        rápida. Antes la Mac le ganaba a la PC en casa (3 dic 2026)."""
        try:
            from . import eventos as EV
            sub = EV._subidor
        except Exception:
            sub = None
        if sub is not None and sub.registro and sub.atiende is not None:
            if sub.atiende:
                return 0.0
            try:
                lugar = int((getattr(sub, "yo", None) or {}).get("orden") or 1)
            except (TypeError, ValueError):
                lugar = 1
            return min(ESPERA_RELEVO_MAX, ESPERA_RELEVO * max(1, lugar))
        return ESPERA_RELEVO if self.segunda else 0.0     # nube vieja o sin nube: tu otra compu (la Mac) espera

    def _bucle_descubrir(self):
        """Contesta al Pin que pregunta «ONIX?» por UDP en tu red, para que encuentre tu PC sin escribir su IP.
        Si Windows tapa el puerto, el Pin también la busca por mDNS y probando el puerto del puente."""
        import os
        import socket
        if os.environ.get("ONIX_NUBE"):
            return
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", int(self.conf().get("puerto_descubrir", PUERTO_DESCUBRIR))))
        except OSError as e:
            log.info("Pin: no pude abrir el puerto para que me encuentre (%s)", e)
            return
        resp = json.dumps({"onix": 1, "puerto": self.puerto, "nombre": self.cfg.get("nombre") or "Ónix"}).encode()
        while True:
            try:
                datos, quien = s.recvfrom(64)
                if datos.strip() == b"ONIX?" and _de_la_red(quien[0]):
                    espera = self._espera_de_relevo()
                    if espera > 0:                       # de relevo: que conteste primero la que atiende
                        t = threading.Timer(espera, lambda q=quien: s.sendto(resp, q))
                        t.daemon = True
                        t.start()
                    else:
                        s.sendto(resp, quien)
            except OSError:
                time.sleep(1)

    def encontrar(self):
        """Desde la app: que el Pin se haga notar para encontrarlo (pantalla prendida con «Aquí estoy» y ojos felices).
        Lo hace quien tenga al Pin: en la nube, si el Pin le está hablando por el túnel, aquí mismo (la pantalla le llega
        en su consulta de siempre); si no y tu PC está prendida, se lo pasa a ella."""
        if os.environ.get("ONIX_NUBE") and not self.cerca():
            import urllib.request
            ultimo = None
            for c in self._compus():                     # la compu que tenga al Pin cerca (tu PC, o tu otra compu)
                try:
                    req = urllib.request.Request(f"http://{c['ip']}:{_TUN.puerto(c['ip'], self.puerto)}/cel/encontrar", data=b"{}", method="POST",
                                                 headers={"X-Onix-Token": self.token or "", "Content-Type": "application/json"})
                    with NS.abrir(req, timeout=15) as r:      # solo por Tailscale: lleva la llave de la casa
                        ultimo = r.read().decode("utf-8", "ignore")
                except Exception as e:
                    log.warning("Encontrar el Pin: no pude hablar con %s (%s)", c["nombre"], e)
                    continue
                if "no está conectado" not in ultimo:
                    return ultimo
            if ultimo is not None:
                return ultimo
            if self._compus():
                return "No pude buscar tu Pin. Intenta otra vez en un momento."
        if not self.cerca():
            return "Tu Pin no está conectado. Revisa que esté encendido y con Wi-Fi."
        self._buscar = (uuid.uuid4().hex[:10], time.time())   # suena como el «Buscar» del iPhone, aunque sea de noche
        self.mostrar("texto", titulo="Aquí estoy", texto="Me estás buscando desde el cel.", segundos=45)
        self._poner(ojos="feliz", texto="Aquí estoy")
        log.info("Pin: me buscaron desde la app")
        return "Listo, tu Pin está sonando. Dale clic a la perilla para callarlo."

    # ------------------------------------------------------------------ conectar a otro Wi-Fi y actualizar (desde la app)
    def conectar_otra_red(self):
        """App › Pin › Conectar a otro Wi-Fi: el Pin prende su red Onix-XXXX como si le hubieras picado en su
        Configuración. Lo hace quien tenga al Pin (en la nube, si el Pin está en el túnel; si no, tu PC)."""
        if os.environ.get("ONIX_NUBE") and not self.cerca():
            try:
                r = self._a_quien_tiene_el_pin("/cel/pin/conectar_wifi")
            except Exception as e:
                log.warning("Conectar el Pin a otro Wi-Fi: no pude hablar con tu PC (%s)", e)
                r = None
            return r or {"ok": False, "error": "Tu Pin no está conectado. En el Pin: Configuración › Conectar a otro Wi-Fi."}
        if not self.cerca():
            return {"ok": False, "error": "Tu Pin no está conectado. En el Pin: Configuración › Conectar a otro Wi-Fi."}
        self._a_conectar = (uuid.uuid4().hex[:10], time.time())
        self._poner()
        log.info("Pin: a conectar a otro Wi-Fi (desde la app)")
        return {"ok": True, "mensaje": "Listo, tu Pin prendió su red."}

    def nombre_compu(self):
        """Con qué compu está hablando el Pin, en corto: «Mac mini de Alex», «ASUS-TUF», «tu nube» (Ajustes:
        pin.nombre_pc para ponerle otro). Es el mismo nombre que ve la app en los latidos."""
        if os.environ.get("ONIX_NUBE"):
            return "tu nube"
        from nucleo import eventos as EV
        return EV.nombre_equipo()[:22]

    def _firmware_bin(self):
        """El firmware.bin que PlatformIO dejó para la placa de este Pin (o None)."""
        placa = self.fw_placa
        if not re.fullmatch(r"[a-z0-9-]{3,40}", placa or ""):
            return None
        ruta = self._carpeta_firmware() / ".pio" / "build" / placa / "firmware.bin"
        return ruta if ruta.is_file() else None

    def _carpeta_firmware(self):
        """Dónde está el código del Pin en esta compu (Ajustes: pin.firmware_dir)."""
        if self.conf().get("firmware_dir"):
            return Path(self.conf()["firmware_dir"])
        return Path(__file__).resolve().parent.parent / "pin" / "firmware"      # el del repo

    def _pio(self):
        """El PlatformIO de esta compu (o None)."""
        import shutil
        import sys
        casa = Path.home() / ".platformio" / "penv"
        for c in (shutil.which("pio"), shutil.which("platformio"), casa / "bin" / "pio", casa / "Scripts" / "pio.exe",
                  "/opt/homebrew/bin/pio", "/usr/local/bin/pio"):
            if c and Path(c).is_file():
                return str(c)
        return None

    def _fecha_fuente(self):
        """Lo más nuevo del código del Pin (src/, include/ y platformio.ini)."""
        raiz = self._carpeta_firmware()
        archivos = [raiz / "platformio.ini"]
        for sub in ("src", "include"):
            if (raiz / sub).is_dir():
                archivos += [a for a in (raiz / sub).iterdir() if a.suffix in (".cpp", ".h", ".c", ".hpp")]
        return max((a.stat().st_mtime for a in archivos if a.is_file()), default=0.0)

    def _compilar(self, placa):
        """Compila el firmware de esa placa con PlatformIO (unos minutos la primera vez). True si quedó."""
        import subprocess
        pio = self._pio()
        if not pio:
            log.info("Pin: no encontré PlatformIO en esta compu; no puedo compilar su firmware")
            return False
        log.info("Pin: compilando su firmware (%s), cambió el código", placa)
        self._poner_llave_firma()
        try:
            r = subprocess.run([pio, "run", "-e", placa], cwd=str(self._carpeta_firmware()), capture_output=True,
                               text=True, timeout=1200, encoding="utf-8", errors="replace")
        except (OSError, subprocess.TimeoutExpired) as e:
            log.warning("Pin: no se pudo compilar (%s)", e.__class__.__name__)
            return False
        if r.returncode:
            cola = "\n".join((r.stdout or "").splitlines()[-15:])
            log.warning("Pin: el firmware no compiló:\n%s", cola)
            return False
        log.info("Pin: firmware compilado")
        return True

    def _bucle_auto_fw(self):
        """El Pin se actualiza solo: si cambió su código, esta compu lo compila y, cuando el Pin está aquí y no lo
        estás usando, se lo manda por Wi-Fi (Ajustes: pin.actualizar_solo = false para apagarlo)."""
        if os.environ.get("ONIX_NUBE"):
            return
        time.sleep(20)
        while True:
            try:
                self._auto_fw_vuelta()
            except Exception as e:
                log.warning("Pin, actualizar solo: %s", e)
            time.sleep(20)

    def _poner_llave_firma(self):
        """include/llave_firma.h con la llave pública de esta compu: el firmware que sale solo acepta lo que ella firme."""
        try:
            from nucleo import firma as F
            if F.poner_encabezado_pin(self._carpeta_firmware()):
                log.info("Pin: escribí la llave de firma en include/llave_firma.h")
        except Exception as e:
            log.warning("Pin: no pude poner la llave de firma (%s)", e)

    def _compilar_si_cambio(self):
        """Si el código del Pin es más nuevo que su firmware compilado, lo compila (una vez por cambio). True si quedó
        listo un firmware al día."""
        if (self._carpeta_firmware() / "include").is_dir():
            self._poner_llave_firma()                    # si no estaba, su fecha nueva hace que se compile con ella
        bin_ = self._firmware_bin()
        fuente = self._fecha_fuente()
        if fuente and (not bin_ or fuente > bin_.stat().st_mtime):
            if fuente == self._auto_fw["fuente"]:
                return False                             # ese código ya se intentó y no compiló: no se cicla
            self._auto_fw["fuente"] = fuente
            return self._compilar(self.fw_placa)
        return True

    def _auto_fw_vuelta(self):
        if not self.conf().get("actualizar_solo", True) or not self.cerca() or not self.fw_placa:
            return
        if self.fw_placa in POR_CABLE:
            return          # no puede actualizarse por Wi-Fi: ni se compila aquí (estorbaba a tu SUBIR_AL_PIN) ni se le manda
        if not self._compilar_si_cambio():               # compilar no estorba: se hace luego luego
            return
        e = self._estado_firmware()
        if not (e.get("hay") and e.get("nueva")) or e.get("fecha") == self._auto_fw["enviado"]:
            return
        if time.time() - self.ultimo_uso < 60 or self.grabando_pin or self._actualizar:
            if self._auto_fw.get("avisado") != e.get("fecha"):
                self._auto_fw["avisado"] = e.get("fecha")
                log.info("Pin: tengo firmware nuevo listo; se lo mando cuando lo dejes de usar 1 minuto")
            return                                       # lo estás usando (o ya va una): después
        b = self.bateria if self.bateria and time.time() - self.bateria[1] < 600 else None
        if b and b[0] < 25 and not self.cargando:          # con poca batería espera a que lo cargues
            if self._auto_fw.get("avisado") != ("pila", e.get("fecha")):
                self._auto_fw["avisado"] = ("pila", e.get("fecha"))
                log.info("Pin: tengo firmware nuevo, pero el Pin tiene %d %%; se lo mando cuando lo cargues", b[0])
            return
        self._auto_fw["enviado"] = e.get("fecha")         # el mismo .bin una sola vez
        r = self.actualizar_pin()
        log.info("Pin: actualización sola: %s", r.get("mensaje") or r.get("error"))
        if not r.get("ok"):
            self._auto_fw["enviado"] = None                # no se mandó (p. ej. poca batería): se intenta después

    def _estado_firmware(self):
        if not self.cerca():
            return {"ok": False, "hay": False, "error": "Tu Pin no está conectado"}
        if not self.fw_placa:
            return {"ok": True, "hay": False, "mensaje": "Tu Pin trae un firmware viejo: cárgale este una vez por cable"}
        ruta = self._firmware_bin()
        fuente = self._fecha_fuente()
        if not ruta:
            # nunca se ha compilado en esta compu: si hay código y PlatformIO, al darle Actualizar se compila
            if fuente and self._pio():
                return {"ok": True, "hay": True, "nueva": True, "fecha": int(fuente), "placa": self.fw_placa,
                        "sin_compilar": True}
            return {"ok": True, "hay": False, "mensaje": f"No encontré el código del Pin o PlatformIO en {self.nombre_compu()}"}
        m = ruta.stat().st_mtime
        if fuente > m + 5:
            # el código del Pin cambió y no se ha compilado: antes aquí decía «ya tiene la última» con el .bin viejo
            if not self._pio():
                return {"ok": True, "hay": False, "mensaje": f"Hay código nuevo del Pin pero en {self.nombre_compu()} "
                                                              "no está PlatformIO para compilarlo"}
            return {"ok": True, "hay": True, "nueva": True, "fecha": int(fuente), "placa": self.fw_placa,
                    "sin_compilar": True}
        nueva = not self.fw_compilado or m > self.fw_compilado + 120   # el .bin sale unos segundos después de compilar
        return {"ok": True, "hay": True, "nueva": nueva, "fecha": int(m), "placa": self.fw_placa}

    def actualizar_pin(self, datos=None):
        """App › Pin › Actualizar: {"ver": true} solo dice si hay uno nuevo; sin eso, se lo manda. El Pin baja
        /pin/firmware.bin, revisa su SHA-256 y se reinicia con él (si algo falla, sigue con el de antes)."""
        datos = datos if isinstance(datos, dict) else {}
        if os.environ.get("ONIX_NUBE"):                  # el firmware vive en tu PC
            try:
                r = self._a_quien_tiene_el_pin("/cel/pin/actualizar", {"ver": bool(datos.get("ver"))}, espera=30)
            except Exception as e:
                log.warning("Actualizar el Pin: no pude hablar con tu PC (%s)", e)
                r = None
            return r or {"ok": False, "hay": False, "error": "Para actualizar el Pin, prende tu PC"}
        if not datos.get("ver") and self.cerca() and self.fw_placa and self.fw_placa not in POR_CABLE:
            self._compilar_si_cambio()                   # «Actualizar el Pin» con código nuevo: se compila primero
        e = self._estado_firmware()
        if datos.get("ver"):
            return e
        if self.fw_placa in POR_CABLE:
            return {"ok": False, "error": POR_CABLE[self.fw_placa]}
        if e.get("sin_compilar"):                        # se intentó compilar y no salió: no le mandes el viejo
            return {"ok": False, "error": f"El firmware nuevo no compiló en {self.nombre_compu()}. Revisa el log de Ónix."}
        if not e.get("hay"):
            return {"ok": False, "error": e.get("error") or e.get("mensaje") or "No hay firmware para mandarle"}
        b = self.bateria if self.bateria and time.time() - self.bateria[1] < 600 else None
        if b and b[0] < 25 and not self.cargando:          # que no se apague a media actualización
            return {"ok": False, "error": f"Tu Pin tiene {b[0]} % de batería. Cárgalo arriba de 25 % (o conéctalo) y vuelve a intentar."}
        if not e.get("nueva") and not datos.get("forzar"):   # antes se lo volvía a mandar aunque ya lo tuviera
            return {"ok": True, "mensaje": "Tu Pin ya tiene la última versión"}
        import hashlib
        crudo = self._firmware_bin().read_bytes()
        if len(crudo) < 100_000 or crudo[0] != 0xE9:       # 0xE9: así empieza una imagen del ESP32
            return {"ok": False, "error": "El firmware compilado no se ve bien. Compílalo otra vez."}
        try:
            from nucleo import firma as F
            firma = F.firmar_firmware(crudo)             # el Pin 0.7.5+ no instala nada que no traiga firma válida
        except Exception as e:
            log.warning("Pin: no pude firmar el firmware (%s)", e)
            return {"ok": False, "error": "No pude firmar el firmware del Pin en esta compu"}
        fid = uuid.uuid4().hex[:10]
        self._fw_servir = {"id": fid, "datos": crudo, "t": time.time()}
        self._actualizar = {"id": fid, "sha256": hashlib.sha256(crudo).hexdigest(), "n": len(crudo),
                            "firma": firma, "t": time.time()}
        self._poner()
        log.info("Pin: le mando el firmware nuevo (%d KB, %s)", len(crudo) // 1024, self.fw_placa)
        return {"ok": True, "mensaje": "Listo, tu Pin se está actualizando. Tarda como un minuto y se reinicia solo."}

    def texto_del_cel(self, texto, desde="", fuera=False, progreso=False, contexto=None):
        """Lo que escribes en el chat de la app (o dictas con el Atajo). Si el chat de la app va con su propio modo
        (privado, sin filtros u Ónix, aparte de tus compus), ese modo vale para todo lo de esta orden, también aquí
        en la nube antes de pasársela a tu compu (8 dic 2026)."""
        PV = OL_privado()
        with PV.en_hilo(PV.modo_del_chat(getattr(self, "cfg", None)) if desde == "app" else None):
            return self._texto_del_cel(texto, desde, fuera, progreso, contexto)

    def _texto_del_cel(self, texto, desde="", fuera=False, progreso=False, contexto=None):
        """El Atajo con dictado del iPhone: ya trae el texto. En la nube, si tu PC está prendida, se lo pasa a ella.
        desde="nube": lo manda otra Ónix (en_tu_compu), no tú: no contesta permisos, y con fuera=True la orden nació
        de algo que leyó de fuera (un correo, una página): aquí también cuenta como de fuera (si no, se «lavaba»).
        progreso=True (chat de la app): si tarda, regresa «[[orden:ID]]» y la app pregunta cómo va en
        progreso_orden; en la nube se recuerda qué compu la tiene, para preguntarle a ella.
        contexto: lo último que se platicó en tu nube (lo manda ella al pasarle la orden a tu compu). Al prender la Mac
        a media plática, la Mac no sabía de qué hablaban: «va» salía «No tenía nada esperando tu respuesta» (1 dic 2026)."""
        texto = (texto or "").strip()
        privado = OL_privado().no_guardar()      # privado o sin filtros: la plática no pasa de una compu a otra
        if contexto and not privado and not os.environ.get("ONIX_NUBE") and texto != BORRAR_PLATICA:
            self._recibir_contexto(contexto)
        OL_privado().anotar(texto)
        if texto == BORRAR_PLATICA:              # le diste Borrar en el chat de la app: plática nueva aquí y en tu PC
            self._archivo_pendiente = None
            self._borrado_en = time.time()       # lo de antes ya no se pasa de una compu a otra
            self._relevadas = []
            self.cerebro._contexto_otra = None
            try:
                j = getattr(self.cerebro, "jarvis", None)
                if j:
                    j._borrar = True
            except Exception:
                pass
        elif _muy_corto(texto):
            log.info("iPhone: llegó el dictado vacío (%r)", texto[:20])
            return "No te oí bien, intenta otra vez."
        ip = self._pc_por_tailscale()
        if ip and texto in OL.ORDENES:           # borrar memoria: también aquí en la nube, no solo en tu PC
            try:
                OL.aplicar(self.cerebro, texto)
            except Exception as e:
                log.warning("Borrar memoria en la nube: %s", e)
        if ip:
            compu = getattr(self, "_pc_actual", None)
            try:
                import urllib.request
                req = urllib.request.Request(f"http://{ip}:{_TUN.puerto(ip, self.puerto)}/cel/texto", method="POST",
                                             data=json.dumps({"texto": texto, "desde": desde, "fuera": bool(fuera),
                                                              "contexto": [] if texto == BORRAR_PLATICA or privado
                                                              else self._contexto_para_otra(),
                                                              **({"progreso": True} if progreso else {})}).encode("utf-8"),
                                             headers={"X-Onix-Token": self.token or "", "Content-Type": "application/json"})
                with NS.abrir(req, timeout=58) as r:      # solo por Tailscale: lleva la llave de la casa
                    log.info("iPhone: se lo pasé a tu PC (%s)", ip)
                    resp = r.read().decode("utf-8", "ignore")
                m = re.search(r"\[\[orden:([0-9a-f]{6,24})\]\]", resp)
                if m:                                   # la burbuja del chat le preguntará a esa misma compu
                    self._orden_en = {**{k: v for k, v in list(getattr(self, "_orden_en", {}).items())[-30:]},
                                      m.group(1): {"ip": ip, "compu": compu}}
                if texto != BORRAR_PLATICA and not privado:     # por si tu compu se apaga a media plática
                    self._relevar("tú", texto)
                    self._relevar("Ónix", re.sub(r"\[\[orden:[0-9a-f]{6,24}\]\]", "", resp))
                return resp
            except Exception as e:
                log.warning("iPhone: no pude pasarle la orden a tu PC (%s), la hago aquí", e)
        log.info("iPhone (dictado): %s", "(modo privado, no se anota)" if privado else texto[:120])
        if desde == "app":                          # la foto que mandaste antes sin escribir nada
            texto = self.con_archivo_pendiente(texto)
        if desde == "nube":                         # te lo pasó tu nube: no es tu voz, no cuenta como tu «sí»
            j = getattr(self.cerebro, "jarvis", None)
            if j:
                j._proximo_de_nube = True
                if fuera:
                    j._proximo_fuera = True
        if os.environ.get("ONIX_NUBE") and texto != BORRAR_PLATICA and not privado:
            self._contexto_relevado()               # lo que platicaste con tu compu antes de que se apagara
        return _orden_cel(self.cerebro, texto, desde, progreso=progreso and desde == "app")

    def progreso_orden(self, datos):
        """App › chat: cómo va la orden {"id", "desde"} (o {"accion": "detener"}). En la nube se le pregunta a la
        compu que la está haciendo (la que contestó «[[orden:ID]]»); si no la conoce, a la que atiende ahora."""
        import os
        datos = datos if isinstance(datos, dict) else {}
        oid = re.sub(r"[^0-9a-f]", "", str(datos.get("id") or ""))[:24]
        try:
            desde = max(0, int(datos.get("desde") or 0))
        except (TypeError, ValueError):
            desde = 0
        accion = "detener" if datos.get("accion") == "detener" else ""
        if not oid:
            return {"ok": False, "error": "Falta el id de la orden"}
        f = getattr(self.cerebro, "progreso_orden", None)
        aqui = (lambda: f(oid, desde, accion)) if f else (
            lambda: {"ok": False, "error": "Esta Ónix no sabe decir cómo va (actualízala)"})
        en = None
        if os.environ.get("ONIX_NUBE"):
            en = getattr(self, "_orden_en", {}).get(oid)
            if not en:
                # la orden no se le pasó a ninguna compu: la está haciendo esta nube. Se le pregunta aquí primero
                # (antes iba a la compu que acababa de prender, que no la conoce, en cada vuelta)
                r = aqui()
                if isinstance(r, dict) and r.get("ok"):
                    return r
            ip_ahora = self._pc_por_tailscale()           # ¿quién atiende ahora? (para saber si se cortó)
            ip = (en.get("ip") if isinstance(en, dict) else en) if en else ip_ahora
            # si la compu que la tenía ya no es la que atiende, se le da poquito tiempo: puede seguir prendida (la Mac
            # cuando prendes tu PC), pero si se apagó no se espera 8 s en cada vuelta
            espera = 3 if en and self._orden_cortada(en) else 8
            if ip:
                try:
                    r = self._a_la_pc(ip, "POST", "/cel/orden/progreso", {"id": oid, "desde": desde, "accion": accion},
                                      espera=espera)
                    if isinstance(r, dict) and r.get("ok"):
                        if r.get("fin") and r.get("respuesta") and oid not in getattr(self, "_relevadas_fin", ()):
                            self._relevadas_fin = (list(getattr(self, "_relevadas_fin", ()))[-30:] + [oid])
                            self._relevar("Ónix", str(r.get("respuesta")))
                        return r
                except Exception as e:
                    log.debug("Progreso de la orden en tu compu: %s", e)
            if not en:
                return r if isinstance(r, dict) else {"ok": False, "error": "No conozco esa orden"}
        r = aqui()
        if en and not (isinstance(r, dict) and r.get("ok")) and self._orden_cortada(en):
            # la orden la tenía una compu que se apagó (o ya atiende otra): antes la app esperaba 2 min con
            # «Esperando a que Ónix regrese» y luego «Ya no supe cómo terminó» (1 dic 2026)
            log.info("Orden %s: la compu que la tenía ya no está", oid)
            return {"ok": False, "cortada": True,
                    "error": "Se cortó: la compu que lo estaba haciendo se apagó o ya te atiende otra."}
        return r

    def _orden_cortada(self, en):
        """¿La compu que tenía la orden (en: {"ip", "compu"}) ya no es la que atiende? Solo si de verdad cambió o no
        hay ninguna: un corte de red de un segundo con la misma compu prendida no cuenta."""
        compu = en.get("compu") if isinstance(en, dict) else None
        ahora = getattr(self, "_pc_actual", None)
        if not ahora:
            return True                                   # ninguna compu prendida: se apagó la que la tenía
        return bool(compu) and compu != ahora

    # ------------------------------------------------------------ la plática al cambiar de compu
    def _contexto_para_otra(self, minutos=15, maximo=12):
        """Lo último que se platicó aquí (en la nube), para mandarlo con la orden a tu compu."""
        try:
            from nucleo import platica as PL
            try:
                from nucleo import jarvis as J
                herr = J._LEEN_DE_FUERA
            except Exception:
                herr = ()
            borrado = getattr(self, "_borrado_en", 0)
            return [x for x in PL.para_otra_compu(minutos, maximo, herr) if x["t"] > borrado]
        except Exception as e:
            log.debug("contexto para tu compu: %s", e)
            return []

    def _recibir_contexto(self, contexto, de="tu nube"):
        """En tu compu: la plática que mandó la nube y que aquí todavía no está; el cerebro la ve una vez (lo que ya
        vio con una orden anterior no se le vuelve a poner)."""
        try:
            from nucleo import platica as PL
            borrado = getattr(self, "_borrado_en", 0)
            visto = getattr(self, "_contexto_visto", set())
            filas = [x for x in PL.de_otra_compu(contexto)
                     if x["t"] > borrado and (x["quien"], x["texto"], round(x["t"])) not in visto]
        except Exception as e:
            log.debug("contexto de %s: %s", de, e)
            return
        if filas:
            self._contexto_visto = set(list(visto)[-200:]) | {(x["quien"], x["texto"], round(x["t"])) for x in filas}
            self.cerebro._contexto_otra = {"filas": filas, "t": time.time(), "de": de,
                                           "fuera": any(x.get("fuera") for x in filas)}
            log.info("Llegó la plática de %s (%d mensajes que aquí no estaban)", de, len(filas))

    def _relevar(self, quien, texto):
        """En la nube: lo que platicaste con tu compu a través de ella (tu orden y lo que contestó), unos minutos, por si
        tu compu se apaga a media plática y la nube tiene que seguir."""
        texto = " ".join((texto or "").split())
        if not texto:
            return
        ahora = time.time()
        self._relevadas = [x for x in getattr(self, "_relevadas", []) if ahora - x["t"] < 15 * 60][-11:] + [
            # lo que contestó tu compu pudo traer texto de un correo o una página (eso solo lo sabe ella): de fuera
            {"t": ahora, "quien": quien, "texto": texto[:600], **({"fuera": True} if quien == "Ónix" else {})}]

    def _contexto_relevado(self):
        """En la nube, antes de atender aquí una orden: lo que platicaste con tu compu (si ya no está) para el cerebro."""
        filas = getattr(self, "_relevadas", None)
        if filas:
            self._recibir_contexto(filas, de="tu compu")

    def archivo_del_cel(self, datos, nombre="", tipo="", nota=""):
        """Una foto o archivo que mandaste con el + del chat de la app. Se guarda en Escritorio\\Ónix y,
        si le escribiste algo («¿qué dice?», «imprímelo»), lo hace con ese archivo. En la nube,
        si tu PC está prendida, se lo pasa a ella."""
        import mimetypes
        import urllib.parse
        if not datos:
            return "El archivo llegó vacío, intenta otra vez."
        if len(datos) > 50 * 1048576:
            return "Pesa más de 50 MB. Pásamelo por Drive o mándame la liga."
        nota = (nota or "").strip()
        ip = self._pc_por_tailscale()
        if ip:
            try:
                import urllib.request
                req = urllib.request.Request(
                    f"http://{ip}:{_TUN.puerto(ip, self.puerto)}/cel/archivo?nombre={urllib.parse.quote(nombre)}&nota={urllib.parse.quote(nota)}",
                    data=datos, method="POST",
                    headers={"X-Onix-Token": self.token or "", "Content-Type": tipo or "application/octet-stream"})
                with NS.abrir(req, timeout=170) as r:     # solo por Tailscale: lleva la llave de la casa
                    log.info("App: le pasé el archivo a tu PC (%s)", ip)
                    return r.read().decode("utf-8", "ignore")
            except Exception as e:
                log.warning("App: no pude pasarle el archivo a tu PC (%s), lo guardo aquí", e)
        from nucleo import acciones as A
        p = Path(str(nombre or "").replace("\\", "/")).name          # solo el nombre, nunca una ruta
        ext = Path(p).suffix.lower()
        if not re.fullmatch(r"\.[a-z0-9]{1,8}", ext):
            ext = mimetypes.guess_extension((tipo or "").split(";")[0].strip()) or ""
        base = A.nombre_archivo(Path(p).stem) or f"archivo {time.strftime('%H.%M')}"
        carpeta = A.carpeta_recibidos()
        ruta, n = carpeta / f"{base}{ext}", 2
        while ruta.exists():                                          # nunca pisa uno que ya tengas
            ruta, n = carpeta / f"{base} ({n}){ext}", n + 1
        ruta.write_bytes(datos)
        log.info("App: recibí %s (%.1f MB)", ruta.name, len(datos) / 1048576)
        if nota:
            orden = f"{nota} (el archivo que te acabo de mandar desde la app ya está guardado en: {ruta})"
            return _orden_cel(self.cerebro, orden, "app")
        # sin mensaje: se queda pendiente y el siguiente mensaje del chat lo trae (antes mandabas la foto, luego
        # «léelo» y Ónix contestaba «no me llegó ninguna foto»)
        self._archivo_pendiente = (str(ruta), time.time())
        es_foto = ext in (".jpg", ".jpeg", ".png", ".heic", ".webp", ".gif")
        return ("Ya tengo la foto. Dime qué hago con ella, por ejemplo «¿qué dice?» o «resuélvelo»." if es_foto else
                f"Ya tengo «{ruta.name}». Dime qué hago con él, por ejemplo «¿qué dice?» o «imprímelo».")

    def con_archivo_pendiente(self, texto, ahora=None):
        """El mensaje del chat con el archivo que mandaste justo antes sin escribir nada (dentro de 15 minutos): una
        sola vez, luego se olvida."""
        ruta, t = getattr(self, "_archivo_pendiente", None) or ("", 0.0)
        ahora = time.time() if ahora is None else ahora
        if not ruta or ahora - t > ARCHIVO_PENDIENTE_SEG or not texto or texto in OL.ORDENES or texto == BORRAR_PLATICA:
            if texto == BORRAR_PLATICA or (ruta and ahora - t > ARCHIVO_PENDIENTE_SEG):
                self._archivo_pendiente = None
            return texto
        self._archivo_pendiente = None
        return f"{texto} (el archivo que te acabo de mandar desde la app ya está guardado en: {ruta})"

    def grabacion_del_cel(self, datos, tipo="", nombre="", trabajo="", aqui=False):
        """Una clase grabada con el Atajo del iPhone: la resume igual que las del Pin (Whisper, resumen, Word y
        preguntas). Si tu PC está prendida la hace ella (con la tarjeta de video es mucho más rápido)."""
        from nucleo import trabajos_cel as TC
        trabajo = trabajo if TC.valido(trabajo) else ""
        if not aqui and self._resumir_fuera():         # en tu PC: la resume tu Mac o la nube, no esta compu
            from nucleo import nube_grabaciones as NG
            tid = NG.mandar_a_resumir(datos, tipo, nombre or "Grabación")
            if tid:
                return "Ya la mandé a resumir a la nube (la hace tu Mac si está prendida). Te sale en Grabaciones de la app."
            log.warning("Grabación: no pude mandarla a la nube, la resumo en esta compu")
        if not trabajo:                                # llegó por el Atajo (no por la app): su barra también sale en la app
            import secrets
            trabajo = secrets.token_hex(6)
            TC.reportar(trabajo, "recibido", 30, nombre=nombre or "Grabación del iPhone", creado=time.time(), origen="atajo")
        if len(datos) < 20000:
            TC.reportar(trabajo, "error", 0, error="La grabación llegó vacía")
            return "La grabación llegó vacía, intenta otra vez."
        ip = self._compu_para_grabaciones()
        if ip:
            try:
                import urllib.parse
                import urllib.request
                req = urllib.request.Request(f"http://{ip}:{_TUN.puerto(ip, self.puerto)}/cel/grabacion?nombre={urllib.parse.quote(nombre)}"
                                             + (f"&trabajo={trabajo}" if trabajo else ""),
                                             data=datos, method="POST",
                                             headers={"X-Onix-Token": self.token or "", "Content-Type": tipo or "audio/mp4"})
                with NS.abrir(req, timeout=300) as r:     # solo por Tailscale: lleva la llave de la casa
                    log.info("iPhone: le pasé la grabación a la compu (%s)", ip)
                    return r.read().decode("utf-8", "ignore")
            except Exception as e:
                log.warning("iPhone: no pude pasarle la grabación a tu PC (%s), la resumo aquí", e)
        ext = _ext_audio(tipo)
        ruta = Path.home() / ".onix" / "tmp" / f"clase-{uuid.uuid4().hex[:8]}{ext}"
        try:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_bytes(datos)
            from nucleo.voz import decodificar_audio
            audio = (np.clip(decodificar_audio(ruta), -1, 1) * 32767).astype(np.int16)
        except Exception as e:
            log.warning("iPhone, grabación: %s", e)
            TC.reportar(trabajo, "error", 0, error="No pude abrir el audio, puede que el archivo esté dañado", reintentar=False)
            return "No pude abrir la grabación del iPhone."
        finally:
            try:
                ruta.unlink()
            except OSError:
                pass
        log.info("iPhone: grabación de %.0f min (%s)", len(audio) / 16000 / 60, nombre or "sin nombre")
        return self.recibir_grabacion(audio.tobytes(), nombre or "Clase grabada en el iPhone", origen="cel", trabajo=trabajo)

    def orden_del_cel(self, datos, tipo=""):
        """Audio del iPhone (m4a, wav, lo que mande el Atajo): lo pasa a texto, hace la orden y regresa lo que Ónix
        contestó. En la nube, si tu PC está prendida, se lo pasa a ella por Tailscale para que la haga allá."""
        if len(datos) < 2000:
            return "No te oí, intenta otra vez."
        ip = self._pc_por_tailscale()
        if ip:
            try:
                import urllib.request
                req = urllib.request.Request(f"http://{ip}:{_TUN.puerto(ip, self.puerto)}/cel/voz", data=datos, method="POST",
                                             headers={"X-Onix-Token": self.token or "", "Content-Type": tipo or "audio/mp4"})
                with NS.abrir(req, timeout=58) as r:      # solo por Tailscale: lleva la llave de la casa
                    log.info("iPhone: se lo pasé a tu PC (%s)", ip)
                    return r.read().decode("utf-8", "ignore")
            except Exception as e:
                log.warning("iPhone: no pude pasarle la orden a tu PC (%s), la hago aquí", e)
        ext = _ext_audio(tipo)
        ruta = Path.home() / ".onix" / "tmp" / f"cel-{uuid.uuid4().hex[:8]}{ext}"
        try:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_bytes(datos)
            from nucleo.voz import decodificar_audio
            audio = (np.clip(decodificar_audio(ruta), -1, 1) * 32767).astype(np.int16)
        except Exception as e:
            log.warning("iPhone, audio: %s", e)
            return "No pude abrir el audio del iPhone."
        finally:
            try:
                ruta.unlink()
            except OSError:
                pass
        if len(audio) < 16000 * 0.4:
            return "No te oí, intenta otra vez."
        audio = _subir_volumen(audio)
        t0 = time.time()
        oido = self.cerebro.oido
        if oido is not None:
            texto = oido.transcribir(audio)
        else:
            from nucleo.voz import transcribir_sin_oido
            texto = transcribir_sin_oido(audio, self.cerebro.cfg)
        texto = (texto or "").strip()
        OL_privado().anotar(texto)
        log.info("iPhone (%.1f s, Whisper %.1f s): %s", len(audio) / 16000, time.time() - t0, texto[:120])
        if _muy_corto(texto):
            return "No te oí bien, intenta otra vez."
        return self.cerebro.orden_del_cel(texto)

    def _quiza_nombre(self, audio):
        """Filtro barato antes de Whisper: Vosk (que ya está cargado para el micro de la compu) revisa el pedazo en
        unos milisegundos. El Pin manda cualquier ruido que parezca voz, cada pocos segundos, y Whisper tardaba
        ~0.7 s con la compu al tope en cada uno, casi siempre para nada. Vosk es generoso con el nombre (acepta
        parecidos); si ni así lo oye, no se gasta Whisper. Ante cualquier duda, deja pasar."""
        oido = self.cerebro.oido
        modelo = getattr(oido, "_vosk", None) if oido is not None else None
        if modelo is None or self.cerebro.cfg.get("pin_filtro_vosk") is False:
            return True
        try:
            from vosk import KaldiRecognizer
            rec = KaldiRecognizer(modelo, 16000)
            rec.AcceptWaveform(np.asarray(audio).astype("<i2").tobytes())
            texto = json.loads(rec.FinalResult()).get("text", "")
        except Exception as e:
            log.debug("Pin, filtro Vosk: %s", e)
            return True
        if texto and oido._es_nombre(texto):
            return True
        self._ahorrados = getattr(self, "_ahorrados", 0) + 1
        if self._ahorrados % 25 == 1:
            log.info("Pin manos libres: Vosk no oyó el nombre, no lo paso a Whisper (%s veces): %s",
                     self._ahorrados, texto[:60] or "(nada)")
        return False

    def _voz_libre(self, audio, viendo):
        oido = self.cerebro.oido
        if time.time() > getattr(self, "ventana_hasta", 0) and not self._quiza_nombre(audio):
            return ""                                  # fuera de la plática y sin nada parecido a «Ónix»
        try:
            if oido is not None:
                texto = oido.transcribir(audio)
            else:
                from nucleo.voz import transcribir_sin_oido
                texto = transcribir_sin_oido(audio, self.cerebro.cfg)
        except Exception as e:
            log.debug("Pin manos libres: %s", e)
            return ""
        OL_privado().anotar(texto)
        if not texto:
            return ""
        dijo, resto = self._con_nombre(texto, estricto=True)
        if dijo:
            # «Ónix» tiene que ir en las primeras 3 palabras; si sale a media frase es plática de otros (antes se
            # colaba: «y yo me mando un favor, onix, ...» lo despertaba)
            pos = next((i for i, p in enumerate(texto.split()) if self._con_nombre(p, estricto=True)[0]), None)
            if pos is None or pos > 2:
                dijo, resto = False, texto
            else:
                from nucleo.voz import parece_ingles
                if parece_ingles(resto):               # «onix, boom boom we've got two»: un juego o un video de fondo
                    log.info("Pin manos libres: lo que sigue del nombre es inglés de fondo, lo ignoro: %s", texto[:80])
                    return ""
                # «ponix ponix», «onix onix»: nada más el nombre repetido
                while resto and self._con_nombre(resto)[0] and len(resto.split()) - len(self._con_nombre(resto)[1].split()) == 1:
                    resto = self._con_nombre(resto)[1]
                if len(resto.strip(" .,!?¡¿").replace(" ", "")) <= 2:
                    resto = ""
        ahora = time.time()
        if not dijo and ahora > getattr(self, "ventana_hasta", 0):
            log.debug("Pin manos libres, sin nombre: %s", texto[:80])
            return ""                                  # no le hablaban a Ónix: ni caras ni nada
        log.info("Pin manos libres: %s", texto[:120])
        self.ultimo_uso = ahora
        self.cerebro._pin_t = ahora
        orden = resto if dijo else texto
        if not orden:                                  # nada más «Ónix»: te escucha 8 s sin repetir el nombre
            self.ventana_hasta = ahora + 8
            self._poner(ojos="escuchando", texto="Te escucho")
            return texto
        # para seguir platicando sin decir «Ónix» otra vez: con el nombre se abre la plática; lo que entra SIN nombre
        # la cierra (salvo que Ónix te haya preguntado algo). Antes cada frase la volvía a abrir y la plática de
        # otros en el cuarto («otro vamos a probar…», «tu la tu la tu») se iba a Claude una tras otra
        if dijo or getattr(self.cerebro, "_pregunto", False):
            self.ventana_hasta = ahora + 10
        else:
            self.ventana_hasta = 0
        self._poner(ojos="pensando", audio=None)
        try:
            que = self._que_ve(viendo)
            if que:
                self._anotar_lo_que_ve(viendo, que)
        except Exception as e:
            log.debug("platica: %s", e)
        self._pregunta_nueva(orden)
        self.cerebro.a_la_orden(orden, "voz")
        return texto

    # ------------------------------------------------------------ servidor
    def run(self):
        puente = self
        threading.Thread(target=self._bucle_walkie, daemon=True, name="walkie").start()
        threading.Thread(target=self._bucle_descubrir, daemon=True, name="pin-descubrir").start()
        if not self.segunda:                         # el túnel del Pin lo lleva tu PC principal
            threading.Thread(target=self._bucle_nube_pc, daemon=True, name="pin-nube-pc").start()
        threading.Thread(target=self._bucle_auto_fw, daemon=True, name="pin-auto-fw").start()

        class Manejador(BaseHTTPRequestHandler):
            def do_POST(self):
                return self._seguro(self._do_POST)

            def do_GET(self):
                return self._seguro(self._do_GET)


            timeout = 60                       # un cliente que manda la petición a cuentagotas (slowloris) se corta solo

            def send_response(self, *a, **k):
                self._respondio = True
                return super().send_response(*a, **k)

            def _largo(self, tope=2_000_000, cortar=False):
                """Content-Length validado: basura o negativo -> 400; más grande que el tope -> 413 (o se corta al tope si
                cortar: se acepta por compatibilidad; antes se leía a medias y el cuerpo llegaba cortado)."""
                crudo = self.headers.get("Content-Length")
                if crudo in (None, ""):
                    return 0
                try:
                    n = int(str(crudo).strip())
                except ValueError:
                    raise _PeticionMala(400, "Content-Length inválido")
                if n < 0:
                    raise _PeticionMala(400, "Content-Length inválido")
                if n > tope:                       # más grande que lo que acepta esa ruta: 413 ya, sin esperar
                    raise _PeticionMala(413, "Demasiado grande")
                return n

            def _seguro(self, fn):
                """Corre el manejador: nada que mande un cliente deja una traza, una conexión colgada o un 500 sin cuerpo."""
                self._respondio = False
                try:
                    return fn()
                except _PeticionMala as e:
                    self._error_limpio(e.codigo, e.texto)
                except (BrokenPipeError, ConnectionResetError, TimeoutError):
                    self.close_connection = True
                except Exception as e:
                    log.warning("Petición %s %s: %s", self.command, str(self.path or "").split("?")[0][:80], e.__class__.__name__,
                                exc_info=True)
                    self._error_limpio(500, "Error interno")

            def _error_limpio(self, codigo, texto):
                self.close_connection = True
                if getattr(self, "_respondio", False):
                    return
                try:
                    datos = json.dumps({"error": texto}, ensure_ascii=False).encode("utf-8")
                    self.send_response(codigo)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(datos)))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(datos)
                except OSError:
                    pass

            def _quien(self):
                # X-Forwarded-For solo cuenta si viene de un proxy local; si no, cualquiera lo inventaría para saltarse el bloqueo
                ip = self.client_address[0]
                if ip in ("127.0.0.1", "::1"):
                    return (self.headers.get("X-Forwarded-For") or "").split(",")[0].strip() or ip
                return ip

            def _negar(self, codigo, texto):
                # el Atajo del iPhone no marca error con 401/429: sin texto se queda en blanco y no sabes qué pasó
                cuerpo = texto.encode("utf-8") if self.path.startswith("/cel/") else b""
                self.send_response(codigo)
                if cuerpo:
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                    self.send_header("Content-Length", str(len(cuerpo)))
                return cuerpo

            def _local(self):
                """La dirección de esta máquina por la que entró (10.77.0.1 si llegó por el túnel del Pin)."""
                try:
                    return self.connection.getsockname()[0]
                except (OSError, AttributeError, IndexError):
                    return ""

            def _del_tunel(self):
                return PN.es_del_tunel(self.client_address[0], self._local())

            def _fallo_token(self, quien, ahora, texto):
                with _candado_fallos:
                    lista = [x for x in _fallos.get(quien, []) if ahora - x < 600] + [ahora]
                    _fallos[quien] = lista
                    if len(lista) >= 5:                # 5 tokens malos en 10 min: 30 min fuera
                        _bloqueados[quien] = ahora + 1800
                        _fallos.pop(quien, None)
                        log.warning("Puente: bloqueé %s 30 min por tokens equivocados", quien)
                    if len(_fallos) > 500:             # que no crezca sin fin
                        _fallos.clear()
                time.sleep(1)                          # cada intento malo cuesta un segundo
                cuerpo = self._negar(401, texto)
                self.end_headers()
                self.wfile.write(cuerpo)

            def _ok_tunel(self):
                """Lo que llega por el túnel de la nube (10.77.0.0/24): solo /pin/*, solo con la nube del Pin prendida en
                Ajustes, y solo con LA llave del túnel de ese Pin desde SU IP (la de otro Pin o el token de la casa no
                sirven). Nunca tiene los poderes de la app ni del Atajo."""
                from urllib.parse import parse_qs, urlparse
                self._es_app = False
                ip, ahora = self.client_address[0], time.time()
                ruta = self.path.split("?")[0]
                with _candado_fallos:
                    hasta = _bloqueados.get(ip, 0)
                if hasta > ahora:
                    self.send_response(429)
                    self.send_header("Retry-After", str(int(hasta - ahora) + 1))
                    self.end_headers()
                    return False
                if not PN.ruta_del_pin(self.path):
                    log.warning("Túnel del Pin: %s pidió %s (solo se permite /pin/*)", ip, ruta[:60])
                    self._json({"ok": False, "error": "Por aquí solo entra el Pin"}, 403)
                    return False
                if not puente._nube_del_pin():
                    self._json({"ok": False, "error": "La nube del Pin está apagada en Ajustes"}, 403)
                    return False
                t = self.headers.get("X-Onix-Token") or ""
                if not t and ruta.startswith(("/pin/audio", "/pin/imagen", "/pin/walkie/audio")):
                    t = (parse_qs(urlparse(self.path).query).get("t") or [""])[0]
                pin = PN.tunel().autorizar(ip, t)
                if not pin:
                    log.warning("Túnel del Pin: llave equivocada de %s en %s", ip, ruta[:60])
                    self._fallo_token(ip, ahora, "")
                    return False
                puente.conectado = puente.visto_tunel = time.time()   # el Pin está «conectado a tu nube»
                return True

            def _ok_firma(self, quien, ahora):
                """True / False si la petición trae firma del Pin (buena / mala); None si no trae (petición vieja)."""
                import io
                from urllib.parse import parse_qs, urlparse
                ruta = self.path.split("?")[0]
                f = self.headers.get("X-Onix-Firma")
                if f:
                    cuerpo = b""
                    nonce = self.headers.get("X-Onix-Nonce") or ""
                    # recién prendido el Pin no sabe la hora: solo se le acepta así en GET /pin/estado (de ahí la toma),
                    # y ese nonce queda guardado en disco. Antes valía en todo /pin/* y una petición de voz copiada se
                    # podía reenviar pasados 10 min o después de un reinicio (auditoría de dic 2026)
                    sin_hora_ok = self.command == "GET" and ruta == "/pin/estado"
                    if self.command in ("POST", "PUT"):
                        # el cuerpo se lee antes de saber si la firma es buena: 1 MB como tope, y solo las rutas de
                        # audio del Pin (voz, grabación, walkie) con una firma completa y en hora llegan a 64 MB
                        completa, _ = PF.cabeceras_bien(self.headers.get("X-Onix-Pin"), self.headers.get("X-Onix-Ts"),
                                                        nonce, f, sin_hora_ok)
                        de_audio = ruta.startswith(("/pin/voz", "/pin/grabacion", "/pin/walkie/mandar"))
                        largo = self._largo(64_000_000 if completa and de_audio else 1_000_000)
                        cuerpo = self.rfile.read(largo)
                        self.rfile = io.BytesIO(cuerpo)      # lo que sigue lo vuelve a leer como si nada
                    k, por_que = PF.revisar(puente.token, self.command, self.path, self.headers.get("X-Onix-Pin"),
                                            self.headers.get("X-Onix-Ts"), nonce, f, cuerpo, sin_hora_ok=sin_hora_ok)
                elif ruta.startswith(("/pin/audio", "/pin/imagen", "/pin/walkie/audio")) and \
                        ((parse_qs(urlparse(self.path).query).get("t") or [""])[0]).startswith("s1."):
                    t = (parse_qs(urlparse(self.path).query).get("t") or [""])[0]
                    nonce = t.split(".")[3] if t.count(".") == 4 else ""
                    k, por_que = PF.revisar_query(puente.token, self.command, ruta, t)
                else:
                    return None
                if not k:
                    log.warning("Puente: firma del Pin rechazada de %s en %s (%s)", quien, ruta[:60], por_que)
                    self._fallo_token(quien, ahora, "")
                    return False
                self._es_app = False
                self._firma_r = (k, nonce)
                if time.time() - puente.conectado > 120:
                    log.info("Pin: se conectó aquí desde %s (peticiones firmadas)", quien)
                puente.conectado = time.time()
                return True

            def _ok_token(self):
                import hmac
                from urllib.parse import parse_qs, urlparse
                if self._del_tunel():                      # el Pin por el túnel de la nube: sus propias reglas
                    return self._ok_tunel()
                quien, ahora = self._quien(), time.time()
                with _candado_fallos:
                    hasta = _bloqueados.get(quien, 0)
                if hasta > ahora:                          # se equivocó de token muchas veces: ni lo revisamos
                    cuerpo = self._negar(429, f"Ónix bloqueó este dispositivo {int((hasta - ahora) // 60) + 1} min por tokens equivocados.")
                    self.send_header("Retry-After", str(int(hasta - ahora) + 1))
                    self.end_headers()
                    self.wfile.write(cuerpo)
                    return False
                self._firma_r = None
                if self.path.startswith("/pin/"):          # el Pin 0.7.7+: peticiones firmadas (nucleo/pin_firma.py)
                    r = self._ok_firma(quien, ahora)
                    if r is not None:
                        return r
                    if PF.ya_firma():                      # ya firmó antes: el token de la casa en claro ya no sirve aquí
                        log.warning("Puente: %s pidió %s con el token de la casa; el Pin ya firma", quien,
                                    self.path.split("?")[0])
                        self._fallo_token(quien, ahora, "")
                        return False
                t = self.headers.get("X-Onix-Token") or ""
                if not t and self.path.startswith(("/pin/audio", "/pin/imagen", "/pin/walkie/audio")):   # el Pin baja audio e imágenes así
                    t = (parse_qs(urlparse(self.path).query).get("t") or [""])[0]
                app = puente.token_app()
                self._es_app = bool(self.path.startswith("/cel/") and app and _igual(
                    self.headers.get("Authorization") or "", "Bearer " + app))   # la app (por el panel de la nube)
                valido = self._es_app or bool(puente.token and _igual(t, puente.token))
                if valido and self.path.startswith("/cel/") and not _de_confianza(self.client_address[0]):
                    # darle órdenes a Ónix (/cel/*) solo por Tailscale o desde la misma PC: el token del Pin viaja sin
                    # cifrar por el Wi-Fi y alguien en la misma red (un hotel) lo podría copiar
                    log.warning("Puente: %s pidió %s desde fuera de Tailscale", self._quien(), self.path.split("?")[0])
                    self._json({"ok": False, "error": "Eso solo entra por Tailscale"}, 403)
                    return False
                if valido and not self._es_app and self.client_address[0] in _NUBE_IPS and self.path.startswith("/cel/"):
                    self._es_app = True                    # la Ónix de la nube pasándole a tu PC lo de la app
                if not valido:                             # sin token puesto no entra nadie (nunca abierto)
                    log.warning("Puente: token equivocado de %s en %s (%s)", quien, self.path.split("?")[0],
                                "trae X-Onix-Token" if self.headers.get("X-Onix-Token") else "sin X-Onix-Token")
                    self._fallo_token(quien, ahora, "Token equivocado: revisa el encabezado X-Onix-Token del Atajo.")
                    return False
                if self.path.startswith("/pin/"):             # solo el Pin cuenta como "el Pin está cerca"
                    if time.time() - puente.conectado > 120:    # para saber en el log con qué compu está el Pin
                        log.info("Pin: se conectó aquí desde %s", quien)
                    puente.conectado = time.time()
                return True

            def _json(self, obj, codigo=200):
                cuerpo = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(codigo)
                fr = getattr(self, "_firma_r", None)
                if fr:                                     # el Pin revisa que esto lo contestó tu PC de verdad
                    self.send_header("X-Onix-Firma-R", PF.firma_respuesta(fr[0], fr[1], cuerpo))
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(cuerpo)))
                self.end_headers()
                self.wfile.write(cuerpo)

            def _leer_rssi(self):
                try:
                    r = self.headers.get("X-Onix-Rssi")
                    if r:
                        puente.rssi = int(r)
                except ValueError:
                    pass
                try:                                       # batería del Pin (prototipo con divisor, o el AXP del M6.9)
                    b = self.headers.get("X-Onix-Bat")
                    if b is not None:
                        b = int(b)
                        puente.bateria = (max(0, min(100, b)), time.time()) if b >= 0 else None
                        puente.cargando = self.headers.get("X-Onix-Carga") == "1"
                except ValueError:
                    pass

            def _do_POST(self):
                if self.path.split("?")[0] == "/pin/vincular":   # un Pin nuevo con el código de la app (aún sin token)
                    largo = self._largo(2048, cortar=True)
                    try:
                        datos = _objeto(self.rfile.read(largo))
                    except ValueError:
                        datos = {}
                    r, codigo = puente.vincular_pin(self.client_address[0], datos if isinstance(datos, dict) else {},
                                                    local=self._local())
                    return self._json(r, codigo)
                if not self._ok_token():
                    return
                self._leer_rssi()
                if self.path.split("?")[0] == "/cel/tunel/respuesta":   # tu PC contestando por el túnel
                    if not os.environ.get("ONIX_NUBE") or not getattr(self, "_es_app", False):
                        return self._json({"error": "No existe"}, 404)
                    largo_t = self._largo(90_000_000, cortar=True)
                    try:
                        from nucleo import tunel_pc as TU
                        TU.respuesta(json.loads(self.rfile.read(largo_t) or b"{}"))
                    except ValueError:
                        return self._json({"ok": False}, 400)
                    return self._json({"ok": True})
                if self.path.split("?")[0] in ("/cel/pin/wg", "/cel/pin/registrar", "/cel/pin/rechazar", "/cel/pin/confirmar", "/cel/pin/alta"):
                    # el túnel del Pin en la nube: tu PC (por el servidor de la nube) o la app; nunca el token del Pin
                    if not getattr(self, "_es_app", False):
                        log.warning("Puente: %s pidió %s sin la llave de la app", self._quien(), self.path.split("?")[0])
                        return self._json({"ok": False, "error": "Eso solo se pide desde la app de Ónix"}, 403)
                    largo_j = self._largo(4096, cortar=True)
                    try:
                        j = _objeto(self.rfile.read(largo_j)) if largo_j else {}
                    except ValueError:
                        j = {}
                    j = j if isinstance(j, dict) else {}
                    if self.path.startswith("/cel/pin/wg"):
                        r, codigo = puente.registrar_en_nube(j)
                    elif self.path.startswith("/cel/pin/rechazar"):   # la app: «la huella no es la de mi Pin»
                        r, codigo = puente.rechazar_vinculo(j)
                    elif self.path.startswith("/cel/pin/confirmar"):  # la app: «sí, dice lo mismo»
                        r, codigo = puente.confirmar_vinculo(j)
                    elif self.path.startswith("/cel/pin/alta"):       # el Pin, por https, con el código de tu nube
                        r, codigo = puente.alta_por_codigo(j)
                    else:
                        r, codigo = puente.registrar_desde_cel(j)
                    return self._json(r, codigo)
                if self.path.split("?")[0] == "/pin/nube":     # el Pin en tu Wi-Fi pide lo de su túnel a la nube
                    largo_j = self._largo(2048, cortar=True)
                    try:
                        j = _objeto(self.rfile.read(largo_j)) if largo_j else {}
                    except ValueError:
                        j = {}
                    if self._del_tunel():
                        return self._json({"ok": False, "error": "Ya estás en el túnel"}, 400)
                    return self._json(puente.nube_para_pin(j if isinstance(j, dict) else {}))
                largo = self._largo(512 * 1048576)
                if largo > 16000 * 2 * 4 * 3600 + 1024:
                    return self._json({"texto": "Muy larga (más de 4 horas)"}, 413)
                datos = self.rfile.read(largo) if largo else b""
                if self.path.startswith("/cel/plantilla") and not getattr(self, "_es_app", False):
                    return self._json({"ok": False, "error": "Eso solo se cambia desde la app de Ónix"}, 403)
                if self.path.startswith("/cel/plantilla"):     # la nube: una plantilla que hiciste en la app
                    from nucleo import notas as NT
                    try:
                        j = _objeto(datos)
                        if j.get("borrar"):
                            NT.borrar_plantilla(j.get("clave", ""))
                        else:
                            NT.guardar_plantilla(j.get("clave", ""), j.get("nombre", ""), j.get("enfoque", ""),
                                                 **{k: j[k] for k in ("grupo", "descripcion", "secciones", "materias",
                                                                      "palabras", "estudio", "t", "tono", "largo", "estilo", "color", "titulos", "bloques", "aprendido", "fotos", "caratula", "renglones") if k in j})
                        return self._json({"ok": True})
                    except ValueError as e:
                        return self._json({"ok": False, "error": str(e)}, 400)
                if self.path.startswith(("/cel/ajustes", "/cel/firma", "/cel/reiniciar", "/cel/clave", "/cel/plantilla", "/cel/archivo",
                                         "/cel/pantalla", "/cel/sincro", "/cel/inicio", "/cel/vida", "/cel/actualizar_pc", "/cel/proyectos",
                                         "/cel/pulso", "/cel/tareas", "/cel/reflejo")) \
                        and not getattr(self, "_es_app", False):
                    # con el token del Pin o del Atajo no se cambian claves, firma ni ajustes: solo desde la app
                    log.warning("Puente: %s pidió %s sin la llave de la app", self._quien(), self.path.split("?")[0])
                    return self._json({"ok": False, "error": "Eso solo se cambia desde la app de Ónix"}, 403)
                if self.path.startswith("/cel/actualizar_pc"):
                    try:
                        cual = str(_objeto(datos).get("compu") or "")
                    except (ValueError, AttributeError):
                        cual = ""
                    return self._json(puente.actualizar_pc(cual))
                if self.path.startswith(("/cel/ajustes", "/cel/firma", "/cel/reiniciar", "/cel/clave")):
                    try:
                        cuerpo_j = _objeto(datos)
                    except ValueError:
                        return self._json({"ok": False, "error": "Datos raros"}, 400)
                    r, codigo = puente.cambio_del_cel(self.path.split("?")[0], cuerpo_j)
                    return self._json(r, codigo)
                if self.path.startswith("/cel/sincro"):        # la app: tu PC y tu nube (archivos, GitHub, actualizar)
                    try:
                        j = _objeto(datos)
                    except ValueError:
                        j = {}
                    try:
                        return self._json(puente.sincro(j if isinstance(j, dict) else {}))
                    except Exception as e:
                        log.exception("Tu PC y tu nube: %s", e)
                        return self._json({"ok": False, "texto": f"Algo falló ({e.__class__.__name__})"}, 500)
                if self.path.startswith(("/cel/pulso", "/cel/tareas")):   # la app › Pulso y Tareas automáticas
                    try:
                        j = _objeto(datos)
                    except ValueError:
                        j = {}
                    try:
                        fn = puente.pulso if self.path.startswith("/cel/pulso") else puente.tareas
                        return self._json(fn(j if isinstance(j, dict) else {}))
                    except Exception as e:
                        log.exception("Pulso / tareas: %s", e)
                        return self._json({"ok": False, "error": f"Algo falló ({e.__class__.__name__})"}, 500)
                if self.path.startswith("/cel/reflejo"):       # la app › Actividad y uso › Tu reflejo
                    try:
                        j = _objeto(datos)
                    except ValueError:
                        j = {}
                    try:
                        return self._json(puente.reflejo(j if isinstance(j, dict) else {}))
                    except Exception as e:
                        log.exception("Reflejo: %s", e)
                        return self._json({"ok": False, "error": f"Algo falló ({e.__class__.__name__})"}, 500)
                if self.path.startswith("/cel/vida"):          # la app › Tu vida
                    try:
                        j = _objeto(datos)
                    except ValueError:
                        j = {}
                    try:
                        return self._json(puente.vida(j if isinstance(j, dict) else {}))
                    except Exception as e:
                        log.exception("Tu vida: %s", e)
                        return self._json({"ok": False, "error": f"Algo falló ({e.__class__.__name__})"}, 500)
                if self.path.startswith("/cel/proyectos/pedazo"):   # la app › Proyectos: un pedazo de 8 MB de un archivo
                    from urllib.parse import parse_qs, urlparse
                    qs = parse_qs(urlparse(self.path).query)
                    try:
                        i = int((qs.get("i") or ["-1"])[0])
                    except ValueError:
                        i = -1
                    return self._json(puente.proyectos({"accion": "pedazo", "id": (qs.get("id") or [""])[0][:20],
                                                        "nombre": (qs.get("nombre") or [""])[0][:200], "i": i,
                                                        "compu": (qs.get("compu") or [""])[0][:20]}, datos))
                if self.path.startswith("/cel/proyectos"):     # la app › Proyectos: carpetas de Drive y lo que hay que hacer
                    try:
                        j = _objeto(datos)
                    except ValueError:
                        j = {}
                    try:
                        return self._json(puente.proyectos(j if isinstance(j, dict) else {}))
                    except Exception as e:
                        log.exception("Proyectos: %s", e)
                        return self._json({"ok": False, "error": f"Algo falló ({e.__class__.__name__})"}, 500)
                if self.path.startswith("/cel/orden/progreso"):  # el chat de la app: cómo va la orden, paso a paso
                    try:
                        j = _objeto(datos)
                    except ValueError:
                        j = {}
                    try:
                        return self._json(puente.progreso_orden(j if isinstance(j, dict) else {}))
                    except Exception as e:
                        log.exception("Progreso de la orden: %s", e)
                        return self._json({"ok": False, "error": f"Algo falló ({e.__class__.__name__})"}, 500)
                if self.path.startswith("/cel/inicio"):        # la app › Inicio: timers, recordatorios y alarmas
                    try:
                        j = _objeto(datos)
                    except ValueError:
                        j = {}
                    try:
                        return self._json(puente.inicio(j if isinstance(j, dict) else {}))
                    except Exception as e:
                        log.exception("Inicio de la app: %s", e)
                        return self._json({"ok": False, "error": f"Algo falló ({e.__class__.__name__})"}, 500)
                if self.path.startswith("/cel/pantalla"):      # la app: ver tu pantalla y manejar el mouse
                    try:
                        j = _objeto(datos)
                    except ValueError:
                        j = {}
                    try:
                        t0 = time.time()
                        r = puente.pantalla(j if isinstance(j, dict) else {})
                        n = getattr(puente, "_n_pantalla", 0) + 1
                        puente._n_pantalla = n
                        if n <= 3 or time.time() - t0 > 2:          # las primeras y las lentas, para ver dónde se atora
                            log.info("Tu PC desde la app: foto %d (%s) en %.0f ms, de %s", n, j.get("accion", "ver"),
                                     1000 * (time.time() - t0), self._quien())
                        return self._json(r)
                    except Exception as e:
                        log.exception("Tu PC desde la app: %s", e)
                        return self._json({"error": f"No pude ver tu pantalla ({e.__class__.__name__})"}, 500)
                if self.path.startswith("/cel/caratulas"):     # la app: guardar qué carátulas trae el Pin
                    try:
                        return self._json(puente.guardar_caratulas(_objeto(datos)))
                    except (ValueError, AttributeError) as e:
                        return self._json({"error": f"No pude guardar las carátulas ({e})"}, 400)
                if self.path.startswith("/cel/"):              # el Atajo del iPhone: regresa texto para enseñarlo
                    if _sin_cerebro_aqui(self.path, self.client_address[0]):
                        # Claude Code no abre en esta compu: la nube, al ver el 503, hace la orden ella misma
                        return self._json({"ok": False, "error": "sin cerebro"}, 503)
                    try:
                        if self.path.startswith("/cel/grabaciones/subir"):   # (nube) una grabación ya hecha en otra compu
                            from urllib.parse import parse_qs, unquote, urlparse
                            from nucleo import nube_grabaciones as NG
                            if not os.environ.get("ONIX_NUBE") or not getattr(self, "_es_app", False):
                                return self._json({"ok": False, "error": "solo en la nube"}, 403)
                            nombre = unquote((parse_qs(urlparse(self.path).query).get("nombre") or [""])[0])[:200]
                            try:
                                NG.recibir_http(datos, nombre)
                            except Exception as e:
                                log.warning("Grabación que llegó: %s", e)
                                return self._json({"ok": False, "error": str(e)[:120]}, 400)
                            try:
                                from nucleo import biblioteca as BI
                                BI.sincronizar()                     # que ya salga en Grabaciones
                            except Exception:
                                pass
                            return self._json({"ok": True})
                        if self.path.startswith("/cel/grabacion"):   # una clase grabada en el iPhone
                            from urllib.parse import parse_qs, unquote, urlparse
                            qs = parse_qs(urlparse(self.path).query)
                            nombre = unquote((qs.get("nombre") or [""])[0])[:80]
                            r = puente.grabacion_del_cel(datos, self.headers.get("Content-Type") or "", nombre,
                                                         (qs.get("trabajo") or [""])[0][:24], aqui=True)
                        elif self.path.startswith("/cel/archivo"):     # una foto o archivo del + del chat de la app
                            from urllib.parse import parse_qs, urlparse
                            qs = parse_qs(urlparse(self.path).query)
                            r = puente.archivo_del_cel(datos, (qs.get("nombre") or [""])[0][:120],
                                                       self.headers.get("Content-Type") or "", (qs.get("nota") or [""])[0][:2000])
                        elif self.path.startswith("/cel/encontrar"):   # «¿dónde está mi Pin?» desde la app
                            r = puente.encontrar()
                        elif self.path.startswith("/cel/pin/conectar_wifi"):   # App › Pin › Conectar a otro Wi-Fi
                            return self._json(puente.conectar_otra_red())
                        elif self.path.startswith("/cel/pin/actualizar"):      # App › Pin › Actualizar
                            try:
                                j = _objeto(datos)
                            except (ValueError, UnicodeDecodeError):
                                j = {}
                            return self._json(puente.actualizar_pin(j))
                        elif self.path.startswith("/cel/pin/codigo"):  # App › Pin › Conectar un Pin
                            try:                                      # {"modo": "nube"}: por el túnel aunque haya PC
                                j = _objeto(datos)
                            except (ValueError, UnicodeDecodeError):
                                j = {}
                            return self._json(puente.codigo_pin(j if isinstance(j, dict) else {}, es_app=getattr(self, "_es_app", False)))
                        elif self.path.startswith("/cel/pin/vinculo"):  # ¿ya se conectó?
                            return self._json(puente.vinculo_pin())
                        elif self.path.startswith("/cel/texto"):  # dictado del iPhone: {"texto": ...} o texto plano
                            try:
                                j = json.loads(datos.decode("utf-8"))
                                t = j.get("texto") or j.get("text") or ""
                                desde = j.get("desde") if j.get("desde") in ("app", "lentes", "nube") else ""
                                fuera = bool(j.get("fuera"))
                                progreso = j.get("progreso") is True
                                contexto = j.get("contexto") if isinstance(j.get("contexto"), list) else None
                            except (ValueError, AttributeError):
                                t, desde, fuera, progreso = datos.decode("utf-8", "ignore"), "", False, False
                                contexto = None
                            r = puente.texto_del_cel(t, desde, fuera, progreso=progreso, contexto=contexto)
                        else:
                            r = puente.orden_del_cel(datos, self.headers.get("Content-Type") or "")
                    except Exception as e:
                        log.exception("iPhone: %s", e)
                        r = "Algo falló en Ónix, intenta otra vez."
                    cuerpo = (r or "Listo.").encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                    self.send_header("Content-Length", str(len(cuerpo)))
                    self.end_headers()
                    self.wfile.write(cuerpo)
                    return
                if self.path.startswith("/pin/walkie/"):       # el Walkie: mandar una nota de voz o marcarla oída
                    from urllib.parse import parse_qs, urlparse
                    try:
                        if self.path.startswith("/pin/walkie/mandar"):
                            para = (parse_qs(urlparse(self.path).query).get("para") or [""])[0][:20]
                            return self._json(puente.walkie_mandar(para, datos))
                        if self.path.startswith("/pin/walkie/oido"):
                            return self._json(puente.walkie_oido(str(_objeto(datos).get("id") or "")[:20]))
                    except (RuntimeError, ValueError, OSError) as e:
                        return self._json({"ok": False, "error": str(e)}, 502)
                    return self._json({"ok": False, "error": "No existe"}, 404)
                if self.path.startswith("/pin/voz"):
                    texto = puente.recibir_voz(datos, (self.headers.get("X-Onix-Viendo") or "")[:40],
                                               despertar=self.headers.get("X-Onix-Despertar") == "1")
                    return self._json({"texto": texto})
                if self.path.startswith("/pin/grabacion/trozo") or self.path.startswith("/pin/grabacion/fin"):
                    from urllib.parse import parse_qs, unquote, urlparse
                    q = {k: unquote(v[0]) for k, v in parse_qs(urlparse(self.path).query).items()}
                    try:
                        if "/trozo" in self.path:
                            puente.recibir_trozo(q.get("id", ""), int(q.get("n", "0")), datos)
                            return self._json({"ok": True})
                        return self._json({"texto": puente.terminar_grabacion(q.get("id", ""), q.get("n", "0"),
                                                                              q.get("nombre", "")[:80])})
                    except (ValueError, OSError) as e:
                        return self._json({"texto": str(e)}, 400)
                if self.path.startswith("/pin/grabacion"):
                    from urllib.parse import parse_qs, unquote, urlparse
                    nombre = unquote((parse_qs(urlparse(self.path).query).get("nombre") or [""])[0])[:80]
                    return self._json({"texto": puente.recibir_grabacion(datos, nombre)})
                if self.path.startswith("/pin/evento"):
                    try:
                        ev = _objeto(datos)
                    except Exception:
                        ev = {}
                    log.info("Pin evento: %s", ev)
                    if ev.get("tipo") == "alarma" and puente.al_evento_alarma:
                        try:
                            puente.al_evento_alarma(ev.get("accion", ""), str(ev.get("id", "")).split("~")[0])
                        except Exception as e:
                            log.warning("Pin, alarma: %s", e)
                    if ev.get("tipo") == "config" and ev.get("clave") in ("respuestas_en_pantalla",):
                        try:                                      # lo cambiaste en Configuración del Pin
                            nuevo = {**(puente.cfg.get("pin") or {}), ev["clave"]: bool(ev.get("valor"))}
                            guardar = getattr(puente.cerebro, "_guardar_config", None)
                            if guardar:
                                guardar("pin", nuevo)
                            else:
                                puente.cfg["pin"] = nuevo
                            log.info("Pin, configuración: %s = %s", ev["clave"], bool(ev.get("valor")))
                        except Exception as e:
                            log.warning("Pin, configuración: %s", e)
                    if ev.get("tipo") == "elegir":              # clic en un renglón de una app
                        try:
                            threading.Thread(target=puente.elegir, daemon=True,
                                             args=(str(ev.get("app", "")).split("#")[0], int(ev.get("i", -1)))).start()
                        except Exception as e:
                            log.warning("Pin, elegir: %s", e)
                    if ev.get("tipo") == "cerrar":              # cerraste una pantalla con un clic
                        ps = puente.pantalla_sonando
                        if ps and str(ev.get("id", "")) == ps[0] and puente.al_evento_alarma:
                            puente.pantalla_sonando = None    # era el timer o la alarma que suena: apágalo
                            try:
                                puente.al_evento_alarma("apagar", ps[1])
                            except Exception as e:
                                log.warning("Pin, apagar desde la pantalla: %s", e)
                        p = puente.estado.get("pantalla")
                        if p and p.get("id") == ev.get("id"):
                            puente._poner(pantalla=None)
                    if ev.get("tipo") == "grabacion":          # empezaste o paraste de grabar en el Pin (corona)
                        if ev.get("accion") == "empezar" and not puente.grabando_pin:
                            puente.grabando_pin = ("pin", time.time())
                            puente.marcas_pin = {"desde": time.time(), "marcas": []}
                        elif ev.get("accion") == "marcar":   # el botón de grabar o doble clic en la corona
                            puente.marcar_pin("", "boton" if ev.get("de") == "boton" else "pin",
                                              ev.get("t"), ev.get("seg"))
                        elif ev.get("accion") == "parar":
                            puente.grabando_pin = None
                        puente.refrescar("grabacion")
                    if ev.get("tipo") in ("timer", "alarma_nueva"):   # puestos con la perilla en el Pin
                        try:
                            if ev["tipo"] == "timer":
                                m = max(0, min(600, int(ev.get("min", 0))))
                                sg = max(0, min(59, int(ev.get("seg", 0))))
                                if not m and not sg:
                                    m = 1
                                partes = ([f"{m} minuto" + ("s" if m != 1 else "")] if m else []) + \
                                         ([f"{sg} segundos"] if sg else [])
                                orden = "pon un timer de " + " y ".join(partes)
                            else:
                                h, mi = int(ev.get("h", 0)) % 24, int(ev.get("m", 0)) % 60
                                orden = f"pon una alarma a las {h}:{mi:02d}"
                            puente.ultimo_uso = time.time()
                            puente.cerebro._pin_t = time.time()
                            threading.Thread(target=puente.cerebro.a_la_orden, args=(orden, "voz"), daemon=True).start()
                            log.info("Pin, perilla: %s", orden)
                            return self._json({"ok": True, "orden": orden})
                        except Exception as e:
                            log.warning("Pin, timer/alarma: %s", e)
                            return self._json({"ok": False}, 500)
                    if ev.get("tipo") == "volumen_pc":            # la corona en la carátula de música: volumen de la PC
                        try:
                            from nucleo import audio as _aud
                            d = max(-10, min(10, int(ev.get("delta", 0))))
                            pct = _aud.cambiar(d * 2) if d else _aud.nivel()[0]
                            return self._json({"ok": True, "pct": pct})
                        except Exception as e:
                            log.warning("Pin, volumen de la PC: %s", e)
                            return self._json({"ok": False}, 500)
                    if ev.get("tipo") == "bateria" and int(ev.get("pct", 100)) <= 10:
                        puente.cerebro.puente.enviar(tipo="estado", valor="alerta", texto=f"Pin con {ev.get('pct')}% de batería")
                    return self._json({"ok": True})
                self.send_response(404)
                self.end_headers()

            def _do_GET(self):
                if self.path.split("?")[0] == "/pin/hola":       # el Pin buscando a tu PC en la red: solo dice «aquí»
                    return self._json({"onix": 1})
                if not self._ok_token():
                    return
                self._leer_rssi()
                if self.path.startswith("/cel/caratulas"):     # la app: qué carátulas trae el Pin
                    return self._json(puente.caratulas())
                if self.path.startswith("/cel/voz_muestra"):   # la app: cómo suena cada voz antes de escogerla
                    from urllib.parse import parse_qs, urlparse
                    voz = (parse_qs(urlparse(self.path).query).get("voz") or [""])[0]
                    datos = puente.muestra_voz(voz)
                    if not datos:
                        return self._json({"error": "No pude hacer la muestra de esa voz"}, 404)
                    self.send_response(200)
                    self.send_header("Content-Type", "audio/mpeg")
                    self.send_header("Content-Length", str(len(datos)))
                    self.send_header("Cache-Control", "max-age=86400")
                    self.end_headers()
                    self.wfile.write(datos)
                    return
                if self.path.startswith("/cel/proyectos/video"):   # la app › Proyectos: ver el resultado (con Range)
                    if not getattr(self, "_es_app", False):
                        return self._json({"ok": False, "error": "Eso solo se ve desde la app de Ónix"}, 403)
                    from urllib.parse import parse_qs, urlparse
                    try:
                        return _servir_video(self, puente, parse_qs(urlparse(self.path).query))
                    except Exception as e:
                        log.exception("Video del proyecto: %s", e)
                        return self._json({"error": f"Algo falló ({e.__class__.__name__})"}, 500)
                if self.path.startswith("/cel/tunel/esperar"):  # tu PC preguntando qué hay para ella (por tu nube)
                    if not os.environ.get("ONIX_NUBE") or not getattr(self, "_es_app", False):
                        return self._json({"error": "No existe"}, 404)
                    from urllib.parse import parse_qs, urlparse
                    from nucleo import tunel_pc as TU
                    compu = (parse_qs(urlparse(self.path).query).get("compu") or ["pc"])[0]
                    return self._json(TU.esperar_pedidos(compu=compu))
                if self.path.startswith("/cel/foto_pc"):       # tu PC recién conectada: lo que ya pusiste en la app
                    if not os.environ.get("ONIX_NUBE"):
                        return self._json({"error": "No existe"}, 404)
                    from nucleo import ajustes_cel as AC
                    from nucleo import claves_cel as CC
                    a = AC.leer(puente.cerebro)
                    ajustes = {k: a[k] for k in AC.CLAVES if k in a}
                    return self._json({"ajustes": ajustes, "tiempos": AC.tiempos(), "claves": CC.exportar(AC._cfg(puente.cerebro))})
                if self.path.startswith(("/cel/firma", "/cel/ajustes")) and not getattr(self, "_es_app", False):
                    return self._json({"ok": False, "error": "Eso solo se ve desde la app de Ónix"}, 403)
                if self.path.startswith(("/cel/firma", "/cel/ajustes")):
                    lejos = puente.en_la_pc("GET", self.path.split("?")[0])
                    if lejos is not None and lejos.get("pc") is not False:
                        if self.path.startswith("/cel/ajustes") and isinstance(lejos, dict):
                            from nucleo import ajustes_cel as AC     # «cliente» lo sabe la nube, no la PC
                            lejos["cliente"] = AC._es_cliente()
                        return self._json(lejos)                # en la nube con tu PC prendida: los de tu PC
                    sin_pc = lejos is not None                  # en la nube con tu PC apagada: los de la nube
                    if self.path.startswith("/cel/firma"):
                        return self._json(puente.firma())
                    from nucleo import ajustes_cel as AC
                    a = AC.leer(puente.cerebro)
                    if sin_pc:
                        a.update(pc=puente._pc_en_linea())     # la de un cliente: prendida aunque no le abra
                    return self._json(a)
                if self.path.startswith("/pin/walkie/amigos"):  # la tarjeta Walkie: tus contactos y lo pendiente
                    return self._json(puente.estado.get("walkie") or {"amigos": [], "pendientes": []})
                if self.path.startswith("/pin/walkie/audio/"):
                    try:
                        datos = puente.walkie_audio(self.path.split("?")[0].rsplit("/", 1)[-1].replace(".mp3", ""))
                    except RuntimeError as e:
                        log.info("Walkie, audio: %s", e)
                        datos = None
                    if not datos:
                        self.send_response(404)
                        self.end_headers()
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "audio/mpeg")
                    self.send_header("Content-Length", str(len(datos)))
                    self.end_headers()
                    self.wfile.write(datos)
                    with puente.cambio:                    # ya la bajó: que no la vuelva a tocar en cada vuelta
                        if (puente.estado.get("audio") or "").startswith("/pin/walkie/audio/"):
                            puente.estado["audio"] = None
                    return
                if self.path.split("?")[0] == "/pin/huella_vista":   # el Pin, con su huella en la pantalla: ¿ya la confirmaste?
                    return self._json({"ok": puente.huella_vista()})
                if self.path.startswith("/pin/app"):            # entraste a una carátula con la perilla: su lista en texto
                    from urllib.parse import parse_qs, urlparse
                    cual = ((parse_qs(urlparse(self.path).query).get("id") or [""])[0]).split("#")[0]
                    return self._json(puente.app_de(cual))
                if self.path.startswith("/pin/estado"):
                    from urllib.parse import parse_qs, urlparse
                    v = int((parse_qs(urlparse(self.path).query).get("v") or ["-1"])[0])
                    try:
                        lado = int(self.headers.get("X-Onix-Pantalla") or puente.lado)
                    except ValueError:
                        lado = puente.lado
                    oled = self.headers.get("X-Onix-Oled") == "1"
                    puente.fw_placa = (self.headers.get("X-Onix-Placa") or "")[:40]
                    compilado = _fecha_compilado(self.headers.get("X-Onix-Compilado"))
                    if compilado and compilado != puente.fw_compilado:   # para saber que sí se le instaló el nuevo
                        log.info("Pin: trae el firmware compilado el %s",
                                 time.strftime("%d/%m %H:%M", time.localtime(compilado)))
                    puente.fw_compilado = compilado
                    if lado != puente.lado or oled != puente.oled:   # otra pantalla: redibujar lo que se ve
                        puente.lado = lado
                        puente.oled = oled
                        puente.refrescar()
                        p = puente.estado.get("pantalla")
                        if p and p.get("paginas") and puente.fuente_pantalla:
                            p = dict(p, id=uuid.uuid4().hex[:8])
                            puente._dibujar(p, *puente.fuente_pantalla)
                            puente._poner(pantalla=p)
                    try:
                        version = int(self.headers.get("X-Onix-Version") or 3)
                    except ValueError:
                        version = 3
                    espera = 20
                    actual, base = puente.estado.get("pantalla"), puente.base
                    if version < 4 and base and actual and actual is not base:          # despertar justo cuando regrese el timer
                        espera = min(20, max(0.5, actual["hasta"] - time.time()))
                    puente._ojos_vencidos()
                    with puente.cambio:
                        if v == puente.v:
                            puente.cambio.wait(timeout=min(espera, 5) if puente.OJOS_TOPE.get(puente.estado.get("ojos")) else espera)
                        r = dict(puente.estado, v=puente.v)
                    puente._ojos_vencidos()
                    ahora = time.time()
                    p = r.get("pantalla")
                    base = puente.base
                    if version >= 4:
                        if p is not None and p is base:          # el timer va en "cuenta" y en su tarjeta
                            p = r["pantalla"] = None
                    elif base and base["hasta"] > ahora and (not p or p["hasta"] <= ahora):
                        p = r["pantalla"] = base               # se acabó la otra pantalla: regresa el timer
                        puente.fuente_pantalla = puente.fuente_base
                    if p:                                          # el Pin no sabe la hora: le digo cuánto le queda
                        quedan = int(p["hasta"] - ahora)
                        if quedan <= 0:
                            r["pantalla"] = None
                        else:
                            p = {k: v_ for k, v_ in p.items() if k not in ("hasta", "fin", "total", "lado")}
                            p["segundos"] = quedan
                            if r["pantalla"].get("tipo") == "cuenta":
                                p["cuenta"] = {"total": r["pantalla"]["total"],
                                               "quedan": round(max(0.0, r["pantalla"]["fin"] - ahora), 2)}
                            r["pantalla"] = p
                    r["grabando"] = int(ahora - r["grabando"]) if r.get("grabando") else None
                    r["alarmas"] = puente._alarmas()
                    rid, cuando = puente._callar
                    r["callar"] = rid if rid and ahora - cuando < 90 else ""
                    bid, cuando = puente._buscar
                    r["buscar"] = bid if bid and ahora - cuando < 60 else ""
                    cid, cuando = puente._a_conectar
                    if cid and ahora - cuando < 60:
                        r["conectar"] = cid
                        puente._a_conectar = ("", 0.0)       # una vez: si no, al reiniciarse ya conectado volvería
                    r["pc"] = puente.nombre_compu()          # el Pin lo enseña en Configuración › Conectado a
                    a = puente._actualizar
                    if a and ahora - a["t"] < 120:
                        r["actualizar"] = {k: a[k] for k in ("id", "sha256", "n", "firma")}
                        puente._actualizar = None            # una vez: con el firmware nuevo no lo vuelve a bajar
                    og = puente.orden_grab
                    r["grabar"] = {k: og[k] for k in ("id", "accion", "nombre")} if og and ahora - og["t"] < 600 else None
                    if version >= 4:
                        r["tarjetas"] = puente._tarjetas_para_pin()
                        r["esfera"] = puente._esfera()
                        r["cuenta"] = ({"id": base["id"], "total": base["total"],
                                        "quedan": round(max(0.0, base["fin"] - ahora), 2)}
                                       if base and base["fin"] > ahora - 3 else None)
                    r["ahora"] = int(ahora)
                    r["nube"] = puente._nube_del_pin()          # el Pin lo guarda: usar el túnel si tu PC no contesta
                    i = puente._info_nube()                       # dónde está tu nube ahorita (público): si cambió,
                    if i:                                         # el Pin pide lo nuevo a tu PC
                        r["nube_ep"], r["nube_srv"] = i["endpoint"], i["server_pub"][:8]
                    from datetime import datetime
                    r["offset"] = int(datetime.now().astimezone().utcoffset().total_seconds())
                    return self._json(r)
                if self.path.startswith("/pin/firmware.bin"):   # el firmware nuevo (App › Pin › Actualizar)
                    from urllib.parse import parse_qs, urlparse
                    fid = (parse_qs(urlparse(self.path).query).get("id") or [""])[0]
                    f = puente._fw_servir
                    if not f or fid != f["id"] or time.time() - f["t"] > 600:
                        self.send_response(404)
                        self.end_headers()
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Content-Length", str(len(f["datos"])))
                    self.end_headers()
                    self.wfile.write(f["datos"])
                    return
                if self.path.startswith("/pin/sonido/alarma.wav"):
                    datos = puente.sonido_alarma().read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "audio/wav")
                    self.send_header("Content-Length", str(len(datos)))
                    self.end_headers()
                    self.wfile.write(datos)
                    return
                if self.path.startswith("/pin/imagen/"):
                    ruta = puente.imagenes.get(self.path.split("?")[0].rsplit("/", 1)[-1].replace(".jpg", ""))
                    if not ruta or not ruta.exists():
                        self.send_response(404)
                        self.end_headers()
                        return
                    datos = ruta.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Content-Length", str(len(datos)))
                    self.end_headers()
                    self.wfile.write(datos)
                    return
                if self.path.startswith("/pin/audio/"):
                    ruta = puente.audios.get(self.path.split("?")[0].rsplit("/", 1)[-1].replace(".mp3", ""))
                    if not ruta or not ruta.exists():
                        self.send_response(404)
                        self.end_headers()
                        return
                    datos = ruta.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "audio/mpeg")
                    self.send_header("Content-Length", str(len(datos)))
                    self.end_headers()
                    self.wfile.write(datos)
                    with puente.cambio:
                        if (puente.estado.get("audio") or "").endswith(ruta.stem):
                            puente.estado["audio"] = None
                    return
                self.send_response(404)
                self.end_headers()

            def log_message(self, *a):
                pass

        # lo de la app que tarda más de 1.5 s queda en el log (para saber qué se atora cuando la app se siente lenta)
        for nombre in ("do_GET", "do_POST"):
            def medido(self, _original=getattr(Manejador, nombre)):
                t0 = time.time()
                try:
                    return _original(self)
                finally:
                    ms = 1000 * (time.time() - t0)
                    if self.path.startswith("/cel/") and not self.path.startswith("/cel/tunel/") and ms > 1500:
                        log.info("Puente lento: %s %s en %.0f ms", self.command, self.path.split("?")[0], ms)
            setattr(Manejador, nombre, medido)

        host = os.environ.get("ONIX_PUENTE_HOST") or "0.0.0.0"
        privado = False
        if os.environ.get("ONIX_NUBE") and not os.environ.get("ONIX_PUENTE_HOST"):
            # la nube de Alex: ya no en todas las direcciones; 127.0.0.1 + Tailscale (nube/escuchar.py) + el WireGuard
            # del Pin (_tunel_en_la_nube). ONIX_ESCUCHAR=todas regresa al 0.0.0.0 de antes.
            try:
                from nube import escuchar as ES
                if not ES.todas():
                    host, privado = "127.0.0.1", True
            except ImportError:
                pass
        if os.environ.get("ONIX_NUBE"):
            threading.Thread(target=self._tunel_en_la_nube, args=(Manejador, host), daemon=True, name="pin-tunel").start()
        from nucleo import tunel_pc as TU                 # la app llega a tu PC aunque la nube no le pueda abrir
        if os.environ.get("ONIX_NUBE"):
            # el relevo usa este mismo puerto en 127.0.0.2: solo cabe si el puente escucha en una dirección (los
            # clientes, 127.0.0.1). Si escucha en todas (0.0.0.0, la nube de Alex) chocaría y el puente no abriría;
            # ahí tampoco hace falta, porque la nube le llega directo a la PC por Tailscale.
            # (antes con 0.0.0.0, la nube de Alex, no había túnel porque le llega por Tailscale; ahora el relevo va en
            # otro puerto para que también funcione sin Tailscale)
            # (en la nube de Alex el relevo sigue en el puerto + 13 aunque ya no escuche en todas: así no cambia nada)
            TU.arrancar_relevo(self.puerto, None if (host not in ("0.0.0.0", "", "::") and not privado)
                               else self.puerto + 13)
        else:
            from nucleo import compus as CO
            # con una nube que ya lleva la lista de compus, cada una pregunta con su id; con una vieja, «pc»/«segunda»
            TU.arrancar_en_pc(self.puerto, lambda: self.token,
                              lambda: CO.mi_compu()["id"] if CO.nube_con_lista() else
                              ("segunda" if getattr(self, "segunda", False) else "pc"),
                              token_app=self.token_app)
        # con varios clientes en un servidor cada puente escucha solo adentro (le llega por el servidor web).
        # Si el puerto está ocupado (un Ónix viejo que no acabó de cerrarse), se quita al viejo y se reintenta.
        for intento in range(90):
            try:
                srv = _Servidor((host, self.puerto), Manejador)
            except OSError as e:
                if e.errno not in (48, 98, 10048) or intento == 89:      # 48 Mac, 98 Linux, 10048 Windows
                    log.error("Pin: no pude abrir el puerto %s: %s", self.puerto, e)
                    return
                if intento == 0:
                    self._quitar_dueno_del_puerto()
                time.sleep(1)
                continue
            if intento:
                log.info("Pin: ya abrí el puerto %s (estaba ocupado)", self.puerto)
            if privado:
                from nube import escuchar as ES
                ES.en_red_privada(lambda ip: _Servidor((ip, self.puerto), Manejador), "Puente")
            srv.serve_forever()
            return

    def _quitar_dueno_del_puerto(self):
        """Quién tiene el puerto del puente. Si es otro Ónix (un proceso viejo de esta misma compu), se le pide que
        cierre; si es otro programa, solo se dice cuál en el log."""
        import signal
        import subprocess
        import sys
        if sys.platform == "win32":
            log.warning("Pin: el puerto %s está ocupado por otro programa", self.puerto)
            return
        try:
            r = subprocess.run(["lsof", "-nP", f"-iTCP:{self.puerto}", "-sTCP:LISTEN", "-Fpc"],
                               capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.TimeoutExpired):
            return
        pid, nombre = None, ""
        for ln in r.splitlines():
            if ln.startswith("p"):
                pid = int(ln[1:])
            elif ln.startswith("c"):
                nombre = ln[1:]
        if not pid or pid == os.getpid():
            return
        try:
            cmd = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True,
                                 timeout=5).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            cmd = ""
        if "app.py" in cmd and "python" in cmd.lower():
            log.warning("Pin: un Ónix viejo (pid %s) seguía con el puerto %s; lo cierro", pid, self.puerto)
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
        else:
            log.warning("Pin: el puerto %s lo tiene otro programa: %s (pid %s) %s", self.puerto, nombre, pid, cmd[:120])

    def _tunel_en_la_nube(self, manejador, host):
        """En la nube: deja WireGuard igual que el registro de Pines y, si el puente no escucha en todas las direcciones
        (ONIX_PUENTE_HOST=127.0.0.1), abre otro oído en 10.77.0.1 en cuanto exista wg-pin (si todavía no, cada minuto).
        Lo que entra por ahí pasa por las mismas reglas del túnel (_ok_tunel). Solo el puente del puerto que deja pasar el
        firewall (8766); con varios clientes en un servidor, los demás no tocan el túnel."""
        t = PN.tunel()
        if self.puerto != t.puerto_puente():
            return
        if t.disponible():
            try:
                log.info("Túnel del Pin: %d Pin(es) dados de alta en la nube", t.sincronizar())
            except Exception as e:
                log.warning("Túnel del Pin: no pude ponerlo al día (%s)", e)
        if host in ("0.0.0.0", "", "::"):
            return                                       # ya escucha también en 10.77.0.1
        while True:
            try:
                srv = _Servidor((PN.IP_NUBE, self.puerto), manejador)
            except OSError:
                time.sleep(60)
                continue
            log.info("Túnel del Pin: escuchando en %s:%s", PN.IP_NUBE, self.puerto)
            try:
                srv.serve_forever()
            except Exception as e:
                log.warning("Túnel del Pin: se cayó el oído del túnel (%s)", e)
                time.sleep(10)

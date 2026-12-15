"""Las notificaciones de Windows (WhatsApp, Discord, Outlook, Teams...) en Ónix.

Windows guarda cada notificación que te muestra en una base de datos tuya
(%LOCALAPPDATA%\\Microsoft\\Windows\\Notifications\\wpndatabase.db). Ónix la lee (solo lectura) cada pocos
segundos: así puede enseñarte en la isla lo que te llega, decirte "qué me llegó", y si quieres, reenviártelo a
la app cuando no estás en la PC. Solo las apps que elijas en Ajustes.
"""
import logging
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path

log = logging.getLogger("onix")
DB = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "Microsoft" / "Windows" / \
    "Notifications" / "wpndatabase.db"

# nombre bonito por pedazo del id de la app
APPS = [("whatsapp", "WhatsApp"), ("discord", "Discord"), ("outlook", "Outlook"),
        ("teams", "Teams"), ("slack", "Slack"), ("instagram", "Instagram"), ("messenger", "Messenger"),
        ("spotify", "Spotify"), ("gmail", "Gmail"), ("mail", "Correo"), ("calendar", "Calendario"),
        ("chrome", "Chrome"), ("msedge", "Edge"), ("brave", "Brave"), ("firefox", "Firefox"),
        ("claude", "Claude"), ("windows.defender", "Seguridad de Windows")]
DEFECTO = ["WhatsApp", "Discord", "Outlook", "Teams", "Instagram", "Messenger", "Slack", "Correo"]


def app_bonita(app_id):
    a = (app_id or "").lower()
    for clave, nombre in APPS:
        if clave in a:
            return nombre
    # "Contoso.App_xyz!App" -> "Contoso"
    base = re.split(r"[!_]", app_id or "?")[0]
    return base.split(".")[-1] if "." in base else base


def _textos(payload):
    if isinstance(payload, bytes):
        for cod in ("utf-8", "utf-16"):
            try:
                payload = payload.decode(cod)
                break
            except UnicodeDecodeError:
                continue
        else:
            return []
    try:
        raiz = ET.fromstring(payload)
    except ET.ParseError:
        return []
    return [(t.text or "").strip() for t in raiz.iter("text") if (t.text or "").strip()]


def _conectar():
    """Abre la base en solo lectura; si Windows la tiene bloqueada, lee una copia."""
    try:
        con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True, timeout=2)
        con.execute("SELECT 1 FROM Notification LIMIT 1")
        return con, None
    except sqlite3.Error:
        tmp = Path(tempfile.mkdtemp(prefix="onix-notif-"))
        for sufijo in ("", "-wal", "-shm"):
            origen = Path(str(DB) + sufijo)
            if origen.exists():
                shutil.copy2(origen, tmp / (DB.name + sufijo))
        return sqlite3.connect(str(tmp / DB.name), timeout=2), tmp


def leer(desde_id=0, limite=40):
    """[{"id", "app", "titulo", "texto", "t"}] de las notificaciones con id mayor a desde_id (las más nuevas al final)."""
    if not DB.exists():
        return []
    con, tmp = _conectar()
    try:
        filas = con.execute(
            "SELECT n.Id, h.PrimaryId, n.Payload, n.ArrivalTime FROM Notification n "
            "LEFT JOIN NotificationHandler h ON h.RecordId = n.HandlerId "
            "WHERE n.Id > ? AND (n.Type IS NULL OR n.Type = 'toast') ORDER BY n.Id DESC LIMIT ?",
            (int(desde_id), int(limite))).fetchall()
    finally:
        con.close()
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
    salida = []
    for nid, app_id, payload, llegada in reversed(filas):
        textos = _textos(payload)
        if not textos:
            continue
        try:
            t = (int(llegada) - 116444736000000000) / 1e7 if llegada else time.time()
        except (TypeError, ValueError):
            t = time.time()
        salida.append({"id": nid, "app": app_bonita(app_id), "titulo": textos[0],
                       "texto": " ".join(textos[1:])[:400], "t": t})
    return salida


def ultimo_id():
    if not DB.exists():
        return 0
    con, tmp = _conectar()
    try:
        return con.execute("SELECT COALESCE(MAX(Id), 0) FROM Notification").fetchone()[0] or 0
    finally:
        con.close()
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


class Vigia(threading.Thread):
    """Revisa cada pocos segundos si llegaron notificaciones nuevas y llama al_llegar(notif)."""

    def __init__(self, al_llegar, cada=3.0):
        super().__init__(daemon=True)
        self.al_llegar = al_llegar
        self.cada = cada
        self.recientes = []

    def run(self):
        try:
            visto = ultimo_id()                  # las de antes de abrir Ónix no se repiten
        except Exception as e:
            log.warning("Notificaciones de Windows no disponibles: %s", e)
            return
        log.info("Leyendo notificaciones de Windows")
        errores = 0
        while True:
            time.sleep(self.cada)
            try:
                nuevas = leer(visto)
                errores = 0
            except Exception as e:
                errores += 1
                if errores in (1, 20):
                    log.warning("Notificaciones de Windows: %s", e)
                time.sleep(min(60, 5 * errores))
                continue
            for n in nuevas:
                visto = max(visto, n["id"])
                self.recientes = (self.recientes + [n])[-150:]
                try:
                    self.al_llegar(n)
                except Exception as e:
                    log.warning("Notificación: %s", e)

"""Arnés para probar Ónix en Linux sin pantalla, sin micrófono y sin red: módulos nativos de mentiras, HOME temporal
y las llamadas a Pushover y a la nube capturadas. Lo usan los tests (python3 tests/test_alarmas.py)."""
import importlib.abc
import importlib.machinery
import os
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import MagicMock

RAIZ = Path(__file__).resolve().parent.parent
NATIVOS = {"PySide6", "shiboken6", "pyaudio", "sounddevice", "edge_tts", "pystray", "keyboard", "pynput", "win32api",
           "win32con", "win32gui", "win32cred", "comtypes", "pycaw", "faster_whisper", "openwakeword", "webrtcvad",
           "claude_agent_sdk", "pyttsx3", "winsdk", "psutil", "mss", "pyperclip", "playwright", "AppKit", "Foundation",
           "Quartz", "objc"}


class _Falso(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, name, path, target=None):
        if name.split(".")[0] in NATIVOS:
            return importlib.machinery.ModuleSpec(name, self, is_package=True)

    def create_module(self, spec):
        m = MagicMock(name=spec.name)
        m.__path__, m.__spec__, m.__name__ = [], spec, spec.name
        return m

    def exec_module(self, m):
        pass


def preparar():
    """Antes de importar app: nativos de mentiras y un HOME vacío (nunca toca tus archivos de verdad)."""
    if not any(isinstance(f, _Falso) for f in sys.meta_path):
        sys.meta_path.insert(0, _Falso())
    os.environ["HOME"] = tempfile.mkdtemp(prefix="onix-test-")
    os.environ.pop("ONIX_NUBE", None)
    if str(RAIZ) not in sys.path:
        sys.path.insert(0, str(RAIZ))


class Red:
    """Lo que Ónix mandó a Pushover y a la app (sin red de verdad)."""
    def __init__(self, cel, push_n=1, pushover_ok=True):
        self.pushover, self.push, self.cancelados, self.consultas = [], [], [], []
        self.push_n, self.pushover_ok, self.atendida = push_n, pushover_ok, False
        self._n = 0
        self._candado = threading.Lock()
        cel._form = self._form
        cel.push_web = self._push_web

        def atendida(cfg, recibo):
            self.consultas.append(recibo)
            return True if self.atendida else False
        cel.pushover_atendida = atendida

    def _form(self, url, campos, timeout=10):
        with self._candado:
            if url.endswith("/messages.json"):
                if not self.pushover_ok:
                    raise OSError("sin red")
                self._n += 1
                self.pushover.append(dict(campos))
                return {"status": 1, "receipt": f"R{self._n}"}
            if "/cancel.json" in url:
                self.cancelados.append(url.split("/receipts/")[1].split("/")[0])
                return {"status": 1}
            if url.endswith("/users/validate.json"):
                ok = str(campos.get("user", "")).startswith("u") and str(campos.get("token", "")).startswith("t")
                return {"status": 1 if ok else 0, "errors": [] if ok else ["user key is invalid"]}
        return {}

    def _push_web(self, cfg, titulo, texto, id_="", alarma=True, insistir=False, tema=None, ttl=1800, abrir=None):
        self.push.append({"titulo": titulo, "texto": texto, "id": id_, "alarma": alarma})
        return self.push_n

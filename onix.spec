# PyInstaller: genera Onix.exe (carpeta dist/Onix). Lo corre CONSTRUIR_EXE.bat.
# Nota: va en modo carpeta (onedir), no un solo archivo, porque QtWebEngine lo necesita.
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

datas = [
    ("ui", "ui"),
    ("modelos", "modelos"),
    ("config.defaults.json", "."),
    ("onix.ico", "."),
]
binaries = []
hiddenimports = [
    "faster_whisper", "ctranslate2", "vosk", "sounddevice", "edge_tts",
    "pyttsx3", "pyttsx3.drivers", "pyttsx3.drivers.sapi5", "comtypes",
    "keyboard", "webrtcvad", "PIL", "PIL.ImageGrab", "claude_agent_sdk",
    "nucleo", "nucleo.rutas", "nucleo.jarvis", "nucleo.ajustes", "nucleo.voz", "nucleo.acciones",
    "nucleo.cerebro", "nucleo.permisos", "nucleo.al_cel", "nucleo.uso", "nucleo.inicio", "nucleo.spotify",
    "nucleo.sistema", "nucleo.claude_sesiones", "nucleo.pantalla", "nucleo.office", "nucleo.actualizar",
    "nucleo.recordatorios", "nucleo.rutinas", "nucleo.clima", "nucleo.controles", "nucleo.audio", "nucleo.wa_audio", "nucleo.celular", "av",
    "nucleo.memoria", "nucleo.dinero", "nucleo.google", "nucleo.notificaciones", "nucleo.pestanas", "nucleo.medios", "nucleo.whatsapp", "nucleo.portapapeles", "nucleo.escuela", "nucleo.huella", "nucleo.redaccion", "nucleo.gastos", "nucleo.horas", "nucleo.enfoque", "nucleo.ocr", "nucleo.grabadora", "nucleo.sin_contestar", "winrt.windows.media.ocr", "winrt.windows.graphics.imaging", "winrt.windows.storage.streams", "winrt.windows.globalization", "pyaudiowpatch", "winrt.windows.media.control", "winrt.windows.foundation", "winrt.windows.foundation.collections", "icalendar", "recurring_ical_events",
    "win32cred",
]

# recoger datos/binarios de las librerías pesadas
for paquete in ("ctranslate2", "faster_whisper", "vosk", "edge_tts", "sounddevice"):
    try:
        d, b, h = collect_all(paquete)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass

block_cipher = None

a = Analysis(
    ["app.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib"],
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Onix",
    debug=False,
    strip=False,
    upx=False,
    console=False,          # sin ventana negra
    icon="onix.ico",
)
coll = COLLECT(
    exe, a.binaries, a.zipfiles, a.datas,
    strip=False, upx=False, name="Onix",
)

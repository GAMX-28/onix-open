"""El chat de la app ve el trabajo en vivo, como Claude (nucleo/progreso.py): los pasos de una orden con su frase,
✓ / ✗ y lo último que dijo cada comando (sin secretos), el permiso en la burbuja, «[[orden:ID]]» cuando tarda, la
nube pasando /app/orden/progreso a la compu que la hace y las tarjetas de permiso viejas que ya no salen."""
import asyncio
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from nucleo import progreso as PR  # noqa: E402


@pytest.fixture(autouse=True)
def limpio():
    PR._reiniciar()
    yield
    PR._reiniciar()


# ------------------------------------------------------------------ frases y filtro
def test_frases_que_se_entienden():
    assert PR.frase("Bash", {"command": "npm run build"}) == "Corriendo npm run build"
    assert PR.frase("Bash", {"command": "git status", "description": "ver qué cambió"}) == "Ver qué cambió"
    assert PR.frase("Read", {"file_path": "/Users/alex/dev/onix/app.py"}) == "Leyendo app.py"
    assert PR.frase("mcp__onix__en_tu_compu", {"orden": "abre Excel", "compu": "Mac mini"}).startswith("Pasándoselo a Mac mini")
    assert PR.frase("mcp__onix__clima", {}) == "Viendo el clima"
    assert PR.frase("mcp__onix__algo_nuevo", {}) == "Usando algo nuevo"
    # un comando con una llave adentro no la enseña en la frase
    assert "sk-ant" not in PR.frase("Bash", {"command": "curl -H 'x-api-key: sk-ant-api03-abcdefghijklmnopqrstu' x"})  # secreto-ok (falsa, de prueba)


def test_filtro_quita_secretos_e_invisibles():
    sucio = ("listo\x1b[32m ok\x1b[0m​\nTOKEN=ghp_abcdefghijklmnopqrstuvwxyz0123\npassword: hunter2hunter\n"
             "https://alex:contra@github.com/x\nAKIAABCDEFGHIJKLMNOP\n\U000E0041oculto")  # secreto-ok (falsas, de prueba)
    t = PR.limpiar(sucio, 2000)
    for malo in ("ghp_", "hunter2", "contra@", "AKIA", "​", "\x1b", "\U000E0041"):
        assert malo not in t, malo
    assert "listo ok" in t and "password: •••" in t
    assert PR.ultimas_lineas("a\n\nb\nc\nd\n") == ["b", "c", "d"]


def test_tope_de_eventos_y_ordenes():
    oid = PR.nueva("larga")
    for i in range(200):
        PR.paso(oid, f"t{i}", "Bash", {"command": f"echo {i}"})
        PR.fin_paso(oid, f"t{i}", False, str(i))
    r = PR.leer(oid)
    assert len(r["eventos"]) <= PR._MAX_EVENTOS and r["eventos"][-1]["tipo"] == "fin_paso"
    for _ in range(PR._MAX_ORDENES + 5):
        PR.nueva("x")
    assert len(PR._ordenes) <= PR._MAX_ORDENES


# ------------------------------------------------------------------ una orden con 4 herramientas (el SDK de verdad)
def test_orden_con_cuatro_herramientas_da_los_eventos_en_orden(monkeypatch):
    sdk = pytest.importorskip("claude_agent_sdk")
    from nucleo import jarvis as J
    from nucleo import platica as PL
    monkeypatch.setattr(PL, "agregar", lambda *a, **k: None)

    def texto(t):
        return sdk.StreamEvent("u", "s", {"type": "content_block_delta", "delta": {"type": "text_delta", "text": t}})

    def herramienta(i, nombre, entrada):
        return [sdk.StreamEvent("u", "s", {"type": "content_block_start", "content_block": {"type": "tool_use"}}),
                sdk.AssistantMessage([sdk.ToolUseBlock(f"t{i}", nombre, entrada)], "m")]

    def resultado(i, txt, error=False):
        return sdk.UserMessage([sdk.ToolResultBlock(f"t{i}", txt, error)])

    mensajes = [texto("Va, lo hago en tu Mac. "),
                *herramienta(1, "Bash", {"command": "cd ~/dev/onix && git status"}), resultado(1, "M app.py\nM jarvis.py"),
                *herramienta(2, "Bash", {"command": "git restore app.py"}), resultado(2, "listo\nTOKEN=ghp_abcdefghijklmnopqrstuvwxyz0123"),
                *herramienta(3, "Read", {"file_path": "/x/VERSION"}), resultado(3, "No existe", True),
                *herramienta(4, "mcp__onix__mensaje_al_celular", {"texto": "ya"}), resultado(4, [{"type": "text", "text": "Mandado"}]),
                texto("Listo, ya quedó."),
                sdk.ResultMessage("success", 1, 1, False, 1, "s", result="Listo, ya quedó.")]

    class Cliente:
        async def query(self, t):
            pass

        async def receive_response(self):
            for m in mensajes:
                yield m

    frases_isla = []
    app = types.SimpleNamespace(estado=lambda v, t=None: frases_isla.append((v, t)), cerebro=None)
    oid = PR.nueva("haz 4 cosas en la Mac")
    j = types.SimpleNamespace(cliente=Cliente(), turnos=1, _ultimo_t=time.time(), _borrar=False, _reconectar=False,
                              _modelo_para=lambda t: "m", _modelo_actual="m", origen="cel", canal="iPhone", app=app,
                              cfg={}, _orden_progreso=oid, _se_acabaron_creditos=lambda t: False)
    r = asyncio.run(J.Jarvis._preguntar_una_vez(j, "haz 4 cosas", lambda t: None, lambda f: None))
    assert r == "Listo, ya quedó."
    ev = PR.leer(oid)["eventos"]
    assert [(e["tipo"], e.get("id")) for e in ev] == [
        ("nota", None), ("paso", "t1"), ("fin_paso", "t1"), ("paso", "t2"), ("fin_paso", "t2"),
        ("paso", "t3"), ("fin_paso", "t3"), ("paso", "t4"), ("fin_paso", "t4")]
    assert ev[0]["texto"] == "Va, lo hago en tu Mac."
    assert [e["ok"] for e in ev if e["tipo"] == "fin_paso"] == [True, True, False, True]
    assert ev[1]["frase"] == "Corriendo cd ~/dev/onix && git status" and ev[5]["frase"] == "Leyendo VERSION"
    assert ev[2]["salida"] == ["M app.py", "M jarvis.py"]
    assert "ghp_" not in json.dumps(ev)                                # la llave no llega a la app
    assert PR.leer(oid)["escribe"] == "Listo, ya quedó."               # lo que va escribiendo, en vivo
    assert ("trabajando", "Corriendo git restore app.py") in frases_isla   # la isla dice el paso de ahora
    PR.fin(oid, r)
    fin = PR.leer(oid, desde=ev[-1]["n"])
    assert fin["estado"] == "listo" and fin["respuesta"] == r and fin["pasos"] == 4
    assert [e["tipo"] for e in fin["eventos"]] == ["fin"]


# ------------------------------------------------------------------ app.py + pin.py (con lo nativo de mentiras)
def _app_y_puente(codigo):
    pre = (
        "import sys, os, types, importlib.abc, importlib.machinery, threading, json, time\n"
        "from unittest.mock import MagicMock\n"
        "R = {'PySide6','shiboken6','pyaudio','sounddevice','edge_tts','pystray','keyboard','pynput','win32api','win32con',"
        "'win32gui','comtypes','pycaw','faster_whisper','openwakeword','webrtcvad','pyttsx3','winsdk','psutil','mss',"
        "'pyperclip','playwright','AppKit','Foundation','Quartz','objc'}\n"
        "class F(importlib.abc.MetaPathFinder, importlib.abc.Loader):\n"
        "    def find_spec(self, n, p, t=None):\n"
        "        if n.split('.')[0] in R: return importlib.machinery.ModuleSpec(n, self, is_package=True)\n"
        "    def create_module(self, s):\n"
        "        m = MagicMock(name=s.name); m.__path__ = []; m.__spec__ = s; m.__name__ = s.name; return m\n"
        "    def exec_module(self, m): pass\n"
        "sys.meta_path.insert(0, F())\n"
        "import app\n"
        "from nucleo import pin as PN, progreso as PR\n"
        "c = app.Cerebro.__new__(app.Cerebro)\n"
        "c.jarvis = types.SimpleNamespace(_borrar=False, canal=None)\n"
        "c.permiso_evento = {}; c.permiso_respuesta = {}; c._permiso_abierto = None\n"
        "c.cancelar = threading.Event(); c.estado = lambda *a, **k: None; c.puente = MagicMock()\n"
        "c._parar_todo = lambda: PARADO.append(1)\n"
        "PARADO, AVISOS = [], []\n"
        "class Cel:\n"
        "    captura = None; captura_app = False\n"
        "    def mandar(self, texto, directo=False, **k):\n"
        "        if self.captura is not None and not directo: self.captura.append(texto); return 'respuesta'\n"
        "        AVISOS.append(texto)\n"
        "    def permiso(self, *a, **k): pass\n"
        "    def cerrar_permiso(self, *a, **k): pass\n"
        "c.cel = Cel()\n"
        "def larga(t, o):\n"                    # lo que haría jarvis: 4 pasos, cada uno tarda
        "    oid = PR.del_hilo()\n"
        "    for i in range(4):\n"
        "        PR.paso(oid, f't{i}', 'Bash', {'command': f'paso {i}'}); time.sleep(SEG); PR.fin_paso(oid, f't{i}', i == 2, f'salió {i}')\n"
        "    c.cel.mandar('Listo, hice los 4 pasos.')\n"
        "SEG = 0.05\n"
        "c._procesar = larga\n"
        "P = PN.PuentePin.__new__(PN.PuentePin); P.cerebro = c; P.puerto = 8766; P.token = ''\n"
        "P._pc_por_tailscale = lambda: None\n"
    )
    env = {**os.environ, "HOME": tempfile.mkdtemp(prefix="onix-app-"), "PYTHONPATH": str(RAIZ)}
    env.pop("ONIX_NUBE", None)
    r = subprocess.run([sys.executable, "-c", pre + codigo], capture_output=True, text=True, env=env, cwd=str(RAIZ),
                       timeout=120)
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_orden_rapida_contesta_como_siempre():
    out = _app_y_puente("print(json.dumps({'r': P.texto_del_cel('haz algo', 'app', progreso=True)}))\n")
    assert out["r"] == "Listo, hice los 4 pasos."                    # acabó en menos de 4 s: sin burbuja


def test_orden_larga_regresa_marca_y_cuenta_como_va():
    out = _app_y_puente(
        "SEG = 1.3\n"
        "t0 = time.time(); r = P.texto_del_cel('5 comandos en la Mac', 'app', progreso=True); tardo = time.time() - t0\n"
        "oid = r.split(':')[1].rstrip(']')\n"
        "vistos, n = [], 0\n"
        "while True:\n"
        "    x = P.progreso_orden({'id': oid, 'desde': n}); vistos += x['eventos']; n = x['n']\n"
        "    if x['estado'] != 'trabajando': break\n"
        "    time.sleep(0.2)\n"
        "print(json.dumps({'r': r, 'tardo': tardo, 'tipos': [e['tipo'] for e in vistos], 'oks': [e.get('ok') for e in vistos if e['tipo'] == 'fin_paso'],"
        " 'x': x, 'avisos': AVISOS}))\n")
    assert out["r"].startswith("[[orden:") and out["tardo"] < 6           # ya no bloquea 50 s
    assert out["tipos"] == ["paso", "fin_paso"] * 4 + ["fin"]
    assert out["oks"] == [True, True, False, True]
    assert out["x"]["estado"] == "listo" and out["x"]["respuesta"] == "Listo, hice los 4 pasos."
    assert out["avisos"] == []                                             # lo estabas viendo: no llega como aviso


def test_si_cerraste_la_app_llega_como_aviso():
    out = _app_y_puente(
        "SEG = 1.3\n"
        "r = P.texto_del_cel('5 comandos en la Mac', 'app', progreso=True)\n"
        "oid = r.split(':')[1].rstrip(']')\n"
        "while PR.estado_de(oid) == 'trabajando': time.sleep(0.2)\n"          # nadie pregunta cómo va
        "time.sleep(0.3)\n"
        "print(json.dumps({'avisos': AVISOS}))\n")
    assert out["avisos"] == ["Listo, hice los 4 pasos."]


def test_detener_desde_la_burbuja():
    out = _app_y_puente(
        "SEG = 1.5\n"
        "r = P.texto_del_cel('algo largo', 'app', progreso=True)\n"
        "oid = r.split(':')[1].rstrip(']')\n"
        "x = P.progreso_orden({'id': oid, 'accion': 'detener'})\n"
        "print(json.dumps({'estado': x['estado'], 'parado': len(PARADO)}))\n")
    assert out == {"estado": "detenida", "parado": 1}


def test_si_que_contesta_el_permiso_sigue_la_misma_burbuja():
    out = _app_y_puente(
        "oid = PR.nueva('deshaz los cambios'); PR.soltar_hilo()\n"
        "ev = threading.Event(); c.permiso_evento[7] = ev; c._permiso_abierto = (7, 'Deshacer cambios de un proyecto', 'cel')\n"
        "r = P.texto_del_cel('sí', 'app', progreso=True)\n"
        "print(json.dumps({'r': r, 'oid': oid, 'ok': c.permiso_respuesta.get(7)}))\n")
    assert out["ok"] is True
    assert out["r"] == f"Va, sigo.[[orden:{out['oid']}]]"                 # antes: «Va.» y nada más


def test_atajo_y_app_vieja_no_cambian():
    out = _app_y_puente("print(json.dumps({'r': P.texto_del_cel('haz algo', 'app')}))\n")   # sin progreso
    assert out["r"] == "Listo, hice los 4 pasos."


def test_en_la_nube_pregunta_a_la_compu_que_la_hace():
    out = _app_y_puente(
        "os.environ['ONIX_NUBE'] = '1'\n"
        "pedidos = []\n"
        "def a_la_pc(ip, metodo, ruta, datos=None, espera=12):\n"
        "    pedidos.append([ip, ruta, datos]); return {'ok': True, 'id': datos['id'], 'estado': 'trabajando', 'eventos': [], 'n': 3}\n"
        "P._a_la_pc = a_la_pc; P._orden_en = {'abc123def456': '100.64.0.7'}\n"
        "P._pc_por_tailscale = lambda: '100.64.0.9'\n"
        "x = P.progreso_orden({'id': 'abc123def456', 'desde': 2})\n"
        "print(json.dumps({'x': x, 'pedidos': pedidos}))\n")
    assert out["pedidos"] == [["100.64.0.7", "/cel/orden/progreso", {"id": "abc123def456", "desde": 2, "accion": ""}]]
    assert out["x"]["n"] == 3


# ------------------------------------------------------------------ las tarjetas de permiso viejas
def test_tarjeta_de_permiso_que_ya_no_existe_no_sale(monkeypatch, tmp_path):
    from nucleo import al_cel as AC
    monkeypatch.setattr(AC, "ARCHIVO", tmp_path / "avisos.json")
    monkeypatch.setattr(AC.AlCel, "_push", lambda *a, **k: None)
    app = types.SimpleNamespace(permiso_evento={9: threading.Event()})
    cel = AC.AlCel({}, app=app)
    cel.permiso(4, "Deshacer cambios de un proyecto")                 # quedó de antes: Ónix ya no la espera
    cel.permiso(9, "Mandar un correo")
    assert [p["id"] for p in cel.estado()["permisos"]] == [9]
    app.permiso_evento.clear()
    assert cel.estado()["permisos"] == []


# ------------------------------------------------------------------ la nube pasa /app/orden/progreso tal cual
TOKEN, CLAVE = "t" * 32, "clave-de-prueba-12"


def _libre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def test_nube_pasa_el_progreso_de_la_orden():
    llegaron = []

    class Puente(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            cuerpo = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            llegaron.append((self.path, self.headers.get("Authorization"), json.loads(cuerpo or b"{}")))
            if self.path == "/cel/texto":
                c, tipo = b"[[orden:abc123def456]]", "text/plain; charset=utf-8"
            else:
                c = json.dumps({"ok": True, "id": "abc123def456", "estado": "trabajando", "n": 2, "eventos": [
                    {"n": 1, "tipo": "paso", "id": "t1", "frase": "Corriendo git status"},
                    {"n": 2, "tipo": "fin_paso", "id": "t1", "ok": True, "salida": ["M app.py"]}]}).encode()
                tipo = "application/json"
            self.send_response(200)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(c)))
            self.end_headers()
            self.wfile.write(c)

    ppuente = _libre()
    srv = ThreadingHTTPServer(("127.0.0.1", ppuente), Puente)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    tmp = Path(tempfile.mkdtemp(prefix="onix_progreso_"))
    shutil.copytree(RAIZ / "nube", tmp / "nube", ignore=shutil.ignore_patterns(
        "nube.json", "*.db", "*.db-*", "secretos", "__pycache__", "clientes.json"))
    shutil.copytree(RAIZ / "nucleo", tmp / "nucleo", ignore=shutil.ignore_patterns("__pycache__"))
    (tmp / "casa").mkdir()
    puerto = _libre()
    env = {**os.environ, "ONIX_HOST": "127.0.0.1", "ONIX_TOKEN": TOKEN, "ONIX_CLAVE_PANEL": CLAVE,
           "ONIX_PUERTO": str(puerto), "ONIX_DB": str(tmp / "p.db"), "HOME": str(tmp / "casa"),
           "PYTHONUNBUFFERED": "1", "ONIX_PUENTE_PUERTO": str(ppuente), "ONIX_BIBLIOTECA_PUERTO": str(_libre())}
    log = open(tmp / "s.salida", "wb")
    p = subprocess.Popen([sys.executable, "-I", str(tmp / "nube" / "servidor.py")], cwd=tmp / "nube", env=env,
                         stdout=log, stderr=subprocess.STDOUT)
    try:
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", puerto), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.1)

        def pedir(ruta, cuerpo, galleta=None, tipo="application/json"):
            c = http.client.HTTPConnection("127.0.0.1", puerto, timeout=20)
            h = {"X-Onix": "1", "Content-Type": tipo,
                 "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Version/18.0 Mobile/15E148 Safari/604.1"}
            if galleta:
                h["Cookie"] = galleta
            c.request("POST", ruta, cuerpo, h)
            r = c.getresponse()
            return r, r.read()

        r, _ = pedir("/entrar", f"clave={CLAVE}".encode(), tipo="application/x-www-form-urlencoded")
        assert r.status == 303
        galleta = "; ".join(v.split(";")[0] for k, v in r.getheaders() if k.lower() == "set-cookie" and "Max-Age=0" not in v)
        r, d = pedir("/app/orden", json.dumps({"texto": "5 comandos en la Mac", "desde": "app", "progreso": True}).encode(), galleta)
        assert r.status == 200 and d == b"[[orden:abc123def456]]"
        r, d = pedir("/app/orden/progreso", json.dumps({"id": "abc123def456", "desde": 0}).encode(), galleta)
        assert r.status == 200
        import gzip
        j = json.loads(gzip.decompress(d) if d[:2] == b"\x1f\x8b" else d)
        assert [e["tipo"] for e in j["eventos"]] == ["paso", "fin_paso"] and j["eventos"][1]["salida"] == ["M app.py"]
        rutas = [x[0] for x in llegaron]
        assert rutas == ["/cel/texto", "/cel/orden/progreso"]
        assert llegaron[0][2]["progreso"] is True                         # la marca de la app nueva llega a tu compu
        assert llegaron[1][1] == f"Bearer {TOKEN}" and llegaron[1][2] == {"id": "abc123def456", "desde": 0}
        r, d = pedir("/app/orden/progreso", b"{}")                         # sin sesión no llega a tu compu
        assert len(llegaron) == 2 and b"eventos" not in d, (r.status, d[:200])
    finally:
        p.terminate()
        p.wait(5)
        srv.shutdown()
    salida = (tmp / "s.salida").read_text(errors="ignore")
    assert "Traceback" not in salida, salida[-3000:]

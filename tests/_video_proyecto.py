"""Prueba del video de Proyectos: vista previa, Range en la compu, rutas fuera de la carpeta, el proxy de la nube por
pedazos y las versiones. La corre tests/test_video_proyecto.py en otro proceso (cambia HOME y ONIX_NUBE).
python3 tests/_video_proyecto.py <raiz del repo> <carpeta temporal>"""
import json, os, subprocess, sys, tempfile, threading, time, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RAIZ = sys.argv[1]
modo = "compu" if len(sys.argv) > 2 and sys.argv[2] == "compu" else "todo"
sys.path.insert(0, RAIZ)
os.environ["HOME"] = sys.argv[3] if len(sys.argv) > 3 and modo == "compu" else (sys.argv[2] if modo != "compu" else "")
os.makedirs(os.environ["HOME"], exist_ok=True)
CASA = Path(os.environ["HOME"])

from nucleo import proyectos as PR
from nucleo import pin as P


class FalsoPuente:
    token = "t-casa"
    puerto = 0

    def __init__(self, compus=None):
        self._c = compus or []

    def token_app(self):
        return "t-app"

    def _compus_de_trabajo(self):
        return self._c

    def _a_la_pc(self, ip, metodo, ruta, datos=None, espera=12):
        req = urllib.request.Request(f"http://{ip}:{COMPU_PUERTO[0]}{ruta}", data=json.dumps(datos).encode(), method=metodo,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=espera) as r:
            return json.loads(r.read())


COMPU_PUERTO = [0]


def servidor(puente):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, obj, codigo=200):
            b = json.dumps(obj).encode()
            self.send_response(codigo)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            from urllib.parse import parse_qs, urlparse
            return P._servir_video(self, puente, parse_qs(urlparse(self.path).query))

        def do_POST(self):
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            return self._json(PR.atender(d))
    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def preparar():
    carpeta = CASA / "proy"
    (carpeta / "salida").mkdir(parents=True, exist_ok=True)
    final = carpeta / "salida" / "final.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=1920x1080:rate=30:duration=6",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-c:v", "libx264", "-preset", "ultrafast",
                    "-c:a", "aac", "-shortest", str(final)], check=True)
    vp = PR.vista_previa(final, carpeta / "salida")
    assert vp["previa"] and vp["previa"].exists() and vp["poster"].exists(), vp
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height", "-of", "json", str(vp["previa"])],
                       capture_output=True, text=True)
    st = json.loads(r.stdout)["streams"]
    v = [x for x in st if x.get("width")][0]
    assert v["codec_name"] == "h264" and v["width"] == 1280 and v["height"] == 720, v
    assert any(x["codec_name"] == "aac" for x in st), st
    with open(vp["previa"], "rb") as f:                       # +faststart: el moov va antes del mdat
        cab = f.read(4096)
    assert cab.find(b"moov") != -1 and (cab.find(b"mdat") == -1 or cab.find(b"moov") < cab.find(b"mdat")), "sin faststart"
    (CASA / "fuera.txt").write_text("secreto")
    d = {"p1": {"id": "p1", "nombre": "Prueba", "carpeta": str(carpeta), "estado": "listo", "archivos": [],
                "resultado": {"archivo_final": "salida/final.mp4", "previa": "salida/.vista_previa.mp4",
                              "poster": "salida/.poster.jpg", "clase": "video"},
                "versiones": [{"n": 1, "previa": "../../fuera.txt", "final": "../fuera.txt"}]}}
    PR._escribir(d)
    print("vista previa ok:", vp["previa"].stat().st_size, "bytes")


def pedir(url, rango=None):
    h = {"Range": rango} if rango else {}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


if modo == "compu":                                          # el proceso de la compu (sin ONIX_NUBE)
    s = servidor(FalsoPuente())
    print(s.server_address[1], flush=True)
    time.sleep(120)
    sys.exit()

preparar()
s = servidor(FalsoPuente())
base = f"http://127.0.0.1:{s.server_address[1]}"
tam = (CASA / "proy" / "salida" / ".vista_previa.mp4").stat().st_size
st, h, b = pedir(base + "/?id=p1&v=previa", "bytes=0-1023")
assert st == 206 and len(b) == 1024 and h["Content-Range"] == f"bytes 0-1023/{tam}", (st, h)
st, h, b = pedir(base + "/?id=p1&v=previa", "bytes=-500")
assert st == 206 and len(b) == 500 and h["Content-Range"] == f"bytes {tam-500}-{tam-1}/{tam}", (st, h)
st, h, b = pedir(base + "/?id=p1&v=previa")
assert st == 200 and len(b) == tam and h["Content-Type"] == "video/mp4"
st, h, b = pedir(base + "/?id=p1&v=previa", f"bytes={tam+10}-")
assert st == 416, st
st, h, b = pedir(base + "/?id=p1&v=final&bajar=1")
assert st == 200 and "attachment" in h.get("Content-Disposition", ""), h
st, h, b = pedir(base + "/?id=p1&v=poster")
assert st == 200 and h["Content-Type"] == "image/jpeg"
for q in ("?id=p1&v=previa&ver=1", "?id=p1&v=final&ver=1", "?id=..%2Fx&v=previa", "?id=p1&v=../../fuera.txt", "?id=nope&v=previa"):
    st, h, b = pedir(base + "/" + q)
    assert st == 404 and b"secreto" not in b, (q, st, b[:80])
print("compu: Range 0-1023, -500, completo, 416, bajar, póster y 404 fuera de la carpeta ok")

# la nube: proxy a una compu en otro proceso (sin ONIX_NUBE), por pedazos
os.environ["ONIX_NUBE"] = "1"
proc = subprocess.Popen([sys.executable, __file__, RAIZ, "compu", str(CASA)], stdout=subprocess.PIPE, text=True, env={**os.environ, "ONIX_NUBE": ""})
COMPU_PUERTO[0] = int(proc.stdout.readline())
P._PEDAZO_VIDEO = 100_000                                   # pedazos chicos para que pase por varias vueltas
P._TUN.puerto = lambda ip, defecto: COMPU_PUERTO[0]
nube = servidor(FalsoPuente([("c1", "Mac", "127.0.0.1")]))
nb = f"http://127.0.0.1:{nube.server_address[1]}"
completo = (CASA / "proy" / "salida" / ".vista_previa.mp4").read_bytes()
st, h, b = pedir(nb + "/?compu=c1&id=p1&v=previa", "bytes=0-1023")
assert st == 206 and b == completo[:1024] and h["Content-Range"] == f"bytes 0-1023/{tam}", (st, h)
st, h, b = pedir(nb + "/?compu=c1&id=p1&v=previa", "bytes=-500")
assert st == 206 and b == completo[-500:], st
st, h, b = pedir(nb + "/?compu=c1&id=p1&v=previa")
assert st == 200 and b == completo, (st, len(b), tam)
st, h, b = pedir(nb + "/?compu=otra&id=p1&v=previa")
assert st == 503, st
st, h, b = pedir(nb + "/?compu=c1&id=p1&v=final&ver=1")
assert st == 404 and b"secreto" not in b, st
proc.kill()
print(f"nube: proxy por pedazos ({tam} bytes en vueltas de {P._PEDAZO_VIDEO}), Range, compu apagada 503 y 404 ok")

# versiones: pedir cambios guarda la de ahora como v1
os.environ.pop("ONIX_NUBE")
PR._poner("p1", versiones=[])
PR._guardar_version("p1")
p = PR._get("p1")
v = p["versiones"][0]
assert v["n"] == 1 and v["final"].startswith("salida/versiones/v1/") and v["previa"].endswith(".vista_previa.mp4"), v
ruta, tipo = PR.ruta_de("p1", "previa", "1")
assert ruta and ruta.exists() and tipo == "video/mp4"
r = PR._resumen(p, detalle=True)
assert r["versiones"][0]["n"] == 1 and r["versiones"][0]["previa"]
print("versiones ok")
print("TODO BIEN")

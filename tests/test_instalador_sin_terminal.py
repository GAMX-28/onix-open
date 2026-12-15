"""Lo que batallamos con el primer cliente: el instalador abría una terminal que pedía dirección y código, traía código
viejo, Cloudflare frenaba la conexión sin decir nada, wmic ya no existe en Windows 11 y «Encima de todo» se quedaba
esperando permiso para siempre."""
import io
import json
import subprocess
import types
import zipfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent


def test_el_instalador_no_pregunta_nada_en_una_terminal():
    ps1 = (RAIZ / "instalar.ps1").read_text(encoding="utf-8-sig")
    assert "Read-Host" not in ps1 and "input(" not in ps1
    for paso in ("python", "entorno", "al_dia", "librerias", "voz", "whisper", "claude", "conectar", "mcp", "inicio"):
        assert f'"{paso}"' in ps1
    assert 'ErrorActionPreference = "Continue"' in ps1        # un aviso de pip ya no tumba el paso
    iss = (RAIZ / "instalador" / "onix.iss").read_text(encoding="utf-8-sig")
    assert "-WindowStyle Hidden" in iss and "SW_HIDE" in iss and "ewWaitUntilTerminated" in iss
    assert "ProgressGauge.Position" in iss and "StatusLabel.Caption" in iss
    assert "CreateInputQueryPage" in iss                       # sin el código en el nombre: una página, no una terminal
    assert iss.count("Paso('") == 10 and "postinstall" in iss
    assert 'Filename: "powershell.exe"' not in iss             # nada de la ventana azul


def test_sin_acentos_raros_en_los_scripts_de_windows():
    for rel in ("instalar.ps1", "herramientas/encima_de_todo.ps1"):
        crudo = (RAIZ / rel).read_bytes()
        crudo[3:].decode("ascii") if crudo.startswith(b"\xef\xbb\xbf") else crudo.decode("ascii")   # sin BOM: solo ASCII


def test_vincular_dice_claro_cuando_algo_de_en_medio_frena():
    import vincular as V
    assert V.motivo_http(403, b'{"error": "Ese c\\u00f3digo no sirve"}') == "Ese código no sirve"
    texto = V.motivo_http(403, b"<html>Cloudflare</html>")
    assert "Cloudflare" in texto and "403" in texto
    assert "500" in V.motivo_http(500, b"")
    fuente = (RAIZ / "vincular.py").read_text(encoding="utf-8")
    assert '"User-Agent": NS.UA' in fuente


def _zip_onix(ruta, version):
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("onix/app.py", f'VERSION = "{version}"\n')
        z.writestr("onix/vincular.py", "# nuevo\n")
        z.writestr("onix/config.json", '{"no": "tocar"}')


def test_el_instalador_baja_la_version_mas_nueva(tmp_path, monkeypatch):
    import instalador_al_dia as AD
    from nucleo import actualizar as AC
    from nucleo import firma as F
    destino = tmp_path / "Onix"
    destino.mkdir()
    (destino / "app.py").write_text('VERSION = "5.10"\n')
    (destino / "config.json").write_text('{"mio": 1}')
    zip_ = tmp_path / "nube.zip"
    _zip_onix(zip_, "5.64")
    monkeypatch.setattr(AD, "version_local", lambda: "5.10")
    monkeypatch.setattr(AC, "version_en_zip", lambda z=None: "5.64")
    pedidas = []

    class R(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def abrir(req, timeout=0):
        u = req.full_url
        pedidas.append(u)
        if u.endswith("/descargar/hay"):
            return R(json.dumps({"hay": True, "actualizacion": "5.64"}).encode())
        if ".zip.firma" in u:
            return R(b"firma")
        return R(zip_.read_bytes())
    monkeypatch.setattr(F, "revisar_zip", lambda z, v, f=None: (False, "no es de GAMZ"))
    ok, texto = AD.poner_al_dia("fernando.onixpin.com", destino, abrir=abrir, decir=lambda t: None)
    assert not ok and "firma" in texto and "5.10" in (destino / "app.py").read_text()   # sin firma no toca nada
    assert pedidas[0] == "https://fernando.onixpin.com/descargar/hay"
    monkeypatch.setattr(F, "revisar_zip", lambda z, v, f=None: (True, ""))
    ok, texto = AD.poner_al_dia("fernando.onixpin.com", destino, abrir=abrir, decir=lambda t: None)
    assert ok and "5.64" in texto
    assert "5.64" in (destino / "app.py").read_text() and (destino / "vincular.py").exists()
    assert json.loads((destino / "config.json").read_text()) == {"mio": 1}               # lo tuyo no se toca
    monkeypatch.setattr(AD, "version_local", lambda: "5.64")
    ok, texto = AD.poner_al_dia("fernando.onixpin.com", destino, abrir=abrir, decir=lambda t: None)
    assert ok and "más nueva" in texto
    assert AD.main([]) == 0                                    # sin dirección no truena el instalador


def test_sin_wmic_pregunta_por_powershell(monkeypatch):
    import aplicar_actualizacion as AA
    llamadas = []

    def correr(cmd, **k):
        llamadas.append(cmd[0])
        if cmd[0] == "wmic":
            raise FileNotFoundError("[WinError 2]")
        return types.SimpleNamespace(stdout="123|C:\\Users\\x\\AppData\\Local\\Onix\\.venv\\Scripts\\pythonw.exe app.py\n"
                                            "basura\n456|python otra.py\n", returncode=0)
    monkeypatch.setattr(AA.subprocess, "run", correr)
    lista = AA.procesos_python()
    assert llamadas == ["wmic", "powershell"]
    assert lista[0][0] == 123 and "app.py" in lista[0][1] and lista[1][0] == 456 and len(lista) == 2


def test_encima_de_todo_no_se_queda_esperando_para_siempre(monkeypatch, tmp_path):
    from nucleo import arriba as AR
    assert AR.ESPERA <= 300
    texto = AR.sin_respuesta("EN:Firmando el lanzador")
    assert "Firmando el lanzador" in texto and "antivirus" in texto
    monkeypatch.setattr(AR.sys, "platform", "win32")
    monkeypatch.setattr(AR.tempfile, "gettempdir", lambda: str(tmp_path))

    def colgado(*a, **k):
        (tmp_path / f"onix-encima-{AR.os.getpid()}.txt").write_text("EN:Firmando el lanzador", encoding="utf-8")
        raise subprocess.TimeoutExpired("powershell", AR.ESPERA)
    monkeypatch.setattr(AR.subprocess, "run", colgado)
    ok, texto = AR.cambiar()
    assert not ok and "Firmando el lanzador" in texto

    def a_medias(*a, **k):
        (tmp_path / f"onix-encima-{AR.os.getpid()}.txt").write_text("EN:Copiando el lanzador", encoding="utf-8")
        return types.SimpleNamespace(returncode=0)
    monkeypatch.setattr(AR.subprocess, "run", a_medias)
    ok, texto = AR.cambiar()
    assert not ok and "Copiando" in texto


def test_abrir_al_prender_la_pc_desde_la_app():
    from nucleo import ajustes_cel as AC
    assert "abrir_al_iniciar" in AC.CLAVES
    jsx = (RAIZ / "app_cel" / "src" / "ajustes.jsx").read_text(encoding="utf-8")
    assert 'poner("abrir_al_iniciar", v)' in jsx and "Abrir al prender la PC" in jsx
    app = (RAIZ / "app.py").read_text(encoding="utf-8")
    assert 'clave == "abrir_al_iniciar"' in app and "I.poner_en_inicio(bool(valor))" in app


def test_hay_paso_para_conectar_la_compu():
    """Al primer cliente le tuvieron que explicar cómo conectar su compu: no había ningún paso."""
    bv = (RAIZ / "app_cel" / "src" / "bienvenida.jsx").read_text(encoding="utf-8")
    assert 'id: "tu_pc"' in bv and "function PasoCompu" in bv and 'api("/app/vincular", { instalador: true })' in bv
    aj = (RAIZ / "nucleo" / "ajustes.py").read_text(encoding="utf-8")
    assert 'self._grupo("Conecta esta PC con tu Ónix")' in aj and "def sin_nube" in aj
    assert "QTimer.singleShot(1500, self._reiniciar)" in aj           # conectada: se reinicia sola
    app = (RAIZ / "app.py").read_text(encoding="utf-8")
    assert "_sin_nube()" in app and "Conecta esta PC con tu Ónix" in app

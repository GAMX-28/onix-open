"""«Instalar en tu computadora» › Mac: un .zip con «Instalar Ónix.command» que se abre con doble clic."""
import io
import os
import subprocess
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _S(tmp_path, monkeypatch):
    monkeypatch.setenv("ONIX_NUBE_DATOS", str(tmp_path))
    sys.path.insert(0, str(RAIZ / "nube"))
    import servidor as S
    return S


def _guion(S, base, codigo):
    z = zipfile.ZipFile(io.BytesIO(S.zip_instalador_mac(base, codigo)))
    (info,) = z.infolist()
    return info, z.read(info).decode("utf-8")


def test_se_abre_con_doble_clic_y_trae_tu_codigo(tmp_path, monkeypatch):
    S = _S(tmp_path, monkeypatch)
    info, guion = _guion(S, "https://valeriarz.onixpin.com", "123456")
    assert info.filename == "Instalar Ónix.command"
    assert (info.external_attr >> 16) & 0o111, "sin permiso de ejecutar la Mac no lo abre"
    assert 'BASE="https://valeriarz.onixpin.com"' in guion and '( instalar "123456" )' in guion
    assert "Presiona Enter" in guion                      # la ventana no se cierra antes de leer si quedó
    f = tmp_path / "i.command"
    f.write_text(guion)
    assert subprocess.run(["bash", "-n", str(f)]).returncode == 0


def test_un_codigo_raro_no_entra_al_guion(tmp_path, monkeypatch):
    S = _S(tmp_path, monkeypatch)
    _, guion = _guion(S, "https://x.onixpin.com", '1"; rm -rf ~; "')
    assert '( instalar "" )' in guion and "rm -rf ~" not in guion


def test_si_algo_falla_se_detiene_y_lo_dice(tmp_path, monkeypatch):
    S = _S(tmp_path, monkeypatch)
    _, guion = _guion(S, "http://127.0.0.1:9", "123456")    # nadie contesta ahí: falla al bajar Ónix
    guion = guion.replace('if [ ! -x "$PYDIR/bin/python3" ]; then', "if false; then")   # sin bajar Python
    f = tmp_path / "i.command"
    f.write_text(guion)
    r = subprocess.run(["bash", str(f)], capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL,
                       env={**os.environ, "HOME": str(tmp_path), "TERM": "dumb"})
    assert "Algo falló" in r.stdout and "3/4" not in r.stdout

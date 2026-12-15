"""La isla encima de todo en Windows (uiAccess): lanzador en Program Files, sin pedir permiso en cada actualización."""
import hashlib
import sys
from pathlib import Path

import pytest

from nucleo import arriba, inicio, rutas

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture
def pc(tmp_path, monkeypatch):
    pf = tmp_path / "Program Files"
    onix = tmp_path / "dev" / "onix"
    (onix / "lanzador").mkdir(parents=True)
    (onix / "lanzador" / "OnixArriba.exe").write_bytes(b"lanzador nuevo")
    monkeypatch.setenv("ProgramFiles", str(pf))
    monkeypatch.setattr(rutas, "RECURSOS", onix)
    monkeypatch.setattr(rutas, "CONGELADO", False)
    monkeypatch.setattr(sys, "platform", "win32")
    return pf / "Onix", onix


def _instalar(carpeta, raiz, huella="x"):
    carpeta.mkdir(parents=True)
    (carpeta / "Onix.exe").write_bytes(b"firmado")
    (carpeta / "raiz.txt").write_text(str(raiz), encoding="utf-8")
    (carpeta / "lanzador.sha256").write_text(huella, encoding="utf-8")


def test_sin_instalar(pc):
    assert not arriba.instalado()
    assert not arriba.lanzador_desactualizado()


def test_instalado_para_esta_carpeta(pc):
    carpeta, onix = pc
    _instalar(carpeta, str(onix) + "\\")
    assert arriba.instalado()
    assert arriba.exe() == carpeta / "Onix.exe"


def test_instalado_para_otra_carpeta_no_cuenta(pc, tmp_path):
    carpeta, _ = pc
    _instalar(carpeta, tmp_path / "otra")
    assert not arriba.instalado()


def test_avisa_si_el_lanzador_cambio(pc):
    carpeta, onix = pc
    _instalar(carpeta, onix, hashlib.sha256(b"lanzador nuevo").hexdigest())
    assert not arriba.lanzador_desactualizado()
    (onix / "lanzador" / "OnixArriba.exe").write_bytes(b"otro lanzador")
    assert arriba.lanzador_desactualizado()


def test_accesos_directos_van_al_de_program_files(pc):
    carpeta, onix = pc
    _instalar(carpeta, onix)
    programa, args, icono, trabajo = inicio._objetivo()
    assert programa == str(carpeta / "Onix.exe") and args == "" and trabajo == str(onix)


def test_abrir_usa_shellexecute_en_windows(pc, monkeypatch):
    vistos = []
    monkeypatch.setattr(arriba.os, "startfile", lambda *a: vistos.append(a), raising=False)
    arriba.abrir("C:/Program Files/Onix/Onix.exe", "--reiniciar", cwd="C:/dev/onix")
    assert vistos == [("C:/Program Files/Onix/Onix.exe", "open", "--reiniciar", "C:/dev/onix")]


def test_scripts_de_windows_en_ascii_y_crlf():
    for nombre in ("INSTALAR_ENCIMA.bat", "QUITAR_ENCIMA.bat", "REINICIAR.bat", "QUITAR.bat",
                   "herramientas/encima_de_todo.ps1"):
        datos = (RAIZ / nombre).read_bytes()
        datos.decode("ascii")
        assert b"\n" not in datos.replace(b"\r\n", b""), nombre


def test_reiniciar_abre_y_cierra_el_de_program_files():
    texto = (RAIZ / "REINICIAR.bat").read_text(encoding="ascii")
    assert "Join-Path $env:ProgramFiles 'Onix\\Onix.exe'" in texto
    assert 'start "" "%ProgramFiles%\\Onix\\Onix.exe" --reiniciar' in texto


def test_el_instalador_borra_la_llave_privada():
    texto = (RAIZ / "herramientas" / "encima_de_todo.ps1").read_text(encoding="ascii")
    assert "-DeleteKey" in texto and "NonExportable" in texto and "LocalMachine" in texto


def test_lanzador_arriba_trae_uiaccess_y_shellexecute():
    exe = (RAIZ / "lanzador" / "OnixArriba.exe").read_bytes()
    assert b'uiAccess="true"' in exe
    fuente = (RAIZ / "lanzador" / "onix.c").read_text(encoding="utf-8")
    bloque = fuente.split("#ifdef ARRIBA", 1)[1]
    assert "ShellExecuteExW" in bloque and "bajar_etiqueta" in bloque


def test_boton_pide_el_permiso_de_siempre(pc):
    _, onix = pc
    orden = arriba._orden_powershell(False, "C:/tmp/salida.txt")
    assert "Start-Process powershell -Verb RunAs -Wait" in orden and "exit 2" in orden
    assert f'-Raiz "{onix}"' in orden and "-Salida" in orden
    assert "-Quitar" in arriba._orden_powershell(True, "C:/tmp/s.txt")


def test_boton_con_comilla_en_la_ruta(pc, monkeypatch, tmp_path):
    raro = tmp_path / "O'Neil" / "Onix"
    monkeypatch.setattr(rutas, "RECURSOS", raro)
    orden = arriba._orden_powershell(False, "C:/tmp/s.txt")
    assert "O''Neil" in orden


def test_boton_sin_permiso(pc, monkeypatch):
    class R:
        returncode = 2
    monkeypatch.setattr(arriba.subprocess, "run", lambda *a, **k: R())
    ok, texto = arriba.cambiar()
    assert not ok and "permiso" in texto


def test_el_instalador_no_cierra_al_onix_abierto():
    texto = (RAIZ / "herramientas" / "encima_de_todo.ps1").read_text(encoding="ascii")
    assert "Stop-Process" not in texto and "Rename-Item" in texto


def test_la_actualizacion_de_clientes_lleva_el_lanzador():
    texto = (RAIZ / "nube" / "SUBIR_A_CLIENTES.command").read_text(encoding="utf-8")
    assert "grep -x 'lanzador/OnixArriba.exe'" in texto


def test_actualizar_no_dice_al_dia_si_no_pudo_preguntar():
    fuente = (RAIZ / "app.py").read_text(encoding="utf-8")
    cuerpo = fuente.split("def actualizar_ahora", 1)[1].split("\n    def ", 1)[0]
    assert cuerpo.index("No pude revisar si hay versión nueva") < cuerpo.index("Ya tienes la última versión")

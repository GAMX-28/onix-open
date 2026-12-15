"""En la Mac, cualquier navegador Chromium sirve (el ejecutable sale del Info.plist), no solo Chrome o Brave."""
import plistlib

from nucleo import navegador as N


def test_encuentra_un_chromium_por_su_info_plist(tmp_path, monkeypatch):
    monkeypatch.setattr(N.Path, "home", lambda: tmp_path)
    cont = tmp_path / "Applications" / "Dia.app" / "Contents"
    (cont / "MacOS").mkdir(parents=True)
    (cont / "Info.plist").write_bytes(plistlib.dumps({"CFBundleExecutable": "DiaReal"}))
    (cont / "MacOS" / "DiaReal").write_text("")
    assert N._binario_mac("Dia") == str(cont / "MacOS" / "DiaReal")
    assert N._binario_mac("Safari") is None or "Safari" not in N._APPS_MAC

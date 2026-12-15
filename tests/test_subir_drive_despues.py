"""«Ya lo conecté, súbelo»: sube a Drive el archivo final que ya está, sin rehacer el proyecto."""
from nucleo import proyectos as PR


def test_sube_el_final_y_quita_el_error(tmp_path, monkeypatch):
    (tmp_path / "salida").mkdir()
    (tmp_path / "salida" / "final.mp4").write_bytes(b"x")
    estado = {"carpeta": str(tmp_path), "resultado": {"archivo_final": "salida/final.mp4", "error_drive": "Conecta Google"}}
    puesto = {}
    monkeypatch.setattr(PR, "_get", lambda pid: estado)
    monkeypatch.setattr(PR, "_poner", lambda pid, **k: puesto.update(k))
    monkeypatch.setattr(PR, "_token", lambda: "t")
    monkeypatch.setattr(PR, "permiso_drive", lambda token=None: True)
    monkeypatch.setattr(PR, "_subir_drive", lambda ruta, token, carpeta=None, compartir=False: ("id1", "https://drive/x"))
    r = PR.subir_resultado("p1")
    assert r["ok"] and puesto["resultado"]["link"] == "https://drive/x" and "error_drive" not in puesto["resultado"]


def test_sin_permiso_de_drive_lo_dice(tmp_path, monkeypatch):
    (tmp_path / "salida").mkdir()
    (tmp_path / "salida" / "final.mp4").write_bytes(b"x")
    monkeypatch.setattr(PR, "_get", lambda pid: {"carpeta": str(tmp_path), "resultado": {"archivo_final": "salida/final.mp4"}})
    monkeypatch.setattr(PR, "_poner", lambda pid, **k: None)
    monkeypatch.setattr(PR, "_token", lambda: "t")
    monkeypatch.setattr(PR, "permiso_drive", lambda token=None: False)
    r = PR.subir_resultado("p1")
    assert not r["ok"] and "Drive" in r["error"]

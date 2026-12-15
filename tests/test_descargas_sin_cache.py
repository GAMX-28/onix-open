"""Cloudflare guardaba en caché los .zip de /descargar: el instalador de la Mac bajaba el Ónix de antes (sin el
arreglo del 403) y las PC podían bajar un zip viejo con la firma nueva. Todo /descargar sale con no-store y los
que lo bajan le agregan ?t= para saltarse lo que ya esté guardado."""
import pathlib

RAIZ = pathlib.Path(__file__).parent.parent


def test_descargas_con_no_store_y_bajadas_con_t():
    srv = (RAIZ / "nube" / "servidor.py").read_text(encoding="utf-8")
    assert 'startswith("/descargar")' in srv and '"Cache-Control", "no-store"' in srv
    assert "onix-actualizacion.zip?t=$(date +%s)" in srv
    act = (RAIZ / "nucleo" / "actualizar.py").read_text(encoding="utf-8")
    assert "onix-actualizacion.zip?t=" in act and "onix-actualizacion.zip.firma?t=" in act


def test_el_servidor_pone_no_store_en_descargas(tmp_path, monkeypatch):
    import io
    import sys
    sys.path.insert(0, str(RAIZ / "nube"))
    import servidor as S

    h = S.Manejador.__new__(S.Manejador)
    h.wfile, h.request_version, h._headers_buffer = io.BytesIO(), "HTTP/1.1", []
    h.path, h.headers = "/descargar/onix-actualizacion.zip?t=1", {}
    h.send_response = lambda *a, **k: None
    S.Manejador.end_headers(h)
    assert b"Cache-Control: no-store" in h.wfile.getvalue()
    h.wfile, h._headers_buffer, h.path = io.BytesIO(), [], "/app"
    S.Manejador.end_headers(h)
    assert b"no-store" not in h.wfile.getvalue()

"""Cloudflare (los *.onixpin.com) le contesta 403 al User-Agent «Python-urllib»: así fallaba «3/4 Conectando con tu
Ónix» al instalar en una Mac. nube_segura.abrir pone uno propio si no viene."""
import urllib.request

from nucleo import nube_segura as NS


def test_https_lleva_user_agent_propio(monkeypatch):
    vistos = []
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=10: vistos.append(req) or "ok")
    NS.abrir(urllib.request.Request("https://ana.onixpin.com/vincular", data=b"{}"))
    NS.abrir("https://ana.onixpin.com/x")
    assert all(r.get_header("User-agent") == NS.UA for r in vistos) and "Python" not in NS.UA


def test_respeta_el_que_ya_trae(monkeypatch):
    vistos = []
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=10: vistos.append(req) or "ok")
    NS.abrir(urllib.request.Request("https://ana.onixpin.com/x", headers={"User-Agent": "Otro"}))
    assert vistos[0].get_header("User-agent") == "Otro"

"""Pasa a la nube el token de Hugging Face que ya tienes guardado en Windows, sin enseñarlo en pantalla.

Lo lee del Administrador de credenciales (donde lo guardó Ónix) y lo escribe en la nube en ~/.onix/huggingface.key,
un archivo que solo tu usuario de la nube puede leer. Viaja por Tailscale (ssh).
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nucleo import hablantes as HB   # noqa: E402

token = HB.leer_token()
if not token or not token.startswith("hf_"):
    print("No encontré tu token de Hugging Face en Windows. Ábrelo en Ónix: Ajustes, Extras, Quién habla.")
    sys.exit(1)
r = subprocess.run(["ssh", "-o", "ConnectTimeout=10", __import__("os").environ.get("ONIX_NUBE_SSH", "ubuntu@100.64.0.10"),
                    "mkdir -p ~/.onix && umask 077 && cat > ~/.onix/huggingface.key && chmod 600 ~/.onix/huggingface.key && echo OK"],
                   input=token.encode(), capture_output=True)
if b"OK" in r.stdout:
    print("Listo, ya está tu token en la nube (no se mostró en ningún lado).")
else:
    print("No pude guardarlo en la nube:", r.stderr.decode("utf-8", "ignore")[-300:])
    sys.exit(1)

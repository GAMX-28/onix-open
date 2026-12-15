#!/bin/bash
# Enseña lo que dice el Pin por su cable USB (para revisar fallas). Ctrl+C para salir.
# Lo mismo queda guardado en pin/pin_monitor.log
cd "$(dirname "$0")" || exit 1
AQUI="$(pwd)"
PUERTO="$(ls /dev/cu.usbmodem* /dev/cu.wchusbserial* /dev/cu.usbserial* 2>/dev/null | head -1)"
if [ -z "$PUERTO" ]; then echo "No veo el Pin. Conéctalo por USB y vuelve a intentar."; exit 1; fi
echo "Viendo el Pin en $PUERTO (Ctrl+C para salir)..."
# (pio device monitor ya no deja guardar lo que sale: se lee el puerto directo con pyserial, que PlatformIO trae)
# el Python que tenga pyserial: el de PlatformIO, el de Ónix, o el del sistema (y si ninguno, se instala en el de Ónix)
PY=""
for c in "$HOME/.platformio/penv/bin/python" "$HOME/dev/onix/.venv/bin/python" "$(command -v python3)"; do
  [ -x "$c" ] && "$c" -c "import serial" 2>/dev/null && { PY="$c"; break; }
done
if [ -z "$PY" ]; then
  PY="$HOME/dev/onix/.venv/bin/python"; [ -x "$PY" ] || PY="$(command -v python3)"
  echo "Instalando pyserial..."; "$PY" -m pip install -q pyserial || { echo "No pude instalar pyserial"; exit 1; }
fi
"$PY" - "$PUERTO" "$AQUI/pin_monitor.log" <<'PYEOF'
import sys, time
try:
    import serial
except ImportError:
    print("Falta pyserial: pip3 install pyserial"); sys.exit(1)
puerto, log = sys.argv[1], sys.argv[2]
with serial.Serial(puerto, 115200, timeout=0.2) as s, open(log, "a", encoding="utf-8") as f:
    s.dtr = False; s.rts = False
    try:
        while True:
            d = s.readline()
            if d:
                t = d.decode("utf-8", "replace").rstrip()
                print(t, flush=True); f.write(time.strftime("%H:%M:%S ") + t + "\n"); f.flush()
    except KeyboardInterrupt:
        pass
PYEOF

"""Mete la página del portal (docs/pin-portal.html de Ónix) en include/portal.h para el firmware."""
import sys, pathlib
html = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
assert ')ONIX"' not in html
pathlib.Path(sys.argv[2]).write_text(
    "#pragma once\n// La página de «Conectar un Pin». No la edites aquí: sale de docs/pin-portal.html de Ónix con\n"
    "// herramientas/portal_h.py\n"
    f'static const char PORTAL_HTML[] PROGMEM = R"ONIX({html})ONIX";\n', encoding="utf-8")

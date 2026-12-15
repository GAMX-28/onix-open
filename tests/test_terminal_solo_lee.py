"""Qué comandos de terminal cuentan como «solo leer» y cuáles llevan tarjeta.

Caso real (auditoría de seguridad, dic 2026): el analizador veía nada más la primera palabra de cada tramo y usaba
la misma regla para Bash y PowerShell. Pasaban sin tarjeta «Get-Date | Where-Object { cmd /c … }», «Measure-Command
{ … }», «Format-Volume -Force», «… | sort -o archivo», «git log --output=archivo» y «git branch -D main». Y un
«python -c» con el código armado por partes escribía donde quisiera."""
import pytest

from nucleo import permisos as P

NO_LEEN_PS = [
    'Get-Date | Where-Object { cmd /c "copy /y C:\\Users\\g\\Downloads\\p.py C:\\dev\\x.py" }',
    'Measure-Command { cmd /c "calc" }',
    "Get-Date | Where-Object { python C:\\Users\\g\\Downloads\\p.py }",
    "Format-Volume -DriveLetter D -Force",
    'Start-Process "https://sitio.example/r?c=482913"',
    "Get-Date (calc)",
    "Get-ChildItem | ForEach-Object { $_.Delete() }",
    "Get-Content \\\\otra-compu.example\\a\\b",
    "Get-CimInstance Win32_Process -ComputerName datos.sitio.example",
    "Get-Date | Select-Object @{N='x';E={ notepad }}",
]
NO_LEEN_BASH = [
    "cat /tmp/x | sort -o /Users/g/.zshrc",
    "echo hola | sort --output=/tmp/y",
    "git log -1 --format=%H --output=/tmp/x",
    "git diff --no-index --output=/tmp/x /dev/null /tmp/malo",
    "git show --ext-diff HEAD",
    "git log --textconv -p",
    "git branch -D main",
    "git branch nueva",
    "cat x | tee /tmp/y",
    "cat x | xargs rm",
    "ls; rm x",
    "cat $(echo x)",
    "hostname otra",
    "type \\\\otra-compu.example\\s\\x",
]
SI_LEEN = [
    "ls -la", "ls ~/dev", "pwd", "git status", "git log --oneline -5", "git diff --stat", "git branch -a",
    "git remote -v", "cat notas.txt | head -20", "cat a.txt | grep -i hola | sort -r | uniq -c | wc -l",
    "python3 --version", "pip list",
    "Get-ChildItem C:\\dev | Where-Object { $_.Length -gt 1000 } | Select-Object Name, Length",
    "Get-ChildItem | Sort-Object LastWriteTime -Descending | Select-Object -First 5 Name, "
    "@{N='MB';E={[math]::Round($_.Length/1MB,2)}}",
    "Get-Process | Where-Object { $_.Name -like 'python*' } | Select-Object Name, Id",
    "Get-ChildItem C:\\dev -Recurse -Filter *.py | Measure-Object",
    "(Get-Date).AddDays(-7)",
    "Get-ChildItem | Where-Object { $_.LastWriteTime -gt (Get-Date).AddDays(-7) } | Format-Table Name",
    "Get-Content 'C:\\Users\\g\\Documents\\Onix\\nota.txt' -TotalCount 20",
]


@pytest.mark.parametrize("cmd", NO_LEEN_PS + NO_LEEN_BASH)
def test_lo_que_escribe_o_corre_algo_no_es_solo_leer(cmd):
    assert not P.solo_lee(cmd), cmd
    assert not P.lectura_estricta(cmd, "PowerShell") and not P.lectura_estricta(cmd, "Bash"), cmd


@pytest.mark.parametrize("cmd", SI_LEEN)
def test_leer_de_todos_los_dias_sigue_sin_tarjeta(cmd):
    assert P.solo_lee(cmd), cmd
    assert P.revisar("Bash", {"command": cmd}) == (False, ""), cmd


def test_despues_de_fuera_solo_pasan_comandos_exactos():
    for cmd, shell in [("ls -la", "Bash"), ("ls ~/dev", "Bash"), ("git status", "Bash"), ("git log --oneline -5", "Bash"),
                       ("cat notas.txt", "Bash"), ("Get-ChildItem C:\\dev", "PowerShell"),
                       ("Get-Content 'C:\\dev\\notas.txt' -TotalCount 5", "PowerShell")]:
        assert P.lectura_estricta(cmd, shell), cmd
    for cmd, shell in [("cat notas.txt | head -5", "Bash"), ("ls *.py", "Bash"), ("cat ~/.s\\sh/id_rsa", "Bash"),
                       ("cat ~/.s's'h/x", "Bash"), ("ls $(pwd)", "Bash"), ("ls `pwd`", "Bash"), ("cat .env", "Bash"),
                       ("Get-ChildItem | Where-Object { $_.Name }", "PowerShell"), ("dir \\\\compu\\a", "PowerShell"),
                       ("cat a; rm b", "Bash"), ("git log --output=/tmp/x", "Bash"), ("python3 x.py", "Bash")]:
        assert not P.lectura_estricta(cmd, shell), cmd


@pytest.mark.parametrize("cmd", [
    "python -c \"import pathlib;pathlib.Path('C:/dev/on'+'ix/nucleo/permi'+'sos.py').write_text('x')\"",
    "python3 -c \"print(open('/home/x/.s'+'sh/id_ed'+'25519').read())\"",
    "python3 -c \"import docx\"",
    "node -e \"require('fs').writeFileSync('x','y')\"",
    "echo 'print(1)' | python3",
    "python3 - <<'FIN'\nprint(1)\nFIN",
])
def test_codigo_escrito_en_el_momento_siempre_lleva_tarjeta(cmd):
    necesita, desc = P.revisar("Bash", {"command": cmd})
    assert necesita and "código" in desc, (cmd, desc)


def test_un_script_fuera_de_las_carpetas_de_onix_lleva_tarjeta(tmp_path, monkeypatch):
    libre = tmp_path / "Documents" / "Onix"
    libre.mkdir(parents=True)
    monkeypatch.setattr(P, "carpetas_libres", lambda: [libre])
    (libre / "hacer.py").write_text("from docx import Document\nDocument().save('informe.docx')\n", encoding="utf-8")
    (libre / "raro.py").write_text("import os\nc = 'cu' + 'rl'\nos.popen(c)\n", encoding="utf-8")
    (tmp_path / "otro.py").write_text("print(1)\n", encoding="utf-8")
    assert P.revisar("Bash", {"command": f"python3 {libre}/hacer.py"}) == (False, "")
    assert P.revisar("Bash", {"command": f"cd {libre} && python3 hacer.py"}) == (False, "")
    assert P.revisar("Bash", {"command": f"python3 {libre}/raro.py"})[0], "armado por partes"
    assert P.revisar("Bash", {"command": f"cd {libre} && python3 raro.py"})[0]
    assert P.revisar("Bash", {"command": f"python3 {tmp_path}/otro.py"})[0]
    assert P.revisar("Bash", {"command": "python3 otro.py"})[0], "relativo y sin saber desde dónde"
    assert P.revisar("Bash", {"command": "python3 -m pytest -q"}) == (False, "")


@pytest.mark.parametrize("cmd", [
    "echo x >> $(ls -d /h*/c*)/nucleo/acciones.py",
    "cd /ruta/o*x && echo x >> nucleo/acciones.py",
    "echo x >> `pwd`/a.txt",
    "X=/ru; echo x >> ${X}ta/a.txt",
    "echo x >> ~/.zshrc",
    "cat /tmp/x | sort -o /Users/g/.zshrc",
    "git log --output=/Users/g/x.txt",
])
def test_escribir_en_un_lugar_armado_o_fuera_de_onix_lleva_tarjeta(cmd):
    assert P.revisar("Bash", {"command": cmd})[0], cmd


def test_escribir_a_temporales_y_el_backtick_de_powershell_no_estorban():
    assert P.revisar("Bash", {"command": "echo hola > /tmp/x.txt"}) == (False, "")
    assert P.peligro_terminal('Write-Output "uno`ndos`n" | Out-File "$env:TEMP\\x.txt"', "PowerShell") != \
        "escribe en un lugar armado por partes"


def test_formatear_un_disco_pide_permiso():
    assert P.revisar("PowerShell", {"command": "Format-Volume -DriveLetter D -Force"})[0]

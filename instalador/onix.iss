; Instalador de Ónix para Windows (Inno Setup 6). Lo arma CONSTRUIR_INSTALADOR.bat desde una copia limpia del
; código (git archive: solo lo que está en GitHub, nada de tus datos, claves ni grabaciones).
; No pide permisos de administrador: se instala en tu usuario (%LOCALAPPDATA%\Onix).

#define Version GetDateTimeString('yyyy.mm.dd', '', '')

[Setup]
AppId={{6B0E2C41-7A35-4C59-9E2B-0B1C5D3A9F71}
AppName=Ónix
AppVersion={#Version}
AppPublisher=GAMZ
DefaultDirName={localappdata}\Onix
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=.
OutputBaseFilename=OnixSetup
SetupIconFile=limpio\onix.ico
UninstallDisplayIcon={app}\onix.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ShowLanguageDialog=no

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Messages]
es.WelcomeLabel2=Esto instala Ónix en tu PC: tu asistente abre apps, ve tu pantalla, controla la música y graba lo que suena en la compu.%n%nSi lo bajaste desde tu app, ya viene conectado con tu Ónix: no hay que escribir nada.

[Files]
Source: "limpio\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion; \
  Excludes: "nube\*,app_cel\*,pruebas\*,instalador\*,lanzador\*,SUBIR_A_GITHUB.bat,CONSTRUIR_*.bat,marca\gamz-*,*.log"

[Run]
; el Pin habla con esta PC por el Wi-Fi: Windows pide permiso una vez para abrirle el puerto del puente (TCP 8766)
; y el de «¿dónde está Ónix?» (UDP 8769). Si dices que no, el Pin igual la busca, pero tarda más en encontrarla.
; Solo en redes privadas (tu casa): en un Wi-Fi público (hotel, café) el puerto queda cerrado.
Filename: "{sys}\cmd.exe"; Parameters: "/c netsh advfirewall firewall delete rule name=""Onix Pin"" >nul 2>&1 & netsh advfirewall firewall add rule name=""Onix Pin"" dir=in action=allow protocol=TCP localport=8766 profile=private,domain & netsh advfirewall firewall add rule name=""Onix Pin"" dir=in action=allow protocol=UDP localport=8769 profile=private,domain"; \
  Verb: runas; StatusMsg: "Dejando que tu Ónix Pin se conecte a esta PC..."; Flags: shellexec runhidden waituntilterminated
; en la última página: «Abrir Ónix» ya palomeado
Filename: "{app}\Onix.exe"; Description: "Abrir Ónix"; WorkingDir: "{app}"; Flags: postinstall nowait skipifsilent; Check: ConExe
Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\app.py"""; Description: "Abrir Ónix"; WorkingDir: "{app}"; Flags: postinstall nowait skipifsilent; Check: SinExe

[Code]
// Todo lo que antes salía en una ventana de PowerShell (librerías, voz, conectar con tu nube) ahora corre escondido,
// paso por paso, con la barra verde y el texto de cada paso. Nada pregunta en una terminal.
//
// El instalador que da la app ya viene conectado: se llama OnixSetup_482913_6f6e69782e... .exe (el código de 6
// números y la dirección de tu nube en hexadecimal). Un OnixSetup.exe a secas enseña una página para escribir la
// dirección y el código (o dejarla vacía y conectarla después en Ajustes › Mi nube de Ónix).
var
  PaginaNube: TInputQueryWizardPage;
  DirNombre, CodNombre: String;
  ViaNombre: Boolean;

procedure LeerNombre;
var
  nombre, s, host, cod: String;
  i, p1: Integer;
begin
  ViaNombre := False;
  nombre := ExtractFileName(ExpandConstant('{srcexe}'));
  if Pos('OnixSetup_', nombre) <> 1 then Exit;
  s := Copy(nombre, 11, Length(nombre));
  p1 := Pos('_', s);
  if p1 <= 1 then Exit;
  cod := Copy(s, 1, p1 - 1);
  s := Copy(s, p1 + 1, Length(s));
  host := '';
  i := 1;
  while (i + 1 <= Length(s)) and (Pos(s[i], '0123456789abcdef') > 0) and (Pos(s[i + 1], '0123456789abcdef') > 0) do begin
    host := host + Chr(StrToInt('$' + Copy(s, i, 2)));
    i := i + 2;
  end;
  if (Length(cod) = 6) and (Length(host) > 3) then begin
    DirNombre := host;
    CodNombre := cod;
    ViaNombre := True;
  end;
end;

function SoloNumeros(const s: String): String;
var
  i: Integer;
begin
  Result := '';
  for i := 1 to Length(s) do
    if Pos(s[i], '0123456789') > 0 then Result := Result + s[i];
end;

function YaConectada: Boolean;
begin
  Result := FileExists(ExpandConstant('{localappdata}\Onix\nube_conexion.json'));
end;

procedure InitializeWizard;
begin
  LeerNombre;
  PaginaNube := CreateInputQueryPage(wpWelcome, 'Conecta esta PC con tu Ónix',
    'La dirección y el código salen en tu app: Ajustes › Agregar tu PC › Darme un código.',
    'Si lo dejas vacío, Ónix se instala igual y la conectas después en sus Ajustes › Mi nube.');
  PaginaNube.Add('Dirección de tu Ónix (por ejemplo ana.onixpin.com):', False);
  PaginaNube.Add('Código de 6 números:', False);
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (PageID = PaginaNube.ID) and (ViaNombre or YaConectada);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  d, c: String;
begin
  Result := True;
  if CurPageID = PaginaNube.ID then begin
    d := Trim(PaginaNube.Values[0]);
    c := SoloNumeros(PaginaNube.Values[1]);
    if ((d <> '') or (c <> '')) and ((d = '') or (Length(c) <> 6)) then begin
      MsgBox('Pon la dirección y el código de 6 números, o deja los dos vacíos para conectarla después.', mbInformation, MB_OK);
      Result := False;
    end;
  end;
end;

function ConExe: Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\Onix.exe'));
end;

function SinExe: Boolean;
begin
  Result := not ConExe;
end;

// Un paso de instalar.ps1, escondido. La barra avanza un tramo por paso y arriba dice qué está haciendo. Si falla,
// enseña el motivo (instalacion_error.txt). Regresa False si falló.
function Paso(const Nombre, Texto: String; I, Total: Integer; Importante: Boolean): Boolean;
var
  R, k: Integer;
  lineas: TArrayOfString;
  msg: String;
begin
  WizardForm.StatusLabel.Caption := Texto;
  WizardForm.FilenameLabel.Caption := 'Paso ' + IntToStr(I) + ' de ' + IntToStr(Total);
  WizardForm.ProgressGauge.Min := 0;
  WizardForm.ProgressGauge.Max := Total;
  WizardForm.ProgressGauge.Position := I - 1;
  DeleteFile(ExpandConstant('{app}\instalacion_error.txt'));
  if not Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' +
      ExpandConstant('{app}\instalar.ps1') + '" -Paso ' + Nombre, ExpandConstant('{app}'), SW_HIDE,
      ewWaitUntilTerminated, R) then
    R := -1;
  WizardForm.ProgressGauge.Position := I;
  Result := (R = 0);
  if not Result then begin
    msg := '';
    if LoadStringsFromFile(ExpandConstant('{app}\instalacion_error.txt'), lineas) then
      for k := 0 to GetArrayLength(lineas) - 1 do
        msg := msg + lineas[k] + #13#10;
    if Trim(msg) = '' then msg := 'Algo falló en: ' + Texto;
    if Importante then
      SuppressibleMsgBox(Trim(msg), mbError, MB_OK, IDOK)
    else
      SuppressibleMsgBox(Trim(msg), mbInformation, MB_OK, IDOK);
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  d, c: String;
  t: Integer;
begin
  if CurStep = ssInstall then begin
    if ViaNombre then begin
      d := DirNombre;
      c := CodNombre;
    end else begin
      d := Trim(PaginaNube.Values[0]);
      c := SoloNumeros(PaginaNube.Values[1]);
    end;
    if (d <> '') and (Length(c) = 6) and not YaConectada then begin
      ForceDirectories(ExpandConstant('{app}'));
      SaveStringToFile(ExpandConstant('{app}\conectar_pendiente.json'),
        '{"direccion": "' + d + '", "codigo": "' + c + '"}', False);
    end;
  end;
  if CurStep = ssPostInstall then begin
    t := 10;
    if not Paso('python', 'Revisando Python (si falta, se instala solo)', 1, t, True) then Exit;
    if not Paso('entorno', 'Instalando lo que Ónix necesita (tarda unos minutos la primera vez)', 2, t, True) then Exit;
    Paso('al_dia', 'Bajando la versión más nueva de Ónix desde tu nube', 3, t, False);
    Paso('librerias', 'Poniendo al día las librerías', 4, t, False);
    Paso('voz', 'Bajando el modelo para oír «Ónix»', 5, t, False);
    Paso('whisper', 'Preparando el reconocimiento de voz (la primera vez baja unos cientos de MB)', 6, t, False);
    Paso('claude', 'Conectando con Claude Code', 7, t, False);
    Paso('conectar', 'Conectando esta PC con tu Ónix', 8, t, False);
    Paso('mcp', 'Conectando con Claude de escritorio', 9, t, False);
    Paso('inicio', 'Haciendo que Ónix abra sola al prender la PC', 10, t, False);
    WizardForm.StatusLabel.Caption := 'Listo';
    WizardForm.FilenameLabel.Caption := '';
  end;
end;

[UninstallRun]
Filename: "{sys}\cmd.exe"; Parameters: "/c netsh advfirewall firewall delete rule name=""Onix Pin"""; Verb: runas; Flags: shellexec runhidden waituntilterminated; RunOnceId: "QuitarFirewallPin"
Filename: "{app}\.venv\Scripts\python.exe"; Parameters: """{app}\instalar_mcp.py"" --quitar"; Flags: runhidden skipifdoesntexist; RunOnceId: "QuitarMCP"
Filename: "{app}\.venv\Scripts\python.exe"; Parameters: """{app}\instalar_hooks.py"" --quitar"; Flags: runhidden skipifdoesntexist; RunOnceId: "QuitarHooks"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\.venv"
Type: filesandordirs; Name: "{app}\modelos"
Type: filesandordirs; Name: "{app}\__pycache__"

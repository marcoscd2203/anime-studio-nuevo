#ifndef AppVersion
  #error Pase AppVersion desde compilar.py
#endif

; Único setup, para usuarios nuevos y para actualizar: el programa, la APK, todas las fichas de personajes con
; retrato, las LoRA propias y el instructivo de esta versión. Todo queda en una sola carpeta ({app}): el programa crea
; {app}\datos y el asistente baja el motor a {app}\motor. Desinstalar no borra datos ni motor. No trae motor, modelos, imágenes ni configuración:
; el asistente descarga y configura todo. compilar.py arma build\setup en cada compilación.
#define Art "arte_completo"
#define Extras "..\build\setup"

[Setup]
AppId={{D050AA93-E558-4868-86BB-98495445D201}
AppName=Kizuna Image Forge
AppVersion={#AppVersion}
AppVerName=Kizuna Image Forge {#AppVersion}
UninstallDisplayName=Kizuna Image Forge {#AppVersion}
AppPublisher=Kizuna Image Forge
DefaultDirName={code:CarpetaAnterior}
DefaultGroupName=Kizuna Image Forge
; Con permisos de administrador (lo pide al abrirlo): crea la regla del Firewall al terminar. La carpeta, los accesos y
; la entrada de Programas siguen siendo del usuario que instala, como en las versiones anteriores.
PrivilegesRequired=admin
UsedUserAreasWarning=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
DisableProgramGroupPage=yes
DisableWelcomePage=no
DisableDirPage=no
OutputDir=..\dist\windows
OutputBaseFilename=KizunaImageForge-Setup-{#AppVersion}
SetupIconFile={#Art}\setup.ico
UninstallDisplayIcon={app}\KizunaImageForge.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern dark
WizardBackColor=#0c1734
WizardBackColorDynamicDark=#0c1734
WizardImageBackColor=#0c1734
WizardSmallImageBackColor=#0c1734
WizardImageFile={#Art}\bienvenida_100.png,{#Art}\bienvenida_125.png,{#Art}\bienvenida_150.png,{#Art}\bienvenida_175.png,{#Art}\bienvenida_200.png,{#Art}\bienvenida_225.png,{#Art}\bienvenida_250.png
WizardSmallImageFile={#Art}\icono_100.png,{#Art}\icono_125.png,{#Art}\icono_150.png,{#Art}\icono_175.png,{#Art}\icono_200.png,{#Art}\icono_225.png,{#Art}\icono_250.png
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Messages]
es.WelcomeLabel1=Bienvenido a Kizuna Image Forge
es.WelcomeLabel2=Este asistente instalará Kizuna Image Forge en tu PC, con la lista completa de personajes, la app para el celular y un instructivo de uso.%n%nAl abrirlo por primera vez, el asistente de configuración descarga el motor y los modelos (unos 16 GB, hace falta internet), ofrece bajar las LoRA de los personajes y te guía para conectar el celular. Cada paso se puede omitir y completar después.%n%nRecomendado: Windows 10 u 11 de 64 bits, placa de video NVIDIA con 8 GB y unos 35 GB libres en el disco.
es.FinishedHeadingLabel=Kizuna Image Forge está listo
es.FinishedLabel=Abrí Kizuna Image Forge: el asistente de configuración descarga el motor y los modelos y deja todo listo. Si lo cerrás antes de terminar, vuelve a aparecer la próxima vez. El instructivo explica cómo usar el programa y la app del celular.
es.FinishedLabelNoIcons=Kizuna Image Forge se instaló correctamente.

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"

[Files]
Source: "{#Art}\banner.png"; Flags: dontcopy
Source: "firewall.ps1"; DestDir: "{tmp}"; Flags: deleteafterinstall
Source: "..\dist\windows\{#AppVersion}\KizunaImageForge\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "{#Extras}\Instructivo.html"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Extras}\fichas\*"; DestDir: "{app}\fichas"; Flags: recursesubdirs createallsubdirs ignoreversion

[InstallDelete]
; Hasta 1.6.40 el programa se llamaba Anime Studio Nuevo: se borran el exe y los accesos con el nombre viejo.
Type: files; Name: "{app}\AnimeStudioNuevo.exe"
Type: files; Name: "{userprograms}\Anime Studio Nuevo.lnk"
Type: files; Name: "{userprograms}\Instructivo de Anime Studio Nuevo.lnk"
Type: files; Name: "{userdesktop}\Anime Studio Nuevo.lnk"

[Icons]
Name: "{userprograms}\Kizuna Image Forge"; Filename: "{app}\KizunaImageForge.exe"
Name: "{userprograms}\Instructivo de Kizuna Image Forge"; Filename: "{app}\Instructivo.html"
Name: "{userdesktop}\Kizuna Image Forge"; Filename: "{app}\KizunaImageForge.exe"; Tasks: desktopicon

[Run]
; Al terminar: regla del Firewall para el programa instalado, así Windows no pregunta «Permitir o Rechazar» cada vez.
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{tmp}\firewall.ps1"" -Programa ""{app}\KizunaImageForge.exe"""; StatusMsg: "Agregando la regla del Firewall de Windows…"; Flags: runhidden waituntilterminated
; Actualizador automático: tarea programada que instala sola cada versión nueva publicada en GitHub.
Filename: "{app}\KizunaImageForge.exe"; Parameters: "--registrar-actualizador"; StatusMsg: "Activando las actualizaciones automáticas…"; Flags: runhidden waituntilterminated
; Actualización automática (/ABRIR=ventana|bandeja|puente): vuelve a abrir el programa como estaba.
Filename: "{app}\KizunaImageForge.exe"; Parameters: "{code:ArgsAbrir}"; Flags: nowait; Check: AbrirTrasActualizar
Filename: "{app}\KizunaImageForge.exe"; Description: "Abrir Kizuna Image Forge"; Flags: nowait postinstall skipifsilent
Filename: "{app}\Instructivo.html"; Description: "Leer el instructivo"; Flags: shellexec nowait postinstall skipifsilent unchecked runasoriginaluser

[UninstallRun]
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -WindowStyle Hidden -Command ""Get-NetFirewallApplicationFilter | Where-Object Program -eq '{app}\KizunaImageForge.exe' | Get-NetFirewallRule | Remove-NetFirewallRule; Get-NetFirewallRule -Group 'Kizuna Image Forge' | Remove-NetFirewallRule; Get-NetFirewallRule -Group 'Anime Studio Nuevo' -ErrorAction SilentlyContinue | Remove-NetFirewallRule"""; Flags: runhidden waituntilterminated; RunOnceId: "QuitarFirewall"
Filename: "{sys}\schtasks.exe"; Parameters: "/Delete /TN ""Kizuna Image Forge"" /F"; Flags: runhidden waituntilterminated; RunOnceId: "QuitarInicio"
Filename: "{sys}\schtasks.exe"; Parameters: "/Delete /TN ""Kizuna Image Forge (actualizador)"" /F"; Flags: runhidden waituntilterminated; RunOnceId: "QuitarActualizador"
Filename: "{sys}\schtasks.exe"; Parameters: "/Delete /TN ""Anime Studio Nuevo"" /F"; Flags: runhidden waituntilterminated; RunOnceId: "QuitarInicioViejo"
Filename: "{sys}\schtasks.exe"; Parameters: "/Delete /TN ""Anime Studio Nuevo (actualizador)"" /F"; Flags: runhidden waituntilterminated; RunOnceId: "QuitarActualizadorViejo"

[Code]
const
  ClaveDesinstalar = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{D050AA93-E558-4868-86BB-98495445D201}_is1';

// Actualizando desde 1.6.37 o anterior, la carpeta quedó registrada en HKCU (el setup nuevo mira HKLM): se reusa.
function CarpetaAnterior(Param: String): String;
begin
  if not RegQueryStringValue(HKCU, ClaveDesinstalar, 'Inno Setup: App Path', Result) or (Result = '') then
    Result := ExpandConstant('{localappdata}\Programs\Kizuna Image Forge');
end;

function AbrirTrasActualizar: Boolean;
var
  Modo: String;
begin
  Modo := Lowercase(ExpandConstant('{param:ABRIR|}'));
  Result := (Modo = 'ventana') or (Modo = 'bandeja') or (Modo = 'puente');
end;

function ArgsAbrir(Param: String): String;
var
  Modo: String;
begin
  Modo := Lowercase(ExpandConstant('{param:ABRIR|}'));
  if Modo = 'bandeja' then
    Result := '--bandeja'
  else if Modo = 'puente' then
    Result := '--solo-puente'
  else
    Result := '';
end;

// Espacio: desde 1.6.123 todo vive en la carpeta elegida (programa, datos, motor y modelos), así que hacen falta unos
// 35 GB en esa unidad. Avisa antes de instalar; no impide seguir (el motor se puede llevar a otro disco después).
function PocoEspacio(Carpeta: String; var Libre: Int64): Boolean;
var
  Total: Int64;
begin
  Result := GetSpaceOnDisk64(AddBackslash(ExtractFileDrive(Carpeta)), Libre, Total) and (Libre < Int64(35) * 1024 * 1024 * 1024);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Libre: Int64;
begin
  Result := True;
  if (CurPageID = wpSelectDir) and not WizardSilent then
  begin
    if PocoEspacio(WizardDirValue, Libre) then
      Result := SuppressibleMsgBox('En la unidad ' + ExtractFileDrive(WizardDirValue) + ' quedan ' +
        IntToStr(Libre div (1024 * 1024 * 1024)) + ' GB libres. Kizuna Image Forge guarda todo en su carpeta ' +
        '(programa, personajes, motor y modelos) y necesita unos 35 GB: conviene elegir otro disco.' + #13#10#13#10 +
        '¿Seguir con esta carpeta?', mbConfirmation, MB_YESNO, IDNO) = IDYES;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  // Hasta 1.6.37 el setup era sin administrador y registraba la desinstalación en HKCU; ahora queda en HKLM.
  // Se borra la vieja para que no aparezca dos veces en Programas.
  if (CurStep = ssPostInstall) and RegKeyExists(HKCU, ClaveDesinstalar) then
    RegDeleteKeyIncludingSubkeys(HKCU, ClaveDesinstalar);
end;

procedure WidenSideImage(Img: TBitmapImage; const Controls: array of TControl);
var
  Delta, I: Integer;
begin
  Delta := Img.Height * 2 div 3 - Img.Width;
  Img.Width := Img.Width + Delta;
  for I := 0 to GetArrayLength(Controls) - 1 do
  begin
    Controls[I].Left := Controls[I].Left + Delta;
    Controls[I].Width := Controls[I].Width - Delta;
  end;
end;

procedure InitializeWizard;
var
  Banner: TBitmapImage;
  Extra: Integer;
begin
  Extra := WizardForm.MainPanel.Width * 467 div 1400;
  WizardForm.ClientHeight := WizardForm.ClientHeight + Extra;
  WizardForm.MainPanel.Height := WizardForm.MainPanel.Height + Extra;
  WizardForm.PageNameLabel.Top := WizardForm.PageNameLabel.Top + Extra;
  WizardForm.PageDescriptionLabel.Top := WizardForm.PageDescriptionLabel.Top + Extra;
  WizardForm.WizardSmallBitmapImage.Top := WizardForm.WizardSmallBitmapImage.Top + Extra;
  WizardForm.Bevel1.Top := WizardForm.Bevel1.Top + Extra;
  WizardForm.InnerNotebook.Top := WizardForm.InnerNotebook.Top + Extra;
  WizardForm.InnerNotebook.Height := WizardForm.InnerNotebook.Height - Extra;

  ExtractTemporaryFile('banner.png');
  Banner := TBitmapImage.Create(WizardForm);
  Banner.Parent := WizardForm.MainPanel;
  Banner.SetBounds(0, 0, WizardForm.MainPanel.Width, Extra);
  Banner.Anchors := [akLeft, akTop, akRight];
  Banner.Stretch := True;
  Banner.PngImage.LoadFromFile(ExpandConstant('{tmp}\banner.png'));

  WidenSideImage(WizardForm.WizardBitmapImage, [WizardForm.WelcomeLabel1,
    WizardForm.WelcomeLabel2]);
  WidenSideImage(WizardForm.WizardBitmapImage2, [WizardForm.FinishedHeadingLabel,
    WizardForm.FinishedLabel, WizardForm.RunList]);
end;

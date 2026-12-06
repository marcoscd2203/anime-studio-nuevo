#ifndef AppVersion
  #error Pase AppVersion desde compilar.py
#endif

; Único setup, para usuarios nuevos y para actualizar: el programa, la APK, todas las fichas de personajes con
; retrato, las LoRA propias y el instructivo de esta versión. No trae motor, modelos, imágenes ni configuración:
; el asistente descarga y configura todo. compilar.py arma build\setup en cada compilación.
#define Art "arte_completo"
#define Extras "..\build\setup"

[Setup]
AppId={{D050AA93-E558-4868-86BB-98495445D201}
AppName=Anime Studio Nuevo
AppVersion={#AppVersion}
AppPublisher=Anime Studio Nuevo
DefaultDirName={localappdata}\Programs\Anime Studio Nuevo
DefaultGroupName=Anime Studio Nuevo
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
DisableProgramGroupPage=yes
DisableWelcomePage=no
DisableDirPage=no
OutputDir=..\dist\windows
OutputBaseFilename=AnimeStudioNuevo-Setup-{#AppVersion}
SetupIconFile={#Art}\setup.ico
UninstallDisplayIcon={app}\AnimeStudioNuevo.exe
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
es.WelcomeLabel1=Bienvenido a Anime Studio Nuevo
es.WelcomeLabel2=Este asistente instalará Anime Studio Nuevo en tu PC, con la lista completa de personajes, la app para el celular y un instructivo de uso.%n%nAl abrirlo por primera vez, el asistente descarga el motor y los modelos (unos 16 GB, hace falta internet), configura todo solo y te guía para conectar el celular.%n%nRecomendado: placa de video NVIDIA con 8 GB y 25 GB libres en el disco.
es.FinishedHeadingLabel=Anime Studio Nuevo está listo
es.FinishedLabel=Abrí Anime Studio Nuevo: el asistente descarga el motor y los modelos y deja todo configurado. El instructivo explica cómo usar el programa y la app del celular.
es.FinishedLabelNoIcons=Anime Studio Nuevo se instaló correctamente.

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; Flags: unchecked

[Files]
Source: "{#Art}\banner.png"; Flags: dontcopy
Source: "..\dist\windows\{#AppVersion}\AnimeStudioNuevo\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "{#Extras}\Instructivo.html"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Extras}\fichas\*"; DestDir: "{app}\fichas"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Anime Studio Nuevo"; Filename: "{app}\AnimeStudioNuevo.exe"
Name: "{autoprograms}\Instructivo de Anime Studio Nuevo"; Filename: "{app}\Instructivo.html"
Name: "{autodesktop}\Anime Studio Nuevo"; Filename: "{app}\AnimeStudioNuevo.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\AnimeStudioNuevo.exe"; Description: "Abrir Anime Studio Nuevo"; Flags: nowait postinstall skipifsilent
Filename: "{app}\Instructivo.html"; Description: "Leer el instructivo"; Flags: shellexec nowait postinstall skipifsilent

[Code]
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

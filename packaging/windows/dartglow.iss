; DartGlow for Windows: setup wizard (Inno Setup 6). Built by scripts/build_windows.py, which passes
; /DVersion and /DSource (the folder with python\, app\ and dartglow.ico).
;
; Installs for the current user only (no administrator rights) into %LOCALAPPDATA%\Programs\DartGlow.
; After copying, the bundled Python runs app\launch.py install: it downloads the pinned official
; Darts-Caller, sets up the release and the start entry and starts DartGlow (see dartglow/windows.py).
; Uninstalling removes the program and its start entry; settings and voices stay for a new install.

#ifndef Version
  #define Version "0.0.0"
#endif
#ifndef Source
  #define Source "..\..\build\windows\DartGlow"
#endif

[Setup]
AppId={{8C2F6F1E-5D5B-4C1F-9A55-2B7A0D3C9E41}
AppName=DartGlow
AppVersion={#Version}
AppVerName=DartGlow {#Version}
AppPublisher=Liam Broersma
AppPublisherURL=https://github.com/liambroersma/DartGlow
AppSupportURL=https://github.com/liambroersma/DartGlow/issues
AppUpdatesURL=https://github.com/liambroersma/DartGlow/releases
DefaultDirName={localappdata}\Programs\DartGlow
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputBaseFilename=DartGlow-Setup-{#Version}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
SetupIconFile={#Source}\dartglow.ico
UninstallDisplayIcon={app}\dartglow.ico
UninstallDisplayName=DartGlow
LicenseFile={#Source}\app\LICENSE
InfoBeforeFile=caller-notice.txt
CloseApplications=no
ShowLanguageDialog=auto
UsePreviousLanguage=no

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "nl"; MessagesFile: "compiler:Languages\Dutch.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[CustomMessages]
en.OpenDartGlow=Open DartGlow
nl.OpenDartGlow=DartGlow openen
de.OpenDartGlow=DartGlow öffnen
en.Preparing=Downloading Darts-Caller and starting DartGlow...
nl.Preparing=Darts-Caller downloaden en DartGlow starten...
de.Preparing=Darts-Caller wird heruntergeladen und DartGlow gestartet...
en.Failed=DartGlow could not finish setting up:%n%n%1%n%nRun the setup again to retry. Details: %2
nl.Failed=DartGlow kon de installatie niet afmaken:%n%n%1%n%nStart de installatie opnieuw om het nog eens te proberen. Details: %2
de.Failed=DartGlow konnte die Einrichtung nicht abschließen:%n%n%1%n%nStarte die Installation erneut, um es noch einmal zu versuchen. Details: %2

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[InstallDelete]
; A new version replaces the old program files completely.
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\app"

[Icons]
Name: "{userprograms}\DartGlow"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\launch.py"" open"; WorkingDir: "{app}"; IconFilename: "{app}\dartglow.ico"; Comment: "Open DartGlow"

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\launch.py"" open"; Description: "{cm:OpenDartGlow}"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "{app}\python\python.exe"; Parameters: """{app}\app\launch.py"" uninstall --log"; Flags: runhidden waituntilterminated; RunOnceId: "RemoveDartGlow"

[UninstallDelete]
; Files Python writes while running (compiled modules).
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\app"

[Code]
function Launch(Action: String; var Code: Integer): Boolean;
begin
  Result := Exec(ExpandConstant('{app}\python\python.exe'),
                 '"' + ExpandConstant('{app}\app\launch.py') + '" ' + Action + ' --log',
                 ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, Code);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Result := '';
  { An installed DartGlow is still running from these files: stop it before they are replaced. }
  if FileExists(ExpandConstant('{app}\python\python.exe')) then
    Launch('stop', Code);
end;

function LastError(Log: String): String;
var
  Lines: TArrayOfString;
  I: Integer;
begin
  Result := '';
  if LoadStringsFromFile(Log, Lines) then
    for I := GetArrayLength(Lines) - 1 downto 0 do
      if Pos('ERROR: ', Lines[I]) = 1 then
      begin
        Result := Copy(Lines[I], 8, Length(Lines[I]));
        Exit;
      end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
  Log: String;
begin
  if CurStep = ssPostInstall then
  begin
    WizardForm.StatusLabel.Caption := CustomMessage('Preparing');
    WizardForm.ProgressGauge.Style := npbstMarquee;
    Log := ExpandConstant('{%USERPROFILE}\.local\share\dartglow\logs\install.log');
    if not Launch('install --download-official', Code) or (Code <> 0) then
      MsgBox(FmtMessage(CustomMessage('Failed'), [LastError(Log), Log]), mbError, MB_OK);
    WizardForm.ProgressGauge.Style := npbstNormal;
  end;
end;

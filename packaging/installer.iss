; Inno Setup 6 script for Windar: a per-user install (no admin rights) of the PyInstaller folder.
; Build with scripts/build.ps1, which writes build\packaging\defines.iss and dist\Windar first.

#include "..\build\packaging\defines.iss"

#define AppName "Windar"
#define ExeName "Windar.exe"

[Setup]
; Keep this GUID: Windows recognises upgrades and the uninstaller by it.
AppId={{17D53468-0D05-4DE8-88D4-A98E76930313}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Andrea Di Vincenzo
PrivilegesRequired=lowest
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
OutputDir=..\dist
OutputBaseFilename=Windar-Setup-{#AppVersion}
SetupIconFile=..\build\packaging\windar.ico
UninstallDisplayIcon={app}\{#ExeName}
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
; A running Windar is stopped by the [Code] below once you confirm, then started again.
CloseApplications=no
; Makes Explorer reload its icons after an update, so a changed app icon shows at once.
ChangesAssociations=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"

[CustomMessages]
english.Startup=Startup:
italian.Startup=Avvio:
english.Autostart=Start Windar when I sign in to Windows (widget only)
italian.Autostart=Avvia Windar quando accedo a Windows (solo il widget)
english.IcsFiles=Calendar files:
italian.IcsFiles=File di calendario:
english.OpenIcsFiles=Offer Windar for opening calendar files (.ics)
italian.OpenIcsFiles=Proponi Windar per aprire i file di calendario (.ics)

[Tasks]
Name: "autostart"; Description: "{cm:Autostart}"; GroupDescription: "{cm:Startup}"; Flags: checkedonce
Name: "icsfiles"; Description: "{cm:OpenIcsFiles}"; GroupDescription: "{cm:IcsFiles}"; Flags: checkedonce
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\Windar\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
; The AppUserModelID matches the one Windar sets, so its notifications carry the Windar name and icon.
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#ExeName}"; AppUserModelID: "{#AppId}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#ExeName}"; AppUserModelID: "{#AppId}"; Tasks: desktopicon

[Registry]
; Same value Windar's own "Start with Windows" switch writes (desktop\autostart.py).
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "WinCalendarWidget"; ValueData: """{app}\{#ExeName}"" --background"; Tasks: autostart; Flags: uninsdeletevalue
; Calendar files. Windows lets only the user pick the program for a file type: this offers Windar for it.
Root: HKCU; Subkey: "Software\Classes\Windar.ics"; ValueType: string; ValueData: "iCalendar"; Tasks: icsfiles; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Windar.ics"; ValueType: string; ValueName: "AppUserModelID"; ValueData: "{#AppId}"; Tasks: icsfiles
Root: HKCU; Subkey: "Software\Classes\Windar.ics\DefaultIcon"; ValueType: string; ValueData: "{app}\{#ExeName},0"; Tasks: icsfiles
Root: HKCU; Subkey: "Software\Classes\Windar.ics\shell\open\command"; ValueType: string; ValueData: """{app}\{#ExeName}"" ""%1"""; Tasks: icsfiles
Root: HKCU; Subkey: "Software\Classes\.ics\OpenWithProgids"; ValueType: string; ValueName: "Windar.ics"; ValueData: ""; Tasks: icsfiles; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Windar\Capabilities"; ValueType: string; ValueName: "ApplicationName"; ValueData: "{#AppName}"; Tasks: icsfiles; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Windar\Capabilities"; ValueType: string; ValueName: "ApplicationDescription"; ValueData: "{#AppName}"; Tasks: icsfiles
Root: HKCU; Subkey: "Software\Windar\Capabilities\FileAssociations"; ValueType: string; ValueName: ".ics"; ValueData: "Windar.ics"; Tasks: icsfiles
Root: HKCU; Subkey: "Software\RegisteredApplications"; ValueType: string; ValueName: "{#AppName}"; ValueData: "Software\Windar\Capabilities"; Tasks: icsfiles; Flags: uninsdeletevalue
; Written by Windar at run time for its notifications: removed with it.
Root: HKCU; Subkey: "Software\Classes\AppUserModelId\{#AppId}"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\CLSID\{{{#ActivatorGuid}}"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueName: "WinCalendarWidget"; Flags: uninsdeletevalue dontcreatekey

[Run]
Filename: "{app}\{#ExeName}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

; Your data in %LOCALAPPDATA%\WinCalendarWidget (cache, window positions, logs) and the sign-ins
; in Windows Credential Manager are kept, so a reinstall picks up where you left off.

[Code]
// Windar keeps running in the tray, holding its files: stop it after you confirm, before files change.
procedure StopWindar();
var
  ResultCode: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/IM {#ExeName} /F', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Sleep(500);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  StopWindar();
  Result := '';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    StopWindar();
end;

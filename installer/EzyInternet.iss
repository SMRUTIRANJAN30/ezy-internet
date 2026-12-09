; Inno Setup script for Ezy Internet (Windows installer).
; Build: run build_windows.bat first (makes dist\EzyInternet), then
;   "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" installer\EzyInternet.iss
; Output: installer\Output\EzyInternet-Setup-<version>.exe
; Installs per user (no admin rights needed).

#define AppName "Ezy Internet"
#define AppVersion "1.2.5"
#define AppExe "EzyInternet.exe"

[Setup]
AppId={{6F1C7E2A-9D3B-4E52-A8B1-3C5D7E9F0A12}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Ezy Internet
AppVerName={#AppName} {#AppVersion}
UninstallDisplayName={#AppName} {#AppVersion}
VersionInfoVersion={#AppVersion}
VersionInfoProductName={#AppName}
VersionInfoProductVersion={#AppVersion}
VersionInfoDescription={#AppName} {#AppVersion} Setup
VersionInfoCompany=Ezy Internet
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=Output
OutputBaseFilename=EzyInternet-Setup-{#AppVersion}
SetupIconFile=..\assets\ezy.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "assoc"; Description: "Open &magnet links and .torrent files with Ezy Internet"; GroupDescription: "Links:"
Name: "autostart"; Description: "Start Ezy Internet when I sign in to Windows"; GroupDescription: "Start-up:"; Flags: unchecked

[Files]
Source: "..\dist\EzyInternet\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Browser extension folder"; Filename: "{app}\browser_extension"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; magnet: links
Root: HKCU; Subkey: "Software\Classes\magnet"; ValueType: string; ValueName: ""; ValueData: "URL:Magnet link"; Tasks: assoc
Root: HKCU; Subkey: "Software\Classes\magnet"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""; Tasks: assoc
Root: HKCU; Subkey: "Software\Classes\magnet\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#AppExe},0"; Tasks: assoc
Root: HKCU; Subkey: "Software\Classes\magnet\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: assoc; Flags: uninsdeletevalue
; .torrent files
Root: HKCU; Subkey: "Software\Classes\EzyInternet.torrent"; ValueType: string; ValueName: ""; ValueData: "Torrent file"; Tasks: assoc; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\EzyInternet.torrent\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#AppExe},0"; Tasks: assoc
Root: HKCU; Subkey: "Software\Classes\EzyInternet.torrent\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: assoc
Root: HKCU; Subkey: "Software\Classes\.torrent"; ValueType: string; ValueName: ""; ValueData: "EzyInternet.torrent"; Tasks: assoc; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\.torrent\OpenWithProgids"; ValueType: none; ValueName: "EzyInternet.torrent"; Tasks: assoc; Flags: uninsdeletevalue
; start with Windows (tray)
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "EzyInternet"; ValueData: """{app}\{#AppExe}"" --minimized"; Tasks: autostart; Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#AppExe}"; Description: "Start {#AppName} now"; Flags: nowait postinstall skipifsilent

[Code]
// On uninstall, offer to remove the download list, settings and history too, so a later install starts fresh.
// Downloaded files in the user's Downloads folder are never touched.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Data: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    Data := ExpandConstant('{userappdata}\EzyInternet');
    // silent uninstalls (used by updates) always keep the data
    if DirExists(Data) and (not UninstallSilent) then
      if MsgBox('Also delete your Ezy Internet download list, settings and history?' + #13#10#13#10 +
                'Choose Yes for a completely fresh start next time. Your downloaded files are NOT deleted.',
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(Data, True, True, True);
  end;
end;

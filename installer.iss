; CloakBrowser installer (Inno Setup 6)
; Compile:  ISCC.exe installer.iss   ->   Installer\CloakBrowser-Setup-<ver>.exe

; apni release ki pakki AppId (update usi app par lage) local.iss me, git me nahi
#if FileExists(SourcePath + "local.iss")
#include "local.iss"
#endif
#ifndef AppName
#define AppName "CloakBrowser"
#endif
#ifndef AppVersion
#define AppVersion "1.4.0"
#endif
#ifndef AppGuid
#define AppGuid "{{CB747F17-D333-43D9-A6E8-572E6E9A96B4}"
#endif
#ifndef ExeSrc
#define ExeSrc "dist\CloakBrowser.exe"
#endif
#define AppPublisher "ClipCut Studio"
#define AppExe "CloakBrowser.exe"

#ifdef SHARE
; TEAM installer: bina key (har banda 🔑 button se apni key lagata hai).
; ISCC /DSHARE /DSURF=<key-less confs folder> installer.iss
#define SurfSrc SURF + "\*.conf"
#define OutName AppName + "-Setup-" + AppVersion + "-team"
#else
; PRIVATE installer: aap ki key ke saath. Kisi aur ko na dein.
; ISCC /DSURF=<folder> se key wala folder badla ja sakta hai (e.g. %LOCALAPPDATA%\CloakBrowser\data\surfshark)
#ifndef SURF
#define SURF "dist\data\surfshark"
#endif
#define SurfSrc SURF + "\*"
#define OutName AppName + "-Setup-" + AppVersion
#endif

[Setup]
AppId={#AppGuid}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=Installer
OutputBaseFilename={#OutName}
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
ArchitecturesAllowed=x64compatible
; khuli app ko kabhi zabardasti band na karo (profiles ka data): neeche [Code] us ke
; khud band hone ka intezar karta hai
CloseApplications=no
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#ExeSrc}"; DestDir: "{app}"; DestName: "{#AppExe}"; Flags: ignoreversion
; Surfshark VPN configs (140 locations). App ka data folder:
;  - admin install (Program Files, read-only) -> %LOCALAPPDATA%\CloakBrowser\data
;  - sirf-mere-liye install (writable folder)  -> {app}\data
; onlyifdoesntexist + uninsneveruninstall: dobara install / update par is PC ki
; apni key (🔑 Surfshark Key) kabhi overwrite ya delete nahi hoti.
Source: "{#SurfSrc}"; DestDir: "{localappdata}\{#AppName}\data\surfshark"; Flags: ignoreversion onlyifdoesntexist uninsneveruninstall skipifsourcedoesntexist; Check: IsAdminInstallMode
Source: "{#SurfSrc}"; DestDir: "{app}\data\surfshark"; Flags: ignoreversion onlyifdoesntexist uninsneveruninstall skipifsourcedoesntexist; Check: not IsAdminInstallMode

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
; update (/SILENT /RELAUNCH=1) ke baad app dobara kholo, aam user ki haisiyat se
Filename: "{app}\{#AppExe}"; Flags: nowait skipifnotsilent runasoriginaluser; Check: Relaunch

; Note: browser engine = ego lite, har PC par alag se install hona chahiye (https://lite.ego.app/).
; Profiles/data user ke %LOCALAPPDATA%\CloakBrowser me save hote hain (writable).

[Code]
function Relaunch: Boolean;
begin
  Result := ExpandConstant('{param:RELAUNCH|0}') = '1';
end;

{ exe chal rahi ho to likhne ke liye nahi khulti }
function AppBusy: Boolean;
var
  F: String;
  S: TFileStream;
begin
  Result := False;
  F := ExpandConstant('{app}\{#AppExe}');
  if not FileExists(F) then
    Exit;
  try
    S := TFileStream.Create(F, fmOpenReadWrite);
    S.Free;
  except
    Result := True;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  I: Integer;
begin
  Result := '';
  I := 0;
  { app + us ke browsers ko aaram se band hone do: 40 second tak }
  while AppBusy and (I < 80) do
  begin
    Sleep(500);
    I := I + 1;
  end;
  if AppBusy then
    Result := 'CloakBrowser abhi khuli hui hai. Pehle usay band karein, phir dobara chalayein. Aap ka data mehfooz hai, kuch nahi badla.';
end;

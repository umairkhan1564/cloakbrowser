; CloakBrowser Updater: chhoti file jo website se LATEST installer utar kar
; chalati hai. Purani app par bhi chalti hai, naye PC par bhi. Data ko haath nahi lagati.
; Compile: ISCC updater.iss
#ifndef BASE
#define BASE "https://clipcutstudio.co/cloakbrowser/"
#endif

[Setup]
AppId=CloakBrowserUpdater
AppName=CloakBrowser Updater
AppVersion=1.0
AppPublisher=ClipCut Studio
CreateAppDir=no
Uninstallable=no
DisableReadyPage=no
PrivilegesRequired=lowest
OutputDir=Installer
OutputBaseFilename=CloakBrowser-Updater
SetupIconFile=assets\icon.ico
WizardStyle=modern
Compression=lzma2/max

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Messages]
ReadyLabel1=CloakBrowser ka latest version website se install hoga.
ReadyLabel2b=Aap ki profiles, logins aur Surfshark key waise hi rahenge. Pehle CloakBrowser band kar dein, phir Install dabayein.
FinishedHeadingLabel=CloakBrowser update ho gaya
FinishedLabelNoIcons=Latest version install ho gaya hai.
FinishedLabel=Latest version install ho gaya hai.
ClickFinish=Finish dabayein.

[Code]
var
  Page: TOutputProgressWizardPage;

procedure InitializeWizard;
begin
  Page := CreateOutputProgressPage('Download ho raha hai', 'Latest CloakBrowser website se aa raha hai.');
end;

function OnProgress(const Url, FileName: String; const Progress, ProgressMax: Int64): Boolean;
var
  Got, Max: Longint;
begin
  Got := Progress div 1024;
  Max := ProgressMax div 1024;
  if Max > 0 then
  begin
    Page.SetText(IntToStr(Got div 1024) + ' MB / ' + IntToStr(Max div 1024) + ' MB', '');
    Page.SetProgress(Got, Max);
  end;
  Result := True;
end;

{ version.json ki ek seedhi "key": "value" }
function Field(const S, Key: String): String;
var
  P: Integer;
  T: String;
begin
  Result := '';
  P := Pos('"' + Key + '"', S);
  if P = 0 then Exit;
  T := Copy(S, P + Length(Key) + 2, Length(S));
  P := Pos('"', T);
  if P = 0 then Exit;
  T := Copy(T, P + 1, Length(T));
  P := Pos('"', T);
  if P > 0 then
    Result := Copy(T, 1, P - 1);
end;

function GetInfo(var J: AnsiString): String;
begin
  Result := '';
  try
    DownloadTemporaryFile('{#BASE}version.json', 'version.json', '', nil);
    LoadStringFromFile(ExpandConstant('{tmp}\version.json'), J);
  except
    Result := 'Website se raabta nahi hua. Internet check karein aur dobara koshish karein.' + #13#10 + GetExceptionMessage;
  end;
end;

function HasEgo: Boolean;
begin
  Result := FileExists(ExpandConstant('{commonpf64}\Citro Labs\ego lite\Application\ego.exe'))
    or FileExists(ExpandConstant('{commonpf32}\Citro Labs\ego lite\Application\ego.exe'))
    or FileExists(ExpandConstant('{localappdata}\Citro Labs\ego lite\Application\ego.exe'));
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  J: AnsiString;
  Name, Sha: String;
  Code: Integer;
begin
  Result := GetInfo(J);
  if Result <> '' then
    Exit;
  Name := Field(String(J), 'file');
  Sha := Field(String(J), 'sha256');
  if (Name = '') or (Length(Sha) <> 64) then
  begin
    Result := 'Website par version ki maloomat theek nahi mili.';
    Exit;
  end;
  Page.SetText('Shuru ho raha hai...', '');
  Page.SetProgress(0, 100);
  Page.Show;
  try
    try
      { SHA-256 na mile to yahin error: adhoori/kharab file kabhi nahi chalti }
      DownloadTemporaryFile('{#BASE}' + Name, 'CloakBrowser_Setup.exe', Sha, @OnProgress);
    except
      Result := 'Download nahi hua. Dobara chalayein.' + #13#10 + GetExceptionMessage;
      Exit;
    end;
    Page.SetText('Install ho raha hai...', '');
  if not ShellExec('open', ExpandConstant('{tmp}\CloakBrowser_Setup.exe'),
      '/SILENT /NORESTART /RELAUNCH=1', '', SW_SHOW, ewWaitUntilTerminated, Code) or (Code <> 0) then
  begin
    Result := 'Update mukammal nahi hua (code ' + IntToStr(Code) + '). Purani app aur data waise hi hain. CloakBrowser band kar ke dobara chalayein.';
    Exit;
  end;
  finally
    Page.Hide;
  end;
  if not HasEgo and not WizardSilent then
    if MsgBox('CloakBrowser ko ego lite browser bhi chahiye, wo is PC par nahi mila. Us ki website kholun?', mbConfirmation, MB_YESNO) = IDYES then
      ShellExec('open', 'https://lite.ego.app/', '', '', SW_SHOW, ewNoWait, Code);
end;

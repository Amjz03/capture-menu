; ClipXP-Setup.exe: installs the built ClipXP.exe (dist\ClipXP from installer\build_exe.bat),
; then runs setup.ps1 to install FFmpeg, add the shortcuts and start it. It records with OBS's engine (libobs),
; Build (from the repo root): iscc /DAppVersion=0.0.1 installer\installer.iss   ->   Output\ClipXP-Setup.exe
; Test switch: ClipXP-Setup.exe /NOSETUP copies the files only (no FFmpeg, shortcuts or start).

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6E0C2D4B-7A51-4C8E-9B3F-CA9E3D1F2A60}
AppName=ClipXP
AppVersion={#AppVersion}
AppPublisher=Amjz03
AppPublisherURL=https://github.com/Amjz03/clipxp
DefaultDirName={localappdata}\Programs\ClipXP
DisableDirPage=yes
; 0.0.51 and older were in ...\Programs\CaptureMenu: PrepareToInstall renames that folder, so don't reuse it
UsePreviousAppDir=no
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
SourceDir=..
OutputDir=Output
OutputBaseFilename=ClipXP-Setup
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\ClipXP.exe
UninstallDisplayName=ClipXP
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
CloseApplications=no

[Messages]
WelcomeLabel2=This installs ClipXP: save the last minutes of any game with Alt + C or your controller.%n%nIt records with OBS's engine, which comes with it: no OBS Studio needed (your own OBS, if you have one, isn't touched). It installs FFmpeg if you don't have it.
FinishedLabel=ClipXP is installed and running (its icon is next to the clock).%n%nPress Alt + C in a game, or Create on your controller.

[InstallDelete]
; 0.0.51 and older were CaptureMenu.exe: an update into the same folder leaves only ClipXP.exe
Type: files; Name: "{app}\CaptureMenu.exe"

[Files]
Source: "dist\ClipXP\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "installer\setup.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion
; the licenses that go with what it carries (THIRD-PARTY-NOTICES.md says which is whose)
Source: "LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "THIRD-PARTY-NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "licenses\GPL-3.0.txt"; DestDir: "{app}\licenses"; Flags: ignoreversion
; keep a friend's settings (and the OBS password) when they update
Source: "config.json"; DestDir: "{app}"; Flags: onlyifdoesntexist

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -Command ""Get-CimInstance Win32_Process | ? {{ $_.Name -in 'ClipXP.exe', 'CaptureMenu.exe' -or ($_.Name -like 'python*.exe' -and ($_.CommandLine -like '*run_clipxp.py*' -or $_.CommandLine -like '*capture_menu.py*')) } | % {{ Stop-Process -Id $_.ProcessId -Force }"""; Flags: runhidden; RunOnceId: "StopClipXP"
; setup.ps1 adds a sign-in task and a Run entry so ClipXP starts with Windows
Filename: "reg.exe"; Parameters: "delete ""HKCU\Software\Microsoft\Windows\CurrentVersion\Run"" /v ""ClipXP"" /f"; Flags: runhidden; RunOnceId: "RemoveStartWithWindowsClipXP"
Filename: "schtasks.exe"; Parameters: "/Delete /TN ""ClipXP ({username})"" /F"; Flags: runhidden; RunOnceId: "RemoveSignInTaskClipXP"
Filename: "schtasks.exe"; Parameters: "/Delete /TN ""ClipXP watch ({username})"" /F"; Flags: runhidden; RunOnceId: "RemoveWatchTaskClipXP"
; the names up to 0.0.51 (new RunOnceIds above: one entry per RunOnceId runs, and an update keeps the old ones)
Filename: "reg.exe"; Parameters: "delete ""HKCU\Software\Microsoft\Windows\CurrentVersion\Run"" /v ""Capture Menu"" /f"; Flags: runhidden; RunOnceId: "RemoveStartWithWindows"
Filename: "schtasks.exe"; Parameters: "/Delete /TN ""Capture Menu ({username})"" /F"; Flags: runhidden; RunOnceId: "RemoveSignInTask"
Filename: "schtasks.exe"; Parameters: "/Delete /TN ""Capture Menu watch ({username})"" /F"; Flags: runhidden; RunOnceId: "RemoveWatchTask"
; ClipXP's own OBS runs from {localappdata}\ClipXP and records the last minutes there: stop it so
; they can go (only that one: the player's own OBS is left alone). CIM, not Get-Process: this is 32-bit
; PowerShell, where Get-Process can't read a 64-bit program's path. Keep this RunOnceId: an update keeps
; the older entry with it (0.0.41's taskkill /F /IM obs64.exe, which closed the player's OBS too), and
; only one entry per RunOnceId runs.
Filename: "powershell.exe"; Parameters: "-NoProfile -Command ""Get-CimInstance Win32_Process | ? {{ $_.Name -eq 'obs64.exe' -and ($_.ExecutablePath -like ($env:LOCALAPPDATA + '\ClipXP\*') -or $_.ExecutablePath -like ($env:LOCALAPPDATA + '\CaptureMenu\*')) } | % {{ Stop-Process -Id $_.ProcessId -Force }; Start-Sleep 1"""; Flags: runhidden; RunOnceId: "StopObsRecording"

[UninstallDelete]
; setup.ps1 makes these; captures in Videos\ClipXP Clips are never touched
Type: files; Name: "{userprograms}\ClipXP.lnk"
Type: files; Name: "{userstartup}\ClipXP.lnk"
Type: filesandordirs; Name: "{app}"
Type: filesandordirs; Name: "{localappdata}\ClipXP"
; and what 0.0.51 and older called them
Type: files; Name: "{userprograms}\Capture Menu.lnk"
Type: files; Name: "{userstartup}\Capture Menu.lnk"
Type: filesandordirs; Name: "{localappdata}\CaptureMenu"

[Code]
function NoSetup: Boolean;
begin
  Result := Pos('/NOSETUP', UpperCase(GetCmdTail)) > 0;
end;

function OldDir: String;
begin
  Result := ExpandConstant('{localappdata}\Programs\CaptureMenu');   // 0.0.51 and older
end;

procedure StopClipXP;
var
  Code: Integer;
begin
  // ClipXP stops, and files are replaced once it's really gone. Its "alive" mark goes first, as
  // setup.ps1's does: with it left, the watch task starts ClipXP again 3 minutes later and it
  // holds its files ("DeleteFile failed; code 5"), so every Try again fails. The engine's helpers
  // beside ClipXP.exe stop with it. The player's own OBS is never touched.
  Exec('powershell.exe', '-NoProfile -Command "Remove-Item ($env:LOCALAPPDATA + ''\ClipXP\alive''), ($env:LOCALAPPDATA + ''\CaptureMenu\alive'') -Force -ErrorAction SilentlyContinue; ' +
       'Get-CimInstance Win32_Process | ? { $_.Name -in ''ClipXP.exe'', ''CaptureMenu.exe'' -or ($_.Name -like ''python*.exe'' -and ($_.CommandLine -like ''*run_clipxp.py*'' -or $_.CommandLine -like ''*capture_menu.py*'')) -or ' +
       '($_.Name -like ''obs-*.exe'' -and ($_.ExecutablePath -like ''' + ExpandConstant('{app}') + '\*'' -or $_.ExecutablePath -like ''' + OldDir + '\*'')) } | % { Stop-Process -Id $_.ProcessId -Force }; ' +
       'foreach ($i in 1..80) { if (-not (Get-Process ClipXP, CaptureMenu -ErrorAction SilentlyContinue)) { break }; Start-Sleep -Milliseconds 250 }"',
       '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  if not NoSetup then
    StopClipXP;   // an older copy may hold its files open
  // 0.0.51 and older: their folder (with config.json, the settings) becomes ClipXP's
  // (renamed if it can be; if not, at least the settings come along)
  if DirExists(OldDir) and not DirExists(ExpandConstant('{app}')) then
    if not RenameFile(OldDir, ExpandConstant('{app}')) and ForceDirectories(ExpandConstant('{app}')) then
      FileCopy(OldDir + '\config.json', ExpandConstant('{app}\config.json'), True);
  Result := '';
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
  Log: String;
begin
  if (CurStep <> ssPostInstall) or NoSetup then
    Exit;
  WizardForm.StatusLabel.Caption := 'Installing FFmpeg and starting ClipXP. This can take a minute...';
  WizardForm.ProgressGauge.Style := npbstMarquee;
  try
    if not Exec('powershell.exe',
                '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\setup.ps1') + '" -InstallDir "' + ExpandConstant('{app}') + '"',
                ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, Code) then
      Code := -1;
  finally
    WizardForm.ProgressGauge.Style := npbstNormal;
  end;
  if Code <> 0 then
  begin
    Log := ExpandConstant('{app}\setup.log');
    if MsgBox('ClipXP is installed, but something still needs attention (for example FFmpeg didn''t install).' + #13#10#13#10 +
              'Open the setup log to see what to fix? Running ClipXP-Setup.exe again usually sorts it out.',
              mbConfirmation, MB_YESNO) = IDYES then
      ShellExec('', 'notepad.exe', '"' + Log + '"', '', SW_SHOWNORMAL, ewNoWait, Code);
  end;
end;

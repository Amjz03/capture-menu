# Install / update / uninstall cases for CaptureMenu-Setup.exe on a real Windows (GitHub's runner).
# usage: setup_cases.ps1 -Old <0.0.50 Setup.exe> -Rel <0.0.51 Setup.exe> -Out <folder> [-Only 1,2,...]
# Builds this branch's Setup ("new") from the release's own files + installer\installer.iss, then runs
# each case from a clean state. Gate cases must pass; info cases only report. Writes Out\results.md and
# exits 1 if a gate case fails.
param([string]$Old, [string]$Rel, [string]$Out = "out", [string[]]$Only = @())

$ErrorActionPreference = "Continue"
$Repo = Split-Path -Parent $PSScriptRoot
New-Item -ItemType Directory -Force $Out | Out-Null
$Out = (Resolve-Path $Out).Path
$Old = (Resolve-Path $Old).Path; $Rel = (Resolve-Path $Rel).Path
$AppId = "{6E0C2D4B-7A51-4C8E-9B3F-CA9E3D1F2A60}_is1"
$UninstKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$AppId"
$DefaultApp = Join-Path $env:LOCALAPPDATA "Programs\CaptureMenu"
$Data = Join-Path $env:LOCALAPPDATA "CaptureMenu"
$Alive = Join-Path $Data "alive"
$Clips = Join-Path ([Environment]::GetFolderPath("MyVideos")) "Capture Menu Clips"
$OddDirs = @("C:\Test Space\Capture Menu", "C:\اختبار عربي\CaptureMenu", "C:\O'Brien\CaptureMenu")
$results = New-Object System.Collections.Generic.List[object]

function Note($t) { Write-Host "    $t" }
# What was running when something hung (Setup's own processes, setup.ps1, winget, the app)
function Save-Processes($name) {
    Get-CimInstance Win32_Process | Select-Object ProcessId, ParentProcessId, Name, CommandLine |
        Format-Table -AutoSize -Wrap | Out-String -Width 400 | Set-Content (Join-Path $Out "$name.txt")
    # a window nobody can see (a prompt) is a common reason for a silent install to wait
    Get-Process | Where-Object MainWindowTitle | Select-Object Id, Name, MainWindowTitle | Format-Table -AutoSize |
        Out-String -Width 300 | Add-Content (Join-Path $Out "$name.txt")
    Note "processes saved to $name.txt"
}
# A command with a time limit; returns its exit code or "HANG"
function Run-Timed($exe, [string[]]$arguments, $name, [int]$timeout = 600) {
    $p = Start-Process -FilePath $exe -ArgumentList $arguments -PassThru -NoNewWindow `
         -RedirectStandardOutput (Join-Path $Out "$name.out.txt") -RedirectStandardError (Join-Path $Out "$name.err.txt")
    if ($p.WaitForExit($timeout * 1000)) { return $p.ExitCode }
    Save-Processes "$name.hang"; Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue; "HANG"
}
function App-Dir { $d = (Get-ItemProperty $UninstKey -ErrorAction SilentlyContinue).InstallLocation
                   if ($d) { $d.TrimEnd('\') } else { $DefaultApp } }

function Stop-All {
    Get-CimInstance Win32_Process | Where-Object {
        $_.Name -in @("CaptureMenu.exe", "notepad.exe", "ping.exe") -or $_.Name -like "obs*" -or $_.Name -like "_iu*" -or
        $_.Name -like "CaptureMenu-Setup*" -or $_.Name -like "ffmpeg*" -or
        ($_.CommandLine -like "*hold_dll*") -or ($_.CommandLine -like "*capture_menu.py*") -or ($_.CommandLine -like "*child_probe*")
    } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Get-Job | Remove-Job -Force -ErrorAction SilentlyContinue
    Start-Sleep 2
}

function Reset-All {
    Stop-All
    foreach ($d in @($DefaultApp, $Data) + $OddDirs) { Remove-Item -LiteralPath $d -Recurse -Force -ErrorAction SilentlyContinue }
    Remove-Item $UninstKey -Recurse -Force -ErrorAction SilentlyContinue
    Remove-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "Capture Menu" -ErrorAction SilentlyContinue
    foreach ($t in "Capture Menu ($env:USERNAME)", "Capture Menu watch ($env:USERNAME)") { schtasks /Delete /TN $t /F *> $null }
}

# Runs Setup silently with a log; never waits forever. Returns @{ok; code; log; lines}
function Run-Setup($exe, $name, [string[]]$extra = @(), [int]$timeout = 300) {
    $log = Join-Path $Out "$name.inno.log"
    $args = @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", "/LOG=`"$log`"") + $extra
    $t0 = Get-Date
    $p = Start-Process -FilePath $exe -ArgumentList $args -PassThru
    $code = if ($p.WaitForExit($timeout * 1000)) { $p.ExitCode } else { "HANG" }
    if ($code -eq "HANG") { Save-Processes "$name.hang" ; Stop-All }
    $text = Get-Content -LiteralPath $log -Raw -ErrorAction SilentlyContinue
    $bad = @(Select-String -LiteralPath $log -Pattern "DeleteFile failed|code 5|Access is denied|Rolling back|Installation process failed|Exception|Fatal" -ErrorAction SilentlyContinue |
             ForEach-Object { $_.Line.Trim() } | Select-Object -First 6)
    $ok = ($code -eq 0) -and ($text -match "Installation process succeeded") -and -not $bad
    Note ("setup {0}: exit={1} {2:n0}s ok={3}" -f $name, $code, ((Get-Date) - $t0).TotalSeconds, $ok)
    $bad | ForEach-Object { Note "  $_" }
    Get-Process notepad -ErrorAction SilentlyContinue | Stop-Process -Force   # setup.ps1's "something needs attention"
    @{ ok = $ok; code = $code; log = $log; lines = $bad }
}

function Start-App([string]$dir = (App-Dir)) {
    Get-Process CaptureMenu -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Process -FilePath (Join-Path $dir "CaptureMenu.exe") -WorkingDirectory $dir | Out-Null
    Start-Sleep 12
    $p = Get-Process CaptureMenu -ErrorAction SilentlyContinue
    # the running app touches its alive mark every minute; make it so now instead of waiting a minute
    if ($p -and -not (Test-Path $Alive)) { New-Item -ItemType File -Force $Alive | Out-Null }
    Note ("app running: {0} alive mark: {1}" -f [bool]$p, (Test-Path $Alive))
    [bool]$p
}

function Quit-App { Remove-Item $Alive -Force -ErrorAction SilentlyContinue; Get-Process CaptureMenu -ErrorAction SilentlyContinue | Stop-Process -Force; Start-Sleep 2 }

# The watch task's action (CaptureMenu.exe --watch), fired every 0.7 s while Setup runs, with the alive
# mark aged past runtime.SILENT so a left-behind mark means "start it again" (minutes squeezed into seconds).
function Start-Watch($dir) {
    Start-Job -ArgumentList (Join-Path $dir "CaptureMenu.exe"), $Alive -ScriptBlock {
        param($exe, $alive)
        while ($true) {
            if (Test-Path $alive) { (Get-Item $alive).LastWriteTime = (Get-Date).AddSeconds(-200) }
            if (Test-Path $exe) { Start-Process -FilePath $exe -ArgumentList "--watch" -ErrorAction SilentlyContinue }
            Start-Sleep -Milliseconds 700
        }
    }
}

# A process that isn't Capture Menu holding a DLL from the install folder (LoadLibrary), like a child that
# inherited _internal on its DLL search path.
function Start-Holder($dll) {
    $ps1 = Join-Path $Out "hold_dll.ps1"
    Set-Content $ps1 -Encoding UTF8 -Value @'
param($dll)
Add-Type -Namespace W -Name K -MemberDefinition '[DllImport("kernel32", CharSet = CharSet.Unicode)] public static extern System.IntPtr LoadLibraryW(string p);'
if ([W.K]::LoadLibraryW($dll) -eq [IntPtr]::Zero) { exit 3 }
Start-Sleep 1800
'@
    $p = Start-Process powershell -ArgumentList "-NoProfile", "-File", "`"$ps1`"", "`"$dll`"" -WindowStyle Hidden -PassThru
    Start-Sleep 4
    Note ("holder pid {0} has {1}: {2}" -f $p.Id, (Split-Path $dll -Leaf), [bool](($p | Get-Process).Modules | Where-Object FileName -eq $dll))
    $p
}

function Result($id, $title, [bool]$pass, [bool]$gate, $detail) {
    $s = if ($pass) { "PASS" } elseif ($gate) { "FAIL" } else { "INFO" }
    Write-Host ("==> {0} {1}: {2}  {3}" -f $id, $title, $s, $detail) -ForegroundColor $(if ($s -eq "FAIL") { "Red" } else { "Green" })
    $results.Add([pscustomobject]@{ id = $id; title = $title; status = $s; gate = $gate; detail = $detail })
    Write-Results   # after every case, so a run that stops early still says how far it got
}
function Write-Results {
    $md = @("| Case | What | Result | Detail |", "|---|---|---|---|")
    $results | ForEach-Object { $md += "| $($_.id) | $($_.title) | $($_.status) | $($_.detail -replace '\|', '/') |" }
    $md | Set-Content (Join-Path $Out "results.md") -Encoding UTF8
    $md
}
function Want($id) { -not $Only -or ($Only -contains ($id -replace '[a-z]$', '')) -or ($Only -contains $id) }
function Lines($r) { "exit=$($r.code) " + (($r.lines | Select-Object -First 2) -join " | ") }

# ---------------------------------------------------------------- build this branch's Setup
Write-Host "--- build this branch's Setup from v0.0.51's files"
Reset-All
$stage = "C:\stage\CaptureMenu"
Remove-Item C:\stage -Recurse -Force -ErrorAction SilentlyContinue
$r = Run-Setup $Rel "build-extract" @("/NOSETUP", "/DIR=`"$stage`"")
$dist = Join-Path $Repo "dist\CaptureMenu"
Remove-Item (Join-Path $Repo "dist") -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $dist | Out-Null
$notDist = @("setup.ps1", "README.md", "LICENSE.txt", "THIRD-PARTY-NOTICES.md", "licenses", "config.json", "unins000.exe", "unins000.dat")
Get-ChildItem $stage -Force | Where-Object { $_.Name -notin $notDist } | ForEach-Object { Copy-Item $_.FullName $dist -Recurse -Force }
Reset-All; Remove-Item C:\stage -Recurse -Force -ErrorAction SilentlyContinue
$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (-not (Test-Path $iscc)) { choco install innosetup -y --no-progress | Out-Null }
Push-Location $Repo; & $iscc /Q /DAppVersion=0.0.51 installer\installer.iss; Pop-Location
$New = Join-Path $Repo "Output\CaptureMenu-Setup.exe"
if (-not (Test-Path $New)) { throw "couldn't build this branch's Setup" }
Note ("installer.iss differs from v0.0.51's: " + [bool](git -C $Repo diff --name-only v0.0.51 -- installer/installer.iss))
Note ("winget on this runner: " + [bool](Get-Command winget -ErrorAction SilentlyContinue))

# ---------------------------------------------------------------- cases
if (Want 1) {
    Write-Host "--- 1 fresh install"; Reset-All
    $r = Run-Setup $New "c1-fresh"
    $run = [bool](Get-Process CaptureMenu -ErrorAction SilentlyContinue)
    Result "1" "Fresh install" $r.ok $true "$(Lines $r); app started by setup.ps1: $run"
}
if (Want 2) {
    Write-Host "--- 2 0.0.50 -> new, app running, watch task firing during the copy"; Reset-All
    $null = Run-Setup $Old "c2-install-050"; $up = Start-App
    $w = Start-Watch (App-Dir); $r = Run-Setup $New "c2-update"; Stop-Job $w
    Result "2" "0.0.50 -> 0.0.51, running + watch firing" $r.ok $true "$(Lines $r); app was running: $up"

    Write-Host "--- 2c control: same with 0.0.50's own Setup (the photo's case)"; Reset-All
    $null = Run-Setup $Old "c2c-install-050"; $up = Start-App
    $w = Start-Watch (App-Dir); $r = Run-Setup $Old "c2c-update-050" @() 600; Stop-Job $w
    Result "2c" "Control: 0.0.50 Setup, same steps (expected to fail like the photo)" $r.ok $false "$(Lines $r)"
}
if (Want 3) {
    Write-Host "--- 3 0.0.50 -> new, app not running"; Reset-All
    $null = Run-Setup $Old "c3-install-050"; Quit-App
    $r = Run-Setup $New "c3-update"
    Result "3" "0.0.50 -> 0.0.51, not running" $r.ok $true (Lines $r)
}
if (Want 4) {
    Write-Host "--- 4 repair (new over new)"; Reset-All
    $null = Run-Setup $New "c4-install"; $up = Start-App
    $r = Run-Setup $New "c4a-repair-running"
    Result "4a" "Repair, running" $r.ok $true "$(Lines $r); app was running: $up"
    Quit-App; $r = Run-Setup $New "c4b-repair-stopped"
    Result "4b" "Repair, not running" $r.ok $true (Lines $r)
}
if (Want 5) {
    Write-Host "--- 5a an engine helper (obs-ffmpeg-mux.exe) running from the install folder"; Reset-All
    $null = Run-Setup $New "c5a-install"; $dir = App-Dir; $up = Start-App
    $mux = Join-Path $dir "obs-ffmpeg-mux.exe"
    if (Test-Path $mux) {
        Copy-Item "$env:SystemRoot\System32\PING.EXE" $mux -Force   # same name and place, stays running
        Start-Process $mux -ArgumentList "-n", "900", "127.0.0.1" -WindowStyle Hidden
        Start-Sleep 2; Note ("helper running: " + [bool](Get-Process obs-ffmpeg-mux -ErrorAction SilentlyContinue))
        $r = Run-Setup $New "c5a-update"
        Result "5a" "Engine helper obs-ffmpeg-mux.exe running from {app}" $r.ok $true (Lines $r)
    } else { Result "5a" "Engine helper obs-ffmpeg-mux.exe running from {app}" $false $false "no obs-ffmpeg-mux.exe beside CaptureMenu.exe" }

    Write-Host "--- 5b which child processes load DLLs from the install folder (inherited DLL search path)"
    $ff = (Get-Command ffmpeg -ErrorAction SilentlyContinue).Source
    if (-not $ff) { $ff = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Gyan.FFmpeg*\*\bin\ffmpeg.exe" -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName }
    $probe = Join-Path $Out "child_probe.py"
    Set-Content $probe -Encoding UTF8 -Value @'
import ctypes, subprocess, sys, time
ctypes.windll.kernel32.SetDllDirectoryW(sys.argv[1])        # what the .exe build's bootloader does
p = subprocess.Popen(sys.argv[2:], creationflags=0x08000000 | 0x00004000)   # media.QUIET, like media.py
print(p.pid, flush=True); time.sleep(1800)
'@
    $internal = Join-Path $dir "_internal"
    $kids = @(, @("powershell", "powershell.exe", "-NoProfile", "-Command", "Start-Sleep 1800"))
    if ($ff) { $kids += ,@("ffmpeg", $ff, "-v", "error", "-f", "lavfi", "-i", "sine=d=1800", "-f", "null", "-") }
    $held = @()
    foreach ($k in $kids) {
        $pr = Start-Process python -ArgumentList (@("`"$probe`"", "`"$internal`"") + ($k[1..($k.Count - 1)] | ForEach-Object { "`"$_`"" })) -PassThru -WindowStyle Hidden -RedirectStandardOutput "$Out\probe-$($k[0]).txt"
        Start-Sleep 8
        $kidPid = [int]((Get-Content "$Out\probe-$($k[0]).txt" -ErrorAction SilentlyContinue | Select-Object -First 1) -as [int])
        $mods = @((Get-Process -Id $kidPid -ErrorAction SilentlyContinue).Modules | Where-Object { $_.FileName -like "$dir\*" } | ForEach-Object { Split-Path $_.FileName -Leaf })
        Note ("{0} child: {1} DLL(s) from the install folder: {2}" -f $k[0], $mods.Count, ($mods -join ", "))
        if ($mods) { $held += "$($k[0]): $($mods -join ',')" }
    }
    $r = Run-Setup $New "c5b-update-with-children"
    Result "5b" "Children started by the app (ffmpeg$(if (-not $ff) {' not found'}), PowerShell) during an update" $r.ok $true "$(Lines $r); children holding {app} DLLs: $(if ($held) { $held -join '; ' } else { 'none' })"

    Write-Host "--- 5c an unrelated process holding _internal\VCRUNTIME140.dll (silent mode)"; Reset-All
    $null = Run-Setup $New "c5c-install"; Quit-App
    $h = Start-Holder (Join-Path (App-Dir) "_internal\VCRUNTIME140.dll")
    $r = Run-Setup $New "c5c-update-locked" @() 300
    Stop-Process -Id $h.Id -Force -ErrorAction SilentlyContinue
    $state = if ($r.code -eq "HANG") { "HANGS" } elseif ($r.ok) { "succeeds" } else { "fails and reports exit $($r.code)" }
    Result "5c" "Unrelated process holds an {app} DLL, silent Setup $state" $r.ok $false (Lines $r)
}
if (Want 6) {
    Write-Host "--- 6 in-app updater's handoff (updates.run_update_installer) while the app runs"; Reset-All
    $null = Run-Setup $New "c6-install"; $up = Start-App
    Remove-Item $Alive -Force -ErrorAction SilentlyContinue      # updater: ALIVE.unlink() first
    $log = Join-Path $Out "c6-updater.inno.log"
    $p = Start-Process $New -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG=`"$log`"" -PassThru
    Start-Sleep -Milliseconds 300; Get-Process CaptureMenu -ErrorAction SilentlyContinue | Stop-Process   # QApplication.quit()
    $done = $p.WaitForExit(300000)
    if (-not $done) { Save-Processes "c6.hang"; Stop-All }
    $ok = $done -and $p.ExitCode -eq 0 -and ((Get-Content $log -Raw) -match "Installation process succeeded") -and -not (Select-String $log -Pattern "DeleteFile failed")
    $after = [bool](Get-Process CaptureMenu -ErrorAction SilentlyContinue)
    Result "6" "In-app updater handoff (same switches), app running" $ok $true "exit=$($p.ExitCode); app running again after: $after"
}
if (Want 7) {
    Write-Host "--- 7 winget"
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Reset-All
        $null = Run-Timed "winget" @("settings", "--enable", "LocalManifestFiles") "c7-winget-settings" 120
        $m50 = Join-Path $Out "winget-050"; New-Item -ItemType Directory -Force $m50 | Out-Null
        foreach ($f in "Amjz03.CaptureMenu.yaml", "Amjz03.CaptureMenu.installer.yaml", "Amjz03.CaptureMenu.locale.en-US.yaml") {
            git -C $Repo show "b97a834:installer/winget/$f" | Set-Content (Join-Path $m50 $f) -Encoding UTF8 }
        $wa = @("--silent", "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity")
        $a = Run-Timed "winget" (@("install", "--manifest", "`"$m50`"") + $wa) "c7-winget-050"
        Note ("winget 0.0.50: exit $a"); $up = Start-App
        $code = Run-Timed "winget" (@("install", "--manifest", "`"$(Join-Path $Repo 'installer\winget')`"") + $wa) "c7-winget-051"
        Note ("winget 0.0.51: exit $code")
        $ver = (Get-ItemProperty $UninstKey -ErrorAction SilentlyContinue).DisplayVersion
        # control: does winget finish any installer that runs a program on this runner?
        $ctl = Run-Timed "winget" (@("install", "-e", "--id", "JRSoftware.InnoSetup") + $wa) "c7-winget-control-innosetup" 600
        Note ("winget control (Inno Setup's own installer): exit $ctl")
        $diag = Get-ChildItem "$env:LOCALAPPDATA\Packages\Microsoft.DesktopAppInstaller_8wekyb3d8bbwe\LocalState\DiagOutputDir" -ErrorAction SilentlyContinue
        $diag | Copy-Item -Destination (New-Item -ItemType Directory -Force (Join-Path $Out "winget-diag")) -ErrorAction SilentlyContinue
        $sig = (Get-AuthenticodeSignature $Old).Status; Note "0.0.50 Setup signature: $sig"
        # winget on GitHub's runner can't be told apart from a real hang: report it, the PC checks it
        Result "7" "winget 0.0.50 then 0.0.51 (release Setup), app running" (($code -eq 0) -and $ver -eq "0.0.51") $false "winget exit=$code; installed version $ver; app was running: $up; control (Inno Setup via winget) exit=$ctl; our Setup's signature: $sig"
    } else { Result "7" "winget" $false $false "winget isn't on this runner: see 5c for silent Setup on a locked file" }
}
if (Want 8) {
    Write-Host "--- 8 /NOSETUP while the app runs"; Reset-All
    $null = Run-Setup $New "c8-install"; $up = Start-App
    $r = Run-Setup $New "c8-nosetup-running" @("/NOSETUP") 300
    Result "8" "/NOSETUP (test switch) while running" $r.ok $false "$(Lines $r); app was running: $up"
}
if (Want 9) {
    Write-Host "--- 9 uninstall while running, then reinstall"; Reset-All
    $null = Run-Setup $New "c9-install"; $dir = App-Dir; $up = Start-App
    New-Item -ItemType Directory -Force $Clips | Out-Null; Set-Content (Join-Path $Clips "kept-test.mp4") "x"
    $p = Start-Process (Join-Path $dir "unins000.exe") -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG=`"$Out\c9-uninstall.log`"" -PassThru
    $p.WaitForExit(300000) | Out-Null
    foreach ($i in 1..60) { if (-not (Get-Process _iu* -ErrorAction SilentlyContinue)) { break }; Start-Sleep 2 }
    Start-Sleep 3
    $left = @()
    if (Test-Path $dir) { $left += "{app}: " + ((Get-ChildItem $dir -Recurse -Force | Select-Object -First 5 | ForEach-Object Name) -join ",") }
    if (Test-Path $Data) { $left += "LOCALAPPDATA\CaptureMenu" }
    if (Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "Capture Menu" -ErrorAction SilentlyContinue) { $left += "Run entry" }
    foreach ($t in "Capture Menu ($env:USERNAME)", "Capture Menu watch ($env:USERNAME)") { schtasks /Query /TN $t *> $null; if ($LASTEXITCODE -eq 0) { $left += "task $t" } }
    if (Get-Process CaptureMenu -ErrorAction SilentlyContinue) { $left += "CaptureMenu.exe still running" }
    $kept = Test-Path (Join-Path $Clips "kept-test.mp4")
    Result "9a" "Uninstall while running" (-not $left -and $kept) $true "left behind: $(if ($left) { $left -join '; ' } else { 'nothing' }); clips kept: $kept; app was running: $up"
    $r = Run-Setup $New "c9b-reinstall"
    Result "9b" "Reinstall after uninstall" $r.ok $true (Lines $r)
}
if (Want 10) {
    Write-Host "--- 10 Capture Menu from source (python capture_menu.py) running during Setup"; Reset-All
    $null = Run-Setup $New "c10-install"; Quit-App   # one copy at a time: the source copy runs instead
    $src = Start-Process python -ArgumentList "`"$(Join-Path $Repo 'capture_menu.py')`"" -WorkingDirectory $Repo -PassThru
    Start-Sleep 10; $srcUp = -not $src.HasExited
    $r = Run-Setup $New "c10-update"
    Result "10" "Source copy running during Setup" $r.ok $true "$(Lines $r); source copy was running: $srcUp, still running after: $(-not $src.HasExited) (Setup stops it)"
}
if (Want 11) {
    $n = 0
    foreach ($d in $OddDirs) {
        $n++; Write-Host "--- 11 install folder '$d', update while running"; Reset-All
        $r1 = Run-Setup $New "c11-$n-install" @("/DIR=`"$d`"")
        $up = Start-App $d
        $r = Run-Setup $New "c11-$n-update"
        Result "11$([char](96 + $n))" "Path with $(@('spaces', 'Arabic letters', 'an apostrophe')[$n - 1]): $d" ($r1.ok -and $r.ok) $true "install: $(Lines $r1); update: $(Lines $r); app was running: $up"
    }
}
if (Want 12) {
    Write-Host "--- 12 downgrade to 0.0.50"; Reset-All
    $null = Run-Setup $New "c12-install"; $up = Start-App
    $r = Run-Setup $Old "c12a-downgrade-running"
    Result "12a" "Downgrade 0.0.51 -> 0.0.50, running" $r.ok $true "$(Lines $r); app was running: $up"
    Reset-All; $null = Run-Setup $New "c12b-install"; Quit-App
    $r = Run-Setup $Old "c12b-downgrade-stopped"
    Result "12b" "Downgrade 0.0.51 -> 0.0.50, not running" $r.ok $true (Lines $r)
}
Reset-All

$md = Write-Results
if ($env:GITHUB_STEP_SUMMARY) { $md | Add-Content $env:GITHUB_STEP_SUMMARY -Encoding UTF8 }
$failed = @($results | Where-Object status -eq "FAIL")
Write-Host ""; $md | ForEach-Object { Write-Host $_ }
if ($failed) { Write-Host "FAILED gate cases: $(($failed | ForEach-Object id) -join ', ')" -ForegroundColor Red; exit 1 }
Write-Host "All gate cases passed"

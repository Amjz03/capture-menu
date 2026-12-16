# ClipXP one-click setup: installs what it needs, copies the app to a fixed folder,
# connects OBS, adds shortcuts, starts it, then checks that everything is ready.
# Running it again updates an existing install and keeps its settings.
param([string]$InstallDir = (Join-Path $env:LOCALAPPDATA "Programs\ClipXP"))

$ErrorActionPreference = "Continue"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
# The release zip has everything side by side; in the repo this script sits in installer\
$appSource = $here
if (-not (Test-Path (Join-Path $here "run_clipxp.py")) -and -not (Test-Path (Join-Path $here "ClipXP.exe")) -and
    (Test-Path (Join-Path $here "..\run_clipxp.py"))) {
    $appSource = (Resolve-Path (Join-Path $here "..")).Path
}
$utf8 = New-Object System.Text.UTF8Encoding $false   # JSON without a BOM
$total = 7
$script:step = 0

function Step($text) {
    $script:step++
    Write-Host ""
    Write-Host "[$script:step/$total] $text" -ForegroundColor Cyan
}
function Ok($text)   { Write-Host "   OK  $text" -ForegroundColor Green }
function Warn($text) { Write-Host "   !!  $text" -ForegroundColor Yellow }
function Fail($text) {
    Write-Host ""
    Write-Host "   Setup stopped: $text" -ForegroundColor Red
    exit 1
}

function Install-Package($id, $label) {
    Write-Host "   $label ..." -NoNewline
    winget install -e --id $id --silent --accept-package-agreements --accept-source-agreements *> $null
    # winget exits non-zero when it's already installed, which is fine
    Write-Host " done"
}

function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User")
}

# A Python that really runs (not the Microsoft Store stub that only opens the Store)
function Find-Python {
    $candidates = @()
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $p = (& py -3 -c "import sys; print(sys.executable)" 2>$null)
        if ($p) { $candidates += $p.Trim() }
    }
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source -notlike "*WindowsApps*") { $candidates += $cmd.Source }
    $candidates += Get-ChildItem (Join-Path $env:LOCALAPPDATA "Programs\Python\Python3*\python.exe") -ErrorAction SilentlyContinue |
                   Sort-Object FullName -Descending | ForEach-Object { $_.FullName }
    foreach ($c in $candidates) {
        if ($c -and (Test-Path $c)) {
            & $c -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" 2>$null
            if ($LASTEXITCODE -eq 0) { return $c }
        }
    }
    return $null
}

# Same places ClipXP itself looks
function Find-FFmpeg {
    $local = Join-Path $InstallDir "ffmpeg.exe"
    if (Test-Path $local) { return $local }
    $cmd = Get-Command ffmpeg -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $winget = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet"
    $link = Join-Path $winget "Links\ffmpeg.exe"
    if (Test-Path $link) { return $link }
    $pkg = Get-ChildItem (Join-Path $winget "Packages\Gyan.FFmpeg*\*\bin\ffmpeg.exe") -ErrorAction SilentlyContinue |
           Sort-Object FullName -Descending | Select-Object -First 1
    if ($pkg) { return $pkg.FullName }
    return $null
}

# ClipXP runs its own OBS: the official portable zip, checked against its published SHA-256, in a
# folder of its own. The player's own OBS (if they have one) is never touched.
# Not 33.0.1: its MP4 output splits only when a keyframe lands within 1 ms of the split time, so the
# last minutes grow into one file that's never split. Check a newer one splits before moving to it.
$ObsVersion = "32.2.2"
$ObsSha256 = "4d6e40e3ab155f56b30de517380566a206d74b63cdf5ad49aa596924768f97e1"
$ObsDir = Join-Path $env:LOCALAPPDATA "ClipXP\OBS"
$ObsExe = Join-Path $ObsDir "bin\64bit\obs64.exe"
$ObsConfig = Join-Path $ObsDir "config\obs-studio"

# Only the OBS running from our folder; taskkill without /F asks it to close like clicking the X
# (OBS rewrites its settings when it exits), and it's ended if it doesn't. CIM, not Get-Process: the
# installer runs this in 32-bit PowerShell, where Get-Process can't read a 64-bit program's path.
function Stop-OurObs {
    $ours = @(Get-CimInstance Win32_Process -Filter "Name = 'obs64.exe'" -ErrorAction SilentlyContinue |
              Where-Object { $_.ExecutablePath -ieq $ObsExe } | ForEach-Object { $_.ProcessId })
    if ($ours) {
        $ours | ForEach-Object { taskkill /PID $_ *> $null }
        Wait-Process -Id $ours -Timeout 20 -ErrorAction SilentlyContinue
        Stop-Process -Id $ours -Force -ErrorAction SilentlyContinue
    }
}

# Unpacks next to the old copy and swaps only once it's complete; an update keeps our OBS's settings
function Install-OurObs {
    if ((Test-Path $ObsExe) -and (Get-Item $ObsExe).VersionInfo.ProductVersion -like "$ObsVersion*") {
        Write-Host "   OBS Studio $ObsVersion already in place"
        return
    }
    Write-Host "   OBS Studio $ObsVersion for ClipXP (about 190 MB) ..." -NoNewline
    $zip = Join-Path $env:TEMP "ClipXP-OBS-$ObsVersion.zip"
    $new = "$ObsDir.new"
    $old = "$ObsDir.old"
    try {
        curl.exe -fsSL -o $zip "https://github.com/obsproject/obs-studio/releases/download/$ObsVersion/OBS-Studio-$ObsVersion-Windows-x64.zip"
        if ($LASTEXITCODE -ne 0) { throw "the download failed" }
        if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $ObsSha256) { throw "the download isn't the official file" }
        Remove-Item $new, $old -Recurse -Force -ErrorAction SilentlyContinue
        New-Item -ItemType Directory -Force $new | Out-Null
        & "$env:SystemRoot\System32\tar.exe" -xf $zip -C $new   # Windows' own: Git's tar can't read C:\ paths
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path (Join-Path $new "bin\64bit\obs64.exe"))) { throw "unpacking failed" }
        New-Item -ItemType File -Force (Join-Path $new "portable_mode.txt") | Out-Null   # settings stay in its folder
        New-Item -ItemType File -Force (Join-Path $new "disable_updater.txt") | Out-Null # Setup picks its version
        Stop-OurObs
        if (Test-Path $ObsDir) { Rename-Item $ObsDir $old -ErrorAction Stop }
        Move-Item $new $ObsDir -ErrorAction Stop
        if (Test-Path (Join-Path $old "config")) { Move-Item (Join-Path $old "config") (Join-Path $ObsDir "config") }
        Remove-Item $old -Recurse -Force -ErrorAction SilentlyContinue
        Write-Host " done"
    } catch {
        Write-Host " failed: $_"
        Remove-Item $new -Recurse -Force -ErrorAction SilentlyContinue
        if (-not (Test-Path $ObsDir) -and (Test-Path $old)) { Rename-Item $old $ObsDir }
    } finally {
        Remove-Item $zip -Force -ErrorAction SilentlyContinue
    }
}

function Stop-ClipXP {
    # stopped on purpose: the watch task (every 3 minutes) mustn't start it again mid-install
    Remove-Item "$env:LOCALAPPDATA\ClipXP\alive", "$env:LOCALAPPDATA\CaptureMenu\alive" -Force -ErrorAction SilentlyContinue
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -in "ClipXP.exe", "CaptureMenu.exe" -or
                       ($_.Name -like "python*.exe" -and ($_.CommandLine -like "*run_clipxp.py*" -or $_.CommandLine -like "*capture_menu.py*")) } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}

Write-Host ""
Write-Host "  ClipXP setup" -ForegroundColor White
Write-Host "  This takes a few minutes the first time. Leave this window open." -ForegroundColor Gray

# 0.0.51 and older were Capture Menu: their folders are renamed once, with the app (and its OBS) stopped.
# Whatever can't be renamed yet (open in another window) is used where it is, and tried again next time.
$oldInstall = Join-Path $env:LOCALAPPDATA "Programs\CaptureMenu"
if (-not $PSBoundParameters.ContainsKey("InstallDir") -and (Test-Path $oldInstall) -and -not (Test-Path $InstallDir)) {
    Stop-ClipXP
    try { Rename-Item $oldInstall $InstallDir -ErrorAction Stop } catch { $InstallDir = $oldInstall }
}
$oldData = Join-Path $env:LOCALAPPDATA "CaptureMenu"
if ((Test-Path $oldData) -and -not (Test-Path (Join-Path $env:LOCALAPPDATA "ClipXP"))) {
    Stop-ClipXP
    Get-CimInstance Win32_Process -Filter "Name = 'obs64.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.ExecutablePath -like "$oldData\*" } | ForEach-Object {
            taskkill /PID $_.ProcessId *> $null
            Wait-Process -Id $_.ProcessId -Timeout 20 -ErrorAction SilentlyContinue
            Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
        }
    try { Rename-Item $oldData "ClipXP" -ErrorAction Stop }
    catch { $ObsDir = Join-Path $oldData "OBS"; $ObsExe = Join-Path $ObsDir "bin\64bit\obs64.exe"; $ObsConfig = Join-Path $ObsDir "config\obs-studio" }
}

New-Item -ItemType Directory -Force $InstallDir | Out-Null
Start-Transcript -Path (Join-Path $InstallDir "setup.log") -Force | Out-Null   # ClipXP-Setup.exe shows it if something's off

if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    Fail "winget isn't available. Install 'App Installer' from the Microsoft Store, then run Setup again."
}

# ---------------------------------------------------------------- 1. copy the app
Step "Copying ClipXP to $InstallDir"
$sameDir = $appSource.TrimEnd('\') -ieq [IO.Path]::GetFullPath($InstallDir).TrimEnd('\')
if ($sameDir) {
    Ok "Already in place"
} else {
    Stop-ClipXP   # an older copy may be running from there
    New-Item -ItemType Directory -Force $InstallDir | Out-Null
    $keepConfig = Test-Path (Join-Path $InstallDir "config.json")
    $skip = @(".git", ".github", ".gitignore", "tests", "tools", "docs", "installer", "dist", "build", "Output",
              "__pycache__", ".thumbs", "state.json")
    Get-ChildItem $appSource -Force | Where-Object { $_.Name -notin $skip -and $_.Extension -ne ".log" } | ForEach-Object {
        if ($_.Name -eq "config.json" -and $keepConfig) { return }   # updating: keep their settings
        Copy-Item $_.FullName -Destination $InstallDir -Recurse -Force
    }
    foreach ($f in "Uninstall.cmd", "uninstall.ps1") {   # so it can be removed from where it's installed
        if (Test-Path (Join-Path $here $f)) { Copy-Item (Join-Path $here $f) -Destination $InstallDir -Force }
    }
    if ($keepConfig) { Ok "Updated, your settings are kept" } else { Ok "Copied" }
}
Get-ChildItem $InstallDir -Recurse -File | Unblock-File -ErrorAction SilentlyContinue

# ---------------------------------------------------------------- 2. programs
Step "Installing Python, OBS Studio and FFmpeg (skips what you already have)"
$exe = Join-Path $InstallDir "ClipXP.exe"
$frozen = Test-Path $exe
if ($frozen) {
    Write-Host "   Python not needed (standalone ClipXP.exe)"
} elseif (Find-Python) {
    Write-Host "   Python already installed"
} else {
    Install-Package "Python.Python.3.12" "Python 3.12"
}
Stop-ClipXP   # it would start our OBS again while it's being replaced
if ($frozen) {
    # ClipXP.exe records with OBS's engine, which comes with it. An OBS Studio an older version
    # downloaded stays for now (ClipXP closes it): set "engine": "obs" in config.json to use it again.
    Write-Host "   OBS Studio not needed (its engine comes with ClipXP)"
    Stop-OurObs
} else {
    Install-OurObs
}
if (Find-FFmpeg) { Write-Host "   FFmpeg already installed" } else { Install-Package "Gyan.FFmpeg" "FFmpeg" }
Refresh-Path   # pick up the new PATH entries without reopening the window

# ---------------------------------------------------------------- 3. python libraries
Step "Installing ClipXP's Python libraries"
$python = $null
if ($frozen) {
    Ok "Not needed"
} else {
    $python = Find-Python
    if (-not $python) { Fail "Python didn't install. Restart the PC and run Setup again." }
    & $python -m pip install --disable-pip-version-check -q --upgrade -r (Join-Path $InstallDir "requirements.txt")
    if ($LASTEXITCODE -ne 0) { Fail "pip couldn't install the libraries (see the messages above). Check the internet connection and run Setup again." }
    Ok "Libraries ready"
}

# ---------------------------------------------------------------- 4. OBS websocket
Step "Connecting ClipXP's OBS"
if ($frozen) {
    Ok "Not needed: ClipXP records with OBS's engine itself"
} else {
Stop-OurObs   # OBS rewrites its settings when it exits
$wsDir = Join-Path $ObsConfig "plugin_config\obs-websocket"
New-Item -ItemType Directory -Force $wsDir | Out-Null
$wsFile = Join-Path $wsDir "config.json"
$ws = if (Test-Path $wsFile) { Get-Content $wsFile -Raw | ConvertFrom-Json } else { [pscustomobject]@{} }
$password = $ws.server_password
if (-not $password) {
    $chars = [char[]]((48..57) + (65..90) + (97..122))
    $password = -join (1..20 | ForEach-Object { $chars | Get-Random })
}
$port = if ($ws.server_port) { $ws.server_port } else { 4456 }   # 4455 is OBS's default: the player's own OBS may use it
foreach ($kv in @{ server_enabled = $true; auth_required = $true; server_password = $password;
                    server_port = $port; first_load = $false; alerts_enabled = $false }.GetEnumerator()) {
    $ws | Add-Member -NotePropertyName $kv.Key -NotePropertyValue $kv.Value -Force
}
[IO.File]::WriteAllText($wsFile, ($ws | ConvertTo-Json), $utf8)

# OBS opens its Auto-Configuration Wizard on the very first start. ClipXP sets OBS up
# itself, so mark that first start as done and OBS stays quietly in the tray. FirstRun=true means
# "it has run" (OBS writes it after its first start); false is what opens the wizard.
function Set-IniValue($file, $section, $key, $value) {
    $lines = if (Test-Path $file) { @(Get-Content $file) } else { @() }
    $out = New-Object System.Collections.Generic.List[string]
    $inSection = $false; $done = $false
    foreach ($line in $lines) {
        if ($line -match '^\[(.+)\]$') {
            if ($inSection -and -not $done) { $out.Add("$key=$value"); $done = $true }
            $inSection = ($Matches[1] -eq $section)
        } elseif ($inSection -and $line -match "^$key=") { $out.Add("$key=$value"); $done = $true; continue }
        $out.Add($line)
    }
    if (-not $done) {
        if (-not $inSection) { $out.Add("[$section]") }
        $out.Add("$key=$value")
    }
    [IO.File]::WriteAllLines($file, $out, $utf8)
}
# OBS 31+ reads these from user.ini and doesn't take them from global.ini on a fresh install, so both
# get them before OBS first starts
New-Item -ItemType Directory -Force $ObsConfig | Out-Null
foreach ($ini in "global.ini", "user.ini") {
    Set-IniValue (Join-Path $ObsConfig $ini) "General" "FirstRun" "true"
    Set-IniValue (Join-Path $ObsConfig $ini) "BasicWindow" "SysTrayEnabled" "true"
    Set-IniValue (Join-Path $ObsConfig $ini) "BasicWindow" "SysTrayWhenStarted" "true"
}

$cfgFile = Join-Path $InstallDir "config.json"
$cfg = Get-Content $cfgFile -Raw | ConvertFrom-Json
$cfg.obs_password = $password
$cfg.obs_port = $port
[IO.File]::WriteAllText($cfgFile, ($cfg | ConvertTo-Json -Depth 5), $utf8)
Ok "WebSocket on, password saved to config.json"
}

# ---------------------------------------------------------------- 5. shortcuts
Step "Adding ClipXP to the Start menu and Windows startup"
# Shortcuts start Python (or ClipXP.exe) directly: nothing in between that can be blocked
# or missing at sign-in. ClipXP starts OBS itself when it isn't running.
if ($frozen) {
    $target = $exe; $arguments = ""
} else {
    $target = Join-Path (Split-Path -Parent $python) "pythonw.exe"
    $arguments = "`"$(Join-Path $InstallDir 'run_clipxp.py')`""
}
if (-not (Test-Path $target)) { Fail "Couldn't find $target" }
$shell = New-Object -ComObject WScript.Shell
$s = $shell.CreateShortcut((Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\ClipXP.lnk"))
$s.TargetPath = $target
$s.Arguments = $arguments
$s.WorkingDirectory = $InstallDir
$s.Description = "ClipXP"
$s.Save()
# Start with Windows through a Task Scheduler task that runs the moment you sign in: the Startup
# folder and the Run list wait half a minute or more and Windows sometimes skips them. The Run
# entry stays as a backup (a second copy quietly does nothing). The Startup shortcut older versions made goes.
$me = "$env:USERDOMAIN\$env:USERNAME"
try {
    $action = if ($arguments) { New-ScheduledTaskAction -Execute $target -Argument $arguments -WorkingDirectory $InstallDir }
              else { New-ScheduledTaskAction -Execute $target -WorkingDirectory $InstallDir }
    Register-ScheduledTask -TaskName "ClipXP ($env:USERNAME)" -Force -ErrorAction Stop `
        -Description "Starts ClipXP when you sign in" -Action $action `
        -Trigger (New-ScheduledTaskTrigger -AtLogOn -User $me) `
        -Principal (New-ScheduledTaskPrincipal -UserId $me -LogonType Interactive -RunLevel Limited) `
        -Settings (New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
                   -ExecutionTimeLimit ([TimeSpan]::Zero) -Priority 5 -MultipleInstances IgnoreNew) | Out-Null
} catch {
    Warn "Couldn't add the sign-in task, so ClipXP starts a little later after sign-in"
}
$run = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
if (-not (Test-Path $run)) { New-Item -Path $run -Force | Out-Null }
Set-ItemProperty -Path $run -Name "ClipXP" -Value ("`"$target`" $arguments").Trim()
Remove-Item (Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Startup\Capture Menu.lnk") -Force -ErrorAction SilentlyContinue
# the names up to 0.0.51
Remove-Item (Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Capture Menu.lnk") -Force -ErrorAction SilentlyContinue
Remove-ItemProperty -Path $run -Name "Capture Menu" -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName "Capture Menu ($env:USERNAME)" -Confirm:$false -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName "Capture Menu watch ($env:USERNAME)" -Confirm:$false -ErrorAction SilentlyContinue
# and the rest 0.0.51 left behind: its folder if Setup couldn't rename it (the settings were copied),
# its temp files, and Windows' tray-icon entries for its programs
if ((Test-Path $oldInstall) -and ([IO.Path]::GetFullPath($InstallDir).TrimEnd('\') -ine $oldInstall)) {
    Remove-Item $oldInstall -Recurse -Force -ErrorAction SilentlyContinue
}
Remove-Item (Join-Path $env:TEMP "capture-menu*"), (Join-Path $env:TEMP "CaptureMenu-*") -Recurse -Force -ErrorAction SilentlyContinue
Get-ChildItem "HKCU:\Control Panel\NotifyIconSettings" -ErrorAction SilentlyContinue |
    Where-Object { $p = (Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue).ExecutablePath
                   $p -like "$oldInstall\*" -or $p -like "$oldData\*" } |
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
# Windows keeps a per-app "allowed to start" switch (Task Manager > Startup apps); make sure it's on
foreach ($approved in @("HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run",
                        "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder")) {
    if (Test-Path $approved) {
        Remove-ItemProperty -Path $approved -Name "ClipXP", "ClipXP.lnk", "Capture Menu", "Capture Menu.lnk" -ErrorAction SilentlyContinue
    }
}
Ok "Start menu + starts with Windows"

# ---------------------------------------------------------------- 6. start
Step "Starting ClipXP"
Stop-ClipXP
if ($arguments) { Start-Process -FilePath $target -ArgumentList $arguments -WorkingDirectory $InstallDir }
else { Start-Process -FilePath $target -WorkingDirectory $InstallDir }
Start-Sleep -Seconds 5

# ---------------------------------------------------------------- 7. check
Step "Checking everything"
$problems = 0
if ($frozen) { Ok "ClipXP (standalone .exe)" }
else {
    & $python -c "import sys; sys.path.insert(0, sys.argv[1]); import PySide6, obsws_python, sdl2, clipxp.app" $InstallDir 2>$null
    if ($LASTEXITCODE -eq 0) { Ok "Python libraries" } else { Warn "Python libraries didn't load. Run Setup again."; $problems++ }
}
if ($frozen) {
    if (Test-Path (Join-Path $InstallDir "obs\bin\64bit\obs.dll")) { Ok "OBS's engine (comes with ClipXP)" }
    else { Warn "OBS's engine is missing from $InstallDir. Run Setup again."; $problems++ }
} elseif (Test-Path $ObsExe) { Ok "OBS Studio (ClipXP's own copy)" } else { Warn "ClipXP's OBS didn't download. Check the internet connection and run Setup again."; $problems++ }
if (Find-FFmpeg) { Ok "FFmpeg (saving, trimming and sharing clips)" } else { Warn "FFmpeg isn't installed, so clips can't be saved. Run Setup again."; $problems++ }
$running = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
           Where-Object { $_.Name -eq "ClipXP.exe" -or ($_.Name -like "python*.exe" -and $_.CommandLine -like "*run_clipxp.py*") }
if ($running) { Ok "ClipXP is running (icon next to the clock)" }
else { Warn "ClipXP didn't start. Look at clipxp.log in $InstallDir"; $problems++ }

Write-Host ""
if ($problems -eq 0) {
    Write-Host "  All set! Press Alt + C (or Create on your controller) while playing." -ForegroundColor Green
    if (-not $frozen) { Write-Host "  The first time, ClipXP sets up OBS for your PC and restarts it once." }
} else {
    Write-Host "  Almost there: fix the item(s) marked !! above, then run Setup again." -ForegroundColor Yellow
}
Write-Host "  Installed in $InstallDir. You can delete the downloaded folder." -ForegroundColor Gray
Stop-Transcript | Out-Null
exit $problems

# Puts OBS's engine (libobs) beside CaptureMenu.exe: only the files Capture Menu records with, taken from the
# official OBS Studio zip (checked against its published SHA-256), and only files OBS Project signed.
#   pwsh installer\stage_engine.ps1 -Dest dist\CaptureMenu [-Zip OBS-Studio-32.2.2-Windows-x64.zip]
# Layout: <Dest>\obs\ keeps OBS's own (bin\64bit, data, obs-plugins), where capturemenu/engine.py looks;
# the helpers libobs only looks for beside the running program go beside CaptureMenu.exe.
param([Parameter(Mandatory)][string]$Dest, [string]$Zip = "")

$ErrorActionPreference = "Stop"
# The same OBS as installer\setup.ps1 had Setup download (see there why not 33.0.1)
$ObsVersion = "32.2.2"
$ObsSha256 = "4d6e40e3ab155f56b30de517380566a206d74b63cdf5ad49aa596924768f97e1"

# What the engine loads (capturemenu/engine.py MODULES), and everything they load in turn, read from
# their import tables: nothing of OBS's own window (Qt, the browser, scripting) comes along.
$Plugins = "win-capture", "win-wasapi", "obs-outputs", "obs-filters", "obs-nvenc", "obs-ffmpeg", "obs-qsv11", "obs-x264"
$Bin = "obs.dll", "libobs-d3d11.dll", "libobs-winrt.dll", "w32-pthreads.dll", "zlib.dll", "libcurl.dll",
       "avcodec-62.dll", "avdevice-62.dll", "avfilter-11.dll", "avformat-62.dll", "avutil-60.dll",
       "swresample-6.dll", "swscale-9.dll", "librist.dll", "srt.dll", "libx264-164.dll"
$Helpers = "obs-ffmpeg-mux.exe", "obs-nvenc-test.exe", "obs-amf-test.exe", "obs-qsv-test.exe"
# Game capture's hook and its helpers: Capture Menu records the screen, never injects into a game
$Skip = "graphics-hook*.dll", "inject-helper*.exe", "get-graphics-offsets*.exe", "*.pdb"

$work = Join-Path ([IO.Path]::GetTempPath()) "CaptureMenu-engine-$ObsVersion"
if (-not $Zip) {
    $Zip = Join-Path ([IO.Path]::GetTempPath()) "OBS-Studio-$ObsVersion-Windows-x64.zip"
    if (-not (Test-Path $Zip)) {
        Write-Host "Downloading OBS Studio $ObsVersion ..."
        curl.exe -fsSL -o $Zip "https://github.com/obsproject/obs-studio/releases/download/$ObsVersion/OBS-Studio-$ObsVersion-Windows-x64.zip"
        if ($LASTEXITCODE -ne 0) { throw "the OBS download failed" }
    }
}
if ((Get-FileHash $Zip -Algorithm SHA256).Hash -ne $ObsSha256) { throw "$Zip isn't the official OBS Studio $ObsVersion zip" }
Remove-Item $work -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $work | Out-Null
& "$env:SystemRoot\System32\tar.exe" -xf $Zip -C $work   # Windows' own: Git's tar can't read C:\ paths
if ($LASTEXITCODE -ne 0) { throw "unpacking OBS failed" }

$obs = Join-Path $Dest "obs"
Remove-Item $obs -Recurse -Force -ErrorAction SilentlyContinue
function Put($from, $to) {
    New-Item -ItemType Directory -Force (Split-Path $to) | Out-Null
    Copy-Item $from $to -Recurse -Force
}
foreach ($f in $Bin) { Put (Join-Path $work "bin\64bit\$f") (Join-Path $obs "bin\64bit\$f") }
foreach ($f in $Helpers) { Put (Join-Path $work "bin\64bit\$f") (Join-Path $Dest $f) }
Put (Join-Path $work "data\libobs") (Join-Path $obs "data\libobs")
foreach ($p in $Plugins) {
    Put (Join-Path $work "obs-plugins\64bit\$p.dll") (Join-Path $obs "obs-plugins\64bit\$p.dll")
    Put (Join-Path $work "data\obs-plugins\$p") (Join-Path $obs "data\obs-plugins\$p")
}
Get-ChildItem $obs -Recurse -File -Include $Skip | Remove-Item -Force

# Every program file that ships must be OBS's own, signed and untouched
$programs = @(Get-ChildItem $obs -Recurse -File -Include *.dll, *.exe) + @($Helpers | ForEach-Object { Get-Item (Join-Path $Dest $_) })
foreach ($f in $programs) {
    $sig = Get-AuthenticodeSignature $f.FullName
    if ($sig.Status -ne "Valid" -or $sig.SignerCertificate.Subject -notmatch 'CN="?OBS Project') {
        throw "$($f.Name) isn't signed by OBS Project ($($sig.Status), $($sig.SignerCertificate.Subject))"
    }
}
Remove-Item $work -Recurse -Force -ErrorAction SilentlyContinue
$mb = ((Get-ChildItem $obs -Recurse -File | Measure-Object Length -Sum).Sum + ($programs | Where-Object { $_.DirectoryName -eq (Resolve-Path $Dest).Path } | Measure-Object Length -Sum).Sum) / 1MB
Write-Host ("OBS engine {0} staged in {1}: {2} signed program files, {3:N0} MB" -f $ObsVersion, $Dest, $programs.Count, $mb)

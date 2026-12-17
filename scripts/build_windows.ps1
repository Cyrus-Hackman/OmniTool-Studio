param(
    [switch]$DownloadFFmpeg,
    [switch]$SkipSetupInstall
)

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectDir = Split-Path -Parent $ScriptDir
Set-Location $ProjectDir

if (-not (Test-Path ".venv")) {
    Write-Host "=== Creating Python virtual environment ==="
    python -m venv .venv
}

$Py = Join-Path $ProjectDir ".venv\Scripts\python.exe"
$Pip = Join-Path $ProjectDir ".venv\Scripts\pip.exe"
$PyInstaller = Join-Path $ProjectDir ".venv\Scripts\pyinstaller.exe"

if (-not $SkipSetupInstall) {
    Write-Host "=== Installing Python dependencies ==="
    & $Py -m pip install --upgrade pip setuptools wheel
    & $Pip install -r requirements.txt
}

$Version = (& $Py -c "from src.core.constants import APP_VERSION; print(APP_VERSION)").Trim()

Write-Host "=== Building OmniTool Studio $Version with PyInstaller ==="
& $PyInstaller --clean --noconfirm omnitool-studio.spec

$DistBundle = Join-Path $ProjectDir "dist\OmniToolStudio"
$ExePath = Join-Path $DistBundle "OmniToolStudio.exe"
if (-not (Test-Path $ExePath)) {
    throw "Expected binary not found at $ExePath"
}

if ($DownloadFFmpeg) {
    Write-Host "=== Bundling FFmpeg (ffmpeg.exe / ffprobe.exe) into dist\OmniToolStudio\bin ==="
    $BinOut = Join-Path $DistBundle "bin"
    New-Item -ItemType Directory -Force -Path $BinOut | Out-Null

    # CI installs FFmpeg with Chocolatey. Bundle the actual package binaries
    # instead of downloading them again from an external mirror.
    $FfmpegExe = $null
    $FfprobeExe = $null
    if ($env:ChocolateyInstall) {
        $ChocoFfmpegDir = Join-Path $env:ChocolateyInstall "lib\ffmpeg"
        $FfmpegExe = Get-ChildItem -Path $ChocoFfmpegDir -Recurse -File -Filter "ffmpeg.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
        $FfprobeExe = Get-ChildItem -Path $ChocoFfmpegDir -Recurse -File -Filter "ffprobe.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
    }
    if ($FfmpegExe -and $FfprobeExe) {
        Copy-Item $FfmpegExe.FullName -Destination (Join-Path $BinOut "ffmpeg.exe") -Force
        Copy-Item $FfprobeExe.FullName -Destination (Join-Path $BinOut "ffprobe.exe") -Force
    } else {
        Write-Host "FFmpeg package binaries not found; downloading the portable build as a fallback."
        $FfZip = Join-Path $ProjectDir "build\ffmpeg-release-essentials.zip"
        $FfExtract = Join-Path $ProjectDir "build\ffmpeg-tmp"
        New-Item -ItemType Directory -Force -Path (Join-Path $ProjectDir "build") | Out-Null
        Invoke-WebRequest -Uri "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip" -OutFile $FfZip
        if (Test-Path $FfExtract) { Remove-Item -Recurse -Force $FfExtract }
        Expand-Archive -Path $FfZip -DestinationPath $FfExtract -Force
        Get-ChildItem -Path $FfExtract -Recurse -Include "ffmpeg.exe","ffprobe.exe" | ForEach-Object {
            Copy-Item $_.FullName -Destination $BinOut -Force
        }
        Remove-Item -Recurse -Force $FfExtract, $FfZip
    }
}

Write-Host "=== Running Windows binary smoke test ==="
$env:QT_QPA_PLATFORM = "offscreen"
& $ExePath --version
& $ExePath --smoke-test

$ZipPath = Join-Path $ProjectDir "dist\OmniToolStudio-$Version-Windows-x64.zip"
if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }
Write-Host "=== Creating portable archive: $ZipPath ==="
Compress-Archive -Path "$DistBundle\*" -DestinationPath $ZipPath -CompressionLevel Optimal

$IsccCandidates = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles}\Inno Setup 6\ISCC.exe",
    "C:\ProgramData\chocolatey\bin\ISCC.exe"
)
$Iscc = $IsccCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Iscc) {
    $Cmd = Get-Command iscc -ErrorAction SilentlyContinue
    if ($Cmd) { $Iscc = $Cmd.Source }
}

if ($Iscc) {
    Write-Host "=== Compiling Windows Installer via Inno Setup ==="
    & $Iscc "/DAppVersion=$Version" (Join-Path $ProjectDir "scripts\omnitool-studio.iss")
} else {
    Write-Host "Inno Setup (ISCC.exe) not found; skipping Setup.exe creation (portable .zip created)."
}

Write-Host ""
Write-Host "Windows build complete!"
Get-ChildItem (Join-Path $ProjectDir "dist") -File | Format-Table Name, Length

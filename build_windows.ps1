# Build "Inbox Brief" for Windows and create a drag-free installer.
#
# Usage (from PowerShell):
#   .\build_windows.ps1
#
# Env:
#   APP_VERSION  optional version without the leading "v" (default 1.0.0)
#
# Outputs:
#   dist\Inbox Brief\Inbox Brief.exe
#   dist\Inbox-Brief-<version>-windows-x64-Setup.exe
#   dist\Inbox-Brief-<version>-windows-x64-portable.zip
#
# Requires Python 3.10+ and Inno Setup 6 (ISCC.exe).  The GitHub Actions
# windows-latest runner includes both.

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$Root = $PSScriptRoot

$AppName = "Inbox Brief"
$Version = if ($env:APP_VERSION) { $env:APP_VERSION } else { "1.0.0" }
$Version = $Version.Trim().TrimStart("v")
if ($Version -notmatch '^[0-9A-Za-z][0-9A-Za-z.+_-]*$') {
    throw "Invalid APP_VERSION: $Version"
}
$Venv = ".build-venv"
$Python = Join-Path $Venv "Scripts\python.exe"

if (-not (Test-Path $Python)) {
    Write-Host "Creating build virtual environment..."
    python -m venv $Venv
}

Write-Host "Installing build dependencies..."
& $Python -m pip install --quiet --upgrade pip
& $Python -m pip install --quiet -r requirements.txt pyinstaller
if ($LASTEXITCODE -ne 0) { throw "pip install failed with exit code $LASTEXITCODE" }

Write-Host "Generating app icon..."
& $Python (Join-Path $Root "build\make_icon.py")
if ($LASTEXITCODE -ne 0) { throw "Icon generation failed with exit code $LASTEXITCODE" }

Write-Host "Building the Windows executable..."
if (Test-Path "dist") { Remove-Item -Recurse -Force "dist" }
if (Test-Path "build\pyinstaller-work") { Remove-Item -Recurse -Force "build\pyinstaller-work" }

$VersionFile = Join-Path $Root "inbox_brief\_version.py"
Set-Content -Path $VersionFile -Value ('__version__ = "' + $Version + '"') -Encoding ascii
try {
    & $Python -m PyInstaller `
        --noconfirm --clean `
        --windowed `
        --name $AppName `
        --icon (Join-Path $Root "build\AppIcon.ico") `
        --add-data ((Join-Path $Root "assets\app_icon.png") + ";assets") `
        --collect-all customtkinter `
        --hidden-import darkdetect `
        --hidden-import PIL._tkinter_finder `
        --distpath (Join-Path $Root "dist") `
        --workpath (Join-Path $Root "build\pyinstaller-work") `
        --specpath (Join-Path $Root "build") `
        (Join-Path $Root "main.py")
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }
}
finally {
    Remove-Item -Force $VersionFile -ErrorAction SilentlyContinue
}

$Exe = Join-Path $Root "dist\$AppName\$AppName.exe"
if (-not (Test-Path $Exe)) { throw "Expected executable was not created: $Exe" }

Write-Host "Running the packaged self-test..."
$SelfTest = Start-Process -FilePath $Exe -ArgumentList "--self-test" -Wait -PassThru
if ($SelfTest.ExitCode -ne 0) { throw "Packaged self-test failed with exit code $($SelfTest.ExitCode)" }

Write-Host "Creating portable zip..."
$PortableZip = Join-Path $Root "dist\Inbox-Brief-$Version-windows-x64-portable.zip"
if (Test-Path $PortableZip) { Remove-Item -Force $PortableZip }
Compress-Archive -Path (Join-Path $Root "dist\$AppName") -DestinationPath $PortableZip -CompressionLevel Optimal

Write-Host "Finding Inno Setup..."
$Iscc = $null
foreach ($ProgramRoot in @(${env:ProgramFiles(x86)}, $env:ProgramFiles)) {
    if ($ProgramRoot) {
        $Candidate = Join-Path $ProgramRoot "Inno Setup 6\ISCC.exe"
        if (Test-Path $Candidate) { $Iscc = $Candidate; break }
    }
}
if (-not $Iscc) {
    throw "Inno Setup 6 was not found. Install it with: choco install innosetup"
}

Write-Host "Building the installer..."
& $Iscc "/DAppVersion=$Version" (Join-Path $Root "build\windows\InboxBrief.iss")
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed with exit code $LASTEXITCODE" }

$Installer = Join-Path $Root "dist\Inbox-Brief-$Version-windows-x64-Setup.exe"
if (-not (Test-Path $Installer)) { throw "Expected installer was not created: $Installer" }

Write-Host ""
Write-Host "Done!"
Write-Host "  App:       $Exe"
Write-Host "  Installer: $Installer"
Write-Host "  Portable:  $PortableZip"

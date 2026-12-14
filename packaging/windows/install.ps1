# Installs VCFScope for the current user without the setup program.
#
# Paste this line into Windows PowerShell and press Enter:
#   irm https://raw.githubusercontent.com/alrafaykhan/VCFScope/main/packaging/windows/install.ps1 | iex
#
# It downloads the portable package of the latest release, unpacks it to
# %LOCALAPPDATA%\Programs\VCFScope and creates Start Menu and desktop shortcuts.
# No administrator rights are needed. To remove VCFScope, delete that folder and the shortcuts.
param(
    [string]$ZipPath = "",            # use a package that is already on this computer
    [string]$InstallDir = "$env:LOCALAPPDATA\Programs\VCFScope",
    [switch]$NoShortcuts
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$temp = $null
if (-not $ZipPath) {
    Write-Host "Looking up the latest VCFScope release..."
    $release = Invoke-RestMethod "https://api.github.com/repos/alrafaykhan/VCFScope/releases/latest" -Headers @{ "User-Agent" = "vcfscope-install" }
    $asset = $release.assets | Where-Object { $_.name -like "*-portable.zip" } | Select-Object -First 1
    if (-not $asset) { throw "The latest release has no portable package." }
    $temp = Join-Path $env:TEMP $asset.name
    Write-Host "Downloading $($asset.name) ($([math]::Round($asset.size / 1MB)) MB). This can take a few minutes..."
    Invoke-WebRequest $asset.browser_download_url -OutFile $temp
    $ZipPath = $temp
}

Write-Host "Installing to $InstallDir"
if (Test-Path $InstallDir) {
    # replace the program files of an earlier version; settings and history live elsewhere and are kept
    foreach ($item in "python", "VCFScope.bat", "VCFScope.ico") {
        $path = Join-Path $InstallDir $item
        if (Test-Path $path) { Remove-Item $path -Recurse -Force }
    }
}
New-Item -ItemType Directory -Force $InstallDir | Out-Null
Add-Type -AssemblyName System.IO.Compression.FileSystem
[System.IO.Compression.ZipFile]::ExtractToDirectory($ZipPath, $InstallDir, $true)
if ($temp) { Remove-Item $temp -Force }

$launcher = Join-Path $InstallDir "VCFScope.bat"
if (-not (Test-Path $launcher)) { throw "The package is incomplete: VCFScope.bat is missing." }

if (-not $NoShortcuts) {
    $shell = New-Object -ComObject WScript.Shell
    $targets = @(
        (Join-Path ([Environment]::GetFolderPath("Programs")) "VCFScope.lnk"),
        (Join-Path ([Environment]::GetFolderPath("Desktop")) "VCFScope.lnk")
    )
    foreach ($target in $targets) {
        $shortcut = $shell.CreateShortcut($target)
        # pythonw.exe: no console window; VCFScope stops when its browser tab is closed
        $shortcut.TargetPath = (Join-Path $InstallDir "python\pythonw.exe")
        $shortcut.Arguments = "-m vcfscope app"
        $shortcut.WorkingDirectory = $InstallDir
        $shortcut.IconLocation = (Join-Path $InstallDir "VCFScope.ico")
        $shortcut.Description = "Clinical review of VCF files"
        $shortcut.Save()
    }
}
Write-Host ""
Write-Host "VCFScope is installed. Start it from the desktop shortcut or the Start Menu."

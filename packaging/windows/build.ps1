# Builds the Windows installer: a private Python runtime with VCFScope and its dependencies
# installed, packed by Inno Setup, plus a portable zip used by install.ps1.
# Run from the repository root on Windows:  powershell -File packaging\windows\build.ps1
# Requires Inno Setup 6 (iscc.exe on PATH or in its default folder).
param(
    [string]$PythonVersion = "3.12.8",
    [string]$SigningThumbprint = "",
    [string]$TimestampUrl = "http://timestamp.digicert.com"
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

# Optional Windows SDK signing. The private key stays in the current user's certificate store.
function Set-VCFScopeSignature([string]$Path) {
    if (-not $SigningThumbprint) { return }
    $tool = (Get-Command signtool.exe -ErrorAction Stop).Source
    & $tool sign /sha1 $SigningThumbprint /fd SHA256 /tr $TimestampUrl /td SHA256 $Path
    if ($LASTEXITCODE -ne 0) { throw "Signing failed for $Path" }
    & $tool verify /pa /v $Path
    if ($LASTEXITCODE -ne 0) { throw "Signature verification failed for $Path" }
}

$root = (Resolve-Path "$PSScriptRoot\..\..").Path
$stage = Join-Path $root "build\windows\stage"
$python = Join-Path $stage "python"
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item -ItemType Directory -Force $python | Out-Null

Write-Host "Downloading Python $PythonVersion (embeddable)"
$zip = Join-Path $stage "python.zip"
Invoke-WebRequest "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip" -OutFile $zip
Expand-Archive $zip -DestinationPath $python
Remove-Item $zip

# let the embedded runtime use site-packages
$pth = Get-ChildItem $python -Filter "python*._pth" | Select-Object -First 1
(Get-Content $pth.FullName) -replace "^#\s*import site", "import site" | Set-Content $pth.FullName
Add-Content $pth.FullName "Lib\site-packages"

Write-Host "Installing pip and VCFScope"
$getpip = Join-Path $stage "get-pip.py"
Invoke-WebRequest "https://bootstrap.pypa.io/get-pip.py" -OutFile $getpip
& "$python\python.exe" $getpip --no-warn-script-location
if ($LASTEXITCODE -ne 0) { throw "get-pip failed" }
Remove-Item $getpip
# The embedded runtime cannot build packages from source (its ._pth file hides pip's build
# environment), so install the dependencies as wheels and copy the pure Python package.
$deps = & "$python\python.exe" -c "import tomllib; print('\n'.join(tomllib.load(open(r'$root\pyproject.toml','rb'))['project']['dependencies']))"
if ($LASTEXITCODE -ne 0) { throw "could not read the dependencies" }
& "$python\python.exe" -m pip install --no-warn-script-location --no-cache-dir --only-binary=:all: -c (Join-Path $root "constraints.txt") $deps
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
# Leave development templates out of the distributed runtime.
$templates = Join-Path $python "Lib\site-packages\streamlit\.agents"
if (Test-Path $templates) { Remove-Item $templates -Recurse -Force }
Copy-Item (Join-Path $root "vcfscope") (Join-Path $python "Lib\site-packages\vcfscope") -Recurse
Get-ChildItem (Join-Path $python "Lib\site-packages\vcfscope") -Filter "__pycache__" -Recurse -Directory | Remove-Item -Recurse -Force
& "$python\python.exe" -m vcfscope --version
if ($LASTEXITCODE -ne 0) { throw "VCFScope does not start in the embedded runtime" }

# compile everything once so that the first start does not have to
& "$python\python.exe" -m compileall -q "$python\Lib\site-packages" | Out-Null

foreach ($file in "LICENSE", "NOTICE", "Terms_of_use.txt", "README.md", "REVIEW.md") { Copy-Item (Join-Path $root $file) $stage }
Copy-Item (Join-Path $PSScriptRoot "RELEASE_NOTES.md") $stage
$version = (& "$python\python.exe" -c "import vcfscope; print(vcfscope.__version__)").Trim()

# VCFScope.exe: the program people click, with the VCFScope icon (a .bat file cannot have its own icon)
Write-Host "Building VCFScope.exe"
$csc = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path $csc)) { throw "the C# compiler of the .NET Framework was not found" }
$versionFile = Join-Path $stage "VersionInfo.cs"
"static class VersionInfo { public const string Version = `"$version.0`"; }" | Set-Content $versionFile
& $csc /nologo /target:winexe /optimize+ "/win32icon:$(Join-Path $PSScriptRoot 'VCFScope.ico')" `
    /reference:System.Windows.Forms.dll "/out:$(Join-Path $stage 'VCFScope.exe')" (Join-Path $PSScriptRoot "Launcher.cs") $versionFile
if ($LASTEXITCODE -ne 0) { throw "VCFScope.exe could not be built" }
Set-VCFScopeSignature (Join-Path $stage "VCFScope.exe")
Remove-Item $versionFile
New-Item -ItemType Directory -Force (Join-Path $stage "troubleshooting") | Out-Null
Copy-Item (Join-Path $PSScriptRoot "Start VCFScope with messages.bat") (Join-Path $stage "troubleshooting")

# portable package: the same files as the installer puts in place, for install.ps1
$out = Join-Path $root "build\windows"
$portable = Join-Path $out "VCFScope-$version-portable.zip"
if (Test-Path $portable) { Remove-Item $portable }
Write-Host "Writing the portable package"
Add-Type -AssemblyName System.IO.Compression.FileSystem
[System.IO.Compression.ZipFile]::CreateFromDirectory($stage, $portable, [System.IO.Compression.CompressionLevel]::Optimal, $false)

$iscc = (Get-Command iscc.exe -ErrorAction SilentlyContinue).Source
if (-not $iscc) { $iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" }
if (-not (Test-Path $iscc)) { throw "Inno Setup 6 was not found" }
Write-Host "Building the installer for version $version"
& $iscc "/DAppVersion=$version" "/DRepoRoot=$root" "/DStageDir=$stage" (Join-Path $PSScriptRoot "VCFScope.iss")
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed" }
Set-VCFScopeSignature (Join-Path $out "VCFScope-$version-FullSetup.exe")

# The published setup: small (about 2 MB), so that Windows checks it in seconds. It downloads the portable zip
# above from the release, checks it against SHA256SUMS and unpacks it.
Write-Host "Building the small setup"
& $iscc "/DAppVersion=$version" "/DRepoRoot=$root" (Join-Path $PSScriptRoot "VCFScope-Web.iss")
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed for the small setup" }
$setup = Join-Path $out "VCFScope-$version-Setup.exe"
Set-VCFScopeSignature $setup
"{0:N1} MB small setup" -f ((Get-Item $setup).Length / 1MB)
@($setup, $portable) | ForEach-Object {
    $hash = (Get-FileHash -Path $_ -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  $(Split-Path $_ -Leaf)"
} | Set-Content -Encoding ascii (Join-Path $out "SHA256SUMS")
Write-Host "Installer written to $root\build\windows"

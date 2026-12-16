# Optional for scheduled use on signed Windows installations. Check only unless -Apply is supplied.
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-fA-F]{40}$')][string]$PublisherThumbprint,
    [switch]$Apply
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$headers = @{ "User-Agent" = "VCFScope-update" }
$release = Invoke-RestMethod "https://api.github.com/repos/alrafaykhan/VCFScope/releases/latest" -Headers $headers
$assets = @($release.assets | Where-Object { $_.name -match '^VCFScope-[0-9.]+-Setup\.exe$' })
if ($assets.Count -ne 1) { throw "Expected one Windows installer" }
$asset = $assets[0]
if ($asset.digest -notmatch '^sha256:[0-9a-f]{64}$') { throw "Missing release digest" }
$state = Join-Path $env:LOCALAPPDATA "VCFScope-update.json"
if (Test-Path $state) {
    $last = Get-Content $state -Raw | ConvertFrom-Json
    if ($last.digest -eq $asset.digest) { Write-Host "Already applied"; return }
    if ([DateTimeOffset]$asset.created_at -le [DateTimeOffset]$last.created) { throw "Refusing older release asset" }
}
Write-Host "Available asset: $($asset.name) dated $($asset.created_at)"
if (-not $Apply) { return }
if ($asset.browser_download_url -notmatch '^https://github.com/alrafaykhan/VCFScope/releases/download/') {
    throw "Unexpected release URL"
}
$temp = Join-Path $env:TEMP ("VCFScope-" + [guid]::NewGuid().ToString() + ".exe")
try {
    Invoke-WebRequest -UseBasicParsing $asset.browser_download_url -OutFile $temp -Headers $headers
    if ("sha256:$((Get-FileHash $temp -Algorithm SHA256).Hash)" -ne $asset.digest) { throw "Digest mismatch" }
    $signature = Get-AuthenticodeSignature -FilePath $temp
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Thumbprint -ne $PublisherThumbprint) {
        throw "Installer signature or publisher mismatch"
    }
    $process = Start-Process -FilePath $temp -ArgumentList "/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART","/NOCLOSEAPPLICATIONS" -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw "Installer failed with exit code $($process.ExitCode)" }
    @{digest=$asset.digest; created=$asset.created_at} | ConvertTo-Json | Set-Content $state
} finally {
    if (Test-Path $temp) { Remove-Item -LiteralPath $temp }
}

# ─────────────────────────────────────────────────────────────────────────────
# sign.ps1  —  Authenticode-sign one or more files, if a certificate is provided
#
# Usage:  pwsh packaging/windows/sign.ps1 <file> [<file> ...]
#
# Reads the certificate from the environment, as the CI secrets provide it:
#   WINDOWS_CERTIFICATE_PFX_BASE64   the .pfx file, base64-encoded
#   WINDOWS_CERTIFICATE_PASSWORD     its password
#   WINDOWS_TIMESTAMP_URL            optional; default http://timestamp.digicert.com
#
# With no certificate configured it prints a notice and exits 0, so an unsigned
# build still completes -- Windows SmartScreen will warn whoever runs it.
# ─────────────────────────────────────────────────────────────────────────────
param([Parameter(Mandatory = $true, ValueFromRemainingArguments = $true)][string[]]$Files)

$ErrorActionPreference = "Stop"

if (-not $env:WINDOWS_CERTIFICATE_PFX_BASE64) {
    Write-Host "::notice::No Windows signing certificate configured; leaving unsigned: $($Files -join ', ')"
    exit 0
}

$signtool = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\signtool.exe" -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending | Select-Object -First 1
if (-not $signtool) { throw "signtool.exe not found in the Windows SDK" }

$timestamp = if ($env:WINDOWS_TIMESTAMP_URL) { $env:WINDOWS_TIMESTAMP_URL } else { "http://timestamp.digicert.com" }
$tempDir = if ($env:RUNNER_TEMP) { $env:RUNNER_TEMP } else { [IO.Path]::GetTempPath() }
$pfx = Join-Path $tempDir "signing.pfx"
[IO.File]::WriteAllBytes($pfx, [Convert]::FromBase64String($env:WINDOWS_CERTIFICATE_PFX_BASE64))
try {
    foreach ($file in $Files) {
        & $signtool.FullName sign /f $pfx /p $env:WINDOWS_CERTIFICATE_PASSWORD `
            /fd SHA256 /tr $timestamp /td SHA256 /d "DICOM Viewer" $file
        if ($LASTEXITCODE -ne 0) { throw "signtool failed on $file" }
        & $signtool.FullName verify /pa $file
        if ($LASTEXITCODE -ne 0) { throw "signature did not verify on $file" }
    }
}
finally {
    Remove-Item $pfx -Force -ErrorAction SilentlyContinue
}

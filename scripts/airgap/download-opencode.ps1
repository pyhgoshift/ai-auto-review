# download-opencode.ps1
# Adds OpenCode (MIT-licensed AI work agent: reads/writes files in a folder) to the USB bundle,
# pre-configured for the local Strata server and fully offline:
#   7-opencode\bin\opencode.exe          OpenCode for Windows x64 (pinned version, from the npm registry)
#   7-opencode\config\opencode.json      Strata connection (127.0.0.1:47831, qwen4-35b-a3b-compact, 64K/8K)
#   7-opencode\config\AGENTS.md          work rules (Korean only, no internet, never touch originals)
#   7-opencode\config\commands\req-review.md   /req-review : requirements spec (Excel) review command
#   7-opencode\config\tools\xlsx2csv.ps1, csv2xlsx.ps1   Excel <-> CSV without Microsoft Excel
#   7-opencode\install-opencode.ps1      installer for the air-gapped PC
#   7-opencode\INSTALL-OpenCode.bat      double-click installer (runs install-opencode.ps1)
#   7-opencode\LICENSE-opencode.txt      OpenCode MIT license (must ship with the binary)
#   7-opencode\SHA256SUMS-opencode.txt   hashes for the check on the air-gapped PC
#
# Run on the INTERNET PC:
#   powershell -ExecutionPolicy Bypass -File download-opencode.ps1 -Root F:\STRATA-BUNDLE
# Check the copy on the AIR-GAPPED PC:
#   powershell -ExecutionPolicy Bypass -File D:\STRATA-BUNDLE\download-opencode.ps1 -Root D:\STRATA-BUNDLE -VerifyOnly

param(
    [Parameter(Mandatory = $true)][string]$Root,
    [switch]$VerifyOnly,
    [string]$Version = '1.19.6',
    [string]$RepoRaw = 'https://raw.githubusercontent.com/pyhgoshift/ai-auto-review/claude/air-gapped-llm-deployment-sjrycv/scripts/airgap'
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$dst = Join-Path $Root '7-opencode'
$sums = Join-Path $dst 'SHA256SUMS-opencode.txt'

function Get-Sha([string]$p) { (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLower() }

if ($VerifyOnly) {
    if (-not (Test-Path -LiteralPath $sums)) { Write-Host "Missing $sums" -ForegroundColor Red; exit 1 }
    $bad = 0
    foreach ($line in Get-Content -LiteralPath $sums) {
        if (-not $line.Trim()) { continue }
        $h, $f = $line -split '  ', 2
        $p = Join-Path $dst $f
        $ok = (Test-Path -LiteralPath $p) -and ((Get-Sha $p) -eq $h)
        if (-not $ok) { $bad++ }
        Write-Host ("[{0}] {1}" -f $(if ($ok) { 'OK  ' } else { 'FAIL' }), $f) -ForegroundColor $(if ($ok) { 'Gray' } else { 'Red' })
    }
    if ($bad -eq 0) { Write-Host 'OPENCODE FILES OK' -ForegroundColor Green; exit 0 }
    Write-Host "OPENCODE FILES BAD: $bad file(s). Copy them again from the internet PC." -ForegroundColor Red; exit 1
}

foreach ($d in @($dst, "$dst\bin", "$dst\config", "$dst\config\commands", "$dst\config\tools", "$dst\_download")) {
    if (-not (Test-Path -LiteralPath $d)) { New-Item -ItemType Directory -Path $d | Out-Null }
}

# 1) OpenCode binary: npm package opencode-windows-x64, checked against the registry's sha512 integrity
$pkg = 'opencode-windows-x64'
Write-Host "[1/4] OpenCode $Version ($pkg) ..."
$meta = Invoke-RestMethod -UseBasicParsing -Uri "https://registry.npmjs.org/$pkg/$Version"
$tgz = Join-Path $dst "_download\$pkg-$Version.tgz"
Invoke-WebRequest -UseBasicParsing -Uri $meta.dist.tarball -OutFile $tgz
$integrity = [string]$meta.dist.integrity
if (-not $integrity.StartsWith('sha512-')) { throw "Unexpected integrity format: $integrity" }
$sha512 = [Security.Cryptography.SHA512]::Create()
$fs = [IO.File]::OpenRead($tgz)
try { $got = 'sha512-' + [Convert]::ToBase64String($sha512.ComputeHash($fs)) } finally { $fs.Close() }
if ($got -ne $integrity) { throw "Integrity mismatch for $tgz (expected $integrity, got $got). Delete it and run again." }
Write-Host '      integrity OK (matches npm registry)'

$ex = Join-Path $dst '_download\x'
if (Test-Path -LiteralPath $ex) { Remove-Item -LiteralPath $ex -Recurse -Force }
New-Item -ItemType Directory -Path $ex | Out-Null
& tar.exe -xzf $tgz -C $ex
if ($LASTEXITCODE -ne 0) { throw 'tar.exe failed to extract the package (Windows 10 1803 or later has tar.exe).' }
$exe = Join-Path $ex 'package\bin\opencode.exe'
if (-not (Test-Path -LiteralPath $exe)) { throw "opencode.exe not found inside the package: $exe" }
Copy-Item -LiteralPath $exe -Destination "$dst\bin\opencode.exe" -Force
Remove-Item -LiteralPath (Join-Path $dst '_download') -Recurse -Force

# 2) License (MIT requires the notice to ship with the binary)
Write-Host '[2/4] License ...'
Invoke-WebRequest -UseBasicParsing -Uri "https://raw.githubusercontent.com/sst/opencode/v$Version/LICENSE" -OutFile "$dst\LICENSE-opencode.txt"

# 3) Configuration, command, tools and installer from this repository
Write-Host '[3/4] Configuration and tools ...'
$files = [ordered]@{
    'opencode/opencode.json'             = 'config\opencode.json'
    'opencode/AGENTS.md'                 = 'config\AGENTS.md'
    'opencode/commands/req-review.md'    = 'config\commands\req-review.md'
    'opencode/tools/xlsx2csv.ps1'        = 'config\tools\xlsx2csv.ps1'
    'opencode/tools/csv2xlsx.ps1'        = 'config\tools\csv2xlsx.ps1'
    'opencode/install-opencode.ps1'      = 'install-opencode.ps1'
    'opencode/INSTALL-OpenCode.bat'      = 'INSTALL-OpenCode.bat'
}
foreach ($k in $files.Keys) {
    Invoke-WebRequest -UseBasicParsing -Uri "$RepoRaw/$k" -OutFile (Join-Path $dst $files[$k])
}
Invoke-WebRequest -UseBasicParsing -Uri "$RepoRaw/download-opencode.ps1" -OutFile (Join-Path $Root 'download-opencode.ps1')

# 4) Hash list (paths relative to 7-opencode)
Write-Host '[4/4] Hashes ...'
Set-Content -LiteralPath (Join-Path $dst 'VERSION.txt') -Value ("opencode $Version  downloaded " + (Get-Date -Format 'yyyy-MM-dd HH:mm'))
$lines = New-Object Collections.Generic.List[string]
Get-ChildItem -LiteralPath $dst -Recurse -File | Where-Object { $_.Name -ne 'SHA256SUMS-opencode.txt' } | Sort-Object FullName | ForEach-Object {
    $rel = $_.FullName.Substring($dst.Length).TrimStart('\')
    $lines.Add((Get-Sha $_.FullName) + '  ' + $rel)
}
[IO.File]::WriteAllLines($sums, $lines)

Write-Host ''
Write-Host "DONE. 7-opencode is ready (OpenCode $Version, $($lines.Count) files hashed)." -ForegroundColor Green
Write-Host 'Air-gapped PC: run  D:\STRATA-BUNDLE\7-opencode\install-opencode.ps1'
